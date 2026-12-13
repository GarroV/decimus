"""T375: synthetic process-score contract; no private checklist data."""

from __future__ import annotations

import copy
import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
audit = importlib.import_module("audit")
report = importlib.import_module("report")


@pytest.fixture
def cfg():
    return {
        "scoring_model": "process_proposal_20261201",
        "start_pct": 100,
        "process_weights": {"P": 20, "Q": 80},
        "floor_pct": 0,
        "penalty": {"D1": 0.5, "D2": 6},
        "repeat_multiplier": 2,
        "deadlines": {"max_days": {"D1": 14, "D2": 10, "D3": 0}},
        "grades": {
            "rules": [
                {"grade": "A", "if": {"pct_at_least": 95}},
                {"grade": "B", "if": {"pct_at_least": 90}},
                {"grade": "C", "if": {"pct_above": 80}},
            ],
            "fallback": {"grade": "D"},
        },
    }


def finding(n, qid="X1", level="D1", zone="a", **extra):
    return {
        "n": n,
        "qid": qid,
        "level": level,
        "zone": zone,
        "photos": [f"synthetic-{n}.jpg"],
        "evidence": f"Observation {n}",
        **extra,
    }


def rows_for(findings):
    return [
        {
            "id": qid,
            "process_code": "Q" if qid.startswith("Y") else "P",
            "levels": ["D1", "D2", "D3"],
            "days": 14,
            **{f"process_{lang}": "Test process" for lang in audit.LANGS},
            **{f"question_{lang}": "Synthetic question" for lang in audit.LANGS},
        }
        for qid in dict.fromkeys(["X0", "Y0"] + [f["qid"] for f in findings])
    ]


def score(cfg, findings):
    zones = [
        {
            "code": code,
            "share_pct": 50,
            **{f"name_{lang}": f"Location {code}" for lang in audit.LANGS},
        }
        for code in ("a", "b")
    ]
    return audit.compute(
        {"meta": {"date": "2026-12-14"}, "findings": findings}, rows_for(findings), zones, cfg
    )


def exact(result):
    assert result["breakdown"]["exact"]
    assert sum(row["loss"] for row in result["breakdown"]["lines"]) == result["deductions"]
    assert sum(row["cost"] for row in result["findings"]) == result["deductions"]
    assert sum(row["loss"] for row in result["by_process"].values()) == result["deductions"]
    assert result["pct"] == 100 - result["deductions"]


def test_same_item_two_locations_and_photos_are_preserved(cfg):
    findings = [finding(1), finding(2, zone="b")]
    original = copy.deepcopy(findings)
    result = score(cfg, findings)
    assert result["pct"] == 99.5
    assert result["counts"] == {"D1": 1, "D2": 0, "D3": 0}
    assert result["findings"][1]["collapsed_into"] == 1
    assert [f["photos"] for f in result["findings"]] == [f["photos"] for f in original]
    assert findings == original
    assert result["breakdown"]["lines"][0]["zones"] == ["a", "b"]
    assert all(z["score"] is None and not z["scored"] for z in result["zones"].values())
    exact(result)


def test_worst_confirmed_class_and_removing_lead_recomputes(cfg):
    first, second = finding(1), finding(2, level="D2", zone="b")
    result = score(cfg, [first, second])
    assert (result["pct"], result["counts"]["D1"], result["counts"]["D2"]) == (94, 0, 1)
    assert result["findings"][0]["level"] == "D1"
    assert result["findings"][0]["score_level"] == "D2"
    assert result["findings"][0]["collapsed_into"] == 2
    assert score(cfg, [first])["pct"] == 99.5
    assert score(cfg, [second])["pct"] == 94
    exact(result)


def test_explicit_repeat_is_applied_once_without_rewriting_observations(cfg):
    result = score(cfg, [finding(1, level="D2"), finding(2, zone="b", repeat=True)])
    assert result["pct"] == 88
    assert result["findings"][0]["score_repeat"] is True
    assert "repeat" not in result["findings"][0]
    assert result["findings"][1]["repeat"] is True
    assert score(cfg, [finding(1), finding(2, zone="b")])["pct"] == 99.5
    exact(result)


def test_different_items_sum_until_process_cap(cfg):
    result = score(cfg, [finding(n, qid=f"X{n}", level="D2") for n in range(1, 6)])
    assert (result["pct"], result["grade"], result["counts"]["D2"]) == (80, "D", 5)
    assert [r["loss"] for r in result["breakdown"]["lines"]] == [6, 6, 6, 2, 0]
    assert result["by_process"]["P"]["zeroed"] is False
    exact(result)


