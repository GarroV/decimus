"""Real isolated Postgres tests for release receipt identity and first-render races."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import psycopg
import pytest
from conftest import requires_db

from src.db import notifications as store
from src.db.web_access import password_hash

pytestmark = requires_db


@pytest.fixture
def users(pg_dsn, db_env):
    stored_password = password_hash("synthetic acceptance password")
    with psycopg.connect(pg_dsn) as conn:
        conn.execute(
            "insert into tenants (code) values ('HQ'), ('updates-test') on conflict do nothing"
        )
        users = []
        for login, disabled in (
            ("update-one", False),
            ("update-two", False),
            ("update-disabled", True),
        ):
            row = conn.execute(
                "insert into web_users (tenant_code, login, password_hash, role, disabled_at) "
                "values ('HQ', %s, %s, 'developer', "
                "case when %s then now() end) returning id::text",
                (login, stored_password, disabled),
            ).fetchone()
            users.append(row[0])
    return users


def test_first_render_race_issues_once_and_read_receipt_survives(users):
    user = users[0]
    barrier = Barrier(4)

    def ensure():
        barrier.wait(timeout=10)
        store.ensure_product_updates(user, "HQ", ["release-one"])

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: ensure(), range(4)))
    rows = store.product_updates_for(user)
    assert len(rows) == 1 and rows[0].is_unread
    assert store.mark_product_update_read(user, "release-one")
    store.ensure_product_updates(user, "HQ", ["release-one", "release-two"])
    by_id = {row.params["release_id"]: row for row in store.product_updates_for(user)}
    assert len(by_id) == 2
    assert not by_id["release-one"].is_unread
    assert by_id["release-two"].is_unread


def test_only_own_active_account_in_own_tenant_receives_and_reads(users):
    own, other, disabled = users
    store.ensure_product_updates(own, "HQ", ["release"])
    store.ensure_product_updates(other, "HQ", ["release"])
    store.ensure_product_updates(disabled, "HQ", ["release"])
    store.ensure_product_updates(own, "updates-test", ["wrong-tenant"])
    assert store.product_updates_for(disabled) == []
    assert len(store.product_updates_for(own)) == 1
    own_row = store.product_updates_for(own)[0]
    assert not store.mark_read(other, own_row.id)
    assert store.product_updates_for(own)[0].is_unread
    assert store.mark_product_update_read(other, "release")
    assert store.product_updates_for(own)[0].is_unread
    assert not store.product_updates_for(other)[0].is_unread
    # Existing event notification semantics remain available beside releases.
    with store._connected("test event") as conn, conn.cursor() as cur:
        store.notify(cur, [own], "rx_returned", "/actions", {"subject": "test", "by": "test"})
    assert {row.kind for row in store.list_for(own)} == {"product_update", "rx_returned"}
