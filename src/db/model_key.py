"""Выбор ключа OpenAI и явного допуска пространства к оплате УК.

Секреты — в общем vault: model_key для УК, model_key.<SPACE> для партнёра.
Собственный ключ не подменяется ключом УК при сбое. Контракты и эксплуатация:
`docs/44-space-model-keys.md`.
"""

from __future__ import annotations

import hmac
import logging
import os
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

import psycopg

from src.domain.tenants import HQ_TENANT, canonical_tenant

from . import secret_crypto, service_keys
from .config import check_environment
from .errors import AccessError, DbError
from .pool import connection
from .service_keys import CACHE_SECONDS, KeyStatus  # noqa: F401
from .spaces import SPACE_CODE

NAME = "model_key"
logger = logging.getLogger(__name__)


def stored_key() -> str | None:
    """Ключ модели из базы (расшифрованный) или `None`; кэш и отказ чтения — как у всех."""
    return service_keys.stored(NAME)


def status() -> KeyStatus | None:
    """Запись о ключе без самого ключа; `None` — в базе ключа нет."""
    return service_keys.status(NAME)


@dataclass(frozen=True)
class Credential:
    value: str = field(repr=False)
    owner: str
    provider: str = "openai"
    connection_id: str | None = None


@dataclass(frozen=True)
class Access:
    hq_allowed: bool = False
    probe_state: str | None = None
    checked_at: datetime | None = None
    checked_key_version: datetime | None = None
    hq_until: date | None = None

    @property
    def active_hq(self) -> bool:
        return self.hq_allowed and (
            self.hq_until is None or self.hq_until >= datetime.now(UTC).date()
        )

    @property
    def ending_soon(self) -> bool:
        return bool(
            self.active_hq
            and self.hq_until is not None
            and self.hq_until <= datetime.now(UTC).date() + timedelta(days=7)
        )

    @property
    def expired(self) -> bool:
        return self.hq_allowed and not self.active_hq


def secret_name(tenant: str) -> str:
    tenant = canonical_tenant(tenant)
    if not SPACE_CODE.fullmatch(tenant):
        raise AccessError("Неверное пространство ключа модели")
    return NAME if tenant == HQ_TENANT else f"{NAME}.{tenant}"


def access(tenant: str) -> Access:
    """Разрешение финансирования УК и последний исход проверки ключа."""
    secret_name(tenant)
    try:
        with connection(check_environment().dsn) as conn:
            row = conn.execute(
                "select hq_allowed, probe_state, checked_at, checked_key_version, hq_until "
                "from model_key_access where tenant_code=%s and exists ("
                "select 1 from tenants where code=tenant_code and merged_into is null)",
                (canonical_tenant(tenant),),
            ).fetchone()
    except psycopg.Error as exc:
        raise AccessError(f"Не удалось прочитать допуск к ключу ({type(exc).__name__})") from None
    return Access(*row) if row else Access()


def effective(tenant: str) -> Credential:
    """Нет разрешения или ключа — отказ. Сбой собственного ключа не меняет плательщика."""
    tenant = canonical_tenant(tenant)
    secret_name(tenant)
    from datetime import UTC, datetime

    from . import model_connections

    configured = model_connections.rows(tenant)
    if configured is not None:
        for row in configured:
            if row.enabled and (
                row.cooldown_until is None or row.cooldown_until <= datetime.now(UTC)
            ):
                value, current = model_connections.credential(tenant, row.id)
                return Credential(
                    value, "hq" if tenant == HQ_TENANT else "space", current.provider, current.id
                )
        raise AccessError("No enabled connection is available")
    if tenant != HQ_TENANT:
        own = snapshot(tenant)
        if own:
            from src.recognize.providers import PROVIDERS

            if own.provider not in PROVIDERS:
                raise AccessError("Provider unavailable")
            return Credential(own.value, "space", own.provider)
        if not access(tenant).active_hq:
            raise AccessError("Подключите ключ OpenAI в настройках пространства")
        return effective(HQ_TENANT)
    value = (stored_key() or os.environ.get("OPENAI_API_KEY") or "").strip()
    return Credential(value, "hq")


def save(tenant: str, value: str, *, by: str, provider: str = "openai") -> None:
    from src.recognize.providers import PROVIDERS

    if provider not in PROVIDERS or (tenant == HQ_TENANT and provider != "openai"):
        raise AccessError("Unsupported provider")
    name = secret_name(tenant)
    try:
        with service_keys._managing() as conn:
            service_keys.write_in(conn, {name: value}, provider=provider, by=by)
            conn.execute(
                "insert into model_key_access(tenant_code,hq_allowed,updated_by,probe_state,"
                "checked_at,checked_key_version) select %s,%s,%s,'ok',now(),set_at "
                "from vault.secrets where name=%s on conflict(tenant_code) do update set "
                "hq_allowed=excluded.hq_allowed,hq_until=null,updated_by=excluded.updated_by,updated_at=now(),"
                "probe_state='ok',checked_at=now(),checked_key_version=excluded.checked_key_version",
                (canonical_tenant(tenant), name == NAME, by, name),
            )
    except psycopg.Error as exc:
        raise AccessError(
            f"Не удалось сохранить ключ пространства ({type(exc).__name__})"
        ) from None
    service_keys._forget(name)


