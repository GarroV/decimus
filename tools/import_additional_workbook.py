"""Import an owner's two-column checklist workbook into the internal builder.

Source content and image mappings stay outside Git. No publishing unless --publish.
Run with the isolated target's environment; --apply is required for database writes.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.db import additional_checklists as store
from src.db.previews import make_preview
from src.db.space import acting_space
from src.domain.additional_checklists import definition, items
from src.domain.tenants import HQ_TENANT

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def read_rows(path: Path) -> dict[int, dict[str, str]]:
    """Read values, preserving multiline text. Never rewrite the workbook."""
    with ZipFile(path) as archive:
        strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            root = ET.fromstring(archive.read("xl/sharedStrings.xml"))  # noqa: S314 — local owner file
            strings = ["".join(node.itertext()) for node in root.findall("m:si", NS)]
        root = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))  # noqa: S314
        result: dict[int, dict[str, str]] = {}
        for row in root.findall("m:sheetData/m:row", NS):
            cells = {}
            for cell in row:
                val = cell.find("m:v", NS)
                inline = cell.find("m:is", NS)
                if val is not None:
                    text = strings[int(val.text or "0")] if cell.get("t") == "s" else val.text or ""
                else:
                    text = "".join(inline.itertext()) if inline is not None else ""
                if text.strip():
                    cells["".join(c for c in cell.attrib["r"] if c.isalpha())] = text.strip()
            if cells:
                result[int(row.attrib["r"])] = cells
        return result


def build(rows: dict[int, dict[str, str]], config: dict[str, Any]) -> dict[str, Any]:
    spec: dict[str, Any] = {
        "title": config["title"],
        "description": config.get("description", ""),
        "context_label": config.get("context_label", ""),
        "groups": [],
    }
    for group in config["groups"]:
        result = {"title": rows[group["row"]]["B"], "items": []}
        for number in group["items"]:
            row = rows[number]
            result["items"].append(
                {
                    "id": "source_" + str(number),
                    "title": row["B"],
                    "kind": "status",
                    "required": True,
                    "hint": config.get("hints", {}).get(str(number), ""),
                    "example": config.get("example_label", "") + row.get("C", ""),
                    "references": [],
                }
            )
        spec["groups"].append(result)
    return definition(spec, publish=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("mapping", type=Path, help="Private JSON: groups, hints, image assignments")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    config = json.loads(args.mapping.read_text(encoding="utf-8"))
    spec = build(read_rows(args.workbook), config)
    print(
        f"Groups: {len(spec['groups'])}; items: {len(items(spec))}; "
        f"images: {sum(len(v) for v in config.get('images', {}).values())}"
    )
    if not args.apply:
        return
    with acting_space(HQ_TENANT), ZipFile(args.workbook) as archive:
        template = store.edit_template({"definition": spec}, "workbook-import")
        for item in items(spec):
            for file in config.get("images", {}).get(item["id"], []):
                item["references"].append(
                    store.add_asset(
                        data=make_preview(archive.read("xl/media/" + file)),
                        item_id=item["id"],
                        template_id=template,
                        actor="workbook-import",
                    )
                )
        if config.get("images"):
            store.edit_template(
                {"id": template, "revision": 1, "definition": spec}, "workbook-import"
            )
        if args.publish:
            revision = 2 if config.get("images") else 1
            store.publish(template, revision, "workbook-import")
        print("Template:", template)


if __name__ == "__main__":
    main()
