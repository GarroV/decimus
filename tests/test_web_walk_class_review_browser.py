"""Selected-item UI contract with synthetic responses only; no server or paid requests."""

# ruff: noqa: F811
from __future__ import annotations

import os
from pathlib import Path

import pytest
from test_web_proofread_browser import browser_page  # noqa: F401
from test_web_walk_candidate_identity_browser import card, confirm_assignment, load_sheet
from test_web_walk_ux_browser import STATIC, load_product_font

from src.web.texts_walk import WALK_TEXTS

ITEMS = [
    {
        "code": "SYN01",
        "q": "Synthetic first item",
        "label": "Item 1",
        "process": "Alpha",
        "levels": ["D1", "D2"],
        "zones": ["zone_a"],
        "measure": False,
    },
    {
        "code": "SYN02",
        "q": "Synthetic second item",
        "label": "Item 2",
        "process": "Beta",
        "levels": ["D1", "D2"],
        "zones": ["zone_b"],
        "measure": False,
    },
]


def load(page, *, reading=None, second_reading=None, same_code=False):
    first = {
        **card("zone_a", "MODEL WORDING MUST NOT BECOME FACTS"),
        "level": "D2",
        "reading_c": reading,
    }
    second = {
        **card("zone_b", "ANOTHER MODEL WORDING"),
        "code": "SYN01" if same_code else "SYN02",
        "level": "D2",
        "reading_c": second_reading,
    }
    load_sheet(page, [first, second], choose=False, confirm=False, items=ITEMS, defer_levels=True)


def choose(page, index):
    page.locator(".walk-found__card").nth(index).click()
    if page.locator("[data-photo-assignment]").count():
        confirm_assignment(page, index)


@pytest.mark.parametrize("matches", [True, False])
def test_no_key_search_uses_dictionary_and_manual_class_without_model(browser_page, matches):
    page = browser_page
    load(page)
    page.evaluate(
        """matches => {
      const W=DecimusWalk, post=W.post;
      W.sheet.close(true);
      W.state.data.model_service={available:false,label:'Space key required'};
      window.dictionaryCalls=[]; window.levelCalls=[];
      W.post=(url,body,...args)=>{
        if (url==='hint') {
          dictionaryCalls.push(body);
          return Promise.resolve({ok:true,
            body:{via:'hint',candidates:matches?cards.slice(0,1):[]}});
        }
        if (url==='suggest'||url==='level') throw Error('Model path used without a key');
        return post(url,body,...args);
      };
      W.sheet.open({hint:'zone_a'});
    }""",
        matches,
    )
    assert page.locator(".walk-mark--find").is_enabled()
    page.locator(".walk-mark--find").click()
    page.wait_for_function("dictionaryCalls.length===1")
    assert page.evaluate("dictionaryCalls[0]") == {
        "zone_hint": "zone_a",
        "words": "Synthetic observation",
        "frames": 1,
    }
    if matches:
        manual_hint = page.get_by_text("walk.sheet.class_review.choose_item_manual", exact=True)
        assert manual_hint.is_visible()
        page.locator(".walk-found__card").click()
        assert page.locator("[data-class-check]").is_disabled()
        assert page.get_by_role("button", name="Save", exact=True).is_disabled()
        page.locator("[data-class-manual]").click()
        page.locator('[data-manual-class="D1"]').click()
        page.get_by_role("button", name="Save", exact=True).click()
        page.wait_for_function("ops.length===1")
        assert page.evaluate("[ops[0].code,ops[0].level,ops[0].photos]") == [
            "SYN01",
            "D1",
            ["synthetic-ref"],
        ]
    else:
        assert page.locator(".walk-found__card").count() == 0
        assert page.get_by_role("button", name="walk.sheet.pick_manual", exact=True).is_enabled()
        assert page.evaluate("ops") == []
    assert page.evaluate("levelCalls") == []


def resolve(page, index=0, **result):
    page.evaluate(
        "({index,result}) => levelReply(index,result)", {"index": index, "result": result}
    )


def test_provider_outage_falls_back_to_manual_dictionary_without_losing_photo(browser_page):
    page = browser_page
    load(page)
    page.evaluate("""() => {
      const W=DecimusWalk, post=W.post;
      W.sheet.close(true);
      W.state.data.model_service={available:true};
      window.dictionaryCalls=[]; window.levelCalls=[];
      W.post=(url,body,...args)=>{
        if(url==='hint') {
          dictionaryCalls.push(body);
          return Promise.resolve({ok:true,body:{via:'hint',candidates:cards.slice(0,1)}});
        }
        if(url==='suggest') return Promise.resolve(
          {ok:false,status:503,body:{message:'Provider unavailable'}});
        if(url==='level') throw Error('AI class must remain unavailable');
        return post(url,body,...args);
      };
      W.sheet.open({hint:'zone_a'});
    }""")
    page.locator(".walk-mark--find").click()
    page.wait_for_function("DecimusWalk.state.data.model_service.available===false")
    page.locator(".walk-found__card").click()
    page.locator("[data-class-manual]").click()
    page.locator('[data-manual-class="D1"]').click()
    page.get_by_role("button", name="Save", exact=True).click()
    page.wait_for_function("ops.length===1")
    assert page.evaluate("[ops[0].code,ops[0].level,ops[0].photos]") == [
        "SYN01",
        "D1",
        ["synthetic-ref"],
    ]


