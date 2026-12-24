"""Название канала Dodo IS «YandexEats» и сборщик `yandex_eda` — один источник (backlog#2488)."""

from decimal import Decimal as D

import pytest

from src.db.dodois_metrics import UnitAggregatorOrders
from src.ratings import quality_data as qd


@pytest.mark.parametrize("name", ["YandexEats", "Yandex Eats", "yandex_eda", "YandexEda"])
def test_yandex_name_variants_map_to_collector_key(name):
    assert qd.aggregator_id(name) == "yandex_eda"


def test_yandex_score_takes_part_in_unit_average_with_order_weight():
    u = "b" * 32
    unit = qd._unit(
        u,
        "Minsk-1",
        "BY",
        scores=[],
        audit=None,
        maps=(),
        sales=[],
        agg_orders=[
            UnitAggregatorOrders(u, "YandexEats", 300, None),
            UnitAggregatorOrders(u, "Wolt", 100, None),
        ],
        kr=None,
        agg_scores={"yandex_eda": (D(4), 5), "wolt": (D(5), 5)},
    )
    by_key = {line.key: line for line in unit.aggs}
    assert by_key["yandex_eda"].score == D(4)
    assert by_key["yandex_eda"].orders == 300
    # (4*300 + 5*100) / 400 = 4.25
    assert unit.values["aggs"] == D("4.25")
