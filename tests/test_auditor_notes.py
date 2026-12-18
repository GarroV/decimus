"""Visit context is canonical NOTE/R, never a violation or an implicit score change."""

# ruff: noqa: F811
import copy

import pytest
from test_auditor_live import BASE, headers
from test_web_walk_app import АУДИТОР, КОНТРОЛЬ, ПАРТНЁР, _клиент, база  # noqa: F401

from src.domain import add_finding, get_state, score, start_inspection
from src.domain.inspection_notes import NoteRefused, revise_run


def identity(client, who=АУДИТОР):
    body = client.get(BASE + "state", headers=headers(who)).json
    return {"run_id": body["run_id"], "revision": body["revision"], "digest": body["actual_digest"]}


def test_notes_save_edit_stale_form_and_score(база, monkeypatch):
    run = start_inspection(АУДИТОР, unit="QA-Notes-1", kind="planned", report_lang="en")
    violation = add_finding(
        АУДИТОР, code="CLN05", level="D1", zone="hot_kitchen", text="Synthetic finding"
    )
    before = score(АУДИТОР)
    client = _клиент(monkeypatch)
    original = identity(client)
    added = client.post(
        BASE + "notes", headers=headers(), json={**original, "text": "Waited for access"}
    )
    assert added.status_code == 200, added.text
    actual = get_state(АУДИТОР)
    note = actual.findings[-1]
    assert actual.run_id == run.run_id
    assert (note.code, note.level, note.zone, note.text) == ("NOTE", "R", "", "Waited for access")
    after = score(АУДИТОР)
    assert (after.pct, after.grade, after.deductions, after.counts) == (
        before.pct,
        before.grade,
        before.deductions,
        before.counts,
    )
    assert (
        client.post(
            BASE + "notes", headers=headers(), json={**original, "text": "Replay"}
        ).status_code
        == 409
    )
    body = client.get(BASE + "state", headers=headers()).json
    extra = body["draft"]["run"]["extras"][-1]
    current = identity(client)
    assert (
        client.post(
            BASE + "notes",
            headers=headers(),
            json={
                **current,
                "text": "Wrong edit",
                "number": violation.n,
                "expected": extra["note_revision"],
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            BASE + "notes",
            headers=headers(),
            json={**current, "text": "Wrong edit", "number": note.n, "expected": "stale"},
        ).status_code
        == 409
    )
    edited = client.post(
        BASE + "notes",
        headers=headers(),
        json={
            **current,
            "text": "Access provided after waiting",
            "number": note.n,
            "expected": extra["note_revision"],
        },
    )
    assert edited.status_code == 200, edited.text
    assert len(get_state(АУДИТОР).findings) == 2
    assert get_state(АУДИТОР).findings[-1].text == "Access provided after waiting"
    assert score(АУДИТОР).pct == before.pct
    assert (
        client.post(BASE + "notes", json={**identity(client), "text": "Anonymous"}).status_code
        == 401
    )
    assert (
        client.post(
            BASE + "notes",
            headers=headers(КОНТРОЛЬ),
            json={**identity(client), "text": "Read only"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            BASE + "notes", headers=headers(ПАРТНЁР), json={**identity(client), "text": "Foreign"}
        ).status_code
        != 200
    )


def test_note_validation_is_pure_and_counter_never_reused():
    raw = {"domain": {"run_id": "run"}, "seq": 42, "findings": []}
    initial = copy.deepcopy(raw)
    new = revise_run(raw, "Inspection context", run_id="run")
    assert raw == initial
    assert new["seq"] == 43 and new["findings"][0]["n"] == 43
    for text in (" ", "a" * 1001):
        with pytest.raises(NoteRefused):
            revise_run(raw, text, run_id="run")
    with pytest.raises(NoteRefused):
        revise_run(raw, "x", run_id="old")
