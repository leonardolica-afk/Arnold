"""One owned child process speaking JSON lines (stdout) and optionally stdin.

Used for every helper Arnold starts (Hugging Face helper, browser worker,
decision server). Guarantees:

* the program and arguments are a list (no shell, no quoting issues with
  spaces in paths);
* the child gets a *sanitised* environment: credentials and variables that
  could silently change a runtime's behaviour are removed unless explicitly
  passed in ``extra_env``;
* the child is placed in Arnold's kill-on-close job object, so it cannot
  outlive Arnold;
* stdout is split into complete lines and decoded as UTF-8 only once a line
  is complete; each JSON object becomes one ``event`` signal; anything else
  is kept as log text;
* ``exited`` is emitted exactly once.
"""
from __future__ import annotations

import json
import logging
import os
import re
from typing import Iterable, Optional

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

from . import procjob
from .logsetup import redact

log = logging.getLogger(__name__)

_SECRET_NAME = re.compile(r"(?i)(API_KEY|_TOKEN|TOKEN$|SECRET|PASSWORD|CREDENTIAL)")
_ALWAYS_STRIP_PREFIXES = ("LLAMA_ARG_",)
_ALWAYS_STRIP = {"LLAMA_API_KEY", "HF_TOKEN", "HUGGING_FACE_HUB_TOKEN", "PYTHONPATH", "PYTHONHOME",
                 "PYTHONSTARTUP", "PYTHONINSPECT"}


def sanitized_environment(extra_env: Optional[dict] = None,
                          keep: Iterable[str] = ()) -> QProcessEnvironment:
    keep_set = set(keep)
    env = QProcessEnvironment()
    for name, value in os.environ.items():
        upper = name.upper()
        if name in keep_set:
            env.insert(name, value)
            continue
        if upper in _ALWAYS_STRIP or upper.startswith(_ALWAYS_STRIP_PREFIXES) or _SECRET_NAME.search(upper):
            continue
        env.insert(name, value)
    env.insert("PYTHONIOENCODING", "utf-8")
    env.insert("PYTHONUNBUFFERED", "1")
    for name, value in (extra_env or {}).items():
        env.insert(name, str(value))
    return env


class JsonLineProcess(QObject):
    event = Signal(dict)
    text = Signal(str)            # non-JSON stdout/stderr lines (already redacted)
    started = Signal(int)         # pid
    exited = Signal(int, str)     # exit code (-1 if crashed/killed), stderr tail

    def __init__(self, program: str, args: list[str], extra_env: Optional[dict] = None,
                 parent: Optional[QObject] = None, keep_env: Iterable[str] = (),
                 working_dir: str = "") -> None:
        super().__init__(parent)
        self._program = program
        self._args = list(args)
        self._proc = QProcess(self)
        self._proc.setProcessEnvironment(sanitized_environment(extra_env, keep_env))
        if working_dir:
            self._proc.setWorkingDirectory(working_dir)
        self._proc.readyReadStandardOutput.connect(self._on_stdout)
        self._proc.readyReadStandardError.connect(self._on_stderr)
        self._proc.finished.connect(self._on_finished)
        self._proc.errorOccurred.connect(self._on_error)
        self._proc.started.connect(self._on_started)
        self._out = bytearray()
        self._err = bytearray()
        self._stderr_tail: list[str] = []
        self._done = False
        self.killed = False

    @property
    def pid(self) -> int:
        return int(self._proc.processId() or 0)

    def is_running(self) -> bool:
        return self._proc.state() != QProcess.ProcessState.NotRunning

    def start(self) -> None:
        self._proc.start(self._program, self._args)

    def write(self, payload: dict) -> bool:
        if not self.is_running():
            return False
        # ASCII only: children run as ``python -I``, which ignores PYTHONIOENCODING, so on Windows they read
        # stdin as cp1252 and a raw UTF-8 path such as "Área de Trabalho" arrived garbled (no voice models
        # found). JSON escapes decode to the same text under any encoding.
        data = (json.dumps(payload, ensure_ascii=True) + "\n").encode("ascii")
        return self._proc.write(data) == len(data)

    def close_stdin(self) -> None:
        if self.is_running():
            self._proc.closeWriteChannel()

    def kill(self, tree: bool = True) -> None:
        """Stop the child (and, by default, everything it started, e.g. Chromium)."""
        if not self.is_running():
            return
        self.killed = True
        pid = self.pid
        if tree and pid:
            procjob.kill_tree(pid)  # must run while the parent is alive to find its children
            QTimer.singleShot(1500, self._kill_fallback)
        else:
            self._proc.kill()

    def _kill_fallback(self) -> None:
        if self.is_running():
            self._proc.kill()

    def wait(self, msecs: int) -> bool:
        """Blocking wait; only for application shutdown and tests."""
        return self._proc.waitForFinished(msecs)

    # -- internals ---------------------------------------------------------
    def _on_started(self) -> None:
        procjob.assign_tree(self.pid)   # includes the real interpreter behind a venv launcher
        self.started.emit(self.pid)

    def _lines(self, buffer: bytearray, chunk: bytes):
        buffer.extend(chunk)
        while True:
            idx = buffer.find(b"\n")
            if idx < 0:
                break
            line = bytes(buffer[:idx]).rstrip(b"\r")
            del buffer[: idx + 1]
            yield line.decode("utf-8", "replace")

    def _on_stdout(self) -> None:
        for line in self._lines(self._out, bytes(self._proc.readAllStandardOutput())):
            self._dispatch(line)

    def _dispatch(self, line: str) -> None:
        stripped = line.strip()
        if stripped.startswith("{"):
            try:
                payload = json.loads(stripped)
            except ValueError:
                payload = None
            if isinstance(payload, dict):
                self.event.emit(payload)
                return
        if stripped:
            self.text.emit(redact(stripped))

    def _on_stderr(self) -> None:
        for line in self._lines(self._err, bytes(self._proc.readAllStandardError())):
            clean = redact(line.rstrip())
            if clean:
                self._stderr_tail.append(clean)
                del self._stderr_tail[:-60]
                self.text.emit(clean)

    def _finish(self, code: int) -> None:
        if self._done:
            return
        self._done = True
        if self._out:
            self._dispatch(bytes(self._out).decode("utf-8", "replace"))
            self._out.clear()
        self.exited.emit(code, "\n".join(self._stderr_tail[-20:]))

    def _on_finished(self, code: int, status) -> None:
        self._on_stdout()
        crashed = status == QProcess.ExitStatus.CrashExit
        self._finish(-1 if crashed else int(code))

    def _on_error(self, error) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self._stderr_tail.append(f"Could not start {os.path.basename(self._program)}: "
                                     f"{self._proc.errorString()}")
            self._finish(-2)
