"""Only HQ can opt into the new UI; the classic UI remains the default."""

# ruff: noqa: F811 — imported pytest fixture is injected by name

import pytest
from test_web_walk import подписать
from test_web_walk_app import (  # noqa: F401 — fixture and existing signed Telegram harness
    АУДИТОР,
    КОНТРОЛЬ,
    ПАРТНЁР,
    ПОСТОРОННИЙ,
    _действие,
    _клиент,
    база,
)

from src.domain.auditor_preview import issue_ticket, verify_ticket
from src.web import walk

KEY = "synthetic-preview-key-32-characters-long"


@pytest.mark.parametrize("who", [АУДИТОР, КОНТРОЛЬ])
def test_launch_includes_hq_roles(база, monkeypatch, who):
    monkeypatch.setenv("WALK_PREVIEW_SECRET", KEY)
    client = _клиент(monkeypatch)
    response = _действие(client, who, op="preview")
    assert response.status_code == 200
    assert response.json["url"].startswith("/tg/walk/visual/app/current?")
    assert "ticket" not in response.json["url"]
    assert "no-store" in response.headers["Cache-Control"]


@pytest.mark.parametrize("who", [ПОСТОРОННИЙ, ПАРТНЁР])
def test_unbound_has_no_button_or_ticket(база, monkeypatch, who):
    monkeypatch.setenv("WALK_PREVIEW_SECRET", KEY)
    client = _клиент(monkeypatch)
    assert _действие(client, who, op="preview").status_code == 403
    from src.web.walk_preview import visible

    assert not visible(who)


def test_revocation_is_checked_again_on_click(база, monkeypatch):
    monkeypatch.setenv("WALK_PREVIEW_SECRET", KEY)
    client = _клиент(monkeypatch)
    from src.web.walk_preview import visible

    assert visible(АУДИТОР)
    del база.учётки[АУДИТОР]
    assert _действие(client, АУДИТОР, op="preview").status_code == 403
    assert client.post("/tg/walk/app", json={"op": "preview"}).status_code == 401


def test_control_only_sees_preview_and_cannot_start_or_write(база, monkeypatch):
    monkeypatch.setenv("WALK_NEW_UI_PREVIEW_ENABLED", "1")
    monkeypatch.setenv("WALK_PREVIEW_SECRET", KEY)
    client = _клиент(monkeypatch)
    response = client.post(walk.DATA_PATH, data=подписать(КОНТРОЛЬ), content_type="text/plain")
    assert response.status_code == 200
    assert response.json["state"] == "none"
    assert response.json["app"]["sections"] == []
    assert response.json["app"]["preview"] is True
    assert _действие(client, КОНТРОЛЬ, op="lang", lang="en").status_code == 403
    from src.web.walk_auth import INIT_DATA_HEADER

    assert (
        client.post(
            "/tg/walk/start",
            json={"op": "options"},
            headers={INIT_DATA_HEADER: подписать(КОНТРОЛЬ)},
        ).status_code
        == 403
    )
    assert not база.язык


def test_tickets_expire_and_tampering_is_rejected():
    token = issue_ticket(KEY, subject="user", lang="en", nonce="nonce", now=100)
    assert verify_ticket(KEY, token, now=160)["sub"] == "user"
    for bad, now in [(token, 161), (token, 90), (token + "x", 100), ("bad", 100)]:
        with pytest.raises(ValueError):
            verify_ticket(KEY, bad, now=now)


def test_revoked_binding_cannot_use_legacy_invitation(база, monkeypatch):
    from src.db.bot_links import Standing
    from src.web import walk_access
    from src.web.walk_preview import access_for

    monkeypatch.setattr(walk_access.bot_links, "standing", lambda _who: Standing(None, True))
    monkeypatch.setattr(
        walk_access, "_roster", lambda: type("Roster", (), {"knows": lambda self, who: True})()
    )
    assert access_for(АУДИТОР) is None


def test_existing_legacy_app_user_gets_new_interface(monkeypatch):
    from src.db.bot_links import NEVER_BOUND
    from src.web import walk_access
    from src.web.walk_preview import access_for

    monkeypatch.setattr(walk_access.bot_links, "standing", lambda _who: NEVER_BOUND)
    monkeypatch.setattr(
        walk_access, "_roster", lambda: type("Roster", (), {"knows": lambda self, who: True})()
    )
    assert access_for(АУДИТОР).subject == f"telegram:{АУДИТОР}"


def test_partner_keeps_classic_access_but_new_api_is_closed(база, monkeypatch):
    from src.web.walk_auth import INIT_DATA_HEADER

    monkeypatch.setenv("WALK_NEW_UI_ENABLED", "0")
    client = _клиент(monkeypatch)
    response = client.post(walk.DATA_PATH, data=подписать(ПАРТНЁР), content_type="text/plain")
    assert response.status_code == 200
    assert response.json["app"]["preview"] is False
    assert response.json["app"]["preview_default"] is False
    for method, action in [("get", "state"), ("get", "options"), ("post", "start")]:
        response = getattr(client, method)(
            "/tg/walk/visual/api/current/" + action,
            headers={INIT_DATA_HEADER: подписать(ПАРТНЁР)},
            **({"json": {}} if method == "post" else {}),
        )
        assert response.status_code == 403


def test_hq_button_does_not_enable_automatic_entry(база, monkeypatch):
    monkeypatch.setenv("WALK_NEW_UI_ENABLED", "0")
    client = _клиент(monkeypatch)
    response = client.post(walk.DATA_PATH, data=подписать(АУДИТОР), content_type="text/plain")
    assert response.status_code == 200
    assert response.json["app"]["preview"] is True
    assert response.json["app"]["preview_default"] is False
    assert _действие(client, АУДИТОР, op="preview").status_code == 200
    monkeypatch.setenv("WALK_NEW_UI_PREVIEW_ENABLED", "0")
    assert _действие(client, АУДИТОР, op="preview").status_code == 503
