"""Сборка данных «Качества» за месяц: из чтений — пиццерии и страны (docs/21-quality.md).

Здесь только средние и доли из `src/domain/quality.py`; оценку проверки приносит движок.
Модуль складывает показатели пиццерии за месяц из её источников — рейтинги (РКО, РС), проверки
decimus, карты, агрегаторы, Dodo IS — и сворачивает пиццерии в страну. Ничего не знает про
экран: цифры наружу уходят `Decimal`, текст — дело `quality_page`.
"""

from __future__ import annotations

import logging
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal

from src.db import (
    agg_store,
    dodois_logins,
    dodois_metrics,
    maps_reviews_store,
    quality_manual,
    quality_read,
    quality_snapshot,
    request_memo,
)
from src.db.errors import DbError
from src.db.reach import Reach
from src.domain import maps_month
from src.domain import quality as q
from src.ratings.aggregators import collect
from src.ratings.sales import sales_channel as sales_channel
from src.ratings.sales import sales_totals

log = logging.getLogger(__name__)

#: Каналы продаж, как их показывает экран; всё нераспознанное — `other`.
SALES_CHANNELS = ("dine_in", "takeaway", "delivery")
#: Состояние данных Dodo IS у страны: есть; страна не подключена; подключена, но не собрано.
DODOIS_OK = "ok"
DODOIS_NOT_CONNECTED = "not_connected"
DODOIS_NOT_COLLECTED = "not_collected"
AGGREGATOR_NAMES = {
    "uber_eats": "Uber Eats",
    "pyszne_pl": "Pyszne.pl",
    "wolt": "Wolt",
    "glovo": "Glovo",
    "bolt_food": "Bolt Food",
    "ehrana": "Ehrana",
}


@dataclass(frozen=True)
class AggLine:
    """Агрегатор пиццерии за месяц: заказы и (если есть) оценка площадки."""

    name: str
    key: str | None
    orders: int
    score: Decimal | None
    scale: int | None
    manual: bool = False
    observed_on: date | None = None

    @property
    def score5(self) -> Decimal | None:
        if self.score is None or not self.scale:
            return None
        return q.five_point(self.score, self.scale)


#: Статус публикации периода в Dodo IS, при котором оценка ещё предварительная.
PRELIMINARY_STATUS = "calculated"


@dataclass(frozen=True)
class UnitHealth:
    """Пиццерия за месяц: показатели таблицы и то, из чего они сложились."""

    dodo_id: str
    name: str
    country: str
    #: Значения по `VALUE_KEYS`; `None` — данных нет. РКО, РС, проверка — сто баллов,
    #: КР, карты, агрегаторы — пять, доли — 0–1, выручка — в валюте страны.
    values: dict[str, Decimal | None]
    kr_parts: dodois_metrics.UnitKr | None
    maps: tuple[tuple[str, Decimal, int], ...]  # (карта, оценка, отзывов)
    orders: q.Orders
    revenue: dict[str, Decimal]
    revenue_by_source: dict[str, Decimal]
    aggs: tuple[AggLine, ...]
    periods: tuple[dodois_metrics.UnitRatingPeriod, ...] = ()
    #: Откуда РКО и РС: `dodois` (API), `sheet` (таблица контроля) или пусто.
    rating_source: str = ""
    #: ЛКО и его внутренние веса; общий рейтинг качества — в values["total"].
    overall: q.Overall | None = None
    #: Карты, у которых месяц не принят (D733) и взято значение прошлого: (карта, месяц-источник).
    maps_carried: tuple[tuple[str, date], ...] = ()
    carried: tuple[tuple[str, date], ...] = ()
    audit_corrected: bool = False


@dataclass(frozen=True)
class PeriodGroup:
    """Период РКО (неделя) или РС в Dodo IS по стране: сколько пиццерий, средняя, статус."""

    kind: str
    start: date
    end: date
    units: int
    rate: Decimal
    preliminary: int
    published: int


@dataclass(frozen=True)
class AggTotal:
    """Агрегатор страны за месяц: доля заказов, средняя оценка площадки по пиццериям."""

    name: str
    key: str | None
    orders: int
    share: Decimal | None
    score: Decimal | None
    scale: int | None
    score5: Decimal | None
    #: Заказы есть, а сбора оценок этой площадки у нас нет.
    no_collector: bool
    manual: bool = False


@dataclass(frozen=True)
class KrTotal:
    dine_avg: Decimal | None
    dine_count: int
    delivery_avg: Decimal | None
    delivery_count: int


@dataclass(frozen=True)
class MapTotal:
    provider: str
    score: Decimal
    units: int
    reviews: int


@dataclass(frozen=True)
class CountryHealth:
    code: str
    units: tuple[UnitHealth, ...]
    #: Страна: баллы, итоги и веса — среднее готовых пиццерий; заказы и выручка — суммы.
    values: dict[str, Decimal | None]
    orders: q.Orders
    revenue: dict[str, Decimal]
    revenue_by_source: dict[str, Decimal]
    currency: str | None
    aggs: tuple[AggTotal, ...]
    kr: KrTotal
    maps: tuple[MapTotal, ...]
    periods: tuple[PeriodGroup, ...]
    dodois: str
    rating_source: str = ""
    #: Совместимость прежней модели; итог страны теперь усредняется в values, поле не заполняется.
    overall: q.Overall | None = None


