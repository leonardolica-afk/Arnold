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
