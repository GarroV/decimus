"""Opt-in process proposal for the isolated methodology comparison stand.

All tariffs, weights and letter thresholds are supplied by the edition. This
module does not change the default zone calculator or published editions.
"""
from __future__ import annotations

import math


def compute(items, rows, zones, cfg):
    weights = cfg.get("process_weights", {})
    start = float(cfg["start_pct"])
    if (not weights or any(not math.isfinite(float(w)) or float(w) <= 0 for w in weights.values())
            or abs(sum(map(float, weights.values())) - start) > 0.0001):
        raise ValueError("Process weights must be positive and sum to the starting score")
    processes = {}
    for row in rows:
        code = row.get("process_code", "")
        if code not in weights or code in processes:
            continue
        processes[code] = {
            "code": code, "weight": float(weights[code]), "scored": True,
            "D1": 0, "D2": 0, "D3": 0, "loss": 0., "zeroed": False,
            **{key: value for key, value in row.items() if key.startswith("process_")},
            **{"name_" + key[8:]: value for key, value in row.items() if key.startswith("process_") and key != "process_code"},
        }
    groups = {}
    patched = {item["n"]: {**item, "cost": 0., "counted": False} for item in items}
    counts = {"D1": 0, "D2": 0, "D3": 0}
    rank = {"D1": 1, "D2": 2, "D3": 3}
    for item in items:
        if item["level"] not in rank:
            continue
        if item["process_code"] not in weights:
            raise ValueError("Scored item has no process weight")
        groups.setdefault(item["qid"], []).append(item)
    units = []
    for code, observations in groups.items():
        lead = max(observations, key=lambda i: rank[i["level"]])
        level, process = lead["level"], processes[lead["process_code"]]
        repeat = any(bool(i.get("repeat")) for i in observations)
        counts[level] += 1
        process[level] += 1
        process["zeroed"] |= level == "D3"
        units.append((lead, observations, repeat))
    for process in processes.values():
        if process["zeroed"]:
            process["loss"] = process["weight"]
    d3_assigned = set()
    for lead, observations, repeat in units:
        process = processes[lead["process_code"]]
        level = lead["level"]
        cost, reason = 0., ""
        if process["zeroed"]:
            reason = "process_zeroed"
            if level == "D3" and process["code"] not in d3_assigned:
                cost = process["weight"]
                d3_assigned.add(process["code"])
        else:
            raw = float(cfg["penalty"][level]) * (float(cfg["repeat_multiplier"]) if repeat else 1.)
            cost = min(raw, max(0., process["weight"] - process["loss"]))
            process["loss"] += cost
            if cost < raw:
                reason = "process_cap"
        for observation in observations:
            mine = observation["n"] == lead["n"]
            patched[observation["n"]].update(
                cost=round(cost, 4) if mine else 0., counted=mine and bool(cost),
                loss_reason=reason if mine else "same_item", repeat=repeat,
                **({} if mine else {"collapsed_into": lead["n"]}),
            )
    for process in processes.values():
        process["loss"] = round(process["loss"], 4)
        process["score"] = round(process["weight"] - process["loss"], 4)
    loss = round(sum(p["loss"] for p in processes.values()), 4)
    ratio = max((p["loss"] / p["weight"] for p in processes.values()), default=0.)
    return {"pct": round(max(float(cfg.get("floor_pct", 0)), start - loss), 2),
            "counts": counts, "max_process_loss_ratio": ratio, "deductions": loss, "by_process": processes,
            "findings": [patched[i["n"]] for i in items], "scoring_model": "process_proposal_20261201",
            "zones": {k: {**v, "loss": 0., "score": None, "zeroed": False} for k, v in zones.items()}}
