"""Arbitrary country subsets stay scoped across URLs, repeated fields and saved preferences."""

from datetime import date

import pytest
from werkzeug.datastructures import MultiDict

from src.db.ratings_read import CountryRow
from src.ratings import report
from src.ratings.periods import month_period
from src.web import ratings_scope


@pytest.fixture
def selection(monkeypatch):
    countries = tuple(CountryRow(c, c, c, None, True) for c in ("RS", "AM", "KG"))
    monkeypatch.setattr(
        report,
        "select",
        lambda args, **_: (
            report.Selection(args.get("group", "imf"), args.get("value"), month_period(2026, 10)),
            report.Choices((), countries, ()),
        ),
    )
    monkeypatch.setattr(ratings_scope.country_filter, "saved", lambda: ("RS",))


def test_repeated_checkboxes_choose_arbitrary_countries_without_changing_saved_preference(
    selection,
):
    result = ratings_scope.resolve(
        MultiDict([("countries", ""), ("countries", "AM"), ("countries", "KG")]),
        today=date(2026, 12, 10),
    )
    assert result.selected == ("AM", "KG") and result.saved == ("RS",)
    assert tuple(c.code for c in result.choices.countries) == ("AM", "KG")
    assert result.query == "AM,KG" and result.mode == "custom"


def test_navigation_csv_is_the_same_selection_and_drops_unknown_codes(selection):
    result = ratings_scope.resolve({"countries": "kg,AM,XX,AM"}, today=date(2026, 12, 10))
    assert result.selected == ("AM", "KG")
    assert result.query == "AM,KG"


def test_empty_or_unavailable_selection_does_not_silently_show_all(selection):
    for value in ("", "ZZ"):
        result = ratings_scope.resolve({"countries": value}, today=date(2026, 12, 10))
        assert not result.choices.countries and result.query == ""


def test_all_selection_remains_all_and_legacy_single_country_has_one_checkmark(selection):
    result = ratings_scope.resolve({"countries": "RS,AM,KG"}, today=date(2026, 12, 10))
    assert result.mode == "all" and result.query is None
    legacy = ratings_scope.resolve(
        {"group": "country", "value": "AM", "scope": "all"}, today=date(2026, 12, 10)
    )
    assert legacy.selected == ("AM",)
    assert legacy.selection.group == "country" and legacy.selection.value == "AM"


def test_history_controls_keep_the_complete_applied_subset(monkeypatch):
    from ratings_page import клиент, подготовить

    from src.db import inspection_timeline as store
    from src.web import inspection_timeline
    from src.web import ratings as screen

    подготовить(monkeypatch)
    countries = tuple(CountryRow(c, c, c, None, True) for c in ("RS", "AM", "KG"))
    monkeypatch.setattr(
        report,
        "select",
        lambda args, **_: (
            report.Selection("imf", None, month_period(2026, 10)),
            report.Choices((), countries, ()),
        ),
    )
    monkeypatch.setattr(ratings_scope.country_filter, "saved", lambda: ())
    days = (store.Day(date(2026, 10, 5), 1, 90),)
    timeline = inspection_timeline.build(days, {}, today=date(2026, 12, 10), lang="ru")
    calls = []

    def load(**kwargs):
        calls.append(kwargs["countries"])
        return timeline

    monkeypatch.setattr(screen.inspection_timeline, "load", load)
    for client in клиент(monkeypatch):
        response = client.get("/ratings/inspections?countries=&countries=RS&countries=KG&scope=all")
        assert response.status_code == 200
        html = response.get_data(as_text=True)
    assert calls == [("RS", "KG")]
    import re

    controls = re.search(r'<form[^>]*class="ih-controls".*?</form>', html, re.S)
    assert controls is not None
    assert 'name="countries" value="RS,KG"' in controls.group(0)
    assert 'name="countries" value=""' not in controls.group(0)


def test_country_detail_picker_matches_the_country_in_the_path(monkeypatch):
    from ratings_page import клиент, подготовить

    подготовить(monkeypatch)
    countries = (
        CountryRow("RS", "Сербия", "Serbia", None, True),
        CountryRow("AM", "Армения", "Armenia", None, True),
    )
    monkeypatch.setattr(
        report,
        "select",
        lambda args, **_: (
            report.Selection("imf", None, month_period(2026, 10)),
            report.Choices((), countries, ()),
        ),
    )
    monkeypatch.setattr(ratings_scope.country_filter, "saved", lambda: ())
    for client in клиент(monkeypatch):
        response = client.get("/ratings/country/RS/overview?scope=all")
        assert response.status_code == 200
        html = response.get_data(as_text=True)
    assert 'name="countries" value="RS" checked' in html
    assert 'name="countries" value="AM" checked' not in html
    assert 'class="input input--sm">Сербия</summary>' in html
