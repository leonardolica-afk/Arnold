"""How much of the computer a child process may take from everybody else (Windows; a no-op elsewhere).

Three knobs, each applied to a running process and undone the same way, so a change needs no restart:

* CPU priority: an idle or below-normal process only runs when nothing else wants the core;
* CPU affinity: the cores it may use at all; the others stay free whatever it does;
* GPU scheduling priority: Windows hands the graphics card to other programs first. In Arnold's own tests a visual
  kept its 60 frames a second beside a model at any of these priorities and the model wrote as fast at the lowest;
  it is here for the programs that were not tested, such as games.

Every function takes a process id, returns whether Windows accepted the change, and never raises: a computer that
refuses one of them simply behaves as it did before.
"""
from __future__ import annotations

import logging
import os
import sys
from contextlib import contextmanager
from functools import lru_cache
from typing import Iterator, Optional

log = logging.getLogger(__name__)

IDLE, BELOW, NORMAL = "idle", "below", "normal"
_CPU = {IDLE: 0x40, BELOW: 0x4000, NORMAL: 0x20}
_GPU = {IDLE: 0, BELOW: 1, NORMAL: 2}
_SET, _QUERY = 0x0200, 0x0400                      # PROCESS_SET_INFORMATION, PROCESS_QUERY_INFORMATION


def logical_cpus() -> int:
    return os.cpu_count() or 1


@lru_cache(maxsize=1)
def physical_cpus() -> int:
    """The real cores: two threads that share one core compute hardly faster than one."""
    if sys.platform != "win32":
        return max(1, logical_cpus() // 2)
    import ctypes

    fn = ctypes.WinDLL("kernel32", use_last_error=True).GetLogicalProcessorInformationEx
    size = ctypes.c_uint32(0)
    fn(0, None, ctypes.byref(size))                # 0: one record for every real core
    raw = ctypes.create_string_buffer(size.value or 1)
    if not size.value or not fn(0, raw, ctypes.byref(size)):
        return max(1, logical_cpus() // 2)
    at = count = 0
    while at < size.value:
        at += int.from_bytes(raw.raw[at + 4:at + 8], "little") or size.value
        count += 1
    return max(1, count)


def _dlls():
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.GetPriorityClass.argtypes = [wintypes.HANDLE]
    kernel.GetPriorityClass.restype = wintypes.DWORD
    kernel.SetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.c_size_t]
    kernel.GetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_size_t),
                                              ctypes.POINTER(ctypes.c_size_t)]
    return ctypes, kernel


@contextmanager
def _process(pid: int) -> Iterator[Optional[tuple]]:
    """(ctypes, kernel32, handle) of a process Arnold may change, or None."""
    if sys.platform != "win32" or not pid:
        yield None
        return
    try:
        ctypes, kernel = _dlls()
        handle = kernel.OpenProcess(_SET | _QUERY, False, int(pid))
    except Exception:  # noqa: BLE001 - see the module's docstring
        log.debug("process %s could not be opened", pid, exc_info=True)
        yield None
        return
    if not handle:
        yield None
        return
    try:
        yield ctypes, kernel, handle
    finally:
        kernel.CloseHandle(handle)


def set_cpu_priority(pid: int, level: str) -> bool:
    with _process(pid) as p:
        return bool(p and p[1].SetPriorityClass(p[2], _CPU[level]))


def cpu_priority(pid: int) -> str:
    with _process(pid) as p:
        value = p[1].GetPriorityClass(p[2]) if p else 0
    return next((k for k, v in _CPU.items() if v == value), "")


def full_screen_program() -> bool:
    """Does some program fill the whole screen right now (a game, a film, a presentation)?"""
    if sys.platform != "win32":
        return False
    import ctypes

    state = ctypes.c_int(0)
    try:
        ok = ctypes.WinDLL("shell32").SHQueryUserNotificationState(ctypes.byref(state)) == 0
    except Exception:  # noqa: BLE001 - see the module's docstring
        return False
    return ok and state.value in (2, 3, 4)         # busy (full screen), Direct3D full screen, presentation


def set_cores(pid: int, count: int) -> bool:
    """The process may use ``count`` logical cores, counted from the last one down: Windows and most programs put
    their own busiest threads on the first cores."""
    total = logical_cpus()
    count = max(1, min(int(count), total))
    if total > 64:                                 # more than one processor group: an affinity mask cannot say it
        return False
    mask = ((1 << count) - 1) << (total - count)
    with _process(pid) as p:
        return bool(p and p[1].SetProcessAffinityMask(p[2], mask))


def cores(pid: int) -> int:
    with _process(pid) as p:
        if not p:
            return 0
        ctypes, kernel, handle = p
        mine, system = ctypes.c_size_t(), ctypes.c_size_t()
        if not kernel.GetProcessAffinityMask(handle, ctypes.byref(mine), ctypes.byref(system)):
            return 0
        return int(mine.value).bit_count()


def set_gpu_priority(pid: int, level: str) -> bool:
    """Windows' graphics scheduler. Accepted only for a process that uses the graphics card already: a model's server
    takes it once it is ready, a program that never touched the card does not."""
    with _process(pid) as p:
        if not p:
            return False
        try:
            fn = p[0].WinDLL("gdi32").D3DKMTSetProcessSchedulingPriorityClass
            fn.argtypes = [p[0].c_void_p, p[0].c_int]
            fn.restype = p[0].c_long
            return fn(p[2], _GPU[level]) == 0
        except (AttributeError, OSError):
            return False


def gpu_priority(pid: int) -> str:
    with _process(pid) as p:
        if not p:
            return ""
        try:
            fn = p[0].WinDLL("gdi32").D3DKMTGetProcessSchedulingPriorityClass
            value = p[0].c_int(-1)
            fn.argtypes = [p[0].c_void_p, p[0].POINTER(p[0].c_int)]
            fn.restype = p[0].c_long
            if fn(p[2], p[0].byref(value)) != 0:
                return ""
        except (AttributeError, OSError):
            return ""
    return next((k for k, v in _GPU.items() if v == value.value), "")
