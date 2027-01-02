"""Actual prepared host: live pending guard, normal worker activation, retained scoped blobs."""

import argparse
import json
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser()
parser.add_argument("--base", required=True)
parser.add_argument("--chrome", required=True)
parser.add_argument("--out", type=Path, required=True)
args = parser.parse_args()
sdk = urlopen(args.base + "/fixture-sdk.js").read().decode()  # noqa: S310 — task loopback
entry = json.loads((args.out / "entry.json").read_text())
count = """()=>new Promise(resolve=>{const r=indexedDB.open('decimus-react-capture-v1');
r.onsuccess=()=>{const t=r.result.transaction(['walks','outbox']);
const o=t.objectStore('outbox').getAll(),w=t.objectStore('walks').getAll();
t.oncomplete=()=>resolve({entries:o.result.length,
 blobs:o.result.flatMap(e=>e.draft.photos).filter(p=>p.blob.size>0).length,
 editions:w.result.map(w=>w.edition),phases:w.result.map(w=>w.phase)});};})"""
with sync_playwright() as p:

    def launch():
        c = p.chromium.launch_persistent_context(
            str(args.out / "review-profile"),
            executable_path=args.chrome,
            headless=True,
            viewport={"width": 390, "height": 844},
        )
        c.add_init_script(sdk)
        c.set_default_timeout(15000)
        return c

    context = launch()
    page = context.pages[0]
    page.goto(entry)
    page.locator("#capture-facts").wait_for()
    before = page.evaluate(count)
    assert before["entries"] == 2 and before["blobs"] == 2 and before["phases"] == ["open"]
    page.evaluate(
        "async()=>{const r=await navigator.serviceWorker.getRegistration();await r.update();}"
    )
    page.wait_for_function(
        "async()=>!!(await navigator.serviceWorker.getRegistration()).waiting", timeout=30000
    )
    page.locator("header details > summary").first.click()
    page.get_by_text("Local data and updates", exact=True).click()
    page.get_by_role("button", name="Apply update", exact=True).click()
    expect(
        page.get_by_text("Unsynced data or an unfinished local walk remains.", exact=False)
    ).to_be_visible()
    assert page.evaluate("async()=>!!(await navigator.serviceWorker.getRegistration()).waiting")
    assert page.evaluate(count) == before
    page.screenshot(path=str(args.out / "pending-update-390.png"), full_page=True)
    context.close()
    # Browser lifecycle activates an installed worker after its old clients all close.
    context = launch()
    context.set_offline(True)
    page = context.pages[0]
    page.goto(entry)
    page.locator("#capture-facts").wait_for()
    after = page.evaluate(count)
    assert after == before
    assert page.evaluate("async()=>!(await navigator.serviceWorker.getRegistration()).waiting")
    context.set_offline(False)
    summary = page.locator("summary").filter(has_text="Findings on this device:")
    summary.wait_for()
    summary.click()
    expect(page.get_by_text("Synthetic reviewed wording", exact=True).first).to_be_visible(
        timeout=30000
    )
    proof = {
        "before": before,
        "after": after,
        "live_update_blocked": True,
        "prepared_offline_reopened": True,
        "pinned_edition_retained": True,
        "canonical_foreground_refresh": True,
    }
    (args.out / "shell-update-runtime-proof.json").write_text(json.dumps(proof, indent=2))
    context.close()
print(json.dumps(proof))
