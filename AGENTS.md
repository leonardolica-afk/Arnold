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
5. Then stop - wait for next instruction

### Task Status Labels
- **completed**: Fully working, verified end-to-end
- **acceptance pending**: Code implemented but requires manual user verification
- **blocked**: Waiting on external dependency or decision

### Testing Rules
- Always run the full test suite before marking complete
- If tests pass but UI behavior is wrong, investigate and fix
- Never assume test coverage == functional verification

### Project Map (since the Phase 1 recovery, 2026-12-15)
- Entry: `main.py` -> `src/arnold/app.py`; composition root `src/arnold/services.py`.
- Packages: `core/` (config, credentials, .Brain, stores, child processes), `llm/` (endpoints, client),
  `models/` (HF helper, downloads, registry, llama-server runtime), `browser/` (policy, controller,
  `worker/` running in `runtimes/venv-browser`), `decision/` (Laya server in `runtimes/venv-laya`),
  `voice/` (speech worker in `runtimes/venv-voice`, segmenter, playback clock, `SpeechDirector`),
  `visual/` (visual answers: schema + validator, intent, chart data, planner, structured pass,
  built page in `visual/assets/`),
  `ui/` (since the redesign: `motion.py`, `tuning.py`, `eye/`, `stage.py`, `layout_host.py`,
  `activity.py`, `chrome.py`, `winframe.py`, `visual_host.py`, `visual_controller.py`, pages).
- Architecture and rules of each layer: `docs/ARCHITECTURE.md`. Interface, shortcuts and tunables:
  `docs/UI.md` (design spec: `UI Kit/ARNOLD_UI.md`, not in Git). Third-party pins: `docs/UPSTREAMS.md`.

### Commands
- Run: `.venv\Scripts\python.exe main.py`
- Tests (fixtures and fakes only, plus the real-browser fixture test when installed):
  `.venv\Scripts\python.exe -m pytest tests -q`
- User-triggered, real models: `scripts\benchmark_browser.py`, `scripts\gui_acceptance.py`,
  `scripts\visual_acceptance.py` (`--api-base/--api-model` with `ARNOLD_TEST_API_KEY` is billed)
- Runtimes: `scripts\setup_runtimes.py --check | --llama | --browser | --laya | --voice` (pinned, digest-checked)
- UI: `main.py --visual-demo graph|chart|orbit` (developer-only fixture visual; `--ui-demo` = graph);
  `scripts\ui_snapshots.py <out>` (offscreen states + motion contact sheets, temporary data dir;
  `QT_QPA_PLATFORM=windows` for the real GPU path)
- Visual page: `scripts\build_visual_stage.py` (from `Visualization Kit/Arnold_Visuals.html`, pinned by
  SHA-256; never edit `src/arnold/visual/assets/stage.html` by hand)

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
  options, URLs or paths); charts are built only from the user's numbers or labelled illustrative;
  the page never receives chat history, memory, credentials or files; clicks never call a model;
  the eye hands off only after `rendered` for the current revision; no JSON or bracketed context
  notes in the transcript or the voice; fixtures are never shown in normal use.
