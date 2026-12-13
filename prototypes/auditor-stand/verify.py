"""Браузерный прогон стенда аудитора: 4 сочетания «методология × способ обхода».

Один сценарий для двух интерфейсов: прежнего (`/current`, `/processes`, `--ui legacy`)
и нового React-интерфейса (`/app/…`, `--ui app`). Сценарий: старт → наблюдение с
настоящим PNG → ответы по всем пунктам (в режиме чек-листа) → вычитка и класс →
расчёт движком → тот же факт в старом интерфейсе → завершение → PDF → оригинал фото
побайтово → перезагрузка → история на старте. Дополнительно для нового интерфейса —
конфликт вкладок (409) с явным выбором версии и смена языка.

Сервер поднимается отдельно (см. README стенда): скрипт работает с готовым `--url`
и получает доступ из переменной окружения `STAND_VERIFY_ACCESS` (значение в журнал не пишется).
"""

from __future__ import annotations

# ruff: noqa: S101 — standalone browser verification uses assertions.
import argparse
import contextlib
import io
import json
import os
import re
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
from conftest import chromium_executable  # noqa: E402

METHODS = ("current", "processes")
MODES = ("normal", "true")
WIDTHS = (390, 1280)
FACT = "Синтетическое наблюдение для проверки полного сценария"

_image = io.BytesIO()
Image.new("RGB", (180, 120), "green").save(_image, "PNG")
PNG = _image.getvalue()


def png_upload(name="original.png"):
    return {"name": name, "mimeType": "image/png", "buffer": PNG}


class Driver:
    """Общий каркас; наследники знают только селекторы своего интерфейса."""

    def __init__(self, page, context, base, method, mode, shots, tag):
        self.p, self.ctx, self.base = page, context, base
        self.method, self.mode, self.shots, self.tag = method, mode, shots, tag
        catalogue = context.request.get(f"{base}/api/{method}/catalogue").json()
        # Любой пункт, где допустим D1: класс подтверждается по критериям человеком.
        self.point = next(p for p in catalogue["points"] if "D1" in p["levels"])
        self.zones = list(catalogue["zones"])

    def shot(self, name):
        fits = self.p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert fits, f"экран «{name}» шире окна: горизонтальная прокрутка"
        self.p.screenshot(path=str(self.shots / f"{self.tag}-{name}.png"), full_page=True)


class LegacyDriver(Driver):
    url = "{base}/{method}"

    def open(self):
        self.p.goto(self.url.format(base=self.base, method=self.method))
        self.p.wait_for_function("()=>!booting")

    def start(self):
        self.p.locator("[data-act=reset]").click()
        self.p.locator(f'[data-act=choose-mode][data-id="{self.mode}"]').click()
        self.p.locator("#stand-unit").fill(f"QA {self.method} {self.mode}")
        self.p.locator("[data-act=start]").click()
        self.p.wait_for_selector("[data-act=zone]")

    def add_observation(self):
        p, point = self.p, self.point
        if self.mode == "true":
            p.locator(f'[data-act=zone][data-id="{point["zone"]}"]').click()
            p.locator(f'[data-act=add][data-item="{point["id"]}"]').click()
        else:
            p.locator("[data-act=add]").first.click()
        p.locator("#photos-input").set_input_files(png_upload())
        p.wait_for_function("()=>draft.photos.length===1&&!busy")
        p.locator("#fact").fill(FACT)
        if self.mode == "normal":
            p.locator("#zone").select_option(point["zone"])
            p.locator("#context").select_option(point["id"])
        p.locator("[data-act=save-record]").click()
        p.wait_for_selector("[data-act=review]")

    def answer_rest(self):
        # Пока ответы не даны, завершить нельзя.
        self.p.locator("[data-act=review]").click()
        assert self.finish_disabled()
        self.p.locator("[data-act=back-walk]").click()
        # Нажатия «Всё хорошо» по сотням пунктов заменены записью ответов в состояние.
        self.p.evaluate(
            "for(const p of ITEMS)if(!state.run.answers[p.id])"
            'state.run.answers[p.id]={type:"good"};persist();render()'
        )

    def review(self):
        p = self.p
        p.locator("[data-act=review]").click()
        p.locator("[data-act=analyse]").click()
        p.locator("[data-review=level]").select_option("D1")
        p.locator("[data-review=confirm]").check()

    def finish_disabled(self):
        return self.p.locator("[data-act=finish]").is_disabled()

    def calculate(self):
        self.p.locator("[data-stand-calculate]").click()
        self.p.wait_for_selector("[data-stand-score]")
        return self.p.locator("[data-stand-score] h2").inner_text()

    def legacy_link(self):
        return self.p.locator("[data-legacy]").first

    def finish(self):
        self.p.locator("[data-act=finish]").click()
        self.p.wait_for_selector("[data-report-pdf]")

    def reload(self):
        self.p.reload()
        self.p.wait_for_function("()=>!booting")

    def photo_url(self):
        return self.p.evaluate("state.run.records[0].photos[0].data")

    def new_inspection(self):
        self.p.locator("[data-act=new]").click()

    def back_to_start(self):
        # Прежний интерфейс читает историю при загрузке страницы, поэтому — с перезагрузкой.
        self.reload()
        self.p.locator("[data-act=reset]").click()

    def history_links(self):
        self.p.locator("details:has-text('Сохранённые тестовые отчёты') summary").click()
        return self.p.locator("a[href*='/history/']").count()


