# Status

## Checkpoint 2026-12-17: 0.01 pre-alpha on GitHub, UI polish, notifications, projects, vault, recommendations, web search

**Status: completed locally on branch `ui-polish` (local commits, not pushed); real-window checks pending (user).**
`main` = tag `v0.01-pre-alpha` (7cc8dd8) is on the private GitHub repository (pushed with approval).

| asked | done | where |
|---|---|---|
| Copy / Repeat on hovered replies | hover row; Repeat restarts the speech of that message from the start | `ui/chat_page.py`, `voice/director.py::replay` |
| Chat bubbles clipped when narrow | bubbles sized from the transcript viewport; minimum window 960 × 620 | `ui/chat_page.py`, `ui/main_window.py` |
| Thin iris rays | 3 px strokes, spacing ∝ stroke width, scales with size | `ui/eye/geometry.py`, `renderer.py`, `tuning.py` |
| Rifling coupled to the aperture; iris opacity vs contraction | twist and shell alpha follow `aperture_contraction` | `ui/eye/renderer.py` |
| Organic eye; idle not static; off without a model | `gaze.py` (fixations, saccades, microsaccades, pursuit, drift, hippus); off state | `ui/eye/gaze.py`, `choreography.py`, `ui/activity.py` |
| Click feedback | the eye follows a click after ~200 ms; hold contracts, release relaxes; not in red | `ui/stage.py`, `choreography.py::on_pointer` |
| Spacing, radii, Download button, scrollbars, wheel, spin arrows, checkboxes | larger radii/padding, padded table buttons, pill scrollbars 50 %→100 %, wheel guard, minimal arrows, check mark | `ui/theme.py`, `ui/polish.py`, `ui/models_page.py` |
| "Speaking" stuck | playback finishes when the device clock stalls short of the end | `voice/playback.py` |
| Visual engine "flowcharts without purpose" (asked for examples) | a real 4-panel example gallery; the model may not promise other visuals | `visual/gallery.py`, `planner.py` |
| 3 recommended local models, re-evaluated | Hub query (popular + trending GGUF chat models), ranked for VRAM/RAM, one per family, concrete file; re-checked on hardware change or after 7 days; no built-in fallback | `models/recommend.py`, `recommender.py`, `hub_cli.py recommend`, Models page |
| Notifications button | bell + panel: model, downloads, network (OS reachability, no probing), voice, browser tasks, chat errors, recommendations | `core/notices.py`, `ui/chrome.py`, `services.py` |
| Project folders | projects with instructions; new chats stay in the project; move; delete keeps chats | `core/projects.py`, `chat.py`, History menu |
| Local models search the internet | opt-in (Off / globe per message / auto); Wikipedia API or a SearXNG instance; model may ask `[search: …]` once; results untrusted, sources listed, private addresses never fetched | `core/websearch.py`, `chat.py`, Settings → Web search |
| Password-protected personal data | Vault page: AES-256-GCM + scrypt, temporary password `BebamAgua` until changed, throttling, auto-lock, local models only when allowed | `core/vault.py`, `ui/vault_page.py` |
| Log of mistakes and successes | `docs/LESSONS.md` | |

Also found and fixed while checking:
* Models page crashed when showing a repository's files (missing import in the earlier spacing fix).
* Composer placeholder clipped by the larger global input padding.
* The stage kept ticking while hidden (another page, minimized): now it stops; this and an idempotent
  `theme.apply` brought the test suite from 17 min back to under 3 min.
* Decision server: refused requests with a body reset the connection on Windows (drained now).
* Charts: labels laid out for the measured width (flat / two lines / rotated + truncated), headroom
  for value labels, negative bars labelled below, room for line end labels, short polar/radar/pie
  labels, outer bounds include axis names (ECharts 6 `outerBoundsContain`).

Dependencies: `cryptography==51.0.1` (+ `cffi==2.1.1`, `pycparser==3.12`) installed into `.venv` only
and pinned in `requirements/app.txt`. No model downloads this step.

Evidence:
* `pytest tests`: **760 passed in 225 s** (offscreen Qt), including the new suites `test_notices` (5),
  `test_projects` (5), `test_vault` (6), `test_vault_ui` (3), `test_recommend` (6), `test_websearch` (11)
  and regressions for the Models-page crash and the hidden-stage ticking (both fail without their fix).
* Chart label stress harness (scratch, 474 drawings at full / narrow / board sizes): 353 clean before,
  **410 clean after**, 0 render failures; the remaining flags are intended truncations ("…") and
  bounding-box overlap reports of rotated labels. Radar: no clipping or overlap left.
