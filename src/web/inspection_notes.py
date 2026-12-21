"""Website form for visit context, backed by the existing report notes."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from flask import Flask, redirect, request, url_for
from werkzeug.wrappers import Response

from src.db import inspection_notes as store
from src.db.errors import DbError, ReviseError
from src.db.inspection_edits import Editor
from src.db.models import InspectionDetail
from src.domain.inspection_notes import MAX_LENGTH, NoteRefused, revision
from src.domain.models import ADVICE_LEVEL, NOTE_CODE

from . import auth, guard, ui_lang
from .config import Settings
from .db_refusal import domain_reason
from .origin import refuse_foreign_origin
from .texts import t

log = logging.getLogger(__name__)
CardResponse = str | tuple[str, int]


def card_context(detail: InspectionDetail) -> dict[str, Any]:
    notes = tuple(f for f in detail.findings if f.code == NOTE_CODE and f.level == ADVICE_LEVEL)
    return {
        "visit_notes": notes,
        "visit_note_revisions": {note.id: revision(note.text) for note in notes},
        "visit_note_max_length": MAX_LENGTH,
    }


def install(
    app: Flask,
    conf: Settings,
    *,
    permit: Callable[[str, str], Response | None],
    editor: Callable[[], Editor],
    render_card: Callable[..., CardResponse],
) -> None:
    @app.post("/inspections/<inspection_id>/notes")
    @guard.action("inspection.revise", object_in_route=True)
    def inspection_notes_save(inspection_id: str) -> Response | CardResponse:
        refusal = permit("inspection.revise", inspection_id)
        if refusal is not None:
            return refusal
        refuse_foreign_origin()
        lang = ui_lang.request_lang(conf.ui_lang)
        failure = None
        try:
            store.save(
                inspection_id,
                tenant=auth.current_tenant(),
                text=request.form.get("text", ""),
                editor=editor(),
                finding_id=request.form.get("finding_id") or None,
                expected=request.form.get("expected"),
            )
        except NoteRefused as exc:
            failure = t(f"visit_notes.error.{exc}", lang, max=MAX_LENGTH)
        except ReviseError as exc:
            failure = domain_reason(exc, lang)
        except DbError:
            log.warning("Inspection note save failed for %s", inspection_id)
            failure = t("visit_notes.error.save", lang)
        if failure is None and request.headers.get("X-Panel") != "1":
            # Reloading a successful form must not insert the same note twice.
            return redirect(
                url_for("card", inspection_id=inspection_id, lang=lang) + "#inspection-notes",
                code=303,
            )
        return render_card(
            inspection_id,
            notice=None if failure else t("visit_notes.saved", lang),
            failure=failure,
        )
