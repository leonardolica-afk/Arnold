# Arnold: handoff (2026-12-29, brought to 0.118 on 2027-01-01)

This page is for a session that knows nothing of the work before it: what Arnold is, where it stands at 0.118, what the owner asked for,
how each thing was checked, what comes next, and which mistakes not to repeat.

Earlier handoffs: `docs/history/HANDOFF-2026-12-28.md` (0.69; its sections 4 to 6 still hold and are not repeated here), and older ones beside it.

**The one thing to know first:** when Arnold is slow, look at **how many layers of the big model are on the graphics card**. That is
decided once, when the model loads, by what other programs hold in that second. The same file wrote about 42 tokens a second with
65 of 65 layers there and under 3 with 13. Since 0.78 Arnold measures and says this, since 0.79 it loads the model again by itself when there is room. The first real log then
showed the second cause: **a model that goes on thinking after it was told to stop** (first words after 58 to 86 s). 0.79 asks for less thinking. The next log (0.80, read on 2026-12-29) says
that this is not enough: 19 and 57 s of thinking in two replies. On 2026-12-29 the source of llama.cpp showed why: for this family of models **the
thinking budget and the order to stop do nothing**, although the server answers "success". 0.88 begins the reply for the model instead, where it shall
not think at all. The trial with the real model
ran on 2026-12-30; since 0.89 short, easy questions are answered this way too: section 3.1. Each server on the processor also held 172 MB of the card for nothing
until 0.114 (the load report opened the card to describe it); how many layers that brings back in real use has not been seen.

---

## 0. Pick it up in five minutes

| | |
|---|---|
| Repository | https://github.com/leonardolica-afk/Arnold (**public**, no licence yet) |
| Work branch | **`claude/sweet-mendel-ohfal2`**, open as **PR #2 into `ui-polish`** (122 commits on top of it) |
| Other branches | `main` = tag `v0.01-pre-alpha`; `ui-polish` = `e7f3ab1`; `origin/claude/project-thread-4ryn1l` = the vault's password; carried over in 0.80, the branch can go |
| Code | one commit for each version from 0.84 on, pushed up to 0.118 on 2027-01-01; later ones are local until the owner says push; ask `git status -sb` |
| Version | 0.118 pre-alpha, 2027-01-01. The source of truth is `src/arnold/core/about.py` |
| Machine | Windows 11 Pro; Ryzen 9 5900X (24 threads); 96 GB RAM; RTX 4070 Ti 12 GB; 3840 × 2160 at 120 Hz, scale 150 % |
| Project folder | `C:\Users\Lica\OneDrive\Área de Trabalho\Arnold`. The "Á" matters |
| Last full suite | **6990 of 6990 passed**, 16 processes (`scripts/run_tests.py`, 2027-01-01) |

**Reading order:** `docs/PRIORITIES.md` (the skill `recurring-limits` runs first); this page; `docs/ROADMAP.md` (stages A to G up to 1.0); `AGENTS.md`; `CLAUDE.md`;
`docs/STATUS.md`, checkpoints (cw) to (dk) for the newest work, (bo) to (cv) for what came before; `docs/ARCHITECTURE.md` for the part you touch.

**A first message for the next session:**

> Run recurring-limits, then read HANDOFF.md, docs/ROADMAP.md, AGENTS.md and CLAUDE.md. Stay on `claude/sweet-mendel-ohfal2`. I restarted
> Arnold and used 0.118 for a while: go through the checks of 3.0 in my newest conversation and the log, then go on with the slow first
> word (3.1). This is what I noticed on the screen: ...

---

## 1. The current goal

**The newest request (2027-01-01, second), shortened:** *a direct question for the newest update must be quick and come from Arnold Updates; the small model knows the state, the past steps and the next; the open note stays lit
on the map; the logs move into Updates; a rail without names; calmer text; links from Arnold's notes to the talk; a plan for a browser like Comet; a view on Blood; push.* All built in 0.118 except the browser, which is a
plan that waits for three decisions of the owner (at the end of `docs/superpowers/specs/2027-01-01-browser-beside-the-chat-design.md`). Blood: not now (it is before its alpha, and the waiting is the models', not Arnold's code).

The request before it:

**The newest request (2027-01-01), shortened:** *read my last conversation; this session is for making Arnold able to create its own knowledge: a corrected favourite has to become a memory,
ideally in a note of favourites, and Arnold must not stand alone on the map; make the repository private; read all past conversations and add Arnold's notes from them; go on with the slow first word.*

| asked | state | version | checked how |
|---|---|---|---|
| A correction is kept, in the memory and (after a yes) in the owner's notes | done | 0.116 | real models, an invented person; 66+ tests |
| Notes of Arnold's own, by subject, in the folder `Arnold`; no permission there, always in the owner's notes | done, kept in step both ways | 0.116 | tests, pictures; not the real window |
| The same from all past conversations | done on the owner's computer on 2027-01-01, by hand through Arnold's own code, with a backup beside the data folder (`Arnold-backups`) | - | read again afterwards: no note of the owner's changed |
| The slow first word | web searches and "show me" answer without a thought when the question is easy | 0.117 | `begun_trial.py`, real models |
| The repository private | **open**: needs the owner's `gh auth login` on this computer, then `gh repo edit --visibility private` | - | |

