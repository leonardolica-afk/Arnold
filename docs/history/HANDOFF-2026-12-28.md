# Arnold: handoff (2026-12-28)

This page is for a session that knows nothing of the work before it. It says what Arnold is, where it stands at 0.69, what the
owner asked for, what is done and how each thing was checked, what comes next, and which mistakes not to repeat.

Earlier handoffs: `docs/history/HANDOFF-2026-12-27.md` (0.58; its two phases, smoothness and the visual engine, are what 0.59 to
0.68 worked on), `HANDOFF-2026-12-24.md`, `HANDOFF-2026-12-17.md`, `HANDOFF-2026-12-14.md` (the first brief).

**The one thing to know first:** ten versions (0.59 to 0.68) were built and tested **without one run of a real model**. Real
runs belong to the owner. Everything that depends on what a model writes is therefore "built and tested", not "proven".

---

## 0. Pick it up in five minutes

| | |
|---|---|
| Repository | https://github.com/leonardolica-afk/Arnold (public, no licence yet) |
| Work branch | **`claude/sweet-mendel-ohfal2`**, open as **PR #2 into `ui-polish`** (76 commits on top of it) |
| Other branches | `main` = tag `v0.01-pre-alpha`; `ui-polish` = `e7f3ab1`; `origin/claude/project-thread-4ryn1l` = one finished commit about the vault's password that was never merged (3.4) |
| Code | last code change: 0.68, `d9759ba`. HEAD is the 0.69 commit that added this page and `scripts/run_tests.py` |
| Version | 0.69 pre-alpha, 2026-12-28. The source of truth is `src/arnold/core/about.py` |
| Machine | Windows 11 Pro; Ryzen 9 5900X (12 cores, 24 threads); 96 GB RAM; RTX 4070 Ti 12 GB; 3840 × 2160 at 120 Hz, **scale 150 %**; drive C: is about 94 % full |
| Project folder | `C:\Users\Lica\OneDrive\Área de Trabalho\Arnold`. The "Á" matters (section 5) |
| Last full suite | **3285 of 3285 passed in about a minute**, 16 processes, no crash (`scripts/run_tests.py`, 2026-12-28) |

**Reading order:** this page; `AGENTS.md` (rules, map of the project, invariants); `CLAUDE.md` (this machine);
`docs/STATUS.md`, checkpoints (bd) to (bn); `docs/LESSONS.md`, the entries since 2026-12-27; `docs/ARCHITECTURE.md`, "Visual
answers" and "Interface". The owner's design briefs are local only: `Visualization Kit/CLAUDE_START.md`, `UI Kit/ARNOLD_UI.md`.

**A first message for the next session:**

> Read HANDOFF.md, then AGENTS.md and CLAUDE.md. Stay on `claude/sweet-mendel-ohfal2`, run `scripts/run_tests.py` and tell me the
> result. Then do section 3.1 with me: I run Arnold with my real models, you read the log and the conversation and fix what they show,
> test first, one version per change.

---

## 1. The current goal

The owner sent three requests on 2026-12-27 and 28. Shortened; the visual engine was named the main goal, the interface second.

| asked | state | version | checked how |
|---|---|---|---|
| Visual engine: more ways to show things, made while Arnold answers; physics, sheets, calendars, timelines, web pictures, the code underneath; in the spirit of Brilliant and 3Blue1Brown | done | 0.59, 0.60 | page tests, all fixtures and labs drawn, frame times on the graphics card |
| Two, three or more visuals per reply that change while Arnold explains | done | 0.60, 0.67 | tests with a scripted model |
| Reliable calling of the visual engine ("I want the simulations to work") | done | 0.60 | the owner's failing conversation replayed as tests |
| Everything in the 20 Gemini pictures can be made on the fly, dark, no white grounds | done: each has a lab or a kind (table in 4.1) | 0.59 to 0.67 | drawn and looked at |
| The computer must stay usable while the model thinks; a dial for it in Settings, the side panel and Home | done | 0.60, 0.62 | measured with a dummy model (section 5, item 1) |
| Thinking must end; it must be obvious that it still thinks; the eye stays busy | done | 0.61 | bundled llama-server with a dummy model; tests |
| Bicameral mind closer to GPT Instant: a real first take, simple questions without the big model | done | 0.61 | scripted; **wording and thresholds never seen with the real small model** |
| Work in the background on richer diagrams; estimate how hard a visual is and pick the model for it, also an API | done | 0.62 | scripted servers; **the real Google API was never called** |
| A hardware panel on every page | done | 0.62, 0.68 | real window; its numbers compared with the driver |
| Arnold Updates: a database of its own development, with diagrams, to explain itself to anybody | done, 161 entries, 243 pictures | 0.63 | every picture drawn; answers of a real model from it unseen |
| The chain of thought beside the stage, and a living map of it in 2D and 3D | done | 0.64, 0.68 | real window with a scripted model |
| An interface that does not look AI made; a typeface with character; no small white window at start | done, **the owner decides whether it is right** | 0.65 | pictures of every page |
| Maths, logic and code in the chat | done | 0.66 | tests, pictures, real window |
| Everything smooth, the glass panel too | done for what was measured (4.2) | 0.67, 0.68 | real window, 120 Hz, 150 % |
| A handoff, commit, push | this page | 0.69 | |

