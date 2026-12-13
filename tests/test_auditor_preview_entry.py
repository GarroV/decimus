"""One-use launch grants current-only preview, including the legacy dispatcher."""

# ruff: noqa: F811 — imported pytest fixture is injected by name

import time

from test_auditor_stand import stand  # noqa: F401 — synthetic stand fixture
from werkzeug.test import Client
from werkzeug.wrappers import Response

from src.domain.auditor_preview import issue_ticket

KEY = "synthetic-preview-key-32-characters-long"
HEADERS = {"X-Stand-Request": "1"}


def ticket(nonce="one", *, now=None, lang="en"):
    return issue_ticket(
        KEY, subject="hq-user", lang=lang, nonce=nonce, now=int(time.time()) if now is None else now
    )


def test_launch_no_password_one_use_and_current_scope(stand, monkeypatch):
    monkeypatch.setenv("WALK_PREVIEW_SECRET", KEY)
    client = Client(stand.application, Response)
    token = ticket()
    response = client.post("/preview/enter", json={"ticket": token}, headers=HEADERS)
    assert response.status_code == 200
    assert response.json["url"] == "/app/current?lang=en"
    assert client.get("/api/current/catalogue").status_code == 200
    for path in ("/api/processes/catalogue", "/processes", "/legacy/processes/tg/walk"):
        assert client.get(path).status_code == 403
    assert (
        Client(stand.application, Response)
        .post("/preview/enter", json={"ticket": token}, headers=HEADERS)
        .status_code
        == 403
    )


def test_invalid_ticket_does_not_open_catalogue(stand, monkeypatch):
    monkeypatch.setenv("WALK_PREVIEW_SECRET", KEY)
    client = Client(stand.application, Response)
    for value in ("bad", ticket(now=int(time.time()) - 61)):
        assert (
            client.post("/preview/enter", json={"ticket": value}, headers=HEADERS).status_code
            == 403
        )
    assert client.post("/preview/enter", json={"ticket": ticket()}).status_code == 403
    assert client.get("/api/current/catalogue").status_code == 401


def test_preview_expiry_and_reentry_preserve_own_sid(stand, monkeypatch):
    monkeypatch.setenv("WALK_PREVIEW_SECRET", KEY)
    client = stand.app.test_client()
    assert (
        client.post("/preview/enter", json={"ticket": ticket()}, headers=HEADERS).status_code == 200
    )
    with client.session_transaction() as session:
        old_sid = session["sid"]
        session["preview_until"] = 1
    assert client.get("/api/current/catalogue").status_code == 401
    assert (
        client.post("/preview/enter", json={"ticket": ticket("two")}, headers=HEADERS).status_code
        == 200
    )
    with client.session_transaction() as session:
        assert session["sid"] == old_sid