The owner's requests since the handoff of 2026-12-28, shortened. The owner has talked with versions up to 0.110 (18 replies measured there); nobody has used 0.111 to 0.114 in the real window.

**The newest request (2026-12-31), shortened:** *read my last conversation with Arnold, find the problems, judge Arnold's own explanations, plan, mend, run the tests; it struggles to show me its
updates; it gets few pictures from the web; what is the 309 MB model, and can it be a part in the Overview?* Done in four versions; the last four rows of the second table.

| asked | state | version | checked how |
|---|---|---|---|
| The Core inspector drawn like the hardware panel, an iris that does not lag, a report for every version | done | 0.70, 0.71 | tests, pictures |
| A knowledge vault that works beside Obsidian; both minds read it, a keeper decides what is written back | done | 0.72, 0.73 | tests; Obsidian beside it unseen |
| Many more chart types, and the best one chosen for the data | done, 80 types | 0.74 | every type drawn and looked at |
| Hardware panel: nothing cut, resizable, dockable, usage first; a thinking knob; calmer text; the model in a bubble with all parts of Arnold | done | 0.75 | tests, pictures at four widths |
| Logos for the makers; models as cards: grid, carousel, hero, list; no stutter | done, 61 logos | 0.76 | measured offscreen, pictures |
| A library of everything Arnold can draw | done, 168 cards | 0.77 | a test for each, pictures |
| A skill that reads the last conversations and orders the work | done | 0.77 | run on the real log |
| Arnold's access to its own performance, expected values, scores, a registry, telling problems at once, a direct test | done | 0.78 | tests with scripted figures, pictures |
| HANDOFF, CLAUDE, AGENTS; commit and push; thoughts on what is next | this page, section 10 | 0.78 | |
| "Go on with that": speed first, then the vault's password | done | 0.79, 0.80 | tests; the cause read from the real log |
| Let the big model begin to read before the small one has finished, if it makes sense; propose something better if there is | done, and a better one proposed (3.1) | 0.81 | tests with a scripted server; the cache measured with a model of random weights, not with a real one |
| Arnold makes notes from the conversation when told to ("note this", "create me a note") | done | 0.82 | tests with invented conversations; no real model has written one yet |
| The map beside the note, visible by default; better visuals and movement; what Arnold noted by itself on the same map in another way | done | 0.83 | tests, pictures of an invented vault at three widths |
| A balanced palette by proven rules, a menu with presets and own colours | done, five presets and an own one | 0.83 | distances computed and held by tests, pictures |
| The Settings label larger; model cards tinted by their kind | done | 0.83 | tests, pictures of all four views |

The request of 2026-12-29, shortened: *finish phase one in small steps, smaller pieces given to agents; keep the owner and Arnold informed; a log and prepared
visuals for every version, sorted into sections; update this page, commit and push.* It is the harness for a road to 1.0: the same assistant as the large ones, but
local, open and configurable, working with online models through a router, and later operating the computer.

