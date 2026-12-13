"""Acceptance remains visible outside filters; the real drawer action refreshes its count."""

from __future__ import annotations

import os
import re
from dataclasses import replace
from datetime import date
from html import unescape
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from conftest import chromium_executable
from test_web_app import ТЕНАНТ, карточка, шапка
from web_harness import войти, подменить_двери, собрать

from src.web import inspections as data

ROOT = Path(__file__).resolve().parents[1]
HOST = "http://decimus.test"


@pytest.fixture
def registry(monkeypatch):
    rows = [
        шапка(
            id=f"00000000-0000-0000-0000-{n:012d}",
            unit_name=f"Test Pizzeria {n}",
            on_review=True,
            inspection_date=date(2026, 10, n),
        )
        for n in range(1, 10)
    ]
    подменить_двери(monkeypatch, tenant=ТЕНАНТ, role="admin")
    monkeypatch.setattr(data, "retraction_available", lambda: True)
    monkeypatch.setattr(
        data,
        "load_registry",
        lambda **_: data.Registry((), True, review=tuple(r for r in rows if r.on_review)),
    )
    monkeypatch.setattr(
        data, "load_geography", lambda **_: {r.unit_name: ("GE", "test-city") for r in rows}
    )
    monkeypatch.setattr(
        data,
        "load_card",
        lambda inspection_id, **_: next((карточка(r) for r in rows if r.id == inspection_id), None),
    )
    monkeypatch.setattr(data, "load_moves", lambda *_, **__: ())
    monkeypatch.setattr(data, "load_units", lambda **_: ())

    def accept(inspection_id, **_):
        rows[:] = [replace(r, on_review=False) if r.id == inspection_id else r for r in rows]
        return ()

    monkeypatch.setattr(data, "accept_card", accept)
    client = собрать(tenant=ТЕНАНТ).test_client()
    assert войти(client).status_code == 302
    return client, rows


def test_banner_not_hidden_by_filters_and_opens_full_queue(registry):
    client, _ = registry
    html = client.get(
        "/inspections?lang=ru&country=TR&city=other&grade=D&q=missing&from=2025-01-01&to=2025-01-31"
    ).text
    banner = re.search(r'<section class="rg-review-banner".*?</section>', html, re.S)
    assert banner
    assert re.search(r'sbadge--warn">9<', banner[0])
    assert html.index("data-review-banner") < html.index("data-registry-fold")
    link = re.search(r'href="([^"]+)"', banner[0])
    assert link
    target = unescape(link[1])
    assert parse_qs(urlsplit(target).query) == {"review": ["1"], "lang": ["ru"]}
    queue = client.get(target).text
    assert "slist--review" in queue
    assert all(f"Test Pizzeria {n}" in queue for n in range(1, 10))


def test_empty_queue_has_no_banner(registry):
    client, rows = registry
    rows.clear()
    assert "data-review-banner" not in client.get("/inspections?lang=ru").text


def test_banner_english(registry):
    client, _ = registry
    html = client.get("/inspections?lang=en").text
    assert "Inspections awaiting acceptance" in html
    assert "Open inspections" in html


@pytest.mark.parametrize(("tenant", "role"), [(ТЕНАНТ, "developer"), ("GE", "auditor")])
def test_conducting_roles_see_queue_in_their_reach(monkeypatch, tenant, role):
    подменить_двери(monkeypatch, tenant=tenant, role=role)
    calls = []

    def load_registry(**kwargs):
        calls.append(kwargs["reach"])
        return data.Registry((), True, review=(шапка(on_review=True, tenant_code=tenant),))

    monkeypatch.setattr(data, "load_registry", load_registry)
    monkeypatch.setattr(data, "load_geography", lambda **_: {})
    client = собрать(tenant=tenant).test_client()
    assert войти(client).status_code == 302
    response = client.get("/inspections?lang=ru")
    assert response.status_code == 200
    assert "data-review-banner" in response.text
    assert len(calls) == 1


@pytest.mark.parametrize("width", [360, 1440])
def test_browser_banner_queue_and_count_after_accept(registry, width):
    playwright = pytest.importorskip("playwright.sync_api")
    client, rows = registry
    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=chromium_executable(pw.chromium.executable_path), headless=True
        )
        page = browser.new_page(viewport={"width": width, "height": 900})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))

        def respond(route):
            request = route.request
            address = urlsplit(request.url)
            if not request.url.startswith(HOST):
                route.abort()
                return
            if address.path.startswith("/static/"):
                route.fulfill(path=str(ROOT / "src/web" / address.path.lstrip("/")))
                return
            path = address.path + ("?" + address.query if address.query else "")
            if request.method == "POST":
                response = client.post(
                    path,
                    data=request.post_data_buffer,
                    content_type=request.headers.get("content-type"),
                    headers={"Origin": "http://localhost", "X-Panel": "1"},
                )
            else:
                response = client.get(path)
            route.fulfill(
                status=response.status_code, body=response.data, content_type=response.content_type
            )

        page.route("**/*", respond)
        page.goto(HOST + "/inspections?lang=ru&country=TR")
        banner = page.locator("[data-review-banner]")
        assert banner.is_visible()
        assert banner.bounding_box()["y"] < page.locator("[data-registry-fold]").bounding_box()["y"]
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        screenshots = os.environ.get("REGISTRY_BANNER_SHOT_DIR")
        if screenshots:
            Path(screenshots).mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(Path(screenshots) / f"acceptance-{width}.png"))
        banner.get_by_role("link", name="Открыть проверки").click()
        page.wait_for_selector(".slist--review")
        assert page.locator(".slist--review .srow").count() == 9
        page.locator(".slist--review .srow").first.click()
        page.get_by_role("button", name="Принять", exact=True).click()
        page.wait_for_function(
            "()=>document.querySelector('[data-review-banner] .sbadge')?.textContent==='8'"
        )
        assert sum(r.on_review for r in rows) == 8
        rows[:] = [replace(r, on_review=(i == 1)) for i, r in enumerate(rows)]
        page.goto(HOST + "/inspections?lang=ru&review=1")
        page.locator(".slist--review .srow").first.click()
        page.get_by_role("button", name="Принять", exact=True).click()
        page.wait_for_function("()=>!document.querySelector('[data-review-banner]')")
        assert not any(r.on_review for r in rows)
        assert not errors, errors
        browser.close()
