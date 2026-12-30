"""The download pipeline (ported from test_download_lifecycle.py) and the local runtime
lifecycle (ported from test_local_runtime.py / test_use_in_chat_r6.py), both against
fake child processes from tests/fakes (no network, no model weights)."""
from __future__ import annotations

import json
import socket
import sys
from pathlib import Path

import pytest

from arnold.models import downloads as dl
from arnold.models import runtime as rt
from arnold.models.registry import ModelRegistry
from helpers import FAKES, flush_deletes, make_gguf, pump, wait_until

REV = "d" * 40


@pytest.fixture
def fake_helper(monkeypatch, tmp_path):
    monkeypatch.setattr(dl, "helper_argv",
                        lambda *args: (sys.executable, ["-I", str(FAKES / "fake_hub_helper.py"), *args]))
    gguf_file = make_gguf(tmp_path / "cache" / "m-Q4_K_M.gguf", pad_to=8192)
    monkeypatch.setenv("FAKE_GGUF", str(gguf_file))
    monkeypatch.setenv("FAKE_ARGV_LOG", str(tmp_path / "argv.log"))
    return tmp_path


_alive: list = []


@pytest.fixture(autouse=True)
def stop_children(qapp):
    """Managers/servers own child processes: stop them and wait for the exit before the next test
    (in the app they live as long as the window; here a test would otherwise drop them mid-run)."""
    yield
    while _alive:
        obj = _alive.pop()
        if isinstance(obj, dl.DownloadManager):
            obj.shutdown()
            wait_until(qapp, lambda o=obj: o._proc is None, 10)
        else:
            obj.shutdown()
            wait_until(qapp, lambda o=obj: o._proc is None, 10)
        # the process objects' queued deletes run while their owner still exists: dropping a server
        # with them pending and then running an event loop aborted the process
        flush_deletes()
    pump(qapp, 0.1)


def manager(qapp):
    registry = ModelRegistry()
    mgr = dl.DownloadManager(registry, cache_dir="", verify_sha256=True)
    _alive.append(mgr)
    return registry, mgr


def new_server(**kwargs) -> rt.LlamaServer:
    server = rt.LlamaServer(**kwargs)
    _alive.append(server)
    return server


def states_of(mgr, job_id):
    seen = []
    mgr.job_changed.connect(lambda jid: seen.append(mgr.job(jid).state) if jid == job_id and mgr.job(jid) else None)
    return seen


def test_download_completes_and_registers(qapp, fake_helper):
    registry, mgr = manager(qapp)
    completed = []
    mgr.job_completed.connect(lambda jid, key: completed.append((jid, key)))
    job_id, message = mgr.request("o/r", REV, "m-Q4_K_M.gguf", expected_size=8192, sha256="ab" * 32,
                                  license="apache-2.0")
    assert job_id and message == "Download queued."
    seen = states_of(mgr, job_id)
    assert wait_until(qapp, lambda: completed, 20)
    job = mgr.job(job_id)
    assert job.state == dl.COMPLETED and job.fraction == 1.0 and not job.error
    assert dl.VERIFYING in seen
    entry = registry.get(completed[0][1])
    assert entry["verified"] is True and entry["license"] == "apache-2.0" and entry["revision"] == REV
    argv = json.loads((fake_helper / "argv.log").read_text(encoding="utf-8").splitlines()[0])
    assert argv[:4] == ["download", "o/r", REV, "m-Q4_K_M.gguf"]
    assert "--expect-sha256" in argv and "--expect-size" in argv


def test_requests_are_pinned_and_never_duplicated(qapp, fake_helper, monkeypatch):
    monkeypatch.setenv("FAKE_HUB_MODE", "download_slow")
    registry, mgr = manager(qapp)
    assert mgr.request("o/r", "main", "m.gguf") == (None, "Downloads must be pinned to a commit revision; "
                                                          "reopen the repository details.")
    first, _ = mgr.request("o/r", REV, "m-Q4_K_M.gguf")
    again, message = mgr.request("o/r", REV, "m-Q4_K_M.gguf")
    assert again == first and message == "This file is already downloading."
    other, _ = mgr.request("o/r", REV, "m-Q8_0.gguf")
    assert other != first and mgr.job(other).state == dl.QUEUED      # one download at a time
    assert len([j for j in mgr.jobs() if j.state == dl.RUNNING]) == 1
    mgr.shutdown()
    pump(qapp, 0.5)


def test_errors_are_reported_with_their_kind_and_can_be_retried(qapp, fake_helper, monkeypatch):
    monkeypatch.setenv("FAKE_HUB_MODE", "download_error")
    registry, mgr = manager(qapp)
    job_id, _ = mgr.request("o/r", REV, "m-Q4_K_M.gguf")
    assert wait_until(qapp, lambda: mgr.job(job_id).state == dl.FAILED, 20)
    job = mgr.job(job_id)
    assert job.error_kind == "offline" and "huggingface.co" in job.error and registry.entries() == []
    monkeypatch.setenv("FAKE_HUB_MODE", "ok")
    mgr.retry(job_id)
    assert wait_until(qapp, lambda: mgr.job(job_id).state == dl.COMPLETED, 20)
    assert mgr.job(job_id).attempts == 2 and len(registry.entries()) == 1