| asked | state | version | checked how |
|---|---|---|---|
| Updates in sections, a roadmap to 1.0 | done, eleven sections, every older note sorted | 0.84 | tests, pictures of the page |
| Ready for Google's and other online models | answers are not cut, the thinking knob works in their words, limits explained and waited for | 0.85 | stand-in server and the official documents. **No real provider was asked** |
| A sense of time | done | 0.86 | tests with a fixed clock; no real model has spoken of it |
| Arnold knows what it can and cannot do | done, 14 abilities and 8 limits with their state | 0.87 | over 300 tests; no real model has used the lines |
| An "Answer now" that works on the big model | done for "Answer now", too long a thought, a greeting and "At once" | 0.88 | source of the server, stand-in server. **The real model was not asked** |
| The history on Updates up to today, and a RULE that every new version ends with its whole entry | done: summary, in depth, every change, pictures, the story; `record/complete.py` asked by the tests and by a hook before `git commit` | 0.90 | tests, pictures of the page; the hook tried on a real commit |
| "Fix them all": the interface list, made from pictures of every page | done, nine points; one was no fault | 0.91 | 13 tests that failed before, pictures; not seen in the running app |
| The missing layers | done: also moves when all of them fit; the panel says what is in the way | 0.92 | stand-in model; no real move seen yet |
| Chat and chain of thought are cut off when made narrow | done: a panel follows its edge while it is dragged, and nothing in a page is wider than what one sees | 0.93 | 4 tests that failed before, pictures at 310 and 330 pixels |
| The knowledge map: a boundary to drag, life while idle, names that leave a crowd | done | 0.94 | 14 tests, pictures at four zooms; its movement was not seen in the running app |
| Pictures in the notes, the chat and on the stage, from the web or the notes | done: paste, drop, file, a piece of the screen, Wikipedia, "Keep in a note", "note this"; "show me a picture of" looks in the notes first | 0.95 | tests, pictures; the three ways through Windows, the web and the stage only with stand-ins |
| A button that reads a note aloud, or only what is chosen | done | 0.96 | 13 tests with a stand-in voice; nobody has heard the real one read a note |
| Why a photograph did not come and strangers came; a reliable cure | done: looks first, speaks after; the right article or none | 0.97 | 153 checks with a stand-in Wikipedia, 104 requests against recorded answers of the real one; the owner got two photographs as they should be |
| "Now X" after a photograph brings X; a complaint is about the one it names | done | 0.98 | 43 checks, the real messages replayed against Wikipedia; not yet tried by the owner |
| Why the owner's own studies were drawn as a film director's; theories, fixes compared | done: whose subject it is, notes never as the answer, the source said | 0.99 | 41 checks, 53 messages compared by single fixes, the real sentence on a copy of the notes; no real model yet |
| Safeguards for pictures; code that stands twice, found by vectors; tests with injections, poisoned data and attacks on the program | done: five holes closed, 4 pairs joined, 13 dead functions removed | 0.100 | attacks and faults with servers on this computer; 25 of 48 unseen orders to a model held, the rest is up to the fence; no real model |
| A memory across conversations: researched, the owner interviewed, a plan of seven steps approved | design in `docs/superpowers/specs/2026-12-30-persistent-memory-design.md`; all seven steps built | 0.101 to 0.107 | `memory_trial.py` with the real models and an invented person: 29 of 29, 31 of 31, by itself 36 of 37; weeks of real use are missing |
| Step 1: chats off the record | done | 0.101 | 15 tests, pictures; not yet tried by the owner |
| Step 2: "what did we decide about …?" is answered from earlier chats, with chat and day | done; other words and the other language since 0.105 | 0.102 | 139 tests on 60 invented chats, pictures; a stand-in model, no real one |
| A record of thoughts and visuals of local replies, for finding faults, not in the app | done: `scripts/read_evidence.py` reads it | 0.103 | 19 tests, stand-in models; begins with the first start of 0.103 |
| A strange last reply explained (a hobby taken for an order to draw; the order to note it not seen) | done: each sentence is told, asked or ordered; the big model is asked in doubt | 0.104, 0.109 | real models: orders and remarks 17 of 17, notes 11 of 11 |
| The same for easy questions | done; harder ones and web searches still think | 0.89 | the real model: 18 answers read side by side; the rule itself with a stand-in server |
| Interface repairs | wait for the owner's list and pictures | - | 3.2 |
| Do the inconsistencies come from the code or from the heavily quantized model? | the code: a larger file of the same model was wrong at the same places (103 of 114 each). One rule for facts since | 0.108 | the same prompts to both files; `memory_scale.py` with 400 facts |
| What was true once and is no longer | done | 0.110 | `memory_months.py`, four invented lives: about 86 % at first sight |
| "Show me the updates" shows and explains all of them | done: the record answers without a model, all in short, then pick (also "the second one") | 0.111, 0.114 | real models, invented data; not the real window |
| "Show me X", names with a slip, "with a summary of ..." | done | 0.112, 0.114 | the same; live Wikipedia |
| More places for pictures, chosen in Settings; the nearest one as a guess | done | 0.113, 0.114 | Commons live; **Openverse refused all day (429), stand-in only** |
| The search model as a part of the Overview, other models possible | done: Entorhinal Cortex; an untested model is measured first | 0.114 | three real search models, switched while running; pictures |

So phase one and the memory (stage C, begun early) are finished **in code**, not yet in evidence: what is left needs the owner at the computer.

---

## 2. Project scope

Arnold is a **local-first personal assistant for Windows**, one PySide6 app: chat with a model on the user's graphics card (llama.cpp) or
an API the user chose; a small second model that answers first; voice; interactive visuals beside the words; browser tasks in an
isolated browser; memory, notes, vault, web search on request.

What every change keeps (details in `AGENTS.md`):
* **Local first, nothing hidden.** No silent change from local to an API. An API never gets vault contents, remembered facts or the user's name.
* **Models send data, never code.** What reaches the visual page went through `visual.spec.checked_proposal`.
* **Missing is missing.** No invented figures; estimates and examples say what they are.
* **Nothing animates when nobody sees it.**
* **Small models need less text, not more.**

Out of scope until the owner says otherwise: merging, a licence, Linux, new node types on the Overview. Stages B to G follow `docs/ROADMAP.md`; code from a
model is not run before stage F, and nothing changes the computer before the permission system of stage D.

---

## 3. What is next, in order

`docs/PRIORITIES.md` holds the counts behind this order.

