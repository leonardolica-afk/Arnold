"""The Conversational Cortex's model server: a second ``llama-server`` beside the reasoning model's.

Which model: the one chosen in Settings, else the smallest downloaded chat model of at most 4 B parameters.
Where: the GPU only when it keeps 3 GB free beside the reasoning model (a full GPU spills into shared memory
and makes the reasoning model 5-10x slower, measured for System 1 on 2026-12-23); otherwise the CPU.
When: after the reasoning model is loaded (so the free memory it reads includes that model), and out of the
GPU's way while another reasoning model loads. Local only: the endpoint is never a remote API.
"""
from __future__ import annotations

import logging
from typing import Callable, Optional

from PySide6.QtCore import QObject, Signal

from ..core.governor import CORTEX
from ..decision.runtime import GPU_HEADROOM_MB, free_vram_mb
from ..llm.endpoints import Endpoint, chat_endpoint
from ..models import compat, fit
from ..models.registry import display_name
from ..models.runtime import LlamaServer, resolve_server

log = logging.getLogger(__name__)

ALIAS = "arnold-cortex"
MAX_PARAMS = 4e9
THREADS = 6                         # the setting's default: the performance dial decides instead
OVERHEAD_MB = 300                   # context and compute buffers of a small model at 4k


def candidates(entries: list[dict]) -> list[dict]:
    """The downloaded chat models of at most 4 B parameters that llama.cpp runs, smallest first."""
    small = [e for e in entries
             if not e.get("missing") and e.get("parameters") and e["parameters"] <= MAX_PARAMS
             and compat.assess(str(e.get("architecture") or ""), e.get("has_chat_template"))[0] == compat.OK
             and fit.category(e) == "conversational" and not compat.searches(e)]
    return sorted(small, key=lambda e: e["parameters"])


def choose_model(entries: list[dict], configured: str = "") -> Optional[dict]:
    """The configured model if its file is there, else the smallest chat model of at most 4 B parameters."""
    for e in entries:
        if configured and e.get("key") == configured and not e.get("missing"):
            return e
    small = candidates(entries)
    return small[0] if small else None


def choose_device(requested: str, free_mb: Optional[int], need_mb: int) -> tuple[int, str]:
    """(GPU layers for llama-server, why): -1 = all on the GPU, 0 = the CPU."""
    if requested == "cpu":
        return 0, "CPU (chosen in Settings)"
    if requested == "gpu":
        return -1, "GPU (chosen in Settings)"
    if free_mb is None:
        return 0, "CPU (free GPU memory unknown; the GPU stays with the reasoning model)"
    if free_mb - need_mb >= GPU_HEADROOM_MB:
        return -1, f"GPU ({free_mb} MB free)"
    return 0, f"CPU (only {free_mb} MB of GPU memory free; the GPU stays with the reasoning model)"


class CortexRuntime(QObject):
    state_changed = Signal(str)

    def __init__(self, config, registry, free_vram: Callable[[], Optional[int]] = free_vram_mb,
                 parent: Optional[QObject] = None, governor=None) -> None:
        super().__init__(parent)
        self.config = config
        self.governor = governor              # the performance dial, or None
        self.registry = registry
        self._free_vram = free_vram
        self.server = LlamaServer(self)
        self.server.state_changed.connect(self._on_server_state)
        self.server.stopped.connect(self._on_stopped)
        self.model: dict = {}
        self.device_note = ""
        self.on_gpu = False
        self.last_route: dict = {}
        self._no_model = False
        self._resume = False                  # stopped to give the GPU to a loading reasoning model
        self._restart = False                 # stopped to load again (a new model, device or size)

    # -- state ------------------------------------------------------------------------------------
    @property
    def state(self) -> str:
        return "no_model" if self._no_model and self.server.state == "stopped" else self.server.state

    @property
    def error(self) -> str:
        return self.server.error

    def ready(self) -> bool:
        return self.server.is_ready()

    def _on_server_state(self, _state: str) -> None:
        self.state_changed.emit(self.state)

    def endpoint(self) -> Optional[Endpoint]:
        if not self.ready():
            return None
        return Endpoint("local", chat_endpoint(self.server.base_url), self.server.alias,
                        f"Conversational Cortex · {display_name(self.model)}",
                        self.server.n_ctx or int(self.config.get("cortex.ctx_size", 4096)), False,
                        {"Authorization": f"Bearer {self.server.api_key}"})

    # -- life -------------------------------------------------------------------------------------
    def start(self) -> tuple[bool, str]:
        if self.server.state in ("starting", "loading", "ready"):
            return True, "Already running."
        entry = choose_model(self.registry.entries(), str(self.config.get("cortex.model", "") or ""))
        if entry is None:
            self._no_model = True
            self.state_changed.emit(self.state)
            return False, ("No small chat model is downloaded (up to 4 B parameters, e.g. Qwen2.5 1.5B "
                           "Instruct): find one in Models.")
        self._no_model = False
        need_mb = int(entry.get("size") or 0) // (1024 * 1024) + OVERHEAD_MB
        layers, self.device_note = choose_device(str(self.config.get("cortex.device", "auto")), self._free_vram(),
                                                 need_mb)
        self.on_gpu = layers != 0
        self.model = dict(entry)
        exe = resolve_server(str(self.config.get("reasoning.local.runtime_path", "") or ""))
        threads = int(self.config.get("cortex.threads", THREADS))
        extra = self.governor.server_args(CORTEX, exe, layers, 0 if threads == THREADS else threads,
                                          layers == 0) if self.governor else []
        ok = self.server.start(entry, exe, ctx_size=int(self.config.get("cortex.ctx_size", 4096)),
                               gpu_layers=layers, threads=threads, alias=ALIAS, cpu_only=layers == 0, extra=extra)
        log.info("Conversational Cortex: %s on %s", display_name(entry), self.device_note)
        return ok, ("Loading…" if ok else self.server.error)

    def stop(self) -> None:
        self._resume = self._restart = False
        self.server.stop()

    def restart(self) -> None:
        """A new model, device or size: load it again (or now, if it was waiting for a model)."""
        if self.server.state in ("starting", "loading", "ready"):
            self._restart = True
            self.server.stop()
        elif self.config.get("cortex.enabled", True) and self.server.state == "stopped":
            self.start()

    def _on_stopped(self) -> None:
        if self._restart:
            self._restart = False
            self.start()

    def shutdown(self) -> None:
        self._resume = self._restart = False
        self.server.shutdown()

    def follow(self, core) -> None:
        """Start once the reasoning model is loaded; leave the GPU while another one loads, then come back."""
        core.state_changed.connect(self._on_core_state)

    def _on_core_state(self, state: str) -> None:
        if state in ("starting", "loading") and self.on_gpu and self.server.state in ("starting", "loading", "ready"):
            log.info("Conversational Cortex: leaving the GPU while the reasoning model loads")
            self.server.stop()
            self._resume = True
        elif state == "ready" and (self._resume or self.config.get("cortex.enabled", True)) \
                and self.server.state == "stopped":
            self._resume = False
            if self.config.get("cortex.enabled", True):
                self.start()
