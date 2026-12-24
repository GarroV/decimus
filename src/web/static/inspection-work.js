// Прямое добавление файла через существующую форму, в том числе в панели проверки.
(function () {
  "use strict";
  if (window.decimusWorkReady) return;
  window.decimusWorkReady = true;
  document.documentElement.classList.add("work-enhanced");
  document.addEventListener("click", function (event) {
    document.querySelectorAll(".pdf-menu[open]").forEach(function (menu) {
      if (!menu.contains(event.target) || event.target.closest(".pdf-menu__list a")) menu.open = false;
    });
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") document.querySelectorAll(".pdf-menu[open]").forEach(function (menu) {
      menu.open = false;
      menu.querySelector("summary").focus();
    });
  });
  function closeChecks() {
    var menu = document.querySelector(".sidenav__checks");
    if (menu && document.documentElement.dataset.navCollapsed === "true") menu.open = false;
  }
  document.addEventListener("click", function (event) {
    var menu = document.querySelector(".sidenav__checks");
    if (!menu) return;
    if (!menu.contains(event.target)) closeChecks();
    else if (event.target.closest("summary")) {
      menu.style.setProperty("--checks-top", Math.round(menu.getBoundingClientRect().top) + "px");
    }
  });
  document.addEventListener("DOMContentLoaded", closeChecks);
  document.addEventListener("decimus:navigation", closeChecks);
  document.addEventListener("keydown", function (event) { if (event.key === "Escape") closeChecks(); });
  document.addEventListener("click", function (event) {
    var button = event.target.closest && event.target.closest("[data-work-choose]");
    if (!button) return;
    var input = button.form.querySelector("input[type=file]");
    if (!button.form.matches("[data-repair-evidence-form]")) input.value = "";
    input.click();
  });
  document.addEventListener("click", function (event) {
    var button = event.target.closest && event.target.closest("[data-repair-clear]");
    if (!button) return;
    var input = button.form.querySelector("input[type=file]");
    input.value = "";
    input.dispatchEvent(new Event("change", {bubbles:true}));
  });
  document.addEventListener("change", function (event) {
    var input = event.target;
    if (input.matches && input.matches("[data-repair-evidence-form] input[type=file]")) {
      var selected = input.files && input.files[0];
      input.form.querySelector("[data-repair-file-name]").textContent = selected ? selected.name : "";
      input.form.querySelector("[data-repair-selection]").hidden = !selected;
      return;
    }
    if (!input.matches || !input.matches("[data-work-upload] input[type=file]")) return;
    if (!input.files || !input.files.length) return;
    var form = input.form;
    form.querySelector("[data-work-status]").textContent = form.dataset.workPending + " " + input.files[0].name;
    form.requestSubmit();
  });
  document.addEventListener("input", function (event) {
    var area = event.target;
    if (!area.matches || !area.matches("[data-repair-evidence-form] textarea")) return;
    area.style.height = "auto";
    area.style.height = Math.min(180, Math.max(40, area.scrollHeight + 2)) + "px";
  });

  // Развёрнутая формулировка закреплённого издания — рядом с пунктом,
  // поверх прокручиваемой таблицы. Делегирование работает и в панели проверки.
  var point = null, tip = null, closeTimer = null;
  function hideGuidance() {
    clearTimeout(closeTimer);
    if (point) point.removeAttribute("aria-describedby");
    point = null;
    if (tip) tip.hidden = true;
  }
  function showGuidance(button) {
    clearTimeout(closeTimer);
    if (!tip) {
      tip = document.createElement("div");
      tip.id = "technical-guidance-tooltip";
      tip.className = "popover technical-guidance";
      tip.setAttribute("role", "tooltip");
      tip.addEventListener("pointerenter", function () { clearTimeout(closeTimer); });
      tip.addEventListener("pointerleave", function () { closeTimer = setTimeout(hideGuidance, 100); });
      document.body.appendChild(tip);
    }
    if (point && point !== button) point.removeAttribute("aria-describedby");
    point = button;
    tip.textContent = "";
    var title = document.createElement("strong"), text = document.createElement("p");
    title.textContent = button.dataset.technicalTitle;
    text.textContent = button.dataset.technicalGuidance;
    tip.appendChild(title); tip.appendChild(text);
    tip.hidden = false;
    button.setAttribute("aria-describedby", tip.id);
    var rect = button.getBoundingClientRect(), size = tip.getBoundingClientRect();
    var left = Math.max(12, Math.min(rect.left, innerWidth - size.width - 12));
    var top = rect.bottom + 8;
    if (top + size.height > innerHeight - 12) top = Math.max(12, rect.top - size.height - 8);
    tip.style.left = left + "px";
    tip.style.top = top + "px";
  }
  function pointOf(target) {
    return target.closest && target.closest("[data-technical-guidance]");
  }
  document.addEventListener("pointerover", function (event) {
    var button = pointOf(event.target);
    if (button) showGuidance(button);
  });
  document.addEventListener("pointerout", function (event) {
    var button = pointOf(event.target), next = event.relatedTarget;
    if (button && !(next && (button.contains(next) || (tip && tip.contains(next))))) {
      closeTimer = setTimeout(hideGuidance, 100);
    }
  });
  document.addEventListener("focusin", function (event) {
    var button = pointOf(event.target);
    if (button) showGuidance(button);
  });
  document.addEventListener("focusout", function (event) {
    if (pointOf(event.target)) hideGuidance();
  });
  document.addEventListener("click", function (event) {
    var button = pointOf(event.target);
    if (button) showGuidance(button);
    else if (!(tip && tip.contains(event.target))) hideGuidance();
  });
  document.addEventListener("keydown", function (event) { if (event.key === "Escape") hideGuidance(); });
  document.addEventListener("scroll", function (event) {
    if (tip && !tip.contains(event.target)) hideGuidance();
  }, true);
})();
