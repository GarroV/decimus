"""Separate, scoped technical history; proofreading has no checkpoint editor."""

from dataclasses import replace
from datetime import date
from types import SimpleNamespace

import pytest

from src.db import directory, queries
from src.db.errors import DbError
from src.web import technical_condition
from tests.test_technical_reports import detail, snapshot
from tests.web_harness import войти, подменить_двери, собрать


@pytest.fixture
def client(monkeypatch):
    подменить_двери(monkeypatch, tenant="HQ")
    unit = directory.Unit("unit-1", "Test-1", None, (), "RS", "Belgrade")
    monkeypatch.setattr(directory, "list_units", lambda **kw: [unit])
    previous = detail(None)
    current = detail(snapshot("ok"))
    current = replace(
        current,
        inspection=replace(
            current.inspection,
            id="22222222-1111-1111-1111-111111111111",
            inspection_date=date(2026, 12, 1),
        ),
    )
    monkeypatch.setattr(
        queries, "list_inspections", lambda **kw: [current.inspection, previous.inspection]
    )
    monkeypatch.setattr(
        queries,
        "get_inspection",
        lambda ident, **kw: current if ident == current.inspection.id else previous,
    )
    web = собрать(tenant="HQ").test_client()
    войти(web)
    return web


def test_separate_history_has_menu_and_dash_without_review_forms(client):
    response = client.get("/inspections/technical?unit=unit-1&lang=ru")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "sidenav__checks" in html
    assert "Холодильники" in html and "Осмотры по зонам" in html
    assert "technical-state--ok" in html
    assert "technical-state--absent" in html
    assert 'aria-hidden="true">—</span>' in html
    assert "Не применимо" not in html and "Проверено 0 из" not in html
    assert "Подтвердить ответ" not in html and 'name="confirmed"' not in html


def test_choose_unit_before_loading_data(client, monkeypatch):
    monkeypatch.setattr(
        technical_condition, "unit_context", lambda *a, **kw: pytest.fail("No unit chosen")
    )
    assert client.get("/inspections/technical").status_code == 200
    assert client.get("/inspections/technical?unit=outside-reach").status_code == 404


def test_database_failure_is_visible(client, monkeypatch):
    def fail(**kw):
        raise DbError("offline")

    monkeypatch.setattr(directory, "list_units", fail)
    response = client.get("/inspections/technical")
    assert response.status_code == 503
    assert "Не удалось загрузить" in response.get_data(as_text=True)


def test_cooling_uses_only_refrigeration_records_and_selected_zone(monkeypatch):
    original = detail(snapshot("pending"))
    findings = tuple(
        SimpleNamespace(code=code, zone=zone)
        for code, zone in (
            ("INF10", "fridge"),
            ("INF09", "fridge"),
            ("INF10", "dining"),
        )
    )
    current = replace(original, findings=findings)
    monkeypatch.setattr(queries, "list_inspections", lambda **kw: [current.inspection])
    monkeypatch.setattr(queries, "get_inspection", lambda *a, **kw: current)
    from src.db.reach import Reach

    result = technical_condition.unit_context(
        SimpleNamespace(name="Test-1"), lang="ru", reach=Reach("HQ", None, None), zone="fridge"
    )
    assert len(result["cooling"]) == 1
    assert result["cooling"][0]["finding"].zone == "fridge"
    assert result["matrix"]["rows"][0]["cells"][0]["status"] == "pending"
