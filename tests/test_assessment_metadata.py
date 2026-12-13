"""Optional process assessment metadata preserves legacy DTO constructors."""

from pathlib import Path

import pytest

from src.domain.checklist import _item
from src.domain.models import ChecklistItem, LangTexts, ProcessScore, Score, ZoneScore


def test_checklist_reads_inspection_scope_and_localized_applicability() -> None:
    row = {
        "id": "TEST01",
        "display_scope": "inspection",
        "applicability_ru": "При наличии оборудования",
        "applicability_en": "When equipment is present",
        "applicability_tr": "Ekipman varsa",
        "zones": "dining,hot_kitchen",
        "countries": "AA,bb",
    }
    item = _item(row, Path("synthetic.csv"), 2)
    assert item.display_scope == "inspection"
    assert item.countries == ["AA", "BB"]
    assert item.applicability("en") == "When equipment is present"
    assert item.applicability("tr") == "Ekipman varsa"
    assert item.applies_to("dining")
    assert not item.applies_to("facade")


@pytest.mark.parametrize("scope", [None, "", "zone", "unknown"])
def test_legacy_checklist_scope_is_zone(scope: str | None) -> None:
    item = _item({"id": "TEST01", "display_scope": scope}, Path("synthetic.csv"), 2)
    assert item.display_scope == "zone"
    assert item.applicability("en") == ""


def test_existing_dto_constructors_keep_legacy_defaults() -> None:
    texts = LangTexts({"en": "Synthetic"})
    item = ChecklistItem("TEST01", "violation", texts, texts, ["D1"], ["dining"], 1)
    zone = ZoneScore("dining", texts, 10, {"D1": 1}, 0.5, 9.5, False)
    process = ProcessScore("TEST", texts, True, 1, 0, 0, 0.5)
    score = Score(99.5, "A", texts, {"D1": 1}, 0.5, {"dining": zone})
    assert item.display_scope == "zone"
    assert item.applicability_texts == {}
    assert zone.scored is True
    assert process.weight == 0
    assert process.score is None
    assert process.zeroed is False
    assert score.scoring_model == ""


def test_process_dtos_carry_engine_values_without_zone_score() -> None:
    texts = LangTexts({"en": "Synthetic"})
    zone = ZoneScore("dining", texts, 0, {"D1": 2}, 0, None, False, scored=False)
    process = ProcessScore("TEST", texts, True, 1, 0, 0, 2, weight=20, score=18, zeroed=False)
    score = Score(
        98,
        "A",
        texts,
        {"D1": 1},
        2,
        {"dining": zone},
        {"TEST": process},
        "process_proposal_20261201",
    )
    assert score.by_zone["dining"].left is None
    assert score.by_zone["dining"].scored is False
    assert score.by_process["TEST"].score == 18
    assert score.scoring_model == "process_proposal_20261201"