class AppDriver(Driver):
    def open(self):
        self.p.goto(f"{self.base}/app/{self.method}")
        self.p.wait_for_selector("[data-testid=start], [data-tab]")

    def start(self):
        p = self.p
        p.locator(f'[data-mode="{self.mode}"]').click()
        p.locator("#stand-unit").fill(f"QA {self.method} {self.mode}")
        self.shot("start")
        p.locator("[data-testid=start]").click()
        p.wait_for_selector("[data-tab]")

    def fill_editor(self):
        p, point = self.p, self.point
        p.locator("#photos-input").set_input_files(png_upload())
        p.wait_for_selector("[data-testid=editor-photos] img")
        p.locator("#fact").fill(FACT)
        p.locator("#zone").select_option(point["zone"])
        p.locator("#context").select_option(point["id"])
        self.shot("editor")
        p.locator("[data-testid=save-record]").click()
        p.wait_for_selector("[data-tab]")

    def add_observation(self):
        p, point = self.p, self.point
        if self.mode == "true":
            p.locator(f'[data-zone="{point["zone"]}"]').click()
            p.locator(f'[data-point="{point["id"]}"] [data-testid=answer-issue]').click()
        else:
            p.locator("[data-testid=add-record]").first.click()
        self.fill_editor()

    def answer_rest(self):
        p = self.p
        p.locator("[data-testid=to-review]").click()
        assert self.finish_disabled(), "завершение разрешено при пунктах без ответа"
        p.locator("[data-testid=back-walk]").click()
        p.locator("[data-tab=walk]").click()
        for zone in self.zones:
            p.locator(f'[data-zone="{zone}"]').click()
            p.wait_for_selector("[data-point]")
            p.eval_on_selector_all(
                "[data-point]:not(:has([data-testid=answer-issue][aria-pressed=true])) "
                "[data-testid=answer-good]:not([aria-pressed=true])",
                "(els) => els.forEach((e) => e.click())",
            )
            if zone == self.point["zone"]:
                self.shot("zone")
            p.locator("[data-testid=zone-back]").click()

    def review(self):
        p = self.p
        p.locator("[data-testid=to-review]").click()
        p.locator("[data-testid=classify]").click()
        p.locator("[data-review=level]").select_option("D1")
        p.locator("[data-review=confirm]").check()

    def finish_disabled(self):
        return self.p.locator("[data-testid=finish]").is_disabled()

    def calculate(self):
        self.p.locator("[data-testid=calculate]").click()
        self.p.wait_for_selector("[data-stand-score]")
        return self.p.locator("[data-stand-score] h2").inner_text().replace("\n", " ")

    def legacy_link(self):
        return self.p.locator("[data-legacy]").first

    def finish(self):
        self.p.locator("[data-testid=finish]").click()
        self.p.wait_for_selector("[data-report-pdf]")

    def reload(self):
        self.p.reload()
        self.p.wait_for_selector(
            "[data-report-pdf], [data-tab], [data-testid=start], [data-testid=finish]"
        )

    def photo_url(self):
        # Фото показывается в вычитке; в отчёте берём его из серверного состояния.
        state = self.ctx.request.get(f"{self.base}/api/{self.method}/state").json()
        return state["draft"]["run"]["records"][0]["photos"][0]["data"]

    def new_inspection(self):
        self.p.locator("[data-testid=new-inspection]").click()
        self.p.wait_for_selector("[data-testid=start]")

    def back_to_start(self):
        self.p.locator("[data-testid=reset]").click()
        self.p.wait_for_selector("[data-testid=start]")

    def history_links(self):
        self.p.locator("details:has-text('Сохранённые тестовые отчёты') summary").click()
        # История приходит отдельным запросом после старта проверки: за Worker она
        # появляется через 0,1-0,3 с, поэтому ждём ссылку, а не считаем мгновенно.
        with contextlib.suppress(PlaywrightTimeoutError):
            self.p.locator("a[href*='/history/']").first.wait_for(timeout=10000)
        return self.p.locator("a[href*='/history/']").count()


