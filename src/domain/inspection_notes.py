"""Free-text visit notes: validation and optimistic revision, without scoring."""

from __future__ import annotations

import hashlib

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
