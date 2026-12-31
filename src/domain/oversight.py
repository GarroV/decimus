"""Pure oversight contracts. Suggestions never mutate official observations or scores."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal

Coverage = Literal["no_support", "partial", "pending", "checked", "unavailable"]


class Refused(Exception):
    def __init__(self, code: str, status: int = 409):
        self.code, self.status = code, status
        super().__init__(code)


@dataclass(frozen=True)
class Actor:
    tenant: str
    subject: str
    reviewer: bool = False
    admin: bool = False


@dataclass(frozen=True)
class Source:
    tenant: str
    run_id: str
    record_id: str
    revision: str
    checklist_version: str
    identity: str

    def key(self) -> str:
        import json

        return json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))


@dataclass(frozen=True)
class Snapshot:
    source: Source
    text: str
    catalogue: frozenset[str]
    finalized: bool = False
    supported: bool = True
    catalogue_context: str = ""
    language: str = "en"


@dataclass(frozen=True)
class FindingEffect:
    source: Source
    code: str
    wording: str
    actor: Actor
    operation_id: str


@dataclass(frozen=True)
class DictionaryEffect:
    tenant: str
    candidate: str
    code: str
    base_version: str
    actor: Actor
    operation_id: str
    language: str = "en"


def require_actor(actor: Actor, tenant: str, *, admin: bool = False) -> None:
    if (
        not actor.subject
        or actor.tenant != tenant
        or not (actor.admin if admin else actor.reviewer)
    ):
        raise Refused("forbidden", 403)


def current(expected: Source, snapshot: Snapshot) -> None:
    if expected != snapshot.source:
        raise Refused("stale_source")


def parse_output(raw: Any, snapshot: Snapshot) -> dict[str, Any]:
    if not isinstance(raw, dict) or set(raw) != {"coverage", "suggestions"}:
        raise Refused("malformed_output", 422)
    if raw["coverage"] not in ("partial", "checked"):
        raise Refused("malformed_output", 422)
    suggestions = raw["suggestions"]
    if not isinstance(suggestions, list) or len(suggestions) > 12:
        raise Refused("malformed_output", 422)
    result = []
    for entry in suggestions:
        if not isinstance(entry, dict) or set(entry) != {"code", "wording"}:
            raise Refused("malformed_output", 422)
        code, wording = entry["code"], entry["wording"]
        if (
            not isinstance(code, str)
            or code not in snapshot.catalogue
            or not isinstance(wording, str)
            or not 1 <= len(wording.strip()) <= 2000
        ):
            raise Refused("malformed_output", 422)
        result.append({"code": code, "wording": wording.strip(), "status": "pending", "cas": 0})
    return {"coverage": raw["coverage"], "suggestions": result, "error": None}


def decision(
    entry: dict[str, Any],
    *,
    accept: bool,
    cas: int,
    actor: Actor,
    source: Source,
    operation_id: str,
    finalized: bool,
) -> tuple[dict[str, Any], FindingEffect | None]:
    require_actor(actor, source.tenant)
    if entry["cas"] != cas or entry["status"] != "pending":
        raise Refused("decision_conflict")
    if finalized and accept:
        raise Refused("report_finalized")
    updated = {
        **entry,
        "cas": cas + 1,
        "status": "accepted_pending" if accept else "rejected",
        "reviewer": actor.subject,
        "operation_id": operation_id,
    }
    effect = (
        FindingEffect(source, entry["code"], entry["wording"], actor, operation_id)
        if accept
        else None
    )
    return updated, effect
