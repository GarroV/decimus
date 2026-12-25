"""Native compatibility: attach a current photo without a camera or second upload."""

# ruff: noqa: F811
from test_web_proofread_browser import browser_page  # noqa: F401
from test_web_walk_candidate_identity_browser import card, load_sheet


def test_native_repeat_chooses_current_inspection_photo(browser_page, tmp_path):
    page = browser_page
    load_sheet(page, [card("zone_a", "Synthetic")], photos=[], choose=False, confirm=False)
    page.evaluate(
        """()=>{
          DecimusWalk.state.data.current_photos=[{
            ref:'synthetic-current-ref',zone:'zone_a',code:'INF01',
            text:'Synthetic current evidence'
          }];
          DecimusWalk.local.get=()=>null;
          DecimusWalk.sheet.close(true);
          DecimusWalk.sheet.open({mode:'violation',zone:'zone_a',code:'SYN01',
                                 level:'D1',repeat:true});
        }"""
    )
    page.get_by_text("walk.sheet.current_photos", exact=True).click()
    page.get_by_text("Synthetic current evidence", exact=True).click()
    assert page.evaluate("lastDraft.photos") == ["synthetic-current-ref"]
    page.screenshot(path=str(tmp_path / "native-reused-photo-390.png"))
