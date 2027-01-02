"""Срок пилота и доступность ИИ без расшифровки секретов."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from src.db import model_connections, model_key, service_keys
from src.db.errors import AccessError
from src.domain.model_usage import usage_scope
from src.recognize import availability, config
from src.recognize.errors import SpaceModelUnavailable


@pytest.fixture(autouse=True)
def legacy_policy(monkeypatch):
    monkeypatch.setattr(model_connections, "rows", lambda tenant: None)


def test_end_date_is_inclusive_and_warning_starts_seven_days_before():
    today = datetime.now(UTC).date()
    assert model_key.Access(True, hq_until=today).active_hq
    assert model_key.Access(True, hq_until=today).ending_soon
    assert model_key.Access(True, hq_until=today + timedelta(days=7)).ending_soon
    assert not model_key.Access(True, hq_until=today + timedelta(days=8)).ending_soon
    assert model_key.Access(True, hq_until=today - timedelta(days=1)).expired
    assert not model_key.Access(True, hq_until=today - timedelta(days=1)).active_hq
    assert model_key.Access(True).active_hq
    assert not model_key.Access(False, hq_until=today).active_hq


def test_expired_pilot_refuses_before_using_hq_key(monkeypatch):
    monkeypatch.setattr(model_key, "snapshot", lambda *a, **kw: None)
    monkeypatch.setattr(
        model_key,
        "access",
        lambda t: model_key.Access(True, hq_until=datetime.now(UTC).date() - timedelta(days=1)),
    )
    monkeypatch.setattr(model_key, "stored_key", lambda: pytest.fail("HQ key read after expiry"))
    with pytest.raises(AccessError):
        model_key.effective("RS")
    with usage_scope(tenant="RS"), pytest.raises(SpaceModelUnavailable):
        config.load_recognize_settings()


def test_own_key_survives_expired_pilot_without_hq_fallback(monkeypatch):
    monkeypatch.setattr(
        model_key, "snapshot", lambda *a, **kw: SimpleNamespace(value="own-key", provider="openai")
    )
    monkeypatch.setattr(model_key, "access", lambda t: pytest.fail("pilot used for own key"))
    assert model_key.effective("RS").owner == "space"


def test_no_funding_disables_ui_without_reading_secret(monkeypatch):
    monkeypatch.setattr(service_keys, "status", lambda name: None)
    monkeypatch.setattr(
        service_keys, "stored", lambda *a, **kw: pytest.fail("secret decrypted for UI")
    )
    monkeypatch.setattr(model_key, "access", lambda t: model_key.Access(False))
    assert not availability.for_space("RS").available
    assert availability.for_space("RS").reason == "required"


def test_own_key_availability_is_versioned(monkeypatch):
    stamp = datetime.now(UTC)
    monkeypatch.setattr(
        service_keys, "status", lambda name: SimpleNamespace(set_at=stamp, provider="openai")
    )
    monkeypatch.setattr(
        model_key,
        "access",
        lambda t: model_key.Access(False, probe_state="rejected", checked_key_version=stamp),
    )
    assert not availability.for_space("RS").available
    monkeypatch.setattr(
        model_key,
        "access",
        lambda t: model_key.Access(
            False, probe_state="rejected", checked_key_version=stamp - timedelta(seconds=1)
        ),
    )
    assert availability.for_space("RS").available


def test_prepared_hq_key_is_refused_after_revocation(monkeypatch):
    from dataclasses import replace

    from src.recognize import client

    settings = replace(
        config.load_recognize_settings({"OPENAI_API_KEY": "fixture"}), bound_tenant="RS"
    )
    monkeypatch.setattr(model_key, "access", lambda t: model_key.Access(False))
    monkeypatch.setattr(
        client, "_new_client", lambda s: pytest.fail("paid request after revocation")
    )
    with usage_scope(tenant="RS"), pytest.raises(SpaceModelUnavailable):
        client.ask_model(
            kind="translate", instructions="", question="", schema={}, photo=None, settings=settings
        )
