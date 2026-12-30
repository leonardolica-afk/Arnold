"""Owner of the System 1 decision runtime (Laya) in the GUI process.

The decision model never runs in the GUI process: this class downloads the
pinned checkpoint (through the Hugging Face helper process), starts
``decision/server.py`` inside the isolated ``venv-laya`` interpreter, tracks
its state, exposes the loopback endpoint to the browser worker and runs the
"Test decision" check. It owns exactly one server process at a time.

States
    not_installed   the venv-laya runtime is missing (scripts/setup_runtimes.py)
    not_downloaded  the pinned checkpoint is not in the model cache
    downloading     fetching the checkpoint
    stopped         ready to start
    starting        process launched, loading weights
    ready           serving /v1/decide
    stopping
    failed          see ``error``
"""
from __future__ import annotations

import json
import logging
import secrets
import time
import urllib.request
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

from ..core.background import run_in_background
from ..core.childproc import JsonLineProcess
from ..core.logsetup import register_secret, unregister_secret
from ..core.paths import venv_python
from ..core.qtlife import retire
from ..models.hub_client import HUB_CLI, HUB_ENV
from ..models.registry import default_hf_cache

log = logging.getLogger(__name__)

SERVER = Path(__file__).resolve().parent / "server.py"
PATTERNS = ["rl_agent_config.json", "model.safetensors", "tokenizer/*", "encoder/*"]
START_TIMEOUT_MS = 180_000
GPU_HEADROOM_MB = 3072      # Laya (~1.25 GB) + its CUDA context + room for the reasoning model's buffers


