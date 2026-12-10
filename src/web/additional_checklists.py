"""Web and Telegram share the same questionnaire service and records."""

from __future__ import annotations

import hashlib
import io
import logging
import os
from typing import Any

import psycopg
from flask import Flask, Response, abort, jsonify, render_template, request, send_file

from src.db import additional_checklists as store
from src.db import bot_links
from src.db.errors import DbError
from src.domain import additional_checklists as rules
from src.domain.permissions import role_may
from src.domain.tenants import HQ_TENANT
from src.domain.uploads import MAX_UPLOAD_BYTES

from . import auth, guard, ui_lang, walk_rate
from .config import Settings
from .origin import refuse_foreign_origin
from .texts_additional import texts

log = logging.getLogger(__name__)
MINI_PATH = "/tg/walk/additional"
MINI_ENDPOINT = "walk_additional"
_READ = {"boot", "list", "run", "image"}
_MANAGE = {"edit", "publish", "archive", "reference"}


def _body() -> dict[str, Any]:
    if request.mimetype == "multipart/form-data":
        return dict(request.form)
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise rules.Refused("invalid")
    return body


def _image() -> bytes:
    # Reuse the existing image decoder, signature checks and pixel limit.
    from .feedback import Refused, read_photos

    try:
        photos = read_photos(request.files.getlist("file"))
    except Refused as exc:
        raise rules.Refused("image") from exc
    if len(photos) != 1:
        raise rules.Refused("image")
    return photos[0]


def _dispatch(
    body: dict[str, Any],
    *,
    actor: str,
    author: str,
    role: str,
    tenant: str,
    lang: str,
    mini: bool = False,
) -> Any:
    op = body.get("op")
    action = (
        "additional.read"
        if op in _READ
        else ("additional.manage" if op in _MANAGE else "additional.conduct")
    )
    if mini and action == "additional.manage":
        abort(404)
    if not role_may(role, tenant, action):
        abort(404)
    if not mini:
        refused = guard.permit(action)
        if refused:
            return refused
    rate_key = int.from_bytes(hashlib.sha256(actor.encode()).digest()[:8], "big")
    if not walk_rate.CHAT_RATE.allow(rate_key, walk_rate.OTHER):
        raise rules.Refused("rate")
    manage = role_may(role, tenant, "additional.manage") and not mini
    conduct = role_may(role, tenant, "additional.conduct")
    if op == "boot":
        return jsonify(
            texts=texts(lang),
            lang=lang,
            actor=actor,
            manage=manage,
            conduct=conduct,
            templates=store.catalogue(editor=bool(body.get("editor")) and manage),
            runs=store.runs(actor=actor if mini else None),
            filter_templates=store.filter_templates() if not mini else [],
            time_zone=os.environ.get("TZ") or "UTC",
        )
    if op == "list":
        try:
            offset = int(body.get("offset", 0))
        except (TypeError, ValueError) as exc:
            raise rules.Refused("invalid") from exc
        return jsonify(
            runs=store.runs(
                actor=actor if mini else None,
                template_id=body.get("template_id"),
                status=body.get("status", ""),
                q=body.get("q", ""),
                offset=offset,
                date_from=body.get("date_from", ""),
                date_to=body.get("date_to", ""),
            )
        )
    if op == "edit":
        return jsonify(id=store.edit_template(body, actor))
    if op == "publish":
        store.publish(body.get("id", ""), body.get("revision"), actor)
        return jsonify(ok=True)
    if op == "archive":
        store.archive(body.get("id", ""), body.get("revision"))
        return jsonify(ok=True)
    if op == "start":
        return jsonify(run=store.get_run(store.start(body, actor, author)))
    if op == "run":
        row = store.get_run(body.get("id", ""))
        if mini and row["author_id"] != actor:
            abort(404)
        return jsonify(run=row)
    if op in {"save", "finish"}:
        store.save_run(body, actor, finish=op == "finish")
        return jsonify(run=store.get_run(body.get("id", "")))
    if op in {"photo", "reference"}:
        image_id = store.add_asset(
            data=_image(),
            item_id=body.get("item_id", ""),
            actor=actor,
            template_id=body.get("id") if op == "reference" else None,
            run_id=body.get("id") if op == "photo" else None,
        )
        return jsonify(id=image_id)
    if op == "image":
        # POST keeps Telegram initData in a header, never in an image URL.
        return send_file(
            io.BytesIO(store.asset(body.get("id", ""))), mimetype="image/jpeg", max_age=0
        )
    raise rules.Refused("invalid")


