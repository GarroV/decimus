"""Месячный ввод агрегаторов: шкала, даты, приоритет, названия из Dodo IS."""

from datetime import date
from decimal import Decimal as D

import pytest

from src.db.dodois_metrics import UnitAggregatorOrders
from src.domain.quality_manual import observation
from src.ratings import quality_data as qd


def form(**changes):
    return {
        "unit": "a" * 32,
        "country": "PL",
        "aggregator": "uber_eats",
        "month": "2026-11-01",
        "observed_on": "2026-11-30",
        "score": "4,5",
        "scale": "5",
        "revision": "0",
        **changes,
    }


def test_manual_observation_accepts_comma_and_withdrawal():
    assert observation(form(), date(2026, 12, 10)).score == D("4.5")
    assert observation(form(score=""), date(2026, 12, 10)).score is None


@pytest.mark.parametrize(
    "changes",
    [
        {"score": "NaN"},
        {"score": "Infinity"},
        {"score": "-1"},
        {"score": "6"},
        {"scale": "20"},
        {"observed_on": "2026-12-01"},
        {"month": "2026-11-15"},
        {"revision": "-1"},
        {"unit": "invalid"},
        {"aggregator": "../bad"},
    ],
)
def test_invalid_observation_is_rejected(changes):
    with pytest.raises(ValueError):
        observation(form(**changes), date(2026, 12, 10))


def test_justeat_and_uber_use_canonical_source_keys():
    assert qd.aggregator_id("JustEat") == "pyszne_pl"
    assert qd.aggregator_id("UberEats") == "uber_eats"
    u = "a" * 32
    unit = qd._unit(
        u,
        "Warsaw-1",
        "PL",
        scores=[],
        audit=None,
        maps=(),
        sales=[],
        agg_orders=[
            UnitAggregatorOrders(u, "JustEat", 100, None),
            UnitAggregatorOrders(u, "UberEats", 300, None),
        ],
        kr=None,
        agg_scores={"pyszne_pl": (D(5), 5), "uber_eats": (D(4), 5)},
        manual_keys=frozenset({"uber_eats"}),
    )
    assert unit.values["aggs"] == D("4.25")
    assert unit.values["agg_coverage"] == 1
    assert {a.name: a.manual for a in unit.aggs} == {"JustEat": False, "UberEats": True}