### 3.0 First: does the newest work hold in a real conversation?

**New since 0.116, look for these first:**

| ask Arnold, or look | it should | where to start if not |
|---|---|---|
| "show me the update", "where do you stand?", "what comes next?" (0.118) | answer at once, with pictures, the running version first | `record/desk.py` |
| press a dot on the map, move the pointer away (0.118) | keep its links and names; a click on the ground lets go | `held` in `ui/knowledge_graph.py` |
| press the day behind a line in a note of Arnold's (0.118) | open the memory; "Open the chat" goes to the message | `_TOLD` in `ui/note_editor.py`, `_told` in `ui/memory_page.py` |
| the brightness of text on the real screen (0.118) | be easy to read for an hour | `TEXT` in `ui/theme.py`, `board.css`, `core.js` |
| correct a favourite, then ask for it in another chat | answer the new one; the line in `Arnold/Favorites` says it too | `core/slots.py`, `core/learn.py` |
| change, take out or add a line in one of Arnold's notes | "Arnold read its notes" after about 12 s, and the Memory page agrees | `take_in` in `knowledge/own.py` |
| the map | "What Arnold knows" joined with the index note | `knowledge/graph.py` |
| a short question with Web search on | "Let me look that up.", then the answer in a few seconds, without an apology for a guess | `_begins`, `_start_opener` in `chat.py` |

The owner's conversation before led to 0.111 to 0.114. Their checks, as far as 0.115 showed them on 2027-01-01: the updates are answered at once (**holds**); photographs of two people came (**holds**), a misspelled
name brought words and no picture (**open**); layers 50 of 53; the Entorhinal Cortex was not looked at. Look for these in the next one (`scripts/recent_limits.py --read`, `scripts/read_evidence.py --last 3`):

| ask Arnold, or look | it should | where to start if not |
|---|---|---|
| "show me the updates", then "tell me more about the second one" | answer at once, with pictures, counted from the last talk | `record/news.py` (`asked`, `pointed`) |
| where a part fits in, "for someone who is not a developer" | tell it from the record | `record/speak.py` (`of_arnold`, `_TO_WHOM`, `_NAMED`) |
| a picture of something without an article, then "another one" | come from Commons or Openverse, called a guess | `visual/sources.py`, `visual/photos.py` |
| the Overview: Entorhinal Cortex | stand beside the Hippocampus, show what it has read, change its model | `_meaning_node` in `ui/overview_page.py`, `past/meaning.py` |
| layers of the big model in the hardware panel | 53 of 53 more often than the 48 and 52 seen with 0.110 | `core/placer.py`; 172 MB for each processor server came back in 0.114 |

Seen with the real models on 2026-12-31 and **not** mended:
1. Two replies about a part began by judging the small mind's first take ("I mixed that up a bit"), after 14 and 16 s of thinking. Hypothesis: the big model is shown the first take and feels asked about it. Start at `cortex/prompts.py`.
2. Pictures inside diagrams and for notes still come from Wikipedia alone.
3. In the owner's conversation: drawings put aside after 18 to 22 s, visuals from the background studio after 1 to 3 minutes, and three chats of which the keeper kept no fact. Causes not looked into.
4. "I like old maps" is not taken for a remark: `map`, `chart`, `table` and the like stand in `_WANTS` (`core/meant.py`) as signs of a wish for a picture, also when they are only what somebody likes. Found with an invented sentence; what Arnold then does with it was not tried.

### 3.1 The first word: what the trial showed, and what is left

It is still the first line of `docs/PRIORITIES.md`. From the owner's own log (`first_word_s`):

| version | replies | median | longest | over 20 s | layers on the card |
|---|---|---|---|---|---|
| 0.96 | 7 | 49.3 s | 53.5 s | 4 | 53 of 53 |
| 0.102 | 19 | 18.1 s | 49.8 s | 4 | 47 of 53 |
| 0.110 | 18 | 4.5 s | 34.9 s | 2 | 48 and 52 of 53 |

In 0.102 the thinking knob stood on "Deep". Few replies and different questions: a direction, not a measurement.

The trial ran on 2026-12-30 with the owner's yes (`scripts/answer_now_trial.py`; the answers are in `benchmarks/runs/answer-now/`). Muse Glimmer 30B, all
53 layers on the card, 32 tokens a second:

| way | first word, easy (median of 5) | easy answers | the puzzle |
|---|---|---|---|
| thinks first | 3.32 s | good | right, after 17.6 s |
| begun with a line break | 0.13 s | as good | **wrong** |
| begun with a word | 0.13 s | thinner | right (one run) |

So 0.89 begins the reply for what `thinking.at_once` calls easy. Left to do, in order:
1. **Look at real replies** (`performance.jsonl`, `version` 0.89): `first_word_s` of easy questions should be the reading time alone, 1 to 5 s.
2. **Web searches and drawings: done in 0.117** (`scripts/begun_trial.py`). What is left of a "show me" request is the drawing itself, 20 to 60 s before the first word. Words first and the drawing beside them would
   change a rule (`docs/LESSONS.md`: a visual that was asked for is drawn first, so that the answer never claims one that is not there): the owner decides.
