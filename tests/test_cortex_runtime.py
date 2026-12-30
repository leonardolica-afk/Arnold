"""The Conversational Cortex's own model server: which model, where it runs, and when it starts."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QObject, Signal

from arnold.core.config import ConfigStore
from arnold.cortex.runtime import CortexRuntime, choose_device, choose_model
from arnold.decision.runtime import GPU_HEADROOM_MB
from arnold.models import runtime as rt
from arnold.models.registry import ModelRegistry
from helpers import FAKES, make_gguf, pump, wait_until

GB = 1024 ** 3


def entry(key, params, arch="qwen2", template=True, missing=False, name=None):
    return {"key": key, "path": f"C:/m/{key}.gguf", "filename": name or f"{key}.gguf", "size": int(params * 0.6),
            "parameters": params, "architecture": arch, "has_chat_template": template, "missing": missing}


def test_the_smallest_chat_model_is_chosen_and_drafters_are_not():
    entries = [entry("big-27b", 27e9), entry("qwen-1.5b", 1.5e9), entry("drafter", 0.2e9, arch="dflash"),
               entry("gone-1b", 1e9, missing=True), entry("whisper", 0.1e9, name="ggml-whisper-tiny.gguf"),
               entry("base-0.5b", 0.5e9, template=False), entry("coder-1b", 1e9, name="Qwen2.5-Coder-1B.gguf")]
    assert choose_model(entries)["key"] == "qwen-1.5b"
    assert choose_model(entries, "big-27b")["key"] == "big-27b"          # the owner's choice wins
    assert choose_model(entries, "gone-1b")["key"] == "qwen-1.5b"        # ... unless its file is gone
    assert choose_model([entry("big-27b", 27e9)]) is None                 # nothing small: no Cortex


def test_the_cortex_goes_to_the_cpu_unless_the_gpu_keeps_room():
    layers, why = choose_device("auto", 1500, 1300)
    assert layers == 0 and "cpu" in why.lower()
    layers, why = choose_device("auto", 1300 + GPU_HEADROOM_MB + 100, 1300)
    assert layers == -1 and "gpu" in why.lower()
    assert choose_device("auto", None, 1300)[0] == 0                      # unknown: never risk the big model
    assert choose_device("cpu", 20000, 1300)[0] == 0
    assert choose_device("gpu", 100, 1300)[0] == -1


@pytest.fixture
def fake_server(monkeypatch, tmp_path):
    monkeypatch.setattr(rt, "launch_command",
                        lambda exe, args: (sys.executable, ["-I", str(FAKES / "fake_llama_server.py"), *args]))
    monkeypatch.setenv("FAKE_LLAMA_LOG", str(tmp_path / "server.json"))
    return tmp_path / "server.json"


@pytest.fixture
def library(tmp_path):
    registry = ModelRegistry(path=tmp_path / "registry.json")
    registry.add(path=str(make_gguf(tmp_path / "models" / "Small 1B Q4_K_M.gguf")), source="test")
    cfg = ConfigStore()
    cfg.set("reasoning.local.runtime_path", sys.executable)              # a file: the fake replaces the launch
    return cfg, registry


def test_the_runtime_starts_a_second_server_with_its_own_alias(qapp, fake_server, library):
    cfg, registry = library
    cortex = CortexRuntime(cfg, registry, free_vram=lambda: 1500)
    try:
        ok, message = cortex.start()
        assert ok, message
        assert wait_until(qapp, lambda: cortex.state in ("ready", "failed"), 30) and cortex.state == "ready", \
            cortex.error
        argv = json.loads(Path(fake_server).read_text(encoding="utf-8"))["argv"]
        assert argv[argv.index("--alias") + 1] == "arnold-cortex"
        assert argv[argv.index("--ctx-size") + 1] == "4096"
        assert argv[argv.index("--n-gpu-layers") + 1] == "0"             # 1.5 GB free: the CPU
        assert argv[argv.index("--threads") + 1] == "6"
        ep = cortex.endpoint()
        assert ep is not None and ep.kind == "local" and not ep.is_remote and ep.model == "arnold-cortex"
        assert ep.url.startswith("http://127.0.0.1:") and "Conversational Cortex" in ep.label
        assert "cpu" in cortex.device_note.lower()
    finally:
        cortex.shutdown()
        pump(qapp, 0.2)


def test_no_small_model_means_no_model_state(qapp, tmp_path):
    cortex = CortexRuntime(ConfigStore(), ModelRegistry(path=tmp_path / "empty.json"), free_vram=lambda: 9000)
    ok, message = cortex.start()
    assert not ok and cortex.state == "no_model" and "small" in message.lower()
    assert cortex.endpoint() is None and not cortex.ready()


class FakeCore(QObject):
    state_changed = Signal(str)


def test_the_cortex_waits_for_the_reasoning_model_and_yields_the_gpu_to_it(qapp, fake_server, library):
    cfg, registry = library
    core = FakeCore()
    cortex = CortexRuntime(cfg, registry, free_vram=lambda: 12000)       # a free GPU: the Cortex goes there
    try:
        cortex.follow(core)
        core.state_changed.emit("ready")                                  # the reasoning model is loaded: start
        assert wait_until(qapp, lambda: cortex.state == "ready", 30), cortex.state
        assert cortex.on_gpu
        core.state_changed.emit("starting")                               # another model loads: make room
        assert wait_until(qapp, lambda: cortex.state == "stopped", 15), cortex.state
        core.state_changed.emit("ready")                                  # ... and come back after it
        assert wait_until(qapp, lambda: cortex.state == "ready", 30), cortex.state
        cfg.set("cortex.enabled", False)
        cortex.stop()
        assert wait_until(qapp, lambda: cortex.state == "stopped", 15)
        core.state_changed.emit("ready")                                  # switched off: stays off
        pump(qapp, 0.5)
        assert cortex.state == "stopped"
    finally:
        cortex.shutdown()
        pump(qapp, 0.2)


def test_services_start_the_cortex_with_arnold_and_follow_its_switch(qapp, keyring_backend, monkeypatch):
    from arnold.core.credentials import CredentialStore
    from arnold.services import Services

    services = Services(credentials=CredentialStore(backend=keyring_backend))
    calls = []
    try:
        assert services.cortex is not None
        monkeypatch.setattr(services.cortex, "start", lambda: calls.append("start") or (True, ""))
        monkeypatch.setattr(services.cortex, "stop", lambda: calls.append("stop"))
        monkeypatch.setattr(services.cortex, "restart", lambda: calls.append("restart"))
        services.start(scan_cache=False)
        assert calls == ["start"]                       # on by default; no reasoning model is loading
        services.config.set("cortex.enabled", False)
        assert calls[-1] == "stop"
        services.config.set("cortex.enabled", True)
        assert calls[-1] == "start"
        services.config.set("cortex.device", "cpu")    # a new place or model: loaded again
        assert calls[-1] == "restart"
    finally:
        monkeypatch.undo()
        services.shutdown()
        pump(qapp, 0.1)


def test_a_new_device_loads_the_cortex_again(qapp, fake_server, library):
    cfg, registry = library
    cortex = CortexRuntime(cfg, registry, free_vram=lambda: 12000)
    try:
        cortex.start()
        assert wait_until(qapp, lambda: cortex.state == "ready", 30) and cortex.on_gpu
        cfg.set("cortex.device", "cpu")
        cortex.restart()
        assert wait_until(qapp, lambda: cortex.state == "ready" and not cortex.on_gpu, 30), cortex.state
        argv = json.loads(Path(fake_server).read_text(encoding="utf-8"))["argv"]
        assert argv[argv.index("--n-gpu-layers") + 1] == "0"
    finally:
        cortex.shutdown()
        pump(qapp, 0.2)


@pytest.mark.parametrize("free_mb,cpu", [(1500, True), (20000, False)])
def test_on_the_cpu_the_cortex_never_touches_the_gpu(qapp, fake_server, library, free_mb, cpu):
    # Real window, 0.34: with only "--n-gpu-layers 0", llama.cpp still sent the Cortex's prompt to the GPU, where
    # it waited behind the 27B's reply: an opener's prompt took 2.3 s instead of 0.1 s.
    cfg, registry = library
    cortex = CortexRuntime(cfg, registry, free_vram=lambda: free_mb)
    try:
        assert cortex.start()[0]
        assert wait_until(qapp, lambda: cortex.state in ("ready", "failed"), 30) and cortex.state == "ready"
        argv = json.loads(Path(fake_server).read_text(encoding="utf-8"))["argv"]
        if cpu:
            assert argv[argv.index("--device") + 1] == "none"
        else:
            assert "--device" not in argv
    finally:
        cortex.shutdown()
        pump(qapp, 0.2)
    # a reasoning model on the CPU keeps llama.cpp's default (the GPU speeds up its prompt)
    assert "--device" not in rt.build_server_args("m.gguf", 1, "a", 2048, gpu_layers=0, threads=6)
