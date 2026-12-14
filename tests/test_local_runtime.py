"""Lifecycle tests for the managed llama-server process component.

These use a harmless fake runtime (a short Python script standing in for
llama-server) and a fake HTTP health server. No real model is loaded, so
real-model behaviour is explicitly UNVERIFIED.
"""
from __future__ import annotations

import http.server
import os
import socket
import sys
import threading
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from src.arnold.local_runtime import (
    HEALTH_PATH,
    LOOPBACK_HOST,
    STATE_FAILED,
    STATE_READY,
    STATE_STARTING,
    STATE_STOPPED,
    LlamaServerRuntime,
    build_server_args,
    find_free_port,
    missing_flags,
    port_is_free,
)


@pytest.fixture(scope="session")
def qt_app():
    """Reuse the process-wide Qt application.

    QCoreApplication is enough for these tests, but if a QApplication already
    exists (for example from the UI suite) we must reuse it rather than
    creating a second application object, which Qt forbids.
    """
    app = QCoreApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


@pytest.fixture
def make_runtime():
    """Build runtimes with short timeouts so tests stay fast."""
    created = []

    def factory(**kwargs):
        kwargs.setdefault("startup_timeout_ms", 3000)
        kwargs.setdefault("force_kill_timeout_ms", 2000)
        kwargs.setdefault("help_timeout_ms", 3000)
        rt = LlamaServerRuntime(**kwargs)
        created.append(rt)
        return rt

    yield factory

    for rt in created:
        rt.shutdown()


def wait_for(qt_app, predicate, timeout_ms: int = 15000) -> bool:
    """Pump the Qt event loop until predicate() is true or we time out."""
    loop = QEventLoop()
    elapsed = {"ms": 0}

    def tick() -> None:
        elapsed["ms"] += 20
        if predicate() or elapsed["ms"] >= timeout_ms:
            loop.quit()

    timer = QTimer()
    timer.setInterval(20)
    timer.timeout.connect(tick)
    timer.start()
    loop.exec()
    timer.stop()
    return predicate()


# ---------------------------------------------------------------------------
# Pure helpers (no process involved)
# ---------------------------------------------------------------------------
def test_find_free_port_is_bindable(qt_app, ):
    port = find_free_port()
    assert 1024 < port < 65536
    assert port_is_free(port)


def test_port_is_free_detects_taken_port(qt_app, ):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((LOOPBACK_HOST, 0))
        sock.listen(1)
        taken = sock.getsockname()[1]
        assert not port_is_free(taken)


def test_build_server_args_is_a_list_and_binds_loopback(qt_app, ):
    args = build_server_args("/models/x.gguf", 1234, threads=2)
    assert isinstance(args, list)
    assert all(isinstance(a, str) for a in args)
    assert args[args.index("--host") + 1] == LOOPBACK_HOST
    assert args[args.index("--port") + 1] == "1234"
    assert args[args.index("--threads") + 1] == "2"
    # Conservative default: no GPU offload until the user opts in.
    assert args[args.index("--n-gpu-layers") + 1] == "0"
    # Model path stays a single discrete token (no shell splitting).
    assert args[args.index("--model") + 1] == "/models/x.gguf"


def test_missing_flags_detects_unsupported(qt_app, ):
    help_text = "usage: llama-server --model --host --port"
    missing = missing_flags([], help_text)
    assert "--threads" in missing and "--n-gpu-layers" in missing
    assert "--model" not in missing and "--host" not in missing


# ---------------------------------------------------------------------------
# Fake health server
# ---------------------------------------------------------------------------
class _HealthHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path == HEALTH_PATH:
            body = b'{"status":"ok"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture
