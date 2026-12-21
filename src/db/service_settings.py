"""Manual service settings; no backlog processing or notifications on toggle."""

from __future__ import annotations

import os

import psycopg

from src.settings_read import BooleanSetting, SettingsUnavailable

from . import request_memo
from .config import check_environment, load_retraction_settings
from .errors import DbError
from .pool import connection
from .timeouts import timed_connect

_SAVE_SQL = """
insert into service_settings (key, enabled, notifications_after, changed_by)
values (%s, %s, clock_timestamp(), %s)
on conflict (key) do update
set enabled = excluded.enabled,
    notifications_after = case
        when excluded.enabled and not service_settings.enabled
        then clock_timestamp() else service_settings.notifications_after end,
    changed_by = excluded.changed_by, changed_at = clock_timestamp()
"""


def read_boolean(key: str) -> BooleanSetting | None:
    """Web read adapter: reuse the page connection and preserve the one-second query limit."""
    return request_memo.memoized(("service.boolean", key), lambda: _read_boolean(key))


def _read_boolean(key: str) -> BooleanSetting | None:
    if not os.environ.get("DATABASE_URL", "").strip():
        return None
    try:
        with connection(check_environment().dsn, timeout=3) as conn:
            conn.execute("set local statement_timeout='1000ms'")
            row = conn.execute(
                "select enabled, notifications_after, changed_by, changed_at "
                "from service_settings where key=%s",
                (key,),
            ).fetchone()
    except (psycopg.Error, DbError, ValueError) as exc:
        raise SettingsUnavailable(type(exc).__name__) from exc
    if row is None:
        return None
    if type(row[0]) is not bool:
        raise SettingsUnavailable("InvalidBoolean")
    return BooleanSetting(row[0], row[1], str(row[2]), row[3])


def _save(key: str, enabled: bool, actor: str) -> None:
    if type(enabled) is not bool or not actor.strip():
        raise ValueError("A boolean choice and actor are required")
    try:
        with timed_connect(load_retraction_settings().dsn, connect_timeout=3) as conn:
            conn.execute("set local statement_timeout = '3000ms'")
            conn.execute(_SAVE_SQL, (key, enabled, actor.strip()))
    except psycopg.Error as exc:
        raise DbError(f"Service setting not saved ({type(exc).__name__})") from exc


def set_home_attention_units(enabled: bool, *, actor: str) -> None:
    """Show or hide the pizzeria rows of the home «Needs attention» card (D728)."""
    _save("home_attention_units", enabled, actor)


def set_action_plans(enabled: bool, *, actor: str) -> None:
    """Persist the explicit choice, even when it equals the env fallback.

    The activation watermark hides old unread notifications on first enable
    and every OFF→ON transition. Repeated ON saves do not hide new events.
    """
    _save("action_plans_enabled", enabled, actor)


def set_technical_completion(enabled: bool, *, actor: str) -> None:
    """Apply the important-check completion gate to current and future inspections."""
    _save("technical_completion_required", enabled, actor)
