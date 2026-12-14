"""Miniapp update routes retain signed proxy and origin boundaries."""

import pytest
from flask import Flask, Response

from src.web import walk_auth, walk_proxy


@pytest.mark.parametrize("path", [walk_auth.UPDATES_PATH, walk_auth.UPDATES_READ_PATH])
def test_update_proxy_is_registered_and_refuses_foreign_origin(path, monkeypatch) -> None:
    app = Flask(__name__)
    calls = []

    def forward(*_args):
        calls.append(True)
        return Response("{}", content_type="application/json")

    monkeypatch.setattr(walk_proxy, "forward", forward)
    walk_proxy.install(app, upstream="http://walk:8269", ui_lang="en")
    client = app.test_client()
    assert client.post(path, headers={"Origin": "https://foreign.invalid"}).status_code == 403
    assert calls == []
    assert client.post(path, headers={"Origin": "http://localhost"}).status_code == 200
    assert calls == [True]
    assert walk_auth.UPDATES_ENDPOINT in walk_auth.ENDPOINTS
    assert walk_auth.UPDATES_READ_ENDPOINT in walk_auth.ENDPOINTS
