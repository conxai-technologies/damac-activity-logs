#!/usr/bin/env python3
"""Render index.html, the Activity tracker and the site's landing page: tables read live from a Google Sheet.

data/activity-tracker.json names the sheet and its tabs. The page fetches each
tab as CSV when it opens and assets/tracker/tracker.js draws it, so changes in
the sheet show without a rebuild. This script renders the frame around those tables.

index.html used to be Review Stats, before that the Ibiza time and motion page, and
before that the activity log, so old links (…/#Ibiza-T241, …/#BL515) are sent on to
wherever they live now.
"""

import hashlib
import json
import re
from pathlib import Path

import build_time_motion
import theme
from theme import GENERATED, esc

ROOT = Path(__file__).parent
DATA = ROOT / "data" / "activity-tracker.json"
SLUG = "tracker"

PAGE_CSS = """
.card{scroll-margin-top:14px}
/* each card folds away to its title */
.fold>summary{display:flex;align-items:center;gap:8px;cursor:pointer;list-style:none;margin:-20px;padding:20px;
  border-radius:12px}
.fold>summary::-webkit-details-marker{display:none}
.fold>summary:hover .chev{color:var(--ink)}
.fold>summary:focus-visible{outline:2px solid #1b6fc4;outline-offset:-2px}
.fold[open]>summary{margin-bottom:0;padding-bottom:0}
.fold[open]>summary .chev{transform:rotate(90deg)}
.fold .card-sub{margin-bottom:14px}
.chev{width:16px;height:16px;flex:none;color:var(--muted);transition:transform .15s}
.msg{margin:0;padding:18px;border:1px dashed var(--line);border-radius:8px;background:var(--panel);
  color:var(--ink2);font-size:13px}
.tk-scroll{overflow-x:auto}
.tk-scroll:focus-visible{outline:2px solid #1b6fc4;outline-offset:2px}
.tk{border-collapse:separate;border-spacing:0;min-width:100%;font-size:13px}
.tk th,.tk td{padding:8px 8px;border-bottom:1px solid var(--line2);text-align:center;vertical-align:middle;
  font-variant-numeric:tabular-nums}
.tk thead th{font-size:11.5px;line-height:1.3;font-weight:650;color:var(--ink2);vertical-align:bottom;
  border-bottom:1px solid var(--line)}
.tk .l{text-align:left}
.tk tbody th{font-weight:620}
.tk .strong,.tk thead th.strong{font-weight:800;color:var(--ink)}
.tk tbody th,.tk tbody td:not(.act){white-space:nowrap}
.tk tbody tr:hover{background:var(--panel)}
.tk .act{text-align:left;min-width:170px;position:sticky;right:-1px;background:var(--surface);
  box-shadow:-1px 0 0 var(--line)}
.tk tbody tr:hover .act{background:var(--panel)}
.tk tbody .act{white-space:pre-line}
.tk .pin,.tk .pin2{position:sticky;left:0;z-index:1;background:var(--surface)}
.tk .pin2{left:calc(var(--pin,0px) - 1px);border-right:1px solid var(--line)}
.tk tbody tr:hover .pin,.tk tbody tr:hover .pin2{background:var(--panel)}
/* on a phone there is room for one pinned column: the unit, or the project where there are no units */
@media (max-width:700px){.tk .pin:has(~ .pin2),.tk .act{position:static}.tk .pin2{left:0}}
/* columns that fold away to their shared heading; .less stands in for them */
.tk .more,.tk .less,.tk .group{background:var(--panel)}
.tk .group{border-bottom:0;white-space:nowrap}
.tk .less,.tk.folded .more{display:none}
.tk.folded .less{display:table-cell}
.fold-cols{display:inline-flex;align-items:center;gap:3px;margin:0;padding:2px 7px 2px 3px;border:1px solid var(--line);
  border-radius:5px;background:var(--panel);color:inherit;font:inherit;cursor:pointer}
.fold-cols:hover{color:var(--ink)}
.fold-cols:focus-visible{outline:2px solid #1b6fc4;outline-offset:2px}
.fold-cols[aria-expanded=true] .chev{transform:rotate(90deg)}
.card-note{margin:10px 0 0;font-size:12.5px;line-height:1.5;color:var(--muted)}
/* cluster filter */
.filter{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;margin:0 0 16px;font-size:13px;color:var(--ink2)}
.filter[hidden],.tk tr[hidden]{display:none}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{margin:0;padding:6px 12px;border:1px solid var(--line);border-radius:999px;background:var(--panel);color:var(--ink2);
  font:inherit;font-weight:600;cursor:pointer}
.chip .n{margin-left:6px;font-weight:500;opacity:.7}
.chip:hover{color:var(--ink)}
.chip[aria-pressed=true]{background:var(--ink);border-color:var(--ink);color:#fff}
.chip:focus-visible{outline:2px solid #1b6fc4;outline-offset:2px}
.tk .st{display:inline-block;padding:2px 9px;border-radius:5px;font-weight:600}
.tk .st-done{background:#a5dfb3;color:#0f4a26}
.tk .st-near{background:#def5e2;color:#1d5a34}
.tk .st-prog{background:#ffef9e;color:#574300}
.tk .st-na{background:#e4e6e5;color:#4b514e}
.tk .st-open{background:#ffcfa3;color:#6f2f00}
.tk .act a{color:#1b5fa8;font-weight:600}
.tk .act a.add{font-weight:500;white-space:nowrap}
.tk .act a:focus-visible{outline:2px solid #1b6fc4;outline-offset:2px}
"""


