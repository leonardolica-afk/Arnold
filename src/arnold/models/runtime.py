"""Owns the local inference runtime: one ``llama-server`` process.

Lifecycle: stopped -> starting -> loading -> ready -> stopping -> stopped
                         \\-> failed (with a diagnosed reason)

* Launch arguments are a list; the server binds to 127.0.0.1 on a free port.
* A random API key is generated per launch and passed through the
  environment (``LLAMA_API_KEY``), so other local programs cannot use the
  server; ``/health`` is the only unauthenticated endpoint.
* Inherited ``LLAMA_ARG_*`` variables are stripped (they could, for example,
  enable the server's agent/tool mode); ``--tools``/``--agent`` are never
  passed, the web UI and slot endpoint are disabled, ``--offline`` prevents
  any network access by the runtime.
* Ready means: ``/health`` returned 200, ``/v1/models`` lists our alias and
  ``/props`` reported the context size actually allocated.
* The child is in Arnold's kill-on-close job object; stopping kills it.
"""
from __future__ import annotations

import json
import logging
import re
import secrets
import socket
import time
from pathlib import Path
from typing import Optional, Sequence

from PySide6.QtCore import QObject, QProcess, QTimer, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from ..core import net, procjob
from ..core.childproc import sanitized_environment
from ..core.logsetup import redact, register_secret, unregister_secret
from ..core.paths import bundled_llama_servers
from ..core.qtlife import retire

log = logging.getLogger(__name__)

STOPPED, STARTING, LOADING, READY, STOPPING, FAILED = (
    "stopped", "starting", "loading", "ready", "stopping", "failed")
LOOPBACK_HOST = "127.0.0.1"
POLL_MS = 250
STARTUP_TIMEOUT_S = 240
MAX_LOG_LINES = 400
SLEEP_WATCH_MS = 10_000

_FAILURE_PATTERNS = [
    (re.compile(r"unknown model architecture: '([^']+)'"),
     "This model's architecture ('{0}') is not supported by the bundled llama.cpp."),
    (re.compile(r"(?i)(cudaMalloc failed|out of memory|failed to allocate|unable to allocate)"),
     "Not enough GPU/CPU memory for this model with the current context size. "
     "Reduce the context size or GPU layers in Settings, or choose a smaller quantization."),
    (re.compile(r"(?i)(couldn't bind|address already in use|bind\(\) failed)"),
     "The runtime could not bind its local port."),
    (re.compile(r"(?i)(invalid magic|not a gguf|failed to read magic)"),
     "The model file is not a valid GGUF file (corrupted or incomplete?)."),
    (re.compile(r"(?i)(error: invalid argument|unknown argument|error while handling argument)"),
     "The runtime rejected a launch argument (runtime build mismatch?)."),
    (re.compile(r"(?i)(failed to load model|error loading model)"),
     "llama.cpp could not load the model file."),
]


def find_free_port(host: str = LOOPBACK_HOST) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def launch_command(exe: str, args: list[str]) -> tuple[str, list[str]]:
    """Program and arguments of the server process (the test-suite substitutes a fake server here)."""
    return exe, list(args)


def resolve_server(configured: str = "") -> Optional[Path]:
    if configured:
        path = Path(configured)
        return path if path.is_file() else None
    servers = bundled_llama_servers()
    return servers[0] if servers else None


def build_server_args(model_path: str, port: int, alias: str, ctx_size: int, gpu_layers: int = -1,
                      threads: int = 0, cpu_only: bool = False, extra: Sequence[str] = ()) -> list[str]:
    """``cpu_only``: no GPU at all, not even for reading a prompt (llama.cpp sends a CPU model's prompt batches to
    the GPU by default, where they wait behind another model's work; the Conversational Cortex must not).
    ``extra``: the limits of the performance dial (core/governor.py)."""
    args = [
        "--model", model_path,
        "--host", LOOPBACK_HOST,
        "--port", str(port),
        "--alias", alias,
        "--ctx-size", str(ctx_size),
        "--parallel", "1",
        "--jinja",
        "--no-webui",
        "--no-slots",
        "--offline",
        # verbosity 4 adds the load report (device, "offloaded N/M layers to GPU", buffer sizes) that
        # parse_load_info shows in the UI; measured cost: ~180 start-up lines, ~33 lines per request.
        "-lv", "4",
    ]
    if gpu_layers is None or gpu_layers < 0:
        args += ["--n-gpu-layers", "auto"]     # llama.cpp fits layers to free VRAM (--fit on)
    else:
        args += ["--n-gpu-layers", str(gpu_layers)]
    if threads and threads > 0 and "--threads" not in extra:
        args += ["--threads", str(threads)]
    if cpu_only:
        args += ["--device", "none"]
    return args + list(extra)


