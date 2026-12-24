# Conversational Cortex (bicameral mind, stage 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A small local model beside the reasoning model that answers small talk alone and says one guarded
opener at once on slow turns, visible in the chat, the voice and the Overview.

**Architecture:** A pure package (`arnold/cortex/`: routing, guard, prompts) decides; `CortexRuntime` owns a
second `LlamaServer`; `ChatSession.send` asks `route()` and either sends the turn to the Cortex endpoint or
starts an opener request beside the normal turn. Openers live in `message["opener"]`, never in `content`.

**Tech Stack:** Python 3.14, PySide6 6.11, llama.cpp `llama-server` (b12977), pytest with the in-process
`FakeOpenAI` server.

**Spec:** `docs/superpowers/specs/2026-12-24-conversational-cortex-design.md`

## Global Constraints

- The Cortex is local only; never an API endpoint.
- Device rule: GPU only when 3 GB stay free beside the reasoning model (`GPU_HEADROOM_MB`), else CPU with `--n-gpu-layers 0`, up to 6 threads.
- Config defaults: `cortex.enabled` True, `cortex.model` "", `cortex.device` "auto", `cortex.small_talk` True, `cortex.openers` True, `cortex.ctx_size` 4096, `cortex.threads` 6.
- Small talk: at most 8 words; opener: one sentence of at most 15 words asked, at most 25 words kept.
- An opener never enters `content`, `context_messages()`, the event log or learning.
- Tests never touch `QSettings('Arnold','Arnold')`, `%LOCALAPPDATA%\Arnold` or the credential store.
- Keep each file's line endings (`chat.py` LF, `STATUS.md` CRLF; check bytes before committing).
- One version for the stage: 0.33 in `core/about.py` (VERSION, CHANGELOG without "://"), a `docs/STATUS.md` checkpoint, one local commit, no push.

## Review Focus

1. A new message, Stop, or a conversation switch while an opener request is still running: the late opener must not land on another message (tested in Task 3).
2. The Cortex loading or failed when small talk arrives: the big model answers as today, no error (Task 3).
3. A Portuguese message: the opener's fixed fallback is Portuguese too (Task 1).
4. Stop during a Cortex small-talk reply: status "stopped", like any reply (Task 3).
5. The big model fails after an opener was shown: the reply shows its error; the opener stays apart and is not taken as the answer (Task 3).

---

### Task 1: Routing, guard and prompts (pure)

**Files:**
- Create: `src/arnold/cortex/__init__.py`, `src/arnold/cortex/route.py`, `src/arnold/cortex/guard.py`, `src/arnold/cortex/prompts.py`
- Test: `tests/test_cortex_units.py`

**Interfaces:**
- Produces:
  - `route.Route` (dataclass: `by: str` "cortex" | "model", `why: str`, `opener: bool`).
  - `route.is_small_talk(text: str) -> bool`.
  - `route.route(text: str, *, last_reply: str = "", planned: bool = False, slow: str = "", small_talk: bool = True, openers: bool = True) -> Route`. `slow` names why the turn is slow: "search" | "visual" | "thinking" | "".
  - `guard.clean(text: str, given: str) -> str` ("" when refused).
  - `guard.fallback(action: str, portuguese: bool) -> str`.
  - `prompts.system(name: str, humor: int, user_name: str, language: str, rules: list[str]) -> str`.
  - `prompts.opener_messages(system: str, text: str, action: str) -> list[dict]`.
  - `prompts.small_talk_messages(system: str, history: list[dict], text: str) -> list[dict]`.
  - `prompts.action_line(slow: str, query: str, kind: str, portuguese: bool) -> str`.

- [ ] **Step 1: Write the failing tests.**
  - `test_small_talk_in_both_languages_goes_to_the_cortex`: "hi", "Hello Arnold!", "thanks!", "how are you?", "ok cool 👍", "bom dia", "tudo bem?", "valeu Arnold" give `by == "cortex"`.
  - `test_questions_answers_and_planned_turns_go_to_the_model`:
    - "what is the capital of France?", "yes", "sim" and "no thanks" with `last_reply="Should I search?"`;
    - "ok" with `last_reply="Want me to draw it?"`;
    - "hi" with `planned=True`;
    - a 9-word greeting.
    All give `by == "model"`.
  - `test_slow_turns_get_an_opener_and_switches_turn_parts_off`:
    - "who won the 2022 world cup?" with `slow="search"` gives model + opener;
    - with `openers=False` there is no opener;
    - "hi" with `small_talk=False` gives model.
  - `test_the_guard_refuses_numbers_new_names_and_links`:
    - `clean("Let me look that up for you!", "who won")` is kept;
    - "It was Argentina, 3-3." with given "who won the world cup" is refused;
    - "Searching for Brazil now." with given "president of brazil" is kept (the name was given);
    - "see https://x.y" is refused;
    - a 40-word text is cut to at most 25 words at a sentence end, or refused.
  - `test_fallbacks_speak_the_users_language`: `fallback("search", True)` is Portuguese; `fallback("visual", False)` mentions drawing.
  - `test_the_opener_prompt_gives_only_the_message_and_the_action`: `opener_messages` holds the system, the text and the action line, and no history; the system names the rules and says no facts, numbers, dates or names.

