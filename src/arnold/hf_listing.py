"""Hugging Face repository listing for Local mode.

This module holds two independent pieces:

``build_listing`` (pure)
    Turns ``owner/repository`` text plus a list of repository siblings into a
    structured, JSON-serialisable result. It performs no I/O of its own, which
    makes every filtering and error-classification rule directly testable.

``HfListingProcess`` (Qt)
    Runs the metadata lookup **outside the GUI process** by launching
    ``sys.executable`` with ``hf_listing_cli.py list`` and optionally
    ``hf_listing_cli.py download``. The GUI only reads the JSON
    the helper prints, so a slow or hanging network call can never freeze the
    window, and ``huggingface_hub`` never blocks the Qt event loop.

Scope and honesty rules
-----------------------
* Public repositories only. Cached account credentials are never used, so a
  private repository must fail loudly rather than appear with whatever
  identity the machine happens to have cached.
* A listed ``.gguf`` file is a **candidate**, not a compatibility guarantee.
  Only loading the file proves the runtime can serve it.
* Nothing here downloads a model file.

Error kinds
-----------
``invalid``     the repository id is not ``owner/repository``.
``not_found``   no such public model repository.
``restricted``  exists but needs access (gated, private, or disabled).
``offline``     the hub could not be reached.
``unsupported`` the repository type is not a model repository.
``timeout``     the lookup did not finish in time.
``internal``    anything unexpected, reported rather than swallowed.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

# Errors the helper can report. The GUI maps each to its own wording.
KIND_INVALID = "invalid"
KIND_NOT_FOUND = "not_found"
KIND_RESTRICTED = "restricted"
KIND_OFFLINE = "offline"
KIND_UNSUPPORTED = "unsupported"
KIND_TIMEOUT = "timeout"
KIND_INTERNAL = "internal"

#: Revision requested from the hub. ``None`` means the default branch; the
#: concrete commit actually used is always reported back.
DEFAULT_REVISION = "main"

#: Files below this size are almost certainly sharded blobs or placeholders
#: rather than a loadable single-file model.
MIN_GGUF_BYTES = 1024 * 1024  # 1 MiB

LOOKUP_TIMEOUT_MS = 20000
DOWNLOAD_TIMEOUT_MS = 60000

HELPER_SCRIPT = Path(__file__).resolve().parent / "hf_listing_cli.py"

CANDIDATE_DISCLAIMER = (
    "Listed files are candidates only. A .gguf file may still fail to load "
    "on this machine; only loading it proves compatibility."
)


def build_download_payload(
    repo_id: str, revision: str, filename: str, local_path: str
) -> dict:
    """Build the structured success payload for an out-of-process download."""
    return {
        "ok": True,
        "repo_id": repo_id,
        "revision": revision,
        "filename": filename,
        "local_path": local_path,
    }


# ----------------------------------------------------------------------
# Pure helpers
# ----------------------------------------------------------------------
def validate_repo_id(text: str) -> tuple[Optional[str], Optional[str]]:
    """Validate a repository id.

    Returns ``(normalised, error_kind)``: exactly one is ``None``.
    """
    repo_id = (text or "").strip().strip("/")
    if not repo_id:
        return None, KIND_INVALID
    if repo_id.lower().startswith("http://") or repo_id.lower().startswith("https://"):
        return None, KIND_INVALID
    parts = repo_id.split("/")
    if len(parts) != 2 or not all(parts):
        return None, KIND_INVALID
    if any(" " in part for part in parts):
        return None, KIND_INVALID
    return repo_id, None


def is_gguf_name(name: str) -> bool:
    """True for a file ending in ``.gguf`` (case-insensitive)."""
    return bool(name) and name.lower().endswith(".gguf")


def is_split_part(name: str) -> bool:
    """True for a shard of a split model, e.g. ``model-00002-of-00005.gguf``.

    Split parts are not standalone models, so they are never candidates.
    """
    base = name.rsplit("/", 1)[-1]
    lowered = base.lower()
    if not lowered.endswith(".gguf"):
        return False
    stem = lowered[: -len(".gguf")]
    return "-of-" in stem and any(char.isdigit() for char in stem)


def format_size(num_bytes: Optional[int]) -> str:
    """Human-readable size, or ``"unknown"`` when the hub gave us none."""
    if num_bytes is None:
        return "unknown"
    if not isinstance(num_bytes, (int, float)) or num_bytes < 0:
        return "unknown"
    value = float(num_bytes)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TiB"


def sibling_fields(sibling: Any) -> tuple[str, Optional[int]]:
    """Extract ``(path, size)`` from a ``RepoSibling``/``RepoFile``-like object."""
    name = getattr(sibling, "rfilename", None) or getattr(sibling, "path", None) or ""
    size = getattr(sibling, "size", None)
    if not isinstance(size, (int, float)):
        size = None
    return str(name), size


def select_candidates(siblings: Iterable[Any]) -> tuple[list[dict], dict]:
    """Pick eligible single-file ``.gguf`` entries from repository siblings.

    Returns ``(candidates, skipped)`` where ``candidates`` is a list of dicts
    with ``path``, ``name``, ``size`` and ``size_text`` and ``skipped`` counts
    what was deliberately excluded, so the GUI can explain the difference.
    """
    candidates: list[dict] = []
    skipped = {"not_gguf": 0, "split_parts": 0, "too_small": 0, "size_unknown": 0}

    for sibling in siblings or []:
        path, size = sibling_fields(sibling)
        if not path:
            continue
        if not is_gguf_name(path):
            skipped["not_gguf"] += 1
            continue
        if is_split_part(path):
            skipped["split_parts"] += 1
            continue
        if size is None:
            # Eligible by name; we simply do not know the size.
            skipped["size_unknown"] += 1
        elif size < MIN_GGUF_BYTES:
            skipped["too_small"] += 1
            continue
        candidates.append(
            {
                "path": path,
                "name": path.rsplit("/", 1)[-1],
                "size": int(size) if size is not None else None,
                "size_text": format_size(size),
            }
        )

    candidates.sort(key=lambda item: item["path"].lower())
    return candidates, skipped


def build_listing(
    repo_id: str,
    siblings: Sequence[Any],
    revision: Optional[str] = None,
    total_files: Optional[int] = None,
) -> dict:
    """Build the structured success payload for a repository listing."""
    candidates, skipped = select_candidates(siblings)
    return {
        "ok": True,
        "repo_id": repo_id,
        "requested_revision": revision,
        "revision": revision or DEFAULT_REVISION,
        "files": candidates,
        "skipped": skipped,
        "total_files": total_files if total_files is not None else len(candidates),
        "disclaimer": CANDIDATE_DISCLAIMER,
    }


def build_error(repo_id: str, kind: str, message: str, detail: str = "") -> dict:
    """Build the structured failure payload."""
    return {
        "ok": False,
        "repo_id": repo_id,
        "error": message,
        "kind": kind if kind in _ALL_KINDS else KIND_INTERNAL,
        "detail": detail,
    }


_ALL_KINDS = (
    KIND_INVALID,
    KIND_NOT_FOUND,
    KIND_RESTRICTED,
    KIND_OFFLINE,
    KIND_UNSUPPORTED,
    KIND_TIMEOUT,
    KIND_INTERNAL,
)


# ----------------------------------------------------------------------
# Qt wrapper
# ----------------------------------------------------------------------
class HfListingProcess(QObject):
    """Runs the metadata lookup in a child interpreter and reports JSON.

    Only one lookup may be in flight; a second request while busy is refused
    rather than queued, so repeated clicks cannot pile up processes.
    """

    finished_lookup = Signal(dict)      # structured result (ok or error payload)
    lookup_started = Signal(str)        # repo id being looked up
    busy_changed = Signal(bool)

    def __init__(
        self,
        parent: Optional[QObject] = None,
        python_executable: Optional[str] = None,
        helper_script: Optional[str] = None,
        timeout_ms: int = LOOKUP_TIMEOUT_MS,
    ) -> None:
        super().__init__(parent)
        self._python = python_executable or sys.executable
        self._helper = str(helper_script or HELPER_SCRIPT)
        self._timeout_ms = timeout_ms
        self._proc: Optional[QProcess] = None
        self._stdout = ""
        self._stderr = ""
        self._repo_id = ""
        self._busy = False

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._on_timeout)

    # ------------------------------------------------------------------
    @property
    def busy(self) -> bool:
        return self._busy

    @property
    def repo_id(self) -> str:
        return self._repo_id

    def helper_available(self) -> bool:
        return bool(self._python) and os.path.isfile(self._helper)

    def list_files(
        self, repo_id: str, revision: Optional[str] = None
    ) -> Optional[dict]:
        """Start a list lookup. Returns an error payload when refused/failed early."""
        normalised, error_kind = validate_repo_id(repo_id)
        if error_kind is not None:
            # Reported through the signal, exactly like a network failure.
            self.finished_lookup.emit(
                build_error(
                    (repo_id or "").strip(),
                    error_kind,
                    "Enter a repository id as owner/repository.",
                )
            )
            return None

        if self._busy:
            # Refused, not queued: a second click must not spawn a second
            # process. Returned so the caller can show it if it wants to.
            return build_error(
                normalised,
                KIND_INTERNAL,
                "A listing is already running. Wait for it to finish.",
            )

        if not self.helper_available():
            self.finished_lookup.emit(
                build_error(
                    normalised,
                    KIND_INTERNAL,
                    "The Hugging Face helper script could not be found next to Arnold.",
                )
            )
            return None

        self._repo_id = normalised
        self._stdout = ""
        self._stderr = ""

        proc = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        # Public data only: never let a cached account token authenticate us.
        env.insert("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")
        env.insert("HF_HUB_DISABLE_TELEMETRY", "1")
        env.insert("HF_HUB_DISABLE_PROGRESS_BARS", "1")
        proc.setProcessEnvironment(env)
        proc.readyReadStandardOutput.connect(self._drain_stdout)
        proc.readyReadStandardError.connect(self._drain_stderr)
        proc.finished.connect(self._on_finished)
        proc.errorOccurred.connect(self._on_error)
        self._proc = proc

        # argv is a list; no shell string is ever assembled.
        args = [self._helper, "list", normalised]
        if revision:
            args.append(revision)
        self._set_busy(True)
        self._timer.start(self._timeout_ms)
        proc.start(self._python, args)
        self.lookup_started.emit(normalised)
        return None

    # ------------------------------------------------------------------
    def _set_busy(self, busy: bool) -> None:
        if busy != self._busy:
            self._busy = busy
            self.busy_changed.emit(busy)

    def _drain_stdout(self) -> None:
        proc = self._proc
        if proc is None:
            return
        self._stdout += bytes(proc.readAllStandardOutput()).decode("utf-8", "replace")

    def _drain_stderr(self) -> None:
        proc = self._proc
        if proc is None:
            return
        self._stderr += bytes(proc.readAllStandardError()).decode("utf-8", "replace")

    def _on_error(self, error) -> None:
        proc = self._proc
        if proc is None:
            return
        if error == QProcess.FailedToStart:
            self._cleanup()
            payload = build_error(
                self._repo_id,
                KIND_INTERNAL,
                "Could not start the Hugging Face helper. Check this Python install.",
            )
            self.finished_lookup.emit(payload)

    def _on_timeout(self) -> None:
        proc = self._proc
        if proc is None:
            return
        if proc.state() != QProcess.NotRunning:
            proc.kill()
        self._cleanup()
        payload = build_error(
            self._repo_id,
            KIND_TIMEOUT,
            f"The listing did not finish within {self._timeout_ms // 1000}s.",
        )
        self.finished_lookup.emit(payload)

    def _on_finished(self, exit_code: int, exit_status) -> None:
        proc = self._proc
        stdout = self._stdout
        stderr = self._stderr
        self._cleanup()

        payload = self._parse(stdout)
        if payload is None:
            reason = stderr.strip().splitlines()[-1] if stderr.strip() else (
                f"helper exited with code {exit_code}"
            )
            payload = build_error(
                self._repo_id,
                KIND_INTERNAL,
                "The Hugging Face helper did not return a result.",
                reason,
            )
        self.finished_lookup.emit(payload)

    def _parse(self, stdout: str) -> Optional[dict]:
        text = (stdout or "").strip()
        if not text:
            return None
        # The helper prints exactly one JSON object; take the last line so any
        # incidental library chatter on stdout cannot corrupt the result.
        for line in reversed(text.splitlines()):
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict) and "ok" in parsed:
                return parsed
        return None

    def _cleanup(self) -> None:
        self._timer.stop()
        proc = self._proc
        self._proc = None
        self._set_busy(False)
        if proc is not None:
            proc.deleteLater()

    def shutdown(self) -> None:
        """Stop an in-flight helper; used on application exit."""
        proc = self._proc
        if proc is not None and proc.state() != QProcess.NotRunning:
            proc.kill()
        self._cleanup()