/* Мини-апп как приложение аудитора (D373): главная, начало проверки, настройки, доступ.
 *
 * Обход — один раздел приложения. Этот файл держит всё вокруг него: куда
 * человек попадает при открытии, как возвращается назад и где настройки.
 * Разделы перечислены на главной из ответа сервера (`app.sections`): новый
 * раздел (проверка конкурентов и др.) — это ещё одна карточка и свой экран,
 * а не правка обхода.
 *
 * Навигация — без адресов: экран один, маршрут в памяти (`W.app.route`).
 * «Назад» — системная кнопка Telegram; её обработчик вешается ОДИН раз при
 * загрузке, раньше обработчиков форм, и молчит, пока открыта форма или лист:
 * Telegram зовёт все обработчики по очереди, и форма закрывается своим.
 */
(function () {
  "use strict";

  var W = window.DecimusWalk;
  var tg = W.tg;
  var el = W.el;
  var tx = W.tx;

  /** Подсказки к названию пиццерии: с какого знака и после какой паузы спрашивать. */
  var SUGGEST_MIN = 2;
  var SUGGEST_DELAY_MS = 250;

  /** Куда ведёт «Назад» с каждого экрана. */
  var PARENT = { technical: "walk", walk: "home", start: "home", settings: "home", help: "settings" };

  var A = (W.app = { route: null, busy: false, wiz: null });

  function data() { return W.state.data || {}; }
  function app() { return data().app || {}; }

  function layerOpen() {
    return (W.sheet && W.sheet.isOpen()) || W.state.info || (W.menu && W.menu.isOpen());
  }

  /** Первый экран: идёт проверка — сразу обход, иначе главная. */
  A.start = function () {
    if (A.route !== null) return;
    var d = data();
    A.route = d.state === "active" && !d.sealed ? "walk" : "home";
    if (A.route === "walk" && d.technical && d.technical.enabled &&
        new URLSearchParams(window.location.search).get("screen") === "technical") A.route = "technical";
    if (app().preview && app().preview_default && A.route !== "technical") {
      PARENT.preview = A.route;
      A.previewUrl = new URL(W.urls.app.replace(/\/app$/, "/visual/app/current") +
        "?lang=" + encodeURIComponent(d.lang || "en"), window.location.href).href;
      A.route = "preview";
    }
    if (window.document && window.document.body) window.document.body.classList.toggle("is-working-ui", A.route === "preview");
    A.syncBack();
  };

  A.showsWalk = function () { return A.route === "walk" && data().state === "active"; };

  A.go = function (route) {
    A.route = route;
    if (window.document && window.document.body) window.document.body.classList.toggle("is-working-ui", route === "preview");
    if (route !== "start") A.wiz = null;
    if (route !== "preview") { A.previewFrame = null; A.leaveWorking = null; }
    A.syncBack();
    W.render();
    window.scrollTo(0, 0);
  };

  A.syncBack = function () {
    if (!W.supports("6.1")) return;
    if (A.route && A.route !== "home" && A.route !== "preview") tg.BackButton.show();
    else tg.BackButton.hide();
  };

  function onBack() {
    if (layerOpen()) return;
    A.go(PARENT[A.route] || "home");
  }

  /* ── общие кусочки ─────────────────────────────────────────────────── */

  function head(title, gear) {
    var top = el("header", "walk-app__head");
    if (A.route !== "home") {
      top.appendChild(W.button("walk-sheet__back", "‹ " + tx("walk.sheet.back"), onBack));
    }
    top.appendChild(el("h1", "walk-app__title", title));
    if (gear) {
      top.appendChild(langSelect());
      var g = W.hinted(W.button("walk-app__gear", "⚙", function () { A.go("settings"); }), "settings");
      g.setAttribute("aria-label", tx("walk.app.settings"));
      top.appendChild(g);
    }
    return top;
  }

  function row(label, value, onClick) {
    var r = onClick ? W.button("walk-app__row is-link", null, onClick) : el("div", "walk-app__row");
    r.appendChild(el("span", "walk-app__row-label", label));
    if (value) r.appendChild(el("span", "walk-app__row-value", value));
    if (onClick) r.appendChild(el("span", "walk-app__chev", "›"));
    return r;
  }

  function fail(res) {
    throw new Error((res.body && res.body.message) || tx("walk.error"));
  }

  function act(body) {
    if (A.busy) return Promise.resolve(null);
    A.busy = true;
    return W.post(W.urls.app, body).then(function (res) {
      A.busy = false;
      if (!res.ok) fail(res);
      return res.body;
    }).catch(function (err) {
      A.busy = false;
      W.haptic("error");
      W.toast(err && err.message && err.message !== "Failed to fetch" ? err.message : tx("walk.err.network"), "err");
      return null;
    });
  }

  /* ── главная ───────────────────────────────────────────────────────── */

  function auditCard() {
    var d = data();
    var card = el("section", "walk-app__card");
    card.appendChild(el("h2", "walk-app__card-title", tx("walk.app.audit")));
    if (d.state !== "active" || d.sealed) {
      // Начать проверку можно всегда, когда нет идущей (D392). Сданная для
      // аудитора — как отсутствующая (D400): прошлую карточку не показываем.
      card.appendChild(W.hinted(W.button("walk-mark", tx("walk.app.audit.new"), A.openStart), "start"));
      return card;
    }
    var records = (d.zones || []).reduce(function (n, z) { return n + z.recorded.length; }, 0);
    card.appendChild(el("p", "walk-app__card-unit", d.unit));
    card.appendChild(el("p", "walk-app__card-text", W.day(d.date) + " · " + tx("walk.app.audit.records", { count: records })));
    card.appendChild(W.hinted(W.button("walk-mark", tx("walk.app.audit.continue"), function () { A.go("walk"); }), "continue"));
    if (d.technical && d.technical.enabled && W.technical) {
      card.appendChild(W.button("walk-btn", tx("walk.technical.open"), W.technical.open));
    }
    card.appendChild(W.hinted(W.button("walk-btn", tx("walk.app.audit.new_other"), A.openStart), "start"));
    var cancel = A.cancelButton();
    if (cancel) card.appendChild(cancel);
    return card;
  }

  /** Разделы приложения. Сейчас один; следующий — ещё одна карточка. */
  var SECTIONS = { audit: auditCard };

  A.previewButton = function () {
    if (!app().preview) return null;
    return W.button("walk-btn", tx("walk.app.preview"), function () {
      act({ op: "preview", lang: data().lang }).then(function (body) {
        if (body && body.url) {
          var url = new URL(body.url, window.location.href);
          if (url.origin !== window.location.origin) { W.toast(tx("walk.app.preview.unavailable"), "err"); return; }
          A.previewUrl = url.href;
          PARENT.preview = A.route || "home";
          A.go("preview");
        }
      });
    });
  };

  A.setUiLanguage = function (code) {
    return act({op:"lang",lang:code}).then(function (body) { if (body) W.apply(body); });
  };
  A.refreshWorking = function () {
    return W.post(W.urls.data, (tg && tg.initData) || "", "text/plain").then(function (res) {
      if (!res.ok) throw new Error((res.body && res.body.message) || tx("walk.error"));
      W.apply(res.body);
    });
  };
  A.returnFromPreview = function () {
    if (!W.urls.data) { A.go(PARENT.preview || "home"); return; }
    return A.refreshWorking().then(function () {
      A.go(data().state === "active" && !data().sealed ? "walk" : "home");
    });
  };
  A.openNative = function (action) {
    return A.refreshWorking().then(function () {
      if (action.indexOf("edit:") === 0 && W.sheet) {
        var number = Number(action.slice(5));
        (data().zones || []).some(function (zone) {
          var record = (zone.recorded || []).filter(function (r) { return r.n === number; })[0];
          if (!record) return false;
          W.sheet.open({record:record, zone:zone.code}); return true;
        });
      }
      else if (action === "finish" && W.finish) W.finish.ask();
      else if (action.indexOf("analyze-focus:") === 0 && W.technical) {
        var focus = action.split(":");
        if (focus.length === 3) W.technical.analyze(decodeURIComponent(focus[1]), decodeURIComponent(focus[2]));
      }
      else if (action === "information" && W.openInfo) W.openInfo();
      else if (action === "technical" && W.technical) { PARENT.technical = "preview"; W.technical.open(); }
      else if (action === "settings") { PARENT.settings = "preview"; A.go("settings"); }
      else if ((action === "measurements" || action.indexOf("measurements:") === 0) && W.sheet && W.menu) {
        if (data().state !== "active" || data().sealed) return;
        var area = action === "measurements" ? null : decodeURIComponent(action.slice(13));
        var areas = (data().zones || []).filter(function (z) { return !z.equipment; });
        if (area && !areas.some(function (z) { return z.code === area; })) return;
        var items = (data().items || []).filter(function (i) {
          return i.measure && (!area || !i.zones.length || i.zones.indexOf("*") !== -1 || i.zones.indexOf(area) !== -1);
        });
        W.menu.open({title: tx("walk.sheet.item_measure"), options: items.map(function (i) {
          return {label: i.q, value: i.code};
        }), onPick: function (code) {
          var item = items.filter(function (i) { return i.code === code; })[0];
          if (!item) return;
          function open(zone) { W.sheet.open({mode: "measure", code: code, zone: zone, level: "D0"}); }
          if (area) open(area);
          else W.menu.open({title: tx("walk.sheet.zone"), options: areas.filter(function (z) {
            return !item.zones.length || item.zones.indexOf("*") !== -1 || item.zones.indexOf(z.code) !== -1;
          }).map(function (z) { return {label: z.title, value: z.code}; }), onPick: open});
        }});
      }
      else if (action === "extras" && W.sheet) { W.sheet.open({}); }
      else if (action === "measure" && W.sheet) { W.sheet.open({mode: "measure"}); }
    });
  };

  function previewScreen(root) {
    root.appendChild(W.button("walk-app__legacy-fallback", tx("walk.app.legacy"), function () {
      if (A.leaveWorking) A.leaveWorking();
      else A.returnFromPreview();
    }));
    var frame = el("iframe", "walk-app__preview");
    frame.title = tx("walk.app.preview");
    frame.src = A.previewUrl;
    frame.setAttribute("allow", "camera; microphone");
    frame.setAttribute("sandbox", "allow-scripts allow-same-origin allow-forms allow-downloads allow-modals");
    root.appendChild(frame);
    A.previewFrame = frame;
  }

  A.cancelButton = function () {
    if (data().state !== "active" || data().sealed) return null;
    return W.button("walk-btn walk-btn--danger-quiet", tx("walk.app.cancel"), function () {
      PARENT.cancel = A.route || "home";
      A.cancelRun = data().run_id;
      A.cancelUnit = data().unit;
      A.cancelError = null;
      A.go("cancel");
    });
  };

  function cancelScreen(root) {
    root.appendChild(head(tx("walk.app.cancel")));
    var box = el("section", "walk-app__card");
    box.setAttribute("role", "alertdialog");
    box.setAttribute("aria-label", tx("walk.start.drop_title"));
    box.appendChild(el("h2", "walk-app__card-unit", A.cancelUnit));
    box.appendChild(el("p", "walk-form__note", tx("walk.start.drop_note")));
    if (A.cancelError) box.appendChild(el("p", "walk-form__error", A.cancelError));
    var confirm = W.button("walk-btn walk-btn--danger", tx("walk.app.cancel.confirm"), function () {
      if (A.busy) return;
      A.busy = true;
      W.render();
      W.post(W.urls.start, { op: "drop", run_id: A.cancelRun }).then(function (res) {
        A.busy = false;
        if (!res.ok) {
          A.cancelError = (res.body && res.body.message) || tx("walk.error");
          W.render();
          return;
        }
        var old = data();
        W.apply({ state: "none", lang: old.lang, texts: old.texts, app: old.app });
        A.go("home");
        W.haptic("success");
      }).catch(function () { A.busy = false; A.cancelError = tx("walk.err.network"); W.render(); });
    });
    confirm.disabled = A.busy;
    box.appendChild(confirm);
    var keep = W.button("walk-link", tx("walk.start.keep"), onBack);
    keep.disabled = A.busy;
    box.appendChild(keep);
    root.appendChild(box);
  }

  function home(root) {
    root.appendChild(head("Decimus", !app().preview_only));
    var preview = A.previewButton();
    if (preview) root.appendChild(preview);
    (app().sections || ["audit"]).forEach(function (code) {
      if (SECTIONS[code]) root.appendChild(SECTIONS[code]());
    });
  }

  /* ── настройки ─────────────────────────────────────────────────────── */

  /** Язык в настройках: подпись слева, список справа — одной строкой. */
  function langRow() {
    var box = el("div", "walk-app__row");
    box.appendChild(el("span", "walk-app__row-label", tx("walk.app.lang")));
    box.appendChild(langSelect());
    return box;
  }

  /** Язык интерфейса выпадающим списком кодов в шапке главной (D414, D743): тот же выбор, что в настройках. */
  function langSelect() {
    var sel = W.hinted(el("select", "walk-app__select"), "lang");
    sel.setAttribute("aria-label", tx("walk.app.lang"));
    (app().langs || []).forEach(function (l) {
      var o = el("option", null, l.code.toUpperCase());
      o.value = l.code;
      o.lang = l.code;
      o.title = l.label;
      o.selected = l.code === data().lang;
      sel.appendChild(o);
    });
    sel.addEventListener("change", function () {
      if (sel.value === data().lang) return;
      act({ op: "lang", lang: sel.value }).then(function (body) {
        if (body) W.apply(body);
        else sel.value = data().lang;
      });
    });
    return sel;
  }

  /** Режим «Завершить» (D449): подпись, пилюля на всю ширину и строка пояснения. */
  function finishModeRow() {
    var box = el("div", "walk-app__row walk-app__row--stack");
    box.appendChild(el("span", "walk-app__row-label", tx("walk.app.finish_mode")));
    var pill = el("div", "walk-app__lang walk-app__lang--wide");
    pill.setAttribute("role", "group");
    pill.setAttribute("aria-label", tx("walk.app.finish_mode"));
    ["summary", "report"].forEach(function (mode) {
      var on = (app().finish_mode || "summary") === mode;
      var b = W.button("walk-app__lang-opt" + (on ? " is-on" : ""), tx("walk.app.finish_mode." + mode), function () {
        if (on) return;
        act({ op: "finish_mode", mode: mode }).then(function (body) { if (body) W.apply(body); });
      });
      b.setAttribute("aria-pressed", on ? "true" : "false");
      pill.appendChild(b);
    });
    box.appendChild(pill);
    box.appendChild(el("p", "walk-app__note", tx("walk.app.finish_mode.hint")));
    return box;
  }

  function translateModeRow() {
    var box = el("div", "walk-app__row walk-app__row--stack");
    box.appendChild(el("span", "walk-app__row-label", tx("walk.app.translate_mode")));
    var pill = W.hinted(el("div", "walk-app__lang walk-app__lang--wide"), "translate_mode");
    pill.setAttribute("role", "group");
    pill.setAttribute("aria-label", tx("walk.app.translate_mode"));
    ["button", "auto"].forEach(function (mode) {
      var on = (app().translate_mode || "button") === mode;
      var b = W.button("walk-app__lang-opt" + (on ? " is-on" : ""), tx("walk.app.translate_mode." + mode), function () {
        if (on) return;
        act({ op: "translate_mode", mode: mode }).then(function (body) { if (body) W.apply(body); });
      });
      b.setAttribute("aria-pressed", on ? "true" : "false");
      pill.appendChild(b);
    });
    box.appendChild(pill);
    box.appendChild(el("p", "walk-app__note", tx("walk.app.translate_mode.hint")));
    return box;
  }

  function openWeb(url) {
    var tg = window.Telegram && window.Telegram.WebApp;
    if (tg && tg.openLink) tg.openLink(url);
    else window.open(url, "_blank", "noopener");
  }

  function settings(root) {
    root.appendChild(head(tx("walk.app.settings")));
    var list = el("section", "walk-app__list");
    list.appendChild(row(tx("walk.updates.title"), null, function () { A.go("updates"); }));
    list.appendChild(langRow());
    list.appendChild(finishModeRow());
    list.appendChild(translateModeRow());
    W.hints.settingsRows(list);
    list.appendChild(row(tx("walk.app.help"), null, function () { A.go("help"); }));
    // Остальное подключение — на сайте, в «Настройках» (D447): пароль, Google, бот.
    if (app().settings_url) list.appendChild(row(tx("walk.app.web_settings"), null, function () { openWeb(app().settings_url); }));
    list.appendChild(row(tx("walk.app.version"), app().version || "—"));
    root.appendChild(list);
  }

  function help(root) {
    root.appendChild(head(tx("walk.app.help")));
    root.appendChild(el("p", "walk-app__prose", tx("walk.app.help.text")));
  }

  /* ── начало проверки (D392): те же шаги, что у мастера бота, — полями ── */

  function wizardFresh() {
    return {
      opts: null, loading: false, error: "", field: "",
      form: { checklist: "", unit: "", kind: "", speech: "" },
      suggestions: [], ask: null, confirm: false, replaceOk: false, busy: false,
      timer: null, seq: 0, box: null,
    };
  }

  A.openStart = function () {
    A.wiz = wizardFresh();
    A.go("start");
  };

  function wizardFail(wz, message) {
    wz.busy = false;
    wz.loading = false;
    wz.error = message;
    W.haptic("error");
    if (A.wiz === wz) W.render();
  }

  function loadOptions() {
    var wz = A.wiz;
    wz.loading = true;
    W.post(W.urls.start, { op: "options" }).then(function (res) {
      if (A.wiz !== wz) return;
      if (!res.ok) return wizardFail(wz, (res.body && res.body.message) || tx("walk.error"));
      wz.loading = false;
      wz.opts = res.body;
      // Вид и языки предзаполнены — на экране остаётся то, что нельзя угадать.
      wz.form.kind = res.body.kinds.length ? res.body.kinds[0].code : "";
      wz.form.speech = res.body.default_lang;
      if (res.body.checklists.length === 1) wz.form.checklist = res.body.checklists[0].code;
      W.render();
    }).catch(function () {
      if (A.wiz === wz) wizardFail(wz, tx("walk.err.network"));
    });
  }

  /** Ключ сравнения, как `unit_pick._key` на сервере: без тире и пробелов, латиницей. */
  function unitKey(ix, text) {
    var dashes = new RegExp(ix.dashes, "g");
    var flat = text.replace(dashes, "").replace(/\s+/g, "").toLowerCase();
    var out = "";
    for (var i = 0; i < flat.length; i += 1) {
      var ch = flat.charAt(i);
      out += Object.prototype.hasOwnProperty.call(ix.translit, ch) ? ix.translit[ch] : ch;
    }
    return out;
  }

  /** Подсказки по вхождению прямо в телефоне (D414): без запроса на каждую букву. */
  function localSuggestions(wz, typed) {
    var ix = wz.opts && wz.opts.suggest;
    if (!ix || !ix.units || !ix.units.length) return null;
    var key = unitKey(ix, typed);
    if (!key) return null;
    var found = ix.units.filter(function (u) {
      return u.keys.some(function (k) { return k.indexOf(key) !== -1; });
    }).map(function (u) { return u.name; });
    if (!found.length) return null;
    return found.sort().slice(0, ix.limit);
  }

  /** На каждую букву: сначала свой справочник, мгновенно; пусто — сервер с паузой. */
  function onUnitTyped(wz) {
    window.clearTimeout(wz.timer);
    var typed = wz.form.unit.trim();
    wz.seq += 1;
    if (typed.length < SUGGEST_MIN) { wz.suggestions = []; paintSuggestions(wz); return; }
    var local = localSuggestions(wz, typed);
    if (local) { wz.suggestions = local; paintSuggestions(wz); return; }
    wz.timer = window.setTimeout(function () { askSuggestions(wz); }, SUGGEST_DELAY_MS);
  }

  function askSuggestions(wz) {
    var typed = wz.form.unit.trim();
    wz.seq += 1;
    var seq = wz.seq;
    if (typed.length < SUGGEST_MIN) { wz.suggestions = []; paintSuggestions(wz); return; }
    W.post(W.urls.start, { op: "suggest", name: typed }).then(function (res) {
      if (A.wiz !== wz || wz.seq !== seq || !res.ok) return;
      wz.suggestions = res.body.suggestions || [];
      paintSuggestions(wz);
    }).catch(function () { /* подсказки — удобство: без них название вводится так же */ });
  }

  function paintSuggestions(wz) {
    var box = wz.box;
    if (!box) return;
    box.textContent = "";
    wz.suggestions.forEach(function (name) {
      if (name === wz.form.unit.trim()) return;
      box.appendChild(W.button("walk-chip", name, function () {
        wz.form.unit = name;
        wz.suggestions = [];
        wz.ask = null;
        wz.error = "";
        W.render();
      }));
    });
  }

  function complete(wz) {
    var f = wz.form;
    var needList = wz.opts.checklists.length > 1;
    return !!f.unit.trim() && !!f.kind && !!f.speech && (!needList || !!f.checklist);
  }

  function submit(wz, extra) {
    if (wz.busy) return;
    var f = wz.form;
    var body = { op: "start", checklist: f.checklist, unit: f.unit.trim(), kind: f.kind, speech_lang: f.speech };
    if (wz.replaceOk) body.replace = true;
    if (extra && extra.add_unit) body.add_unit = true;
    wz.busy = true;
    wz.error = "";
    wz.field = "";
    W.render();
    W.post(W.urls.start, body).then(function (res) {
      if (A.wiz !== wz) return;
      wz.busy = false;
      if (res.ok) {
        // Обход новой проверки — сразу: экран данных приходит ответом на старт.
        A.wiz = null;
        A.route = "walk";
        A.syncBack();
        W.haptic("success");
        W.apply(res.body);
        window.scrollTo(0, 0);
        return;
      }
      var b = res.body || {};
      W.haptic("error");
      if (b.need === "unit_new") {
        wz.ask = { name: b.name, message: b.message };
      } else if (b.need === "replace") {
        // Проверка началась в чате, пока человек заполнял поля: спросить, как при идущей.
        wz.opts.state = "running";
        wz.replaceOk = false;
        wz.confirm = true;
      } else {
        wz.error = b.message || tx("walk.error");
        wz.field = b.field || "";
      }
      W.render();
    }).catch(function () {
      if (A.wiz === wz) wizardFail(wz, tx("walk.err.network"));
    });
  }

  function onGo(wz) {
    if (!complete(wz) || wz.busy) return;
    // Идущая проверка стирается новой (T052): спросить, а не заменить молча.
    if (wz.opts.state === "running" && !wz.replaceOk) { wz.confirm = true; W.render(); return; }
    submit(wz);
  }

  function field(label) {
    var part = el("div", "walk-form__part");
    part.appendChild(el("label", "walk-form__label", label));
    return part;
  }

  /** Выбор одного из списка кодов: чипы для длинных подписей, сегмент для двух. */
  function choice(wz, key, items, seg) {
    var box = el("div", seg ? "walk-seg" : "walk-chips");
    items.forEach(function (it) {
      var on = wz.form[key] === it.code;
      var cls = (seg ? "walk-seg__opt" : "walk-chip") + (on ? " is-on" : "");
      box.appendChild(W.button(cls, it.label, function () {
        wz.form[key] = it.code;
        wz.error = "";
        W.render();
      }));
    });
    return box;
  }

  /** «?» у языка чек-листа (D414): пояснение раскрывается под подписью. */
  function hintToggle(wz) {
    var b = W.button("walk-app__hint" + (wz.hint ? " is-on" : ""), "?", function () {
      wz.hint = !wz.hint;
      W.render();
    });
    b.type = "button";
    b.setAttribute("aria-label", tx("walk.start.speech_hint_label"));
    b.setAttribute("aria-expanded", wz.hint ? "true" : "false");
    return b;
  }

  function unitField(wz) {
    var part = field(tx("walk.start.unit"));
    var input = el("input", "walk-input");
    input.value = wz.form.unit;
    input.placeholder = tx("walk.start.unit_hint");
    input.setAttribute("aria-label", tx("walk.start.unit"));
    input.autocomplete = "off";
    input.autocapitalize = "words";
    input.addEventListener("input", function () {
      wz.form.unit = input.value;
      wz.ask = null;
      onUnitTyped(wz);
    });
    part.appendChild(input);
    wz.box = el("div", "walk-chips walk-app__suggest");
    part.appendChild(wz.box);
    paintSuggestions(wz);
    if (wz.field === "unit" && wz.error) part.appendChild(el("p", "walk-form__error", wz.error));
    if (wz.ask) {
      // «Новая пиццерия?» — как у бота: добавить в справочник или поправить название.
      var ask = el("div", "walk-app__ask");
      ask.appendChild(el("p", "walk-form__note", wz.ask.message));
      var row = el("div", "walk-seg");
      row.appendChild(W.button("walk-seg__opt is-on", tx("walk.start.new_yes"), function () { submit(wz, { add_unit: true }); }));
      row.appendChild(W.button("walk-seg__opt", tx("walk.start.new_no"), function () { wz.ask = null; W.render(); }));
      ask.appendChild(row);
      part.appendChild(ask);
    }
    return part;
  }

  function replaceConfirm(root, wz) {
    var box = el("section", "walk-app__card");
    box.appendChild(el("h2", "walk-app__card-unit", tx("walk.start.replace_title")));
    box.appendChild(W.button("walk-btn walk-btn--danger", tx("walk.start.replace_yes"), function () {
      wz.replaceOk = true;
      wz.confirm = false;
      submit(wz);
    }));
    box.appendChild(W.button("walk-link", tx("walk.start.keep"), function () { wz.confirm = false; W.render(); }));
    root.appendChild(box);
  }

  /** «Завершить без сдачи»: снять идущую проверку, чтобы начать новую с чистого листа. */
  function dropConfirm(root, wz) {
    var box = el("section", "walk-app__card");
    box.appendChild(el("h2", "walk-app__card-unit", tx("walk.start.drop_title")));
    box.appendChild(el("p", "walk-form__note", tx("walk.start.drop_note")));
    box.appendChild(W.button("walk-btn walk-btn--danger", tx("walk.start.drop_yes"), function () { dropCurrent(wz); }));
    box.appendChild(W.button("walk-link", tx("walk.start.keep"), function () { wz.dropAsk = false; W.render(); }));
    root.appendChild(box);
  }

  function dropCurrent(wz) {
    if (wz.busy) return;
    wz.busy = true;
    W.render();
    W.post(W.urls.start, { op: "drop" }).then(function (res) {
      if (A.wiz !== wz) return;
      wz.busy = false;
      wz.dropAsk = false;
      if (res.ok) {
        W.haptic("success");
        wz.opts.state = "none";
        wz.replaceOk = false;
        wz.confirm = false;
        wz.dropped = true;
      } else {
        W.haptic("error");
        wz.error = (res.body && res.body.message) || tx("walk.error");
      }
      W.render();
    }).catch(function () {
      if (A.wiz === wz) wizardFail(wz, tx("walk.err.network"));
    });
  }

  function startScreen(root) {
    var wz = A.wiz || (A.wiz = wizardFresh());
    root.appendChild(head(tx("walk.start.title")));
    if (!wz.opts) {
      if (wz.error) {
        root.appendChild(el("p", "walk-form__error", wz.error));
        root.appendChild(W.button("walk-btn", tx("walk.start.cancel"), onBack));
      } else {
        root.appendChild(el("p", "walk__loading", "…"));
        if (!wz.loading) loadOptions();
      }
      return;
    }
    var o = wz.opts;
    // «Идёт проверка…» — один раз: над формой и над подтверждением замены.
    if (o.state === "running") {
      root.appendChild(el("p", "walk-banner", tx("walk.start.running", { unit: data().unit || "—" })));
      if (wz.dropAsk) return dropConfirm(root, wz);
      if (!wz.confirm) {
        root.appendChild(W.button("walk-link walk-app__drop", tx("walk.start.drop"), function () {
          wz.dropAsk = true;
          W.render();
        }));
      }
    } else if (wz.dropped) {
      root.appendChild(el("p", "walk-banner", tx("walk.start.dropped")));
    }
    if (wz.confirm) return replaceConfirm(root, wz);
    var form = el("form", "walk-app__form");
    form.noValidate = true;
    if (o.checklists.length > 1) {
      var cl = field(tx("walk.start.checklist"));
      cl.appendChild(choice(wz, "checklist", o.checklists.map(function (c) { return { code: c.code, label: c.name }; }), false));
      form.appendChild(cl);
    }
    form.appendChild(unitField(wz));
    var kind = field(tx("walk.start.kind"));
    kind.appendChild(choice(wz, "kind", o.kinds.map(function (k) { return { code: k.code, label: k.title }; }), false));
    form.appendChild(kind);
    var langs = o.langs.map(function (l) { return { code: l.code, label: l.label }; });
    var speech = field(tx("walk.start.speech"));
    var labelRow = el("div", "walk-app__label-row");
    labelRow.appendChild(speech.firstChild);
    labelRow.appendChild(hintToggle(wz));
    speech.appendChild(labelRow);
    if (wz.hint) speech.appendChild(el("p", "walk-app__tip", tx("walk.start.speech_hint")));
    speech.appendChild(choice(wz, "speech", langs, true));
    form.appendChild(speech);
    if (wz.error && wz.field !== "unit") form.appendChild(el("p", "walk-form__error", wz.error));
    var go = W.button("walk-mark walk-app__go", tx(wz.busy ? "walk.start.going" : "walk.start.go"));
    go.type = "submit";
    go.disabled = !complete(wz) || wz.busy;
    form.appendChild(go);
    form.addEventListener("submit", function (e) { e.preventDefault(); onGo(wz); });
    root.appendChild(form);
  }

  var SCREENS = { preview: previewScreen, cancel: cancelScreen, home: home, start: startScreen, settings: settings, help: help };

  A.render = function (root) {
    if (A.route === "updates" && W.updates) {
      root.appendChild(head(tx("walk.updates.title")));
      W.updates.screen(root);
      return;
    }
    (SCREENS[A.route] || home)(root);
  };

  /* ── системные кнопки Telegram ─────────────────────────────────────── */

  if (W.supports("6.1")) tg.BackButton.onClick(onBack);
  // «Настройки» в меню ⋮ над мини-аппом (Bot API 7.0) — второй вход к ⚙.
  if (W.supports("7.0") && tg.SettingsButton) {
    tg.SettingsButton.onClick(function () { if (!layerOpen()) A.go("settings"); });
    tg.SettingsButton.show();
  }
})();
