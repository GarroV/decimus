"""Free-text visit notes: validation and optimistic revision, without scoring."""

from __future__ import annotations

import copy
import hashlib
from typing import Any

MAX_LENGTH = 1000


class NoteRefused(ValueError):
    """A stable refusal key, translated by the calling surface."""


def clean_text(value: str) -> str:
    text = value.strip()
    if not text:
        raise NoteRefused("empty")
    if len(text) > MAX_LENGTH:
        raise NoteRefused("long")
    return text


def revision(value: str | None) -> str:
    return hashlib.sha256((value or "").encode("utf-8")).hexdigest()


def revise_run(
    raw: dict[str, Any],
    text: str,
    *,
    run_id: str,
    number: int | None = None,
    expected: str | None = None,
) -> dict[str, Any]:
    """A visit note has no physical zone or deduction; preserve every other field."""
    from .models import ADVICE_LEVEL, NOTE_CODE, SOURCE_COMMENT

    words = clean_text(text)
    if raw.get("domain", {}).get("run_id") != run_id or raw.get("domain", {}).get("finished_at"):
        raise NoteRefused("conflict")
    result = copy.deepcopy(raw)
    findings = result.setdefault("findings", [])
    if number is not None:
        note = next((f for f in findings if f.get("n") == number), None)
        if note is None or note.get("qid") != NOTE_CODE or note.get("level") != ADVICE_LEVEL:
            raise NoteRefused("missing")
        if expected != revision(note.get("evidence")):
            raise NoteRefused("conflict")
        note["evidence"] = words
    else:
        if len(findings) >= 500:
            raise NoteRefused("limit")
        number = max(int(raw.get("seq", 0)), max((int(f["n"]) for f in findings), default=0)) + 1
        result["seq"] = number
        findings.append(
            {
                "n": number,
                "qid": NOTE_CODE,
                "level": ADVICE_LEVEL,
                "zone": "",
                "evidence": words,
                "photos": [],
                "comment": "",
                "repeat": False,
            }
        )
        result.setdefault("domain", {}).setdefault("sources", {})[str(number)] = SOURCE_COMMENT
    return result
