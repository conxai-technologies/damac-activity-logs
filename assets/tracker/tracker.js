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

  // Columns the sheet does not hold: the share of each unit's AI snags people deleted and edited,
  // counted by assets/part3/metrics.js as on Pilot time and motion – latest. Units match by name.
  var key = function (s) { return (s || "").toLowerCase().replace(/[^a-z0-9]/g, ""); };
  function readShares() {
    return fetch("data/time-motion-part3.json", { cache: "no-cache" }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    }).then(function (d) {
      var by = {};
      d.units.forEach(function (u) { by[key(u.name)] = window.P3.compute(u); });
      return by;
    }).catch(function () { return null; });
  }
  function addShares(t, data, by) {
    var unit = data && data.cols.find(function (c) { return /unit/i.test(c.name); });
    if (!by || !unit) return data;
    var at = data.cols.findIndex(function (c) { return key(c.name) === key(t.shares.after); });
    var next = Math.max.apply(null, data.rows.map(function (r) { return r.cells.length; }));
    var add = [["Percentage of snags deleted", "deleted"], ["Percentage of snags edited", "edited"]].map(function (d, j) {
      data.rows.forEach(function (r) {
        var u = by[key(r.cells[unit.i])];
        if (!u) return;
        r.cells[next + j] = u.matCount ? Math.round(100 * u[d[1]] / u.matCount) + "%" : "–";
        (r.tips = r.tips || {})[next + j] = u.matCount ? u[d[1]] + " of " + u.matCount + " AI snags" : "No AI material snags on Pilot time and motion – latest";
      });
      return { i: next + j, name: d[0], width: t.shares.width };
    });
    data.cols.splice.apply(data.cols, [at < 0 ? data.cols.length : at + 1, 0].concat(add));
    return data;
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
  function table(rows) {
    var h = rows.findIndex(function (r) { return r.filter(Boolean).length >= 3; });
    if (h < 0) return null;
    var end = 0;
    rows[h].forEach(function (c, i) { if (c) end = i; });
    var body = rows.map(function (r, i) { return { n: i + 1, cells: r }; }).slice(h + 1);
    var cols = [];
    for (var i = 0; i <= end; i++) {
      if (rows[h][i] || body.some(function (r) { return r.cells[i]; })) cols.push({ i: i, name: rows[h][i] || (i ? "" : "Project") });
    }
    return { cols: cols, rows: body.filter(function (r) { return cols.some(function (c) { return r.cells[c.i]; }); }) };
  }

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  function draw(t, box, data) {
    if (!data || !data.rows.length) { box.replaceChildren(el("p", "msg", "Nothing in this table yet.")); return; }
    var tb = el("table", "tk"), head = el("tr");
    var isLink = function (c) { return t.links && c.name.toLowerCase() === t.links.toLowerCase(); };
    var cls = function (c) { return isLink(c) ? "act" : !c.i ? "l pin" : /unit/i.test(c.name) ? "l pin2" : ""; };
    data.cols.forEach(function (c) { var th = el("th", cls(c), c.name); th.scope = "col"; head.append(th); });
    var body = el("tbody");
    data.rows.forEach(function (r) {
      var tr = el("tr");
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
          if (r.tips && r.tips[c.i]) td.title = r.tips[c.i];
        }
        tr.append(td);
      });
      body.append(tr);
    });
    // the sheet's own column widths (a column it has gained since gets the default)
    var px = function (c) { return Math.round((c.width || (t.widths || [])[c.i] || 12.63) * PX); };
    var group = el("colgroup"), total = 0;
    data.cols.forEach(function (c) { var w = isLink(c) ? Math.max(px(c), 150) : px(c), col = el("col"); col.style.width = w + "px"; total += w; group.append(col); });
    tb.style.width = total > 1000 ? total + "px" : "100%";   // a small table fits the card instead of scrolling
    var thead = el("thead"); thead.append(head); tb.append(group, thead, body);
    var scroll = el("div", "tk-scroll"); scroll.tabIndex = 0; scroll.setAttribute("role", "region"); scroll.setAttribute("aria-label", t.title);
    scroll.append(tb);
    box.replaceChildren(scroll);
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
      var shares = t.shares ? readShares() : null;
      return fetch(BASE + "/export?format=csv&gid=" + t.gid, { credentials: "omit", cache: "no-store" }).then(function (r) {
        if (!r.ok || !/csv/.test(r.headers.get("content-type") || "")) throw new Error("HTTP " + r.status);
        return r.text();
      }).then(function (text) {
        return Promise.resolve(shares).then(function (by) {
          var data = table(parse(text));
          draw(t, box, t.shares ? addShares(t, data, by) : data); ok++;
        });
      }).catch(function () {
        // keep what an earlier read drew
        if (!box.querySelector("table")) box.replaceChildren(el("p", "msg",
          "Could not read this table from Google Sheets. The sheet has to be shared as “Anyone with the link: Viewer”."));
      });
    })).then(function () {
      if (ok === CFG.tables.length) document.getElementById("read-at").textContent =
        new Date().toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    });
  }

  load();
  // read again on coming back to the page, e.g. after editing an action item
  document.addEventListener("visibilitychange", function () { if (!document.hidden && Date.now() - last > 3000) load(); });
})();
