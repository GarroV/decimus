"""Country indicator selection and presentation; calculations remain in quality_data."""

from collections.abc import Callable, Mapping
from datetime import date
from typing import Any

from .quality_cells import delta, num
from .texts import t


def selection(metric: str, source: str, audit: bool) -> str:
    if metric == "lko" and source in {"rko", "kr", "maps", "aggs"}:
        return source
    return metric if metric in ({"lko", "rs", "audit"} if audit else {"lko", "rs"}) else "lko"


def build(
    focus: dict[str, Any],
    previous: Mapping[str, Any],
    lang: str,
    selected: str,
    link: Callable[..., str],
    units: list[dict[str, Any]],
    end: date,
) -> dict[str, Any]:
    panels = []
    for block in focus["blocks"]:
        key = block["key"]
        field = key if key == "lko" else key + "_adj"
        panels.append(
            {
                **block,
                "score": block["text"],
                "delta": delta(block["value"], previous.get(field), 2),
            }
        )
    panels.extend(dict(m) for m in focus["explain"]["metrics"])
    for panel in panels:
        key = panel["key"]
        panel["parent"] = key if key in {"rs", "audit"} else "lko"
        panel["href"] = (
            link(metric=panel["parent"], source=key if key != panel["parent"] else "")
            + "#metric-"
            + key
        )
        panel["history_href"] = (
            link(metric=panel["parent"], source=key if key != panel["parent"] else "", history="1")
            + "#metric-"
            + key
        )
    targets = {u["dodo_id"]: u["href"] for u in units}
    return {
        "issues": [{**issue, "href": targets.get(issue["id"], "")} for issue in focus["issues"]],
        "selected": selected,
        "panels": panels,
        "horizon": t("quality.detail.horizon", lang, end=end.strftime("%Y-%m")),
    }


def history_rows(months: list[dict[str, Any]], key: str, lang: str) -> list[dict[str, Any]]:
    return [
        {
            "month": t(
                "quality.month.title",
                lang,
                month=t(f"registry.month.{date.fromisoformat(m['month']).month}", lang),
                year=date.fromisoformat(m["month"]).year,
            ),
            "position": max(0, min(100, float(m["values"].get(key) or 0) * 20)),
            "present": m["values"].get(key) is not None,
            "score": num(m["values"].get(key), 2),
            "coverage": m["coverage"].get(key, 0),
            "units": m["units"],
            "carried": m["carried"].get(key, 0),
        }
        for m in months
    ]
