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

## Working rules that bit before
- `python -I` ignores `PYTHONIOENCODING`: child JSON output must be ASCII (`ensure_ascii=True`).
- Offscreen Qt renders boxes instead of text unless `QT_QPA_FONTDIR=C:\Windows\Fonts` is set.
- `QSettings('Arnold','Arnold')` is the real registry; tests must fake it, never write to it.
- Real model runs (benchmark, GUI acceptance) are user-triggered; keep new downloads within the
  budget the user approved and say what you downloaded.
- Commit locally on a branch; never push without approval.
- Every change you make bumps the version yourself, without being asked: `src/arnold/core/about.py`
  (`VERSION` +0.01, `RELEASED`, a `CHANGELOG` entry; milestones/`CAN`/`CANNOT` when they change).
- Claude Code is a development tool only: Arnold must never depend on Claude Code
  authentication or subscriptions at run time.