def test_a_crashed_helper_fails_the_job(qapp, fake_helper, monkeypatch):
    monkeypatch.setenv("FAKE_HUB_MODE", "download_crash")
    _, mgr = manager(qapp)
    job_id, _ = mgr.request("o/r", REV, "m-Q4_K_M.gguf")
    assert wait_until(qapp, lambda: mgr.job(job_id).state == dl.FAILED, 20)
    assert mgr.job(job_id).error_kind == "internal" and "stopped unexpectedly" in mgr.job(job_id).error


def test_cancel_stops_the_helper_and_ignores_late_events(qapp, fake_helper, monkeypatch):
    monkeypatch.setenv("FAKE_HUB_MODE", "download_slow")
    registry, mgr = manager(qapp)
    job_id, _ = mgr.request("o/r", REV, "m-Q4_K_M.gguf")
    assert wait_until(qapp, lambda: mgr.job(job_id).downloaded > 0, 20)
    mgr.cancel(job_id)
    assert mgr.job(job_id).state == dl.CANCELLED and mgr.job(job_id).error_kind == "cancelled"
    pump(qapp, 3.0)
    assert mgr.job(job_id).state == dl.CANCELLED and registry.entries() == []
    assert not mgr.has_active()


def test_finished_jobs_can_be_removed_but_active_ones_cannot(qapp, fake_helper, monkeypatch):
    monkeypatch.setenv("FAKE_HUB_MODE", "download_slow")
    _, mgr = manager(qapp)
    job_id, _ = mgr.request("o/r", REV, "m-Q4_K_M.gguf")
    mgr.remove(job_id)
    assert mgr.job(job_id) is not None
    mgr.cancel(job_id)
    mgr.remove(job_id)
    assert mgr.job(job_id) is None and mgr.jobs() == []
    pump(qapp, 0.5)


def test_already_installed_files_are_not_downloaded_again(qapp, fake_helper):
    registry, mgr = manager(qapp)
    path = make_gguf(fake_helper / "lib" / "m-Q4_K_M.gguf")
    registry.add(path=str(path), repo_id="o/r", revision=REV, filename="m-Q4_K_M.gguf")
    assert mgr.request("o/r", REV, "m-Q4_K_M.gguf") == (None, "This file is already in your library.")


def test_partial_cleanup_only_touches_files_created_by_that_attempt(qapp, tmp_path):
    registry = ModelRegistry()
    mgr = dl.DownloadManager(registry, cache_dir=str(tmp_path))
    job = dl.DownloadJob("o/r", REV, "m.gguf", sha256="ab" * 32)
    blobs = tmp_path / "models--o--r" / "blobs"
    blobs.mkdir(parents=True)
    mine = blobs / f"{'ab' * 32}.123.incomplete"
    other = blobs / f"{'cd' * 32}.456.incomplete"
    mine.write_bytes(b"x")
    other.write_bytes(b"y")
    import time
    mgr._cleanup_partial(job, (time.time() - 60, time.time() + 60))
    assert not mine.exists() and other.exists()
    old = blobs / f"{'ab' * 32}.789.incomplete"
    old.write_bytes(b"z")
    mgr._cleanup_partial(job, (time.time() + 100, time.time() + 200))   # created outside the attempt
    assert old.exists()


def test_job_progress_math():
    job = dl.DownloadJob("o/r", REV, "m.gguf", expected_size=1000)
    assert job.fraction == 0.0 and job.eta_seconds is None
    job.state, job.downloaded, job.rate = dl.RUNNING, 250, 50
    assert job.fraction == 0.25 and job.eta_seconds == 15.0
    job.state, job.checked = dl.VERIFYING, 500
    assert job.fraction == 0.5
    assert dl.DownloadJob("o/r", REV, "m.gguf").fraction is None


# -- local runtime --------------------------------------------------------------------------
def test_find_free_port_is_bindable():
    port = rt.find_free_port()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))


def test_server_args_are_a_list_bound_to_loopback_with_safe_flags():
    args = rt.build_server_args(r"C:\Models dir\my model.gguf", 8080, "arnold-local", 4096)
    assert isinstance(args, list)
    assert args[args.index("--model") + 1] == r"C:\Models dir\my model.gguf"      # spaces preserved, no quoting
    assert args[args.index("--host") + 1] == "127.0.0.1"
    assert args[args.index("--n-gpu-layers") + 1] == "auto"
    for flag in ("--offline", "--no-webui", "--no-slots", "--jinja"):
        assert flag in args
    assert not any(a in args for a in ("--tools", "--agent", "--api-key"))           # the key goes via the env
    explicit = rt.build_server_args("m.gguf", 1, "a", 2048, gpu_layers=0, threads=6)
    assert explicit[explicit.index("--n-gpu-layers") + 1] == "0" and explicit[explicit.index("--threads") + 1] == "6"