def agg_key(name: str) -> str | None:
    """Известный ключ площадки из названия Dodo IS, включая ручной источник Uber Eats."""
    flat = re.sub(r"[^a-z0-9]", "", name.lower())
    aliases = {
        "justeat": "pyszne_pl",
        "justeattakeaway": "pyszne_pl",
        "ubereats": "uber_eats",
        # Dodo IS отдаёт канал «YandexEats», сборщик оценок — `yandex_eda` (backlog#2488).
        "yandexeats": "yandex_eda",
    }
    if flat in aliases:
        return aliases[flat]
    if len(flat) < 4:
        return None
    for module in (*collect.SEARCHERS, *collect.KNOWN, *collect.PAUSED):
        key = str(module.KEY)
        own = key.replace("_", "")
        if flat == own or own.startswith(flat) or flat.startswith(own):
            return key
    return None


def aggregator_id(name: str) -> str:
    """Канонический ключ, в том числе для площадки без автоматического сборщика."""
    return agg_key(name) or re.sub(r"[^a-z0-9]", "", name.lower())[:64]


def _mean(values: Iterable[Decimal]) -> Decimal | None:
    return q.mean(list(values))


def _checks_per_week(rows: Sequence[quality_read.PeriodScore]) -> Decimal | None:
    """Проверок РКО в неделю: по собираемости, а где её нет — по числу рейтинга."""
    counts = [r.collected if r.collected is not None else r.checkups for r in rows]
    return _mean(Decimal(n) for n in counts if n is not None)


def _kr(parts: dodois_metrics.UnitKr | None) -> Decimal | None:
    if parts is None:
        return None
    return q.combine_kr(
        parts.dine_in_avg, parts.dine_in_count, parts.delivery_avg, parts.delivery_count
    )


def overall_values(
    *,
    rko: Decimal | None,
    checks: Decimal | None,
    kr: Decimal | None,
    maps: Decimal | None,
    aggs: Decimal | None,
    orders: q.Orders,
) -> tuple[q.Overall, dict[str, Decimal] | None]:
    """Итог и веса по показателям (пиццерии или строки страны); весов нет, если нет и итога."""
    overall = q.overall(
        rko=rko,
        rko_checks_per_week=checks,
        kr=kr,
        maps=maps,
        aggregators=aggs,
        orders=orders,
    )
    w = overall.weights
    # Нет итога вообще — и весов нет (прочерк), а не четыре нуля.
    weights = (
        {"rko": w.rko, "kr": w.kr, "maps": w.maps, "aggs": w.aggregators, "sum": w.total}
        if overall.score is not None
        else None
    )
    return overall, weights


def _unit_values(
    *,
    rko: Decimal | None,
    checks: Decimal | None,
    rs: Decimal | None,
    audit: Decimal | None,
    kr: Decimal | None,
    maps: Decimal | None,
    aggs: Decimal | None,
    orders: q.Orders,
    revenue: dict[str, Decimal],
    total: Decimal | None = None,
    weights: Mapping[str, Decimal | None] | None = None,
) -> dict[str, Decimal | None]:
    w = weights or {}
    return {
        "total": q.quality_rating(total, rs, audit),
        "lko": total,
        "rs_adj": None if rs is None else rs / q.RKO_DIVISOR,
        "audit_adj": None if audit is None else audit / q.RKO_DIVISOR,
        "lko_w_sum": w.get("sum"),
        "w_rko": w.get("rko"),
        "w_kr": w.get("kr"),
        "w_maps": w.get("maps"),
        "w_aggs": w.get("aggs"),
        "w_sum": (
            (q.QUALITY_WEIGHTS[0] if total is not None else q.ZERO)
            + (q.QUALITY_WEIGHTS[1] if rs is not None else q.ZERO)
            + (q.QUALITY_WEIGHTS[2] if audit is not None else q.ZERO)
        ),
        "rko": rko,
        "rko_adj": None if rko is None else rko / q.RKO_DIVISOR,
        "rs": rs,
        "checks": checks,
        "kr": kr,
        "maps": maps,
        "aggs": aggs,
        "share_agg": q.share(orders.aggregators, orders.total),
        "share_app": q.share(orders.app_site, orders.total),
        "share_other": q.share(orders.other, orders.total),
        "rev_dine": revenue.get("dine_in"),
        "rev_delivery": revenue.get("delivery"),
        "audit": audit,
    }