def test_search_requires_deliberate_item_choice_before_any_class_request(browser_page):
    page = browser_page
    load(page)
    assert page.locator(".walk-found__card.is-on").count() == 0
    assert page.locator("[data-class-review]").count() == 0
    assert page.locator(".walk-found__top .walk-level").count() == 0
    assert page.evaluate("levelCalls") == []
    choose(page, 0)
    page.wait_for_function("levelCalls.length === 1")
    body = page.evaluate("levelCalls[0]")
    assert body["run_id"] == "synthetic-run"
    assert body["checklist_version"] == "synthetic-edition"
    assert (body["code"], body["zone"]) == ("SYN01", "zone_a")
    assert body["words"] == "Synthetic observation"
    assert "MODEL" not in body["words"]
    assert body["photos"] == ["synthetic-ref"]
    assert page.get_by_role("button", name="Save", exact=True).is_disabled()


def test_mobile_ready_class_saves_without_manual_reselection(browser_page):
    page = browser_page
    page.set_viewport_size({"width": 360, "height": 640})
    load(page)
    choose(page, 0)
    page.wait_for_function("levelCalls.length === 1")
    assert page.locator(".walk-sheet__why").inner_text() == "walk.sheet.class_review.pending"
    # П. 6 фидбека: формулировка и рекомендация стоят выше показаний и класса;
    # состояние проверки класса видно у кнопки сохранения, а не за счёт порядка.
    assert page.locator("[data-class-review]").evaluate(
        "el => !!(el.compareDocumentPosition(document.querySelector('[data-finding-text]'))"
        " & Node.DOCUMENT_POSITION_PRECEDING)"
    )
    resolve(page, level="D1")
    assert page.locator("[data-manual-class]").count() == 0
    assert page.get_by_role("button", name="Save", exact=True).is_enabled()
    page.get_by_role("button", name="Save", exact=True).click()
    page.wait_for_function("ops.length === 1")
    assert page.evaluate("ops[0].level") == "D1"


def test_missing_fact_is_shown_at_save_and_action_focuses_the_answer(browser_page):
    page = browser_page
    load(page)
    choose(page, 0)
    resolve(page, status="needs_fact", level=None, need_fact="Is the handle damaged?")
    assert page.locator(".walk-sheet__why").inner_text() == "Is the handle damaged?"
    page.locator("[data-class-save-action]").click()
    assert page.locator(".walk-class-review__facts").evaluate("el => el === document.activeElement")
    assert page.evaluate("levelCalls.length") == 1
    assert page.get_by_role("button", name="Save", exact=True).is_disabled()


def test_failed_class_check_can_retry_directly_from_save_area(browser_page):
    page = browser_page
    load(page)
    choose(page, 0)
    resolve(page, code="wrong-item")
    assert page.locator(".walk-sheet__why").inner_text() == "walk.sheet.class_review.unavailable"
    page.locator("[data-class-save-action]").click()
    page.wait_for_function("levelCalls.length === 2")
    resolve(page, 1, level="D1")
    assert page.get_by_role("button", name="Save", exact=True).is_enabled()


def test_class_failure_keeps_selected_item_words_and_photo_through_retry_and_save(browser_page):
    page = browser_page
    load(page)
    choose(page, 0)
    page.wait_for_function("levelCalls.length === 1")
    page.evaluate("""() => levelReply(0, {
      error:'unavailable', status:'unavailable', level:null,
      message:'Could not check the class. Retry or select it manually.'
    }, false)""")
    assert page.locator(".walk-found__card.is-on").count() == 1
    assert page.locator(".walk-area--words").input_value() == "Synthetic observation"
    assert page.locator(".walk-sheet__why").inner_text() == (
        "Could not check the class. Retry or select it manually."
    )
    page.locator("[data-class-save-action]").click()
    page.wait_for_function("levelCalls.length === 2")
    assert page.evaluate("levelCalls[1].photos") == ["synthetic-ref"]
    resolve(page, 1, level="D1")
    page.get_by_role("button", name="Save", exact=True).click()
    page.wait_for_function("ops.length === 1")
    assert page.evaluate("[ops[0].code, ops[0].level, ops[0].photos]") == [
        "SYN01",
        "D1",
        ["synthetic-ref"],
    ]


