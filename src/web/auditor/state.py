"""UI drafts belong to the actual inspection; confirmed changes use the shared domain."""

from __future__ import annotations

import copy
import hashlib
import json
from typing import Any
from urllib.parse import quote

from src.domain import (
    SOURCE_COMMENT,
    add_finding,
    check_environment,
    drop_finding,
    edit_finding,
    get_state,
)
from src.domain.engine import state_file
from src.domain.inspection_notes import revise_run
from src.domain.inspection_notes import revision as note_revision
from src.domain.state import _read_raw, _write_atomic, patch_domain_block, state_lock
from src.web import walk_write

KEY = "auditor_ui"


class Refused(Exception):
    def __init__(self, key: str = "walk.err.bad_request", status: int = 422):
        self.key, self.status = key, status
        super().__init__(key)


def raw_state(who: int) -> dict[str, Any] | None:
    path = state_file(who, check_environment())
    return _read_raw(path) if path.is_file() else None


def digest(raw: dict[str, Any]) -> str:
    value = copy.deepcopy(raw)
    value.setdefault("domain", {}).pop(KEY, None)
    # Upload ownership changes before a draft is saved; it is not an audit edit.
    value["domain"].pop("technical_uploads", None)
    # Client leases coordinate delivery/finalization, not the inspector's factual edits.
    # Their independent finalization guard remains authoritative under the notes lock.
    value["domain"].pop("offline_clients", None)
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def photo(ref: str) -> dict[str, str]:
    return {
        "id": hashlib.sha256(ref.encode()).hexdigest()[:20],
        "ref": ref,
        "data": "/api/current/photo/" + quote(ref, safe=""),
    }


def payload(who: int, catalogue: dict[str, Any]) -> dict[str, Any]:
    inspection = get_state(who)
    raw = raw_state(who)
    if inspection is None or raw is None:
        return {"state": None, "history": [], "live": True}
    ui = raw.get("domain", {}).get(KEY, {})
    current_digest = digest(raw)
    previous = ui.get("state", {})
    if previous.get("run", {}).get("id") != inspection.run_id:
        previous = {}
    draft = copy.deepcopy(previous)
    before = draft.get("run", {}).get("records", [])
    points = {point["id"]: point for point in catalogue["points"]}
    records = []
    # A canonical finding keeps its identity in both interfaces.
    by_number = {record.get("server_n"): record for record in before if record.get("server_n")}
    for finding in inspection.findings:
        point = points.get(finding.code + "__" + finding.zone)
        if finding.level not in {"D1", "D2", "D3"} or point is None:
            continue
        old = by_number.get(finding.n, {})
        unchanged = ui.get("digest") == current_digest
        if unchanged and old:
            records.append(old)
            continue
        version = int(old.get("revision", 0)) + 1
        records.append(
            {
                "id": old.get("id", f"finding-{finding.n}"),
                "server_n": finding.n,
                "text": finding.text,
                "zone": finding.zone,
                "context": point["id"],
                "revision": version,
                "photos": [photo(ref) for ref in finding.photos],
                "analysis": {
                    "item": point["id"],
                    "zone": finding.zone,
                    "level": finding.level,
                    "repeat": finding.repeat,
                    "revision": version,
                    "confirmed": True,
                    "criteria_hash": point["criteria_hash"],
                },
            }
        )
    live_numbers = {record.get("server_n") for record in records}
    for record in before:
        if record.get("server_n") in live_numbers:
            continue
        if not record.get("server_n") and not (record.get("analysis") or {}).get("confirmed"):
            records.append(record)
    if ui.get("digest") == current_digest and before:
        records = before
    run = draft.get("run") or {}
    run.update(
        id=inspection.run_id,
        mode=run.get("mode", "normal"),
        screen=run.get("screen", "walk"),
        tab=run.get("tab", "walk"),
        zone=run.get("zone"),
        answers=run.get("answers", {}),
        records=records,
        saved=inspection.finished_at is not None,
        meta={"unit": inspection.unit, "date": str(inspection.date), "auditor": inspection.auditor},
        information={code: answer.text for code, answer in inspection.info.items()},
    )
    run["extras"] = [
        {
            "id": f"finding-{f.n}",
            "server_n": f.n,
            "code": f.code,
            "level": f.level,
            "zone": f.zone,
            "text": f.text,
            "note_revision": note_revision(f.text),
            "photos": [photo(ref) for ref in f.photos],
        }
        for f in inspection.findings
        if f.level not in {"D1", "D2", "D3"}
    ]
    draft.update(
        version=1, preferred=run["mode"], run=run, draft=draft.get("draft"), _pending=False
    )
    return {
        "run_id": inspection.run_id,
        "revision": int(ui.get("revision", 0)),
        "actual_digest": current_digest,
        "digest": current_digest,
        "draft": draft,
        "finished": run["saved"],
        "history": [],
        "live": True,
    }


def verify(who: int, body: dict[str, Any], catalogue: dict[str, Any]) -> dict[str, Any]:
    current = payload(who, catalogue)
    if (
        not current.get("run_id")
        or current["run_id"] != body.get("run_id")
        or current["revision"] != body.get("revision")
        or current["actual_digest"] != body.get("digest")
        or current["finished"]
    ):
        raise Refused("walk.err.run_changed", 409)
    return current


