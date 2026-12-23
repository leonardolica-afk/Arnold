"""The recommendation service (GUI side of models/recommend.py, which the Hub helper also imports)."""
from __future__ import annotations

import datetime as _dt
import os as _os
from typing import Optional

from PySide6.QtCore import QObject, Signal

from .recommend import CONTEXT, due, fingerprint


class Recommender(QObject):
    """Keeps the recommendation current: on start-up when the hardware changed or the last check is
    older than ``RECHECK_DAYS``, and on request. Results and failures go to the notifications."""

    changed = Signal()

    def __init__(self, services, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.s = services
        self.busy = False
        self.error = ""
        self._seq = 0
        self._manual = False
        services.hub.recommend_finished.connect(self._done)
        services.hardware_changed.connect(self.maybe_check)

    @property
    def items(self) -> list[dict]:
        return list(self.s.config.get("recommend.items", []) or [])

    @property
    def checked(self) -> str:
        return self.s.config.get("recommend.checked", "") or ""

    def maybe_check(self) -> bool:
        """Automatic check (never in Hugging Face offline mode, never while the OS reports no internet)."""
        if _os.environ.get("HF_HUB_OFFLINE") == "1" or self.busy:
            return False
        if getattr(self.s, "notices", None) is not None and self.s.notices.online is False:
            return False
        fp = fingerprint(self.s.hardware)
        if not due(self.checked, self.s.config.get("recommend.fingerprint", ""), fp):
            return False
        return self.check(manual=False)

    def check(self, manual: bool = True) -> bool:
        hw = self.s.hardware
        if hw is None:
            self.error = "The hardware has not been detected yet."
            self.changed.emit()
            return False
        gpu = hw.best_gpu
        self._manual = manual
        self.busy, self.error = True, ""
        self._seq = self.s.hub.recommend(gpu.vram_total_mb if gpu else 0, hw.ram_total_mb,
                                         int(self.s.config.get("reasoning.local.ctx_size", CONTEXT) or CONTEXT))
        self.changed.emit()
        return True

    def _done(self, seq: int, payload: dict) -> None:
        if seq != self._seq:
            return
        self.busy = False
        notices = getattr(self.s, "notices", None)
        if not payload.get("ok"):
            self.error = payload.get("message") or payload.get("error") or "The Hub could not be reached."
            if notices is not None and (self._manual or payload.get("kind") not in ("offline", "timeout")):
                notices.post("warning", "models", "Could not update the model recommendations", self.error)
            self.changed.emit()
            return
        items = [i for i in payload.get("items", []) if isinstance(i, dict) and i.get("id") and i.get("file")]
        before = [i.get("id") for i in self.items]
        cfg = self.s.config
        cfg.set("recommend.items", items)
        cfg.set("recommend.fingerprint", fingerprint(self.s.hardware))
        cfg.set("recommend.checked", _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat())
        if not items:
            self.error = "No compatible model on the Hub fits this computer's memory."
        elif notices is not None and [i["id"] for i in items] != before:
            notices.post("info", "models", "New model recommendations for this PC",
                         ", ".join(i["id"].split("/")[-1] for i in items))
        self.changed.emit()


class Showcase(QObject):
    """Recommended for this PC by category (models/showcase.py). Checked when the user opens the
    Recommended view and the picks are missing, older than a week or made for other hardware, or on
    request; never in the background on its own."""

    changed = Signal()

    def __init__(self, services, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.s = services
        self.busy = False
        self.error = ""
        self._seq = 0
        services.hub.showcase_finished.connect(self._done)

    @property
    def items(self) -> list[dict]:
        return [i for i in self.s.config.get("showcase.items", []) or [] if isinstance(i, dict)]

    @property
    def checked(self) -> str:
        return self.s.config.get("showcase.checked", "") or ""

    def stale(self) -> bool:
        return due(self.checked, self.s.config.get("showcase.fingerprint", ""), fingerprint(self.s.hardware))

    def check(self) -> bool:
        hw = self.s.hardware
        if self.busy:
            return False
        if hw is None:
            self.error = "The hardware has not been detected yet."
            self.changed.emit()
            return False
        if _os.environ.get("HF_HUB_OFFLINE") == "1":
            self.error = "Hugging Face offline mode is on."
            self.changed.emit()
            return False
        gpu = hw.best_gpu
        self.busy, self.error = True, ""
        self._seq = self.s.hub.showcase(gpu.vram_total_mb if gpu else 0, hw.ram_total_mb,
                                        int(self.s.config.get("reasoning.local.ctx_size", CONTEXT) or CONTEXT))
        self.changed.emit()
        return True

    def _done(self, seq: int, payload: dict) -> None:
        if seq != self._seq:
            return
        self.busy = False
        if not payload.get("ok"):
            self.error = payload.get("message") or payload.get("error") or "The Hub could not be reached."
            self.changed.emit()
            return
        items = [i for i in payload.get("items", []) if isinstance(i, dict) and i.get("id") and i.get("file")]
        cfg = self.s.config
        cfg.set("showcase.items", items)
        cfg.set("showcase.fingerprint", fingerprint(self.s.hardware))
        cfg.set("showcase.checked", _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat())
        self.error = "" if items else "No model on the Hub fits this computer's memory in these categories."
        self.changed.emit()
