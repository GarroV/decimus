"""Bounded CFT geometry regression for the auditor Screen; no local web server or API.

Build the auditor first. Optional --app-dir selects an exact release build;
--screen-ref compares an earlier committed Screen. Node dependencies and Playwright
come from the documented project setup, with no browser downloads by this check.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", type=Path, default=ROOT / "apps/auditor")
    parser.add_argument("--screen-ref")
    parser.add_argument("--shots-dir", type=Path)
    parser.add_argument("--chrome", type=Path)
    args = parser.parse_args()
    command = ["node", str(ROOT / "tools/render_auditor_layout.cjs")]
    if args.screen_ref:
        command.append(args.screen_ref)
    html = subprocess.check_output(  # noqa: S603 — fixed local helper, argv without a shell
        command, cwd=ROOT, env={**os.environ, "AUDITOR_APP_DIR": str(args.app_dir.resolve())}
    )
    assets = args.app_dir / "dist-mini"
    chrome = str(
        args.chrome
        or (
            Path.home() / ".cache/chrome-for-testing/chrome/mac_arm-154.0.8037.57/"
            "chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/"
            "Google Chrome for Testing"
        )
    )
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, headless=True)
        for width, height in [(320, 568), (390, 844), (960, 640)]:
            page = browser.new_page(viewport={"width": width, "height": height})

            def route(request):
                path = urlsplit(request.request.url).path
                if path.startswith("/assets/"):
                    request.fulfill(path=str(assets / path.lstrip("/")))
                else:
                    request.fulfill(body=html, content_type="text/html")

            page.route("**/*", route)
            page.goto("http://auditor-layout.test/", wait_until="networkidle")
            if "Комментарий к проверке" not in page.locator("summary").first.inner_text():
                raise RuntimeError("Layout fixture text is not valid UTF-8")
            result = page.locator("details").evaluate("""node=>{
              const card=node.getBoundingClientRect();
              const label=node.querySelector('summary').getBoundingClientRect();
              const main=document.querySelector('main'), footer=document.querySelector('footer');
              main.scrollTop=main.scrollHeight;
              const end=main.lastElementChild.getBoundingClientRect();
              const m=main.getBoundingClientRect();
              return {card:card.height,label:label.height,
                labelVisible:label.top>=card.top&&label.bottom<=card.bottom,
                lastCardReachable:end.bottom<=m.bottom+1&&end.bottom>m.top,
                footerBelowContent:footer.getBoundingClientRect().top>=m.bottom-1,
                noHorizontalOverflow:document.documentElement.scrollWidth<=innerWidth};
            }""")
            print(json.dumps({"width": width, "height": height, **result}))
            if args.shots_dir:
                args.shots_dir.mkdir(parents=True, exist_ok=True)
                page.locator("main").evaluate("node=>node.scrollTop=0")
                page.screenshot(path=str(args.shots_dir / f"layout-{width}.png"))
            expected = {
                "labelVisible": "Inspection comment summary is clipped by its card",
                "lastCardReachable": "Last zone is hidden below the footer",
                "footerBelowContent": "Footer overlaps the scrollable content",
                "noHorizontalOverflow": "Horizontal overflow",
            }
            for key, message in expected.items():
                if not result[key]:
                    raise RuntimeError(message)
            page.close()
        browser.close()


if __name__ == "__main__":
    main()