3. **The last five layers (0.92).** Built: `core/placer.py` loads again when all of them fit. Look in the newest log for "loaded again by itself" and in
   `performance.jsonl` for `layers_on` = `layers`. With "Balanced" (2 GB kept free) they fit only while other programs hold less than about 2.2 GB; the
   Performance panel now says so and names "Strong" (1.5 GB) when that would do. Whether the screen stays smooth there is not measured.

Also read the log: `performance.jsonl` in the data folder (reading is allowed, writing is not), rows with `version` 0.81 or later.

| if | then |
|---|---|
| `ahead_s` is above zero | reading ahead works; its worth is the sum of that column |
| `ahead_s` is always zero | see `allowed` in `llm/ahead.py`: it wants most layers on the card and nobody else in need of it |
| answers became shallow | loosen `easy()` or the words in `_HARD` (`llm/thinking.py`) |
| "placement" on every row | the file is too large for this card at this level: 43 of 53 layers is all that fits beside 3 GB of other programs. Recommend a smaller file (`models/recommend.py`; the log knows the speeds) |

Further ideas for speed, none built: keep what changes every turn (notes, facts, the record) behind the history in the prompt, so that the server's cache
lives from turn to turn (`llm/context.py`); a small model that guesses the next words for the big one (needs memory on the card that is not there now).

### 3.2 With the owner

* **Restart Arnold** first: a window opened before these versions runs the old code.
* **The list of interface problems**, with pictures. Asked for on 2026-12-29, not received yet. It is the first visible work of the next session.
* **A key for Google's models** (Settings, Reasoning, API profiles). The free tier uses what is sent to improve Google's products, the paid one does not. Watch:
  whole answers, the sentence when a limit is reached, "waiting" in the header.
* **Checks by hand** from `docs/PHASE1_ACCEPTANCE.md`, section 5: a visible browser session, a real provider, a remembered key after a restart.

And the questions about 0.75 to 0.87:

| question | where it is decided |
|---|---|
| Are the score and the causes right for real replies? The limits (`WEAK`, `PARTLY`, `WAIT_S`, `OVERRUN`) are judgement, not measurement | `core/performance.py` |
| Does the self-test finish on the real model, and does the dial go back? | `SelfTest` in `core/selfwatch.py` |
| Is a light thought enough for easy questions? | `llm/thinking.py` |
| Are 12 seconds without a word right before asking again? At 3 tokens a second it is tight | `ANSWER_WITHIN_MS` in `chat.py` |
| Is a note after "note this" good, and how long does the big model take for it? | `knowledge/scribe.py` (what it is asked), `_note_turn` in `chat.py` |
| Is the map right with the real vault: groups, colours, and do the learned facts circle the right notes? | `groups` in `knowledge/graph.py`; `gate.place(…, 1.8)` in `ui/knowledge_graph.py` (higher: fewer, surer) |
| Is the movement of the map pleasant, or too much? | the times in `_go(…)` in `ui/knowledge_graph.py` |
| Does a real model speak of a pause too often? | `pause` in `core/clock.py` |
| Does it follow the lines about abilities, and which wordings are missed? | `_CUES` in `core/abilities.py` |
| Is docking pleasant; are the cards smooth at 120 Hz and 150 %? | `ui/monitor_panel.py`, `ui/model_deck.py` |

### 3.3 Then

1. **The first take of the small model** adds nothing or is wrong too often (15 times now, and replies open by correcting it, 3.0): it writes about itself instead of the subject (`cortex/prompts.py`, `cortex/guard.py`).
2. **Real figures in charts, with their source.** Now a model fills in what it remembers, labelled as an estimate (`visual/grounding`, `core/websearch.py`).
3. **Recall across conversations** (stage C). All seven steps are built, and the search model is downloaded. Ask how it feels: does it bring up wrong things, does it forget? Known: a remark does not bring up
   what was told in the other language; the keeper sometimes leaves an old fact standing.
4. **Stage B: the router.** Built into Arnold with ideas from OmniRoute, in a separate Auto mode, only among models on the owner's list. A gateway on
   localhost would count as local (`is_remote`) and pass by the rule for page contents: close that first.
5. **Split `chat.py`** (about 2,970 lines; `turn_prompt.py` was the first piece out, 0.101). The owner chose this as the next larger piece. The search step, the visuals' part of a turn and thinking could each become a file.
6. **One palette everywhere?** The map and the model kinds follow `ui/palette.py`; the nine parts in the hardware panel (`PART_COLORS` in `ui/meters.py`) and the chain of thought still have their own colours. Ask the owner.
7. From before, still open: Overview at rest takes 23 to 33 % of a core; unfinished background visuals are lost at closing; the page is over 7 MB.

