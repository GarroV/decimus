"""Pinned assessment presentation mode; scoring remains exclusively in the engine."""

from __future__ import annotations

import json

from .checklist import _settings

PROCESS_MODEL = "process_proposal_20261201"


def scoring_model(chat_id: int) -> str:
    """Read the inspection's edition, never the current checklist's configuration."""
    path = _settings(chat_id).data_dir / "scoring.json"
    return str(json.loads(path.read_text(encoding="utf-8")).get("scoring_model") or "")


def uses_processes(model: str) -> bool:
    """Only the explicit model opts into process presentation."""
    return model == PROCESS_MODEL
