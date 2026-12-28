"""The performance dial (core/governor.py), the limits behind it and the hardware reader."""
import json
import os
import subprocess
import sys
import time

import pytest
from helpers import flush_deletes, make_gguf, pump, wait_until

from arnold.core import governor as gov
from arnold.core import limits, monitor
from arnold.core.config import ConfigStore
from arnold.models import choices, compat
from arnold.models import runtime as rt


def card(free: float, total: float = 12282.0) -> monitor.Gpu:
    return monitor.Gpu("RTX 4070 Ti", total - free, total)


@pytest.fixture
def config(tmp_path):
    return ConfigStore(tmp_path / "config.json")


@pytest.fixture
def recorded(monkeypatch):
    """What the governor asks Windows for, instead of doing it."""
    asked = []
    for name in ("set_cpu_priority", "set_gpu_priority", "set_cores"):
        monkeypatch.setattr(limits, name, lambda pid, value, _n=name: asked.append((_n, pid, value)) or True)
    monkeypatch.setattr(limits, "physical_cpus", lambda: 12)
    monkeypatch.setattr(limits, "logical_cpus", lambda: 24)
    return asked


def value(args, flag):
    return args[args.index(flag) + 1]


# -- the reserve ----------------------------------------------------------------------------------------------
def test_the_reserve_is_what_is_really_free():
    """llama.cpp counted 11,056 MB as free when 9,518 really were: told to leave 1,024 it overfilled the card."""
    target = gov.fit_target(2048, really_free=9518, believed=11056)
    assert 11056 - target == 9518 - 2048                   # it may take what really leaves two gigabytes free
    assert gov.fit_target(1024, 12000, 11056) == gov.SMALLEST          # never "leave nothing"


def test_every_level_keeps_a_reserve_and_more_power_never_means_less_of_it(config, recorded):
    g = gov.Governor(config, graphics=lambda: card(9518))
    seen = []
    for i, level in enumerate(gov.LEVELS):
        g.set_index(i)
        args = g.server_args(gov.CORE, "server.exe")
        left = 11054 - int(value(args, "--fit-target"))     # 90 % of the card: what llama.cpp assumes until asked
        assert 9518 - left == level.reserve_mb >= 1024
        seen.append((level.reserve_mb, int(value(args, "--threads"))))
    assert [r for r, _t in seen] == sorted((r for r, _t in seen), reverse=True)
    assert [t for _r, t in seen] == sorted(t for _r, t in seen) and seen[2][1] == 6 and seen[-1][1] == 12


def test_llama_servers_own_count_replaces_the_assumption(config, recorded):
    text = "Available devices:\n  CUDA0: NVIDIA GeForce RTX 4070 Ti (12281 MiB, 11056 MiB free)"
    assert gov.believed_free(text) == 11056 and gov.believed_free("no devices") is None
    g = gov.Governor(config, graphics=lambda: card(9000))
    g._believed["server.exe"] = 11700
    assert int(value(g.server_args(gov.CORE, "server.exe"), "--fit-target")) == 11700 - 9000 + 2048


def test_settings_chosen_by_hand_are_kept(config, recorded):
    g = gov.Governor(config, graphics=lambda: card(9000))
    args = g.server_args(gov.CORE, "x", gpu_layers=40, threads=9)
    assert value(args, "--threads") == "9" and "--fit-target" not in args
    assert "--fit-target" not in gov.Governor(config, graphics=lambda: None).server_args(gov.CORE, "x")   # no card
    small = g.server_args(gov.CORTEX, "x", cpu_only=True)
    assert "--fit-target" not in small and "--sleep-idle-seconds" not in small       # it must always answer at once


def test_the_big_model_leaves_the_memory_after_a_while(config, recorded):
    g = gov.Governor(config, graphics=lambda: None)
    assert value(g.server_args(gov.CORE), "--sleep-idle-seconds") == "1800"
    config.set("performance.sleep", False)
    assert "--sleep-idle-seconds" not in g.server_args(gov.CORE)


# -- running models -------------------------------------------------------------------------------------------
def test_the_dial_moves_a_running_model_at_once(config, recorded):
    g = gov.Governor(config, graphics=lambda: None)
    heard = []
    g.changed.connect(lambda: heard.append(g.level.id))
    g.adopt(77, gov.CORE)
    assert ("set_cpu_priority", 77, "below") in recorded and ("set_cores", 77, 16) in recorded
    recorded.clear()
    g.set_index(0)
    assert ("set_cpu_priority", 77, "idle") in recorded and ("set_cores", 77, 8) in recorded and heard == ["background"]
    g.release(77)
    recorded.clear()
    g.set_index(4)
    assert recorded == []