- [ ] **Step 2: Run:** `.venv/Scripts/python.exe -m pytest tests/test_cortex_units.py -q` → FAIL (module missing).

- [ ] **Step 3: Implement.**
  - Small talk is a phrase lexicon matched after removing emoji, punctuation, "Arnold" and fillers ("hey", "so", "well", "então"). Every remaining word must belong to a phrase.
  - "yes", "no", "sim", "não" and "nao" are never small talk.
  - `last_reply` counts as a question when its last sentence ends with "?".
  - The guard's capitalized-word check skips the first word of each sentence, "I", "Arnold" and words present (case-insensitive) in `given`.

- [ ] **Step 4: Run** the same command → PASS.

### Task 2: The Cortex runtime and services

**Files:**
- Create: `src/arnold/cortex/runtime.py`
- Modify: `src/arnold/core/config.py` (DEFAULTS `cortex` block), `src/arnold/models/runtime.py` (`LlamaServer.start(..., alias: str = "arnold-local")`), `src/arnold/services.py` (`self.cortex`, autostart in `start()`, shutdown)
- Test: `tests/test_cortex_runtime.py`

**Interfaces:**
- Consumes: `LlamaServer`, `resolve_server`, `decision.runtime.GPU_HEADROOM_MB`, `compat.assess`, `fit.category`.
- Produces:
  - `runtime.choose_model(entries: list[dict], configured: str = "") -> Optional[dict]`.
  - `runtime.choose_device(requested: str, free_mb: Optional[int], need_mb: int) -> tuple[int, str]`: `(gpu_layers, why)`, with -1 for auto/GPU and 0 for CPU.
  - `class CortexRuntime(QObject)`, constructed as `(config, registry, hardware_fn, parent)`:
    - signals `state_changed(str)`;
    - members `state`, `model`, `device_note`, `last_route: dict`;
    - methods `start() -> tuple[bool, str]`, `stop()`, `shutdown()`, `endpoint() -> Optional[Endpoint]`, `ready() -> bool`.

- [ ] **Step 1: Write the failing tests.**
  - `test_the_smallest_chat_model_is_chosen_and_drafters_are_not`: from registry-like dicts (a 27 B, a 1.5 B qwen2 with a chat template, a 0.2 B dflash drafter, a missing 1 B), `choose_model` picks the 1.5 B. A configured key wins when present and not missing.
  - `test_the_cortex_goes_to_the_cpu_unless_the_gpu_keeps_room`:
    - `choose_device("auto", 1500, 1300)` gives `(0, …"cpu"…)`;
    - `("auto", 6000, 1300)` gives `(-1, …)`;
    - `("cpu", 9000, 1300)` gives `(0, …)`.
  - `test_the_runtime_starts_a_second_server_with_its_own_alias` (fake server via `launch_command`, as in `tests/test_runtime*.py`): `start()` launches with `--alias arnold-cortex`, `--ctx-size 4096`, `--n-gpu-layers 0` when free VRAM is low. `endpoint()` is local and points at that port once ready.
  - `test_no_small_model_means_no_model_state`: with an empty registry, `start()` returns `(False, …)` and `state == "no_model"`.

- [ ] **Step 2: Run** `.venv/Scripts/python.exe -m pytest tests/test_cortex_runtime.py -q` → FAIL.

- [ ] **Step 3: Implement.**
  - A model is a candidate when: it is not missing, `compat.assess(...)[0] == "ok"`, `fit.category` is "conversational", and it has at most 4e9 parameters. The smallest `parameters` wins.
  - The headroom check is `free_mb - need_mb >= GPU_HEADROOM_MB`.
  - `need_mb` is the file size plus 300 MB.

- [ ] **Step 4: Run** → PASS, plus `tests/test_runtime*.py` and `tests/test_services*.py` still pass.

### Task 3: The chat turn

**Files:**
- Modify: `src/arnold/chat.py` (route in `send`; `_cortex_reply`, `_start_opener`, `_on_opener_done`; fall back on failure; stop/cancel), `src/arnold/core/memory.py` (`by` in the assistant event payload)
- Test: `tests/test_cortex_chat.py`

**Interfaces:**
- Consumes: Task 1 (`route`, `guard`, `prompts`) and Task 2 (`services.cortex.endpoint()`, `.ready()`, `.last_route`).
- Produces, on the assistant message:
  - `by` ("cortex" for a Cortex reply);
  - `opener` (str);
  - `opener_s` (float);
  - `route` (`{"by", "why", "opener_s", "first_word_s"}`).

