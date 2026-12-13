"""Focused live verification for the additional-checklist registry and its drawer."""

# ruff: noqa: S101 -- assertions are the purpose of this live verification helper.
from __future__ import annotations

import io
import time
from pathlib import Path
from typing import Any

from PIL import Image
from playwright.sync_api import expect


def check_entries(context: Any, page: Any, base: str, out: Path) -> dict[str, Any]:
    """English web surface and the actual miniapp home button, without messenger UI."""
    page.goto(base + "/additional?lang=en")
    expect(page.get_by_role("heading", name="Additional checklists", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name="Show", exact=True)).to_be_visible()
    row = page.locator(".extra-registry-row").filter(has_text="Delivery channel readiness")
    expect(row).to_have_count(1)
    row.click()
    panel = page.get_by_role("dialog")
    expect(panel).to_be_visible()
    expect(panel.get_by_text("Completed", exact=False).first).to_be_visible()
    expect(panel.get_by_text("The sample menu is available", exact=False)).to_be_visible()
    assert not page.evaluate("document.documentElement.scrollWidth>innerWidth")
    page.screenshot(path=str(out / "panel-desktop-en.png"), animations="disabled")

    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(base + "/additional?lang=en")
    expect(page.get_by_role("button", name="Start checklist", exact=True)).to_be_visible()
    assert not page.evaluate("document.documentElement.scrollWidth>innerWidth")
    page.screenshot(path=str(out / "registry-mobile-en.png"), animations="disabled")

    page.goto(base + "/tg/walk")
    # The seeded ordinary inspection opens its walk first; return to the app home.
    page.get_by_role("button", name="Главная", exact=True).click()
    entry = page.get_by_role("button", name="Другие чек-листы", exact=True)
    expect(entry).to_be_visible()
    page.screenshot(path=str(out / "miniapp-home.png"), full_page=True)
    entry.click()
    expect(page.get_by_text("Delivery channel readiness", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name="Начать", exact=True).first).to_be_visible()
    assert not page.evaluate("document.documentElement.scrollWidth>innerWidth")
    page.screenshot(path=str(out / "miniapp-selection.png"), full_page=True)
    return {
        "english_web": "registry and completed drawer, 390/1440",
        "miniapp_entry": "home button and template selection",
    }


