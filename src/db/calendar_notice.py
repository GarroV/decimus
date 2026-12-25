"""Safe deduplicated calendar-consent stages in the existing action journal."""

from typing import Any

from .web_access import _connected


def record(token: str, stage: str) -> bool:
    with _connected("record calendar notice") as conn:
        row = conn.execute("select calendar_notice_record(%s,%s)", (token, stage)).fetchone()
    return row is not None and bool(row[0])


def statuses(token: str) -> list[dict[str, Any]]:
    with _connected("read calendar notice states") as conn:
        rows = conn.execute("select * from calendar_notice_status(%s)", (token,)).fetchall()
    names = ("person_id", "person", "stage", "stage_at", "grant_state", "grant_at", "grant_reason")
    return [dict(zip(names, row, strict=True)) for row in rows]
