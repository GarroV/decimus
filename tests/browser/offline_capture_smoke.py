"""Prepared cold start against the isolated synthetic stand, using real SW/IDB/HTTP."""

import argparse
import io
import json
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

from PIL import Image
from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--base", required=True)
parser.add_argument("--chrome", required=True)
parser.add_argument("--out", required=True, type=Path)
args = parser.parse_args()
args.out.mkdir(parents=True, exist_ok=True)
assert args.base.startswith(("http://127.0.0.1:", "http://localhost:"))
sdk = urlopen(args.base + "/fixture-sdk.js").read().decode()  # noqa: S310 — isolated loopback stand
buffer = io.BytesIO()
Image.new("RGB", (48, 32), (180, 140, 100)).save(buffer, format="JPEG")

with (
    tempfile.TemporaryDirectory(prefix="decimus-offline-browser-") as profile,
    sync_playwright() as p,
):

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

    context = launch()
    page = context.pages[0]
    page.goto(args.base + "/tg/walk/visual/app/current/capture?lang=en")
    page.get_by_role("button", name="Prepare this inspection for offline use").click()
    link = page.get_by_role("link", name="Open prepared inspection", exact=False)
    expect(link).to_be_visible()
    offline_url = link.get_attribute("href")
    context.close()

    # New browser process with network unavailable, no server bootstrap.
    context = launch()
    context.set_offline(True)
    page = context.pages[0]
    page.goto(offline_url)
    expect(page.locator("#capture-facts")).to_be_visible()
    page.locator('input[type="file"]').nth(1).set_input_files(
        {"name": "synthetic.jpg", "mimeType": "image/jpeg", "buffer": buffer.getvalue()}
    )
    page.locator("#capture-facts").fill("Synthetic offline observation, 5 cm")
    point = page.locator("#capture-point option").evaluate_all(
        "options=>options.find(o=>o.textContent.includes('CLN05')&&o.value.includes('hot_kitchen')).value"
    )
    page.locator("#capture-point").select_option(point)
    page.locator("#capture-text").fill("Synthetic offline observation, 5 cm")
    assignment = page.get_by_role("group", name="Which photos support this finding?")
    assignment.get_by_role("checkbox").nth(0).check()
    assignment.get_by_role("checkbox").nth(1).check()
    page.get_by_role("button", name="D1", exact=True).click()
    page.get_by_role("button", name="Save finding", exact=True).click()
    expect(
        page.get_by_text("Saved on this device · waiting to send", exact=True).first
    ).to_be_visible()
    page.get_by_role("heading", name="Photo and comment").scroll_into_view_if_needed()
    page.screenshot(path=str(args.out / "offline-390.png"), full_page=True)
    context.close()

    context = launch()
    context.set_offline(True)
    page = context.pages[0]
    page.goto(offline_url)
    expect(page.locator("#capture-text")).to_have_value("Synthetic offline observation, 5 cm")
    expect(page.locator('img[src^="blob:"]')).to_have_count(1)
    expect(
        page.get_by_text("Saved on this device · waiting to send", exact=True).first
    ).to_be_visible()
    page.set_viewport_size({"width": 1440, "height": 1000})
    page.get_by_role("heading", name="Photo and comment").scroll_into_view_if_needed()
    page.screenshot(path=str(args.out / "offline-1440.png"), full_page=True)
    page.goto(offline_url.replace("/capture?", "/review?"))
    expect(page.get_by_role("button", name="Complete local walk", exact=True)).to_be_enabled()
    expect(
        page.get_by_text("Local completion freezes your confirmed facts", exact=False)
    ).to_be_visible()
    page.goto(offline_url)
    expect(
        page.get_by_text("Saved on this device · waiting to send", exact=True).first
    ).to_be_visible()

    def control(**changes):
        request = Request(  # noqa: S310 — loopback-only synthetic control endpoint
            args.base + "/fixture-control",
            data=json.dumps(changes).encode(),
            headers={"Content-Type": "application/json"},
        )
        urlopen(request).close()  # noqa: S310 — isolated synthetic fixture

    control(expired=True)
    context.set_offline(False)
    send = page.get_by_role("button", name="Send pending findings")
    with page.expect_response("**/tg/walk/data"):
        send.click()
    expect(send).to_be_enabled()
    expect(
        page.get_by_text("Saved on this device · waiting to send", exact=True).first
    ).to_be_visible()
    control(expired=False, lose_ack=True)
    with page.expect_response(lambda r: r.url.endswith("/tg/walk/finding") and r.status == 503):
        send.click()
    expect(send).to_be_enabled()
    send.click()
    expect(
        page.get_by_text("Finding saved to the current inspection.", exact=True).first
    ).to_be_visible()
    proof = json.loads(urlopen(args.base + "/fixture-proof").read())  # noqa: S310
    assert proof == {"findings": 1, "photos": 1, "lost": 1, "dbrole": "dodo_audit_app"}, proof
    # Storage failure is visible and keeps unsaved input in the open form.
    page.get_by_role("button", name="Add next finding", exact=True).last.click()
    page.evaluate("""()=>{IDBObjectStore.prototype.put=function(){
      throw new DOMException('synthetic quota failure','QuotaExceededError');};}""")
    page.locator("#capture-facts").fill("Unsaved input survives quota failure")
    expect(
        page.get_by_text("Could not save the draft on this device.", exact=False)
    ).to_be_visible()
    expect(page.locator("#capture-facts")).to_have_value("Unsaved input survives quota failure")
    context.close()
print(
    "PASS: prepared cold start, offline photo/text, browser restart, "
    "auth expiry, lost-ack retry, exactly one server finding/photo, storage quota failure"
)
