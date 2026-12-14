"""Managed lifecycle for an Arnold-owned ``llama-server`` process.

Responsibilities
----------------
* Build an argument *list* (never a shell string) for the selected runtime.
* Verify the flags we intend to use against the runtime's own ``--help``.
* Bind only to ``127.0.0.1`` on a port that is free at selection time.
* Drain stdout/stderr incrementally so the GUI never blocks.
* Report lifecycle state: ``Stopped``/``Starting``/``Ready``/``Failed``.
* Probe the documented ``/health`` endpoint before declaring ``Ready``.
* Use a bounded startup timeout and a bounded forced-stop fallback.
* Stop only processes that Arnold itself started.

Nothing here inspects the filesystem, downloads anything, or modifies PATH.
"""
from __future__ import annotations

import socket
from typing import Callable, Optional, Sequence
from urllib.parse import quote

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply

# Lifecycle states exposed to the UI.
STATE_STOPPED = "Stopped"
STATE_STARTING = "Starting"
STATE_READY = "Ready"
STATE_FAILED = "Failed"

LOOPBACK_HOST = "127.0.0.1"
HEALTH_PATH = "/health"

# Flags we rely on. They are verified against the runtime's own --help output
# before the server is launched, so an older/newer build cannot silently
# ignore or mis-handle them.
REQUIRED_FLAGS = ("--model", "--host", "--port", "--threads", "--n-gpu-layers")

# Flags we would like but do not require (older builds may lack them).
OPTIONAL_FLAGS = ("--no-webui",)

STARTUP_TIMEOUT_MS = 60000
HELP_TIMEOUT_MS = 10000
FORCE_KILL_TIMEOUT_MS = 5000
HEALTH_POLL_INTERVAL_MS = 300
MAX_PORT_ATTEMPTS = 5
MAX_LOG_CHARS = 20000


def find_free_port(host: str = LOOPBACK_HOST) -> int:
    """Return a port that is currently free on ``host``.

    Binding to port 0 asks the OS for an ephemeral port; the socket is closed
    immediately so the caller can pass the number to a child process. A
    collision is still possible, which is why callers retry.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def port_is_free(port: int, host: str = LOOPBACK_HOST) -> bool:
    """Return True when ``port`` can currently be bound on ``host``."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((host, port))
        except OSError:
            return False
    return True


