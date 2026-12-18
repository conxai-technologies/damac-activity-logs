#!/usr/bin/env python3
"""Render the Pilot time and motion - latest tab (time-motion-part3.html) and the
Part 3 generator app (tools/part3/dist/part3-generator.html).

The tab only shows charts: assets/part3/page.js reads data/time-motion-part3.json
and draws it with assets/part3/{metrics,charts}.js and, for the workflow stages,
assets/stages/stages.js. GitHub Pages cannot fetch or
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
        SLUG, "Pilot time and motion &ndash; latest",
        "Labour time by task, the number of snags, the review of AI material snags, the dates of each activity "
        "and the workflow stage, unit by unit, from QA/QC&rsquo;s timer, change log and snag list, with the "
        "Matterport captures as entered.",
        'Source <b>QA/QC timer, change log, snag list and stages</b><br>'
        'Units <b id="unit-count">&ndash;</b> &middot; Read <b id="read-at">&ndash;</b><br>'
        f'Generated <b>{GENERATED:%d %b %Y}</b>')
    charts_css = (ASSETS / "charts.css").read_text(encoding="utf-8")
    stages_css = (STAGES / "stages.css").read_text(encoding="utf-8")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>DAMAC snagging pilot &mdash; Pilot time and motion, latest</title>
<meta name="description" content="Labour time by task, the number of snags, AI material snags deleted and edited, a timeline and the workflow stage of each unit, from QA/QC.">
<style>
{theme.CHROME_CSS}

{charts_css}

{stages_css}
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
<nav class="jump needs-units" aria-label="On this tab">
  <a href="#labour">Labour time</a> <a href="#snags">Number of snags</a> <a href="#deleted">AI snags deleted</a>
  <a href="#edited">AI snags edited</a> <a href="#timeline">Timeline</a> <a href="#workflow-stages">Workflow stages</a>
</nav>

<section class="card needs-units" id="labour" aria-labelledby="h-labour">
  <div class="card-head">
    <h2 id="h-labour">Labour time by unit</h2>
    <p class="card-sub">Time spent on each unit, by task: manual and MEP snagging from the QA/QC timer, the
    Matterport captures as entered, and QA review of the AI snags, contractor photo uploads and QA desnagging
    from the change log. Hover a segment for its source; the table lists every change-log section.</p>
  </div>
  <div id="p3-labour"></div>
</section>

<section class="card needs-units" id="snags" aria-labelledby="h-snags">
  <div class="card-head">
    <h2 id="h-snags">Number of snags</h2>
    <p class="card-sub">The snags on each unit&rsquo;s QA/QC snag list now, as its dashboard counts them: material snags on
    the latest capture, deleted ones left out. Break them down by priority, by who added them (the AI or a person) or by
    status; hover a segment for the count. The table shows every breakdown at once.</p>
  </div>
  <div id="p3-snags"></div>
</section>

<section class="card needs-units" id="deleted" aria-labelledby="h-del">
  <div class="card-head">
    <h2 id="h-del">AI material snags deleted</h2>
    <p class="card-sub">The unit&rsquo;s AI-generated material snags on QA/QC, and the share the review deleted.</p>
  </div>
  <div id="p3-deleted"></div>
</section>

<section class="card needs-units" id="edited" aria-labelledby="h-ed">
  <div class="card-head">
    <h2 id="h-ed">AI material snags edited</h2>
    <p class="card-sub">The share of the unit&rsquo;s AI material snags whose priority, type, details or description a
    person changed, deleted later or not. Hover the bar for the split by field.</p>
  </div>
  <div id="p3-edited"></div>
</section>

<section class="card needs-units" id="timeline" aria-labelledby="h-tl">
  <div class="card-head">
    <h2 id="h-tl">Timeline by unit</h2>
    <p class="card-sub">One line per unit, a point for each activity on each day it took place, on the unit&rsquo;s own
    clock. Hover a point for its times and who did it.</p>
  </div>
  <div id="p3-timeline"></div>
</section>

<section class="card needs-units" id="workflow-stages" aria-labelledby="h-ws">
  <div class="card-head">
    <h2 id="h-ws">Workflow stages</h2>
    <p class="card-sub">Where each unit on this tab is in the QA/QC workflow shown at the top of QA/QC&rsquo;s overview,
    and how far it has gone through Stage 1, Snagging &amp; De-Snag, as its unit dashboard shows it. Read
    <b id="ws-read">&ndash;</b>.</p>
  </div>
  <div id="p3-stages"></div>
</section>

<p class="foot">
  <span class="mono">data/time-motion-part3.json</span> &middot; drawn by
  <span class="mono">assets/part3/</span> and <span class="mono">assets/stages/</span> &middot; page by
  <span class="mono">build_part3.py</span> &middot; {GENERATED:%d %b %Y}.
</p>

</div>
<script src="assets/part3/metrics.js" defer></script>
<script src="assets/part3/charts.js" defer></script>
<script src="assets/stages/stages.js" defer></script>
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
