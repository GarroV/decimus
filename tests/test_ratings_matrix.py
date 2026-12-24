"""Weekly matrix calculations: scope, weighting, cross-month weeks and missing counts."""

from datetime import date

import pytest

from src.db import ratings_read as read
from src.ratings import matrix
from src.ratings.periods import month_period, quarter_period
from src.ratings.summary import Fact

START, END = date(2026, 9, 28), date(2026, 10, 4)
TODAY = date(2026, 12, 9)
COUNTRIES = (
    read.CountryRow("RS", "Сербия", "Serbia", "Demo A", True),
    read.CountryRow("TR", "Турция", "Turkey", "Demo A", True),
)


def score(unit, value, country="RS", start=START, end=END):
    return Fact(unit, f"Demo {unit}", country, "rko", 1, start, value, end)


def collection(unit, restaurant, delivery, start=START, end=END):
    return read.CollectionFact(unit, f"Demo {unit}", "RS", start, end, restaurant, delivery)


def test_country_and_network_averages_weight_pizzerias_not_countries():
    facts = (score("a", 100), score("b", 80), score("c", 30, "TR"), score("x", 0, "XX"))
    grid = matrix.build_scores(facts, COUNTRIES, month_period(2026, 9), TODAY)
    assert grid.average == (70,)
    assert {r.country: r.values for r in grid.rows} == {"RS": (90,), "TR": (30,)}
    units = matrix.build_scores(facts, COUNTRIES, month_period(2026, 9), TODAY, mode="units")
    assert [(r.unit, r.values) for r in units.rows] == [("a", (100,)), ("b", (80,)), ("c", (30,))]


def test_boundary_week_once_in_last_visible_month_but_in_both_month_views():
    facts = (score("a", 90),)
    quarter = matrix.build_scores(facts, COUNTRIES, quarter_period(2026, 4), TODAY)
    assert len(quarter.weeks) == 1
    assert quarter.months == ((date(2026, 10, 1), 1),)
    for month in (9, 10):
        grid = matrix.build_scores(facts, COUNTRIES, month_period(2026, month), TODAY)
        assert grid.average == (90,)
        assert grid.months == ((date(2026, month, 1), 1),)


def test_future_and_outside_period_are_excluded():
    facts = (score("a", 0, start=date(2026, 12, 14), end=date(2026, 12, 20)),)
    grid = matrix.build_scores(facts, COUNTRIES, month_period(2026, 12), TODAY)
    assert not grid.weeks
    assert matrix.view("injected") == "countries"


def test_collection_preserves_zero_and_uses_only_known_participants():
    facts = (
        collection("a", 0, 2),
        collection("b", 4, 0),
        collection("a", 3, 0, date(2026, 10, 5), date(2026, 10, 11)),
    )
    grid = matrix.build_collection(
        facts, COUNTRIES, month_period(2026, 10), TODAY, mode="restaurant"
    )
    assert grid.average == (2, 3)
    assert grid.zero_reports == (1, 0)
    assert grid.coverage == (50, 100)
    assert grid.participants == (2, 1)
    assert grid.rows[1].values == (4, None)
    delivery = matrix.build_collection(
        facts, COUNTRIES, month_period(2026, 10), TODAY, mode="delivery"
    )
    assert delivery.average == (1, 0)
    assert delivery.zero_reports == (1, 1)
    assert delivery.coverage == (50, 0)


@pytest.mark.parametrize(
    "value,tone",
    [
        (None, "empty"),
        (100, "perfect"),
        (95.5, "good"),
        (95.4, "mid"),
        (89.6, "mid"),
        (89.5, "low"),
        (79.6, "low"),
        (79.5, "bad"),
    ],
)
def test_reference_score_bands(value, tone):
    assert matrix.score_tone(value) == tone


def test_bulk_collection_read_has_scope_dates_and_empty_scope_short_circuit(monkeypatch):
    calls = []
    monkeypatch.setattr(
        read,
        "_rows",
        lambda sql, params: (
            calls.append((sql, params))
            or [
                ("a", "Demo a", "RS", START, END, 0, 2),
            ]
        ),
    )
    assert not read.collection_facts(countries=(), begin=START, end=END)
    assert not calls
    assert read.collection_facts(countries=("RS",), begin=START, end=END) == (
        collection("a", 0, 2),
    )
    sql, params = calls[0]
    assert params == (["RS"], START, END)
    assert "p.rating_type='rko'" in sql and "u.country_code=any(%s)" in sql


@pytest.mark.parametrize("mode", [matrix.RS_COUNTRIES, matrix.RS_UNITS])
def test_rs_uses_its_own_periods_month_ownership_and_pizzeria_weighting(mode):
    def rs(unit, value, country="RS", start=date(2026, 8, 31), end=date(2026, 9, 13)):
        return Fact(unit, f"Demo {unit}", country, "rs", 1, start, value, end)

    facts = (
        rs("a", 100),
        rs("b", 80),
        rs("c", 30, "TR"),
        rs("a", 0, start=date(2026, 9, 14), end=date(2026, 10, 4)),
        rs("foreign", 100, "XX"),
        score("other-kind", 1),
    )
    grid = matrix.build_scores(facts, COUNTRIES, month_period(2026, 9), TODAY, mode=mode)
    assert grid.rating_type == "rs" and grid.unit_view == matrix.RS_UNITS
    assert grid.by_country == (mode == matrix.RS_COUNTRIES)
    assert grid.average == (70, 0)
    assert grid.months == ((date(2026, 9, 1), 2),)
    assert [(w.begin, w.end) for w in grid.weeks] == [
        (date(2026, 8, 31), date(2026, 9, 13)),
        (date(2026, 9, 14), date(2026, 10, 4)),
    ]
    assert {r.unit for r in grid.rows} == ({""} if grid.by_country else {"a", "b", "c"})
    if not grid.by_country:
        assert next(r for r in grid.rows if r.unit == "b").values == (80, None)
    october = matrix.build_scores(facts, COUNTRIES, month_period(2026, 10), TODAY, mode=mode)
    assert not october.weeks  # The RS period ending 04.10 belongs only to September.


@pytest.mark.parametrize("mode", [matrix.RS_COUNTRIES, matrix.RS_UNITS])
def test_rs_load_requests_only_rs_with_the_selected_scope(monkeypatch, mode):
    calls = []

    def read_source(**kwargs):
        calls.append(kwargs)
        return (
            read.SourceRatingPeriod(
                "a",
                "Demo a",
                "RS",
                "rs",
                date(2026, 8, 31),
                date(2026, 9, 13),
                96,
                "Published",
                2,
            ),
        )

    monkeypatch.setattr(read, "source_rating_periods", read_source)
    monkeypatch.setattr(read, "score_facts", lambda **_: ())
    grid = matrix.load(COUNTRIES[:1], month_period(2026, 9), TODAY, mode=mode)
    assert grid.average == (96,) and grid.source == "dodois"
    assert calls == [
        {
            "rating_type": "rs",
            "countries": ("RS",),
            "begin": date(2026, 9, 1),
            "end": date(2026, 9, 30),
        }
    ]
