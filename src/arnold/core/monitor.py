"""What the computer is doing right now, and which part of it is Arnold's.

``Reader.read()`` is one look at the machine: processor, memory, graphics card, temperatures, and what every process
Arnold started holds. The numbers come straight from Windows and the NVIDIA driver (kernel32, ntdll, pdh and nvml
through ctypes): no package, no helper process, no window and no administrator rights. A value nobody reports is
``None`` and is shown as "not reported"; nothing is estimated or filled in.

``Sampler`` looks once a second in a worker thread, only while somebody watches, and keeps the last minutes for the
graphs. ``parts`` groups the processes into Arnold's own parts, with the names the services give them.
"""
from __future__ import annotations

import ctypes
import logging
import os
import re
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional

from PySide6.QtCore import QObject, QTimer, Signal

log = logging.getLogger(__name__)

MB = 1024 * 1024
WINDOWS = sys.platform == "win32"
KEEP = 300                                  # samples kept for the graphs (five minutes at one a second)


@dataclass(frozen=True)
class Gpu:
    name: str = ""
    used_mb: float = 0.0
    total_mb: float = 0.0
    load: Optional[float] = None            # percent of the time something ran on it
    temp_c: Optional[float] = None
    power_w: Optional[float] = None
    power_limit_w: Optional[float] = None
    clock_mhz: Optional[float] = None
    clock_max_mhz: Optional[float] = None
    fan: Optional[float] = None             # percent
    slowed_by: tuple[str, ...] = ()         # why the driver holds the clock down ("temperature", "power")

    @property
    def free_mb(self) -> float:
        return max(0.0, self.total_mb - self.used_mb)


@dataclass(frozen=True)
class Proc:
    pid: int
    parent: int
    name: str
    ram_mb: float = 0.0                     # what it holds in memory, a mapped model file included
    cpu: float = 0.0                        # percent of the whole processor
    vram_mb: float = 0.0                    # the graphics card's own memory
    shared_mb: float = 0.0                  # GPU data that did not fit and lives in ordinary memory (slow)
    gpu: float = 0.0                        # percent of the graphics card's time


@dataclass(frozen=True)
class Snapshot:
    at: float = 0.0                         # time.monotonic()
    cpu: Optional[float] = None
    cores: tuple[float, ...] = ()
    cpu_temp_c: Optional[float] = None
    ram_used_mb: float = 0.0
    ram_total_mb: float = 0.0
    gpu: Optional[Gpu] = None
    procs: tuple[Proc, ...] = ()            # Arnold's process and everything below it
    cost_ms: float = 0.0                    # what this look itself cost


@dataclass(frozen=True)
class Part:
    """One of Arnold's own parts: the window, a model, the voice..."""
    key: str
    label: str
    ram_mb: float = 0.0
    vram_mb: float = 0.0
    shared_mb: float = 0.0
    cpu: float = 0.0
    gpu: float = 0.0
    pids: tuple[int, ...] = ()


# -- Windows ------------------------------------------------------------------------------------------------------
class _FILETIME(ctypes.Structure):
    _fields_ = [("low", ctypes.c_uint32), ("high", ctypes.c_uint32)]

    def ticks(self) -> int:
        return (self.high << 32) | self.low


class _ENTRY(ctypes.Structure):                                    # PROCESSENTRY32W
    _fields_ = [("size", ctypes.c_uint32), ("usage", ctypes.c_uint32), ("pid", ctypes.c_uint32),
                ("heap", ctypes.c_size_t), ("module", ctypes.c_uint32), ("threads", ctypes.c_uint32),
                ("parent", ctypes.c_uint32), ("base", ctypes.c_long), ("flags", ctypes.c_uint32),
                ("exe", ctypes.c_wchar * 260)]


class _MEMORY(ctypes.Structure):                                   # PROCESS_MEMORY_COUNTERS_EX2
    _fields_ = [("cb", ctypes.c_uint32), ("faults", ctypes.c_uint32)] + [
        (n, ctypes.c_size_t) for n in ("peak_working", "working", "peak_paged", "paged", "peak_nonpaged", "nonpaged",
                                       "pagefile", "peak_pagefile", "private")] + [
        ("private_working", ctypes.c_size_t), ("shared_commit", ctypes.c_uint64)]


class _STATUS(ctypes.Structure):                                   # MEMORYSTATUSEX
    _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
        (n, ctypes.c_uint64) for n in ("total", "free", "page_total", "page_free", "virtual", "virtual_free", "extra")]


