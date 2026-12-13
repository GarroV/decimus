"""Telegram update routes use live web bindings and preserve account receipts."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from flask import Flask

from src.db.bot_links import Binding
from src.db.errors import AccessError
from src.web import product_updates, walk, walk_updates
from src.web.walk_auth import INIT_DATA_HEADER, WalkSettings

OWN = "22222222-2222-2222-2222-222222222222"
RELEASE = "process-2026-2026-12-14"
HEADER = {INIT_DATA_HEADER: "signed", "Origin": "http://localhost"}


@pytest.fixture
def setup(monkeypatch):
    app = Flask(__name__)
    conf = WalkSettings(bot_token="synthetic-token", preview_chat=None)
    walk_updates.install(app, conf, "en")
    monkeypatch.setattr(walk, "identify", lambda *args, **kwargs: 123)
    monkeypatch.setattr(
        walk_updates.bot_links,
        "resolve",
        lambda who: Binding(who, OWN, "user", "HQ", datetime.now(UTC), "developer"),
    )
    monkeypatch.setattr(walk_updates.walk_settings, "chosen_lang", lambda who: "en")
    calls = []
    monkeypatch.setattr(
        product_updates,
        "own_list",
        lambda account, lang: (
            calls.append((account.id, lang))
            or (
                product_updates.UpdateView(
                    RELEASE, date(2026, 12, 14), "Update", "Summary", "Details", True
                ),
            )
        ),
    )
    monkeypatch.setattr(
        product_updates,
        "own_read",
        lambda account, release: calls.append((account.id, release)) or True,
    )
    return app.test_client(), calls


def test_live_binding_selects_account_and_signed_routes(setup):
    client, calls = setup
    response = client.post(walk_updates.LIST_PATH, headers=HEADER)
    assert response.status_code == 200
    assert response.json["unread"] == 1
    assert response.json["items"][0]["detail"] == "Details"
    assert calls == [(OWN, "en")]
    response = client.post(
        walk_updates.READ_PATH, headers=HEADER, json={"release_id": RELEASE, "user_id": "foreign"}
    )
    assert response.json == {"ok": True}
    assert calls[-1] == (OWN, RELEASE)


def test_missing_or_revoked_binding_never_creates_account(setup, monkeypatch):
    client, calls = setup
    monkeypatch.setattr(walk_updates.bot_links, "resolve", lambda who: None)
    assert client.post(walk_updates.LIST_PATH, headers=HEADER).json == {
        "items": [],
        "unread": 0,
        "unavailable": False,
    }
    assert (
        client.post(
            walk_updates.READ_PATH, headers=HEADER, json={"release_id": RELEASE}
        ).status_code
        == 403
    )
    assert calls == []


def test_no_signature_and_foreign_origin_cannot_read(setup):
    client, calls = setup
    assert client.post(walk_updates.LIST_PATH).status_code == 401
    assert (
        client.post(
            walk_updates.READ_PATH,
            headers={**HEADER, "Origin": "https://foreign.invalid"},
            json={"release_id": RELEASE},
        ).status_code
        == 403
    )
    assert calls == []


def test_database_failure_keeps_list_usable_and_read_retryable(setup, monkeypatch):
    client, _ = setup

    def fail(*args):
        raise AccessError("test refusal")

    monkeypatch.setattr(walk_updates.bot_links, "resolve", fail)
    response = client.post(walk_updates.LIST_PATH, headers=HEADER)
    assert response.status_code == 200 and response.json["unavailable"]
    assert (
        client.post(
            walk_updates.READ_PATH, headers=HEADER, json={"release_id": RELEASE}
        ).status_code
        == 503
    )


def test_identity_refusal_propagates_without_receipts(setup, monkeypatch):
    client, calls = setup
    # Use real Flask Response for identify's conventional refusal tuple.
    from flask import jsonify

    def refused(*args, **kwargs):
        return jsonify(error="unauthorized"), 401

    monkeypatch.setattr(walk, "identify", refused)
    assert client.post(walk_updates.LIST_PATH, headers=HEADER).status_code == 401
    assert calls == []
