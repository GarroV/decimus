"""Actual candidate app saves and finalizes while a synthetic provider remains blocked."""

import argparse
import io
import json
from pathlib import Path
from urllib.request import urlopen

from PIL import Image
from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser()
parser.add_argument("--base", required=True)
parser.add_argument("--chrome", required=True)
parser.add_argument("--out", type=Path, required=True)
parser.add_argument("--resume-pending", action="store_true")
args = parser.parse_args()
args.out.mkdir(parents=True, exist_ok=True)
sdk = urlopen(args.base + "/fixture-sdk.js").read().decode()  # noqa: S310 — task stand
photo = io.BytesIO()
Image.new("RGB", (100, 80), (80, 120, 140)).save(photo, "JPEG")
with sync_playwright() as p:
    control = p.request.new_context()
    assert control.post(args.base + "/fixture-control", data={"ai_mode": "hang"}).ok
    control.dispose()
    # SW lifecycle has its own receipt; bypass it here to test this exact candidate shell.
    context = p.chromium.launch_persistent_context(
        str(args.out / "hanging-profile"),
        executable_path=args.chrome,
        headless=True,
        service_workers="block",
        viewport={"width": 390, "height": 844},
    )
    context.add_init_script(sdk)
    context.set_default_timeout(20000)
    page = context.pages[0]
    page.goto(args.base + "/tg/walk/visual/app/current/capture?lang=en")
    page.locator("#capture-facts").wait_for()
    headers = page.evaluate('()=>({"X-Telegram-Init-Data":window.DecimusWalk.tg.initData})')

    def api(path, body):
        response = context.request.post(args.base + "/tg/walk/" + path, headers=headers, data=body)
        assert response.ok, (response.status, response.text())
        return response.json()

    context.request.post(args.base + "/fixture-control", data={"ai_mode": "hang"})
    try:
        if not args.resume_pending:
            page.locator('input[type="file"]').nth(1).set_input_files(
                {"name": "hanging.jpg", "mimeType": "image/jpeg", "buffer": photo.getvalue()}
            )
            page.locator("#capture-facts").fill("Written human facts while optional AI waits")
            point = page.locator("#capture-point option").evaluate_all(
                "rows=>rows.find(r=>r.textContent.includes('CLN05')&&r.value.includes('hot_kitchen')).value"
            )
            page.locator("#capture-point").select_option(point)
            page.locator("#capture-text").fill("Human finding preserved while model is stalled")
            group = page.get_by_role("group", name="Which photos support this finding?")
            group.get_by_role("checkbox").nth(0).check()
            group.get_by_role("checkbox").nth(1).check()
            page.get_by_role("button", name="D1", exact=True).click()
            page.get_by_role("button", name="Save finding", exact=True).click()
        expect(
            page.get_by_role("status").filter(has_text="Finding saved to the current inspection.")
        ).to_be_visible(timeout=30000)
        page.wait_for_function(
            "async()=>{const p=await (await fetch('/fixture-proof')).json();"
            "return p.ai_active===1}",
            timeout=15000,
            polling=250,
        )
        before = context.request.get(args.base + "/fixture-proof").json()
        assert before["findings"] == 1 and before["ai_active"] == 1
        page.get_by_role("button", name="Back to inspection", exact=True).click()
        page.get_by_test_id("to-review").click()
        page.get_by_role("heading", name="Complete the walk", exact=True).wait_for()
        context.set_offline(True)
        page.get_by_role("button", name="Complete local walk", exact=True).click()
        expect(
            page.get_by_text("Walk completed on this device and waiting to send.", exact=False)
        ).to_be_visible()
        context.set_offline(False)
        expect(
            page.get_by_text("The server acknowledged the walk materials.", exact=False)
        ).to_be_visible(timeout=30000)
        page.get_by_role("button", name="Review official result", exact=True).click()
        expect(
            page.get_by_text(
                "CLN05 · D1 · Human finding preserved while model is stalled", exact=True
            )
        ).to_be_visible()
        page.screenshot(path=str(args.out / "hanging-review-390.png"), full_page=True)
        page.set_viewport_size({"width": 1440, "height": 1000})
        page.screenshot(path=str(args.out / "hanging-review-1440.png"), full_page=True)
        page.get_by_role("checkbox").check()
        page.on("dialog", lambda dialog: dialog.accept())
        context.request.post(args.base + "/fixture-control", data={"arm_finalize": True})
        page.get_by_role("button", name="Confirm and build report", exact=True).click()
        completed = context.request.get(args.base + "/fixture-await-report", timeout=50000).json()
        assert completed["ready"]
        proof = context.request.get(args.base + "/fixture-proof").json()
        assert (
            proof["ai_active"] == 1
            and sum(row["method"] == "SendDocument" for row in proof["sent"]) == 1
        ), proof
        run = context.request.get(args.base + "/fixture-health").json()["run"]
        repeated = api(
            "app",
            {
                "op": "finish_submit",
                "run_id": run,
                "revision": "already-reviewed",
                "confirmed": True,
                "report_lang": "en",
                "skip_missing_info": True,
            },
        )
        assert repeated["status"] == "completed"
        assert (
            sum(
                row["method"] == "SendDocument"
                for row in context.request.get(args.base + "/fixture-proof").json()["sent"]
            )
            == 1
        )
        proof["retry_status"] = repeated["status"]
        proof["ai_active_at_save"] = before["ai_active"]
        (args.out / "hanging-finalize-runtime-proof.json").write_text(json.dumps(proof, indent=2))
    finally:
        context.request.post(args.base + "/fixture-control", data={"release": True})
        context.close()
print(json.dumps(proof))
