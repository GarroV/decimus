"""Подсказка о ключе и ссылка на настройки без значения секрета."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from src.db import bot_links
from src.db.errors import DbError
from src.domain.permissions import role_may
from src.domain.tenants import HQ_TENANT
from src.recognize.availability import for_space

from . import auth, ui_lang
from .texts import t


def _public(tenant: str, role: str | None, account_space: str | None, lang: str) -> dict[str, Any]:
    state = for_space(tenant)
    manages = bool(
        role
        and account_space
        and role_may(role, account_space, "space.model_key.manage")
        and (account_space == tenant or (account_space == HQ_TENANT and role == "superadmin"))
    )
    return {
        **asdict(state),
        "label": t("space_key.ai." + state.reason, lang),
        "help": t("space_key.ai.manage" if manages else "space_key.ai.contact", lang),
        "settings_url": "/administration?tab=spaces&space_code=" + tenant + "#space-model-key"
        if manages
        else None,
    }


def context(tenant: str) -> dict[str, Any]:
    account = auth.current_account()
    return _public(
        tenant,
        getattr(account, "role", None),
        getattr(account, "tenant", None),
        ui_lang.request_lang("ru"),
    )


def for_walk(tenant: str, chat_id: int, lang: str) -> dict[str, Any]:
    try:
        binding = bot_links.standing(chat_id).binding
    except DbError:
        binding = None
    return _public(tenant, getattr(binding, "role", None), getattr(binding, "tenant", None), lang)
