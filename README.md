# DAMAC snagging pilot

Two tabs, one masthead: **Activity tracker**, and **Archive**, which holds the other
eight pages as subtabs (`PAGES` and `MAIN` in `theme.py`). Each page is a real file
with its own URL, so any of them can be linked to on its own.

**https://conxai-technologies.github.io/damac-activity-logs/**

| Tab | Page | Built from |
| --- | --- | --- |
| Activity tracker (default) | `index.html` | a Google Sheet named in `data/activity-tracker.json`, read and drawn in the browser by `assets/tracker/`; frame by `build_activity_tracker.py` |
| Archive: Review Stats | `review-timelines.html` | `data/review-timelines.json` via `build_review_timelines.py` |
| Archive: Pilot time and motion Lagoons – Ibiza | `time-motion-ibiza.html` | `data/qaqc-time-motion.xlsx` via `build_time_motion.py` |
| Archive: Pilot time and motion Hills – Gems | `time-motion-gems.html` | the same workbook, same script |
| Archive: Pilot time and motion – latest | `time-motion-part3.html` | `data/time-motion-part3.json`, written by the Part 3 generator (`tools/part3/`) and drawn in the browser by `assets/part3/` and `assets/stages/`; frame by `build_part3.py` |
| Archive: Performance review | `performance-review.html`, and `performance-review-t240.html` etc. per unit | `data/performance-review.json` and `assets/performance-review/` via `build_performance_review.py` |
| Archive: Workflow Walkthrough | `workflow-walkthrough.html` | `assets/walkthrough/` via `build_walkthrough.py` |
| Archive: Archived Review Stats | `review-stats.html` | `data/review-stats.json` via `build_review.py` |
| Archive: Archived activities | `activity-logs.html` | `data/activity-logs.csv` via `build.py` |

Deep links: `…/time-motion-ibiza.html#Ibiza-T241` on Lagoons – Ibiza,
`…/activity-logs.html#BL515` on archived activities, `…/review-stats.html` for
the archived review stats. The site root used to be Review Stats, before that Lagoons – Ibiza time and
motion, and before that the archived activity log, so `index.html` forwards any
hash to wherever it lives now: a time and motion unit (`…/#Ibiza-T241`) to its
time and motion page, a unit on Pilot time and motion – latest (`…/#Golf%20Gate%202`, the
link QA/QC's own *User activity* menu item opens) to that page, anything else
(`…/#BL515`) to `activity-logs.html`.

## Pilot time and motion

Minutes logged on site per activity, for each unit in the *QAQC Time + motion*
workbook, one page per project: **Lagoons – Ibiza** (T240–T245) and
**Hills – Gems** (E511B). Each unit is its own tab in the workbook, and lands on
the page whose project its tab name starts with (`SITES` in
`build_time_motion.py`). `Gems-E511B_old` is an earlier take of Gems-E511B and
is skipped.

Two corrections from the pilot team are applied at build time, so the workbook
stays as logged: Ibiza T244 is hidden (`HIDDEN`), and T242's capture is the
Matterport survey logged on T244's tab rather than the iGUIDE row on its own
(`CAPTURE_FROM`). The check against each tab's own totals block runs on the
tab as logged, before either correction.

Each fill colour in the workbook is a different person, and the page keeps one
colour per person: MEP inspector (MEP general), MEP specialist (above ceiling),
QA inspector (QA functional), and capture (iGUIDE or Matterport).

- **Recorded time by unit** — each unit's minutes, split by person (on a page
  with more than one unit). A **Total time / Per 100 m²** switch redraws it
  normalised to floor area, so units of different sizes compare.
- **Unit details** — floor area and bedrooms beside each unit's name, and its
  recorded time per 100 m², from `data/time-motion-units.csv` (the workbook
  does not carry them). A unit missing from that file simply shows no details;
  a name in it that is not a workbook tab stops the build.
- **One card per unit** — every activity with its logged clock times, its
  minutes, and a timeline of the day. MEP general and QA functional open as a
  dropdown onto their sub-tasks (roof, yard; inside cupboard, tile tapping,
  roof) plus **Other functional**: the activity's minutes less its timed
  sub-tasks.
