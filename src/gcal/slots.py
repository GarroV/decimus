"""Pure local-calendar scheduling and absolute reminder arithmetic."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo


class SlotError(ValueError):
    """Safe retry/conflict code, never provider contents."""


@dataclass(frozen=True)
class SlotPolicy:
    start_hour: int = 8
    end_hour: int = 17
    preferred_hour: int = 9

    def __post_init__(self) -> None:
        if not 0 <= self.start_hour <= self.preferred_hour < self.end_hour <= 24:
            raise SlotError("calendar_slot_config")


DEFAULT_POLICY = SlotPolicy()


def day_bounds(due: date, zone: ZoneInfo) -> tuple[datetime, datetime]:
    return datetime.combine(due, time(), zone), datetime.combine(
        due + timedelta(days=1), time(), zone
    )


def _instant(raw: dict[str, Any], zone: ZoneInfo) -> datetime:
    if raw.get("dateTime"):
        value = datetime.fromisoformat(raw["dateTime"].replace("Z", "+00:00"))
        if value.tzinfo is None:
            value = value.replace(tzinfo=ZoneInfo(raw.get("timeZone") or zone.key))
        return value.astimezone(UTC)
    return datetime.combine(date.fromisoformat(raw["date"]), time(), zone).astimezone(UTC)


def choose_slot(
    due: date,
    timezone: str,
    events: list[dict[str, Any]],
    *,
    own_id: str | None = None,
    policy: SlotPolicy = DEFAULT_POLICY,
) -> tuple[datetime, datetime]:
    """Prefer 09; otherwise earliest continuous hour, never assume unknown input free."""
    try:
        zone = ZoneInfo(timezone)
        midnight, _ = day_bounds(due, zone)
        start = (midnight + timedelta(hours=policy.start_hour)).astimezone(UTC)
        end = (midnight + timedelta(hours=policy.end_hour)).astimezone(UTC)
        preferred = (midnight + timedelta(hours=policy.preferred_hour)).astimezone(UTC)
        busy = []
        for event in events:
            if not isinstance(event, dict):
                raise ValueError("invalid event")
            if (
                (own_id is not None and event.get("id") == own_id)
                or event.get("status") == "cancelled"
                or event.get("transparency") == "transparent"
                or event.get("freeBusyStatus") == "free"
            ):
                continue
            left, right = _instant(event["start"], zone), _instant(event["end"], zone)
            if right <= left:
                raise ValueError("invalid interval")
            if left < end and right > start:
                busy.append((left, right))
        for candidate in [preferred, *sorted({start, *(b for _, b in busy)})]:
            stop = candidate + timedelta(hours=1)
            if (
                start <= candidate
                and stop <= end
                and all(stop <= a or candidate >= b for a, b in busy)
            ):
                return candidate.astimezone(zone), stop.astimezone(zone)
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        # OverflowError: year-1/9999 instants from the calendar overflow on UTC conversion.
        raise SlotError("calendar_busy_invalid") from exc
    raise SlotError("calendar_slot_conflict")


def timed_body(
    *, title: str, description: str, start: datetime, end: datetime, timezone: str
) -> dict[str, Any]:
    try:
        zone = ZoneInfo(timezone)
        day = start.astimezone(zone).date() - timedelta(days=1)
        reminder = datetime.combine(day, time(9), zone)
        minutes = int((start.astimezone(UTC) - reminder.astimezone(UTC)).total_seconds() // 60)
    except (KeyError, ValueError, OverflowError) as exc:
        raise SlotError("calendar_reminder_invalid") from exc
    if not 0 <= minutes <= 40320:
        raise SlotError("calendar_reminder_invalid")
    return {
        "summary": title,
        "description": description,
        # Clear all-day date fields when PATCHing an existing event.
        "start": {"date": None, "dateTime": start.isoformat(), "timeZone": timezone},
        "end": {"date": None, "dateTime": end.isoformat(), "timeZone": timezone},
        "reminders": {"useDefault": False, "overrides": [{"method": "popup", "minutes": minutes}]},
    }