* Real (not mocked): `hub_cli recommend` against the Hugging Face Hub found 169 candidates and picked
  3 GGUF files that fit an RTX 5060 Ti 16 GB / 32 GB RAM; a real Wikipedia search returned results with
  the extract read. No model inference was run for web search or the vault prompt (user-triggered).
* Offscreen screenshots at 960×620, 1300×820, 1400×860: vault (locked/open), models strip, settings,
  chat with sources and the globe button, notifications panel.

## Checkpoint 2026-12-16: visual engine v2 (many visual types, tolerant reading, tested on 4 local models)

**Status: completed locally; API acceptance and the real-window checks pending (user).**
Branch `visual-answers`, local commit, not pushed.

Reported by the user: the window lost its frame (white border, broken resize) after the first
diagram; 3D visuals failed; wanted many more visual types chosen by context, boards, robustness
against imperfect model output.

| change | where |
|---|---|
| Window: composition anchor before `show()` + frame re-installed on `WinIdChange` (the web view recreated the native window) | `ui/winframe.py`, `ui/main_window.py` |
| 3D "failure": the prompt said the model cannot draw, so it refused; now it answers in words and never says it cannot show something | `core/identity.py` |
| Spec v2: 13 kinds (graph, chart, orbit, plot ×28 chart types, globe, map, scene, sim ×7, stats, timeline, compare, proportion, board) with per-kind semantic checks | `visual/spec.py`, `visual.schema.json` |
| New page from Arnold's own source; pinned, sha512-checked libraries: ECharts 6.1.0, Cytoscape 3.35.1, three r187, d3 7.9.2, topojson-client 3.1.0, world-atlas 2.0.2; CSP with one hash per script | `visual/web/`, `scripts/fetch_visual_libs.py`, `scripts/build_visual_stage.py` |
| Type choice: cue words (EN/PT) + single-fact gate; model-free templates (globe/map, solar system, 118 atoms, shapes, 7 sims, function plots via a safe expression compiler); otherwise a small *decide* request + one narrow-schema request per panel | `visual/choose.py`, `planner.py`, `templates.py`, `geo.py`, `catalog.py`, `composer.py` |
| Tolerant reading (never evaluated): think blocks, fences, comments, quotes, unquoted keys, missing commas, Python literals, truncation; numbers in many formats; fuzzy type/field names | `visual/lenient.py`, `visual/normalize.py` |
| The data corrects the chart (pie → donut/treemap/bar, line over unordered → bars, 2 points → dumbbell, % → gauge, ...); different measures never share an axis (one panel each) | `choose.refine_plot`, `choose.split_scales` |
| Guards found with real models: format example copied as the answer; header row read as data; categories repeating series names; straight-line made-up series; charts for nothing measurable (dates and chemical formulas are not figures); `0,0` placeholder markers; markers named after a highlighted country | `catalog.copies_example`, `choose.drop_headers/mixed_up/synthetic/quantitative`, `normalize.normalize_geo` |
| Auto mode is the default (moved once from "request"); uncertain cases let the model decide | `core/config.py`, `chat.py`, `ui/settings_page.py` |
| Fixes: user list losing its last value before a closing sentence; "(1200 value)" summaries; `--visual-demo` takes any fixture name | `visual/data.py`, `app.py` |

Evidence:
* Tests: **615 passed** (full suite, 4 min 36 s). `test_visual_engine.py` (new): lenient
  cases, number formats, messy replies for ~30 types, no-invention checks, a 42-question type-choice
  corpus, atoms, safe math, real-model slips, a 600-case fuzz. `test_visual_host.py`: every one of
  48 fixtures renders in the real page and Python and the page agree on every item id.
* Real local models, `scripts\visual_acceptance.py --mode auto --suite v2` (15 scenarios: Italy globe,
  solar system, double slit, carbon atom, function plot, Lamborghini price and arithmetic (no
  visual), user pie then bars (0 requests), binary search, productivity vs wages, Brazil vs Mexico,
  coffee processing, Roman Empire, photosynthesis), RTX 5060 Ti:

  | model (GGUF, local) | checks | visual chosen as expected | notes |
  |---|---|---|---|
  | Qwen3-4B-Instruct-2507 Q4_K_M | 45/45 | 14/15 | photosynthesis: answer too short for a visual pass |
  | Qwen2-7B-Instruct Q3_K_M | 46/46 | 15/15 | Roman Empire board added an opinion "score" bar chart (labelled approximate) |
  | Llama-3.2-3B-Instruct Q4_K_M (new download) | 46/46 | 15/15 | |
  | Qwen2.5-1.5B-Instruct Q4_K_M (new download) | 44/44 | 13/15 | Roman Empire, photosynthesis: the model decided no visual |

  Templates (globe, solar system, double slit, atom, function), the gate (price, arithmetic: no
  visual) and the user's own values (exact pie, then bars with 0 requests) were identical on all
  four. Model-made content was structurally valid everywhere after the guards; its *figures*
  are only as good as the model (e.g. GDP off by 10× on two models), which is why they carry
  "Approximate figures from the model's knowledge; not verified". Visual pass: 1–3 extra requests,
  2–6 s on this GPU (up to 17 s for a 7B board). Reports and screenshots:
  `benchmarks/runs/visual/<model>/` (not in Git).
