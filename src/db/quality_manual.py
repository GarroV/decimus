"""Ручные оценки агрегаторов: месячный приоритет над сборщиком и история изменений."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from src.domain.quality_manual import Observation

from .reach import Reach, require_reach
from .reading import reading
from .source_units import with_registry


@dataclass(frozen=True)
class ManualRating:
    unit: str
    aggregator: str
    score: Decimal | None
    scale: int
    observed_on: date
    revision: int


def monthly(countries: Sequence[str], month: date) -> tuple[ManualRating, ...]:
    """Последняя правка пары за месяц; пустое значение — снятый ручной приоритет."""
    if not countries:
        return ()
    with reading("ручные оценки агрегаторов") as conn:
        rows = conn.execute(
            "select distinct on (dodo_id, aggregator) dodo_id, aggregator, score, scale, "
            "observed_on, id from agg.manual_ratings where country_code = any(%s) "
            "and month = %s order by dodo_id, aggregator, id desc",
            (list(countries), month),
        ).fetchall()
    return tuple(ManualRating(str(u), a, s, scale, day, rev) for u, a, s, scale, day, rev in rows)


def save(value: Observation, *, reach: Reach, actor: str) -> None:
    """Охват проверяется повторно в транзакции; устаревшая форма не перетирает чужую правку."""
    scope = require_reach(reach)
    if scope.tenant != "HQ" or not 0 < len(actor.strip()) <= 200:
        raise ValueError("forbidden")
    if scope.countries is not None and value.country not in scope.countries:
        raise ValueError("forbidden")
    with reading("записать ручную оценку агрегатора", as_admin=True) as conn:
        with conn.transaction():
            found = conn.execute(
                with_registry("select 1 from source_units where dodo_id=%s and country_code=%s"),
                (value.unit, value.country),
            ).fetchone()
            if not found:
                raise ValueError("forbidden")
            conn.execute(
                "select pg_advisory_xact_lock(hashtextextended(%s, 148))",
                (f"{value.unit}:{value.aggregator}:{value.month}",),
            )
            latest = conn.execute(
                "select id from agg.manual_ratings where dodo_id=%s and aggregator=%s "
                "and month=%s order by id desc limit 1",
                (value.unit, value.aggregator, value.month),
            ).fetchone()
            if (latest[0] if latest else 0) != value.revision:
                raise ValueError("conflict")
            conn.execute(
                "insert into agg.manual_ratings "
                "(dodo_id,country_code,aggregator,month,score,scale,observed_on,actor) "
                "values (%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    value.unit,
                    value.country,
                    value.aggregator,
                    value.month,
                    value.score,
                    value.scale,
                    value.observed_on,
                    actor.strip(),
                ),
            )
