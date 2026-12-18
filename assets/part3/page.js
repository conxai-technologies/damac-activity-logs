/* Pilot time and motion – latest tab: draws data/time-motion-part3.json.
   The data file is written by the Part 3 generator (tools/part3/) and merged by pull
   request; this page only reads it. */
(function () {
  "use strict";

  var DATA_URL = "data/time-motion-part3.json";

  function focusHash(units) {
    var raw = decodeURIComponent(location.hash.slice(1));
    if (!raw || document.getElementById(raw)) return;   // a section link: the browser has it
    var h = raw.replace(/^[uw]-/, "").toLowerCase();
    var slug = P3Charts.slug;
    var u = units.find(function (x) {
      return slug(x.name) === slug(h) || x.name.toLowerCase().indexOf(h) >= 0 || (x.project || "").toLowerCase().indexOf(h) >= 0;
    });
    if (!u) return;
    var el = document.getElementById((/^w-/.test(raw) ? "w-" : "u-") + slug(u.name));
    if (el) { el.classList.add("hl"); el.scrollIntoView({ block: "center" }); }
  }

  fetch(DATA_URL + "?v=" + Date.now(), { cache: "no-store" })
    .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(function (d) {
      var units = d.units || [];
      document.getElementById("empty").hidden = !!units.length;
      document.querySelectorAll(".needs-units").forEach(function (el) { el.hidden = !units.length; });
      if (!units.length) return;
      P3Charts.render(units);
      var stamp = units.map(function (u) { return u.fetched_at; }).sort().pop();
      document.getElementById("read-at").textContent = P3Charts.dayLabel(P3Charts.dayKey(Date.parse(stamp), "Asia/Dubai"), true);
      document.getElementById("unit-count").textContent = units.length;

      var rec = WSStages.fromUnits(d);
      var box = document.getElementById("p3-stages");
      if (rec.units.length && d.workflow && d.steps) {
        var s = WSStages.render(rec, box);
        var same = WSStages.readLabel(rec.oldest).slice(0, 11) === s.read_label.slice(0, 11);
        document.getElementById("ws-read").textContent = same ? s.read_label
          : "between " + WSStages.readLabel(rec.oldest) + " and " + s.read_label;
      } else {
        box.innerHTML = '<p class="card-sub">No stages read yet: read the units again with the Part 3 generator.</p>';
      }
      focusHash(units);
    })
    .catch(function (err) {
      if (window.console) console.error(err);
      document.getElementById("load-error").hidden = false;
      document.querySelectorAll(".needs-units").forEach(function (el) { el.hidden = true; });
    });
})();
