"""Signed Telegram adapter for account-bound product update receipts.

There is no automatic account creation and no Telegram-id-as-UUID fallback.
The web proxy checks Origin on the public read endpoint; this internal service
uses a fresh Telegram signature and a live account binding on every request.
"""

from __future__ import annotations

import logging
from typing import Any

from flask import Flask, Response, jsonify, request

from src.db import bot_links
from src.db.errors import DbError
from src.db.web_access import Account

from . import product_updates, walk_settings
from .origin import refuse_foreign_origin
from .walk_auth import INIT_DATA_HEADER, WalkSettings

logger = logging.getLogger(__name__)
LIST_PATH = "/tg/walk/updates"
READ_PATH = "/tg/walk/updates/read"
LIST_ENDPOINT = "walk_updates"
READ_ENDPOINT = "walk_updates_read"


def _payload(
    rows: tuple[product_updates.UpdateView, ...], *, unavailable: bool = False
) -> dict[str, Any]:
    return {
        "items": [
            {
                "id": row.id,
                "title": row.title,
                "summary": row.summary,
                "detail": row.detail,
                "unread": row.unread,
            }
            for row in rows
        ],
        "unread": sum(row.unread for row in rows),
        "unavailable": unavailable,
    }


def _account(chat: int) -> Account | None:
    binding = bot_links.resolve(chat)
    if binding is None:
        return None
    return Account(
        id=binding.user_id, login=binding.login, tenant=binding.tenant, role=binding.role
    )


def install(app: Flask, conf: WalkSettings, ui_lang: str) -> None:
    def identify() -> int | tuple[Response, int]:
        # Delayed import: walk installs this adapter, while shared identity lives there.
        from . import walk

        # Preview's empty header must never create real read receipts.
        if not request.headers.get(INIT_DATA_HEADER):
            return jsonify(error="unauthorized"), 401
        return walk.identify(conf, ui_lang, header_only=True, new_inspection=True)

    @app.post(LIST_PATH, endpoint=LIST_ENDPOINT)
    def listing() -> Response | tuple[Response, int]:
        if conf.bot_token is None:
            return jsonify(_payload(()))
        who = identify()
        if not isinstance(who, int):
            return who
        try:
            account = _account(who)
            lang = walk_settings.chosen_lang(who) or ui_lang
            rows = () if account is None else product_updates.own_list(account, lang)
            return jsonify(_payload(rows))
        except DbError:
            logger.warning("обновления мини-аппа: база недоступна")
            return jsonify(_payload((), unavailable=True))

    @app.post(READ_PATH, endpoint=READ_ENDPOINT)
    def read() -> Response | tuple[Response, int]:
        # Direct service requests may carry Origin. Proxy requests have already
        # passed its public Origin guard; the private upstream does not forward it.
        if request.headers.get("Origin") or request.headers.get("Referer"):
            refuse_foreign_origin()
        if conf.bot_token is None:
            return jsonify(ok=False), 403
        who = identify()
        if not isinstance(who, int):
            return who
        body = request.get_json(silent=True)
        release_id = body.get("release_id") if isinstance(body, dict) else None
        if not isinstance(release_id, str) or len(release_id) > 100:
            return jsonify(ok=False), 400
        try:
            account = _account(who)
            if account is None:
                return jsonify(ok=False), 403
            product_updates.own_read(account, release_id)
            # Repeated acknowledgement is an idempotent success, just like web read.
            return jsonify(ok=True)
        except DbError:
            logger.warning("обновления мини-аппа: прочтение не сохранилось")
            return jsonify(ok=False), 503
