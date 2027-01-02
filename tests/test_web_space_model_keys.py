"""Маршрут подключения ключа: границы пространства, step-up и отказ записи."""

from types import SimpleNamespace

import pytest
from web_harness import СВОЙ, войти, подменить_двери, собрать

from src.db import model_connections, model_key, spaces, web_throttle
from src.recognize.errors import ModelKeyRejected
from src.web import reauth, space_model_keys


@pytest.fixture
def screen(monkeypatch):
    calls = []
    monkeypatch.setattr(model_connections, "rows", lambda tenant: None)
    monkeypatch.setattr(spaces, "space_exists", lambda t: True)
    monkeypatch.setattr(reauth, "require_fresh", lambda *a, **k: None)
    monkeypatch.setattr(
        web_throttle, "admit_service_key_action", lambda **k: SimpleNamespace(admitted=True)
    )
    monkeypatch.setattr(web_throttle, "note_service_key_ok", lambda **k: None)
    monkeypatch.setattr(space_model_keys, "_answer", lambda tenant, key, status=200: (key, status))
    monkeypatch.setattr(space_model_keys, "verify_key", lambda key: calls.append(("verify", key)))
    monkeypatch.setattr(
        model_key, "save", lambda tenant, value, **kw: calls.append(("save", tenant, value))
    )
    monkeypatch.setattr(model_key, "remove", lambda tenant, **kw: calls.append(("delete", tenant)))
    monkeypatch.setattr(
        model_key,
        "allow_hq",
        lambda tenant, allowed, **kw: calls.append(("funding", tenant, allowed)),
    )

    def login(tenant, role):
        подменить_двери(monkeypatch, tenant=tenant, role=role)
        client = собрать(tenant="HQ").test_client()
        войти(client)
        return client

    return login, calls


def test_partner_saves_only_own_space_and_no_value_echo(screen):
    login, calls = screen
    client = login("RS", "admin")
    key = "sk-partner-private-4444"
    result = client.post(
        "/users/spaces/model-key/save",
        data={"code": "RS", "provider": "openai", "secret_api_key": key},
        headers={"Origin": СВОЙ},
    )
    assert result.status_code == 200
    assert key not in result.get_data(as_text=True)
    assert calls == [("verify", key), ("save", "RS", key)]
    calls.clear()
    assert (
        client.post(
            "/users/spaces/model-key/save",
            data={"code": "GE", "secret_api_key": key},
            headers={"Origin": СВОЙ},
        ).status_code
        == 403
    )
    assert calls == []


def test_independent_connection_save_is_scoped_and_never_echoes_secret(screen, monkeypatch):
    login, calls = screen
    monkeypatch.setattr(model_connections, "save", lambda tenant, **kw: calls.append((tenant, kw)))
    client = login("RS", "admin")
    body = {
        "code": "RS",
        "provider": "anthropic",
        "label": "Anthropic #2",
        "priority": "200",
        "enabled": "1",
        "secret_api_key": "sk-synthetic-private-4444",
    }
    response = client.post(
        "/users/spaces/model-key/connection-save", data=body, headers={"Origin": СВОЙ}
    )
    assert response.status_code == 200
    assert body["secret_api_key"] not in response.get_data(as_text=True)
    assert calls[0][0] == "RS"
    assert calls[0][1]["provider"] == "anthropic"
    assert calls[0][1]["priority"] == 200
    calls.clear()
    body["code"] = "GE"
    assert (
        client.post(
            "/users/spaces/model-key/connection-save", data=body, headers={"Origin": СВОЙ}
        ).status_code
        == 403
    )
    assert calls == []
    assert (
        client.post(
            "/users/spaces/model-key/funding",
            data={"code": "RS", "allowed": "1"},
            headers={"Origin": СВОЙ},
        ).status_code
        == 403
    )
    assert calls == []


@pytest.mark.parametrize("tenant,role", [("RS", "auditor"), ("HQ", "admin"), ("HQ", "developer")])
def test_other_roles_cannot_change_keys(screen, tenant, role):
    login, calls = screen
    client = login(tenant, role)
    response = client.post(
        "/users/spaces/model-key/delete", data={"code": tenant}, headers={"Origin": СВОЙ}
    )
    assert response.status_code in (403, 404)
    assert calls == []