def check_registry(context: Any, page: Any, base: str, out: Path) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)

    def api(body: dict[str, Any]) -> Any:
        return context.request.post(base + "/additional/api", data=body, headers={"Origin": base})

    def filtered() -> Any:
        return page.expect_response(
            lambda r: (
                r.url.startswith(base + "/additional/api")
                and r.request.post_data_json.get("op") == "list"
                and r.ok
            )
        )

    def apply() -> None:
        with filtered():
            page.get_by_role("button", name="Показать", exact=True).click()
        page.wait_for_function("() => !document.querySelector('#additional-app button:disabled')")

    def idle() -> None:
        page.wait_for_function("() => !document.querySelector('#additional-app button:disabled')")

    boot = api({"op": "boot"}).json()
    source = next(t for t in boot["templates"] if len(t["definition"]["groups"]) == 7)
    title = "QA: реестр " + str(int(time.time()))
    spec = {
        "title": title,
        "description": "",
        "context_label": "",
        "groups": [
            {
                "title": "Тестовая группа",
                "items": [
                    {
                        "id": "checkpoint",
                        "title": "Тестовый пункт",
                        "kind": "status",
                        "required": True,
                        "hint": "",
                        "example": "",
                        "references": [],
                    }
                ],
            }
        ],
    }
    created = api({"op": "edit", "definition": spec})
    assert created.ok
    template_id = created.json()["id"]
    assert api({"op": "publish", "id": template_id, "revision": 1}).ok

    page.goto(base + "/additional?lang=ru")
    expect(
        page.locator('.sidenav__checks[open] .sidenav__subitem[href*="/additional"]')
    ).to_have_count(1)
    assert page.locator('.sidenav__list > a[href*="/additional"]').count() == 0
    page.locator('select[name="template_id"]').select_option(template_id)
    apply()
    expect(page.get_by_text("За выбранный период проверок нет", exact=True)).to_be_visible()
    page.get_by_role("button", name="Начать проверку", exact=True).click()
    expect(page.get_by_role("dialog")).to_be_visible()
    page.get_by_label("Объект проверки").fill("QA: карточка реестра")
    page.get_by_role("button", name="Начать", exact=True).click()
    expect(page.locator(".extra-progress")).to_have_text("Заполнено: 0 / 1")
    idle()
    point = page.locator("details.extra-item").first
    point.locator(":scope > summary").click()
    point.get_by_role("button", name="В порядке", exact=True).click()
    page.get_by_label("Комментарий / детали").fill("Сохранено из правой панели")
    image = io.BytesIO()
    Image.new("RGB", (200, 120), "#e0e8f2").save(image, format="PNG")
    point.get_by_label("Фото / скриншоты проверки").set_input_files(
        {"name": "proof.png", "mimeType": "image/png", "buffer": image.getvalue()}
    )
    idle()
    page.get_by_role("button", name="Сохранить", exact=True).click()
    expect(page.locator(".extra-drawer .extra-message")).to_have_text("Сохранено")
    run_id = page.url.split("additional_run=")[1].split("&")[0]
    assert (
        len(api({"op": "run", "id": run_id}).json()["run"]["answers"]["checkpoint"]["photos"]) == 1
    )
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)
    expect(page.locator('select[name="template_id"]')).to_have_value(template_id)
    expect(page.locator(".extra-registry-row")).to_have_count(1)
    page.locator(".extra-registry-row").click()
    expect(page.get_by_role("dialog")).to_be_visible()
    page.go_back()
    expect(page.get_by_role("dialog")).to_have_count(0)
    page.go_forward()
    expect(page.get_by_role("dialog")).to_be_visible()
    page.reload()
    expect(page.get_by_role("dialog")).to_be_visible()
    expect(page.locator(".extra-progress")).to_have_text("Заполнено: 1 / 1")
    page.get_by_role("button", name="Завершить проверку", exact=True).click()
    expect(page.get_by_role("button", name="Сохранить", exact=True)).to_have_count(0)
    page.get_by_role("button", name="Закрыть", exact=True).click()
    expect(page.get_by_role("dialog")).to_have_count(0)
    expect(page.locator(".extra-registry-row .extra-row-status")).to_have_text("Завершена")

    page.locator('select[name="period"]').select_option("custom")
    page.locator('input[name="date_from"]').fill("2035-01-01")
    page.locator('input[name="date_to"]').fill("2035-01-02")
    apply()
    expect(page.locator(".extra-registry-row")).to_have_count(0)
    expect(page.get_by_text("За выбранный период проверок нет", exact=True)).to_be_visible()
    page.locator('input[name="date_from"]').fill("2035-02-01")
    page.get_by_role("button", name="Показать", exact=True).click()
    expect(page.get_by_role("alert")).to_contain_text("Проверьте даты")
    page.get_by_role("button", name="Сбросить", exact=True).click()
    idle()
    page.locator('select[name="template_id"]').select_option(source["id"])
    page.locator('select[name="period"]').select_option("month")
    apply()
    assert page.locator(".extra-registry-row").count() > 0
    expected = api(
        {
            "op": "list",
            "template_id": source["id"],
            "date_from": page.url.split("date_from=")[1].split("&")[0],
            "date_to": page.url.split("date_to=")[1].split("&")[0],
        }
    ).json()["runs"]
    shown = page.locator(".extra-registry-row").evaluate_all("rows => rows.map(r=>r.dataset.run)")
    assert shown == [r["id"] for r in expected]
    page.screenshot(path=str(out / "registry-desktop.png"), full_page=True)
    page.locator(".extra-registry-row").first.click()
    expect(page.get_by_role("dialog")).to_be_visible()
    page.screenshot(path=str(out / "panel-desktop.png"))
    page.set_viewport_size({"width": 390, "height": 844})
    page.emulate_media(color_scheme="dark")
    page.screenshot(path=str(out / "panel-mobile-dark.png"))
    assert not page.evaluate("document.documentElement.scrollWidth>innerWidth")
    page.get_by_role("button", name="Закрыть", exact=True).click()
    expect(page.get_by_role("dialog")).to_have_count(0)
    page.screenshot(path=str(out / "registry-mobile-dark.png"), full_page=True)
    expect(page.locator('select[name="template_id"]')).to_have_value(source["id"])
    expect(page.locator('select[name="period"]')).to_have_value("month")
    page.locator(".tabbar__more").filter(has=page.get_by_text("Проверки", exact=True)).locator(
        "summary"
    ).first.click()
    expect(page.locator('.tabbar__sheet a[href*="/additional"]')).to_be_visible()
    assert api({"op": "archive", "id": template_id, "revision": 1}).ok
    return {
        "filters": "checklist, inclusive period, empty and invalid range",
        "drawer": "photo save, finish, Escape, back/forward, reload",
        "navigation": "inside Checks on desktop and mobile",
        "widths": [390, 1440],
    }
