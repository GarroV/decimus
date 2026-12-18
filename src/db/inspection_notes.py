"""Add or revise canonical NOTE/R entries while an inspection awaits acceptance."""

from __future__ import annotations

import psycopg

from src.domain.inspection_notes import NoteRefused, clean_text, revision
from src.domain.models import ADVICE_LEVEL, NOTE_CODE

from .config import check_environment
from .errors import DbError
from .imports import MAX_FINDINGS
from .inspection_edits import Editor, finding_changes, record_edit
from .pool import connection
from .push import _INSERT_TRANSLATION_SQL
from .queries import _read_detail, _require_inspection_id, _require_tenant
from .reach import own_reach
from .revise import _LOCK_SQL, _refuse_lock


def save(
    inspection_id: str,
    *,
    tenant: str,
    text: str,
    editor: Editor,
    finding_id: str | None = None,
    expected: str | None = None,
) -> str:
    """Write the note and audit entry atomically; never change score or violations.

    The same inspection lock as acceptance protects its draft status. An edit
    is restricted to NOTE/R, and a stale form cannot overwrite newer wording.
    Notes have no physical zone; existing notes keep any recorded zone/photos.
    """
    words = clean_text(text)
    ident = _require_inspection_id(inspection_id)
    space = _require_tenant(tenant)
    try:
        note_id = _require_inspection_id(finding_id) if finding_id else None
    except ValueError as exc:
        raise NoteRefused("missing") from exc
    try:
        with connection(check_environment().dsn) as conn, conn.cursor() as cur:
            cur.execute(_LOCK_SQL, {"id": ident, "tenant": space})
            locked = cur.fetchone()
            if locked is None:
                raise _refuse_lock(cur, ident, space)
            speech_lang, _origin = locked
            detail = _read_detail(cur, reach=own_reach(space), ident=ident, include_on_review=True)
            if detail is None:
                raise NoteRefused("missing")
            old = next((f for f in detail.findings if f.id == note_id), None)
            if note_id:
                if old is None or old.code != NOTE_CODE or old.level != ADVICE_LEVEL:
                    raise NoteRefused("missing")
                if expected != revision(old.text):
                    raise NoteRefused("conflict")
                if old.text == words:
                    return note_id
            else:
                if len(detail.findings) >= MAX_FINDINGS:
                    raise NoteRefused("limit")
                cur.execute(
                    "insert into findings "
                    "(inspection_id, n, code, level, zone, zone_unusual, source) "
                    "select %s, coalesce(max(n), 0) + 1, %s, %s, '', false, 'comment' "
                    "from findings where inspection_id = %s returning id",
                    (ident, NOTE_CODE, ADVICE_LEVEL, ident),
                )
                row = cur.fetchone()
                if row is None:
                    raise DbError("No note identifier returned")
                note_id = str(row[0])
            cur.execute(_INSERT_TRANSLATION_SQL, ("finding", note_id, "text", speech_lang, words))
            # A previous translation must not describe wording that has changed.
            if old is not None:
                cur.execute(
                    "delete from translations where entity_type = 'finding' "
                    "and entity_id = %s and field = 'text' and lang <> %s",
                    (note_id, speech_lang),
                )
            values: dict[str, object] = {"text": words}
            if old is None:
                values.update(code=NOTE_CODE, level=ADVICE_LEVEL, zone="", zone_unusual=False)
            record_edit(
                cur,
                inspection_id=ident,
                finding_id=note_id,
                tenant=space,
                editor=editor,
                kind="add" if old is None else "revise",
                changes=finding_changes(old, values),
            )
            conn.commit()
            return note_id
    except psycopg.Error as exc:
        raise DbError("Inspection note was not saved") from exc
