"""Разделы «Агрегаторы» и «Карты» (D660): охват пиццерий площадками.

Читает реестр пиццерий, привязанные точки и оценки; расчётов оценки здесь нет —
группы считает `ratings.aggregators.summary`, ячейки пиццерий — `ratings.coverage`.
Здесь только сборка для экрана: плитки по площадкам, «страна × площадка» с
раскрытием пиццерий и «чего не хватает» с причиной словами у каждой пиццерии.
База не ответила — `None` и след в журнале: раздел скажет об этом, страница живёт.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from urllib.parse import urlsplit

from src.db import agg_store, maps_store
from src.db.errors import RatingsError
from src.ratings import coverage, pointer
from src.ratings.aggregators import collect
from src.ratings.aggregators import summary as ragg

logger = logging.getLogger(__name__)

#: Причины, по которым у пиццерии нет точки или оценки на площадке.
UNLINKED = "unlinked"
CANDIDATE = "candidate"
PAUSED = "paused"
UNRATED = "unrated"
STALE = "stale"


@dataclass(frozen=True)
class Reason:
    platform: str
    code: str
    on_date: date | None = None


@dataclass(frozen=True)
class Gap:
    unit: agg_store.UnitRow
    reasons: tuple[Reason, ...]


@dataclass(frozen=True)
class Tile:
    platform: str
    score: ragg.AggScore | None
    linked: int  # пиццерий с точкой на площадке
    expected: int  # пиццерий, где площадка в стране работает


@dataclass(frozen=True)
class CountryBlock:
    code: str
    scores: dict[str, ragg.AggScore]
    units: tuple[coverage.Row, ...]


@dataclass(frozen=True)
class AggView:
    platforms: tuple[str, ...]
    tiles: tuple[Tile, ...]
    countries: tuple[CountryBlock, ...]
    gaps: tuple[Gap, ...]
    as_of: date | None
    later: bool  # оценки взяты позже конца периода


def agg_countries() -> dict[str, frozenset[str]]:
    """Где агрегатор ожидается: в странах, где у него есть хоть одна точка Додо
    (D700). Поисковые площадки ищут везде, но ожидаются только там, где что-то
    нашли: страна без точек (Wolt в Сербии) пробелом не считается, а появившаяся
    точка подхватится следующим сбором. Площадка на паузе — только где точки
    остались и она вообще работает (D397)."""
    expected: dict[str, frozenset[str]] = {}
    for module in collect.SEARCHERS + collect.KNOWN + collect.PAUSED:
        has = agg_store.point_countries(module.KEY)
        expected[module.KEY] = (
            has & frozenset(module.COUNTRIES) if module in collect.PAUSED else has
        )
    return expected


def hints(units: Sequence[agg_store.UnitRow]) -> coverage.Hints:
    """Поисковые площадки, отметки «нет на площадке» и кандидаты рядом (D700)."""
    return coverage.Hints(
        frozenset(m.KEY for m in collect.SEARCHERS),
        agg_store.unit_absent(),
        coverage.nearby(units, agg_store.open_points()),
    )


def _gaps(rows: Sequence[coverage.Row], platforms: Sequence[str]) -> tuple[Gap, ...]:
    paused = {m.KEY for m in collect.PAUSED}
    gaps = []
    for row in rows:
        reasons = []
        for key in platforms:
            cell = row.cells[key]
            if cell.state == coverage.MISSING:
                code = CANDIDATE if cell.candidates else PAUSED if key in paused else UNLINKED
                reasons.append(Reason(key, code))
            elif cell.state == coverage.UNRATED:
                reasons.append(Reason(key, UNRATED))
            elif cell.state == coverage.SCORE and cell.stale:
                reasons.append(Reason(key, STALE, cell.on_date))
        if reasons:
            gaps.append(Gap(row.unit, tuple(reasons)))
    return tuple(gaps)


def _tile(key: str, rows: Sequence[coverage.Row], overall: ragg.GroupAggs) -> Tile:
    states = [r.cells[key].state for r in rows]
    return Tile(
        key,
        overall.scores.get(key),
        sum(s in (coverage.SCORE, coverage.UNRATED) for s in states),
        sum(s not in (coverage.ABSENT, coverage.NOT_LISTED) for s in states),
    )


def build_agg(codes: Sequence[str], *, until: date, today: date) -> AggView | None:
    """Раздел «Агрегаторы» по странам выбранного среза; `None` — база не ответила."""
    try:
        units = agg_store.units(tuple(codes))
        cov = coverage.build(
            units,
            (),
            agg_store.coverage(),
            agg_countries(),
            today,
            hints=hints(units),
        )
        groups = [(c, (c,)) for c in codes] + [("", tuple(codes))]
        scored, found, later = ragg.for_groups(groups, until=until, today=today)
    except RatingsError:
        logger.warning("Охват агрегаторов не прочитался", exc_info=True)
        return None
    # Колонки охвата выводятся из реестра пиццерий (`agg.units`) и привязанных точек; оценки —
    # из `agg.ratings`. Реестр пуст или без работающих пиццерий — охват пустой, и раздел
    # писал «оценок нет», когда те же оценки показывают «Качество» и «Стабильно ниже порога»
    # (#1605). Площадки, у которых оценки есть, а охвата нет, добавляются колонками.
    platforms = tuple(p.key for p in cov.platforms)
    extra = tuple(k for k in scored if k not in platforms)
    if extra:
        platforms += extra
        cov = replace(
            cov,
            rows=tuple(
                replace(r, cells={**r.cells, **{k: coverage.Cell(coverage.ABSENT) for k in extra}})
                for r in cov.rows
            ),
        )
    *by_country, overall = found
    countries = tuple(
        CountryBlock(g.group, g.scores, tuple(r for r in cov.rows if r.unit.country == g.group))
        for g in by_country
    )
    dates = [g.as_of for g in found if g.as_of]
    return AggView(
        platforms,
        tuple(_tile(p, cov.rows, overall) for p in platforms),
        countries,
        _gaps(cov.rows, platforms),
        max(dates) if dates else None,
        later,
    )


@dataclass(frozen=True)
class MapCell(coverage.Cell):
    reviews: int | None = None
    source_url: str | None = None


def _source_url(value: str | None) -> str | None:
    try:
        parsed = urlsplit(value or "")
    except ValueError:
        return None
    return value if parsed.scheme in {"https", "http"} and parsed.netloc else None


def build_maps(codes: Sequence[str], *, today: date) -> coverage.Coverage | None:
    """Факты доступных карт выбранных пиццерий; `None` — источник не прочитался."""
    try:
        units = tuple(u for u in agg_store.units(tuple(codes)) if u.working)
        identifiers = tuple(u.dodo_id for u in units)
        listings = {
            str(p): maps_store.unit_listings(p, identifiers)
            for p in (pointer.GOOGLE, pointer.YANDEX)
        }
    except RatingsError:
        logger.warning("Охват карт не прочитался", exc_info=True)
        return None
    platforms = tuple(coverage.Platform(k, coverage.KIND_MAP) for k, v in listings.items() if v)
    rows = []
    for unit in units:
        cells: dict[str, coverage.Cell] = {}
        for platform in platforms:
            listing = listings[platform.key].get(unit.dodo_id)
            cells[platform.key] = (
                MapCell(
                    state=coverage.SCORE if listing.reviews else coverage.UNRATED,
                    score=listing.score if listing.reviews else None,
                    scale=5,
                    on_date=listing.on_date,
                    reviews=listing.reviews,
                    source_url=_source_url(listing.source_url),
                )
                if listing
                else MapCell(coverage.ABSENT)
            )
        rows.append(coverage.Row(unit, coverage.is_new(unit, today), cells))
    return coverage.Coverage(platforms, tuple(rows), 0, 0)
