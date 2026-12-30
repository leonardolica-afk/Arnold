"""Filesystem locations used by Arnold.

Everything Arnold writes lives under one data directory so it is easy to back
up, inspect or delete:

``ARNOLD_DATA_DIR`` (default ``%LOCALAPPDATA%\\Arnold``)
    config.json, identity.json, models.json, tasks.json, data_sources.json, logs/, browser/

``ARNOLD_RUNTIMES_DIR`` (default ``<repo>/runtimes``)
    isolated runtime environments created by ``scripts/setup_runtimes.py``:
    ``venv-browser`` (browser worker), ``venv-laya`` (decision model) and
    ``llama.cpp/<build>`` (llama-server binaries).

Both can be overridden with environment variables; the test-suite does so to
guarantee it never touches the real user store.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent.parent          # src/arnold
REPO_ROOT = PACKAGE_DIR.parent.parent                          # repository root


def data_dir() -> Path:
    override = os.environ.get("ARNOLD_DATA_DIR")
    if override:
        base = Path(override)
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "Arnold"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "arnold"
    base.mkdir(parents=True, exist_ok=True)
    return base


def data_dir_is_default() -> bool:
    """False when ``ARNOLD_DATA_DIR`` points somewhere else (tests, temporary stores).

    One-time imports from the pre-recovery app (QSettings, legacy keyring entry)
    only run for the default store so a temporary store never consumes them.
    """
    return not os.environ.get("ARNOLD_DATA_DIR")


def runtimes_dir() -> Path:
    override = os.environ.get("ARNOLD_RUNTIMES_DIR")
    return Path(override) if override else REPO_ROOT / "runtimes"


def logs_dir() -> Path:
    path = data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def browser_data_dir() -> Path:
    """Parent of the isolated, Arnold-only browser profiles."""
    path = data_dir() / "browser"
    path.mkdir(parents=True, exist_ok=True)
    return path


def venv_python(name: str) -> Path:
    """Interpreter of an isolated runtime venv (``venv-browser``/``venv-laya``)."""
    venv = runtimes_dir() / name
    if sys.platform == "win32":
        return venv / "Scripts" / "python.exe"
    return venv / "bin" / "python"


def bundled_llama_servers() -> list[Path]:
    """llama-server executables installed by the setup script, newest first."""
    root = runtimes_dir() / "llama.cpp"
    exe = "llama-server.exe" if sys.platform == "win32" else "llama-server"
    if not root.is_dir():
        return []
    found = [p / exe for p in root.iterdir() if (p / exe).is_file()]
    return sorted(found, key=lambda p: p.parent.name, reverse=True)


def playwright_chromium() -> Path | None:
    """Chromium installed by Playwright (never the user's own browser)."""
    if sys.platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright"
        pattern = ("chrome-win64", "chrome.exe")
    else:
        root = Path.home() / ".cache" / "ms-playwright"
        pattern = ("chrome-linux", "chrome")
    if not root.is_dir():
        return None
    builds = sorted((p for p in root.glob("chromium-*") if p.is_dir()), reverse=True)
    for build in builds:
        exe = build / pattern[0] / pattern[1]
        if exe.is_file():
            return exe
    return None
