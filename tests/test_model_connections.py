"""Connection selection uses synthetic credentials and buffered responses, no network."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from src.db import model_connections, model_key
from src.db.errors import AccessError
from src.domain.model_usage import usage_scope
from src.recognize import config, failover
from src.recognize.errors import ModelLimitReached, ModelUnavailable, SpaceModelUnavailable


def row(n, provider="openai", **kw):
    return model_connections.Connection(
        str(n), provider, f"{provider} #{n}", n, True, "unchecked", "0000", None, 1, **kw
    )


@pytest.fixture
def setup(monkeypatch):
    rows = (row(1), row(2), row(3, "anthropic"))
    notes = []
    monkeypatch.setattr(model_connections, "rows", lambda tenant: rows)
    monkeypatch.setattr(
        model_connections,
        "credential",
        lambda tenant, identity: (
            "synthetic-" + identity,
            next(r for r in rows if r.id == identity),
        ),
    )
    monkeypatch.setattr(model_connections, "note", lambda *args: notes.append(args))
    cfg = replace(config.load_recognize_settings({}), connection_id="1", key_owner="space")
    return cfg, rows, notes


def refused(status=429, code=None):
    error = ModelUnavailable("Synthetic")
    error.status_code, error.code, error.retry_connection = status, code, True
    return error


def test_order_actual_identity_and_no_repeated_key(setup):
    cfg, _, notes = setup
    seen = []

    def invoke(settings, **kw):
        seen.append((settings.provider, failover.CONNECTION.get(), settings.api_key))
        if len(seen) < 3:
            raise refused(429, "insufficient_quota")
        return {"ok": True}

    with usage_scope(tenant="RS"):
        assert failover.run(invoke, cfg, {"photo": None}) == {"ok": True}
    assert [x[:2] for x in seen] == [("openai", "1"), ("openai", "2"), ("anthropic", "3")]
    assert [n[2:] for n in notes] == [("quota", 3600), ("quota", 3600), ("generation_ok",)]
    assert failover.CONNECTION.get() is None


def test_all_failures_and_cooldowns_remain_unavailable(setup, monkeypatch):
    cfg, rows, notes = setup
    rows = (
        replace(rows[0], enabled=False),
        replace(rows[1], cooldown_until=datetime.now(UTC) + timedelta(hours=1)),
        rows[2],
    )
    monkeypatch.setattr(model_connections, "rows", lambda _: rows)
    seen = []

    def invoke(settings, **kw):
        seen.append(settings.connection_id)
        raise refused(401)

    with usage_scope(tenant="RS"), pytest.raises(SpaceModelUnavailable):
        failover.run(invoke, cfg, {})
    assert seen == ["3"]
    assert notes[0][2:] == ("auth", 86400)


@pytest.mark.parametrize("error", [ModelUnavailable("invalid response"), ModelLimitReached()])
def test_completed_or_limited_request_never_repeated(setup, error):
    cfg, _, notes = setup
    seen = []

    def invoke(**kw):
        seen.append(1)
        raise error

    with usage_scope(tenant="RS"), pytest.raises(type(error)):
        failover.run(invoke, cfg, {})
    assert seen == [1]
    assert notes == []


def test_explicit_empty_policy_never_falls_back_to_hq_or_env(monkeypatch):
    monkeypatch.setattr(model_connections, "rows", lambda tenant: ())
    monkeypatch.setattr(model_key, "stored_key", lambda: pytest.fail("server fallback"))
    monkeypatch.setenv("OPENAI_API_KEY", "must-not-use")
    for tenant in ("RS", "HQ"):
        with pytest.raises(AccessError):
            model_key.effective(tenant)


def test_total_deadline_stops_next_attempt(setup, monkeypatch):
    cfg, _, _notes = setup
    clock = iter([0, 0, 91])
    monkeypatch.setattr(failover.time, "monotonic", lambda: next(clock))
    seen = []

    def invoke(settings, **kw):
        seen.append(settings.timeout)
        raise refused()

    with usage_scope(tenant="RS"), pytest.raises(SpaceModelUnavailable):
        failover.run(invoke, cfg, {})
    assert seen == [20]


def test_same_secret_in_two_connections_is_not_called_twice(setup, monkeypatch):
    cfg, rows, _notes = setup
    monkeypatch.setattr(
        model_connections,
        "credential",
        lambda tenant, identity: (
            "duplicate" if identity in {"1", "2"} else "other",
            next(r for r in rows if r.id == identity),
        ),
    )
    seen = []

    def invoke(settings, **kw):
        seen.append(settings.connection_id)
        raise refused()

    with usage_scope(tenant="RS"), pytest.raises(SpaceModelUnavailable):
        failover.run(invoke, cfg, {})
    assert seen == ["1", "3"]


@pytest.mark.parametrize("tenant", ["HQ", "RS"])
def test_unreadable_connection_policy_never_uses_legacy_key(monkeypatch, tenant):
    def unavailable(_tenant):
        raise AccessError("Connection storage unavailable")

    monkeypatch.setattr(model_connections, "rows", unavailable)
    monkeypatch.setattr(model_key, "stored_key", lambda: pytest.fail("legacy fallback"))
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-must-not-use")
    with pytest.raises(AccessError):
        model_key.effective(tenant)
    with usage_scope(tenant=tenant), pytest.raises(SpaceModelUnavailable):
        config.load_recognize_settings()
