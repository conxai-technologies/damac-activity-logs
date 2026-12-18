#!/usr/bin/env python3
"""Render the Workflow stages tab (workflow-stages.html).

The tab only draws: assets/stages/page.js reads data/workflow-stages.json and draws it
with assets/stages/stages.js. The data file comes from the Part 3 generator
(tools/part3/part3.py stages), which reads each DAMAC unit's stage and Stage 1 steps
from QA/QC, and publishes it by pull request like the Part 3 data. This script needs
rerunning only when the page frame changes.
"""

from pathlib import Path

import build_time_motion
import theme
from theme import GENERATED

ROOT = Path(__file__).parent
SLUG = "stages"
ASSETS = ROOT / "assets" / "stages"

PAGE_CSS = """
.wrap{padding-bottom:70px}
"""


def render():
    masthead = theme.masthead(
        SLUG, "Workflow stages",
        "Where each DAMAC unit is in the QA/QC workflow shown at the top of QA/QC&rsquo;s overview, "
        "and how far it has gone through Stage 1, Snagging &amp; De-Snag.",
        'Source <b>QA/QC overview and unit dashboards</b><br>'
        'Units <b id="unit-count">&ndash;</b> &middot; Read <b id="read-at">&ndash;</b><br>'
        f'Generated <b>{GENERATED:%d %b %Y}</b>')
    css = (ASSETS / "stages.css").read_text(encoding="utf-8")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>DAMAC snagging pilot &mdash; Workflow stages</title>
<meta name="description" content="The QA/QC workflow stage of each DAMAC unit, and its progress through Stage 1 snagging and de-snagging.">
<style>
{theme.CHROME_CSS}

{css}
{PAGE_CSS}
</style>
</head>
<body>
<div class="wrap">

{masthead}

<noscript><p class="card">This page is drawn in your browser and needs JavaScript.</p></noscript>
<p class="card" id="load-error" hidden>Could not load <span class="mono">data/workflow-stages.json</span>.</p>
<p class="card" id="empty" hidden>No units yet.</p>

<div id="ws-root"></div>

<section class="notes">
  <h2>How the stages are read</h2>
  <ul>
    <li><b>Stage</b>: the stage QA/QC keeps for each unit, set with &ldquo;Move to Stage 2&rdquo; and so on on the
      unit&rsquo;s dashboard. A unit never moved is in Stage 1, as QA/QC&rsquo;s overview shows it.</li>
    <li><b>Stage 1 steps</b>: the seven ticks on the unit&rsquo;s QA/QC dashboard. A step opens once the steps it
      depends on are done: QA review after auto snagging and tactile &amp; MEP snagging, and each later step after
      the one before. A unit moves to Stage 2 once every step is ticked.</li>
    <li><b>Fix targets</b>: Capture 1 rectification also needs 70% of the material snags fixed, and Capture 2
      rectification 80%, with every high-priority snag fixed, on the latest capture. Fixed, rectified, verified and
      closed snags count in full and &ldquo;accepted, needs rework&rdquo; as half; snags marked not in scope are left out,
      as are deleted and non-material ones. A unit with a second capture counts Capture 1 rectification and Auto
      desnagging as done. These are QA/QC&rsquo;s own rules, so the tab shows what the unit&rsquo;s dashboard shows.</li>
    <li><b>Units</b>: DAMAC&rsquo;s projects on QA/QC, grouped by development as on the overview. Test, demo and
      sandbox projects (<span id="left-out">&ndash;</span>) are left out, so a development can show one unit fewer than
      QA/QC&rsquo;s overview, which counts them.</li>
    <li>The stages are read with the Part 3 generator (&ldquo;Read stages&rdquo;, then publish), which opens a pull request;
      the tab shows them once it is merged. The data holds unit names, stages, step states and snag counts only.</li>
  </ul>
</section>

<p class="foot">
  <span class="mono">data/workflow-stages.json</span> &middot; drawn by
  <span class="mono">assets/stages/</span> &middot; page by
  <span class="mono">build_stages.py</span> &middot; {GENERATED:%d %b %Y}.
</p>

</div>
<script src="assets/stages/stages.js" defer></script>
<script src="assets/stages/page.js" defer></script>
</body>
</html>
"""


def main():
    out = ROOT / build_time_motion.page_file(SLUG)
    out.write_text(render(), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