def forward_old_links(own):
    """Old links into index.html (…/#Ibiza-T241 from time and motion, …/#BL515
    from the activity log) go on to the page that now has them. QA/QC's own "User
    activity" link (…/#Golf%20Gate%202) goes to Pilot time and motion – latest when
    a unit there matches it. own: the ids of this page's own sections, which stay."""
    pages = {u["slug"]: build_time_motion.page_file(u["site"]) for u in build_time_motion.read_units()}
    known = ",".join(f'"{s}":"{p}"' for s, p in sorted(pages.items()))
    activity = build_time_motion.page_file("activity")
    workflow = build_time_motion.page_file("tm-part3")
    return f"""<script>
/* index.html used to be time and motion (…/#Ibiza-T241) and the activity log (…/#BL515). Send them on. */
(function(){{
  var h = decodeURIComponent(location.hash.slice(1)).replace(/^u-/, '');
  var pages = {{{known}}};
  if (!h || {json.dumps(own)}.indexOf(h) >= 0) return;
  if (pages[h]) return location.replace(pages[h] + location.hash);
  var key = h.toLowerCase();
  fetch('data/time-motion-part3.json', {{cache: 'no-store'}}).then(function (r) {{ return r.json(); }}).then(function (d) {{
    var hit = (d.units || []).some(function (u) {{
      return [u.name, u.project].some(function (n) {{ return n && n.toLowerCase().indexOf(key) >= 0; }});
    }});
    location.replace((hit ? '{workflow}' : '{activity}') + location.hash);
  }}, function () {{ location.replace('{activity}' + location.hash); }});
}})();
</script>"""


def card(t):
    note = f'\n    <p class="card-note">{esc(t["note"])}</p>' if t.get("note") else ""
    return f"""<section class="card" id="{esc(t["id"])}">
  <details class="fold"{" open" if t.get("open") else ""}>
    <summary>{build_time_motion.CHEVRON}<h2>{esc(t["title"])}</h2></summary>
    <p class="card-sub">{esc(t["sub"])}</p>
    <div class="tk-box"><p class="msg">Reading from Google Sheets&hellip;</p></div>{note}
  </details>
</section>"""


FILTER = """<div class="filter" id="clusters" role="group" aria-label="Filter the tables below by cluster" hidden>
  <span>Cluster</span><div class="chips"></div>
</div>"""


def render(cfg):
    masthead = theme.masthead(
        SLUG, "Activity tracker",
        "Handover progress by project: status, action items, time taken and snags at each step.",
        'Source <b>Google Sheets</b><br>Read <b id="read-at">&ndash;</b>')
    cards = [card(t) for t in cfg["tables"]]
    cards.insert(1, FILTER)   # under the Summary table, which has no units to filter
    cards = "\n\n".join(cards)
    version = hashlib.sha1((ROOT / "assets/tracker/tracker.js").read_bytes()).hexdigest()[:8]  # new script, new address
    config = json.dumps({"sheet": cfg["sheet"], "tables": [
        {k: t[k] for k in ("id", "title", "gid", "fold", "bold", "links", "widths") if k in t} for t in cfg["tables"]]}).replace("<", "\\u003c")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>DAMAC snagging pilot &mdash; Activity tracker</title>
<meta name="description" content="Handover progress by project, read live from Google Sheets.">
{forward_old_links([t["id"] for t in cfg["tables"]])}
<style>
{theme.CHROME_CSS}

{PAGE_CSS}
</style>
</head>
<body>
<div class="wrap">

{masthead}

{cards}

<p class="foot">
  Read live from the sheet named in <span class="mono">data/activity-tracker.json</span> &middot; page by
  <span class="mono">build_activity_tracker.py</span> &middot; {GENERATED:%d %b %Y}.
</p>

</div>
<script type="application/json" id="tracker-config">{config}</script>
<script src="assets/tracker/tracker.js?v={version}"></script>
</body>
</html>
"""


def main():
    cfg = json.loads(DATA.read_text(encoding="utf-8"))
    assert re.fullmatch(r"[\w-]{20,}", cfg["sheet"]), f"{DATA.name}: sheet must be the id in the sheet's address"
    assert all(str(t["gid"]).isdigit() for t in cfg["tables"]), f"{DATA.name}: every table needs its tab's gid"
    out = ROOT / build_time_motion.page_file(SLUG)
    out.write_text(render(cfg), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
