"""HQ membership and passwordless launch of the isolated auditor UI preview."""

from __future__ import annotations

import os
import secrets
import time
from urllib.parse import urlencode

from flask import Response, jsonify, request

from src.db import bot_links
from src.db.errors import DbError
from src.domain.auditor_preview import issue_ticket
from src.domain.public_urls import parse_public_url
from src.domain.tenants import HQ_TENANT, canonical_tenant

from . import walk_rate
from .texts_walk import WALK_TEXTS
from .walk_auth import INIT_DATA_HEADER, WalkAccessError, WalkSettings, chat_of

PREVIEW_URL = "https://decimus-auditor-stand.vasiliy-garro.workers.dev/preview"
SECRET_VAR = "WALK_PREVIEW_SECRET"  # noqa: S105 — environment variable name


def enabled() -> bool:
    return len(os.environ.get(SECRET_VAR, "")) >= 32


def hq_binding(chat_id: int) -> bot_links.Binding | None:
    """Only live web accounts in HQ; role and the legacy roster do not grant access."""
    binding = bot_links.standing(chat_id).binding
    return binding if binding and canonical_tenant(binding.tenant) == HQ_TENANT else None


def visible(chat_id: int) -> bool:
    if not enabled():
        return False
    try:
        return hq_binding(chat_id) is not None
    except DbError:
        return False


def launch(conf: WalkSettings, lang: str) -> tuple[Response, int]:
    """Recheck Telegram signature and current HQ account on every launch."""

    def refused(status: int) -> tuple[Response, int]:
        entry = WALK_TEXTS["walk.app.preview.unavailable"]
        return jsonify(error="preview_unavailable", message=entry.get(lang) or entry["en"]), status

    if not enabled() or conf.bot_token is None:
        return refused(503)
    try:
        who = chat_of(request.headers.get(INIT_DATA_HEADER, "")[:8192], conf)
    except WalkAccessError:
        return refused(401)
    if not walk_rate.CHAT_RATE.allow(who, walk_rate.OTHER):
        return refused(429)
    try:
        binding = hq_binding(who)
    except DbError:
        return refused(503)
    if binding is None:
        return refused(403)
    ticket = issue_ticket(
        os.environ[SECRET_VAR],
        subject=binding.user_id,
        lang=lang,
        nonce=secrets.token_hex(16),
        now=int(time.time()),
    )
    try:
        base = parse_public_url(
            os.environ.get("WALK_PREVIEW_URL") or PREVIEW_URL, var="WALK_PREVIEW_URL"
        )
    except ValueError:
        return refused(503)
    if base is None:
        return refused(503)
    response = jsonify(url=base + "#" + urlencode({"ticket": ticket}))
    response.headers["Cache-Control"] = "no-store"
    return response, 200
