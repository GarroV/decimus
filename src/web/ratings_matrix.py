"""Compact country groups for rating period matrices; one pinned identity column."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from itertools import groupby

from src.db.ratings_read import CountryRow
from src.ratings import matrix
from src.ratings.periods import ReportPeriod


@dataclass(frozen=True)
class Group:
    country: str
    developer: str
    rows: tuple[matrix.Row, ...]


@dataclass(frozen=True)
class View:
    data: matrix.Matrix
    groups: tuple[Group, ...]
    show_developers: bool

    @property
    def rows(self) -> tuple[matrix.Row, ...]:
        return self.data.rows


def load(
    countries: Sequence[CountryRow], period: ReportPeriod, today: date, *, mode: str, is_hq: bool
) -> View:
    data = matrix.load(countries, period, today, mode=mode)
    groups = tuple(
        Group(country, rows[0].developer if is_hq else "", rows)
        for country, items in groupby(data.rows, key=lambda row: row.country)
        if (rows := tuple(items))
    )
    return View(data, groups, is_hq)
