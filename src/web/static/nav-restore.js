// Parser-blocking restoration immediately after the sidebar, before it becomes visible.
(function () {
  "use strict";
  var root = document.documentElement;
  var rail = document.querySelector(".sidenav__list");
  var banner = document.querySelector(".demo-bar");
  if (banner) {
    var measureBanner = function () {
      root.style.setProperty("--demo-bar-h", banner.offsetHeight + "px");
    };
    measureBanner();
    if (window.ResizeObserver) new ResizeObserver(measureBanner).observe(banner);
  }
  try {
    var tail = parseFloat(sessionStorage.getItem("decimus-nav-tail"));
    if (rail && Number.isFinite(tail) && tail >= 0 && tail <= 5000) {
      rail.style.paddingBottom = tail + "px";
    }
    var scroll = Number(sessionStorage.getItem("decimus-nav-scroll"));
    if (rail && Number.isFinite(scroll)) rail.scrollTop = scroll;
    var restored = !rail || !Number.isFinite(scroll) || Math.abs(rail.scrollTop - scroll) <= 1;
    root.dataset.navScrollRestored = String(restored);
    if (restored) delete root.dataset.navRestorePending;
  } catch (_) {}
})();
