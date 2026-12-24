"""Render the current methodology UI on a disposable synthetic checklist."""

from __future__ import annotations

import base64
import csv
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path


def render(repo: Path, seed: dict) -> str:
    import pytest

    sys.path.insert(0, str(repo / "tests"))
    from web_harness import войти, подменить_двери, собрать

    from src.domain.version import VERSION_FILE
    from src.mcp.checklist import Store, current_version

    directory = Path(tempfile.mkdtemp(prefix="decimus-important-method-"))
    data = directory / "data"
    shutil.copytree(repo / "tests/methodology", data)
    with (data / "checklist.csv").open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        columns, rows = reader.fieldnames, list(reader)
    checks = seed["payload"]["technical"]["checks"]
    for check in checks:
        rows.append(
            dict(
                id=check["item_codes"][0],
                kind="violation",
                process_code="PREVIEW",
                process_ru="Важные пункты",
                process_en="Important checks",
                question_ru=check["title_ru"],
                question_en=check["title_en"],
                levels="D1",
                zones=check["zone"],
                days="14",
            )
        )
    with (data / "checklist.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    manifest = [{**check, "zones": [check["zone"]], "enabled": True} for check in checks]
    (data / "technical_checks.json").write_text(
        json.dumps(
            {"version": 1, "completion_required": True, "checks": manifest}, ensure_ascii=False
        ),
        encoding="utf-8",
    )
    (data / VERSION_FILE).write_text("important-preview 2026-12-01\n", encoding="utf-8")
    store = directory / "store"
    current_version(Store(root=store, live=data))
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("AUDIT_DATA_DIR", str(data))
    monkeypatch.setenv("MCP_CHECKLIST_STORE", str(store))
    подменить_двери(monkeypatch, tenant="HQ", role="admin")
    pages = {}
    try:
        with собрать(tenant="HQ").test_client() as client:
            войти(client)
            for item in [None] + [check["item_codes"][0] for check in checks]:
                target = "/admin?panel=important" if item is None else "/admin?item=" + item
                response = client.get(target)
                if response.status_code != 200:
                    raise RuntimeError(f"Methodology preview returned {response.status_code}")
                pages[item or "important"] = response.get_data(as_text=True)
    finally:
        monkeypatch.undo()

    static = repo / "src/web/static"

    def inline_css(name: str) -> str:
        raw = (static / name).read_text()

        def font(match: re.Match) -> str:
            path = static / match[1]
            return (
                "url(data:font/woff2;base64," + base64.b64encode(path.read_bytes()).decode() + ")"
            )

        return re.sub(r"url\(['\"]?(fonts/[^)'\"]+)['\"]?\)", font, raw)

    initial = pages["important"].replace(
        "<head>", '<head><base href="https://prototype.decimus.invalid/admin">'
    )

    def style(match: re.Match) -> str:
        from urllib.parse import urlsplit

        path = urlsplit(match[1]).path
        return "<style>" + inline_css(path.removeprefix("/static/")) + "</style>"

    initial = re.sub(r'<link[^>]*rel="stylesheet"[^>]*href="([^"]+)"[^>]*>', style, initial)
    initial = re.sub(r'<script[^>]*src="[^"]+"[^>]*>\s*</script>', "", initial)

    def image(match: re.Match) -> str:
        from urllib.parse import urlsplit

        path = static / urlsplit(match[1]).path.removeprefix("/static/")
        mime = "image/svg+xml" if path.suffix == ".svg" else "image/png"
        return 'src="data:' + mime + ";base64," + base64.b64encode(path.read_bytes()).decode() + '"'

    initial = re.sub(r'src="(/static/[^"]+)"', image, initial)

    script = (Path(__file__).parent / "methodology_mock.js").read_text()
    script = (
        "window.__METHOD_PAGES__="
        + json.dumps(pages, ensure_ascii=False).replace("</", "<\\/")
        + ";\n"
        + script
    )
    native = (static / "methodology.js").read_text()
    native = native.replace("window.location.href", "document.baseURI").replace(
        "location.href", "document.baseURI"
    )
    native = native.replace('history.pushState({ mx: true }, "", url)', "void 0")
    native = native.replace('history.replaceState(null, "", canonical)', "void 0")
    script += "\n" + native
    return initial.replace(
        "</body>", "<script>" + script.replace("</script", "<\\/script") + "</script></body>"
    )
