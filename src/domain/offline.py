"""Run-bound prepared clients and durable completion manifests over the shared engine state."""

from __future__ import annotations

import re
from typing import Any

from .config import Settings
from .engine import DOMAIN_KEY, state_file
from .errors import DomainError, ValidationError
from .revision import revision
from .state import _inspection, _read_raw, _write_atomic, settings_for, state_lock
from .timing import utc_now

KEY = "offline_clients"
_ID = re.compile(r"^[A-Za-z0-9_-]{1,100}$")


class OfflineConflict(ValidationError):
    """A client or completion manifest belongs to a different revision or rules version."""


class OfflinePending(DomainError):
    """A prepared client has not acknowledged all of its local materials."""


def _id(value: Any) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValidationError("Invalid offline client identity")
    return value


def clients(chat_id: int, settings: Settings | None = None) -> list[dict[str, Any]]:
    env = settings or settings_for(chat_id)
    path = state_file(chat_id, env)
    if not path.exists():
        return []
    raw = _read_raw(path)
    inspection = _inspection(chat_id, raw, path)
    block = raw.get(DOMAIN_KEY, {})
    if not isinstance(block, dict):
        raise OfflinePending("Prepared client state is unreadable")
    values = block.get(KEY, {})
    if not isinstance(values, dict):
        raise OfflinePending("Prepared client state is unreadable")
    if any(not isinstance(value, dict) or not value.get("run_id") for value in values.values()):
        raise OfflinePending("Prepared client state is unreadable")
    return [
        dict(value, client_id=key)
        for key, value in values.items()
        if isinstance(value, dict) and value.get("run_id") == inspection.run_id
    ]


def assert_reconciled(chat_id: int, settings: Settings | None = None) -> None:
    """Every finalizer, including legacy/bot, must observe the same prepared-client gate."""
    if any(
        client.get("status") not in {"closed", "abandoned"} for client in clients(chat_id, settings)
    ):
        raise OfflinePending("Prepared clients still have unacknowledged local work")


def apply(chat_id: int, body: dict[str, Any]) -> None:
    """Register, explicitly reopen, acknowledge or abandon one authenticated run's client."""
    from .handover import while_open

    client_id = _id(body.get("client_id"))
    env = settings_for(chat_id)
    path = state_file(chat_id, env)
    with while_open(chat_id), state_lock(path):
        raw = _read_raw(path)
        inspection = _inspection(chat_id, raw, path)
        if (
            body.get("run_id") != inspection.run_id
            or body.get("checklist_version") != inspection.checklist_version
        ):
            raise OfflineConflict("Prepared run or pinned methodology changed")
        block = dict(raw.get(DOMAIN_KEY) or {})
        leases = dict(block.get(KEY) or {})
        prior = leases.get(client_id)
        if prior and prior.get("run_id") != inspection.run_id:
            raise OfflineConflict("Client belongs to another run")
        op = body.get("op")
        if op == "offline_prepare":
            if prior and body.get("reopen") is not True:
                return
            if prior and (body.get("confirmed") is not True or prior.get("status") == "open"):
                raise OfflineConflict("An explicit closed-client reopen is required")
            lease = {
                "run_id": inspection.run_id,
                "checklist_version": inspection.checklist_version,
                "status": "open",
                "cycle": (prior.get("cycle", 0) if prior else 0) + 1,
                "prepared_at": utc_now().isoformat(),
                "history": prior.get("history", []) if prior else [],
            }
        elif op == "offline_abandon":
            if (
                not prior
                or body.get("confirmed") is not True
                or body.get("reason") != "lost_device"
            ):
                raise ValidationError("Abandonment requires an explicit lost-device confirmation")
            lease = {**prior, "status": "abandoned", "abandoned_at": utc_now().isoformat()}
        elif op == "offline_complete":
            if not prior or body.get("cycle") != prior.get("cycle"):
                raise OfflineConflict("Prepared client cycle changed")
            completion_id = _id(body.get("completion_id"))
            if prior.get("completion_id") == completion_id:
                if prior.get("manifest") != body.get("manifest"):
                    raise OfflineConflict("Completion ID reused for different materials")
                return
            manifest = body.get("manifest")
            if prior.get("status") != "open" or not isinstance(manifest, dict):
                raise OfflineConflict("Client is not open for completion")
            if manifest.get("revision") != revision(inspection):
                raise OfflineConflict("Inspection changed before completion review")
            ids = manifest.get("request_ids")
            decisions = manifest.get("keep_server", [])
            if (
                not isinstance(ids, list)
                or len(ids) > 500
                or not all(isinstance(item, str) for item in ids)
                or len(ids) != len(set(ids))
                or not isinstance(decisions, list)
                or len(decisions) > 500
            ):
                raise ValidationError("Invalid completion manifest")
            receipts = block.get("finding_requests") or {}
            edit_receipts = {event.get("request_id") for event in inspection.finding_history}
            if any(item not in receipts and item not in edit_receipts for item in ids):
                raise OfflinePending("A finding has not been acknowledged")
            for decision in decisions:
                if not isinstance(decision, dict):
                    raise ValidationError("Invalid conflict decision")
                number = decision.get("n")
                if not isinstance(number, int) or isinstance(number, bool):
                    raise ValidationError("Invalid kept finding number")
                finding = inspection.finding(number)
                from .revisions import finding_revision

                if finding is None or finding_revision(finding) != decision.get("revision"):
                    raise OfflineConflict("Kept server finding changed after review")
            from .technical import assert_complete

            assert_complete(chat_id)
            lease = {
                **prior,
                "status": "closed",
                "completion_id": completion_id,
                "manifest": manifest,
                "acknowledged_at": utc_now().isoformat(),
                "history": [
                    *prior.get("history", []),
                    {
                        "completion_id": completion_id,
                        "manifest": manifest,
                        "at": utc_now().isoformat(),
                    },
                ],
            }
        else:
            raise ValidationError("Unknown offline client operation")
        leases[client_id] = lease
        block[KEY] = leases
        raw[DOMAIN_KEY] = block
        _write_atomic(path, raw)
