"""Pizzeria comparison from the exact source facts already loaded by the overview."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from src.ratings.model import RKO, RS
from src.ratings.summary import Fact, delta, unit_averages


@dataclass(frozen=True)
class UnitRow:
    unit: str
    name: str
    code: str
    rs: float | None
    rko: float | None
    rs_delta: float | None
    rko_delta: float | None


def build(sources: Sequence[tuple[str, Sequence[Fact], Sequence[Fact]]]) -> tuple[UnitRow, ...]:
    names = {
        fact.unit: (fact.unit_name, fact.country) for _, current, _ in sources for fact in current
    }
    now = {kind: unit_averages(current, kind) for kind, current, _ in sources}
    before = {kind: unit_averages(previous, kind) for kind, _, previous in sources}
    rows = (
        UnitRow(
            unit,
            name,
            code,
            now.get(RS, {}).get(unit),
            now.get(RKO, {}).get(unit),
            delta(now.get(RS, {}).get(unit), before.get(RS, {}).get(unit)),
            delta(now.get(RKO, {}).get(unit), before.get(RKO, {}).get(unit)),
        )
        for unit, (name, code) in names.items()
    )
    return tuple(sorted(rows, key=lambda row: (row.rs is None, -(row.rs or 0), row.name, row.unit)))
