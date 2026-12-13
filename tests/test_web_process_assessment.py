"""Process presentation keeps physical evidence and never creates zone budgets."""

from dataclasses import replace
from pathlib import Path

from src.domain import get_state, list_items, list_zones, start_inspection
from src.domain.assessment_scope import PROCESS_MODEL, scoring_model
from src.domain.models import Finding
from src.domain.scoring import parse_score
from src.web import grade_explain, view, walk
from src.web.texts_grade import GRADE_TEXTS
from src.web.texts_walk import WALK_TEXTS


def test_country_scope_filters_only_the_process_catalogue(domain_env: Path) -> None:
    start_inspection(1, unit="Synthetic", kind="planned", report_lang="en", ui_lang="en")
    inspection = get_state(1)
    assert inspection is not None
    item = replace(list_items(chat_id=1)[0], kind="violation", countries=["AA"])

    def screen(model: str, country: str | None):
        return walk.build_walk(
            inspection,
            list_zones(chat_id=1),
            walk.PreviousOutcome(None),
            lang="en",
            question=lambda _: None,
            items=[item],
            scoring_model=model,
            country=country,
        )

    assert screen(PROCESS_MODEL, "BB")["items"] == []
    assert screen(PROCESS_MODEL, "AA")["items"][0]["code"] == item.code
    assert "country is unknown" in screen(PROCESS_MODEL, None)["items"][0]["applicability"]
    assert screen("", "BB")["items"][0]["code"] == item.code


def test_common_items_are_one_section_with_actual_location_evidence(domain_env: Path) -> None:
    start_inspection(1, unit="Synthetic", kind="planned", report_lang="en", ui_lang="en")
    inspection = get_state(1)
    assert inspection is not None
    items = list_items(chat_id=1)
    item = next(item for item in items if item.code == "PRD02")
    common = replace(item, display_scope="inspection")
    findings = [
        Finding(1, item.code, "D2", "hot_kitchen", "Synthetic observation", photos=["frame-a"]),
        Finding(2, item.code, "D0", "cold_kitchen", "Normal measurement", photos=["frame-b"]),
    ]
    inspection = replace(inspection, findings=findings)
    data = walk.build_walk(
        inspection,
        list_zones(chat_id=1),
        walk.PreviousOutcome(None),
        lang="en",
        question=lambda _: None,
        items=[common],
        scoring_model=PROCESS_MODEL,
    )
    assert data["process_assessment"] is True
    assert [i["code"] for i in data["common_items"]] == [item.code]
    assert data["common_items"][0]["observed_zones"] == ["hot_kitchen", "cold_kitchen"]
    assert all(item.code not in [i["code"] for i in z["unseen"]] for z in data["zones"])
    assert len(data["zones"]) == len(list_zones(chat_id=1)), "shared section is not a zone"
    hot = next(z for z in data["zones"] if z["code"] == "hot_kitchen")
    assert hot["recorded"][0]["level"] == "D2", (
        "a normal reading elsewhere cannot replace a violation"
    )
    assert hot["recorded"][0]["photos"][0]["ref"] == "frame-a"

    legacy = walk.build_walk(
        inspection,
        list_zones(chat_id=1),
        walk.PreviousOutcome(None),
        lang="en",
        question=lambda _: None,
        items=[common],
    )
    assert legacy["common_items"] == []
    assert legacy["process_assessment"] is False


def test_observations_elsewhere_keep_item_open_in_current_zone(domain_env: Path) -> None:
    start_inspection(1, unit="Synthetic", kind="planned", report_lang="en", ui_lang="en")
    inspection = get_state(1)
    assert inspection is not None
    inspection = replace(
        inspection, findings=[Finding(1, "PRD02", "D2", "cold_kitchen", "Synthetic")]
    )
    data = walk.build_walk(
        inspection,
        list_zones(chat_id=1),
        walk.PreviousOutcome(None),
        lang="en",
        question=lambda _: None,
        items=list_items(chat_id=1),
        scoring_model=PROCESS_MODEL,
    )
    hot = next(z for z in data["zones"] if z["code"] == "hot_kitchen")
    row = next(i for i in hot["unseen"] if i["code"] == "PRD02")
    assert row["observed_zones"] == ["cold_kitchen"]


def test_presentation_mode_is_read_from_the_inspections_pinned_edition(
    domain_env: Path, tmp_path: Path, monkeypatch
) -> None:
    import json

    from test_selected_level import method

    data = method(tmp_path, monkeypatch, "## CLN05\nSynthetic criterion\n")
    start_inspection(1, unit="Synthetic", kind="planned", report_lang="en", ui_lang="en")
    path = data / "scoring.json"
    config = json.loads(path.read_text())
    config["scoring_model"] = PROCESS_MODEL
    path.write_text(json.dumps(config))
    assert scoring_model(1) == "", "changing the current edition cannot alter an active inspection"


def test_process_parser_preserves_null_zone_score_and_unique_engine_counts() -> None:
    raw = {
        "pct": 98,
        "grade": "A",
        "counts": {"D1": 1, "D2": 0, "D3": 0},
        "deductions": 2,
        "scoring_model": PROCESS_MODEL,
        "zones": {"hot": {"share": 0, "score": None, "scored": False, "D1": 2}},
        "by_process": {
            "TEST": {
                "code": "TEST",
                "scored": True,
                "D1": 1,
                "weight": 20,
                "score": 18,
                "loss": 2,
                "name_en": "Synthetic",
            }
        },
    }
    score = parse_score(raw)
    assert score.scoring_model == PROCESS_MODEL
    assert score.counts["D1"] == 1
    assert score.by_zone["hot"].counts == {"D1": 2}
    assert score.by_zone["hot"].left is None
    assert score.by_zone["hot"].scored is False
    assert score.by_process["TEST"].score == 18
    assert score.by_process["TEST"].weight == 20
    assert view.loss_zones(view.zone_lines(raw["zones"], "en")) == ()
    lines = view.process_lines(raw["by_process"], "en")
    assert (lines[0].name, lines[0].score, lines[0].weight) == ("Synthetic", "18", "20")


def test_breakdown_process_item_is_not_treated_as_a_legacy_d3_zone() -> None:
    raw = {
        "start": 100,
        "total": 98,
        "exact": True,
        "skipped": {},
        "lines": [
            {
                "kind": "process_item",
                "qid": "TEST01",
                "process_code": "TEST",
                "level": "D1",
                "repeat": True,
                "count": 1,
                "loss": 2,
                "observation_ns": [1, 2],
                "zones": ["hot", "cold"],
            }
        ],
    }
    lines = grade_explain._breakdown_lines(
        raw, {"hot": "Hot", "cold": "Cold"}, "en", item_name=lambda _: "Synthetic 1"
    )
    assert lines == (
        "Synthetic 1 · D1 · Hot, Cold — repeat, one deduction for the item, −2%",
        "Total — 98%",
    )


def test_new_ui_texts_exist_in_all_product_languages() -> None:
    from string import Formatter

    for catalog, prefix in (
        (WALK_TEXTS, "walk.scope."),
        (GRADE_TEXTS, "explain.process"),
        (GRADE_TEXTS, "card.processes."),
    ):
        for key, entry in catalog.items():
            if not key.startswith(prefix):
                continue
            assert all(entry[lang] for lang in ("ru", "en", "tr")), key
            assert (
                len(
                    {
                        frozenset(field for _, field, _, _ in Formatter().parse(text) if field)
                        for text in entry.values()
                    }
                )
                == 1
            ), key
