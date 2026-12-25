/* Same filtered-choice pattern as the existing proofread picker, without its audit editor effects. */
(function () {
  "use strict";
  if (window.decimusTechnicalPicker) return;
  window.decimusTechnicalPicker = true;
  function init() {
    document.querySelectorAll("[data-local-datetime]:not([data-formatted])").forEach(function (node) {
      var value = new Date(node.dateTime);
      if (!Number.isNaN(value.getTime())) {
        node.textContent = new Intl.DateTimeFormat(document.documentElement.lang || undefined, { dateStyle: "medium", timeStyle: "short" }).format(value);
        node.dataset.formatted = "1";
      }
    });
    document.querySelectorAll("[data-technical-picker]:not([data-ready])").forEach(function (picker) {
      picker.dataset.ready = "1";
      var select = picker.querySelector("[data-unit-select]");
      var input = picker.querySelector("[data-unit-search]");
      var list = picker.querySelector("[data-unit-results]");
      var empty = picker.querySelector("[data-unit-empty]");
      var ambiguous = picker.querySelector("[data-unit-ambiguous]");
      var choices = Array.from(select.options).filter(function (o) { return o.value; });
      var matches = [], active = -1;
      select.hidden = true;
      select.required = false;
      picker.querySelector("label").htmlFor = input.id;
      picker.querySelector("[data-unit-enhanced]").hidden = false;
      input.required = true;
      function label() { input.value = select.value ? select.selectedOptions[0].textContent : ""; }
      function close() {
        list.hidden = true; empty.hidden = true; ambiguous.hidden = true;
        input.setAttribute("aria-expanded", "false");
        input.removeAttribute("aria-activedescendant");
      }
      function render() {
        var query = input.value.trim().toLocaleLowerCase();
        matches = choices.filter(function (o) { return o.dataset.search.toLocaleLowerCase().includes(query); });
        active = -1; list.replaceChildren();
        matches.forEach(function (option, index) {
          var item = document.createElement("li");
          item.id = "technical-unit-result-" + index;
          item.setAttribute("role", "option"); item.setAttribute("aria-selected", "false");
          item.textContent = option.textContent;
          item.addEventListener("pointerdown", function (event) { event.preventDefault(); choose(index); });
          list.appendChild(item);
        });
        list.hidden = !matches.length; empty.hidden = !!matches.length; ambiguous.hidden = true;
        input.setAttribute("aria-expanded", String(!!matches.length));
      }
      function choose(index) {
        select.value = matches[index].value; label(); input.setCustomValidity(""); close();
      }
      label();
      input.addEventListener("focus", render);
      input.addEventListener("input", function () { select.value = ""; input.setCustomValidity(""); render(); });
      input.addEventListener("blur", function () { close(); });
      input.addEventListener("keydown", function (event) {
        if (event.key === "Escape") { event.preventDefault(); label(); close(); return; }
        if (event.key === "ArrowDown" || event.key === "ArrowUp") {
          event.preventDefault(); if (list.hidden) render();
          if (!matches.length) return;
          if (active < 0) active = event.key === "ArrowDown" ? 0 : matches.length - 1;
          else active = (active + (event.key === "ArrowDown" ? 1 : -1) + matches.length) % matches.length;
          Array.from(list.children).forEach(function (item, index) { item.setAttribute("aria-selected", String(index === active)); });
          input.setAttribute("aria-activedescendant", list.children[active].id);
          list.children[active].scrollIntoView({ block: "nearest" });
        }
        if (event.key === "Enter" && !select.value) {
          event.preventDefault();
          if (active >= 0) choose(active);
          else if (matches.length === 1) choose(0);
          else { render(); ambiguous.hidden = matches.length < 2; }
        }
      });
      picker.querySelector("[data-unit-clear]").addEventListener("click", function () {
        select.value = ""; label(); input.setCustomValidity(""); input.focus(); render();
      });
      picker.closest("form").addEventListener("submit", function (event) {
        if (!select.value) {
          event.preventDefault(); input.focus(); render();
          input.setCustomValidity(matches.length ? ambiguous.textContent : empty.textContent);
          input.reportValidity();
        }
      });
    });
  }
  new MutationObserver(init).observe(document.body, { childList: true, subtree: true });
  init();
})();