def free_vram_mb() -> Optional[int]:
    """Free memory of the first NVIDIA GPU (nvidia-smi), or None when it cannot be read."""
    import subprocess

    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return int(out.stdout.strip().splitlines()[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def pick_device(requested: str, free_mb: Optional[int]) -> tuple[str, str]:
    """"auto" puts Laya on the GPU only when it leaves real headroom. On Windows a full GPU does not
    fail: the driver pages GPU memory into system RAM (sysmem fallback) and the reasoning model next
    to Laya silently becomes 5-10x slower; browser tasks then looked frozen at the first System 2 step.
    Measured 2026-12-23 (RTX 4070 Ti 12 GB, the same read-only task): Laya on the GPU beside a 10 GB 27B
    model: 181 s (each reasoning step 17-45 s); on the CPU: 26 s. A decision takes ~0.12 s on the GPU and
    ~5 s on the CPU, about one 27B step, so on the CPU System 1 keeps tasks working but hardly faster;
    with a 4B reasoning model (room on the GPU) the hybrid task took 4.8 s against 7.4 s."""
    if requested != "auto":
        return requested, f"{requested} (chosen in Settings)"
    if free_mb is None:
        return "cpu", "cpu (free GPU memory unknown)"
    if free_mb < GPU_HEADROOM_MB:
        return "cpu", (f"cpu (only {free_mb} MB of GPU memory free; the GPU stays with the reasoning model. "
                       "On the CPU a decision takes seconds, about one reasoning step: load a smaller "
                       "reasoning model to give System 1 the GPU)")
    return "auto", f"gpu ({free_mb} MB free)"

TEST_PAGE = {
    "url": "http://127.0.0.1/docs/index.html", "title": "Docs home",
    "text": "Documentation home. Search the documentation. Getting started. API reference. Changelog.",
    "actions": [
        {"id": "e1", "kind": "fill", "node": 1, "label": "Search docs", "role": "searchbox", "current_value": "",
         "value": ""},
        {"id": "e2", "kind": "click", "node": 2, "label": "Go", "role": "button"},
        {"id": "e3", "kind": "click", "node": 3, "label": "Getting started", "role": "link"},
        {"id": "e4", "kind": "click", "node": 4, "label": "API reference", "role": "link"},
        {"id": "e5", "kind": "click", "node": 5, "label": "Changelog", "role": "link"},
        {"id": "scroll_down", "kind": "scroll", "label": "Scroll down"},
        {"id": "wait", "kind": "wait", "label": "Wait for the page to update"},
    ],
}
TEST_GOAL = "Open the API reference page."
TEST_EXPECTED = {"operation": "CLICK", "node": 4}


class DecisionRuntime(QObject):
    state_changed = Signal(str)
    progress = Signal(dict)           # download progress events
    test_finished = Signal(dict)
    log_line = Signal(str)

    def __init__(self, config, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.config = config
        self.state = ""
        self.error = ""
        self.info: dict = {}
        self._proc: Optional[JsonLineProcess] = None
        self._download: Optional[JsonLineProcess] = None
        self._token = ""
        self._port = 0
        self._log: list[str] = []
        self._start_timer = QTimer(self)
        self._start_timer.setSingleShot(True)
        self._start_timer.timeout.connect(self._on_start_timeout)
        self.refresh()

    # -- facts ------------------------------------------------------------------------
    @property
    def repo(self) -> str:
        return self.config.get("decision.checkpoint_repo")

    @property
    def revision(self) -> str:
        return self.config.get("decision.checkpoint_revision")

    @property
    def sha256(self) -> str:
        return self.config.get("decision.checkpoint_sha256")

    def python(self) -> Path:
        return venv_python("venv-laya")

    def installed(self) -> bool:
        return self.python().is_file()

    def snapshot_dir(self) -> Optional[Path]:
        explicit = self.config.get("decision.checkpoint_path", "")
        if explicit:
            path = Path(explicit)
        else:
            cache = Path(self.config.get("downloads.cache_dir", "") or default_hf_cache())
            path = cache / ("models--" + self.repo.replace("/", "--")) / "snapshots" / self.revision
        if (path / "rl_agent_config.json").is_file() and (path / "model.safetensors").is_file():
            return path
        return None

    def log_text(self) -> str:
        return "\n".join(self._log[-200:])

    def _set_state(self, state: str, error: str = "") -> None:
        self.error = error
        if state != self.state:
            self.state = state
            self.state_changed.emit(state)
        elif error:
            self.state_changed.emit(state)

    def _append_log(self, line: str) -> None:
        self._log.append(line)
        del self._log[:-400]
        self.log_line.emit(line)

    def refresh(self) -> None:
        """Recompute the idle state (after setup, downloads or config changes)."""
        if self.state in ("downloading", "starting", "ready", "stopping"):
            return
        if not self.installed():
            self._set_state("not_installed")
        elif self.snapshot_dir() is None:
            self._set_state("not_downloaded")
        elif self.state != "failed":
            self._set_state("stopped")

    # -- download ----------------------------------------------------------------------
    def download(self) -> tuple[bool, str]:
        if self._download is not None or self.state in ("starting", "ready", "stopping"):
            return False, "Busy."
        import sys

        args = ["-I", str(HUB_CLI), "snapshot", self.repo, self.revision]
        for pattern in PATTERNS:
            args += ["--pattern", pattern]
        args += ["--expect", f"model.safetensors={self.sha256}"]
        cache = self.config.get("downloads.cache_dir", "")
        if cache:
            args += ["--cache-dir", cache]
        proc = JsonLineProcess(sys.executable, args, extra_env=HUB_ENV, parent=self)
        self._download = proc
        proc.event.connect(self._on_download_event)
        proc.text.connect(self._append_log)
        proc.exited.connect(self._on_download_exit)
        self._set_state("downloading")
        proc.start()
        return True, "Downloading the decision checkpoint…"

    def cancel_download(self) -> None:
        if self._download is not None:
            self._download.kill()

    def _on_download_event(self, event: dict) -> None:
        kind = event.get("event")
        if kind in ("start", "progress", "verifying"):
            self.progress.emit(event)
        elif kind == "done":
            self.progress.emit(event)
            self._append_log(f"checkpoint ready at {event.get('local_path')}")
        elif kind == "error":
            self.error = event.get("message", "Download failed.")
            self._append_log(f"download error: {event.get('kind')}: {event.get('detail') or self.error}")

    def _on_download_exit(self, code: int, _tail: str) -> None:
        proc, self._download = self._download, None
        if proc is not None:
            retire(proc)
        error = self.error if code != 0 else ""
        if proc is not None and proc.killed:
            error = "Download cancelled."
        self.state = ""
        self.refresh()
        if error:
            self._set_state(self.state, error)

    # -- server --------------------------------------------------------------------------
    def start(self) -> tuple[bool, str]:
        if self.state in ("starting", "ready"):
            return True, "Already running."
        if self.state in ("downloading", "stopping"):
            return False, "Busy."
        if not self.installed():
            self._set_state("not_installed", "The decision runtime is not installed. Run scripts/setup_runtimes.py.")
            return False, self.error
        model_dir = self.snapshot_dir()
        if model_dir is None:
            self._set_state("not_downloaded", "Download the decision checkpoint first.")
            return False, self.error
        self._token = secrets.token_urlsafe(32)
        register_secret(self._token)
        device, why = pick_device(self.config.get("decision.device", "auto"), free_vram_mb())
        self._append_log(f"decision device: {why}")
        args = ["-I", str(SERVER), "--model-dir", str(model_dir), "--checkpoint", self.revision,
                "--device", device, "--sha256", self.sha256]
        env = {"ARNOLD_DECISION_TOKEN": self._token, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
               "HF_HUB_DISABLE_TELEMETRY": "1", "TOKENIZERS_PARALLELISM": "false"}
        proc = JsonLineProcess(str(self.python()), args, extra_env=env, parent=self)
        self._proc = proc
        self.info = {"device_requested": device, "started_at": time.time()}
        self._port = 0
        proc.event.connect(self._on_event)
        proc.text.connect(self._append_log)
        proc.exited.connect(self._on_exit)
        self._set_state("starting")
        self._start_timer.start(START_TIMEOUT_MS)
        proc.start()
        return True, "Starting the decision model…"

    def _on_event(self, event: dict) -> None:
        kind = event.get("event")
        if kind == "loading":
            self._append_log(f"decision server pid {event.get('pid')} loading on {event.get('device')}")
        elif kind == "ready":
            self._start_timer.stop()
            self._port = int(event.get("port") or 0)
            self.info.update({k: event.get(k) for k in ("device", "load_s", "warmup_ms", "vram_mb", "checkpoint",
                                                         "laya_version")})
            self._append_log(f"ready on 127.0.0.1:{self._port} ({event.get('device')}, load {event.get('load_s')} s, "
                             f"warm-up {event.get('warmup_ms')} ms)")
            self._set_state("ready")
        elif kind == "error":
            self._start_timer.stop()
            self.error = event.get("message", "The decision server failed.")
            self._append_log(f"error: {self.error}")

    def _on_start_timeout(self) -> None:
        if self.state == "starting" and self._proc is not None:
            self.error = "The decision model did not become ready in time."
            self._proc.kill()

    def _on_exit(self, code: int, tail: str) -> None:
        self._start_timer.stop()
        proc, self._proc = self._proc, None
        if proc is not None:
            retire(proc)
        unregister_secret(self._token)
        self._token, self._port = "", 0
        stopping = self.state == "stopping"
        if stopping and not self.error:
            self.state = ""
            self.refresh()
            return
        detail = self.error or (tail.strip().splitlines()[-1] if tail.strip() else f"exit code {code}")
        self._set_state("failed", detail)

    def stop(self) -> None:
        if self._proc is None:
            return
        self._set_state("stopping")
        self.error = ""
        self._proc.write({"cmd": "shutdown"})
        self._proc.close_stdin()
        proc = self._proc
        QTimer.singleShot(4000, lambda: proc.kill() if self._proc is proc else None)

    def shutdown(self) -> None:
        if self._download is not None:
            self._download.kill()
            self._download.wait(3000)
        if self._proc is not None:
            self.state = "stopping"
            self._proc.write({"cmd": "shutdown"})
            self._proc.close_stdin()
            if not self._proc.wait(3000):
                self._proc.kill()
                self._proc.wait(3000)

    # -- use -----------------------------------------------------------------------------
    def endpoint(self) -> Optional[dict]:
        """What the browser worker needs to call System 1, or None when not ready."""
        if self.state != "ready" or not self._port:
            return None
        return {"url": f"http://127.0.0.1:{self._port}", "token": self._token,
                "min_probability": float(self.config.get("decision.min_probability", 0.6)),
                "checkpoint": self.revision}

    def test_decision(self) -> bool:
        """Ask the running model one known question; result via ``test_finished``."""
        endpoint = self.endpoint()
        if endpoint is None:
            self.test_finished.emit({"ok": False, "error": "The decision model is not running."})
            return False
        body = json.dumps({"page": TEST_PAGE, "goal": TEST_GOAL, "history": [], "observation_id": "test"}).encode()

        def call() -> dict:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            request = urllib.request.Request(f"{endpoint['url']}/v1/decide", data=body, method="POST",
                                             headers={"Content-Type": "application/json",
                                                      "Authorization": f"Bearer {endpoint['token']}"})
            t0 = time.perf_counter()
            with opener.open(request, timeout=30) as response:
                result = json.loads(response.read().decode("utf-8"))
            result["rtt_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            action = result.get("action") or {}
            result["expected"] = TEST_EXPECTED
            result["matches_expected"] = (result.get("operation") == TEST_EXPECTED["operation"]
                                          and action.get("node") == TEST_EXPECTED["node"])
            result["ok"] = True
            return result

        run_in_background(call, self.test_finished.emit,
                          lambda err: self.test_finished.emit({"ok": False, "error": err}))
        return True