- **Tests** (`TESTS`), which the workbook does not carry: the flood test
  (30 min, every unit, no start and end time logged) was conducted by the
  contractor and verified by functional QA, and stays out of the unit totals;
  the static test (20 min, every unit, no times logged) is conducted by
  functional QA; the drain check is conducted by the MEP team on T240–T243 and T245,
  its minutes (man-hours) taken from the start and end logged on site. The
  static test and drain check are added as sub-tasks to QA functional and MEP
  general, and count towards that person's time and the unit's recorded time;
  the drain check is drawn on the unit's timeline with MEP general.

A blank MEP specialist row is shown as 30 minutes, marked *Start and end time
not logged*, and counts towards the unit's MEP and recorded time (`UNTIMED`);
the check against the workbook's own totals block leaves it out. Any other
blank row is shown as **Activity pending**; 0 minutes or "not recorded
seperately" as **Not recorded separately**. The workbook's minutes are used
as-is, and where they disagree with the row's own clock times by more than
2 minutes (`ROUNDING`) the page flags it; smaller differences are rounding.

## Performance review

Performance analysis of AI on visual snags for Lagoons – Ibiza T240, T242, T243
and T245: each unit's onsite (manual) snags beside the AI snags on the ConXAI
dashboard. The tab lands on an overview with one row per unit; each unit has its
own page, reached with the unit buttons in the masthead.

- **Manual snags** — the target visual snags within the area the scan captured:
  the visual issue types except Ironmongery / aluminium scratches, stains and
  Shadow gap, roof excluded, in rooms the scan covered. Each has a match level
  (certain, likely, no match), and **recall** counts those captured by AI with
  a useful description (correct repair work, trade and location).
- **AI snags** — the unit's AI snags on the dashboard, roof excluded, material
  and non-material. Each is matched to an onsite snag (of any type), deleted on
  the QA/QC board, or an **additional true positive**: not covered by onsite
  and not deleted. Material means not tagged non-material on the dashboard.
- **Consolidated snag list** — every manual snag with its photos and the AI
  snag matched to it (dashboard snag ID, photo with the box drawn, description),
  then the AI-only snags, tagged deleted and material or non-material. Where the
  AI detection is not a separate snag on the dashboard, the detection itself is
  shown, marked *Snag merged with another*.

`data/performance-review.json` and the photos are exported from the snag-match
workspace (`plumbline_eval/export_performance_review.py`): manual snags and AI
snags from the 21 Oct 2026 dashboard export, match levels and recall from the
plumbline evaluation runs, the dashboard snag shown from snag-match's matching
rule (or the one the evaluation linked, when that is its own dashboard snag and
snag-match picked a different one), and deletions from the QA/QC change export
of 28 Oct 2026. Each photo is a single 640 px copy, used for the thumbnail and
the enlarged view alike, with the AI snag's boxes drawn over it on the page.

## Workflow Walkthrough

Two videos of the AI-assisted handover (inspections, snagging, rectification,
checks and sign-offs), short first, each with its title card as a poster frame
shown before it plays (`VIDEOS` in `build_walkthrough.py`):

- **AI-Powered Snagging & De-snagging: Pilot Walkthrough** (3 min 47 s) —
  `assets/walkthrough/ai-assisted-handover-walkthrough.mp4`, poster `poster.jpg`
- **AI-Powered Handover Pipeline: Full Workflow** (4 min 48 s) —
  `assets/walkthrough/full-workflow.mp4`, poster `poster-full.jpg`

Each video is re-encoded from its original to an H.264 MP4 at 1080p, small
enough for GitHub (any file over 100 MB is refused, and over 50 MB draws a
warning). Files are stored directly in the repo, not in Git LFS, because
GitHub Pages does not serve LFS files:

