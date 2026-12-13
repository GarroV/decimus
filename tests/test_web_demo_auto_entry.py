"""An open preview enters only a seeded demo account; the default app stays closed."""

from unittest.mock import Mock

import pytest
from test_web_demo_entry import _app
from web_harness import СЕКРЕТ, Учётка, подменить_двери

from src.web import auth, demo_entry
from src.web.config import load_settings
from src.web.errors import WebConfigError


@pytest.mark.parametrize(
    "path,target",
    [
        ("/quality?variant=compare&country=GE", "/quality?variant=compare&country=GE"),
        ("/login", "/quality"),
        ("/demo", "/quality"),
        ("/", "/quality"),
    ],
)
def test_fresh_preview_link_opens_a_session_without_a_form(monkeypatch, path, target):
    doors = подменить_двери(monkeypatch, tenant="HQ", role="admin")
    monkeypatch.setattr(
        demo_entry, "find_by_login", lambda login: Учётка(login=login, tenant="HQ", role="admin")
    )
    monkeypatch.setattr(demo_entry, "open_session", lambda account, **_: auth.open_session(account))
    response = _app(demo=True, demo_auto_role="admin").test_client().get(path)
    assert response.status_code == 302
    assert response.headers["Location"] == target
    assert doors["open"] == ["demo-admin"]
    assert "Set-Cookie" in response.headers


def test_no_auto_entry_outside_demo_or_on_post(monkeypatch):
    spy = Mock()
    monkeypatch.setattr(demo_entry, "open_session", spy)
    _app(demo=False, demo_auto_role="admin").test_client().get("/quality")
    _app(demo=True, demo_auto_role="admin").test_client().post("/quality")
    spy.assert_not_called()


@pytest.mark.parametrize(
    "env",
    [
        {"WEB_DEMO_AUTO_ROLE": "admin"},
        {"WEB_DEMO": "1", "WEB_DEMO_AUTO_ROLE": "unknown"},
    ],
)
def test_auto_role_config_fails_closed(env):
    with pytest.raises(WebConfigError, match="WEB_DEMO_AUTO_ROLE"):
        load_settings(env | {"WEB_TENANT": "HQ", "WEB_SECRET_KEY": СЕКРЕТ})
