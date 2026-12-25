"use strict";
document.querySelectorAll("time[data-calendar-time]").forEach(function (el) {
  var date = new Date(el.dateTime);
  if (!Number.isNaN(date.getTime())) el.textContent = new Intl.DateTimeFormat(
    document.documentElement.lang || "en", {dateStyle: "medium", timeStyle: "short"}
  ).format(date);
});