@pytest.mark.parametrize(("width", "height"), [(320, 568), (390, 844), (500, 650)])
def test_class_error_actions_and_last_field_are_reachable_above_footer(browser_page, width, height):
    page = browser_page
    page.set_viewport_size({"width": width, "height": height})
    load(page)
    for name in (
        "dodo-ds.css",
        "decimus-domain.css",
        "walk.css",
        "walk-record.css",
        "walk-menu.css",
        "walk-app.css",
        "walk-ux.css",
    ):
        page.add_style_tag(path=str(STATIC / name))
    load_product_font(page)
    page.evaluate(
        "texts=>Object.assign(DecimusWalk.state.data.texts,texts)",
        {key: entry["en"] for key, entry in WALK_TEXTS.items()},
    )
    choose(page, 0)
    resolve(page, status="unavailable", level=None, code="invalid")
    page.locator(".walk-sheet__body").evaluate("node=>node.scrollTop=node.scrollHeight")
    bounds = page.evaluate("""()=>{
      const body=document.querySelector('.walk-sheet__body').getBoundingClientRect();
      const foot=document.querySelector('.walk-sheet__foot').getBoundingClientRect();
      const retry=document.querySelector('[data-class-save-action]').getBoundingClientRect();
      return {height:body.height,bodyBottom:body.bottom,footTop:foot.top,
        footBottom:foot.bottom,retryTop:retry.top,retryBottom:retry.bottom,viewport:innerHeight};
    }""")
    assert bounds["height"] > 0
    assert bounds["bodyBottom"] <= bounds["footTop"] + 1
    assert bounds["retryTop"] >= bounds["footTop"]
    assert bounds["retryBottom"] <= bounds["viewport"] + 1
    assert bounds["footBottom"] <= bounds["viewport"] + 1
    if shots := os.environ.get("WALK_SHOT_DIR"):
        Path(shots).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(shots) / f"class-error-{width}.png"))


# Один вариант в ответе: без выбора кадров, проверка класса стартует сразу после выбора.
PENDING_SEARCH = """() => {
  const W=DecimusWalk, post=W.post;
  W.post=(url,body,...args)=>{
    if (url==='hint') return Promise.resolve(
      {ok:true,body:{candidates:cards.slice(0,1).map(c=>({...c}))}});
    if (url==='suggest') return new Promise(resolve=>{
      window.finishSearch=()=>resolve({ok:true,body:{candidates:cards.slice(0,1).map(c=>({...c}))}});
    });
    return post(url,body,...args);
  };
}"""


def preview_during_search(page):
    load(page)
    page.evaluate("""() => {
      const W=DecimusWalk, post=W.post;
      W.post=(url,body,...args)=>{
        if (url==='hint') return Promise.resolve({ok:true,body:{candidates:cards}});
        if (url==='suggest') return new Promise(resolve=>{
          window.finishSearch=()=>resolve({ok:true,body:{candidates:[cards[1]]}});
        });
        return post(url,body,...args);
      };
    }""")
    page.locator(".walk-mark--find").click()
    page.wait_for_selector(".walk-found__card")
    choose(page, 0)


def test_preview_waits_for_search_before_checking_class_without_racing_model_lock(browser_page):
    page = browser_page
    preview_during_search(page)
    assert page.evaluate("levelCalls.length") == 0
    assert page.locator(".walk-sheet__why").inner_text() == (
        "walk.sheet.class_review.waiting_search"
    )
    page.evaluate("finishSearch()")
    page.wait_for_function("levelCalls.length===1")
    assert page.evaluate("levelCalls[0].code") == "SYN01"
    resolve(page, level="D1")
    page.get_by_role("button", name="Save", exact=True).click()
    page.wait_for_function("ops.length===1")
    assert page.evaluate("[ops[0].code,ops[0].level]") == ["SYN01", "D1"]


def test_finishing_search_does_not_override_manual_class(browser_page):
    page = browser_page
    preview_during_search(page)
    page.get_by_role("button", name="walk.sheet.class_review.manual", exact=True).click()
    page.locator('[data-manual-class="D2"]').click()
    page.evaluate("finishSearch()")
    page.get_by_role("button", name="Save", exact=True).click()
    page.wait_for_function("ops.length===1")
    assert page.evaluate("levelCalls.length") == 0
    assert page.evaluate("ops[0].level") == "D2"


def test_finishing_search_only_checks_current_preview_selection(browser_page):
    page = browser_page
    preview_during_search(page)
    choose(page, 1)
    assert page.evaluate("levelCalls.length") == 0
    page.evaluate("finishSearch()")
    page.wait_for_function("levelCalls.length===1")
    assert page.evaluate("levelCalls[0].code") == "SYN02"


def test_waiting_class_request_is_discarded_after_closed_form(browser_page):
    page = browser_page
    preview_during_search(page)
    page.evaluate("DecimusWalk.sheet.close(true)")
    page.evaluate("async()=>{finishSearch();await new Promise(resolve=>setTimeout(resolve,0))}")
    assert page.evaluate("levelCalls.length") == 0


@pytest.mark.parametrize("earlier", [None, "ready", "not_established"])
def test_class_waiting_for_search_is_rechecked_on_changed_words(browser_page, earlier):
    """#1430: слова поправили, пока выбранная карточка ждала конца поиска."""
    page = browser_page
    if earlier:
        load(page, same_code=True)
        choose(page, 0)
        page.wait_for_function("levelCalls.length === 1")
        if earlier == "ready":
            resolve(page, level="D1")
        else:
            resolve(page, status="not_established", level=None, need_fact=None)
        page.locator(".walk-area--words").fill("Second observation")
        page.evaluate(PENDING_SEARCH)
        page.get_by_role("button", name="walk.sheet.find_again", exact=True).click()
        page.wait_for_function("!!window.finishSearch")
        page.wait_for_function("document.querySelectorAll('.walk-found__card').length === 1")
        page.locator(".walk-found__card").nth(0).click()
        base = 1
    else:
        load(page, same_code=True)
        page.evaluate(PENDING_SEARCH)
        page.locator(".walk-mark--find").click()
        page.wait_for_function("document.querySelectorAll('.walk-found__card').length === 1")
        page.locator(".walk-found__card").nth(0).click()
        base = 0
    assert page.evaluate("levelCalls.length") == base
    page.locator(".walk-area--words").fill("Different current observation")
    page.evaluate("finishSearch()")
    page.wait_for_function(f"levelCalls.length === {base + 1}")
    assert page.evaluate(f"levelCalls[{base}].words") == "Different current observation"
    assert page.locator(".walk-sheet__why").inner_text() == "walk.sheet.class_review.pending"
    resolve(page, base, level="D1")
    assert page.locator("[data-manual-class]").count() == 0
    assert page.get_by_role("button", name="Save", exact=True).is_enabled()