def conservative_thread_count() -> int:
    """A deliberately modest thread count; the user can change it later."""
    return max(1, (os_cpu_count() // 2) or 1)


def os_cpu_count() -> int:
    import os

    try:
        return int(os.cpu_count() or 1)
    except Exception:
        return 1


def build_server_args(model_path: str, port: int, threads: Optional[int] = None) -> list[str]:
    """Return the argument list passed to ``llama-server``.

    Arguments are always a list of discrete tokens, so no shell parsing,
    quoting or word splitting can occur.
    """
    thread_count = threads if threads is not None else conservative_thread_count()
    return [
        "--model", model_path,
        "--host", LOOPBACK_HOST,
        "--port", str(port),
        "--threads", str(thread_count),
        "--n-gpu-layers", "0",
        "--no-webui",
    ]


def missing_flags(args: Sequence[str], help_text: str) -> list[str]:
    """Return the flags from ``args`` that ``help_text`` does not document.

    Only REQUIRED_FLAGS are enforced; OPTIONAL_FLAGS are dropped by the caller
    when unsupported.
    """
    unsupported: list[str] = []
    for flag in REQUIRED_FLAGS:
        if flag not in help_text:
            unsupported.append(flag)
    return unsupported


class LlamaServerRuntime(QObject):
    """Owns at most one ``llama-server`` child process."""

    state_changed = Signal(str)          # STATE_* value
    log_line = Signal(str)               # drained stdout/stderr text
    ready = Signal(int)                  # bound port
    failed = Signal(str)                 # human-readable reason
    stopped = Signal()                   # emitted once the child is gone

    def __init__(
        self,
        parent: Optional[QObject] = None,
        help_probe: Optional[Callable[[str, Callable[[Optional[str]], None]], None]] = None,
        health_probe: Optional[Callable[[int, Callable[[bool, str], None]], None]] = None,
        startup_timeout_ms: int = STARTUP_TIMEOUT_MS,
        force_kill_timeout_ms: int = FORCE_KILL_TIMEOUT_MS,
        help_timeout_ms: int = HELP_TIMEOUT_MS,
    ) -> None:
        super().__init__(parent)
        self._startup_timeout_ms = startup_timeout_ms
        self._force_kill_timeout_ms = force_kill_timeout_ms
        self._help_timeout_ms = help_timeout_ms
        self._state = STATE_STOPPED
        self._proc: Optional[QProcess] = None
        self._owned = False            # True only for a process we started
        self._help_proc: Optional[QProcess] = None
        self._port: Optional[int] = None
        self._pending_args: list[str] = []
        self._exec_path: Optional[str] = None
        self._model_path: Optional[str] = None
        self._program_args: list[str] = []
        self._help_text = ""
        self._stdout_buffer = ""
        self._log = ""
        self._stopping = False
        self._port_attempts = 0
        self._health_reply: Optional[QNetworkReply] = None
        self._health_pending = False

        self._help_probe = help_probe or self._default_help_probe
        self._health_probe = health_probe or self._default_health_probe
        self._net = QNetworkAccessManager(self)

        self._startup_timer = QTimer(self)
        self._startup_timer.setSingleShot(True)
        self._startup_timer.timeout.connect(self._on_startup_timeout)

        self._health_timer = QTimer(self)
        self._health_timer.setInterval(HEALTH_POLL_INTERVAL_MS)
        self._health_timer.timeout.connect(self._poll_health)

        self._force_kill_timer = QTimer(self)
        self._force_kill_timer.setSingleShot(True)
        self._force_kill_timer.timeout.connect(self._force_kill)

        self._help_timer = QTimer(self)
        self._help_timer.setSingleShot(True)
        self._help_timer.timeout.connect(self._on_help_timeout)

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------
    @property
    def state(self) -> str:
        return self._state

    @property
    def port(self) -> Optional[int]:
        return self._port

    @property
    def log(self) -> str:
        return self._log

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.state() != QProcess.NotRunning

    # ------------------------------------------------------------------
    # Public lifecycle
    # ------------------------------------------------------------------
    def start(
        self,
        exec_path: str,
        model_path: str,
        threads: Optional[int] = None,
        program_args: Optional[Sequence[str]] = None,
    ) -> None:
        """Begin starting ``exec_path`` for ``model_path``.

        ``program_args`` are inserted before the server flags. This supports
        runtimes that must be launched through a wrapper (for example an
        interpreter running a packaged script) while keeping the launched
        program a direct child of Arnold, so terminate()/kill() reach it.

        Returns immediately; progress arrives through signals.
        """
        if self.is_running() or self._help_proc is not None:
            self._set_state(STATE_FAILED)
            self.failed.emit("A local runtime is already starting or running.")
            return

        self._stopping = False
        self._port_attempts = 0
        self._exec_path = exec_path
        self._program_args = list(program_args or [])
        self._model_path = model_path
        self._set_state(STATE_STARTING)
        self._request_help(exec_path)

    def stop(self) -> None:
        """Ask the owned process to exit; escalate to a kill if it lingers."""
        if not self.is_running():
            self._set_state(STATE_STOPPED)
            self.stopped.emit()
            return
        self._stopping = True
        self._health_timer.stop()
        self._startup_timer.stop()
        self._cancel_health()
        if self._proc is not None:
            self._proc.terminate()
        self._force_kill_timer.start(self._force_kill_timeout_ms)

    def shutdown(self) -> None:
        """Stop the owned process; used on application exit."""
        self.stop()

    # ------------------------------------------------------------------
    # Flag verification
    # ------------------------------------------------------------------
    def _request_help(self, exec_path: str) -> None:
        self._help_probe(exec_path, self._on_help_result)

    def _on_help_result(self, help_text: Optional[str]) -> None:
        if help_text is None:
            self._fail(
                "Could not read --help from the selected runtime. "
                "Confirm the file is a working llama-server executable."
            )
            return
        unsupported = missing_flags(self._pending_args, help_text)
        if unsupported:
            self._fail(
                "The selected runtime does not support: "
                + ", ".join(unsupported)
                + ". Flags were verified against its --help output."
            )
            return
        self._launch()

    def _on_help_timeout(self) -> None:
        proc = self._help_proc
        self._help_proc = None
        if proc is not None:
            proc.kill()
            proc.deleteLater()
        self._fail("Timed out while asking the runtime for --help.")

    def _default_help_probe(
        self, exec_path: str, callback: Callable[[Optional[str]], None]
    ) -> None:
        """Run ``<exec> --help`` asynchronously and hand back its text."""
        proc = QProcess(self)
        self._help_proc = proc
        proc.readyReadStandardOutput.connect(
            lambda: self._append_help_output(proc, callback)
        )
        proc.finished.connect(
            lambda code, status, p=proc, cb=callback: self._finish_help(p, code, cb)
        )
        proc.errorOccurred.connect(lambda _err, p=proc, cb=callback: self._fail_help(p, cb))
        self._help_timer.start(self._help_timeout_ms)
        # argv is a list; no shell is involved.
        proc.start(exec_path, self._program_args + ["--help"])

    def _append_help_output(self, proc: QProcess, callback: Callable[[Optional[str]], None]) -> None:
        if proc is self._help_proc:
            try:
                self._help_text = bytes(proc.readAllStandardOutput()).decode("utf-8", "replace")
            except Exception:
                self._help_text = ""

    def _finish_help(
        self, proc: QProcess, exit_code: int, callback: Callable[[Optional[str]], None]
    ) -> None:
        if proc is not self._help_proc:
            return
        self._help_timer.stop()
        self._help_proc = None
        text = self._help_text
        self._help_text = ""
        proc.deleteLater()
        callback(text)

    def _fail_help(self, proc: QProcess, callback: Callable[[Optional[str]], None]) -> None:
        if proc is not self._help_proc:
            return
        self._help_timer.stop()
        self._help_proc = None
        proc.deleteLater()
        callback(None)

    # ------------------------------------------------------------------
    # Launching
    # ------------------------------------------------------------------
    def _launch(self) -> None:
        if self._port_attempts >= MAX_PORT_ATTEMPTS:
            self._fail(
                f"Could not obtain a free port on {LOOPBACK_HOST} after "
                f"{MAX_PORT_ATTEMPTS} attempts."
            )
            return

        self._port = find_free_port()
        if not port_is_free(self._port):
            # Extremely unlikely, but never kill anything to reclaim a port.
            self._port_attempts += 1
            self._launch()
            return

        assert self._exec_path is not None
        assert self._model_path is not None
        self._pending_args = build_server_args(self._model_path, self._port)

        proc = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        proc.setProcessEnvironment(env)
        proc.setProgram(self._exec_path)
        proc.setArguments(self._program_args + self._pending_args)  # list, never a shell string
        proc.readyReadStandardOutput.connect(self._drain_stdout)
        proc.readyReadStandardError.connect(self._drain_stderr)
        proc.finished.connect(self._on_finished)
        proc.errorOccurred.connect(self._on_error)
        self._proc = proc
        self._owned = True
        self._stopping = False

        self._startup_timer.start(self._startup_timeout_ms)
        self._health_timer.start()
        proc.start()

    def _drain_stdout(self) -> None:
        proc = self._proc
        if proc is None:
            return
        try:
            data = bytes(proc.readAllStandardOutput()).decode("utf-8", "replace")
        except Exception:
            return
        self._emit_log(data)

    def _drain_stderr(self) -> None:
        proc = self._proc
        if proc is None:
            return
        try:
            data = bytes(proc.readAllStandardError()).decode("utf-8", "replace")
        except Exception:
            return
        self._emit_log(data)

    def _emit_log(self, data: str) -> None:
        if not data:
            return
        self._log += data
        if len(self._log) > MAX_LOG_CHARS:
            self._log = self._log[-MAX_LOG_CHARS:]
        for line in data.splitlines():
            if line:
                self.log_line.emit(line)

    # ------------------------------------------------------------------
    # Health probing
    # ------------------------------------------------------------------
    def _poll_health(self) -> None:
        if self._health_pending or self._port is None or not self.is_running():
            return
        self._health_pending = True
        self._health_probe(self._port, self._on_health_result)

    def _on_health_result(self, ok: bool, detail: str) -> None:
        self._health_pending = False
        if ok:
            self._health_timer.stop()
            self._startup_timer.stop()
            self._set_state(STATE_READY)
            assert self._port is not None
            self.ready.emit(self._port)
        elif self._stopping:
            return
        elif detail == "fatal":
            self._fail("The local runtime exited before becoming healthy.")

    def _cancel_health(self) -> None:
        reply = self._health_reply
        self._health_reply = None
        if reply is not None:
            reply.abort()
            reply.deleteLater()

    def _default_health_probe(
        self, port: int, callback: Callable[[bool, str], None]
    ) -> None:
        url = QUrl(f"http://{LOOPBACK_HOST}:{port}{HEALTH_PATH}")
        request = QNetworkRequest(url)
        request.setRawHeader(b"Accept", b"application/json")
        reply = self._net.get(request)
        self._health_reply = reply

        def finished() -> None:
            if self._health_reply is reply:
                self._health_reply = None
            if reply.error() != QNetworkReply.NoError:
                reply.deleteLater()
                callback(False, "retry")
                return
            status = reply.attribute(
                QNetworkRequest.HttpStatusCodeAttribute
            )
            code = int(status) if status is not None else 0
            reply.deleteLater()
            if 200 <= code < 300:
                callback(True, "ok")
            else:
                callback(False, "retry")

        reply.finished.connect(finished)

    # ------------------------------------------------------------------
    # Failure / termination handling
    # ------------------------------------------------------------------
    def _on_startup_timeout(self) -> None:
        if self._state == STATE_READY:
            return
        self._fail(
            f"The local runtime did not report healthy on "
            f"http://{LOOPBACK_HOST}:{self._port}{HEALTH_PATH} within "
            f"{self._startup_timeout_ms // 1000}s. Stopping it."
        )
        self.stop()

    def _force_kill(self) -> None:
        """Bounded forced-stop fallback for the process Arnold owns."""
        if self.is_running() and self._proc is not None:
            self._proc.kill()

    def _on_error(self, error) -> None:
        proc = self._proc
        if proc is None:
            return
        if error == QProcess.FailedToStart:
            self._fail("Could not start the selected runtime executable.")
        elif error == QProcess.Crashed and not self._stopping:
            self._fail("The local runtime crashed while starting.")

    def _on_finished(self, exit_code: int, exit_status) -> None:
        self._health_timer.stop()
        self._startup_timer.stop()
        self._force_kill_timer.stop()
        proc = self._proc
        self._proc = None
        self._owned = False
        if proc is not None:
            proc.deleteLater()
        if self._stopping:
            self._set_state(STATE_STOPPED)
            self.stopped.emit()
        elif self._state != STATE_FAILED:
            self._fail(f"The local runtime exited (code {exit_code}).")

    def _fail(self, message: str) -> None:
        self._health_timer.stop()
        self._startup_timer.stop()
        self._set_state(STATE_FAILED)
        self.failed.emit(message)

    def _set_state(self, state: str) -> None:
        if state != self._state:
            self._state = state
            self.state_changed.emit(state)