def test_main_admin_can_grant_hq_funding(screen):
    login, calls = screen
    client = login("HQ", "superadmin")
    response = client.post(
        "/users/spaces/model-key/funding",
        data={"code": "RS", "allowed": "1"},
        headers={"Origin": СВОЙ},
    )
    assert response.status_code == 200
    assert calls == [("funding", "RS", True)]


def test_rejected_key_is_not_saved(screen, monkeypatch):
    login, calls = screen
    client = login("RS", "admin")

    def reject(key):
        raise ModelKeyRejected("rejected")

    monkeypatch.setattr(space_model_keys, "verify_key", reject)
    response = client.post(
        "/users/spaces/model-key/save",
        data={"code": "RS", "provider": "openai", "secret_api_key": "sk-rejected-1111"},
        headers={"Origin": СВОЙ},
    )
    assert response.status_code == 400
    assert calls == []


def test_stale_session_returns_to_space_without_saving(screen, monkeypatch):
    login, calls = screen
    client = login("RS", "admin")
    monkeypatch.setattr(reauth, "require_fresh", lambda back, **kw: ("confirm", 303))
    response = client.post(
        "/users/spaces/model-key/save",
        data={"code": "RS", "provider": "openai", "secret_api_key": "sk-private-1111"},
        headers={"Origin": СВОЙ},
    )
    assert response.status_code == 303
    assert calls == []
    assert (
        reauth.safe_back("/administration?tab=spaces&space=RS")
        == "/administration?tab=spaces&space=RS"
    )


def test_foreign_origin_cannot_change_key(screen):
    login, calls = screen
    client = login("RS", "admin")
    response = client.post(
        "/users/spaces/model-key/delete",
        data={"code": "RS"},
        headers={"Origin": "https://foreign.example"},
    )
    assert response.status_code == 403
    assert calls == []


def test_second_factor_required_before_key_verification(screen, monkeypatch):
    from src.web import auth

    login, calls = screen
    client = login("RS", "admin")
    original = auth.current_account

    def without_factor():
        account = original()
        if account:
            account.has_second_factor = False
        return account

    monkeypatch.setattr(auth, "current_account", without_factor)
    response = client.post(
        "/users/spaces/model-key/save",
        data={"code": "RS", "provider": "openai", "secret_api_key": "sk-private-1111"},
        headers={"Origin": СВОЙ},
    )
    assert response.status_code == 403
    assert calls == []


def test_invalid_pilot_date_is_not_saved(screen):
    login, calls = screen
    client = login("HQ", "superadmin")
    response = client.post(
        "/users/spaces/model-key/funding",
        data={"code": "RS", "allowed": "1", "until": "not-a-date"},
        headers={"Origin": СВОЙ},
    )
    assert response.status_code == 400
    assert calls == []


def test_enrolled_admin_returns_to_own_space_after_second_step(screen, monkeypatch):
    from src.web import auth

    login, calls = screen
    client = login("RS", "admin")
    original = auth.current_account

    def unproven():
        account = original()
        if account:
            account.has_second_factor = True
            account.passed_second_step = False
        return account

    monkeypatch.setattr(auth, "current_account", unproven)
    response = client.post(
        "/users/spaces/model-key/save",
        data={"code": "RS", "provider": "openai", "secret_api_key": "synthetic-key"},
        headers={"Origin": СВОЙ},
    )
    assert response.status_code == 302
    assert "/settings/security?next=" in response.location
    assert "space_code%3DRS" in response.location
    assert calls == []


def test_public_demo_never_checks_or_saves_provider_credentials(screen, monkeypatch):
    _, calls = screen
    подменить_двери(monkeypatch, tenant="RS", role="admin")
    client = собрать(tenant="HQ", demo=True).test_client()
    войти(client)
    response = client.post(
        "/users/spaces/model-key/save",
        data={"code": "RS", "provider": "openai", "secret_api_key": "synthetic-demo-key"},
        headers={"Origin": СВОЙ},
    )
    assert response.status_code == 403
    assert calls == []
