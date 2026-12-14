# ruff: noqa: F811 — shared fixture
"""New UI mutates the same authenticated inspection as the original mini-app."""

import io
import json
import shutil

from PIL import Image
from test_web_walk import подписать
from test_web_walk_app import АУДИТОР, ПАРТНЁР, _клиент, база  # noqa: F401
from test_web_walk_start import клиент  # noqa: F401

from src.domain import edit_finding, get_state, start_inspection
from src.web.walk_auth import INIT_DATA_HEADER

BASE = "/tg/walk/visual/api/current/"


def headers(who=АУДИТОР):
    return {INIT_DATA_HEADER: подписать(who)}


def test_focus_photo_confirmation_never_creates_a_finding(база, monkeypatch, tmp_path):
    from src.domain.config import check_environment

    monkeypatch.setenv("TECHNICAL_COMPLETION_REQUIRED", "1")
    monkeypatch.delenv("TECHNICAL_COMPLETION_POLICY", raising=False)
    directory = tmp_path / "methodology"
    shutil.copytree(check_environment().data_dir, directory)
    monkeypatch.setenv("AUDIT_DATA_DIR", str(directory))
    path = directory / "technical_checks.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "checks": [
                    {
                        "id": "condition",
                        "item_codes": ["CLN05"],
                        "zones": ["hot_kitchen"],
                        "title_ru": "Состояние печи",
                        "title_en": "Oven condition",
                        "kind": "info",
                        "required": True,
                        "requires_photo": True,
                    }
                ],
            }
        )
    )
    started = start_inspection(АУДИТОР, unit="Real-1", kind="planned", report_lang="ru")
    client = _клиент(monkeypatch)
    focus = client.get(BASE + "focus", headers=headers())
    assert focus.status_code == 200, focus.text
    active = focus.json
    assert active["run_id"] == started.run_id and active["required_pending"] == 1
    body = {
        "run_id": started.run_id,
        "revision": active["revision"],
        "check_id": "condition",
        "zone": "hot_kitchen",
        "status": "recorded",
    }
    assert client.post(BASE + "focus", headers=headers(), json=body).status_code == 422
    stream = io.BytesIO()
    Image.new("RGB", (32, 24), "green").save(stream, "PNG")
    uploaded = client.post(BASE + "photo", headers=headers(), data=stream.getvalue())
    assert uploaded.status_code == 201, uploaded.text
    saved = client.post(
        BASE + "focus", headers=headers(), json={**body, "photos": [uploaded.json["ref"]]}
    )
    assert saved.status_code == 200, saved.text
    row = saved.json["checks"][0]
    assert row["status"] == "recorded" and row["photos"][0]["ref"] == uploaded.json["ref"]
    assert saved.json["required_pending"] == 0
    assert get_state(АУДИТОР).findings == []
    assert client.get(BASE + "photo/" + uploaded.json["ref"], headers=headers()).status_code == 200
    assert client.post(BASE + "focus", headers=headers(), json=body).status_code == 409
    assert client.get(BASE + "focus").status_code == 401


def test_live_ui_reads_existing_inspection_and_writes_back_to_same_run(база, monkeypatch):
    started = start_inspection(
        АУДИТОР, unit="Real-1", kind="planned", report_lang="ru", ui_lang="ru", speech_lang="ru"
    )
    client = _клиент(monkeypatch)
    response = client.get(BASE + "state", headers=headers())
    assert response.status_code == 200, response.text
    active = response.json
    assert active["run_id"] == started.run_id
    assert active["draft"]["run"]["meta"]["unit"] == "Real-1"
    cat = client.get(BASE + "catalogue", headers=headers()).json
    point = next(p for p in cat["points"] if "D1" in p["levels"])
    stream = io.BytesIO()
    Image.new("RGB", (32, 24), "green").save(stream, "PNG")
    uploaded = client.post(
        BASE + "photo", headers=headers(), content_type="image/png", data=stream.getvalue()
    )
    assert uploaded.status_code == 201, uploaded.text
    state = active["draft"]
    state["run"]["records"] = [
        {
            "id": "confirmed-one",
            "revision": 1,
            "text": "Confirmed real finding",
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
    ]
    identity = {
        "run_id": active["run_id"],
        "revision": active["revision"],
        "digest": active["actual_digest"],
    }
    saved = client.post(BASE + "draft", headers=headers(), json={**identity, "state": state})
    assert saved.status_code == 200, saved.text
    canonical = get_state(АУДИТОР)
    assert canonical.run_id == started.run_id
    assert canonical.unit == "Real-1"
    assert len(canonical.findings) == 1
    assert canonical.findings[0].text == "Confirmed real finding"
    edit_finding(АУДИТОР, canonical.findings[0].n, text="Changed in original interface")
    stale = client.post(BASE + "draft", headers=headers(), json={**identity, "state": state})
    assert stale.status_code == 409
    current = client.get(BASE + "state", headers=headers()).json
    assert current["draft"]["run"]["records"][0]["text"] == "Changed in original interface"
    assert current["run_id"] == started.run_id
    assert client.get(BASE + "state").status_code == 401
    start_inspection(
        ПАРТНЁР,
        unit="Other-1",
        tenant="GE",
        kind="planned",
        report_lang="ru",
        ui_lang="ru",
        speech_lang="ru",
    )
    private = client.get(BASE + "photo/" + uploaded.json["ref"], headers=headers(ПАРТНЁР))
    assert private.status_code != 200


def test_real_start_uses_existing_wizard_and_does_not_replace_without_confirmation(
    клиент, monkeypatch
):
    from src.domain.config import check_environment
    from src.domain.run_options import auto_accept_requested
    from src.web import walk_start
    from src.web.auditor import live

    monkeypatch.setattr(live, "name_by_telegram_or_none", lambda _who: None)
    monkeypatch.setattr(live.bot_links, "resolve", lambda _who: object())
    monkeypatch.setattr(walk_start, "refuse_start_over_limit", lambda *_args: None)
    client = клиент.c
    options = client.get(BASE + "options", headers=headers())
    assert options.status_code == 200, options.text
    form = options.json
    body = {
        "unit": "Белград 1",
        "kind": form["kinds"][0]["code"],
        "speech_lang": form["default_lang"],
        "checklist": form["checklists"][0]["code"],
        "mode": "normal",
        "report_lang": "en",
        "auto_accept": True,
    }
    rejected = client.post(
        BASE + "start", headers=headers(), json={**body, "report_lang": "invalid"}
    )
    assert rejected.status_code == 400
    assert get_state(АУДИТОР) is None
    first = client.post(BASE + "start", headers=headers(), json=body)
    assert first.status_code == 200, first.text
    assert first.json["run_id"] == get_state(АУДИТОР).run_id
    assert get_state(АУДИТОР).report_lang == "en"
    assert get_state(АУДИТОР).speech_lang == body["speech_lang"]
    assert auto_accept_requested(АУДИТОР, check_environment())
    second = client.post(BASE + "start", headers=headers(), json=body)
    assert second.status_code == 409
    assert get_state(АУДИТОР).run_id == first.json["run_id"]
    body["replace"] = True
    body["mode"] = "true"
    body["auto_accept"] = False
    replaced = client.post(BASE + "start", headers=headers(), json=body)
    assert replaced.status_code == 200, replaced.text
    assert get_state(АУДИТОР).run_id == replaced.json["run_id"]
    assert replaced.json["draft"]["run"]["mode"] == "true"
    assert not auto_accept_requested(АУДИТОР, check_environment())