def remove(tenant: str, *, by: str) -> None:
    name = secret_name(tenant)
    try:
        with service_keys._managing() as conn:
            conn.execute("delete from vault.secrets where name=%s", (name,))
            if name != NAME:
                conn.execute(
                    "insert into model_key_access(tenant_code,hq_allowed,updated_by) "
                    "values(%s,false,%s) on conflict(tenant_code) do update set "
                    "hq_allowed=false,hq_until=null,updated_by=excluded.updated_by,updated_at=now(),"
                    "probe_state=null,checked_at=null,checked_key_version=null",
                    (canonical_tenant(tenant), by),
                )
    except psycopg.Error as exc:
        raise AccessError(f"Не удалось удалить ключ пространства ({type(exc).__name__})") from None
    service_keys._forget(name)


@dataclass(frozen=True)
class FundingChange:
    before: bool
    before_until: date | None
    after: bool
    after_until: date | None


def allow_hq(tenant: str, allowed: bool, *, by: str, until: date | None = None) -> FundingChange:
    secret_name(tenant)
    try:
        with service_keys._managing() as conn:
            conn.execute(
                "insert into model_key_access(tenant_code,hq_allowed,updated_by) "
                "values(%s,false,%s) on conflict(tenant_code) do nothing",
                (canonical_tenant(tenant), by),
            )
            old = conn.execute(
                "select hq_allowed,hq_until from model_key_access where tenant_code=%s for update",
                (canonical_tenant(tenant),),
            ).fetchone()
            conn.execute(
                "update model_key_access set hq_allowed=%s,hq_until=%s,"
                "updated_by=%s,updated_at=now() where tenant_code=%s",
                (allowed, until if allowed else None, by, canonical_tenant(tenant)),
            )
        return FundingChange(bool(old[0]), old[1], allowed, until if allowed else None)
    except psycopg.Error as exc:
        raise AccessError(f"Не удалось изменить допуск к ключу ({type(exc).__name__})") from None


def note_probe(tenant: str, state: str, version: datetime) -> None:
    """Результат относится только к проверенной версии, не к более новому ключу."""
    name = secret_name(tenant)
    try:
        with connection(check_environment().dsn) as conn:
            conn.execute(
                "update model_key_access a set probe_state=%s,checked_at=now(),"
                "checked_key_version=%s "
                "where a.tenant_code=%s and exists(select 1 from vault.secrets s "
                "where s.name=%s and s.set_at=%s)",
                (state, version, canonical_tenant(tenant), name, version),
            )
    except psycopg.Error as exc:
        raise AccessError(f"Проверка ключа недоступна ({type(exc).__name__})") from None


@dataclass(frozen=True)
class KeyVersion:
    value: str = field(repr=False)
    at: datetime
    provider: str = "openai"


def snapshot(tenant: str) -> KeyVersion | None:
    """Свежие ключ и версия одного чтения для проверки; не кэшированный ключ."""
    name = secret_name(tenant)
    try:
        with connection(check_environment().dsn) as conn:
            row = conn.execute(
                "select ciphertext,set_at,provider from vault.secrets where name=%s "
                "and not exists(select 1 from tenants where code=%s and merged_into is not null)",
                (name, canonical_tenant(tenant)),
            ).fetchone()
        return (
            KeyVersion(secret_crypto.decrypt(name, bytes(row[0])), row[1], str(row[2]))
            if row
            else None
        )
    except psycopg.Error as exc:
        raise AccessError(f"Проверка ключа недоступна ({type(exc).__name__})") from None
    except secret_crypto.SecretCryptoError:
        # Собственный ключ не расшифровался — это отказ ключа пространства, а не повод
        # платить ключом УК и не сбой настройки сервиса целиком.
        raise AccessError("Ключ пространства не открылся") from None


def note_failure(tenant: str, key: str, state: str) -> None:
    try:
        current = snapshot(tenant)
        if current and hmac.compare_digest(current.value, key):
            note_probe(tenant, state, current.at)
    except (psycopg.Error, DbError):
        logger.warning("Состояние ключа пространства не записано")


def problems() -> tuple[tuple[str, str], ...]:
    """Сводка только для интерфейса главного администратора, без секретов."""
    try:
        with connection(check_environment().dsn) as conn:
            rows = conn.execute(
                "select a.tenant_code,a.probe_state from model_key_access a "
                "join vault.secrets s on s.name='model_key.'||a.tenant_code "
                "and s.set_at=a.checked_key_version "
                "where a.probe_state in ('rejected','unavailable') order by a.tenant_code"
            ).fetchall()
        return tuple((str(r[0]), str(r[1])) for r in rows)
    except psycopg.Error as exc:
        raise AccessError(f"Состояние ключей не прочиталось ({type(exc).__name__})") from None
