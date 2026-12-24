"""Страна усредняет готовые рейтинги пиццерий, независимо от продаж и отзывов."""

from datetime import date
from decimal import Decimal as D

from src.db.quality_read import PeriodScore
from src.ratings import quality_data as qd


def unit(uid, *, rko="100", rs="100", audit="100", maps="5", reviews=10):
    scores = [PeriodScore(uid, uid, "PL", "rko", D(rko), 5, None)]
    if rs is not None:
        scores.append(PeriodScore(uid, uid, "PL", "rs", D(rs), None, None))
    return qd._unit(
        uid,
        uid,
        "PL",
        scores=scores,
        audit=None if audit is None else D(audit),
        maps=(("Google", D(maps), reviews),),
        sales=[],
        agg_orders=[],
        kr=None,
        agg_scores={},
    )


def test_country_averages_finished_totals_and_maps_equally():
    first = unit("a", maps="5", reviews=1)
    second = unit("b", rko="60", rs="80", audit="40", maps="1", reviews=1000)
    country = qd._country("PL", [first, second], "PLN", qd.DODOIS_OK)
    expected_second = D("0.5") * (D(17) / 7) + D("0.25") * 4 + D("0.25") * 2
    assert first.values["total"] == 5
    assert second.values["total"] == expected_second
    assert country.values["total"] == (D(5) + expected_second) / 2
    assert country.values["maps"] == 3
    assert country.values["rs"] == 90 and country.values["audit"] == 70


def test_missing_history_is_not_zero_or_a_complete_total():
    ready, missing = unit("a"), unit("b", audit=None)
    country = qd._country("PL", [ready, missing], None, qd.DODOIS_OK)
    assert missing.values["total"] is None
    assert country.values["total"] == 5
    assert country.values["total_coverage"] == D("0.5")


def test_missing_rs_carries_last_value_and_new_value_wins():
    old, current = unit("a", rs="60"), unit("a", rs=None)
    before = {"PL": qd._country("PL", [old], None, qd.DODOIS_OK)}
    now = {"PL": qd._country("PL", [current], None, qd.DODOIS_OK)}
    carried = qd.carry_blocks(now, before, date(2026, 8, 1))["PL"].units[0]
    assert carried.values["rs"] == 60
    assert carried.values["total"] == D("4.5")
    assert carried.carried == (("rs", date(2026, 8, 1)),)
    fresh = {"PL": qd._country("PL", [unit("a", rs="80")], None, qd.DODOIS_OK)}
    assert qd.carry_blocks(fresh, before, date(2026, 8, 1))["PL"].values["rs"] == 80


def test_empty_current_month_carries_lko_and_rs_together():
    old = unit("a", rs="60")
    empty = qd._unit(
        "a",
        "a",
        "PL",
        scores=[],
        audit=D(80),
        maps=(),
        sales=[],
        agg_orders=[],
        kr=None,
        agg_scores={},
    )

    def country(u):
        return {"PL": qd._country("PL", [u], None, qd.DODOIS_OK)}

    got = qd.carry_blocks(country(empty), country(old), date(2026, 8, 1))["PL"].units[0]
    assert got.values["lko"] == 5 and got.values["rs"] == 60
    assert got.values["total"] == D("4.25")
