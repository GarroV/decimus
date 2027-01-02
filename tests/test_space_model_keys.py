"""Выбор плательщика, отсутствие запасного ключа и отказ до платного запроса."""

from dataclasses import replace
from types import SimpleNamespace

import pytest
from openai import OpenAIError

from src.db import model_connections, model_key, service_keys
from src.db.errors import AccessError
from src.domain.model_usage import KINDS, usage_scope
from src.recognize import client, config, spend_cap, transcribe
from src.recognize.errors import ModelScopeMissing, SpaceModelUnavailable


@pytest.fixture(autouse=True)
def legacy_connections(monkeypatch):
    monkeypatch.setattr(model_connections, "rows", lambda tenant: None)


def test_explicit_hq_access_and_own_key_priority(monkeypatch):
    monkeypatch.setattr(model_key, "stored_key", lambda: "hq-secret")
    monkeypatch.setattr(service_keys, "stored", lambda *a, **k: None)
    monkeypatch.setattr(model_key, "snapshot", lambda *a: None)
    monkeypatch.setattr(model_key, "access", lambda t: model_key.Access(False))
    assert model_key.effective("HQ").owner == "hq"
    with pytest.raises(AccessError):
        model_key.effective("RS")
    monkeypatch.setattr(model_key, "access", lambda t: model_key.Access(True))
    assert model_key.effective("RS").value == "hq-secret"
    monkeypatch.setattr(
        model_key, "snapshot", lambda *a: SimpleNamespace(value="partner-secret", provider="openai")
    )
    assert model_key.effective("RS") == model_key.Credential("partner-secret", "space")


def test_failed_own_key_read_never_uses_hq(monkeypatch):
    def broken(*a, **k):
        raise AccessError("unreadable")

    monkeypatch.setattr(model_key, "snapshot", broken)
    monkeypatch.setattr(model_key, "stored_key", lambda: pytest.fail("HQ fallback"))
    with pytest.raises(AccessError):
        model_key.effective("RS")


@pytest.mark.parametrize("kind", KINDS)
def test_every_paid_text_kind_requires_space_before_network(monkeypatch, kind):
    monkeypatch.setattr(client, "_new_client", lambda *a: pytest.fail("network"))
    cfg = config.load_recognize_settings({"OPENAI_API_KEY": "test"})
    with pytest.raises(ModelScopeMissing):
        client.ask_model(
            kind=kind, instructions="", question="", schema={}, photo=None, settings=cfg
        )


def test_audio_requires_space_before_reencoding(monkeypatch):
    monkeypatch.setattr(transcribe, "_reencode", lambda *a: pytest.fail("reencoding"))
    cfg = config.load_recognize_settings({"OPENAI_API_KEY": "test"})
    with pytest.raises(ModelScopeMissing):
        transcribe.transcribe(b"audio", settings=cfg)


def test_own_key_has_no_hq_budget(monkeypatch):
    with usage_scope(tenant="RS"):
        spend_cap.ensure_within_cap(key_owner="space", read=lambda t: pytest.fail("HQ cap"))
    with pytest.raises(ModelScopeMissing):
        spend_cap.ensure_within_cap(key_owner="space")


def test_own_provider_failure_never_retries_hq(monkeypatch):
    seen = []

    def refuse(**kw):
        seen.append(kw)
        raise OpenAIError("provider error")

    monkeypatch.setattr(
        client, "_new_client", lambda cfg: SimpleNamespace(responses=SimpleNamespace(create=refuse))
    )
    monkeypatch.setattr(model_key, "note_failure", lambda *a: None)
    cfg = replace(
        config.load_recognize_settings({"OPENAI_API_KEY": "own-secret"}), key_owner="space"
    )
    with usage_scope(tenant="RS"), pytest.raises(SpaceModelUnavailable):
        client.ask_model(
            kind="translate", instructions="", question="", schema={}, photo=None, settings=cfg
        )
    assert len(seen) == 1
    assert "own-secret" not in repr(cfg)


def test_settings_resolve_trusted_scope(monkeypatch):
    seen = []

    def effective(tenant):
        seen.append(tenant)
        return model_key.Credential("own", "space")

    monkeypatch.setattr(model_key, "effective", effective)
    with usage_scope(tenant="RS"):
        cfg = config.load_recognize_settings()
    assert (seen, cfg.api_key, cfg.key_owner) == (["RS"], "own", "space")
