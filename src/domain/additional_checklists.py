"""Unscored, explicit questionnaires. Published content is snapshotted per run."""

from __future__ import annotations

import copy
import math
import re
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

STATUSES = ("ok", "issue", "not_checked", "na")
KINDS = ("status", "text", "number")
MAX_ITEMS = 200
MAX_IMAGES = 16
_CODE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


class Refused(ValueError):
    """Public error code; never includes submitted content."""


def text(value: Any, limit: int, *, required: bool = False) -> str:
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise Refused("invalid")
    return value.strip()


def asset_ids(value: Any) -> list[str]:
    import uuid

    if not isinstance(value, list) or len(value) > MAX_IMAGES:
        raise Refused("invalid")
    try:
        result = [str(uuid.UUID(x)) for x in value]
    except (ValueError, TypeError, AttributeError) as exc:
        raise Refused("invalid") from exc
    if len(set(result)) != len(result):
        raise Refused("invalid")
    return result


def definition(value: Any, *, publish: bool = False) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise Refused("invalid")
    groups = value.get("groups", [])
    if not isinstance(groups, list) or len(groups) > 40:
        raise Refused("invalid")
    result: dict[str, Any] = {
        "title": text(value.get("title", ""), 200, required=True),
        "description": text(value.get("description", ""), 4000),
        "context_label": text(value.get("context_label", ""), 100),
        "groups": [],
    }
    seen: set[str] = set()
    count = 0
    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get("items"), list):
            raise Refused("invalid")
        entry: dict[str, Any] = {
            "title": text(group.get("title", ""), 200, required=True),
            "items": [],
        }
        for item in group["items"]:
            if not isinstance(item, dict):
                raise Refused("invalid")
            code = text(item.get("id", ""), 64, required=True)
            if not _CODE.fullmatch(code) or code in seen or item.get("kind") not in KINDS:
                raise Refused("invalid")
            if not isinstance(item.get("required", True), bool):
                raise Refused("invalid")
            seen.add(code)
            count += 1
            entry["items"].append(
                {
                    "id": code,
                    "title": text(item.get("title", ""), 1000, required=True),
                    "hint": text(item.get("hint", ""), 6000),
                    "example": text(item.get("example", ""), 6000),
                    "kind": item["kind"],
                    "required": item.get("required", True),
                    "references": asset_ids(item.get("references", [])),
                }
            )
        if publish and not entry["items"]:
            raise Refused("empty")
        result["groups"].append(entry)
    if count > MAX_ITEMS:
        raise Refused("invalid")
    if publish and not count:
        raise Refused("empty")
    return result


def items(spec: dict[str, Any]) -> list[dict[str, Any]]:
    return [item for group in spec["groups"] for item in group["items"]]


def answer(item: dict[str, Any], value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise Refused("invalid")
    result: dict[str, Any] = {
        "status": text(value.get("status", ""), 20),
        "value": text(value.get("value", ""), 4000),
        "comment": text(value.get("comment", ""), 4000),
        "photos": asset_ids(value.get("photos", [])),
    }
    if result["status"] and result["status"] not in STATUSES:
        raise Refused("invalid")
    if item["kind"] == "number" and result["value"]:
        try:
            number = float(result["value"].replace(",", "."))
            if not math.isfinite(number):
                raise ValueError
        except ValueError as exc:
            raise Refused("number") from exc
    return result


def missing(spec: dict[str, Any], answers: dict[str, Any]) -> list[str]:
    result = []
    for item in items(spec):
        row = answers.get(item["id"], {})
        status = row.get("status")
        required_value = item["required"] and not (
            status in {"na", "not_checked"}
            or (status if item["kind"] == "status" else row.get("value"))
        )
        needs_reason = status in {"issue", "not_checked", "na"} and not row.get("comment")
        if required_value or needs_reason:
            result.append(item["id"])
    return result


def snapshot(spec: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(definition(spec, publish=True))


def period_bounds(
    date_from: Any = "", date_to: Any = "", *, zone: str = "UTC"
) -> tuple[datetime | None, datetime | None]:
    """Inclusive calendar dates in the stand's zone; end is the next midnight."""

    def parse(value: Any) -> date | None:
        if value == "":
            return None
        if not isinstance(value, str):
            raise Refused("period")
        try:
            day = date.fromisoformat(value)
        except ValueError as exc:
            raise Refused("period") from exc
        if day.isoformat() != value:
            raise Refused("period")
        return day

    first, last = parse(date_from), parse(date_to)
    if first and last and first > last:
        raise Refused("period")
    tz = ZoneInfo(zone)
    try:
        return (
            datetime.combine(first, time.min, tzinfo=tz) if first else None,
            datetime.combine(last + timedelta(days=1), time.min, tzinfo=tz) if last else None,
        )
    except OverflowError as exc:
        raise Refused("period") from exc
