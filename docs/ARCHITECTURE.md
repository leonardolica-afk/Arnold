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
| `visual/` | visual answers: schema and validator (`spec.py`), intent and type choice (`intent.py`, `choose.py`, the fit veto `fit.py`, numbers written as words `numwords.py`), the user's own numbers (`data.py`), molecules (`chem.py`), the per-turn plan (`planner.py`), the type catalog and narrow requests (`catalog.py`), tolerant parsing (`lenient.py`, `normalize.py`), model-free visuals (`templates.py`, `geo.py`), the bounded passes (`composer.py`), page source (`web/`) and the built page (`assets/stage.html`) | no widgets; see "Visual answers" below |
| `past/` | what was said in earlier chats: whether a message asks for it, the search by words and by meaning, the text for the model | no widgets; the search model is optional; see "Earlier conversations" below |
| `knowledge/` | the owner's vault of Markdown notes: parsing, safe file access, index, watcher, map, `Knowledge` service | no widgets; see "The knowledge vault" below |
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
| `.Brain/arnold.db` | long-term memory (SQLite, `core/memory.py`): append-only event log of chat turns (with the model that answered) and browser tasks, plus reviewed memories with provenance; FTS5-indexed. Deleting a conversation forgets its events and the memories derived only from them. Read again when the owner asks about earlier chats; see "Earlier conversations" below |
| `models.json` | the local model library (pinned repo@commit:file, verified flag, GGUF metadata) |
| `conversations/*.json` | chat history; a visual answer is stored inside its assistant message (`visual`: id, revision, validated spec, origin) and goes with it when the conversation is deleted |
| `tasks.json` | browser tasks shared by Chat and the Browser page |
| `browser/` | temporary isolated browser profiles (deleted when a session stops) |
| `logs/arnold.log` | rotating log, every record passes the redaction filter |
| `evidence/*.jsonl` | how each local reply came about, one file per conversation (`core/evidence.py`, 0.103), for finding faults: requests with their whole thoughts, decisions, visuals, turns. Not shown in the app, never given to a model or sent. Nothing of a chat off the record; goes with its conversation; keys masked; at most 300 MB |
| `record.db` | Arnold's record of its own development (SQLite with FTS5), copied from the entries in `src/arnold/record/` and rebuilt when they change; holds nothing about the user |
| `knowledge/` | for the vault of notes: `index.db` (disposable copy), `history/` (the last versions of every note Arnold replaced), `written.jsonl` (what Arnold itself wrote), `proposals.json` (what waits for a yes, and what got a no). The notes are in the vault's own folder |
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

## The bicameral mind (`cortex/`, `core/quick.py`)

A small model (the Conversational Cortex, on the processor) sits beside the big one. Each message takes one of four ways,
decided by code before any model is asked:

| the message | who answers |
|---|---|
| a sum, a percentage, a conversion, the time or the date (`core/quick.py`) | code, at once |
| small talk (`cortex/route.py`) or a simple question of a known form (`cortex/triage.py`) | the small model alone. For a question its own word probabilities decide afterwards whether it knew; when it guessed, its words become the first take and the big model answers |
| anything else, when the big model needs a while (it thinks, a search runs, a visual is drawn first) | the small model gives a **first take** at once; the big model gets the message with that take beside it, elaborates or corrects it. Before a web search it only says that it looks it up (0.117): what has to be looked up cannot be guessed |
| an easy question (`thinking.at_once`) | the big model, its reply begun for it (`chat._begins`), without a thought; since 0.117 also after a web search or beside a visual that was drawn first |
| anything else, when the big model is quick | the big model alone |

The first take passes `cortex/guard.py`: no announcement ("let me think about it"), no link, no figure before a search, no
copied example, always marked as a guess. It reaches the big model for its own turn only (`prompts.take_note`) and never
becomes context or memory. The thresholds of `triage.sure` are a first setting, not calibrated with a real model.

**Reading ahead** (`llm/ahead.py`, 0.81): while the first take or a web search is awaited (`_holding`, `_search_token`), `ChatSession._read_ahead`
sends the fitted messages with `max_tokens` 1. What comes later (`take_note`, the search block) stands at the end of the user message, so
llama-server's one slot keeps everything before it; the real request queues behind an unfinished reading. Its fields must be those of the
real request (`_thinking`), or the template writes another prompt. Whatever is added to the prompt later must stay behind the user's words.

**Thinking has an end** (`llm/thinking.py`): the budget in tokens comes from the effort setting, the length of the question and
the model's measured speed, and goes to llama-server as `thinking_budget_tokens`; `reasoning.think_limit_s` (45 s) and the
reply's *Answer now* end it with the server's `reasoning_end`. A model that has not said a word for 20 s is looked into: when the
graphics card is overfull it is loaded again with a smaller share and asked again, once.

`ChatSession.doing()` is the one account of what a running turn does; `ui/at_work.py` gives it the words that the header, the
reply and the floating chat show.

## Room for the computer

`core/governor.py` holds one setting with five levels (`performance.level`). A level is above all a reserve of graphics
memory that is really free by the driver's count: llama.cpp takes 90 % of the card for free whatever other programs hold,
so `--fit-target` is set from the difference. The rest: `--threads`, `--poll 0`, `--sleep-idle-seconds`, and for the running
process its priority, its cores and its graphics priority (`core/limits.py`), one level lower while another program is
in front, the lowest while one fills the screen (`ui/presence.py`). `core/monitor.py` reads memory, load, temperature and
what each of Arnold's processes holds, only while somebody watches; `core/advice.py` turns that into one sentence of advice.
The level is one dial in three places (`ui/dial.py`) and the numbers are one panel on every page (`ui/monitor_panel.py`).
The same bars and table, for memory only, are the Resource Profile of the Core inspector and of a model's page
(`ui/resource_profile.py`, 0.70); a model that is not running is shown there by its estimate (`with_planned`).