def test_needs_fact_never_applies_provisional_class_and_answer_is_scoped(browser_page):
    page = browser_page
    load(page)
    choose(page, 0)
    page.wait_for_function("levelCalls.length === 1")
    resolve(
        page,
        status="needs_fact",
        level=None,
        provisional_level="D2",
        need_fact="Synthetic missing fact?",
    )
    assert page.locator("[data-class-feedback]").inner_text().startswith("Synthetic missing fact?")
    assert page.get_by_role("button", name="Save", exact=True).is_disabled()
    facts = page.locator(".walk-class-review__facts")
    facts.press_sequentially("Human answer for the first item")
    assert facts.input_value() == "Human answer for the first item"
    assert page.evaluate("levelCalls.length") == 1  # Typing is not a paid request.
    page.locator("[data-class-check]").click()
    page.wait_for_function("levelCalls.length === 2")
    assert page.evaluate("levelCalls[1].words") == "Synthetic observation"
    assert page.evaluate("levelCalls[1].clarifications") == [
        {"question": "Synthetic missing fact?", "answer": "Human answer for the first item"}
    ]
    resolve(page, 1, level="D1")
    page.get_by_role("button", name="Save", exact=True).click()
    page.wait_for_function("ops.length === 1")
    assert page.evaluate("ops[0].level") == "D1"
    assert page.evaluate("ops[0].words") == "Synthetic observation\nHuman answer for the first item"


@pytest.mark.parametrize("same_code", [False, True])
def test_late_reply_cannot_cross_item_or_override_manual_class(browser_page, same_code):
    page = browser_page
    load(page, same_code=same_code)
    choose(page, 0)
    page.wait_for_function("levelCalls.length === 1")
    page.locator(".walk-found__card").nth(1).click()
    page.wait_for_function("levelCalls.length === 2")
    resolve(page, 0, level="D2")
    assert page.get_by_role("button", name="Save", exact=True).is_disabled()
    page.get_by_role("button", name="walk.sheet.class_review.manual", exact=True).click()
    page.locator('[data-manual-class="D2"]').click()
    resolve(page, 1, level="D1")
    page.get_by_role("button", name="Save", exact=True).click()
    page.wait_for_function("ops.length === 1")
    assert (page.evaluate("ops[0].code"), page.evaluate("ops[0].level")) == (
        "SYN01" if same_code else "SYN02",
        "D2",
    )


def test_model_zero_reading_is_not_a_fact_until_explicit_confirmation(browser_page):
    page = browser_page
    load(page, reading=0)
    choose(page, 0)
    assert page.evaluate("levelCalls") == []
    assert page.locator(".walk-input--reading").input_value() == "0"
    assert page.get_by_role("button", name="Save", exact=True).is_disabled()
    assert not page.locator("[data-reading-confirm]").is_checked()
    page.locator("[data-reading-confirm]").check()
    page.wait_for_function("levelCalls.length === 1")
    body = page.evaluate("levelCalls[0]")
    assert body["reading_c"] == 0 and body["reading_confirmed"] is True
    assert body["reading_source"] == "model"
    page.locator(".walk-input--reading").fill("5")
    assert not page.locator("[data-reading-confirm]").is_checked()
    resolve(page, 0, level="D2")
    assert page.get_by_role("button", name="Save", exact=True).is_disabled()
    page.locator("[data-reading-confirm]").check()
    page.wait_for_function("levelCalls.length === 2")
    assert page.evaluate("levelCalls[1].reading_source") == "human"
    assert page.evaluate("levelCalls[1].reading_c") == 5


@pytest.mark.parametrize("change", ["words", "run", "edition"])
def test_late_reply_cannot_cross_changed_facts_or_server_context(browser_page, change):
    page = browser_page
    load(page)
    choose(page, 0)
    page.wait_for_function("levelCalls.length === 1")
    if change == "words":
        page.locator(".walk-area--words").fill("Changed human facts")
    elif change == "run":
        page.evaluate("DecimusWalk.state.data.run_id='other-run'")
    else:
        page.evaluate("DecimusWalk.state.data.checklist_version='other-edition'")
    resolve(page, 0, level="D2")
    # Force a normal UI refresh after simulated server data update.
    if change != "words":
        page.locator(".walk-area--words").fill("Changed human facts")
    assert page.get_by_role("button", name="Save", exact=True).is_disabled()
    assert page.evaluate("ops") == []


