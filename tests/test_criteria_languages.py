"""Translated criteria retain one pinned source and one language-specific hash."""

import hashlib
from pathlib import Path

import pytest

from src.domain import start_inspection
from src.domain.criteria import criteria_section, item_criteria


def test_localized_criteria_preserve_full_level_headings_and_english_fallback(
    tmp_path: Path,
) -> None:
    content = (
        "## TEST01\n### ru\nКритерий\n### en\nCriterion\n### D1\nComplete threshold\n"
        "### tr\nÖlçüt\n## TEST02\nLegacy criterion\n"
    )
    (tmp_path / "criteria.md").write_text(content)
    assert criteria_section(tmp_path, "TEST01", "ru") == "Критерий"
    assert criteria_section(tmp_path, "TEST01", "en") == "Criterion\n### D1\nComplete threshold"
    assert criteria_section(tmp_path, "TEST01", "tr") == "Ölçüt"
    assert (
        criteria_section(tmp_path, "TEST01", "unknown") == "Criterion\n### D1\nComplete threshold"
    )
    assert "### ru" in criteria_section(tmp_path, "TEST01"), (
        "editor's complete section remains available"
    )
    assert criteria_section(tmp_path, "TEST02", "en") == "Legacy criterion"
    assert criteria_section(tmp_path, "MISSING", "en") == ""


def test_missing_or_empty_translation_falls_back_only_to_english(tmp_path: Path) -> None:
    path = tmp_path / "criteria.md"
    path.write_text("## TEST01\n### ru\nКритерий\n### en\nCriterion\n### tr\n\n")
    assert criteria_section(tmp_path, "TEST01", "tr") == "Criterion"
    path.write_text("## TEST01\n### ru\nКритерий\n")
    assert criteria_section(tmp_path, "TEST01", "tr") == ""


def test_selected_class_uses_ui_language_and_hashes_only_that_pinned_text(
    domain_env: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from test_selected_level import method

    data = method(
        tmp_path,
        monkeypatch,
        "## CLN05\n### ru\nРусский критерий\n### en\nSynthetic English criterion\n"
        "### tr\nSentetik ölçüt\n",
    )
    original = start_inspection(1, unit="Synthetic", kind="planned", report_lang="ru", ui_lang="en")
    (data / "criteria.md").write_text("## CLN05\n### en\nChanged criterion\n")
    criteria = item_criteria(1, "CLN05")
    assert criteria.criteria == "Synthetic English criterion"
    assert criteria.criteria_hash == hashlib.sha256(criteria.criteria.encode()).hexdigest()
    assert criteria.checklist_version == original.checklist_version
    assert criteria.lang == "en"
