"""Reading ahead: the big model reads the conversation while the small one still forms its first take.

Up to 0.80 the big model stood idle for the four to six seconds the small one needed for its guess, and only then began to
read the prompt, two to six seconds more. The two prompts differ in their last lines alone (the note about the first take, or
what a search found), and llama-server keeps what it has read. So the prompt goes there once before, for a single word that
nobody uses; the real request then finds nearly all of it read. Measured with a file of random weights on the processor:
2,763 of 2,864 tokens were there already, 0.8 s of reading instead of 15.4.

It must never make anything slower: ``allowed`` asks for a local model that is mostly on the graphics card, beside a small one
that is not, and for nobody else at work on it. The server has one place, so the real request simply waits behind a reading
that is not over yet; nothing is read twice. Stopping the reply ends the reading too.
"""
from __future__ import annotations

import logging
import time
from typing import Optional

from PySide6.QtCore import QObject

from ..core.advice import layers

log = logging.getLogger(__name__)

SHARE = 0.5                         # less of the model on the card than this, and reading keeps the processor from the small model
KEY = "performance.read_ahead"
TRUST_TOKENS = 256                  # a reading speed taken from fewer tokens says nothing


def allowed(services, endpoint) -> bool:
    """May the big model read now without being in anybody's way?"""
    if endpoint is None or endpoint.kind != "local" or not services.config.get(KEY, True):
        return False
    if getattr(getattr(services, "cortex", None), "on_gpu", False):
        return False                                    # both on the card: the take is there in half a second anyway
    if any(getattr(getattr(services, who, None), "running", False) for who in ("selftest", "bench")):
        return False
    on, total = layers(getattr(services.runtime, "load_info", None) or {})
    return total > 0 and on / total >= SHARE


class ReadAhead(QObject):
    """One reading at a time."""

    def __init__(self, client, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.client = client
        self._request = None
        self._began = self._asked = 0.0
        self._timings: dict = {}

    @property
    def reading(self) -> bool:
        return self._request is not None

    def seconds(self) -> float:
        """How long ago the reading began (0: there is none)."""
        return time.monotonic() - self._began if self._began else 0.0

    def start(self, endpoint, messages: list[dict], extra: Optional[dict] = None) -> None:
        """``extra``: the fields of the real request, because some of them change how the prompt is written."""
        self.stop()
        fields = {k: v for k, v in (extra or {}).items() if k != "return_progress"}
        request = self.client.send(endpoint, messages, stream=False, temperature=0.0, max_tokens=1, extra=fields or None, what="read ahead")
        self._request, self._began = request, time.monotonic()
        request.finished.connect(lambda result, r=request: self._over(r, result))

    def _over(self, request, result: dict) -> None:
        if request is self._request:
            self._request = None
            self._timings = result.get("timings") or {}
            if not result.get("ok"):
                log.info("reading ahead came to nothing: %s", result.get("error"))
        request.release()

    def asked(self) -> None:
        """The real request goes out now; what was read until here is time saved."""
        if self._began and not self._asked:
            self._asked = time.monotonic()

    def saved_s(self) -> float:
        """Seconds of reading that were over before the real request was sent."""
        read = float(self._timings.get("prompt_ms") or 0) / 1000
        return round(max(0.0, min(read, self._asked - self._began)), 1) if self._asked else 0.0

    def read_speed(self) -> Optional[float]:
        return speed(self._timings)

    def stop(self) -> None:
        """Forget the last reading, and end it if it still goes on."""
        request, self._request = self._request, None
        self._began = self._asked = 0.0
        self._timings = {}
        if request is not None:
            request.cancel()


def speed(timings: dict) -> Optional[float]:
    """Tokens read a second, or None when there were too few of them to tell."""
    try:
        many, each = int(timings.get("prompt_n") or 0), float(timings.get("prompt_per_second") or 0)
    except (TypeError, ValueError):
        return None
    return round(each, 1) if many >= TRUST_TOKENS and each > 0 else None
