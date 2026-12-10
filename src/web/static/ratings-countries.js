// Country choices are submitted together; changing a checkbox never reloads the page.
(function () {
  'use strict';
  function init() {
    document.querySelectorAll('[data-country-picker]').forEach(function (picker) {
      if (picker.dataset.countryReady) return;
      picker.dataset.countryReady = '1';
      var search = picker.querySelector('[data-country-search]');
      var boxes = Array.from(picker.querySelectorAll('input[type="checkbox"]'));
      var count = picker.querySelector('[data-country-count]');
      var initial = count.textContent;
      var initialNumber = String(boxes.filter(function (b) { return b.checked; }).length);
      function update() {
        var n = boxes.filter(function (b) { return b.checked; }).length;
        count.textContent = initial.replace(initialNumber, String(n));
        picker.querySelector('button[type="submit"]').disabled = n === 0;
      }
      search.addEventListener('input', function () {
        var value = search.value.trim().toLocaleLowerCase();
        boxes.forEach(function (box) {
          box.parentElement.hidden = !box.parentElement.textContent.toLocaleLowerCase().includes(value);
        });
      });
      picker.addEventListener('change', update);
      picker.querySelector('[data-country-all]').addEventListener('click', function () {
        boxes.forEach(function (box) { box.checked = true; }); update();
      });
      picker.querySelector('[data-country-clear]').addEventListener('click', function () {
        boxes.forEach(function (box) { box.checked = false; }); update();
      });
      update();
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
  document.addEventListener('decimus:navigation', init);
  document.addEventListener('decimus:ratings', init);
})();
