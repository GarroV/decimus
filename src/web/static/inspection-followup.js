// Материалы и решения остаются у исходного нарушения и внутри открытой панели.
(function () {
  "use strict";
  if (window.decimusFollowupReady) return;
  window.decimusFollowupReady = true;

  function feedback(root, message, failed) {
    var old = root.querySelector("[data-work-feedback]");
    if (old) old.remove();
    var note = document.createElement("p");
    note.className = failed ? "note note--error" : "field-note";
    note.dataset.workFeedback = "";
    note.setAttribute("role", failed ? "alert" : "status");
    note.textContent = message;
    root.appendChild(note);
    return note;
  }

  function read(response, root) {
    if (response.redirected && new URL(response.url).pathname.endsWith("/login")) {
      window.location.href = response.url;
      return Promise.reject(new Error("login"));
    }
    return response.text().then(function (html) {
      if (!response.ok) {
        // Отказы форм возвращаются коротким текстом. Страницы ошибок не показываем как HTML.
        var useful = [400, 409, 413].includes(response.status) && html.length < 700 && !html.includes("<");
        throw new Error(useful ? html : root.dataset.workError);
      }
      return new DOMParser().parseFromString(html, "text/html");
    });
  }

  function sameOrigin(href) { return new URL(href, location.href).origin === location.origin; }

  document.addEventListener("click", function (event) {
    var link = event.target.closest && event.target.closest("[data-repair-open], [data-work-page]");
    if (!link || event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    if (!window.fetch || !sameOrigin(link.href)) return;
    var root = link.closest("[data-repair-work], #inspection-work");
    if (!root) return;
    event.preventDefault();
    var body = root.querySelector(".repair-work__body");
    if (body && !link.hasAttribute("data-repair-page")) {
      body.hidden = !body.hidden;
      link.setAttribute("aria-expanded", String(!body.hidden));
      link.textContent = body.hidden ? link.dataset.labelOpen : link.dataset.labelClose;
      return;
    }
    if (root.hasAttribute("aria-busy")) return;
    root.setAttribute("aria-busy", "true");
    fetch(link.href, { credentials: "same-origin" })
      .then(function (response) { return read(response, root); })
      .then(function (doc) {
        var next = doc.getElementById(root.id);
        if (!next || (root.matches("[data-repair-work]") && !next.querySelector(".repair-work__body"))) throw new Error(root.dataset.workError);
        if (!root.isConnected) return;
        var node = document.importNode(next, true);
        // Просмотр ранних материалов не стирает ещё не отправленный комментарий или файл.
        var draft = root.querySelector("[data-repair-evidence-form]");
        var target = node.querySelector("[data-repair-evidence-form]");
        if (draft && target && (draft.querySelector("textarea").value || draft.querySelector("input[type=file]").files.length)) target.replaceWith(draft);
        ["files", "comments"].forEach(function (kind) {
          var selector = '[data-work-section="' + kind + '"] form';
          var saved = root.querySelector(selector), fresh = node.querySelector(selector);
          if (saved && fresh && Array.from(saved.querySelectorAll("textarea, input[type=file]")).some(function (input) {
            return input.files ? input.files.length : input.value;
          })) fresh.replaceWith(saved);
        });
        root.replaceWith(node);
        var trigger = node.querySelector("[data-repair-open], [data-work-page], button");
        if (trigger) trigger.focus({ preventScroll: true });
      })
      .catch(function (error) {
        if (root.isConnected) feedback(root, error.message || root.dataset.workError, true);
      })
      .finally(function () { root.removeAttribute("aria-busy"); });
  });

  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!form.matches || !form.matches("form[data-work-form]") || !window.fetch || !sameOrigin(form.action)) return;
    event.preventDefault();
    if (form.hasAttribute("aria-busy")) return;
    var root = form.closest("[data-repair-work], #inspection-work");
    var section = form.closest("[data-work-section]");
    var region = section || root;
    var payload = new FormData(form);
    form.setAttribute("aria-busy", "true");
    var buttons = Array.from(form.querySelectorAll("button[type=submit], [data-work-choose], [data-repair-clear]"));
    buttons.forEach(function (button) { button.disabled = true; });
    fetch(form.action, {
      method: "POST", body: payload, credentials: "same-origin", headers: { "X-Panel": "1" }
    })
      .then(function (response) { return read(response, root); })
      .then(function (doc) {
        var next = section ? doc.querySelector('[data-work-section="' + section.dataset.workSection + '"]') : doc.getElementById(root.id);
        if (!next) throw new Error(root.dataset.workError);
        if (!region.isConnected) return;
        var node = document.importNode(next, true);
        var scroll = form.closest(".sdrawer__body") || document.scrollingElement;
        var top = scroll.scrollTop;
        region.replaceWith(node);
        var progress = doc.querySelector("[data-repair-progress]");
        var shown = document.querySelector("[data-repair-progress]");
        if (shown && progress) shown.textContent = progress.textContent;
        feedback(node, root.dataset.workSaved, false);
        scroll.scrollTop = top;
      })
      .catch(function (error) {
        if (form.isConnected) {
          var pending = form.querySelector("[data-work-status]");
          if (pending) pending.textContent = "";
          feedback(form, error.message || root.dataset.workError, true);
        }
      })
      .finally(function () {
        form.removeAttribute("aria-busy");
        buttons.forEach(function (button) { button.disabled = false; });
      });
  }, true);
})();
