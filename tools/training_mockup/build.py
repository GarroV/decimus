"""Build the standalone training prototype with synthetic aggregates and bundled forma assets."""

from __future__ import annotations

import base64
import json
import re
import sys
from pathlib import Path


def build(destination: Path) -> None:
    here = Path(__file__).resolve().parent
    static = here.parents[1] / "src/web/static"
    css = (static / "dodo-ds.css").read_text()

    def font(match: re.Match[str]) -> str:
        data = base64.b64encode((static / match[1]).read_bytes()).decode()
        return f"url('data:font/woff2;base64,{data}')"

    css = re.sub(r"url\('([^']+\.woff2)'\)", font, css)
    css += (static / "decimus-domain.css").read_text()
    css += (static / "decimus-web.css").read_text()
    css += (here / "prototype.css").read_text()
    # Ship presentation rules, not internal commentary from the shared stylesheets.
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    icons = json.loads((static / "icons.json").read_text())
    html = (here / "index.html").read_text()
    html = html.replace("<!-- STYLES -->", f"<style>{css}</style>")
    logo = base64.b64encode((static / "mark-small.svg").read_bytes()).decode()
    html = html.replace("__LOGO__", f"data:image/svg+xml;base64,{logo}")
    html = re.sub(
        r"\{icon:([\w-]+)\}",
        lambda m: '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" '
        'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" '
        f'aria-hidden="true"><path d="{icons[m[1]]}"/></svg>',
        html,
    )
    html = html.replace("<!-- SCRIPT -->", f"<script>{(here / 'prototype.js').read_text()}</script>")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(html)
    print(f"{destination.name}: {destination.stat().st_size:,} bytes")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
