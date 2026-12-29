# Arnold: handoff (2026-12-29)

This page is for a session that knows nothing of the work before it: what Arnold is, where it stands at 0.83, what the owner asked for,
how each thing was checked, what comes next, and which mistakes not to repeat.

Earlier handoffs: `docs/history/HANDOFF-2026-12-28.md` (0.69; its sections 4 to 6 still hold and are not repeated here), and older ones beside it.

**The one thing to know first:** when Arnold is slow, look at **how many layers of the big model are on the graphics card**. That is
decided once, when the model loads, by what other programs hold in that second. The same file wrote about 42 tokens a second with
65 of 65 layers there and under 3 with 13. Since 0.78 Arnold measures and says this, since 0.79 it loads the model again by itself when there is room. The first real log then
showed the second cause: **a model that goes on thinking after it was told to stop** (first words after 58 to 86 s). 0.79 asks for less thinking. The next log (0.80, read on 2026-12-29) says
that this is not enough: 19 and 57 s of thinking in two replies. **The cure is found but not built, because it needs a trial with the real model: section 3.1.**

---

## 0. Pick it up in five minutes

| | |
|---|---|
| Repository | https://github.com/leonardolica-afk/Arnold (**public**, no licence yet) |
| Work branch | **`claude/sweet-mendel-ohfal2`**, open as **PR #2 into `ui-polish`** (90 commits on top of it) |
| Other branches | `main` = tag `v0.01-pre-alpha`; `ui-polish` = `e7f3ab1`; `origin/claude/project-thread-4ryn1l` = the vault's password; carried over in 0.80, the branch can go |
| Code | HEAD is the 0.83 commit, pushed |
| Version | 0.83 pre-alpha, 2026-12-29. The source of truth is `src/arnold/core/about.py` |
| Machine | Windows 11 Pro; Ryzen 9 5900X (24 threads); 96 GB RAM; RTX 4070 Ti 12 GB; 3840 × 2160 at 120 Hz, scale 150 % |
| Project folder | `C:\Users\Lica\OneDrive\Área de Trabalho\Arnold`. The "Á" matters |
| Last full suite | **4126 of 4126 passed**, 16 processes, about a minute and a half (`scripts/run_tests.py`, 2026-12-29) |

**Reading order:** `docs/PRIORITIES.md` (the skill `recurring-limits` runs first); this page; `AGENTS.md`; `CLAUDE.md`;
`docs/STATUS.md`, checkpoints (bo) to (cb); `docs/ARCHITECTURE.md` for the part you touch.

**A first message for the next session:**

> Run recurring-limits, then read HANDOFF.md, AGENTS.md and CLAUDE.md. Stay on `claude/sweet-mendel-ohfal2`. I have used Arnold since the
> last session: read my performance log and the latest conversation, tell me what they show, and then do section 3.1 with me.
> You may run my big model for it, once I say that I am not using Arnold.

---

## 1. The current goal

The owner's requests since the handoff of 2026-12-28, shortened. The owner has used 0.78 and 0.80 with real models for a few replies; the rest rests on tests and pictures.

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

Out of scope until the owner says otherwise: merging, a licence, Linux, roadmap steps 3 to 7, new node types on the Overview.

---

## 3. What is next, in order

`docs/PRIORITIES.md` holds the counts behind this order.

### 3.1 A real "answer now" for the owner's big model (ask first: it runs the model)

The largest gain in sight: up to 57 s of thinking per reply, against about 5 s that reading ahead (0.81) can hide.