def test_it_steps_back_while_another_program_is_in_front(config, recorded):
    g = gov.Governor(config, graphics=lambda: None)
    g.adopt(77, gov.CORE)
    recorded.clear()
    g.set_away(True)
    assert g.level.id == "balanced" and g.now.id == "light" and ("set_cores", 77, 12) in recorded
    g.set_away(False)
    assert g.now.id == "balanced" and recorded[-2:] == [("set_cores", 77, 16), ("set_gpu_priority", 77, "below")]
    config.set("performance.step_back", False)
    g.set_away(True)
    assert g.now.id == "balanced"
    config.set("performance.step_back", True)
    g.set_index(4)
    assert g.now.id == "full"                              # full power means it


def test_the_next_model_waits_for_the_last_ones_memory(qapp, config):
    free = iter([1200, 1200.5, 4000, 9600, 9600, 9600, 9600])
    seen = []
    g = gov.Governor(config, graphics=lambda: card(seen.append(next(free, 9600)) or seen[-1]))
    done = []
    g.when_settled(lambda: done.append(seen[-1]))
    assert not done and wait_until(qapp, lambda: done, 5) and done == [9600]
    gov.Governor(config, graphics=lambda: None).when_settled(lambda: done.append("at once"))
    assert done[-1] == "at once"


def test_an_unknown_level_falls_back(config):
    config.set("performance.level", "turbo")
    assert config.get("performance.level") == "balanced" and gov.level_of("turbo").id == "balanced"
    assert [x.id for x in gov.LEVELS] == list(__import__("arnold.core.config", fromlist=["x"]).PERFORMANCE_LEVELS)


def test_overfull_is_told_from_healthy():
    assert gov.overfull(242, 394)                          # measured while a model wrote nothing for 20 seconds
    assert not gov.overfull(1961, 110) and not gov.overfull(141, 110) and not gov.overfull(3000, 900)


# -- the server -----------------------------------------------------------------------------------------------
def test_extra_arguments_reach_the_server_once():
    args = rt.build_server_args("m.gguf", 1, "a", 2048, threads=6, extra=["--threads", "4", "--poll", "0"])
    assert args.count("--threads") == 1 and value(args, "--threads") == "4" and args[-2:] == ["--poll", "0"]


def test_a_sleeping_model_is_noticed_and_wakes(qapp, tmp_path, monkeypatch):
    from pathlib import Path
    fakes = Path(__file__).parent / "fakes" / "fake_llama_server.py"
    monkeypatch.setattr(rt, "launch_command", lambda exe, args: (sys.executable, ["-I", str(fakes), *args]))
    monkeypatch.setattr(rt, "SLEEP_WATCH_MS", 60)
    flag = tmp_path / "asleep"
    monkeypatch.setenv("FAKE_LLAMA_SLEEP_FILE", str(flag))
    server = rt.LlamaServer()
    model = make_gguf(tmp_path / "m.gguf")
    heard = []
    server.sleep_changed.connect(heard.append)
    assert server.start({"key": "k", "path": str(model)}, Path(sys.executable), extra=["--sleep-idle-seconds", "1800"])
    assert server.pid and wait_until(qapp, lambda: server.state in ("ready", "failed"), 30) and server.state == "ready"
    pump(qapp, 0.3)
    assert heard == [] and not server.asleep
    flag.write_text("yes")
    assert wait_until(qapp, lambda: server.asleep, 10) and heard == [True]
    server.woken()
    assert heard == [True, False]
    flag.unlink()
    server.shutdown()
    assert wait_until(qapp, lambda: server.pid == 0, 10)
    flush_deletes()                                        # while the server that owns the process still exists


# -- helper models --------------------------------------------------------------------------------------------
class _Registry:
    def __init__(self, entries):
        self._entries = entries

    def entries(self):
        return self._entries


