/* Мини-апп обхода: блок «Ещё не смотрели» внутри зоны (#837, D492b).
 *
 * Пункты методики этой зоны, по которым записи ещё нет, — короткими строками.
 * Нажатие открывает форму записи уже с этим пунктом. Развёрнут, пока в зоне
 * нет записей; после первой записи свёрнут. Руками раскрытое помним до конца
 * сеанса. Замеры (сведения без баллов) — отдельной приглушённой строкой.
 * Ничего не блокирует завершение: это подсказка, бот о ней не знает.
 */
(function () {
  "use strict";

  var W = window.DecimusWalk;
  var tx = W.tx;
  var el = W.el;

  /** Выбор человека по зонам: {код зоны: развёрнут ли}. Нет выбора — по умолчанию. */
  var chosen = {};

  function isOpen(zone) {
    return Object.prototype.hasOwnProperty.call(chosen, zone.code) ? chosen[zone.code] : zone.recorded.length === 0;
  }

  W.itemContextHint = function (item, common) {
    if (!W.state.data.process_assessment) return null;
    var names = (item.observed_zones || []).map(function (code) {
      var zone = W.state.data.zones.filter(function (z) { return z.code === code; })[0];
      return zone ? zone.title : code;
    });
    var hints = [];
    if (names.length) hints.push(tx(common ? "walk.scope.observations_common" : "walk.scope.observations", {zones: names.join(", ")}));
    if (item.applicability) hints.push(item.applicability);
    return hints.length ? el("p", "walk-form__hint", hints.join(" ")) : null;
  };

  /** A shared checklist section, never a physical location or a visit mark. */
  W.commonBlock = function (writable) {
    var items = W.state.data.common_items || [];
    if (!items.length) return null;
    var box = el("details", "walk-cl");
    box.appendChild(el("summary", "walk-cl__head", tx("walk.scope.common")));
    box.appendChild(el("p", "walk-cl__hint", tx("walk.scope.common_hint")));
    var list = el("ul", "walk-cl__list");
    items.forEach(function (item) {
      var li = el("li");
      var b = W.button("walk-cl__item", null, function () {
        if (writable) W.sheet.open({mode: "violation", code: item.code, requirePlace: true});
      });
      b.disabled = !writable;
      b.appendChild(el("span", "walk-cl__text", item.q));
      b.appendChild(el("span", "walk-cl__act", "+"));
      li.appendChild(b);
      var hint = W.itemContextHint(item, true);
      if (hint) li.appendChild(hint);
      list.appendChild(li);
    });
    box.appendChild(list);
    return box;
  };

  /** Блок для зоны или null, если показывать нечего (или запись закрыта). */
  W.unseenBlock = function (zone, writable) {
    var unseen = zone.unseen || [];
    var info = zone.unseen_info || [];
    if (!writable || (!unseen.length && !info.length)) return null;
    var open = isOpen(zone);
    var box = el("section", "walk-cl walk-cl--unseen" + (open ? " is-open" : ""));

    if (unseen.length) {
      var wrap = el("div", "walk-cl__wrap");
      wrap.inert = !open;
      var head = W.button("walk-cl__head", null, function () {
        open = !open;
        chosen[zone.code] = open;
        box.classList.toggle("is-open", open);
        head.setAttribute("aria-expanded", open ? "true" : "false");
        wrap.inert = !open;
      });
      head.setAttribute("aria-expanded", open ? "true" : "false");
      head.appendChild(el("span", "walk-cl__title", tx("walk.unseen.title")));
      head.appendChild(el("span", "walk-cl__count", String(unseen.length)));
      head.appendChild(el("span", "walk-cl__caret", "▾"));
      box.appendChild(head);

      var inner = el("div", "walk-cl__inner");
      var list = el("ul", "walk-cl__list");
      unseen.forEach(function (i) {
        var li = el("li");
        var b = W.button("walk-cl__item", null, function () {
          W.sheet.open({ mode: "violation", zone: zone.code, code: i.code, level: i.levels.length === 1 ? i.levels[0] : null });
        });
        b.appendChild(el("span", "walk-cl__text", i.q));
        b.appendChild(el("span", "walk-cl__act", "+"));
        li.appendChild(b);
        var hint = W.itemContextHint(i);
        if (hint) li.appendChild(hint);
        list.appendChild(li);
      });
      inner.appendChild(list);
      wrap.appendChild(inner);
      box.appendChild(wrap);
    }

    if (info.length) {
      // Замеры — такими же строками, как пункты выше: подпись, под ней строка-кнопка с «+».
      var line = el("div", "walk-unseen__info");
      line.appendChild(el("p", "walk-unseen__label", tx("walk.unseen.info")));
      var rows = el("ul", "walk-cl__list");
      info.forEach(function (i) {
        var li = el("li");
        var b = W.button("walk-cl__item", null, function () {
          W.sheet.open({ mode: "measure", zone: zone.code, code: i.code, level: "D0" });
        });
        b.appendChild(el("span", "walk-cl__text", i.q));
        b.appendChild(el("span", "walk-cl__act", "+"));
        li.appendChild(b);
        rows.appendChild(li);
      });
      line.appendChild(rows);
      box.appendChild(line);
    }
    return box;
  };
})();