* Downloads this step (pinned, SHA-256 verified, HF cache): Llama-3.2-3B-Instruct-Q4_K_M
  (bartowski, rev 5ab33fa, 2.02 GB) and qwen2.5-1.5b-instruct-q4_k_m (Qwen, rev 91cad51, 1.12 GB);
  with the voice models, ~4.0 GB of the 5 GiB budget. npm library tarballs: ~10 MB.
* Not done: a real API run (billed, no key); the real window after the frame fix (offscreen
  tests cannot show the native frame).

Manual checks for the user:
1. Start Arnold, ask "Where is Italy?" and resize/move the window (not maximized): no white
   border, resizing works.
2. Ask "How did worker productivity and wages change since the 70s?" and "Compare the population
   and GDP of Brazil and Mexico": a line chart; a board with one bar chart per measure and a map.
3. Make the window narrow and wide with a board on screen: pages ↔ side by side ↔ grid.
4. Optionally an API profile: `scripts\visual_acceptance.py --suite v2 --mode auto --api-base … --api-model …` (billed).


## Checkpoint 2026-12-15 (evening, follow-up): diagrams with a real model, any model

**Status: completed for the local model; API acceptance pending (user-triggered, billed).**
Reported: with Qwen3-4B-Instruct-2507-Q4_K_M, "hi Arnold, explane me how you work" drew nothing and
the chat showed an invented "[Screen shows a simple diagram: …]" line.

Causes: (1) in the default "On request" mode a process question was not a visual request, so no
diagram pass ran; (2) the old system prompt said "your screen can show interactive visuals" and
that bracketed notes describe the screen, which a small model imitated; (3) in the first live
re-run the model also echoed the app's own note into its reply.

| change | where |
|---|---|
| Prompt: always "words only, never describe an image you imagine"; visuals known only from app notes | `core/identity.py` |
| Process questions ("how does X work", "explain how you work", "walk me through", "como funciona") draw a diagram in request and auto modes, local or API | `visual/intent.py`, `visual/planner.py` |
| Imaginary-screen claims and echoed `[Screen note: …]` blocks masked (same length) in view, voice, history replay and composer input | `visual/claims.py` (new), `ui/chat_page.py`, `voice/segmenter.py`, `core/conversations.py`, `visual/composer.py`, `chat.py` |
| Model-independent graph parsing: `<think>`, fences, prose, aliases, edge pairs, unique ids, word-boundary clipping; plain retry also on protocol/server errors; 3000 tokens | `visual/composer.py` |
| A diagram that could not be drawn is always explained (notice) | `chat.py` |
| Settings wording: process questions; an extra request on API too (billed) | `ui/settings_page.py` |
| Teardown: no callback on a deleted QProcess | `models/runtime.py` |

Evidence:
* Real local model (`scripts\visual_acceptance.py`, RTX 5060 Ti, 37/37 layers): **13/13 checks**;
  the reported question drew a 4-node diagram (2 requests, answer 0.58 s, total 3.3 s), no claim
  shown; the follow-up on a selected node, the exact chart, bars with 0 requests, the orbit keeping
  gravity 1.3 and the explicit diagram all passed. Report and screenshots in
  `benchmarks/runs/visual/` (not in Git).
* API: fixtures only (an API profile whose server rejects `response_format` and answers with
  fenced alias JSON is drawn). Not run against a real provider: no key, and it is billed.
* Tests: 469 passed. `test_persona_greeting` now checks the visual-mode sentence instead of the
  word "diagram" (the words-only rule mentions diagrams) and also asserts the words-only rule.

To check an API yourself (billed, key kept for this run only):
`$env:ARNOLD_TEST_API_KEY="…"; .venv\Scripts\python.exe -I scripts\visual_acceptance.py --api-base <url> --api-model <model>`

