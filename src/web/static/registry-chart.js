/* «Проверки» (D795): подсветка. График и список работают и без этого файла:
   точки и строки — обычные ссылки, подпись точки — CSS. Скрипт только связывает
   точку графика со строкой списка: наведение на одно подсвечивает другое.
   Слушатели на документе, поставлены один раз — подмена `<main>` (`nav.js`) их не рвёт. */
(function () {
  "use strict";
  if (window.__registryChartBound) return;
  window.__registryChartBound = true;

  function peers(id) {
    if (!id) return [];
    var out = [];
    document.querySelectorAll("[data-id]").forEach(function (el) {
      if (el.dataset.id === id && (el.matches(".rchart__dot, .rchart__dia, .rrow"))) out.push(el);
    });
    return out;
  }

  function mark(el, on) {
    var host = el.closest(".rchart__dot, .rchart__dia, .rrow");
    if (!host) return;
    peers(host.dataset.id).forEach(function (peer) {
      if (peer !== host) peer.classList.toggle("is-hot", on);
    });
  }

  document.addEventListener("mouseover", function (e) { mark(e.target, true); });
  document.addEventListener("mouseout", function (e) { mark(e.target, false); });
  document.addEventListener("focusin", function (e) { mark(e.target, true); });
  document.addEventListener("focusout", function (e) { mark(e.target, false); });
}());
