"""One word from the big model before a turn begins: is a note ordered, a drawing, or neither (``core/orders.py``)?

Only the model on this computer is asked, only when it is ready and awake and mostly on the graphics card, and only about a message with
a word of keeping or showing in it that no rule was sure of. It takes a quarter of a second (measured 2026-12-31: 240 ms), and the
conversation the model had read stays read: llama-server keeps both in memory and changes from one to the other in 30 ms. It must never
hold a message up: after ``WAIT_MS`` the turn goes on by the rules, and a model that was late twice is not asked again until the next
start.
"""
from __future__ import annotations

import logging
import time
from typing import Callable, Optional

from PySide6.QtCore import QObject, QTimer

from ..core import orders
from .ahead import SHARE, layers
from .thinking import no_thinking

log = logging.getLogger(__name__)

WAIT_MS = 1500
TOO_OFTEN = 2


class Judge(QObject):
    """One question at a time."""

    def __init__(self, client, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.client = client
        self._request = None
        self._then: Optional[Callable] = None
        self._late = 0
        self._began = 0.0
        self.took_ms = 0.0
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._too_late)

    @property
    def asking(self) -> bool:
        return self._request is not None

    def may(self, services, endpoint) -> bool:
        runtime = getattr(services, "runtime", None)
        if endpoint is None or endpoint.kind != "local" or self._late >= TOO_OFTEN or getattr(runtime, "asleep", False):
            return False
        if any(getattr(getattr(services, who, None), "running", False) for who in ("selftest", "bench")):
            return False
        on, total = layers(getattr(runtime, "load_info", None) or {})
        return total > 0 and on / total >= SHARE

    def ask(self, endpoint, text: str, then: Callable[[Optional[orders.Order]], None]) -> None:
        """``then`` hears the verdict once, or None when there was none in time."""
        self.stop()
        self._then, self._began = then, time.monotonic()
        request = self.client.send(endpoint, orders.question(text), stream=False, temperature=0.0, max_tokens=4,
                                   extra={**no_thinking(), **orders.ASKED}, what="order")
        self._request = request
        request.finished.connect(lambda result, r=request: self._over(r, result))
        self._timer.start(WAIT_MS)

    def _over(self, request, result: dict) -> None:
        if request is self._request:
            self._request = None
            self._late = 0
            if not result.get("ok"):
                log.info("what was ordered could not be asked: %s", result.get("error"))
            self._say(orders.read(result.get("tokens") or []) if result.get("ok") else None)
        request.release()

    def _too_late(self) -> None:
        request, self._request = self._request, None
        if request is None:
            return
        self._late += 1
        log.info("the model did not say in %s ms what was ordered; the rules decide", WAIT_MS)
        request.cancel()
        self._say(None)

    def _say(self, verdict: Optional[orders.Order]) -> None:
        self._timer.stop()
        self.took_ms = round(1000 * (time.monotonic() - self._began), 1)
        then, self._then = self._then, None
        if then is not None:
            then(verdict)

    def stop(self) -> None:
        """Nobody waits for it any more."""
        self._timer.stop()
        request, self._request, self._then = self._request, None, None
        if request is not None:
            request.cancel()
