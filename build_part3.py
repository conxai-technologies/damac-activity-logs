#!/usr/bin/env python3
"""Render the Pilot time and motion - Part 3 tab (time-motion-part3.html) and the
Part 3 generator app (tools/part3/dist/part3-generator.html).

The tab only shows charts: assets/part3/page.js reads data/time-motion-part3.json
and draws it with assets/part3/{metrics,charts}.js. GitHub Pages cannot fetch or
save anything, so new units come from the Part 3 generator, a Claude desktop app
built here from tools/part3/generator.html with the same chart code inlined and
tools/part3/part3.py (which reads QA/QC and pushes the data file) embedded. The
generator publishes a pull request; once merged, the tab shows the new data without
rebuilding. This script needs rerunning only when the page frame or the generator
changes; republish the generator artifact after rebuilding it.
"""

import json
from pathlib import Path

import build_time_motion
import theme
from theme import GENERATED

ROOT = Path(__file__).parent
SLUG = "tm-part3"
ASSETS = ROOT / "assets" / "part3"
STAGES = ROOT / "assets" / "stages"
TOOLS = ROOT / "tools" / "part3"
GEN_OUT = TOOLS / "dist" / "part3-generator.html"

PAGE_CSS = """
.wrap{padding-bottom:70px}
"""


def render():
    masthead = theme.masthead(
        SLUG, "Pilot time and motion &ndash; Part 3",
        "Labour time by task, the review of AI material snags and the dates of each activity, unit by unit, "
        "from QA/QC&rsquo;s timer, change log and snag list, with the Matterport captures as entered.",
        'Source <b>QA/QC timer, change log and snag list</b><br>'
        'Units <b id="unit-count">&ndash;</b> &middot; Read <b id="read-at">&ndash;</b><br>'
        f'Generated <b>{GENERATED:%d %b %Y}</b>')
    charts_css = (ASSETS / "charts.css").read_text(encoding="utf-8")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>DAMAC snagging pilot &mdash; Pilot time and motion, Part 3</title>
<meta name="description" content="Labour time by task, AI material snags deleted and edited, and a timeline for each unit, from QA/QC.">
<style>
{theme.CHROME_CSS}

{charts_css}
{PAGE_CSS}
</style>
</head>
<body>
<div class="wrap">

{masthead}

<noscript><p class="card">This page is drawn in your browser and needs JavaScript.</p></noscript>
<p class="card" id="load-error" hidden>Could not load <span class="mono">data/time-motion-part3.json</span>.</p>
<p class="card" id="empty" hidden>No units yet.</p>

<div class="strip needs-units" id="p3-strip"></div>

<section class="card needs-units" aria-labelledby="h-labour">
  <div class="card-head">
    <h2 id="h-labour">Labour time by unit</h2>
    <p class="card-sub">Time spent on each unit, by task: manual and MEP snagging from the QA/QC timer, the
    Matterport captures as entered, and QA review of the AI snags, contractor photo uploads and QA desnagging
    from the change log. Hover a segment for its source; the table lists every change-log section.</p>
  </div>
  <div id="p3-labour"></div>
</section>

<section class="card needs-units" aria-labelledby="h-del">
  <div class="card-head">
    <h2 id="h-del">AI material snags deleted</h2>
    <p class="card-sub">The unit&rsquo;s AI-generated material snags on QA/QC, and the share the review deleted.</p>
  </div>
  <div id="p3-deleted"></div>
</section>

<section class="card needs-units" aria-labelledby="h-ed">
  <div class="card-head">
    <h2 id="h-ed">AI material snags edited</h2>
    <p class="card-sub">The share of the unit&rsquo;s AI material snags whose priority, type, details or description a
    person changed, deleted later or not. Hover the bar for the split by field.</p>
  </div>
  <div id="p3-edited"></div>
</section>

<section class="card needs-units" aria-labelledby="h-tl">
  <div class="card-head">
    <h2 id="h-tl">Timeline by unit</h2>
    <p class="card-sub">One line per unit, a point for each activity on each day it took place, on the unit&rsquo;s own
    clock. Hover a point for its times and who did it.</p>
  </div>
  <div id="p3-timeline"></div>
</section>

