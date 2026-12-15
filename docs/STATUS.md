# Status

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
