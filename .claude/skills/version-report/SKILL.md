---
name: version-report
description: Use when a change to Arnold is finished and gets its version number, before the commit - also when tests/test_reports.py says a version has no report, or the owner asks for a report, diagrams or a presentation of what a version changed.
---

# The report of a version

Every version leaves a report in Arnold's own record: `src/arnold/record/reports/v0_NN.py` with one `REPORT`. Arnold explains
the version from it, in the chat and on the Updates page, with its diagrams. The reader is somebody who asks months later "what
changed, why, and how does it work?"; Arnold, not you, will be answering, and it knows only what stands there.

`entries.py` merges the report into the entry `version.0.NN`, and `record.db` is rebuilt at the next start. Nothing is registered
by hand. `tests/test_reports.py` fails while a version has no report.

## Steps

1. **Gather facts, not memories:** `git diff --stat HEAD` and the diff itself; the owner's words; the test output; every number you
   measured, with how. A number you cannot point to does not go in.
2. **Bump the version** as `AGENTS.md` says (`about.py`, `record/titles.py`, `record/sections.py`: one letter per note, `docs/STATUS.md`).
3. **Write `v0_NN.py`.** Copy the shape of the newest file in the folder.
4. **Look at every picture** (below) and correct what is cut, crowded or untrue.
5. **Tests:** `scripts\run_tests.py test_reports test_record test_about`, then the whole suite, then commit report and change together.

## What each field says

| field | content |
|---|---|
| `deep` | How it works now: modules, numbers, limits, how the parts work together. 400 to 1,500 characters |
| `before` | What there was, concretely |
| `why` | The reason, from the owner's request or from a measurement |
| `cost` | What it costs, what it gives up, what stays unknown |
| `checked` | The evidence (tests, measurement, pictures, real window, real model), then what **nobody has seen yet** |
| `files` | The three to six files to open first |
| `see` | Record entries it belongs to, such as `part.eye` (names in `record/parts.py`, `decisions.py`) |
| `words` | Words a question would use, English and Portuguese |

First person for what Arnold does ("I look once a second"). No names, addresses, paths of this computer or links: the record says
nothing about its owner. If the change alters a part, a decision or a limit, correct that entry too; if a part is new, add it to `anatomy.py`.

## The pictures: three to five, from `record/draw.py`

Two more come by themselves after yours: what the version touched, and all of Arnold on that day. Do not redraw those.

1. **First: how it works**, a `draw.system` of 5 to 9 parts, in groups, with one or two walks (`modes`) of 3 to 6 steps.
   Each step's sentence is spoken aloud while the light stands on that part, so it must make sense when heard.
2. **Then the change itself**, in the form that fits:

| you have | use |
|---|---|
| the same measure before and after | `draw.chart("bar_grouped", ...)`, with `source` saying how it was measured |
| qualities before and after | `draw.versus` |
| steps or choices | `draw.graph` (`layout="flow"`) |
| a few large figures | `draw.numbers` |
| dates | `draw.timeline` |
| something that is best tried by hand | `draw.lab` |

The title says what the picture shows, the summary says what to notice. Without a measurement there is no chart: use `versus`.
Labels are cut at 28 characters, chart labels at 32, table cells at 60.

## Look at them

    $env:QT_QPA_PLATFORM='offscreen'; $env:QTWEBENGINE_CHROMIUM_FLAGS='--disable-gpu'
    .venv\Scripts\python.exe scripts\visual_smoke.py --shots <folder> record:version.0.NN

Open every picture. A valid spec can still have a label cut in half or a link that says the opposite of what happens.

## A version that changes nothing in Arnold

A handoff or a test tool gets a report as well, only shorter: draw how the work is done now, and say in `cost` that Arnold itself did not change.
