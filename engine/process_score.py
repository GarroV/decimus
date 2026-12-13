"""Opt-in process budgets and one scored unit per checklist item (T375)."""
from __future__ import annotations

import math

MODEL = "process_proposal_20261201"
RANK = {"D1": 1, "D2": 2, "D3": 3}
PERCENT_CONDITIONS = {"pct_at_least", "pct_above", "pct_below"}


def _number(value, label, *, positive=False):
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a finite number")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a finite number") from exc
    if not math.isfinite(number) or number < 0 or (positive and number == 0):
        raise ValueError(f"{label} must be finite and {'positive' if positive else 'nonnegative'}")
    return number


def validate(cfg, rows):
    """Reject an incomplete edition instead of silently giving it a legacy score."""
    start = _number(cfg.get("start_pct"), "start_pct", positive=True)
    weights = cfg.get("process_weights")
    if not isinstance(weights, dict) or not weights:
        raise ValueError("process_weights must be a nonempty mapping")
    weights = {code: _number(value, f"process_weights.{code}", positive=True)
               for code, value in weights.items()}
    if any(not isinstance(code, str) or not code.strip() for code in weights):
        raise ValueError("Process codes must be nonempty strings")
    if abs(sum(weights.values()) - start) > 0.0001:
        raise ValueError("Process weights must sum to start_pct")
    if _number(cfg.get("floor_pct", 0), "floor_pct") != 0:
        raise ValueError("Process budgets require floor_pct=0")
    for level in ("D1", "D2"):
        _number(cfg.get("penalty", {}).get(level), f"penalty.{level}", positive=True)
    _number(cfg.get("repeat_multiplier"), "repeat_multiplier", positive=True)
    if cfg.get("deadlines", {}).get("max_days", {}).get("D3") != 0:
        raise ValueError("D3 deadline must be immediate")
    grades = cfg.get("grades", {})
    if not grades.get("rules") or not grades.get("fallback", {}).get("grade"):
        raise ValueError("Percentage grade rules and a fallback are required")
    for rule in grades["rules"]:
        condition = rule.get("if", {})
        if not rule.get("grade") or not condition or set(condition) - PERCENT_CONDITIONS:
            raise ValueError("Process grade rules must depend only on percentage")
        for key, value in condition.items():
            _number(value, key)
    for row in rows:
        levels = row.get("levels") or []
        if isinstance(levels, str):
            levels = levels.replace(";", ",").split(",")
        if RANK.keys() & {str(level).strip().upper() for level in levels}:
            if row.get("process_code") not in weights:
                raise ValueError(f"Scored item {row['id']} has no process weight")
    return weights


def compute(items, rows, zones, cfg):
    """Keep observations intact; attribute each capped deduction to one lead row.

    Inputs contain only human-confirmed findings. The worst supplied class wins;
    another location never implies a repeat or a new quantitative criterion.
    """
    weights = validate(cfg, rows)
    processes = {code: {"code": code, "weight": weight, "score": weight,
                        "scored": True, "D1": 0, "D2": 0, "D3": 0,
                        "loss": 0.0, "zeroed": False}
                 for code, weight in weights.items()}
    for row in rows:
        code = row.get("process_code", "")
        if not code:
            continue
        process = processes.setdefault(code, {"code": code, "weight": 0.0,
            "score": None, "scored": False, "D1": 0, "D2": 0, "D3": 0,
            "loss": 0.0, "zeroed": False})
        for key, value in row.items():
            if key.startswith("process_") and key != "process_code":
                process.setdefault("name_" + key[8:], value)
    # The caller has expanded text fields using the language registry.
    for process in processes.values():
        for key in next(iter(zones.values()), {}):
            if key.startswith("name_"):
                process.setdefault(key, process["code"])
    patched = [{**item, "cost": 0.0, "counted": False} for item in items]
    groups = {}
    counts = {"D1": 0, "D2": 0, "D3": 0}
    for index, item in enumerate(patched):
        if item["level"] not in RANK:
            if item["level"] != "R":
                counts[item["level"]] = counts.get(item["level"], 0) + 1
            continue
        if item["process_code"] not in weights:
            raise ValueError(f"Scored item {item['qid']} has no process weight")
        groups.setdefault(item["qid"], []).append(index)
    units = []
    for qid, indices in groups.items():
        # Stable tie break makes allocation independent of input ordering.
        lead_index = min(indices, key=lambda i: (-RANK[patched[i]["level"]], patched[i]["n"]))
        lead = patched[lead_index]
        process = processes[lead["process_code"]]
        level = lead["level"]
        repeat = any(patched[i].get("repeat") is True for i in indices)
        counts[level] += 1
        process[level] += 1
        process["zeroed"] |= level == "D3"
        units.append((qid, lead_index, indices, repeat))
    lines = []
    for qid, lead_index, indices, repeat in sorted(units):
        lead = patched[lead_index]
        process = processes[lead["process_code"]]
        level = lead["level"]
        raw = process["weight"] if level == "D3" else (
            float(cfg["penalty"][level]) * (float(cfg["repeat_multiplier"]) if repeat else 1.0))
        available = max(0.0, process["weight"] - process["loss"])
        cost = min(raw, available) if level == "D3" or not process["zeroed"] else 0.0
        reason = ("process_zeroed" if process["zeroed"] and not cost else
                  "process_cap" if cost < raw else "")
        cost = round(cost, 4)
        process["loss"] = round(process["loss"] + cost, 4)
        for index in indices:
            item = patched[index]
            item.update(score_qid=qid, score_level=level, score_repeat=repeat,
                        cost=cost if index == lead_index else 0.0,
                        counted=index == lead_index and cost > 0,
                        loss_reason=reason if index == lead_index else "same_item")
            if index != lead_index:
                item["collapsed_into"] = lead["n"]
        lines.append({"kind": "process_item", "qid": qid, "process_code": process["code"],
                      "level": level, "repeat": repeat, "count": 1, "loss": cost,
                      "raw_loss": raw, "loss_reason": reason,
                      "observation_ns": [patched[i]["n"] for i in indices],
                      "zones": list(dict.fromkeys(patched[i]["zone"] for i in indices))})
    for process in processes.values():
        if process["scored"]:
            process["score"] = round(process["weight"] - process["loss"], 4)
    loss = round(sum(process["loss"] for process in processes.values()), 4)
    pct = round(float(cfg["start_pct"]) - loss + 1e-9, 2)
    return {"pct": pct, "counts": counts, "deductions": loss,
            "by_process": processes, "findings": patched, "scoring_model": MODEL,
            "breakdown": {"start": cfg["start_pct"], "lines": lines, "skipped": {},
                          "total": pct, "exact": round(cfg["start_pct"] - sum(
                              line["loss"] for line in lines) + 1e-9, 2) == pct},
            "zones": {code: {**zone, "share": 0.0, "loss": 0.0, "score": None,
                              "zeroed": False, "scored": False} for code, zone in zones.items()}}
