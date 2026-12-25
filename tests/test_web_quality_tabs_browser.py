"""Quality tabs reuse the displayed snapshot; changed filters and reload still read fresh data."""

# ruff: noqa: F811

from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from conftest import chromium_executable
from test_web_quality import MONTH, PL1, ук, чтения  # noqa: F401
from web_harness import войти

from src.db import quality_read

playwright = pytest.importorskip("playwright.sync_api")
STATIC = Path(__file__).resolve().parents[1] / "src/web/static"
BASE = "http://quality-tabs.test"


@pytest.mark.parametrize("width", [1500, 390])
@pytest.mark.parametrize("initial_variant", ["compare", "overview"])
def test_prepared_tabs_do_not_wait_for_another_page_request(
    ук, width, initial_variant, monkeypatch
):
    requests = []
    errors = []
    client = ук.application.test_client()
    assert войти(client).status_code == 302
    with playwright.sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=chromium_executable(p.chromium.executable_path), headless=True
        )
        page = browser.new_page(viewport={"width": width, "height": 950}, reduced_motion="reduce")
        page.on("pageerror", lambda error: errors.append(str(error)))

        def route(request):
            address = urlsplit(request.request.url)
            if address.path.startswith("/static/"):
                request.fulfill(path=str(STATIC / address.path.removeprefix("/static/")))
            else:
                # История показателя разбор страны подгружает сам (quality-detail.js,
                # 92cbe8ee) — это не повтор данных страницы, считаем только её запросы.
                if address.path != "/quality/history":
                    requests.append(address.path + "?" + address.query)
                response = client.get(address.path + "?" + address.query)
                request.fulfill(
                    status=response.status_code,
                    body=response.get_data(),
                    content_type=response.content_type,
                )

        page.route("**/*", route)
        page.goto(BASE + f"/quality?country=PL&month=2026-09&variant={initial_variant}")
        expected = len(requests)
        for variant in ("metrics", "overview", "compare"):
            page.locator(f'.qa-variants a[href*="variant={variant}"]').click()
            playwright.expect(page.locator(f".qa-proposal--{variant}")).to_be_visible()
            if initial_variant == "overview" and variant == "compare":
                # A single-country response cannot invent the rest of the network.
                expected += 1
            assert len(requests) == expected, "A tab requested the same quality data again"
        playwright.expect(page.locator(".qa-country-row")).to_have_count(2)
        page.go_back()
        playwright.expect(page.locator(".qa-proposal--overview")).to_be_visible()
        assert len(requests) == expected
        page.go_forward()
        playwright.expect(page.locator(".qa-proposal--compare")).to_be_visible()
        assert len(requests) == expected
        # Another server read must replace all prepared views with the corrected values.
        monkeypatch.setattr(
            quality_read,
            "audit_observations",
            lambda reach, countries, month: (
                {PL1: quality_read.AuditObservation(Decimal(60), "id", MONTH, Decimal(60))}
                if month == MONTH
                else {}
            ),
        )
        page.reload()
        expected += 1
        assert len(requests) == expected
        audit = page.locator(
            '.qa-country-row:has([data-country-analysis][href*="country=PL"]) '
            '[data-block="audit"] > strong'
        )
        assert float(audit.inner_text().replace(",", ".")) == 3
        # A changed period is a new snapshot, never an old panel with a new label.
        page.evaluate("decimusNavigate('/quality?country=PL&month=2026-08&variant=compare')")
        page.wait_for_url("**month=2026-08**")
        assert len(requests) == expected + 1
        browser.close()
    assert not errors, errors
