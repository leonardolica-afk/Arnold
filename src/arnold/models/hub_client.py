"""Qt side of Hugging Face discovery: runs ``hub_cli.py`` asynchronously.

Each kind of request (search, repository details) has at most one helper
process; a newer request replaces an older one, so typing quickly can never
pile up processes and a stale answer can never overwrite a newer one.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

from ..core.childproc import JsonLineProcess
from ..core.qtlife import retire
from .hub import KIND_INTERNAL, KIND_TIMEOUT, build_error

HUB_CLI = Path(__file__).resolve().with_name("hub_cli.py")
HUB_ENV = {
    "HF_HUB_DISABLE_TELEMETRY": "1",
    "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1",
    "HF_HUB_DISABLE_SYMLINKS_WARNING": "1",
    "HF_HUB_DISABLE_PROGRESS_BARS": "1",
}
REQUEST_TIMEOUT_MS = 30_000


def helper_argv(*args: str) -> tuple[str, list[str]]:
    return sys.executable, ["-I", str(HUB_CLI), *args]


class _Request(QObject):
    done = Signal(dict)

    def __init__(self, args: list[str], timeout_ms: int, parent: QObject) -> None:
        super().__init__(parent)
        program, argv = helper_argv(*args)
        self._proc = JsonLineProcess(program, argv, HUB_ENV, parent=self)
        self._proc.event.connect(self._on_event)
        self._proc.exited.connect(self._on_exit)
        self._result: Optional[dict] = None
        self._finished = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._on_timeout)
        self._timeout_ms = timeout_ms

    def start(self) -> None:
        self._timer.start(self._timeout_ms)
        self._proc.start()

    def abort(self) -> None:
        self._finished = True
        self._timer.stop()
        self._proc.kill(tree=False)

    def _on_event(self, payload: dict) -> None:
        if payload.get("event") in ("search", "repo", "recommend", "showcase", "error"):
            self._result = payload

    def _on_timeout(self) -> None:
        if self._finished:
            return
        self._proc.kill(tree=False)
        self._emit(build_error("", KIND_TIMEOUT, "Hugging Face did not answer within "
                                                 f"{self._timeout_ms // 1000} seconds."))

    def _on_exit(self, code: int, stderr_tail: str) -> None:
        if self._finished:
            return
        if self._result is None:
            self._emit(build_error("", KIND_INTERNAL, "The Hugging Face helper stopped without a result.",
                                   stderr_tail[-800:]))
        else:
            self._emit(self._result)

    def _emit(self, payload: dict) -> None:
        if self._finished:
            return
        self._finished = True
        self._timer.stop()
        self.done.emit(payload)
        retire(self)


class HubClient(QObject):
    search_finished = Signal(int, dict)
    repo_finished = Signal(int, dict)
    recommend_finished = Signal(int, dict)
    showcase_finished = Signal(int, dict)
    busy_changed = Signal(str, bool)   # "search"/"repo", busy

    def __init__(self, parent: Optional[QObject] = None, timeout_ms: int = REQUEST_TIMEOUT_MS) -> None:
        super().__init__(parent)
        self._timeout_ms = timeout_ms
        self._active: dict[str, Optional[_Request]] = {"search": None, "repo": None, "recommend": None,
                                                       "showcase": None}
        self._seq = 0

    def _launch(self, kind: str, args: list[str], signal, timeout_ms: Optional[int] = None) -> int:
        previous = self._active.get(kind)
        if previous is not None:
            previous.abort()
        self._seq += 1
        seq = self._seq
        request = _Request(args, timeout_ms or self._timeout_ms, self)
        self._active[kind] = request

        def finished(payload: dict, req=request, s=seq) -> None:
            if self._active.get(kind) is req:
                self._active[kind] = None
                self.busy_changed.emit(kind, False)
                signal.emit(s, payload)

        request.done.connect(finished)
        self.busy_changed.emit(kind, True)
        request.start()
        return seq

    def search(self, query: str, author: str = "", sort: str = "downloads", limit: int = 40,
               kind: str = "gguf") -> int:
        args = ["search", query or "", "--sort", sort, "--limit", str(limit)]
        if kind != "gguf":
            args += ["--kind", kind]
        if author:
            args += ["--author", author]
        return self._launch("search", args, self.search_finished)

    def repo(self, repo_id: str, revision: str = "") -> int:
        args = ["repo", repo_id]
        if revision:
            args += ["--revision", revision]
        return self._launch("repo", args, self.repo_finished)

    def recommend(self, vram_mb: int, ram_mb: int, ctx: int = 8192) -> int:
        args = ["recommend", "--vram-mb", str(int(vram_mb)), "--ram-mb", str(int(ram_mb)), "--ctx", str(int(ctx))]
        return self._launch("recommend", args, self.recommend_finished, timeout_ms=150_000)

    def showcase(self, vram_mb: int, ram_mb: int, ctx: int = 8192) -> int:
        args = ["showcase", "--vram-mb", str(int(vram_mb)), "--ram-mb", str(int(ram_mb)), "--ctx", str(int(ctx))]
        return self._launch("showcase", args, self.showcase_finished, timeout_ms=240_000)

    def shutdown(self) -> None:
        for kind, request in self._active.items():
            if request is not None:
                request.abort()
            self._active[kind] = None
