"""Single-use HQ launch tickets for the isolated current-methodology auditor preview."""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
from pathlib import Path
from urllib.parse import urlencode

from flask import Flask, Response, jsonify, request, session

from src.domain.auditor_preview import BRIDGE_AUDIENCE, BRIDGE_HEADER, TICKET_TTL, verify_ticket

from .texts import UI_LANGS

SESSION_TTL = 15 * 60
MESSAGES = {
    "ru": "Откройте мини-приложение DECIMUS и нажмите «Новый визуал». Пароль не нужен.",
    "en": "Open the DECIMUS mini app and select New interface. No password is required.",
}


def install(app: Flask, *, state_dir: Path) -> None:
    """Install the launch entry and enforce the current-only, expiring preview scope."""

    def message() -> str:
        lang = request.accept_languages.best_match(UI_LANGS, default="en")
        return MESSAGES.get(lang or "en", MESSAGES["en"])

    def consume(token: str, issued: int, now: int) -> None:
        with sqlite3.connect(state_dir / "preview-tickets.sqlite3", timeout=5) as conn:
            conn.execute(
                "create table if not exists used (digest text primary key, expires integer)"
            )
            conn.execute("delete from used where expires < ?", (now,))
            conn.execute(
                "insert into used values (?, ?)",
                (hashlib.sha256(token.encode()).hexdigest(), issued + TICKET_TTL),
            )

    def guard() -> tuple[Response, int] | None:
        bridge = request.headers.get(BRIDGE_HEADER)
        if bridge is not None:
            if not request.path.startswith("/api/current/"):
                return jsonify(error="forbidden", message=message()), 403
            now = int(time.time())
            secret = os.environ.get("WALK_PREVIEW_SECRET", "")
            try:
                claims = verify_ticket(secret, bridge, now=now, audience=BRIDGE_AUDIENCE)
                consume(bridge, claims["iat"], now)
            except (ValueError, sqlite3.IntegrityError):
                return jsonify(error="forbidden", message=message()), 403
            except sqlite3.Error:
                return jsonify(error="unavailable", message=message()), 503
            sid = hmac.new(
                secret.encode(), ("mini-app:" + claims["sub"]).encode(), hashlib.sha256
            ).hexdigest()[:32]
            session.clear()
            session.update(
                authorized=True,
                sid=sid,
                preview_scope="current",
                preview_user=claims["sub"],
                preview_until=now + SESSION_TTL,
            )
        if session.get("preview_scope") != "current":
            return None
        if request.path.startswith("/preview"):
            return None
        if int(session.get("preview_until", 0)) < int(time.time()):
            session.pop("authorized", None)
            return jsonify(error="preview_expired", message=message()), 401
        if re.match(r"^/(?:api/|legacy/|app/)?processes(?:/|$)", request.path):
            return jsonify(error="forbidden", message=message()), 403
        return None

    # Run before the stand's ordinary access gate, including its legacy WSGI dispatcher.
    app.before_request_funcs.setdefault(None, []).insert(0, guard)

    @app.get("/preview")
    def preview_entry() -> Response:
        return Response(
            '<!doctype html><html><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>DECIMUS</title><script src="/preview/launch.js" defer></script>'
            '</head><body><p id="message"></p></body></html>',
            mimetype="text/html",
        )

    @app.get("/preview/launch.js")
    def preview_script() -> Response:
        # The fragment never reaches access logs; erase it before sending the one-use POST.
        import json

        script = """(async function () {
          var ticket = new URLSearchParams(location.hash.slice(1)).get('ticket');
          history.replaceState(null, '', location.pathname);
          var text = %s;
          if (ticket) {
            try {
              var response = await fetch('/preview/enter', {
                method: 'POST', credentials: 'same-origin',
                headers: {'Content-Type': 'application/json', 'X-Stand-Request': '1'},
                body: JSON.stringify({ticket: ticket})
              });
              var body = await response.json();
              if (response.ok) { location.replace(body.url); return; }
            } catch (error) {}
          }
          document.getElementById('message').textContent = text;
        }());""" % json.dumps(message())
        return Response(script, mimetype="application/javascript")

    @app.post("/preview/enter")
    def preview_enter() -> tuple[Response, int]:
        request.max_content_length = 8192
        if request.headers.get("X-Stand-Request") != "1":
            return jsonify(error="forbidden", message=message()), 403
        body = request.get_json(silent=True)
        token = body.get("ticket") if isinstance(body, dict) else None
        if not isinstance(token, str):
            return jsonify(error="invalid_ticket", message=message()), 403
        now = int(time.time())
        try:
            claims = verify_ticket(os.environ.get("WALK_PREVIEW_SECRET", ""), token, now=now)
        except ValueError:
            return jsonify(error="invalid_ticket", message=message()), 403
        try:
            consume(token, claims["iat"], now)
        except sqlite3.IntegrityError:
            return jsonify(error="used_ticket", message=message()), 403
        except sqlite3.Error:
            return jsonify(error="unavailable", message=message()), 503
        old_sid = session.get("sid", "")
        same_user = session.get("preview_user") == claims["sub"]
        sid = (
            old_sid
            if same_user and re.fullmatch(r"[a-f0-9]{32}", old_sid)
            else secrets.token_hex(16)
        )
        session.clear()
        session.update(
            authorized=True,
            sid=sid,
            preview_scope="current",
            preview_user=claims["sub"],
            preview_until=now + SESSION_TTL,
        )
        lang = claims["lang"] if claims["lang"] in UI_LANGS else "en"
        return jsonify(url="/app/current?" + urlencode({"lang": lang})), 200

    # The legacy dispatcher executes outside Flask's before_request chain.
    app.extensions["auditor_preview_guard"] = guard