class _CORE(ctypes.Structure):                                     # SYSTEM_PROCESSOR_PERFORMANCE_INFORMATION
    _fields_ = [("idle", ctypes.c_int64), ("kernel", ctypes.c_int64), ("user", ctypes.c_int64),
                ("dpc", ctypes.c_int64), ("interrupt", ctypes.c_int64), ("count", ctypes.c_uint32)]


class _Windows:
    def __init__(self) -> None:
        k = self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        h = ctypes.c_void_p
        k.CreateToolhelp32Snapshot.restype = h
        k.CreateToolhelp32Snapshot.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
        k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [h, ctypes.c_void_p]
        k.OpenProcess.restype = h
        k.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        k.CloseHandle.argtypes = [h]
        k.GetProcessTimes.argtypes = [h] + [ctypes.c_void_p] * 4
        k.K32GetProcessMemoryInfo.argtypes = [h, ctypes.c_void_p, ctypes.c_uint32]
        k.GlobalMemoryStatusEx.argtypes = [ctypes.c_void_p]
        self.nt = ctypes.WinDLL("ntdll")
        self.nt.NtQuerySystemInformation.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
        self.nt.NtQuerySystemInformation.restype = ctypes.c_long

    def table(self) -> list[tuple[int, int, str]]:
        """(process id, parent id, program name) of every process."""
        snap = self.k.CreateToolhelp32Snapshot(0x2, 0)
        if not snap or snap == ctypes.c_void_p(-1).value:
            return []
        out = []
        try:
            entry = _ENTRY(size=ctypes.sizeof(_ENTRY))
            ok = self.k.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                out.append((entry.pid, entry.parent, entry.exe))
                ok = self.k.Process32NextW(snap, ctypes.byref(entry))
        finally:
            self.k.CloseHandle(snap)
        return out

    def usage(self, pid: int) -> Optional[tuple[int, int, float]]:
        """(created, processor time used so far, memory held in MB) of one process."""
        handle = self.k.OpenProcess(0x1000, False, pid)            # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return None
        try:
            t = [_FILETIME() for _ in range(4)]
            if not self.k.GetProcessTimes(handle, *[ctypes.byref(x) for x in t]):
                return None
            m = _MEMORY()
            for size in (ctypes.sizeof(_MEMORY), _MEMORY.private_working.offset):       # older Windows: no EX2
                m.cb = size
                if self.k.K32GetProcessMemoryInfo(handle, ctypes.byref(m), size):
                    break
            return t[0].ticks(), t[2].ticks() + t[3].ticks(), m.working / MB
        finally:
            self.k.CloseHandle(handle)

    def memory(self) -> tuple[float, float]:
        s = _STATUS(length=ctypes.sizeof(_STATUS))
        if not self.k.GlobalMemoryStatusEx(ctypes.byref(s)):
            return 0.0, 0.0
        return (s.total - s.free) / MB, s.total / MB

    def cores(self) -> list[tuple[int, int]]:
        """(idle, all) time of every logical core so far."""
        n = os.cpu_count() or 1
        data = (_CORE * n)()
        if self.nt.NtQuerySystemInformation(8, data, ctypes.sizeof(data), None) != 0:
            return []
        return [(c.idle, c.kernel + c.user) for c in data]


class _VALUE(ctypes.Structure):                                    # PDH_FMT_COUNTERVALUE_ITEM_W, doubles
    _fields_ = [("name", ctypes.c_wchar_p), ("status", ctypes.c_uint32), ("value", ctypes.c_double)]


