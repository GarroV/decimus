/* Явные ответы технического контроля: одна проверка и одни находки с обходом. */
(function () {
  "use strict";
  var W = window.DecimusWalk, el = W.el, tx = W.tx;
  var T = W.technical = {zone: "", filter: "all", busy: false, selected: null};
  var overlay = null, continueFinish = null, finishIntent = false;
  var photoDrafts = Object.create(null), photoSequence = 0;
  var photoSaveQueue = Object.create(null), photoSaveErrors = Object.create(null);

  function draftKey(c) { return W.state.data.run_id + ":" + key(c); }
  function photosFor(c) { return photoDrafts[draftKey(c)] || []; }
  function uploadCapture(c, photo) {
    photo.state = "uploading";
    refreshCapture();
    W.photo.compress(photo.file).then(function (blob) {
      return W.photo.upload(blob, photo.run_id);
    }).then(function (ref) {
      photo.ref = ref;
      photo.state = "done";
    }).catch(function (err) {
      photo.state = "failed";
      W.toast(err.message || tx("walk.err.network"), "err");
    }).finally(function () { refreshCapture(); queueCapture(c); });
  }

  function refreshCapture() { W.render(); T.refresh(); }
  function queueCapture(c) {
    var photos = photosFor(c);
    if (!photos.length || !photos.every(function (p) { return p.state === "done" && p.ref; })) return;
    photoSaveQueue[draftKey(c)] = {run: W.state.data.run_id, check: c};
    drainCapture();
  }
  function drainCapture() {
    if (T.busy) return;
    var id = Object.keys(photoSaveQueue)[0];
    if (!id) return;
    var queued = photoSaveQueue[id]; delete photoSaveQueue[id];
    if (queued.run !== W.state.data.run_id) { drainCapture(); return; }
    var c = (data().checks || []).filter(function (row) { return key(row) === key(queued.check); })[0];
    if (!c) { drainCapture(); return; }
    var photos = photosFor(c);
    if (!photos.length || !photos.every(function (p) { return p.state === "done" && p.ref; })) { drainCapture(); return; }
    var refs = (c.photos || []).map(function (p) { return typeof p === "string" ? p : p.ref; }).concat(photos.map(function (p) { return p.ref; }));
    save(c, c.kind === "info" ? "recorded" : "ok", {photos: refs});
  }

  function capture(c) {
    var box = el("div", "walk-photos"), photos = photosFor(c);
    box.appendChild(el("p", "walk-technical__hint", tx("walk.technical.capture_hint")));
    photos.forEach(function (photo) {
      var cell = el("div", "walk-strip__cell");
      cell.appendChild(W.photo.thumb(photo));
      if (photo.state === "uploading") cell.appendChild(el("span", "", tx("walk.photo.uploading")));
      if (photo.state === "failed") cell.appendChild(btn("walk-link", tx("walk.photo.failed"), function () { uploadCapture(c, photo); }));
      cell.appendChild(btn("walk-link", tx("walk.photo.remove"), function () {
        photoDrafts[draftKey(c)] = photos.filter(function (p) { return p !== photo; });
        URL.revokeObjectURL(photo.url);
        refreshCapture();
      }));
      box.appendChild(cell);
    });
    box.appendChild(W.photo.picker(tx("walk.technical.capture"), function (files) {
      if (!writable()) return;
      var current = photosFor(c);
      Array.from(files).slice(0, Math.max(0, 6 - current.length)).forEach(function (file) {
        var photo = {id: ++photoSequence, file: file, url: URL.createObjectURL(file), own: true,
          run_id: W.state.data.run_id, state: "uploading"};
        current.push(photo);
        photoDrafts[draftKey(c)] = current;
        uploadCapture(c, photo);
      });
    }));
    if (photoSaveErrors[draftKey(c)]) {
      box.appendChild(el("p", "walk-technical__hint", photoSaveErrors[draftKey(c)]));
      box.appendChild(btn("walk-btn", tx("walk.technical.capture_retry"), function () { queueCapture(c); }));
    }
    return box;
  }

  function data() { return (W.state.data || {}).technical || {}; }
  function enabled() { return !!data().enabled; }
  function writable() { return W.state.data && !W.state.data.sealed && !T.busy; }
  function key(c) { return c.id + ":" + c.zone; }
  function zone(code) { return (W.state.data.zones || []).filter(function (z) { return z.code === code; })[0]; }
  function zoneTitle(code) { var z = zone(code); return z ? (z.title || z.name || code) : code; }
  function terminal(c) { return c.terminal === true || ["ok", "issue", "recorded", "na"].indexOf(c.status) !== -1; }
  function btn(cls, text, action) { var b = W.button(cls, text, action); b.disabled = !writable(); return b; }

  function save(c, status, extra) {
    if (!writable()) return;
    var runId = W.state.data.run_id;
    var photoKey = runId + ":" + key(c), photoRefs = extra && extra.photos;
    if (photoRefs) delete photoSaveErrors[photoKey];
    var body = Object.assign({run_id: runId, check_id: c.id, zone: c.zone, status: status}, extra || {});
    var revision = W.state.data.revision || data().revision;
    if (revision) body.revision = revision;
    T.busy = true;
    W.render();
    T.refresh();
    W.post(W.urls.technical, body).then(function (res) {
      if (!res.ok) throw new Error((res.body || {}).message || tx("walk.error"));
      if (photoRefs) {
        photoDrafts[photoKey] = (photoDrafts[photoKey] || []).filter(function (photo) {
          if (photoRefs.indexOf(photo.ref) === -1) return true;
          URL.revokeObjectURL(photo.url); return false;
        });
      }
      if (!photoRefs) T.selected = null;
      W.haptic("success");
      if (W.state.data.run_id === runId) W.apply(res.body);
      W.toast(tx("walk.technical.saved"));
    }).catch(function (err) {
      if (photoRefs) photoSaveErrors[photoKey] = err.message === "Failed to fetch" ? tx("walk.err.network") : err.message;
      W.haptic("error");
      W.toast(err.message === "Failed to fetch" ? tx("walk.err.network") : err.message, "err");
    }).finally(function () { T.busy = false; W.render(); T.refresh(); drainCapture(); });
  }

  function finding(n) {
    var found = null;
    (W.state.data.zones || []).some(function (z) {
      return (z.recorded || []).some(function (r) { if (r.n === n) { found = {record: r, zone: z.code}; return true; } return false; });
    });
    return found;
  }

  function hasViolationLevel(code) {
    var item = (W.state.data.items || []).filter(function (i) { return i.code === code; })[0];
    return !!(item && (item.levels || []).some(function (level) { return /^D[1-3]$/.test(level); }));
  }

  function analysisPhotos(c) {
    var refs = (c.photos || []).map(function (p) { return typeof p === "string" ? p : p.ref; });
    (c.finding_numbers || []).forEach(function (n) {
      var f = finding(n);
      if (f) (f.record.photos || []).forEach(function (p) { refs.push(p.ref); });
    });
    return refs.filter(function (ref, i, all) { return ref && all.indexOf(ref) === i; }).slice(0, 6);
  }
  T.analyze = function (id, area) {
    var c = (data().checks || []).filter(function (row) { return row.id === id && row.zone === area; })[0];
    if (!c || !writable()) return;
    var refs = analysisPhotos(c);
    if (!refs.length) return;
    var code = (c.item_codes || []).filter(hasViolationLevel)[0];
    T.close();
    W.sheet.open({mode: "violation", code: code, hint: c.zone,
      zone: c.scope === "inspection" ? null : c.zone, photos: refs, analyze: true,
      onSaved: function () { T.open(); T.selected = key(c); T.refresh(); }});
  };

  function addRecord(c, mode) {
    mode = mode || (c.kind === "info" ? "measure" : "violation");
    function open(code) {
      var areas = c.zones || [c.zone];
      function inZone(physicalZone) {
      T.close();
      W.sheet.open({mode: mode, zone: physicalZone, code: code, onSaved: function (payload, operations) {
        if (!payload || payload.run_id !== W.state.data.run_id) return;
        var check = (data().checks || []).filter(function (row) { return key(row) === key(c); })[0];
        T.open();
        if (!check) return;
        var candidates = (check.candidate_finding_numbers || []).filter(function (number) {
          var record = finding(number);
          return record && operations.some(function (op) {
            return (op.op === "add" || op.op === "edit") && op.code === record.record.code &&
              op.zone === record.zone && (!op.text || op.text === record.record.text);
          });
        });
        if (candidates.length) save(check, mode === "measure" ? "recorded" : "issue", {finding_numbers: candidates});
        else { T.selected = key(c); T.refresh(); }
      }});
      }
      if (c.scope === "inspection" && areas.length > 1) {
        W.menu.open({title: tx("walk.technical.issue_zone"), options: areas.map(function (z) {
          return {label: zoneTitle(z), value: z};
        }), onPick: inZone});
      } else inZone(areas[0] || c.zone);
    }
    var codes = c.item_codes || [];
    if (mode === "violation") codes = codes.filter(hasViolationLevel);
    if (codes.length === 1) { open(codes[0]); return; }
    W.menu.open({title: tx("walk.technical.choose_item"), options: codes.map(function (code) {
      var item = (W.state.data.items || []).filter(function (i) { return i.code === code; })[0];
      return {label: item ? (item.label ? item.label + " · " : "") + item.q : c.title, value: code};
    }), onPick: open});
  }

  function card(c) {
    var node = el("article", "walk-technical__check is-" + c.status);
    node.setAttribute("data-technical-check", key(c));
    var top = el("div", "walk-technical__meta");
    top.appendChild(el("span", "", tx("walk.technical.status." + c.status)));
    top.appendChild(el("span", "", tx(c.required ? "walk.technical.required" : "walk.technical.optional")));
    node.appendChild(top);
    node.appendChild(el("h3", "walk-technical__title", c.title));
    if (c.applicability) node.appendChild(el("p", "walk-technical__hint", c.applicability));
    if (c.guidance) {
      var d = el("details", "walk-technical__guidance");
      d.appendChild(el("summary", "", tx("walk.technical.guidance")));
      d.appendChild(el("p", "", c.guidance));
      node.appendChild(d);
    }
    if (c.reason) node.appendChild(el("p", "walk-technical__reason", c.reason));
    (c.photos || []).forEach(function (photo) {
      var ref = typeof photo === "string" ? photo : photo.ref;
      if (ref) node.appendChild(W.photo.thumb({ref: ref, own: true, url: photo.data}));
    });
    (c.finding_numbers || []).forEach(function (n) {
      var f = finding(n);
      if (f) node.appendChild(btn("walk-link", f.record.text, function () { T.close(); W.sheet.open(f); }));
    });
    if (!W.state.data.sealed) {
      var actions = el("div", "walk-technical__actions");
      if (c.status !== "issue" && c.status !== "recorded" && c.status !== "ok" && !c.requires_photo) {
        actions.appendChild(btn("walk-btn", tx("walk.technical.ok"), function () { save(c, "ok"); }));
      }
      if (c.kind === "info" || (c.requires_photo && !terminal(c))) node.appendChild(capture(c));
      if (!terminal(c)) {
        if (!(c.kind === "info" || c.requires_photo) && (c.item_codes || []).some(hasViolationLevel)) actions.appendChild(btn("walk-link", tx("walk.technical.issue"), function () { addRecord(c, "violation"); }));
      }
      if (analysisPhotos(c).length) actions.appendChild(btn("walk-btn", tx("walk.technical.analyze"), function () { T.analyze(c.id, c.zone); }));
      if (terminal(c) && !c.auto_linked) actions.appendChild(btn("walk-link", tx("walk.technical.reset"), function () { save(c, "pending"); }));
      node.appendChild(actions);
    }
    return node;
  }

  function progress() {
    var box = el("div", "walk-technical__progress");
    box.appendChild(el("strong", "", tx("walk.technical.progress", {done: data().checked || 0, total: data().total || 0})));
    box.appendChild(el("span", "", tx("walk.technical.remaining", {count: data().required_pending || 0})));
    var meter = el("progress");
    meter.max = data().total || 1;
    meter.value = data().checked || 0;
    meter.setAttribute("aria-label", tx("walk.technical.title"));
    box.appendChild(meter);
    return box;
  }

  T.close = function () {
    if (overlay) overlay.remove();
    overlay = null;
    document.documentElement.classList.remove("has-important");
    document.removeEventListener("keydown", modalKeys);
  };

  function modalKeys(event) {
    if (!overlay || document.querySelector(".walk-menu")) return;
    if (event.key === "Escape") { T.close(); return; }
    if (event.key !== "Tab") return;
    var controls = Array.from(overlay.querySelectorAll("button:not(:disabled),textarea,input,select"));
    if (!controls.length) return;
    var first = controls[0], last = controls[controls.length - 1];
    if (event.shiftKey && (document.activeElement === first || document.activeElement === overlay.firstChild)) {
      event.preventDefault(); last.focus();
    } else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
  }

  T.open = function (fromFinish) {
    if (!enabled()) return;
    T.close(); T.selected = null;
    finishIntent = fromFinish === true;
    T.filter = finishIntent ? "pending" : "all";
    overlay = el("div", "walk-important-overlay");
    overlay.id = "walk-important-overlay";
    document.body.appendChild(overlay);
    document.documentElement.classList.add("has-important");
    document.addEventListener("keydown", modalKeys);
    T.refresh(); overlay.firstChild.focus();
  };

  T.requireCompletion = function () { T.open(true); };
  T.entry = function () { return null; };

  function answered() { return (data().checks || []).filter(terminal).length; }
  function countLabel() { return answered() + "/" + (data().total || 0); }
  function tone() { return answered() === data().total ? " is-complete" : data().required_pending > 0 ? " is-needed" : " is-optional"; }

  T.marker = function () {
    var button = W.button("walk-important-marker" + tone(), null, function () { T.open(); });
    if (!enabled()) { button.hidden = true; return button; }
    button.setAttribute("aria-label", tx("walk.technical.title") + " · " + countLabel());
    button.appendChild(el("span", "walk-important-marker__bar"));
    button.appendChild(el("span", "", countLabel()));
    return button;
  };

  T.attention = function () {
    if (!enabled()) return null;
    var button = W.button("walk-important-entry" + tone(), null, function () { T.open(); });
    button.setAttribute("data-important-entry", "");
    button.appendChild(el("span", "walk-important-entry__icon", answered() === data().total ? "✓" : "!"));
    var label = el("span", "walk-important-entry__label");
    label.appendChild(el("strong", "", tx("walk.technical.title")));
    label.appendChild(el("small", "", tx(answered() === data().total ? "walk.technical.answers_complete" :
      data().required_pending ? "walk.technical.answers_needed" : "walk.technical.answers_optional", {count: data().required_pending || 0})));
    button.appendChild(label);
    button.appendChild(el("strong", "walk-important-entry__count", countLabel()));
    button.appendChild(el("span", "", "›"));
    return button;
  };

  T.refresh = function () {
    if (!overlay) return;
    overlay.textContent = "";
    var dialog = el("section", "walk-important-dialog");
    dialog.setAttribute("role", "dialog"); dialog.setAttribute("aria-modal", "true");
    dialog.setAttribute("aria-labelledby", "walk-important-title"); dialog.tabIndex = -1;
    var header = el("header", "walk-important-head");
    var top = el("div", "walk-important-head__top");
    top.appendChild(W.button("walk-link", T.selected ? "‹ " + tx("walk.technical.back_list") : "‹ " + tx("walk.technical.return"), function () {
      if (T.selected) { T.selected = null; T.refresh(); } else T.close();
    }));
    var close = W.button("walk-important-close", "×", T.close);
    close.setAttribute("aria-label", tx("walk.sheet.close")); top.appendChild(close); header.appendChild(top);
    var check = (data().checks || []).filter(function (c) { return key(c) === T.selected; })[0];
    var heading = el("h1", "walk-app__title", check ? check.title : tx("walk.technical.title"));
    heading.id = "walk-important-title"; header.appendChild(heading);
    if (!check) {
      header.appendChild(el("p", "walk-technical__hint", tx(finishIntent ? "walk.technical.finish_list_hint" : "walk.technical.list_hint", {count: data().required_pending || 0})));
      header.appendChild(progress());
      var tabs = el("div", "walk-important-tabs");
      ["all", "pending"].forEach(function (value) {
        var tab = W.button("walk-pill", tx("walk.technical.filter." + value), function () { T.filter = value; T.refresh(); });
        tab.setAttribute("aria-pressed", String(T.filter === value)); tabs.appendChild(tab);
      }); header.appendChild(tabs);
    }
    dialog.appendChild(header);
    var body = el("div", "walk-important-body");
    if (check) {
      body.appendChild(el("p", "walk-technical__hint", check.scope === "inspection" ? tx("walk.technical.whole_inspection") : zoneTitle(check.zone)));
      var detail = card(check);
      var repeated = detail.querySelector("h3"); if (repeated) repeated.remove();
      var guidance = detail.querySelector("details"); if (guidance) guidance.open = true;
      body.appendChild(detail);
    } else {
      (data().checks || []).filter(function (c) { return T.filter === "all" || !terminal(c); }).forEach(function (c) {
        var row = W.button("walk-important-row", null, function () { T.selected = key(c); T.refresh(); });
        row.setAttribute("data-important-check", key(c));
        row.appendChild(el("span", "walk-important-row__icon" + (terminal(c) ? " is-answered" : ""), terminal(c) ? c.status === "issue" ? "!" : "✓" : ""));
        var title = el("span", "walk-important-row__label", c.title);
        title.appendChild(el("small", "", tx("walk.technical.status." + c.status)));
        row.appendChild(title); row.appendChild(el("span", "", "›")); body.appendChild(row);
      });
    }
    dialog.appendChild(body);
    if (!check) {
      var foot = el("footer", "walk-important-foot");
      foot.appendChild(el("p", "walk-technical__hint", tx(data().required_pending ? "walk.technical.remaining" : "walk.technical.answers_complete", {count: data().required_pending || 0})));
      var next = W.button("walk-btn", tx("walk.technical.continue_finish"), function () { T.close(); if (continueFinish) continueFinish(); });
      next.disabled = data().required_pending > 0 || T.busy; foot.appendChild(next); dialog.appendChild(foot);
    }
    overlay.appendChild(dialog);
  };

  function select(label, options, value, change) {
    var wrap = el("label", "walk-technical__select-label", label);
    var input = el("select", "walk-technical__select");
    options.forEach(function (o) { var opt = el("option", "", o.title); opt.value = o.value; input.appendChild(opt); });
    input.value = value;
    input.addEventListener("change", function () { change(input.value); W.render(); });
    wrap.appendChild(input);
    return wrap;
  }

  T.render = function (root) {
    root.appendChild(W.button("walk-link", "‹ " + tx("walk.sheet.back"), function () { W.app.go("walk"); }));
    root.appendChild(el("h1", "walk-app__title", tx("walk.technical.title")));
    root.appendChild(el("p", "walk-technical__hint", tx("walk.technical.subtitle")));
    if (!enabled()) { W.app.go("walk"); return; }
    root.appendChild(progress());
    var filters = el("div", "walk-technical__filters");
    var zones = [{value: "", title: tx("walk.technical.all_zones")}];
    (W.state.data.zones || []).forEach(function (z) { if ((data().checks || []).some(function (c) { return c.zone === z.code; })) zones.push({value: z.code, title: zoneTitle(z.code)}); });
    filters.appendChild(select(tx("walk.technical.zone"), zones, T.zone, function (v) { T.zone = v; }));
    filters.appendChild(select(tx("walk.technical.show"), ["pending", "all", "issue"].map(function (v) { return {value: v, title: tx("walk.technical.filter." + v)}; }), T.filter, function (v) { T.filter = v; }));
    root.appendChild(filters);
    var checks = (data().checks || []).filter(function (c) {
      return (!T.zone || c.zone === T.zone) && (T.filter === "all" || (T.filter === "pending" ? !terminal(c) : c.status === "issue"));
    });
    if (!checks.length) root.appendChild(el("p", "walk-technical__hint", tx("walk.technical.empty")));
    var order = (W.state.data.zones || []).map(function (z) { return z.code; });
    checks.sort(function (a, b) { return order.indexOf(a.zone) - order.indexOf(b.zone); });
    var lastZone = null;
    checks.forEach(function (c) {
      if (lastZone !== c.zone) { root.appendChild(el("h2", "walk-technical__zone", zoneTitle(c.zone))); lastZone = c.zone; }
      root.appendChild(card(c));
    });
  };

  // Вернуть к конкретным пропускам до финального просмотра. Сервер проверяет
  // полноту повторно при завершении, независимо от этой подсказки интерфейса.
  if (W.finish && W.finish.ask) {
    var finishAsk = W.finish.ask;
    continueFinish = function () { return finishAsk.apply(W.finish, arguments); };
    W.finish.ask = function () {
      if (enabled() && data().required_pending > 0) {
        T.requireCompletion();
        return;
      }
      return finishAsk.apply(W.finish, arguments);
    };
  }
})();
