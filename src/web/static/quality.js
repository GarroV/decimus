// Progressive enhancement for native metric disclosures. The server owns navigation
// and calculations; one read-only history request is shared by this country's metrics.
(function () {
  "use strict";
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
    chart.setAttribute("aria-hidden", "true");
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
    table.appendChild(body); box.appendChild(table);
  }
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
