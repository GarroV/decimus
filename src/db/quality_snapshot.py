"""Typed quality sources from one SQL statement; lifetime is one read request."""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from src.domain.dodois_metrics import in_rating_month

from . import agg_store, quality_read, request_memo
from . import dodois_metrics as dm
from .errors import DbError
from .maps_reviews_store import MonthlyStats
from .quality_manual import ManualRating
from .quality_snapshot_sql import query
from .reach import Reach, require_reach
from .reading import reading


@dataclass(frozen=True)
class MonthSources:
    scores: tuple[quality_read.PeriodScore, ...]
    sales: tuple[dm.UnitSales, ...]
    orders: tuple[dm.UnitAggregatorOrders, ...]
    kr: tuple[dm.UnitKr, ...]
    periods: tuple[dm.UnitRatingPeriod, ...]
    audits: Mapping[str, quality_read.AuditObservation]
    audit_countries: Mapping[str, str]
    aggregators: tuple[agg_store.LatestRating, ...]
    manual: tuple[ManualRating, ...]


class MonthIndex(Mapping[date, MonthSources]):
    """Decode a historical month only if the domain actually needs it for carry-forward."""

    def __init__(self, raw: dict[str, Any]) -> None:
        self._raw = raw
        self._months = frozenset(_day(month) for month in raw["months"])
        self._loaded: dict[date, MonthSources] = {}

    def __iter__(self) -> Iterator[date]:
        return iter(self._months)

    def __len__(self) -> int:
        return len(self._months)

    def __contains__(self, month: object) -> bool:
        return month in self._months

    def __getitem__(self, month: date) -> MonthSources:
        if month not in self._months:
            raise KeyError(month)
        if month not in self._loaded:
            self._loaded[month] = _month(_selected(self._raw, month), month)
        return self._loaded[month]


@dataclass(frozen=True)
class Snapshot:
    reach: Reach
    countries: frozenset[str]
    requested: frozenset[date]
    audit: bool
    names: Mapping[str, tuple[str, str]]
    months: Mapping[date, MonthSources]
    maps: tuple[tuple[str, MonthlyStats], ...]
    connected: frozenset[str]
    history: tuple[tuple[str, str, date], ...]

    def candidates(
        self, before: date, missing: Mapping[str, Sequence[str]]
    ) -> dict[date, frozenset[tuple[str, str]]]:
        wanted = {key: set(units) for key, units in missing.items()}
        found: dict[date, set[tuple[str, str]]] = defaultdict(set)
        for unit, block, month in self.history:
            if month < before and unit in wanted.get(block, ()):
                found[month].add((unit, block))
        return {month: frozenset(pairs) for month, pairs in found.items()}


def _day(value: Any) -> date:
    return date.fromisoformat(str(value))


def _optional_day(value: Any) -> date | None:
    return None if value is None else _day(value)


def _decimal(value: Any) -> Decimal | None:
    return None if value is None else Decimal(value)


def _selected(raw: dict[str, Any], month: date) -> dict[str, Any]:
    start, after = month.isoformat(), quality_read.next_month(month).isoformat()
    previous = (month - timedelta(days=1)).replace(day=1).isoformat()
    until = (quality_read.next_month(month) - timedelta(days=1)).isoformat()
    selected = dict(raw["months"][start])
    for key in ("sales", "orders", "kr", "manual"):
        selected[key] = [row[1:] for row in raw[key] if row[0] == start]
    selected["periods"] = [row for row in raw["periods"] if previous <= row[2] < after]
    selected["scores"] = [
        row
        for row in raw["scores"]
        if (
            (row[7] < after and (row[8] or (_day(row[7]) + timedelta(days=6)).isoformat()) >= start)
            if row[3] == "rko"
            else start <= row[7] < after
        )
    ]
    # Preserve the original point ordering: the last point of an aggregator/unit wins.
    latest: dict[tuple[str, str], list[Any]] = {}
    for row in raw["aggregators"]:
        point = (row[1], row[7])
        if row[6] <= until and (point not in latest or row[6] > latest[point][6]):
            latest[point] = row[:7]
    selected["aggregators"] = [latest[key] for key in sorted(latest)]
    return selected


