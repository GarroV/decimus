"""Экран «Качество»: рабочая страница здоровья по странам и пиццериям за период.

Вопрос экрана: «как работают пиццерии сети — рейтинги, оценки клиентов, агрегаторы, каналы,
выручка, наша проверка — и что за период стало хуже». Рейтинг объединяет ЛКО, РС и аудит
с предварительными весами 50/25/25; страна усредняет пиццерии (D804), мест нет.
Каркас — `_pick_page.html` без левого столбца (D750, D751). Представления страницы:
разбор страны, сравнение, сводка блоков, метрики и методология. Подробные таблицы
и ввод агрегаторов — в раскрытии. Представления готовит `quality_visuals`.

Состояние в адресе: `/quality?country=<код>&from=<дата>&to=<дата>&sort=<столбец>&dir=desc`.
Период по умолчанию — текущий месяц (идёт, помечен); старый `?month=ГГГГ-ММ` открывает этот
месяц. Данные помесячные, поэтому период переводится в целые месяцы, которые он задевает
(не больше `MAX_MONTHS`), и показатели пиццерии сворачиваются в среднее по месяцам
(`quality_data.load_period`); движение — к предыдущему периоду той же длины в месяцах.
Доступ как у «Рейтингов»: УК видит страны IMF, партнёр — те, что в охвате его пространства
(`auth.current_reach`); чужая страна в адресе — 404.

Ничего не считает сам: средние и доли — `src/domain/quality.py`, сборка входов —
`quality_data`, ячейки — `quality_cells`. Здесь период, страна, порядок и подписи.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from flask import Flask, abort, render_template, request, url_for

from src.db import dodois_metrics, quality_read, quality_snapshot
from src.db import ratings_read as read
from src.db.errors import DbError, RatingsError
from src.domain import quality as q
from src.ratings import quality_data
from src.ratings.countries import country_names
from src.ratings.quality_data import CountryHealth
from src.ratings.report import CLUSTERS

from . import (
    auth,
    guard,
    quality_clusters,
    quality_detail,
    quality_history,
    quality_inputs,
    quality_visuals,
    ratings_freshness,
    registry_period,
    registry_view,
    ui_lang,
    unit_links,
)
from .config import Settings
from .geo_names import country_title as geo_title
from .quality_cells import COLUMNS, DASH, cells, group_starts, money, num, pct, shown
from .sections import section
from .texts import t
from .texts_quality_clusters import delta_month

log = logging.getLogger(__name__)

#: Месяцев в периоде: больше не читаем (каждый месяц — отдельное чтение, и столько же — для
#: сравнения); длиннее период берёт последние.
MAX_MONTHS = 12
SORT_KEYS = ("name", *(c.key for c in COLUMNS))


def country_title(code: str, lang: str) -> str:
    title = geo_title(code, lang)
    if title and title != code:
        return title
    ru, en = country_names(code)
    return ru if lang == "ru" else en


def default_month(today: date) -> date:
    """Текущий месяц: он ещё идёт, и экран помечает его «месяц идёт» (данные неполные)."""
    return today.replace(day=1)


def parse_month(raw: str, today: date) -> date:
    """Месяц из адреса `ГГГГ-ММ`; мусор и будущее — текущий месяц."""
    try:
        picked = datetime.strptime(raw.strip()[:7], "%Y-%m").date()
    except ValueError:
        return default_month(today)
    return picked if picked <= today.replace(day=1) else default_month(today)


def shift(month: date, step: int) -> date:
    index = month.year * 12 + month.month - 1 + step
    return date(index // 12, index % 12 + 1, 1)


def month_title(month: date, lang: str) -> str:
    return t(
        "quality.month.title", lang, month=t(f"registry.month.{month.month}", lang), year=month.year
    )


def _scope(reach_countries: tuple[str, ...] | None) -> tuple[str, ...]:
    imf = [row.code for row in read.countries() if row.is_imf]
    return tuple(c for c in imf if reach_countries is None or c in reach_countries)


def resolve_period(args: Mapping[str, str], today: date) -> registry_period.Period:
    """Период из адреса; старый `?month=` — этот месяц. Открытые края и будущее достраиваются:
    нет начала — `MAX_MONTHS` назад от конца, нет конца — сегодня, начало в будущем — текущий
    месяц."""
    legacy = args.get("month")
    if legacy and not any(args.get(k) for k in ("from", "to", "period")):
        return registry_period.month_of(parse_month(legacy, today))
    found = registry_period.read(args, today=today)
    end = found.end or today
    start = found.start or shift(min(end, today).replace(day=1), 1 - MAX_MONTHS)
    if start > today:
        return registry_period.month_of(today)
    return registry_period.Period(start, end)


def period_months(period: registry_period.Period, today: date) -> tuple[date, ...]:
    """Целые месяцы, которые задевает период (от старого к новому), не больше `MAX_MONTHS`."""
    first = (period.start or today).replace(day=1)
    last = min(period.end or today, today).replace(day=1)
    count = (last.year - first.year) * 12 + last.month - first.month + 1
    return tuple(shift(last, -i) for i in range(min(count, MAX_MONTHS) - 1, -1, -1))


def span_title(months: tuple[date, ...], lang: str) -> str:
    """Месяцы периода словами: «сентябрь 2026» или «сен–окт 2026»."""
    first, last = months[0], months[-1]
    if first == last:
        return month_title(first, lang)

    def short(m: date) -> str:
        return t(f"date.mon.{m.month}", lang)

    if first.year == last.year:
        return f"{short(first)}–{short(last)} {last.year}"
    return f"{short(first)} {first.year} – {short(last)} {last.year}"


def period_note(
    months: tuple[date, ...], period: registry_period.Period, lang: str, today: date
) -> str:
    """Подпись у календаря: по каким месяцам считается период и что последний ещё идёт."""
    running = months[-1] >= today.replace(day=1)
    if len(months) == 1:
        return (
            t("quality.month.in_progress", lang, title=span_title(months, lang)) if running else ""
        )
    note = t("quality.period.by_months", lang, span=span_title(months, lang))
    if running:
        note += " " + t("quality.period.running", lang)
    if (period.start or today).replace(day=1) < months[0]:
        note += " " + t("quality.period.capped", lang, n=MAX_MONTHS)
    return note


def sorted_by[T](
    items: list[T],
    key: str,
    descending: bool,
    name: Callable[[T], str],
    values: Callable[[T], dict[str, Decimal | None]],
) -> list[T]:
    """Порядок строк по столбцу; строки без значения — в конце при любом направлении."""
    if key == "name":
        return sorted(items, key=name, reverse=descending)
    known = [i for i in items if values(i).get(key) is not None]
    unknown = [i for i in items if values(i).get(key) is None]
    known.sort(key=lambda i: (values(i)[key] or Decimal(0), name(i)), reverse=descending)
    return known + sorted(unknown, key=name)


def _agg_rows(c: CountryHealth) -> list[dict[str, Any]]:
    total = sum(x.orders for x in c.aggs)
    return [
        {
            "name": a.name,
            "orders": a.orders,
            "share": pct(q.share(a.orders, total)),
            "score": DASH if a.score is None else f"{a.score:.2f} / {a.scale}",
            "score5": num(a.score5),
            "no_collector": a.no_collector,
            "no_score": not a.no_collector and a.score is None,
            "manual": a.manual,
        }
        for a in c.aggs
    ]


def _revenue_rows(
    revenue: dict[str, Decimal], names: list[tuple[str, str]], currency: str | None
) -> list[dict[str, str]]:
    total = sum(revenue.values(), Decimal(0))
    return [
        {
            "name": name,
            "amount": money(revenue[key], currency),
            "share": pct(q.share(revenue[key], total)),
        }
        for key, name in names
        if key in revenue and (revenue[key] or key != "other")
    ]


def _source_name(source: str, lang: str) -> str:
    flat = "".join(ch for ch in source.lower() if ch.isalnum())
    key = f"quality.source.{flat}"
    shown = t(key, lang)
    return source if shown == key else shown


def _period_rows(c: CountryHealth, lang: str) -> list[dict[str, Any]]:
    rows = []
    for p in c.periods:
        if p.preliminary:
            status = t("quality.period.preliminary", lang, n=p.preliminary, total=p.units)
        elif p.published:
            status = t("quality.period.published", lang)
        else:
            status = DASH
        rows.append(
            {
                "kind": t(f"quality.period.{p.kind}", lang),
                "span": f"{p.start:%d.%m}–{p.end:%d.%m}",
                "units": p.units,
                "rate": num(p.rate, 1),
                "status": status,
                "preliminary": bool(p.preliminary),
            }
        )
    return rows


def _audit_link(
    cells_row: tuple[Any, ...],
    audit_at: int | None,
    target: unit_links.UnitTarget | None,
    inspection: str,
    lang: str,
) -> tuple[Any, ...]:
    """Ячейка «Проверка» ведёт к самой проверке (#1603); нет проверки или цели — как была."""
    if audit_at is None or target is None or not inspection:
        return cells_row
    href = unit_links.unit_href(target, lang=lang, inspection=inspection)
    return (
        *cells_row[:audit_at],
        replace(cells_row[audit_at], href=href),
        *cells_row[audit_at + 1 :],
    )


def _unit_rows(
    c: CountryHealth,
    before: CountryHealth | None,
    show_audit: bool,
    key: str,
    desc: bool,
    in_progress: bool,
    targets: Mapping[str, unit_links.UnitTarget],
    inspections: Mapping[str, str],
    lang: str,
) -> list[dict[str, Any]]:
    prior = {u.dodo_id: u for u in before.units} if before else {}
    ordered = sorted_by(list(c.units), key, desc, lambda u: u.name.casefold(), lambda u: u.values)
    keys = [col.key for col in shown(show_audit, True)]
    audit_at = keys.index("audit") if "audit" in keys else None

    def annotated(unit: quality_data.UnitHealth) -> tuple[Any, ...]:
        row = cells(
            unit.values,
            prior[unit.dodo_id].values if unit.dodo_id in prior else None,
            c.currency,
            show_audit=show_audit,
            in_progress=in_progress,
        )
        carried = dict(unit.carried)
        row = tuple(
            replace(
                cell, note=t("quality.cell.carried", lang, month=month_title(carried[key], lang))
            )
            if key in carried
            else cell
            for key, cell in zip(keys, row, strict=True)
        )
        return tuple(
            replace(
                cell, note=" · ".join(filter(None, (cell.note, t("quality.audit.corrected", lang))))
            )
            if key == "audit" and unit.audit_corrected
            else cell
            for key, cell in zip(keys, row, strict=True)
        )

    return [
        {
            "dodo_id": u.dodo_id,
            "name": u.name,
            "href": unit_links.unit_href(targets.get(u.dodo_id), lang=lang),
            "cells": _audit_link(
                annotated(u),
                audit_at,
                targets.get(u.dodo_id),
                inspections.get(u.dodo_id, ""),
                lang,
            ),
        }
        for u in ordered
    ]


def _pct_whole(value: Decimal) -> str:
    return f"{value * 100:.0f}%"


def _rko_tiers(lang: str) -> str:
    """Пороги веса РКО словами, из `q.RKO_TIERS` (от меньшего порога к большему)."""
    tiers = sorted(q.RKO_TIERS)
    parts = [t("quality.overall.tier.zero", lang, w=_pct_whole(q.ZERO))]
    for i, (floor, weight) in enumerate(tiers):
        if i + 1 < len(tiers):
            parts.append(
                t(
                    "quality.overall.tier.below",
                    lang,
                    n=f"{tiers[i + 1][0]:.0f}",
                    w=_pct_whole(weight),
                )
            )
        else:
            parts.append(
                t("quality.overall.tier.from", lang, n=f"{floor:.0f}", w=_pct_whole(weight))
            )
    return "; ".join(parts)


def _overall_rows(c: CountryHealth, lang: str) -> list[str]:
    """Блок «Как считается итог»: словами, числа порогов — из констант `quality`."""
    rows = [
        t("quality.overall.blocks", lang),
        t("quality.overall.rko", lang, divisor=f"{q.RKO_DIVISOR:.0f}"),
        t("quality.overall.rko_weight", lang, tiers=_rko_tiers(lang)),
        t("quality.overall.maps", lang, w=_pct_whole(q.MAPS_WEIGHT)),
        t("quality.overall.rest", lang),
        t("quality.overall.sum", lang),
        t("quality.overall.missing", lang),
    ]
    rows.append(t("quality.overall.country", lang, inc=""))
    rows.append(t("quality.overall.carry", lang))
    rows.append(t("quality.overall.table", lang))
    return rows


def _dodois_note(state: str, lang: str) -> str:
    if state == quality_data.DODOIS_NOT_CONNECTED:
        return t("quality.dodois.not_connected", lang)
    if state == quality_data.DODOIS_NOT_COLLECTED:
        return t("quality.dodois.not_collected", lang)
    return ""


def _country_cells(
    c: CountryHealth,
    before: CountryHealth | None,
    lang: str,
    *,
    show_audit: bool,
    in_progress: bool,
    country: bool = True,
) -> tuple[Any, ...]:
    row = cells(
        c.values,
        before.values if before else None,
        c.currency,
        show_audit=show_audit,
        in_progress=in_progress,
        country=country,
    )
    coverage = c.values.get("total_coverage")
    if c.values.get("total") is not None and coverage is not None and coverage < 1:
        count = sum(u.values.get("total") is not None for u in c.units)
        row = (
            replace(row[0], note=t("quality.total.coverage", lang, n=count, total=len(c.units))),
            *row[1:],
        )
    return row


def _country_view(
    c: CountryHealth,
    before: CountryHealth | None,
    lang: str,
    show_audit: bool,
    key: str,
    desc: bool,
    in_progress: bool,
    targets: Mapping[str, unit_links.UnitTarget],
    inspections: Mapping[str, str],
) -> dict[str, Any]:
    channels = [
        (ch, t(f"quality.channel.{ch}", lang)) for ch in (*quality_data.SALES_CHANNELS, "other")
    ]
    by_source = sorted(c.revenue_by_source, key=lambda s: -c.revenue_by_source[s])
    return {
        "total": _country_cells(
            c,
            before,
            lang,
            show_audit=show_audit,
            in_progress=in_progress,
        ),
        "units": _unit_rows(
            c, before, show_audit, key, desc, in_progress, targets, inspections, lang
        ),
        "units_total": len(c.units),
        "overall": _overall_rows(c, lang),
        "dodois_note": _dodois_note(c.dodois, lang),
        "aggs": _agg_rows(c),
        "revenue": _revenue_rows(c.revenue, channels, c.currency),
        "revenue_sources": _revenue_rows(
            c.revenue_by_source, [(s, _source_name(s, lang)) for s in by_source], c.currency
        ),
        "kr": {
            "dine_avg": num(c.kr.dine_avg),
            "dine_count": c.kr.dine_count,
            "delivery_avg": num(c.kr.delivery_avg),
            "delivery_count": c.kr.delivery_count,
        },
        "maps": [
            {"name": m.provider, "score": num(m.score), "units": m.units, "reviews": m.reviews}
            for m in c.maps
        ],
        "periods": _period_rows(c, lang),
    }


def _has_values(c: CountryHealth) -> bool:
    return any(
        c.values.get(key) is not None
        for key in ("lko", "rs", "audit", "kr", "maps", "aggs", "rev_dine", "rev_delivery")
    )


def _network_rows(
    now: dict[str, CountryHealth],
    before: dict[str, CountryHealth],
    lang: str,
    show_audit: bool,
    href: Callable[[str], str],
    key: str,
    desc: bool,
    in_progress: bool,
) -> list[dict[str, Any]]:
    ordered = sorted_by(
        [c for c in now.values() if _has_values(c)],
        key,
        desc,
        lambda c: country_title(c.code, lang).casefold(),
        lambda c: c.values,
    )
    return [
        {
            "title": country_title(c.code, lang),
            "href": href(c.code),
            "units": len(c.units),
            "cells": _country_cells(
                c,
                before.get(c.code),
                lang,
                show_audit=show_audit,
                in_progress=in_progress,
                country=False,
            ),
        }
        for c in ordered
    ]


def _no_data_links(
    now: dict[str, CountryHealth], lang: str, href: Callable[[str], str]
) -> list[dict[str, str]]:
    """Страны без единого значения за месяц — одной строкой под таблицей."""
    empty = [c for c in now.values() if not _has_values(c)]
    empty.sort(key=lambda c: country_title(c.code, lang).casefold())
    return [{"title": country_title(c.code, lang), "href": href(c.code)} for c in empty]


CARRIED_SHOWN = 5


def _carried_rows(c: CountryHealth | None, lang: str) -> tuple[str, ...]:
    """Под «?»: у каких пиццерий месяц карты не принят, взято значение прошлого (D733)."""
    if c is None:
        return ()
    items = [
        f"{u.name} · {provider} ← {month_title(src, lang)}"
        for u in c.units
        for provider, src in u.maps_carried
    ]
    if not items:
        return ()
    more = len(items) - CARRIED_SHOWN
    listed = "; ".join(items[:CARRIED_SHOWN]) + (f" … +{more}" if more > 0 else "")
    return (t("quality.tip.maps_carried", lang, n=len(items), items=listed),)


def _freshness_rows(
    lang: str, show_audit: bool, source: str = "", carried: tuple[str, ...] = ()
) -> tuple[str, ...]:
    try:
        states = dodois_metrics.load_states()
    except DbError:
        log.warning("Качество: состояние сбора Dodo IS не прочиталось", exc_info=True)
        states = []
    done = [s.last_ok_at for s in states if s.last_ok_at]
    dodois = (
        t("quality.tip.dodois", lang, at=max(done).strftime("%d.%m %H:%M"))
        if done
        else t("quality.tip.dodois_none", lang)
    )
    failed = sorted(s.country_code for s in states if s.last_error)
    errors = (t("quality.tip.dodois_error", lang, countries=", ".join(failed)),) if failed else ()
    return (
        t("quality.tip.unit", lang),
        t("quality.tip.overall", lang),
        t("quality.tip.rko", lang),
        t("quality.tip.tone", lang),
        *((t("quality.tip.audit", lang),) if show_audit else ()),
        *carried,
        dodois,
        *errors,
        *((t(f"quality.tip.source.{source}", lang),) if source else ()),
    )


def _next_link(
    period: registry_period.Period, today: date, select: Callable[..., str]
) -> str | None:
    """Стрелка «позже»: в будущее листать некуда."""
    following = registry_period.shift(period, 1)
    if following is None or following.start is None or following.start > today:
        return None
    return registry_view.period_link(period, 1, select)


def _audit_inspections(reach: Any, code: str, month: date) -> dict[str, str]:
    """Проверки для ссылок из ячейки «Проверка»; сбой чтения — без ссылок, таблица жива."""
    try:
        snapshot = quality_snapshot.find(reach, (code,), month, audit=True)
        if snapshot is not None:
            inputs = snapshot.months[month]
            return {
                unit: row.inspection_id
                for unit, row in inputs.audits.items()
                if inputs.audit_countries[unit] == code
            }
        return quality_read.audit_inspections(reach, (code,), month)
    except (DbError, RatingsError):
        log.warning("Качество: проверки для ссылок не прочитались", exc_info=True)
        return {}


def render(lang: str) -> str:
    """Экран «Качество»; страна, период и порядок — из адреса."""
    today = date.today()
    reach = auth.current_reach()
    code = (request.args.get("country") or "").strip().upper()[:2] or None
    period = resolve_period(request.args, today)
    months = period_months(period, today)
    sort_key = request.args.get("sort", "name")
    sort_key = sort_key if sort_key in SORT_KEYS else "name"
    desc = request.args.get("dir") == "desc"
    base = section("quality").path
    keep_lang = request.args.get("lang", "")
    variant = request.args.get("variant", "overview" if code else "clusters")
    # Прежняя «Сводка блоков» (`map`) заменена главной страницей кластеров (D817).
    variant = "clusters" if variant == "map" else variant
    variant = variant if variant in quality_visuals.ACCEPTED else "overview"
    cluster_key = (request.args.get("cluster") or "").strip().upper()[:12]
    # Форма фильтра шлёт `c=PL&c=RS`, ссылки экрана — `c=PL,RS`; принимаются оба вида.
    picked_codes = _listed(",".join(request.args.getlist("c")), 2)
    picked_units = frozenset(_listed(",".join(request.args.getlist("u")), 64))
    if variant in quality_visuals.CLUSTER_VIEWS:
        # Кластеры читают весь охват: страна выбирается внутри разбора кластера.
        code = None
    #: Контроль проверок decimus не видит (D420, `inspection.read`): без права ни чтения
    #: проверок, ни столбца «Проверка».
    show_audit = guard.may("inspection.read")

    def select(**changes: str) -> str:
        """Адрес экрана с этими изменениями; остальное (страна, период, порядок) сохраняется."""
        params: dict[str, Any] = {
            "country": code or "",
            "sort": sort_key if sort_key != "name" else "",
            "dir": "desc" if desc else "asc" if sort_key != "name" else "",
            "lang": keep_lang,
            "variant": variant,
            "metric": request.args.get("metric", ""),
            "source": request.args.get("source", ""),
            "cluster": cluster_key,
            "c": ",".join(picked_codes),
            "u": ",".join(sorted(picked_units)),
            **period.params(),
            **changes,
        }
        if params["variant"] != "cluster":
            params.update(cluster="", c="", u="")
        return url_for("quality", **{k: v for k, v in params.items() if v})

    def link(country: str | None) -> str:
        return select(country=country or "")

    def order_link(key: str, descending: bool) -> str:
        if key == "name":
            return select(sort="", dir="desc" if descending else "")
        return select(sort=key, dir="desc" if descending else "asc")

    try:
        scope = _scope(reach.countries)
        if code and code not in scope:
            abort(404)
        if not code and variant in {"overview", "metrics"}:
            code = next(iter(sorted(scope, key=lambda c: country_title(c, lang).casefold())), None)
        data_scope = (code,) if code and variant in {"overview", "metrics"} else scope
        before_months = tuple(shift(m, -len(months)) for m in months)
        quality_snapshot.prepare(reach, data_scope, (*months, *before_months), audit=show_audit)
        now = quality_data.load_period(reach, data_scope, months, with_audit=show_audit)
        before = quality_data.load_period(reach, data_scope, before_months, with_audit=show_audit)
    except (DbError, RatingsError):
        log.exception("Качество: данные не прочитались")
        return render_template(
            "quality/index.html", failed=True, view=None, section_path=base, pick_norail=True
        )
    try:
        latest_data = dodois_metrics.latest_available_month((code,) if code else scope)
    except (DbError, RatingsError):
        log.warning("Качество: последний месяц данных не прочитался")
        latest_data = None
    countries = (
        {
            "href": select(country="", variant="compare"),
            "title": t("quality.network", lang),
            "on": not code,
        },
        *(
            {
                "href": select(
                    country=c, variant="metrics" if variant == "metrics" else "overview"
                ),
                "title": country_title(c, lang),
                "on": c == code,
            }
            for c in sorted(scope, key=lambda c: country_title(c, lang).casefold())
        ),
    )
    visible = shown(show_audit, country=bool(code))
    firsts = group_starts(visible)
    group_sizes = {g: sum(1 for c in visible if c.group == g) for g in {c.group for c in visible}}

    def column(key: str, group: str = "", first: bool = False) -> dict[str, Any]:
        return {
            "key": key,
            "label": t(
                "quality.col.unit" if key == "name" else f"quality.col.{key}",
                lang,
                w=_pct_whole(q.MAPS_WEIGHT),
            ),
            "href": order_link(key, not (sort_key == key and desc)),
            "asc_href": order_link(key, False),
            "desc_href": order_link(key, True),
            "on": sort_key == key,
            "desc": sort_key == key and desc,
            "group": group,
            "group_label": t(f"quality.group.{group}", lang) if group and first else "",
            #: Памятка под «?» у заголовка группы «Карты» (по пиццерии и по стране).
            "group_tip": (t("quality.tip.maps_head", lang),) if group == "maps" and first else (),
            "group_span": group_sizes.get(group, 1),
            "edge": first,
        }

    columns = (
        column("name"),
        *(column(c.key, c.group, f) for c, f in zip(visible, firsts, strict=True)),
    )
    in_progress = months[-1] >= today.replace(day=1)
    clusters_view, cluster_view = _cluster_views(
        variant,
        cluster_key,
        picked_codes,
        picked_units,
        scope,
        now,
        before,
        months,
        lang,
        show_audit,
        select,
    )
    view: dict[str, Any] | None = None
    view_source = now[code].rating_source if code else ""
    network: list[dict[str, Any]] = []
    if code:
        targets = unit_links.by_code()
        view = _country_view(
            now[code],
            before.get(code),
            lang,
            show_audit,
            sort_key,
            desc,
            in_progress,
            targets,
            _audit_inspections(reach, code, months[0])
            if show_audit and targets and len(months) == 1
            else {},
        )
    else:
        network = _network_rows(now, before, lang, show_audit, link, sort_key, desc, in_progress)
    quick_all = t("registry.period.all", lang)
    hidden = {
        k: v
        for k, v in {
            "country": code or "",
            "sort": sort_key if sort_key != "name" else "",
            "dir": "desc" if desc else "asc" if sort_key != "name" else "",
            "lang": keep_lang,
            "variant": variant,
            "metric": request.args.get("metric", ""),
            "source": request.args.get("source", ""),
            "cluster": cluster_key if variant == "cluster" else "",
            "c": ",".join(picked_codes) if variant == "cluster" else "",
            "u": ",".join(sorted(picked_units)) if variant == "cluster" else "",
        }.items()
        if v
    }
    if cluster_view is not None:
        cluster_view["hidden"] = {
            k: v
            for k, v in {
                "lang": keep_lang,
                "variant": "cluster",
                "cluster": cluster_key,
                **period.params(),
            }.items()
            if v
        }
        cluster_view["reset"] = select(c="", u="")
    span = span_title(months, lang)
    manual_rows = None
    if code and len(months) == 1 and guard.may("ratings.manage"):
        manual_rows = quality_inputs.rows(now[code], months[0])
    visual = quality_visuals.build(
        now,
        before,
        code,
        lang,
        show_audit,
        country_title,
        lambda c: select(country=c or "", variant="overview"),
    )
    comparison_columns = [
        {**column("name"), "label": t("quality.col.country", lang)},
        column("total"),
        *(
            {
                **column(b["key"] if b["key"] == "lko" else b["key"] + "_adj"),
                "label": b["title"],
                "weight": b["weight"],
            }
            for b in (visual["focus"]["blocks"] if visual["focus"] else [])
        ),
    ]
    visual["countries"] = sorted_by(
        visual["countries"],
        sort_key,
        desc,
        lambda c: c["title"].casefold(),
        lambda c: now[c["code"]].values,
    )
    detail = None
    detail_history = None
    detail_history_failed = False
    if code and visual["focus"]:
        chosen = quality_detail.selection(
            request.args.get("metric", "lko"), request.args.get("source", ""), show_audit
        )
        detail = quality_detail.build(
            visual["focus"],
            before[code].values if code in before else {},
            lang,
            chosen,
            select,
            view["units"] if view else [],
            months[-1],
        )
        if request.args.get("history") == "1":
            try:
                detail_history = quality_detail.history_rows(
                    quality_history.load(reach, code, months[-1], show_audit), chosen, lang
                )
            except (DbError, RatingsError):
                detail_history_failed = True
    return render_template(
        "quality/index.html",
        detail=detail,
        detail_history=detail_history,
        detail_history_failed=detail_history_failed,
        failed=False,
        variant=variant,
        variants=[
            {
                "key": v,
                "href": select(variant=v),
                "title": t(f"quality.visual.variant.{v}", lang),
                "on": v == variant or (v == "clusters" and variant == "cluster"),
            }
            for v in quality_visuals.VARIANTS
        ],
        clusters_view=clusters_view,
        cluster_view=cluster_view,
        in_progress=in_progress,
        visual=visual,
        comparison_columns=comparison_columns,
        local_views=(
            quality_visuals.COUNTRY_VIEWS
            if code and set(data_scope) == set(scope)
            else ("overview", "metrics")
            if code
            else ("compare",)
        ),
        local_view_base=select(variant=variant),
        compare_href=select(country="", variant="compare"),
        history_href=url_for(
            "quality_history",
            country=code or next(iter(now), ""),
            month=months[-1].strftime("%Y-%m"),
            lang=lang,
        ),
        details_open=request.args.get("details") == "1",
        view=view,
        network=network,
        no_data=_no_data_links(now, lang, link) if not code else [],
        no_data_title=span.lower() if lang == "ru" else span,
        columns=columns,
        pick_norail=True,
        code=code,
        title=country_title(code, lang) if code else t("quality.network", lang),
        countries=countries,
        period=period,
        period_title=registry_view.period_title(period, lang),
        period_prev=registry_view.period_link(period, -1, select),
        period_next=_next_link(period, today, select),
        period_quick=tuple(
            o
            for o in registry_view.period_quick(period, today, lang, select)
            if o["title"] != quick_all
        ),
        period_hidden=hidden,
        period_action=base,
        period_note=period_note(months, period, lang, today),
        latest_data_href=(
            select(period="", **registry_period.month_of(latest_data).params())
            if latest_data and latest_data < months[0]
            else None
        ),
        latest_data_title=month_title(latest_data, lang) if latest_data else None,
        tip_rows=_freshness_rows(
            lang, show_audit, view_source, _carried_rows(now.get(code) if code else None, lang)
        ),
        show_audit=show_audit,
        freshness=ratings_freshness.build(lang, {}),
        manual_rows=manual_rows,
        manual_result=request.args.get("manual_result", ""),
        manual_month=months[0].isoformat(),
        manual_last=min(today, shift(months[0], 1) - timedelta(days=1)).isoformat(),
        manual_platforms=(
            sorted(
                (
                    quality_data.AGGREGATOR_NAMES
                    | {
                        quality_data.aggregator_id(a.name): a.name
                        for u in now[code].units
                        for a in u.aggs
                    }
                ).items()
            )
            if code
            else []
        ),
        section_path=base,
    )


def _listed(raw: str, size: int) -> tuple[str, ...]:
    """Коды через запятую из адреса (`c=PL,RS`), без пустых и повторов, ограниченной длины."""
    seen: dict[str, None] = {}
    for part in raw.split(",")[:500]:
        value = part.strip()[:size]
        if value:
            seen[value.upper() if size == 2 else value] = None
    return tuple(seen)


def _cluster_map(scope: tuple[str, ...]) -> dict[str, tuple[str, ...]]:
    """Непустые кластеры охвата в порядке справочника (`report.CLUSTERS`)."""
    try:
        rows = read.countries()
    except (DbError, RatingsError):
        log.exception("Качество: справочник кластеров не прочитался")
        return {}
    shown = set(scope)
    found: dict[str, tuple[str, ...]] = {}
    for key in CLUSTERS:
        members = tuple(r.code for r in rows if r.cluster == key and r.code in shown)
        if members:
            found[key] = members
    return found


def _delta_label(months: tuple[date, ...], lang: str) -> str:
    if len(months) == 1:
        return t(
            "quality.cl.delta.month", lang, month=delta_month(shift(months[0], -1).month, lang)
        )
    return t("quality.cl.delta.period", lang)


def _cluster_views(
    variant: str,
    key: str,
    picked_codes: tuple[str, ...],
    picked_units: frozenset[str],
    scope: tuple[str, ...],
    now: Mapping[str, CountryHealth],
    before: Mapping[str, CountryHealth],
    months: tuple[date, ...],
    lang: str,
    audit: bool,
    select: Callable[..., str],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Главная «Кластеры» или разбор кластера (D817); остальные вкладки — `None, None`."""
    if variant not in quality_visuals.CLUSTER_VIEWS:
        return None, None
    clusters = _cluster_map(scope)
    label = _delta_label(months, lang)

    def title(c: str) -> str:
        return country_title(c, lang)

    def cluster_link(k: str) -> str:
        return select(variant="cluster", cluster=k, c="", u="", country="")

    def country_link(c: str) -> str:
        return select(variant="overview", country=c)

    if variant == "clusters":
        view = quality_clusters.overview(
            clusters, now, before, lang, audit, title, cluster_link, country_link, label
        )
        view["switch"] = [
            {"href": cluster_link(k), "title": t(f"ratings.cluster.{k}", lang), "on": False}
            for k in clusters
        ]
        return view, None
    if key not in clusters:
        abort(404)
    targets = unit_links.by_code()
    codes = clusters[key]
    view = quality_clusters.detail(
        key,
        codes,
        tuple(c for c in picked_codes if c in codes),
        picked_units,
        now,
        before,
        lang,
        audit,
        title,
        country_link,
        lambda unit_id: unit_links.unit_href(targets.get(unit_id), lang=lang),
        label,
    )
    view["switch"] = [
        {"href": cluster_link(k), "title": t(f"ratings.cluster.{k}", lang), "on": k == key}
        for k in clusters
    ]
    view["back"] = select(variant="clusters", cluster="", c="", u="")
    return None, view


def install(app: Flask, conf: Settings) -> None:
    """Повесить экран «Качество». Заслон раздела — общий (`view.quality`)."""
    path = section("quality").path
    quality_inputs.install(app)

    @app.get(path + "/history", endpoint="quality_history")
    def history() -> Any:
        lang = ui_lang.request_lang(conf.ui_lang)
        reach = auth.current_reach()
        code = request.args.get("country", "").strip().upper()
        if code not in _scope(reach.countries):
            abort(404)
        month = parse_month(request.args.get("month", ""), date.today())
        return quality_history.response(reach, code, month, guard.may("inspection.read"), lang)

    @app.get(path, endpoint="quality")
    def quality() -> str:
        return render(ui_lang.request_lang(conf.ui_lang))
