"""Проверка месячного наблюдения агрегатора до записи в базу."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation


@dataclass(frozen=True)
class Observation:
    unit: str
    country: str
    aggregator: str
    month: date
    score: Decimal | None
    scale: int
    observed_on: date
    revision: int


def observation(form: dict[str, str], today: date) -> Observation:
    """Пустая оценка снимает ручное значение; исходные наблюдения сохраняются в истории."""
    try:
        unit = form.get("unit", "").lower()
        country = form.get("country", "").upper()
        aggregator = form.get("aggregator", "")
        month = date.fromisoformat(form.get("month", ""))
        observed = date.fromisoformat(form.get("observed_on", ""))
        scale = int(form.get("scale", ""))
        revision = int(form.get("revision", ""))
        raw = form.get("score", "").strip().replace(",", ".")
        score = Decimal(raw) if raw else None
        valid_score = score is None or (score.is_finite() and 0 <= score <= scale)
        if (
            not re.fullmatch(r"[0-9a-f]{32}", unit)
            or not re.fullmatch(r"[A-Z]{2}", country)
            or not re.fullmatch(r"[a-z][a-z0-9_]{1,63}", aggregator)
            or month.day != 1
            or month > today
            or observed.replace(day=1) != month
            or observed > today
            or scale not in (5, 10, 100)
            or revision < 0
            or not valid_score
        ):
            raise ValueError("invalid")
    except (ValueError, InvalidOperation) as exc:
        raise ValueError("invalid") from exc
    return Observation(unit, country, aggregator, month, score, scale, observed, revision)
