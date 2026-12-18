/* Workflow stages: where each unit is in QA/QC's workflow, drawn from the stage that
   tools/part3/part3.py keeps in each unit's record. Shared by the Pilot time and motion -
   latest tab (assets/part3/page.js) and the Part 3 generator's preview.
   WSStages.fromUnits(data) builds the record {workflow, steps, units, read_at};
   WSStages.render(rec, root) fills root and returns {units, read_at, read_label}. */
(function () {
  "use strict";

  var QAQC = "https://qaqc.conxai.ai/projects/";
  var STATE = {
    done: "Done",
    available: "Open",
    awaiting_gate: "Waiting for fixes",
    locked: "Not open yet",
    current: "Current stage"
  };

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function plural(n, w) { return n + " " + w + (n === 1 ? "" : "s"); }
  function slug(s) { return String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, ""); }

  function readLabel(iso) {
    var d = new Date(iso);
    if (isNaN(d)) return "–";
    return new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Dubai", day: "numeric", month: "short", year: "numeric" }).format(d)
      + ", " + new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Dubai", hour: "2-digit", minute: "2-digit" }).format(d)
      + " Dubai";
  }

  /* ---------- tooltip (own attribute, so it never doubles up with the Part 3 charts' one) ---------- */

  var tip;
  function setupTip() {
    if (tip) return;
    tip = document.createElement("div");
    tip.className = "wtip"; tip.setAttribute("role", "tooltip"); tip.hidden = true;
    document.body.appendChild(tip);
    function show(el) {
      var t = el.getAttribute("data-wtip"); if (!t) return;
      tip.innerHTML = t.split("\n").map(function (l, i) { return i ? esc(l) : "<b>" + esc(l) + "</b>"; }).join("<br>");
      tip.hidden = false;
      var r = el.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
      var x = Math.min(Math.max(8, r.left + r.width / 2 - w / 2), window.innerWidth - w - 8);
      var y = r.top - h - 8; if (y < 8) y = r.bottom + 8;
      tip.style.left = x + "px"; tip.style.top = y + "px";
    }
    function hide() { tip.hidden = true; }
    function at(e) { return e.target.closest && e.target.closest("[data-wtip]"); }
    document.addEventListener("pointerover", function (e) { var el = at(e); if (el) show(el); });
    document.addEventListener("pointerout", function (e) { if (at(e)) hide(); });
    document.addEventListener("focusin", function (e) { var el = at(e); if (el) show(el); });
    document.addEventListener("focusout", hide);
    window.addEventListener("scroll", hide, { passive: true });
  }
  function tipAttr(text) { return ' data-wtip="' + esc(text) + '"'; }
  function focusTip(text) { return ' tabindex="0"' + tipAttr(text) + ' aria-label="' + esc(text.replace(/\n/g, ". ")) + '"'; }

  /* ---------- where a unit is ---------- */

  function stageIndex(rec, u) {
    var i = rec.workflow.findIndex(function (s) { return s.id === u.stage; });
    return i < 0 ? 1 : i;
  }

  function gateText(g) {
    var hp = g.hp_total ? "high priority " + g.hp_fixed + " of " + g.hp_total + " fixed (all needed)" : "no high-priority snags";
    return g.percent + "% of material snags fixed (" + g.required + "% needed), " + hp + ", capture " + g.capture;
  }

  /* The step a Stage 1 unit has reached: its first step not done. */
  function currentStep(u) {
    if (u.stage !== "1" || !u.steps) return -1;
    return u.steps.findIndex(function (s) { return s !== "done"; });
  }

  function stepTip(rec, u, j) {
    var step = rec.steps[j], st = u.steps[j], g = (u.gates || {})[step.id];
    var head = "Stage 1 · " + step.name;
    if (st === "done") {
      return head + "\nDone" + ((u.counted_done || []).indexOf(step.id) >= 0 ? ": counted as done, as the unit has a second capture" : "");
    }
    if (st === "awaiting_gate") return head + "\nWaiting for fixes: " + gateText(g);
    if (st === "available") return head + "\nOpen" + (g ? ": fix target met, " + gateText(g) : ": can be ticked on QA/QC once done");
    var need = step.fixed ? " and the " + step.fixed + "% fix target" : "";
    return head + "\nNot open yet: needs the steps before it" + need;
  }

  function describe(rec, u) {
    var k = stageIndex(rec, u), s = rec.workflow[k];
    if (u.stage !== "1") {
      return { head: s.label + " · " + s.name, tag: "current", sub: s.method };
    }
    var j = currentStep(u);
    if (j < 0) return { head: "All Stage 1 steps done", tag: "ready", sub: "Ready to move to Stage 2 on QA/QC" };
    var step = rec.steps[j], st = u.steps[j], g = (u.gates || {})[step.id], sub;
    if (st === "awaiting_gate") sub = gateText(g);
    else if (g) sub = "Fix target met: " + gateText(g);
    else {
      var also = rec.steps.filter(function (x, i) { return i > j && u.steps[i] === "available"; }).map(function (x) { return x.name; });
      sub = also.length ? "Also open: " + also.join(", ") : "Can be ticked on QA/QC once done";
    }
    return { head: "Step " + (j + 1) + " of " + rec.steps.length + " · " + step.name, tag: st, sub: sub };
  }

  /* ---------- the workflow, as on QA/QC's overview ---------- */

  function pipeline(rec) {
    var counts = rec.workflow.map(function () { return 0; });
    rec.units.forEach(function (u) { counts[stageIndex(rec, u)]++; });
    return '<ol class="wf" aria-label="Units in each workflow stage">' + rec.workflow.map(function (s, i) {
      return '<li class="wf-s' + (counts[i] ? " has" : "") + '">'
        + '<span class="wf-k">' + esc(s.label) + ' · ' + esc(s.method) + '</span>'
        + '<span class="wf-n">' + esc(s.name) + '</span>'
        + '<span class="wf-v">' + counts[i] + ' <small>' + (counts[i] === 1 ? "unit" : "units") + '</small></span></li>';
    }).join("") + '</ol>';
  }

  /* ---------- units ---------- */

  function track(rec, u) {
    var k = stageIndex(rec, u);
    var groups = rec.workflow.map(function (s, i) {
      if (s.id === "1") {
        var pips = rec.steps.map(function (step, j) {
          var st = i < k ? "done" : i > k ? "locked" : u.steps[j];
          var t = i === k ? stepTip(rec, u, j) : "Stage 1 · " + step.name + "\n" + (i < k ? "Done" : "Not reached yet");
          return '<span class="pip s-' + st + '"' + tipAttr(t) + '></span>';
        }).join("");
        return '<span class="grp g1">' + pips + '</span>';
      }
      var st = i < k ? "done" : i === k ? "current" : "locked";
      var t2 = s.label + " · " + s.name + "\n" + (st === "done" ? "Passed" : st === "current" ? "Current stage" : "Not reached yet");
      return '<span class="grp"><span class="pip wide s-' + st + '"' + tipAttr(t2) + '></span></span>';
    }).join("");
    return '<span class="trk">' + groups + '</span>';
  }

  function axis(rec) {
    return '<span class="trk ws-axis" aria-hidden="true">' + rec.workflow.map(function (s) {
      return '<span class="grp' + (s.id === "1" ? " g1" : "") + '"><span class="ax">' + esc(s.id === "1" ? "Stage 1 steps" : s.id === "dlp" ? "DLP" : s.id) + '</span></span>';
    }).join("") + '</span>';
  }

  function tag(t) {
    var label = t === "ready" ? "Ready for Stage 2" : STATE[t];
    return '<span class="ws-tag s-' + t + '"><i></i>' + esc(label) + '</span>';
  }

  function unitRow(rec, u) {
    var d = describe(rec, u);
    var where = rec.workflow[stageIndex(rec, u)];
    var label = where.label + (u.stage === "1" && currentStep(u) >= 0 ? ", " + d.head.toLowerCase() : "") + ": " + (d.tag === "ready" ? "ready for Stage 2" : STATE[d.tag].toLowerCase());
    return '<tr id="w-' + slug(u.name) + '">'
      + '<th scope="row"><a href="' + QAQC + esc(u.id) + '/quality-check/dashboard">' + esc(u.name) + '</a>'
      + (u.captures > 1 ? '<span class="ws-sub">' + plural(u.captures, "capture") + '</span>' : "") + '</th>'
      + '<td><span role="img" aria-label="' + esc(label) + '">' + track(rec, u) + '</span></td>'
      + '<td><span class="ws-now">' + esc(d.head) + ' ' + tag(d.tag) + '</span><span class="ws-sub">' + esc(d.sub) + '</span></td>'
      + '</tr>';
  }

  function units(rec) {
    var devs = [];
    rec.units.forEach(function (u) {
      var d = devs.find(function (x) { return x.name === u.development; });
      if (!d) devs.push(d = { name: u.development, units: [] });
      d.units.push(u);
    });
    devs.sort(function (a, b) { return b.units.length - a.units.length || a.name.localeCompare(b.name); });
    return devs.map(function (d) {
      return '<div class="ws-dev"><h3>' + esc(d.name) + ' <span>' + plural(d.units.length, "unit") + '</span></h3>'
        + '<div class="ws-scroll"><table class="ws-t"><thead><tr><th scope="col">Unit</th><th scope="col">' + axis(rec)
        + '</th><th scope="col">Now</th></tr></thead><tbody>'
        + d.units.map(function (u) { return unitRow(rec, u); }).join("") + '</tbody></table></div></div>';
    }).join("");
  }

  function legend() {
    return '<p class="legend ws-legend">'
      + ["done", "available", "awaiting_gate", "locked"].map(function (s) {
        return '<span><span class="pip s-' + s + '"></span>' + STATE[s] + '</span>';
      }).join("")
      + '<span><span class="pip wide s-current"></span>' + STATE.current + ' (after Stage 1)</span></p>';
  }

  function render(rec, root) {
    setupTip();
    root.innerHTML = pipeline(rec)
      + '<h3 class="ws-h">Units</h3>'
      + '<p class="card-sub ws-sub-h">Each unit&rsquo;s place in the workflow: Stage 0, the seven Stage 1 steps, then Stages 2 to 4 and the defects liability period. '
      + 'Hover a mark for the step; the unit opens its QA/QC dashboard.</p>'
      + legend() + units(rec);
    return { units: rec.units.length, read_at: rec.read_at, read_label: readLabel(rec.read_at) };
  }

  /* The record to draw from the tab's data: each unit carries its own stage. */
  function fromUnits(data, units) {
    var list = (units || data.units || []).filter(function (u) { return u.stage; });
    var read = list.map(function (u) { return u.stage.read_at || u.fetched_at || ""; }).sort();
    return {
      workflow: data.workflow, steps: data.steps,
      read_at: read.length ? read[read.length - 1] : null, oldest: read.length ? read[0] : null,
      units: list.map(function (u) { return Object.assign({ id: u.id, name: u.name, project: u.project }, u.stage); })
    };
  }

  function focus(rec, hash) {
    var h = decodeURIComponent(String(hash || "").replace(/^#/, "")).replace(/^w-/, "").toLowerCase();
    if (!h) return;
    var u = rec.units.find(function (x) {
      return slug(x.name) === slug(h) || x.name.toLowerCase().indexOf(h) >= 0 || (x.project || "").toLowerCase().indexOf(h) >= 0;
    });
    var el = u && document.getElementById("w-" + slug(u.name));
    if (el) { el.classList.add("hl"); el.scrollIntoView({ block: "center" }); }
  }

  window.WSStages = { render: render, fromUnits: fromUnits, focus: focus, readLabel: readLabel, describe: describe, currentStep: currentStep };
})();
