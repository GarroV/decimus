"""Reviewed completion policies shared by live and stored technical snapshots."""

from __future__ import annotations

import os


def policy_allowed(policy: object) -> bool:
    """An empty restriction keeps legacy behaviour; explicit names form an allowlist."""
    configured = os.environ.get("TECHNICAL_COMPLETION_POLICY", "").strip()
    if not configured:
        return True
    policies = {value.strip() for value in configured.split(",") if value.strip()}
    return isinstance(policy, str) and policy in policies
