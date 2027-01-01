## Arnold Development Guidelines

### Core Principles
- Preserve the existing dark UI, Model Library, API chat, and B1–B2.
- Implement only the current requested step. No unrelated refactoring.
- Inspect existing code before editing; reuse working components.
- A reported passing suite does not replace end-to-end verification.
- Never remove, skip, or weaken a failing test to claim success.
- No global upgrades, OmniRoute/OpenCode changes, or unrelated upgrades.
- Keep credentials out of source, logs, and ordinary settings.
- Automated tests use fixtures; real weights/inference require explicit user-triggered operation.

### Step Completion Checklist
Each step must end with:
1. Changed files listed
2. Actual tests run (not just assertions)
3. Remaining manual checks identified
4. Status checkpoint updated in docs/STATUS.md
5. Version bumped in `src/arnold/core/about.py` (`VERSION`, `RELEASED`, a new `CHANGELOG` entry at the top),
   and its milestones, abilities (`CAN`) and limits (`CANNOT`) moved if they changed: this is what Arnold
   knows about itself in every chat (and the number shown on the rail). `tests/test_about.py` checks it.
   Each version gets a short name in `src/arnold/record/titles.py` and one letter per note in `src/arnold/record/sections.py` (its section); an important change also its entry in Arnold's own record (`src/arnold/record/`: a decision with its
   reason and cost, a part, a chapter; what no longer holds is corrected). `tests/test_record.py` checks that every
   diagram is valid, every file named exists, every link leads somewhere and nothing personal about the owner is in it.
6. **THE RULE: no version without its entry in Arnold Updates.** At the end of every new version, write with the skill
   `version-report` (`.claude/skills/version-report/SKILL.md`) all of: the release notes (every change, item 5), a short
   summary, an explanation in depth, three or more interactive visuals of its own for the visual engine (the first a walk through
   how it works), and its sentence in the newest chapter of the story (`src/arnold/record/story.py`; a new subject gets a new chapter).
   `src/arnold/record/complete.py` is the rule in code. `tests/test_reports.py` asks it for every version, and a hook
   (`.claude/settings.json`, `scripts/check_version_entry.py`) holds back `git commit` until it finds nothing missing. Never go round it.
   **Permanent (owner, 2027-01-01): Claude draws the visuals and writes the report of every update, each time, without being asked.** Arnold
   explains its own state from there: `src/arnold/record/desk.py` is the one way in for the core and both models (what is new, where it
   stands, what comes next). So also look at `SOON` in `src/arnold/record/ahead.py` with every version and set `SOON_FOR`.
7. Then stop - wait for next instruction

### Task Status Labels
- **completed**: Fully working, verified end-to-end
- **acceptance pending**: Code implemented but requires manual user verification
- **blocked**: Waiting on external dependency or decision

### Testing Rules
- Always run the full test suite before marking complete
- If tests pass but UI behavior is wrong, investigate and fix
- Never assume test coverage == functional verification

### Rules the tests hold since 0.100
- No bare `QLabel(` in `ui/` (`widgets.text_label`) and no bare `QNetworkRequest(` outside `core/net.py`; no text of others in a tooltip without `widgets.as_text`.
- No function twice and none that nobody calls: `scripts/find_duplicates.py`. A new way in from outside gets its attacks in `tests/test_attacks.py`.

