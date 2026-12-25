"""Operational completion gate; pinned checklist content and saved answers stay intact."""

from __future__ import annotations

import logging
import os
from contextvars import ContextVar, Token
from dataclasses import dataclass

from src.settings_read import BooleanSetting, SettingsUnavailable, read_boolean

KEY = "technical_completion_required"
log = logging.getLogger(__name__)


@dataclass(frozen=True)
class RequirementState:
    enabled: bool
    known: bool = True
    saved: BooleanSetting | None = None


_SCOPE: ContextVar[list[RequirementState] | None] = ContextVar(
    "technical_requirement", default=None
)


def begin() -> Token[list[RequirementState] | None]:
    return _SCOPE.set([])


def end(token: Token[list[RequirementState] | None]) -> None:
    _SCOPE.reset(token)


def state() -> RequirementState:
    scope = _SCOPE.get()
    if scope:
        return scope[0]
    try:
        saved = read_boolean(KEY)
        result = RequirementState(
            saved.enabled if saved else os.environ.get("TECHNICAL_COMPLETION_REQUIRED", "0") == "1",
            saved=saved,
        )
    except SettingsUnavailable:
        log.warning("Important-check requirement unavailable; retaining the completion gate")
        result = RequirementState(True, known=False)
    if scope is not None:
        scope.append(result)
    return result
