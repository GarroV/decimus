"""Свёртка оценок пиццерий в кластер (D817): зоны, средние, изменение, «блок ниже 4.0»."""

from decimal import Decimal as D

from src.domain import quality_clusters as qc


def unit(uid, total=None, lko=None, rs=None, audit=None, before=None):
    now = {"total": total, "lko": lko, "rs_adj": rs, "audit_adj": audit}
    return qc.Unit(uid, uid, "PL", now, {"total": before} if before is not None else None)


def test_zone_boundaries_and_missing_total():
    assert qc.zone(unit("a", D("4.5")).now, True) == qc.GOOD
    assert qc.zone(unit("a", D("4.49")).now, True) == qc.WATCH
    assert qc.zone(unit("a", D("4.0")).now, True) == qc.WATCH
    assert qc.zone(unit("a", D("3.99")).now, True) == qc.RISK
    assert qc.zone(unit("a", None, lko=D("4.8")).now, True) == qc.PARTIAL
    assert qc.zone(unit("a").now, True) == qc.NODATA


def test_total_hidden_without_audit_right():
    assert qc.zone(unit("a", D("4.8"), lko=D("4.8")).now, False) == qc.PARTIAL


def test_summary_averages_only_present_values_and_counts_zones():
    units = [
        unit("a", D("4.6"), D("4.6"), D("4.0"), D("5.0"), before=D("4.4")),
        unit("b", D("4.2"), D("4.4"), D("3.6"), D("4.4"), before=D("4.3")),
        unit("c", None, D("4.8"), D("2.0")),
        unit("d"),
    ]
    s = qc.summarize(units, True)
    assert s.units == 4 and s.with_total == 2
    assert s.total == D("4.4")
    assert s.delta == D("4.4") - D("4.35")
    assert s.blocks["rs"] == (D("4.0") + D("3.6") + D("2.0")) / 3
    assert s.zones == {"good": 1, "watch": 1, "risk": 0, "partial": 1, "nodata": 1}
    assert s.weak == 2  # b: РС 3.6; c: РС 2.0 без итога — тоже считается


def test_empty_selection_is_empty_not_zero():
    s = qc.summarize([], True)
    assert s.total is None and s.delta is None and s.blocks["lko"] is None


def test_order_puts_missing_totals_last_partial_before_nodata():
    units = [
        unit("nodata"),
        unit("partial", None, D("4.9"), D("3.0")),
        unit("hi", D("4.9")),
        unit("lo", D("3.8")),
    ]
    assert [u.id for u in qc.ordered(units, True)] == ["lo", "hi", "partial", "nodata"]


def test_movers_and_weak_blocks():
    units = [
        unit("up", D("4.8"), before=D("4.2")),
        unit("down", D("4.0"), D("4.5"), D("2.2"), D("4.0"), before=D("4.6")),
        unit("flat", D("4.5"), before=D("4.5")),
    ]
    assert [u.id for u in qc.movers(units, True, up=True)] == ["up"]
    assert [u.id for u in qc.movers(units, True, up=False)] == ["down"]
    assert [(u.id, k, v) for u, k, v in qc.weak_blocks(units, True)] == [("down", "rs", D("2.2"))]
