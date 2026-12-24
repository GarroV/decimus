/* Кликабельный макет мини-аппа обхода: сервер подменён здесь, в браузере.
 * Экран и форма — настоящие скрипты мини-аппа; этот файл отвечает им так же,
 * как отвечает веб: те же адреса, те же формы ответов, те же отказы. */
(function () {
  "use strict";
  var SEED = window.__MOCK_SEED__;
  var STORE = SEED.payload.technical && SEED.payload.technical.enabled ? "decimus-important-native-v1" : "decimus-walk-mock-v2";
  var LEVELS_REPEAT = ["D1", "D2"];

  function b64ToBlob(dataUrl) {
    var raw = atob(dataUrl.split(",")[1]);
    var buf = new Uint8Array(raw.length);
    for (var i = 0; i < raw.length; i++) buf[i] = raw.charCodeAt(i);
    return new Blob([buf], { type: "image/jpeg" });
  }

  function blobToDataUrl(blob) {
    return new Promise(function (ok) {
      var r = new FileReader();
      r.onload = function () { ok(r.result); };
      r.readAsDataURL(blob);
    });
  }

  function initial() {
    var findings = [];
    SEED.payload.zones.forEach(function (z) {
      z.recorded.forEach(function (f) {
        findings.push({
          code: f.code, level: f.level, zone: z.code, text: f.text, comment: f.comment || "",
          repeat: !!f.repeat, photos: f.photos.map(function (p) { return p.ref; }),
        });
      });
    });
    var info = {};
    SEED.payload.info.forEach(function (f) { info[f.code] = f.value || ""; });
    return { findings: findings, info: info, info_photos: {}, pics: {} };
  }

  function load() {
    try {
      var s = JSON.parse(localStorage.getItem(STORE) || "null");
      if (s && Array.isArray(s.findings)) return s;
    } catch (e) { /* чистый лист */ }
    return initial();
  }

  var S = load();
  function save() {
    try { localStorage.setItem(STORE, JSON.stringify(S)); } catch (e) { /* живёт до перезагрузки */ }
  }

  window.__mockReset = function () {
    try {
      Object.keys(localStorage).forEach(function (k) {
        if (k.indexOf("decimus") === 0 || k.indexOf("walk") !== -1) localStorage.removeItem(k);
      });
    } catch (e) { /* нечего чистить */ }
    location.reload();
  };

  var items = {};
  SEED.payload.items.forEach(function (i) { items[i.code] = i; });

  function technicalPayload() {
    var data = JSON.parse(JSON.stringify(SEED.payload.technical || {enabled: false, checks: []}));
    var answers = S.technicalAnswers || {};
    var method = S.activeMethod;
    Object.keys(S.activePointSettings || {}).forEach(function(id) {
      if (!data.checks.some(function(c) { return c.id===id; })) {
        var extra=S.activePointSettings[id];
        data.checks.push(Object.assign({id:id,zone:(extra.zones || ["fridge"])[0],item_codes:extra.item_codes || [],kind:"violation",status:"pending",terminal:false,required:true,requires_photo:false},extra));
      }
    });
    if (method) data.checks = data.checks.filter(function(c) { return method.enabled_ids.indexOf(c.id)!==-1; });
    data.checks.forEach(function (check) {
      Object.assign(check,(S.activePointSettings || {})[check.id] || {});
      if (method) check.required = method.completion_required && method.required_ids.indexOf(check.id)!==-1;
      var a = answers[check.id + ":" + check.zone] || {};
      check.title = check["title_" + (S.lang || "ru")] || check.title;
      check.guidance = check["guidance_" + (S.lang || "ru")] || check.guidance;
      check.candidate_finding_numbers = [];
      S.findings.forEach(function (f, at) {
        if (f.zone === check.zone && check.item_codes.indexOf(f.code) !== -1 && f.photos.length && f.text.trim()) check.candidate_finding_numbers.push(at + 1);
      });
      var valid = (a.sources || []).every(function (source) {
        return S.findings[source.n - 1] && JSON.stringify(S.findings[source.n - 1]) === source.value;
      });
      check.status = valid ? a.status || "pending" : "pending";
      check.terminal = ["ok", "issue", "recorded", "na"].indexOf(check.status) !== -1;
      check.reason = check.terminal ? a.reason || "" : "";
      check.finding_numbers = check.terminal ? (a.sources || []).map(function (source) { return source.n; }) : [];
    });
    data.total = data.checks.length;
    data.checked = data.checks.filter(function (c) { return c.terminal; }).length;
    data.pending = data.total - data.checked;
    data.required_pending = data.checks.filter(function (c) { return c.required && !c.terminal; }).length;
    return data;
  }

  function acknowledge(body) {
    if (body.run_id !== payload().run_id) throw new Refused("Проверка уже изменилась.", 409);
    var check = technicalPayload().checks.filter(function (c) { return c.id === body.check_id && c.zone === body.zone; })[0];
    if (!check || ["pending", "ok", "issue", "recorded", "na"].indexOf(body.status) === -1) throw new Refused("Пункт не найден.", 422);
    if (body.status === "na" && !cleanText(body.reason)) throw new Refused("Укажите причину неприменимости.", 422);
    var sources = [];
    if (body.status === "issue" || body.status === "recorded") {
      if (!(body.finding_numbers || []).length) throw new Refused("Нужна запись с фото.", 422);
      body.finding_numbers.forEach(function (n) {
        var f = S.findings[n - 1];
        if (check.candidate_finding_numbers.indexOf(n) === -1 || !f || (body.status === "issue" ? !/^D[1-3]$/.test(f.level) : f.level !== "D0")) throw new Refused("Нужна подходящая запись с фото.", 422);
        sources.push({n: n, value: JSON.stringify(f)});
      });
    }
    if (!S.technicalAnswers) S.technicalAnswers = {};
    S.technicalAnswers[check.id + ":" + check.zone] = {status: body.status, reason: cleanText(body.reason), sources: sources};
  }

  window.__mockImportantState = function() {
    var checks=SEED.payload.technical.checks;
    return {method:S.futureMethod || S.activeMethod || {enabled_ids:checks.filter(function(c){return c.enabled!==false;}).map(function(c){return c.id;}),required_ids:checks.filter(function(c){return c.required;}).map(function(c){return c.id;}),completion_required:true},points:S.pointSettings || {}};
  };
  window.__mockImportantSettings = function(options,start) {
    if(options) S.futureMethod = options;save();
    if (start) { var future=S.futureMethod, points=S.pointSettings; S=initial();S.activeMethod=future;S.futureMethod=future;S.pointSettings=points;S.activePointSettings=points;S.prototypeRun=Date.now();save(); }
  };
  window.__mockImportantPoint = function(point) {
    if (!S.pointSettings) S.pointSettings={}; S.pointSettings[point.id]=point;
    var method=JSON.parse(JSON.stringify(window.__mockImportantState().method));
    [['enabled_ids',point.enabled],['required_ids',point.required]].forEach(function(pair){method[pair[0]]=method[pair[0]].filter(function(id){return id!==point.id});if(pair[1])method[pair[0]].push(point.id)});
    S.futureMethod=method;save();
  };
  window.__mockPayload = function() { return payload(); };
  function payload() {
    var p = JSON.parse(JSON.stringify(SEED.payload));
    if (S.prototypeRun) { p.key += "_"+S.prototypeRun; p.run_id += "_"+S.prototypeRun; }
    p.zones.forEach(function (z) { z.recorded = []; });
    var byZone = {};
    p.zones.forEach(function (z) { byZone[z.code] = z; });
    S.findings.forEach(function (f, i) {
      var item = items[f.code] || { zones: [] };
      var zone = byZone[f.zone];
      if (!zone) return;
      zone.recorded.push({
        n: i + 1, code: f.code, level: f.level, text: f.text, comment: f.comment || "",
        repeat: !!f.repeat,
        unusual: item.zones.length > 0 && item.zones.indexOf(f.zone) === -1,
        photos: f.photos.map(function (r) { return { ref: r, own: true }; }),
      });
    });
    p.zones.forEach(function (z) {
      z.previous.forEach(function (old) {
        old.again = S.findings.some(function (f) {
          return f.code === old.code && f.zone === z.code && f.level !== "D0";
        });
      });
    });
    p.info.forEach(function (f) {
      f.value = S.info[f.code] || "";
      f.photos = ((S.info_photos || {})[f.code] || []).map(function (ref) {
        return {ref: ref, own: true};
      });
    });
    p.technical = technicalPayload();
    // Приложение (D373): язык человека и подключение Claude (D448 — каждому).
    p.lang = S.lang || "ru";
    if (p.lang === "en") p.texts = SEED.texts_en;
    p.app = Object.assign({}, p.app, { lang: p.lang, mcp: true, version: "demo" });
    return p;
  }

  /* ── приложение: настройки и подключение Claude (D373, D448) ─────── */

  function appOp(data) {
    if (["finish_review", "finish_submit", "finish_status"].indexOf(data.op) !== -1) {
      // The standalone mock has no engine/server: never invent a score or delivery.
      throw new Refused(S.lang === "en"
        ? "Reports are not generated in this mock. Complete the inspection in the working application."
        : "В макете отчёт не формируется. Завершение доступно в рабочем приложении.", 422);
    }
    if (data.op === "lang") {
      if (["ru", "en"].indexOf(data.lang) === -1) throw new Refused(said("walk.app.err.lang"), 422);
      S.lang = data.lang;
      return payload();
    }
    if (data.op === "mcp_issue") {
      S.issued = (S.issued || 0) + 1;
      return {
        command: "/bin/bash -c \"$(curl -fsSL https://decimus.example/mcp/setup.sh)\" -- --token DEMO-" +
          S.issued + "-not-a-real-token",
        replaced: S.issued > 1,
        expires: "2026-11-11",
      };
    }
    return payload();
  }

  function said(key) { return SEED.payload.texts[key] || key; }

  function Refused(message, status) { this.message = message; this.status = status || 422; }

  function json(body, status) {
    return new Response(JSON.stringify(body), {
      status: status || 200, headers: { "Content-Type": "application/json" },
    });
  }

  function cleanText(v, required) {
    if (v === undefined || v === null) v = "";
    if (typeof v !== "string") throw new Refused(said("walk.err.bad_request"));
    v = v.trim();
    if (v.length > 2000) throw new Refused(said("walk.err.too_long"));
    if (required && !v) throw new Refused(said("walk.err.empty_text"));
    return v;
  }

  function refs(list) {
    if (!Array.isArray(list) || !list.length) throw new Refused(said("walk.err.photo_required"));
    list.forEach(function (r) {
      if (!SEED.pics[r] && !S.pics[r]) throw new Refused(said("walk.err.photo_lost"));
    });
    return list.slice();
  }

  function finding(n) {
    var f = S.findings[n - 1];
    if (!f) throw new Refused(said("walk.err.bad_request"));
    return f;
  }

  function taken(code, zone, except, level) {
    // Пару «пункт + зона» занимает только нарушение: замер и рекомендация — нет.
    if (level === "D0" || level === ADVICE) return false;
    return S.findings.some(function (f, i) {
      return i !== except && f.code === code && f.zone === zone && f.level !== "D0" && f.level !== ADVICE;
    });
  }

  // Рекомендация без нарушения (D201): у любого пункта, без класса. Сервер её
  // принимает так же (#375): без кадра, с обязательным текстом.
  var ADVICE = "R";

  function checkLevel(code, level) {
    // Общая заметка (NOTE) — рекомендация без пункта, уходит в конец отчёта.
    if (code === "NOTE" && level === ADVICE) return;
    var item = items[code];
    if (!item) throw new Refused(said("walk.err.bad_request"));
    if (level === ADVICE) return;
    if (item.levels.indexOf(level) === -1) {
      throw new Refused("Для пункта " + code + " класс " + level + " не предусмотрен.");
    }
  }

  var ops = {
    add: function (b) {
      checkLevel(b.code, b.level);
      var advice = b.level === ADVICE;
      var photos = advice && !(b.photos || []).length ? [] : refs(b.photos);
      if (taken(b.code, b.zone, -1, b.level)) throw new Refused("Пункт " + b.code + " в этой зоне уже записан.");
      if (advice && !cleanText(b.text)) throw new Refused(said("walk.sheet.need_advice"));
      S.findings.push({
        code: b.code, level: b.level, zone: b.zone,
        text: cleanText(b.text) || (items[b.code] || {}).q, comment: cleanText(b.comment),
        repeat: b.repeat === true && LEVELS_REPEAT.indexOf(b.level) !== -1, photos: photos,
      });
    },
    edit: function (b) {
      var f = finding(b.n);
      var next = Object.assign({}, f);
      if ("text" in b) next.text = cleanText(b.text, true);
      if ("comment" in b) next.comment = cleanText(b.comment);
      if ("code" in b) next.code = b.code;
      if ("level" in b) next.level = b.level;
      if ("zone" in b) next.zone = b.zone;
      checkLevel(next.code, next.level);
      if (taken(next.code, next.zone, b.n - 1, next.level)) throw new Refused("Пункт " + next.code + " в этой зоне уже записан.");
      var lvlOk = LEVELS_REPEAT.indexOf(next.level) !== -1;
      if (b.repeat === true && !lvlOk) throw new Refused(said("walk.err.repeat_level"));
      if (typeof b.repeat === "boolean") next.repeat = b.repeat;
      else if (f.repeat && !lvlOk) next.repeat = false;
      S.findings[b.n - 1] = next;
    },
    drop: function (b) { finding(b.n); S.findings.splice(b.n - 1, 1); },
    attach: function (b) {
      var f = finding(b.n);
      var r = refs([b.ref])[0];
      if (f.photos.indexOf(r) === -1) f.photos.push(r);
    },
    detach: function (b) {
      var f = finding(b.n);
      if (f.photos.indexOf(b.ref) === -1) throw new Refused("Такого фото у записи нет.");
      if (f.photos.length === 1 && f.level !== ADVICE) throw new Refused("Последнее фото снять нельзя: запись без фото не принимается.");
      f.photos = f.photos.filter(function (r) { return r !== b.ref; });
    },
  };

  function infoValue(kind, raw) {
    if (typeof raw !== "string" || !raw.trim()) throw new Refused(said("walk.err.empty_answer"));
    var v = raw.trim();
    if (kind === "yes_no") return v === "yes" ? said("walk.info.yes") : said("walk.info.no");
    if (kind === "date") {
      var m = v.match(/^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2}))?$/);
      if (!m) throw new Refused(said("walk.err.bad_date"));
      return m[3] + "." + m[2] + "." + m[1] + (m[4] ? " " + m[4] + ":" + m[5] : "");
    }
    return cleanText(v, true);
  }

  function newRef() {
    var hex = "";
    for (var i = 0; i < 32; i++) hex += Math.floor(Math.random() * 16).toString(16);
    return "walk:" + hex;
  }

  /* Поиск пункта (D330). На проде это распознавание бота — модель по кадру и
   * словам. Макет модель не зовёт: ищет пункт по совпадению основ слов с
   * формулировкой пункта, чтобы было видно, как предложения ложатся на форму. */
  function stem(w) { return w.toLowerCase().replace(/ё/g, "е").slice(0, 5); }

  function stems(text) {
    return (text.match(/[а-яёa-z]{3,}/gi) || []).map(stem);
  }

  function suggest(b) {
    var said = stems(b.words || "");
    var pool = SEED.payload.items.filter(function (i) { return !i.measure; });
    var scored = pool.map(function (i) {
      var own = stems(i.q + " " + i.process);
      var hit = said.filter(function (w) { return own.indexOf(w) !== -1; }).length;
      var here = !b.zone || !i.zones.length || i.zones.indexOf(b.zone) !== -1;
      return { item: i, score: hit * 2 + (here ? 1 : 0) };
    }).filter(function (x) { return said.length ? x.score >= 2 : x.score >= 1; });
    scored.sort(function (a, c) { return c.score - a.score; });
    var words = (b.words || "").trim();
    var top = scored.slice(0, 3).map(function (x, k) {
      var lv = x.item.levels.indexOf("D2") !== -1 && /просроч|плесен|грязн|нагар/i.test(words) ? "D2" : x.item.levels[0];
      var zone = b.zone && (!x.item.zones.length || x.item.zones.indexOf(b.zone) !== -1) ? b.zone : (x.item.zones[0] || b.zone);
      return {
        code: x.item.code, level: lv, zone: zone, confidence: Math.max(0.35, 0.9 - k * 0.2),
        wording: words ? words.charAt(0).toUpperCase() + words.slice(1).replace(/\.?$/, ".") : x.item.q,
      };
    });
    return {
      via: "model",
      candidates: said.length ? top : top.slice(0, 2),
      question: said.length ? "" : "По одному кадру система уверена меньше — пара слов помогает.",
    };
  }

  function route(path, init) {
    var body = init && init.body;
    if (path === "/mock/data") return Promise.resolve(json(payload()));
    if (path === "/mock/photo") {
      // Кадр уже сжат на телефоне — как на проде; храним его здесь же.
      return blobToDataUrl(body).then(function (url) {
        var ref = newRef();
        S.pics[ref] = url;
        save();
        return json({ ref: ref }, 201);
      });
    }
    var data = {};
    try { data = JSON.parse(body || "{}"); } catch (e) { return Promise.resolve(json({ error: "bad" }, 400)); }
    if (path === "/mock/photo/view") {
      var src = SEED.pics[data.ref] || S.pics[data.ref];
      if (!src) return Promise.resolve(json({ error: "not_found" }, 404));
      return Promise.resolve(new Response(b64ToBlob(src), { headers: { "Content-Type": "image/jpeg" } }));
    }
    try {
      if (path === "/mock/technical") { acknowledge(data); save(); return Promise.resolve(json(payload())); }
      if (path === "/mock/suggest") {
        refs(data.photos);
        // Модель думает дольше сети — так видно «Система ищет пункт…».
        return new Promise(function (ok) { setTimeout(ok, 900); }).then(function () { return json(suggest(data)); });
      }
      if (path === "/mock/app") {
        var answer = appOp(data);
        save();
        return Promise.resolve(json(answer));
      }
      if (path === "/mock/finding") {
        var op = ops[data.op];
        if (!op) throw new Refused(said("walk.err.bad_request"), 400);
        var before = JSON.stringify(S.findings);
        try { op(data); } catch (err) { S.findings = JSON.parse(before); throw err; }
      } else if (path === "/mock/info") {
        var field = SEED.payload.info.filter(function (f) { return f.code === data.code; })[0];
        if (!field) throw new Refused(said("walk.err.bad_request"), 400);
        var incoming = data.photos && data.photos.length ? refs(data.photos) : [];
        var known = (S.info_photos || {})[data.code] || [];
        var infoPhotos = known.concat(incoming).filter(function (ref, index, all) {
          return all.indexOf(ref) === index;
        });
        var answer = field.kind === "text" && infoPhotos.length && typeof data.value === "string" && !data.value.trim()
          ? "" : infoValue(field.kind, data.value);
        S.info[data.code] = answer;
        if (!S.info_photos) S.info_photos = {};
        S.info_photos[data.code] = infoPhotos;
      } else {
        return Promise.resolve(json({ error: "not_found" }, 404));
      }
    } catch (err) {
      if (err instanceof Refused) return Promise.resolve(json({ error: "refused", message: err.message }, err.status));
      throw err;
    }
    save();
    return Promise.resolve(json(payload()));
  }

  var realFetch = window.fetch.bind(window);
  window.fetch = function (url, init) {
    var path = String(url);
    if (path.indexOf("/mock/") !== 0) return realFetch(url, init);
    // Небольшая задержка — как у живой сети, чтобы было видно «Загружается…».
    return new Promise(function (ok) { setTimeout(ok, 250); }).then(function () { return route(path, init); });
  };
})();
