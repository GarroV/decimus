"""Ручные месячные оценки на странице «Качество», с правом управления рейтингами."""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from flask import Flask, abort, redirect, request, url_for
from werkzeug.wrappers import Response

from src.db import quality_manual
from src.db.errors import DbError
from src.domain.quality_manual import observation
from src.ratings.quality_data import CountryHealth, aggregator_id

from . import auth, guard
from .origin import refuse_foreign_origin

log = logging.getLogger(__name__)


def rows(country: CountryHealth, month: date) -> list[dict[str, Any]]:
    """Строка на пару пиццерия/площадка; ручной ввод не зависит от наличия сборщика."""
    saved = {(x.unit, x.aggregator): x for x in quality_manual.monthly((country.code,), month)}
    result = []
    for unit in country.units:
        lines = {aggregator_id(a.name): a for a in unit.aggs}
        keys = set(lines) | {key for uid, key in saved if uid == unit.dodo_id}
        for key in sorted(keys):
            line, manual = lines.get(key), saved.get((unit.dodo_id, key))
            day = manual.observed_on if manual else min(date.today(), month.replace(day=28))
            result.append(
                {
                    "unit": unit.dodo_id,
                    "unit_name": unit.name,
                    "aggregator": key,
                    "name": line.name if line else key,
                    "score": str(manual.score) if manual and manual.score is not None else "",
                    "scale": manual.scale if manual else (line.scale if line and line.scale else 5),
                    "observed_on": day.isoformat(),
                    "revision": manual.revision if manual else 0,
                    "current": str(line.score) if line and line.score is not None else "—",
                    "current_on": line.observed_on.isoformat() if line and line.observed_on else "",
                }
            )
    return result


def install(app: Flask) -> None:
    @app.post("/quality/aggregator", endpoint="quality_manual_save")
    @guard.action("ratings.manage")
    def save() -> Response:
        refuse_foreign_origin()
        try:
            value = observation(request.form.to_dict(), date.today())
        except ValueError:
            abort(422)
        account = auth.current_account()
        if account is None:
            abort(403)
        try:
            quality_manual.save(value, reach=auth.current_reach(), actor=account.login)
            result = "saved"
        except ValueError as exc:
            if str(exc) == "forbidden":
                abort(404)
            result = "conflict"
        except DbError:
            log.warning("Ручная оценка агрегатора не сохранена", exc_info=True)
            result = "failed"
        return redirect(
            url_for(
                "quality",
                country=value.country,
                month=value.month.strftime("%Y-%m"),
                manual_result=result,
                variant=request.args.get("variant", "overview"),
                lang=request.args.get("lang", ""),
            ),
            code=303,
        )