def _handle(call: Any, lang: str) -> Any:
    try:
        response = call()
    except rules.Refused as exc:
        code = str(exc)
        response = jsonify(
            error=code, message=texts(lang).get("err." + code, texts(lang)["err.invalid"])
        )
        response.status_code = (
            409
            if code in {"conflict", "frozen", "incomplete"}
            else (404 if code == "missing" else 429 if code == "rate" else 422)
        )
    except (DbError, psycopg.Error):
        log.warning("Additional checklist storage unavailable", exc_info=False)
        response = jsonify(error="failed", message=texts(lang)["err.failed"])
        response.status_code = 503
    if isinstance(response, Response):
        response.headers["Cache-Control"] = "private, no-store"
    return response


def install(app: Flask, conf: Settings) -> None:
    @app.get("/additional")
    def additional() -> str:
        return render_template("additional.html", editor=False)

    @app.get("/admin/additional")
    def additional_builder() -> str:
        if not guard.may("additional.manage"):
            abort(404)
        return render_template("additional.html", editor=True)

    @app.post("/additional/api")
    @guard.action(
        "additional.read",
        "additional.conduct",
        "additional.manage",
        object_in_route=True,
        hidden=True,
    )
    def additional_api() -> Any:
        refuse_foreign_origin()
        request.max_content_length = MAX_UPLOAD_BYTES + 64 * 1024
        account = auth.current_account()
        if account is None:
            abort(404)
        lang = ui_lang.request_lang(conf.ui_lang)
        return _handle(
            lambda: _dispatch(
                _body(),
                actor="web:" + account.id,
                author=account.display_name or account.login,
                role=account.role,
                tenant=account.tenant,
                lang=lang,
            ),
            lang,
        )

    @app.get("/additional/images/<asset_id>")
    def additional_image(asset_id: str) -> Any:
        if not guard.may("additional.read"):
            abort(404)
        lang = ui_lang.request_lang(conf.ui_lang)
        return _handle(
            lambda: send_file(io.BytesIO(store.asset(asset_id)), mimetype="image/jpeg", max_age=0),
            lang,
        )


def mini_identity(who: int, *, preview: bool) -> tuple[str, str, str, str] | None:
    if preview:
        return "tg:" + str(who), "Preview", "developer", HQ_TENANT
    standing = bot_links.standing(who)
    binding = standing.binding
    if binding is None or binding.tenant != HQ_TENANT:
        return None
    return "web:" + binding.user_id, binding.login, binding.role, binding.tenant


def mini_visible(who: int) -> bool:
    # No token means a strictly validated, fictional preview chat (walk_auth).
    import os

    identity = mini_identity(who, preview=not bool(os.environ.get("TELEGRAM_BOT_TOKEN")))
    return bool(identity and role_may(identity[2], identity[3], "additional.conduct"))


def install_mini(app: Flask, *, conf: Any, ui_lang: str, identify: Any) -> None:
    @app.post(MINI_PATH, endpoint=MINI_ENDPOINT)
    def walk_additional() -> Any:
        who = identify(conf, ui_lang, header_only=True, new_inspection=True, allow_additional=True)
        if not isinstance(who, int):
            return who
        identity = mini_identity(who, preview=conf.bot_token is None)
        if identity is None:
            abort(404)
        actor, author, role, tenant = identity
        request.max_content_length = MAX_UPLOAD_BYTES + 64 * 1024
        from .walk_settings import chosen_lang

        lang = chosen_lang(who) or ui_lang
        return _handle(
            lambda: _dispatch(
                _body(), actor=actor, author=author, role=role, tenant=tenant, lang=lang, mini=True
            ),
            lang,
        )
