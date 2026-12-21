# ruff: noqa: F811
"""Notes share the acceptance lock, keep scores, and cannot edit violations."""

import json

import pytest
from conftest import requires_db
from db_harness import accept_pushed
from test_db_review_edit import ПРАВИТ, _ждущая, сеть  # noqa: F401

from src.db import inspection_notes
from src.db.errors import ReviseError
from src.db.queries import get_inspection
from src.db.reach import own_reach
from src.domain.inspection_notes import NoteRefused, revision
from src.report.letters import state_json

pytestmark = requires_db


def test_add_edit_and_stale_form_preserve_score_and_report_note(сеть):
    ident, _ = _ждущая(81801)
    before = get_inspection(ident, reach=own_reach("HQ"), include_on_review=True)
    assert before is not None
    note_id = inspection_notes.save(
        ident,
        tenant="HQ",
        text="Ожидали допуска в кухню",
        editor=ПРАВИТ,
    )
    after = get_inspection(ident, reach=own_reach("HQ"), include_on_review=True)
    assert after is not None
    note = next(f for f in after.findings if f.id == note_id)
    assert (note.code, note.level, note.zone, note.text) == (
        "NOTE",
        "R",
        "",
        "Ожидали допуска в кухню",
    )
    assert (after.inspection.pct, after.inspection.grade, after.deductions, after.counts) == (
        before.inspection.pct,
        before.inspection.grade,
        before.deductions,
        before.counts,
    )
    assert tuple(f for f in after.findings if f.id != note_id) == before.findings
    assert (
        next(f for f in json.loads(state_json(after, lang="ru"))["findings"] if f["qid"] == "NOTE")[
            "evidence"
        ]
        == note.text
    )
    inspection_notes.save(
        ident,
        tenant="HQ",
        text="Доступ предоставлен после ожидания",
        editor=ПРАВИТ,
        finding_id=note_id,
        expected=revision(note.text),
    )
    with pytest.raises(NoteRefused, match="conflict"):
        inspection_notes.save(
            ident,
            tenant="HQ",
            text="Устаревшая вкладка",
            editor=ПРАВИТ,
            finding_id=note_id,
            expected=revision(note.text),
        )
    final = get_inspection(ident, reach=own_reach("HQ"), include_on_review=True)
    assert final is not None
    assert (
        next(f.text for f in final.findings if f.id == note_id)
        == "Доступ предоставлен после ожидания"
    )


def test_note_endpoint_cannot_modify_violation_or_foreign_inspection(сеть):
    ident, finding_id = _ждущая(81802)
    with pytest.raises(NoteRefused, match="missing"):
        inspection_notes.save(
            ident,
            tenant="HQ",
            text="changed",
            editor=ПРАВИТ,
            finding_id=finding_id,
            expected="any",
        )
    with pytest.raises(ReviseError):
        inspection_notes.save(ident, tenant="GE", text="foreign", editor=ПРАВИТ)
    accept_pushed(ident)
    with pytest.raises(ReviseError):
        inspection_notes.save(ident, tenant="HQ", text="after acceptance", editor=ПРАВИТ)


def test_journal_failure_rolls_back_added_note(сеть, monkeypatch):
    ident, _ = _ждущая(81803)

    def fail(*args, **kwargs):
        raise RuntimeError("journal unavailable")

    monkeypatch.setattr(inspection_notes, "record_edit", fail)
    with pytest.raises(RuntimeError, match="journal unavailable"):
        inspection_notes.save(ident, tenant="HQ", text="not committed", editor=ПРАВИТ)
    after = get_inspection(ident, reach=own_reach("HQ"), include_on_review=True)
    assert after is not None and len(after.findings) == 1
