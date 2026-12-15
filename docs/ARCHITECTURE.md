# Arnold architecture (Phase 1)

Arnold is a local-first desktop assistant: a PySide6 application that chats with a
local model (llama.cpp) or an OpenAI-compatible API, and runs browser tasks with a
two-speed router (rules → Laya "System 1" → reasoning model "System 2").
Everything heavy runs in **owned child processes**; the GUI process only
orchestrates.

## Processes

```
GUI process (.venv, Python 3.14, PySide6)
├── llama-server.exe            runtimes/llama.cpp/b12977-win-cuda-13.5-x64   (System 2, local)
├── browser worker              runtimes/venv-browser  (browser-use 0.13.14) ── Chromium (Playwright build)
├── decision server             runtimes/venv-laya     (laya 0.6.0, torch cu130)  (System 1)
└── Hugging Face helper         .venv  (hub_cli.py: search / repo / download / snapshot)
```

* Every child is started with an argument **list** (no shell), a **sanitised
  environment** (credentials, `LLAMA_ARG_*`, `PYTHONPATH`… removed;
  `core/childproc.py`), and is assigned with its existing descendants to a
  Windows **kill-on-close job object** (`core/procjob.py`), so nothing outlives
  Arnold, even after a crash (tested in `tests/test_processes.py`).
* Python children run with `-I` (isolated mode) and speak **JSON lines** on
  stdin/stdout (`JsonLineProcess`). llama-server and the decision server
  are HTTP servers bound to `127.0.0.1` on a free port, each with a
  per-launch random bearer token (registered for log redaction).
* A subprocess is **not** a security sandbox. The browser boundary is the
  policy plus the typed action interface (below).

## Packages (`src/arnold`)

| package | owns | notes |
|---|---|---|
| `core/` | paths, config, credentials, identity (`.Brain`), conversations, tasks, logging/redaction, child processes, job object, hardware probe | no UI imports except Qt signals in stores |
| `llm/` | endpoint resolution, context budgeting, SSE parsing, the async chat client | one pipeline for local and API inference |
| `models/` | HF discovery helpers + helper process, download manager, model registry, GGUF reader, compatibility, llama-server runtime | |
| `browser/` | `policy.py` (shared), `controller.py` (GUI side), `worker/` (runs in venv-browser) | the worker never imports Qt |
| `decision/` | Laya request format, decision server (venv-laya), GUI-side runtime | the server never imports Qt |
| `ui/` | main window, Chat, Models, Browser and Settings pages, theme, widgets | pages render state; logic lives in services |
| `services.py` | composition root: builds every long-lived service once | dependency injection by constructor |
| `chat.py` | the chat core (`ChatSession`) | Chat page renders it |

`Services` is created once by `app.py` and passed to every page. Services never
import UI code; pages talk to services and listen to their Qt signals.
Concurrency is uniform: the Qt event loop in the GUI process, child processes
for heavy work, `core/background.run_in_background` for the few blocking calls
(cache scan, hardware probe, test decision), and asyncio inside the worker.

## Data (`%LOCALAPPDATA%\Arnold`, override `ARNOLD_DATA_DIR`)

| file | content |
|---|---|
| `config.json` | every preference, one store (`ConfigStore`), atomic writes, invalid values replaced by defaults; **no secrets** |
| `.Brain/arnold.brain` | identity, persona dials, and what the user chose to tell Arnold; never written automatically |
| `.Brain/arnold.db` | long-term memory (SQLite, `core/memory.py`): append-only event log of chat turns (with the model that answered) and browser tasks, plus reviewed memories with provenance; FTS5-indexed. Deleting a conversation forgets its events and the memories derived only from them. Not yet used for recall (roadmap Step 2) |
| `models.json` | the local model library (pinned repo@commit:file, verified flag, GGUF metadata) |
| `conversations/*.json` | chat history |
| `tasks.json` | browser tasks shared by Chat and the Browser page |
| `browser/` | temporary isolated browser profiles (deleted when a session stops) |
| `logs/arnold.log` | rotating log, every record passes the redaction filter |

API keys live only in memory or, if the user opts in per profile, in the OS
credential store (`keyring`), one entry per profile **and host**; a key is never
sent to a different host than the one it was saved for. Without a secure store
keys stay session-only and the UI says so. Diagnostics exports are redacted.

Model weights stay in the standard Hugging Face cache (`HF_HUB_CACHE`), pinned by
commit; Arnold never copies them.

## Reasoning (chat)

