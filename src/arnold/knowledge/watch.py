"""Notices that something in a folder changed, whoever changed it; what changed is found by comparing (``index.sync``).

Windows tells it (one handle for the whole tree); elsewhere it looks once a second. A burst of events (an editor that writes a
temporary file and renames it, a sync service) counts as one: ``then`` is called when it has been quiet for a moment. Twice a
minute it looks without being told, since a network or sync folder may not report everything.
"""
from __future__ import annotations

import ctypes
import logging
import sys
import threading
import time
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)
QUIET_S, LONGEST_S, ANYWAY_S, POLL_S = 0.12, 1.0, 30.0, 1.0


class Watcher:
    def __init__(self, root: Path, then: Callable[[], None]) -> None:
        self.root, self._then = Path(root), then
        self._stop = threading.Event()
        self._wake = None
        self._thread = threading.Thread(target=self._run, name="arnold-knowledge", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self, wait_s: float = 2.0) -> None:
        self._stop.set()
        wake = self._wake
        if wake is not None:
            wake()
        if self._thread.is_alive() and threading.current_thread() is not self._thread:
            self._thread.join(wait_s)

    def _look(self) -> None:
        if self._stop.is_set():
            return
        try:
            self._then()
        except Exception:  # noqa: BLE001 - a folder that is away for a moment must not end the watching
            log.exception("the knowledge folder could not be compared")

    def _run(self) -> None:
        self._look()
        try:
            if sys.platform == "win32":
                self._windows()
        except OSError as exc:
            log.warning("Windows does not report changes of the knowledge folder (%s); looking once a second", exc)
        while not self._stop.wait(POLL_S):
            self._look()

    def _windows(self) -> None:
        k, h = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.c_void_p
        k.FindFirstChangeNotificationW.restype = k.CreateEventW.restype = h
        k.FindFirstChangeNotificationW.argtypes = [ctypes.c_wchar_p, ctypes.c_int, ctypes.c_uint32]
        k.CreateEventW.argtypes = [h, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p]
        k.WaitForMultipleObjects.argtypes = [ctypes.c_uint32, ctypes.POINTER(h), ctypes.c_int, ctypes.c_uint32]
        for f in (k.FindNextChangeNotification, k.FindCloseChangeNotification, k.SetEvent, k.CloseHandle):
            f.argtypes = [h]
        ended = h(k.CreateEventW(None, 1, 0, None))
        self._wake = lambda: k.SetEvent(ended)
        change = k.FindFirstChangeNotificationW(str(self.root), 1, 0x1 | 0x2 | 0x8 | 0x10)      # files, folders, size, last write
        try:
            if change in (None, h(-1).value):
                raise OSError(ctypes.get_last_error(), "no notification")
            handles = (h * 2)(ended, change)

            def wait(seconds: float) -> int:
                return k.WaitForMultipleObjects(2, handles, 0, round(seconds * 1000))

            self._look()                                             # what changed before the handle was there
            while not self._stop.is_set():
                got = wait(ANYWAY_S)
                if got == 1:
                    began = time.monotonic()
                    while got == 1 and time.monotonic() - began < LONGEST_S:
                        if not k.FindNextChangeNotification(change):
                            raise OSError(ctypes.get_last_error(), "notifications ended")
                        got = wait(QUIET_S)
                elif got not in (0, 0x102):
                    raise OSError(ctypes.get_last_error(), "waiting failed")
                if self._stop.is_set() or got == 0:
                    return
                self._look()
        finally:
            self._wake = None
            if change not in (None, h(-1).value):
                k.FindCloseChangeNotification(change)
            k.CloseHandle(ended)
