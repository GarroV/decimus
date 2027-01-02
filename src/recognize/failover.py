"""Bounded failover for buffered structured inference only; never tools, writes or streams."""

from __future__ import annotations

import logging
import time
from contextvars import ContextVar
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any, Callable

from src.db import model_connections
from src.db.errors import DbError

from .config import RecognizeSettings, model_tenant
from .errors import ModelKeyRejected, ModelLimitReached, ModelUnavailable, SpaceModelUnavailable

CONNECTION: ContextVar[str | None] = ContextVar("model_connection", default=None)
MAX_ATTEMPTS = 6
DEADLINE = 90.0
ATTEMPT_TIMEOUT = 20.0


def failure(error: Exception) -> tuple[str, int]:
    status = getattr(error, "status_code", None)
    code = getattr(error, "code", None)
    if isinstance(error, ModelKeyRejected) or status in {401, 403}:
        return "auth", 86400
    if code == "insufficient_quota" or status == 402:
        return "quota", 3600
    if status == 429:
        return "rate", 60
    return "network", 15


def run(invoke: Callable[..., Any], settings: RecognizeSettings, arguments: dict[str, Any]) -> Any:
    try:
        return _run(invoke, settings, arguments)
    except DbError:
        raise SpaceModelUnavailable("Connection state unavailable") from None


def _run(invoke: Callable[..., Any], settings: RecognizeSettings, arguments: dict[str, Any]) -> Any:
    if not settings.connection_id:
        return invoke(settings=settings, **arguments)
    tenant = model_tenant()
    # HQ funding remains an explicit existing policy. Never cross to another owner.
    owner_tenant = "HQ" if settings.key_owner == "hq" else tenant
    rows = model_connections.rows(owner_tenant) or ()
    now = datetime.now(UTC)
    deadline = time.monotonic() + min(DEADLINE, settings.timeout)
    tried = 0
    used_credentials: set[str] = set()
    for row in rows:
        if not row.enabled or (row.cooldown_until and row.cooldown_until > now):
            continue
        from .providers import PROVIDERS

        provider = PROVIDERS.get(row.provider)
        if not provider or (
            (arguments.get("photo") or arguments.get("photos")) and not provider.vision
        ):
            continue
        remaining = deadline - time.monotonic()
        if tried >= MAX_ATTEMPTS or remaining <= 0:
            break
        try:
            value, current = model_connections.credential(owner_tenant, row.id)
        except DbError:
            raise SpaceModelUnavailable("Connection unreadable") from None
        if value in used_credentials:
            continue
        used_credentials.add(value)
        tried += 1
        chosen = replace(
            settings,
            api_key=value,
            provider=current.provider,
            connection_id=current.id,
            timeout=min(ATTEMPT_TIMEOUT, remaining),
        )
        token = CONNECTION.set(row.id)
        try:
            answer = invoke(settings=chosen, **arguments)
        except ModelLimitReached:
            raise
        except (ModelUnavailable, ModelKeyRejected) as exc:
            # A response received/parsed is not safe to repeat after an unknown effect.
            if not getattr(exc, "retry_connection", False):
                raise
            state, seconds = failure(exc)
            model_connections.note(owner_tenant, current, state, seconds)
        else:
            try:
                model_connections.note(owner_tenant, current, "generation_ok")
            except DbError:
                logging.getLogger(__name__).warning("Connection result state was not saved")
            return answer
        finally:
            CONNECTION.reset(token)
    raise SpaceModelUnavailable("All configured connections unavailable")
