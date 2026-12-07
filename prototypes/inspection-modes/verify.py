"""Полный пользовательский прогон автономного прототипа в Chrome for Testing.

Не запускает сервер и не обращается к production или модели. По умолчанию открывает
HTML как файл; --url позволяет проверить тот же файл на изолированном стенде.
"""

from __future__ import annotations

# ruff: noqa: S101 — standalone browser verification uses assertions.
import argparse
import base64
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
from conftest import chromium_executable  # noqa: E402

CASES = []
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)


def case(fn):
    CASES.append(fn)
    return fn


def click(p, action, identity=None):
    suffix = f'[data-id="{identity}"]' if identity is not None else ""
    p.locator(f'[data-act="{action}"]{suffix}:visible').first.click()


def example(p, name):
    if p.viewport_size["width"] <= 740:
        click(p, "lab")
        p.locator(f'#layers [data-act="example"][data-id="{name}"]').click()
    else:
        click(p, "example", name)


def start(p, mode="normal"):
    click(p, "choose-mode", mode)
    click(p, "start")


def key(p, value):
    if p.viewport_size["width"] <= 740:
        click(p, "lab")
        p.locator("#mobile-key").select_option(value)
        click(p, "close")
    else:
        p.locator("#key-state").select_option(value)


def count(p):
    return int(p.locator("#ai-count").inner_text())


def add(p, text="Уплотнитель двери холодильного стола порван.", context=None, actual=False):
    click(p, "add")
    p.locator("#fact").fill(text)
    if context:
        p.locator("#context").select_option(context)
    if actual:
        p.locator("#photos-input").set_input_files(
            {"name": "confirmation.png", "mimeType": "image/png", "buffer": PNG}
        )
        p.wait_for_selector("#layers .photos img")
    else:
        click(p, "sample-photo")
    click(p, "save-record")
    p.wait_for_function("() => document.querySelector('#layers').childElementCount === 0")


def analyse(p):
    click(p, "analyse")
    p.wait_for_function("() => !busy")
    assert p.locator("[data-review=confirm]").count() > 0


def confirm_all(p):
    while p.locator("[data-review=confirm]:not(:checked)").count():
        identity = p.locator("[data-review=confirm]:not(:checked)").first.get_attribute("data-id")
        p.locator(f'[data-review=confirm][data-id="{identity}"]').check()


def answer_visible(p):
    for identity in p.locator("[data-point]").evaluate_all(
        "(rows) => rows.map(r => r.dataset.point)"
    ):
        row = p.locator(f'[data-point="{identity}"]')
        if not row.locator(".answer.selected").count():
            row.locator("[data-act=answer-good]").click()


@case
def two_modes_only(p, out):
    assert p.locator(".mode-card").count() == 2
    assert "Старый вариант" not in p.locator("#app").inner_text()
    assert "Normal" in p.locator("[data-act=start]").inner_text()
    click(p, "choose-mode", "true")
    assert "True Inspection" in p.locator("[data-act=start]").inner_text()
    p.reload()
    assert "True Inspection" in p.locator("[data-act=start]").inner_text()
    p.screenshot(path=str(out / "start-desktop.png"), full_page=True)


@case
def validation_and_real_photo_without_ai(p, out):
    start(p)
    click(p, "add")
    click(p, "save-record")
    assert "Опишите" in p.locator("[role=alert]").inner_text()
    p.locator("#fact").fill("Уплотнитель повреждён.")
    click(p, "save-record")
    assert "фотографию" in p.locator("[role=alert]").inner_text()
    p.locator("#photos-input").set_input_files(
        {"name": "evidence.png", "mimeType": "image/png", "buffer": PNG}
    )
    p.wait_for_selector("#layers .photos img")
    assert p.locator("#layers .photos img").get_attribute("src").startswith("data:image/jpeg")
    click(p, "save-record")
    click(p, "tab", "records")
    assert p.locator("[data-record]").count() == 1
    assert count(p) == 0


@case
def draft_photo_and_fact_survive_reload(p, out):
    start(p)
    click(p, "add")
    p.locator("#fact").fill("Черновик с фактурой")
    click(p, "sample-photo")
    p.reload()
    assert p.locator("#fact").input_value() == "Черновик с фактурой"
    assert p.locator("#layers .photos img").count() == 1
    click(p, "save-record")
    p.reload()
    click(p, "tab", "records")
    assert "Черновик с фактурой" in p.locator("[data-record]").inner_text()
    assert count(p) == 0


