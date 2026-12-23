"""Explicit own-session transitions and observed stages, without real Google calls."""

from types import SimpleNamespace

import pytest
from flask import Flask
from test_web_calendar_connect import база, вернуться, начать, обмен, ук  # noqa: F401
from web_harness import СВОЙ, войти, подменить_двери, собрать

from src.db import calendar_notice, calendar_store
from src.db.errors import DbError
from src.web import auth, calendar_tracking


@pytest.fixture
def entries(monkeypatch):
    calls = []
    monkeypatch.setattr(calendar_notice, "record", lambda token, stage: calls.append(stage))
    return calls


def page(monkeypatch, role="developer", tenant="HQ"):
    подменить_двери(monkeypatch, role=role, tenant=tenant)
    client = собрать(tenant="HQ").test_client()
    войти(client)
    return client


def test_explicit_own_settings_post_no_get_prefetch(monkeypatch, entries):
    client = page(monkeypatch)
    assert client.get("/settings/calendar-notice").status_code in {302, 405}
    assert entries == []
    result = client.post("/settings/calendar-notice", headers={"Origin": СВОЙ})
    assert result.status_code == 303 and result.location.endswith("/settings?tile=google#calendar")
    assert entries == ["settings"]
    for extra in [{"user_id": "other"}, {"next": "https://evil.example"}]:
        assert (
            client.post(
                "/settings/calendar-notice", data=extra, headers={"Origin": СВОЙ}
            ).status_code
            == 400
        )
    assert entries == ["settings"]


@pytest.mark.parametrize("role,tenant", [("developer", "RS"), ("auditor", "HQ"), ("admin", "RS")])
def test_notice_transition_scope(monkeypatch, entries, role, tenant):
    client = page(monkeypatch, role, tenant)
    assert client.post("/settings/calendar-notice", headers={"Origin": СВОЙ}).status_code == 403
    assert entries == []


def test_unknown_grant_is_not_missing(monkeypatch, entries):
    monkeypatch.setattr(
        auth, "current_account", lambda: SimpleNamespace(id="self", tenant="HQ", role="developer")
    )

    def unavailable(*a):
        raise DbError("unavailable")

    monkeypatch.setattr(calendar_store, "grant_of", unavailable)
    app = Flask(__name__)
    app.extensions[auth.GOOGLE_ENABLED_KEY] = True
    with app.test_request_context():
        assert not calendar_tracking.missing()
    assert entries == []


def test_issued_only_for_successful_html_response(monkeypatch, entries):
    app = Flask(__name__)
    calendar_tracking.install(app)
    monkeypatch.setattr(
        auth, "current_account", lambda: SimpleNamespace(id="self", tenant="HQ", role="developer")
    )
    monkeypatch.setattr(auth, "current_session_token", lambda: "synthetic-session")
    monkeypatch.setattr(calendar_store, "grant_of", lambda user: None)
    app.extensions[auth.GOOGLE_ENABLED_KEY] = True

    @app.get("/")
    def home():
        assert calendar_tracking.missing()
        return "<html>notice</html>"

    assert app.test_client().get("/").status_code == 200
    assert entries == ["issued"]


def test_calendar_words_cover_product_languages():
    from src.web.texts import UI_LANGS
    from src.web.texts_calendar_tracking import TEXTS

    assert all(set(UI_LANGS) <= row.keys() for row in TEXTS.values())


@pytest.mark.parametrize("result", ["connected", "denied", "error"])
def test_synthetic_calendar_callback_stages(ук, обмен, база, entries, result):  # noqa: F811
    state, _ = начать(ук, обмен)
    assert entries == ["oauth_started"]
    if result == "error":
        обмен.сбой = True
    вернуться(ук, state, **({"error": "access_denied"} if result == "denied" else {}))
    assert entries == ["oauth_started", result]


def test_google_login_is_not_calendar_consent(monkeypatch, entries):
    import test_web_google_login as login

    exchange = login.Обмен()
    monkeypatch.setattr(auth, "exchange_code", exchange)
    for client in login.клиент.__wrapped__(monkeypatch):
        state = login.метка_захода(client)
        response = client.get(
            auth.GOOGLE_CALLBACK_PATH, query_string={"state": state, "code": "synthetic"}
        )
        assert response.status_code == 302
    assert entries == []


def test_admin_current_states_render_and_scope(monkeypatch):
    from datetime import UTC, datetime

    monkeypatch.setattr(
        calendar_notice,
        "statuses",
        lambda token: [
            {
                "person_id": "22222222-2222-2222-2222-222222222222",
                "person": "Synthetic Developer",
                "stage": "settings",
                "stage_at": datetime.now(UTC),
                "grant_state": "not_connected",
                "grant_at": None,
                "grant_reason": None,
            }
        ],
    )
    client = page(monkeypatch, "superadmin", "HQ")
    response = client.get("/administration?tab=journal&view=calendar")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Synthetic Developer" in html and "data-calendar-time" in html
    assert "Перешёл в настройки" in html and "Не подключено" in html
    for role, tenant in [("developer", "HQ"), ("admin", "RS")]:
        client = page(monkeypatch, role, tenant)
        assert client.get("/administration?tab=journal&view=calendar").status_code in {403, 404}
