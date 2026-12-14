"""Отдельный просмотр холодильников и технической истории пиццерии в её охвате."""

from __future__ import annotations

from typing import Any

from flask import Flask

from src.db.errors import DbError
from src.db.reach import Reach
from src.db.technical import confirm_review as confirm_review
from src.report.technical import history_matrix

from .config import Settings


def unit_context(unit: Any, *, lang: str, reach: Reach, zone: str = "") -> dict[str, Any]:
    """Six accepted visits of a scoped directory unit; never invent a good result."""
    from src.db import queries
    from src.domain.models import localized

    visits = queries.list_inspections(reach=reach, unit=unit.name, limit=6)
    loaded = [queries.get_inspection(visit.id, reach=reach) for visit in reversed(visits)]
    details = [detail for detail in loaded if detail is not None]
    if details:
        checklist = details[-1].inspection.checklist_code
        details = [detail for detail in details if detail.inspection.checklist_code == checklist]
    matrix = history_matrix(
        [
            {
                "inspection_id": detail.inspection.id,
                "date": detail.inspection.inspection_date,
                "snapshot": detail.inspection.technical_snapshot,
            }
            for detail in details
        ],
        lang=lang,
        zone_order=list(details[-1].by_zone) if details else [],
    )
    from src.db.previews import technical_previews

    for column_index, detail in enumerate(details):
        if not any(
            check.get("photos")
            for check in (detail.inspection.technical_snapshot or {}).get("checks", [])
        ):
            continue
        photos = technical_previews(detail.inspection.id, reach=reach)
        for row in matrix["rows"]:
            shots = photos.get(f"{row['id']}:{row['zone']}")
            row["cells"][column_index]["photo_ids"] = shots.shown if shots else ()
    names = {
        code: localized(raw, "name", lang) or code
        for detail in details
        for code, raw in detail.by_zone.items()
        if isinstance(raw, dict)
    }
    for group in matrix["groups"]:
        group["name"] = names.get(group["zone"], group["zone"])
    cooling = [
        {
            "finding": finding,
            "inspection_id": detail.inspection.id,
            "date": detail.inspection.inspection_date,
            "zone_name": names.get(finding.zone, finding.zone),
        }
        for detail in reversed(details)
        for finding in detail.findings
        if finding.code == "INF10" and (not zone or finding.zone == zone)
    ]
    return {"matrix": matrix, "cooling": cooling, "zone": zone}


def install(app: Flask, conf: Settings) -> None:
    from flask import abort, render_template, request

    from src.db import directory

    from . import auth, ui_lang

    @app.get("/inspections/technical")
    def technical_screen() -> str | tuple[str, int]:
        lang = ui_lang.request_lang(conf.ui_lang)
        reach = auth.current_reach()
        try:
            units = directory.list_units(reach=reach)
            unit_id = request.args.get("unit", "")
            selected = next((unit for unit in units if unit.id == unit_id), None)
            if unit_id and selected is None:
                abort(404)
            context = (
                unit_context(selected, lang=lang, reach=reach, zone=request.args.get("zone", ""))
                if selected
                else None
            )
        except DbError:
            return render_template(
                "technical.html", units=(), selected=None, technical=None, failed=True
            ), 503
        return render_template(
            "technical.html", units=units, selected=selected, technical=context, failed=False
        )