@case
def normal_critical_navigation_and_answers(p, out):
    example(p, "normal")
    click(p, "review")
    assert p.locator("[data-act=finish]").is_disabled()
    assert "Не проверено пунктов" in p.locator("#app").inner_text()
    click(p, "missing")
    assert p.locator("[data-point]").count() == 12
    answer_visible(p)
    assert p.locator(".tab.critical .badge").inner_text() == "0"
    assert count(p) == 0
    click(p, "review")
    assert "Не проверено пунктов" not in p.locator("#app").inner_text()


@case
def normal_full_review_save_export_and_restore(p, out):
    example(p, "review")
    click(p, "back-walk")
    p.locator("#fridge-temp").fill("3.5")
    p.locator("#oven-temp").fill("280")
    p.locator("#oven-temp").press("Tab")
    click(p, "review")
    assert count(p) == 0
    assert p.locator("[data-act=finish]").is_disabled()
    analyse(p)
    assert count(p) == 1
    assert p.locator("[data-record]").count() == 2
    assert p.locator("[data-act=finish]").is_disabled()
    confirm_all(p)
    assert not p.locator("[data-act=finish]").is_disabled()
    p.screenshot(path=str(out / "review-desktop.png"), full_page=True)
    click(p, "finish")
    assert "Проверка сохранена" in p.locator("#app").inner_text()
    p.reload()
    assert "Проверка сохранена" in p.locator("#app").inner_text()
    click(p, "review-saved")
    p.locator("[data-saved-answers] summary").click()
    assert "Холодильное оборудование" in p.locator("[data-saved-answers]").inner_text()
    assert "3.5" in p.locator("#layers").inner_text()
    assert p.locator("#layers [data-act=edit]").count() == 0
    assert p.locator("#layers [data-act=delete-record]").count() == 0
    click(p, "close")
    with p.expect_download() as download:
        click(p, "export")
    path = out / "exported-example.html"
    download.value.save_as(path)
    text = path.read_text()
    assert "Демонстрационный отчёт" in text and "data:image/svg+xml" in text
    assert "Уплотнитель" in text
    assert "Ответы по пунктам" in text and "3.5" in text and "280" in text
    click(p, "new")
    assert p.locator(".mode-card").count() == 2


@case
def classification_edit_requires_reconfirmation(p, out):
    example(p, "review")
    analyse(p)
    confirm_all(p)
    record = p.locator("[data-record]").first.get_attribute("data-record")
    p.locator(f'[data-review=level][data-id="{record}"]').select_option("D3")
    assert not p.locator(f'[data-review=confirm][data-id="{record}"]').is_checked()
    assert p.locator("[data-act=finish]").is_disabled()
    confirm_all(p)
    p.reload()
    assert p.locator(f'[data-review=level][data-id="{record}"]').input_value() == "D3"
    assert not p.locator("[data-act=finish]").is_disabled()


@case
def unchanged_edit_keeps_review_but_changed_fact_invalidates(p, out):
    example(p, "review")
    analyse(p)
    confirm_all(p)
    identity = p.locator("[data-record]").first.get_attribute("data-record")
    click(p, "edit", identity)
    click(p, "save-record")
    assert p.locator(f'[data-review=confirm][data-id="{identity}"]').is_checked()
    click(p, "edit", identity)
    p.locator("#fact").fill("Другой подтверждённый факт о вывеске.")
    click(p, "save-record")
    assert p.locator(f'[data-record="{identity}"] [data-review=confirm]').count() == 0
    assert p.locator("[data-act=finish]").is_disabled()
    assert "1 замечаний ждут разбора" in p.locator("#app").inner_text()
    analyse(p)
    assert not p.locator(f'[data-review=confirm][data-id="{identity}"]').is_checked()


