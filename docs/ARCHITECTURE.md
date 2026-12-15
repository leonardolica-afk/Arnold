# Arnold architecture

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
├── voice worker                runtimes/venv-voice    (faster-whisper small + Kokoro-82M ONNX, CPU)
├── Hugging Face helper         .venv  (hub_cli.py: search / repo / download / snapshot)
└── QtWebEngineProcess          the visual answers page (Chromium, its own sandbox; only when a visual is shown)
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
| `voice/` | pinned speech models, the voice worker (runs in venv-voice), sentence segmenter, levels, playback clock, mic capture, `VoiceService`, `SpeechDirector` | the worker never imports Qt |
| `visual/` | visual answers: the v1 schema and validator (`spec.py`), intent reading (`intent.py`), chart data from the user's own numbers (`data.py`), the per-turn plan (`planner.py`), the bounded structured pass (`composer.py`), and the built page (`assets/stage.html`) | no widgets; see "Visual answers" below |
| `ui/` | main window and chrome, Home (eye stage + chat split), Memory, Models, Browser, Settings and Logs pages, motion system, eye, tuning, theme, widgets, `visual_host.py` (the isolated web view) and `visual_controller.py` | pages render state; logic lives in services. See "Interface" below and `docs/UI.md` |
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
| `conversations/*.json` | chat history; a visual answer is stored inside its assistant message (`visual`: id, revision, validated spec, origin) and goes with it when the conversation is deleted |
| `tasks.json` | browser tasks shared by Chat and the Browser page |
| `browser/` | temporary isolated browser profiles (deleted when a session stops) |
| `logs/arnold.log` | rotating log, every record passes the redaction filter |
| `ui_tuning.json` | optional overrides of the interface tunables (`ui/tuning.py`); absent by default |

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
from the log) → chat. At start-up Arnold loads the last local model it used
(`general.autoload_model`, on by default, off in Settings → General); it never loads a model that
was not already chosen, and an API profile is never contacted at start-up. When the reasoning
model becomes usable Arnold greets once (`general.greet_on_start`): a local model writes the
greeting itself (and it is not replayed as context); with an API profile or reasoning disabled the
greeting is a fixed line, so no paid request is made just to say hello.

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

## Voice

```
reply tokens ──► SpeechSegmenter (whole sentences; code, diagrams and URLs are not spoken)
          ──► voice worker "speak" (Kokoro-82M) ──► PCM chunks ──► AudioPlayer (QAudioSink)
                                   heard offset = processed samples − device latency
          ──► SpeechDirector.heard_until(message) ──► chat raises text from 50 % to 100 %
          ──► SpeechDirector.level_at(t) (RMS of what is being heard now) ──► eye light
mic ──► MicRecorder (one utterance, 16 kHz) ──► worker "transcribe" (faster-whisper small, VAD)
    ──► exactly one user message
```

* `VoiceService` owns the worker (same child-process rules as the others) and reports
  "not installed" / "models missing" / "ready" / errors; it never pretends to speak. Without a
  ready voice, replies appear at full opacity and the eye uses its idle light.
* The playback clock is the audio device's, not a timer: highlight and light follow what is
  actually audible, and Stop / a new turn invalidates the utterance at once (queued synthesis is
  cancelled, late audio of an old utterance is discarded).
* Models are pinned by revision and verified file by file (`voice/models.py`); they are
  downloaded only by `scripts/setup_runtimes.py --voice`, never at run time. Both run on the CPU so the GPU stays with
  llama-server. Recognition of a short phrase measured ~2.9 s on this machine (CPU, int8).

## Interface (`ui/`)

The specification is `UI Kit/ARNOLD_UI.md` (kept outside Git with its reference images); the
working guide with every tunable is `docs/UI.md`.

* **Motion** (`ui/motion.py`): every animated value is a function of time on one clock
  (`motion.clock`), evaluated per frame by one `FrameDriver` that runs only while something
  moves. Springs (`SpringTrack`) are retargetable from the displayed value and velocity, so a
  change of mind never jumps; `Follower` integrates on an absolute 1 ms grid, which makes the
  result identical at 30, 60, 120 or 144 Hz and after a stall. Reduced motion replaces movement
  with short fades.
* **Eye** (`ui/eye/`): `geometry.py` (sizes from the stage, point mesh), `choreography.py`
  (states: hollow → usable → turn / focus / glances / phase / voice / idle, all pure and
  deterministic per turn), `renderer.py` (point mesh, halos, light, dithered atmosphere).
  `ui/stage.py` composes the eye with the visual hand-off (one reversible progress value, 400 ms):
  the eye point and shell fade while a single native light appears 36 px inside the stage's
  lower-right corner; there is never more than one light, and the page draws none.
* **Layout** (`ui/layout_host.py`): one spring width drives the chat pane, the stage and the eye
  centre; a draggable divider with keyboard steps; compact mode below 661 px with hysteresis;
  only the final width is persisted (`ui.chat_width`).
* **Activity** (`ui/activity.py`): the only place that maps service state (model loading, chat
  busy, phases, speech, listening, errors) to eye events and status text. Pages and the eye
  don't read each other's state.
* **Chrome** (`ui/chrome.py`, `ui/winframe.py`): frameless window that keeps native Windows
  behaviour (resize borders, snap, shadow, rounded corners, caption drag over empty header
  space) via `WM_NCCALCSIZE`/`WM_NCHITTEST`; a native title bar can be chosen in Settings.

