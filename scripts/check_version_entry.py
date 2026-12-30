"""The rule of the record at the door: no commit of a changed Arnold without a new version and its complete entry.

    .venv\\Scripts\\python.exe -I scripts/check_version_entry.py          says what the newest version still lacks
    .venv\\Scripts\\python.exe -I scripts/check_version_entry.py --hook   the same for Claude Code before a command (.claude/settings.json)

As a hook it reads the command from its input and looks only at ``git commit`` with changes under ``src/arnold``. Code 2 holds the
command back and tells Claude what is missing. It writes nothing and calls no network. Tests, documents and tools can be committed
without a version; nothing in Arnold can.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_WORD = r"(?:[^\s\"';&|]|\"[^\"]*\"|'[^']*')+"
COMMIT = re.compile(rf"\bgit(?:\.exe)?[\"']?(?:\s+-[cC]\s+{_WORD}|\s+--?[\w-]+(?:={_WORD})?)*\s+commit\b(?![-/.\w])")
_VERSION = re.compile(r'^VERSION = "([\d.]+)"', re.M)


def git(*args: str) -> str:
    exe = shutil.which("git") or str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "MinGit" / "cmd" / "git.exe")
    done = subprocess.run([exe, "-c", "core.quotepath=off", *args], cwd=ROOT, capture_output=True, timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else ""


def changed(command: str) -> bool:
    """Whether this commit would take changes of Arnold itself with it: what is staged, or everything when it stages by itself."""
    staged = git("diff", "--cached", "--name-only", "--", "src/arnold")
    by_itself = re.search(r"\bgit\b[^\n;&|]*\sadd\b|\bcommit\b[^\n;&|]*\s(?:-[a-z]*a[a-z]*\b|--all\b)", command) is not None
    return bool(staged.strip()) or (by_itself and bool(git("status", "--porcelain", "--", "src/arnold").strip()))


def verdict(command: str) -> str:
    """Why this command must wait, or nothing."""
    if not COMMIT.search(command) or not changed(command):
        return ""
    now = _VERSION.search((ROOT / "src/arnold/core/about.py").read_text("utf-8"))
    before = _VERSION.search(git("show", "HEAD:src/arnold/core/about.py"))
    if now and before and now[1] == before[1] and "--amend" not in command:
        return f"Arnold changed, but its version is still {now[1]}. Give the change a version of its own and its entry (skill version-report)."
    return lacking()


def lacking() -> str:
    sys.path.insert(0, str(ROOT / "src"))
    try:
        from arnold.core import about
        from arnold.record import complete
        found = complete.missing(about.VERSION)
    except Exception as exc:                      # noqa: BLE001 - a record that cannot be read is not finished either
        return f"The record of Arnold cannot be read: {type(exc).__name__}: {exc}"
    return f"Version {about.VERSION} is not finished. Its entry in Arnold's record still lacks:\n" + "\n".join(f"- {x}" for x in found) + "\nWrite it with the skill version-report." if found else ""


def main() -> int:
    if "--hook" in sys.argv:
        try:
            command = str((json.loads(sys.stdin.buffer.read().decode("utf-8")).get("tool_input") or {}).get("command") or "")
        except (ValueError, AttributeError):
            return 0
        said = verdict(command)
    else:
        said = lacking() or "The entry of the newest version is complete."
        print(said.encode("ascii", "replace").decode())
        return 0 if said.endswith("complete.") else 1
    if said:
        print(said.encode("ascii", "replace").decode(), file=sys.stderr)
    return 2 if said else 0


if __name__ == "__main__":
    raise SystemExit(main())
