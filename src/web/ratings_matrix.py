"""Presentation hierarchy for the weekly rating matrix, using existing rating scope."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from itertools import groupby

from src.db.ratings_read import CountryRow
from src.ratings import matrix
from src.ratings.periods import ReportPeriod


@dataclass(frozen=True)
class GridRow:
    data: matrix.Row
    developer_span: int
    country_span: int


@dataclass(frozen=True)
class View:
    data: matrix.Matrix
    rows: tuple[GridRow, ...]
    show_developers: bool


def load(
    countries: Sequence[CountryRow], period: ReportPeriod, today: date, *, mode: str, is_hq: bool
) -> View:
    data = matrix.load(countries, period, today, mode=mode)
    rows = []
    # Prepare merged cells after applying the selected country scope.
    for _, developer_rows in groupby(data.rows, key=lambda r: r.developer if is_hq else ""):
        group = list(developer_rows)
        developer_first = True
        for _, country_rows in groupby(group, key=lambda r: r.country):
            country = list(country_rows)
            for i, row in enumerate(country):
                rows.append(
                    GridRow(
                        row, len(group) if developer_first else 0, len(country) if i == 0 else 0
                    )
                )
                developer_first = False
    return View(data, tuple(rows), is_hq)
