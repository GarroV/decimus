"""Три представления качества: готовые оценки и предварительные визуальные ориентиры.

Не меняет методику и не пересчитывает отчёты. Все числа приходят из quality_data;
4 / 4.5 — предложенные границы объяснения, а не классы нарушений или буквы аудита.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from decimal import Decimal
from math import floor
from typing import Any

from src.ratings.quality_data import CountryHealth, UnitHealth

from . import quality_evidence
from .quality_cells import num
from .texts import t

VARIANTS = ("overview", "compare", "map")
BLOCKS = (("lko", "lko"), ("rs", "rs_adj"), ("audit", "audit_adj"))


def tone(value: Decimal | None) -> str:
    """Предварительная подсветка; пустое значение никогда не становится зелёным."""
    if value is None:
        return "missing"
    return (
        "risk"
        if value < quality_evidence.LOW
        else "watch"
        if value < quality_evidence.TARGET
        else "good"
    )


def _blocks(values: Mapping[str, Decimal | None], lang: str, audit: bool) -> list[dict[str, Any]]:
    return [
        {
            "key": key,
            "title": t(f"quality.visual.{key}", lang),
            "value": values.get(field),
            "text": num(values.get(field), 2),
            "raw": num(values.get(key), 1) if key != "lko" and values.get(key) is not None else "",
            "tone": tone(values.get(field)),
            "position": max(0, min(100, float(values.get(field) or 0) * 20)),
            "weight": "50%" if key == "lko" else "25%",
        }
        for key, field in BLOCKS
        if key != "audit" or audit
    ]


def _state(blocks: list[dict[str, Any]], incomplete: bool) -> str:
    if any(b["tone"] == "risk" for b in blocks):
        return "risk"
    if incomplete:
        return "missing"
    return "watch" if any(b["tone"] == "watch" for b in blocks) else "good"


def _partial(unit: UnitHealth) -> bool:
    weight = unit.values.get("lko_w_sum")
    return unit.values.get("lko") is not None and (weight is None or weight < 1)


def build(
    now: Mapping[str, CountryHealth],
    before: Mapping[str, CountryHealth],
    selected: str | None,
    lang: str,
    audit: bool,
    title: Callable[[str, str], str],
    link: Callable[[str | None], str],
    *,
    full_scale: bool = False,
) -> dict[str, Any]:
    """Один набор данных для всех компоновок, только страны разрешённого охвата."""
    countries: list[dict[str, Any]] = []
    for code, country in sorted(now.items(), key=lambda p: title(p[0], lang).casefold()):
        blocks = _blocks(country.values, lang, audit)
        n = len(country.units)
        complete = sum(u.values.get("total") is not None for u in country.units) if audit else 0
        partial = sum(_partial(u) for u in country.units)
        carried = sum(bool(u.carried or u.maps_carried) for u in country.units)
        incomplete = not audit or not n or complete < n or partial > 0
        state = _state(blocks, incomplete)
        # Ограничение данных не скрывает уже известный слабый блок.
        issues = []
        for unit in country.units:
            unit_blocks = _blocks(unit.values, lang, audit)
            weak = [b for b in unit_blocks if b["tone"] in ("risk", "watch")]
            missing = any(b["value"] is None for b in unit_blocks)
            if not (weak or missing or _partial(unit)):
                continue
            priority = min((b["value"] for b in weak), default=Decimal(6))
            issues.append(
                {
                    "id": unit.dodo_id,
                    "name": unit.name,
                    "priority": priority,
                    "reason": "; ".join(f"{b['title']}: {b['text']}/5" for b in weak)
                    or t("quality.visual.missing_sources", lang),
                    "tone": "risk" if priority < 4 else "watch" if weak else "missing",
                    "partial": missing or _partial(unit),
                }
            )
        issues.sort(key=lambda u: (u["priority"], u["name"]))
        total = country.values.get("total") if audit else None
        old = before.get(code)
        explanation = quality_evidence.build(country, old, lang, audit)
        # Средний рейтинг страны не должен скрывать слабую отдельную пиццерию.
        if explanation["risk_units"]:
            state = "risk"
        elif state == "good" and explanation["low_units"]:
            state = "watch"
        for block in blocks:
            block.update(explanation["block_info"][block["key"]])
        previous = old.values.get("total") if old and audit else None
        movement = None if total is None or previous is None else total - previous
        href = link(code)
        countries.append(
            {
                "code": code,
                "title": title(code, lang),
                "href": href,
                "detail_href": href + "&details=1#quality-details",
                "blocks": blocks,
                "total": num(total, 2),
                "delta": ("+" if movement is not None and movement > 0 else "") + num(movement, 2)
                if movement is not None
                else "",
                "state": state,
                "status": t(f"quality.visual.state.{state}", lang),
                "units": n,
                "complete": complete,
                "partial": partial,
                "carried": carried,
                "issues": issues,
                "explain": explanation,
                "weakest": min(
                    (b for b in blocks if b["value"] is not None),
                    key=lambda b: b["value"],
                    default=None,
                ),
                "x": country.values.get("lko"),
                "y": country.values.get("rs_adj"),
                "audit_tone": tone(country.values.get("audit_adj")) if audit else "missing",
            }
        )
    focus = next((c for c in countries if c["code"] == selected), None)
    focus = focus or next(iter(countries), None)
    coords = [float(c[k]) for c in countries for k in ("x", "y") if c[k] is not None]
    low = 0 if full_scale or not coords else max(0, min(4, floor(min(coords))))
    span = 5 - low
    for c in countries:
        c["selected"] = c is focus
        # Обе оси имеют один явно подписанный диапазон. Точки не сдвигаются ради подписей.
        c["plottable"] = c["x"] is not None and c["y"] is not None
        c["cx"] = 70 + (float(c["x"] or 0) - low) / span * 620
        c["cy"] = 350 - (float(c["y"] or 0) - low) / span * 300
    last_y = 40.0
    plotted = sorted((c for c in countries if c["plottable"]), key=lambda c: c["cy"])
    spacing = min(22, 280 / max(1, len(plotted)))
    for c in plotted:
        last_y = max(last_y + spacing, min(338, c["cy"] - 12))
        c["label_y"] = min(346, last_y)
        c["label_x"] = c["cx"] - 24 if c["cx"] > 380 else c["cx"] + 24
        c["anchor"] = "end" if c["cx"] > 380 else "start"
    return {
        "countries": countries,
        "focus": focus,
        "low": low,
        "ticks": [low + i * span / 5 for i in range(6)],
        "threshold_x": 70 + (4 - low) / span * 620,
        "threshold_y": 350 - (4 - low) / span * 300,
    }
