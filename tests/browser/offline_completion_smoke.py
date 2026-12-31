"""Opt-in remote actual app: offline local close/reopen, server finalize/PDF, synthetic sends."""

import argparse
import io
import json
from pathlib import Path
from urllib.request import urlopen

from PIL import Image
from playwright.sync_api import TimeoutError as BrowserTimeout
from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser()
parser.add_argument("--base", required=True)
parser.add_argument("--chrome", required=True)
parser.add_argument("--out", type=Path, required=True)
parser.add_argument("--resume", action="store_true")
args = parser.parse_args()
args.out.mkdir(parents=True, exist_ok=True)
sdk = urlopen(args.base + "/fixture-sdk.js").read().decode()  # noqa: S310 — loopback stand
photo = io.BytesIO()
Image.new("RGB", (100, 80), (110, 90, 60)).save(photo, "JPEG")
profile = str(args.out / "completion-profile")

with sync_playwright() as p:

    def launch():
        context = p.chromium.launch_persistent_context(
            profile,
            executable_path=args.chrome,
            headless=True,
            viewport={"width": 390, "height": 844},
        )
        context.add_init_script(sdk)
        context.set_default_timeout(15000)
        return context

    if not args.resume:
        context = launch()
        page = context.pages[0]
        page.goto(args.base + "/tg/walk/visual/app/current/capture?lang=en")
        page.get_by_role("button", name="Prepare this inspection for offline use").click()
        link = page.get_by_role("link", name="Open prepared inspection", exact=False)
        expect(link).to_be_visible()
        offline = link.get_attribute("href")
        (args.out / "entry.json").write_text(json.dumps(offline))
        page.goto(offline)
        context.set_offline(True)
        page.locator('input[type="file"]').nth(1).set_input_files(
            {"name": "evidence.jpg", "mimeType": "image/jpeg", "buffer": photo.getvalue()}
        )
        page.locator("#capture-facts").fill("Synthetic offline written facts")
        value = page.locator("#capture-point option").evaluate_all(
            "rows=>rows.find(r=>r.textContent.includes('CLN05')&&r.value.includes('hot_kitchen')).value"
        )
        page.locator("#capture-point").select_option(value)
        page.locator("#capture-text").fill("Synthetic offline confirmed observation")
        assignment = page.get_by_role("group", name="Which photos support this finding?")
        assignment.get_by_role("checkbox").nth(0).check()
        assignment.get_by_role("checkbox").nth(1).check()
        page.get_by_role("button", name="D1", exact=True).click()
        page.get_by_role("button", name="Save finding", exact=True).click()
        expect(
            page.get_by_text("Saved on this device · waiting to send", exact=True).first
        ).to_be_visible()
        page.goto(offline.replace("/capture?", "/review?"))
        page.get_by_role("button", name="Complete local walk", exact=True).click()
        expect(
            page.get_by_text("Walk completed on this device and waiting to send.", exact=False)
        ).to_be_visible()
        page.screenshot(path=str(args.out / "completion-local-390.png"), full_page=True)
        context.close()

    offline = json.loads((args.out / "entry.json").read_text())
    context = launch()
    context.set_offline(True)
    page = context.pages[0]
    page.goto(offline.replace("/capture?", "/review?"))
    if not args.resume:
        expect(
            page.get_by_text("Walk completed on this device and waiting to send.", exact=False)
        ).to_be_visible()
    context.set_offline(False)
    # Foreground sync starts automatically when the connection returns.
    if not args.resume:
        expect(
            page.get_by_text("The server acknowledged the walk materials.", exact=False)
        ).to_be_visible(timeout=30000)
        page.get_by_role("button", name="Review official result", exact=True).click()
        expect(page.get_by_text("Pinned engine result", exact=True)).to_be_visible()
        page.screenshot(path=str(args.out / "completion-review-390.png"), full_page=True)
        page.set_viewport_size({"width": 1440, "height": 1000})
        page.screenshot(path=str(args.out / "completion-review-1440.png"), full_page=True)
        page.get_by_role("checkbox").check()
        page.on("dialog", lambda dialog: dialog.accept())
        page.get_by_role("button", name="Confirm and build report", exact=True).click()
        page.get_by_role("button", name="Check report status", exact=True).wait_for()
    # One bounded readiness wait, not a repeated UI-submit or model polling loop.
    page.wait_for_function(
        "async()=>{const r=await fetch('/fixture-proof');"
        "const p=await r.json();return p.finished&&!p.building}",
        timeout=60000,
        polling=1000,
    )
    status_button = page.get_by_role("button", name="Check report status", exact=True)
    pdf = page.locator("[data-report-pdf]").or_(
        page.get_by_role("button", name="Download official PDF", exact=True)
    )
    if status_button.is_visible():
        try:
            status_button.click(timeout=2000)
        except BrowserTimeout:
            # Foreground resume may already have acknowledged completion and removed it.
            expect(pdf).to_be_visible(timeout=30000)
    expect(pdf).to_be_visible(timeout=30000)
    with page.expect_download() as download:
        pdf.click()
    target = args.out / "synthetic-official.pdf"
    download.value.save_as(target)
    assert target.read_bytes().startswith(b"%PDF")
    proof = page.request.get(args.base + "/fixture-proof").json()
    assert proof["findings"] == 1 and proof["photos"] == 1
    assert sum(row["method"] == "SendDocument" for row in proof["sent"]) == 1
    args.out.joinpath("completion-runtime-proof.json").write_text(json.dumps(proof, indent=2))
    context.close()
print(json.dumps(proof))
