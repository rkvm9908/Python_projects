(function () {
  "use strict";

  var form = document.querySelector("form.checker");
  if (form) {
    var area = form.querySelector("textarea");
    var counter = document.getElementById("counter");
    var max = parseInt(form.dataset.max, 10) || 10000;
    var update = function () { counter.textContent = area.value.length + " / " + max; };
    area.addEventListener("input", update);
    update();

    form.querySelectorAll("[data-sample]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        area.value = btn.dataset.sample;
        update();
        area.focus();
      });
    });

    form.addEventListener("submit", function () {
      var submit = form.querySelector("button[type=submit]");
      submit.disabled = true;
      submit.textContent = "Checking...";
    });
  }

  document.querySelectorAll("form[data-confirm]").forEach(function (f) {
    f.addEventListener("submit", function (e) {
      if (!window.confirm(f.dataset.confirm)) { e.preventDefault(); }
    });
  });
})();
