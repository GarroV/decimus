/* Registry presentation: existing split-panel components, native modal focus and URL filters. */
(function () {
  "use strict";
  var PERIODS = ["all", "month", "days30", "custom"];

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function readFilter() {
    var q = new URLSearchParams(location.search);
    return {
      template_id: q.get("template_id") || "",
      period: PERIODS.includes(q.get("period")) ? q.get("period") : "all",
      date_from: q.get("date_from") || "",
      date_to: q.get("date_to") || "",
    };
  }
  function locationFor(filter, run) {
    var url = new URL(location.href);
    ["template_id", "period", "date_from", "date_to", "additional_run"].forEach(
      function (k) {
        url.searchParams.delete(k);
      },
    );
    ["template_id", "period", "date_from", "date_to"].forEach(function (k) {
      if (filter[k] && !(k === "period" && filter[k] === "all"))
        url.searchParams.set(k, filter[k]);
    });
    if (run) url.searchParams.set("additional_run", run);
    return url;
  }
  function dates(period, zone) {
    var today = new Intl.DateTimeFormat("en-CA", {
      timeZone: zone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).format(new Date());
    if (period === "all") return { date_from: "", date_to: "" };
    if (period === "month")
      return { date_from: today.slice(0, 8) + "01", date_to: today };
    var from = new Date(today + "T12:00:00Z");
    from.setUTCDate(from.getUTCDate() - 29);
    return { date_from: from.toISOString().slice(0, 10), date_to: today };
  }

  window.DecimusAdditionalRegistry = function (root, tr) {
    var panelKey = null,
      panelScroll = 0,
      focusKey = null;
    function btn(parent, label, action, primary) {
      var b = el(
        "button",
        "sbtn" + (primary ? " sbtn--primary" : ""),
        tr(label),
      );
      b.type = "button";
      b.addEventListener("click", action);
      parent.appendChild(b);
      return b;
    }
    function choose(parent, title, value, choices) {
      var label = el("label", "extra-registry-filter"),
        select = el("select", "input");
      label.appendChild(el("span", "field-label", tr(title)));
      choices.forEach(function (c) {
        var o = el("option", null, c.title);
        o.value = c.id;
        o.selected = c.id === value;
        select.appendChild(o);
      });
      label.appendChild(select);
      parent.appendChild(label);
      return select;
    }
    function dateInput(parent, key, value) {
      var label = el("label", "extra-registry-filter"),
        input = el("input", "input");
      input.type = "date";
      input.value = value || "";
      label.append(el("span", "field-label", tr(key)), input);
      parent.appendChild(label);
      return input;
    }
    function renderList(state, actions) {
      var form = el("form", "extra-registry-filters");
      var template = choose(
        form,
        "checklist",
        state.filter.template_id || "",
        [{ id: "", title: tr("all") }].concat(
          state.boot.filter_templates || [],
        ),
      );
      template.name = "template_id";
      var period = choose(
        form,
        "period",
        state.filter.period || "all",
        PERIODS.map(function (p) {
          return { id: p, title: tr("period." + p) };
        }),
      );
      period.name = "period";
      var range = el("div", "extra-registry-range");
      range.hidden = period.value !== "custom";
      var from = dateInput(range, "date_from", state.filter.date_from),
        to = dateInput(range, "date_to", state.filter.date_to);
      from.name = "date_from";
      to.name = "date_to";
      form.appendChild(range);
      period.addEventListener("change", function () {
        range.hidden = period.value !== "custom";
      });
      var controls = el("div", "extra-registry-controls");
      var show = btn(controls, "apply", function () {});
      show.type = "submit";
      btn(controls, "reset", function () {
        actions.filter({
          template_id: "",
          period: "all",
          date_from: "",
          date_to: "",
        });
      });
      form.appendChild(controls);
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        var bound =
          period.value === "custom"
            ? { date_from: from.value, date_to: to.value }
            : dates(period.value, state.boot.time_zone);
        actions.filter(
          Object.assign(
            { template_id: template.value, period: period.value },
            bound,
          ),
        );
      });
      if (state.boot.conduct && state.boot.templates.length)
        btn(form, "new_run", actions.start, true).classList.add(
          "extra-registry-new",
        );
      root.appendChild(form);
      root.appendChild(el("p", "extra-message"));
      var list = el("section", "split__list extra-registry-list");
      var head = el("div", "extra-registry-head");
      ["date", "checklist", "object", "author", "status"].forEach(function (k) {
        head.appendChild(el("span", null, tr(k)));
      });
      list.appendChild(head);
      state.boot.runs.forEach(function (run) {
        var row = el(
          "a",
          "srow extra-registry-row" +
            (state.run && state.route === "run" && state.run.id === run.id
              ? " is-current"
              : ""),
        );
        row.href = locationFor(state.filter, run.id);
        row.dataset.run = run.id;
        row.addEventListener("click", function (e) {
          if (e.button || e.metaKey || e.ctrlKey || e.altKey || e.shiftKey)
            return;
          e.preventDefault();
          actions.open(run.id);
        });
        var day = new Date(run.started_at).toLocaleDateString(state.boot.lang, {
          timeZone: state.boot.time_zone,
          day: "numeric",
          month: "short",
          year: "numeric",
        });
        row.appendChild(el("span", "extra-row-date", day));
        row.appendChild(el("span", "extra-row-title", run.title));
        var subject = el("span", "srow__main extra-row-subject");
        subject.appendChild(el("b", null, run.subject));
        if (run.context) subject.appendChild(el("small", null, run.context));
        row.appendChild(subject);
        row.appendChild(el("span", "extra-row-author", run.author_name));
        row.appendChild(
          el(
            "span",
            "sbadge extra-row-status" +
              (run.finished_at ? "" : " sbadge--accent"),
            tr(run.finished_at ? "finished" : "running"),
          ),
        );
        list.appendChild(row);
      });
      if (!state.boot.runs.length) {
        var empty = el("div", "sempty");
        empty.append(
          el("p", "sempty__title", tr("empty_filtered")),
          el("p", "sempty__text", tr("empty_hint")),
        );
        list.appendChild(empty);
      }
      root.appendChild(list);
      var pages = el("div", "extra-registry-pages");
      if (state.offset)
        btn(pages, "previous", function () {
          actions.page(-50);
        });
      if (state.boot.runs.length === 50)
        btn(pages, "more", function () {
          actions.page(50);
        });
      root.appendChild(pages);
    }
    function remember() {
      var body = root.querySelector(".extra-drawer .sdrawer__body");
      if (body) {
        panelScroll = body.scrollTop;
        var active = document.activeElement,
          item = active && active.closest("[data-item]");
        focusKey = active
          ? {
              item: item && item.dataset.item,
              text: active.tagName === "BUTTON" ? active.textContent : null,
            }
          : null;
      } else {
        panelScroll = 0;
        focusKey = null;
      }
    }
    function drawer(state, actions, content) {
      if (!["run", "start", "choose"].includes(state.route)) {
        panelKey = null;
        return;
      }
      var key =
        state.route +
        ":" +
        (state.run && state.route === "run"
          ? state.run.id
          : (state.template && state.template.id) || "");
      var same = key === panelKey;
      panelKey = key;
      var modal = el("dialog", "sdrawer extra-drawer");
      modal.setAttribute("aria-label", tr("title"));
      var scrim = el("button", "sdrawer__scrim");
      scrim.type = "button";
      scrim.tabIndex = -1;
      scrim.setAttribute("aria-hidden", "true");
      scrim.addEventListener("click", actions.close);
      var panel = el("section", "sdrawer__panel"),
        header = el("header", "sdrawer__head");
      var title =
        state.route === "run"
          ? state.run.definition.title
          : state.route === "start"
            ? state.template.definition.title
            : tr("new_run");
      var heading = el("h2", "sdrawer__title", title);
      heading.id = "additional-drawer-title";
      modal.setAttribute("aria-labelledby", heading.id);
      header.appendChild(heading);
      var close = el("button", "sdrawer__close", "×");
      close.type = "button";
      close.setAttribute("aria-label", tr("close"));
      close.addEventListener("click", actions.close);
      header.appendChild(close);
      var body = el("div", "sdrawer__body");
      panel.append(header, body);
      modal.append(scrim, panel);
      root.appendChild(modal);
      if (state.route === "choose") {
        var pick = choose(
          body,
          "checklist",
          state.filter.template_id || "",
          state.boot.templates.map(function (t) {
            return { id: t.id, title: t.definition.title };
          }),
        );
        btn(
          body,
          "start",
          function () {
            actions.launch(
              state.boot.templates.find(function (t) {
                return t.id === pick.value;
              }),
            );
          },
          true,
        );
      } else content(body);
      modal.addEventListener("cancel", function (e) {
        e.preventDefault();
        actions.close();
      });
      modal.showModal();
      if (same) {
        body.scrollTop = panelScroll;
        if (focusKey && focusKey.text) {
          var scope = focusKey.item
            ? body.querySelector(
                '[data-item="' + CSS.escape(focusKey.item) + '"]',
              )
            : body;
          var focus =
            scope &&
            Array.from(scope.querySelectorAll("button")).find(function (b) {
              return b.textContent === focusKey.text;
            });
          if (focus) focus.focus({ preventScroll: true });
        }
      }
    }
    return {
      remember: remember,
      renderList: renderList,
      drawer: drawer,
      readFilter: readFilter,
      locationFor: locationFor,
    };
  };
})();