def diagnose(lines: list[str]) -> str:
    text = "\n".join(lines[-200:])
    for pattern, message in _FAILURE_PATTERNS:
        match = pattern.search(text)
        if match:
            return message.format(*match.groups())
    return ""


def parse_load_info(lines: list[str]) -> dict:
    info: dict = {}
    for line in lines:
        m = re.search(r"offloaded (\d+)/(\d+) layers to GPU", line)
        if m:
            info["gpu_layers"] = f"{m.group(1)}/{m.group(2)}"
        m = re.search(r"\b(CUDA\d+|Vulkan\d+|Metal)\b.*?(?:model )?buffer size\s*=\s*([\d.]+) MiB", line)
        if m and "KV" not in line and "compute" not in line:
            info["device"] = m.group(1)
            # large models report their weights in several buffers: add them up (the last one alone
            # under-reported a 7 GB model as 150 MiB)
            info["model_buffer_mib"] = round(info.get("model_buffer_mib", 0.0) + float(m.group(2)), 2)
        m = re.search(r"using device (\S+) \(([^)]+)\)", line)
        if m:
            info["device_name"] = m.group(2)
        m = re.search(r"assigned to device (\w+)", line)
        if m and "device" not in info:
            info["device"] = m.group(1)
        if "Flash Attention not supported" in line:
            info["flash_attention"] = "off"
    return info


def describe_placement(info: dict) -> str:
    """Short, factual placement text for the UI, e.g. 'GPU RTX 5060 Ti · 37/37 layers on GPU'."""
    layers = info.get("gpu_layers", "")
    if layers.startswith("0/"):
        return "CPU only (0 layers on GPU)"
    device = info.get("device", "")
    name = (info.get("device_name") or "").replace("NVIDIA GeForce ", "")
    parts = []
    if device:
        parts.append(f"GPU {name}" if name and device.upper().startswith(("CUDA", "VULKAN", "METAL")) else device)
    if layers:
        parts.append(f"{layers} layers on GPU")
    return " · ".join(parts)


