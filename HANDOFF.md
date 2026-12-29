# Arnold: handoff (2026-12-29)

This page is for a session that knows nothing of the work before it: what Arnold is, where it stands at 0.80, what the owner asked for,
how each thing was checked, what comes next, and which mistakes not to repeat.

Earlier handoffs: `docs/history/HANDOFF-2026-12-28.md` (0.69; its sections 4 to 6 still hold and are not repeated here), and older ones beside it.

**The one thing to know first:** when Arnold is slow, look at **how many layers of the big model are on the graphics card**. That is
decided once, when the model loads, by what other programs hold in that second. The same file wrote about 42 tokens a second with
65 of 65 layers there and under 3 with 13. Since 0.78 Arnold measures and says this, since 0.79 it loads the model again by itself when there is room. The first real log then
showed the second cause: **a model that goes on thinking after it was told to stop** (first words after 58 to 86 s). 0.79 asks for less thinking; whether that is enough only the next log can say (3.1).

---

## 0. Pick it up in five minutes

| | |
|---|---|
| Repository | https://github.com/leonardolica-afk/Arnold (**public**, no licence yet) |
| Work branch | **`claude/sweet-mendel-ohfal2`**, open as **PR #2 into `ui-polish`** (87 commits on top of it) |
| Other branches | `main` = tag `v0.01-pre-alpha`; `ui-polish` = `e7f3ab1`; `origin/claude/project-thread-4ryn1l` = the vault's password; carried over in 0.80, the branch can go |
| Code | HEAD is the 0.80 commit |
| Version | 0.80 pre-alpha, 2026-12-29. The source of truth is `src/arnold/core/about.py` |
| Machine | Windows 11 Pro; Ryzen 9 5900X (24 threads); 96 GB RAM; RTX 4070 Ti 12 GB; 3840 × 2160 at 120 Hz, scale 150 % |
| Project folder | `C:\Users\Lica\OneDrive\Área de Trabalho\Arnold`. The "Á" matters |
| Last full suite | **4007 of 4007 passed**, 16 processes, about a minute and a half (`scripts/run_tests.py`, 2026-12-29) |

**Reading order:** `docs/PRIORITIES.md` (the skill `recurring-limits` runs first); this page; `AGENTS.md`; `CLAUDE.md`;
`docs/STATUS.md`, checkpoints (bo) to (by); `docs/ARCHITECTURE.md` for the part you touch.

**A first message for the next session:**

> Run recurring-limits, then read HANDOFF.md, AGENTS.md and CLAUDE.md. Stay on `claude/sweet-mendel-ohfal2`. I have used Arnold since the
> last session: read my performance log and the latest conversation, tell me what they show, and then do section 3.1.

---

## 1. The current goal

The owner's requests since the last handoff, shortened. The owner has run 0.78 once with a real model (five replies); the rest rests on tests and pictures.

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

### 3.1 Read the next performance log

The question: did 0.79 shorten the wait? `performance.jsonl` in the data folder (reading is allowed, writing is not), rows with `version` 0.79 or later.

| if | then |
|---|---|
| first words come within about 20 s | mark the first line of `docs/PRIORITIES.md` as done, go to 3.3 |
| the model still thinks long although asked with "low" | begin its answer for it: its template opens a thought with `to=self` and an answer with `to=user`. Needs a trial with the real model, so ask first |
| answers became shallow | loosen `easy()` or the words in `_HARD` (`llm/thinking.py`) |
| "placement" on every row | the file is too large for this card at this level: 43 of 53 layers is all that fits beside 3 GB of other programs. Recommend a smaller file (`models/recommend.py`; the log knows the speeds) |

### 3.2 Look at 0.75 to 0.78 with the owner

| question | where it is decided |
|---|---|
| Are the score and the causes right for real replies? The limits (`WEAK`, `PARTLY`, `WAIT_S`, `OVERRUN`) are judgement, not measurement | `core/performance.py` |
| Does the self-test finish on the real model, and does the dial go back? | `SelfTest` in `core/selfwatch.py` |
| Is a light thought enough for easy questions? | `llm/thinking.py` |
| Are 12 seconds without a word right before asking again? At 3 tokens a second it is tight | `ANSWER_WITHIN_MS` in `chat.py` |
| Is docking pleasant; are the cards smooth at 120 Hz and 150 %? | `ui/monitor_panel.py`, `ui/model_deck.py` |

### 3.3 Then

