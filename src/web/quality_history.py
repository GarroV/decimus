"""Помесячная динамика метрик качества: отложенное чтение в охвате пользователя."""

from datetime import date
from typing import Any

from flask import Response, jsonify

from src.db import quality_snapshot
from src.db.errors import DbError, RatingsError
from src.db.reach import Reach
from src.ratings import quality_data

from .texts import t

METRICS = {
    "lko": "lko",
    "rs": "rs_adj",
    "rko": "rko_adj",
    "kr": "kr",
    "maps": "maps",
    "aggs": "aggs",
}


def load(reach: Reach, code: str, end: date, audit: bool) -> list[dict[str, Any]]:
    """Six calendar months; missing and carried observations stay distinguishable.

    Same calculations and access as the main screen. No new collector, persisted cache,
    or reinterpretation of an inspection score.
    """
    keys = METRICS | ({"audit": "audit_adj"} if audit else {})
    index = end.year * 12 + end.month - 1
    months = [date((index + i) // 12, (index + i) % 12 + 1, 1) for i in range(-5, 1)]
    series = []
    quality_snapshot.prepare(reach, (code,), months, audit=audit)
    for month in reversed(months):
        country = quality_data.load_period(reach, (code,), (month,), with_audit=audit)[code]
        values = {
            k: float(v) if (v := country.values.get(field)) is not None else None
            for k, field in keys.items()
        }
        series.append(
            {
                "month": month.isoformat(),
                "values": values,
                "units": len(country.units),
                "coverage": {
                    k: sum(u.values.get(field) is not None for u in country.units)
                    for k, field in keys.items()
                },
                "carried": {
                    k: sum(
                        any(
                            source == k or (k in {"rko", "kr", "maps", "aggs"} and source == "lko")
                            for source, _ in u.carried
                        )
                        or (k in {"lko", "maps"} and bool(u.maps_carried))
                        for u in country.units
                    )
                    for k in keys
                },
            }
        )
    return list(reversed(series))


def response(reach: Reach, code: str, end: date, audit: bool, lang: str) -> Response:
    try:
        months = load(reach, code, end, audit)
    except (DbError, RatingsError):
        result = jsonify(error=t("quality.history.failed", lang))
        result.status_code = 503
        return result
    result = jsonify(country=code, months=months)
    result.headers["Cache-Control"] = "private, no-store"
    return result