### 3.4 Decisions that belong to the owner

* May answers from a web search come without a thought, after a trial?
* Which models may be on the router's list, and what must never leave the computer, even in Auto?
* Merge PR #2 into `ui-polish`, then `main`. Choose a licence.
* Any change to the page's security policy.

### 3.5 PERMANENT: read this before any work on the idle stage

The owner's decision of 2026-12-31. This section stays in every handoff, word for word, until the idle stage is built (`docs/ROADMAP.md`,
stages E and F). It is here so that nobody builds a second idle machine beside the one there is.

**What is wanted**

1. **Quality first while nobody is there.** Complex work in the background (the owner asleep or away) may use less quantized models, up to
   full ones, with layers spilling over into ordinary memory. Slow is fine then. While the owner is there, the daily model on the card answers.
2. **It stays on this computer.** Better local models are there so that such work need not go to an online service. Idle work never falls back to
   an online model by itself.
3. **A priority knob.** It sets only the effort of the harness itself in idle time: which model a job gets, how many passes, how much checking.
   The harness chooses the model from it by itself. It is not the performance dial and does not change how a live reply is made.
4. **Later: projects.** Arnold works on projects while the owner sleeps or is away.
5. More graphics memory is planned (about twice as much, a second card). Ask what is there; write no size and no single card into the code.

**What exists already: extend it, do not copy it**

| need | where it is |
|---|---|
| "Is nobody there?" and stopping at the first key | `past/keeper.py` (`quiet`, `touch`, `_end`), `core/placer.py` (`quiet`, `touch`). Two of them already: make them one before a third user comes |
| a queue of work for idle time | `past/keeper.py` (`look`, `_one`): cards, facts, diary. A new kind of job becomes a step there |
| loading a model, how many layers go on the card | `models/runtime.py` (`LlamaServer`), `core/governor.py` |
| effort of live replies, load on the machine | `reasoning.effort`, `performance.level`: other things than the priority knob |

**Order:** one idle service (who is there, the queue, stopping) -> the choice of a model per job -> the knob -> projects.

---

## 4. What already works

As in section 4 of the last handoff, and since then ("offscreen" = a real window object without a screen):

| area | what works | evidence (STATUS) |
|---|---|---|
| Notes | read, linked, searched, written back with the owner's rules | tests (bq, br) |
| Charts | 80 types, menu into every form the data allows | drawn and looked at (bs) |
| Hardware panel, knobs, bubble | floating, docked, resizable, 372 px and up | tests, pictures (bt) |
| Model cards | 50 results shown in 26 ms (276 before); a resize step 18.5 ms | offscreen measurement (bu) |
| Library | opens in 23 ms; every example valid | tests, offscreen (bv) |
| Performance | measured, scored, told, asked, tested | five real replies measured; the rest scripted (bw) |
| Sooner to the first word | light thought for easy messages, models that run on remembered, back to the card by itself | tests only (bx) |
| Reading ahead | the big model reads while the small one guesses or the web is searched; 2,756 of 2,864 tokens kept | scripted server; random weights on the processor (bz) |
| Notes by order | 24 forms of the order, secrets kept out, a fallback without a model | tests only (ca) |
| Map and colours | beside the note, 5 ms a frame for 28 dots, at rest nothing is drawn | tests, pictures, offscreen measurement (cb) |
| Online models | room for thinking, the knob, waiting, plain errors | stand-in server only (cd) |
| Time, abilities | pauses, age of facts; one exact line per ability with its state | tests only (ce, cf) |
| Begun replies | the thought is skipped where none is wanted | source read, stand-in server (cg) |
| Memory across chats | found by words and meaning, in two languages, with its source; brought up by itself; facts and a diary made while nobody is there; off the record | real models, invented person (cw to dc) |
| Orders and remarks | rules, then one word from the big model, a button in doubt | real models, 212 invented sentences (db) |
| Its own updates and parts | told from the record, without a model where it can | real models, invented data (dd, dg) |
| Photographs | Wikipedia, Commons, Openverse, any website with leave; a guess is called one | live, Openverse with a stand-in (de to dg) |
| Search model | a part of the Overview, three models compared | real models (dg) |
| Vault | your own password from the first use | tests, pictures (by) |

---

## 5. The hardest challenges

1. **Slow replies that looked like a slow model.** The logs of five days, sorted by layers on the card, showed one model at 42 and at under 3 tokens a second. Record the conditions beside every measurement.
2. **A thinking limit that did not hold.** One model thought 147 s with 45 allowed: the server reported the end, the model went on. Now silence after the end counts, not the report.
3. **Cards for 50 models without stutter.** Fifty widgets took 276 ms; one painted canvas takes 26.
4. **A docked panel** needs the pages to stand on something that can shrink: `MainWindow.desk`.
5. **Colours by rule instead of taste.** The old ones looked fine and two groups were the same to an eye that does not see green (distance 0.4). Hue, spread and strength are chosen, lightness is solved for the largest smallest distance. Compute first, then look.
6. **"Success" that is none.** The control address of llama.cpp answers `success: true` for a model whose thoughts it cannot end (`tools/server/server-common.cpp:1691`,
   `common/reasoning-budget.cpp:296`). Three versions worked around it before anybody read the source. When a server says yes and nothing happens, read the server.
