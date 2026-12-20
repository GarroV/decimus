"""Ключи пространств: настоящий vault и изоляция расхода под ролью приложения."""

import base64
import os
from datetime import UTC, datetime

import psycopg
import pytest
from conftest import requires_db
from db_harness import завести_пространства

from src.db import model_key, model_usage, secret_crypto, service_keys, space_limits
from src.db.errors import AccessError
from src.db.web_access import authenticate, create_account, open_session
from src.domain.model_usage import ModelCall

pytestmark = requires_db
_RECORD = model_usage.record


@pytest.fixture
def store(pg_dsn, db_env, monkeypatch):
    monkeypatch.setenv("DATABASE_ADMIN_URL", pg_dsn)
    monkeypatch.setenv(secret_crypto.SECRETS_KEY_VAR, base64.b64encode(os.urandom(32)).decode())
    monkeypatch.setattr(service_keys, "_cache", {})
    monkeypatch.setattr(service_keys, "_failed", set())
    завести_пространства(pg_dsn, "HQ", "RS", "GE")
    return pg_dsn


def test_vault_funding_and_removal_are_atomic(store):
    model_key.save("HQ", "hq-secret-1111", by="hq")
    with pytest.raises(AccessError):
        model_key.effective("RS")
    model_key.allow_hq("RS", True, by="hq")
    assert model_key.effective("RS").owner == "hq"
    model_key.save("RS", "partner-secret-2222", by="partner")
    assert not model_key.access("RS").hq_allowed
    assert model_key.effective("RS").owner == "space"
    with psycopg.connect(store) as c:
        row = c.execute(
            "select row(s.*)::text from vault.secrets s where name='model_key.RS'"
        ).fetchone()[0]
    assert "partner-secret" not in row
    old = model_key.snapshot("RS")
    model_key.save("RS", "new-secret-3333", by="partner")
    model_key.note_probe("RS", "rejected", old.at)
    assert model_key.access("RS").probe_state == "ok"
    model_key.remove("RS", by="partner")
    with pytest.raises(AccessError):
        model_key.effective("RS")
    model_key.allow_hq("RS", True, by="hq")
    assert model_key.effective("RS").owner == "hq"


def test_corrupt_own_ciphertext_does_not_fall_back(store):
    model_key.save("HQ", "hq-secret-1111", by="hq")
    model_key.save("RS", "own-secret-2222", by="partner")
    model_key.allow_hq("RS", True, by="hq")
    with psycopg.connect(store) as c:
        c.execute(
            "update vault.secrets set ciphertext=decode(repeat('00',40),'hex') "
            "where name='model_key.RS'"
        )
    service_keys._forget("model_key.RS")
    with pytest.raises(AccessError):
        model_key.effective("RS")
    with pytest.raises(AccessError):
        model_key.effective("RS")


def test_usage_session_isolation_and_hq_cap_excludes_own_key(store):
    tokens = {}
    for tenant in ("RS", "GE", "HQ"):
        login = "admin-" + tenant
        create_account(login, tenant=tenant, password="test-password-long-1207", role="admin")
        account = authenticate(login, "test-password-long-1207")
        tokens[tenant] = open_session(account, ip="198.51.100.1", user_agent="test").token
    for tenant, owner, n in [("RS", "space", 111), ("RS", "hq", 222), ("GE", "space", 444)]:
        _RECORD(
            ModelCall(
                kind="translate",
                model="gpt-6-luna",
                ok=True,
                tenant=tenant,
                key_owner=owner,
                input_tokens=n,
                output_tokens=1,
            )
        )
    rows = model_usage.read(tokens["RS"])
    assert sum(r.input_tokens for r in rows if r.dim == "day") == 333
    assert {r.key for r in rows if r.dim == "key_owner"} == {"space", "hq"}
    assert model_usage.read(tokens["RS"], tenant="GE") == ()
    assert sum(r.input_tokens for r in model_usage.read(tokens["HQ"]) if r.dim == "day") == 777
    spend = space_limits.month_spend("RS", datetime(2026, 1, 1, tzinfo=UTC))
    assert sum(r.input_tokens for r in spend) == 222


def test_expiry_applies_without_background_job_and_own_key_clears_it(store):
    from datetime import timedelta

    today = datetime.now(UTC).date()
    model_key.save("HQ", "hq-test-1111", by="hq")
    past = today - timedelta(days=1)
    change = model_key.allow_hq("RS", True, by="hq", until=past)
    assert not change.before and change.after_until == past
    assert model_key.access("RS").expired
    with pytest.raises(AccessError):
        model_key.effective("RS")
    change = model_key.allow_hq("RS", True, by="hq", until=today)
    assert change.before and change.before_until == past
    assert model_key.effective("RS").owner == "hq"
    model_key.save("RS", "own-test-2222", by="partner")
    assert not model_key.access("RS").hq_allowed
    assert model_key.access("RS").hq_until is None