def store(who: int, state: dict[str, Any], revision: int) -> dict[str, Any]:
    raw = raw_state(who)
    if raw is None:
        raise Refused("walk.err.run_changed", 409)
    current_digest = digest(raw)
    clean = copy.deepcopy(state)
    clean["_pending"] = False
    patch_domain_block(
        state_file(who, check_environment()),
        {KEY: {"state": clean, "revision": revision, "digest": current_digest}},
    )
    return {"revision": revision, "digest": current_digest}


def save_note(who: int, body: dict[str, Any], cat: dict[str, Any]) -> dict[str, Any]:
    """Called under while_open; the same canonical NOTE/R feeds web and PDF."""
    current = verify(who, body, cat)
    path = state_file(who, check_environment())
    number = body.get("number")
    if not isinstance(body.get("text"), str) or (
        number is not None and (not isinstance(number, int) or isinstance(number, bool))
    ):
        raise Refused()
    with state_lock(path):
        raw = _read_raw(path)
        if digest(raw) != current["actual_digest"]:
            raise Refused("walk.err.run_changed", 409)
        updated = revise_run(
            raw,
            body["text"],
            run_id=current["run_id"],
            number=number,
            expected=body.get("expected"),
        )
        ui = updated.get("domain", {}).get(KEY, {}).get("state", {})
        if ui.get("run"):
            ui["run"]["visit_note_draft"] = ""
            ui["run"]["visit_note_number"] = None
            ui["run"]["visit_note_expected"] = None
        _write_atomic(path, updated)
    # Return the committed snapshot in this response; a failed second GET must
    # not leave a saved add-form available for an accidental duplicate.
    return payload(who, cat)


def save(who: int, body: dict[str, Any], catalogue: dict[str, Any]) -> dict[str, Any]:
    current = verify(who, body, catalogue)
    state = body.get("state")
    if not isinstance(state, dict) or not isinstance(state.get("run"), dict):
        raise Refused()
    run = state["run"]
    if run.get("id") != current["run_id"] or run.get("mode") not in ("normal", "true"):
        raise Refused()
    records = run.get("records")
    if not isinstance(records, list) or len(records) > 500:
        raise Refused()
    points = {point["id"]: point for point in catalogue["points"]}
    previous = {record["id"]: record for record in current["draft"]["run"]["records"]}
    inspection = get_state(who)
    if inspection is None:
        raise Refused("walk.err.run_changed", 409)
    grouped: dict[str, list[Any]] = {}
    for record in records:
        if not isinstance(record, dict) or not isinstance(record.get("id"), str):
            raise Refused()
        old = previous.get(record["id"], {})
        record.pop("server_n", None)
        if old.get("server_n"):
            record["server_n"] = old["server_n"]
        answer = record.get("analysis") or {}
        if not answer.get("confirmed"):
            continue
        point = points.get(answer.get("item"))
        if (
            point is None
            or answer.get("revision") != record.get("revision")
            or answer.get("criteria_hash") != point["criteria_hash"]
            or answer.get("level") not in point["levels"]
            or answer.get("zone") != point["zone"]
            or not str(record.get("text", "")).strip()
        ):
            raise Refused()
        refs = walk_write._refs([p.get("ref") for p in record.get("photos", [])], who, inspection)
        group = grouped.setdefault(point["id"], [point, answer, [], [], []])
        if group[1]["level"] != answer["level"]:
            raise Refused()
        group[2].append(record["text"])
        group[3].extend(ref for ref in refs if ref not in group[3])
        group[4].append(record)
    # No caller can replace inspection metadata or a different user's state.
    run["meta"] = current["draft"]["run"]["meta"]
    run["saved"] = False
    represented = {record["server_n"] for record in previous.values() if record.get("server_n")}
    kept = {record["server_n"] for record in records if record.get("server_n")}
    for number in represented - kept:
        drop_finding(who, number)
    for point, answer, texts, refs, members in grouped.values():
        inspection = get_state(who)
        if inspection is None:
            raise Refused("walk.err.run_changed", 409)
        existing = next(
            (f for f in inspection.findings if f.code == point["code"] and f.zone == point["zone"]),
            None,
        )
        if existing is None:
            number = next((r.get("server_n") for r in members if r.get("server_n")), None)
            existing = inspection.finding(number) if number is not None else None
        fields = {
            "text": "\n".join(texts),
            "level": answer["level"],
            "repeat": bool(answer.get("repeat")) and answer["level"] in walk_write.REPEAT_LEVELS,
            "photos": refs,
        }
        if existing:
            if (
                existing.code,
                existing.zone,
                existing.text,
                existing.level,
                existing.repeat,
                list(existing.photos),
            ) != (
                point["code"],
                point["zone"],
                fields["text"],
                fields["level"],
                fields["repeat"],
                refs,
            ):
                edit_finding(who, existing.n, code=point["code"], zone=point["zone"], **fields)
            number = existing.n
        else:
            added = add_finding(
                who, code=point["code"], zone=point["zone"], source=SOURCE_COMMENT, **fields
            )
            number = added.n
        for old_number in {r.get("server_n") for r in members} - {None, number}:
            drop_finding(who, old_number)
        for record in members:
            record["server_n"] = number
    inspection = get_state(who)
    if inspection is None:
        raise Refused("walk.err.run_changed", 409)
    for code, text in run.get("information", {}).items():
        old = inspection.info.get(code)
        if str(text).strip() and (old is None or old.text != text):
            walk_write._info_op(who, inspection, {"code": code, "value": str(text)})
    return store(who, state, current["revision"] + 1)