```sh
ffmpeg -i original.mp4 -map 0:v:0 -map 0:a:0 -map_metadata -1 -c:v libx264 -preset slow -crf 24 \
  -profile:v high -pix_fmt yuv420p -c:a aac -b:a 128k -movflags +faststart \
  assets/walkthrough/ai-assisted-handover-walkthrough.mp4
```

## Archived activities

Time and effort logged for each unit, organised one card per unit.

- **Programme at a glance** — which days each unit was worked on.
- **One card per unit** (Q845, Q844, Q545, BL109, BL515, C625F, K148) with the
  four phases: manual QA snagging, manual MEP snagging, capture, processing.
- **Full log, side by side** — the source sheet, normalised, for cross-unit comparison.

Filter to a single unit with the chips at the top; the selection deep-links.

Each unit carries its floor area, taken from the unit's own header cell in the
sheet's first row (`BL515 (200.3 sq. m)`), beside the unit name and under the
column head in the full log.

## Review Stats

The landing page. What the review team (MM and HA, shown by their initials) did to
the AI-generated snags on Lagoons – Ibiza T240, T241, T242, T243, T245 and
Hills – Gems E511B, read from each snag's change history in QA/QC. It is laid out
like the archived review stats and shares its page rules (`PAGE_CSS` in
`build_review.py`), with the review's own change categories.

- **Review summary** — every AI-generated material snag is deleted, changed
  (its description or type was edited, or it was switched to non-material) or
  has no change. Priority and trade changes are counted separately, so a snag
  whose only change was its priority or trade counts as no change.
- **Performance improvements** — a bar chart of each field's share of
  material snags, and the shares accepted unchanged and deleted, on the archived
  page's Malta villas (Q844, Q845, Q545: the August version, read from
  `data/review-stats.json`) above the Ibiza units captured with Matterport
  (T240, T242, T243, T245: the September version). Each row's percentage
  improvement is the September share's fall below the August share (its rise,
  for accepted unchanged) as a percentage of the August share; a field resting
  on 10 or fewer snags a side shows — for not enough data. The two cover
  different units, so it compares shares, not counts.
- **All changes** — every material snag in one of four groups, with priority
  and trade counted: accepted as is; minor adjustment (a priority change, or a
  description adjustment of 1–4 words, and nothing else); major adjustment (any
  other change, or a combination of changes, such as a priority change with a
  1–4 word description adjustment); deleted.

The rest sit under **Change details**:

- **Deletions, Priority changes, Trade changes** — each as a share of the
  unit's material snags, with a bar.
- **Changes by category** — material → non-material, type update, and large
  (5 or more words) or small (1–4 words) description updates. A snag gets one
  description category, the highest of type > large > small.
