"""HQ operational switch, independent of the edition's important-check configuration."""

from __future__ import annotations

from typing import Any

from flask import Flask, abort, g, redirect, request, url_for
from werkzeug.wrappers import Response

from src.db import service_settings
from src.db.errors import DbError
from src.domain import technical_requirement

from . import auth, guard
from .origin import refuse_foreign_origin


def install_scope(app: Flask) -> None:
    @app.before_request
    def start_scope() -> None:
        g.technical_requirement_token = technical_requirement.begin()

    @app.teardown_request
    def close_scope(_error: BaseException | None) -> None:
        token = g.pop("technical_requirement_token", None)
        if token is not None:
            technical_requirement.end(token)


def install(app: Flask) -> None:
    install_scope(app)

    @app.context_processor
    def context() -> dict[str, Any]:
        return {"important_requirement": technical_requirement.state}

    @app.post("/admin/important/requirement", endpoint="important_requirement_setting")
    @guard.action("service.settings")
    def save() -> Response:
        refuse_foreign_origin()
        value = request.form.get("enabled")
        if value not in {"0", "1"}:
            abort(400)
        account = auth.current_account()
        if account is None:
            abort(403)
        g.journal_target = f"{technical_requirement.KEY}={value}"
        try:
            service_settings.set_technical_completion(value == "1", actor=account.login)
        except DbError:
            abort(503)
        return redirect(url_for("methodology", panel="important", requirement_saved="1"), code=303)