7. **A green suite and wrong answers.** 6,694 tests were fine while three of sixteen real questions failed in 0.114: nobody had written those sentences down. After every change to what a message means, ask the
   real models a dozen questions in new words (with the owner's leave, invented data, Arnold closed), then make each failure a test.
8. **Memory of the card that nobody used.** `--device none` was right and 172 MB were gone all the same. Found by leaving out one argument after the other: `-lv 4`. `CUDA_VISIBLE_DEVICES=-1` ends it.
9. The older ones (memory of the card, offscreen numbers that lie, the rare abort of the suite, invented diagrams): last handoff, section 5.

---

## 6. What worked and what did not

**Worked:** reading the real log before choosing the work; a failing test first; looking at every picture; one version per step; pure
functions for judgement (`performance.py`, `best.py`) with the Qt part apart.

**Did not work (do not retry):**
* One widget per card or per result: too slow. Paint.
* `sed -i` on CRLF files: the whole file lands in the diff.
* Commands recognised by loose words: "note that…" ate questions. Every such pattern needs tests with sentences that are *not* commands (`wants` in `performance.py` has them).
* An order such as "note this" with a loose pattern: "write a note to my boss" is no order. The whole message must be one (`scribe.wish`, 28 counterexamples in its tests).
* Reading an index right after it opens: it fills in the background, so what was worked out from it once must be worked out again when it has grown (the first facts all landed at the wrong dot).
* Looking for the words of an ability anywhere in a message: "how do I take a screenshot?" is about Windows. Cut the sentence down to what is asked for, then compare from its first word (`core/abilities.py`).
* Believing Arnold's own explanation of its faults. Its theory (too few sources for pictures) was the smaller half; the evidence showed a name read wrongly. Read `scripts/read_evidence.py` first.
* One set of limits for every search model: with the limits of the tested one another model finds nothing. Measure it and bring it to the same scale (`meaning.measure`, `on_scale`).
* Asking Wikipedia, Commons or Openverse quickly one after the other: they answer 429 for minutes or for the day.
* A test that names a fixed old version: it fails once the list of the newest has moved on. Name "the newest" from `about.CHANGELOG`.
* A bare `python` in Git Bash waits for input for ever. `.venv/Scripts/python.exe`, with `</dev/null` and a `timeout`.
* `sed -i` once more on 2026-12-29, on a CRLF test file. Edit bytes.
* Trusting a rich-text label's default: `widgets.label` is plain text unless `rich=True`; the raw markup made a panel 888 px wide.

---

## 7. Where the dependencies are

Unchanged since the last handoff (its section 7): `.venv` (Python 3.14, PySide6 6.11.2), `runtimes/llama.cpp` (b12977 CUDA),
`runtimes/venv-browser`, `venv-laya`, `venv-voice`, the visual page's pinned libraries. New: 33 maker logos from the Lobe Icons package (MIT, 0.8 MB downloaded for 0.76; `ui/assets/brands/NOTICE.txt`).

| area | key files since 0.69 |
|---|---|
| Notes | `knowledge/` (`scribe.py`: from the conversation), `ui/knowledge_page.py`, `ui/knowledge_graph.py` (the map), `ui/map_look.py` |
| Colours that tell apart | `ui/palette.py`; `fit.CATEGORIES` holds its steps as plain values |
| Choice of charts | `visual/best.py`, `charts.py`, `web/forms*.js` |
| Models on screen | `ui/model_deck.py`, `model_library.py`, `models_page.py`, `model_bubble.py`, `models/names.py`, `ui/brands.py` |
| Knobs, panel | `ui/dial.py`, `core/effort.py`, `ui/monitor_panel.py`, `ui/meters.py` |
| Performance | `core/performance.py`, `core/selfwatch.py`, `core/placer.py`, `llm/thinking.py`, `llm/ahead.py`, `ui/replies.py`; data: `performance.jsonl` |
| Library | `visual/library.py`, `library.json`, `scripts/build_visual_library.py`, `ui/library_page.py` |
| Online models, begun replies | `llm/remote.py`, `llm/client.py`, `llm/answer_now.py`, `scripts/answer_now_trial.py` |
| Time, abilities | `core/clock.py`, `core/abilities.py` |
| Memory across chats | `past/` (`meaning.py`: search model, `keeper.py`: while nobody is there, `turn.py`), `core/learn.py`, `core/meant.py`, `core/orders.py`, `llm/judge.py`, `turn_prompt.py`, `core/clock.span`, `core/memory.py`; test chats in `tests/fixtures/past/` |
| Photographs | `visual/photos.py` (what is wished), `finder.py` (Wikipedia), `sources.py` (the other places) |
| Sections, its own news, road ahead | `record/sections.py`, `record/news.py`, `record/speak.py`, `record/ahead.py`, `docs/ROADMAP.md` |
| Why a reply came out as it did | `core/evidence.py`, `scripts/read_evidence.py --last 3`; data: `evidence/` |
| Order of work | `scripts/recent_limits.py`, `docs/PRIORITIES.md`, `.claude/skills/recurring-limits` |

---

## 8. Setting up and checking

```powershell
git clone https://github.com/leonardolica-afk/Arnold.git; cd Arnold
git checkout claude/sweet-mendel-ohfal2
C:\Python314\python.exe -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements\dev.txt
.venv\Scripts\python.exe scripts\setup_runtimes.py --all      # about 4 GB; --voice adds 0.9 GB
.venv\Scripts\python.exe scripts\run_tests.py                  # every test
.venv\Scripts\python.exe main.py
```

| to check | command |
|---|---|
| some test files | `scripts\run_tests.py test_performance test_look` (logs in `%TEMP%\arnold-tests`) |
| a version's pictures | `scripts\visual_smoke.py --shots <folder> record:version.0.88`, with `QT_QPA_PLATFORM=offscreen`, `QT_QPA_FONTDIR=C:\Windows\Fonts`, `QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu` |
| every page | `scripts\ui_snapshots.py <folder>` |
| the whole window, really | `scripts\window_check.py` (opens a window; say so first) |
| what went wrong lately | `scripts\recent_limits.py` (`--read` for the details, on this computer only) |
| memory, with the real models (ask first) | `scripts\memory_trial.py`, `scripts\memory_months.py` (ten minutes a life), invented people, in the temporary folder |
| facts beside a message, orders | `scripts\memory_scale.py`, `scripts\orders_trial.py` |
| a search model | `scripts\meaning_trial.py <file.gguf>` (seconds, invented words) |
| the speed of the real model | in Arnold: hardware panel → Test now (the owner presses it) |

Git here is portable: put `%LOCALAPPDATA%\Programs\MinGit\cmd` in front of `PATH`.

---

## 9. Rules

`AGENTS.md` and `CLAUDE.md` hold. The ones a new session breaks most easily:

* **Every change bumps the version** and leaves a report (skill `version-report`): `about.py`, `record/sections.py` (one letter per note), `record/titles.py`, `record/reports/v0_NN.py`, `docs/STATUS.md`.
* **Ask the owner first for:** a run of a real model; a download over about 100 MB; a change to the page's security policy; a merge or
  push to `main`; anything that writes to the real data folder, registry or credential store. Push the work branch only when asked in that session.
* **The repository is public.** Nothing from a conversation, no names, no address of the owner, in code, tests, docs, commits or the record.
* **Never commit** `.venv.old-machine/`, `UI Kit/`, `Visualization Kit/`, `Arnold UI inspiration..png` or the owner's own vault. Add files by name.
* **Keep line endings**; never edit `stage.html` by hand; change no source while the suite runs.
* **Sizes, corners and colours come from `ui/theme.py`,** colours that tell groups apart from `ui/palette.py`. Nothing may need more than 960 × 620.
* **A fake is called a fake.** Never weaken a test.

---

## 10. Thoughts

* **Speed comes before any feature.** Its second cause is now understood instead of worked around; one trial decides how far the cure goes.
* **0.104 to 0.114 were tried with the real models, and only with invented people.** The real window and real weeks are what is missing. No stage B before the owner has used this one.
* **Ten minutes of real use changed the plan** that a day of tests had confirmed. Ask for them after every version that touches the turn.
* **The score is a means.** If it disagrees with how a reply felt, change the score.
* **After speed, truth:** figures with their sources. An Arnold that knows what it can do is built, not proven.
* **`chat.py` is still the debt**, and recall went in before it was split: 2,970 lines. Split it before the router.
* **Lists of words keep failing in the same way:** the next wording is not on them. Where a wrong guess costs something, one word from the big model (`llm/judge.py`, 0.2 s) was surer: 59 of 60 sentences.
* **One test that was flaky until 0.100** (the fault was in the page: a late look back from an older drawing): `test_the_review_on_the_page` failed once under full load (scroll position looked at after 0.3 s) and again on 2026-12-30: it scrolled before the page was laid out. It waits for the layout now (0.92). The third time (0.95) showed a real fault behind it: a list drawn twice in a row lost its place. Fixed, with a check that failed on the old file.

---

## 11. How this file is made

By the project's `handoff` skill (`.claude/skills/handoff/SKILL.md`). This one was updated in the same work stream (0.84 to 0.115) and is
shorter than usual: what did not change since 2026-12-28 is linked, not copied. To change what goes in, edit the skill.
