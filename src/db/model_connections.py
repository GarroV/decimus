"""Connection metadata; all credentials remain in vault.secrets, never in readback."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from functools import wraps
from typing import Callable, ParamSpec, TypeVar
from uuid import UUID, uuid4

import psycopg

from src.domain.tenants import canonical_tenant

from . import model_key, secret_crypto, service_keys
from .config import check_environment
from .errors import AccessError
from .pool import connection

P = ParamSpec("P")
T = TypeVar("T")


def _safe(operation: Callable[P, T]) -> Callable[P, T]:
    @wraps(operation)
    def run(*args: P.args, **kwargs: P.kwargs) -> T:
        try:
            return operation(*args, **kwargs)
        except psycopg.Error:
            raise AccessError("Connection storage unavailable") from None

    return run


@dataclass(frozen=True)
class Connection:
    id: str
    provider: str
    label: str
    priority: int
    enabled: bool
    state: str
    last4: str
    cooldown_until: datetime | None
    version: int

    @property
    def masked(self) -> str:
        return "••••" + self.last4


@_safe
def rows(tenant: str) -> tuple[Connection, ...] | None:
    """None means legacy policy; empty means explicitly no connections, no fallback."""
    tenant = canonical_tenant(tenant)
    with connection(check_environment().dsn) as conn:
        if not conn.execute(
            "select 1 from model_connection_policy where tenant_code=%s", (tenant,)
        ).fetchone():
            return None
        found = conn.execute(
            "select "
            "c.id,c.provider,c.label,c.priority,c.enabled,c.state,s.last4,"
            "c.cooldown_until,c.version "
            "from model_connections c join vault.secrets s on s.name=c.secret_name "
            "where c.tenant_code=%s and exists(select 1 from tenants t "
            "where t.code=c.tenant_code and t.merged_into is null) order by c.priority,c.id",
            (tenant,),
        ).fetchall()
    return tuple(Connection(str(r[0]), *r[1:]) for r in found)


@_safe
def credential(
    tenant: str, identity: str, *, allow_disabled: bool = False
) -> tuple[str, Connection]:
    tenant = canonical_tenant(tenant)
    identity = str(UUID(identity))
    candidates = rows(tenant) or ()
    row = next((r for r in candidates if r.id == identity and (r.enabled or allow_disabled)), None)
    if row is None:
        raise AccessError("Connection unavailable")
    with connection(check_environment().dsn) as conn:
        found = conn.execute(
            "select secret_name,s.ciphertext from model_connections c "
            "join vault.secrets s on s.name=c.secret_name "
            "where c.id=%s and c.tenant_code=%s and (c.enabled or %s)",
            (identity, tenant, allow_disabled),
        ).fetchone()
    if found is None:
        raise AccessError("Connection unavailable")
    return secret_crypto.decrypt(found[0], bytes(found[1])), row


@_safe
def save(
    tenant: str,
    *,
    identity: str | None,
    provider: str,
    label: str,
    priority: int,
    enabled: bool,
    value: str,
    by: str,
) -> None:
    tenant = canonical_tenant(tenant)
    model_key.secret_name(tenant)
    if (
        provider not in {"openai", "anthropic", "deepseek"}
        or not 0 <= priority <= 10000
        or not 1 <= len(label) <= 80
    ):
        raise AccessError("Invalid connection")
    replacing = bool(identity)
    identity = str(UUID(identity)) if identity else str(uuid4())
    with service_keys._managing() as conn:
        conn.execute(
            "insert into model_connection_policy values(%s) on conflict do nothing", (tenant,)
        )
        if tenant != "HQ":
            conn.execute(
                "insert into model_key_access(tenant_code,hq_allowed,updated_by) "
                "values(%s,false,%s) on conflict(tenant_code) do update set "
                "hq_allowed=false,hq_until=null,updated_by=excluded.updated_by,updated_at=now()",
                (tenant, by),
            )
        old = conn.execute(
            "select secret_name,provider from model_connections where id=%s and tenant_code=%s "
            "for update",
            (identity, tenant),
        ).fetchone()
        if replacing and old is None:
            raise AccessError("Connection unavailable")
        name = old[0] if old else "model_connection." + identity
        if not value and (not old or old[1] != provider):
            raise AccessError("A new credential is required")
        if value:
            service_keys.write_in(conn, {name: value}, provider=provider, by=by)
        conn.execute(
            "insert into "
            "model_connections(id,tenant_code,secret_name,provider,label,priority,enabled) "
            "values(%s,%s,%s,%s,%s,%s,%s) on conflict(id) do update set "
            "label=excluded.label,priority=excluded.priority,enabled=excluded.enabled,"
            "provider=excluded.provider, "
            "version=model_connections.version+1,state='unchecked',cooldown_until=null,checked_at=null",
            (identity, tenant, name, provider, label, priority, enabled),
        )
    service_keys._forget(name)


@_safe
def remove(tenant: str, identity: str) -> None:
    with service_keys._managing() as conn:
        old = conn.execute(
            "delete from model_connections where id=%s and tenant_code=%s returning secret_name",
            (str(UUID(identity)), canonical_tenant(tenant)),
        ).fetchone()
        if old:
            conn.execute("delete from vault.secrets where name=%s", (old[0],))
    if old:
        service_keys._forget(old[0])


@_safe
def note(tenant: str, row: Connection, state: str, seconds: int = 0) -> None:
    with connection(check_environment().dsn) as conn:
        conn.execute(
            "update model_connections set state=%s,checked_at=now(),cooldown_until="
            "case when %s>0 then now()+%s*interval '1 second' else null end "
            "where id=%s and tenant_code=%s and version=%s",
            (state, seconds, seconds, row.id, canonical_tenant(tenant), row.version),
        )
