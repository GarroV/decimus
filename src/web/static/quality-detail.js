// One selection, with explicit effects and a generation guard for late responses.
(function () {
  "use strict";
  function controller(effects) {
    var generation = 0;
    return function (key) {
      var current = ++generation;
      var target = effects.display(key);
      return effects.load().then(function (data) {
        if (generation === current && target.isConnected) effects.render(target, data, key);
      }).catch(function () {
        if (generation === current && target.isConnected) effects.error(target, key);
      });
    };
  }
  function selectedKey(url, allowed) {
    var key = url.hash.startsWith("#metric-") ? url.hash.slice(8) : (url.searchParams.get("source") || url.searchParams.get("metric") || "lko");
    return allowed.indexOf(key) >= 0 ? key : "lko";
  }
  if (typeof module !== "undefined") module.exports = { controller: controller, selectedKey: selectedKey };
  if (typeof document === "undefined") return;
  var roots = new WeakMap();
  function context() {
    return document.querySelector(".qa-proposal[data-quality-history]:has([data-quality-detail])");
  }
  function state(root) {
    if (roots.has(root)) return roots.get(root);
    var pending;
    var select = controller({
      display: function (key) {
        var template = root.querySelector('template[data-quality-panel-template="' + key + '"]');
        var region = root.querySelector("[data-quality-detail]");
        region.replaceChildren(template.content.cloneNode(true));
        var panel = region.firstElementChild;
        root.querySelectorAll(".qa-indicators [data-quality-choice]").forEach(function (a) {
          if (a.dataset.qualityChoice === panel.dataset.qualityParent) a.setAttribute("aria-current", "true");
          else a.removeAttribute("aria-current");
        });
        var box = panel.querySelector("[data-quality-chart]");
        box.textContent = root.dataset.qualityLoading;
        box.setAttribute("aria-busy", "true");
        return box;
      },
      load: function () {
        if (!pending) pending = fetch(root.dataset.qualityHistory, { credentials: "same-origin", signal: AbortSignal.timeout(25000), headers: { Accept: "application/json" } }).then(function (r) {
          if (!r.ok || r.redirected) throw new Error("history");
          return r.json();
        }).catch(function (error) { pending = null; throw error; });
        return pending;
      },
      render: function (box, data, key) {
        box.removeAttribute("aria-busy");
        window.decimusQualityHistoryDraw(box, root, data.months, key);
        var link = box.parentElement.querySelector("[data-quality-load]");
        if (document.activeElement === link) box.querySelector("summary").focus({ preventScroll: true });
        link.hidden = true;
      },
      error: function (box, key) {
        box.removeAttribute("aria-busy"); box.textContent = "";
        var retry = document.createElement("button"); retry.type = "button";
        retry.textContent = root.dataset.qualityFailed;
        retry.addEventListener("click", function () { select(key); }); box.appendChild(retry);
      }
    });
    roots.set(root, select);
    return select;
  }
  function keyFrom(url, root) {
    return selectedKey(url, Array.from(root.querySelectorAll("[data-quality-panel-template]")).map(function (t) { return t.dataset.qualityPanelTemplate; }));
  }
  document.addEventListener("click", function (event) {
    var link = event.target.closest("a[data-quality-choice], a[data-quality-load]");
    var root = context();
    if (!root || !link || !root.contains(link) || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault(); event.stopImmediatePropagation();
    var url = new URL(link.href);
    var key = keyFrom(url, root);
    var active = root.querySelector("[data-quality-detail] [data-quality-panel]");
    if (active.dataset.qualityPanel !== key || link.hasAttribute("data-quality-load")) {
      // Links are retained controls; source links inside the replaced region need focus restored.
      var source = root.querySelector("[data-quality-detail]").contains(link);
      var y = window.scrollY;
      state(root)(key);
      if (source) {
        var replacement = root.querySelector('[data-quality-detail] [data-quality-choice="' + key + '"]');
        if (replacement) replacement.focus({ preventScroll: true });
      }
      window.scrollTo({ top: y, behavior: "instant" });
      url.searchParams.delete("history");
      history.pushState({ qualitySelection: true }, "", url);
    }
  }, true);
  function init(event) {
    var root = context();
    if (!root) return;
    if (event && event.type === "DOMContentLoaded" && roots.has(root)) return;
    state(root)(keyFrom(new URL(location.href), root));
    if (location.hash.startsWith("#metric-") && (!event || event.type !== "popstate")) {
      root.querySelector("[data-quality-detail]").scrollIntoView({ block: "start" });
    }
  }
  window.addEventListener("popstate", init);
  window.addEventListener("hashchange", init);
  document.addEventListener("DOMContentLoaded", init);
  document.addEventListener("decimus:navigation", init);
  init();
})();
