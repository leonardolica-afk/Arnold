"""Install a voice model chosen in Models → Discover → Voice Engine.

A faster-whisper (CTranslate2) repository becomes Arnold's hearing, a Kokoro ONNX repository its
voice. The files are fetched by the Hugging Face helper process (``hub_cli snapshot``): pinned to the
commit the user looked at, only the files the voice worker loads (``hub.voice_layout``), every
large file checked against the SHA-256 the Hub publishes. Nothing runs from the repository: the
worker only reads weights (CTranslate2 ``model.bin``, ONNX) and plain JSON/text files.
When the download is verified, ``voice.stt_dir`` / ``voice.tts_dir`` point at it and the voice
worker restarts with it.
"""
from __future__ import annotations

import sys
from typing import Optional

from PySide6.QtCore import QObject, Signal

from ..core.childproc import JsonLineProcess
from ..core.qtlife import retire
from ..models.hub_client import HUB_CLI, HUB_ENV

ROLE_KEYS = {"stt": "voice.stt_dir", "tts": "voice.tts_dir"}
REPO_KEYS = {"stt": "voice.stt_repo", "tts": "voice.tts_repo"}
ROLE_WORDS = {"stt": "hearing (speech recognition)", "tts": "voice (speech synthesis)"}


def install_argv(repo: str, revision: str, patterns: list[str]) -> tuple[str, list[str]]:
    args = ["-I", str(HUB_CLI), "snapshot", repo, revision, "--verify-lfs"]
    for p in patterns:
        args += ["--pattern", p]
    return sys.executable, args


class VoiceInstaller(QObject):
    progress = Signal(str, float)            # repo, 0..1
    finished = Signal(str, bool, str)        # repo, ok, message

    def __init__(self, config, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.config = config
        self.repo = ""
        self.role = ""
        self.fraction = 0.0
        self._proc: Optional[JsonLineProcess] = None
        self._result: Optional[dict] = None

    @property
    def busy(self) -> bool:
        return self._proc is not None

    def install(self, repo: str, revision: str, layout: dict) -> tuple[bool, str]:
        if self._proc is not None:
            return False, f"Already installing {self.repo}."
        role = (layout or {}).get("role")
        if role not in ROLE_KEYS:
            return False, "Arnold's voice worker cannot load this repository's format."
        if len(revision or "") != 40:
            return False, "The repository revision is unknown; open it again."
        program, args = install_argv(repo, revision, layout["patterns"])
        self.repo, self.role, self.fraction, self._result = repo, role, 0.0, None
        proc = JsonLineProcess(program, args, HUB_ENV, parent=self)
        self._proc = proc
        proc.event.connect(self._on_event)
        proc.exited.connect(self._on_exit)
        proc.start()
        return True, f"Downloading {repo} for Arnold's {ROLE_WORDS[role]}…"

    def cancel(self) -> None:
        if self._proc is not None:
            self._proc.kill()

    def _on_event(self, event: dict) -> None:
        kind = event.get("event")
        if kind == "progress" and event.get("total"):
            self.fraction = max(0.0, min(1.0, float(event.get("downloaded", 0)) / float(event["total"])))
            self.progress.emit(self.repo, self.fraction)
        elif kind in ("done", "error"):
            self._result = event

    def _on_exit(self, code: int, tail: str) -> None:
        proc, self._proc = self._proc, None
        if proc is not None:
            retire(proc)
        result = self._result or {}
        if result.get("ok") and result.get("local_path"):
            self.config.set(REPO_KEYS[self.role], self.repo)
            self.config.set(ROLE_KEYS[self.role], result["local_path"])
            self.finished.emit(self.repo, True, f"{self.repo} is now Arnold's {ROLE_WORDS[self.role]}.")
        else:
            message = result.get("message") or (tail.strip().splitlines()[-1] if tail.strip() else
                                                f"The download stopped (exit code {code}).")
            self.finished.emit(self.repo, False, message)
