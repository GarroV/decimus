"""Remote actual-app conflicts, scoped lifecycle and parallel AI; all effects synthetic."""

import argparse
import io
import json
from pathlib import Path
from urllib.request import urlopen
from uuid import uuid4

from PIL import Image
from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser()
parser.add_argument("--base", required=True)
parser.add_argument("--chrome", required=True)
parser.add_argument("--out", type=Path, required=True)
parser.add_argument("--resume-kept", action="store_true")
parser.add_argument("--resume-draft", action="store_true")
parser.add_argument("--resume-accepted", action="store_true")
parser.add_argument("--resume-applied", action="store_true")
args = parser.parse_args()
args.out.mkdir(parents=True, exist_ok=True)
sdk = urlopen(args.base + "/fixture-sdk.js").read().decode()  # noqa: S310 — task stand
photo = io.BytesIO()
Image.new("RGB", (100, 80), (90, 110, 150)).save(photo, "JPEG")
with sync_playwright() as p:
    context = p.chromium.launch_persistent_context(
        str(args.out / "review-profile"),
        executable_path=args.chrome,
        headless=True,
        viewport={"width": 390, "height": 844},
    )
    context.add_init_script(sdk)
    context.set_default_timeout(15000)
    page = context.pages[0]
    page.goto(args.base + "/tg/walk/visual/app/current/capture?lang=en")
    headers = page.evaluate('()=>({"X-Telegram-Init-Data":window.DecimusWalk.tg.initData})')

    def api(path, body):
        response = context.request.post(args.base + "/tg/walk/" + path, headers=headers, data=body)
        assert response.ok, (response.status, response.text())
        return response.json()

    def control(**body):
        response = context.request.post(args.base + "/fixture-control", data=body)
        assert response.ok

    if not args.resume_kept:
        data = api("data", {})
        page.get_by_role("button", name="Prepare this inspection for offline use").click()
        link = page.get_by_role("link", name="Open prepared inspection", exact=False)
        expect(link).to_be_visible()
        offline = link.get_attribute("href")
        (args.out / "entry.json").write_text(json.dumps(offline))
        page.goto(offline)
    else:
        offline = json.loads((args.out / "entry.json").read_text())
        page.goto(offline)

    def capture(text):
        expect(page.get_by_role("button", name="From gallery", exact=True)).to_be_enabled()
        page.locator('input[type="file"]').nth(1).set_input_files(
            {"name": "synthetic.jpg", "mimeType": "image/jpeg", "buffer": photo.getvalue()}
        )
        page.locator("#capture-facts").fill(text)
        point = page.locator("#capture-point option").evaluate_all(
            "rows=>rows.find(r=>r.textContent.includes('CLN05')&&r.value.includes('hot_kitchen')).value"
        )
        page.locator("#capture-point").select_option(point)
        page.locator("#capture-text").fill(text)
        group = page.get_by_role("group", name="Which photos support this finding?")
        group.get_by_role("checkbox").nth(0).check()
        group.get_by_role("checkbox").nth(1).check()
        page.get_by_role("button", name="D1", exact=True).click()
        page.get_by_role("button", name="Save finding", exact=True).click()
        expect(
            page.get_by_text("Saved on this device · waiting to send", exact=True).first
        ).to_be_visible()

    def queue():
        summary = page.locator("summary").filter(has_text="Findings on this device:")
        summary.wait_for(state="visible")
        if not summary.locator("..").evaluate("el=>el.open"):
            summary.click()

    if not args.resume_kept:
        context.set_offline(True)
        capture("Local revision A with photo")
        # A second device writes first, using the same real signed core route and another photo.
        other = io.BytesIO()
        Image.new("RGB", (100, 80), (150, 90, 70)).save(other, "JPEG")
        upload = context.request.post(
            args.base + "/tg/walk/photo",
            headers={**headers, "Content-Type": "image/jpeg", "X-Walk-Run-Id": data["run_id"]},
            data=other.getvalue(),
        )
        assert upload.status == 201, upload.text()
        server = api(
            "finding",
            {
                "op": "add",
                "run_id": data["run_id"],
                "checklist_version": data["checklist_version"],
                "request_id": uuid4().hex,
                "code": "CLN05",
                "level": "D1",
                "zone": "hot_kitchen",
                "text": "Server revision A",
                "words": "Second synthetic device facts",
                "photos": [upload.json()["ref"]],
            },
        )
        context.set_offline(False)
        expect(
            page.get_by_text(
                "Conflict: the server did not accept this finding. "
                "The local copy and photos are retained.",
                exact=True,
            ).first
        ).to_be_visible(timeout=30000)
        queue()
        page.get_by_role("button", name="Keep server finding", exact=True).click()
        expect(
            page.get_by_text(
                "Server finding kept. The local revision remains available for review.", exact=True
            ).first
        ).to_be_visible()
    if not args.resume_accepted:
        if not args.resume_draft:
            page.get_by_role("button", name="Add next finding", exact=True).last.click()
        context.set_offline(True)
        capture("Local revision B with written facts")
        context.set_offline(False)
        expect(
            page.get_by_text(
                "Conflict: the server did not accept this finding. "
                "The local copy and photos are retained.",
                exact=True,
            ).first
        ).to_be_visible(timeout=30000)
        queue()
        page.on("dialog", lambda dialog: dialog.accept())
        page.get_by_role("button", name="Replace with my revision", exact=True).click()
        expect(
            page.get_by_role("status").filter(has_text="Finding saved to the current inspection.")
        ).to_be_visible(timeout=30000)
        queue()
    else:
        queue()
    panel = page.get_by_role("region", name="AI review")
    # section is labelled but not necessarily a region in all Chromium accessibility versions.
    panel = page.locator('section[aria-label="AI review"]').last
    if not args.resume_applied:
        panel.get_by_role("button", name="Refresh", exact=True).click()
        expect(panel.get_by_text("AI unavailable; continue manually.", exact=True)).to_be_visible(
            timeout=30000
        )
        control(ai_mode="checked")
        panel.get_by_role("button", name="Request additional review", exact=True).click()
        panel.get_by_role("button", name="Refresh", exact=True).click()
        expect(panel.get_by_text("Synthetic reviewed wording", exact=True)).to_be_visible(
            timeout=15000
        )
        panel.get_by_role("button", name="Accept", exact=True).first.click()
        panel.get_by_role("button", name="Apply confirmed change", exact=True).first.click()
        expect(page.get_by_text("Synthetic reviewed wording", exact=True).first).to_be_visible()
    # Wait for the acknowledged core revision before entering a separate proposal.
    expect(
        page.locator("main").get_by_text("Synthetic reviewed wording", exact=True).first
    ).to_be_visible(timeout=30000)
    expect(panel.get_by_role("button", name="Propose synonym", exact=True)).to_be_enabled()
    # The dictionary proposal is a separate moderated action; it cannot alter methodology.
    candidate = "Synthetic approved phrase " + uuid4().hex[:8]
    panel.get_by_label("Dictionary candidate", exact=True).fill(candidate)
    panel.get_by_label("Item code", exact=True).fill("CLN05")
    panel.get_by_role("button", name="Propose synonym", exact=True).click()
    proposal = panel.locator("article").filter(has_text=candidate)
    expect(proposal.get_by_text("Awaiting human decision", exact=True)).to_be_visible()
    proposal.get_by_role("button", name="Accept", exact=True).click()
    proposal.get_by_role("button", name="Apply confirmed change", exact=True).click()
    expect(
        proposal.get_by_text("Published as a new dictionary version", exact=True)
    ).to_be_visible()
    page.screenshot(path=str(args.out / "review-390.png"), full_page=True)
    page.set_viewport_size({"width": 1440, "height": 1000})
    page.screenshot(path=str(args.out / "review-1440.png"), full_page=True)
    # Host pending summary includes open whole-walk intent even after finding acknowledgements.
    page.locator("header details > summary").first.click()
    page.get_by_text("Local data and updates", exact=True).click()
    page.get_by_role("button", name="Clear local preparation", exact=True).click()
    expect(
        page.get_by_text("Unsynced data or an unfinished local walk remains.", exact=False)
    ).to_be_visible()
    page.get_by_role("button", name="Lock local access", exact=True).click()
    page.get_by_role("button", name="Keep local data and sign out", exact=True).click()
    expect(page.locator("#capture-facts")).to_have_count(0)
    expect(
        page.get_by_text("Open the app in the same account to restore local access.", exact=True)
    ).to_be_visible()
    page.get_by_role("button", name="Verify access online", exact=True).click()
    page.get_by_role("button", name="Verify access online", exact=True).click()
    expect(page.locator("#capture-facts")).to_be_visible()
    proof = page.evaluate("""()=>new Promise((resolve,reject)=>{
      const r=indexedDB.open('decimus-react-capture-v1');r.onsuccess=()=>{
      const t=r.result.transaction(['walks','outbox'],'readonly');
      const out=t.objectStore('outbox').getAll();const walks=t.objectStore('walks').getAll();
      t.oncomplete=()=>resolve({entries:out.result.length,blobs:out.result.flatMap(e=>e.draft.photos).filter(p=>p.blob.size>0).length,
        statuses:out.result.map(e=>e.status),walks:walks.result.length});};r.onerror=reject;})""")
    assert (
        proof["entries"] == 2
        and proof["blobs"] == 2
        and "superseded" in proof["statuses"]
        and "accepted" in proof["statuses"]
    )
    server = api("data", {})
    assert sum(len(zone["recorded"]) for zone in server["zones"]) == 1
    proof["canonical_text"] = next(
        record["text"] for zone in server["zones"] for record in zone["recorded"]
    )
    assert proof["canonical_text"] == "Synthetic reviewed wording"
    (args.out / "review-runtime-proof.json").write_text(json.dumps(proof, indent=2))
    context.close()
print(json.dumps(proof))