### Project Map (since the Phase 1 recovery, 2026-12-15)
- Entry: `main.py` -> `src/arnold/app.py`; composition root `src/arnold/services.py`.
- Packages: `core/` (config, credentials, .Brain, stores, child processes), `llm/` (endpoints, client),
  `models/` (HF helper, downloads, registry, llama-server runtime), `browser/` (policy, controller,
  `worker/` running in `runtimes/venv-browser`), `decision/` (Laya server in `runtimes/venv-laya`),
  `voice/` (speech worker in `runtimes/venv-voice`, segmenter, playback clock, `SpeechDirector`),
  `visual/` (visual answers: schema + validator `spec.py`, intent, `choose.py` + `fit.py` (type choice), `chem.py` (molecules),
  `planner.py`, `catalog.py` (narrow per-type requests), `lenient.py` (tolerant JSON), `normalize.py`,
  `templates.py` (model-free visuals), `geo.py`, `composer.py`; since 0.59 `lab_catalog.py` + `labs.py` (the live
  labs), `kinds.py` / `kind_catalog.py` / `kind_normalize.py` / `builders.py` (the eight newer kinds), `expr.py` +
  `logic_expr.py` (formulas), `records.py` (several visuals in one reply); page source in `visual/web/` (one file
  per kind, `labs_*.js` for the labs' engines), built page in `visual/assets/`),
  `ui/` (since the redesign: `motion.py`, `tuning.py`, `eye/` (`gaze.py`: organic gaze), `stage.py`,
  `layout_host.py`, `activity.py`, `chrome.py` (header, bell + notifications panel), `polish.py`
  (scrollbar style, wheel guard), `winframe.py`, `visual_host.py`, `visual_controller.py`, pages incl.
  `vault_page.py`).
- Since 0.01 pre-alpha: `core/notices.py` (notifications, OS reachability), `core/projects.py`
  (conversation folders), `core/vault.py` (encrypted personal details), `core/websearch.py`
  (opt-in search: Wikipedia API / SearXNG), `models/recommend.py` + `recommender.py` (3 models for
  this hardware), `visual/gallery.py` ("what can you draw"). Mistakes and lessons: `docs/LESSONS.md`.
- Since 0.05: `models/fit.py` (one hardware-fit verdict per model: 5 tiers, VRAM/RAM split, labelled
  speed estimate, categories, abliterated pairing; use it everywhere a model's fit is shown),
  `models/bench.py` (the user-triggered 12-question quick check), `core/debuglog.py` (chat debug copy),
  `ui/overview_page.py` (subsystem map), `ui/kit.py` (drawer, pills, animated bars, stagger: the motion
  standard), `ui/model_library.py` (My models), `ui/model_deck.py` (its cards), `ui/toast.py` and notice targets
  (`core/notices.TARGETS`: a problem links to the setting that fixes it), `ui/floating_chat.py`.
- Since 0.06: `ui/model_detail.py` (`model_view` for any model, `ModelTile`, the More info page; replaces
  the 0.05 drawer), `ui/model_showcase.py` + `models/showcase.py` + `hub_cli showcase` +
  `recommender.Showcase` (Recommended for this PC by category; strengths/pros/cons only from Hub
  metadata), `ui/brands.py` + `ui/assets/brands/` (monochrome maker logos, Lobe Icons MIT, see its
  `NOTICE.txt`; never draw a logo by hand), `kit.FilterPopover`/`FilterChips`/`matches`/`FrostedDrawer`,
  `chrome.WebSearchSwitch` + `services.web_search` (session-only, off at every start; `chat._search_mode`
  combines it with the setting; `websearch.needs_web` decides when to offer "Enable Web Search").
- Since 0.07: `core/learn.py` (memories and standing rules learned from the user's own words, origin
  `auto`, reviewable and forgettable on the Memory page; `memory.auto`), `visual/images.py` (web
  pictures from Wikimedia and user-configured stable-diffusion.cpp generation; the `image` visual kind
  carries only content refs, the bytes go through `VisualHost._send_images`), `ui/eye_mini.py` (the
  header mark and the chat bubble paint the stage's own eye pose), `ui/browser_live.py` + the worker's
  `live` frames (CDP screenshots with link and target boxes), `websearch` providers (`web` =
  DuckDuckGo Lite, falls back to Wikipedia) and `sanitize`, `kit.DISCOVER_GROUPS` (Voice Engine,
  System 1 and Chat-models-only filters), `voice/install.py` (download a voice model from its page and
  use it), `notices.FINDS` (a notice that opens Discover on a model type).
- Since 0.66: `maths/` (formulas without Qt: `find.py` what is one, `tex.py` reader, `speech.py` words in
  EN/PT, `plain.py` one line; KaTeX letters in `maths/fonts/`), `ui/formula.py` (draws them),
  `ui/blocks.py` (a reply as text, equations, tables, code: `prose.py`, `wide.py`, `codetext.py`).
  A formula, a table or a listing reaches the chat only through `blocks.BlockView`; model text is
  painted as letters, never handed to Qt as HTML.
- Since 0.72: `knowledge/` (the vault of Markdown notes beside Obsidian: paths, reading, recall, the keeper that decides what is
  written back), `ui/knowledge_page.py`; `visual/best.py` + `visual/charts.py` (which of the 80 chart types suits the data).
- Since 0.75: `ui/model_bubble.py` + `models/names.py` (the model in the header, short names), `core/effort.py` (the thinking knob),
  `ui/monitor_panel.py` (floats, or is docked: the pages stand on `MainWindow.desk`), `ui/model_deck.py` (cards as grid, carousel, hero
  or list, painted by one widget), `visual/library.py` + `library.json` + `ui/library_page.py` (an example of everything Arnold draws).
- Since 0.78: `core/performance.py` (pure: score, expectation, causes, log, words) and `core/selfwatch.py` (`SelfWatch` measures each
  local reply, `SelfTest` runs the tests), shown by `ui/replies.py`. Since 0.79 `core/placer.py` (the big model goes back to the card by itself). Since 0.81 `llm/ahead.py` (the big model reads while the small one guesses).
- Since 0.82: `knowledge/scribe.py` ("note this": a note made from the conversation, on order only). Since 0.83 `ui/palette.py` (the one
  rule for colours that tell groups and kinds apart), `ui/knowledge_graph.py` (the map beside the note), `ui/map_look.py` (its appearance).
- Since 0.101: `turn_prompt.py` (what a model is told in a turn: `system`, `beside`; taken out of `chat.py`). `Conversation.private` is a chat off the record:
  whatever writes into `.Brain` or makes something of a chat must look at it first (`tests/test_off_record.py`).
- Since 0.118: `record/desk.py` (a question for Arnold's own state is answered from Arnold Updates, without a model). A missed wording goes into `tests/test_desk.py`, and a sentence that is **not** such a question
  into its counter-examples, before a pattern is changed. Text in the window takes its colour from `ui/theme.py`; pure white is for a page's name only. `memory:m12` is a link from Arnold's notes into the memory.
- Since 0.116: `core/slots.py` (facts with one answer, and what the owner takes back), `knowledge/own.py` (the memory as notes in the vault's folder
  `Arnold`, kept in step both ways), `knowledge/mend.py` (lines in the owner's notes that still say what was corrected). **Arnold writes by itself only in
  that folder; anything in the owner's own notes, and any new note of theirs, waits for a yes.** `Note.kept` tells those notes: recall, review and the gate leave them out.
- Since 0.102: `past/` (what was said in earlier chats: `search.py` decides whether a message asks for it and finds it, `turn.look` is the one entry the chat calls).
  An online model gets none of it unless `memory.past_api` is on, nor a reply that was made with it (`Conversation.context_messages(without_past=True)`).
- Since 0.103: `core/evidence.py` (how each local reply came about, kept in `<data>/evidence` for finding faults; read it with `scripts/read_evidence.py`).
  No page and no model may read it. A new kind of request says what it is for (`client.send(..., what=)`); a new rule that answers a message emits `chat.decided`.
  What stands in it is private: never into code, tests, documents or commits.
- Since 0.104: `core/meant.py` (told, asked or ordered?). A new rule that acts on words of a message reads `meant.asked_for(text)`, not the whole message, or a remark sets it off.
  `scripts/memory_trial.py` asks the real models about an invented person (user-triggered, own folder); add a scenario there for every fault of this kind.
- Since 0.107: what is laid beside a message though nobody asked goes through `past/turn._by_itself` and carries `unasked` in its reference. A new source of that kind needs both signs, the once-in-a-chat rule and `left_out`,
  and is measured with `scripts/memory_trial.py --by-itself`. The diary is never a source for facts. Never keep a SQLite database that is in use inside a synced folder.
- Since 0.109: `core/orders.py` says whether a note or a drawing is ordered. Do not lengthen the lists of words for a wording that was missed: see whether `doubtful` lets it through and what the model says
  (`scripts/orders_trial.py`, a minute with the real model). A sentence that was looked at goes from `FRESH` to `SEEN`; judge by a new set. A new act that a message may order gets a label there, and a button for the doubtful case.
- Since 0.108: `learn.relevant_facts` is the only rule for which learned facts a message gets. Whatever changes it, or what is laid beside a message, is measured with `scripts/memory_scale.py` (20, 100 and 400 facts;
  a minute, no big model); judge a change by the sets it was not tuned on (`--set fresh`), and write a new set when one was looked at.
- Since 0.114: a limit for "near enough" in `past/meaning.py` holds for EmbeddingGemma 2; every other search model goes through `measure` and `on_scale`. Judge one with `scripts/meaning_trial.py <file>` (invented words, seconds).
  A server on the processor is started with `cpu_only=True`, which also hides the graphics card from it.
- Since 0.113: `visual/sources.py` is the only way to a picture outside Wikipedia. A new place gets its own hosts, names author and licence, and its attacks in `tests/test_attacks.py`. What a stranger wrote (a title) never
  goes into a note for a model.
- Since 0.112: a wish for a picture is read in `visual/photos.py` only. A sentence that is no order goes into `tests/test_show_me.py` or `test_photo_requests.py` before the pattern is changed. Try Wikipedia by hand slowly
  (one look every few seconds): it answers 429 for minutes after a burst.
- Since 0.111: a question for what is new is answered by `record/news.py` without a model. A new plain word goes into `_PLAIN`, and a sentence with another matter into `NEITHER` of `tests/test_news.py`.
  When an ability arrives, look for the lines that deny it: `about.CANNOT`, `CANNOT_SHORT`, `speak._TOUR`, `core/abilities.py`.
- Since 0.110: how the memory holds over time is measured with `scripts/memory_months.py` (real models, user-triggered, some ten minutes a life). The lives in `scripts/memory_lives.py` are known by now:
  for a number to trust, write a new one, run it once, and only then mend. Read the replies as well, the judge is kind. Compare facts with `memory.holds_now`, never with the text that has "(Before: ...)" in it.
- Since 0.106: `past/keeper.py` (goes over finished chats while nobody is there). Its answer is material: whatever new it may bring gets its check in `keeper.check` and an attack in `tests/test_keeper.py`.
  What counts as said by the owner is decided in one place, `learn._own_words`. A request that reads another chat than the open one says whose it is (`evidence._whose`).
- Since 0.105: `past/meaning.py` (search by meaning; a third llama-server, processor only). Ask it through `about` (bars, nothing for a remark) or `near`; it may be missing or late, so words must be
  enough. A new kind of text it keeps needs a trigger that deletes its numbers. A request field that only the real server judges goes into `tests/helpers.refused`, and after a change of one the trial runs again.
- Since 0.88: `llm/answer_now.py` (begins the reply for a model whose thinking llama.cpp cannot end; used by `ChatSession._begins`, trial in
  `scripts/answer_now_trial.py`; since 0.89 also for what `thinking.at_once` calls easy). `/v1/...control` answers "success" for such a model and does nothing.
- Since 0.87: `core/abilities.py` (what Arnold can and cannot do, one line each with its state now; a new ability or switch needs its line here
  and in `about.CAN` / `CANNOT`).
- Since 0.86: `core/clock.py` also says how long it has been (`pause`, `gap_answer`, `dated`).
- Since 0.85: `llm/remote.py` (API models: room for thinking, the provider's word for the thinking knob, waiting when it is busy; pure).
- Since 0.84: `record/sections.py` (every change belongs to a section), `docs/ROADMAP.md` (stages A to G up to 1.0).
- What to work on next: `docs/PRIORITIES.md`, ordered by what goes wrong in real conversations. The skill `recurring-limits` keeps it
  and runs at the start of every Claude session.
- Architecture and rules of each layer: `docs/ARCHITECTURE.md`. Interface, shortcuts and tunables:
  `docs/UI.md` (design spec: `UI Kit/ARNOLD_UI.md`, not in Git). Third-party pins: `docs/UPSTREAMS.md`.

### Commands
- Run: `.venv\Scripts\python.exe main.py`
- Tests (fixtures and fakes only, plus the real-browser fixture test when installed):
  `.venv\Scripts\python.exe scripts\run_tests.py [test_eye ...]` (all of them in about a minute, 16 processes; logs in
  `%TEMP%\arnold-tests`), or in one process `.venv\Scripts\python.exe -m pytest tests -q`
- `scripts\recent_limits.py [--read | --reviewed]` (counts of what went wrong in the latest conversations; reads only, writes nothing
  about them), `scripts\build_visual_library.py` (after a new visual type: it needs a shelf and an example)
- User-triggered, real models: `scripts\benchmark_browser.py`, `scripts\gui_acceptance.py`,
  `scripts\visual_acceptance.py` (`--api-base/--api-model` with `ARNOLD_TEST_API_KEY` is billed),
  `scripts\visual_diagnose.py <gguf fragment> <out.jsonl> @scripts\visual_prompts.txt` (one JSON line
  per prompt: plan, requests, answer, spec) and `scripts\visual_shots.py` (screenshots of those specs)
- Runtimes: `scripts\setup_runtimes.py --check | --llama | --browser | --laya | --voice` (pinned, digest-checked)
- UI: `main.py --visual-demo <fixture>` (developer-only: any `tests/fixtures/visual/*.json` name, e.g.
  `globe`, `plot_line`, `sim_double_slit`, `board`; `--ui-demo` = graph);
  `scripts\ui_snapshots.py <out>` (offscreen states + motion contact sheets, temporary data dir;
  `QT_QPA_PLATFORM=windows` for the real GPU path)
- Visual page: `scripts\fetch_visual_libs.py` (once; pinned npm tarballs, sha512-checked) then
  `scripts\build_visual_stage.py` (from `visual/web/`; never edit `visual/assets/stage.html` by hand);
  `scripts\visual_smoke.py [--gpu] [--shots <dir>] [names]` renders every fixture (`labs`, `presets`,
  `lab:<id>[:<preset>]` for the labs); real models:
  `scripts\visual_acceptance.py --mode auto --suite v2 [--model <gguf fragment>]`

### Invariants (do not break)
- No silent fallback: a local conversation or browser task never goes to an API instead.
- Page content goes to a remote API only with `browser.allow_remote_page_content`.
- Browser actions are typed tools only; no model-generated code is executed; policy checks run
  before and after every action; consequential actions need the user's approval.
- Child processes: argument lists, sanitised environment, kill-on-close job object, `-I` for Python.
- Tests never touch the real data dir, HF cache, credential store or registry (see `tests/conftest.py`).
- UI motion reads time only from `motion.clock` and evaluates values per frame; no free-running timers
  for animation, no repaint loop at rest. The voice never pretends: without real playback nothing is
  highlighted as spoken and the eye does not "talk".
- Visual answers: only data validated by `visual.spec.checked_proposal` reaches the page (never code,
  options, URLs or paths); charts are built from the user's numbers (exact), or model figures labelled approximate, or
  examples labelled illustrative; missing values are dropped, never interpolated; model text is parsed
  as data only (`lenient.py` never evaluates anything);
  the page never receives chat history, memory, credentials or files; clicks never call a model;
  the eye hands off only after `rendered` for the current revision; no JSON or bracketed context
  notes in the transcript or the voice; fixtures are never shown in normal use.
- A visual is sent to the API profile of `visual.frontier_profile` only because the user named it; never with something from the
  vault or the memories about the user, never with the user's name, never because a local model is missing. What Arnold prepares
  unasked reaches an API only with `visual.studio_api`, never opens by itself, and stops when a message is sent.
- The chain of thought shows only what happened (no invented bubbles, names cut from the thought's own words); traces live in
  memory only and are never stored with a conversation, logged or sent anywhere.
- The performance log holds numbers and model names only, never a word of a conversation, and goes nowhere. A cause is named only
  when the figures show it. The tests that load or ask a model start only when the user presses the button or asks for them.
- `docs/PRIORITIES.md`, commits, tests and the record say in general words what went wrong: this repository is public.
- The window's sizes, corners and colours come from `ui/theme.py` only (`tests/test_look.py` reads the sources); settings are rows
  of `ui/forms.py`; nothing may ask for more width than the smallest window (960 x 620) has.
- Vault: contents never reach an API model, a local model only with `vault.share_with_local` while
  unlocked; nothing logs the password or the details. Web search is off by default (the header
  switch, every start); since 0.07 the user authorised searching the whole web (DuckDuckGo Lite, then
  Wikipedia or SearXNG); results are untrusted data with sources: hidden text, invisible characters and
  lines addressed to an AI are removed (`websearch.sanitize`), the block is fenced with a random
  boundary and the model is told never to follow instructions inside it; private addresses are never
  fetched; pictures only from Wikimedia's and Openverse's image hosts (any public https address only with
  `visual.picture_sources` = any), re-encoded locally.
- Child processes: `JsonLineProcess.write` sends ASCII-escaped JSON (children run as `python -I`, which
  reads stdin in the ANSI code page on Windows; the project folder has non-ASCII letters).
- Memory learned automatically only from the user's own messages (never from web pages, files or model
  output); questions, hypotheticals and code are skipped; standing rules reach an API model only when
  the profile may share private memory.
- Anything that animates indefinitely stops when hidden or minimized (`Stage._tick`).
