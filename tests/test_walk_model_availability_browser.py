"""Отключённая ИИ-кнопка не отправляет запрос, ручные действия остаются обычными."""

from test_web_walk_ux_browser import STATIC, page  # noqa: F401


def test_model_controls_and_setup_notice_use_server_availability(page):  # noqa: F811
    page.evaluate("""() => {
      const W=window.DecimusWalk;
      W.state.data={model_service:{available:false,label:'Space key required',
        help:'Set up key',settings_url:'/administration?tab=spaces'}};
      window.called=0;
      W.root.appendChild(W.modelButton('model','Find',()=>{window.called++;}));
      W.root.appendChild(W.button('manual','Manual',()=>{window.called++;}));
      W.root.appendChild(W.modelNotice());
    }""")
    assert page.locator("[data-model-action]").is_disabled()
    assert not page.locator(".manual").is_disabled()
    assert (
        page.locator("[data-model-notice] a").get_attribute("href") == "/administration?tab=spaces"
    )
    page.locator(".manual").click()
    assert page.evaluate("window.called") == 1
    page.evaluate(
        "document.querySelector('[data-model-action]').dispatchEvent(new MouseEvent('click'))"
    )
    assert page.evaluate("window.called") == 1
