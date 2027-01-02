"""Opt-in CFT against the isolated remote synthetic fixture, never a local stand."""

import os
import unittest
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


@unittest.skipUnless(os.getenv("OVERSIGHT_BROWSER_URL"), "task remote fixture required")
class OversightBrowserTests(unittest.TestCase):
    def test_remote_review_and_manual_completion_desktop_mobile(self):
        chrome = os.environ["OVERSIGHT_CHROME"]
        artifacts = Path(os.environ["OVERSIGHT_ARTIFACTS"])
        artifacts.mkdir(parents=True, exist_ok=True)
        errors = []
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=chrome, headless=True)
            for width, height in [(1280, 900), (390, 844)]:
                context = browser.new_context(viewport={"width": width, "height": height})
                page = context.new_page()
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(os.environ["OVERSIGHT_BROWSER_URL"])
                expect(page.get_by_text("Synthetic observation for human review")).to_be_visible()
                if width == 1280:
                    page.get_by_role("button", name="Accept", exact=True).click()
                    expect(
                        page.get_by_text("Accepted; not yet applied", exact=True)
                    ).to_be_visible()
                    page.reload()
                    expect(
                        page.get_by_text("Accepted; not yet applied", exact=True)
                    ).to_be_visible()
                    page.get_by_role("button", name="Apply confirmed change", exact=True).click()
                    expect(page.get_by_role("alert")).to_be_visible()
                    expect(
                        page.get_by_text("Accepted; not yet applied", exact=True)
                    ).to_be_visible()
                    page.get_by_label("Dictionary candidate").fill("Synthetic synonym")
                    page.get_by_label("Item code").fill("CLN01")
                    page.get_by_role("button", name="Propose synonym", exact=True).click()
                    expect(
                        page.get_by_text("Synthetic synonym · Tidiness 1", exact=True)
                    ).to_be_visible()
                    page.get_by_role("button", name="Accept", exact=True).click()
                    expect(page.get_by_text("Accepted; not yet applied", exact=True)).to_have_count(
                        2
                    )
                page.get_by_role("button", name="Complete manually", exact=True).click()
                self.assertEqual(page.locator("body").get_attribute("data-manual"), "completed")
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
                page.screenshot(path=str(artifacts / f"oversight-{width}.png"), full_page=True)
                context.close()
            browser.close()
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
