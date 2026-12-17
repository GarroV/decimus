"""Личные напоминания о подключениях на «Главной».

По просьбе владельца 27.10.2026 веб напоминает привязать бота и подключить Claude: люди
команды заводились учётками, а бот и Claude не подключали, и бот молча
отказывал. Состояния — из меню учётки (`account_menu.connections`), вторых
источников нет. Только «Главная», а не каждая страница: состояния стоят
запросов в базу. «Не знаю» (база молчит) не напоминает — показ только по
факту «не подключено».
"""

from __future__ import annotations

from flask import current_app

from src.db import calendar_store
from src.db.errors import DbError
from src.domain.permissions import role_may
from src.domain.tenants import DEVELOPER_ROLE, HQ_TENANT, SUPERADMIN_ROLE, canonical_tenant
from src.gcal.sync import DEAD_CODES

from . import account_menu, auth, users_claude
from .db_refusal import note_target_mismatch
from .settings_screen import BOT_USERNAME_KEY

#: Действие «вести проверку»: бот и обход нужны только тем, кто их ведёт (D420).
_FIELD_ACTION = "inspection.conduct"


def calendar_missing() -> bool:
    """HQ developers and admins need consent; an unknown or temporary failure is not missing."""
    person = auth.current_account()
    if (
        person is None
        or canonical_tenant(auth.current_tenant()) != HQ_TENANT
        or person.role not in {DEVELOPER_ROLE, "admin", SUPERADMIN_ROLE}
        or not current_app.extensions.get(auth.GOOGLE_ENABLED_KEY, False)
    ):
        return False
    try:
        grant = calendar_store.grant_of(str(person.id))
    except DbError as exc:
        note_target_mismatch(exc)
        return False
    return grant is None or grant.problem in DEAD_CODES


def missing() -> tuple[str, ...]:
    """Разделы «Настроек», которые вошедшему стоит подключить: `claude`, `bot`."""
    вошедший = auth.current_account()
    if вошедший is None:
        return ()
    строки = account_menu.connections(
        str(вошедший.id),
        email=вошедший.email,
        google_enabled=False,
        mcp_url=current_app.config.get(users_claude.MCP_URL_KEY),
    )
    состояние = {строка.anchor: строка.state for строка in строки}
    нужен_бот = bool(current_app.config.get(BOT_USERNAME_KEY)) and role_may(
        вошедший.role, auth.current_tenant(), _FIELD_ACTION
    )
    итог = []
    if нужен_бот and состояние.get("bot") == "off":
        итог.append("bot")
    if состояние.get("claude") == "off":
        итог.append("claude")
    return tuple(итог)
