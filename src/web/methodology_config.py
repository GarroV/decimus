"""Form adapters for the versioned constructor; no scoring is performed here."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from src.domain.assessment_scope import PROCESS_MODEL
from src.domain.models import BASE_LANG, FALLBACK_LANG, REPORT_LANGS
from src.mcp.checklist_tools import configure_checklist
from src.web.errors import MethodologyRefused

CONDITIONS = ("pct_at_least", "pct_above", "pct_below", "min_d3", "min_d2", "max_d2")


def number(value: str) -> float:
    try:
        result = float(value.strip().replace(",", "."))
    except (ValueError, TypeError):
        raise MethodologyRefused(
            "Invalid numeric setting", key="refusal.constructor.invalid"
        ) from None
    if not math.isfinite(result) or result < 0:
        raise MethodologyRefused("Invalid numeric setting", key="refusal.constructor.invalid")
    return result


def view(rates: Mapping[str, Any], items: Sequence[Mapping[str, str]], lang: str) -> dict[str, Any]:
    names = {
        item.get("process_code", ""): item.get("process_" + lang)
        or item.get("process_" + BASE_LANG)
        or item.get("process_code", "")
        for item in items
    }
    codes = sorted(
        set(rates.get("process_weights", {}))
        | {str(i.get("process_code")) for i in items if i.get("process_code")}
    )
    return {
        "processes": [
            {
                "code": code,
                "name": names.get(code, code),
                "weight": rates.get("process_weights", {}).get(code, ""),
            }
            for code in codes
        ],
        "conditions": CONDITIONS,
        "process_model": PROCESS_MODEL,
        "languages": REPORT_LANGS,
        "base_language": BASE_LANG,
        "fallback_language": FALLBACK_LANG,
    }


def scoring_patch(form: Any) -> dict[str, Any]:
    cfg: dict[str, Any] = {
        "scoring_model": form.get("scoring_model", ""),
        "floor_pct": number(form.get("floor_pct", "0")),
        "plan_due_days": number(form.get("plan_due_days", "7")),
    }
    cfg["start_pct"] = number(form.get("start_pct", "100"))
    cfg["penalty"] = {level: number(form.get("penalty_" + level, "0")) for level in ("D1", "D2")}
    cfg["repeat_multiplier"] = number(form.get("repeat_multiplier", "1"))
    cfg["process_weights"] = {
        code: number(form.get("weight_" + code, ""))
        for code in form.getlist("process_code")
        if form.get("weight_" + code, "").strip()
    }
    cfg["d3"] = {
        "mode": form.get("d3_mode", "zero_zone_share"),
        "skip_other_violations_in_d3_zone": form.get("d3_skip") == "1",
    }
    cfg["cap_zone_loss_at_share"] = form.get("cap_zone_loss") == "1"
    cfg["deadlines"] = {
        "max_days": {
            level: number(form.get("deadline_" + level, "0")) for level in ("D1", "D2", "D3")
        }
    }
    rules = []
    for ident in form.getlist("rule_id"):
        grade = form.get("grade_" + ident, "").strip()
        if not grade or form.get("remove_" + ident) == "1":
            continue
        condition = {
            key: number(form.get(key + "_" + ident, ""))
            for key in CONDITIONS
            if form.get(key + "_" + ident, "").strip()
        }
        if not condition:
            raise MethodologyRefused("A grade needs a condition", key="refusal.constructor.invalid")
        rule = {
            "grade": grade,
            "if": condition,
            **{
                "label_" + lang: form.get("label_" + lang + "_" + ident, "").strip()
                for lang in REPORT_LANGS
            },
        }
        rules.append((number(form.get("order_" + ident, ident)), rule))
    cfg["grades"] = {
        "rules": [rule for _, rule in sorted(rules, key=lambda pair: pair[0])],
        "fallback": {
            "grade": form.get("fallback_grade", "").strip(),
            **{"label_" + lang: form.get("fallback_" + lang, "").strip() for lang in REPORT_LANGS},
        },
    }
    if not cfg["grades"]["fallback"]["grade"]:
        raise MethodologyRefused("A fallback grade is required", key="refusal.constructor.invalid")
    return {"scoring": cfg}


def save(
    store: Any,
    *,
    tenant: str,
    author: str,
    patch: dict[str, Any],
    expected_version: str,
    note: str | None = None,
) -> Any:
    from src.mcp.errors import McpError
    from src.web.methodology import _edit, _refusal

    try:
        return _edit(
            configure_checklist(
                tenant=tenant,
                store=store,
                patch=patch,
                expected_version=expected_version,
                note="web:" + author + (": " + note if note else ""),
            )
        )
    except McpError as error:
        raise _refusal(error) from None


def extra_fields(form: Any) -> dict[str, str]:
    result = {
        key.removeprefix("extra__"): str(value)
        for key, value in form.items()
        if key.startswith("extra__")
    }
    if form.get("new_field_name", "").strip():
        result[form["new_field_name"].strip()] = form.get("new_field_value", "")
    return result


def save_item_route(store: Any, *, tenant: str, author: str, form: Any) -> Any:
    from src.mcp.checklist_tools import set_route
    from src.mcp.errors import McpError

    from .methodology import _edit, _refusal

    try:
        codes = form.getlist("item_code")
        ordered = sorted(
            enumerate(codes),
            key=lambda pair: (number(form.get("item_order_" + pair[1], str(pair[0] + 1))), pair[0]),
        )
        return _edit(
            set_route(
                tenant=tenant,
                store=store,
                items=[code for _, code in ordered],
                note="web:" + author,
            )
        )
    except McpError as error:
        raise _refusal(error) from None
