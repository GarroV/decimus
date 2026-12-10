"""Opt-in proposal invariants; synthetic weights, no private methodology."""

import csv
import json
import shutil

import pytest
from conftest import TEST_DATA


@pytest.fixture
def process_method(tmp_path, monkeypatch):
    directory = tmp_path / "process-method"
    shutil.copytree(TEST_DATA, directory)
    rows = list(csv.DictReader((directory / "checklist.csv").open()))
    # Fixture-only requirements for cap/threshold cases, all in one synthetic area.
    for row in rows:
        if row["process_code"] == "PORYADOK":
            row.update(levels="D1;D2", zones="hot_kitchen,cold_kitchen")
    with (directory / "checklist.csv").open("w") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    codes = {r["process_code"] for r in rows} - {"PORYADOK", "ZAGOTOVKI"}
    config = json.loads((directory / "scoring.json").read_text())
    config.update(
        scoring_model="process_proposal_20261201",
        process_weights={"PORYADOK": 10, "ZAGOTOVKI": 20, **{c: 70 / len(codes) for c in codes}},
    )
    config["grades"]["rules"].insert(1, {"grade": "C", "if": {"min_process_loss_ratio": 0.5}})
    (directory / "scoring.json").write_text(json.dumps(config))
    monkeypatch.setenv("CHECKLIST_DIR", str(directory))


def result(started):
    response = started("score", "--json")
    assert response.code == 0, response.text
    return json.loads(response.out)


def add(started, code, level, zone, repeat=False):
    response = started(
        "add", "--qid", code, "--level", level, "--zone", zone, *(["--repeat"] if repeat else [])
    )
    assert response.code == 0, response.text


def test_default_zone_scoring_unchanged(started):
    add(started, "CLN01", "D1", "hot_kitchen")
    add(started, "CLN01", "D1", "cold_kitchen")
    assert result(started)["pct"] == 99


def test_same_requirement_keeps_all_places_but_counts_once(process_method, started):
    add(started, "CLN01", "D1", "hot_kitchen")
    add(started, "CLN01", "D1", "cold_kitchen", repeat=True)
    score = result(started)
    assert score["pct"] == 99
    assert score["counts"] == {"D1": 1, "D2": 0, "D3": 0}
    assert len(score["findings"]) == 2
    assert sum(f["cost"] for f in score["findings"]) == score["deductions"]


def test_d3_burns_process_not_physical_zone(process_method, started):
    add(started, "PRD04", "D3", "hot_kitchen")
    add(started, "CLN01", "D1", "hot_kitchen")
    score = result(started)
    assert score["pct"] == 79.5
    assert score["grade"] == "D"
    assert score["by_process"]["ZAGOTOVKI"]["loss"] == 20
    assert score["by_process"]["PORYADOK"]["loss"] == 0.5


def test_half_process_loss_limits_letter_even_at_high_total(process_method, started):
    # Five different requirements with a confirmed repeat: 5 of the 10-point process.
    for code in ("CLN01", "CLN02", "CLN03", "CLN05", "CLN06"):
        add(started, code, "D1", "hot_kitchen", repeat=True)
    score = result(started)
    assert score["pct"] == 95
    assert score["grade"] == "C"


def test_process_loss_is_capped_and_contributions_reconcile(process_method, started):
    for code in ("CLN01", "CLN02", "CLN03", "CLN05", "CLN06", "CLN09"):
        add(started, code, "D2", "hot_kitchen", repeat=True)
    score = result(started)
    assert score["pct"] == 90
    assert score["by_process"]["PORYADOK"]["loss"] == 10
    assert sum(f["cost"] for f in score["findings"]) == score["deductions"] == 10
