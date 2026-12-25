# ruff: noqa: F811
"""Visit comments are editable on review, without exposing scored-record fields."""

from dataclasses import replace
from datetime import UTC, datetime

import pytest
from test_web_acceptance import ORIGIN, _приёмка, админ, стенд  # noqa: F401
from test_web_app import карточка, шапка

from src.db.errors import DbError, ReviseError
from src.domain.inspection_notes import NoteRefused
from src.web import inspection_notes, inspections

ID = "11111111-1111-1111-1111-111111111111"


@админ
@pytest.mark.parametrize("panel", [False, True])
def test_comment_form_exists_without_any_previous_notes(стенд, monkeypatch, panel):
    _приёмка(monkeypatch)
    monkeypatch.setattr(inspection_notes.store, "save", lambda *a, **kw: "new-note")
    path = f"/inspections/{ID}"
    response = стенд.get(path)
    assert response.status_code == 200
    assert "Комментарий к проверке" in response.text
    assert 'name="text"' in response.text
    assert f"/inspections/{ID}/notes" in response.text
    if panel:
        response = стенд.post(
            path + "/notes",
            data={"text": "Допуск пришлось ожидать"},
            headers={**ORIGIN, "X-Panel": "1"},
        )
        assert "<html" not in response.text


@админ
def test_save_passes_only_note_text_and_authenticated_editor(стенд, monkeypatch):
    _приёмка(monkeypatch)
    calls = []
    monkeypatch.setattr(
        inspection_notes.store, "save", lambda *args, **kw: calls.append((args, kw))
    )
    response = стенд.post(
        f"/inspections/{ID}/notes",
        data={"text": "Долго ожидали доступа", "level": "D3", "zone": "fake", "tenant": "GE"},
        headers=ORIGIN,
    )
    assert response.status_code == 303
    assert response.headers["Location"].endswith("#inspection-notes")
    [(_, fields)] = calls
    assert fields["text"] == "Долго ожидали доступа"
    assert fields["tenant"] != "GE"
    assert fields["editor"].role == "admin"
    assert "level" not in fields and "zone" not in fields


@админ
@pytest.mark.parametrize("reason", [NoteRefused("conflict"), DbError("private db error")])
def test_failed_save_retains_entered_text(стенд, monkeypatch, reason):
    _приёмка(monkeypatch)

    def fail(*args, **kwargs):
        raise reason

    monkeypatch.setattr(inspection_notes.store, "save", fail)
    response = стенд.post(
        f"/inspections/{ID}/notes",
        data={"text": "Мой несохранённый комментарий"},
        headers=ORIGIN,
    )
    assert response.status_code == 200
    assert "Мой несохранённый комментарий</textarea>" in response.text
    assert "private db error" not in response.text


@админ
@pytest.mark.parametrize("pending", [True, False])
def test_existing_general_note_is_shown_once_and_editing_depends_on_review(
    стенд, monkeypatch, pending
):
    _приёмка(monkeypatch, ждёт=pending)
    # Правка — в окне 72 часа после завершения (review_window): ждущая — свежая.
    свежая = {"pushed_at": datetime.now(UTC).isoformat()} if pending else {}
    detail = карточка(шапка(on_review=pending, **свежая))
    note = replace(detail.findings[0], code="NOTE", level="R", text="Обстоятельства визита")
    monkeypatch.setattr(
        inspections, "load_card", lambda *a, **kw: replace(detail, findings=(note,))
    )
    response = стенд.get(f"/inspections/{ID}")
    assert response.status_code == 200
    # Its display and editable textarea are separate; no duplicate in Information.
    assert response.text.count('data-visit-note="f1"') == 1
    assert ("Изменить комментарий" in response.text) is pending


@админ
def test_foreign_origin_cannot_write(стенд, monkeypatch):
    _приёмка(monkeypatch)
    calls = []
    monkeypatch.setattr(inspection_notes.store, "save", lambda *a, **kw: calls.append(kw))
    response = стенд.post(
        f"/inspections/{ID}/notes",
        data={"text": "text"},
        headers={"Origin": "https://foreign.invalid"},
    )
    assert response.status_code == 403
    assert calls == []


@админ
def test_acceptance_while_typing_preserves_unsaved_text_read_only(стенд, monkeypatch):
    _приёмка(monkeypatch)

    def accept_first(*args, **kwargs):
        _приёмка(monkeypatch, ждёт=False)
        raise ReviseError("Already accepted", code="revise_accepted")

    monkeypatch.setattr(inspection_notes.store, "save", accept_first)
    response = стенд.post(
        f"/inspections/{ID}/notes",
        data={"text": "Сохранить для копирования"},
        headers=ORIGIN,
    )
    assert response.status_code == 200
    assert 'id="unsaved-visit-note"' in response.text
    assert "Сохранить для копирования</textarea>" in response.text
    assert 'action="/inspections/' + ID + "/notes" not in response.text