def test_d3_zeros_process_across_locations_not_other_process_in_same_zone(cfg):
    result = score(
        cfg,
        [
            finding(1, level="D3", repeat=True),
            finding(2, qid="X2", zone="b"),
            finding(3, qid="Y1", level="D2"),
        ],
    )
    assert result["pct"] == 74
    assert result["by_process"]["P"]["loss"] == 20
    assert result["by_process"]["Q"]["loss"] == 6
    assert not any(z["zeroed"] for z in result["zones"].values())
    assert result["findings"][0]["days"] == 0
    assert result["findings"][0]["due"] == "2026-12-14"
    exact(result)


def test_multiple_d3_items_take_process_weight_once(cfg):
    result = score(cfg, [finding(1, level="D3"), finding(2, qid="X2", level="D3")])
    assert result["counts"]["D3"] == 2
    assert result["pct"] == 80
    exact(result)


@pytest.mark.parametrize(
    ("pct", "grade"), [(80, "D"), (80.01, "C"), (80.5, "C"), (90, "B"), (95, "A")]
)
def test_letters_only_follow_percentage(cfg, pct, grade):
    assert audit.grade_rule(pct, {"D1": 0, "D2": 8, "D3": 3}, cfg)[1]["grade"] == grade


def test_d3_does_not_override_percentage_grade(cfg):
    cfg["process_weights"] = {"P": 5, "Q": 95}
    result = score(cfg, [finding(1, level="D3")])
    assert (result["pct"], result["grade"]) == (95, "A")
    exact(result)


@pytest.mark.parametrize(
    "change",
    [
        {"process_weights": {}},
        {"process_weights": {"P": 10, "Q": 80}},
        {"process_weights": {"P": -20, "Q": 120}},
        {"process_weights": {"P": float("nan"), "Q": 80}},
        {"process_weights": {"P": 100}},
        {"floor_pct": 10},
        {"repeat_multiplier": 0},
        {"penalty": {"D1": -0.5, "D2": 6}},
        {"scoring_model": "unknown"},
        {"grades": {"rules": [{"grade": "D", "if": {"min_d3": 1}}], "fallback": {"grade": "C"}}},
        {"deadlines": {"max_days": {"D3": 1}}},
    ],
)
def test_invalid_configuration_fails_closed(cfg, change):
    with pytest.raises(ValueError):
        score({**cfg, **change}, [])


def test_advice_and_information_have_no_penalty(cfg):
    result = score(cfg, [finding(1, level="R"), finding(2, level="D0")])
    assert result["pct"] == 100
    assert result["counts"]["D0"] == 1
    assert result["findings"][0]["due"] == ""
    exact(result)


@pytest.mark.parametrize("lang", audit.LANGS)
def test_report_shows_unique_deduction_all_locations_and_no_zone_budget(cfg, monkeypatch, lang):
    findings = [finding(1, level="D3"), finding(2, level="D2", zone="b")]
    result = score(cfg, findings)
    monkeypatch.setattr(report, "load_checklist", lambda: rows_for(findings))
    monkeypatch.setattr(report, "load_cfg", lambda: cfg)
    monkeypatch.setattr(report, "font_css", lambda: "")
    html = report.build_html(result, lang, "none")
    assert "Observation 1" in html and "Observation 2" in html
    assert "Location a, Location b" in html
    assert report.T[lang]["item_deductions"] in html
    assert report.T[lang]["process_zone_note"] in html
    assert report.T[lang]["zeroed"] not in html
    zone_table = html.split(f"<h2>{report.T[lang]['zones']}</h2>", 1)[1].split("</table>", 1)[0]
    assert report.T[lang]["left"] not in zone_table
    assert "−20%" in html


def test_domain_parser_accepts_unscored_zone_metadata(cfg):
    from src.domain.scoring import parse_score

    parsed = parse_score(score(cfg, [finding(1)]))
    assert parsed.pct == 99.5
    assert "scored" not in parsed.by_zone["a"].counts


def test_localized_criteria_selects_one_language_and_preserves_legacy():
    block = "### ru\nРусский критерий\n### en\nEnglish criterion\n### tr\nTürkçe ölçüt"
    assert audit.criteria_text(block, "tr") == "Türkçe ölçüt"
    assert audit.criteria_text(block, "de") == "English criterion"
    assert audit.criteria_text("D2: Original criterion", "tr") == "D2: Original criterion"
    assert audit.criteria_text("### ru\nРусский критерий", "tr") == "Русский критерий"


@pytest.mark.parametrize("lang", audit.LANGS)
def test_letter_distinguishes_item_counts_from_all_observations(cfg, lang):
    result = score(cfg, [finding(1), finding(2, zone="b")])
    letter = report.summary_lines(result, lang, False)
    assert report.T[lang]["process_zone_note"] in letter
    assert "Observation 1" in letter and "Observation 2" in letter
    assert result["counts"]["D1"] == 1
