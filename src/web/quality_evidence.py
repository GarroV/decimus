"""Пояснение качества: исходные метрики, охват, история и параметры действующего расчёта.

Только представление готовых CountryHealth. Проверки и рейтинги не пересчитывает.
Визуальные пороги — предложение интерфейса, отдельно от методики исходного аудита.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from src.domain import quality as q
from src.ratings.quality_data import CountryHealth

from .quality_cells import delta, num, pct
from .texts import t

LOW = Decimal(4)
TARGET = Decimal("4.5")
COMPONENTS = (
    ("rko", "rko_adj", "w_rko"),
    ("kr", "kr", "w_kr"),
    ("maps", "maps", "w_maps"),
    ("aggs", "aggs", "w_aggs"),
)


def _history(country: CountryHealth, key: str) -> dict[str, Any]:
    dates = set()
    units = 0
    for unit in country.units:
        found = [
            d
            for k, d in unit.carried
            if k == key or (key in ("rko", "kr", "maps", "aggs") and k == "lko")
        ]
        if key in ("lko", "maps"):
            found.extend(d for _, d in unit.maps_carried)
        if found:
            units += 1
            dates.update(found)
    ordered = sorted(dates)
    span = ""
    if ordered:
        span = ordered[0].strftime("%Y-%m")
        if ordered[-1] != ordered[0]:
            span += " — " + ordered[-1].strftime("%Y-%m")
    return {"history_n": units, "history_span": span}


def build(
    country: CountryHealth, before: CountryHealth | None, lang: str, audit: bool
) -> dict[str, Any]:
    """Пояснения и числители охвата; проценты и оценки уже посчитаны в quality_data."""
    n = len(country.units)
    source = (
        country.rating_source
        if country.rating_source in ("dodois", "sheet", "mixed")
        else "unknown"
    )
    origins = {
        "rko": t(f"quality.explain.source.{source}", lang),
        "kr": t("quality.explain.source.kr", lang),
        "maps": ", ".join(m.provider for m in country.maps)
        or t("quality.explain.source.maps", lang),
        "aggs": t(
            "quality.explain.source.aggs_manual"
            if any(a.manual for a in country.aggs)
            else "quality.explain.source.aggs",
            lang,
        ),
    }
    metrics = []
    for key, normalized, weight in COMPONENTS:
        value = country.values.get(normalized)
        old = before.values.get(normalized) if before else None
        metrics.append(
            {
                "key": key,
                "title": t(f"quality.explain.metric.{key}", lang),
                "score": num(value),
                "raw": num(country.values.get(key), 1) if key == "rko" else "",
                "weight": pct(country.values.get(weight)),
                "coverage": sum(u.values.get(key) is not None for u in country.units),
                "used": sum((u.values.get(weight) or 0) > 0 for u in country.units),
                "origin": origins[key],
                "delta": delta(value, old, 2),
                **_history(country, key),
            }
        )
    visible = ("lko", "rs_adj", "audit_adj") if audit else ("lko", "rs_adj")
    block_info = {
        key: {
            "coverage": sum(u.values.get(key) is not None for u in country.units),
            **_history(country, key),
        }
        for key in (("lko", "rs", "audit") if audit else ("lko", "rs"))
    }
    return {
        "metrics": metrics,
        "block_info": block_info,
        "lko_weight": pct(country.values.get("lko_w_sum")),
        "low_units": sum(
            any((value := u.values.get(k)) is not None and value < TARGET for k in visible)
            for u in country.units
        ),
        "risk_units": sum(
            any((value := u.values.get(k)) is not None and value < LOW for k in visible)
            for u in country.units
        ),
        "audit_below100": sum(
            (value := u.values.get("audit")) is not None and value < 100 for u in country.units
        )
        if audit
        else 0,
        "audit_corrected": sum(u.audit_corrected for u in country.units) if audit else 0,
        "data_note": t("quality.dodois." + country.dodois, lang)
        if country.dodois in ("not_connected", "not_collected")
        else "",
        "formula_weights": [pct(w) for w in q.QUALITY_WEIGHTS],
        "divisor": num(q.RKO_DIVISOR, 0),
        "maps_weight": pct(q.MAPS_WEIGHT),
        "rko_rule": t(
            "quality.explain.rko_rule",
            lang,
            hi=num(q.RKO_TIERS[0][0], 0),
            mid=num(q.RKO_TIERS[1][0], 0),
            wh=pct(q.RKO_TIERS[0][1]),
            wm=pct(q.RKO_TIERS[1][1]),
            wl=pct(q.RKO_TIERS[2][1]),
        ),
        "orders": str(country.orders.total) if country.dodois == "ok" else "—",
        "agg_coverage": pct(country.values.get("agg_coverage")),
        "units": n,
    }
