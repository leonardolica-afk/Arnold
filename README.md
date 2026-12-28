# Arnold

A local-first personal AI assistant for Windows. Arnold can:
- chat with a model running on your own GPU (llama.cpp) or with an OpenAI-compatible API you
  choose;
- download and manage GGUF models from Hugging Face;
- carry out browser tasks you authorise, in an isolated browser, with a fast decision model
  (Laya) handling the easy steps and your reasoning model the rest;
- talk: local speech recognition (faster-whisper) and speech synthesis (Kokoro-82M), with the
  streamed reply brightening in step with the voice and an animated eye that shows what Arnold
  is doing (`docs/UI.md`);
- answer with interactive visuals beside its words when a picture helps, up to four in one set
  that move with the voice: charts, diagrams of how a thing works, a 3D globe and maps, 3D scenes
  and molecules, formulas with sliders, data sheets, calendars, lessons, logic circuits (114 types)
  and 55 live labs from the double pendulum to a neural network, each with a guided tour. You can
  change them by talking to them and see the code underneath. Everything is drawn offline from
  validated data (`docs/ARCHITECTURE.md`, "Visual answers");
- answer first with a small local model that makes a guess of its own, while the big model thinks;
- show how it reaches an answer: its chain of thought in words and as a living map in 2D or 3D;
- write formulas, tables and coloured code in the chat, and read formulas aloud as words;
- leave room for the rest of the computer: a performance dial, and a panel that shows what each
  part of Arnold takes;
- explain itself from a record of its own development, in plain words, in depth and in diagrams.

Nothing goes to a remote provider unless you selected it.

## Run

```powershell
.venv\Scripts\python.exe main.py
```

The first time (from the repository root, with Python 3.14 at `C:\Python314`):

```powershell
C:\Python314\python.exe -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements\app.txt
.venv\Scripts\python.exe scripts\setup_runtimes.py --all      # llama.cpp, browser worker, Laya runtime (~4 GB)
.venv\Scripts\python.exe scripts\setup_runtimes.py --voice    # optional: voice runtime + pinned models (~0.9 GB, CPU)
.venv\Scripts\python.exe scripts\setup_runtimes.py --check    # what is installed
```

Then, in the app:
1. **Models → Discover**: download a GGUF model, then use it in Chat. Arnold loads it again at the
   next start and greets you (both can be turned off in Settings → General).
2. **Settings → Voice & appearance → Start voice** (after `--voice` above) to talk to Arnold.
3. **Settings → Decision model → Download / Start** for the fast browser decisions.
4. **Settings → Reasoning → API profiles** if you want an API model; keys can be remembered in
   the Windows Credential Manager.

## Where things are

| what | where |
|---|---|
| settings, library, chats, projects, tasks, logs, vault (encrypted), `.Brain/arnold.brain` (identity) | `%LOCALAPPDATA%\Arnold` |
| model weights | the standard Hugging Face cache (`%USERPROFILE%\.cache\huggingface\hub`) |
| runtimes (llama.cpp, `venv-browser`, `venv-laya`, `venv-voice`) | `runtimes\` (Git-ignored) |
| interface tuning overrides (optional) | `%LOCALAPPDATA%\Arnold\ui_tuning.json` (see `docs/UI.md`) |
| API keys | Windows Credential Manager, only if you tick "Remember", otherwise memory only |

## Working from a second computer

The GitHub repository (public since 2026-12-17) holds the code, tests and docs only. On the
other computer (`HANDOFF.md` has the full checklist, including a cloud session):

```powershell
git clone https://github.com/leonardolica-afk/Arnold.git
cd Arnold
C:\Python314\python.exe -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements\app.txt
.venv\Scripts\python.exe scripts\setup_runtimes.py --all    # runtimes are per machine (not in Git)
```

Then `git pull` before you start and commit/push when you stop. What does **not** travel with Git,
on purpose: model weights (download them again in Models, or copy the Hugging Face cache), the
runtimes, and everything in `%LOCALAPPDATA%\Arnold` (settings, chats, projects, memory, the
encrypted vault, logs). Copy that folder yourself if you want the same chats and vault on both
machines. The vault file stays encrypted, and the same password opens it. API keys stay in each
computer's Credential Manager.

## Develop

```powershell
.venv\Scripts\python.exe -m pip install -r requirements\dev.txt
.venv\Scripts\python.exe scripts\run_tests.py                    # every test (about 3200), about a minute on 12 cores
.venv\Scripts\python.exe -I scripts\ui_snapshots.py <out-folder>  # UI states + motion sheets, offscreen
.venv\Scripts\python.exe -I scripts\build_visual_stage.py         # rebuild the visual page from src/arnold/visual/web
.venv\Scripts\python.exe main.py --visual-demo globe              # developer only: any tests/fixtures/visual name
.venv\Scripts\python.exe scripts\benchmark_browser.py --model <path-to.gguf> --decision --repeats 3
.venv\Scripts\python.exe scripts\gui_acceptance.py main           # real models; then: ... reopen
```

Read next: `docs/ARCHITECTURE.md` (how it works), `docs/UI.md` (interface, shortcuts, tuning),
`docs/UPSTREAMS.md` (third-party components,
pinned versions, licences), `docs/PHASE1_ACCEPTANCE.md` (measured results), `docs/STATUS.md`,
`AGENTS.md` / `CLAUDE.md` (rules for contributors and coding agents). `HANDOFF.md` is the
current handoff (goals, state, what failed, next steps, how to continue elsewhere); the original
project brief is `docs/history/HANDOFF-2026-12-14.md`.