## Arnold's own performance (`core/performance.py`, `core/selfwatch.py`, 0.78)

`SelfWatch` listens to the chat, the hardware monitor and the model's server. Per local reply of the big model it adds one `Sample` to
`performance.jsonl` (data folder, at most 3,000 kept): speed, first word, thinking, layers on the card, memory, load, heat, dial, knob,
version. **Numbers and model names only, never a word of the conversation**; the file goes nowhere. Replies of the small model and of an API are not scored.

* `target`: the best this model showed here, else calculated from memory bandwidth (`models/fit.speed_at`). `expected`: the same for the
  share of it that is on the card now (the median of like replies, from three on).
* `score`: half speed against `target`, half the wait for the first word (2 s full, 60 s nothing, logarithmic).
* `diagnose`: overfull, room, placement, hot, memory, slower, overrun, thinking. `room` means that loading again would put clearly more on the card.
* Each cause is told once per load (`notices`, source `performance`); loading a model judges its place at once, before the first reply.
* `ChatSession.about_performance` answers questions about it without a model. `SelfTest` runs three fixed requests, or these at four
  levels of the dial; the dial goes back however the test ends. Only the user starts it.
* In tests (a data folder that is not the default) no real hardware is read.

`core/placer.py` (0.79) loads the big model again by itself: `tick` every 30 s while a layer of it is not on the card (0.92; before: under 85 %), when 15 % more or all of it would fit, `quiet` lists who
comes first, `settled` lets go a message the chat held (`ChatSession.model_is_back`). How strongly a model is asked to think: `llm/thinking.strength`.

## Arnold's record of itself (`record/`, 0.63)

What Arnold says about itself comes from entries written by hand, never from a model's guess:

* `story.py` (chapters), `decisions.py` (decisions and what was left behind), `parts.py`, `ahead.py` (next steps, proposals,
  scope); the versions come from `core/about.py`. Every entry has a plain text, a deep one, and where it matters the reason,
  the cost and what it replaced. `draw.py` builds its diagrams as ordinary visual specs, which pass `checked_proposal`.
  `anatomy.py` knows which part existed at which version, so any past Arnold can be drawn without a stored picture.
* `complete.py` (0.90) is the rule for a new version: what its entry must have. The tests and a hook before a commit ask it.
* `reports/` (0.71) has one file per version since 0.68: a summary, how it works, why, the cost, how it was checked, and its own diagrams.
  `entries._version_entry` merges it with the changelog lines. Written with the skill `version-report`.
* `library.py` copies all of it into `record.db` when the fingerprint of the entries changes, and searches it.
* `desk.py` (0.118) is the one way in for a question about Arnold's state. `asked(text, picks, goes_on)` returns what is wanted: `NEW` (what is new, one version), `STAND` (where it stands) or `NEXT`
  (what comes next), else nothing, and then the models answer. `tell(ask, ...)` returns words, pictures and the buttons below. `card()` is the same state in at most 1000 letters, for the small model
  (`chat._start_opener`). The work of the moment comes from `ahead.SOON`; `complete.missing` asks for it to be looked at with every version (`SOON_FOR`).
* `speak.py` decides whether a message is about Arnold (`subject`), how deep it goes (`depth`), which entries answer it
  (`find`, those called by name first), and fits them to the reader: about 5,500 characters for the big model, 1,500 when it
  is slow or has a small context, 1,100 for the small one. `turn.py` turns the same entries into a `planner.Plan`, so their
  diagrams need no model.
* Two switches, `record.core` and `record.cortex`, decide which model reads it: links on the Overview, switches on the
  Updates page (`ui/updates_page.py`). A question about Arnold is never looked up on the web. Without any model the fitting
  entry is read out as it is written.

## The knowledge vault (`knowledge/`, 0.72)

A folder of Markdown notes that belongs to the owner (`knowledge.path`; empty means `Arnold_Personal_Knowledge_Vault` beside the
program, only with the ordinary data folder, so no test or trial can touch it). **The files are the truth**; all else can be deleted.

    any program -> folder -> watch.py (thread) -> index.sync() -> Changes -> Knowledge.changed (signal) -> tree, note, links, map
    editor / Arnold -> Knowledge.write(path, text, expect) -> files.write -> index.touch() -> the same signal

* `files.py` is the only way to the disk: paths are cleaned and resolved, nothing outside the folder, no junctions, only `.md`; writes go
  to a temporary file that is swapped in; line endings and encoding stay as they were. `expect` is the digest of the text a change was
  made from: if the file differs, `Conflict` is raised and nothing is written. The replaced text goes to `history/`; deleting moves to `.trash`.
* `watch.py` waits on Windows' change notification (quiet for 0.12 s, at most 1 s; a look every 30 s anyway; once a second elsewhere).
* `index.py` compares time and size, reads what differs, recognises renames by content. A write by Arnold is entered at once with its
  digest, so its own echo is no news: there is no loop. FTS5 over sections; links are resolved like Obsidian does (path, name, alias).
* `note.py`: front matter through `yaml.safe_load`; `confidence` as one of six kinds; `stale()` by kind and age or `review:`.
* `graph.py`: groups are folders, or in a flat vault the headings of its index note; what Arnold wrote is a group of its own; force layout in
  the background. `Fact`s (accepted memories without a note) circle the note `gate.place` finds for them, or Arnold's own dot.
