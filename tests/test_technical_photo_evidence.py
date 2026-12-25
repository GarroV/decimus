# ruff: noqa: F811 — shared fixture
"""Condition photographs are independent evidence, never scoring findings or AI input."""

from __future__ import annotations

import io
import json

import pytest
from PIL import Image
from test_technical_checks import technical_env  # noqa: F401

from src.domain import get_state, start_inspection
from src.domain.config import check_environment
from src.domain.revision import revision
from src.domain.technical import (
    TechnicalConflict,
    TechnicalRefused,
    confirm,
    register_photo,
    snapshot,
)
from src.domain.uploads import save_upload
from src.report.photos import resolve_photos


def begin(directory, *, kind="info", requires_photo=True):
    path = directory / "technical_checks.json"
    data = json.loads(path.read_text())
    data["checks"] = [dict(data["checks"][0], kind=kind, requires_photo=requires_photo)]
    path.write_text(json.dumps(data))
    return start_inspection(88, unit="Sample-1", kind="planned", report_lang="en")


def upload(owner=88):
    data = io.BytesIO()
    Image.new("RGB", (24, 24), "green").save(data, "JPEG")
    return save_upload(data.getvalue(), check_environment(), owner=owner)


def acknowledge(run, status, **kwargs):
    confirm(88, run_id=run.run_id, check_id="TC001", zone="hot_kitchen", status=status, **kwargs)


def test_important_photo_checkpoint_uses_existing_finding_without_link_step(technical_env):
    from src.domain import add_finding, drop_finding

    path = technical_env / "technical_checks.json"
    data = json.loads(path.read_text())
    data["policy"] = "important-v1"
    data["checks"] = [dict(data["checks"][0], kind="info", requires_photo=True)]
    path.write_text(json.dumps(data))
    start_inspection(88, unit="Sample-1", kind="planned", report_lang="en")
    ref = upload()
    finding = add_finding(
        88,
        code="CLN05",
        zone="hot_kitchen",
        level="D1",
        text="Confirmed observation",
        photos=[ref],
    )
    row = snapshot(88)["checks"][0]
    assert row["terminal"] is True
    assert row["status"] == "issue"
    assert row["finding_numbers"] == [finding.n]
    assert len(get_state(88).findings) == 1
    assert snapshot(88)["required_pending"] == 0
    from src.domain import completion
    from src.domain.state import read_state

    current = get_state(88)
    frozen = completion.snapshot(88, current.run_id, revision(current))
    assert read_state(88, frozen).technical_snapshot["required_pending"] == 0
    drop_finding(88, finding.n)
    assert snapshot(88)["required_pending"] == 1


@pytest.mark.parametrize(("kind", "status"), [("info", "recorded"), ("violation", "ok")])
def test_required_photo_is_bound_to_run_and_saved_without_findings(technical_env, kind, status):
    run = begin(technical_env, kind=kind)
    with pytest.raises(TechnicalRefused):
        acknowledge(run, status)
    ref = upload()
    with pytest.raises(TechnicalRefused):
        acknowledge(run, status, photos=[ref])  # Owner alone does not prove this visit.
    register_photo(88, run.run_id, ref)
    before = revision(get_state(88))
    acknowledge(run, status, photos=[ref], expected_revision=before)
    after = get_state(88)
    assert after.findings == []
    assert revision(after) != before
    row = snapshot(88)["checks"][0]
    assert row["status"] == status and row["photos"] == [ref]
    assert row["finding_numbers"] == [] and row["finding_evidence"] == []
    assert row["confirmed_at"] and row["confirmed_by"]
    assert snapshot(88)["required_pending"] == 0
    plan = resolve_photos(
        88, check_environment(), lambda _: check_environment().state_dir / "missing"
    )
    assert plan.misses == [("technical", ref)]


def test_foreign_and_previous_run_photos_are_refused(technical_env):
    run = begin(technical_env)
    foreign = upload(owner=99)
    with pytest.raises(TechnicalRefused):
        register_photo(88, run.run_id, foreign)
    with pytest.raises(TechnicalRefused):
        acknowledge(run, "recorded", photos=[foreign])
    own = upload()
    register_photo(88, run.run_id, own)
    replacement = start_inspection(88, unit="Sample-2", kind="planned", report_lang="en")
    with pytest.raises(TechnicalConflict):
        acknowledge(run, "recorded", photos=[own])
    with pytest.raises(TechnicalRefused):
        acknowledge(replacement, "recorded", photos=[own])


def test_legacy_good_answer_still_works_without_a_photo(technical_env):
    run = begin(technical_env, kind="violation", requires_photo=False)
    acknowledge(run, "ok")
    assert snapshot(88)["checks"][0]["status"] == "ok"


def test_sealed_snapshot_and_history_keep_photo_evidence(technical_env):
    from src.domain import completion
    from src.domain.state import read_state
    from src.report.technical import history_matrix

    run = begin(technical_env)
    ref = upload()
    register_photo(88, run.run_id, ref)
    acknowledge(run, "recorded", photos=[ref])
    current = get_state(88)
    frozen = completion.snapshot(88, run.run_id, revision(current))
    restored = read_state(88, frozen)
    assert restored.technical_snapshot["checks"][0]["photos"] == [ref]
    matrix = history_matrix([{"snapshot": restored.technical_snapshot}], lang="ru")
    assert matrix["rows"][0]["cells"][0]["photos"] == [ref]
    assert restored.findings == []


def test_reconfirmation_and_pending_reset_preserve_the_first_record(technical_env, monkeypatch):
    from datetime import UTC, datetime, timedelta

    from src.domain import timing

    run = begin(technical_env)
    ref = upload()
    register_photo(88, run.run_id, ref)
    initial = datetime(2026, 12, 16, 9, tzinfo=UTC)
    monkeypatch.setattr(timing, "utc_now", lambda: initial)
    acknowledge(run, "recorded", photos=[ref])
    first = snapshot(88)["checks"][0]["recorded_at"]
    monkeypatch.setattr(timing, "utc_now", lambda: initial + timedelta(days=2))
    acknowledge(run, "recorded", photos=[ref])
    second = snapshot(88)["checks"][0]
    assert second["recorded_at"] == first == initial.isoformat()
    assert second["confirmed_at"] != first
    acknowledge(run, "pending")
    acknowledge(run, "recorded", photos=[ref])
    assert snapshot(88)["checks"][0]["recorded_at"] == first
