"""Photo corrections from the matrix: multipart, permissions and failed-write cleanup."""

import io
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from PIL import Image

from src.db import queries
from src.db import technical_photos as store
from src.web import technical_photos as web
from tests.test_technical_reports import detail, snapshot
from tests.web_harness import СВОЙ, войти, подменить_двери, собрать

IDENT = "22222222-1111-1111-1111-111111111111"
ORIGINAL = "33333333-1111-1111-1111-111111111111"
URL = f"/inspections/{IDENT}/technical-photos/TC01/dining?lang=en"


class Storage:
    def __init__(self):
        self.objects = {}
        self.deleted = []

    def put(self, key, data, **kwargs):
        self.objects[key] = data
        return "s3://synthetic/" + key

    def delete(self, key):
        self.deleted.append(key)
        self.objects.pop(key, None)


@pytest.fixture
def setup(monkeypatch):
    подменить_двери(monkeypatch, tenant="HQ", role="admin")
    state = snapshot("recorded")
    state["checks"][0]["recorded_at"] = datetime.now(UTC).isoformat()
    card = replace(detail(state), inspection=replace(detail(state).inspection, id=IDENT))
    original = {"id": ORIGINAL, "source": "original"}
    view = dict(
        detail=card,
        point=state["checks"][0],
        original=[original],
        versions=[],
        current={"version": 0, "photos": [original]},
        initial=datetime.now(UTC),
        deadline=datetime.now(UTC) + timedelta(hours=72),
        within_window=True,
    )
    monkeypatch.setattr(web, "context", lambda *args: view)
    monkeypatch.setattr(queries, "get_inspection", lambda *args, **kwargs: card)
    storage = Storage()
    monkeypatch.setattr(web, "load_storage_settings", lambda: None)
    monkeypatch.setattr(web, "S3PhotoStorage", lambda *args, **kwargs: storage)
    calls = []
    monkeypatch.setattr(store, "append", lambda *args, **kwargs: calls.append(kwargs))
    client = собрать(tenant="HQ").test_client()
    войти(client)
    return client, view, storage, calls


def image():
    data = io.BytesIO()
    Image.new("RGB", (80, 60), "orange").save(data, "JPEG")
    data.seek(0)
    return data


def test_add_and_replace_preserve_the_previous_selection(setup):
    client, view, storage, calls = setup
    response = client.get(URL)
    assert response.status_code == 200
    assert "Save photos" in response.text and "72 hours" in response.text
    response = client.post(
        URL,
        data={"version": "0", "keep": ORIGINAL, "confirmed": "1", "photos": (image(), "new.jpg")},
        headers={"Origin": СВОЙ},
    )
    assert response.status_code == 303
    assert len(calls[0]["photos"]) == 2 and len(storage.objects) == 1
    assert calls[0]["before"] == view["current"]["photos"]
    assert calls[0]["editor"].role == "admin"
    response = client.post(
        URL,
        data={"version": "0", "confirmed": "1", "photos": (image(), "replacement.jpg")},
        headers={"Origin": СВОЙ},
    )
    assert response.status_code == 303
    assert len(calls[1]["photos"]) == 1 and calls[1]["photos"][0]["source"] == "edit"


def test_expired_window_refused_before_upload_and_form_is_hidden(setup):
    client, view, storage, calls = setup
    view["within_window"] = False
    assert "Save photos" not in client.get(URL).text
    response = client.post(
        URL, data={"version": "0", "photos": (image(), "new.jpg")}, headers={"Origin": СВОЙ}
    )
    assert response.status_code == 409 and not storage.objects and not calls


@pytest.mark.parametrize(
    "data",
    [
        {"version": "1", "keep": ORIGINAL, "confirmed": "1"},
        {"version": "0", "keep": "foreign-photo", "confirmed": "1"},
        {"version": "0", "confirmed": "1"},
    ],
)
def test_stale_foreign_and_empty_selections_do_not_write(setup, data):
    client, _, storage, calls = setup
    assert client.post(URL, data=data, headers={"Origin": СВОЙ}).status_code in (400, 409)
    assert not storage.objects and not calls


def test_storage_cleanup_after_database_deadline_or_conflict(setup, monkeypatch):
    client, _, storage, _ = setup

    def refuse(*args, **kwargs):
        raise store.PhotoEditRefused("closed")

    monkeypatch.setattr(store, "append", refuse)
    response = client.post(
        URL,
        data={"version": "0", "confirmed": "1", "photos": (image(), "new.jpg")},
        headers={"Origin": СВОЙ},
    )
    assert response.status_code == 409
    assert not storage.objects and len(storage.deleted) == 1


def test_foreign_origin_refused_without_processing(setup):
    client, _, storage, calls = setup
    assert client.post(URL, headers={"Origin": "https://foreign.example"}).status_code == 403
    assert not storage.objects and not calls


def test_readonly_role_has_history_but_cannot_post(setup, monkeypatch):
    from src.web import auth
    from tests.web_harness import Учётка

    client, _, storage, calls = setup
    monkeypatch.setattr(auth, "resolve_session", lambda token: Учётка(tenant="HQ", role="guest"))
    response = client.get(URL)
    assert response.status_code == 200 and "Save photos" not in response.text
    assert (
        client.post(
            URL, data={"version": "0", "keep": ORIGINAL, "confirmed": "1"}, headers={"Origin": СВОЙ}
        ).status_code
        == 403
    )
    assert not storage.objects and not calls