def _month(value: dict[str, Any], month: date) -> MonthSources:
    periods = tuple(
        dm.UnitRatingPeriod(str(u), kind, _day(start), _day(end), Decimal(rate), status, checks)
        for u, kind, start, end, rate, status, checks in value["periods"]
    )
    return MonthSources(
        scores=tuple(
            quality_read.PeriodScore(
                str(u),
                name,
                cc,
                kind,
                Decimal(score),
                collected,
                checks,
                _optional_day(start),
                _optional_day(end),
                status,
            )
            for u, name, cc, kind, score, collected, checks, start, end, status in value["scores"]
        ),
        sales=tuple(
            dm.UnitSales(str(u), source, channel, n, Decimal(rev), currency)
            for u, source, channel, n, rev, currency in value["sales"]
        ),
        orders=tuple(
            dm.UnitAggregatorOrders(str(u), agg, n, _decimal(rev))
            for u, agg, n, rev in value["orders"]
        ),
        kr=tuple(
            dm.UnitKr(str(u), _decimal(dine), dn, _decimal(delivery), rn)
            for u, dine, dn, delivery, rn in value["kr"]
        ),
        periods=tuple(
            p for p in periods if in_rating_month(p.kind, p.period_from, p.period_to, month)
        ),
        audits={
            str(u): quality_read.AuditObservation(
                Decimal(pct), str(iid), _day(day), Decimal(original)
            )
            for u, pct, iid, day, original, _cc in value["audits"]
        },
        audit_countries={str(u): cc for u, _pct, _iid, _day, _original, cc in value["audits"]},
        aggregators=tuple(
            agg_store.LatestRating(cc, agg, str(u), float(score), scale, votes, _day(day))
            for cc, agg, u, score, scale, votes, day in value["aggregators"]
        ),
        manual=tuple(
            ManualRating(str(u), agg, _decimal(score), scale, _day(day), rev)
            for u, agg, score, scale, day, rev in value["manual"]
        ),
    )


def read(
    reach: Reach, countries: Sequence[str], months: Sequence[date], *, audit: bool
) -> Snapshot:
    """The source statement sees one database snapshot; no original audit is changed."""
    require_reach(reach)
    if reach.countries is not None and not set(countries).issubset(reach.countries):
        raise DbError("Страны вне разрешённого охвата качества")
    if not countries or not months:
        return Snapshot(
            reach, frozenset(countries), frozenset(months), audit, {}, {}, (), frozenset(), ()
        )
    after = quality_read.next_month(max(months))
    params = {
        **reach.params(),
        "scope": list(countries),
        "slice": list(countries),
        "months": sorted(set(months)),
        "before": after,
        "until": after - timedelta(days=1),
    }
    with reading("единый снимок качества") as conn:
        # Scope the interactive-query setting to this transaction, not the connection pool.
        conn.execute("set local jit=off")
        row = conn.execute(query(audit=audit), params).fetchone()
    if row is None:
        raise DbError("Единый снимок качества не вернул ответ")
    value = json.loads(row[0], parse_float=Decimal)
    names = {str(u): (name, cc) for u, name, cc in value["names"]}
    for unit, name, cc in value["registry"]:
        if not agg_store.is_test_unit(name):
            names.setdefault(str(unit), (name, cc))
    stats: dict[int, dict[str, dict[date, tuple[int, Decimal]]]] = defaultdict(
        lambda: defaultdict(dict)
    )
    for provider, unit, month, count, total in value["maps"]:
        stats[provider][str(unit)][_day(month)] = (count, Decimal(total))
    floors = {key: _optional_day(day) for key, day in value["floors"]}
    return Snapshot(
        reach,
        frozenset(countries),
        frozenset(months),
        audit,
        names,
        MonthIndex(value),
        tuple(
            (name, MonthlyStats(dict(stats[key]), floors.get(key)))
            for key, name in value["providers"]
        ),
        frozenset(value["connected"]),
        tuple((str(unit), block, _day(month)) for unit, block, month in value["history"]),
    )


def _prepared() -> list[Snapshot]:
    return request_memo.memoized("quality.source.snapshots", list)


def prepare(reach: Reach, countries: Sequence[str], months: Sequence[date], *, audit: bool) -> None:
    """Called once with the page's current and comparison months (or history's six)."""
    _prepared().append(read(reach, countries, months, audit=audit))


def find(reach: Reach, countries: Sequence[str], month: date, *, audit: bool) -> Snapshot | None:
    return next(
        (
            s
            for s in reversed(_prepared())
            if s.reach == reach
            and set(countries).issubset(s.countries)
            and month in s.months
            and (not audit or (s.audit and month in s.requested))
        ),
        None,
    )