---

## 2. Project scope

Arnold is a **local-first personal assistant for Windows**, one PySide6 app: chat with a model on the user's graphics card
(llama.cpp) or with an API the user chose; a small second model that answers first; voice in and out; interactive visuals beside the
words; browser tasks in an isolated browser; memory, vault, web search on request.

What every change keeps (details in `AGENTS.md` and `docs/ARCHITECTURE.md`):
* **Local first, nothing hidden.** No silent fallback from local to an API. An API profile never gets vault contents, remembered
  facts or the user's name.
* **Models send data, never code.** Whatever reaches the visual page went through `visual.spec.checked_proposal`. The page's security
  policy (CSP), the one address it may load and its event types change only with the owner's consent.
* **Missing is missing.** No interpolated values, no invented figures; estimates are labelled.
* **Nothing animates when nobody sees it.** Motion reads `motion.clock`; no repaint loop at rest.
* **Small models need less text, not more.**

Out of scope until the owner says otherwise: roadmap steps 2 to 7, new node types on the Overview, merging, a licence, Linux.

---

## 3. What is next, in order

### 3.1 The owner's first run with real models (nothing replaces it)

The owner starts it: `.venv\Scripts\python.exe main.py`. The session then reads the exported log and the conversation (ask first)
and fixes what they show. What to look at, most uncertain first:

| # | question | where it is decided |
|---|---|---|
| 1 | Is the small model's first take clever or silly? Does it answer simple questions alone when it should? | `cortex/` (`route.py`, `prompts.py`, `triage.py`; the two confidence limits in `triage.sure` are a first guess, never calibrated) |
| 2 | Does the big model fill `space` and `system` (scenes of formulas, diagrams with parts) with sense? | `visual/kind_catalog.py` (what it is asked), `kind_normalize.py` (what is repaired) |
| 3 | Does thinking end after 45 s with a usable answer? | `reasoning.think_limit_s`, `chat.py` (`answer_now`), `llm/client.py` (`end_thinking`) |
| 4 | Do lessons and scenes made in the background arrive and suit the answer? | `visual/studio.py`, `visual/router.py` |
| 5 | Does the voice read formulas well, and does the light in a diagram keep pace with it? | `maths/speech.py`, `visual/story.py`, `ui/visual_controller.py` |
| 6 | Is the eye ever light blue while the small model talks? The owner saw it; I could not reproduce it. **Hypothesis:** the missing pause between the two voices, fixed in 0.61 | `ui/activity.py`, `ui/eye/choreography.py` |
| 7 | Which model? The stored speeds say: the 27B as IQ3_XXS ran at 1.9 tokens a second because it did not fit; its IQ2 version ran at 43 | the hardware panel offers the lighter file itself |

Google as the strong model for visuals: Settings → Reasoning → API profiles → provider Google → key → Choose…; then Voice &
appearance → Complex visuals → that profile. It costs the owner's money, so only the owner tries it.

### 3.2 Known limits, worth work

1. **Overview at rest takes 23 to 33 % of one core in the real window** (3.5 % offscreen). The map breathes, and every picture is
   uploaded whole. **Hypothesis:** updating only the nodes' own rectangles would not help, because Qt uploads the rectangle around
   all of them; a slower breath or a still map would. Start at `TopologyCanvas._tick` in `ui/overview_page.py`.
2. **While it thinks with the map open, the window takes about 1.2 cores.** The map is already held at 60 pictures a second
   (`FRAME` in `ui/mind_view.py`); the rest is the eye, the text and the upload. Profile before changing anything.
3. **At 480 × 420 a third of the words on a diagram's links find no free place** and are left out (`named()` in `web/r_system.js`).
   They stand in the details of each part.
