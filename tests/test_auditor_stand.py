"""Server isolation and cross-version persistence using a synthetic edition."""

import hashlib
import importlib.util
import io

import pytest
from conftest import ROOT, TEST_DATA
from PIL import Image
from werkzeug.test import Client
from werkzeug.wrappers import Response


@pytest.fixture
def stand(tmp_path, monkeypatch):
    for key, value in {
        "AUDIT_DATA_DIR": str(TEST_DATA),
        "STAND_PROCESS_DATA_DIR": str(TEST_DATA),
        "STATE_DIR": str(tmp_path),
        "STAND_SESSION_SECRET": "synthetic-stand-session",
        "STAND_ACCESS_HASH": hashlib.sha256(b"synthetic-access").hexdigest(),
        "STAND_SECURE_COOKIE": "0",
        "TECHNICAL_COMPLETION_REQUIRED": "0",
    }.items():
        monkeypatch.setenv(key, value)
    spec = importlib.util.spec_from_file_location(
        "stand_under_test", ROOT / "prototypes/auditor-stand/server.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.app.config["TESTING"] = True
    return module


def visitor(stand):
    client = Client(stand.application, Response)
    assert client.post("/unlock", json={"access": "synthetic-access"}).status_code == 200
    return client


HEADERS = {"X-Stand-Request": "1"}


def begin(client, mode="normal"):
    response = client.post(
        "/api/current/start", json={"mode": mode, "unit": "Synthetic stand"}, headers=HEADERS
    )
    assert response.status_code == 200, response.text
    return response.json


def identity(active):
    return {k: active[k] for k in ("revision", "digest", "run_id")}


def observation(stand, client, active):
    image = io.BytesIO()
    Image.new("RGB", (32, 24), "green").save(image, "PNG")
    raw = image.getvalue()
    uploaded = client.post(
        "/api/current/photo", data=raw, content_type="image/png", headers=HEADERS
    )
    assert uploaded.status_code == 200, uploaded.text
    point = next(p for p in stand.catalogue("current")["points"] if p["code"] == "CLN01")
    record = {
        "id": "synthetic-record",
        "text": "Synthetic confirmed finding",
        "revision": 1,
        "zone": point["zone"],
        "context": point["id"],
        "photos": [uploaded.json],
        "analysis": {
            "item": point["id"],
            "zone": point["zone"],
            "level": "D1",
            "confirmed": True,
            "revision": 1,
            "criteria_hash": point["criteria_hash"],
        },
    }
    active["draft"]["run"]["records"] = [record]
    saved = client.post(
        "/api/current/draft", json={**identity(active), "state": active["draft"]}, headers=HEADERS
    )
    assert saved.status_code == 200, saved.text
    active.update(saved.json)
    return raw, uploaded.json


def test_private_catalogue_requires_access(stand):
    client = Client(stand.application, Response)
    assert client.get("/api/current/state").status_code == 401
    assert b"const POINTS" not in client.get("/current").data
    assert client.get("/legacy/current/tg/walk").status_code == 401


def test_photo_original_and_other_visitor_isolation(stand):
    client = visitor(stand)
    active = begin(client)
    raw, photo = observation(stand, client, active)
    assert client.get(photo["data"]).data == raw
    other = visitor(stand)
    begin(other)
    assert other.get(photo["data"]).status_code == 404


def test_stale_tab_refused_and_guided_finish_requires_answers(stand):
    client = visitor(stand)
    active = begin(client, "true")
    old = identity(active)
    observation(stand, client, active)
    assert (
        client.post(
            "/api/current/draft", json={**old, "state": active["draft"]}, headers=HEADERS
        ).status_code
        == 409
    )
    response = client.post("/api/current/finish", json=identity(active), headers=HEADERS)
    assert response.status_code == 400
    assert "без ответа" in response.json["error"]


def test_confirmed_fact_shared_with_legacy_and_returned(stand):
    client = visitor(stand)
    active = begin(client)
    observation(stand, client, active)
    response = client.post("/api/current/legacy-sync", json=identity(active), headers=HEADERS)
    assert response.status_code == 200, response.text
    legacy = client.post("/legacy/current/tg/walk/data", data="")
    assert legacy.status_code == 200, legacy.text
    findings = [f for z in legacy.json["zones"] for f in z["recorded"]]
    assert len(findings) == 1
    assert findings[0]["text"] == "Synthetic confirmed finding"
    core = client.get("/legacy/current/static/walk-core.js")
    assert core.status_code == 200
    assert b'credentials: "same-origin"' in core.data
    # A legacy edit updates the canonical inspection; the new screen reconciles it.
    from src.domain import edit_finding

    edit_finding(
        active["chat"],
        findings[0]["n"],
        text="Changed from legacy",
        source_settings=stand.check_environment(),
    )
    loaded = client.get("/api/current/state")
    assert loaded.json["legacy_changed"]
    assert loaded.json["draft"]["run"]["records"][0]["text"] == "Changed from legacy"


def test_legacy_finish_returns_ready_then_freezes_same_report(stand):
    client = visitor(stand)
    active = begin(client)
    observation(stand, client, active)
    assert (
        client.post("/api/current/legacy-sync", json=identity(active), headers=HEADERS).status_code
        == 200
    )
    endpoint = "/legacy/current/tg/walk/app"
    reviewed = client.post(endpoint, json={"op": "finish_prepare"})
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json["status"] == "ready"
    assert reviewed.json["data"]["run_id"] == active["run_id"]
    done = client.post(
        endpoint,
        json={
            "op": "finish_submit",
            "confirmed": True,
            "run_id": active["run_id"],
            "revision": reviewed.json["revision"],
        },
    )
    assert done.status_code == 200, done.text
    assert done.json["status"] == "completed"
    assert client.get("/api/current/report.pdf").data.startswith(b"%PDF")
    assert (
        client.post(
            "/api/current/draft",
            json={**identity(active), "state": active["draft"]},
            headers=HEADERS,
        ).status_code
        == 400
    )


def test_legacy_information_and_its_photo_survive_new_score(stand):
    client = visitor(stand)
    active = begin(client)
    _, photo = observation(stand, client, active)
    synced = client.post("/api/current/legacy-sync", json=identity(active), headers=HEADERS)
    assert synced.status_code == 200
    from src.domain import set_info

    set_info(active["chat"], "INF01", "Legacy information", photos=[photo["ref"]])
    loaded = client.get("/api/current/state").json
    assert loaded["draft"]["run"]["information"]["INF01"] == "Legacy information"
    scored = client.post("/api/current/score", json=identity(loaded), headers=HEADERS)
    assert scored.status_code == 200, scored.text
    field = scored.json["score"]["info"]["INF01"]
    assert field["text"] == "Legacy information"
    assert field["photos"] == [photo["ref"]]
    markup = stand.report_html(loaded, scored.json["score"])
    assert "Legacy information" in markup


def test_catalogue_json_for_the_react_interface_requires_access(stand):
    anonymous = Client(stand.application, Response)
    assert anonymous.get("/api/current/catalogue").status_code == 401
    client = visitor(stand)
    assert client.get("/api/unknown/catalogue").status_code == 404
    reply = client.get("/api/current/catalogue")
    assert reply.status_code == 200
    expected = stand.catalogue("current")
    assert reply.json["requirements"] == expected["requirements"]
    assert len(reply.json["points"]) == len(expected["points"]) > 0
    assert {p["id"] for p in reply.json["points"]} == {p["id"] for p in expected["points"]}
    assert set(reply.json["zones"]) == set(expected["zones"])
    assert all(isinstance(p["required"], bool) for p in reply.json["points"])


def test_react_bundle_is_served_under_app_without_touching_old_pages(stand, tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>SPA shell</title>")
    (dist / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("outside the bundle")
    monkeypatch.setattr(stand, "APP_DIST", dist)
    anonymous = Client(stand.application, Response)
    # Files of the bundle are public; the shell asks for access instead of rendering.
    assert anonymous.get("/app/assets/app.js").data == b"console.log(1)"
    assert b"SPA shell" not in anonymous.get("/app/current").data
    assert b'id="key"' in anonymous.get("/app/current").data
    client = visitor(stand)
    for route in ("/app/", "/app/current", "/app/processes/walk/hot_kitchen"):
        reply = client.get(route)
        assert reply.status_code == 200, route
        assert b"SPA shell" in reply.data
    assert client.get("/app").status_code in (301, 302, 308)
    assert client.get("/app/assets/missing.js").status_code == 404
    assert client.get("/app/../secret.txt").status_code in (308, 404)
    assert client.get("/app/%2e%2e/secret.txt").status_code == 404
    # The previous pages are unchanged.
    assert b"const POINTS" in client.get("/current").data
    assert b"const POINTS" in client.get("/processes").data


def test_react_bundle_missing_build_is_explained(stand, tmp_path, monkeypatch):
    monkeypatch.setattr(stand, "APP_DIST", tmp_path / "not-built")
    client = visitor(stand)
    reply = client.get("/app/")
    assert reply.status_code == 503
    assert "npm" in reply.text