def _sheet_periods(
    dodo_id: str, scores: Sequence[quality_read.PeriodScore], have: set[str]
) -> list[dodois_metrics.UnitRatingPeriod]:
    """Периоды РКО и РС из `ratings.scores` — для блока «Периоды», когда периодов Dodo IS нет.

    Только то, что записано: оценка периода и статус публикации как есть, ничего не считается
    заново. Виды, по которым периоды Dodo IS есть (`have`), не дублируются. Строка без границ
    периода (источник их не принёс) в блок не попадает."""
    return [
        dodois_metrics.UnitRatingPeriod(
            dodo_id, r.rating_type, r.begin_on, r.end_on, r.score, r.status, r.checkups
        )
        for r in scores
        if r.rating_type not in have and r.begin_on is not None and r.end_on is not None
    ]


def _unit(
    dodo_id: str,
    name: str,
    country: str,
    *,
    scores: Sequence[quality_read.PeriodScore],
    audit: Decimal | None,
    maps: tuple[tuple[str, Decimal, int], ...],
    maps_carried: tuple[tuple[str, date], ...] = (),
    sales: Sequence[dodois_metrics.UnitSales],
    agg_orders: Sequence[dodois_metrics.UnitAggregatorOrders],
    kr: dodois_metrics.UnitKr | None,
    agg_scores: dict[str, tuple[Decimal, int]],
    periods: Sequence[dodois_metrics.UnitRatingPeriod] = (),
    manual_keys: frozenset[str] = frozenset(),
    score_dates: Mapping[str, date] | None = None,
) -> UnitHealth:
    rko_rows = [r for r in scores if r.rating_type == "rko"]
    d_rko = [p for p in periods if p.kind == "rko"]
    d_rs = [p for p in periods if p.kind == "rs"]
    # Периоды из Dodo IS — первичны; нет их — таблица контроля (docs/21-quality.md).
    rko = _mean(p.rate for p in d_rko) if d_rko else _mean(r.score for r in rko_rows)
    rs = (
        _mean(p.rate for p in d_rs)
        if d_rs
        else _mean(r.score for r in scores if r.rating_type == "rs")
    )
    checks = _mean(Decimal(p.checkups) for p in d_rko if p.checkups is not None)
    if checks is None:
        checks = _checks_per_week(rko_rows)
    source = "dodois" if d_rko or d_rs else ("sheet" if scores else "")
    lines: dict[str, AggLine] = {}
    for a in agg_orders:
        key = aggregator_id(a.aggregator)
        rated = agg_scores.get(key) if key else None
        prior = lines.get(a.aggregator)
        lines[a.aggregator] = AggLine(
            a.aggregator,
            key,
            a.orders + (prior.orders if prior else 0),
            rated[0] if rated else None,
            rated[1] if rated else None,
            key in manual_keys,
            (score_dates or {}).get(key),
        )
    ordered_keys = {line.key for line in lines.values()}
    for key, (score, scale) in agg_scores.items():
        if key not in ordered_keys:
            platform_name = AGGREGATOR_NAMES.get(key, key)
            lines[platform_name] = AggLine(
                platform_name,
                key,
                0,
                score,
                scale,
                key in manual_keys,
                (score_dates or {}).get(key),
            )
    totals = sales_totals(sales, aggregator_orders=sum(a.orders for a in lines.values()))
    orders, revenue, by_source = totals.orders, totals.revenue, totals.revenue_by_source
    aggs5 = q.aggregator_score([(line.score5, line.orders) for line in lines.values()])
    if not any(line.orders for line in lines.values()):
        # Заказов агрегаторов нет (Dodo IS не собран или не подключён): веса взять неоткуда,
        # оценки площадок усредняются поровну, чтобы собранные оценки не пропадали.
        aggs5 = _mean(q.five_point(score, scale) for score, scale in agg_scores.values())
    kr5 = _kr(kr)
    maps5 = q.maps_score([(m[1], m[2]) for m in maps])
    overall, weights = overall_values(
        rko=rko, checks=checks, kr=kr5, maps=maps5, aggs=aggs5, orders=orders
    )
    values = _unit_values(
        rko=rko,
        checks=checks,
        rs=rs,
        audit=audit,
        kr=kr5,
        maps=maps5,
        aggs=aggs5,
        orders=orders,
        revenue=dict(revenue),
        total=overall.score,
        weights=weights,
    )
    values["agg_coverage"] = q.share(
        sum(line.orders for line in lines.values() if line.score5 is not None),
        sum(line.orders for line in lines.values()),
    )
    return UnitHealth(
        dodo_id,
        name,
        country,
        values,
        kr,
        maps,
        orders,
        dict(revenue),
        dict(by_source),
        tuple(sorted(lines.values(), key=lambda x: -x.orders)),
        (*periods, *_sheet_periods(dodo_id, scores, {p.kind for p in periods})),
        source,
        overall,
        maps_carried,
    )


