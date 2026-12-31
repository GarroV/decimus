"""Only the lifecycle seam, served on an isolated MUSPELHEIM static fixture."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--base", required=True)
parser.add_argument("--chrome", required=True)
parser.add_argument("--out", required=True, type=Path)
args = parser.parse_args()
assert args.base.startswith("http://127.0.0.1:")
args.out.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=args.chrome, headless=True)
    context = browser.new_context(viewport={"width": 390, "height": 844})
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(args.base)
    page.wait_for_function("!!window.lifecycleFixture")
    page.evaluate("lifecycleFixture.seed()")
    assert page.evaluate("lifecycleFixture.prepared('legacy').then(x=>x.version)") == 1
    assert page.evaluate("lifecycleFixture.prepared('scoped')") is None
    for identity in (
        {"actorId": "other", "tenantId": "synthetic-lifecycle-space"},
        {"actorId": "synthetic-lifecycle-a", "tenantId": "other"},
    ):
        assert (
            page.evaluate(
                "i=>lifecycleFixture.preparedFor('scoped',i,lifecycleFixture.contract)", identity
            )
            is None
        )
    for key, value in (("shell", 2), ("snapshot", 2), ("catalogue", "next"), ("rules", "next")):
        assert (
            page.evaluate(
                "([k,v])=>lifecycleFixture.preparedFor('scoped',lifecycleFixture.identity,{...lifecycleFixture.contract,[k]:v})",
                [key, value],
            )
            is None
        )
    page.get_by_role("button", name="Clear local preparation").click()
    expect(page.get_by_role("status")).to_contain_text("Unsynced data")
    page.get_by_role("button", name="Apply update").click()
    assert page.evaluate("lifecycleFixture.counts().applied") == 0
    page.evaluate("lifecycleFixture.setPending('unknown')")
    page.get_by_role("button", name="Clear local preparation").click()
    expect(page.get_by_role("status")).to_contain_text("Cannot verify")
    page.get_by_role("button", name="Sign out", exact=True).click()
    expect(page.get_by_role("button", name="Keep local data and sign out")).to_be_visible()
    page.screenshot(path=str(args.out / "mobile-warning.png"), full_page=True)
    page.get_by_role("button", name="Keep local data and sign out").click()
    page.wait_for_function("lifecycleFixture.counts().exited===1")
    assert (
        page.evaluate(
            "lifecycleFixture.preparedFor('scoped',lifecycleFixture.identity,lifecycleFixture.contract)"
        )
        is None
    )
    assert page.evaluate("lifecycleFixture.photo()") == {
        "status": "pending",
        "text": "synthetic unsent",
        "photo": "synthetic-photo",
    }
    page.reload()
    page.wait_for_function("!!window.lifecycleFixture")
    assert page.evaluate("lifecycleFixture.prepared('scoped')") is None
    assert page.evaluate("lifecycleFixture.photo().then(x=>x.photo)") == "synthetic-photo"
    page.evaluate(
        "lifecycleFixture.seed(); lifecycleFixture.setPending('empty'); "
        "lifecycleFixture.render({...lifecycleFixture.contract,rules:'next'})"
    )
    page.get_by_role("button", name="Apply update").click()
    expect(page.get_by_role("status")).to_contain_text("pinned version")
    assert page.evaluate("lifecycleFixture.counts().applied") == 0
    page.set_viewport_size({"width": 1440, "height": 1000})
    page.evaluate(
        "document.fonts.ready.then(()=>new Promise("
        "r=>requestAnimationFrame(()=>requestAnimationFrame(r))))"
    )
    expect(page.get_by_role("status")).to_have_count(1)
    page.screenshot(path=str(args.out / "desktop-update-blocked.png"), full_page=True)
    # Storage failure after the preflight must preserve the snapshot and capture Blob.
    assert (
        page.evaluate("""async()=>{const f=lifecycleFixture,open=indexedDB.open.bind(indexedDB);
      try{return await f.changePrepared('scoped',f.identity,'clear',async()=>{
        indexedDB.open=()=>{throw new Error('synthetic storage failure')};return 'empty';});}
      catch{return 'failed';}finally{indexedDB.open=open;}}""")
        == "failed"
    )
    assert page.evaluate(
        "lifecycleFixture.preparedFor('scoped',lifecycleFixture.identity,lifecycleFixture.contract).then(Boolean)"
    )
    assert page.evaluate("lifecycleFixture.photo().then(x=>x.photo)") == "synthetic-photo"
    assert (
        page.evaluate("""async()=>{const f=lifecycleFixture,remove=IDBObjectStore.prototype.delete;
      IDBObjectStore.prototype.delete=function(key){
        const r=remove.call(this,key);this.transaction.abort();return r;};
      try{return await f.changePrepared('scoped',f.identity,'clear',()=>Promise.resolve('empty'));}
      catch{return 'aborted';}finally{IDBObjectStore.prototype.delete=remove;}}""")
        == "aborted"
    )
    assert page.evaluate(
        "lifecycleFixture.preparedFor('scoped',lifecycleFixture.identity,lifecycleFixture.contract).then(Boolean)"
    )
    assert page.evaluate("lifecycleFixture.photo().then(x=>x.photo)") == "synthetic-photo"
    page.get_by_role("button", name="Clear local preparation").click()
    page.wait_for_function("lifecycleFixture.counts().changed===1")
    assert (
        page.evaluate("lifecycleFixture.prepared('scoped',undefined,lifecycleFixture.identity)")
        is None
    )
    assert page.evaluate("lifecycleFixture.photo().then(x=>x.photo)") == "synthetic-photo"
    assert not errors, errors
    page.evaluate("lifecycleFixture.render()")
    page.get_by_role("button", name="Apply update").click()
    page.wait_for_function("lifecycleFixture.counts().applied===1")
    result = {
        "passed": True,
        "page_errors": errors,
        "checks": [
            "legacy",
            "actor-tenant",
            "shell-schema-catalogue-rules",
            "pending-clear-update",
            "unknown",
            "logout-lock",
            "reload-blob",
            "storage-failure",
            "transaction-abort",
            "empty-clear-preserves-capture",
            "compatible-update",
        ],
    }
    (args.out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))
    browser.close()