* Colours come from `ui/palette.py` (0.83): hue, spread and strength are chosen, lightness is solved so that any two of the eight steps stay
  apart, also for colour-blind eyes. `fit.CATEGORIES` holds steps of the default palette as plain values (a test compares them). A ninth
  group is grey; an order (how sure, how new) is one hue from dim to bright. Never pick a new colour for a group by hand.
* Charts take `palette.CHART` (0.91): the same eight hues, lightness in the middle because a bar fills an area, in an order that keeps
  neighbours and any two of the first four apart. `web/core.js` holds the same eight as `AV.PALETTE`; a test compares them.
* **In a turn (0.73)**, `turn.py` is the only door between the chat and the vault. `may_read(services, reader, kind)`: the switches
  `knowledge.core` and `knowledge.cortex`; an API model only with both `privacy.share_profile_with_api` and `knowledge.share_with_api`.

      message -> turn.command (an order about the notes? done here, no model) -> turn.for_prompt -> recall.find -> <note from="..."> in the prompt
              -> chat.knew (refs) -> route, chain of thought, Overview; message["knowledge"] = refs without words -> "From your notes" under the reply

* `recall.py`: no embedding, no model. A passage needs a name in common with the message, a tag of several words, or a personal question
  sharing its subject; otherwise nothing is given. A short message that goes on ("and why is that?") borrows the one before. Markup, comments
  and invisible characters are removed, lines that look like secrets left out; the note of type `interaction-guide` goes with every
  prompt. "How do you know that?" brings back the passages of the last reply. A slow model or a small context gets less.
