"""Authenticated mini-app access and embedded launch of the new auditor UI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlencode

from flask import Response, jsonify, request

from src.db import bot_links
from src.db.errors import DbError
from src.domain.tenants import HQ_TENANT, canonical_tenant

from . import walk_access, walk_rate
from .texts_walk import WALK_TEXTS
from .walk_auth import INIT_DATA_HEADER, WalkAccessError, WalkSettings, chat_of

PREVIEW_URL = "https://decimus-auditor-stand.vasiliy-garro.workers.dev/preview"
SECRET_VAR = "WALK_PREVIEW_SECRET"  # noqa: S105 — environment variable name


def enabled() -> bool:
    return os.environ.get("WALK_NEW_UI_ENABLED", "0") != "0"


def preview_enabled() -> bool:
    """HQ can opt in while the classic interface remains the default."""
    return os.environ.get("WALK_NEW_UI_PREVIEW_ENABLED", "1") != "0"


@dataclass(frozen=True)
class PreviewAccess:
    subject: str
    tenant: str


def access_for(chat_id: int) -> PreviewAccess | None:
    """Active HQ accounts only; partners and revoked bindings stay outside."""
    binding = bot_links.standing(chat_id).binding
    if binding is not None:
        tenant = canonical_tenant(binding.tenant)
        return PreviewAccess(binding.user_id, tenant) if tenant == HQ_TENANT else None
    legacy_tenant = walk_access.space_of(chat_id)
    return (
        PreviewAccess(f"telegram:{chat_id}", HQ_TENANT)
        if legacy_tenant and canonical_tenant(legacy_tenant) == HQ_TENANT
        else None
    )


def visible(chat_id: int) -> bool:
    if not preview_enabled():
        return False
    try:
        return access_for(chat_id) is not None
    except DbError:
        return False


def launch(conf: WalkSettings, lang: str) -> tuple[Response, int]:
    """Recheck Telegram signature and current app access on every launch."""

    def refused(status: int) -> tuple[Response, int]:
        entry = WALK_TEXTS["walk.app.preview.unavailable"]
        return jsonify(error="preview_unavailable", message=entry.get(lang) or entry["en"]), status

    if not preview_enabled() or conf.bot_token is None:
        return refused(503)
    try:
        who = chat_of(request.headers.get(INIT_DATA_HEADER, "")[:8192], conf)
    except WalkAccessError:
        return refused(401)
    if not walk_rate.CHAT_RATE.allow(who, walk_rate.OTHER):
        return refused(429)
    try:
        binding = access_for(who)
    except DbError:
        return refused(503)
    if binding is None:
        return refused(403)
    response = jsonify(
        url=request.script_root + "/tg/walk/visual/app/current?" + urlencode({"lang": lang})
    )
    response.headers["Cache-Control"] = "no-store"
    return response, 200
