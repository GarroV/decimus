"""Network comparison reads each Dodo IS source once per month, with the same values."""

from datetime import date
from decimal import Decimal

from src.db import dodois_metrics as dm
from src.db.reach import Reach
from src.ratings import quality_data as data


def test_month_batches_countries_without_mixing_their_metrics(monkeypatch):
    month = date(2026, 12, 1)
    countries = ("PL", "RS", "GE")
    ids = dict(zip(countries, ("a" * 32, "b" * 32, "c" * 32), strict=True))
    monkeypatch.setattr(
        data.quality_read,
        "unit_names",
        lambda scope: tuple((uid, code, code) for code, uid in ids.items() if code in scope),
    )
    monkeypatch.setattr(data.quality_read, "period_scores", lambda *a: ())
    monkeypatch.setattr(data.agg_store, "units", lambda *a: ())
    monkeypatch.setattr(data.agg_store, "latest", lambda *a, **kw: ())
    monkeypatch.setattr(data.quality_manual, "monthly", lambda *a: ())
    monkeypatch.setattr(data, "_month_maps", lambda *a: ({}, {}))
    monkeypatch.setattr(data, "_connected", lambda: frozenset(countries))
    calls = []

    def reader(kind):
        def read(scope, selected_month):
            scope = (scope,) if isinstance(scope, str) else tuple(scope)
            assert selected_month == month
            calls.append((kind, scope))
            if kind == "sales":
                return [
                    dm.UnitSales(ids[code], "MobileApp", "Delivery", i + 1, Decimal(100 + i), "EUR")
                    for i, code in enumerate(countries)
                    if code in scope
                ]
            if kind == "kr":
                return [
                    dm.UnitKr(ids[code], Decimal(3 + i), i + 1, None, 0)
                    for i, code in enumerate(countries)
                    if code in scope
                ]
            return []

        return read

    for name, kind in (
        ("unit_sales", "sales"),
        ("unit_aggregator_orders", "orders"),
        ("unit_kr", "kr"),
        ("unit_rating_periods", "ratings"),
    ):
        monkeypatch.setattr(dm, name, reader(kind))

    found = data._load_month(Reach("HQ", None, None), countries, month, with_audit=False)
    assert len(calls) == 4, f"Expected four source reads, got {len(calls)}: {calls}"
    for i, code in enumerate(countries):
        assert len(found[code].units) == 1
        unit = found[code].units[0]
        assert unit.dodo_id == ids[code]
        assert unit.values["kr"] == Decimal(3 + i)
        assert unit.values["rev_delivery"] == Decimal(100 + i)

    calls.clear()
    scoped = data._load_month(Reach("HQ", None, ("RS",)), ("RS",), month, with_audit=False)
    assert tuple(scoped) == ("RS",)
    assert all(scope == ("RS",) for _, scope in calls)
    assert tuple(u.dodo_id for u in scoped["RS"].units) == (ids["RS"],)