## Checkpoint 2026-12-15 (late night): visual answers (Visualization Kit)

**Status: fixture-complete, real-model acceptance pending** (branch `visual-answers`, local, on top
of `ui-redesign`). Instructions: `Visualization Kit/CLAUDE_START.md` (not in Git). The kit held only
that file and the preview bundle `Arnold_Visuals.html`; the README, STYLE.md, host adapters,
schema file, screenshots, tests and lockfile it mentions were not in the folder, so Arnold's host,
schema file, validator and tests were written here from the bundle's own API and embedded schema.

| area | state |
|---|---|
| Built page (ECharts SVG, Cytoscape, Three + Canvas 2D fallback, ajv), offline, pinned, notices | completed; `scripts/build_visual_stage.py`; renders on the real platform (WebGL) and offscreen (fallback) |
| Isolated host (own profile, one allowed URL, no navigation/windows/downloads/permissions/audio, CSP, revision-checked narrow channel) | completed; 9 real-WebEngine tests incl. forged events, blocked fetch/file/navigation, crash recovery |
| v1 schema + `checked_proposal` (unknown keys, ids, edges, numbers, markup, URLs, size) | completed |
| Planner: graph / line / bars / orbit selection, Off / On request / Auto, EN + PT | completed with fixtures |
| Charts from the user's numbers only (units, illustrative only on request, > 120 refused) | completed; "A 84, B 91, C 126, D 145" in seconds checked end to end |
| Graph structured pass (json_schema branch, plain retry, one repair, notice) | completed against the scripted fake server; **no live model run** |
| Local edits with zero inference (as bars, speed/gravity with "keep") | completed |
| Follow-ups with a fresh snapshot, focus of the asked item, voice-timed highlights | completed with fixtures and a stub director; **not heard with real speech yet** |
| Stage hand-off (rendered-gated, reversible, one light, reduced motion), chip reopen, restart reopen | completed; contact sheet on the real platform |
| Tests | 462 passed (`test_visual_spec` 13, `test_visual_chat` 9, `test_visual_ui` 14, `test_visual_host` 9) |

Also fixed while checking the rendered result: the chat bubble crashed on every assistant message
(`drawing` used before it was set) and the "Show visual" chip was never shown; both were hidden
because exceptions inside Qt callbacks did not fail tests; `tests/conftest.py` now fails them.
A reversed hand-off overshot by up to +0.28 (`graphic.reverse_carry`); WebEngine crashed at exit
(objects left to interpreter shutdown; now deleted in order); the orbit canvas showed a faint seam.
Removed tests: two painter-renderer tests (`ui/graphic.py` was retired), replaced by legacy-diagram
conversion and page-failure tests.

Measured (real platform, fixtures): first visual ~0.6 s with a one-time ~0.35 s interface pause
(WebEngine start); then 30–70 ms per visual, no stall above 23 ms; memory flat after warm-up over
150 switches (`docs/UI.md`). No download in this pass.

Manual checks (you, at the machine, with a model loaded):
1. "Show me how voice input becomes an answer." → a diagram after the answer; select a node, ask
   "What happens at this step?" (the answer should be about that node and highlight it).
2. "Plot these render times in seconds. A 84, B 91, C 126, D 145." → check values/units, then
   "as bars".
3. "Show me an orbit." → sliders, then "keep gravity the same and change speed to 1.15".
4. With voice on: a reply about the visual should highlight items as they are spoken.
5. `main.py --visual-demo orbit` for a quick look without a model.

## Checkpoint 2026-12-15 (night): UI/UX redesign + voice

**Status: acceptance pending** (branch `ui-redesign`, local, on top of `core-memory`). Spec:
`UI Kit/ARNOLD_UI.md` (not in Git). Guide: `docs/UI.md`.

| area | state |
|---|---|
| Motion system (one clock, retargetable springs, frame-rate independent, reduced motion) | completed; exact-value tests at 30/60/120/144 Hz and after stalls |
| Eye (hollow → ready → red thinking, focus, glances, phases, voice light, idle) | completed; contact sheet rendered at exact timestamps |
| Diagram hand-off (eye fades, light to the corner, never two lights, reversible) | completed |
| Home: stage + chat split (one spring width, divider, keyboard, compact mode) | completed |
| Frameless window with native resize/caption/maximise | completed on the real Windows frame; snap flyout not supported, Win+Z / edge snapping not checked |
| Memory and Logs pages, Voice & appearance settings | completed |
| Personality (TARS-like default persona, short replies unless asked), autoload, greeting on open | completed with fixtures; **real-model greeting not run** |
| Voice: faster-whisper small + Kokoro-82M in `runtimes/venv-voice`, text 50 % → 100 % with the heard audio, light from real amplitude | runtime installed and models verified; recognition measured ~2.9 s; **spoken reply in the GUI with real models not run** |
| Tests | 417 passed (see the final run below) |