def _agg_totals(units: Sequence[UnitHealth]) -> tuple[AggTotal, ...]:
    known = {str(m.KEY) for m in (*collect.SEARCHERS, *collect.KNOWN, *collect.PAUSED)}
    orders: dict[str, int] = defaultdict(int)
    keys: dict[str, str | None] = {}
    native: dict[str, list[Decimal]] = defaultdict(list)
    five: dict[str, list[Decimal]] = defaultdict(list)
    scales: dict[str, int] = {}
    for u in units:
        for line in u.aggs:
            orders[line.name] += line.orders
            keys[line.name] = line.key
            if line.score is not None and line.scale:
                native[line.name].append(line.score)
                scales[line.name] = line.scale
                five[line.name].append(q.five_point(line.score, line.scale))
    total = sum(orders.values())
    return tuple(
        AggTotal(
            name,
            keys[name],
            n,
            Decimal(n) / Decimal(total) if total else None,
            _mean(native[name]),
            scales.get(name),
            _mean(five[name]),
            keys[name] not in known,
            any(line.manual for u in units for line in u.aggs if line.name == name),
        )
        for name, n in sorted(orders.items(), key=lambda kv: -kv[1])
    )


def _kr_total(units: Sequence[UnitHealth]) -> KrTotal:
    def side(pairs: list[tuple[Decimal, int]]) -> tuple[Decimal | None, int]:
        count = sum(n for _, n in pairs)
        if not count:
            return None, 0
        return q.mean([avg for avg, _ in pairs]), count

    dine, delivery = [], []
    for u in units:
        p = u.kr_parts
        if p is None:
            continue
        if p.dine_in_avg is not None and p.dine_in_count > 0:
            dine.append((p.dine_in_avg, p.dine_in_count))
        if p.delivery_avg is not None and p.delivery_count > 0:
            delivery.append((p.delivery_avg, p.delivery_count))
    (da, dn), (va, vn) = side(dine), side(delivery)
    return KrTotal(da, dn, va, vn)


def _maps_total(units: Sequence[UnitHealth]) -> tuple[MapTotal, ...]:
    seen: dict[str, list[tuple[Decimal, int]]] = defaultdict(list)
    for u in units:
        for provider, score, count in u.maps:
            seen[provider].append((score, count))
    return tuple(
        MapTotal(p, q.mean([score for score, _ in v]) or Decimal(0), len(v), sum(c for _, c in v))
        for p, v in sorted(seen.items())
    )


def _source_of(units: Sequence[UnitHealth]) -> str:
    """Источник РКО и РС страны: `dodois`, `sheet`, `mixed` или пусто."""
    found = {u.rating_source for u in units if u.rating_source}
    if len(found) > 1:
        return "mixed"
    return next(iter(found), "")


