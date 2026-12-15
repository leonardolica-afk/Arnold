"""The one way Arnold runs blocking work off the GUI thread.

Long-running or blocking calls (hardware probes, hashing, file scans) are
wrapped in :func:`run_in_background`; the result comes back on the GUI thread
through a queued Qt signal. Network I/O uses Qt's asynchronous APIs instead,
and model downloads/browser automation/decision inference run in separate
child processes, so there is exactly one in-process threading pattern.
"""
from __future__ import annotations

import logging
from typing import Any, Callable, Optional

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

log = logging.getLogger(__name__)

_live: set["_Relay"] = set()


class _Relay(QObject):
    done = Signal(object)
    failed = Signal(str)


class _Job(QRunnable):
    def __init__(self, fn: Callable[[], Any], relay: _Relay) -> None:
        super().__init__()
        self._fn = fn
        self._relay = relay

    def run(self) -> None:  # worker thread
        try:
            result = self._fn()
        except Exception as exc:  # reported, never swallowed
            log.exception("background job failed")
            self._deliver(self._relay.failed, f"{type(exc).__name__}: {exc}")
        else:
            self._deliver(self._relay.done, result)

    @staticmethod
    def _deliver(signal, value) -> None:
        try:
            signal.emit(value)
        except RuntimeError:
            # The application is shutting down and the receiver is gone (e.g. the window was closed
            # while the hardware probe was still running): nobody wants this result any more.
            log.debug("background result dropped: receiver deleted during shutdown")


def run_in_background(fn: Callable[[], Any],
                      on_done: Optional[Callable[[Any], None]] = None,
                      on_error: Optional[Callable[[str], None]] = None) -> None:
    relay = _Relay()  # lives in the calling (GUI) thread -> queued delivery
    _live.add(relay)

    def finish_ok(result: Any) -> None:
        _live.discard(relay)
        relay.deleteLater()
        if on_done is not None:
            on_done(result)

    def finish_err(message: str) -> None:
        _live.discard(relay)
        relay.deleteLater()
        if on_error is not None:
            on_error(message)

    relay.done.connect(finish_ok)
    relay.failed.connect(finish_err)
    QThreadPool.globalInstance().start(_Job(fn, relay))
