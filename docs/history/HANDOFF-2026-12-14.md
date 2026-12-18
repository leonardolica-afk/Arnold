# ARNOLD — Engineering Handoff | 2026-12-14

- **Scope:** Claude Code takeover and Phase 1 stabilization. Companion to the separate implementation prompt, not a substitute for it.
- **Evidence:** Based on original project brief, October 29 status reports, November 16 screenshots/user observations, and subsequent plans. Repository not inspected here; no later fixes confirmed. Reported implementation ≠ independently verified behavior. Repository evidence takes precedence.

## 1. System Vision & Current Architecture

- Local-first personal cognitive system, not merely a chatbot. **Model ≠ Memory ≠ Identity ≠ Hardware.** Preserve identity when models/hardware change. TARS-inspired personality is desired.
- Python/PySide6 desktop UI: Chat, Models, Browser, Settings. Model Library: Discover/Downloaded/Downloads, LM Studio-inspired search, filtering, GGUF version selection, local registry, activation.
- System 2: interchangeable reasoning/chat backend (API, local, Disabled). System 1: independent fast local decision backend, preferably Laya; reasoning fallback/Disabled. OmniRoute optional. Deterministic tools work with both disabled.
- Target browser loop: observe → choose bounded candidate → validate → execute → verify → continue/escalate. System 2 handles novel states; deterministic code bypasses unnecessary inference. Benchmark acceleration, never presume it.
- `.Brain`/`arnold.brain`: proposed portable identity/personality, preferences, memory, procedures, trust and configuration. Existing file/schema/read-write functions, update lifecycle and context injection are **unverified**. Inspect before implementing or migrating. Chat and Browser should share relevant task context, not indiscriminately share transcripts. Keep secrets separate.

## 2. Verified Working Components (reported, not audited)

- October 29: M1–M17 Model Library and B1–B2 Playwright groundwork reported complete. Actual UI screenshots confirm application/navigation/catalog exist; later defects invalidate broad stability claims.
- Reported: three library tabs, cards/metadata, 400ms search debounce, publisher chips/size filters, background file listing, JSON `ModelRegistry`, Use/Remove, conversation-reset confirmation, dark theme (`#171717`, `#10a37f`).
- Known identifiers: `src/arnold/main.py` (`ArnoldWindow`), `src/arnold/model_cards.py` (`DetailsPanel`, `DownloadedModelCard`, `_rebuild_metadata_section()`), `src/arnold/download_tracker.py`, `src/arnold/hf_listing_cli.py`, `tests/test_local_models_workflow.py`, `test_details_panel_no_text_stacking`.
- B1–B2: isolated headless Playwright fixture; title reading; “Show message” click and visible-result verification; structured timing/results. Preserve deterministic baseline.
- Test reports: 140/142 passed (two SSE UTF-8 split failures); later 145 passed, one signal-disconnection warning, 61.87s. Re-run exact failing tests; warning impact unknown. Real API handler names, `.Brain` functions and successful offline inference not established.

## 3. Broken Features, Bugs & Blockers

- **First priority: HF discovery/download/local chat.** Screenshot shows `No public model repository with that id.` for `mistralai/Mistral-7B-Instruct-v0.2-GGUF`; cards exist but file retrieval/download fails. Root cause unconfirmed. Trace actual Hub ID/revision → card selection → CLI args/interpreter → listing → selected artifact → downloader → returned path → registry → runtime. Check stale/demo IDs, SDK mismatch, access/network errors; do not assume all repositories valid.
- Use reportedly switches backend/resets conversation; actual GGUF loading/generation/offline use unproven. Verify exact file, runtime compatibility/readiness, CPU/GPU, cancellation and owned-process cleanup. Support compatible standard/abliterated models; no remote fallback.
- Browser Use and Laya: no verified autonomous agent, working Laya checkpoint/runtime/adapter or hybrid routing. Missing local inference blocks local-reasoning tests, but does not inherently block separate Laya inference or deterministic execution. Trace actual integrations. Laya uses its own typed decision interface, not ordinary chat completions/GGUF.
- Shared Chat/Browser context and `.Brain` injection unverified. Inspect session ownership and routing. Preserve existing data; minimal durable identity if absent.
- November 16: empty Settings; overlapping/clipped Browser controls; duplicate Browser navigation/“Coming later”; cramped cards/filter overlap; intrusive error drawer; Qt `Unknown property word-wrap`; key lost on restart. Implement functional preferences, runtime controls, diagnostics and profile-scoped opt-in OS credential storage (`keyring`/Windows Credential Locker); no plaintext fallback.
- Phase 1 gate: real download→offline multi-turn chat; API/Disabled modes; isolated browser-use task with local reasoning; real Laya action, abstention/escalation and repeated end-to-end benchmark; shared identity/context, responsive UI, safe shutdown, reproducible setup and Git checkpoints. Full acceptance outstanding.

## 4. Legacy Free-API Workarounds to Remove

- Development migrated from OpenCode→OmniRoute→Gemma/Space Bunny/free models to paid Claude Code/Opus. Development credentials/subscription must not become runtime dependencies.
- No confirmed free-tier fallback chains, rate-limit hacks or weak-model prompt glue identified. Audit usage before removal. Consolidate duplicate clients/controllers/settings, unnecessary abstractions and dead code; preserve tested behavior, provider independence, validation, timeout/cancellation and safeguards.

## 5. Failed Approaches & Dead Ends

- `browser/types.py` shadowed stdlib; renamed `_types.py`. Incremental DetailsPanel clearing/`deleteLater()` caused stacking; `_rebuild_metadata_section()` and 200px-max `QScrollArea` reportedly fixed it. CLI argument mismatch caused “Error loading files”; correction reported. Terminal progress parsing does not prove download completion; use structured events, actual artifact validation and successful exit.
- No confirmed failed Laya/browser-use configuration or threading implementation beyond reported Qt issues. Avoid speculative rewrites, unrestricted model-generated code execution, competing browser controllers, arbitrary fixed heights and GUI-thread blocking.

## 6. Environment & Run Instructions

- Windows, VS Code, Python/PySide6, `huggingface_hub`, Playwright; intended llama.cpp/`llama-server`. Exact current interpreter, dependency versions, `.env` keys and launch command unknown. Inspect README, manifests/lockfiles, `.vscode/`, entry points and actual hardware. Historical only: Python 3.11, `.venv\Scripts\activate`, `python main.py`; revalidate. Never dump credentials.
- Reference acquisition authorized; clone/install status unknown: pin commits, inspect licenses, reuse selectively; keep references Git-ignored and document in `docs/UPSTREAMS.md`:
  - Hermes Agent: https://github.com/NousResearch/hermes-agent
  - OpenJarvis: https://github.com/open-jarvis/OpenJarvis
  - Browser Use: https://github.com/browser-use/browser-use
  - Laya: https://github.com/NandhaKishorM/laya
  - Browser checkpoint: https://huggingface.co/cklxx/laya-browser
  - llama.cpp: https://github.com/ggml-org/llama.cpp
- Execution: audit/baseline → local download/inference → justified consolidation → browser-use → Laya → shared context → UI/security → regression/benchmark. Initial model-download budget ~5 GiB per implementation prompt; no separate paid runtime calls without approval. Preserve user changes and safety boundaries. Defer voice, distributed execution and advanced memory until Phase 1 works.
