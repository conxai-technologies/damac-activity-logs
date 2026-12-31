/* Activity tracker: reads each tab of the Google Sheet as CSV and draws it as a table.
   The sheet must be readable by anyone with the link; no sign-in is sent. */
(function () {
  "use strict";
  var CFG = JSON.parse(document.getElementById("tracker-config").textContent);
  var BASE = "https://docs.google.com/spreadsheets/d/" + CFG.sheet;
  var last = 0;
  var PX = 7;   // one unit of the sheet's column width, in pixels at this page's text size

  // statuses that get a highlight, however the sheet capitalises them
  var STATUS = { "done": "st-done", "in progress": "st-prog", "n/a": "st-na", "open": "st-open", "not started": "st-open" };

  // "302 of 449" in these columns is coloured by its share: under 70%, 70 to 80%, over 80%
  var SHARE = /^(contractor rectified|qa verified)$/i;
  function share(v) {
    var m = v.match(/^(\d+) of (\d+)$/i), p = m && +m[2] ? 100 * m[1] / m[2] : null;
    return p == null ? null : { cls: p < 70 ? "st-prog" : p <= 80 ? "st-near" : "st-done", pct: Math.round(p * 10) / 10 + "%" };
  }

  // CSV to rows; quoted cells may hold commas, quotes and line breaks.
  function parse(text) {
    var rows = [], row = [], cell = "", q = false;
    text = text.replace(/\r\n?/g, "\n");
    for (var i = 0; i < text.length; i++) {
      var ch = text[i];
      if (q) {
        if (ch !== '"') cell += ch;
        else if (text[i + 1] === '"') { cell += '"'; i++; }
        else q = false;
      } else if (ch === '"') q = true;
      else if (ch === ",") { row.push(cell); cell = ""; }
      else if (ch === "\n") { row.push(cell); rows.push(row); row = []; cell = ""; }
      else cell += ch;
    }
    if (cell || row.length) { row.push(cell); rows.push(row); }
    return rows.map(function (r) { return r.map(function (c) { return c.trim(); }); });
  }

  function colName(i) { var s = ""; for (i++; i > 0; i = Math.floor((i - 1) / 26)) s = String.fromCharCode(65 + (i - 1) % 26) + s; return s; }

  // The table in a tab: headings are the first row with three or more filled cells (a title can sit
  // above them). Columns past the last heading and unheaded empty columns are left out, as are empty rows.
  // A row that starts with "Note:" is not a table row: it goes under the table as a footnote.
  var NOTE = /^note:\s*/i;
  function table(rows) {
    var h = rows.findIndex(function (r) { return r.filter(Boolean).length >= 3; });
    if (h < 0) return null;
    var end = 0;
    rows[h].forEach(function (c, i) { if (c) end = i; });
    var lead = function (r) { return r.cells.find(Boolean) || ""; };
    var body = rows.map(function (r, i) { return { n: i + 1, cells: r }; }).slice(h + 1);
    var notes = body.map(lead).filter(function (s) { return NOTE.test(s); }).map(function (s) { return s.replace(NOTE, ""); }).filter(Boolean);
    body = body.filter(function (r) { return !NOTE.test(lead(r)); });
    var cols = [];
    for (var i = 0; i <= end; i++) {
      if (rows[h][i] || body.some(function (r) { return r.cells[i]; })) cols.push({ i: i, name: rows[h][i] || (i ? "" : "Project") });
    }
    return { cols: cols, notes: notes, rows: body.filter(function (r) { return cols.some(function (c) { return r.cells[c.i]; }); }) };
  }

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  var folded = {};   // tables whose fold is closed, kept when the page reads the sheet again

  // t.fold: neighbouring columns under one shared heading, which folds them away and back
  function foldHeading(t, tb, n) {
    var th = el("th", "group"), b = el("button", "fold-cols");
    b.type = "button";
    b.innerHTML = '<svg class="chev" viewBox="0 0 16 16" aria-hidden="true"><path d="M6 4l4 4-4 4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    b.append(t.fold.title); th.scope = "colgroup"; th.append(b);
    var set = function () { b.setAttribute("aria-expanded", !folded[t.id]); th.colSpan = folded[t.id] ? 1 : n; tb.classList.toggle("folded", !!folded[t.id]); };
    b.addEventListener("click", function () { folded[t.id] = !folded[t.id]; set(); });
    set();
    return th;
  }

  // The cluster filter: a unit's cluster is its name up to the dash ("Marbella – R500"). It
  // hides the other clusters' rows, and a Total row, which covers every unit. Tables without units stay.
  var picked = "";
  function clusterOf(unit) { var m = unit.match(/^(.+?)\s+[–-]\s+/); return m ? m[1] : unit; }
  function filter() {
    var bar = document.getElementById("clusters"), units = {}, names = [];
    document.querySelectorAll(".tk tr[data-cluster]").forEach(function (tr) {
      var c = tr.dataset.cluster;
      if (!c) return;
      if (!units[c]) { units[c] = {}; names.push(c); }
      units[c][tr.dataset.unit] = 1;
    });
    if (names.indexOf(picked) < 0) picked = "";
    var count = function (c) { return Object.keys(units[c]).length; };
    var chip = function (value, label, n) {
      var b = el("button", "chip", label); b.type = "button"; b.append(el("span", "n", n));
      b.setAttribute("aria-pressed", value === picked);
      b.addEventListener("click", function () {
        picked = value; filter();
        var on = bar.querySelector("[aria-pressed=true]"); if (on) on.focus();
      });
      return b;
    };
    bar.querySelector(".chips").replaceChildren.apply(bar.querySelector(".chips"),
      [chip("", "All", names.reduce(function (s, c) { return s + count(c); }, 0))].concat(names.map(function (c) { return chip(c, c, count(c)); })));
    bar.hidden = names.length < 2;
    document.querySelectorAll(".tk tr[data-cluster]").forEach(function (tr) { tr.hidden = !!picked && tr.dataset.cluster !== picked; });
  }

  function draw(t, box, data) {
    if (!data || !data.rows.length) { box.replaceChildren(el("p", "msg", "Nothing in this table yet.")); return; }
    var tb = el("table", "tk"), head = el("tr"), sub = el("tr");
    var fold = t.fold ? data.cols.filter(function (c) { return t.fold.columns.indexOf(c.name) >= 0; }) : [];
    var isLink = function (c) { return t.links && c.name.toLowerCase() === t.links.toLowerCase(); };
    var isBold = function (c) { return (t.bold || []).indexOf(c.name) >= 0; };
    var unitCol = data.cols.find(function (c) { return c.i && /unit/i.test(c.name); });
    var cls = function (c) { return isLink(c) ? "act" : !c.i ? "l pin" : /unit/i.test(c.name) ? "l pin2" : ""; };
    data.cols.forEach(function (c) {
      var th = el("th", fold.indexOf(c) >= 0 ? "more" : cls(c), c.name); th.scope = "col";
      if (isBold(c)) th.classList.add("strong");
      if (c === fold[0]) head.append(foldHeading(t, tb, fold.length));
      if (fold.indexOf(c) >= 0) { sub.append(th); return; }
      if (fold.length) th.rowSpan = 2;
      head.append(th);
    });
    var body = el("tbody");
    data.rows.forEach(function (r) {
      var tr = el("tr");
      if (unitCol) { var unit = r.cells[unitCol.i] || ""; tr.dataset.unit = unit; tr.dataset.cluster = unit && clusterOf(unit); }
      data.cols.forEach(function (c) {
        var v = r.cells[c.i] || "", td = el(c.i ? "td" : "th", cls(c));
        if (!c.i) td.scope = "row";
        if (isLink(c)) {
          var a = el("a", v ? "" : "add", v || "Add action item");
          a.href = BASE + "/edit#gid=" + t.gid + "&range=" + colName(c.i) + r.n;
          a.target = "_blank"; a.rel = "noopener";
          a.title = "Open in Google Sheets";
          td.append(a);
        } else {
          var st = STATUS[v.toLowerCase()], sh = SHARE.test(c.name) ? share(v) : null;
          if (st || sh) {
            var tag = el("span", "st " + (st || sh.cls), v);
            if (sh) tag.title = sh.pct;
            td.append(tag);
          } else td.textContent = v;
        }
        if (fold.indexOf(c) >= 0) td.className = "more";
        if (isBold(c)) td.classList.add("strong");
        tr.append(td);
        if (fold.length && c === fold[fold.length - 1]) tr.append(el("td", "less"));   // stands in for them when folded
      });
      body.append(tr);
    });
    // the sheet's own column widths (a column it has gained since gets the default)
    var px = function (c) { return Math.round(((t.widths || [])[c.i] || 12.63) * PX); };
    var group = el("colgroup"), total = 0;
    data.cols.forEach(function (c) { var w = isLink(c) ? Math.max(px(c), 150) : px(c), col = el("col"); col.style.width = w + "px"; total += w; group.append(col); });
    tb.style.width = total > 1000 ? total + "px" : "100%";   // a small table fits the card instead of scrolling
    var thead = el("thead"); thead.append(head); if (fold.length) thead.append(sub);
    if (!fold.length) tb.append(group);
    tb.append(thead, body);
    var scroll = el("div", "tk-scroll"); scroll.tabIndex = 0; scroll.setAttribute("role", "region"); scroll.setAttribute("aria-label", t.title);
    scroll.append(tb);
    box.replaceChildren(scroll);
    data.notes.forEach(function (s) { box.append(el("p", "card-note", s)); });
    // the second pinned column sits against the first, whatever width that one ends up
    var first = head.firstChild;
    var place = function () { tb.style.setProperty("--pin", first.getBoundingClientRect().width + "px"); };
    place(); new ResizeObserver(place).observe(first);
  }

  function load() {
    last = Date.now();
    var ok = 0;
    Promise.all(CFG.tables.map(function (t) {
      var box = document.querySelector("#" + t.id + " .tk-box");
      return fetch(BASE + "/export?format=csv&gid=" + t.gid, { credentials: "omit", cache: "no-store" }).then(function (r) {
        if (!r.ok || !/csv/.test(r.headers.get("content-type") || "")) throw new Error("HTTP " + r.status);
        return r.text();
      }).then(function (text) { draw(t, box, table(parse(text))); ok++; }).catch(function () {
        // keep what an earlier read drew
        if (!box.querySelector("table")) box.replaceChildren(el("p", "msg",
          "Could not read this table from Google Sheets. The sheet has to be shared as “Anyone with the link: Viewer”."));
      });
    })).then(function () {
      filter();
      if (ok === CFG.tables.length) document.getElementById("read-at").textContent =
        new Date().toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    });
  }

  // a link to a table (…/#unit-stages) unfolds it
  function unfold() {
    var s = location.hash && document.getElementById(location.hash.slice(1)), d = s && s.querySelector("details.fold");
    if (d) { d.open = true; s.scrollIntoView(); }
  }
  unfold();
  window.addEventListener("hashchange", unfold);

  load();
  // read again on coming back to the page, e.g. after editing an action item
  document.addEventListener("visibilitychange", function () { if (!document.hidden && Date.now() - last > 3000) load(); });
})();
