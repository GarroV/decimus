"""Run-bound voice originals and typed recovery; no transcription or inferred findings."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from src.domain import get_state as read_state
from src.domain.engine import chat_dir
from src.domain.state import _write_atomic, settings_for, state_lock


def _path(chat_id: int, run: str) -> Path:
    identity = hashlib.sha256(run.encode()).hexdigest()[:24]
    return chat_dir(chat_id, settings_for(chat_id)) / f"voice-input-{identity}.json"


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text()) if path.exists() else {"items": {}}


def receive(
    chat_id: int,
    message_id: int,
    file_id: str,
    *,
    photos: tuple[str, ...] = (),
    purpose: str = "finding",
) -> str:
    inspection = read_state(chat_id)
    if inspection is None:
        return ""
    run = inspection.run_id
    path = _path(chat_id, run)
    with state_lock(path):
        data = _read(path)
        old = data["items"].get(file_id, {})
        data["run_id"] = run
        data["items"][file_id] = {
            **old,
            "message_id": old.get("message_id", message_id),
            "photos": list(photos) or old.get("photos", []),
            "purpose": purpose,
            "state": "received",
        }
        _write_atomic(path, data)
    return run


def mark(chat_id: int, run: str, file_id: str, state: str, *, text: str | None = None) -> None:
    current = read_state(chat_id)
    if not run or current is None or current.run_id != run:
        return
    path = _path(chat_id, run)
    with state_lock(path):
        data = _read(path)
        if file_id in data["items"]:
            data["items"][file_id]["state"] = state
            if text is not None:
                data["items"][file_id]["human_text"] = text
            _write_atomic(path, data)


def pending(chat_id: int, reply_to: int | None = None) -> tuple[str, str, tuple[str, ...]] | None:
    """Only known unclaimed originals, same run, and an explicit reply when one is present."""
    from . import sidecar

    current = read_state(chat_id)
    if current is None:
        return None
    data = _read(_path(chat_id, current.run_id))
    used = {photo for finding in current.findings for photo in finding.photos}
    frames = sidecar.read(chat_id).frames
    for file_id, item in data["items"].items():
        photos = tuple(item["photos"])
        if item["state"] != "awaiting_text" or item["purpose"] != "finding" or not photos:
            continue
        if any(photo in used for photo in photos):
            continue
        targets = {f.message_id for f in frames if f.file_id in photos} | {item["message_id"]}
        if reply_to is None or reply_to in targets:
            return current.run_id, file_id, photos
    return None
