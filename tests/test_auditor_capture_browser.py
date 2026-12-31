"""Built React input + real signed Flask/domain endpoints; synthetic identity/model only."""

# ruff: noqa: F811
from __future__ import annotations

import json
import mimetypes
import time
from urllib.parse import urlsplit

import pytest
from conftest import ROOT, chromium_executable
from playwright.sync_api import expect, sync_playwright
from test_walk_level import model  # noqa: F401
from test_web_walk import подписать
from test_web_walk_app import АУДИТОР, _клиент, база  # noqa: F401
from test_web_walk_write import JPEG

from src.domain import get_state, start_inspection

BASE = "/tg/walk/visual/app/"
DIST = ROOT / "apps/auditor/dist-mini"


@pytest.mark.parametrize(
    "class_failure,server_committed,reuse_existing",
    [(False, True, False), (True, True, False), (False, False, False), (False, True, True)],
)
def test_react_capture_retains_photo_and_reconciles_lost_save_ack(
    база, monkeypatch, model, tmp_path, class_failure, server_committed, reuse_existing
):
    assert (DIST / "index.html").exists(), "Build dist-mini before this browser contract"
    run = start_inspection(
        АУДИТОР,
        unit="Synthetic-1",
        kind="planned",
        report_lang="ru",
        ui_lang="ru",
        speech_lang="ru",
    )
    from src.web import model_availability

    monkeypatch.setattr(
        model_availability,
        "for_walk",
        lambda *args: {"available": True, "photo": True, "voice": True},
    )
    client = _клиент(monkeypatch)
    init = подписать(АУДИТОР)
    reused_ref = None
    if reuse_existing:
        from src.domain.info import set_info

        response = client.post(
            "/tg/walk/photo",
            data=JPEG,
            content_type="image/jpeg",
            headers={"X-Telegram-Init-Data": init, "X-Walk-Run-Id": run.run_id},
        )
        assert response.status_code == 201, response.text
        reused_ref = response.json["ref"]
        set_info(АУДИТОР, "INF01", "Synthetic current inspection photo", photos=[reused_ref])
    seen = []
    finding_requests = []
    lost = {"once": False}
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=chromium_executable(p.chromium.executable_path),
            headless=True,
            args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"],
        )
        page = browser.new_page(viewport={"width": 390, "height": 844})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        def bridge(route):
            request = route.request
            path = urlsplit(request.url).path
            if path.startswith(BASE):
                relative = path.removeprefix(BASE)
                asset = DIST / relative if relative.startswith("assets/") else DIST / "index.html"
                route.fulfill(
                    status=200,
                    body=asset.read_bytes(),
                    content_type=mimetypes.guess_type(asset.name)[0] or "text/html",
                )
                return
            seen.append(path)
            finding_write = path == "/tg/walk/finding" and request.post_data_json.get("op") == "add"
            if finding_write:
                finding_requests.append(request.post_data_json)
            if path == "/tg/walk/transcribe":
                route.fulfill(json={"text": "Synthetic transcript"})
                return
            if path == "/tg/walk/level" and class_failure:
                route.fulfill(status=503, json={"message": "Synthetic class service unavailable"})
                return
            if path == "/tg/walk/suggest":
                body = request.post_data_json
                ref = body["photos"][0]
                route.fulfill(
                    json={
                        "via": "model",
                        "question": None,
                        "candidates": [
                            {
                                "code": "CLN05",
                                "level": "D2",
                                "zone": "hot_kitchen",
                                "wording": "Synthetic observed surface condition",
                                "confidence": 0.9,
                                "reading_c": None,
                                "frame_indices": [0],
                                "frame_refs": [ref],
                                "flags": [],
                                "resolution": {
                                    "zone": "hot_kitchen",
                                    "source": "model",
                                    "options": ["hot_kitchen"],
                                },
                            }
                        ],
                    }
                )
                return
            if finding_write and not server_committed and not lost["once"]:
                lost["once"] = True
                route.fulfill(status=503, json={"message": "Synthetic request not received"})
                return
            response = client.open(
                path + ("?" + urlsplit(request.url).query if urlsplit(request.url).query else ""),
                method=request.method,
                data=request.post_data_buffer,
                headers={
                    "X-Telegram-Init-Data": init,
                    "Content-Type": request.headers.get("content-type", "application/json"),
                    "X-Walk-Run-Id": request.headers.get("x-walk-run-id", run.run_id),
                },
            )
            if finding_write and not lost["once"]:
                assert response.status_code == 200, response.get_json()
                lost["once"] = True
                route.fulfill(status=503, json={"message": "Synthetic acknowledgement lost"})
                return
            route.fulfill(
                status=response.status_code, body=response.data, content_type=response.content_type
            )

        page.route("https://capture.test/**", bridge)
        page.add_init_script(
            "window.DecimusWalk={tg:{initData:"
            + json.dumps(init)
            + "},state:{data:{lang:'ru',app:{me:4242}}},app:{}};"
        )
        page.goto("https://capture.test" + BASE + "current/capture?lang=ru")
        expected_words = "Synthetic human observation, 5 cm"
        page.locator("#capture-facts").fill(expected_words)
        if not class_failure and server_committed:
            page.get_by_role("button", name="Надиктовать", exact=True).click()
            stop = page.get_by_role("button", name="Остановить запись", exact=True)
            expect(stop).to_be_enabled()
            page.locator("#capture-facts").fill("Synthetic edited human facts")
            time.sleep(1.2)  # Encoded synthetic audio, never the machine's microphone.
            stop.click()
            expected_words = "Synthetic edited human facts\nSynthetic transcript"
            expect(page.locator("#capture-facts")).to_have_value(expected_words)
        if reuse_existing:
            page.get_by_text("Уже снятые фото этой проверки", exact=True).click()
            page.get_by_role("button", name="Прикрепить фото 1", exact=True).click()
            assert "/tg/walk/photo" not in seen, "Reusing a saved photo must not upload it again"
        else:
            page.locator("input[type=file]").last.set_input_files(
                {"name": "evidence.jpg", "mimeType": "image/jpeg", "buffer": JPEG}
            )
        page.get_by_text("Загружено", exact=True).wait_for()
        assert "/tg/walk/suggest" not in seen and "/tg/walk/level" not in seen
        page.reload()
        page.locator("#capture-facts").wait_for()
        assert page.locator("#capture-facts").input_value() == expected_words
        page.get_by_text("Загружено", exact=True).wait_for()
        page.get_by_role("button", name="Разобрать с ИИ", exact=True).click()
        page.get_by_role("button", name="Выбрать ·", exact=False).click()
        assert "/tg/walk/level" not in seen
        save = page.get_by_role("button", name="Сохранить запись", exact=True)
        assert save.is_disabled()
        page.get_by_label("Подтверждаю выбранные фотографии", exact=True).check()
        page.get_by_role("button", name="Проверить класс по фактам", exact=True).click()
        if class_failure:
            if not page.get_by_role("button", name="D1", exact=True).is_visible():
                page.get_by_role("button", name="Определить класс вручную", exact=True).click()
            page.get_by_role("button", name="D1", exact=True).click()
        else:
            page.get_by_role("button", name="Подтвердить D1", exact=True).wait_for()
            assert save.is_disabled()
            page.get_by_role("button", name="Подтвердить D1", exact=True).click()
        page.screenshot(path=str(tmp_path / "capture-390.png"))
        assert save.is_enabled()
        save.click()
        pending = page.get_by_role("button", name="Отправить ожидающие записи", exact=True)
        pending.wait_for()
        page.wait_for_function("""()=>document.querySelectorAll('input:disabled').length>0""")
        expect(pending).to_be_enabled()
        assert len(get_state(АУДИТОР).findings) == (1 if server_committed else 0)
        pending.click()
        page.get_by_role("status").filter(
            has_text="Запись сохранена в текущей проверке."
        ).wait_for()
        findings = get_state(АУДИТОР).findings
        assert len(findings) == 1 and findings[0].code == "CLN05" and findings[0].level == "D1"
        assert findings[0].words == expected_words
        if reuse_existing:
            assert findings[0].photos == [reused_ref]
        assert findings[0].photos and len(finding_requests) == 2
        assert len({body["request_id"] for body in finding_requests}) == 1
        assert len(model[0]) == (0 if class_failure else 1)
        page.set_viewport_size({"width": 1280, "height": 900})
        page.screenshot(path=str(tmp_path / "capture-1280.png"))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert errors == []
        if reuse_existing:
            monkeypatch.setattr(
                model_availability,
                "for_walk",
                lambda *args: {
                    "available": False,
                    "photo": False,
                    "voice": False,
                    "label": "Synthetic model unavailable",
                },
            )
            page.reload()
            expect(page.get_by_role("button", name="Разобрать с ИИ", exact=True)).to_be_disabled()
            expect(page.get_by_role("button", name="Надиктовать", exact=True)).to_be_disabled()
            expect(page.get_by_text("Synthetic model unavailable", exact=True)).to_be_visible()
        browser.close()
