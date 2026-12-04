# ruff: noqa: F811
"""PDF choices follow the pizzeria country on the card, panel and download route."""

import re
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from test_web_app import карточка, стенд, шапка  # noqa: F401

from src.db import country_report_langs
from src.web import inspections as data


@pytest.fixture
def report(monkeypatch):
    detail = карточка(шапка(unit_country="SI", report_lang="en"))
    monkeypatch.setattr(data, "load_card", lambda *a, **kw: detail)
    monkeypatch.setattr(data, "load_report", lambda *a, **kw: None)
    monkeypatch.setattr(
        country_report_langs,
        "langs_for",
        lambda country: ["ru", "en"] if country == "SI" else ["en", "tr"],
    )
    return detail


@pytest.mark.parametrize("path", ["/inspections/{id}", "/inspections?inspection={id}"])
def test_slovenian_card_and_panel_offer_one_pdf_menu_without_turkish(
    стенд, report, path, monkeypatch
):
    monkeypatch.setattr(
        data, "load_registry", lambda **kw: data.Registry((report.inspection,), True, ())
    )
    response = стенд.get(path.format(id=report.inspection.id))
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert html.count('class="pdf-menu"') == 1
    menu = re.search(r'<details class="pdf-menu".*?</details>', html, re.S).group()
    assert "Русский" in menu and "Английский" in menu
    assert "report_lang=tr" not in menu and "PDF TR" not in html


def test_country_that_offers_turkish_retains_it(стенд, report, monkeypatch):
    turkish = replace(report, inspection=replace(report.inspection, unit_country="TR"))
    monkeypatch.setattr(data, "load_card", lambda *a, **kw: turkish)
    html = стенд.get(f"/inspections/{report.inspection.id}").get_data(as_text=True)
    assert "report_lang=tr" in html and "Турецкий" in html


def test_unoffered_language_is_rejected_before_building_pdf(стенд, report, monkeypatch):
    monkeypatch.setattr(data, "ensure_report", lambda *a, **kw: pytest.fail("Unwanted translation"))
    assert (
        стенд.get(f"/inspections/{report.inspection.id}/report?report_lang=tr").status_code == 400
    )


@pytest.mark.parametrize(
    "requested,stored,expected",
    [("ru", "en", "ru"), ("en", "en", "en"), (None, "en", "en"), (None, "tr", "ru")],
)
def test_allowed_choice_is_used_in_pdf_and_filename(
    стенд, report, monkeypatch, requested, stored, expected
):
    report = replace(report, inspection=replace(report.inspection, report_lang=stored))
    monkeypatch.setattr(data, "load_card", lambda *a, **kw: report)
    selected = []
    monkeypatch.setattr(
        data,
        "ensure_report",
        lambda *a, **kw: (
            selected.append(kw["lang"])
            or SimpleNamespace(
                id="pdf",
                storage_path="pdf",
                content_type="application/pdf",
                created_at=datetime(2026, 12, 4, tzinfo=UTC),
                size_bytes=16,
            )
        ),
    )
    monkeypatch.setattr(data, "report_bytes", lambda ref: b"%PDF-1.7\nfixture")
    monkeypatch.setattr(data, "report_name", lambda head, *, lang: f"report-{lang}.pdf")
    response = стенд.get(
        f"/inspections/{report.inspection.id}/report"
        + (f"?report_lang={requested}" if requested else "")
    )
    assert response.status_code == 200
    assert selected == [expected]
    assert f"report-{expected}.pdf" in response.headers["Content-Disposition"]
