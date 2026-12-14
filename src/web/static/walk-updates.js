/* Product updates in the signed miniapp. Reading requires an explicit receipt. */
(function () {
  "use strict";
  var W = window.DecimusWalk;
  var el = W.el, tx = W.tx;
  var state = {lang: null, busy: false, items: [], unread: 0, unavailable: false};

  function refresh(force) {
    var lang = (W.state.data || {}).lang;
    if (!lang || state.busy || (!force && state.lang === lang)) return;
    state.lang = lang;
    state.busy = true;
    W.post(W.urls.updates, {}).then(function (res) {
      if (!res.ok || !res.body || res.body.unavailable) throw new Error();
      if (state.lang !== lang) return;
      state.items = res.body.items || [];
      state.unread = res.body.unread || 0;
      state.unavailable = false;
    }).catch(function () { state.unavailable = true; }).finally(function () {
      state.busy = false;
      if ((W.state.data || {}).lang !== lang) refresh(true);
      else W.render();
    });
  }

  function read(item, button) {
    button.disabled = true;
    W.post(W.urls.updatesRead, {release_id: item.id}).then(function (res) {
      if (!res.ok || !res.body || !res.body.ok) throw new Error();
      item.unread = false;
      state.unread = state.items.filter(function (row) { return row.unread; }).length;
      W.render();
    }).catch(function () {
      button.disabled = false;
      W.toast(tx("walk.updates.read_failed"), "err");
    });
  }

  W.updates = {
    ensure: function () { refresh(false); },
    banner: function () {
      if (W.app.route === "updates" || (!state.unread && !state.unavailable)) return null;
      return W.button("walk-banner", tx(state.unavailable ? "walk.updates.unavailable" : "walk.updates.unread", {
        count: new Intl.NumberFormat((W.state.data || {}).lang || "en").format(state.unread)
      }), function () { W.app.go("updates"); });
    },
    screen: function (root) {
      if (state.unavailable) {
        root.appendChild(el("p", "walk-form__note", tx("walk.updates.unavailable")));
        root.appendChild(W.button("walk-btn", tx("walk.updates.retry"), function () { refresh(true); }));
      }
      if (!state.items.length && !state.unavailable) root.appendChild(el("p", "walk-form__hint", tx(state.busy ? "walk.updates.loading" : "walk.updates.empty")));
      state.items.forEach(function (item) {
        var card = el("details", "walk-app__card");
        var summary = el("summary", "walk-app__card-title", item.title);
        if (item.unread) summary.appendChild(el("span", "walk-level", tx("walk.updates.new")));
        card.appendChild(summary);
        if (item.summary !== item.detail) card.appendChild(el("p", "walk-app__card-text", item.summary));
        var detail = el("p", "walk-app__card-text", item.detail);
        detail.style.whiteSpace = "pre-line";
        card.appendChild(detail);
        if (item.unread) {
          var button = W.button("walk-btn", tx("walk.updates.read"), function () { read(item, button); });
          card.appendChild(button);
        } else card.appendChild(el("p", "walk-form__hint", tx("walk.updates.read_done")));
        root.appendChild(card);
      });
    }
  };
})();