* `whose.py` (0.99): whose subject a message is about (owner, somebody else, nobody). What is only said to Arnold ("as I asked you", "you didn't
  show me", "me mostre") is taken out first. Each passage says why it came (`Passage.of`: owner, itself, mention).
* **A drawing** gets notes through `turn.for_drawing`: those of what is drawn, never a mere mention. They go in `Job.notes`, labelled, beside
  `Job.answer`; never put them in `answer`, which the engine takes for the truth about the question. `desk.told_from_notes` keeps such visuals from an online model.
* `scribe.py` (0.82) makes a note from the conversation, only when the whole message orders it (`wish`). `ChatSession._note_turn` asks the
  model for data (`SCHEMA`), `read` cleans it, `write` sends every line through `gate.sensitive`, links known names, and creates the file in
  `From Arnold/`. `as_it_was` is the way without a model. `Note.by_arnold` tells such notes from the owner's.
* `own.py` (0.116) keeps Arnold's own notes (folder `Arnold`, front matter `keeper: arnold`) in step with the memory, which stays the truth. `MemoryStore.on_change` -> 0.7 s -> `write_out`;
  a change in the folder -> 12 quiet seconds -> `take_in` (changed, taken out, added lines), then `write_out`. A line ends in `^m12` (memory 12) or `^t4` (left open). `knowledge/own.json` holds what each line said
  when it was last written: only a line that differs from it was changed by the owner. `brain:` names the memory the numbers belong to; lines of another one are learned, never counted as taken out. A missing note is
  written again. Written without an earlier version, and what is forgotten leaves the earlier versions too.
* `mend.py` (0.116): after a correction (`learn` returns `old`), lines of the owner's that give the old answer become one proposal of the kind `MEND`; "yes" or the button changes them all.
* A told fact without a fitting note of the owner's is no proposal any more while `knowledge.own` is on; one that came up again and again (`keeper.lasting`) is offered as a new note (`own.YOURS`).
* `gate.py` judges a statement: new, known, against another line, sensitive, refused (passwords, documents, accounts), passing. Only what
  the owner dictates is written at once; what was learned in the chat becomes a proposal (`proposals.json`), and a no is remembered.
  Lines go under "Noted by Arnold" with their origin and date, every write is in `written.jsonl` and the text before it in `history/`.
* `review.py` compares notes with each other and finds the old, the open, the missing and the contradictory. It changes nothing.
* `pictures.py` (0.95): a picture is a file of the vault, named in the note as Obsidian does (`![[Name.jpg]]`, `*Caption. Source.*` under it).
  `visual.images.redraw` makes every one anew from its pixels before `Files.add_picture` keeps it; nothing is replaced. A reply that holds such
  a line shows the file (`blocks.BlockView.look_in`), and can name nothing outside the vault. `find` serves "show me a picture of" before the web.
* A photograph that is asked for (0.97): `visual/photos.py` reads whom the message means (its words, then the conversation), `visual/finder.py` takes the lead
  picture of the one article whose title carries that name, and only then is anything said: by `photos.words_for`, or by the model, which is told what was
  found. The reply keeps the look (`message["picture"]`), so a later "why?" is answered from it.
* `aloud.py` (0.96): a note as it is said, with every letter in its place. `SpeechDirector.read` takes any text in pieces, four sentences ahead.
* `ui/note_editor.py` never drops words: autosave off the window's thread, a bar for conflicts, `rescue()` writes beside the note when
  Arnold closes during one. Notes are shown as data: no HTML, pictures only from the vault, only http(s) and mailto links leave it.

## Earlier conversations (`past/`, 0.102)

      message -> search.asks (about earlier chats? which words, which days?) -> search.find -> turn.look -> beside the message in the prompt

* No model takes part before the answer. `asks` is a list of wordings in two languages with counterexamples in the tests; `core/clock.span` reads the days.
* `find` searches the event log (FTS5) for exchanges. A word weighs by how rare it is in the log; one that nobody ever said weighs most and counts
  against every find, so an unknown subject finds nothing instead of something similar. The open chat is left out; a chat off the record is not in the log.
* The text stands beside the message, not in the system prompt: the server keeps what it has read of the prompt. It says who spoke, when and in
  which chat, and that Arnold's own earlier words are no proof.
* On such a turn the small model gives no first take and the web is not searched. The reply keeps the places (`message["past"]`) for the source line.
* Other words for the same thing, and the other language, are found by `meaning.py` when its model is there (0.105).

### Search by meaning (`past/meaning.py`, 0.105)

* A third `LlamaServer` (`--embeddings --pooling mean`, no layer on the card, 4 threads) with the model the owner fetched on the Memory page. `choose_model` takes the one named in `memory.meaning_model`, else the first of the family.
* Table `meaning(kind, ref, mark, v)` in `arnold.db`: `said`, `asked`, `replied` (by the event of the question), `fact`, `note`. `mark` is a fingerprint of the text: a changed text is read again. Triggers delete the numbers with their event or memory.
* `work` reads 12 texts at a time, never while a reply is written. `vector` waits 0.45 s at most in a turn.
* `about` is what a turn asks: nothing for a message without an open question (`meant.open_question`), else what is over the bar (0.70, 0.73, 0.78) and near the best one. Near repetitions count once. `past/turn` takes `said`, `knowledge/turn` takes `note`.

### Finished chats (`past/keeper.py`, 0.106)

* `Keeper.look` runs once a minute; `quiet` asks for a local model that is awake, five minutes without a word or a key, and nobody else at work. `touch` (a key, a message) cancels the request at once.
* One request for each chat in `unread_chats` (the oldest first, so that what was said later has the last word), at most 9,000 letters, `json_schema`, no thinking, `what="keeper"`.
* `check` turns the answer into facts, a card and open things. Everything in it needs a quote from an event of the owner. `memories.origin = "concluded"`; `supersedes` counts only once a memory is accepted, and rejecting it gives the old one back.
* Tables `cards` (how far a chat was read, summary, decisions) and `threads` (open things, with their event). They go with the chat (`forget_conversation`, a trigger, a foreign key).
* `past/turn`: `_still_open` answers "what is still open?", `_in_short` puts the cards of a time beside the quotes, `to_greet_with` gives the greeting one open thing, once.

### Unasked, and the diary (0.107)

* `turn._look` asks in this order: what is open, the diary (`search.asks_about_us`), a question about earlier talks, `_told` (only where something is asked), `_held` (an earlier opinion), `_by_itself` (anything else). The last three only for a local model or by the switch for what is asked; the diary, `_held` and `_by_itself` never for an online one.
* `_by_itself`: `search.named` or `meaning.near(SAID)`; then `shares_a_name`, or a stem in common that is neither in `EVERYDAY` nor `common`. What the chat had already (`past` of its messages) and `store.left_out()` are skipped. Threads of the same event go along.
* `keeper._one`: when no chat is unread, `day_to_write` gives the oldest day of the last 30 without a page; `check_page` judges sentence by sentence; `keep_page` refuses when an event of the day is gone meanwhile.
* `forget_conversation` deletes the pages of the days of that chat, and the keeper writes them again from what is left. A page the owner erased keeps an empty row, so it is not written again.

### Which facts a message gets (0.108)

* `turn_prompt.facts_for` -> `learn.recall` -> `learn.relevant_facts(facts, asked, near)`: the only place that decides it. `near` comes from `past/turn.facts_near` (`Meaning.near`, kind `FACT`), empty without the search model.
* Remark: none (`_by_itself` decides). Question about the world: a name, a thing with an article that is known ("the boat"), or two telling words. Question about the owner: telling words, meaning, then the nearest until `ROOM`.
* A telling word is not in `EVERYDAY` and stands in at most a tenth of the facts. `_OTHERS`: what is said of people outside the household is not the owner's, except for presents.

### What changed since (0.110)

* `keeper._known` gives the model the facts near the chat (meaning, words) and the newest, at most `KNOWN`; `_open` does the same for open things. The form stands in the prompt: without it the model thought aloud about it.
* `memory.with_before` writes the replaced fact behind the new one, `holds_now` takes it off for every comparison. The trigger `before_of_memory` clears it when the old memory is deleted, whichever way.
* `store.since()` maps an event to what holds now; `past/turn._since` writes that, or "done or given up since", beside a quote. `turn.tongue` hints at the language when the quotes are in the other one, `clock.week_in` glosses the weekdays.
* `answer_now`: `thinks_inside` and `echoes` ask again with thinking, `without_afterthought` cuts the end off. `echoes` also reads the first line while it is written. After a refusal and a thought without an end, `_last_try` takes what comes.
* `learn.relevant_facts`: when a question names nobody (`_SOMEBODY`), what is so of others counts 0.3 less and never as the answer; `_WORK` is a bridge like food and presents; a fact without a number is as near as the last that has one.

### The search model as a part (0.114)

* `Meaning.start` takes `choose_model` (the chosen one, else the tested family), `way_of` (the words, pooling and number of dimensions of its family) and `_place` (processor, or the card with `ROOM_MB` left over).
* A model that is not `tested`: `measure` on `CHECK` gives the mean and the spread of strangers, `on_scale` maps a nearness to EmbeddingGemma 2's scale, so `BAR`, `BAR_OWN` and the others stay one set. Under `ENOUGH` hits it is not used (`state` "failed").
* `_run` counts the starts: a batch read by the last model is not kept under the next. `store.meanings_by(model, dimensions)` drops the old numbers.
* Overview: `Node.core=False` and `beside` send the line to the Hippocampus. `compat.searches` keeps search models out of both minds' lists.

## What a message means (`core/meant.py`, 0.104)

* `parts` cuts a message into sentences (a request behind a comma is one of its own); `tells`, `asks` and `about_owner` say what each is. Pure, English and Portuguese.
* `visual/planner.decide` reads `asked_for` (the message without its remarks); `knowledge/scribe.wish` and `told_with` find a note order in one sentence and its matter in the others;
  `past/turn._told` looks up what the owner told once when a question is about them, and counts only what they told, never what they asked.
* A begun reply (`llm/answer_now.py`) is held back while it may be a thought (`aloud`) or a recital of its instructions (`recites`), and asked for again when it is one. An empty one is begun once more;
  `EMPTY_TURNS` such turns in a row end the way until the next start.

### Orders (`core/orders.py`, `llm/judge.py`, 0.109)

* `chat._send` -> `scribe.wish`, `turn.command` (plain wordings) -> `orders.by_rules` (plain drawings, refusals) -> `orders.doubtful` -> `Judge.ask` -> `chat._go_on(order)`. The judge is asynchronous; `busy` holds meanwhile, and stopping leaves the message unsent.
* `Judge.may`: local, awake, at least half of the layers on the card, not late twice. `orders.question` puts the message in quotes as something to sort; the grammar allows three words; `orders.read` reads the trust from the first token.
* `planner.decide(ordered=)`: sure, and the visual is explicit or not; leaning, and the rules must want it too; `refused`, and no visual is made after the answer either. With a visual on the stage only the rules for edits count.
* `message["offer"]` ("note", "draw") is the button; `take_offer` says the plain words for the owner; the next message withdraws it.

## The evidence (`core/evidence.py`, 0.103)

* `Evidence` listens to `ChatClient.sent` (every request of the chat, the composer, the studio and reading ahead, each with `what` it is for),
  `chat.decided` (which rule took the message), the three visual signals and `MindWatcher`. It writes a JSON line when a thing is finished.
* A request's messages are kept once: what it shares with the request before stands as `{"as": id, "first": n, "and": [...]}`.
* `_write` asks for each line whether the conversation still exists and is on the record. `chat._forget` deletes the file. `reasoning.mode` "api" writes nothing.
* The vault: from the first request that carries it, the words of that conversation are withheld for good, because later prompts repeat earlier replies.
* `scripts/read_evidence.py` reads it. Nothing under `ui/` may (`tests/test_evidence.py`).

## The chain of thought (`core/mind.py`, 0.64)

* `MindWatcher` follows signals the chat and the speech director send anyway (`turn_started`, `recalled`, `consulted`,
  `request_started`, `thinking`, `searching`, `message_updated`, `visual_busy`, ...) and keeps a `Trace` per reply: events in
  order, each with its second. The last 24 stay in memory; thoughts are written neither to the conversation nor to a log, only to the evidence (next section).
* `core/thoughts.py` cuts running text into ideas without a model: the kind from the words that turn a thought ("wait",
  "alternatively", "so"; English and Portuguese), the name from the sentence itself.
* `Mind` reads a trace as far as it goes and holds the map: nodes, links, and *beats*, what has just happened (appears, joins,
  a spark, lights up, merges). It knows no positions and no colours. At most 13 ideas stand on it; then the least used one
  joins its nearest.
* `ui/mind_view.py` arranges and paints it (`QPainter`, no second web view): repulsion, springs, a place each kind likes,
  a third coordinate that `flat` presses into the plane. It ticks while a turn runs, something moves or a hand is on it.
  `ui/thought_panel.py` shows the steps in words (`ui/blocks.py`: only the block that changed is laid out again;
  `ui/codetext.py`: code in colour) and holds the map; `SideHost` puts the panel beside the stage. Closed, nothing runs.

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

### Look and loading (0.65)

* `ui/theme.py` is the only list of sizes and colours; `tests/test_look.py` reads the sources of `ui/` and fails on a corner size
  that is not on it and on stock web colours. `ui/typeface.py` hands the bundled font files to Qt once per process, from bytes.
* `ui/forms.py`: `Group.add(name, control)` makes a `Row`; a row leaves with its control and a note with its last word, so pages
  hide and show controls and never rows. `ui/lists.py` draws an item's first line large and the rest small; the item keeps plain
  text. `widgets.flow` breaks buttons into a second line, `widgets.OneLine` shortens paths, `widgets.Choice` ends in "…".
* `ui/skeleton.py`: a shape is a function (width, count) → blocks; the light is read from `motion.clock` and is off when the
  widget is hidden or motion is reduced. The Models page keeps "a search is under way" as a state, so that other events do not
  replace the placeholders with an empty list.
* `ui/boot.py`: `app.main` opens `BootWindow` right after the theme, from `config.json` alone; `step()` is called between imports,
  services and pages and only repaints (no event reaches a half-built window); `leave()` fades it out. If it cannot be shown,
  Arnold starts without it.

### What is over leaves by itself (0.68)

A child process, a request or a server that is over goes through `core/qtlife.retire(obj)`, never through a bare `deleteLater()`:
it first moves to a neutral parent. Otherwise a connection that holds the last reference to its owner lets the owner die inside
the child's destructor and delete it again, which aborts the process. `tests/test_qtlife.py` runs each case in its own process.

### Kept pictures (0.68)

* `ui/blit.py`: an image that carries a `devicePixelRatio` goes through Qt's scaling code on screens at 125 to 200 % although no
  pixel changes its size (2.0 ms for 2700 x 1491 pixels, 0.2 to 0.6 ms without). What is painted in every frame is kept with
  `plain(image)` and drawn with `blit(p, at, image, ratio)`, on whole pixels.
* The window is shown through Direct3D as soon as it holds a web view (Qt's choice): each changed area is uploaded as a texture,
  about 5.5 ms for a whole Overview at 2700 x 1491. So the size of an update counts, not only what is painted in it.
* `overview_page.TopologyCanvas`: while the view is dragged the map is one picture (`_paint_sheet`) and its clock stands still
  (`_held_at`); a change of what it shows, or a zoom, makes it anew. `glass.Frost` puts tint and sheen on the small blurred image.
* `eye/renderer.py`: `paint_ground` (canvas, atmosphere, dither) is one opaque picture; `_paint_kept_shell` draws the rays again
  only when an end has moved by a quarter of a device pixel.
* Measure in the real window: `scripts/window_check.py`. Offscreen runs show neither the upload nor the scaling.

### Formulas, tables and code in a reply (0.66)

* `maths/` has no Qt in it. `find.formulas(text, more)` tells formulas from money and code (`more`: the text is still being
  written); `tex.parse` makes a tree of one and never fails; `speech.say` turns the tree into words (English, Portuguese; past 46
  words it only says that the formula is on the screen); `plain` writes it on one line for labels.
* `ui/formula.py` lays the tree out by TeX's rules with the KaTeX letters in `maths/fonts/` and keeps the result
  (`lay(source, px, display)`). Unknown commands are shown as written. Nothing in a formula can load, link or run anything.
* `ui/prose.py`: a paragraph is a `QTextLayout`; a formula takes the place of one unbreakable space whose letter spacing is the
  formula's width, and the line's height is set by hand. Every letter keeps its offset in the source, so `set_heard` only paints
  (what is not heard yet is paler) and never lays out. `ui/wide.py` holds equations and tables, `ui/codetext.py` listings.
* `ui/blocks.py` cuts a reply into blocks and updates the ones that changed; while streaming it holds back what cannot be judged
  yet (half a formula in a sentence, a table's first line, the language of a listing). Used by the chat, the floating chat and the
  chain of thought. `ui/mdlite.py` only finds the ```` ```diagram ```` blocks of older replies.
* `voice/segmenter.py` never cuts inside a formula, reads it with `maths.speech`, and says a table's headings instead of its cells.

## Visual answers (`visual/`, `ui/visual_host.py`, `ui/visual_controller.py`)

Arnold can answer with interactive visuals beside its words. Spec v2 has 25 kinds: `graph`
(flowchart, cycle, tree, mind map, network), `chart` and `orbit` (v1, kept), `plot` (80 chart
types: 28 on ECharts, 52 described in `charts.py`, 49 of them drawn on d3 in `forms*.js`), `globe` and `map` (Natural Earth countries, capitals, arcs), `scene` (solar
system, basic 3D shapes, atoms, molecules, models built from solids, surfaces z = f(x, y)), `sim` (double slit, pendulum, projectile, vectorscope,
harmonics, spring, wave), `stats`, `timeline`, `compare`, `proportion`, `code` (a code listing, shown
as text), `image` (web pictures and generated images: the spec carries content references only, the bytes
go through `VisualHost._send_images`), the eight of 0.59 and the two of 0.60 (below), and `board` (2–4 panels
shown side by side, in a grid or as pages, re-laid out with an animation when the window size
changes). Setting `visual.mode`: `auto` (default since v2: a visual when it helps, not for prices,
single facts, greetings, arithmetic or code), `request` (only when asked or for process
questions), `off`. The same rules apply to a local model and an API profile; every visual request
to a model is counted (an API request is billed).

* **The kinds of 0.59.** `lab` names one of the 55 live labs and its settings; `dynamics` holds written rates of
  change (`expr.py`: a small formula language read the same way in Python and in the page, `expr.js`), solved in
  the page; `math` worked steps in TeX and an optional plot; `motion` objects and timed steps of an animation;
  `lesson` steps to read and answer; `logic` inputs and boolean outputs (`logic_expr.py`); `sheet` columns, rows
  and column formulas; `calendar` a month of events. Schema, checks beyond it (`kinds.py`), the model's request
  and its pattern (`kind_catalog.py`), the tolerant reader (`kind_normalize.py`) and what needs no model
  (`builders.py`: circuits, months, equations, pasted tables) sit in their own files.
* **Labs** (`lab_catalog.py`, `labs.py`, `web/r_lab.js`, `web/labs_*.js`). The catalogue (title, summary, controls,
  presets, texts, code listing, words that lead to it) is written once in Python and embedded in the page by the
  build; the engine of each lab registers itself with `AV.lab(id, make)`. A lab named outright is shown at once
  without a model; a lab that helps an explanation is shown beside it.
* **The kinds of 0.60.** `space` (`space.py`, `web/space.js`, `web/r_space.js`): a flat or 3D scene whose objects are
  formulas (curves, surfaces, particles, arrows, fields) over the user's sliders and, when it has state, over solved
  rates of change. `system` (`system.py`, `web/r_system.js`): parts with a small picture each, links, groups and one or
  more ways through them; a light walks the steps, figures count along, the user's hand on the step slider stops it.
* **One set per reply** (`sets.py`, `ensemble.py`, `records.py`). What a reply shows is one record: a visual, or a board
  of up to four views. `ensemble.companions` works out further views from the first one by code, never by a model.
  A visual a model finishes later joins the set as the record's next revision; the page adds the view and leaves the
  others alone (`growth` in `core.js`). Only a lesson, a picture or a full set gives a second record
  (`message["visuals"]`, at most six). `ui/visual_cards.py` shows a card per record; the miniature is painted from the
  visual's own data (`ui/visual_sketch.py`). `onstage.choose` settles which view a message is about.
* **The stage follows the words** (`tours.py`, `story.py`, `VisualController`). A beat is a place in the reply, a view and
  a simulation's settings. A guided tour brings its beats; for a model's answer they are read from its sentences. They
  play as the voice reaches them (or at a reading pace), and reach the page as one checked command (`beatRequested`).
  Names light up by themselves: `story.mentions` finds the parts of the picture that the reply names, again whenever the reply
  has grown, and the voice's place chooses the part (`_advance_cues`). In a `system` the page moves the light to the next step
  at that part and holds it (`focus` in `r_system.js`); what the user selects never moves the light.
* **Ways for the links (0.68).** `lay()` in `r_system.js` first tries curves; a link whose best curve still meets a part or leaves
  the stage takes a way from `AV.lanes` (`web/lanes.js`): the cheapest one along the lanes beside the parts (length, turns, lanes in
  use, group names), drawn with round corners by `AV.rounded`. `named()` then finds a free place for the word of each link, once per
  layout. `inst.geometry()` reports parts, ways and words, so tests can count what meets. At most 2.4 ms for 18 parts.
* **Large drawings on the graphics card (0.67).** `web/earth.js`: `AV.earthMesh` cuts the countries into triangles in slices of
  a few milliseconds and keeps them for the page's life; `AV.earth` draws land, borders, selection and glow of the globe and of
  the flat map with the projection in the shader, and fades from the light outlines to the detailed ones. `r_geo.js` keeps
  labels, arcs and hit tests, and its 2D drawing for computers without WebGL 2. `AV.threads` in `gl.js` draws thousands of short
  lines as instanced quads (the `vector_field` lab).
* **What a message says about visuals** (`asks.py`) is read before any subject: any visual, another one, a missing one,
  or only praise. A lab asked for by name, "something cool" and "another one" are answered by a guided tour without a
  model. An answer that shows nothing is told what is really on the stage (`onstage.stage_note`).
* **The code panel** (`web/codegen.js`, `web/kit.js`) writes listings from the spec (matplotlib, pandas, SciPy,
  Manim, Mermaid, LaTeX, CSV, ICS and others) and shows the engine's own source and the data. It is text: nothing
  in it is run by Arnold.
* **One turn, three channels.** The reply text streams and is spoken as before; the visual is a
  separate validated JSON spec attached to the same assistant message. No JSON, tool arguments or
  bracketed context notes ever reach the transcript or the voice.
* **The model only talks.** With visuals on, the system prompt says the model answers in words
  only, never describes a picture it imagines, and never tells the user it cannot show or draw
  something (the app draws separately). Echoed notes and "[Screen shows …]" claims are masked by
  `visual/claims.py` in view, voice, history replay and composer input.
* **Stage 1, no model** (`planner.plan`, `choose.suggest`): edits of the visual on screen ("as
  bars", "as a donut", "on a flat map", "change the wavelength to 600") are applied locally;
  numbers the user wrote become a chart with the exact values; model-free templates draw at once:
  globe/map from named countries (`geo.py`), solar system and planets, atoms of all 118 elements
  (`templates.ELEMENTS`, shells by Madelung order with exceptions), basic shapes, the seven
  simulations, function plots and surfaces from a safe expression compiler (`templates.compile_expr`,
  `compile_expr2`: a whitelist of operators, functions and constants; nothing is evaluated by Python),
  and molecules named or written as a formula (`chem.MOLECULES`: 62 molecules from SMILES, laid out
  in 3D with VSEPR geometry). Cue words score every catalog type (English and Portuguese); single
  facts and prices are gated out.
* **Stage 2, with the model** (`composer.VisualComposer.run`): an explicit request ("show me", "draw",
  "plot") is drawn *before* the answer, which is then told what is on screen (or that nothing could be
  drawn); otherwise the pass runs after the answer. If the cues are not enough, one
  small *decide* request picks visual yes/no and up to 3 types from `catalog.CATALOG` (114 types);
  then one narrow-schema request per panel (`response_format` json_schema of that type only;
  a plain retry if the backend refuses it). At most 6 requests per turn; one repair per panel;
  a board keeps the panels that succeeded. Structured requests switch a reasoning model's thinking
  off (`enable_thinking: false` when the GGUF template supports it); answers get a thinking allowance
  on top of Max tokens (`chat.THINK_ALLOWANCE`).
* **Who writes it** (`router.py`, `desk.py`): each panel is estimated (nothing, a short list, a diagram, a design) and goes to
  the smallest hand that can do it: no model, the Conversational Cortex, the model that answers, or the API profile named in
  `visual.frontier_profile`. A failed panel goes one hand up. The desk decides what that profile may see: no vault value, no
  memory about the user, not their name; it is never a stand-in for a local model that is not loaded.
* **In the background** (`ideas.py`, `studio.py`, `desk.py`): when the chat is quiet the studio writes richer visuals of the last
  answers, one at a time, and those the user asked for "in the background". A turn pauses it at once. A finished one is attached
  to its reply in its own conversation (`new` until opened) and announced by `VisualDesk.finished`; nothing Arnold thought of opens
  by itself. `Job.settled` marks forms that were chosen for the subject, so that the fit check does not second-guess them.
* **Tolerant reading** (`lenient.py`, `normalize.py`): model text is parsed as data, never run:
  `<think>`, fences, comments, single/smart quotes, unquoted keys, `=`/`=>`, missing or trailing
  commas, Python literals, truncated output; depth ≤ 40, 200 000 characters. Numbers accept
  thousands separators, European decimals, currency, %, k/M/B and million/bilhão; chart-type and
  field names are fuzzy-matched to the catalog. Then `choose.refine_plot` corrects the chart type
  to the data (too many slices → donut or treemap, negatives out of pies and stacks, unordered
  categories out of lines, two points per series → dumbbell, a single percentage → gauge, ...).
* **The best form** (`best.py`, after `refine_plot`, never for a type the user named): `facts` (time or names, how many, how far
  apart, adds up to 100, holds, ranks, low/high, value/target...) and `wants` (what the question asks: change, rank, share,
  target, range, opinion...) give each form points; `possible` drops what `charts.check` refuses; the chart already chosen
  gives way only to one that is `STAYS` (2 points) better. `PLAYFUL` forms (round bars, streams, cells) are never picked
  alone, `MEANT` ones never replaced. The reason goes into `spec["why"]` and the tooltip of the chart's menu. `convert` pours
  the same figures into another shape without changing one. `map_style` does the same for maps (heat, equal blocks).
* **A new chart type**: an entry in `charts.CHARTS` (shape, name, use, words, schema), the enum in `visual.schema.json`, a drawing
  `AV.shape(id, draw)` in a `forms*.js` file (`P.on(mark, i, title, lines)` makes a mark pickable), scores in `best.py`, a
  fixture `plot_<id>.json`, a build. `tests/test_charts.py` names what is missing.
* **Nothing invented.** Missing values are dropped (row or category), never interpolated;
  unknown countries and looping sankey links are dropped; model figures carry "Approximate
  figures from the model's knowledge; not verified", the user's own "Values from your message",
  examples "Illustrative example". More than 20 graph nodes is repaired, and cut only on the
  last attempt.
* **Validation** (`spec.checked_proposal`, also re-run on every stored visual before it is shown):
  the schema (`visual/visual.schema.json`, 25 branches) plus per-kind semantics (series lengths,
  unique labels, parts ≥ 0, boxplot order, gauge range, acyclic sankey, existing country ids,
  electrons = protons, ...), unknown keys, duplicate ids, dangling edges, non-finite numbers,
  markup, control characters, URLs, 64 KB per visual (192 KB per board). The page checks again.
  Only data crosses: never code, chart options, shaders, paths, URLs or callbacks.
* **The page** (`visual/assets/stage.html`, built by `scripts/build_visual_stage.py` from
  `visual/web/` and the pinned libraries: ECharts 6.1, Cytoscape 3.35, three r187, d3 7.9,
  topojson-client 3.1, world-atlas 2.0, KaTeX 0.19, matter-js 0.20, cannon-es 0.20; `tests/test_labs.py` fails when
  a source changed and the page was not rebuilt). `VisualHost` shows it in a `QWebEngineView` over the
  stage with a transparent background, an off-the-record profile of its own, a request
  interceptor that allows exactly the stage file, no navigation after the first load, no windows,
  downloads, permissions, clipboard, storage or audio, a CSP with one SHA-256 per script and
  `connect-src 'none'`, and Chromium's normal sandbox. A web view is not a security boundary by
  itself; the boundary is that the page receives only validated data and can send back only
  five event types (select, close, change, page, history), each type-, size- and revision-checked by the host (item ids are checked
  against `spec.item_ids`, which mirrors the page's ids for every kind).
* **Window**: the web view makes Qt recreate the native window; a hidden composition anchor
  created before `show()` (`winframe.prepare_composition`) and re-installing the frame on
  `WinIdChange` keep the custom frame, so no white border or broken resize.
* **Life cycle**: every request has a revision; the stage hands off only after `rendered` for
  the current revision; a failure or crash keeps the last usable view and the text answer. A
  closed visual is disposed in the page and the page frozen.
* **Conversation** (`VisualController`): a visual's card reopens it from the saved
  spec (also after a restart, offline, no model). A new subject replaces the visual on screen.
  A follow-up that refers to the visual first queries a fresh snapshot of the page (selection,
  slider values; 400 ms limit) and sends only that verified context; clicks alone never reach a
  model. Items are highlighted as the real playback reaches the words naming them.

## Words, files and servers from outside (0.100)

* `core/untrusted.py` reads a page's lines as they were meant (look-alike letters, slips, spaces, backwards, Base64, five languages) and takes
  orders to a model out; `without_orders` is the narrow half for the owner's notes. It is a list of patterns: of 48 attacks it had never
  seen it held 25. What protects is the fence (`websearch.prompt_block`) and that no reply can act by itself. Never give a reply such a power because the filter exists.
* `core/net.py` is the only place that builds a `QNetworkRequest`: no redirect is followed, for it would take the key and the conversation along.
* `core/websearch.py` checks the address again at the connection (`_connect_public`), so a name that changes after the check reaches nothing private.
* `ui/widgets.text_label` instead of `QLabel(`, `as_text` for tooltips and message boxes: a bare label opens files that a text names.
* `core/learn._own_words`: quoted, pasted and handed-over text teaches nothing.
* A store leaves out an entry that it cannot read and keeps the others.
* `scripts/find_duplicates.py` compares functions as vectors of their syntax tree (`--unused`: functions nobody calls). `tests/test_duplicates.py` runs it.

## Tests

`tests/` (2416 tests at 0.59) run against temporary data dirs, an empty HF cache, no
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