4. **Unfinished background visuals are lost when Arnold closes.** By design so far (`visual/studio.py`).
5. **The page is 7.5 MB** (5.1 at 0.58). Measure the time to the first visual before adding a library.
6. **`chat.py` has 2,251 lines** and is the file where changes hurt most. The search-and-ground step and the visuals' part of a turn
   could each become a file of their own.
7. From before: the image-1 chart may fall back to estimates when a search finds no data file; the filter against hidden orders on
   web pages is a list of patterns; memory finds facts by shared words and topic bridges only; System 1 takes about 2.2 s per
   decision beside the 27B.

### 3.3 Ideas nobody started

Drawing a panel while the model still writes it; leaves that grow after the branches in the tree lab; a 3D fractal and Voronoi lab;
waking a sleeping model when the user begins to type; the lanes of `web/lanes.js` for flowcharts too (`r_graph.js` has its own).

### 3.4 Decisions that belong to the owner

* **The vault's password.** `src/arnold/core/vault.py` ships a published default password. The branch
  `origin/claude/project-thread-4ryn1l` (`fd180a6`, 2026-12-18) replaces it with a choice at first use, with tests; it was made from
  `ui-polish` and must be carried over by hand. I read its description and file list only. Recommended: take it soon.
* Merge PR #2 into `ui-polish`, then `main`. Choose a licence.
* The look: corners are 6/8/12/16 (the older brief said 10 to 14; the newer message called the old ones weird).
* Choices I made that the owner has not confirmed: background visuals are on; web search shows its globe on every message while it is
  on; at most four views per reply; sound in the page stays muted; the record of its development is in English.
* Any change to the page's security policy (WebAssembly, workers, network).
* The next steps of the bicameral mind: `docs/superpowers/specs/2026-12-26-bicameral-stage-2-design.md`.

---

## 4. What already works

### 4.1 By area, with the kind of evidence

"Real window" = on the owner's screen with a scripted model. "Real model" = an actual model answered.

| area | what works | evidence (STATUS) |
|---|---|---|
| Chat, models, browser, memory, vault, web search | as at 0.58 | real models up to 0.35, live network; `docs/history/HANDOFF-2026-12-27.md`, section 4 |
| Visual engine | 25 kinds, 62 types, 55 labs with tours in English and Portuguese, sets of up to four views, code view | page tests; every fixture, preset, tour and record picture drawn (bd to bl) |
| Links in system diagrams | none runs behind a part, no word on a part or another word | counted over 173 diagrams at four sizes (bm) |
| Governor and dial | the model leaves room on the card; five levels | dummy model of the real size on the real card (be, bg) |
| First takes, routing, end of thinking | see 3.1 | scripted; llama-server with random weights (bf) |
| Hardware panel | memory, load and temperature per part of Arnold | real window, compared with NVIDIA's driver (bg, bm) |
| Arnold Updates | 161 entries, 243 pictures; without a model Arnold reads the fitting entry aloud | tests (bh) |
| Chain of thought and its map | live, 2D and 3D, only what really happened | real window (bi, bm) |
| Interface | one typeface, one scale, placeholders while things load | pictures at several sizes; `tests/test_look.py` guards it (bj) |
| Formulas, tables, code in the chat | own typesetting, copy as LaTeX or cells, read aloud | tests, real window (bk) |

The owner's 20 reference pictures: pipeline → kind `system`; search in a scene → lab `search`; Lissajous, rose, hypotrochoid →
`curves`; torus knot → `knot`; Möbius and Klein → `one_side`; ripple tank → `tank`; gravity well → `well`; spherical harmonics →
`orbitals`; boids → `flock3d`; Aizawa → `attractor`; cloth → `cloth`; terrain → `terrain`; 3D Life → `life3d`; tesseract →
`tesseract`; branching tree → `tree`; Lorentz → `lorentz`; gyroscope → `gyroscope`; curl noise → `curl`.

### 4.2 Speed in the real window (1800 × 1050 at 150 %, 120 Hz)

| what | before | now |
|---|---|---|
| Overview dragged with its glass panel open | 45–50 pictures a second, p95 22–35 ms | 78–87, p95 13–16 ms |
| Home at rest | 31–42 % of a core | 15–29 % |
| thinks, map open | 58 a second | 95–101 |
| writes | 90 a second | 107–112 |
| globe dragged; Asia; flat map | 46; 31; 27 a second | 60 each |
| vector field | 19 a second | 61 |
| 55 labs, 74 sample visuals | | about 60, worst frame 16.8 ms |
| a big model on the card while a visual moves | 10.9 a second, no words in 20 s | 60, and 4 tokens a second (dummy of random weights) |

