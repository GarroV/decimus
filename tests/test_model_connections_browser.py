"""Render the real admin partial in isolated headless CFT, without a local server."""

# ruff: noqa: F811
import os
from pathlib import Path

import pytest
from flask import render_template
from test_web_proofread_browser import browser_page  # noqa: F401
from web_harness import собрать

from src.db.model_connections import Connection
from src.db.model_key import Access
from src.web.space_model_keys import View
from src.web.texts import t


@pytest.mark.parametrize("width,lang", [(1440, "ru"), (390, "en")])
def test_multikey_admin_independent_forms_and_masked_readback(browser_page, width, lang):
    app = собрать(tenant="HQ")
    connections = tuple(
        Connection(
            str(n), provider, f"{provider} #{n}", n * 100, True, "unchecked", "4444", None, 1
        )
        for n, provider in [(1, "openai"), (2, "openai"), (3, "anthropic")]
    )
    view = View("RS", None, Access(), True, True, connections=connections)
    with app.test_request_context("/"):
        html = render_template(
            "users/_model_key.html",
            space_model_key=view,
            lang=lang,
            users_url="/users",
            t=lambda key, **kw: t(key, lang, **kw),
        )
    page = browser_page
    page.set_viewport_size({"width": width, "height": 1000})
    page.set_content(html)
    static = Path(__file__).resolve().parents[1] / "src/web/static"
    for name in (
        "dodo-ds.css",
        "decimus-domain.css",
        "decimus-shell.css",
        "decimus-web.css",
        "decimus-split.css",
        "decimus-users.css",
        "decimus-administration.css",
    ):
        page.add_style_tag(path=str(static / name))
    page.locator("details").first.locator(":scope > summary").click()
    assert page.locator('input[name="secret_api_key"]').count() == 4
    assert page.locator('input[name="connection_id"]').count() >= 6
    assert page.locator('input[type="password"][value]').count() == 0
    assert page.locator('select[name="provider"]').count() == 4
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    folder = os.environ.get("DECIMUS_AI_SHOTS")
    if folder:
        Path(folder).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(folder) / f"connections-{width}-{lang}.png"), full_page=True)
