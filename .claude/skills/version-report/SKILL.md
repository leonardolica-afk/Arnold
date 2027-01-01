---
name: version-report
description: Use when a change to Arnold is finished and gets its version number, before the commit - also when tests/test_reports.py or the commit hook says a version is not finished, or the owner asks for a report, diagrams or a presentation of what a version changed.
---

# The report of a version

Every version leaves a report in Arnold's own record: `src/arnold/record/reports/v0_NN.py` with one `REPORT`. Arnold explains
the version from it, in the chat and on the Updates page, with its diagrams. The reader is somebody who asks months later "what
changed, why, and how does it work?"; Arnold, not you, will be answering, and it knows only what stands there.

**The owner's rule (2026-12-30): every new version ends with its whole entry in Arnold Updates.** That is: release notes, a summary,
an explanation in depth, every change in detail, interactive visuals of its own, and its place in the story. The rule in code is
`src/arnold/record/complete.py`. A hook asks it before `git commit` and names what is missing; write that, never go round it.

**How Arnold reads it:** `record/desk.py` is the one way in. "What is new?" is answered with `short`, the release notes and your pictures, word
for word and without a model; "where do you stand?" takes the first sentence of `short` and the story; the small model gets a card made of the
same. So the first sentence of `short` has to stand alone.

`entries.py` merges the report into the entry `version.0.NN`, and `record.db` is rebuilt at the next start. Nothing is registered
by hand. `tests/test_reports.py` fails while a version has no report.

## Steps

1. **Gather facts, not memories:** `git diff --stat HEAD` and the diff itself; the owner's words; the test output; every number you
   measured, with how. A number you cannot point to does not go in.
2. **Bump the version** as `AGENTS.md` says (`about.py`, `record/titles.py`, `record/sections.py`: one letter per note, `docs/STATUS.md`).
3. **Write `v0_NN.py`.** Copy the shape of the newest file in the folder.
4. **Tell it in the story:** `record/story.py`. The newest chapter goes on with a sentence that names the version (`deep`), its `until`
   becomes today; `plain` changes when the chapter means something new by now. A new subject starts a new chapter (three or more
   versions are usual for one), with two pictures and a line in `AGES`. More than sixteen `AGES`: let older ones share a line.
   Now and then add a row to `GROWTH`, counted from the repository.
   Then say what is worked on next: `SOON` in `record/ahead.py` (three lines, in the order of `docs/PRIORITIES.md`), and set `SOON_FOR`
   to this version. Both models and `record/desk.py` tell it when somebody asks "what comes next?".
5. **Look at every picture** (below) and correct what is cut, crowded or untrue.
6. **What is missing?** `.venv\Scripts\python.exe -I scripts\check_version_entry.py`
7. **Tests:** `scripts\run_tests.py test_reports test_record test_about`, then the whole suite, then commit report and change together.

## What each field says

| field | content |
|---|---|
| `short` | The summary the reader meets first: what changed and what it means for them, in two to four sentences (120 to 520 letters), no module names |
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
