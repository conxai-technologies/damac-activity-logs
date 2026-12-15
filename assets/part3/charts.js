/* Pilot time and motion – Part 3: the charts.

   P3Charts.render(units) draws the key figures, labour time by task, AI material
   snags deleted and edited, and the timeline into the elements with ids p3-strip,
   p3-labour, p3-deleted, p3-edited and p3-timeline (any that are missing are
   skipped). Numbers come from metrics.js. Used by the Part 3 tab and the generator. */
(function (root) {
  "use strict";

  var P3 = root.P3;

  /* ---------- small helpers ---------- */

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function fmtDur(mins) {
    var m = Math.round(mins || 0), h = Math.floor(m / 60);
    m -= h * 60;
    return h ? h + "h " + (m < 10 ? "0" : "") + m + "m" : m + "m";
  }
  function pct(n, d) { return d ? Math.round(100 * n / d) + "%" : "–"; }
  function plural(n, one, many) { return n + " " + (n === 1 ? one : (many || one + "s")); }
  function slug(s) { return String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, ""); }

  var fmtCache = {};
  function fmt(tz, opts) {
    var k = tz + JSON.stringify(opts);
    return fmtCache[k] || (fmtCache[k] = new Intl.DateTimeFormat("en-GB", Object.assign({ timeZone: tz }, opts)));
  }
  function dayKey(t, tz) {   // YYYY-MM-DD on the unit's own clock
    var p = {};
    fmt(tz, { year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date(t))
      .forEach(function (x) { p[x.type] = x.value; });
    return p.year + "-" + p.month + "-" + p.day;
  }
  function clock(t, tz) { return fmt(tz, { hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date(t)); }
  function dayLabel(key, long) {  // from YYYY-MM-DD, no time zone involved
    var d = new Date(key + "T12:00:00Z");
    return fmt("UTC", long ? { weekday: "short", day: "numeric", month: "short", year: "numeric" }
                           : { day: "numeric", month: "short" }).format(d);
  }
  function addDays(key, n) {
    var d = new Date(key + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() + n);
    return d.toISOString().slice(0, 10);
  }
  function daysBetween(a, b) { return Math.round((Date.parse(b + "T12:00:00Z") - Date.parse(a + "T12:00:00Z")) / 864e5); }

  /* ---------- tooltip ---------- */

  var tip;
  function setupTip() {
    if (tip) return;
    tip = document.createElement("div");
    tip.className = "tip"; tip.setAttribute("role", "tooltip"); tip.hidden = true;
    document.body.appendChild(tip);
    function show(el) {
      var t = el.getAttribute("data-tip"); if (!t) return;
      tip.innerHTML = t.split("\n").map(function (l, i) { return i ? esc(l) : "<b>" + esc(l) + "</b>"; }).join("<br>");
      tip.hidden = false;
      var r = el.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
      var x = Math.min(Math.max(8, r.left + r.width / 2 - w / 2), window.innerWidth - w - 8);
      var y = r.top - h - 8; if (y < 8) y = r.bottom + 8;
      tip.style.left = x + "px"; tip.style.top = y + "px";
    }
    function hide() { tip.hidden = true; }
    document.addEventListener("pointerover", function (e) { var el = e.target.closest && e.target.closest("[data-tip]"); if (el) show(el); });
    document.addEventListener("pointerout", function (e) { if (e.target.closest && e.target.closest("[data-tip]")) hide(); });
    document.addEventListener("focusin", function (e) { var el = e.target.closest && e.target.closest("[data-tip]"); if (el) show(el); });
    document.addEventListener("focusout", hide);
    window.addEventListener("scroll", hide, { passive: true });
  }
  function tipAttrs(text) {
    return ' tabindex="0" data-tip="' + esc(text) + '" aria-label="' + esc(text.replace(/\n/g, ". ")) + '"';
  }

  /* ---------- bar charts ---------- */

  function niceStep(max, maxTicks, steps) {
    for (var i = 0; i < steps.length; i++) if (max / steps[i] <= maxTicks) return steps[i];
    return steps[steps.length - 1];
  }
  function axis(max, step, label) {
    var out = "";
    for (var v = 0; v <= max + 1e-9; v += step)
      out += '<span class="tick" style="left:' + (100 * v / max).toFixed(3) + '%"><i></i><b>' + label(v) + "</b></span>";
    return '<div class="axis" aria-hidden="true">' + out + "</div>";
  }
  function barRow(frac, segs, end) {
    var w = (100 * frac).toFixed(3) + "%";
    return '<div class="row-t"><div class="track"><div class="bar" style="width:' + w + '">' + segs + "</div>"
      + '<span class="end mono" style="left:' + w + '">' + end + "</span></div></div>";
  }
  function axisRow(html) {
    return '<div class="row row-axis"><div class="row-l"></div><div class="row-t"><div class="track track-axis">' + html + "</div></div></div>";
  }
  function rowLabel(c, sub) {
    return '<div class="row-l"><a href="#u-' + esc(slug(c.u.name)) + '">' + esc(c.u.name) + "</a>"
      + (sub ? '<span class="row-sub">' + sub + "</span>" : "") + "</div>";
  }

  var SOURCE = {
    manual: function (c) { return plural(c.timer.filter(function (x) { return x.e === 1; }).length, "timer session"); },
    mep: function (c) { return plural(c.timer.filter(function (x) { return x.e === 3; }).length, "timer session"); },
    capture: function (c) {
      if (!c.capEntered) return "From the QA/QC timer";
      return c.caps.filter(function (k) { return k.minutes != null; }).map(function (k) {
        return "Capture " + k.n + ": " + fmtDur(k.minutes) + (k.date ? ", " + dayLabel(k.date) : "");
      }).join("\n");
    },
    review: function (c) { return plural(c.review.length, "section") + ", " + plural(sumN(c.review), "action") + " in the change log"; },
    upload: function (c) { return plural(c.uploads.length, "section") + ", " + plural(sumN(c.uploads), "upload") + " in the change log"; },
    desnag: function (c) { return plural(c.desnag.length, "section") + ", " + plural(sumN(c.desnag), "decision") + " in the change log"; },
    other: function () { return "QA/QC timer"; }
  };
  function sumN(list) { return list.reduce(function (a, s) { return a + s.n; }, 0); }

  function renderLabour(el, cs) {
    var max = Math.max.apply(null, cs.map(function (c) { return c.total; }).concat([1]));
    var step = niceStep(max, 6, [5, 10, 15, 30, 60, 120, 240, 480, 960, 1920]);
    var top = Math.ceil(max / step) * step;
    var used = P3.TASKS.filter(function (t) { return cs.some(function (c) { return c.mins[t.key] > 0; }) || t.key === "capture"; });
    var legend = used.map(function (t) {
      var sum = cs.reduce(function (a, c) { return a + c.mins[t.key]; }, 0);
      return '<span class="lg t-' + t.key + '"><i class="sw"></i>' + esc(t.label) + ' <b class="mono">' + fmtDur(sum) + "</b></span>";
    }).join("");
    var rows = cs.map(function (c) {
      var segs = used.filter(function (t) { return c.mins[t.key] > 0; }).map(function (t) {
        return '<i class="seg t-' + t.key + '" style="flex:' + c.mins[t.key].toFixed(3) + '"'
          + tipAttrs(c.u.name + "\n" + t.label + ": " + fmtDur(c.mins[t.key]) + "\n" + SOURCE[t.key](c)) + "></i>";
      }).join("");
      var notes = [];
      if (!c.capEntered && !c.mins.capture) notes.push("capture time not entered");
      if (!c.u.timer) notes.push("timer not read");
      if (c.longTimer.length) notes.push(plural(c.longTimer.length, "timer session") + " over " + P3.MAX_TIMER / 60 + " h left out");
      return '<div class="row">' + rowLabel(c, esc([plural(c.manualSnags.length, "manual snag")].concat(notes).join(" · ")))
        + barRow(c.total / top, segs, fmtDur(c.total)) + "</div>";
    }).join("");
    var head = "<tr><th>Unit</th>" + used.map(function (t) { return "<th>" + esc(t.label) + "</th>"; }).join("") + "<th>Total</th></tr>";
    var body = cs.map(function (c) {
      return "<tr><th>" + esc(c.u.name) + "</th>" + used.map(function (t) {
        return '<td class="mono">' + (c.mins[t.key] ? fmtDur(c.mins[t.key]) : "–") + "</td>";
      }).join("") + '<td class="mono"><b>' + fmtDur(c.total) + "</b></td></tr>";
    }).join("");
    el.innerHTML = '<div class="legend">' + legend + "</div>"
      + '<div class="chart">' + rows + axisRow(axis(top, step, fmtDur)) + "</div>"
      + '<details class="tview"><summary>Show as table, with every change-log section</summary><table class="t">' + head + body + "</table>"
      + cs.map(sectionTables).join("") + "</details>";
  }

  function sectionTables(c) {
    var kinds = [
      { list: c.review, title: "QA review of AI snags", what: "Actions" },
      { list: c.uploads, title: "Contractor photo uploads", what: "Uploads", photos: true },
      { list: c.desnag, title: "QA desnagging", what: "Decisions", accepted: true }
    ];
    return kinds.filter(function (k) { return k.list.length; }).map(function (k) {
      return '<h3 class="t-h">' + esc(c.u.name) + ": " + esc(k.title) + '</h3><table class="t"><tr><th>Day</th><th>Person</th><th>From</th><th>To</th><th>'
        + k.what + "</th>" + (k.photos ? "<th>Photos</th>" : "") + (k.accepted ? "<th>Accepted</th>" : "") + "<th>Time</th></tr>"
        + k.list.map(function (s) {
          return "<tr><td>" + dayLabel(dayKey(s.s, c.tz), true) + "</td><td>" + esc(s.u) + '</td><td class="mono">' + clock(s.s, c.tz)
            + '</td><td class="mono">' + clock(s.f, c.tz) + '</td><td class="mono">' + s.n + "</td>"
            + (k.photos ? '<td class="mono">' + s.acts.reduce(function (a, x) { return a + x.p; }, 0) + "</td>" : "")
            + (k.accepted ? '<td class="mono">' + s.acts.filter(function (x) { return P3.ACCEPTED[x.o]; }).length + "</td>" : "")
            + '<td class="mono">' + fmtDur(s.mins) + "</td></tr>";
        }).join("") + "</table>";
    }).join("");
  }

  function renderShare(el, cs, part, partLabel, restLabel, cls, tipFor, extraCols) {
    var max = Math.max.apply(null, cs.map(function (c) { return c.matCount; }).concat([1]));
    var step = niceStep(max, 6, [5, 10, 20, 25, 50, 100, 200, 250, 500, 1000]);
    var top = Math.ceil(max / step) * step;
    var rows = cs.map(function (c) {
      var n = part(c), rest = c.matCount - n;
      return '<div class="row">' + rowLabel(c, plural(c.matCount, "AI material snag"))
        + barRow(c.matCount / top,
            (n ? '<i class="seg ' + cls + '" style="flex:' + n + '"' + tipAttrs(tipFor(c)) + "></i>" : "")
            + (rest ? '<i class="seg rest" style="flex:' + rest + '"' + tipAttrs(c.u.name + "\n" + restLabel + ": " + rest + " of " + c.matCount) + "></i>" : ""),
            pct(n, c.matCount)) + "</div>";
    }).join("");
    var legend = '<span class="lg ' + cls + '"><i class="sw"></i>' + partLabel + '</span><span class="lg rest"><i class="sw"></i>' + restLabel + "</span>";
    var head = "<tr><th>Unit</th><th>AI material snags</th><th>" + partLabel + "</th><th>Share</th>" + (extraCols ? extraCols.head : "") + "</tr>";
    var body = cs.map(function (c) {
      return "<tr><th>" + esc(c.u.name) + '</th><td class="mono">' + c.matCount + '</td><td class="mono">' + part(c)
        + '</td><td class="mono">' + pct(part(c), c.matCount) + "</td>" + (extraCols ? extraCols.row(c) : "") + "</tr>";
    }).join("");
    el.innerHTML = '<div class="legend">' + legend + "</div>"
      + '<div class="chart">' + rows + axisRow(axis(top, step, String)) + "</div>"
      + '<details class="tview"><summary>Show as table</summary><table class="t">' + head + body + "</table></details>";
  }

  /* ---------- timeline: one line per unit, a point per activity and day ---------- */

  var LANES = [
    { key: "capture", label: "Matterport capture" },
    { key: "published", label: "AI snags published" },
    { key: "manual", label: "Manual snagging" },
    { key: "mep", label: "MEP snagging" },
    { key: "review", label: "QA review of AI snags" },
    { key: "upload", label: "Contractor photo uploads" },
    { key: "desnag", label: "QA desnagging" },
    { key: "other", label: "Other timed work" }
  ];
  var LANE = {}; LANES.forEach(function (l) { LANE[l.key] = l; });

  function timelineItems(c) {
    var tz = c.tz, items = {};   // lane -> day -> {mins, lines, n2}
    function add(lane, day, mins, line, extra) {
      var d = ((items[lane] = items[lane] || {})[day] = items[lane][day] || { mins: 0, lines: [] });
      d.mins += mins || 0; if (line) d.lines.push(line);
      if (extra) Object.assign(d, extra);
    }
    var capDates = c.caps.filter(function (k) { return k.date; });
    capDates.forEach(function (k) {
      add("capture", k.date, k.minutes || 0, "Capture " + k.n + (k.minutes != null ? ": " + fmtDur(k.minutes) : ", time not entered"),
          k.n === 2 ? { second: true } : null);
    });
    if (c.published) {
      var pd = dayKey(Date.parse(c.published), tz);
      var n = (c.u.issues || []).filter(function (i) { return i.ai && dayKey(Date.parse(i.c), tz) === pd; }).length;
      add("published", pd, 0, plural(n, "AI snag") + ", first at " + clock(Date.parse(c.published), tz));
    }
    c.timer.forEach(function (t) {
      var lane = P3.TIMER_TASK[t.e] || "other";
      if (lane === "capture" && capDates.length) return;
      add(lane, dayKey(t.s, tz), (t.f - t.s) / 60000, clock(t.s, tz) + "–" + clock(t.f, tz) + " " + t.u + " (timer: " + (P3.TIMER_EVENTS[t.e] || "activity " + t.e) + ")");
    });
    c.review.forEach(function (s) {
      add("review", dayKey(s.s, tz), s.mins, clock(s.s, tz) + "–" + clock(s.f, tz) + " " + s.u + ", " + plural(s.n, "action"));
    });
    c.uploads.forEach(function (s) {
      var ph = s.acts.reduce(function (a, x) { return a + x.p; }, 0);
      add("upload", dayKey(s.s, tz), s.mins, clock(s.s, tz) + "–" + clock(s.f, tz) + " " + s.u + ", " + plural(s.n, "upload") + (ph ? ", " + plural(ph, "photo") : ""));
    });
    c.desnag.forEach(function (s) {
      var ok = s.acts.filter(function (x) { return P3.ACCEPTED[x.o]; }).length;
      add("desnag", dayKey(s.s, tz), s.mins, clock(s.s, tz) + "–" + clock(s.f, tz) + " " + s.u + ", " + plural(s.n, "decision") + " (" + ok + " accepted)");
    });
    var made = {};
    c.manualSnags.forEach(function (i) { var d = dayKey(Date.parse(i.c), tz); made[d] = (made[d] || 0) + 1; });
    Object.keys(made).forEach(function (d) { add("manual", d, 0, plural(made[d], "manual snag") + " uploaded"); });
    var days = {};
    Object.keys(items).forEach(function (l) { Object.keys(items[l]).forEach(function (d) { days[d] = 1; }); });
    return { items: items, days: Object.keys(days).sort() };
  }

  function renderTimeline(el, cs) {
    var per = cs.map(function (c) { return Object.assign({ c: c }, timelineItems(c)); });
    var all = [];
    per.forEach(function (p) { all = all.concat(p.days); });
    all.sort();
    if (!all.length) { el.innerHTML = '<p class="card-sub">No dated activity yet.</p>'; return; }
    var first = addDays(all[0], -1), last = addDays(all[all.length - 1], 1), span = daysBetween(first, last) + 1;
    var tickEvery = span <= 16 ? 1 : span <= 32 ? 2 : span <= 70 ? 7 : span <= 140 ? 14 : 28;
    function x(day) { return 100 * (daysBetween(first, day) + 0.5) / span; }
    var ticks = "";
    for (var i = 0; i < span; i += tickEvery) {
      var d = addDays(first, i);
      ticks += '<span class="tick" style="left:' + x(d).toFixed(3) + '%"><i></i><b>' + dayLabel(d) + "</b></span>";
    }
    var present = {};
    var rows = per.map(function (p) {
      var c = p.c, id = "u-" + slug(c.u.name);
      if (!p.days.length) {
        return '<div class="row tl-row" id="' + id + '">' + rowLabel(c, "no dated activity yet") + '<div class="row-t"><div class="tl-track"></div></div></div>';
      }
      var x0 = x(p.days[0]), x1 = x(p.days[p.days.length - 1]);
      var dots = p.days.map(function (day) {
        var here = LANES.filter(function (l) { return p.items[l.key] && p.items[l.key][day]; });
        return here.map(function (l, j) {
          present[l.key] = true;
          var it = p.items[l.key][day];
          var off = ((j - (here.length - 1) / 2) * 12).toFixed(1);
          var text = c.u.name + " · " + l.label + "\n" + dayLabel(day, true) + (it.mins >= 0.5 ? " · " + fmtDur(it.mins) : "") + "\n" + it.lines.join("\n");
          return '<i class="pt t-' + l.key + (it.second ? " pt-2" : "") + '" style="left:calc(' + x(day).toFixed(3) + "% + " + off + 'px)"' + tipAttrs(text) + "></i>";
        }).join("");
      }).join("");
      var sub = dayLabel(p.days[0]) + " – " + dayLabel(p.days[p.days.length - 1]) + " · " + plural(daysBetween(p.days[0], p.days[p.days.length - 1]) + 1, "day");
      return '<div class="row tl-row" id="' + id + '">' + rowLabel(c, esc(sub))
        + '<div class="row-t"><div class="tl-track"><i class="tl-line" style="left:' + x0.toFixed(3) + "%;width:" + (x1 - x0).toFixed(3) + '%"></i>' + dots + "</div></div></div>";
    }).join("");
    var legend = LANES.filter(function (l) { return present[l.key]; }).map(function (l) {
      return '<span class="lg t-' + l.key + '"><i class="pt-sw' + (l.key === "published" ? " dia" : "") + '"></i>' + esc(l.label) + "</span>";
    }).join("") + (per.some(function (p) { return p.c.caps[1].date; }) ? '<span class="lg t-capture"><i class="pt-sw ring"></i>Second capture</span>' : "");
    var tableRows = [];
    per.forEach(function (p) {
      LANES.forEach(function (l) {
        Object.keys(p.items[l.key] || {}).forEach(function (d) {
          var it = p.items[l.key][d];
          tableRows.push([p.c.u.name, d, "<tr><th>" + esc(p.c.u.name) + "</th><td>" + dayLabel(d, true) + "</td><td>" + esc(l.label) + '</td><td class="mono">'
            + (it.mins >= 0.5 ? fmtDur(it.mins) : "–") + "</td><td>" + esc(it.lines.join("; ")) + "</td></tr>"]);
        });
      });
    });
    tableRows.sort(function (a, b) { return a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : a[1] < b[1] ? -1 : a[1] > b[1] ? 1 : 0; });
    el.innerHTML = '<div class="legend">' + legend + "</div>"
      + '<div class="chart tl">' + rows + axisRow('<div class="axis" aria-hidden="true">' + ticks + "</div>") + "</div>"
      + '<details class="tview"><summary>Show as table</summary><table class="t"><tr><th>Unit</th><th>Day</th><th>Activity</th><th>Time</th><th>Detail</th></tr>'
      + tableRows.map(function (r) { return r[2]; }).join("") + "</table></details>";
  }

  function renderStrip(el, cs) {
    var total = cs.reduce(function (a, c) { return a + c.total; }, 0);
    var mat = cs.reduce(function (a, c) { return a + c.matCount; }, 0);
    var del = cs.reduce(function (a, c) { return a + c.deleted; }, 0);
    var ed = cs.reduce(function (a, c) { return a + c.edited; }, 0);
    var tiles = [
      ["Units", cs.length, cs.map(function (c) { return c.u.name; }).join(", ")],
      ["Labour time", fmtDur(total), "timer, change log and captures entered"],
      ["AI material snags", mat, "published by AI on QA/QC"],
      ["Deleted", pct(del, mat), del + " of " + mat],
      ["Edited", pct(ed, mat), ed + " of " + mat + " (priority, type, details, description)"]
    ];
    el.innerHTML = tiles.map(function (t) {
      return '<div><span class="k">' + t[0] + '</span><span class="v">' + esc(t[1]) + '</span><span class="s">' + esc(t[2]) + "</span></div>";
    }).join("");
  }

  function render(units) {
    setupTip();
    var cs = units.map(P3.compute);
    var el;
    if ((el = $("p3-strip"))) renderStrip(el, cs);
    if ((el = $("p3-labour"))) renderLabour(el, cs);
    if ((el = $("p3-deleted"))) renderShare(el, cs, function (c) { return c.deleted; }, "Deleted", "Not deleted", "del",
      function (c) { return c.u.name + "\nDeleted: " + c.deleted + " of " + c.matCount + " (" + pct(c.deleted, c.matCount) + ")"; });
    if ((el = $("p3-edited"))) renderShare(el, cs, function (c) { return c.edited; }, "Edited", "Not edited", "chg",
      function (c) {
        return c.u.name + "\nEdited: " + c.edited + " of " + c.matCount + " (" + pct(c.edited, c.matCount) + ")\n"
          + P3.FIELDS.map(function (f) { return f[0].toUpperCase() + f.slice(1) + " " + c.byField[f]; }).join(" · ")
          + (c.editedDeleted ? "\n" + c.editedDeleted + " of these later deleted" : "");
      },
      { head: P3.FIELDS.map(function (f) { return "<th>" + f[0].toUpperCase() + f.slice(1) + "</th>"; }).join("") + "<th>Then deleted</th>",
        row: function (c) { return P3.FIELDS.map(function (f) { return '<td class="mono">' + c.byField[f] + "</td>"; }).join("") + '<td class="mono">' + c.editedDeleted + "</td>"; } });
    if ((el = $("p3-timeline"))) renderTimeline(el, cs);
    return cs;
  }

  root.P3Charts = { render: render, fmtDur: fmtDur, dayLabel: dayLabel, dayKey: dayKey, slug: slug, esc: esc, plural: plural, pct: pct };
})(window);