class LlamaServer(QObject):
    state_changed = Signal(str)
    ready = Signal()
    failed = Signal(str)
    stopped = Signal()
    log_line = Signal(str)
    sleep_changed = Signal(bool)     # it left the memory after a while without work, or came back

    def __init__(self, parent: Optional[QObject] = None, startup_timeout_s: int = STARTUP_TIMEOUT_S) -> None:
        super().__init__(parent)
        self._state = STOPPED
        self._proc: Optional[QProcess] = None
        self._net = QNetworkAccessManager(self)
        self._poll = QTimer(self)
        self._poll.setInterval(POLL_MS)
        self._poll.timeout.connect(self._probe_health)
        self._deadline = 0.0
        self._startup_timeout_s = startup_timeout_s
        self._pending: Optional[QNetworkReply] = None
        self._lines: list[str] = []
        self._buf = bytearray()
        self.api_key = ""
        self.port: Optional[int] = None
        self.alias = ""
        self.model: dict = {}
        self.props: dict = {}
        self.n_ctx: Optional[int] = None
        self.load_seconds: Optional[float] = None
        self.load_info: dict = {}
        self.error = ""
        self.exe = ""
        self.args: list[str] = []
        self._started_at = 0.0
        self._generation = 0
        self.asleep = False
        self._sleep_watch = QTimer(self)
        self._sleep_watch.setInterval(SLEEP_WATCH_MS)
        self._sleep_watch.timeout.connect(self._look_asleep)

    # -- state ---------------------------------------------------------------
    @property
    def state(self) -> str:
        return self._state

    @property
    def base_url(self) -> str:
        return f"http://{LOOPBACK_HOST}:{self.port}" if self.port else ""

    @property
    def model_key(self) -> str:
        return self.model.get("key", "")

    @property
    def pid(self) -> int:
        return int(self._proc.processId() or 0) if self._proc is not None else 0

    def is_ready(self) -> bool:
        return self._state == READY

    def log_tail(self, n: int = 80) -> list[str]:
        return self._lines[-n:]

    def _set_state(self, state: str) -> None:
        if state != self._state:
            self._state = state
            self.state_changed.emit(state)

    # -- commands ------------------------------------------------------------
    def start(self, model: dict, exe: Optional[Path], ctx_size: int = 8192, gpu_layers: int = -1,
              threads: int = 0, alias: str = "arnold-local", cpu_only: bool = False,
              extra: Sequence[str] = ()) -> bool:
        """Load ``model`` (a registry entry). Returns False if refused immediately."""
        if self._proc is not None:
            # Refuse without touching the running server (it used to be killed by _fail here).
            log.warning("start refused: a model is already loaded or loading; unload it first")
            return False
        if exe is None or not Path(exe).is_file():
            self._fail("llama-server is not installed. Run scripts/setup_runtimes.py "
                       "(or set the runtime path in Settings → Local runtime).")
            return False
        path = Path(model.get("path", ""))
        if not path.is_file():
            self._fail(f"The model file is missing: {path}")
            return False
        self._generation += 1
        self.model = dict(model)
        self.error = ""
        self.props = {}
        self.n_ctx = None
        self.load_seconds = None
        self.load_info = {}
        self._lines = []
        self._buf = bytearray()
        self.port = find_free_port()
        self.alias = alias
        if self.api_key:
            unregister_secret(self.api_key)
        self.api_key = secrets.token_urlsafe(24)
        register_secret(self.api_key)
        self.exe = str(exe)
        self.args = build_server_args(str(path), self.port, self.alias, ctx_size, gpu_layers, threads, cpu_only, extra)
        proc = QProcess(self)
        # The load report (-lv 4) opens the graphics card to describe it, and holds 172 MB of it even with "--device none"
        # (measured 2026-12-31): a server that runs on the processor does not get to see the card.
        proc.setProcessEnvironment(sanitized_environment({"LLAMA_API_KEY": self.api_key, **({"CUDA_VISIBLE_DEVICES": "-1"} if cpu_only else {})}))
        program, arguments = launch_command(self.exe, self.args)
        proc.setProgram(program)
        proc.setArguments(arguments)
        proc.setWorkingDirectory(str(Path(self.exe).parent))
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        gen = self._generation
        proc.readyReadStandardOutput.connect(lambda p=proc: self._drain(p))
        proc.started.connect(lambda p=proc: procjob.assign_tree(int(p.processId())))
        proc.finished.connect(lambda code, status, p=proc, g=gen: self._on_finished(p, g, code, status))
        proc.errorOccurred.connect(lambda err, p=proc, g=gen: self._on_error(p, g, err))
        self._proc = proc
        self._started_at = time.monotonic()
        self._deadline = self._started_at + self._startup_timeout_s
        self._set_state(STARTING)
        log.info("starting llama-server for %s on port %s", path.name, self.port)
        proc.start()
        self._poll.start()
        return True

    def stop(self) -> None:
        """Unload: kill the server (llama-server keeps no state worth a graceful exit)."""
        self._poll.stop()
        self._set_asleep(False)
        self._abort_pending()
        if self._proc is None:
            if self._state != STOPPED:
                self._set_state(STOPPED)
                self.stopped.emit()
            return
        self._set_state(STOPPING)
        self._proc.kill()

    def shutdown(self, wait_ms: int = 3000) -> None:
        proc = self._proc
        self.stop()
        if proc is not None:
            proc.waitForFinished(wait_ms)

    # -- process events ------------------------------------------------------
    def _drain(self, proc: QProcess) -> None:
        if proc is not self._proc:
            return
        self._buf.extend(bytes(proc.readAllStandardOutput()))
        while True:
            idx = self._buf.find(b"\n")
            if idx < 0:
                break
            line = redact(bytes(self._buf[:idx]).decode("utf-8", "replace").rstrip())
            del self._buf[: idx + 1]
            if line:
                self._lines.append(line)
                if len(self._lines) > MAX_LOG_LINES:
                    del self._lines[: len(self._lines) - MAX_LOG_LINES]
                self.log_line.emit(line)

    def _on_error(self, proc: QProcess, gen: int, err) -> None:
        if gen != self._generation or proc is not self._proc:
            return
        if err == QProcess.ProcessError.FailedToStart:
            self._proc = None
            retire(proc)
            self._fail(f"Could not start llama-server: {proc.errorString()}")

    def _on_finished(self, proc: QProcess, gen: int, code: int, status) -> None:
        import shiboken6

        if not shiboken6.isValid(proc):    # interpreter shutdown: Qt already destroyed the process object
            return
        self._drain(proc)
        if proc is not self._proc:
            retire(proc)
            return
        self._proc = None
        retire(proc)
        self._poll.stop()
        self._set_asleep(False)
        self._abort_pending()
        if self._state == STOPPING:
            self._set_state(STOPPED)
            self.stopped.emit()
            return
        if self._state == FAILED:
            return  # already reported (we killed it after a failure)
        reason = diagnose(self._lines) or f"llama-server exited unexpectedly (code {code})."
        self._fail(reason)

    def _fail(self, message: str) -> None:
        self._poll.stop()
        self._abort_pending()
        self.error = message
        log.warning("local runtime failed: %s", message)
        if self._proc is not None:
            self._proc.kill()
        self._set_state(FAILED)
        self.failed.emit(message)

    # -- sleep ---------------------------------------------------------------
    def _set_asleep(self, on: bool) -> None:
        if not on and self._state != READY:
            self._sleep_watch.stop()
        if on != self.asleep:
            self.asleep = on
            log.info("local model %s", "left the memory after a while without work" if on else "is back in memory")
            self.sleep_changed.emit(on)

    def woken(self) -> None:
        """A request is on its way: the server loads its model again by itself."""
        self._set_asleep(False)

    def _look_asleep(self) -> None:
        if self._state == READY and self._pending is None:
            self._request("/props", True, self._on_sleep_props)      # does not wake it

    def _on_sleep_props(self, status: int, body: bytes, error) -> None:
        try:
            props = json.loads(body.decode("utf-8")) if status == 200 else {}
        except ValueError:
            return
        if isinstance(props, dict) and "is_sleeping" in props and self._state == READY:
            self._set_asleep(bool(props["is_sleeping"]))

    # -- readiness -----------------------------------------------------------
    def _abort_pending(self) -> None:
        reply = self._pending
        self._pending = None
        if reply is not None:
            reply.abort()
            retire(reply)

    def _request(self, path: str, auth: bool, handler) -> None:
        req = net.request(self.base_url + path, {"Authorization": f"Bearer {self.api_key}"} if auth else None, 5000)
        reply = self._net.get(req)
        self._pending = reply
        gen = self._generation

        def done() -> None:
            if self._pending is reply:
                self._pending = None
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            body = bytes(reply.readAll())
            error = reply.error()
            retire(reply)
            if gen != self._generation or self._proc is None:
                return
            handler(int(status) if status is not None else 0, body, error)

        reply.finished.connect(done)

    def _probe_health(self) -> None:
        if self._proc is None or self._pending is not None:
            return
        if time.monotonic() > self._deadline:
            self._fail(diagnose(self._lines) or
                       f"The model did not become ready within {self._startup_timeout_s} seconds.")
            return
        self._request("/health", False, self._on_health)

    def _on_health(self, status: int, body: bytes, error) -> None:
        if status == 503:
            self._set_state(LOADING)
        elif status == 200:
            self._poll.stop()
            self._request("/v1/models", True, self._on_models)

    def _on_models(self, status: int, body: bytes, error) -> None:
        try:
            ids = [m.get("id") for m in json.loads(body.decode("utf-8")).get("data", [])]
        except (ValueError, AttributeError):
            ids = []
        if status != 200 or self.alias not in ids:
            self._fail(f"The runtime answered /v1/models with HTTP {status} and did not list the loaded model.")
            return
        self._request("/props", True, self._on_props)

    def _on_props(self, status: int, body: bytes, error) -> None:
        try:
            props = json.loads(body.decode("utf-8")) if status == 200 else {}
        except ValueError:
            props = {}
        self.props = props if isinstance(props, dict) else {}
        settings = self.props.get("default_generation_settings") or {}
        n_ctx = settings.get("n_ctx") or self.props.get("n_ctx")
        self.n_ctx = int(n_ctx) if isinstance(n_ctx, (int, float)) and n_ctx else None
        self.load_seconds = round(time.monotonic() - self._started_at, 2)
        self.load_info = parse_load_info(self._lines)
        self._set_state(READY)
        if "--sleep-idle-seconds" in self.args:
            self._sleep_watch.start()
        log.info("llama-server ready in %.2fs (n_ctx=%s, %s)", self.load_seconds, self.n_ctx, self.load_info)
        self.ready.emit()