`llm.endpoints.resolve()` turns the user's explicit choice (`reasoning.mode`:
disabled / local / api) into one `Endpoint`, or raises `EndpointUnavailable`
with the reason. **There is no fallback**: a local conversation is never sent to
an API. `ChatSession` builds the system prompt from the Brain (the private
section only for local models, or for an API when the user allows it), fits the
history into the context window (`llm/context.py`; only completed exchanges are
replayed), and sends through `ChatClient` (streaming SSE or non-streaming, Stop
aborts the HTTP request). Failures are classified (auth, not_found, rate_limit,
server, network, timeout, protocol, cancelled) and shown as errors, never as
replies. History survives model switches and restarts.

## Local models

Discover (`hub_cli search`, anonymous `huggingface_hub`, GGUF filter, a fast TCP
pre-flight so an outage reports "offline" in seconds) → repository details
(`files_metadata`, single-file GGUF candidates, quantization, published SHA-256)
→ compatibility from metadata (`models/compat.py`: architecture list of the
bundled llama.cpp build, chat template, pipeline tag; memory-fit estimate) →
download (`DownloadManager`: one job per repo@commit:file, one at a time,
structured progress/verify events, cancel deletes only that attempt's partial
file, retry) → registry (only verified, parseable GGUF files) → load
(`LlamaServer`: loopback, per-launch key, `--offline`, no web UI, readiness =
`/health` + `/v1/models` lists our alias + `/props` n_ctx; failure diagnosis
from the log) → chat. Models are never loaded automatically at start-up.

## Browser tasks

```
Chat "Run as browser task" / Browser page ──► TaskStore (proposed)
        user authorizes ──► BrowserController.build_payload()
              (resolve System 2 now; refuse remote API unless page content may be sent;
               allowlist = configured sites + public hosts named in the task)
        ──► worker run_task ──► TaskRunner loop ──► events ──► TaskStore ──► Chat + Browser page
```

The worker (`browser/worker/`) drives an isolated browser-use `BrowserSession`
with a fresh profile per session. Per step: observe (candidates with ids valid
only for that observation, page text, scroll state, signature) → route → validate
(policy + element kind/options) → approve (consequential actions only) → execute
(typed browser-use tools only: click, input, select_dropdown, send_keys, scroll,
navigate, go_back, wait; no `evaluate`, uploads, files, extraction) → verify.

Router (`browser/worker/agent.py`), mode `hybrid`:

1. **setup**: open the start page or the first URL named in the goal;
2. **deterministic rules** (`rules.py`): explicit URL, a quoted term naming exactly one element;
3. **System 1** (Laya via `decider.py`): used only above the experimental routing
   threshold (`decision.min_probability`, default 0.6); DONE/BLOCKED, unknown
   elements, below-threshold or repeated actions abstain;
4. **System 2** (the configured reasoning model, JSON-schema constrained);
5. **stop and ask** when nothing can decide.

System 2 verifies completion; for information goals in hybrid mode it also
checks after each page-changing action whether the page already answers the
goal. Laya's probabilities are reported as Laya produced them and used only as a
routing threshold, never as calibrated confidence.

Safety (`browser/policy.py`, enforced before *and* after each action): http(s)
only; no credentials in URLs; https and the allowlist for public sites;
loopback only with an explicit opt-in; private networks blocked; read-only mode
allows navigation and expanders only; interactive mode allows typing/selecting
but asks the user before form submissions and buy/send/delete-like actions;
password fields, uploads and downloads are always denied. Loop limits (same
action ×3), consecutive-failure limits, step and time budgets bound every task.
Page text is fenced as untrusted data in prompts.

## Decision model (System 1)

`DecisionRuntime` downloads the pinned checkpoint (`cklxx/laya-browser` @
`645cf366…`, `model.safetensors` SHA-256 pinned) through the HF helper, then
starts `decision/server.py` in venv-laya with `HF_HUB_OFFLINE=1`. The server
loads with `laya.load(..., expected_sha256=...)` (safetensors, no pickle, no
remote code), warms up, and serves `POST /v1/decide` (bearer token, request
validation, size limits, no request logging). `decision/laya_format.py`
reproduces the checkpoint's training request format (adapted from the
checkpoint's reviewed `laya_browser.py`, Apache-2.0).

## Tests

`tests/` (305 tests) run against temporary data dirs, an empty HF cache, no
runtimes and fake child processes (`tests/fakes/`), plus a real-browser
integration test on the local fixture site (`tests/fixtures/site`) when the
browser runtime is installed. Real models are exercised only by the
user-triggered `scripts/benchmark_browser.py`.