@case
def true_mode_complete_all_points(p, out):
    start(p, "true")
    for zone in [
        "facade",
        "dining",
        "hot_kitchen",
        "fridge",
        "cold_kitchen",
        "dishwashing",
        "staff",
    ]:
        click(p, "zone", zone)
        if zone == "facade":
            p.locator('[data-point="PREVIEW01"] [data-act=add]').click()
            assert p.locator("#context").input_value() == "PREVIEW01"
            p.locator("#fact").fill("Не горит буква вывески.")
            click(p, "sample-photo")
            click(p, "save-record")
        answer_visible(p)
        click(p, "zone-back")
    assert count(p) == 0
    assert "16 из 16" in p.locator("#app").inner_text()
    click(p, "review")
    analyse(p)
    confirm_all(p)
    click(p, "finish")
    assert "True Inspection" in p.locator("#app").inner_text()
    assert "Проверка сохранена" in p.locator("#app").inner_text()


@case
def not_applicable_requires_reason_and_persists(p, out):
    start(p, "true")
    click(p, "zone", "facade")
    click(p, "answer-na", "PREVIEW01")
    click(p, "save-na")
    assert "Укажите причину" in p.locator("[role=alert]").inner_text()
    p.locator("#na-reason").fill("Нет отдельно установленной вывески.")
    click(p, "save-na")
    p.reload()
    assert "Нет отдельно установленной вывески." in p.locator("[data-point=PREVIEW01]").inner_text()
    assert count(p) == 0


@case
def no_key_blocks_ai_and_connect_preserves_draft(p, out):
    key(p, "none")
    start(p)
    click(p, "add")
    p.locator("#fact").fill("Фактура до подключения")
    click(p, "sample-photo")
    assert p.locator("[data-ai=voice]").is_disabled()
    assert p.locator("[data-ai=translate]").is_disabled()
    p.locator("#layers [data-act=keys]").click()
    click(p, "close")
    assert p.locator("#fact").input_value() == "Фактура до подключения"
    p.locator("#layers [data-act=keys]").click()
    click(p, "connect-demo")
    assert p.locator("#fact").input_value() == "Фактура до подключения"
    assert p.locator("#layers .photos img").count() == 1
    assert not p.locator("[data-ai=voice]").is_disabled()
    assert count(p) == 0


@case
def rejected_key_never_switches_to_hq(p, out):
    example(p, "review")
    key(p, "rejected")
    assert p.locator("[data-ai=analyse]").is_disabled()
    assert "Переключения на ключ УК нет" in p.locator("#billing").inner_text()
    assert count(p) == 0
    key(p, "own")
    analyse(p)
    assert "Счёт партнёра" in p.locator("#ai-log").inner_text()
    assert "Оплата УК" not in p.locator("#ai-log").inner_text()


@case
def pilot_uses_hq_only_when_explicitly_selected(p, out):
    key(p, "pilot")
    example(p, "review")
    analyse(p)
    assert "Оплата УК" in p.locator("#ai-log").inner_text()
    key(p, "own")
    click(p, "analyse")
    p.wait_for_function("() => !busy")
    assert count(p) == 2
    assert "Счёт партнёра" in p.locator("#ai-log li").first.inner_text()


@case
def connection_loss_during_analysis_keeps_facts(p, out):
    example(p, "review")
    click(p, "analyse")
    key(p, "rejected")
    p.wait_for_function("() => !busy")
    p.wait_for_timeout(800)
    assert count(p) == 0
    assert p.locator("[data-record]").count() == 2
    assert p.locator("[data-review=confirm]").count() == 0
    key(p, "own")
    analyse(p)
    assert count(p) == 1


@case
def voice_and_translation_are_explicit_ai_actions(p, out):
    start(p)
    click(p, "add")
    click(p, "voice")
    p.wait_for_function("() => !busy")
    assert "Уплотнитель" in p.locator("#fact").input_value()
    assert count(p) == 1
    click(p, "translate")
    p.wait_for_function("() => !busy")
    assert "refrigerator" in p.locator("#fact").input_value()
    assert count(p) == 2
    assert p.locator("#layers [data-act=save-record]").count() == 1


@case
def measurements_do_not_call_ai_and_survive_reload(p, out):
    start(p)
    p.locator("#fridge-temp").fill("3.5")
    p.locator("#oven-temp").fill("280")
    p.locator("#oven-temp").press("Tab")
    p.reload()
    assert p.locator("#fridge-temp").input_value() == "3.5"
    assert p.locator("#oven-temp").input_value() == "280"
    assert count(p) == 0


