/* Pilot time and motion – latest: the charts.

   P3Charts.render(units) draws the key figures, labour time by task, the number of
   snags, AI material snags deleted and edited, and the timeline into the elements
   with ids p3-strip, p3-labour, p3-snags, p3-deleted, p3-edited and p3-timeline (any
   that are missing are skipped). Numbers come from metrics.js. Used by the tab and
   the Part 3 generator. */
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
  // A bar ends in its figure (time, share or count), then a muted count beside it and,
  // where something needs saying, a "!" mark whose tooltip says it.
  function barRow(frac, segs, end, note, flag) {
    var w = (100 * frac).toFixed(3) + "%";
    return '<div class="row-t"><div class="track"><div class="bar" style="width:' + w + '">' + segs + "</div>"
      + '<span class="end" style="left:' + w + '">' + endText(end, note, flag) + "</span></div></div>";
  }
  function endText(end, note, flag) {
    return '<b class="mono">' + esc(end) + "</b>" + (note ? '<span class="end-n">' + esc(note) + "</span>" : "") + (flag || "");
  }
  function flagMark(c, notes) {
    return notes.length ? '<span class="flag" role="img"' + tipAttrs(c.u.name + "\n" + notes.join("\n")) + ">!</span>" : "";
  }
  // Room to keep right of the bars for the longest end label: all of it, and the figure
  // alone on a narrow screen, where the muted count is left to the tooltip and table.
  function endRoom(labels) {
    var full = 0, short = 0;
    labels.forEach(function (l) {
      var main = String(l.end).length * 7.6 + 12, flag = l.flags && l.flags.length ? 21 : 0;
      full = Math.max(full, main + (l.note ? 6 + String(l.note).length * 6.4 : 0) + flag);
      short = Math.max(short, main + flag);
    });
    return ' style="--end:' + Math.ceil(full) + "px;--end-s:" + Math.ceil(short) + 'px"';
  }
  function axisRow(html) {
    return '<div class="row row-axis"><div class="row-l"></div><div class="row-t"><div class="track track-axis">' + html + "</div></div></div>";
  }
  function rowLabel(c) {
    return '<div class="row-l"><a href="#u-' + esc(slug(c.u.name)) + '">' + esc(c.u.name) + "</a></div>";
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
    var labels = cs.map(function (c) {
      var flags = [];
      if (!c.capEntered && !c.mins.capture) flags.push("Capture time not entered");
      if (!c.u.timer) flags.push("Timer not read");
      if (c.longTimer.length) flags.push(plural(c.longTimer.length, "timer session") + " over " + P3.MAX_TIMER / 60 + " h left out");
      return { end: fmtDur(c.total), note: plural(c.manualSnags.length, "manual snag"), flags: flags };
    });
    var rows = cs.map(function (c, i) {
      var segs = used.filter(function (t) { return c.mins[t.key] > 0; }).map(function (t) {
        return '<i class="seg t-' + t.key + '" style="flex:' + c.mins[t.key].toFixed(3) + '"'
          + tipAttrs(c.u.name + "\n" + t.label + ": " + fmtDur(c.mins[t.key]) + "\n" + SOURCE[t.key](c)) + "></i>";
      }).join("");
      var l = labels[i];
      return '<div class="row">' + rowLabel(c) + barRow(c.total / top, segs, l.end, l.note, flagMark(c, l.flags)) + "</div>";
    }).join("");
    var head = "<tr><th>Unit</th>" + used.map(function (t) { return "<th>" + esc(t.label) + "</th>"; }).join("")
      + "<th>Total</th><th>Manual snags</th><th>Notes</th></tr>";
    var body = cs.map(function (c, i) {
      return "<tr><th>" + esc(c.u.name) + "</th>" + used.map(function (t) {
        return '<td class="mono">' + (c.mins[t.key] ? fmtDur(c.mins[t.key]) : "–") + "</td>";
      }).join("") + '<td class="mono"><b>' + fmtDur(c.total) + '</b></td><td class="mono">' + c.manualSnags.length
        + "</td><td>" + esc(labels[i].flags.join("; ")) + "</td></tr>";
    }).join("");
    el.innerHTML = '<div class="legend">' + legend + "</div>"
      + '<div class="chart"' + endRoom(labels) + ">" + rows + axisRow(axis(top, step, fmtDur)) + "</div>"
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
    var labels = cs.map(function (c) {
      var n = part(c);
      return { end: pct(n, c.matCount), note: c.matCount ? n.toLocaleString("en-GB") + " of " + c.matCount.toLocaleString("en-GB") : "no AI material snags" };
    });
    var rows = cs.map(function (c, i) {
      var n = part(c), rest = c.matCount - n;
      return '<div class="row">' + rowLabel(c)
        + barRow(c.matCount / top,
            (n ? '<i class="seg ' + cls + '" style="flex:' + n + '"' + tipAttrs(tipFor(c)) + "></i>" : "")
            + (rest ? '<i class="seg rest" style="flex:' + rest + '"' + tipAttrs(c.u.name + "\n" + restLabel + ": " + rest + " of " + c.matCount) + "></i>" : ""),
            labels[i].end, labels[i].note) + "</div>";
    }).join("");
    var legend = '<span class="lg ' + cls + '"><i class="sw"></i>' + partLabel + '</span><span class="lg rest"><i class="sw"></i>' + restLabel + "</span>";
    var head = "<tr><th>Unit</th><th>AI material snags</th><th>" + partLabel + "</th><th>Share</th>" + (extraCols ? extraCols.head : "") + "</tr>";
    var body = cs.map(function (c) {
      return "<tr><th>" + esc(c.u.name) + '</th><td class="mono">' + c.matCount + '</td><td class="mono">' + part(c)
        + '</td><td class="mono">' + pct(part(c), c.matCount) + "</td>" + (extraCols ? extraCols.row(c) : "") + "</tr>";
    }).join("");
    el.innerHTML = '<div class="legend">' + legend + "</div>"
      + '<div class="chart"' + endRoom(labels) + ">" + rows + axisRow(axis(top, step, String)) + "</div>"
      + '<details class="tview"><summary>Show as table</summary><table class="t">' + head + body + "</table></details>";
  }

  /* ---------- number of snags: one stacked bar per unit, by priority, creator or status ---------- */

  /* Colours, checked with the dataviz palette validator on the white surface:
     priority is a one-hue ordinal ramp (light end 2.1:1); creators and statuses take
     categorical hues in a fixed order whose neighbours in any unit's bar pass (worst
     CVD ΔE 12.6, normal vision 17.2); grey is the fold for the rare ones. Several
     hues sit below 3:1 on white, so every bar has a tooltip and a table view. */
  var PRIORITY = [
    { key: "high", label: "High", c: "#8e2430" },
    { key: "medium", label: "Medium", c: "#d0634d" },
    { key: "low", label: "Low", c: "#eda083" },
    { key: "", label: "No priority", c: "#c9d4de" }
  ];
  var STATUS = [
    { key: "open", label: "Open", c: "#f2a600" },
    { key: "other", label: "Other open statuses", c: "#9aa1a8", of: ["attended", "re_assigned", "re_opened_key_released", "in_dispute"] },
    { key: "re_opened", label: "Re-opened", c: "#ec4647" },
    { key: "accepted_needs_rework", label: "Accepted, needs rework", c: "#9b2f86" },
    { key: "rectified", label: "Rectified", c: "#257de0" },
    { key: "fixed", label: "Fixed", c: "#00b894" },
    { key: "verified", label: "Verified", c: "#6a4ce2" },
    { key: "closed", label: "Closed", c: "#008a17" },
    { key: "nis", label: "Not in scope", c: "#c9d4de" }
  ];
  var STATUS_NAME = { open: "Open", attended: "Attended", fixed: "Fixed", rectified: "Rectified", verified: "Verified",
    accepted_needs_rework: "Accepted, needs rework", re_assigned: "Re-assigned", re_opened: "Re-opened",
    re_opened_key_released: "Re-opened, key released", in_dispute: "In dispute", nis: "Not in scope", closed: "Closed" };
  var AI_HUE = "#257de0", PEOPLE_HUES = ["#f47230", "#00b894", "#f2a600", "#6a4ce2"], FOLD = "#9aa1a8";

  function statusGroup(st) {
    var g = STATUS.find(function (x) { return x.key === st || (x.of && x.of.indexOf(st) >= 0); });
    return g ? g.key : "other";
  }

  // The categories of one breakdown, in stack order, each with a count per unit.
  function snagCats(cs, mode) {
    if (mode === "priority") {
      return PRIORITY.map(function (p) {
        return { label: p.label + (p.key ? " priority" : ""), short: p.label, c: p.c,
          n: function (c) { return c.snags.priority[p.key] || 0; } };
      });
    }
    if (mode === "status") {
      return STATUS.map(function (g) {
        return { label: g.label, short: g.label, c: g.c, n: function (c) {
          return Object.keys(c.snags.status).reduce(function (a, st) { return a + (statusGroup(st) === g.key ? c.snags.status[st] : 0); }, 0);
        }, detail: function (c) {
          return g.of ? Object.keys(c.snags.status).filter(function (st) { return statusGroup(st) === g.key; })
            .map(function (st) { return (STATUS_NAME[st] || st) + " " + c.snags.status[st]; }).join(", ") : "";
        } };
      });
    }
    // Added by: the AI first, then people by how many snags they added; past four
    // people, and anyone QA/QC can no longer name, fold into one grey.
    var tot = {};
    cs.forEach(function (c) { Object.keys(c.snags.by).forEach(function (k) { if (k !== "AI") tot[k] = (tot[k] || 0) + c.snags.by[k]; }); });
    var named = Object.keys(tot).filter(function (k) { return k !== "Unknown"; })
      .sort(function (a, b) { return tot[b] - tot[a] || (a < b ? -1 : 1); });
    var shown = named.slice(0, PEOPLE_HUES.length), rest = named.slice(PEOPLE_HUES.length).concat(tot.Unknown ? ["Unknown"] : []);
    var cats = [{ label: "AI (auto snagging)", short: "AI", c: AI_HUE, n: function (c) { return c.snags.by.AI || 0; } }]
      .concat(shown.map(function (k, i) {
        return { label: k, short: k, c: PEOPLE_HUES[i], n: function (c) { return c.snags.by[k] || 0; } };
      }));
    if (rest.length) {
      var onlyUnknown = rest.length === 1 && rest[0] === "Unknown";
      cats.push({ label: onlyUnknown ? "Person not named on QA/QC" : "Other people", short: "Other", c: FOLD,
        n: function (c) { return rest.reduce(function (a, k) { return a + (c.snags.by[k] || 0); }, 0); },
        detail: onlyUnknown ? null : function (c) {
          return rest.filter(function (k) { return c.snags.by[k]; }).map(function (k) {
            return (k === "Unknown" ? "not named on QA/QC" : k) + " " + c.snags.by[k];
          }).join(", ");
        } });
    }
    return cats;
  }

  var snagMode = "priority";
  var SNAG_MODES = [["priority", "Priority"], ["by", "Added by"], ["status", "Status"]];

  function renderSnags(el, cs) {
    var max = Math.max.apply(null, cs.map(function (c) { return c.snags.total; }).concat([1]));
    var step = niceStep(max, 6, [5, 10, 20, 25, 50, 100, 200, 250, 500, 1000]);
    var top = Math.ceil(max / step) * step;
    var cats = snagCats(cs, snagMode);
    var used = cats.filter(function (k) { return cs.some(function (c) { return k.n(c) > 0; }); });
    var legend = used.map(function (k) {
      var sum = cs.reduce(function (a, c) { return a + k.n(c); }, 0);
      return '<span class="lg" style="--c:' + k.c + '"><i class="sw"></i>' + esc(k.label) + ' <b class="mono">' + sum.toLocaleString("en-GB") + "</b></span>";
    }).join("");
    var labels = cs.map(function (c) {
      return { end: c.snags.total.toLocaleString("en-GB"), note: c.u.capture_no > 1 ? "capture " + c.u.capture_no : "" };
    });
    var rows = cs.map(function (c, i) {
      var t = c.snags.total;
      var segs = used.filter(function (k) { return k.n(c) > 0; }).map(function (k) {
        var n = k.n(c), d = k.detail ? k.detail(c) : "";
        return '<i class="seg" style="--c:' + k.c + ";flex:" + n + '"'
          + tipAttrs(c.u.name + "\n" + k.label + ": " + n + " of " + t + " (" + pct(n, t) + ")" + (d ? "\n" + d : "")) + "></i>";
      }).join("");
      return '<div class="row">' + rowLabel(c) + barRow(t / top, segs, labels[i].end, labels[i].note) + "</div>";
    }).join("");
    var buttons = SNAG_MODES.map(function (m) {
      return '<button type="button" class="seg-btn" data-mode="' + m[0] + '" aria-pressed="' + (m[0] === snagMode) + '">' + m[1] + "</button>";
    }).join("");
    el.innerHTML = '<div class="seg-ctl" role="group" aria-label="Break the snags down by">' + buttons + "</div>"
      + '<div class="legend">' + legend + "</div>"
      + '<div class="chart"' + endRoom(labels) + ">" + rows + axisRow(axis(top, step, String)) + "</div>"
      + '<details class="tview"><summary>Show as table, with every breakdown</summary>' + snagTable(cs) + "</details>";
    el.querySelectorAll(".seg-btn").forEach(function (b) {
      b.addEventListener("click", function () {
        snagMode = b.getAttribute("data-mode");
        renderSnags(el, cs);
        var nb = el.querySelector('.seg-btn[data-mode="' + snagMode + '"]');
        if (nb) nb.focus();
      });
    });
  }

  function snagTable(cs) {
    var cols = [{ h: "Snags", n: function (c) { return c.snags.total; }, b: true }];
    PRIORITY.forEach(function (p) {
      if (cs.some(function (c) { return c.snags.priority[p.key]; })) cols.push({ h: p.label, n: function (c) { return c.snags.priority[p.key] || 0; } });
    });
    var by = {};
    cs.forEach(function (c) { Object.keys(c.snags.by).forEach(function (k) { by[k] = (by[k] || 0) + c.snags.by[k]; }); });
    Object.keys(by).sort(function (a, b) { return a === "AI" ? -1 : b === "AI" ? 1 : a === "Unknown" ? 1 : b === "Unknown" ? -1 : by[b] - by[a]; })
      .forEach(function (k) { cols.push({ h: k === "AI" ? "Added by AI" : k === "Unknown" ? "Not named" : k, n: function (c) { return c.snags.by[k] || 0; } }); });
    var sts = {};
    cs.forEach(function (c) { Object.keys(c.snags.status).forEach(function (k) { sts[k] = 1; }); });
    Object.keys(STATUS_NAME).filter(function (k) { return sts[k]; }).concat(Object.keys(sts).filter(function (k) { return !STATUS_NAME[k]; }))
      .forEach(function (k) { cols.push({ h: STATUS_NAME[k] || k, n: function (c) { return c.snags.status[k] || 0; } }); });
    cols.push({ h: "Left out: non-material", n: function (c) { return c.snags.nonMaterial; } },
              { h: "Left out: deleted", n: function (c) { return c.snags.deleted; } });
    var head = "<tr><th>Unit</th>" + cols.map(function (k) { return "<th>" + esc(k.h) + "</th>"; }).join("") + "</tr>";
    var body = cs.map(function (c) {
      return "<tr><th>" + esc(c.u.name) + "</th>" + cols.map(function (k) {
        var v = k.n(c);
        return '<td class="mono">' + (k.b ? "<b>" + v + "</b>" : v || "–") + "</td>";
      }).join("") + "</tr>";
    }).join("");
    return '<div class="t-scroll"><table class="t">' + head + body + "</table></div>";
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
    var present = {}, endW = [];
    var rows = per.map(function (p) {
      var c = p.c, id = "u-" + slug(c.u.name);
      if (!p.days.length) {
        return '<div class="row tl-row" id="' + id + '">' + rowLabel(c) + '<div class="row-t"><div class="tl-track">'
          + '<span class="tl-end" style="left:0">no dated activity yet</span></div></div></div>';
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
      var lastDay = p.days[p.days.length - 1];
      var onLast = LANES.filter(function (l) { return p.items[l.key] && p.items[l.key][lastDay]; }).length;
      var days = plural(daysBetween(p.days[0], lastDay) + 1, "day");
      var endTip = c.u.name + "\n" + dayLabel(p.days[0], true) + " – " + dayLabel(lastDay, true) + ": " + days;
      endW.push((onLast - 1) * 6 + 11 + 7.1 * days.length);
      return '<div class="row tl-row" id="' + id + '">' + rowLabel(c)
        + '<div class="row-t"><div class="tl-track"><i class="tl-line" style="left:' + x0.toFixed(3) + "%;width:" + (x1 - x0).toFixed(3) + '%"></i>' + dots
        + '<span class="tl-end mono" style="left:calc(' + x1.toFixed(3) + "% + " + ((onLast - 1) * 6 + 11) + 'px)"' + tipAttrs(endTip) + ">" + days + "</span>"
        + "</div></div></div>";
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
      + '<div class="chart tl" style="--end:' + Math.ceil(Math.max.apply(null, endW.concat([60])) + 4) + 'px">' + rows + axisRow('<div class="axis" aria-hidden="true">' + ticks + "</div>") + "</div>"
      + '<details class="tview"><summary>Show as table</summary><table class="t"><tr><th>Unit</th><th>Day</th><th>Activity</th><th>Time</th><th>Detail</th></tr>'
      + tableRows.map(function (r) { return r[2]; }).join("") + "</table></details>";
  }

  // "Damac Lagoons 21, Damac 4, Damac Hills 1": units per development, largest first.
  function devCount(cs) {
    var n = {};
    cs.forEach(function (c) { var d = (c.u.stage && c.u.stage.development) || "Other"; n[d] = (n[d] || 0) + 1; });
    return Object.keys(n).sort(function (a, b) { return n[b] - n[a] || (a < b ? -1 : 1); })
      .map(function (d) { return d + " " + n[d]; }).join(", ");
  }

  function renderStrip(el, cs) {
    var total = cs.reduce(function (a, c) { return a + c.total; }, 0);
    var mat = cs.reduce(function (a, c) { return a + c.matCount; }, 0);
    var del = cs.reduce(function (a, c) { return a + c.deleted; }, 0);
    var ed = cs.reduce(function (a, c) { return a + c.edited; }, 0);
    var snags = cs.reduce(function (a, c) { return a + c.snags.total; }, 0);
    var tiles = [
      ["Units", cs.length, devCount(cs)],
      ["Labour time", fmtDur(total), "timer, change log and captures entered"],
      ["Snags", snags.toLocaleString("en-GB"), "on QA/QC now, as the unit dashboards count them"],
      ["AI material snags", mat.toLocaleString("en-GB"), "published by AI on QA/QC"],
      ["Deleted", pct(del, mat), del.toLocaleString("en-GB") + " of " + mat.toLocaleString("en-GB")],
      ["Edited", pct(ed, mat), ed.toLocaleString("en-GB") + " of " + mat.toLocaleString("en-GB") + " (priority, type, details, description)"]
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
    if ((el = $("p3-snags"))) renderSnags(el, cs);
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
