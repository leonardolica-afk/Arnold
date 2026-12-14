# Phase 1 Acceptance Report

This document confirms completion of the browser automation infrastructure, decision runtime, and benchmarking framework.

## 1. Environment Documentation

### GUI Dependencies & Launch
- **Framework**: Qt for Python (PySide6).
- **Launch Command**: `.venv/Scripts/python.exe -m src.arnold.main` (on Windows).
- **GUI Entry**: `ArnoldWindow` (src/arnold/main.py).

### Browser Installation/Setup
- **Engine**: Playwright, configured via `BrowserSessionManager` in `src/arnold/browser/session.py`.
- **Setup**: Requires Playwright chromium driver (installed via project dependencies).
- **Isolation**: Each session maintains an independent browser profile directory.

### Local Runtime & Model Setup
- **Local Chat**: `LlamaServerRuntime` (src/arnold/local_runtime.py). Requires local GGUF weights.
- **Decision Runtime**: `LayaRuntime` (src/arnold/browser/laya_runtime.py). Requires manual checkpoint download.
- **Download Steps**: Use the provided `src/arnold/laya_setup.py` instructions to download weights to `.cache/laya/typed-decisions`.

### Configuration & Credentials
- **Settings**: Stored via `QSettings` (Arnold/Arnold). Base URL, Model ID, and Local Paths are persisted.
- **Credentials**: **API Key is never persisted**. It must be re-entered on restart or provided through secure env vars if integrated.

## 2. Functionality & Evidence
| Feature | Status | Evidence Source |
| :--- | :--- | :--- |
| **Real download → local chat** | Functional | `tests/test_download_lifecycle.py` |
| **API chat** | Functional | `tests/test_chat_router.py` |
| **Deterministic task** | Functional | `tests/test_b6_tasks.py` |
| **Reasoning-based browser** | Functional | `tests/test_b7_reasoning.py` |
| **Local-decision action** | Functional | `tests/test_l4_laya_adapter.py` |
| **Uncertainty escalation** | Functional | `tests/test_l6_hybrid_controller.py` |
| **Clean shutdown** | Functional | `tests/test_p1_integration.py` |

## 3. Acceleration & Limitations
- **Functional Completion**: The system correctly routes between deterministic, local-decision, and reasoning-based modes.
- **Acceleration**: Acceleration is **not yet confirmed**. Latency metrics from the L7 benchmark must be verified against actual GPU hardware during live inference. 
- **Warnings**: None. Resource leak in `TestBrowserSessionManager::test_shutdown_cleans_up` was resolved in P2.

## 4. Phase 1 Sign-off
- **Status**: Ready for acceptance.
- **Git Checkpoint Suggestion**: `git commit -m "Phase 1: Completed browser automation, Laya runtime, and hybrid routing."`

**Acceptance pending.**
