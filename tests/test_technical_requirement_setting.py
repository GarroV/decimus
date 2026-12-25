# ruff: noqa: F811
"""Live project override preserves pinned content and never rewrites an active visit."""

from datetime import UTC, datetime

import pytest
from test_methodology_technical_editor import save, store  # noqa: F401
from test_technical_checks import mark, technical_env  # noqa: F401
from web_harness import СВОЙ, войти, подменить_двери, собрать

from src.db import service_settings
from src.db.errors import DbError
from src.domain import get_state
from src.domain import technical_requirement as flag
from src.domain.config import check_environment
from src.domain.engine import state_file
from src.domain.technical import TechnicalRefused, assert_complete, public_payload
from src.settings_read import BooleanSetting, SettingsUnavailable

PATH = "/admin/important/requirement"


def setting(enabled):
    now = datetime.now(UTC)
    return BooleanSetting(enabled, now, "operator", now)


def test_pause_and_resume_existing_visit_without_changing_answers(technical_env, monkeypatch):
    values = {"saved": None}
    monkeypatch.setattr(flag, "read_boolean", lambda key: values["saved"])
    mark(status="ok")
    before = state_file(77, check_environment()).read_bytes()
    version = get_state(77).checklist_version
    assert public_payload(77, "ru")["required_pending"] > 0
    values["saved"] = setting(False)
    data = public_payload(77, "ru")
    assert data["enabled"] and data["checked"] == 1
    assert data["required_pending"] == 0
    assert all(not check["required"] for check in data["checks"])
    assert_complete(77)
    from src.db.technical import assert_ready

    assert_ready(None, "synthetic-optional", "HQ")
    assert state_file(77, check_environment()).read_bytes() == before
    assert get_state(77).checklist_version == version
    values["saved"] = setting(True)
    with pytest.raises(TechnicalRefused):
        assert_complete(77)
    assert state_file(77, check_environment()).read_bytes() == before


def test_saved_choice_wins_over_emergency_environment_and_scope_is_fresh(monkeypatch):
    monkeypatch.setenv("TECHNICAL_COMPLETION_REQUIRED", "0")
    values = {"enabled": True, "calls": 0}

    def read(key):
        assert key == flag.KEY
        values["calls"] += 1
        return setting(values["enabled"])

    monkeypatch.setattr(flag, "read_boolean", read)
    token = flag.begin()
    try:
        assert flag.state().enabled
        values["enabled"] = False
        assert flag.state().enabled and values["calls"] == 1
    finally:
        flag.end(token)
    assert not flag.state().enabled and values["calls"] == 2


def test_failed_read_never_silently_disables_requirement(monkeypatch):
    def unavailable(key):
        raise SettingsUnavailable("synthetic")

    monkeypatch.setattr(flag, "read_boolean", unavailable)
    assert flag.state().enabled and not flag.state().known


def test_hq_admin_setting_and_constructor_panel(store, monkeypatch):
    save(store)
    writes = []
    monkeypatch.setattr(flag, "read_boolean", lambda key: setting(False))
    monkeypatch.setattr(
        service_settings,
        "set_technical_completion",
        lambda enabled, *, actor: writes.append((enabled, actor)),
    )
    подменить_двери(monkeypatch, tenant="HQ", role="admin")
    with собрать(tenant="HQ").test_client() as client:
        войти(client)
        page = client.get("/admin?panel=important&lang=ru")
        assert page.status_code == 200
        assert 'id="important-project-requirement"' in page.text
        for enabled in ("0", "1"):
            response = client.post(PATH, data={"enabled": enabled}, headers={"Origin": СВОЙ})
            assert response.status_code == 303
        assert (
            client.post(
                PATH, data={"enabled": "0"}, headers={"Origin": "https://foreign.invalid"}
            ).status_code
            == 403
        )
        assert (
            client.post(PATH, data={"enabled": "bad"}, headers={"Origin": СВОЙ}).status_code == 400
        )
    assert writes == [(False, "director"), (True, "director")]


@pytest.mark.parametrize(
    ("tenant", "role"), [("HQ", "developer"), ("HQ", "guest"), ("GE", "admin")]
)
def test_only_hq_service_administrator_can_change(monkeypatch, tenant, role):
    подменить_двери(monkeypatch, tenant=tenant, role=role)
    with собрать(tenant=tenant).test_client() as client:
        войти(client)
        assert client.post(PATH, data={"enabled": "0"}, headers={"Origin": СВОЙ}).status_code == 403


def test_write_failure_is_not_reported_as_success(monkeypatch):
    def broken(*args, **kwargs):
        raise DbError("synthetic")

    monkeypatch.setattr(service_settings, "set_technical_completion", broken)
    подменить_двери(monkeypatch, tenant="HQ", role="admin")
    with собрать(tenant="HQ").test_client() as client:
        войти(client)
        assert client.post(PATH, data={"enabled": "0"}, headers={"Origin": СВОЙ}).status_code == 503


def test_project_switch_browser(store, monkeypatch, tmp_path):
    """Real setting form + save handler, with only the persistence boundary replaced."""
    from urllib.parse import urlsplit

    from conftest import chromium_executable
    from playwright.sync_api import sync_playwright

    save(store)
    values = {"enabled": False}
    monkeypatch.setattr(flag, "read_boolean", lambda key: setting(values["enabled"]))
    monkeypatch.setattr(
        service_settings,
        "set_technical_completion",
        lambda enabled, *, actor: values.update(enabled=enabled),
    )
    подменить_двери(monkeypatch, tenant="HQ", role="admin")
    app = собрать(tenant="HQ")
    client = app.test_client()
    войти(client)
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=chromium_executable(p.chromium.executable_path), headless=True
        )
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))

        def bridge(route):
            request = route.request
            url = urlsplit(request.url)
            response = client.open(
                url.path + ("?" + url.query if url.query else ""),
                method=request.method,
                data=request.post_data_buffer,
                headers={"Content-Type": request.headers.get("content-type", ""), "Origin": СВОЙ},
            )
            if response.status_code in (301, 302, 303):
                response = client.get(response.headers["Location"])
            headers = {
                key: value
                for key, value in response.headers.items()
                if key.lower() not in {"content-length", "set-cookie"}
            }
            route.fulfill(status=response.status_code, body=response.data, headers=headers)

        page.route("https://requirement.test/**", bridge)
        page.goto("https://requirement.test/admin?panel=important&lang=ru")
        control = page.locator("#important-project-requirement")
        assert control.input_value() == "0"
        control.select_option("1")
        with page.expect_navigation(wait_until="load"):
            page.locator('form[action$="/admin/important/requirement"] button').click()
        page.goto("https://requirement.test/admin?panel=important&lang=ru")
        assert values["enabled"] is True and control.input_value() == "1"
        control.select_option("0")
        with page.expect_navigation(wait_until="load"):
            page.locator('form[action$="/admin/important/requirement"] button').click()
        page.goto("https://requirement.test/admin?panel=important&lang=ru")
        assert values["enabled"] is False and control.input_value() == "0"
        page.screenshot(path=str(tmp_path / "important-setting-1280.png"))
        page.set_viewport_size({"width": 390, "height": 844})
        page.screenshot(path=str(tmp_path / "important-setting-390.png"))
        assert errors == []
        browser.close()
