"""One source statement preserves monthly values, history, access and decimal precision."""

# ruff: noqa: F811

from contextlib import contextmanager
from dataclasses import asdict
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from conftest import requires_db
from test_db_dodois_metrics import А, В, пиццерии  # noqa: F401

from src.db import dodois_metrics as dm
from src.db import dodois_metrics_store as store
from src.db import quality_read, request_memo
from src.db import quality_snapshot as snapshots
from src.db.errors import DbError
from src.db.reach import Reach
from src.domain.dodois_metrics import AggregatorMonth, KrRow, RatingPeriod, SalesRow
from src.ratings import quality_data

pytestmark = requires_db
SEPTEMBER, OCTOBER = date(2026, 9, 1), date(2026, 10, 1)


def test_single_source_statement_matches_months_and_carry(пиццерии, monkeypatch):
    store.replace_sales(
        SEPTEMBER,
        [А, В],
        [SalesRow(uid, "MobileApp", "Delivery", 2, Decimal("123.4567"), "EUR") for uid in (А, В)],
    )
    store.replace_aggregators(
        SEPTEMBER, [А, В], [AggregatorMonth(uid, "Wolt", 1) for uid in (А, В)]
    )
    store.replace_kr(
        SEPTEMBER, [А, В], [KrRow(uid, Decimal("4.2345"), 3, None, 0) for uid in (А, В)]
    )
    store.replace_rating_periods(
        SEPTEMBER,
        date(2026, 11, 1),
        [А, В],
        [
            RatingPeriod(uid, kind, date(2026, 9, 28), date(2026, 10, 4), Decimal("90.12"), None)
            for uid in (А, В)
            for kind in ("rko", "rs")
        ],
    )
    reach, countries, months = Reach("HQ", None, None), ("BG", "RS"), (SEPTEMBER, OCTOBER)
    with request_memo.scope():
        before = quality_data.load_period(reach, countries, months, with_audit=False)
        before = {code: asdict(value) for code, value in before.items()}
    statements = []
    reading = snapshots.reading

    @contextmanager
    def recorded(*args, **kwargs):
        with reading(*args, **kwargs) as conn:

            def execute(sql, params=None):
                statements.append(sql)
                return conn.execute(sql, params)

            yield SimpleNamespace(execute=execute)

    monkeypatch.setattr(snapshots, "reading", recorded)
    with request_memo.scope():
        snapshots.prepare(reach, countries, months, audit=False)
        assert len([sql for sql in statements if "quality-source-snapshot" in sql]) == 1
        assert "inspections" not in statements[-1]

        def unexpected(*args, **kwargs):
            raise AssertionError("Prepared quality must not read another source")

        for name in ("unit_sales", "unit_aggregator_orders", "unit_kr", "unit_rating_periods"):
            monkeypatch.setattr(dm, name, unexpected)
        monkeypatch.setattr(quality_read, "history_candidates", unexpected)
        after = quality_data.load_period(reach, countries, months, with_audit=False)
        assert {code: asdict(value) for code, value in after.items()} == before
        assert snapshots.find(reach, ("PL",), OCTOBER, audit=False) is None
        assert snapshots.find(reach, ("BG",), OCTOBER, audit=True) is None
    with request_memo.scope():
        assert snapshots.find(reach, countries, OCTOBER, audit=False) is None


def test_snapshot_refuses_out_of_scope_and_empty_scope_reads_nothing(monkeypatch):
    reach = Reach("partner", ("partner",), ("BG",))
    with pytest.raises(DbError):
        snapshots.read(reach, ("RS",), (SEPTEMBER,), audit=True)
    monkeypatch.setattr(
        snapshots, "reading", lambda *_: pytest.fail("Empty scope accessed database")
    )
    assert not snapshots.read(reach, (), (SEPTEMBER,), audit=False).months