Downloads in this pass: ~120 MB of Python packages (venv-voice) + ~785 MB of pinned voice models.
Licence note: the voice runtime pulls in GPL-3.0+ phonemizer/espeak-ng, isolated in its own process
(`docs/UPSTREAMS.md`).

Manual checks (you, at the machine):
1. `main.py`: Arnold autoloads your last model and greets; the eye goes hollow → white → red → white.
2. Settings → Voice & appearance → Start voice; ask something by voice (Ctrl+Space) and listen:
   the text should brighten with the speech and the light follow the voice. If the light leads the
   sound, raise `voice.output_latency_ms` in `ui_tuning.json`.
3. Window: drag to screen edges, Win+Z, maximise/restore, high-DPI monitor if you have one.
4. `scripts\gui_acceptance.py main` then `reopen` (updated for autoload).

## Checkpoint 2026-12-15 (later): roadmap Step 1, memory store

**Status: completed** (branch `core-memory`, local, on top of `phase1-recovery`). Roadmap: plan file
"Arnold: from Phase 1 to the core" (steps 0–7); Step 0 (your Phase 1 manual checks) is still open.

- New `src/arnold/core/memory.py`: `.Brain/arnold.db` (SQLite, WAL, schema v1). It holds:
  - `events`: append-only, enforced by a trigger;
  - `memories`: with status, sensitivity, origin and superseding, linked to their source events
    through `memory_sources`;
  - FTS5 indexes on both, with input sanitised so typed text can't act as search syntax.
- Wiring:
  - `ChatSession` records each message when it reaches a final state, including the model that
    answered and whether the reply was stopped or unsent.
  - `Services` records tasks when created and when final, and imports existing conversations and
    tasks once at start.
  - Deleting a conversation forgets its events and any memory derived only from them.
  - Diagnostics shows the memory statistics.
- Fix: a background result arriving after shutdown no longer prints a traceback (`core/background.py`).
- Deliberately deferred: the `claims` table (Step 5) and any use of memory in prompts (Step 2).
- Tests: 322 passed (17 new in `tests/test_memory.py`). Real-model GUI acceptance 22/22 + 7/7. The
  resulting database contains the real session: two models across a swap, a stopped reply, a browser
  task and its result, and a turn after an offline restart.
- Manual check: none beyond Step 0.

## Checkpoint 2026-12-15: Phase 1 recovery pass

**Status: acceptance pending.** Code is implemented and verified by automated tests, a scripted
GUI acceptance with real models, and a real browser benchmark. A few checks need you at the
machine (see `docs/PHASE1_ACCEPTANCE.md` §5).

Branch `phase1-recovery` (local only, not pushed). `main` still holds the baseline snapshot
`0a2c07b` exactly as found.

| area | state |
|---|---|
| Local models (discover → download → register → load → chat → stop → switch → offline reopen) | completed; real GUI acceptance passed |
| API chat (one pipeline, no silent fallback, keys in Windows Credential Manager) | acceptance pending: tested against a local OpenAI-compatible fake only (no paid calls) |
| Browser tasks (isolated profile, typed actions, policy, approvals, budgets) | completed on the local fixture site; public sites not automated |
| Laya System 1 (pinned checkpoint, Start/Stop/Test, typed decision API) | completed |
| Hybrid routing + benchmark | completed: hybrid 21/21 vs reasoning-only 18/21, 78% fewer System 2 calls (measured) |
| Shared context (.Brain identity, history across model swaps, Chat ↔ Browser tasks) | completed |
| UI + Settings (Chat, Models, Browser, Settings; one config store) | completed; inspected offscreen at three sizes |
| Tests | 305 passed |
| Runtimes setup (`scripts/setup_runtimes.py`, pinned `requirements/`) | `--browser` re-verified fresh; `--llama`/`--laya` not re-run (large downloads) |

Next steps (Phase 1 manual checks, not Phase 2 work):
1. Run Arnold (`.venv\Scripts\python.exe main.py`) and check a visible browser session, a real API
   profile, and a remembered key across a restart.
2. Merge `phase1-recovery` into `main` when satisfied.

History: the pre-recovery status file is `docs/history/STATUS_pre-recovery.md`.