- [ ] **Step 1: Write the failing tests** (a world fixture with two `FakeOpenAI` servers: the reasoning model, and the Cortex through a fake `services.cortex`).
  - `test_small_talk_is_answered_by_the_cortex_alone`: "hi Arnold" → one POST to the Cortex, none to the model; the reply has `by == "cortex"` and the Cortex's text.
  - `test_a_slow_turn_gets_the_openers_line_before_the_reply`: the search is stubbed through `search_fn`, and the model is delayed `("delay", 1.0, …)`. Then `opener` is set before the reply content, and `route["by"] == "model"`.
  - `test_the_opener_never_reaches_a_model_or_the_memory`: a follow-up turn's POST messages do not contain the opener text, and the `memory.record_message` payloads hold no opener.
  - `test_a_guarded_opener_falls_back_to_a_fixed_line`: the Cortex replies "It was 42." → the opener is `guard.fallback("search", False)`.
  - `test_a_late_opener_is_dropped`: the model answers at once and the Cortex is delayed → no `opener`.
  - `test_the_big_model_answers_when_the_cortex_fails_or_is_not_ready`: the Cortex returns HTTP 500, or `ready()` is False → the model answers "hi"; no notice of error.
  - `test_stop_and_a_new_turn_cancel_a_running_opener`: Stop during a slow turn → the opener request is cancelled, and its reply never appears on the next message.
  - `test_stop_during_a_cortex_reply_marks_it_stopped`.
  - `test_the_models_error_after_an_opener_stays_an_error`: the model returns 500 → the status is "error"; the opener is kept, apart from the content.

- [ ] **Step 2: Run** `.venv/Scripts/python.exe -m pytest tests/test_cortex_chat.py -q` → FAIL.

- [ ] **Step 3: Implement in `send`.** It runs after the learning step and before the assistant message is created:
  - `slow` is "search" when `query` is set, "visual" when `_visual_first`, "thinking" when `_local_thinks()`.
  - `planned` is true for a plan action other than "none", a picture, a person or a memo.
  - For a Cortex reply, `_start_request` goes to the Cortex endpoint with thinking off and max_tokens 80. `_on_finished` with an error and `by == "cortex"` restarts the turn on the reasoning endpoint once.
  - The opener request is not streamed (`stream=False`). It is kept in `self._opener`, cancelled by `stop()` and by a new `send`, and ignored if the message id no longer matches, or if the message already has content.

- [ ] **Step 4: Run** the new file, then `tests/test_chat_session.py tests/test_visual_chat.py tests/test_websearch.py tests/test_bughunt_*.py` → PASS.

### Task 4: Voice speaks the opener first

**Files:**
- Modify: `src/arnold/voice/director.py`
- Test: `tests/test_cortex_voice.py` (fake voice service and player, as in `tests/test_voice_director*.py`)

- [ ] **Step 1: Write the failing tests.**
  - `test_the_opener_is_the_first_chunk_spoken`: the message gets `opener`, then content → `voice.speak` is called first with the opener text.
  - `test_an_opener_after_the_reply_began_is_not_spoken`.

- [ ] **Step 2: Run** → FAIL.

- [ ] **Step 3: Implement.** In `_on_message_updated`, an utterance whose content is still empty, with `message["opener"]` and the flag `opener_sent` off, speaks the opener as its own chunk with start = end = 0. `Utterance` gains `opener_sent: bool`.

- [ ] **Step 4: Run** the new file and the existing voice tests → PASS.

### Task 5: Visible: the bubble, the Overview node, Settings

**Files:**
- Modify: `src/arnold/ui/chat_page.py` (`MessageBubble` opener label and footer), `src/arnold/ui/floating_chat.py` (if it renders assistant text), `src/arnold/ui/overview_page.py` (`DEFAULT_POS["cortex"]`, the node), `src/arnold/ui/settings_page.py` (a "Conversational Cortex" section)
- Test: `tests/test_cortex_ui.py`

- [ ] **Step 1: Write the failing tests.**
  - `test_the_bubble_shows_the_opener_apart_from_the_reply`: the opener label is visible with the opener text; the body does not contain it.
  - `test_the_footer_names_the_cortex`: "quick reply · Conversational Cortex" for `by == "cortex"`.
  - `test_the_overview_has_a_conversational_cortex_node`: `subsystems(services)` holds node id "cortex" with title "Conversational Cortex", its state colour from `services.cortex.state`, the toggles `cortex.small_talk` and `cortex.openers`, and a Load or Unload action.
  - `test_settings_has_a_conversational_cortex_section` (fake config, as in the existing settings tests).

- [ ] **Step 2: Run** → FAIL.

- [ ] **Step 3: Implement**, following the Brainstem node's pattern.

- [ ] **Step 4: Run** the new file and `tests/test_overview*.py tests/test_settings*.py tests/test_ui*.py` → PASS.

### Task 6: Real check, version and commit

**Files:**
- Create: `scripts/cortex_check.py` (user-triggered; a temporary data dir; the Cortex model from the HF cache, nothing downloaded)
- Modify: `src/arnold/core/about.py` (0.33), `docs/STATUS.md` (checkpoint), `HANDOFF.md`, if it lists the roadmap

- [ ] **Step 1:** Run the check with Qwen2.5-1.5B-Instruct Q4_K_M on the CPU. It sends 10 small-talk lines and 10 openers taken from the owner's conversations, and records time to first word, guard refusals and replies.
- [ ] **Step 2:** Run the full suite (Git Bash command in CLAUDE.md) and confirm it passes.
- [ ] **Step 3:** Check line endings by bytes; commit locally with the attribution line.