<section class="notes">
  <h2>How the figures are worked out</h2>
  <ul>
    <li><b>Manual and MEP snagging</b>, and any other timed work: the QA/QC timer, from each session&rsquo;s start to its end.
      A session longer than 12 hours was not stopped: it is left out, and the unit&rsquo;s row says so.</li>
    <li><b>Matterport capture</b>: up to two captures per unit, each with its time and date, entered when the unit is
      published, as QA/QC does not record them. Without an entry, any capture sessions on the timer are used.</li>
    <li><b>Change-log timings</b> (QA review, contractor photo uploads, QA desnagging): each person&rsquo;s actions in time
      order, split wherever the gap to their previous action is over 10 minutes (1.5 hours for photo uploads, as each
      follows work on site). Each connected section runs from the timestamp of its first action to that of its last,
      so a lone action adds no time. Actions inside the same person&rsquo;s timer session are left out, as the timer
      already counts that time.</li>
    <li><b>QA review of AI snags</b>: people&rsquo;s actions on AI snags (deleting, editing, re-prioritising, switching
      material, moving the box), outside their own upload and desnagging sections.</li>
    <li><b>Contractor photo uploads</b>: &ldquo;Submit a fix for review&rdquo; entries (snag.submit_fix), on any snag.
      <b>QA desnagging</b>: a person accepting or rejecting a fix (snag.review_fix), not the AI&rsquo;s first check.</li>
    <li><b>AI material snags</b>: snags on the QA/QC snag list created by the AI (no creator) and not tagged
      non-material, deleted ones included.</li>
    <li><b>Edited</b>: an AI material snag a person changed the priority, type (type, trade or category), details or
      description of at least once. Moving a snag&rsquo;s box is not counted: QA/QC logs a box move alongside most
      deletions and edits.</li>
    <li><b>Timeline</b>: AI snags published is when the AI snags were created on QA/QC; manual snagging also marks the
      days manual snags were uploaded; a hollow point is the second Matterport capture.</li>
    <li>Units are added with the Part 3 generator, which publishes the data as a pull request. The data keeps snag ids
      cut to 8 characters and people as initials: no names, emails, descriptions or photos.</li>
  </ul>
</section>

<p class="foot">
  <span class="mono">data/time-motion-part3.json</span> &middot; drawn by
  <span class="mono">assets/part3/</span> &middot; page by
  <span class="mono">build_part3.py</span> &middot; {GENERATED:%d %b %Y}.
</p>

</div>
<script src="assets/part3/metrics.js" defer></script>
<script src="assets/part3/charts.js" defer></script>
<script src="assets/part3/page.js" defer></script>
</body>
</html>
"""


def script_safe(text):
    """Text for inside a <script> element: no closing tag can appear."""
    return text.replace("</", "<\\/")


def render_generator():
    tpl = (TOOLS / "generator.html").read_text(encoding="utf-8")
    py = (TOOLS / "part3.py").read_text(encoding="utf-8")
    parts = {
        "/*@CHROME_CSS@*/": theme.CHROME_CSS,
        "/*@CHARTS_CSS@*/": (ASSETS / "charts.css").read_text(encoding="utf-8"),
        "/*@PY_JSON@*/": json.dumps(py).replace("<", "\\u003c"),
        "/*@METRICS_JS@*/": script_safe((ASSETS / "metrics.js").read_text(encoding="utf-8")),
        "/*@CHARTS_JS@*/": script_safe((ASSETS / "charts.js").read_text(encoding="utf-8")),
        "/*@STAGES_CSS@*/": (STAGES / "stages.css").read_text(encoding="utf-8"),
        "/*@STAGES_JS@*/": script_safe((STAGES / "stages.js").read_text(encoding="utf-8")),
    }
    for k, v in parts.items():
        assert tpl.count(k) == 1, k
        tpl = tpl.replace(k, v)
    return tpl


def main():
    out = ROOT / build_time_motion.page_file(SLUG)
    out.write_text(render(), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size:,} bytes)")
    GEN_OUT.parent.mkdir(parents=True, exist_ok=True)
    GEN_OUT.write_text(render_generator(), encoding="utf-8")
    print(f"wrote {GEN_OUT} ({GEN_OUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