def test_human_item_facts_survive_switch_without_becoming_another_items_facts(browser_page):
    page = browser_page
    load(page)
    choose(page, 0)
    page.locator(".walk-class-review__facts").fill("Only the first item's human fact")
    page.locator(".walk-found__card").nth(1).click()
    page.wait_for_function("levelCalls.length === 2")
    assert "Only the first" not in page.evaluate("levelCalls[1].words")
    saved = page.evaluate("lastDraft.class_facts")
    assert any(
        entry["code"] == "SYN01" and entry["answer"] == "Only the first item's human fact"
        for entry in saved
    )


@pytest.mark.parametrize(
    "result",
    [
        {"level": "D9"},
        {"level": None},
        {"criteria_hash": ""},
        {"code": "SYN02"},
        {"photo_refs": []},
    ],
)
def test_malformed_or_mismatched_ready_never_falls_back_to_coarse_class(browser_page, result):
    page = browser_page
    load(page)
    choose(page, 0)
    page.wait_for_function("levelCalls.length === 1")
    resolve(page, **result)
    assert page.get_by_role("button", name="Save", exact=True).is_disabled()
    assert (
        "walk.sheet.class_review.unavailable" in page.locator("[data-class-feedback]").inner_text()
    )
    page.get_by_role("button", name="walk.sheet.class_review.manual", exact=True).click()
    page.locator('[data-manual-class="D1"]').click()
    page.get_by_role("button", name="Save", exact=True).click()
    page.wait_for_function("ops.length === 1")
    assert page.evaluate("ops[0].level") == "D1"


def test_manual_catalogue_keeps_other_zones_available_before_class(browser_page):
    from test_web_proofread_browser import ROOT

    page = browser_page
    load(page)
    choose(page, 0)
    page.add_script_tag(path=str(ROOT / "src/web/static/walk-menu.js"))
    page.get_by_role("button", name="walk.sheet.pick_manual", exact=True).click()
    # A point from another zone remains in the unfiltered manual catalogue.
    option = page.locator(".walk-search__list button").filter(has_text="Synthetic second item")
    if not option.count():
        option = page.locator(".walk-menu button").filter(has_text="Synthetic second item")
    assert option.count() == 1
    option.click()
    assert page.locator(".walk-found__card.is-on").inner_text().startswith("Item 2")
    assert page.get_by_role("button", name="Save", exact=True).is_disabled()


def test_extra_question_and_answer_do_not_change_primary_class_or_reading(browser_page):
    page = browser_page
    load(page)
    choose(page, 0)
    resolve(page, level="D1")
    page.locator(".walk-found__row").filter(has_text="Synthetic second item").locator(
        ".walk-found__also"
    ).click()
    confirm_assignment(page, 0)
    confirm_assignment(page, 1)
    page.wait_for_function("levelCalls.length === 2")
    assert page.evaluate("levelCalls[1].words") == ""
    resolve(
        page,
        1,
        status="needs_fact",
        level=None,
        provisional_level="D2",
        need_fact="Fact for second item only?",
    )
    extra = page.locator('[data-class-review="SYN02"]')
    primary = page.locator('[data-class-review="SYN01"]')
    assert "Fact for second item" in extra.inner_text()
    assert "Fact for second item" not in primary.inner_text()
    assert page.get_by_role("button", name="Save 2", exact=True).is_disabled()
    extra.locator(".walk-class-review__facts").press_sequentially("Only second-item answer")
    extra.locator("[data-class-check]").click()
    page.wait_for_function("levelCalls.length === 3")
    assert page.evaluate("levelCalls[2].words") == ""
    assert page.evaluate("levelCalls[2].clarifications") == [
        {"question": "Fact for second item only?", "answer": "Only second-item answer"}
    ]
    assert page.evaluate("levelCalls[2].reading_c") is None
    resolve(page, 2, level="D2")
    page.get_by_role("button", name="Save 2", exact=True).click()
    page.wait_for_function("ops.length === 2 && !document.querySelector('.walk-sheet')")
    assert [(op["code"], op["level"]) for op in page.evaluate("ops")] == [
        ("SYN01", "D1"),
        ("SYN02", "D2"),
    ]
    assert page.evaluate("ops[1].words") == "Only second-item answer"
    assert "Synthetic observation" not in page.evaluate("ops[1].words")


def test_each_selected_item_confirms_its_own_reading_without_copying_primary_number(browser_page):
    page = browser_page
    load(page, reading=0, second_reading=8)
    choose(page, 0)
    page.locator("[data-reading-confirm]").check()
    page.wait_for_function("levelCalls.length === 1")
    resolve(page, level="D1")
    page.locator(".walk-found__row").filter(has_text="Synthetic second item").locator(
        ".walk-found__also"
    ).click()
    confirm_assignment(page, 0)
    confirm_assignment(page, 1)
    extra = page.locator('[data-class-review="SYN02"]')
    assert extra.locator("[data-extra-reading]").input_value() == "8"
    assert page.evaluate("levelCalls.length") == 1
    extra.locator("[data-extra-reading]").fill("9")
    extra.locator("[data-extra-reading-confirm]").check()
    page.wait_for_function("levelCalls.length === 2")
    assert page.evaluate("levelCalls[0].reading_c") == 0
    assert page.evaluate("levelCalls[0].reading_source") == "model"
    assert page.evaluate("levelCalls[1].reading_c") == 9
    assert page.evaluate("levelCalls[1].reading_source") == "human"
    resolve(page, 1, level="D2")
    page.get_by_role("button", name="Save 2", exact=True).click()
    page.wait_for_function("ops.length === 2 && !document.querySelector('.walk-sheet')")
    assert [op["reading_c"] for op in page.evaluate("ops")] == [0, 9]


