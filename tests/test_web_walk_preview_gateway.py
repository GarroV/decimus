"""The mini-app transport checks HQ and never forwards Telegram credentials to the stand."""

# ruff: noqa: F811 — shared pytest fixture
import time
from types import SimpleNamespace

from test_web_walk import подписать
from test_web_walk_app import АУДИТОР, КОНТРОЛЬ, ПАРТНЁР, _клиент, база  # noqa: F401

from src.domain.auditor_preview import BRIDGE_AUDIENCE, BRIDGE_HEADER, verify_ticket
from src.web import walk_preview_gateway as gateway
from src.web.walk_auth import INIT_DATA_HEADER

KEY = "synthetic-preview-key-32-characters-long"


def test_transport_hides_credentials_and_supports_control(база, monkeypatch):
    monkeypatch.setenv("WALK_PREVIEW_SECRET", KEY)
    requests = []

    class Upstream:
        code = 200

        def __init__(self):
            self.headers = {
                "Content-Type": "application/json",
                "Set-Cookie": "private-upstream-session",
            }

        def read(self, _limit):
            return b'{"active":null,"history":[]}'

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

    def open_upstream(request, **_):
        requests.append(request)
        return Upstream()

    monkeypatch.setattr(gateway, "_OPENER", SimpleNamespace(open=open_upstream))
    client = _клиент(monkeypatch)
    for who in (АУДИТОР, КОНТРОЛЬ):
        response = client.get(
            "/tg/walk/visual/api/current/state", headers={INIT_DATA_HEADER: подписать(who)}
        )
        assert response.status_code == 200
        assert "Set-Cookie" not in response.headers
        outgoing = {k.lower(): v for k, v in requests[-1].header_items()}
        assert INIT_DATA_HEADER.lower() not in outgoing
        claims = verify_ticket(
            KEY, outgoing[BRIDGE_HEADER.lower()], now=int(time.time()), audience=BRIDGE_AUDIENCE
        )
        assert claims["sub"] == f"u-{who}"
    assert client.get("/tg/walk/visual/api/current/state").status_code == 401
    assert (
        client.get(
            "/tg/walk/visual/api/current/state", headers={INIT_DATA_HEADER: подписать(ПАРТНЁР)}
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/tg/walk/visual/api/processes/state", headers={INIT_DATA_HEADER: подписать(АУДИТОР)}
        ).status_code
        == 403
    )
    assert len(requests) == 2


def test_admin_proxy_preserves_inline_paths_methods_and_auth(monkeypatch):
    from flask import Flask, Response, request

    from src.web import walk_proxy

    seen = []

    def forward(_target, _lang):
        seen.append((request.method, request.path, request.headers.get(INIT_DATA_HEADER)))
        return Response(b"ok", content_type="text/plain")

    monkeypatch.setattr(walk_proxy, "forward", forward)
    app = Flask(__name__)
    walk_proxy.install(app, upstream="http://walk.invalid", ui_lang="ru")
    client = app.test_client()
    for method, path in (
        ("GET", "/tg/walk/visual/app/current/walk"),
        ("GET", "/tg/walk/visual/api/current/state"),
        ("POST", "/tg/walk/visual/api/current/start"),
    ):
        response = client.open(path, method=method, headers={INIT_DATA_HEADER: "signed"})
        assert response.status_code == 200
        assert seen[-1] == (method, path, "signed")
