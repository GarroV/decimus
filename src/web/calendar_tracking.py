"""Observed calendar-consent stages: issued response, explicit POST, OAuth outcome."""

import logging
from typing import Any

from flask import Flask, Response, abort, g, redirect, request, url_for

from src.db import calendar_notice, calendar_store
from src.db.errors import DbError
from src.gcal.sync import DEAD_CODES

from . import auth
from .origin import refuse_foreign_origin

logger = logging.getLogger(__name__)
RECIPIENT_ROLES = {"developer", "admin", "superadmin"}


def record(stage: str, token: str | None = None) -> None:
    try:
        calendar_notice.record(token or auth.current_session_token(), stage)
    except (DbError, RuntimeError):
        logger.warning("Calendar consent stage could not be recorded")


def missing() -> bool:
    person = auth.current_account()
    from flask import current_app

    if (
        person is None
        or getattr(person, "is_peeking", False)
        or person.tenant != "HQ"
        or person.role not in RECIPIENT_ROLES
        or not current_app.extensions.get(auth.GOOGLE_ENABLED_KEY, False)
    ):
        return False
    try:
        grant = calendar_store.grant_of(str(person.id))
    except DbError:
        return False  # Unknown never means no consent.
    absent = grant is None or grant.problem in DEAD_CODES
    if absent:
        g.calendar_notice_issued = True
    return absent


def install(app: Flask) -> None:
    @app.after_request
    def issued(response: Response) -> Response:
        if (
            getattr(g, "calendar_notice_issued", False)
            and request.method == "GET"
            and response.status_code == 200
            and response.mimetype == "text/html"
        ):
            record("issued")
        return response

    @app.post("/settings/calendar-notice", endpoint="calendar_notice_settings")
    def settings() -> Any:
        refuse_foreign_origin()
        person = auth.current_account()
        if (
            person is None
            or getattr(person, "is_peeking", False)
            or person.tenant != "HQ"
            or person.role not in RECIPIENT_ROLES
        ):
            abort(403)
        if set(request.values) - {"lang"}:
            abort(400)
        record("settings")
        return redirect(
            url_for(
                "settings_page", tile="google", lang=request.args.get("lang"), _anchor="calendar"
            ),
            code=303,
        )