def test_endpoint_failure_keeps_explicit_manual_class_available(browser_page):
    page = browser_page
    load(page)
    choose(page, 0)
    page.wait_for_function("levelCalls.length === 1")
    page.evaluate(
        "levelReply(0,{status:'unavailable',level:null,message:'Synthetic unavailable'},false)"
    )
    assert "Synthetic unavailable" in page.locator("[data-class-feedback]").inner_text()
    assert page.get_by_role("button", name="Save", exact=True).is_disabled()
    page.get_by_role("button", name="walk.sheet.class_review.manual", exact=True).click()
    page.locator('[data-manual-class="D2"]').click()
    page.get_by_role("button", name="Save", exact=True).click()
    page.wait_for_function("ops.length === 1")
    assert page.evaluate("ops[0].level") == "D2"


def test_saved_human_facts_restore_only_for_the_same_item_and_evidence(browser_page):
    page = browser_page
    load(page)
    choose(page, 0)
    page.locator(".walk-class-review__facts").fill("Saved human fact")
    page.evaluate("window.savedDraft=JSON.parse(JSON.stringify(lastDraft))")
    page.evaluate("""() => {
      const W=DecimusWalk; W.sheet.close(true);
      W.local.get=key=>key==='synthetic_draft'?savedDraft:null;
      W.sheet.open({mode:'violation'});
    }""")
    assert page.locator(".walk-class-review__facts").input_value() == "Saved human fact"
    page.evaluate("""() => {
      DecimusWalk.sheet.close(true);
      savedDraft.photos=['another-synthetic-ref'];
      DecimusWalk.sheet.open({mode:'violation'});
    }""")
    assert page.locator(".walk-class-review__facts").input_value() == ""
    recovery = page.locator("[data-class-feedback] details")
    recovery.locator("summary").click()
    assert "Saved human fact" in recovery.inner_text()
    recovery.get_by_role(
        "button", name="walk.sheet.class_review.use_saved_facts", exact=True
    ).click()
    assert page.locator(".walk-class-review__facts").input_value() == "Saved human fact"


def test_information_candidate_does_not_enter_normative_class_endpoint(browser_page):
    page = browser_page
    info = {**card("zone_a", "Synthetic reading"), "code": "SYN03", "level": "D0", "reading_c": 0}
    items = [
        {
            "code": "SYN03",
            "q": "Synthetic measurement",
            "label": "Reading 1",
            "process": "Readings",
            "levels": ["D0"],
            "zones": ["zone_a"],
            "measure": True,
        }
    ]
    load_sheet(page, [info], choose=True, confirm=False, items=items, defer_levels=True)
    assert page.evaluate("levelCalls") == []
    page.locator("[data-reading-confirm]").check()
    assert page.evaluate("levelCalls") == []
    page.get_by_role("button", name="Save", exact=True).click()
    page.wait_for_function("ops.length === 1")
    assert page.evaluate("ops[0].level") == "D0"
    assert page.evaluate("ops[0].reading_c") == 0


def test_repeated_clarification_chain_stays_scoped_and_is_saved_as_human_evidence(browser_page):
    page = browser_page
    load(page)
    choose(page, 0)
    resolve(page, status="needs_fact", level=None, need_fact="First synthetic question?")
    page.locator(".walk-class-review__facts").fill("First human answer")
    page.locator("[data-class-check]").click()
    page.wait_for_function("levelCalls.length === 2")
    resolve(page, 1, status="needs_fact", level=None, need_fact="Second synthetic question?")
    assert page.locator(".walk-class-review__facts").input_value() == ""
    page.locator(".walk-class-review__facts").fill("Second human answer")
    page.locator("[data-class-check]").click()
    page.wait_for_function("levelCalls.length === 3")
    chain = [
        {"question": "First synthetic question?", "answer": "First human answer"},
        {"question": "Second synthetic question?", "answer": "Second human answer"},
    ]
    assert page.evaluate("levelCalls[2].clarifications") == chain
    assert page.evaluate("levelCalls[2].words") == "Synthetic observation"
    resolve(page, 2, level="D1")
    page.get_by_role("button", name="Save", exact=True).click()
    page.wait_for_function("ops.length === 1")
    assert page.evaluate("ops[0].class_context") == {
        "clarifications": chain,
        "run_id": "synthetic-run",
        "checklist_version": "synthetic-edition",
        "code": "SYN01",
        "zone": "zone_a",
        "photo_refs": ["synthetic-ref"],
    }
    assert (
        page.evaluate("ops[0].words")
        == "Synthetic observation\nFirst human answer\nSecond human answer"
    )
    assert "question" not in page.evaluate("ops[0].words")


