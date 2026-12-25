// Progressive enhancement for native metric disclosures. The server owns navigation
// and calculations; one read-only history request is shared by this country's metrics.
(function () {
  "use strict";
  function signature(url) {
    var params = new URLSearchParams(url.search);
    params.delete("variant");
    var month = params.get("month");
    if (month && /^\d{4}-\d{2}$/.test(month) && !params.has("from") && !params.has("to")) {
      var pieces = month.split("-"), last = new Date(Date.UTC(Number(pieces[0]), Number(pieces[1]), 0)).getUTCDate();
      params.delete("month");
      params.set("from", month + "-01"); params.set("to", month + "-" + last);
    }
    params.sort();
    return url.origin + url.pathname + "?" + params.toString();
  }
  function withVariant(href, variant) {
    var url = new URL(href, location.href);
    url.searchParams.set("variant", variant);
    return url.pathname + url.search + url.hash;
  }
  // Reuse only a server-rendered view of the same country, dates, language and order.
  // A new GET/POST or leaving this screen replaces the store; no cross-page data cache.
  function localView(href) {
    var target = new URL(href, location.href);
    if (target.origin !== location.origin || target.pathname !== "/quality") return null;
    var main = document.querySelector("main.shell__main");
    var store = main && main.querySelector("[data-quality-view-store]");
    if (!store || signature(target) !== signature(new URL(store.dataset.qualityBase, location.href))) return null;
    var variant = target.searchParams.get("variant") || (target.searchParams.get("country") ? "overview" : "clusters");
    var template = Array.from(store.querySelectorAll("template")).find(function (node) {
      return node.dataset.qualityVariant === variant;
    });
    if (!template) return null;
    var fresh = main.cloneNode(true);
    fresh.querySelector(".qa-proposal").replaceWith(template.content.firstElementChild.cloneNode(true));
    fresh.querySelectorAll(".qa-variants a").forEach(function (link) {
      if (new URL(link.href).searchParams.get("variant") === variant) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    fresh.querySelectorAll("[data-quality-filters] a[href], .qa-sort[href]").forEach(function (link) {
      link.setAttribute("href", withVariant(link.getAttribute("href"), variant));
    });
    fresh.querySelectorAll("[data-quality-country] option").forEach(function (option) {
      var url = new URL(option.value, location.href);
      option.value = withVariant(option.value, url.searchParams.get("country") ? (variant === "metrics" ? "metrics" : "overview") : "compare");
    });
    fresh.querySelectorAll("#quality-compare-sort option").forEach(function (option) {
      option.value = withVariant(option.value, variant);
    });
    fresh.querySelectorAll('input[name="variant"]').forEach(function (input) { input.value = variant; });
    var doc = document.implementation.createHTMLDocument(document.title);
    doc.body.appendChild(fresh);
    return doc;
  }
  if (window.decimusNavigation && window.decimusNavigation.registerLocal) {
    window.decimusNavigation.registerLocal("quality", localView);
  }
  var histories = new WeakMap();
  function element(tag, text, className) {
    var node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  }
  function draw(box, root, months, key) {
    var locale = document.documentElement.lang || "en";
    var number = new Intl.NumberFormat(locale, { maximumFractionDigits: 2, minimumFractionDigits: 2 });
    var integer = new Intl.NumberFormat(locale);
    var date = new Intl.DateTimeFormat(locale, { month: "short", year: "2-digit", timeZone: "UTC" });
    box.replaceChildren();
    var known = months.some(function (m) { return m.values[key] !== null && m.values[key] !== undefined; });
    if (!known) box.appendChild(element("p", root.dataset.qualityEmpty, "qa-muted"));
    var chart = element("div", undefined, "qa-history-bars");
    chart.setAttribute("role", "img");
    chart.setAttribute("aria-label", months.map(function (m) { return date.format(new Date(m.month + "T00:00:00Z")) + ": " + (m.values[key] == null ? "—" : number.format(m.values[key])); }).join("; "));
    var table = element("table", undefined, "qa-history-table");
    var caption = element("caption", root.dataset.qualityValue);
    table.appendChild(caption);
    var head = element("thead"), row = element("tr");
    [root.dataset.qualityPeriod, root.dataset.qualityValue, root.dataset.qualityCoverage, root.dataset.qualityCarried].forEach(function (s) {
      var th = element("th", s); th.scope = "col"; row.appendChild(th);
    });
    head.appendChild(row); table.appendChild(head);
    var body = element("tbody");
    months.forEach(function (m) {
      var value = m.values[key];
      var present = value !== null && value !== undefined;
      var label = date.format(new Date(m.month + "T00:00:00Z"));
      var column = element("div", undefined, "qa-history-column");
      column.appendChild(element("strong", present ? number.format(value) : "—"));
      var rail = element("div", undefined, "qa-history-rail");
      if (present) {
        var bar = element("i"); bar.style.height = String(Math.max(0, Math.min(100, value * 20))) + "%";
        if (m.carried[key]) bar.classList.add("qa-history-carried");
        rail.appendChild(bar);
      }
      column.appendChild(rail); column.appendChild(element("small", label)); chart.appendChild(column);
      var tr = element("tr"), th = element("th", label); th.scope = "row"; tr.appendChild(th);
      [present ? number.format(value) : "—", integer.format(m.coverage[key]) + " / " + integer.format(m.units), integer.format(m.carried[key])].forEach(function (s) { tr.appendChild(element("td", s)); });
      body.appendChild(tr);
    });
    if (known) box.appendChild(chart);
    table.appendChild(body);
    var disclosure = element("details"), summary = element("summary", root.dataset.qualityTable);
    disclosure.appendChild(summary); disclosure.appendChild(table); box.appendChild(disclosure);
  }
  window.decimusQualityHistoryDraw = draw;
  function load(details) {
    var root = document.querySelector("[data-quality-history]");
    var box = details.querySelector("[data-quality-chart]");
    if (!root || !box || box.dataset.loaded || !details.open) return;
    box.replaceChildren(element("p", root.dataset.qualityLoading, "qa-muted"));
    var pending = histories.get(root);
    if (!pending) {
      pending = fetch(root.dataset.qualityHistory, { credentials: "same-origin", signal: AbortSignal.timeout(25000), headers: { Accept: "application/json" } }).then(function (r) {
        if (!r.ok || r.redirected) throw new Error("history");
        return r.json();
      }).catch(function (error) { histories.delete(root); throw error; });
      histories.set(root, pending);
    }
    pending.then(function (data) {
      if (!details.isConnected) return;
      draw(box, root, data.months, details.dataset.qualityMetric); box.dataset.loaded = "true";
    }).catch(function () {
      if (!details.isConnected) return;
      var retry = element("button", root.dataset.qualityFailed, "btn btn--secondary");
      retry.type = "button"; retry.addEventListener("click", function () { load(details); }); box.replaceChildren(retry);
    });
  }
  // Cluster filter: narrow the long pizzeria checklist while typing; the form still submits all checks.
  document.addEventListener("input", function (event) {
    if (!event.target.matches("[data-qc-search]")) return;
    var needle = event.target.value.trim().toLowerCase();
    event.target.closest(".qc-multi__pop").querySelectorAll("[data-qc-item]").forEach(function (item) {
      item.hidden = needle !== "" && item.dataset.qcItem.indexOf(needle) === -1;
    });
  });
  document.addEventListener("toggle", function (event) {
    if (event.target.matches("details[data-quality-metric]")) load(event.target);
  }, true);
  function init() {
    if (!location.hash.startsWith("#metric-")) return;
    var details = document.getElementById(location.hash.slice(1));
    if (details && details.matches("details[data-quality-metric]")) { details.open = true; load(details); }
  }
  document.addEventListener("DOMContentLoaded", init);
  document.addEventListener("decimus:navigation", init);
  window.addEventListener("hashchange", init);
  init();
})();
