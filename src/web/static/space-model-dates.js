/* Key metadata contains timestamps, never credential values. */
(function () {
  "use strict";
  function formatDates() {
    var locale = document.documentElement.lang || "en";
    if (!Intl.DateTimeFormat.supportedLocalesOf(locale).length) locale = "en";
    var formatter = new Intl.DateTimeFormat(locale, {
      dateStyle: "medium", timeStyle: "short", timeZone: "UTC"
    });
    document.querySelectorAll("time[data-model-date]").forEach(function (node) {
      var date = new Date(node.dateTime);
      if (!Number.isNaN(date.getTime())) node.textContent = formatter.format(date);
    });
  }
  formatDates();
  new MutationObserver(function (records) {
    if (records.some(function (record) {
      return Array.from(record.addedNodes).some(function (node) { return node.nodeType === 1; });
    })) formatDates();
  }).observe(document.body, { childList: true, subtree: true });
})();
