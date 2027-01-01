# CLAUDE.md

Follow `AGENTS.md` (the project's rules, project map, commands and invariants). Below are
notes specific to working on this machine.

## Environment
- Windows 11, PowerShell 5.1. Git is portable MinGit: prefix commands with
  `$env:PATH = "$env:LOCALAPPDATA\Programs\MinGit\cmd;$env:PATH"`.
- Application interpreter: `.venv\Scripts\python.exe` (Python 3.14). The runtimes have their own
  interpreters under `runtimes\` (`venv-browser`, `venv-laya`): never install their packages into
  `.venv` or the other way round.
- `ripgrep`-based search skips `runtimes/`, `_references/` and `benchmarks/runs/` (Git-ignored);
  use `Select-String` for those folders.

## At the start of a session
- Run the skill `recurring-limits` first (a hook in `.claude/settings.json` prints its counts). It keeps `docs/PRIORITIES.md`, the
  order of what is worked on. Then `HANDOFF.md`. Skills of this project: `recurring-limits`, `version-report`, `handoff`.

## Working rules that bit before
- Never a bare `python`: it is not the application's. In Git Bash give it `</dev/null` and a `timeout`.
- `sed -i` in Git Bash turns CRLF files (`AGENTS.md`, `docs/STATUS.md`, `ui/theme.py` and others) into LF. Edit bytes, then read
  `git diff --stat` before a commit.
- One test run at a time (`scripts\run_tests.py`, 16 processes, about a minute and a half); change no source while it runs, and
  measure no speed beside it.
- `python -I` ignores `PYTHONIOENCODING`: child JSON output must be ASCII (`ensure_ascii=True`).
- Offscreen Qt renders boxes instead of text unless `QT_QPA_FONTDIR=C:\Windows\Fonts` is set.
- `QSettings('Arnold','Arnold')` is the real registry; tests must fake it, never write to it.
- Real model runs (benchmark, GUI acceptance) are user-triggered; keep new downloads within the
  budget the user approved and say what you downloaded.
- Commit locally on a branch; never push without approval.
- Every change you make bumps the version yourself, without being asked: `src/arnold/core/about.py`
  (`VERSION` +0.01, `RELEASED`, a `CHANGELOG` entry; milestones/`CAN`/`CANNOT` when they change).
- **Every new version ends with its entry in Arnold Updates** (owner's rule, 2026-12-30): release notes, a summary, an explanation
  in depth, every change in detail, interactive visuals of its own, and its sentence in the story. Use the skill `version-report`.
  **Permanent (2027-01-01): you draw the visuals and write the report of every update, always, without being asked**, because Arnold
  answers "what is new?", "where do you stand?" and "what comes next?" from there (`record/desk.py`). `SOON` in `record/ahead.py` is part of it.
  A hook holds back `git commit` while something is missing (`scripts/check_version_entry.py` says what); never go round it.
- Claude Code is a development tool only: Arnold must never depend on Claude Code
  authentication or subscriptions at run time.