class _Counters:
    """Windows performance counters (pdh), by their English names on any Windows language."""

    def __init__(self, paths: dict[str, str]) -> None:
        self.p = ctypes.WinDLL("pdh")
        h = ctypes.c_void_p
        self.p.PdhOpenQueryW.argtypes = [ctypes.c_wchar_p, ctypes.c_size_t, ctypes.c_void_p]
        self.p.PdhAddEnglishCounterW.argtypes = [h, ctypes.c_wchar_p, ctypes.c_size_t, ctypes.c_void_p]
        self.p.PdhCollectQueryData.argtypes = self.p.PdhCloseQuery.argtypes = [h]
        self.p.PdhGetFormattedCounterArrayW.argtypes = [h, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p,
                                                        ctypes.c_void_p]
        self.query, self.of = h(), {}
        if self.p.PdhOpenQueryW(None, 0, ctypes.byref(self.query)) != 0:
            raise OSError("no performance counters")
        for key, path in paths.items():
            counter = h()
            if self.p.PdhAddEnglishCounterW(self.query, path, 0, ctypes.byref(counter)) == 0:
                self.of[key] = counter

    def collect(self) -> None:
        if self.of:
            self.p.PdhCollectQueryData(self.query)

    def values(self, key: str) -> list[tuple[str, float]]:
        counter = self.of.get(key)
        if counter is None:
            return []
        size, count = ctypes.c_uint32(0), ctypes.c_uint32(0)
        kind = 0x200 | 0x8000                                      # doubles, not cut at 100 %
        self.p.PdhGetFormattedCounterArrayW(counter, kind, ctypes.byref(size), ctypes.byref(count), None)
        if not size.value:
            return []
        raw = ctypes.create_string_buffer(size.value)
        if self.p.PdhGetFormattedCounterArrayW(counter, kind, ctypes.byref(size), ctypes.byref(count), raw) != 0:
            return []
        items = ctypes.cast(raw, ctypes.POINTER(_VALUE))
        return [(items[i].name or "", items[i].value) for i in range(count.value) if items[i].status in (0, 1)]

    def close(self) -> None:
        if self.query:
            self.p.PdhCloseQuery(self.query)
            self.query = ctypes.c_void_p()


class _Nvml:
    """The NVIDIA driver's own library: the same numbers nvidia-smi prints, without starting a program."""

    class _Memory(ctypes.Structure):
        _fields_ = [("total", ctypes.c_uint64), ("free", ctypes.c_uint64), ("used", ctypes.c_uint64)]

    class _Use(ctypes.Structure):
        _fields_ = [("gpu", ctypes.c_uint32), ("memory", ctypes.c_uint32)]

    def __init__(self) -> None:
        folder = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
        self.n = ctypes.WinDLL(os.path.join(folder, "nvml.dll"))
        if self.n.nvmlInit_v2() != 0:
            raise OSError("the NVIDIA driver did not answer")
        self.h = ctypes.c_void_p()
        if self.n.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(self.h)) != 0:
            raise OSError("no NVIDIA graphics card")
        name = ctypes.create_string_buffer(96)
        self.n.nvmlDeviceGetName(self.h, name, 96)
        self.name = name.value.decode("utf-8", "replace").replace("NVIDIA ", "").replace("GeForce ", "")

    def _number(self, call: str, *args) -> Optional[int]:
        out = ctypes.c_uint32()
        fn = getattr(self.n, call, None)
        return int(out.value) if fn and fn(self.h, *args, ctypes.byref(out)) == 0 else None

    def read(self) -> Optional[Gpu]:
        m = self._Memory()
        if self.n.nvmlDeviceGetMemoryInfo(self.h, ctypes.byref(m)) != 0:
            return None
        use = self._Use()
        load = float(use.gpu) if self.n.nvmlDeviceGetUtilizationRates(self.h, ctypes.byref(use)) == 0 else None
        power, limit = self._number("nvmlDeviceGetPowerUsage"), self._number("nvmlDeviceGetEnforcedPowerLimit")
        why = ctypes.c_uint64()
        held = why.value if self.n.nvmlDeviceGetCurrentClocksThrottleReasons(self.h, ctypes.byref(why)) == 0 else 0
        slowed = [word for bits, word in ((0x20 | 0x40, "temperature"), (0x04 | 0x80, "power")) if held & bits]
        return Gpu(self.name, m.used / MB, m.total / MB, load, self._number("nvmlDeviceGetTemperature", 0),
                   power / 1000 if power is not None else None, limit / 1000 if limit else None,
                   self._number("nvmlDeviceGetClockInfo", 0), self._number("nvmlDeviceGetMaxClockInfo", 0),
                   self._number("nvmlDeviceGetFanSpeed"), tuple(slowed))

    def close(self) -> None:
        self.n.nvmlShutdown()


_shared: dict = {}
_shared_lock = threading.Lock()


def graphics() -> Optional[Gpu]:
    """One look at the graphics card alone, or None without an NVIDIA card. The driver's library stays open."""
    if not WINDOWS:
        return None
    with _shared_lock:
        if "nvml" not in _shared:
            try:
                _shared["nvml"] = _Nvml()
            except Exception as exc:  # noqa: BLE001 - no NVIDIA card
                log.info("graphics card not readable: %s", exc)
                _shared["nvml"] = None
        return _shared["nvml"].read() if _shared["nvml"] else None