Measure again with `scripts/window_check.py` (about a minute, opens a real window) and `scripts/visual_smoke.py --gpu --fps`.

---

## 5. The hardest challenges

1. **"It makes the computer behave like a potato."** The model filled the card to the last megabyte; Windows then moved graphics
   memory in and out for every picture of the screen. Found with a load tester of random weights the size of the real model
   (`scripts/smooth_check.py`). Solved by leaving room, fewer threads, no busy waiting, lower priority (`core/governor.py`).
2. **"Thinking forever"** was the same cause: 1.9 tokens a second. Plus a limit, a button, and an end that keeps what was thought.
3. **Offscreen numbers lie.** Every measurement said "smooth" and the owner saw it lag. In the real window Qt uploads each changed
   area to the card, and at 150 % kept pictures went through a slow scaling step. Rule: measure the whole window on the card.
4. **The rare abort of the test suite** (open since 0.22, "fixed" in 0.60, back in 0.68). An object that is over holds, through a
   connected function, the last reference to its owner; the owner dies inside the child's destructor and deletes it again. 0.60 fixed
   one place, 0.68 the shape: `core/qtlife.retire()`.
5. **A counter of Windows that only climbs.** The hardware panel said 7.7 GB for a window that held 0.3. Two sources side by side
   showed it.
6. **Diagrams that looked right in the one picture I had looked at.** Counting over all of them found 1,145 links behind boxes.
7. **An invented diagram.** Without a visual the model described one that was not there. Now the prompt says what is on the stage, and
   asking for a missing one makes it (`visual/asks.py`, `visual/onstage.py`).
8. **The "Á" in the path, CRLF beside LF, the real registry behind `QSettings`:** see `CLAUDE.md` and section 9.

---

## 6. What worked and what did not

**Worked:** a failing test before each fix; the owner's failed conversation turned into tests; a dummy model of random weights for
everything about speed; looking at every picture, then counting over all of them; one version per step, each committed; writing down
the cause and the rule in `docs/LESSONS.md` the same hour.

**Did not work (do not retry):**
* `QGraphicsEffect` to keep a widget's picture: Qt keeps it only for scene items.
* Fixed lines for the small model ("I will think about it"): the owner called it dumb; it now makes a real guess.
* Filling the card and hoping: a model that does not fit is slower than a smaller one that does.
* Everything in the same section of `docs/history/HANDOFF-2026-12-27.md` still holds.

---

## 7. Where the dependencies are

| what | version, place |
|---|---|
| App | `.venv`, Python 3.14, PySide6 6.11.2 (`requirements/app.txt`, `dev.txt`); no numpy there |
| llama.cpp | `runtimes/llama.cpp/`, b12977 CUDA build; one `llama-server` per model |
| Browser worker, System 1, voice | `runtimes/venv-browser`, `venv-laya`, `venv-voice`: never mix their packages with `.venv` |
| Visual page | `src/arnold/visual/web/` → `scripts/build_visual_stage.py` → `visual/assets/stage.html` |
| Libraries in the page | ECharts 6.1.0, Cytoscape 3.35.1, three 0.187.0, d3 7.9.2, topojson-client 3.1.0, world-atlas 2.0.2; since 0.59 KaTeX 0.19.4, matter.js 0.20.0, cannon-es 0.20.0 (MIT, npm, sha512 checked) |
| Typefaces | Hubot Sans 1.0.1, JetBrains Mono 2.304 (OFL 1.1). They came from GitHub releases that publish no digest, so they were **not** checked against one (`docs/UPSTREAMS.md`) |
| Network | DuckDuckGo Lite, Wikipedia, Wikimedia, GitHub, Hugging Face; an API only if the owner sets one up |

Key files since 0.58:

| area | files |
|---|---|
| Visuals, Python | `visual/planner.py`, `sets.py`, `ensemble.py`, `tours.py`, `story.py`, `router.py`, `studio.py`, `lab_catalog.py`, `space.py`, `system.py`, `kinds.py` |
| Visuals, page | `web/core.js` (stage), `kit.js` (controls), `r_*.js` (kinds), `labs_*.js`, `lanes.js` (ways for links), `earth.js`, `gl.js` |
| Two minds | `cortex/`, `chat.py`, `core/mind.py` (the chain of thought) |
| Room for the computer | `core/governor.py`, `monitor.py`, `advice.py`, `ui/dial.py`, `ui/monitor_panel.py` |
| Its own record | `src/arnold/record/` (`story.py`, `decisions.py`, `parts.py`, `ahead.py`, `titles.py`) |
| Text in the chat | `src/arnold/maths/`, `ui/formula.py`, `ui/blocks.py`, `ui/prose.py` |
| Look | `ui/theme.py`, `typeface.py`, `forms.py`, `skeleton.py`, `glass.py`, `blit.py` |