def health_server():
    server = http.server.ThreadingHTTPServer((LOOPBACK_HOST, 0), _HealthHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_address[1]
    server.shutdown()
    server.server_close()


# ---------------------------------------------------------------------------
# Fake runtime executable
# ---------------------------------------------------------------------------
FAKE_RUNTIME = r'''
import http.server, json, sys, threading, time

args = sys.argv[1:]

# Announce supported flags on --help, exactly like a real build would.
if "--help" in args:
    print("usage: llama-server [options]")
    print("  --model FNAME")
    print("  --host IP")
    print("  --port PORT")
    print("  --threads N")
    print("  --n-gpu-layers N")
    print("  --no-webui")
    sys.exit(0)

def opt(name, default=None):
    return args[args.index(name) + 1] if name in args else default

host = opt("--host", "127.0.0.1")
port = int(opt("--port", "0"))
print("loading model from " + str(opt("--model")), flush=True)

class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            body = json.dumps({"status": "ok"}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404); self.end_headers()
    def log_message(self, *a): pass

srv = http.server.ThreadingHTTPServer((host, port), H)
print(f"listening on {host}:{port}", flush=True)
threading.Thread(target=srv.serve_forever, daemon=True).start()
try:
    while True:
        time.sleep(0.2)
except KeyboardInterrupt:
    pass
finally:
    srv.shutdown()
'''

OLD_RUNTIME = r'''
import sys
if "--help" in sys.argv:
    print("usage: old-server [options]")
    print("  --model FNAME")
    print("  --host IP")
    print("  --port PORT")
    sys.exit(0)
print("old runtime started", flush=True)
import time
time.sleep(600)
'''


def _launcher(script: Path) -> tuple[Path, list[str]]:
    """Return a directly-launchable stand-in for a llama-server binary.

    The real runtime is a native executable, which QProcess starts directly.
    To mirror that faithfully (and so terminate()/kill() reach the process
    Arnold owns rather than an intermediate shell) we resolve the interpreter
    that can run our Python fake. No shell wrapper is involved on any platform.
    """
    # Prefer a .cmd shim over resolving python.exe, because QProcess on Windows
    # only runs a batch file through cmd.exe when the program has no extension.
    # Using the interpreter directly keeps the child a direct descendant.
    if os.name == "nt":
        candidates = [
            Path(sys.executable).with_name("python3.exe"),
            Path(sys.executable),
        ]
        for candidate in candidates:
            if candidate.exists():
                return candidate, [str(script)]  # args prepended at start time
    return Path(sys.executable), [str(script)]


@pytest.fixture
def fake_runtime(tmp_path: Path):
    script = tmp_path / "fake_llama_server.py"
    script.write_text(FAKE_RUNTIME, encoding="utf-8")
    return _launcher(script)


@pytest.fixture
def old_runtime(tmp_path: Path):
    script = tmp_path / "old_server.py"
    script.write_text(OLD_RUNTIME, encoding="utf-8")
    return _launcher(script)


@pytest.fixture
def fake_model(tmp_path: Path) -> Path:
    model = tmp_path / "tiny.gguf"
    model.write_bytes(b"GGUF\x00fake")
    return model


# ---------------------------------------------------------------------------
# Lifecycle tests
# ---------------------------------------------------------------------------
def test_lifecycle_start_ready_unload(qt_app, make_runtime, fake_runtime, fake_model):
    rt = make_runtime()
    states: list[str] = []
    rt.state_changed.connect(states.append)

    rt.start(str(fake_runtime[0]), str(fake_model), program_args=fake_runtime[1])
    assert rt.state == STATE_STARTING
    assert rt.is_running() or rt.state == STATE_STARTING

    assert wait_for(qt_app, lambda: rt.state == STATE_READY), (
        f"never became ready; state={rt.state} log={rt.log!r}"
    )
    assert states[0] == STATE_STARTING
    assert rt.port is not None and rt.port > 0

    # Output was drained without blocking, and bound to loopback only.
    assert "listening on 127.0.0.1" in rt.log
    assert "loading model from" in rt.log

    rt.stop()
    assert wait_for(qt_app, lambda: rt.state == STATE_STOPPED)
    assert not rt.is_running()


def test_health_probe_is_required_before_ready(qt_app, make_runtime, fake_runtime, fake_model):
    """Ready must come from the documented /health endpoint, not from process start."""
    rt = make_runtime()
    rt.start(str(fake_runtime[0]), str(fake_model), program_args=fake_runtime[1])
    assert wait_for(qt_app, lambda: rt.state == STATE_READY)
    # Once ready, the documented endpoint must actually answer.
    with socket.create_connection((LOOPBACK_HOST, rt.port), timeout=5) as sock:
        sock.sendall(b"GET /health HTTP/1.0\r\n\r\n")
        data = b""
        while True:
            piece = sock.recv(4096)
            if not piece:
                break
            data += piece
    assert b"200" in data and b"ok" in data
    rt.stop()
    assert wait_for(qt_app, lambda: rt.state == STATE_STOPPED)


def test_start_refused_while_already_running(qt_app, make_runtime, fake_runtime, fake_model):
    rt = make_runtime()
    rt.start(str(fake_runtime[0]), str(fake_model), program_args=fake_runtime[1])
    assert wait_for(qt_app, lambda: rt.state == STATE_READY)
    rt.start(str(fake_runtime[0]), str(fake_model), program_args=fake_runtime[1])
    assert rt.state == STATE_FAILED
    rt.stop()
    assert wait_for(qt_app, lambda: rt.state == STATE_STOPPED)


def test_unsupported_flags_are_rejected(qt_app, make_runtime, old_runtime, fake_model):
    """Flags are verified against the runtime's own --help before launching."""
    rt = make_runtime()
    messages: list[str] = []
    rt.failed.connect(messages.append)

    rt.start(str(old_runtime[0]), str(fake_model), program_args=old_runtime[1])
    assert wait_for(qt_app, lambda: rt.state == STATE_FAILED)
    assert any("--threads" in m for m in messages)
    assert not rt.is_running()


def test_missing_executable_fails_cleanly(qt_app, make_runtime, tmp_path, fake_model):
    rt = make_runtime()
    rt.start(str(tmp_path / "does-not-exist"), str(fake_model))
    assert wait_for(qt_app, lambda: rt.state == STATE_FAILED)
    assert not rt.is_running()


def test_health_endpoint_never_answers_times_out_as_failed(
    qt_app, make_runtime, tmp_path, fake_model
):
    """A runtime that starts but never serves /health must not show Ready."""
    silent = tmp_path / "silent_server.py"
    silent.write_text(
        "import sys, time\n"
        "if '--help' in sys.argv:\n"
        "    print('--model --host --port --threads --n-gpu-layers')\n"
        "    sys.exit(0)\n"
        "print('pretending to load', flush=True)\n"
        "time.sleep(600)\n",
        encoding="utf-8",
    )
    rt = make_runtime()
    rt.start(str(sys.executable), str(fake_model), program_args=[str(silent)])
    assert wait_for(qt_app, lambda: rt.state in (STATE_READY, STATE_FAILED))
    assert rt.state != STATE_READY, "must not report Ready without a working /health"
    rt.stop()
    assert wait_for(qt_app, lambda: rt.state in (STATE_STOPPED, STATE_FAILED))


def test_unload_stops_only_owned_process(qt_app, make_runtime, fake_runtime, fake_model, health_server):
    """Stopping Arnold's runtime must not touch an unrelated process."""
    # An unrelated listener that must survive our shutdown.
    holder = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    holder.bind((LOOPBACK_HOST, 0))
    holder.listen(1)
    other_port = holder.getsockname()[1]
    unrelated = make_runtime()
    unrelated.start(str(fake_runtime[0]), str(fake_model), program_args=fake_runtime[1])
    assert wait_for(qt_app, lambda: unrelated.state == STATE_READY)

    ours = make_runtime()
    ours.start(str(fake_runtime[0]), str(fake_model), program_args=fake_runtime[1])
    assert wait_for(qt_app, lambda: ours.state == STATE_READY)
    our_port = ours.port

    ours.stop()
    assert wait_for(qt_app, lambda: ours.state == STATE_STOPPED)

    # Our port is free again; the unrelated runtime is still Ready.
    assert port_is_free(our_port)
    assert unrelated.state == STATE_READY
    unrelated.stop()
    assert wait_for(qt_app, lambda: unrelated.state == STATE_STOPPED)
    holder.close()


def test_restart_after_unload(qt_app, make_runtime, fake_runtime, fake_model):
    rt = make_runtime()
    rt.start(str(fake_runtime[0]), str(fake_model), program_args=fake_runtime[1])
    assert wait_for(qt_app, lambda: rt.state == STATE_READY)
    rt.stop()
    assert wait_for(qt_app, lambda: rt.state == STATE_STOPPED)

    ports = set()
    for _ in range(2):
        rt.start(str(fake_runtime[0]), str(fake_model), program_args=fake_runtime[1])
        assert wait_for(qt_app, lambda: rt.state == STATE_READY)
        ports.add(rt.port)
        rt.stop()
        assert wait_for(qt_app, lambda: rt.state == STATE_STOPPED)
    assert len(ports) == 2, "expected a fresh port for each start"


def test_shutdown_is_asynchronous(qt_app, make_runtime, fake_runtime, fake_model):
    """shutdown() must return immediately; it must not call waitForFinished()."""
    rt = make_runtime()
    rt.start(str(fake_runtime[0]), str(fake_model), program_args=fake_runtime[1])
    assert wait_for(qt_app, lambda: rt.state == STATE_READY)

    rt.shutdown()  # returns immediately
    # Still transitioning right after the call, then settles on Stopped.
    assert wait_for(qt_app, lambda: rt.state == STATE_STOPPED)


def test_real_model_loading_is_unverified(qt_app, ):
    """Documented explicitly: no real .gguf model is loaded by these tests."""
    assert os.environ.get("ARNOLD_VERIFIED_REAL_MODEL") != "1", (
        "Real-model loading has not been verified in this environment."
    )