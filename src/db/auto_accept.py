"""Добровольная приёмка собственных новых обходов: авторство — по привязке бота."""

from __future__ import annotations

from dataclasses import dataclass

from src.domain.permissions import Actor, can

from .queries import _require_inspection_id
from .reading import reading


@dataclass(frozen=True)
class Request:
    tenant: str
    login: str
    accepted: bool = False


def requested(inspection_id: str, chat_id: int) -> Request | None:
    """Импорт, чужой чат, отвязанная и отключённая учётка не принимаются."""
    ident = _require_inspection_id(inspection_id)
    with reading("настройку автоматической приёмки") as conn, conn.cursor() as cur:
        cur.execute(
            """select u.tenant_code, u.login, u.role, i.status
                 from inspections i
                 join bot_bindings b on b.telegram_id = i.chat_id and b.unbound_at is null
                 join web_users u on u.id = b.user_id
                where i.id = %s and i.origin = 'field' and i.status in ('draft', 'finalized')
                  and i.retracted_at is null and u.disabled_at is null
                  and u.tenant_code = i.tenant_code and i.chat_id = %s
                  and i.started_at >= b.bound_at""",
            (ident, chat_id),
        )
        row = cur.fetchone()
    if row is None or not can(Actor(tenant=row[0], role=row[2]), "inspection.conduct").allowed:
        return None
    return Request(tenant=row[0], login=row[1], accepted=row[3] == "finalized")