_PID = re.compile(r"pid_(\d+)_")
# "Dedicated Usage" of a window that keeps sending pictures to the card only climbs (11.7 GB after half a minute, while
# the driver saw 1.9 GB in use); "Local Usage" stays true, but on a chip without memory of its own it is ordinary memory.
_COUNTERS = {"vram": r"\GPU Process Memory(*)\Dedicated Usage", "local": r"\GPU Process Memory(*)\Local Usage",
             "shared": r"\GPU Process Memory(*)\Shared Usage",
             "engine": r"\GPU Engine(*)\Utilization Percentage",
             "heat": r"\Thermal Zone Information(*)\High Precision Temperature"}


class Reader:
    """Reads the machine; keeps the last counters, since every percentage is a difference between two looks.
    One reader belongs to one thread."""

    def __init__(self, root: int = 0) -> None:
        self.root = root or os.getpid()
        self._win = self._counters = self._nvml = None
        if WINDOWS:
            self._win = _Windows()
            for name, make in (("_counters", lambda: _Counters(_COUNTERS)), ("_nvml", _Nvml)):
                try:
                    setattr(self, name, make())
                except Exception as exc:  # noqa: BLE001 - no NVIDIA card, or counters switched off
                    log.info("monitor: %s is not available (%s)", name.strip("_"), exc)
        self._cores: list[tuple[int, int]] = []
        self._times: dict[int, tuple[int, int]] = {}               # pid -> (created, processor time)
        self._at = 0.0
        self._heat: set[float] = set()

    def close(self) -> None:
        for part in (self._counters, self._nvml):
            if part is not None:
                part.close()
        self._counters = self._nvml = None

    # -- one look ----------------------------------------------------------------------------------------
    def read(self) -> Snapshot:
        start = time.perf_counter()
        now = time.monotonic()
        if self._win is None:
            return Snapshot(at=now)
        elapsed, self._at = (now - self._at if self._at else 0.0), now
        cpu, cores = self._processor()
        used, total = self._win.memory()
        vram, shared, engine = self._gpu_by_process()
        procs = self._processes(elapsed, vram, shared, engine)
        gpu = self._nvml.read() if self._nvml else None
        return Snapshot(now, cpu, cores, self._temperature(), used, total, gpu, procs,
                        (time.perf_counter() - start) * 1000)

    def _processor(self) -> tuple[Optional[float], tuple[float, ...]]:
        before, self._cores = self._cores, self._win.cores()
        if len(before) != len(self._cores) or not before:
            return None, ()
        each = []
        for (idle0, all0), (idle1, all1) in zip(before, self._cores):
            span = all1 - all0
            each.append(max(0.0, min(100.0, 100.0 * (1 - (idle1 - idle0) / span))) if span > 0 else 0.0)
        return sum(each) / len(each), tuple(each)

    def _gpu_by_process(self) -> tuple[dict[int, float], dict[int, float], dict[int, float]]:
        if self._counters is None:
            return {}, {}, {}
        self._counters.collect()
        local = dict(self._counters.values("local"))
        out = []
        for key, unit in (("vram", MB), ("shared", MB), ("engine", 1.0)):
            total: dict[int, float] = {}
            for name, value in self._counters.values(key):
                m = _PID.match(name)
                if key == "vram":
                    value = min(value, local.get(name, value))
                if m and value > 0:
                    total[int(m.group(1))] = total.get(int(m.group(1)), 0.0) + value / unit
            out.append(total)
        return tuple(out)

    def _temperature(self) -> Optional[float]:
        """The board's own sensor, when Windows has one that moves (many report one fixed number)."""
        if self._counters is None:
            return None
        warm = [v / 10 - 273.15 for _n, v in self._counters.values("heat")]
        warm = [round(v, 1) for v in warm if 5 < v < 120]
        if not warm:
            return None
        self._heat.add(max(warm))
        return max(warm) if len(self._heat) > 1 else None

    def _processes(self, elapsed: float, vram: dict, shared: dict, engine: dict) -> tuple[Proc, ...]:
        table = self._win.table()
        children: dict[int, list[tuple[int, str]]] = {}
        names = {}
        for pid, parent, exe in table:
            children.setdefault(parent, []).append((pid, exe))
            names[pid] = exe
        out, seen, times = [], set(), {}
        first = self._win.usage(self.root)
        queue = [(self.root, 0, names.get(self.root, ""), first)] if first else []
        span = elapsed * 1e7 * (os.cpu_count() or 1)               # processor time comes in units of 100 ns
        while queue:
            pid, parent, name, use = queue.pop()
            if pid in seen:
                continue
            seen.add(pid)
            created, spent, ram = use
            times[pid] = (created, spent)
            old = self._times.get(pid)
            busy = 100.0 * (spent - old[1]) / span if old and old[0] == created and span > 0 else 0.0
            out.append(Proc(pid, parent, name, ram, max(0.0, min(100.0, busy)), vram.get(pid, 0.0),
                            shared.get(pid, 0.0), min(100.0, engine.get(pid, 0.0))))
            for child, exe in children.get(pid, ()):
                got = self._win.usage(child) if child not in seen else None
                if got and got[0] >= created:                      # an older process only inherited a reused parent id
                    queue.append((child, pid, exe, got))
        self._times = times
        return tuple(out)