def test_a_draft_model_is_no_reasoning_model(config):
    """Picking dflash-Muse... ended in "llama-server exited unexpectedly (code 1)" on 26 and 27 December."""
    level, why = compat.assess("dflash", None)
    assert level == compat.BAD and "draft model" in why and "audio" not in why
    entries = [{"key": "d", "architecture": "dflash", "filename": "dflash-Muse.gguf"},
               {"key": "m", "architecture": "muse-glimmer", "filename": "Muse.gguf"}, {"key": "u", "filename": "old.gguf"}]
    offered = [c.ident for c in choices.core_choices(config, _Registry(entries)) if c.kind == "local"]
    assert offered == ["m", "u"]


# -- the reader -----------------------------------------------------------------------------------------------
P = monitor.Proc


def test_processes_are_grouped_into_arnolds_parts():
    shot = monitor.Snapshot(procs=(
        P(1, 0, "python.exe", 400, 3.0), P(2, 1, "QtWebEngineProcess.exe", 200, 1.0, 300, 0, 9.0),
        P(3, 2, "QtWebEngineProcess.exe", 100, 0.5, 0, 0, 0), P(4, 1, "llama-server.exe", 9000, 20.0, 8100, 110, 60),
        P(5, 1, "python.exe", 10, 0), P(6, 5, "python.exe", 900, 4.0), P(7, 1, "taskkill.exe", 5, 0)))
    got = monitor.parts(shot, [(4, "core", "Qwen 27B"), (0, "cortex", "Small model"), (5, "voice", "Voice")])
    assert [(p.key, p.label, p.pids) for p in got] == [
        ("window", "Arnold's window", (1,)), ("drawing", "Visual engine", (2, 3)), ("core", "Qwen 27B", (4,)),
        ("voice", "Voice", (5, 6)), ("other", "Helpers", (7,))]
    assert got[2].vram_mb == 8100 and got[2].shared_mb == 110 and got[1].gpu == 9.0 and got[3].ram_mb == 910
    assert monitor.parts(monitor.Snapshot(), []) == []


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_the_reader_sees_this_process_and_its_children():
    child = subprocess.Popen([sys.executable, "-I", "-c", "import time; x = bytearray(60_000_000); time.sleep(30)"],
                             stdin=subprocess.DEVNULL)
    reader = monitor.Reader()
    try:
        limit = time.monotonic() + 15
        while time.monotonic() < limit:
            shot = reader.read()
            kids = [p for p in shot.procs if p.pid != os.getpid()]
            if shot.cores and any(p.ram_mb > 55 for p in kids):     # a percentage needs two looks
                break
            time.sleep(0.1)
        assert shot.procs[0].pid == os.getpid() and any(p.ram_mb > 55 for p in kids)
        assert shot.ram_total_mb > shot.ram_used_mb > 0 and len(shot.cores) == os.cpu_count() and 0 <= shot.cpu <= 100
        assert limits.set_cpu_priority(child.pid, "idle") and limits.cpu_priority(child.pid) == "idle"
        assert limits.set_cores(child.pid, 2) and limits.cores(child.pid) == 2
        assert limits.set_cores(child.pid, 999) and limits.cores(child.pid) == limits.logical_cpus()
    finally:
        child.kill()
        child.wait(10)
        reader.close()
    assert not limits.set_cpu_priority(0, "idle")


def test_the_sampler_works_only_while_watched(qapp):
    made = []

    class Fake:
        def __init__(self):
            self.n, self.closed = 0, False
            made.append(self)

        def read(self):
            self.n += 1
            return monitor.Snapshot(at=float(self.n))

        def close(self):
            self.closed = True

    s = monitor.Sampler(Fake, every_s=0.02)
    assert not s.running and s.last is None
    s.watch("panel")
    s.watch("dial")
    assert wait_until(qapp, lambda: len(s.history) >= 3, 10)
    s.watch("panel", False)
    assert s.running
    s.watch("dial", False)
    assert not s.running and wait_until(qapp, lambda: made[0].closed, 10)
    pump(qapp, 0.05)
    seen = len(s.history)
    pump(qapp, 0.1)
    assert len(s.history) == seen and len(made) == 1
    s.watch("panel")                                       # again: a new look at the machine, the old graph kept
    assert wait_until(qapp, lambda: len(s.history) > seen, 10)
    s.shutdown()
    assert wait_until(qapp, lambda: made[1].closed, 10)


def test_the_level_is_saved(config):
    gov.Governor(config, graphics=lambda: None).set_index(1)
    assert json.loads(config.path.read_text(encoding="utf-8"))["performance"]["level"] == "light"