---

## 8. Setting up and checking

```powershell
git clone https://github.com/leonardolica-afk/Arnold.git; cd Arnold
git checkout claude/sweet-mendel-ohfal2
C:\Python314\python.exe -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements\dev.txt
.venv\Scripts\python.exe scripts\setup_runtimes.py --all      # about 4 GB; --voice adds 0.9 GB
.venv\Scripts\python.exe scripts\run_tests.py                  # every test, about a minute here
.venv\Scripts\python.exe main.py
```

| to check | command |
|---|---|
| some test files | `scripts\run_tests.py test_eye test_voice` (logs stay in `%TEMP%\arnold-tests`) |
| every visual | `scripts\visual_smoke.py labs presets tours record` with `QT_QPA_PLATFORM=offscreen` and `QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu`; `--gpu --fps --shots <folder>` opens a real window |
| every page of the app | `scripts\ui_snapshots.py <folder>` |
| the whole window, really | `scripts\window_check.py [--shots <folder>]` (scripted model, data of its own) |
| the card under load | `scripts\smooth_check.py <any.gguf>` |
| the page after a change in `web/` | `scripts\build_visual_stage.py` |

Git on this machine is portable: put `%LOCALAPPDATA%\Programs\MinGit\cmd` in front of `PATH`. A cloud container without a graphics
card: `docs/history/HANDOFF-2026-12-17.md`, section 7.2.

---

## 9. Rules

`AGENTS.md` and `CLAUDE.md` hold. The ones a new session breaks most easily:

* **Every change bumps the version:** `about.py` (`VERSION`, `RELEASED`, a `CHANGELOG` entry in plain words without "://"), a short name
  in `record/titles.py`, a `docs/STATUS.md` checkpoint, a line in `docs/LESSONS.md` when something went wrong, an entry in the record
  when it matters.
* **Ask the owner first for:** a run of a real model; model weights or any download over about 100 MB; a change to the page's
  security policy, address or events; code that is not permissively licensed; a merge or a push to `main`; anything that touches the real data
  folder, registry or credential store. Push the work branch only when asked in that session.
* **Never commit** `.venv.old-machine/`, `UI Kit/`, `Visualization Kit/`, `Arnold UI inspiration..png`. Add files by name.
* **Never edit `stage.html` by hand.** Never change source files while the suite runs.
* **Keep line endings.** CRLF: `AGENTS.md`, `docs/STATUS.md`, `docs/UPSTREAMS.md`, `app.py`, several files in `visual/`, `ui/`, `voice/`
  and `web/`. Mixed: `tests/test_visual_chat.py`, `tests/test_visual_host.py`. Edit bytes; look at `git diff --stat`.
* **What is over leaves through `core/qtlife.retire()`**, not a bare `deleteLater()`.
* **Sizes, corners and colours come from `ui/theme.py`.** Nothing may need more than 960 × 620.
* **A fake is called a fake.** Never weaken a test. A test waits for a state, not for a time.
* **Pictures of widgets only, never of the screen;** say so before opening windows on the owner's desktop.

---

## 10. Thoughts

* **The next hour with a real model is worth more than the next feature.** Ten versions rest on scripts. I expect most trouble in the
  first takes (a 1.5B model being witty is a lot to ask) and in how well a 2-bit 27B fills a `system` with twelve parts.
* **The strongest part is what needs no model:** labs, tours, companions, repairs of half-right specs. When a model disappoints, move
  work there instead of adding lines to a prompt.
* **Count, do not sample.** Two faults of 0.68 had been visible for days in pictures nobody counted over.
* **`chat.py` is the debt.** Every feature of these versions passes through it. Split it before the next large one.
* **The heuristics keep growing** (what a message asks for, which visual fits, who answers). The owner's real conversations are the
  only honest test for them; keep turning each failure into a test.
* **One topic per session.** A session that runs for days re-reads its whole past with every step. A new one that starts from this page
  costs far less and sees more clearly.

---

## 11. How this file is made

By the project's `handoff` skill (`.claude/skills/handoff/SKILL.md`): it gathers the facts from git, `about.py`, `docs/STATUS.md`, the
last handoff and a fresh test run; writes these sections in this order; archives the previous page in `docs/history/`; then bumps the
version, tests, commits, and pushes when the owner asked. To change what goes in, edit the skill.
