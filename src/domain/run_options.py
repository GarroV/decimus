"""Explicit completion choices belong to one inspection and its durable snapshot."""

from __future__ import annotations

from .config import Settings, check_environment
from .engine import DOMAIN_KEY, state_file
from .handover import guard_writable
from .state import _read_raw, _write_atomic, state_lock


def set_auto_accept(chat_id: int, enabled: bool) -> None:
    """Record the auditor's opt-in without changing profile or previous inspections."""
    guard_writable(chat_id)
    path = state_file(chat_id, check_environment())
    with state_lock(path):
        raw = _read_raw(path)
        raw[DOMAIN_KEY]["auto_accept"] = enabled
        _write_atomic(path, raw)


def auto_accept_requested(chat_id: int, settings: Settings) -> bool:
    path = state_file(chat_id, settings)
    return path.is_file() and _read_raw(path).get(DOMAIN_KEY, {}).get("auto_accept") is True