def test_not_established_does_not_create_d0_or_coarse_fallback(browser_page):
    page = browser_page
    load(page)
    choose(page, 0)
    resolve(
        page,
        status="not_established",
        level=None,
        provisional_level=None,
        need_fact=None,
        reason="Synthetic facts do not establish this violation",
    )
    assert (
        "walk.sheet.class_review.not_established"
        in page.locator("[data-class-feedback]").inner_text()
    )
    assert page.get_by_role("button", name="Save", exact=True).is_disabled()
    page.get_by_role("button", name="walk.sheet.class_review.record_deviation", exact=True).click()
    page.locator('[data-manual-class="D1"]').click()
    page.get_by_role("button", name="Save", exact=True).click()
    page.wait_for_function("ops.length === 1")
    assert page.evaluate("ops[0].level") == "D1"


@pytest.mark.parametrize("invalid", [{"clarifications": []}, {"clarification_hash": ""}])
def test_mismatched_clarification_response_cannot_assign_class(browser_page, invalid):
    page = browser_page
    load(page)
    choose(page, 0)
    resolve(page, status="needs_fact", level=None, need_fact="Scoped question?")
    page.locator(".walk-class-review__facts").fill("Scoped answer")
    page.locator("[data-class-check]").click()
    page.wait_for_function("levelCalls.length === 2")
    resolve(page, 1, **invalid)
    assert page.get_by_role("button", name="Save", exact=True).is_disabled()


def test_changed_facts_require_explicit_review_before_reusing_chain(browser_page):
    page = browser_page
    load(page)
    choose(page, 0)
    resolve(page, status="needs_fact", level=None, need_fact="Question about original facts?")
    page.locator(".walk-class-review__facts").fill("Answer about original facts")
    page.locator("[data-class-check]").click()
    page.wait_for_function("levelCalls.length === 2")
    resolve(page, 1, level="D1")
    page.locator(".walk-area--words").fill("Changed human observation")
    assert page.locator("[data-class-check]").is_disabled()
    assert page.get_by_role("button", name="Save", exact=True).is_disabled()
    page.get_by_role("button", name="walk.sheet.class_review.reaffirm", exact=True).click()
    page.locator("[data-class-check]").click()
    page.wait_for_function("levelCalls.length === 3")
    assert page.evaluate("levelCalls[2].words") == "Changed human observation"
    assert page.evaluate("levelCalls[2].clarifications[0].answer") == "Answer about original facts"


def test_chain_uses_one_bounded_budget_without_sending_a_partial_answer(browser_page):
    page = browser_page
    load(page)
    choose(page, 0)
    resolve(page, status="needs_fact", level=None, need_fact="Synthetic question?")
    page.locator(".walk-class-review__facts").fill("x" * 990)
    assert page.locator("[data-class-check]").is_disabled()
    assert page.get_by_role("button", name="Save", exact=True).is_disabled()
    assert page.evaluate("levelCalls.length") == 1
    assert page.locator(".walk-class-review__facts").input_value() == "x" * 990


def test_chain_survives_reload_without_restoring_a_model_class(browser_page):
    page = browser_page
    load(page)
    choose(page, 0)
    resolve(page, status="needs_fact", level=None, need_fact="Synthetic saved question?")
    page.locator(".walk-class-review__facts").fill("Saved human answer")
    page.locator("[data-class-check]").click()
    page.wait_for_function("levelCalls.length === 2")
    resolve(page, 1, level="D1")
    page.evaluate("window.savedDraft=JSON.parse(JSON.stringify(lastDraft))")
    page.evaluate("""() => {
      const W=DecimusWalk; W.sheet.close(true);
      W.local.get=key=>key==='synthetic_draft'?savedDraft:null;
      W.sheet.open({mode:'violation'});
    }""")
    assert page.get_by_role("button", name="Save", exact=True).is_disabled()
    page.locator("[data-class-feedback] summary").first.click()
    assert "Saved human answer" in page.locator("[data-class-feedback]").inner_text()
    page.locator("[data-class-check]").click()
    page.wait_for_function("levelCalls.length === 3")
    assert page.evaluate("levelCalls[2].clarifications") == [
        {"question": "Synthetic saved question?", "answer": "Saved human answer"}
    ]


def test_primary_violation_blank_text_cannot_save_a_checklist_question(browser_page):
    page = browser_page
    load(page)
    choose(page, 0)
    resolve(page, level="D1")
    editor = page.locator("[data-finding-text]")
    editor.fill("   ")
    assert page.get_by_role("button", name="Save", exact=True).is_disabled()
    editor.fill("Human observed condition")
    page.get_by_role("button", name="Save", exact=True).click()
    page.wait_for_function("ops.length === 1")
    assert page.evaluate("ops[0].text") == "Human observed condition"


def test_extra_finding_exposes_full_independent_editable_description(browser_page):
    page = browser_page
    load(page)
    choose(page, 0)
    resolve(page, level="D1")
    page.locator(".walk-found__row").filter(has_text="Synthetic second item").locator(
        ".walk-found__also"
    ).click()
    confirm_assignment(page, 0)
    confirm_assignment(page, 1)
    page.wait_for_function("levelCalls.length === 2")
    resolve(page, 1, level="D2")
    editor = page.locator('[data-extra-text="SYN02"]')
    assert editor.is_visible()
    assert editor.input_value() == "ANOTHER MODEL WORDING"
    editor.fill("")
    assert page.get_by_role("button", name="Save 2", exact=True).is_disabled()
    editor.fill("Human fact for second item only")
    assert page.evaluate("cards[1].wording") == "ANOTHER MODEL WORDING"
    page.get_by_role("button", name="Save 2", exact=True).click()
    page.wait_for_function("ops.length === 2 && !document.querySelector('.walk-sheet')")
    assert [op["text"] for op in page.evaluate("ops")] == [
        "MODEL WORDING MUST NOT BECOME FACTS",
        "Human fact for second item only",
    ]


