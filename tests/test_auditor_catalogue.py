"""The working checklist shows one criteria language, with English fallback."""

import json

import pytest

from src.web.auditor.catalogue import catalogue


@pytest.mark.parametrize(
    ("lang", "expected"),
    [
        ("ru", "D1: Русский критерий"),
        ("en", "D1: English criterion"),
        ("unknown", "D1: English criterion"),
    ],
)
def test_catalogue_selects_one_criteria_language(tmp_path, lang, expected):
    (tmp_path / "zones.csv").write_text("code,name_ru,name_en\nkitchen,Кухня,Kitchen\n")
    (tmp_path / "checklist.csv").write_text(
        "id,kind,question_ru,question_en,process_ru,process_en,levels,zones\n"
        "TEST01,violation,Норма,Requirement,Чистота,Cleanliness,D1,kitchen\n"
    )
    (tmp_path / "scoring.json").write_text(json.dumps({"penalty": {"D1": 0.5}}))
    (tmp_path / "criteria.md").write_text(
        "## TEST01\n### ru\nD1: Русский критерий\n### en\nD1: English criterion\n"
    )
    result = catalogue(tmp_path, lang, name="Sample")
    assert result["points"][0]["criteria"] == expected


def test_catalogue_preserves_route_and_exposes_unscored_measurements(tmp_path):
    (tmp_path / "zones.csv").write_text(
        "code,name_ru,name_en\nfront,Вход,Entrance\ncold,Цех,Kitchen\n"
    )
    (tmp_path / "route.csv").write_text("entity,code,order\nzone,front,10\nzone,cold,20\n")
    (tmp_path / "checklist.csv").write_text(
        "id,kind,question_ru,question_en,process_ru,process_en,levels,zones\n"
        "TEST01,violation,Норма,Requirement,Чистота,Cleanliness,D1,cold\n"
        "INF09,violation,Показание,Reading,Сведения,Information,D0,cold\n"
    )
    (tmp_path / "scoring.json").write_text(json.dumps({"penalty": {"D1": 0.5}}))
    (tmp_path / "criteria.md").write_text("## TEST01\nD1: Criterion\n")
    # Flask sorts dictionary keys; the route must survive a JSON round trip.
    result = json.loads(json.dumps(catalogue(tmp_path, "en", name="Sample"), sort_keys=True))
    assert result["zone_order"] == ["front", "cold"]
    assert result["measurements"] == [{"code": "INF09", "title": "Reading"}]
    assert [p["code"] for p in result["points"]] == ["TEST01"]
    assert result["points"][0]["label"] == "Cleanliness 1"
