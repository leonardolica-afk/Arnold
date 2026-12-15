"""Tie every child process to Arnold's lifetime.

On Windows, child processes normally survive their parent: if Arnold crashed,
llama-server, the browser worker (and its Chromium) or the Laya server would
keep running, holding GPU memory and ports. A Job Object with
``JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`` fixes that: every process assigned to
the job (and every process *they* start) is terminated by the OS when the last
handle to the job closes, i.e. when Arnold exits for any reason.

On other platforms this module is a no-op; processes are still stopped
explicitly on shutdown.
"""
from __future__ import annotations

import logging
import sys
from typing import Optional

log = logging.getLogger(__name__)

_job_handle = None


def _create_job():
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [(name, ctypes.c_ulonglong) for name in (
            "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
            "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class BASIC_LIMIT(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class EXTENDED_LIMIT(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", BASIC_LIMIT),
            ("IoInfo", IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        raise OSError(ctypes.get_last_error(), "CreateJobObjectW failed")
    info = EXTENDED_LIMIT()
    info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    if not kernel32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
        raise OSError(ctypes.get_last_error(), "SetInformationJobObject failed")
    return job


def assign(pid: int) -> bool:
    """Put ``pid`` (an Arnold-started child) into the kill-on-close job."""
    global _job_handle
    if sys.platform != "win32" or not pid:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        if _job_handle is None:
            _job_handle = _create_job()
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        # PROCESS_SET_QUOTA | PROCESS_TERMINATE
        handle = kernel32.OpenProcess(0x0100 | 0x0001, False, int(pid))
        if not handle:
            return False
        try:
            kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
            ok = bool(kernel32.AssignProcessToJobObject(_job_handle, handle))
        finally:
            kernel32.CloseHandle(handle)
        if not ok:
            log.warning("Could not assign pid %s to the Arnold job object", pid)
        return ok
    except Exception:
        log.exception("job object assignment failed")
        return False


def _process_table() -> list[tuple[int, int]]:
    """``(pid, parent_pid)`` of every process (Toolhelp snapshot)."""
    import ctypes
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)   # TH32CS_SNAPPROCESS
    if not snap or snap == wintypes.HANDLE(-1).value:
        return []
    table = []
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            table.append((int(entry.th32ProcessID), int(entry.th32ParentProcessID)))
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snap)
    return table


def _creation_time(pid: int) -> Optional[int]:
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    handle = kernel32.OpenProcess(0x1000, False, int(pid))   # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        times = [wintypes.FILETIME() for _ in range(4)]
        kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.c_void_p] * 4
        if not kernel32.GetProcessTimes(handle, *[ctypes.byref(t) for t in times]):
            return None
        return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
    finally:
        kernel32.CloseHandle(handle)


def descendants(pid: int) -> list[int]:
    """Processes started (directly or indirectly) by ``pid`` that are still running.

    A child must have been created after its parent, which rules out unrelated processes
    whose recorded parent pid was reused."""
    if sys.platform != "win32" or not pid:
        return []
    table = _process_table()
    found: list[int] = []
    frontier = [(int(pid), _creation_time(pid))]
    while frontier:
        parent, parent_created = frontier.pop()
        for child, ppid in table:
            if ppid != parent or child == parent or child in found:
                continue
            created = _creation_time(child)
            if parent_created is not None and created is not None and created >= parent_created:
                found.append(child)
                frontier.append((child, created))
    return found


def assign_tree(pid: int) -> bool:
    """Assign ``pid`` and everything it already started to the job.

    On Windows a venv's ``python.exe`` is a launcher that immediately starts the real
    interpreter as its own child, usually before Arnold's ``started`` handler runs, so the
    real worker was not in Arnold's job (measured). It still died with Arnold only because
    the launcher ties its child to a kill-on-close job of its own (also measured);
    assigning the tree makes that guarantee Arnold's own instead of a launcher detail.
    Order matters: after ``pid`` is assigned, every process it creates inherits the job,
    and processes it created before that are found and assigned here."""
    ok = assign(pid)
    if ok:
        for child in descendants(pid):
            assign(child)
    return ok


def kill_tree(pid: int, wait: bool = False) -> None:
    """Forcefully end ``pid`` and its descendants (e.g. a worker and its Chromium).

    Non-blocking by default so the GUI thread never waits on ``taskkill``;
    callers keep a ``QProcess.kill()`` fallback for the parent itself.
    """
    if not pid:
        return
    if sys.platform == "win32":
        import subprocess

        proc = subprocess.Popen(["taskkill", "/F", "/T", "/PID", str(pid)], stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, creationflags=0x08000000)  # CREATE_NO_WINDOW
        if wait:
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
    else:  # pragma: no cover
        import os
        import signal

        try:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
        except Exception:
            pass