@pytest.mark.parametrize("status", ["ready", "needs_fact", "not_established"])
def test_reselect_same_item_and_zone_reuses_result_until_explicit_check(browser_page, status):
    page = browser_page
    load(page)
    choose(page, 0)
    page.locator(".walk-found__card").nth(0).click()
    assert page.evaluate("levelCalls.length") == 1  # Pending selection is deduplicated.
    result = {"status": status}
    if status != "ready":
        result.update(
            level=None,
            provisional_level=None,
            need_fact="Synthetic missing fact?" if status == "needs_fact" else None,
        )
    resolve(page, **result)
    page.locator(".walk-found__card").nth(0).click()
    page.get_by_role("button", name="walk.sheet.zone: Zone A", exact=True).first.click()
    page.evaluate("menu.onPick('zone_a')")
    assert page.evaluate("levelCalls.length") == 1
    assert page.get_by_role("button", name="Save", exact=True).is_enabled() == (status == "ready")
    page.locator("[data-class-check]").click()
    page.wait_for_function("levelCalls.length === 2")
    assert page.get_by_role("button", name="Save", exact=True).is_disabled()


def test_repeated_extra_toggle_preserves_ready_result_without_new_request(browser_page):
    page = browser_page
    load(page)
    choose(page, 0)
    resolve(page, level="D1")
    extra_toggle = (
        page.locator(".walk-found__row")
        .filter(has_text="Synthetic second item")
        .locator(".walk-found__also")
    )
    extra_toggle.click()
    confirm_assignment(page, 0)
    confirm_assignment(page, 1)
    page.wait_for_function("levelCalls.length === 2")
    resolve(page, 1, level="D2")
    extra_toggle.click()
    extra_toggle.click()
    assert page.evaluate("levelCalls.length") == 2
    assert page.get_by_role("button", name="Save 2", exact=True).is_enabled()
    page.get_by_role("button", name="Save 2", exact=True).click()
    page.wait_for_function("ops.length === 2")
    assert [op["level"] for op in page.evaluate("ops")] == ["D1", "D2"]


def test_reselect_does_not_discard_explicit_manual_class(browser_page):
    page = browser_page
    load(page)
    choose(page, 0)
    page.get_by_role("button", name="walk.sheet.class_review.manual", exact=True).click()
    page.locator('[data-manual-class="D2"]').click()
    page.locator(".walk-found__card").nth(0).click()
    resolve(page, level="D1")
    assert page.evaluate("levelCalls.length") == 1
    page.get_by_role("button", name="Save", exact=True).click()
    page.wait_for_function("ops.length === 1")
    assert page.evaluate("ops[0].level") == "D2"


def test_extra_reply_while_deselected_does_not_leave_a_stuck_pending_check(browser_page):
    page = browser_page
    load(page)
    choose(page, 0)
    resolve(page, level="D1")
    toggle = (
        page.locator(".walk-found__row")
        .filter(has_text="Synthetic second item")
        .locator(".walk-found__also")
    )
    toggle.click()
    confirm_assignment(page, 0)
    confirm_assignment(page, 1)
    page.wait_for_function("levelCalls.length === 2")
    toggle.click()
    resolve(page, 1, level="D2")
    toggle.click()
    page.wait_for_function("levelCalls.length === 3")
    assert page.get_by_role("button", name="Save 2", exact=True).is_disabled()
    resolve(page, 2, level="D1")
    assert page.get_by_role("button", name="Save 2", exact=True).is_enabled()


@pytest.mark.parametrize("first_status", ["ready", "not_established"])
@pytest.mark.parametrize("same_code", [True, False])
def test_class_is_rechecked_after_words_change_and_repeat_search(
    browser_page, first_status, same_code
):
    page = browser_page
    load(page, same_code=True)
    choose(page, 0)
    page.wait_for_function("levelCalls.length === 1")
    if first_status == "ready":
        resolve(page, level="D1")
    else:
        resolve(page, status="not_established", level=None, need_fact=None)
    page.locator(".walk-area--words").fill("Edited observation")
    # Повторный поиск вернёт тот же код (и второй вариант).
    page.evaluate(
        "(same) => { cards = cards.map(c => Object.assign({}, c, same ? {code:'SYN01'} : {})); }",
        same_code,
    )
    page.get_by_role("button", name="walk.sheet.find_again", exact=True).click()
    page.wait_for_function("!document.querySelector('.walk-found__card.is-on')")
    choose(page, 0)
    page.wait_for_function("levelCalls.length === 2")
    assert page.evaluate("levelCalls[1].words") == "Edited observation"
    resolve(page, 1, level="D1")
    assert page.locator("[data-manual-class]").count() == 0
    assert page.get_by_role("button", name="Save", exact=True).is_enabled()
