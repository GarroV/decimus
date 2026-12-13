"""Walk the internal builder and questionnaire in Chrome for Testing on a named stand."""

# ruff: noqa: S101 -- this executable verifies the live preview with assertions.

from __future__ import annotations

import argparse
import io
import json
import time
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image
from playwright.sync_api import expect, sync_playwright


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True)
    parser.add_argument("--chrome", required=True)
    parser.add_argument("--out", type=Path, default=Path(".review-shots/additional"))
    parser.add_argument("--registry-only", action="store_true")
    parser.add_argument("--entry-only", action="store_true")
    args = parser.parse_args()
    target = urlsplit(args.base)
    if target.hostname != "muspelheim.tail48dfee.ts.net" or target.port != 9473:
        raise ValueError("This mutating smoke is restricted to the MUSPELHEIM stand")
    args.out.mkdir(parents=True, exist_ok=True)
    test_image = io.BytesIO()
    Image.new("RGB", (200, 120), "#d8e7f9").save(test_image, format="PNG")
    upload = {"name": "test-evidence.png", "mimeType": "image/png", "buffer": test_image.getvalue()}
    base = args.base.rstrip("/")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chrome, headless=True)
        context = browser.new_context(locale="ru-RU", viewport={"width": 1440, "height": 1000})
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())

        def api(body):
            return context.request.post(
                base + "/additional/api",
                data=body,
                headers={"Origin": base, "Content-Type": "application/json"},
            )

        def saved():
            page.wait_for_function(
                "() => !document.querySelector("
                "'#additional-app button:disabled, #walk button:disabled')"
            )
            expect(message()).to_have_text("Сохранено")

        def message():
            return (
                page.locator(".extra-drawer .extra-message")
                if page.locator(".extra-drawer").count()
                else page.locator(".extra-message")
            )

        def launch_web(template_id):
            page.goto(base + "/additional?lang=ru")
            page.locator('select[name="template_id"]').select_option(template_id)
            with page.expect_response(
                lambda r: (
                    r.url.startswith(base + "/additional/api")
                    and r.request.post_data_json.get("op") == "list"
                    and r.ok
                )
            ):
                page.get_by_role("button", name="Показать", exact=True).click()
            page.wait_for_function(
                "() => !document.querySelector('#additional-app button:disabled')"
            )
            page.get_by_role("button", name="Начать проверку", exact=True).click()

        def login(role):
            page.goto(base + "/demo?lang=ru")
            page.locator('form[action*="/demo/' + role + '"]').get_by_role("button").click()
            page.wait_for_url("**/overview*")

        login("admin")
        if args.entry_only:
            from check_additional_registry_preview import check_entries

            result = check_entries(context, page, base, args.out)
            assert not errors, errors
            browser.close()
            print(json.dumps({**result, "js_errors": errors}))
            return
        if args.registry_only:
            from check_additional_registry_preview import check_registry

            result = check_registry(context, page, base, args.out)
            assert not errors, errors
            browser.close()
            print(json.dumps({**result, "js_errors": errors}))
            return
        boot = api({"op": "boot"}).json()
        for old in api({"op": "boot", "editor": True}).json()["templates"]:
            if old["definition"]["title"].startswith("QA:") and not old["archived"]:
                api({"op": "archive", "id": old["id"], "revision": old["revision"]})
        source = next(t for t in boot["templates"] if len(t["definition"]["groups"]) == 7)
        points = [i for g in source["definition"]["groups"] for i in g["items"]]
        assert len(points) == 19
        assert sum(len(i["references"]) for i in points) == 27

        # The owner can create and maintain a checklist entirely on the screen.
        page.goto(base + "/admin/additional?lang=ru")
        page.get_by_role("button", name="Новый чек-лист", exact=True).click()
        title = "QA: проверка конструктора " + str(int(time.time()))
        page.get_by_label("Название", exact=False).first.fill(title)
        page.get_by_role("button", name="Добавить группу", exact=True).click()
        page.get_by_label("Название группы").fill("Тестовая группа")
        page.get_by_role("button", name="Добавить пункт", exact=True).click()
        page.get_by_label("Пункт проверки").fill("Синтетический пункт")
        page.get_by_label("Как проверить", exact=True).fill("Проверить тестовый сценарий")
        page.get_by_role("button", name="Сохранить", exact=True).click()
        saved()
        page.get_by_label("Изображения для подсказки").set_input_files(upload)
        expect(page.locator(".extra-message")).to_have_text("Есть несохранённые изменения")
        page.get_by_role("button", name="Сохранить", exact=True).click()
        saved()
        page.get_by_role("button", name="Опубликовать", exact=True).click()
        saved()
        custom = next(
            t for t in api({"op": "boot"}).json()["templates"] if t["definition"]["title"] == title
        )
        page.screenshot(path=str(args.out / "builder-desktop.png"), full_page=True)
        launch_web(custom["id"])
        page.get_by_label("Объект проверки").fill("QA: синтетический объект")
        page.get_by_role("button", name="Начать", exact=True).click()
        expect(page.locator(".extra-progress")).to_contain_text("0 / 1")
        page.get_by_role("button", name="Завершить проверку", exact=True).click()
        expect(page.get_by_role("alert")).to_contain_text("обязательные пункты")
        point = page.locator("details.extra-item").first
        point.locator(":scope > summary").click()
        point.get_by_role("button", name="Есть проблема", exact=True).click()
        page.get_by_label("Комментарий / детали").fill("Тестовое наблюдение")
        point.get_by_label("Фото / скриншоты проверки").set_input_files(upload)
        expect(message()).to_have_text("Есть несохранённые изменения")
        page.get_by_role("button", name="Сохранить", exact=True).click()
        saved()
        run_id = urlsplit(page.url).query.split("additional_run=")[1].split("&")[0]
        before = api({"op": "run", "id": run_id}).json()["run"]
        assert len(next(iter(before["answers"].values()))["photos"]) == 1
        page.reload()
        expect(page.locator(".extra-progress")).to_contain_text("1 / 1")
        stale = api(
            {
                "op": "save",
                "id": run_id,
                "revision": before["revision"] - 1,
                "answers": before["answers"],
            }
        )
        assert stale.status == 409
        page.get_by_role("button", name="Завершить проверку", exact=True).click()
        saved()
        assert page.get_by_role("button", name="Сохранить", exact=True).count() == 0
        page.screenshot(path=str(args.out / "result-desktop.png"), full_page=True)

        # A newly published template cannot rewrite an existing result.
        newer = {**custom["definition"], "title": title + " — новая версия"}
        editor = api({"op": "boot", "editor": True}).json()
        draft = next(t for t in editor["templates"] if t["id"] == custom["id"])
        assert api(
            {"op": "edit", "id": draft["id"], "revision": draft["revision"], "definition": newer}
        ).ok
        assert api({"op": "publish", "id": draft["id"], "revision": draft["revision"] + 1}).ok
        assert api({"op": "run", "id": run_id}).json()["run"]["definition"]["title"] == title
        assert api({"op": "archive", "id": draft["id"], "revision": draft["revision"] + 1}).ok

        # Real source reference images remain reachable; mobile layout is bounded.
        launch_web(source["id"])
        page.get_by_label("Объект проверки").fill("QA: проверка интеграции")
        page.get_by_role("textbox", name="Агрегатор").fill("Wolt")
        page.get_by_label("Тип интеграции").fill("Прямая")
        page.get_by_role("button", name="Начать", exact=True).click()
        expect(page.locator(".extra-progress")).to_contain_text("0 / 19")
        page.set_viewport_size({"width": 390, "height": 844})
        assert not page.evaluate("document.documentElement.scrollWidth > innerWidth")
        item = page.locator('[data-item="source_15"]')
        item.locator(":scope > summary").click()
        item.locator(".extra-guidance > summary").click()
        image = item.locator(".extra-guidance img").first
        expect(image).to_be_visible()
        image.evaluate("i => i.decode()")
        page.screenshot(path=str(args.out / "source-mobile.png"), full_page=True)
        source_run = urlsplit(page.url).query.split("additional_run=")[1].split("&")[0]
        page.set_viewport_size({"width": 1440, "height": 1000})
        page.screenshot(path=str(args.out / "source-desktop.png"), full_page=True)

        # Telegram browser preview uses the same backend, without messenger UI.
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(base + "/tg/walk?screen=additional")
        expect(page.get_by_role("button", name="Начать", exact=True).first).to_be_visible()
        page.get_by_role("button", name="Начать", exact=True).first.click()
        page.get_by_label("Объект проверки").fill("QA: мини-апп")
        page.get_by_role("textbox", name="Агрегатор").fill("Bolt Food")
        page.get_by_role("button", name="Начать", exact=True).click()
        expect(page.locator(".extra-progress")).to_contain_text("0 / 19")
        point = page.locator('[data-item="source_6"]')
        point.locator(":scope > summary").click()
        point.get_by_role("button", name="В порядке", exact=True).click()
        page.get_by_role("button", name="Сохранить", exact=True).click()
        saved()
        page.reload()
        expect(page.locator(".extra-progress")).to_contain_text("1 / 19")
        assert not page.evaluate("document.documentElement.scrollWidth > innerWidth")
        page.screenshot(path=str(args.out / "miniapp-mobile.png"), full_page=True)
        assert not errors, errors

        # A partner cannot reach any surface or a known internal image.
        login("partner")
        assert page.goto(base + "/additional").status == 404
        assert page.goto(base + "/admin/additional").status == 404
        assert api({"op": "run", "id": source_run}).status == 404
        asset = next(i["references"][0] for i in points if i["references"])
        assert context.request.get(base + "/additional/images/" + asset).status == 404
        browser.close()
        print(
            json.dumps(
                {
                    "source_groups": 7,
                    "source_items": 19,
                    "source_images": 27,
                    "builder": "created, reference attached, published, versioned",
                    "result": "photo saved, reloaded, completed, immutable snapshot",
                    "conflict": 409,
                    "partner": "all internal surfaces denied",
                    "miniapp": "saved and reloaded",
                    "widths": [390, 1440],
                    "js_errors": errors,
                }
            )
        )


if __name__ == "__main__":
    main()