def run_combo(browser, args, driver_cls, method, mode, width, shots):
    tag = f"{args.ui}-{method}-{mode}-{width}"
    context = browser.new_context(
        viewport={"width": width, "height": 844 if width < 700 else 900},
        accept_downloads=True,
        locale="ru-RU",
    )
    errors, external = [], []
    try:
        reply = context.request.post(f"{args.url}/unlock", data={"access": args.access})
        assert reply.ok, "доступ к стенду не принят"
        page = context.new_page()
        page.set_default_timeout(15000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.on(
            "request",
            lambda r: (
                external.append(r.url)
                if r.url.startswith(("http:", "https:")) and not r.url.startswith(args.url)
                else None
            ),
        )
        d = driver_cls(page, context, args.url, method, mode, shots, tag)
        d.open()
        d.start()
        d.add_observation()
        if mode == "true":
            d.answer_rest()
        d.review()
        score = d.calculate()
        assert re.search(r"\d+(\.\d+)?%", score), score
        d.shot("review")
        # Тот же факт виден в старом интерфейсе (общая серверная проверка).
        with page.expect_popup() as popup:
            d.legacy_link().click()
        legacy = popup.value
        legacy.wait_for_url("**/legacy/**")
        legacy.wait_for_load_state("networkidle")
        legacy.wait_for_function("()=>window.DecimusWalk?.state.data?.run_id")
        old = legacy.evaluate("DecimusWalk.state.data")
        findings = [f for z in old["zones"] for f in z["recorded"]]
        assert len(findings) == 1 and findings[0]["text"].startswith("Синтетическое"), findings
        legacy.close()
        page.bring_to_front()
        d.reload()
        d.finish()
        d.shot("saved")
        report = context.request.get(f"{args.url}/api/{method}/report.pdf")
        assert report.status == 200 and report.body().startswith(b"%PDF")
        html = context.request.get(f"{args.url}/api/{method}/report.html")
        assert html.status == 200 and "<h1>" in html.text()
        original = context.request.get(args.url + d.photo_url())
        assert original.body() == PNG, "оригинал фото изменился"
        d.reload()
        page.wait_for_selector("[data-report-pdf]")
        d.new_inspection()
        # Готовый отчёт попадает в историю, когда начата следующая проверка.
        d.start()
        d.back_to_start()
        history = d.history_links()
        assert history >= 1, "история отчётов пуста"
        assert not errors, errors
        assert not external, external
        return {"tag": tag, "ok": True, "score": score, "pdf_bytes": len(report.body())}
    except Exception as e:
        with contextlib.suppress(Exception):  # снимок провала — вспомогательный
            page.screenshot(path=str(shots / f"{tag}-FAILED.png"), full_page=True)
        return {"tag": tag, "ok": False, "error": str(e)[:900], "page_errors": errors}
    finally:
        context.close()


def app_conflict(browser, args, shots):
    """Две вкладки одной проверки: запись из устаревшей вкладки отвергается (409)
    и показывает явный выбор версии; оба выбора работают."""
    context = browser.new_context(viewport={"width": 390, "height": 844}, locale="ru-RU")
    errors = []
    try:
        context.request.post(f"{args.url}/unlock", data={"access": args.access})
        a = context.new_page()
        a.set_default_timeout(15000)
        a.on("pageerror", lambda e: errors.append(str(e)))
        a.on("dialog", lambda d: d.accept())
        a.goto(f"{args.url}/app/current")
        a.locator("[data-testid=start]").click()
        a.wait_for_selector("[data-tab]")
        a.wait_for_function(
            "()=>document.querySelector('[data-testid=stand-status]').textContent.includes('сохранён')"
        )
        held = []
        a.route("**/api/current/draft", lambda route: held.append(route))
        a.locator("[data-tab=records]").click()  # правка в A: запрос удержан
        a.wait_for_timeout(600)
        assert held, "запрос черновика A не ушёл"
        b = context.new_page()
        b.set_default_timeout(15000)
        b.goto(f"{args.url}/app/current")
        b.wait_for_selector("[data-tab]")
        b.locator("[data-tab=important]").click()  # правка в B уходит на сервер первой
        b.wait_for_function(
            "()=>document.querySelector('[data-testid=stand-status]').textContent.includes('сохранён')"
        )
        held.pop().continue_()  # теперь A пишет по устаревшей ревизии
        a.wait_for_selector("[data-testid=conflict-local]")
        assert "другой вкладке" in a.locator("[data-testid=stand-status]").inner_text()
        a.screenshot(path=str(shots / "app-conflict-390.png"), full_page=True)
        a.unroute("**/api/current/draft")
        a.locator("[data-testid=conflict-server]").click()
        a.wait_for_selector("[data-testid=conflict-local]", state="detached")
        # Второй круг: оставить свой ввод.
        a.route("**/api/current/draft", lambda route: held.append(route))
        a.locator("[data-tab=walk]").click()
        a.wait_for_timeout(600)
        b.locator("[data-tab=records]").click()
        b.wait_for_function(
            "()=>document.querySelector('[data-testid=stand-status]').textContent.includes('сохранён')"
        )
        held.pop().continue_()
        a.wait_for_selector("[data-testid=conflict-local]")
        a.unroute("**/api/current/draft")
        a.locator("[data-testid=conflict-local]").click()
        a.wait_for_selector("[data-testid=conflict-local]", state="detached")
        a.wait_for_function(
            "()=>document.querySelector('[data-testid=stand-status]').textContent.includes('сохранён')"
        )
        assert not errors, errors
        return {"tag": "app-conflict-409", "ok": True}
    except Exception as e:
        return {
            "tag": "app-conflict-409",
            "ok": False,
            "error": str(e)[:900],
            "page_errors": errors,
        }
    finally:
        context.close()


def saved_status(page):
    page.wait_for_function(
        "()=>document.querySelector('[data-testid=stand-status]').textContent.includes('сохранён')"
    )


def app_offline_restore(browser, args, shots):
    """Непереданный ввод переживает обновление страницы и сбой сети, затем доходит до сервера."""
    context = browser.new_context(viewport={"width": 390, "height": 844}, locale="ru-RU")
    errors = []
    try:
        context.request.post(f"{args.url}/unlock", data={"access": args.access})
        page = context.new_page()
        page.set_default_timeout(15000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{args.url}/app/current")
        page.locator("[data-testid=start]").click()
        page.wait_for_selector("[data-tab]")
        saved_status(page)
        page.route("**/api/current/draft", lambda route: route.abort())
        page.locator("[data-testid=add-record]").first.click()
        page.locator("#fact").fill("Ввод без сети")
        page.wait_for_function(
            "()=>!document.querySelector('[data-testid=stand-status]').textContent.includes('сохранён')"
        )
        page.reload()
        page.wait_for_selector("#fact")
        assert page.locator("#fact").input_value() == "Ввод без сети"
        page.unroute("**/api/current/draft")
        page.locator("#fact").fill("Ввод без сети, дополнено")
        saved_status(page)
        state = context.request.get(f"{args.url}/api/current/state").json()
        assert state["draft"]["draft"]["text"] == "Ввод без сети, дополнено"
        assert not errors, errors
        return {"tag": "app-offline-restore", "ok": True}
    except Exception as e:
        return {
            "tag": "app-offline-restore",
            "ok": False,
            "error": str(e)[:900],
            "page_errors": errors,
        }
    finally:
        context.close()


def app_focus_refresh(browser, args, shots):
    """Правка из другого интерфейса подхватывается при возврате фокуса (как после старой версии)."""
    context = browser.new_context(viewport={"width": 390, "height": 844}, locale="ru-RU")
    try:
        context.request.post(f"{args.url}/unlock", data={"access": args.access})
        page = context.new_page()
        page.set_default_timeout(15000)
        page.goto(f"{args.url}/app/current")
        page.locator("[data-testid=start]").click()
        page.wait_for_selector("[data-tab]")
        saved_status(page)
        saved = context.request.get(f"{args.url}/api/current/state").json()
        draft = saved["draft"]
        draft["run"]["meta"]["unit"] = "Из другого интерфейса"
        body = {
            "run_id": saved["run_id"],
            "revision": saved["revision"],
            "digest": saved["actual_digest"],
            "state": draft,
        }
        reply = context.request.post(
            f"{args.url}/api/current/draft", data=body, headers={"X-Stand-Request": "1"}
        )
        assert reply.ok, reply.text()
        page.evaluate("window.dispatchEvent(new Event('focus'))")
        page.wait_for_function(
            "()=>document.querySelector('header:has([data-testid=stand-status])')"
            ".innerText.includes('Из другого интерфейса')"
        )
        return {"tag": "app-focus-refresh", "ok": True}
    except Exception as e:
        return {"tag": "app-focus-refresh", "ok": False, "error": str(e)[:900]}
    finally:
        context.close()


def app_language(browser, args, shots):
    """Язык — параметр: ?lang=en переводит интерфейс без перезагрузки словаря сервера."""
    context = browser.new_context(viewport={"width": 390, "height": 844})
    try:
        context.request.post(f"{args.url}/unlock", data={"access": args.access})
        page = context.new_page()
        page.set_default_timeout(15000)
        page.goto(f"{args.url}/app/current?lang=en")
        page.wait_for_selector("[data-testid=start]")
        assert "Start inspection" in page.inner_text("body")
        assert "Follow the checklist" in page.inner_text("body")
        page.screenshot(path=str(shots / "app-lang-en-390.png"), full_page=True)
        page.get_by_role("button", name="RU").click()
        assert "Начать проверку" in page.inner_text("body")
        return {"tag": "app-language", "ok": True}
    except Exception as e:
        return {"tag": "app-language", "ok": False, "error": str(e)[:900]}
    finally:
        context.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", default="http://127.0.0.1:8278")
    ap.add_argument("--ui", choices=("app", "legacy"), required=True)
    ap.add_argument("--access-env", default="STAND_VERIFY_ACCESS", help="переменная с доступом")
    ap.add_argument("--shots", type=Path, required=True)
    ap.add_argument("--widths", type=int, nargs="*", default=list(WIDTHS))
    ap.add_argument("--only-method", choices=METHODS)
    args = ap.parse_args()
    args.access = os.environ[args.access_env]
    args.shots.mkdir(parents=True, exist_ok=True)
    driver_cls = AppDriver if args.ui == "app" else LegacyDriver
    results = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chromium_executable(), headless=True)
        for width in args.widths:
            for method in METHODS:
                if args.only_method and method != args.only_method:
                    continue
                for mode in MODES:
                    results.append(
                        run_combo(browser, args, driver_cls, method, mode, width, args.shots)
                    )
                    print("PASS" if results[-1]["ok"] else "FAIL", results[-1], flush=True)
        if args.ui == "app":
            for check in (app_conflict, app_offline_restore, app_focus_refresh, app_language):
                results.append(check(browser, args, args.shots))
                print("PASS" if results[-1]["ok"] else "FAIL", results[-1], flush=True)
        browser.close()
    (args.shots / f"verification-{args.ui}.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2)
    )
    failed = [r for r in results if not r["ok"]]
    print(f"{len(results) - len(failed)}/{len(results)} scenarios passed")
    return bool(failed)


if __name__ == "__main__":
    raise SystemExit(main())
