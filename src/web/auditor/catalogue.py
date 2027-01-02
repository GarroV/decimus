"""Translate the selected or pinned edition to UI data; scoring stays in the engine."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from src.domain.config import DATA_FILES
from src.domain.criteria import criteria_section
from src.domain.models import lang_texts
from src.recognize.cues import CUES_FILE, load_cues


def catalogue(directory: Path, lang: str, *, name: str) -> dict[str, Any]:
    stamp = tuple(
        (filename, (directory / filename).stat().st_mtime_ns, (directory / filename).stat().st_size)
        for filename in DATA_FILES
        if (directory / filename).is_file()
    )
    return _catalogue(directory, lang, name, stamp)


@lru_cache(maxsize=32)
def _catalogue(directory: Path, lang: str, name: str, stamp: tuple[Any, ...]) -> dict[str, Any]:
    def rows(filename: str) -> list[dict[str, str]]:
        with (directory / filename).open(encoding="utf-8-sig") as stream:
            return list(csv.DictReader(stream))

    zones = {
        row["code"]: lang_texts(row, "name").get(lang)
        or lang_texts(row, "name").get("en")
        or row["name_ru"]
        for row in rows("zones.csv")
    }
    manifest = directory / "technical_checks.json"
    checks = json.loads(manifest.read_text()).get("checks", []) if manifest.exists() else []
    # Compatibility hint only: the focus API owns checkpoint completion.
    # An informational photo never asserts that a linked scored item is good.
    important = [
        check
        for check in checks
        if check.get("enabled", True)
        and check.get("required", True)
        and check.get("kind", "violation") == "violation"
    ]
    points, information, codes = [], [], set()
    cues = load_cues(directory / CUES_FILE, chat_id=None)
    for row in rows("checklist.csv"):
        code = row["id"]
        title = lang_texts(row, "question")
        text = title.get(lang) or title.get("en") or row["question_ru"]
        levels = [value.strip() for value in re.split("[;,]", row["levels"]) if value.strip()]
        if row.get("kind") in {"info", "aggregate"} or not set(levels) & {"D1", "D2", "D3"}:
            if row.get("kind") == "info":
                information.append({"code": code, "title": text})
            continue
        criteria = criteria_section(directory, code, lang=lang)
        process = lang_texts(row, "process")
        places = (
            re.split("[;,]", row.get("zones", "")) if row.get("zones") not in ("", "*") else zones
        )
        for zone in places:
            zone = zone.strip()
            if zone not in zones:
                continue
            codes.add(code)
            points.append(
                {
                    "id": code + "__" + zone,
                    "code": code,
                    "zone": zone,
                    "title": text,
                    "synonyms": [cue.phrase for cue in cues if code in cue.codes],
                    "process": process.get(lang) or process.get("en") or row.get("process_ru", ""),
                    "process_code": row.get("process_code") or re.sub(r"\d+$", "", code),
                    "levels": levels,
                    "criteria": criteria,
                    "criteria_hash": hashlib.sha256(criteria.encode()).hexdigest(),
                    "guidance": "",
                    "required": any(
                        code in check.get("item_codes", []) and zone in check.get("zones", [])
                        for check in important
                    ),
                }
            )
    return {
        "points": points,
        "zones": zones,
        "information": information,
        "requirements": len(codes),
        "rows": len(points),
        "name": name,
        "method": "current",
        "scoring": json.loads((directory / "scoring.json").read_text()),
    }