* **Known** (read from the server's own rendering of the template, b12977, no model involved): the owner's model has no switch for thinking, but its
  template has a way. When the request ends with an assistant message that already holds some text, the server writes
  `<|start|>assistant to=self<|message|><|eom|><|start|>assistant to=user<|message|>` and that text: an empty thought, then the answer. With an empty
  message it does not.
* **Not known:** whether the real model then answers well, and what the first letters should be (a line break, or the first word of the answer).
* **How to find out:** the same five easy questions with and without it, on the real model: seconds to the first word, and the owner's own judgement of the answers.
* **Where to use it if it holds:** first the second request after a silent one (`_start_request(…, think=False)` in `chat.py`, lines 289 and 2227), then the thinking knob at
  its lowest, then the messages `easy()` in `llm/thinking.py` calls easy. Keep it per model family, beside the names in `llm/thinking.py`.

Before it, read the log: `performance.jsonl` in the data folder (reading is allowed, writing is not), rows with `version` 0.81 or later.

| if | then |
|---|---|
| `ahead_s` is above zero | reading ahead works; its worth is the sum of that column |
| `ahead_s` is always zero | see `allowed` in `llm/ahead.py`: it wants most layers on the card and nobody else in need of it |
| answers became shallow | loosen `easy()` or the words in `_HARD` (`llm/thinking.py`) |
| "placement" on every row | the file is too large for this card at this level: 43 of 53 layers is all that fits beside 3 GB of other programs. Recommend a smaller file (`models/recommend.py`; the log knows the speeds) |

Further ideas for speed, none built: keep what changes every turn (notes, facts, the record) behind the history in the prompt, so that the server's cache
lives from turn to turn (`llm/context.py`); a small model that guesses the next words for the big one (needs memory on the card that is not there now).

### 3.2 Look at 0.75 to 0.83 with the owner

| question | where it is decided |
|---|---|
| Are the score and the causes right for real replies? The limits (`WEAK`, `PARTLY`, `WAIT_S`, `OVERRUN`) are judgement, not measurement | `core/performance.py` |
| Does the self-test finish on the real model, and does the dial go back? | `SelfTest` in `core/selfwatch.py` |
| Is a light thought enough for easy questions? | `llm/thinking.py` |
| Are 12 seconds without a word right before asking again? At 3 tokens a second it is tight | `ANSWER_WITHIN_MS` in `chat.py` |
| Is a note after "note this" good, and how long does the big model take for it? | `knowledge/scribe.py` (what it is asked), `_note_turn` in `chat.py` |
| Is the map right with the real vault: groups, colours, and do the learned facts circle the right notes? | `groups` in `knowledge/graph.py`; `gate.place(…, 1.8)` in `ui/knowledge_graph.py` (higher: fewer, surer) |
| Is the movement of the map pleasant, or too much? | the times in `_go(…)` in `ui/knowledge_graph.py` |
| Is docking pleasant; are the cards smooth at 120 Hz and 150 %? | `ui/monitor_panel.py`, `ui/model_deck.py` |

### 3.3 Then

1. **The first take of the small model** adds nothing or is wrong too often: it writes about itself instead of the subject (`cortex/prompts.py`, `cortex/guard.py`).
2. **Real figures in charts, with their source.** Now a model fills in what it remembers, labelled as an estimate (`visual/grounding`, `core/websearch.py`).
3. **Recall across conversations** (roadmap step 2). The notes and `knowledge/recall.py` are a base to build on.
4. **Arnold knows what it can do.** It denied being able to write notes; since 0.82 it can and says how (`knowledge/turn.py`). The same for everything else: `about.py` (`CAN`), `record/speak.py`.
5. **Split `chat.py`** (about 2,500 lines). The owner chose this as the next larger piece. The search step, the visuals' part of a turn and thinking could each become a file.
6. **One palette everywhere?** The map and the model kinds follow `ui/palette.py`; the nine parts in the hardware panel (`PART_COLORS` in `ui/meters.py`) and the chain of thought still have their own colours. Ask the owner.
7. From before, still open: Overview at rest takes 23 to 33 % of a core; unfinished background visuals are lost at closing; the page is over 7 MB.

### 3.4 Decisions that belong to the owner

* Merge PR #2 into `ui-polish`, then `main`. Choose a licence.
* Any change to the page's security policy.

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
| Vault | your own password from the first use | tests, pictures (by) |

---

## 5. The hardest challenges

1. **Slow replies that looked like a slow model.** The logs of five days, sorted by layers on the card, showed one model at 42 and at under 3 tokens a second. Record the conditions beside every measurement.
2. **A thinking limit that did not hold.** One model thought 147 s with 45 allowed: the server reported the end, the model went on. Now silence after the end counts, not the report.
3. **Cards for 50 models without stutter.** Fifty widgets took 276 ms; one painted canvas takes 26.
4. **A docked panel** needs the pages to stand on something that can shrink: `MainWindow.desk`.
5. **Colours by rule instead of taste.** The old ones looked fine and two groups were the same to an eye that does not see green (distance 0.4). Hue, spread and strength are chosen, lightness is solved for the largest smallest distance. Compute first, then look.
6. The older ones (memory of the card, offscreen numbers that lie, the rare abort of the suite, invented diagrams): last handoff, section 5.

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
| a version's pictures | `scripts\visual_smoke.py --shots <folder> record:version.0.83`, with `QT_QPA_PLATFORM=offscreen`, `QT_QPA_FONTDIR=C:\Windows\Fonts`, `QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu` |
| every page | `scripts\ui_snapshots.py <folder>` |
| the whole window, really | `scripts\window_check.py` (opens a window; say so first) |
| what went wrong lately | `scripts\recent_limits.py` (`--read` for the details, on this computer only) |
| the speed of the real model | in Arnold: hardware panel → Test now (the owner presses it) |

Git here is portable: put `%LOCALAPPDATA%\Programs\MinGit\cmd` in front of `PATH`.

---

## 9. Rules

`AGENTS.md` and `CLAUDE.md` hold. The ones a new session breaks most easily:

* **Every change bumps the version** and leaves a report (skill `version-report`): `about.py`, `record/titles.py`, `record/reports/v0_NN.py`, `docs/STATUS.md`.
* **Ask the owner first for:** a run of a real model; a download over about 100 MB; a change to the page's security policy; a merge or
  push to `main`; anything that writes to the real data folder, registry or credential store. Push the work branch only when asked in that session.
* **The repository is public.** Nothing from a conversation, no names, no address of the owner, in code, tests, docs, commits or the record.
* **Never commit** `.venv.old-machine/`, `UI Kit/`, `Visualization Kit/`, `Arnold UI inspiration..png` or the owner's own vault. Add files by name.
* **Keep line endings**; never edit `stage.html` by hand; change no source while the suite runs.
* **Sizes, corners and colours come from `ui/theme.py`,** colours that tell groups apart from `ui/palette.py`. Nothing may need more than 960 × 620.
* **A fake is called a fake.** Never weaken a test.

---

## 10. Thoughts

* **Speed comes before any feature**, and it had two causes: where the model sits, and a model that does not stop thinking. The first is
  dealt with. The second has cost three versions that work around it; 3.1 goes at the cause. Do it before anything else.
* **0.81 to 0.83 stand on tests and pictures alone.** Ten minutes of the owner's use are worth more now than another version.
* **Ten minutes of real use changed the plan** that a day of tests had confirmed. Ask for them after every version that touches the turn.
* **The score is a means.** If it disagrees with how a reply felt, change the score.
* **After speed, truth:** figures with sources, and an Arnold that knows what it can do. Both were asked for in conversation.
* **`chat.py` is still the debt.** 0.78 added two more hooks to it. Split it before recall across conversations goes in.

---

## 11. How this file is made

By the project's `handoff` skill (`.claude/skills/handoff/SKILL.md`). This one is shorter than usual because the last handoff is one day
old: what did not change is linked, not copied. To change what goes in, edit the skill.
