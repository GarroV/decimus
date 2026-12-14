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
