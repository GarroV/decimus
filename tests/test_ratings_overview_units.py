"""Pizzeria breakdown uses per-unit source means and honest missing comparisons."""

from datetime import date

from src.ratings.summary import Fact
from src.web.ratings_overview import build


def fact(unit, kind, value):
    return Fact(unit, "Demo " + unit, "RS", kind, 1, date(2026, 10, 1), value)


def test_unit_breakdown_combines_sources_and_preserves_missing_ratings():
    rows = build(
        (
            (
                "rs",
                (fact("a", "rs", 80), fact("a", "rs", 100), fact("b", "rs", 70)),
                (fact("a", "rs", 80),),
            ),
            ("rko", (fact("a", "rko", 95), fact("c", "rko", 60)), ()),
        )
    )
    by_unit = {r.unit: r for r in rows}
    assert by_unit["a"].rs == 90 and by_unit["a"].rko == 95 and by_unit["a"].rs_delta == 10
    assert by_unit["a"].rko_delta is None
    assert by_unit["b"].rko is None and by_unit["c"].rs is None
    assert [r.unit for r in rows] == ["a", "b", "c"]
