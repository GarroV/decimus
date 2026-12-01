"""An incomplete technical section must lead auditors to the missing answers."""

from __future__ import annotations

from test_web_walk_ux_browser import STATIC, page  # noqa: F401

from src.web.texts_walk import WALK_TEXTS


def technical(page):  # noqa: F811
    page.add_style_tag(path=str(STATIC / "walk-technical.css"))
    page.evaluate(
        """texts => {
          const W=DecimusWalk;
          W.tx=(key,args)=>Object.entries(args||{}).reduce(
            (text,[name,value])=>text.replace('{'+name+'}',value),texts[key]||key);
          W.state.data={state:'active',run_id:'synthetic',zones:[
            {code:'dining',title:'Synthetic area',recorded:[]}],technical:{
              enabled:true,required_pending:1,total:2,checked:1,checks:[
                {id:'test1',zone:'dining',title:'Unanswered parameter',required:true,
                  status:'pending',item_codes:[]},
                {id:'test2',zone:'dining',title:'Already confirmed',required:true,
                  status:'ok',terminal:true,item_codes:[]}]}};
          window.finished=0; W.finish={ask:()=>finished++};
          W.app={route:'walk',go:route=>{W.app.route=route;W.render();window.scrollTo(0,0)}};
          W.render=()=>{const root=document.querySelector('#walk');root.textContent='';
            if(W.app.route==='technical')W.technical.render(root);
            else root.append(W.technical.attention());
            if(W.technical)W.technical.refresh();};
        }""",
        {key: value["ru"] for key, value in WALK_TEXTS.items()},
    )
    page.add_script_tag(path=str(STATIC / "walk-technical.js"))
    page.evaluate("DecimusWalk.render()")


def test_finish_opens_the_actual_unanswered_list(page):  # noqa: F811
    technical(page)
    page.evaluate("DecimusWalk.finish.ask()")
    dialog = page.get_by_role("dialog", name="Важные пункты", exact=True)
    assert dialog.is_visible()
    assert page.locator("[data-important-check]").count() == 1
    assert "Unanswered parameter" in page.locator("[data-important-check]").inner_text()
    assert "Already confirmed" not in page.locator("[data-important-check]").inner_text()
    assert page.evaluate("finished") == 0
    assert dialog.evaluate("element=>element===document.activeElement")


def test_return_keeps_the_walk_and_complete_checks_allow_native_finish(page):  # noqa: F811
    technical(page)
    page.evaluate("DecimusWalk.finish.ask()")
    page.get_by_role("button", name="‹ Вернуться к обходу", exact=True).click()
    assert page.evaluate("DecimusWalk.app.route") == "walk"
    assert page.locator("#walk-important-overlay").count() == 0
    page.evaluate("DecimusWalk.state.data.technical.required_pending=0;DecimusWalk.finish.ask()")
    assert page.evaluate("finished") == 1


def test_visible_header_entry_opens_all_important_points(page):  # noqa: F811
    technical(page)
    entry = page.locator("[data-important-entry]")
    assert entry.is_visible()
    assert "Нужны ответы: 1" in entry.inner_text()
    assert page.locator("[data-important-check]").count() == 0
    entry.click()
    assert page.get_by_role("dialog", name="Важные пункты", exact=True).is_visible()
    assert page.locator("[data-important-check]").count() == 2


def test_inspection_checkpoint_opens_native_form_in_chosen_physical_zone(page):  # noqa: F811
    technical(page)
    page.add_script_tag(path=str(STATIC / "walk-menu.js"))
    page.evaluate("""() => {
      const W=DecimusWalk;
      W.state.data.items=[{code:'TEST',q:'Equipment',levels:['D1'],zones:['dining']}];
      W.state.data.zones.push({code:'staff',title:'Staff area',recorded:[]});
      Object.assign(W.state.data.technical.checks[0],{
        scope:'inspection',zones:['dining','staff'],item_codes:['TEST']});
      W.sheet={open:options=>{window.nativeForm=options;}};
    }""")
    page.locator("[data-important-entry]").click()
    page.locator("[data-important-check]").first.click()
    page.get_by_role("button", name="Есть замечание…", exact=True).click()
    assert page.get_by_text("Где обнаружено замечание?", exact=True).is_visible()
    page.get_by_role("button", name="Staff area", exact=True).click(timeout=1500)
    assert page.evaluate("nativeForm.zone") == "staff"
    assert page.evaluate("nativeForm.code") == "TEST"


def test_issue_item_menu_can_cancel_and_choose_before_the_zone_menu(page):  # noqa: F811
    technical(page)
    page.add_script_tag(path=str(STATIC / "walk-menu.js"))
    page.evaluate("""() => {
      const W=DecimusWalk;
      W.state.data.items=[{code:'FIRST',q:'First parameter',levels:['D1'],zones:['dining']},
        {code:'SECOND',q:'Second parameter',levels:['D1'],zones:['dining']}];
      W.state.data.zones.push({code:'staff',title:'Staff area',recorded:[]});
      Object.assign(W.state.data.technical.checks[0],{
        scope:'inspection',zones:['dining','staff'],item_codes:['FIRST','SECOND']});
      W.sheet={open:options=>{window.nativeForm=options;}};
    }""")
    page.locator("[data-important-entry]").click()
    page.locator("[data-important-check]").first.click()
    page.get_by_role("button", name="Есть замечание…", exact=True).click()
    page.keyboard.press("Escape")
    assert page.locator(".walk-menu").count() == 0
    assert page.locator("#walk-important-overlay").is_visible()
    page.get_by_role("button", name="Есть замечание…", exact=True).click()
    page.get_by_role("button", name="Second parameter", exact=True).click(timeout=1500)
    page.get_by_role("button", name="Staff area", exact=True).click(timeout=1500)
    assert page.evaluate("nativeForm.code") == "SECOND"
    assert page.evaluate("nativeForm.zone") == "staff"
    assert page.locator("#walk-important-overlay").count() == 0


def test_not_applicable_comment_is_editable_and_survives_a_failed_save(page):  # noqa: F811
    technical(page)
    page.evaluate("""() => {
      DecimusWalk.urls={technical:'/synthetic'};
      DecimusWalk.post=(url,body)=>{window.sent=body;
        return Promise.reject(new Error('Failed to fetch'));};
    }""")
    page.locator("[data-important-entry]").click()
    page.locator("[data-important-check]").first.click()
    page.get_by_role("button", name="Не применяется…", exact=True).click()
    field = page.locator(".walk-technical__input")
    field.fill("This fixture has no second appliance.")
    page.get_by_role("button", name="Сохранить причину", exact=True).click()
    page.wait_for_function("window.sent && !DecimusWalk.technical.busy")
    assert page.evaluate("sent.reason") == "This fixture has no second appliance."
    assert field.input_value() == "This fixture has no second appliance."
    assert field.is_editable()


def test_linked_observation_editor_is_not_covered_by_the_checkpoint_dialog(page):  # noqa: F811
    technical(page)
    page.evaluate("""() => {
      const W=DecimusWalk;
      W.state.data.zones[0].recorded=[{n:1,text:'Fixture observation'}];
      W.state.data.technical.checks[0].finding_numbers=[1];
      W.sheet={open:options=>{window.nativeForm=options;}};
    }""")
    page.locator("[data-important-entry]").click()
    page.locator("[data-important-check]").first.click()
    page.get_by_role("button", name="Fixture observation", exact=True).click()
    assert page.locator("#walk-important-overlay").count() == 0
    assert page.evaluate("nativeForm.record.n") == 1