1. **The first take of the small model** adds nothing or is wrong too often: it writes about itself instead of the subject (`cortex/prompts.py`, `cortex/guard.py`).
2. **Real figures in charts, with their source.** Now a model fills in what it remembers, labelled as an estimate (`visual/grounding`, `core/websearch.py`).
3. **Recall across conversations** (roadmap step 2). The notes and `knowledge/recall.py` are a base to build on.
4. **Arnold knows what it can do.** It denied being able to write notes. `about.py` (`CAN`), `record/speak.py`.
5. **Split `chat.py`** (2,289 lines). The owner chose this as the next larger piece. The search step, the visuals' part of a turn and thinking could each become a file.
6. From before, still open: Overview at rest takes 23 to 33 % of a core; unfinished background visuals are lost at closing; the page is over 7 MB.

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
| Vault | your own password from the first use | tests, pictures (by) |

---

## 5. The hardest challenges

1. **Slow replies that looked like a slow model.** The logs of five days, sorted by layers on the card, showed one model at 42 and at under 3 tokens a second. Record the conditions beside every measurement.
2. **A thinking limit that did not hold.** One model thought 147 s with 45 allowed: the server reported the end, the model went on. Now silence after the end counts, not the report.
3. **Cards for 50 models without stutter.** Fifty widgets took 276 ms; one painted canvas takes 26.
4. **A docked panel** needs the pages to stand on something that can shrink: `MainWindow.desk`.
5. The older ones (memory of the card, offscreen numbers that lie, the rare abort of the suite, invented diagrams): last handoff, section 5.

---

## 6. What worked and what did not

**Worked:** reading the real log before choosing the work; a failing test first; looking at every picture; one version per step; pure
functions for judgement (`performance.py`, `best.py`) with the Qt part apart.

**Did not work (do not retry):**
* One widget per card or per result: too slow. Paint.
* `sed -i` on CRLF files: the whole file lands in the diff.
* Commands recognised by loose words: "note that…" ate questions. Every such pattern needs tests with sentences that are *not* commands (`wants` in `performance.py` has them).
* Trusting a rich-text label's default: `widgets.label` is plain text unless `rich=True`; the raw markup made a panel 888 px wide.

---

## 7. Where the dependencies are

Unchanged since the last handoff (its section 7): `.venv` (Python 3.14, PySide6 6.11.2), `runtimes/llama.cpp` (b12977 CUDA),
`runtimes/venv-browser`, `venv-laya`, `venv-voice`, the visual page's pinned libraries. New: 33 maker logos from the Lobe Icons package (MIT, 0.8 MB downloaded for 0.76; `ui/assets/brands/NOTICE.txt`).

| area | key files since 0.69 |
|---|---|
| Notes | `knowledge/`, `ui/knowledge_page.py` |
| Choice of charts | `visual/best.py`, `charts.py`, `web/forms*.js` |
| Models on screen | `ui/model_deck.py`, `model_library.py`, `models_page.py`, `model_bubble.py`, `models/names.py`, `ui/brands.py` |
| Knobs, panel | `ui/dial.py`, `core/effort.py`, `ui/monitor_panel.py`, `ui/meters.py` |
| Performance | `core/performance.py`, `core/selfwatch.py`, `core/placer.py`, `llm/thinking.py`, `ui/replies.py`; data: `performance.jsonl` |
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
| a version's pictures | `scripts\visual_smoke.py --shots <folder> record:version.0.78`, with `QT_QPA_PLATFORM=offscreen`, `QT_QPA_FONTDIR=C:\Windows\Fonts`, `QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu` |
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
* **Sizes, corners and colours come from `ui/theme.py`.** Nothing may need more than 960 × 620.
* **A fake is called a fake.** Never weaken a test.

---

## 10. Thoughts

* **Speed comes before any feature**, and it had two causes: where the model sits, and a model that does not stop thinking. Read the
  log again before touching it a third time.
* **Ten minutes of real use changed the plan** that a day of tests had confirmed. Ask for them after every version that touches the turn.
* **The score is a means.** If it disagrees with how a reply felt, change the score.
* **After speed, truth:** figures with sources, and an Arnold that knows what it can do. Both were asked for in conversation.
* **`chat.py` is still the debt.** 0.78 added two more hooks to it. Split it before recall across conversations goes in.

---

## 11. How this file is made

By the project's `handoff` skill (`.claude/skills/handoff/SKILL.md`). This one is shorter than usual because the last handoff is one day
old: what did not change is linked, not copied. To change what goes in, edit the skill.
