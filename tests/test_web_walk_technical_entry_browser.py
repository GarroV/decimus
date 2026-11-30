"""An incomplete technical section must lead auditors to the missing answers."""

from __future__ import annotations

from test_web_walk_ux_browser import STATIC, page  # noqa: F401

from src.web.texts_walk import WALK_TEXTS


def technical(page):  # noqa: F811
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
            else root.append(W.technical.entry());};
        }""",
        {key: value["ru"] for key, value in WALK_TEXTS.items()},
    )
    page.add_script_tag(path=str(STATIC / "walk-technical.js"))
    page.evaluate("DecimusWalk.render()")


def test_finish_refusal_has_a_visible_action_and_opens_unanswered_checks(page):  # noqa: F811
    technical(page)
    page.evaluate("DecimusWalk.technical.zone='other';DecimusWalk.technical.filter='issue'")
    page.evaluate("DecimusWalk.finish.ask()")
    dialog = page.get_by_role("alertdialog")
    assert "Не заполнены обязательные технические параметры: 1" in dialog.inner_text()
    action = dialog.get_by_role("button", name="Заполнить технические параметры", exact=True)
    assert action.is_visible()
    assert action.evaluate("element=>element===document.activeElement")
    assert page.evaluate("finished") == 0
    action.click()
    assert dialog.count() == 0
    assert page.get_by_role("heading", name="Технические параметры", exact=True).is_visible()
    assert page.locator("[data-technical-check]").count() == 1
    assert page.get_by_text("Unanswered parameter", exact=True).is_visible()
    assert page.get_by_text("Already confirmed", exact=True).count() == 0
    assert page.evaluate("DecimusWalk.technical.zone") == ""


def test_return_keeps_the_walk_and_completed_checks_allow_normal_finish(page):  # noqa: F811
    technical(page)
    page.evaluate("DecimusWalk.finish.ask()")
    page.get_by_role("button", name="Вернуться к обходу", exact=True).click()
    assert page.evaluate("DecimusWalk.app.route") == "walk"
    page.evaluate("DecimusWalk.state.data.technical.required_pending=0;DecimusWalk.finish.ask()")
    assert page.evaluate("finished") == 1
    assert page.get_by_role("alertdialog").count() == 0


def test_section_entry_is_explicit_and_opens_a_separate_screen(page):  # noqa: F811
    technical(page)
    assert page.get_by_text("Обязательная часть проверки.", exact=False).is_visible()
    assert page.locator("[data-technical-check]").count() == 0
    page.get_by_role("button", name="Открыть технические параметры", exact=True).click()
    assert page.evaluate("DecimusWalk.app.route") == "technical"
    assert page.locator("[data-technical-check]").count() == 1