# -- Arnold's parts -----------------------------------------------------------------------------------------------
def parts(snapshot: Snapshot, owners: Iterable[tuple[int, str, str]], window: str = "Arnold's window",
          drawing: str = "Visual engine", other: str = "Helpers") -> list[Part]:
    """The processes of ``snapshot`` grouped by who they belong to. ``owners``: (process id, key, label) of what the
    services started; a process below one of them belongs to it. The order is fixed: a part keeps its colour."""
    named = {pid: (key, label) for pid, key, label in owners if pid}
    by_pid = {p.pid: p for p in snapshot.procs}
    root = snapshot.procs[0].pid if snapshot.procs else 0
    groups: dict[str, list] = {}
    labels = {"window": window, "drawing": drawing, "other": other}

    def owner(p: Proc) -> str:
        at, hops = p, 0
        while at is not None and hops < 12:
            if at.pid in named:
                key, label = named[at.pid]
                labels[key] = label
                return key
            if at.pid == root:
                return "window" if p.pid == root else "other"
            if at.name.lower().startswith("qtwebengineprocess"):
                return "drawing"
            at, hops = by_pid.get(at.parent), hops + 1
        return "other"

    for p in snapshot.procs:
        groups.setdefault(owner(p), []).append(p)
    order = ["window", "drawing", *dict.fromkeys(key for _pid, key, _label in owners), "other"]
    out = []
    for key in order:
        ps = groups.get(key)
        if ps:
            total = lambda f: sum(getattr(p, f) for p in ps)       # noqa: E731
            out.append(Part(key, labels.get(key, key), total("ram_mb"), total("vram_mb"), total("shared_mb"),
                            total("cpu"), min(100.0, total("gpu")), tuple(p.pid for p in ps)))
    return out


# -- the watcher --------------------------------------------------------------------------------------------------
@dataclass
class _Work:
    wake: threading.Event = field(default_factory=threading.Event)
    stop: bool = False


class Sampler(QObject):
    """One look a second in a worker thread while at least one watcher asks for it; nothing at all otherwise."""

    sampled = Signal(object)                                       # Snapshot, in the GUI thread
    _arrived = Signal(object)

    def __init__(self, reader: Callable[[], Reader] = Reader, every_s: float = 1.0,
                 parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._make, self.every_s = reader, every_s
        self._watchers: set[str] = set()
        self._work: Optional[_Work] = None
        self.history: deque[Snapshot] = deque(maxlen=KEEP)
        self._arrived.connect(self._on_arrived)

    @property
    def last(self) -> Optional[Snapshot]:
        return self.history[-1] if self.history else None

    @property
    def running(self) -> bool:
        return self._work is not None

    def watch(self, who: str, on: bool = True) -> None:
        (self._watchers.add if on else self._watchers.discard)(who)
        if self._watchers and self._work is None:
            self._work = _Work()
            threading.Thread(target=self._loop, args=(self._work,), name="arnold-monitor", daemon=True).start()
        elif not self._watchers and self._work is not None:
            self._work.stop = True
            self._work.wake.set()
            self._work = None

    def _loop(self, work: _Work) -> None:
        try:
            reader = self._make()
        except Exception:  # noqa: BLE001 - the panel then says that nothing is reported
            log.exception("the hardware monitor could not start")
            return
        try:
            reader.read()                                          # the first look has nothing to compare with
            work.wake.wait(min(0.25, self.every_s))
            while not work.stop:
                shot = reader.read()
                if work.stop:
                    return
                self._arrived.emit(shot)
                work.wake.wait(self.every_s)
        except RuntimeError:                                       # Arnold is closing: the signal's object is gone
            pass
        except Exception:  # noqa: BLE001
            log.exception("the hardware monitor stopped")
        finally:
            reader.close()

    def _on_arrived(self, shot: Snapshot) -> None:
        self.history.append(shot)
        self.sampled.emit(shot)

    def shutdown(self) -> None:
        self._watchers.clear()
        self.watch("", False)
