"""Same-origin preview transport: Telegram stays in the mini app; access is checked per API call."""

from __future__ import annotations

import os
import secrets
import time
import urllib.error
import urllib.request
from urllib.parse import quote, urlsplit

from flask import Flask, Response, jsonify, request

from src.db.errors import DbError
from src.domain.auditor_preview import BRIDGE_AUDIENCE, BRIDGE_HEADER, issue_ticket
from src.domain.public_urls import parse_public_url
from src.domain.uploads import MAX_UPLOAD_BYTES

from . import walk_preview, walk_rate
from .texts_walk import WALK_TEXTS
from .walk_auth import (
    INIT_DATA_HEADER,
    PREVIEW_API_ENDPOINT,
    PREVIEW_UI_ENDPOINT,
    WalkAccessError,
    WalkSettings,
    chat_of,
)

PREFIX = "/tg/walk/visual"
MAX_RESPONSE = 40 * 1024 * 1024
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _origin() -> str:
    raw = parse_public_url(
        os.environ.get("WALK_PREVIEW_URL") or walk_preview.PREVIEW_URL, var="WALK_PREVIEW_URL"
    )
    parsed = urlsplit(raw or "")
    if not parsed.netloc:
        raise ValueError("Preview upstream is unavailable")
    return f"{parsed.scheme}://{parsed.netloc}"


def install(app: Flask, *, conf: WalkSettings, ui_lang: str) -> None:
    """Expose only the public UI bundle and the app user's current-method API."""

    def refused(status: int) -> tuple[Response, int]:
        entry = WALK_TEXTS["walk.app.preview.unavailable"]
        return jsonify(
            error="preview_unavailable", message=entry.get(ui_lang) or entry["en"]
        ), status

    def forward(path: str, *, ticket: str | None = None) -> Response | tuple[Response, int]:
        try:
            url = _origin() + quote(path, safe="/")
            if request.query_string:
                url += "?" + request.query_string.decode("ascii")
            headers = {
                "User-Agent": "Mozilla/5.0",
                "Accept-Language": request.headers.get("Accept-Language", "en"),
            }
            if ticket:
                headers[BRIDGE_HEADER] = ticket
                headers["X-Stand-Request"] = "1"
            if request.content_type:
                headers["Content-Type"] = request.content_type
            body = request.get_data(cache=False) if request.method == "POST" else None
            outgoing = urllib.request.Request(  # noqa: S310 — fixed HTTPS origin validated by parse_public_url
                url, data=body, headers=headers, method=request.method
            )
            try:
                upstream = _OPENER.open(outgoing, timeout=30)
            except urllib.error.HTTPError as error:
                upstream = error
            with upstream:
                raw = upstream.read(MAX_RESPONSE + 1)
                if len(raw) > MAX_RESPONSE:
                    return refused(502)
                result = Response(
                    raw, status=upstream.code, content_type=upstream.headers.get("Content-Type")
                )
                disposition = upstream.headers.get("Content-Disposition")
                if disposition:
                    result.headers["Content-Disposition"] = disposition
                result.headers["Cache-Control"] = "no-store"
                # Browser cookies and Telegram credentials never cross this transport.
                return result
        except (OSError, ValueError, urllib.error.URLError):
            return refused(503)

    @app.get(PREFIX + "/app/<path:name>", endpoint=PREVIEW_UI_ENDPOINT)
    def preview_ui(name: str) -> Response | tuple[Response, int]:
        if (
            not walk_preview.enabled()
            or any(p in (".", "..") for p in name.split("/"))
            or "\\" in name
        ):
            return refused(404)
        return forward("/mini-app/" + name)

    @app.route(PREFIX + "/api/<path:name>", methods=["GET", "POST"], endpoint=PREVIEW_API_ENDPOINT)
    def preview_api(name: str) -> Response | tuple[Response, int]:
        request.max_content_length = MAX_UPLOAD_BYTES
        if not walk_preview.enabled() or conf.bot_token is None:
            return refused(503)
        try:
            who = chat_of(request.headers.get(INIT_DATA_HEADER, "")[:8192], conf)
        except WalkAccessError:
            return refused(401)
        if not walk_rate.CHAT_RATE.allow(who, walk_rate.OTHER):
            return refused(429)
        try:
            binding = walk_preview.access_for(who)
        except DbError:
            return refused(503)
        if binding is None or not name.startswith("current/"):
            return refused(403)
        if any(p in (".", "..") for p in name.split("/")) or "\\" in name:
            return refused(400)
        ticket = issue_ticket(
            os.environ[walk_preview.SECRET_VAR],
            subject=binding.subject,
            lang=ui_lang,
            nonce=secrets.token_hex(16),
            now=int(time.time()),
            audience=BRIDGE_AUDIENCE,
        )
        return forward("/api/" + name, ticket=ticket)