- **Changes by field** — the archived page's table on its rules: priority,
  description (type included), trade, location and photo, with a kept snag
  changed if any of them was edited. The review team edited no location or
  photo (the change history's location edits are all automated updates), and a
  switch to non-material is not an edit to any of the five fields.
- **Changes by person** and four **example changes**.

`data/review-timelines.json` is a snapshot of the QA/QC change history
exported on 28 Oct 2026 (each snag's issued state, its state that day and every
save in between): one row per snag (unit, snag, status, kind, generated by AI)
and one row per categorised change. Each change is the net change of one field,
from its issued value to its final value, so edits that were later undone are
not in it, and it is credited to whoever made the final save. A person changing
a field and changing it back within a minute is not an edit, and nor is a
description that differs only in spacing. The export does not carry whether a
snag is material or non-material, so each snag's kind, and the review's
switches to non-material, are as read from QA/QC on 22 Oct 2026. Snags added by
hand are in the file but not counted. Unit names and capture methods are in its `units` list; the
four worked examples are picked in its `examples` list.

## Archived Review Stats

What DAMAC's review did to the AI-generated snag list, over five villas
(Q844, Q545, Q845, BL515, BL109 — C625F and K148 are not in this report).
Every material snag has exactly one outcome: deleted, changed, or accepted
exactly as issued.

- **Scope** — material snags per villa, and the one denominator every
  percentage on the page uses.
- **What the review did with each villa's snags** — the three outcomes as a
  split bar, villa by villa.
- **Deletions** — snags removed from the board, as a share of material snags.
- **Changes by field** — what each field records, then priority, description,
  trade, location and photo edits on the snags that were kept.
- **Example comment changes** — four worked examples, each with the capture
  photo the snag was boxed on, AI output beside the reviewer's edit.

Tables and wording come from the **DAMAC QA/QC Revision Report** of
18 Sep 2026. Its analysis sections ("What the numbers show" onward) are
deliberately not carried here.

The example photos are exported from *Damac Snagging Updates 18-09-2026.pptx*
([Drive](https://drive.google.com/file/d/1QWzWHVtEkQrwiJl2kG6Zl1-rIxIXqffR/view))
into `assets/review/`. That deck's own tables disagree with the report on three
fields — Description, Location and Photo — and the report's figures are the
ones the page shows.

## Pilot time and motion – latest

(Called Part 3 until 18 Dec 2026, hence the file names.) Charts only: GitHub Pages cannot fetch or save anything, so units are added
with the **Part 3 generator**, a Claude desktop app, and arrive here by pull
request. One record per QA/QC project (unit) in `data/time-motion-part3.json`,
read from the timer (*Activity statistics*, `GET /api/mw/user-activity`), the
change log (`GET /api/var/qaqc/projects/<id>/activity-log`, with `from` and
`to` set to the last year: without them it answers the last 30 days only) and
the snag list (`…/use-cases/<id>/issues`, or `…/captures/<n>/issues` for a
later capture) and the project's workflow stage, plus up to two Matterport
captures (time and date) entered in the generator. The page is drawn in the browser from that file, so a merged data
pull request shows up without rebuilding; `build_part3.py` renders the frame.

- **Labour time by unit** — manual and MEP snagging from the timer (a session
  over 12 hours was not stopped: it is left out and flagged); Matterport
  captures as entered (the Ibiza units' from the Lagoons – Ibiza workbook, T242's
  being the one logged on T244's tab, all dated 10 Oct 2026 by the pilot team);
  QA review of AI snags, contractor photo uploads
  (`snag.submit_fix`) and QA desnagging (`snag.review_fix` by a person) from the
  change log. Change-log timings follow the mean-gap method's limits (actions
  more than 10 minutes apart, or 1.5 hours for uploads, are not connected), but
  each connected section of one person's actions is timed from its first
  action's timestamp to its last's, so a lone action adds no time. Actions
  inside the same person's timer session are left out, and so are review
  actions inside their own upload or desnagging sections.
- **Number of snags** — the latest capture's snags that are not deleted and not
  tagged non-material, which is the unit dashboard's *Total Snags*, broken down
  by priority (`severity`), by who added them (the AI, or the initials of the
  person in `created_by`, a QA/QC user id looked up in the team list
  `GET /api/mw/user-management/members` and the change log; one QA/QC can no
  longer name shows as not named, and keeps the initials it was published with)
  and by status. Statuses QA/QC rarely uses share one grey in the chart; the
  table lists them one by one.
- **AI material snags deleted** and **edited** — AI snags have no creator;
  material leaves out those tagged non-material; deleted ones are included.
  Edited means a person changed the priority, type (type, trade or category),
  details or description. A box move is not an edit, since QA/QC logs one
  alongside most deletions and edits. This is wider than Review Stats'
  *Changed*, which leaves out priority and trade.
- **Timeline by unit** — one line per unit, a point per activity and day, on
  the unit's own clock; a hollow point is the second capture.

Each unit is one line in every chart: a bar ends in its figure and a muted count
(manual snags after the labour time, *n of total* after a share, the capture
after a snag count when it is not the first; the timeline gives the days from
first to last activity). A `!` after a labour bar marks a unit with something
left out or missing, and says what on hover; the tables list the same.
- **Workflow stages** — where each unit on the tab is in QA/QC's workflow; see
  below.

The data keeps snag ids cut to 8 characters and people as initials; no emails,
descriptions, notes, IPs or photos.

### The Part 3 generator

`build_part3.py` also writes `tools/part3/dist/part3-generator.html` (not
committed): `tools/part3/generator.html` with the chart code inlined and
`tools/part3/part3.py` embedded. That page is published as a Claude artifact;
pages in Claude cannot reach other sites, so it is installed as a desktop app
(Claude desktop app, *Install as app*), given access to the Mac, and runs
`part3.py` with the system Python:

1. **Sign in** — QA/QC email and password, by Cognito SRP (pool
   `eu-central-1_UEfGLiJTH`, the QA/QC web app's public client). The password
   is not stored; the tokens are, in
   `~/Library/Application Support/damac-part3/session.json` (this user only).
2. **Read** — a link to any page of the project, and the two captures. The
   script reads timer, change log and snag list (the timer works here, unlike
   from a browser on another site) and the app previews every chart with the
   units already published.
3. **Publish** — the script keeps a small partial clone in the same folder and
   commits `data/time-motion-part3.json` on top of `main` to the rolling branch
   `part3-data` (force-pushed, carrying any units published but not merged
   yet), using this Mac's own git login. `main` needs a reviewed pull request,
   so the app links to it; once approved and merged the tab updates.

Reading a unit reads its workflow stage too. *Read stages again*, beside the
unit form, reads the stage of every unit on the tab without the rest, and
publishes it with, or without, a unit: each unit keeps the newer of its two
readings.

**Without the Claude app.** If Claude cannot be given access to the Mac, the
same page runs from this repository: double-click
`tools/part3/Part 3 generator.command`, or run

```sh
python3 tools/part3/part3.py serve
```

It opens the generator in the default browser at `http://127.0.0.1:8767/`
(the next free port if that one is taken) and does the same three steps, with
the same files and sign-in, for as long as its Terminal window stays open. The
page is built from this checkout each time it loads, so pull first to get the
latest charts. Only this Mac can reach it: it listens on 127.0.0.1 only,
answers only to that address, and refuses any call without the token written
into the page, so other sites open in the browser cannot use it. It can only
run the script's own commands and read or write its own files.

`part3.py` also runs from a terminal (`python3 tools/part3/part3.py --help`):
`stages --out F` reads the workflow stages of the units on the tab again,
`publish --unit F --stages F` publishes either or both, and `publish --dry-run` makes the commit without
pushing it. After changing the
generator or the chart code, rebuild and republish the artifact.

### Workflow stages

Where each unit on the tab is in the workflow QA/QC shows at the top of its overview
(Stage 0 Pre-Inspection, Stage 1 Snagging & De-Snag, Stage 2 Pre-Viewing Prep,
Stage 3 Customer Viewing, Stage 4 Key Handover, DLP), and how far it has gone
through Stage 1's seven steps. Each unit's record holds its `stage`, read with
the unit or again with *Read stages again*; `assets/stages/` draws them, and the
generator's preview uses the same code. (It was a tab of its own, every DAMAC
unit, until 18 Dec 2026; `workflow-stages.html` now forwards here.)

The generator reads it the way QA/QC's own pages do, from:

- **Units** — the units on the tab, grouped by development; development and
  cluster come from the project's metadata (`GET /api/customer/projects`),
  else from its name, as on QA/QC's overview.
- **Stage** — the project's `settings.metadata.unit_stage` (`0`–`4` or
  `dlp`), set by *Move to Stage N* on the unit's dashboard. Unset means
  Stage 1, as QA/QC shows it.
- **Stage 1 steps** — `settings.metadata.unit_substages`, the ticked steps:
  auto snagging, tactile & MEP snagging, QA review, Capture 1 rectification,
  auto desnagging, Capture 2 rectification, QA report approved. A step is
  open once the steps it needs are done (QA review needs both snagging steps;
  each later step the one before). The two rectification steps also need 70%
  and 80% of material snags fixed, and every high-priority one, on the latest
  capture (`…/captures` and its snag list): fixed, rectified, verified and
  closed count 1, accepted-needs-rework ½; not-in-scope, deleted and
  non-material snags are left out. A second capture counts Capture 1
  rectification and auto desnagging as done.

Checked against QA/QC's own unit dashboards on 17 Dec 2026 (T245, T241, 803:
the same step states, percentages and high-priority counts), and again on 18 Dec.
Deep link: `…/time-motion-part3.html#w-T245` highlights a unit's row.

## Activity tracker

Six tables read live from a Google Sheet: `assets/tracker/tracker.js` fetches
each tab as CSV when the page opens, and again on coming back to it, so changes
in the sheet show without a rebuild. Each table folds away to its title; only the
Summary table starts open (`open`), and a link to a table (`…/#unit-stages`) opens it. Buttons under the
Summary table filter the tables below it by cluster (a unit's name up to the dash); a Total row, which covers
every unit, hides while a cluster is picked. In Unit stages, each *Action Items* cell
links to its own cell in the sheet. `data/activity-tracker.json` names the sheet
and its tabs.

Statuses are highlighted by their wording (`STATUS` in `tracker.js`): Done green,
in progress yellow, N/A grey, Open and Not started orange. *Contractor rectified*
and *QA verified* cells such as "302 of 449" are coloured by share: yellow under
70%, light green from 70% to 80%, green above 80%.

The CSV carries no column widths, so `widths` in that file holds the sheet's own,
first column on. After resizing or moving columns in the sheet, update them there
and rebuild; a column with no width gets the sheet's default.

The sheet has to be shared as *Anyone with the link: Viewer* for the page to read
it. This site is public, so treat everything in that sheet as public, including
tabs the page does not show. Headings are the first row with three or more
filled cells; empty rows, and anything right of the last heading, are left out. A row that
starts with `Note:` shows as a footnote under the table, so its wording changes in the sheet.

The last two tables show how the AI did. They are tabs of the sheet like the others, with
the percentages as formulas, but their counts are worked out from QA/QC offline and typed
in as reviews finish. Every unit is listed; one without a finished QA review has blank cells.

*AI snagging Performance*: what people did to the snags the AI found.

- Total: material snags the AI found on capture 1, deleted ones included. Deleted:
  those with status deleted. Detection accuracy is 100% less % deleted.
- Description edited: those not deleted whose description a person changed, as a
  share of the snags not deleted. Description accuracy is 100% less that share.
  Priority and trade changes do not count.

*AI de-snagging Performance*: on each fix the contractor sent, the AI says rectified or rejected, and QA
confirms or overrules it. Fixes on material snags count, on every capture, once both have
reviewed them; a snag fixed twice counts twice.

## Rebuilding

Every page is generated. `build.py` builds archived activities and then calls
`build_review.py`, `build_time_motion.py`, `build_review_timelines.py` and
`build_performance_review.py`, `build_walkthrough.py`, `build_part3.py` and `build_activity_tracker.py`, so one command refreshes the site. Time and motion reads the workbook directly (cell fills included), which
needs `openpyxl`:

```sh
pip install openpyxl
cp "…/Damac snagging schedules - Activity logs.csv" data/activity-logs.csv
cp "…/QAQC_TIme+motion.xlsx" data/qaqc-time-motion.xlsx
# new units: add a line to data/time-motion-units.csv (unit,floor_area_sqm,bedrooms)
# review stats: replace data/review-timelines.json with a new snapshot
# performance review: re-run the snag-match export into this repo
python3 build.py
git commit -am "Refresh" && git push
```

`theme.py` holds the design tokens, the masthead and the tab bar — the chrome
every page wears. Add a page by appending it to `theme.PAGES` and giving it a
build script.

Nothing is inferred on any page. `build.py` normalises the sheet's mixed
date formats and duration strings; `build_review.py` recomputes every total and
percentage the deck prints from the villa rows beside it; `build_time_motion.py`
checks each row's minutes against its clock times and the workbook's own totals
block. Every way a mismatch is flagged on the page rather than corrected, `N/A`
renders as `—`, and `tbc` stays `tbc`.

A new fill colour in the workbook stops `build_time_motion.py` with the cell to
look at; map it to a person in `PEOPLE` at the top of the script.
