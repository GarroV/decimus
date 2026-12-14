"""Versioned configuration edits shared by the human constructor and MCP."""

from __future__ import annotations

import csv
import json
import math
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from src.domain.assessment_scope import PROCESS_MODEL
from src.domain.technical import FILE_NAME, TechnicalRefused, manifest

from .checklist import Outcome, Store, apply_edit
from .errors import ChecklistError


def merge(base: Mapping[str, Any], patch: Mapping[str, Any]) -> dict[str, Any]:
    result = dict(base)
    for key, value in patch.items():
        result[key] = (
            merge(result[key], value)
            if key != "process_weights"
            and isinstance(value, dict)
            and isinstance(result.get(key), dict)
            else value
        )
    return result


def item_fields(candidate: Path, changes: Mapping[str, Mapping[str, str]]) -> None:
    path = candidate / "checklist.csv"
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        columns = list(reader.fieldnames or [])
        rows = list(reader)
    indexed = {row["id"]: row for row in rows}
    if not isinstance(changes, dict):
        raise ChecklistError("Invalid item configuration", refusal="constructor_invalid")
    for code, fields in changes.items():
        if code not in indexed or not isinstance(fields, dict):
            raise ChecklistError("Unknown checklist item", refusal="constructor_invalid")
        for key, value in fields.items():
            if (
                not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", key)
                or key in {"id", "kind"}
                or not isinstance(value, str)
                or len(value) > 10000
            ):
                raise ChecklistError("Invalid checklist field", refusal="constructor_invalid")
            if key == "letter_role" and value not in ("", "strengths", "growth"):
                raise ChecklistError("Invalid letter role", refusal="constructor_invalid")
            if key == "process_code" and value and not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value):
                raise ChecklistError("Invalid process code", refusal="constructor_invalid")
            if key not in columns:
                columns.append(key)
            indexed[code][key] = value
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def validate_scoring(cfg: dict[str, Any]) -> None:
    """Validate the editable contract; the engine still owns scoring and budgets."""

    def numeric(value: Any, *, integer: bool = False) -> float:
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
            or (integer and int(value) != value)
        ):
            raise ChecklistError("Invalid numeric setting", refusal="constructor_invalid")
        return float(value)

    for key in ("penalty", "d3", "deadlines", "grades"):
        if not isinstance(cfg.get(key), dict):
            raise ChecklistError("Invalid scoring section", refusal="constructor_invalid")
    if not isinstance(cfg["deadlines"].get("max_days"), dict):
        raise ChecklistError("Invalid deadlines", refusal="constructor_invalid")
    if "process_weights" in cfg:
        if not isinstance(cfg["process_weights"], dict):
            raise ChecklistError("Invalid process weights", refusal="constructor_invalid")
        for key, value in cfg["process_weights"].items():
            if (
                not isinstance(key, str)
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key)
                or numeric(value) <= 0
            ):
                raise ChecklistError("Invalid process weight", refusal="constructor_invalid")
    start = numeric(cfg.get("start_pct"))
    if (
        start <= 0
        or numeric(cfg.get("floor_pct", 0)) > start
        or numeric(cfg.get("repeat_multiplier", 1.0)) < 1
    ):
        raise ChecklistError("Invalid scoring bounds", refusal="constructor_invalid")
    if cfg.get("d3", {}).get("mode") not in ("zero_zone_share", "zero_total", "none"):
        raise ChecklistError("Unknown critical-violation mode", refusal="constructor_invalid")
    for value in cfg.get("penalty", {}).values():
        numeric(value)
    for value in cfg.get("deadlines", {}).get("max_days", {}).values():
        numeric(value, integer=True)
    numeric(cfg.get("plan_due_days", 7), integer=True)
    grades = cfg.get("grades", {})
    if (
        not isinstance(grades, dict)
        or not isinstance(grades.get("rules"), list)
        or not isinstance(grades.get("fallback"), dict)
        or not grades["fallback"].get("grade")
    ):
        raise ChecklistError("Invalid grade rules", refusal="constructor_invalid")
    allowed = {"pct_at_least", "pct_above", "pct_below", "min_d3", "min_d2", "max_d2"}
    for rule in grades["rules"]:
        if (
            not isinstance(rule, dict)
            or not rule.get("grade")
            or not isinstance(rule.get("if"), dict)
            or not rule["if"]
            or set(rule["if"]) - allowed
        ):
            raise ChecklistError("Invalid grade condition", refusal="constructor_invalid")
        for key, value in rule["if"].items():
            numeric(value, integer=key.startswith(("min_", "max_")))


def patch_candidate(candidate: Path, patch: Mapping[str, Any]) -> None:
    if not patch or set(patch) - {"scoring", "items", "technical"}:
        raise ChecklistError("Unknown configuration section", refusal="constructor_invalid")
    if "items" in patch:
        item_fields(candidate, patch["items"])
    for section, filename in [("scoring", "scoring.json"), ("technical", FILE_NAME)]:
        if section not in patch:
            continue
        if not isinstance(patch[section], dict):
            raise ChecklistError("Configuration must be an object", refusal="constructor_invalid")
        path = candidate / filename
        current = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        updated = merge(current, patch[section])
        if section == "scoring" and updated.get("scoring_model", "") not in ("", PROCESS_MODEL):
            raise ChecklistError("Unknown scoring model", refusal="constructor_invalid")
        if section == "scoring":
            validate_scoring(updated)
        path.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if section == "technical":
            try:
                manifest(candidate, include_disabled=True)
            except TechnicalRefused:
                raise ChecklistError(
                    "Invalid technical checkpoints", refusal="constructor_invalid"
                ) from None


def configure(
    store: Store,
    *,
    tenant: str,
    patch: Mapping[str, Any],
    expected_version: str | None = None,
    version_name: str | None = None,
    note: str | None = None,
) -> Outcome:
    def mutate(candidate: Path, _holder: Path) -> tuple[None, str]:
        patch_candidate(candidate, patch)
        return None, "Checklist configuration updated"

    return apply_edit(
        store,
        tenant=tenant,
        tool="configure_checklist",
        mutate=mutate,
        expected_version=expected_version,
        version_name=version_name,
        note=note,
    )