## Visual answers (`visual/`, `ui/visual_host.py`, `ui/visual_controller.py`)

Arnold can answer with an interactive diagram (graph), a chart (line or bars) or an orbit
simulation beside its words. Setting `visual.mode`: `request` (default: when asked, e.g.
"show me…", "help me visualize…", "plot…", and for process questions such as "how does X work?",
"explain how you work", "walk me through…", "como funciona…"), `auto` (also when a picture really
helps), `off`. The same rules apply to a local model and an API profile; a diagram costs one extra
request either way (billed on an API).

* **One turn, three channels.** The reply text streams and is spoken as before; the visual is a
  separate validated JSON spec attached to the same assistant message. No JSON, tool arguments or
  bracketed context notes ever reach the transcript or the voice.
* **The model only talks.** The system prompt always says the model answers in words only and
  never describes a picture it imagines; visuals are known to it only through an app note
  (`[Screen note: …]`, `planner.note`). Small models still sometimes write "[Screen shows …]" or
  echo the note: `visual/claims.py` masks such blocks with same-length spaces (offsets kept) in
  the chat view, the voice segmenter, history replay and the composer input, and the chat logs it.
* **Who decides what** (`planner.plan`): edits of the visual on screen ("as bars", "keep gravity
  the same and change speed to 1.15") are applied locally with zero inference; charts are built
  in Python only from numbers the user wrote (`data.series`; units kept, nothing invented,
  > 120 points refused rather than truncated; illustrative examples only when the user asks for
  one, labelled as such); orbits come from a fixed template; graphs come from one bounded
  structured pass of the **same** reasoning endpoint after the answer has finished (answer
  latency unchanged): `response_format` json_schema with the selected branch only, a plain retry
  if the backend refuses that or answers with a protocol/server error, at most one repair, then a
  short "visual not shown" notice. The reply is read the same way whichever model wrote it
  (`composer.extract_json` skips `<think>` blocks, fences and prose; `normalize_graph` accepts
  common aliases such as name/links/from/to and edge pairs, makes ids unique, clips long text at
  word boundaries) before the strict validator runs; more than 20 nodes is repaired, never cut.
  There is no hard-coded model and no fallback to another provider. Greetings, facts,
  translations and code never get a graph request.
* **Validation** (`spec.checked_proposal`, also re-run on every stored visual before it is shown):
  the v1 schema (`visual/visual.schema.json`) plus unknown keys, duplicate ids, dangling edges,
  self-loops, non-finite numbers, markup, control characters, URLs and a 64 KB limit. The page
  validates again with its own compiled schema. Only data crosses: never code, chart options,
  shaders, paths, URLs or callbacks.
* **The page** (`visual/assets/stage.html`, built by `scripts/build_visual_stage.py` from the
  pinned Visualization Kit bundle: ECharts 6.1 SVG, Cytoscape 3.35, Three r187 with a Canvas 2D
  fallback, ajv 8.20). `VisualHost` shows it in a `QWebEngineView` over the stage with a
  transparent background, an off-the-record profile of its own, a request interceptor that
  allows exactly the stage file, no navigation after the first load, no windows, downloads,
  permissions, clipboard, storage or audio, the page's strict CSP (`connect-src 'none'`), and
  Chromium's normal sandbox. A web view is not a security boundary by itself; the boundary is
  that the page receives only validated data and can send back only three event types, each
  type-, size- and revision-checked by the host. It never sees chat history, memory, the
  browser runtime, models, credentials or files.
* **Life cycle**: every request has a revision; the stage hands off only after `rendered` for
  the current revision (the eye never fades into a blank page); a failure or crash keeps the last
  usable view and the text answer. A closed visual is disposed in the page and the page frozen;
  hidden pages are frozen; the view is deleted in WebEngine's order at shutdown.
* **Conversation** (`VisualController`): a "Show visual" chip on the message reopens it from the
  saved spec (also after a restart, offline, no model). Switching conversations closes a visual
  from another one. A follow-up that refers to the visual ("what happens at this step?") first
  queries a fresh snapshot of the page (selection, slider values; 400 ms limit, discarded on
  timeout or owner change) and sends only that verified context with the turn; clicks alone never
  reach a model. The item a follow-up asked about is highlighted when the answer arrives; while
  the answer is spoken, items are highlighted as the real playback reaches the words naming them
  (`SpeechDirector.heard_until`), never on invented timing.

## Tests

`tests/` (469 tests) run against temporary data dirs, an empty HF cache, no
runtimes and fake child processes (`tests/fakes/`, including a fake voice worker and a fake
audio output), plus a real-browser integration test on the local fixture site
(`tests/fixtures/site`) when the browser runtime is installed. Motion, eye and layout tests
drive the clock directly and check exact values from the specification. Visual answers use a
fake host with the page's interface (`tests/fakes/fake_visual_host.py`), except the tests marked
`webengine`, which drive the real page offscreen with software rendering. Any exception raised
inside a Qt callback fails the test (`tests/conftest.py`). Real models are
exercised only by the user-triggered `scripts/benchmark_browser.py`,
`scripts/gui_acceptance.py` and `scripts/visual_acceptance.py` (local model, or an API profile
with a session-only key from `ARNOLD_TEST_API_KEY`); `scripts/ui_snapshots.py` renders the states and motion contact
sheets offscreen.
