"""The mini-app transport checks HQ and never forwards Telegram credentials to the stand."""

# ruff: noqa: F811 — shared pytest fixture

from test_web_walk_app import _клиент, база  # noqa: F401

from src.web.walk_auth import INIT_DATA_HEADER

KEY = "synthetic-preview-key-32-characters-long"


def test_working_ui_is_served_locally_without_a_remote_stand(база, monkeypatch, tmp_path):
    monkeypatch.setenv("AUDITOR_UI_DIST", str(tmp_path))
    (tmp_path / "index.html").write_text("<main>Working UI</main>")
    client = _клиент(monkeypatch)
    result = client.get("/tg/walk/visual/app/current")
    assert result.status_code == 200
    assert b"Working UI" in result.data
    assert client.get("/tg/walk/visual/api/current/state").status_code == 401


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
