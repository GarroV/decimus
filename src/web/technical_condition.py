"""Отдельный просмотр холодильников и технической истории пиццерии в её охвате."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from flask import Flask

from src.db.errors import DbError
from src.db.reach import Reach
from src.db.technical import confirm_review as confirm_review
from src.report.technical import history_matrix

from .config import Settings


def unit_context(
    unit: Any,
    *,
    lang: str,
    reach: Reach,
    zone: str = "",
    may_edit: Callable[[Any], bool] | None = None,
) -> dict[str, Any]:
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
    from src.db import technical_photos as photo_store
    from src.db.previews import technical_previews
    from src.domain.technical_photos import editable, recorded_at

    for column_index, detail in enumerate(details):
        points = (detail.inspection.technical_snapshot or {}).get("checks", [])
        photos = (
            technical_previews(detail.inspection.id, reach=reach)
            if any(check.get("photos") for check in points)
            else {}
        )
        versions = (
            photo_store.latest(detail.inspection.id, reach=reach)
            if any(recorded_at(point) for point in points)
            else {}
        )
        for row in matrix["rows"]:
            key = f"{row['id']}:{row['zone']}"
            shots = photos.get(key)
            current = versions.get(key)
            cell = row["cells"][column_index]
            cell["photos_view"] = (
                current["photos"]
                if current
                else [{"id": ident, "source": "original"} for ident in shots.shown]
                if shots
                else []
            )
            point: dict[str, Any] = next(
                (p for p in points if p["id"] == row["id"] and p["zone"] == row["zone"]), {}
            )
            cell["photo_recorded"] = recorded_at(point) is not None
            cell["photo_editable"] = bool(
                may_edit and may_edit(detail) and editable(point, now=datetime.now(UTC))
            )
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


def install(app: Flask, conf: Settings, *, may_edit: Callable[[Any], bool] | None = None) -> None:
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
                unit_context(
                    selected,
                    lang=lang,
                    reach=reach,
                    zone=request.args.get("zone", ""),
                    may_edit=may_edit,
                )
                if selected
                else None
            )
        except DbError:
            return render_template(
                "technical.html", units=(), selected=None, technical=None, failed=True
            ), 503
        from .technical_photos import photo_url

        return render_template(
            "technical.html",
            units=units,
            selected=selected,
            technical=context,
            failed=False,
            photo_url=photo_url,
        )
