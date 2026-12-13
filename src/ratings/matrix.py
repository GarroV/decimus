"""RS/RKO period matrices and saved weekly restaurant/delivery collection.

The same source facts and per-pizzeria means as the rating screens are reused.
No source data is imported from the visual reference. Missing assignments stay
unknown; collection coverage describes saved participants, not mandatory units.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from statistics import fmean

from src.db import ratings_read as read
from src.domain.dodois_metrics import rating_months

from . import source_periods
from .model import RKO, RS
from .periods import ReportPeriod
from .summary import Fact, group_average

COUNTRIES = "countries"
UNITS = "units"
RS_COUNTRIES = "rs_countries"
RS_UNITS = "rs_units"
RESTAURANT = "restaurant"
DELIVERY = "delivery"
VIEWS = (COUNTRIES, UNITS, RS_COUNTRIES, RS_UNITS, RESTAURANT, DELIVERY)
COUNTRY_VIEWS = (COUNTRIES, RS_COUNTRIES)


def score_kind(mode: str) -> str:
    return RS if mode in (RS_COUNTRIES, RS_UNITS) else RKO


@dataclass(frozen=True)
class Week:
    begin: date
    end: date
    month: date

    @property
    def key(self) -> str:
        return f"{self.begin.isoformat()}..{self.end.isoformat()}"


@dataclass(frozen=True)
class Row:
    country: str
    unit: str
    unit_name: str
    developer: str
    values: tuple[float | None, ...]


@dataclass(frozen=True)
class Matrix:
    mode: str
    weeks: tuple[Week, ...]
    months: tuple[tuple[date, int], ...]
    rows: tuple[Row, ...]
    average: tuple[float | None, ...]
    zero_reports: tuple[int | None, ...] = ()
    coverage: tuple[float | None, ...] = ()
    participants: tuple[int, ...] = ()
    source: str = ""

    @property
    def collection(self) -> bool:
        return self.mode in (RESTAURANT, DELIVERY)

    @property
    def rating_type(self) -> str:
        return score_kind(self.mode)

    @property
    def by_country(self) -> bool:
        return self.mode in COUNTRY_VIEWS

    @property
    def unit_view(self) -> str:
        return RS_UNITS if self.rating_type == RS else UNITS


def view(value: str | None) -> str:
    return value if value in VIEWS else COUNTRIES


def score_tone(value: float | None) -> str:
    """Reference score bands are evaluated at one decimal precision."""
    if value is None:
        return "empty"
    shown = round(value, 1)
    if shown >= 100:
        return "perfect"
    if shown >= 95.5:
        return "good"
    if shown >= 89.6:
        return "mid"
    return "low" if shown >= 79.6 else "bad"


def _weeks(
    windows: Sequence[tuple[date, date]], period: ReportPeriod, *, kind: str = RKO
) -> tuple[Week, ...]:
    first = period.begin.replace(day=1)
    weeks = []
    for begin, end in sorted(set(windows)):
        visible = [m for m in rating_months(kind, begin, end) if first <= m <= period.end]
        # RKO boundary weeks appear once, in their last visible month; RS uses its owning month.
        if visible:
            weeks.append(Week(begin, end, visible[-1]))
    return tuple(weeks)


def _months(weeks: tuple[Week, ...]) -> tuple[tuple[date, int], ...]:
    result: dict[date, int] = {}
    for week in weeks:
        result[week.month] = result.get(week.month, 0) + 1
    return tuple(result.items())


def _order(row: Row) -> tuple[str, str, str, str]:
    return row.developer.casefold(), row.country, row.unit_name.casefold(), row.unit


def build_scores(
    facts: Sequence[Fact],
    countries: Sequence[read.CountryRow],
    period: ReportPeriod,
    today: date,
    *,
    mode: str = COUNTRIES,
    source: str = "",
) -> Matrix:
    metadata = {c.code: c for c in countries}
    kind = score_kind(mode)
    own = tuple(
        f
        for f in facts
        if f.rating_type == kind
        and f.country in metadata
        and f.begin_on <= min(period.end, today)
        and (f.end_on or f.begin_on) >= period.begin
    )
    weeks = _weeks([(f.begin_on, f.end_on or f.begin_on) for f in own], period, kind=kind)
    by_week: dict[tuple[date, date], list[Fact]] = defaultdict(list)
    for fact in own:
        by_week[(fact.begin_on, fact.end_on or fact.begin_on)].append(fact)
    buckets = [by_week[(w.begin, w.end)] for w in weeks]
    total = tuple(group_average(bucket, kind, tuple(metadata)) for bucket in buckets)
    rows = []
    if mode in COUNTRY_VIEWS:
        for country in countries:
            rows.append(
                Row(
                    country.code,
                    "",
                    "",
                    country.developer or "",
                    tuple(group_average(bucket, kind, (country.code,)) for bucket in buckets),
                )
            )
    else:
        units = {(f.country, f.unit, f.unit_name) for f in own}
        for country_code, unit, name in sorted(units):
            rows.append(
                Row(
                    country_code,
                    unit,
                    name,
                    metadata[country_code].developer or "",
                    tuple(
                        group_average([f for f in bucket if f.unit == unit], kind, (country_code,))
                        for bucket in buckets
                    ),
                )
            )
    return Matrix(
        mode, weeks, _months(weeks), tuple(sorted(rows, key=_order)), total, source=source
    )


def build_collection(
    facts: Sequence[read.CollectionFact],
    countries: Sequence[read.CountryRow],
    period: ReportPeriod,
    today: date,
    *,
    mode: str,
) -> Matrix:
    metadata = {c.code: c for c in countries}
    own = tuple(
        f
        for f in facts
        if f.country in metadata
        and f.begin_on <= min(period.end, today)
        and f.end_on >= period.begin
    )
    weeks = _weeks([(f.begin_on, f.end_on) for f in own], period)
    values = {(f.unit, f.begin_on, f.end_on): float(getattr(f, mode)) for f in own}
    units = sorted({(f.country, f.unit, f.unit_name) for f in own})
    rows = tuple(
        sorted(
            (
                Row(
                    country,
                    unit,
                    name,
                    metadata[country].developer or "",
                    tuple(values.get((unit, week.begin, week.end)) for week in weeks),
                )
                for country, unit, name in units
            ),
            key=_order,
        )
    )
    average, zeros, coverage, participants = [], [], [], []
    for i, _ in enumerate(weeks):
        known = [v for r in rows if (v := r.values[i]) is not None]
        average.append(fmean(known) if known else None)
        zeros.append(sum(v == 0 for v in known) if known else None)
        coverage.append(sum(v > 0 for v in known) / len(known) * 100 if known else None)
        participants.append(len(known))
    return Matrix(
        mode,
        weeks,
        _months(weeks),
        rows,
        tuple(average),
        tuple(zeros),
        tuple(coverage),
        tuple(participants),
        "sheet",
    )


def load(
    countries: Sequence[read.CountryRow], period: ReportPeriod, today: date, *, mode: str
) -> Matrix:
    codes = tuple(c.code for c in countries)
    mode = view(mode)
    if mode in (RESTAURANT, DELIVERY):
        facts = read.collection_facts(
            countries=codes, begin=period.begin, end=min(period.end, today)
        )
        return build_collection(facts, countries, period, today, mode=mode)
    source = source_periods.load(score_kind(mode), codes, period, today)
    return build_scores(source.facts, countries, period, today, mode=mode, source=source.source)
