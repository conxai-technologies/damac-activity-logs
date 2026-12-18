/* Pilot time and motion – Part 3 tab: draws data/time-motion-part3.json.
   The data file is written by the Part 3 generator (tools/part3/) and merged by pull
   request; this page only reads it. */
(function () {
  "use strict";

  var DATA_URL = "data/time-motion-part3.json";

  function focusHash(units) {
    var h = decodeURIComponent(location.hash.slice(1)).replace(/^u-/, "").toLowerCase();
    if (!h) return;
    var slug = P3Charts.slug;
    var u = units.find(function (x) {
      return slug(x.name) === slug(h) || x.name.toLowerCase().indexOf(h) >= 0 || (x.project || "").toLowerCase().indexOf(h) >= 0;
    });
    var el = u && document.getElementById("u-" + slug(u.name));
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
      document.getElementById("read-at").textContent = P3Charts.dayLabel(P3Charts.dayKey(Date.parse(stamp), units[0].tz || "Asia/Dubai"), true);
      document.getElementById("unit-count").textContent = units.length;
      focusHash(units);
    })
    .catch(function () {
      document.getElementById("load-error").hidden = false;
      document.querySelectorAll(".needs-units").forEach(function (el) { el.hidden = true; });
    });
})();
