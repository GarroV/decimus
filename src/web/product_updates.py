"""Account-bound release cards, explicit read receipts and release history."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from flask import Flask, abort, g, make_response, redirect, render_template, request
from werkzeug.wrappers import Response

from src.db import notifications as store
from src.db.errors import DbError
from src.domain import bot_checklists
from src.domain.config import load_settings
from src.domain.errors import DomainError
from src.domain.permissions import Actor, can
from src.domain.product_updates import published

from . import auth, ui_lang
from .config import Settings
from .db_refusal import note_target_mismatch
from .origin import refuse_foreign_origin
from .texts_notifications import NOTIFICATION_TEXTS

logger = logging.getLogger(__name__)
BASE = "/settings/updates"
_STATE = "decimus_product_updates"


class UpdateAccount(Protocol):
    @property
    def id(self) -> str: ...

    @property
    def tenant(self) -> str: ...

    @property
    def role(self) -> str: ...

    @property
    def is_peeking(self) -> bool: ...


@dataclass(frozen=True)
class UpdateView:
    id: str
    date: date
    title: str
    summary: str
    detail: str
    unread: bool

    @property
    def read_url(self) -> str:
        return f"{BASE}/{self.id}/read"

    @property
    def detail_url(self) -> str:
        return f"{BASE}#{self.id}"


def update_text(key: str, lang: str) -> str:
    entry = NOTIFICATION_TEXTS[f"updates.{key}"]
    return entry.get(lang, entry["en"])


def _available_codes(account: UpdateAccount) -> frozenset[str]:
    actor = Actor(tenant=account.tenant, role=account.role, user_id=account.id)
    if not can(actor, "inspection.conduct", account.tenant):
        return frozenset()
    try:
        return frozenset(
            row.code for row in bot_checklists.available(load_settings(), tenant=account.tenant)
        )
    except (DomainError, OSError, ValueError):
        # An unavailable registry must not expose methodology details or break login.
        logger.warning("обновления: доступ к методике не определён")
        return frozenset()


def own_list(account: UpdateAccount, lang: str = "en") -> tuple[UpdateView, ...]:
    """Only this account; safe to call outside Flask. Peek has no receipt side effects."""
    releases = published()
    if account.is_peeking or not releases:
        return ()
    store.ensure_product_updates(account.id, account.tenant, (row.id for row in releases))
    receipts = {
        str(row.params.get("release_id")): row for row in store.product_updates_for(account.id)
    }
    codes = _available_codes(account)
    return tuple(
        UpdateView(
            release.id,
            date.fromisoformat(release.date),
            release.text("title", lang),
            release.text("detail" if release.checklist in codes else "summary", lang),
            release.text("detail" if release.checklist in codes else "summary", lang),
            receipts[release.id].is_unread,
        )
        for release in releases
        if release.id in receipts
    )


def own_read(account: UpdateAccount, release_id: str) -> bool:
    """Explicit receipt for one's issued published release; never for peek."""
    if account.is_peeking or release_id not in {row.id for row in published()}:
        return False
    return store.mark_product_update_read(account.id, release_id)


def state(lang: str) -> tuple[tuple[UpdateView, ...], bool]:
    cached = getattr(g, _STATE, None)
    if cached is not None:
        return cached  # type: ignore[no-any-return]
    account = auth.current_account()
    rows: tuple[UpdateView, ...] = ()
    failed = False
    if account is not None:
        try:
            rows = own_list(account, lang)
        except DbError as exc:
            note_target_mismatch(exc)
            logger.warning("обновления: база недоступна (%s)", type(exc).__name__)
            failed = True
    result = (rows, failed)
    setattr(g, _STATE, result)
    return result


def install(app: Flask, conf: Settings) -> None:
    @app.context_processor
    def _context() -> dict[str, object]:
        lang = ui_lang.request_lang(conf.ui_lang)
        return {
            "update_state": lambda: state(lang),
            "update_text": lambda key: update_text(key, lang),
        }

    @app.get(BASE, endpoint="product_updates_history")
    def history() -> Response:
        rows, failed = state(ui_lang.request_lang(conf.ui_lang))
        response = make_response(render_template("updates.html", updates=rows, failed=failed))
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.post(f"{BASE}/<release_id>/read", endpoint="product_updates_read")
    def read(release_id: str) -> Response:
        refuse_foreign_origin()
        account = auth.current_account()
        if account is None or account.is_peeking:
            abort(403)
        try:
            own_read(account, release_id)
        except DbError as exc:
            note_target_mismatch(exc)
            return make_response("", 503)
        back = auth.safe_next(request.form.get("next")) or BASE
        return redirect(f"{request.script_root}{back}", code=303)
