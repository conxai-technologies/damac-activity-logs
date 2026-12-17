/* Workflow stages tab: draws data/workflow-stages.json with assets/stages/stages.js.
   The data file is written by the Part 3 generator (tools/part3/) and merged by pull
   request; this page only reads it. */
(function () {
  "use strict";

  fetch("data/workflow-stages.json?v=" + Date.now(), { cache: "no-store" })
    .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(function (d) {
      var root = document.getElementById("ws-root");
      if (!(d.units || []).length) { document.getElementById("empty").hidden = false; return; }
      var s = WSStages.render(d, root);
      document.getElementById("unit-count").textContent = s.units;
      document.getElementById("read-at").textContent = s.read_label;
      document.getElementById("left-out").textContent = d.left_out || 0;
      WSStages.focus(d, location.hash);
    })
    .catch(function () { document.getElementById("load-error").hidden = false; });
})();
