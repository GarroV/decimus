"""Доступность ИИ для интерфейса: только метаданные, без чтения значения ключа."""

from __future__ import annotations

import os
from dataclasses import dataclass

from src.db import model_key, service_keys
from src.db.errors import DbError
from src.domain.tenants import HQ_TENANT, canonical_tenant

from .providers import PROVIDERS


@dataclass(frozen=True)
class Availability:
    available: bool
    reason: str = "required"
    owner: str | None = None
    voice: bool = True
    photo: bool = True


def for_space(tenant: str) -> Availability:
    tenant = canonical_tenant(tenant)
    try:
        own = service_keys.status(model_key.secret_name(tenant))
        if own is not None:
            policy = model_key.access(tenant)
            if policy.checked_key_version == own.set_at and policy.probe_state == "rejected":
                return Availability(False, "rejected", "hq" if tenant == HQ_TENANT else "space")
            provider = PROVIDERS.get(own.provider)
            if provider is None:
                return Availability(False, "unavailable", voice=False, photo=False)
            return Availability(
                True,
                owner="hq" if tenant == HQ_TENANT else "space",
                voice=provider.voice,
                photo=provider.vision,
            )
        if tenant != HQ_TENANT:
            policy = model_key.access(tenant)
            if not policy.active_hq:
                return Availability(False, "expired" if policy.expired else "required")
        hq = service_keys.status(model_key.NAME)
        return Availability(bool(hq or os.environ.get("OPENAI_API_KEY")), owner="hq")
    except DbError:
        return Availability(False, "unavailable")
