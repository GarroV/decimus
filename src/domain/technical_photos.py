"""Photo correction window, independent of upload and persistence adapters."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

EDIT_WINDOW = timedelta(hours=72)


def recorded_at(point: dict[str, Any]) -> datetime | None:
    """Use the original timestamp; malformed or naive legacy values cannot grant time."""
    value = point.get("recorded_at") or point.get("confirmed_at")
    if not isinstance(value, str):
        return None
    try:
        result = datetime.fromisoformat(value)
    except ValueError:
        return None
    return result.astimezone(UTC) if result.tzinfo is not None else None


def editable(point: dict[str, Any], *, now: datetime) -> bool:
    initial = recorded_at(point)
    return bool(
        initial is not None
        and point.get("status") in {"ok", "issue", "recorded"}
        and initial <= now < initial + EDIT_WINDOW
    )
