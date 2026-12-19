"""Представления «Кластеры» и «Разбор кластера» страницы качества (D817).

Главная страница качества — сводка сети и карточки кластеров; карточка открывает разбор
кластера с фильтром стран и пиццерий, а страна в нём — обычный разбор страны. Числа берутся
из готовых `CountryHealth` (`quality_data`), свёртка — `domain.quality_clusters`; здесь только
подписи, ссылки и порядок. Состав кластеров — справочник `ratings.countries.cluster`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal
from typing import Any

from src.domain import quality_clusters as qc
from src.ratings.quality_data import CountryHealth

from .quality_cells import DASH, num
from .texts import t

#: Сколько стран перечислять именами в подписи карточки; больше — «12 стран».
NAMED_COUNTRIES = 6

Link = Callable[[str], str]


def plural(n: int, key: str, lang: str) -> str:
    """«1 пиццерия», «3 пиццерии», «5 пиццерий»; в английском — одна или много."""
    if lang != "ru":
        form = "one" if n == 1 else "many"
    elif n % 10 == 1 and n % 100 != 11:
        form = "one"
    elif 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        form = "few"
    else:
        form = "many"
    return t(f"quality.cl.{key}.{form}", lang, n=n)


def signed(value: Decimal | None) -> str:
    """Изменение со знаком и настоящим минусом; ноль — «0.00»."""
    if value is None:
        return ""
    text = num(abs(value), 2)
    return ("+" if value > 0 else "−" if value < 0 else "") + text


def share(part: int, whole: int) -> str:
    if not whole:
        return "0%"
    p = part * 100 / whole
    return "<1%" if 0 < p < 1 else f"{round(p)}%"


def units_of(
    codes: Sequence[str],
    now: Mapping[str, CountryHealth],
    before: Mapping[str, CountryHealth],
    picked: frozenset[str] = frozenset(),
) -> list[qc.Unit]:
    """Пиццерии стран выборки с их прошлым периодом; `picked` сужает до этих пиццерий."""
    found: list[qc.Unit] = []
    for code in codes:
        if code not in now:
            continue
        old = {u.dodo_id: u.values for u in before[code].units} if code in before else {}
        found.extend(
            qc.Unit(u.dodo_id, u.name, code, u.values, old.get(u.dodo_id))
            for u in now[code].units
            if not picked or u.dodo_id in picked
        )
    return found


def _zones(s: qc.Summary, lang: str) -> dict[str, Any]:
    """Полоса и легенда зон: «без итога» — одна зона из неполных и пустых."""
    none = s.zones[qc.PARTIAL] + s.zones[qc.NODATA]
    parts = [
        (qc.GOOD, s.zones[qc.GOOD]),
        (qc.WATCH, s.zones[qc.WATCH]),
        (qc.RISK, s.zones[qc.RISK]),
        ("none", none),
    ]
    return {
        "bar": [
            {"tone": z, "n": n, "width": f"{n * 100 / s.units:.2f}%"}
            for z, n in parts
            if n and s.units
        ],
        "legend": [
            {
                "tone": z,
                "n": n,
                "share": share(n, s.units),
                "title": t(f"quality.cl.zone.{z}", lang),
                "range": t(f"quality.cl.range.{z}", lang) if z != "none" else "",
            }
            for z, n in parts
        ],
        "partial": s.zones[qc.PARTIAL],
        "nodata": s.zones[qc.NODATA],
    }


def _status(s: qc.Summary, lang: str) -> dict[str, str]:
    tone = qc.tone(s.total) if s.total is not None else "none"
    return {"tone": tone, "title": t(f"quality.cl.status.{tone}", lang)}


def _blocks(s: qc.Summary, network: qc.Summary | None, lang: str) -> list[dict[str, Any]]:
    """Три блока выборки; с сетью — отклонение и метки на шкале 3–5."""
    rows = []
    for key in s.blocks:
        value = s.blocks[key]
        base = network.blocks.get(key) if network else None
        rows.append(
            {
                "key": key,
                "title": t(f"quality.cl.title.{key}", lang),
                "weight": "50%" if key == "lko" else "25%",
                "text": num(value, 2),
                "tone": qc.tone(value) if value is not None else "none",
                "vs": signed(value - base) if value is not None and base is not None else "",
                "vs_tone": "up"
                if value is not None and base is not None and value >= base
                else "down",
                "at": _scale(value),
                "base_at": _scale(base),
            }
        )
    return rows


def _scale(value: Decimal | None) -> str:
    """Положение на шкале 3–5 в процентах; ниже 3 прижимается к краю."""
    if value is None:
        return ""
    return f"{max(0.0, min(100.0, (float(value) - 3) * 50)):.1f}%"


def _verdict(s: qc.Summary, lang: str) -> str:
    """Одна фраза о выборке из её же чисел, без оценочных догадок."""
    if not s.units:
        return t("quality.cl.verdict.empty", lang)
    present = [(k, v) for k, v in s.blocks.items() if v is not None]
    weak = min(present, key=lambda p: p[1]) if present else None
    tail = (
        t(
            "quality.cl.verdict.weakest",
            lang,
            block=t(f"quality.cl.block.{weak[0]}", lang),
            v=num(weak[1], 2),
        )
        if weak
        else ""
    )
    if not s.with_total:
        return t("quality.cl.verdict.no_total", lang) + (" " + tail if tail else "")
    good = share(s.zones[qc.GOOD], s.units)
    low = share(s.zones[qc.WATCH] + s.zones[qc.RISK], s.units)
    return t("quality.cl.verdict.mix", lang, good=good, low=low) + (" " + tail if tail else "")


def _weak_line(s: qc.Summary, lang: str) -> dict[str, Any]:
    return {
        "text": t("quality.cl.weak", lang, n=s.weak, total=s.units)
        if s.weak
        else t("quality.cl.weak.none", lang),
        "alert": bool(s.weak),
    }


def _summary_view(s: qc.Summary, lang: str, delta_label: str) -> dict[str, Any]:
    return {
        "total": num(s.total, 2),
        "has_total": s.total is not None,
        "delta": signed(s.delta),
        "delta_tone": "" if s.delta is None else "down" if s.delta < 0 else "up",
        "delta_label": delta_label
        if s.delta is not None
        else t("quality.cl.delta.none", lang)
        if s.total is not None
        else t("quality.cl.total.none", lang),
        "coverage": t("quality.cl.coverage", lang, n=s.with_total, total=s.units),
        "units": s.units,
        "units_label": plural(s.units, "unit", lang),
        "weak_n": s.weak,
        "status": _status(s, lang),
        "zones": _zones(s, lang),
        "weak": _weak_line(s, lang),
        "verdict": _verdict(s, lang),
    }


def _country_chip(
    code: str,
    now: Mapping[str, CountryHealth],
    before: Mapping[str, CountryHealth],
    audit: bool,
    title: Callable[[str], str],
    link: Link,
    lang: str,
) -> dict[str, Any]:
    """Строка страны в карточке: итог, а без итога — слабый блок или причина.

    `rank` упорядочивает: с итогом (от высокого), слабый блок, без итога, без данных."""
    s = qc.summarize(units_of((code,), now, before), audit)
    base = {"title": title(code), "href": link(code)}
    if s.total is not None:
        return {
            **base,
            "text": num(s.total, 2),
            "tone": qc.tone(s.total),
            "strong": True,
            "rank": (0, -s.total),
        }
    present = [(k, v) for k, v in s.blocks.items() if v is not None]
    if present:
        key, value = min(present, key=lambda p: p[1])
        if value < qc.LOW:
            label = t(f"quality.cl.short.{key}", lang)
            return {
                **base,
                "text": f"{label} {num(value, 2)}",
                "tone": qc.RISK,
                "strong": True,
                "rank": (1, value),
            }
        return {
            **base,
            "text": t("quality.cl.no_total", lang),
            "tone": "none",
            "strong": False,
            "rank": (2, Decimal(0)),
        }
    return {
        **base,
        "text": t("quality.cl.no_data", lang),
        "tone": "none",
        "strong": False,
        "rank": (3, Decimal(0)),
    }


def subtitle(codes: Sequence[str], units: int, title: Callable[[str], str], lang: str) -> str:
    """«30 пиццерий», «ОАЭ, Нигерия · 43 пиццерии» или «12 стран · 64 пиццерии»."""
    n_units = plural(units, "unit", lang)
    if len(codes) == 1:
        return n_units
    names = (
        ", ".join(title(c) for c in codes)
        if len(codes) <= NAMED_COUNTRIES
        else plural(len(codes), "country", lang)
    )
    return f"{names} · {n_units}"


def overview(
    clusters: Mapping[str, tuple[str, ...]],
    now: Mapping[str, CountryHealth],
    before: Mapping[str, CountryHealth],
    lang: str,
    audit: bool,
    title: Callable[[str], str],
    cluster_link: Link,
    country_link: Link,
    delta_label: str,
) -> dict[str, Any]:
    """Сводка сети и карточки кластеров. `clusters` — непустые кластеры охвата в порядке показа."""
    everyone = units_of(tuple(now), now, before)
    network = qc.summarize(everyone, audit)
    cards = []
    for key, codes in clusters.items():
        s = qc.summarize(units_of(codes, now, before), audit)
        chips = [_country_chip(c, now, before, audit, title, country_link, lang) for c in codes]
        chips.sort(key=lambda c: (*c["rank"], c["title"].casefold()))
        cards.append(
            {
                "key": key,
                "title": t(f"ratings.cluster.{key}", lang),
                "href": cluster_link(key),
                "sub": subtitle(
                    sorted(codes, key=lambda c: title(c).casefold()), s.units, title, lang
                ),
                **_summary_view(s, lang, delta_label),
                "blocks": _blocks(s, None, lang),
                "countries": chips if len(codes) > 1 else [],
            }
        )
    return {"network": _summary_view(network, lang, delta_label), "cards": cards}


def _unit_row(
    u: qc.Unit, audit: bool, title: Callable[[str], str], unit_link: Link, lang: str
) -> dict[str, Any]:
    total = qc.total(u.now, audit)
    delta = qc.change(u, audit)
    zone = qc.zone(u.now, audit)
    return {
        "id": u.id,
        "name": u.name,
        "href": unit_link(u.id),
        "country": title(u.country),
        "total": num(total, 2),
        "total_tone": qc.tone(total) if total is not None else "none",
        "delta": signed(delta) or DASH,
        "delta_tone": "" if delta is None or delta == 0 else "down" if delta < 0 else "up",
        "blocks": [
            {"text": num(v, 2), "tone": qc.tone(v) if v is not None else "none"}
            for k in qc.keys(audit)
            for v in (qc.block(u.now, k),)
        ],
        "zone": zone,
        "zone_title": t(f"quality.cl.unit_zone.{zone}", lang),
    }


def _attention(
    units: Sequence[qc.Unit],
    audit: bool,
    title: Callable[[str], str],
    unit_link: Link,
    lang: str,
    many_countries: bool,
) -> list[dict[str, Any]]:
    """Четыре колонки «Что требует внимания»: низкий итог, падение, слабый блок, рост."""

    def where(u: qc.Unit, extra: str = "") -> str:
        parts = [title(u.country)] if many_countries else []
        return " · ".join([*parts, *([extra] if extra else [])])

    def row(u: qc.Unit, value: str, tone: str, note: str) -> dict[str, Any]:
        return {"name": u.name, "href": unit_link(u.id), "note": note, "value": value, "tone": tone}

    def total_note(u: qc.Unit) -> str:
        return where(u, t("quality.cl.total_is", lang, v=num(qc.total(u.now, audit), 2)))

    return [
        {
            "title": t("quality.cl.att.lowest", lang),
            "empty": t("quality.cl.att.lowest.none", lang),
            "rows": [
                row(u, num(v, 2), qc.tone(v), where(u))
                for u in qc.lowest(units, audit)
                for v in (qc.total(u.now, audit),)
            ],
        },
        {
            "title": t("quality.cl.att.drops", lang),
            "empty": t("quality.cl.att.drops.none", lang),
            "rows": [
                row(u, signed(qc.change(u, audit)), "down", total_note(u))
                for u in qc.movers(units, audit, up=False)
            ],
        },
        {
            "title": t("quality.cl.att.weak", lang),
            "empty": t("quality.cl.att.weak.none", lang),
            "rows": [
                row(u, num(v, 2), qc.tone(v), where(u, t(f"quality.cl.block.{k}", lang)))
                for u, k, v in qc.weak_blocks(units, audit)
            ],
        },
        {
            "title": t("quality.cl.att.rises", lang),
            "empty": t("quality.cl.att.rises.none", lang),
            "rows": [
                row(u, signed(qc.change(u, audit)), "up", total_note(u))
                for u in qc.movers(units, audit, up=True)
            ],
        },
    ]


def detail(
    key: str,
    codes: tuple[str, ...],
    picked_countries: tuple[str, ...],
    picked_units: frozenset[str],
    now: Mapping[str, CountryHealth],
    before: Mapping[str, CountryHealth],
    lang: str,
    audit: bool,
    title: Callable[[str], str],
    country_link: Link,
    unit_link: Link,
    delta_label: str,
) -> dict[str, Any]:
    """Разбор кластера: выборка по фильтру стран и пиццерий, сравнение с сетью охвата."""
    chosen = picked_countries or codes
    units = units_of(chosen, now, before, picked_units)
    s = qc.summarize(units, audit)
    network = qc.summarize(units_of(tuple(now), now, before), audit)
    ordered_codes = sorted(chosen, key=lambda c: title(c).casefold())
    countries: list[tuple[Decimal | None, dict[str, Any]]] = []
    for code in ordered_codes:
        cs = qc.summarize(units_of((code,), now, before, picked_units), audit)
        if not cs.units:
            continue
        countries.append(
            (
                cs.total,
                {
                    "code": code,
                    "title": title(code),
                    "href": country_link(code),
                    "total": num(cs.total, 2),
                    "total_tone": qc.tone(cs.total) if cs.total is not None else "none",
                    "delta": signed(cs.delta) or DASH,
                    "delta_tone": ""
                    if cs.delta is None or cs.delta == 0
                    else "down"
                    if cs.delta < 0
                    else "up",
                    "blocks": [
                        {"text": num(v, 2), "tone": qc.tone(v) if v is not None else "none"}
                        for v in cs.blocks.values()
                    ],
                    "zones": _zones(cs, lang),
                    "coverage": t("quality.cl.with_total", lang, n=cs.with_total, total=cs.units),
                },
            )
        )
    # С итогом — от высокого к низкому, без итога — в конце по названию.
    countries.sort(key=lambda p: (p[0] is None, -(p[0] or 0), p[1]["title"]))
    pool = units_of(chosen, now, before)
    return {
        "key": key,
        "title": t(f"ratings.cluster.{key}", lang),
        "sub": subtitle(ordered_codes, s.units, title, lang)
        if len(ordered_codes) <= 1
        else f"{plural(len(ordered_codes), 'country', lang)} · {plural(s.units, 'unit', lang)}",
        **_summary_view(s, lang, delta_label),
        "blocks": _blocks(s, network, lang),
        "attention": _attention(units, audit, title, unit_link, lang, len(chosen) > 1),
        "countries": [c for _, c in countries] if len(chosen) > 1 else [],
        "units_rows": [
            _unit_row(u, audit, title, unit_link, lang) for u in qc.ordered(units, audit)
        ],
        "block_titles": [t(f"quality.cl.title.{k}", lang) for k in qc.keys(audit)],
        "filter_countries": [
            {"code": c, "title": title(c), "on": c in picked_countries}
            for c in sorted(codes, key=lambda c: title(c).casefold())
        ],
        "filter_units": [
            {"id": u.id, "title": u.name, "country": title(u.country), "on": u.id in picked_units}
            for u in sorted(pool, key=lambda u: (title(u.country).casefold(), u.name.casefold()))
        ],
        "picked_countries": len(picked_countries),
        "picked_units": len([u for u in pool if u.id in picked_units]),
        "all_countries": len(codes),
        "all_units": len(pool),
        "multi_country": len(chosen) > 1,
    }
