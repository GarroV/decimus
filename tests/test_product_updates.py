"""Product flow: entry card, explicit account receipt, history and next release."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest
from test_web_notifications import КОГДА, СВОЙ, ЧУЖОЙ, Двойник
from web_harness import ТОКЕН, Учётка, войти, подменить_двери, собрать

from src.db import notifications as store
from src.db.errors import AccessError
from src.domain import product_updates as catalog
from src.domain.models import REPORT_LANGS
from src.web import auth
from src.web import product_updates as updates
from src.web.texts_notifications import NOTIFICATION_TEXTS

RELEASE = "process-2026-2026-12-14"
ORIGIN = {"Origin": "http://localhost"}


@pytest.fixture
def table(monkeypatch):
    table = Двойник()
    table.ensure_calls = []

    def ensure(user, tenant, ids):
        table.ensure_calls.append((user, tenant))
        rows = table.строки.setdefault(user, [])
        for release_id in ids:
            if not any(row.params.get("release_id") == release_id for row in rows):
                rows.append(
                    store.Notification(
                        len(rows) + 1,
                        "product_update",
                        f"/settings/updates#{release_id}",
                        {"release_id": release_id},
                        КОГДА,
                        None,
                    )
                )

    def read(user, release_id):
        return bool(table._отметить(user, lambda row: row.params.get("release_id") == release_id))

    monkeypatch.setenv(catalog.PUBLISHED_VAR, RELEASE)
    for name in ("unread_count", "list_for", "mark_read", "mark_read_by_link", "mark_all_read"):
        monkeypatch.setattr(store, name, getattr(table, name))
    monkeypatch.setattr(store, "ensure_product_updates", ensure)
    monkeypatch.setattr(store, "product_updates_for", lambda user: table.list_for(user))
    monkeypatch.setattr(store, "mark_product_update_read", read)
    monkeypatch.setattr(updates, "_available_codes", lambda account: frozenset({"process-2026"}))
    return table


@pytest.fixture
def client(monkeypatch, table):
    подменить_двери(monkeypatch, tenant="HQ", role="admin")
    app = собрать(tenant="HQ")
    with app.test_client() as client:
        assert войти(client).status_code == 302
        monkeypatch.setattr(
            auth,
            "resolve_session",
            lambda token: Учётка(tenant="HQ", role="admin") if token == ТОКЕН else None,
        )
        yield client


def test_login_reload_explicit_read_history_and_new_session(client, table):
    for _ in range(2):
        response = client.get("/settings")
        assert response.status_code == 200
        assert f'data-product-update="{RELEASE}"' in response.text
        assert "Действующий чек-лист не переключён" in response.text
    # Opening the history or bell never implicitly acknowledges a release.
    assert "Отметить прочитанным" in client.get("/settings/updates").text
    assert table.строки[СВОЙ][0].is_unread
    assert "data-read-url=" not in client.get("/settings/notifications").text
    assert client.post(f"/settings/updates/{RELEASE}/read", headers=ORIGIN).status_code == 303
    assert f'data-product-update="{RELEASE}"' not in client.get("/settings").text
    assert "Прочитано" in client.get("/settings/updates").text
    # A fresh signed-in session uses the same persistent account receipt.
    assert client.post("/logout", headers=ORIGIN).status_code == 302
    assert войти(client).status_code == 302
    assert f'data-product-update="{RELEASE}"' not in client.get("/settings").text
    assert len(table.строки[СВОЙ]) == 1


def test_next_release_gets_new_card(client, table, monkeypatch):
    client.get("/settings")
    client.post(f"/settings/updates/{RELEASE}/read", headers=ORIGIN)
    next_release = replace(catalog.catalog()[0], id="next-release", date="2026-12-15")
    monkeypatch.setattr(catalog, "catalog", lambda: (next_release,))
    monkeypatch.setenv(catalog.PUBLISHED_VAR, "next-release")
    assert 'data-product-update="next-release"' in client.get("/settings").text
    assert len(table.строки[СВОЙ]) == 2
    assert not table.строки[СВОЙ][0].is_unread


@pytest.mark.parametrize(
    ("lang", "title"),
    [("ru", "Новый чек-лист включён"), ("en", "The new checklist is active")],
)
def test_activated_checklist_notice_replaces_old_card_and_keeps_receipts(
    client, table, monkeypatch, lang, title
):
    client.get("/settings")
    client.post(f"/settings/updates/{RELEASE}/read", headers=ORIGIN)
    release_id = "checklist-ru-en-2026-12-14"
    monkeypatch.setenv(catalog.PUBLISHED_VAR, release_id)

    response = client.get(f"/settings?lang={lang}")
    assert response.status_code == 200
    assert f'data-product-update="{release_id}"' in response.text
    assert f'data-product-update="{RELEASE}"' not in response.text
    assert title in response.text
    assert "пока не включён" not in response.text
    assert "has not been activated yet" not in response.text
    receipts = {row.params["release_id"]: row for row in table.строки[СВОЙ]}
    assert set(receipts) == {RELEASE, release_id}
    assert not receipts[RELEASE].is_unread
    assert receipts[release_id].is_unread

    assert client.post(f"/settings/updates/{release_id}/read", headers=ORIGIN).status_code == 303
    assert f'data-product-update="{release_id}"' not in client.get("/settings").text
    history = client.get(f"/settings/updates?lang={lang}")
    assert title in history.text
    assert tuple(row.id for row in catalog.published()) == (release_id,)


def test_only_own_receipt_and_origin(client, table):
    table.строки[ЧУЖОЙ] = [
        store.Notification(
            99, "product_update", "/settings/updates", {"release_id": RELEASE}, КОГДА, None
        )
    ]
    client.get(f"/settings?user_id={ЧУЖОЙ}")
    assert client.post(
        f"/settings/updates/{RELEASE}/read", headers={"Origin": "https://foreign.invalid"}
    ).status_code in (400, 403)
    assert table.строки[СВОЙ][0].is_unread
    client.post(f"/settings/updates/{RELEASE}/read", headers=ORIGIN, data={"user_id": ЧУЖОЙ})
    assert table.строки[ЧУЖОЙ][0].is_unread
    assert not table.строки[СВОЙ][0].is_unread


def test_db_failure_keeps_page_and_explicit_read_returns_503(client, monkeypatch):
    def fail(*args):
        raise AccessError("test database refusal")

    monkeypatch.setattr(store, "ensure_product_updates", fail)
    assert client.get("/settings").status_code == 200
    assert "Не удалось загрузить обновления" in client.get("/settings/updates").text
    monkeypatch.setattr(store, "mark_product_update_read", fail)
    assert client.post(f"/settings/updates/{RELEASE}/read", headers=ORIGIN).status_code == 503


def test_publishing_is_explicit_and_new_account_receives_current_release(table, monkeypatch):
    account = Учётка(tenant="HQ", role="admin")
    monkeypatch.delenv(catalog.PUBLISHED_VAR)
    assert updates.own_list(account) == ()
    assert table.ensure_calls == []
    monkeypatch.setenv(catalog.PUBLISHED_VAR, RELEASE)
    account.id = ЧУЖОЙ
    assert updates.own_list(account)[0].unread
    assert table.строки[СВОЙ] == []


def test_peek_neither_issues_nor_reads_receipts(table):
    account = Учётка(tenant="HQ", role="admin")
    account.is_peeking = True
    assert updates.own_list(account) == ()
    assert updates.own_read(account, RELEASE) is False
    assert table.ensure_calls == []


def test_details_use_real_methodology_availability_and_conduct_permission(table, monkeypatch):
    # Exercise the actual access adapter, rather than the fixture override.
    monkeypatch.undo()
    monkeypatch.setattr(updates, "load_settings", lambda: SimpleNamespace())
    monkeypatch.setattr(
        updates.bot_checklists,
        "available",
        lambda settings, tenant: [SimpleNamespace(code="process-2026")],
    )
    assert updates._available_codes(Учётка(tenant="HQ", role="developer")) == frozenset(
        {"process-2026"}
    )
    assert updates._available_codes(Учётка(tenant="HQ", role="guest")) == frozenset()
    # Tenant-aware availability comes from the same existing adapter as audit start.
    monkeypatch.setattr(updates.bot_checklists, "available", lambda settings, tenant: [])
    assert updates._available_codes(Учётка(tenant="HQ", role="developer")) == frozenset()


def test_generic_detail_for_unavailable_methodology(client, monkeypatch):
    monkeypatch.setattr(updates, "_available_codes", lambda account: frozenset())
    text = client.get("/settings/updates").text
    assert "история обновлений доступна в настройках" in text
    assert "Находки одного пункта" not in text
    assert "/admin/checklist" not in text


def test_catalog_languages_and_english_fallback():
    for release in catalog.catalog():
        assert "en" in release.texts
        assert set(release.texts) <= set(REPORT_LANGS)
        keys = set(release.texts["en"])
        for texts in release.texts.values():
            assert set(texts) == keys
            assert all(texts.values())
        for lang in REPORT_LANGS:
            for key in keys:
                expected = release.texts.get(lang, release.texts["en"])[key]
                assert release.text(key, lang) == expected
        assert release.text("detail", "unknown") == release.text("detail", "en")
    for key, entry in NOTIFICATION_TEXTS.items():
        if key.startswith("updates.") or key == "notif.product_update":
            assert set(entry) == set(REPORT_LANGS)
            assert all(entry.values())
    assert updates.update_text("history", "unknown") == "Update history"


def test_process_scoring_card_is_prepared_without_publishing(monkeypatch):
    release_id = "process-scoring-2026-12-14"
    release = next(row for row in catalog.catalog() if row.id == release_id)
    assert release.checklist == "bizdev"
    assert release.date == "2026-12-14"
    assert sum(row.id == release_id for row in catalog.catalog()) == 1
    for lang in REPORT_LANGS:
        assert release.text("detail", lang)
    monkeypatch.delenv(catalog.PUBLISHED_VAR, raising=False)
    assert catalog.published() == ()
    monkeypatch.setenv(catalog.PUBLISHED_VAR, RELEASE)
    assert tuple(row.id for row in catalog.published()) == (RELEASE,)
    assert release_id not in {row.id for row in catalog.published()}