@case
def duplicate_point_delete_leaves_other_issue_linked(p, out):
    start(p)
    add(p, "Первый дефект оборудования", "PREVIEW08")
    add(p, "Второй дефект оборудования", "PREVIEW08")
    click(p, "tab", "records")
    identities = p.locator("[data-record]").evaluate_all("(rows)=>rows.map(r=>r.dataset.record)")
    click(p, "delete-record", identities[-1])
    click(p, "tab", "important")
    assert "Первый дефект" in p.locator("[data-point=PREVIEW08]").inner_text()
    assert p.locator("[data-point=PREVIEW08] .answer.selected").count() == 1
    click(p, "tab", "records")
    click(p, "delete-record", identities[0])
    click(p, "tab", "important")
    assert p.locator("[data-point=PREVIEW08] .answer.selected").count() == 0


@case
def photo_limit_removal_and_validation(p, out):
    start(p)
    click(p, "add")
    p.locator("#fact").fill("Подтверждённый факт")
    for _ in range(6):
        click(p, "sample-photo")
    click(p, "sample-photo")
    assert "до шести" in p.locator("[role=alert]").inner_text()
    assert p.locator("#layers .photos img").count() == 6
    for _ in range(6):
        p.locator("[data-act=drop-photo]").first.click()
    click(p, "save-record")
    assert "фотографию" in p.locator("[role=alert]").inner_text()


@case
def untrusted_fact_is_rendered_as_text(p, out):
    start(p)
    attack = '<img src=x onerror="window.injected=1"> Видимый факт'
    add(p, attack)
    click(p, "tab", "records")
    assert attack in p.locator("[data-record] .text").inner_text()
    assert p.locator("[data-record] .text img").count() == 0
    assert p.evaluate("window.injected || 0") == 0


@case
def quota_failure_does_not_claim_saved(p, out):
    example(p, "review")
    analyse(p)
    confirm_all(p)
    p.evaluate("""() => {
      window.originalSet=Storage.prototype.setItem;
      Storage.prototype.setItem=function(){
        throw new DOMException('Full','QuotaExceededError');
      };
    }""")
    click(p, "finish")
    assert "Браузер не сохранил" in p.locator("[role=alert]").inner_text()
    assert "Проверка сохранена" not in p.locator("#app").inner_text()
    assert p.locator("[data-act=export]").count() == 1
    p.evaluate("() => {Storage.prototype.setItem=window.originalSet}")


@case
def keyboard_cancel_and_focus(p, out):
    start(p)
    click(p, "add")
    p.locator("#fact").fill("Незавершённая запись")
    p.reject_next_dialog = True
    p.keyboard.press("Escape")
    assert p.locator("#fact").input_value() == "Незавершённая запись"
    p.keyboard.press("Escape")
    assert p.locator("#layers [role=dialog]").count() == 0
    click(p, "add")
    p.locator("[data-act=save-record]").focus()
    p.keyboard.press("Tab")
    assert p.locator("#layers [data-act=close]").evaluate("(n)=>n===document.activeElement")


@case
def mobile_360_and_390_both_modes(p, out):
    for width in [360, 390]:
        p.set_viewport_size({"width": width, "height": 844})
        example(p, "true")
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        p.screenshot(path=str(out / f"true-{width}.png"), full_page=True)
        click(p, "zone", "fridge")
        p.locator("[data-point=PREVIEW08] [data-act=add]").click()
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        p.locator("#fact").fill("Фактура на телефоне")
        click(p, "sample-photo")
        p.screenshot(path=str(out / f"entry-{width}.png"), full_page=True)
        click(p, "save-record")
        example(p, "review")
        analyse(p)
        confirm_all(p)
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        p.screenshot(path=str(out / f"review-{width}.png"), full_page=True)
        click(p, "finish")
        assert "Проверка сохранена" in p.locator("#app").inner_text()


@case
def ai_proposal_does_not_answer_a_point_before_confirmation(p, out):
    start(p)
    add(p, "Уплотнитель двери холодильного стола порван.")
    click(p, "review")
    assert p.locator(".tab.critical .badge").inner_text() == "12"
    analyse(p)
    assert p.locator(".tab.critical .badge").inner_text() == "12"
    assert "Холодильное оборудование" in p.locator("[data-record] .chip").first.inner_text()
    confirm_all(p)
    assert p.locator(".tab.critical .badge").inner_text() == "11"


