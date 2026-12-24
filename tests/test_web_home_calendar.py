"""Personal calendar reminder on the HQ home page, including a lost grant."""

from __future__ import annotations

import pytest
from test_web_overview import снимок
from web_harness import войти, подменить_двери, собрать

from src.db import calendar_store
from src.db.errors import DbError
from src.web import auth
from src.web import overview as overview_data
from src.web.texts import t


@pytest.fixture
def calendar(monkeypatch):
    state = {"grant": None, "error": False, "reads": []}

    def grant_of(user_id):
        state["reads"].append(user_id)
        if state["error"]:
            raise DbError("unavailable")
        return state["grant"]

    monkeypatch.setattr(calendar_store, "grant_of", grant_of)
    monkeypatch.setattr(overview_data, "load", lambda **_: снимок())
    return state


def app_for(monkeypatch, *, role="developer", tenant="HQ", google=True):
    подменить_двери(monkeypatch, tenant=tenant, role=role)
    app = собрать(tenant="HQ")
    app.extensions[auth.GOOGLE_ENABLED_KEY] = google
    return app


@pytest.mark.parametrize("role", ["developer", "admin", "superadmin"])
@pytest.mark.parametrize("lang", ["ru", "en"])
def test_hq_home_reminds_each_requested_role(monkeypatch, calendar, role, lang):
    with app_for(monkeypatch, role=role).test_client() as client:
        assert войти(client).status_code == 302
        response = client.get(f"/overview?lang={lang}")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "data-calendar-reminder" in page
    assert t("home.calendar.title", lang) in page
    assert t("home.calendar.text", lang) in page
    assert f"/settings?tile=google&amp;lang={lang}#calendar" in page


@pytest.mark.parametrize(
    ("problem", "shown"),
    [(None, False), ("invalid_grant", True), ("secret_unreadable", True), ("http_503", False)],
)
def test_home_follows_current_calendar_access(monkeypatch, calendar, problem, shown):
    calendar["grant"] = calendar_store.Grant("person", "person@example.org", "scope", problem)
    with app_for(monkeypatch).test_client() as client:
        assert войти(client).status_code == 302
        page = client.get("/overview").get_data(as_text=True)
    assert ("data-calendar-reminder" in page) is shown


def test_connecting_calendar_removes_reminder_on_next_home_request(monkeypatch, calendar):
    with app_for(monkeypatch).test_client() as client:
        assert войти(client).status_code == 302
        assert "data-calendar-reminder" in client.get("/overview").get_data(as_text=True)
        calendar["grant"] = calendar_store.Grant("person", "person@example.org", "scope", None)
        assert "data-calendar-reminder" not in client.get("/overview").get_data(as_text=True)


@pytest.mark.parametrize(
    ("role", "tenant"),
    [("guest", "HQ"), ("control", "HQ"), ("osb", "HQ"), ("admin", "RS")],
)
def test_other_audiences_do_not_read_calendar(monkeypatch, calendar, role, tenant):
    app = app_for(monkeypatch, role=role, tenant=tenant)
    with app.test_client() as client:
        assert войти(client).status_code == 302
        client.get("/overview")
    assert calendar["reads"] == []


def test_database_failure_does_not_claim_calendar_is_missing(monkeypatch, calendar):
    calendar["error"] = True
    with app_for(monkeypatch).test_client() as client:
        assert войти(client).status_code == 302
        response = client.get("/overview")
    assert response.status_code == 200
    assert "data-calendar-reminder" not in response.get_data(as_text=True)


def test_without_google_configuration_no_dead_end_reminder(monkeypatch, calendar):
    with app_for(monkeypatch, google=False).test_client() as client:
        assert войти(client).status_code == 302
        page = client.get("/overview").get_data(as_text=True)
    assert "data-calendar-reminder" not in page
    assert calendar["reads"] == []