def _period_groups(units: Sequence[UnitHealth]) -> tuple[PeriodGroup, ...]:
    """Периоды РКО и РС месяца по стране: по одному ряду на период, статус — по пиццериям."""
    found: dict[tuple[str, date, date], list[dodois_metrics.UnitRatingPeriod]] = defaultdict(list)
    for u in units:
        for p in u.periods:
            found[(p.kind, p.period_from, p.period_to)].append(p)
    out = []
    for (kind, start, end), rows in sorted(found.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        statuses = [(p.publish_status or "").lower() for p in rows]
        preliminary = statuses.count(PRELIMINARY_STATUS)
        published = sum(1 for st in statuses if st and st != PRELIMINARY_STATUS)
        rate = _mean(p.rate for p in rows) or Decimal(0)
        out.append(PeriodGroup(kind, start, end, len(rows), rate, preliminary, published))
    return tuple(out)


def _country(
    code: str, units: Sequence[UnitHealth], currency: str | None, state: str
) -> CountryHealth:
    ranked = sorted(units, key=lambda u: (u.name.casefold(), u.dodo_id))
    revenue: dict[str, Decimal] = defaultdict(Decimal)
    by_source: dict[str, Decimal] = defaultdict(Decimal)
    for u in units:
        for ch, amount in u.revenue.items():
            revenue[ch] += amount
        for src, amount in u.revenue_by_source.items():
            by_source[src] += amount
    orders = q.Orders(
        sum(u.orders.aggregators for u in units),
        sum(u.orders.app_site for u in units),
        sum(u.orders.other for u in units),
    )

    def avg(key: str) -> Decimal | None:
        return _mean(v for u in units if (v := u.values[key]) is not None)

    rko, checks, kr = avg("rko"), avg("checks"), avg("kr")
    maps = avg("maps")
    aggs = avg("aggs")
    weights = {k: avg("w_" + k) for k in ("rko", "kr", "maps", "aggs", "sum")}
    values = _unit_values(
        total=avg("lko"),
        weights=weights,
        rko=rko,
        checks=checks,
        rs=avg("rs"),
        audit=avg("audit"),
        kr=kr,
        maps=maps,
        aggs=aggs,
        orders=orders,
        revenue=dict(revenue),
    )
    # Страна усредняет уже рассчитанные пиццерии, не пересчитывает их нелинейные веса.
    for key in (
        "total",
        "lko",
        "rs_adj",
        "audit_adj",
        "w_rko",
        "w_kr",
        "w_maps",
        "w_aggs",
        "w_sum",
        "lko_w_sum",
    ):
        values[key] = avg(key)
    values["agg_coverage"] = q.share(
        sum(a.orders for u in units for a in u.aggs if a.score5 is not None),
        sum(a.orders for u in units for a in u.aggs),
    )
    values["total_coverage"] = q.share(
        sum(u.values.get("total") is not None for u in units), len(units)
    )
    if values["total"] is not None:
        values["w_sum"] = q.ONE
    return CountryHealth(
        code=code,
        units=tuple(ranked),
        values=values,
        orders=orders,
        revenue=dict(revenue),
        revenue_by_source=dict(by_source),
        currency=currency,
        aggs=_agg_totals(units),
        kr=_kr_total(units),
        maps=_maps_total(units),
        periods=_period_groups(units),
        dodois=state,
        rating_source=_source_of(units),
        overall=None,
    )


def _connected() -> frozenset[str] | None:
    """Страны, где вход в Dodo IS есть; `None` — не прочитали (тогда «не подключена» не врём)."""
    try:
        return frozenset(login.country for login in dodois_logins.list_logins())
    except DbError:
        log.warning("Качество: входы Dodo IS не прочитались", exc_info=True)
        return None


def _month_end(month: date) -> date:
    return quality_read.next_month(month) - timedelta(days=1)


def _month_maps(
    month: date,
) -> tuple[dict[str, dict[str, tuple[Decimal, int]]], dict[str, dict[str, date]]]:
    return request_memo.memoized(("quality.maps.month", month), lambda: _load_month_maps(month))


def _map_stats(provider: int, until: date) -> maps_reviews_store.MonthlyStats:
    """A later monthly aggregate also contains the earlier months; no future value is used."""
    cache: dict[int, tuple[date, maps_reviews_store.MonthlyStats]] = request_memo.memoized(
        "quality.maps.stats", dict
    )
    if provider not in cache or cache[provider][0] < until:
        cache[provider] = (until, maps_reviews_store.monthly_stats(provider, until=until))
    return cache[provider][1]


def _load_month_maps(
    month: date,
    sources: Sequence[tuple[str, maps_reviews_store.MonthlyStats]] | None = None,
) -> tuple[dict[str, dict[str, tuple[Decimal, int]]], dict[str, dict[str, date]]]:
    """Карты пиццерий за месяц по оценкам, поставленным в нём (D732, D733).

    Набор карт — `maps.providers`. Возвращает значения `карта → пиццерия → (оценка, вес)`
    и перенесённые месяцы `карта → пиццерия → месяц-источник`. Вес — число оценок месяца, из
    которого взято значение."""
    values: dict[str, dict[str, tuple[Decimal, int]]] = {}
    carried: dict[str, dict[str, date]] = {}
    if sources is None:
        providers = request_memo.memoized("quality.maps.providers", maps_reviews_store.providers)
        sources = tuple((name, _map_stats(key, _month_end(month))) for key, name in providers)
    for provider_name, stats in sources:
        values[provider_name], carried[provider_name] = {}, {}
        if stats.floor is None:
            continue
        for unit, months in stats.by_unit.items():
            found = maps_month.month_value(
                {m: maps_month.MonthStat(n, total) for m, (n, total) in months.items()},
                month,
                floor=stats.floor,
            )
            if found is None:
                continue
            values[provider_name][unit] = (found.score, found.count)
            if found.carried_from is not None:
                carried[provider_name][unit] = found.carried_from
    return values, carried


def load_month(
    reach: Reach, countries: Sequence[str], month: date, *, with_audit: bool = True
) -> dict[str, CountryHealth]:
    """Reuse identical source reads only within the current GET/request scope."""
    cache: dict[tuple[str, date], CountryHealth] = request_memo.memoized(
        ("quality.month", reach, with_audit), dict
    )
    absent = tuple(code for code in countries if (code, month) not in cache)
    if absent:
        loaded = _load_month(reach, absent, month, with_audit=with_audit)
        cache.update({(code, month): country for code, country in loaded.items()})
    return {code: cache[(code, month)] for code in countries}


def _load_month(
    reach: Reach, countries: Sequence[str], month: date, *, with_audit: bool = True
) -> dict[str, CountryHealth]:
    """«Качество» стран за месяц. Бросает `RatingsError`/`DbError`, если база не ответила.

    `with_audit=False` — проверки decimus не читаются вовсе (контроль их не видит, D420)."""
    until = _month_end(month)
    snapshot = quality_snapshot.find(reach, countries, month, audit=with_audit)
    inputs = snapshot.months[month] if snapshot is not None else None
    scores: dict[str, list[quality_read.PeriodScore]] = defaultdict(list)
    names = (
        dict(snapshot.names)
        if snapshot is not None
        else {uid: (name, country) for uid, name, country in quality_read.unit_names(countries)}
    )
    for row in (
        inputs.scores if inputs is not None else quality_read.period_scores(countries, month)
    ):
        scores[row.unit].append(row)
        names[row.unit] = (row.name, row.country)
    if snapshot is None:
        for reg in agg_store.units(countries):
            if reg.working:
                names.setdefault(reg.dodo_id, (reg.name, reg.country))
    audit_meta = (
        (
            inputs.audits
            if inputs is not None
            else quality_read.audit_observations(reach, countries, month)
        )
        if with_audit
        else {}
    )
    audits = {key: value.pct for key, value in audit_meta.items()}
    maps_by_provider, maps_carried = (
        _load_month_maps(month, snapshot.maps) if snapshot is not None else _month_maps(month)
    )
    agg_scores: dict[str, dict[str, tuple[Decimal, int]]] = defaultdict(dict)
    score_dates: dict[str, dict[str, date]] = defaultdict(dict)
    for rating in (
        inputs.aggregators if inputs is not None else agg_store.latest(countries, until=until)
    ):
        agg_scores[rating.dodo_id][rating.aggregator] = (
            Decimal(str(rating.score)),
            rating.scale,
        )
        score_dates[rating.dodo_id][rating.aggregator] = rating.on_date
    manual_keys: dict[str, set[str]] = defaultdict(set)
    for manual in inputs.manual if inputs is not None else quality_manual.monthly(countries, month):
        if manual.score is not None:
            agg_scores[manual.unit][manual.aggregator] = (manual.score, manual.scale)
            manual_keys[manual.unit].add(manual.aggregator)
            score_dates[manual.unit][manual.aggregator] = manual.observed_on
    connected = snapshot.connected if snapshot is not None else _connected()
    sales = inputs.sales if inputs is not None else dodois_metrics.unit_sales(countries, month)
    agg_orders = (
        inputs.orders
        if inputs is not None
        else dodois_metrics.unit_aggregator_orders(countries, month)
    )
    krs = inputs.kr if inputs is not None else dodois_metrics.unit_kr(countries, month)
    rated = (
        inputs.periods
        if inputs is not None
        else dodois_metrics.unit_rating_periods(countries, month)
    )
    out: dict[str, CountryHealth] = {}
    for code in countries:
        out[code] = _load_country(
            code,
            sales,
            agg_orders,
            krs,
            rated,
            scores,
            names,
            audits,
            maps_by_provider,
            maps_carried,
            agg_scores,
            connected,
            manual_keys,
            score_dates,
        )
        units = tuple(
            replace(
                u,
                carried=(("audit", audit_meta[u.dodo_id].inspected_on.replace(day=1)),)
                if u.dodo_id in audit_meta and audit_meta[u.dodo_id].inspected_on < month
                else (),
                audit_corrected=u.dodo_id in audit_meta
                and u.values.get("audit") != audit_meta[u.dodo_id].original,
            )
            for u in out[code].units
        )
        out[code] = replace(out[code], units=units)
    return out


def _load_country(
    code: str,
    month_sales: Sequence[dodois_metrics.UnitSales],
    month_agg_orders: Sequence[dodois_metrics.UnitAggregatorOrders],
    month_krs: Sequence[dodois_metrics.UnitKr],
    month_rated: Sequence[dodois_metrics.UnitRatingPeriod],
    scores: dict[str, list[quality_read.PeriodScore]],
    names: dict[str, tuple[str, str]],
    audits: dict[str, Decimal],
    maps_by_provider: dict[str, dict[str, tuple[Decimal, int]]],
    maps_carried: dict[str, dict[str, date]],
    agg_scores: dict[str, dict[str, tuple[Decimal, int]]],
    connected: frozenset[str] | None,
    manual_keys: Mapping[str, set[str]],
    score_dates: Mapping[str, dict[str, date]],
) -> CountryHealth:
    in_country = {u for u, (_, c) in names.items() if c == code}
    sales = [s for s in month_sales if s.dodo_id in in_country]
    agg_orders = [a for a in month_agg_orders if a.dodo_id in in_country]
    krs = {k.dodo_id: k for k in month_krs if k.dodo_id in in_country}
    rated = [r for r in month_rated if r.dodo_id in in_country]
    ids = (
        in_country
        | {s.dodo_id for s in sales}
        | {a.dodo_id for a in agg_orders}
        | set(krs)
        | {p.dodo_id for p in rated}
    )
    units = []
    for uid in sorted(ids):
        name, _ = names.get(uid, (uid[:8], code))
        maps = tuple(
            (provider, Decimal(str(found[uid][0])), found[uid][1])
            for provider, found in maps_by_provider.items()
            if uid in found
        )
        units.append(
            _unit(
                uid,
                name,
                code,
                scores=scores.get(uid, []),
                audit=audits.get(uid),
                maps=maps,
                maps_carried=tuple(
                    (provider, found[uid])
                    for provider, found in maps_carried.items()
                    if uid in found
                ),
                sales=[s for s in sales if s.dodo_id == uid],
                agg_orders=[a for a in agg_orders if a.dodo_id == uid],
                kr=krs.get(uid),
                agg_scores=agg_scores.get(uid, {}),
                periods=[p for p in rated if p.dodo_id == uid],
                manual_keys=frozenset(manual_keys.get(uid, ())),
                score_dates=score_dates.get(uid),
            )
        )
    has_dodois = bool(sales or agg_orders or krs)
    if has_dodois:
        state = DODOIS_OK
    elif connected is not None and code not in connected:
        state = DODOIS_NOT_CONNECTED
    else:
        state = DODOIS_NOT_COLLECTED
    currency = next((s.currency for s in sales if s.currency), None)
    return _country(code, units, currency, state)


#: Показатели, которые за период складываются; остальные — среднее по месяцам (`q.fold_months`).
_SUMMED = ("rev_dine", "rev_delivery")


def _sum_dicts(parts: Iterable[Mapping[str, Decimal]]) -> dict[str, Decimal]:
    out: dict[str, Decimal] = defaultdict(Decimal)
    for part in parts:
        for key, amount in part.items():
            out[key] += amount
    return dict(out)


def _kr_side(pairs: list[tuple[Decimal, int]]) -> tuple[Decimal | None, int]:
    count = sum(n for _, n in pairs)
    return (sum((a * n for a, n in pairs), Decimal(0)) / count, count) if count else (None, 0)


def _fold_kr(parts: Sequence[dodois_metrics.UnitKr]) -> dodois_metrics.UnitKr | None:
    """КР за период: средняя по отзывам всех месяцев, отдельно зал и доставка."""
    dine = [(p.dine_in_avg, p.dine_in_count) for p in parts if p.dine_in_avg is not None]
    delivery = [(p.delivery_avg, p.delivery_count) for p in parts if p.delivery_avg is not None]
    da, dn = _kr_side([(a, n) for a, n in dine if n > 0])
    va, vn = _kr_side([(a, n) for a, n in delivery if n > 0])
    if da is None and va is None:
        return None
    return dodois_metrics.UnitKr(parts[-1].dodo_id, da, dn, va, vn)


def _fold_maps(months: Sequence[UnitHealth]) -> tuple[tuple[str, Decimal, int], ...]:
    """Карты за период: оценка — среднее по месяцам, отзывов — сумма месяцев."""
    seen: dict[str, list[tuple[Decimal, int]]] = defaultdict(list)
    for u in months:
        for provider, score, count in u.maps:
            seen[provider].append((score, count))
    return tuple(
        (provider, q.mean([s for s, _ in found]) or Decimal(0), sum(c for _, c in found))
        for provider, found in sorted(seen.items())
    )


def _fold_aggs(months: Sequence[UnitHealth]) -> tuple[AggLine, ...]:
    """Агрегаторы за период: заказы — сумма, оценка площадки — среднее месяцев, где она есть."""
    orders: dict[str, int] = defaultdict(int)
    scores: dict[str, list[Decimal]] = defaultdict(list)
    keys: dict[str, str | None] = {}
    scales: dict[str, int | None] = {}
    manual_names: set[str] = set()
    observed: dict[str, date] = {}
    for u in months:
        for line in u.aggs:
            if line.manual:
                manual_names.add(line.name)
            if line.observed_on:
                observed[line.name] = max(
                    observed.get(line.name, line.observed_on), line.observed_on
                )
            orders[line.name] += line.orders
            keys[line.name] = line.key
            if line.score is not None:
                scores[line.name].append(line.score)
                scales[line.name] = line.scale
    lines = (
        AggLine(
            name,
            keys[name],
            n,
            q.mean(scores[name]),
            scales.get(name),
            name in manual_names,
            observed.get(name),
        )
        for name, n in orders.items()
    )
    return tuple(sorted(lines, key=lambda x: -x.orders))


def _fold_unit(months: Sequence[UnitHealth]) -> UnitHealth:
    """Пиццерия за период: показатели — среднее её месяцев (итог — среднее месячных итогов),
    КР — по числу отзывов, заказы и выручка — суммы, доли заказов — от сумм.
    `months` — по порядку, свежий последним."""
    last = months[-1]
    orders = q.Orders(
        sum(u.orders.aggregators for u in months),
        sum(u.orders.app_site for u in months),
        sum(u.orders.other for u in months),
    )
    kr_parts = [u.kr_parts for u in months if u.kr_parts is not None]
    period_kr = _fold_kr(kr_parts) if kr_parts else None
    values = q.fold_months([u.values for u in months], _SUMMED)
    values.update(
        kr=_kr(period_kr),
        share_agg=q.share(orders.aggregators, orders.total),
        share_app=q.share(orders.app_site, orders.total),
        share_other=q.share(orders.other, orders.total),
    )
    sources = {u.rating_source for u in months if u.rating_source}
    return UnitHealth(
        dodo_id=last.dodo_id,
        name=last.name,
        country=last.country,
        values=values,
        kr_parts=period_kr,
        maps=_fold_maps(months),
        orders=orders,
        revenue=_sum_dicts(u.revenue for u in months),
        revenue_by_source=_sum_dicts(u.revenue_by_source for u in months),
        aggs=_fold_aggs(months),
        periods=tuple(p for u in months for p in u.periods),
        rating_source="mixed" if len(sources) > 1 else next(iter(sources), ""),
        # Итог пиццерии за период — среднее месячных (`values["total"]`); разбор по весам
        # одного месяца к периоду не относится, на экране он не читается.
        overall=None,
        maps_carried=tuple(dict.fromkeys(c for u in months for c in u.maps_carried)),
        carried=tuple(dict.fromkeys(c for u in months for c in u.carried)),
        audit_corrected=last.audit_corrected,
    )


def fold_periods(loaded: Sequence[Mapping[str, CountryHealth]]) -> dict[str, CountryHealth]:
    """Страны за период из загруженных месяцев (по порядку, свежий последним).

    Один месяц — как есть. Несколько: пиццерия сворачивается `_fold_unit`, страна считается
    тем же путём, что за месяц (`_country`), но от свёрнутых пиццерий (D750)."""
    if len(loaded) == 1:
        return dict(loaded[0])
    out: dict[str, CountryHealth] = {}
    for code in loaded[-1]:
        by_unit: dict[str, list[UnitHealth]] = defaultdict(list)
        for month in loaded:
            for u in month[code].units:
                by_unit[u.dodo_id].append(u)
        units = [_fold_unit(parts) for parts in by_unit.values()]
        states = [month[code].dodois for month in loaded]
        state = DODOIS_OK if DODOIS_OK in states else states[-1]
        currency = next((c for month in loaded if (c := month[code].currency)), None)
        out[code] = _country(code, units, currency, state)
    return out


def load_period(
    reach: Reach, countries: Sequence[str], months: Sequence[date], *, with_audit: bool = True
) -> dict[str, CountryHealth]:
    """«Качество» стран за целые месяцы: каждый читается `load_month`, потом сворачивается."""
    cache = {m: load_month(reach, countries, m, with_audit=with_audit) for m in months}
    missing_units = {
        key: tuple(
            {
                u.dodo_id
                for snapshot in cache.values()
                for c in snapshot.values()
                for u in c.units
                if u.values.get(key) is None
            }
        )
        for key in ("lko", "rs")
    }
    snapshot = quality_snapshot.find(reach, countries, months[-1], audit=with_audit)
    candidates = {}
    if any(missing_units.values()):
        candidates = (
            snapshot.candidates(months[-1], missing_units)
            if snapshot is not None
            else quality_read.history_candidates(countries, months[-1], missing_units)
        )
    out = []
    for month in months:
        current = cache[month]
        # Из реестра могут исчезнуть все текущие измерения. История всё равно даёт блоки
        # прежних пиццерий; текущие наименования и охват остаются за текущим реестром.
        for prior in sorted(candidates, reverse=True):
            if prior >= month:
                continue
            missing = tuple(
                code
                for code, c in current.items()
                if any(
                    u.values.get(key) is None and (u.dodo_id, key) in candidates[prior]
                    for u in c.units
                    for key in ("lko", "rs")
                )
            )
            if not missing:
                continue
            absent = tuple(code for code in missing if code not in cache.get(prior, {}))
            if absent:
                cache.setdefault(prior, {}).update(
                    load_month(reach, absent, prior, with_audit=False)
                )
            current = carry_blocks(current, cache[prior], prior)
        out.append(current)
    return fold_periods(out)


def carry_blocks(
    current: Mapping[str, CountryHealth],
    previous: Mapping[str, CountryHealth],
    source: date,
) -> dict[str, CountryHealth]:
    """Переносится отсутствующий блок целиком; новые измерения имеют приоритет."""
    result = {}
    for code, country in current.items():
        prior = {u.dodo_id: u for u in previous[code].units} if code in previous else {}
        units = []
        for unit in country.units:
            old = prior.get(unit.dodo_id)
            if old is None:
                units.append(unit)
                continue
            values = dict(unit.values)
            carried = list(unit.carried)
            for key in ("lko", "rs"):
                if values.get(key) is None and old.values.get(key) is not None:
                    values[key] = old.values[key]
                    carried.append((key, source))
                    if key == "lko":
                        for weight in (
                            "w_rko",
                            "w_kr",
                            "w_maps",
                            "w_aggs",
                            "lko_w_sum",
                            "rko",
                            "rko_adj",
                            "checks",
                            "kr",
                            "maps",
                            "aggs",
                        ):
                            values[weight] = old.values.get(weight)
            rs = values.get("rs")
            values["rs_adj"] = None if rs is None else rs / q.RKO_DIVISOR
            values["total"] = q.quality_rating(
                values.get("lko"), values.get("rs"), values.get("audit")
            )
            values["w_sum"] = (
                (q.QUALITY_WEIGHTS[0] if values.get("lko") is not None else q.ZERO)
                + (q.QUALITY_WEIGHTS[1] if values.get("rs") is not None else q.ZERO)
                + (q.QUALITY_WEIGHTS[2] if values.get("audit") is not None else q.ZERO)
            )
            units.append(replace(unit, values=values, carried=tuple(carried)))
        result[code] = _country(code, units, country.currency, country.dodois)
    return result
