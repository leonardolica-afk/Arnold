# Status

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
