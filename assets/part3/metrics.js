/* Pilot time and motion – latest: the numbers.

   Works out each unit's labour time by task, its snags by priority, creator and
   status, its AI material snags deleted and edited, and the work behind its
   timeline, from the slim record that
   tools/part3/part3.py reads from QA/QC. No DOM here: the charts page and the Part 3
   generator app share this file.

   Change-log timings (QA review, contractor photo uploads, QA desnagging): each
   person's actions in time order, split wherever the gap to their previous action is
   over the limit (10 minutes; 1.5 hours for uploads, as each follows work on site).
   Each connected section runs from its first action's timestamp to its last's, so
   a lone action adds no time. */
(function (root) {
  "use strict";

  var GAP = { review: 10, desnag: 10, upload: 90 };   // minutes
  // A timer session longer than this was not stopped: it is left out and flagged.
  var MAX_TIMER = 12 * 60;

  // Labour tasks in stack order: the workflow's own order, timer extras last.
  var TASKS = [
    { key: "manual", label: "Manual snagging" },
    { key: "mep", label: "MEP snagging" },
    { key: "capture", label: "Matterport capture" },
    { key: "review", label: "QA review of AI snags" },
    { key: "upload", label: "Contractor photo uploads" },
    { key: "desnag", label: "QA desnagging" },
    { key: "other", label: "Other timed work" }
  ];
  var TASK = {}; TASKS.forEach(function (t) { TASK[t.key] = t; });

  // The QA/QC timer's activities (GET /api/mw/activity-events) and the task each
  // counts towards. Capture on the timer counts only when no capture time is entered.
  var TIMER_EVENTS = {
    1: "QA - Manual snagging", 2: "QA - AI snagging review", 3: "QA - MEP snagging",
    4: "CAPTURE - Matterport survey", 5: "CAPTURE - Matterport upload",
    6: "STICKERING - stickering", 7: "DESNAGGING - desnagging",
    8: "CONTRACTOR - defect rectification", 9: "PROCESSING - Capture Processing & Analysis"
  };
  var TIMER_TASK = { 1: "manual", 2: "review", 3: "mep", 4: "capture", 5: "capture",
                     6: "other", 7: "desnag", 8: "upload", 9: "other" };

  // Change-log fields that count as an edit, by what the page calls them.
  var EDIT_FIELDS = {
    severity: "priority", high_priority: "priority",
    type: "type", trade: "type", category: "type",
    details: "details",
    reasoning: "description", description: "description"
  };
  var FIELDS = ["priority", "type", "details", "description"];
  // People's actions that are not part of reviewing the AI snags.
  var NOT_REVIEW = { create: 1, submit_fix: 1, review_fix: 1 };
  var ACCEPTED = { rectified: 1, closed: 1, verified: 1, fixed: 1, resolved: 1 };

  function num(v) {
    if (v === "" || v == null) return null;
    var n = +v;
    return isFinite(n) && n >= 0 ? n : null;
  }

  // The unit's two Matterport captures (older records hold one, as "capture").
  function captures(u) {
    var list = u.captures || (u.capture ? [u.capture] : []);
    return [0, 1].map(function (i) {
      var c = list[i] || {};
      return { n: i + 1, minutes: num(c.minutes), date: c.date || null };
    });
  }

  // Connected sections, per person.
  function sections(acts, gapMin) {
    var gap = gapMin * 60000, open = {}, out = [];
    acts.slice().sort(function (a, b) { return a.t - b.t; }).forEach(function (a) {
      var s = open[a.u];
      if (s && a.t - s.f <= gap) { s.f = a.t; s.acts.push(a); }
      else { s = open[a.u] = { u: a.u, s: a.t, f: a.t, acts: [a] }; out.push(s); }
    });
    out.forEach(function (s) { s.n = s.acts.length; s.mins = (s.f - s.s) / 60000; });
    return out.sort(function (a, b) { return a.s - b.s; });
  }
  function byPerson(list) {
    var w = {};
    list.forEach(function (x) { (w[x.u] = w[x.u] || []).push(x); });
    return w;
  }
  function inside(a, windows) {
    return (windows[a.u] || []).some(function (w) { return a.t >= w.s && a.t <= w.f; });
  }

  // The unit's snags as its QA/QC dashboard counts them (Total Snags): the latest
  // capture's material snags, deleted ones left out.
  function snagCounts(issues) {
    var out = { total: 0, priority: {}, by: {}, status: {}, nonMaterial: 0, deleted: 0 };
    issues.forEach(function (i) {
      if (i.nm) { out.nonMaterial++; return; }
      if (i.s === "deleted") { out.deleted++; return; }
      out.total++;
      var pr = i.pr || "", by = i.ai ? "AI" : (i.by || "Unknown"), st = i.s || "open";
      out.priority[pr] = (out.priority[pr] || 0) + 1;
      out.by[by] = (out.by[by] || 0) + 1;
      out.status[st] = (out.status[st] || 0) + 1;
    });
    return out;
  }

  function compute(u) {
    var issues = u.issues || [], events = u.events || [];
    var ai = {}, aiAll = [], material = [], isMat = {};
    issues.forEach(function (i) {
      if (!i.ai) return;
      ai[i.i] = i; aiAll.push(i);
      if (!i.nm) { material.push(i); isMat[i.i] = true; }
    });
    var deleted = material.filter(function (i) { return i.s === "deleted"; }).length;

    // Edits: a person changing an AI material snag's priority, type, details or description.
    var edits = {};
    events.forEach(function (e) {
      if (e.a || !isMat[e.i]) return;
      (e.f || []).forEach(function (f) {
        var c = EDIT_FIELDS[f];
        if (c) (edits[e.i] = edits[e.i] || {})[c] = true;
      });
    });
    var editedIds = Object.keys(edits);
    var byField = {}; FIELDS.forEach(function (f) { byField[f] = 0; });
    editedIds.forEach(function (id) { Object.keys(edits[id]).forEach(function (c) { byField[c]++; }); });
    var editedDeleted = editedIds.filter(function (id) { return ai[id].s === "deleted"; }).length;

    // Timer sessions; change-log actions inside the same person's timer session are
    // left out of the change-log timings, as the timer already counts that time.
    var timerAll = (u.timer || []).map(function (t) {
      return { e: t.e, u: t.u, s: Date.parse(t.s), f: Date.parse(t.f) };
    }).filter(function (t) { return t.f > t.s; });
    var timer = timerAll.filter(function (t) { return (t.f - t.s) / 60000 <= MAX_TIMER; });
    var longTimer = timerAll.filter(function (t) { return (t.f - t.s) / 60000 > MAX_TIMER; });
    var timerWin = byPerson(timer);
    var skipped = 0;
    function outsideTimer(a) { if (inside(a, timerWin)) { skipped++; return false; } return true; }

    var people = events.filter(function (e) { return !e.a; });
    function act(e) { return { t: Date.parse(e.t), u: e.u, i: e.i, k: e.k, p: +e.p || 0, o: e.o }; }

    var uploadActs = people.filter(function (e) { return e.k === "submit_fix"; }).map(act);
    var decisionActs = people.filter(function (e) { return e.k === "review_fix"; }).map(act);
    var uploads = sections(uploadActs.filter(outsideTimer), GAP.upload);
    var desnag = sections(decisionActs.filter(outsideTimer), GAP.desnag);
    // QA review: people's other actions on AI snags, outside their own upload and
    // desnagging sections (a status change while checking fixes is desnagging).
    var busyWin = byPerson(uploads.concat(desnag));
    var review = sections(people.filter(function (e) {
      return ai[e.i] && !NOT_REVIEW[e.k];
    }).map(act).filter(outsideTimer).filter(function (a) { return !inside(a, busyWin); }), GAP.review);

    var caps = captures(u);
    var capEntered = caps.some(function (c) { return c.minutes != null; });
    var mins = {}; TASKS.forEach(function (t) { mins[t.key] = 0; });
    timer.forEach(function (t) {
      var k = TIMER_TASK[t.e] || "other";
      if (k === "capture" && capEntered) return;
      mins[k] += (t.f - t.s) / 60000;
    });
    [["review", review], ["upload", uploads], ["desnag", desnag]].forEach(function (p) {
      p[1].forEach(function (s) { mins[p[0]] += s.mins; });
    });
    if (capEntered) mins.capture = caps.reduce(function (a, c) { return a + (c.minutes || 0); }, 0);
    var total = TASKS.reduce(function (a, t) { return a + mins[t.key]; }, 0);

    var fixedSnags = {};
    uploadActs.forEach(function (a) { fixedSnags[a.i] = 1; });
    var accepted = decisionActs.filter(function (a) { return ACCEPTED[a.o]; }).length;

    return {
      u: u, tz: u.tz || "Asia/Dubai", mins: mins, total: total, timer: timer, longTimer: longTimer,
      caps: caps, capEntered: capEntered, review: review, uploads: uploads, desnag: desnag,
      skipped: skipped,
      counts: {
        uploads: uploadActs.length,
        photos: uploadActs.reduce(function (a, x) { return a + x.p; }, 0),
        fixedSnags: Object.keys(fixedSnags).length,
        decisions: decisionActs.length, accepted: accepted,
        aiChecks: events.filter(function (e) { return e.a && e.k === "review_fix"; }).length
      },
      manualSnags: issues.filter(function (i) { return !i.ai; }),
      snags: snagCounts(issues),
      aiCount: aiAll.length, matCount: material.length,
      deleted: deleted, edited: editedIds.length, byField: byField, editedDeleted: editedDeleted,
      published: aiAll.length ? aiAll.reduce(function (m, i) { return i.c < m ? i.c : m; }, aiAll[0].c) : null
    };
  }

  root.P3 = {
    GAP: GAP, MAX_TIMER: MAX_TIMER, TASKS: TASKS, TASK: TASK, TIMER_EVENTS: TIMER_EVENTS, TIMER_TASK: TIMER_TASK,
    EDIT_FIELDS: EDIT_FIELDS, FIELDS: FIELDS, ACCEPTED: ACCEPTED,
    captures: captures, sections: sections, snagCounts: snagCounts, compute: compute
  };
})(typeof window !== "undefined" ? window : this);