def test_failure_diagnosis_and_load_report():
    assert "not supported" in rt.diagnose(["llama_model_load: error: unknown model architecture: 'xyz'"])
    assert "memory" in rt.diagnose(["cudaMalloc failed: out of memory"])
    assert rt.diagnose(["all good"]) == ""
    info = rt.parse_load_info(["llama_prepare_model_devices: using device CUDA0 (NVIDIA GeForce RTX 5060 Ti) "
                               "(0000:01:00.0) - 15173 MiB free", "load_tensors: offloaded 37/37 layers to GPU",
                               "load_tensors:        CUDA0 model buffer size =  2375.91 MiB",
                               "llama_kv_cache:      CUDA0 KV buffer size =  1152.00 MiB"])
    assert info == {"device_name": "NVIDIA GeForce RTX 5060 Ti", "gpu_layers": "37/37", "device": "CUDA0",
                    "model_buffer_mib": 2375.91}
    assert rt.describe_placement(info) == "GPU RTX 5060 Ti · 37/37 layers on GPU"
    split = rt.parse_load_info(["load_tensors:        CUDA0 model buffer size =  6800.50 MiB",
                                "load_tensors:        CUDA0 model buffer size =   149.62 MiB",
                                "load_tensors:   CPU_Mapped model buffer size =   300.00 MiB"])
    assert split["model_buffer_mib"] == 6950.12 and split["device"] == "CUDA0"
    assert rt.describe_placement({"gpu_layers": "0/37"}) == "CPU only (0 layers on GPU)"
    assert rt.describe_placement({}) == ""


@pytest.fixture
def fake_server(monkeypatch, tmp_path):
    monkeypatch.setattr(rt, "launch_command",
                        lambda exe, args: (sys.executable, ["-I", str(FAKES / "fake_llama_server.py"), *args]))
    monkeypatch.setenv("FAKE_LLAMA_LOG", str(tmp_path / "server.json"))
    monkeypatch.setenv("LLAMA_ARG_TOOLS", "1")             # must never reach the server
    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-not-leak-123456")
    model = make_gguf(tmp_path / "models" / "Fake 7B Q4_K_M.gguf")
    return {"exe": Path(sys.executable), "model": {"key": "k1", "path": str(model), "filename": model.name},
            "log": tmp_path / "server.json"}


def wait_state(qapp, server, states, timeout=30):
    assert wait_until(qapp, lambda: server.state in states, timeout), f"stuck in {server.state}"
    return server.state


def test_lifecycle_start_ready_stop_restart(qapp, fake_server):
    server = new_server()
    seen = []
    server.state_changed.connect(seen.append)
    assert server.start(fake_server["model"], fake_server["exe"], ctx_size=4096)
    assert wait_state(qapp, server, ("ready", "failed")) == "ready", server.error
    assert seen[0] == "starting" and "loading" in seen        # /health 503 first, then 200
    assert server.n_ctx == 4096 and server.load_seconds is not None and server.base_url.startswith("http://127.0.0.1:")
    assert server.load_info.get("gpu_layers") == "7/7"
    launched = json.loads(fake_server["log"].read_text(encoding="utf-8"))
    assert launched["has_key"] is True and launched["leaked"] == []
    assert server.api_key not in " ".join(launched["argv"])
    assert server.start(fake_server["model"], fake_server["exe"]) is False      # one model at a time...
    pump(qapp, 0.3)
    assert server.state == "ready" and server.error == ""                      # ...and the loaded one survives
    server.stop()
    assert wait_state(qapp, server, ("stopped",)) == "stopped"
    assert server.start(fake_server["model"], fake_server["exe"], ctx_size=2048)
    assert wait_state(qapp, server, ("ready", "failed")) == "ready" and server.n_ctx == 2048
    server.shutdown()


def test_a_server_that_never_becomes_healthy_fails(qapp, fake_server, monkeypatch):
    monkeypatch.setenv("FAKE_LLAMA_MODE", "never_ready")
    server = new_server(startup_timeout_s=2)
    server.start(fake_server["model"], fake_server["exe"])
    assert wait_state(qapp, server, ("failed",), 20) == "failed"
    assert "did not become ready" in server.error
    pump(qapp, 0.5)


@pytest.mark.parametrize("mode, text", [("oom", "memory"), ("exit_early", "exited unexpectedly"),
                                        ("wrong_alias", "did not list the loaded model")])
def test_failures_are_diagnosed(qapp, fake_server, monkeypatch, mode, text):
    monkeypatch.setenv("FAKE_LLAMA_MODE", mode)
    server = new_server()
    server.start(fake_server["model"], fake_server["exe"])
    assert wait_state(qapp, server, ("failed",), 20) == "failed"
    assert text in server.error
    server.shutdown()


def test_missing_executable_or_model_fails_cleanly(qapp, tmp_path):
    server = new_server()
    assert server.start({"path": str(make_gguf(tmp_path / "m.gguf"))}, tmp_path / "nope.exe") is False
    assert server.state == "failed" and "not installed" in server.error
    server2 = new_server()
    assert server2.start({"path": str(tmp_path / "missing.gguf")}, Path(sys.executable)) is False
    assert "missing" in server2.error


def test_stop_without_a_process_is_harmless(qapp):
    server = new_server()
    server.stop()
    assert server.state == "stopped"
