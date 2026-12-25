"""One immutable deadline for completed field inspection review and corrections."""

from datetime import UTC, datetime, timedelta
from typing import Any

from .timing import parse_timestamp

WINDOW = timedelta(hours=72)


def deadline(head: Any) -> datetime | None:
    """Persisted deadline wins; old adapters may provide only the completion time."""
    try:
        saved = parse_timestamp(getattr(head, "revision_deadline_at", None))
        if saved is not None:
            return saved
        initial = parse_timestamp(getattr(head, "finished_at", None) or head.pushed_at)
    except (ValueError, TypeError, AttributeError):
        return None
    return saved or (initial + WINDOW if initial else None)


def editable(head: Any, *, now: datetime | None = None) -> bool:
    if head.retracted or head.is_legacy:
        return False
    if head.origin != "field":
        return bool(head.on_review)
    until = deadline(head)
    stamp = now or datetime.now(UTC)
    return until is not None and until - WINDOW <= stamp < until
