// Disable duplicate submissions; the database separately serializes and reuses issuance.
(function () {
  "use strict";
  if (window.decimusDodoisIssue) return;
  window.decimusDodoisIssue = true;
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!form.matches("[data-dodois-issue]") || event.defaultPrevented) return;
    if (form.dataset.submitting === "true") { event.preventDefault(); return; }
    form.dataset.submitting = "true";
    form.querySelectorAll("button[type=submit]").forEach(function (button) { button.disabled = true; });
  });
  window.addEventListener("pageshow", function () {
    document.querySelectorAll("[data-dodois-issue]").forEach(function (form) {
      delete form.dataset.submitting;
      form.querySelectorAll("button[type=submit]").forEach(function (button) { button.disabled = false; });
    });
  });
})();
