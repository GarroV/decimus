"""The shared page settings adapter is fresh per request and absent from write requests."""

from datetime import UTC, datetime

import pytest
from flask import Flask

from src.db import service_settings
from src.domain.features import action_plans_enabled
from src.settings_read import BooleanSetting, SettingsUnavailable
from src.web.app import _install_request_memo


def test_shared_reader_once_per_page_and_next_page_sees_change(monkeypatch):
    reads = []
    enabled = [False]

    def read(key):
        reads.append(key)
        return BooleanSetting(enabled[0], None, "test", datetime.now(UTC))

    monkeypatch.setattr(service_settings, "read_boolean", read)
    app = Flask(__name__)
    _install_request_memo(app)

    @app.get("/page")
    def page():
        return str((action_plans_enabled(), action_plans_enabled()))

    with app.test_client() as client:
        assert client.get("/page").text == "(False, False)"
        enabled[0] = True
        assert client.get("/page").text == "(True, True)"
    assert reads == ["action_plans_enabled", "action_plans_enabled"]


def test_shared_reader_failure_is_closed_and_does_not_poison_the_next_page(monkeypatch):
    reads = []

    def read(key):
        reads.append(key)
        raise SettingsUnavailable("unavailable")

    monkeypatch.setattr(service_settings, "read_boolean", read)
    monkeypatch.setenv("ACTION_PLANS_ENABLED", "1")
    app = Flask(__name__)
    _install_request_memo(app)

    @app.get("/page")
    def page():
        return str((action_plans_enabled(), action_plans_enabled()))

    with app.test_client() as client:
        assert client.get("/page").text == "(False, False)"
        assert client.get("/page").text == "(False, False)"
    assert len(reads) == 2


def test_write_request_does_not_install_shared_read_adapter(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("ACTION_PLANS_ENABLED", "1")
    monkeypatch.setattr(
        service_settings, "read_boolean", lambda _: pytest.fail("Read adapter on POST")
    )
    app = Flask(__name__)
    _install_request_memo(app)

    @app.post("/write")
    def write():
        return str(action_plans_enabled())

    with app.test_client() as client:
        assert client.post("/write").text == "True"