@case
def correcting_item_updates_proposed_zone_and_reopens_previous_point(p, out):
    example(p, "review")
    analyse(p)
    first = p.locator("[data-record]").first.get_attribute("data-record")
    p.locator(f'[data-review=item][data-id="{first}"]').select_option("PREVIEW03")
    assert "Зона: Гостевой зал" in p.locator(f'[data-record="{first}"] .review-box').inner_text()
    assert p.locator(".tab.critical .badge").inner_text() == "1"


@case
def photo_viewer_and_reset_clear_only_demo_data(p, out):
    start(p)
    add(p)
    click(p, "tab", "records")
    p.locator("[data-act=photo]").first.click()
    assert p.locator("#layers img").count() == 1
    click(p, "close")
    assert p.locator("[data-record]").count() == 1
    click(p, "reset")
    assert p.locator(".mode-card").count() == 2
    assert count(p) == 0
    p.reload()
    assert p.locator(".mode-card").count() == 2


@case
def disconnect_and_reconnect_from_space_settings(p, out):
    start(p)
    click(p, "keys")
    assert "••••4821" in p.locator("#layers").inner_text()
    click(p, "disconnect-demo")
    assert "Нужен ключ OpenAI" in p.locator("#layers").inner_text()
    click(p, "connect-demo")
    assert "Свой ключ подключён" in p.locator("#app").inner_text()
    assert count(p) == 0


@case
def invalid_file_and_empty_translation_have_clear_errors(p, out):
    start(p)
    click(p, "add")
    click(p, "translate")
    assert "Сначала добавьте текст" in p.locator("[role=alert]").inner_text()
    assert count(p) == 0
    p.locator("#photos-input").set_input_files(
        {"name": "wrong.txt", "mimeType": "text/plain", "buffer": b"not an image"}
    )
    assert "Выберите изображения" in p.locator("[role=alert]").inner_text()
    assert p.locator("#layers .photos img").count() == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=(Path(__file__).parent / "index.html").as_uri())
    ap.add_argument("--evidence", type=Path, required=True)
    ap.add_argument("--only", nargs="*")
    args = ap.parse_args()
    args.evidence.mkdir(parents=True, exist_ok=True)
    results = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chromium_executable(), headless=True)
        for test in CASES:
            if args.only and test.__name__ not in args.only:
                continue
            context = browser.new_context(
                viewport={"width": 1440, "height": 1080},
                accept_downloads=True,
                locale="ru-RU",
                reduced_motion="reduce",
            )
            page = context.new_page()
            page.set_default_timeout(6000)
            errors = []
            external = []
            page.on("pageerror", lambda e, target=errors: target.append(str(e)))

            def on_dialog(d, active_page=page):
                reject = getattr(active_page, "reject_next_dialog", False)
                active_page.reject_next_dialog = False
                d.dismiss() if reject else d.accept()

            page.on("dialog", on_dialog)
            page.on(
                "request",
                lambda r, requests=external: (
                    requests.append(r.url)
                    if r.url.startswith(("http:", "https:"))
                    and not r.url.startswith(args.url.rstrip("/"))
                    else None
                ),
            )
            try:
                page.goto(args.url, wait_until="load")
                test(page, args.evidence)
                assert not errors, errors
                assert not external, external
                results.append({"name": test.__name__, "ok": True})
                print("PASS", test.__name__, flush=True)
            except Exception as e:
                page.screenshot(
                    path=str(args.evidence / (test.__name__ + "-failed.png")), full_page=True
                )
                results.append(
                    {
                        "name": test.__name__,
                        "ok": False,
                        "error": str(e)[:1400],
                        "page_errors": errors,
                    }
                )
                print("FAIL", test.__name__, str(e)[:500], flush=True)
            finally:
                context.close()
        browser.close()
    report = args.evidence / "verification.json"
    report.write_text(json.dumps(results, ensure_ascii=False, indent=2))
    failed = [x for x in results if not x["ok"]]
    print(f"{len(results) - len(failed)}/{len(results)} scenarios passed; {report}")
    return bool(failed)


if __name__ == "__main__":
    raise SystemExit(main())
