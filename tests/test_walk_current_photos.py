"""Evidence picker includes this visit's records and required photos, never history."""

# ruff: noqa: F811
from dataclasses import replace

from test_web_walk import подписать
from test_web_walk_app import АУДИТОР, _клиент, база  # noqa: F401
from test_web_walk_write import JPEG

from src.domain import get_state, start_inspection
from src.domain.info import set_info
from src.web.walk_evidence import current_photos


def test_current_evidence_reuse_preserves_required_photo(база, monkeypatch):
    from src.domain import check_environment
    from src.domain.engine import state_file
    from src.domain.state import patch_domain_block

    run = start_inspection(АУДИТОР, unit="Synthetic-photos", kind="planned", report_lang="en")
    client = _клиент(monkeypatch)
    headers = {"X-Telegram-Init-Data": подписать(АУДИТОР), "X-Walk-Run-Id": run.run_id}
    uploaded = client.post("/tg/walk/photo", data=JPEG, content_type="image/jpeg", headers=headers)
    assert uploaded.status_code == 201
    ref = uploaded.json["ref"]
    patch_domain_block(
        state_file(АУДИТОР, check_environment()),
        {
            "technical_checks": {
                "proof:hot_kitchen": {"photos": [ref], "zone": "hot_kitchen", "status": "recorded"}
            }
        },
    )
    assert current_photos(get_state(АУДИТОР))[0]["source"] == "technical"
    set_info(АУДИТОР, "INF01", "Synthetic current evidence", photos=[ref])
    actual = get_state(АУДИТОР)
    assert len(current_photos(actual)) == 1
    # Completed old snapshots and history are deliberately not inputs to the picker.
    historical = replace(
        actual,
        findings=[],
        info={},
        technical_checks={},
        technical_snapshot={"photos": [ref]},
        finding_history=[{"photos": [ref]}],
    )
    assert current_photos(historical) == []
    data = client.post("/tg/walk/data", json={}, headers=headers).json
    assert data["current_photos"][0]["ref"] == ref
    rejected = client.post(
        "/tg/walk/finding",
        json={
            "op": "add",
            "run_id": run.run_id,
            "code": "CLN05",
            "zone": "hot_kitchen",
            "level": "D1",
            "text": "Synthetic repeat",
            "repeat": True,
            "photos": [],
        },
        headers=headers,
    )
    assert rejected.status_code == 422
    result = client.post(
        "/tg/walk/finding",
        json={
            "op": "add",
            "run_id": run.run_id,
            "code": "CLN05",
            "zone": "hot_kitchen",
            "level": "D1",
            "text": "Synthetic repeat",
            "repeat": True,
            "photos": [ref],
        },
        headers=headers,
    )
    assert result.status_code == 200, result.text
    actual = get_state(АУДИТОР)
    assert actual.findings[-1].photos == [ref]
    assert actual.technical_checks["proof:hot_kitchen"]["photos"] == [ref]
