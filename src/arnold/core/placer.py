"""Puts the big model back on the graphics card by itself, when that helps and nobody is waiting.

How much of it goes there is decided once, when it loads, by what other programs hold in that second. The logs of
December 2026 showed what that means: one model wrote 42 tokens a second with all of its 65 layers on the card and under 3
with 13, all evening, although the card was free again long before. The last few count as much: another one wrote 24 to 30
with all of its 53 layers there and 11 to 15 with 48.

``Placer`` looks every half minute while a layer is missing. It loads the model again when all of it would fit, or clearly
more of it, in ``LOOKS`` looks in a row and nothing is going on: no reply, no speech, no typing, no browser task, no test, no
film or game on the whole screen. Then it waits ``PAUSE_S`` before it may do so again, twice as long each time it gained nothing. A message
sent meanwhile is held by the chat until ``settled``. The switch is ``performance.move_back``.
"""
from __future__ import annotations

import logging
import time
from typing import Callable, NamedTuple, Optional

from PySide6.QtCore import QObject, QTimer, Signal

from . import advice, monitor, performance
from .background import run_in_background
from .notices import SUCCESS
from .paths import data_dir_is_default

log = logging.getLogger(__name__)

LOOK_MS, LOOKS = 30_000, 4                  # two minutes of room before anything happens
QUIET_S = 120.0                             # since the last reply, or the last key in the message box
PAUSE_S = 1800.0
GAIN = 0.15                                 # this much more of the model has to fit (a share of its layers), unless all of it does
SPARE_MB = performance.SPARE_MB
MORE_MB = 300.0                             # after a wrong "all of it fits": this much more room before the next try
GIVE_UP_MS = 150_000


class Room(NamedTuple):
    mb: float                               # what the big model could have of the card: what is free, and what it holds
    own_mb: float                           # what it holds


class Placer(QObject):
    settled = Signal()                      # the model is back, or it will not come

    def __init__(self, services, parent: Optional[QObject] = None, look: Optional[Callable] = None) -> None:
        super().__init__(parent)
        self.s = services
        self.moving = False
        self._look = look                   # () -> Room, or None
        self._seen = 0
        self._was = (0, 0)
        self._moved_with = self._tried_mb = 0.0         # the room of the last move; of one that brought less than it promised
        self._last = time.monotonic()
        self._not_before, self._pause = 0.0, PAUSE_S
        self._looking = False
        self._timer = QTimer(self)
        self._timer.setInterval(LOOK_MS)
        self._timer.timeout.connect(self.tick)
        self._guard = QTimer(self)
        self._guard.setSingleShot(True)
        self._guard.timeout.connect(self._settle)
        services.chat.busy_changed.connect(lambda _busy: self.touch())
        services.runtime.ready.connect(self._ready)
        services.runtime.failed.connect(lambda _why: self._settle())
        services.runtime.stopped.connect(self._timer.stop)

    def touch(self) -> None:
        """Somebody is here: a reply began or ended, a key was pressed."""
        self._last, self._seen = time.monotonic(), 0

    def stop(self) -> None:
        self._timer.stop()
        self._guard.stop()

    # -- the model came up -------------------------------------------------------------------------------------------
    def _ready(self) -> None:
        on, total = advice.layers(self.s.runtime.load_info)
        if self.moving:
            before = self._was[0] / self._was[1] if self._was[1] else 0.0
            better = bool(total) and (on / total >= before + GAIN / 2 or before < 1.0 and on == total)
            self._tried_mb = self._moved_with if total and self._was[0] <= on < total else 0.0
            self._pause = PAUSE_S if better else self._pause * 2
            self._not_before = time.monotonic() + self._pause
            log.info("the model was loaded again by itself: %d of %d layers on the card, before %d", on, total, self._was[0])
            if better:
                self.s.notices.post(SUCCESS, "performance", "Arnold is faster again", f"The graphics card had room, so I loaded the model again while nobody was waiting: {on} of its {total} layers are there now, before it was {self._was[0]}.",
                                    target={"page": "home", "panel": "performance", "action": "Open Performance"})
            self._settle()
        self._seen = 0
        if total and on < total and (self._look is not None or data_dir_is_default()):
            self._timer.start()             # (a test looks at no real hardware)
        else:
            self._timer.stop()

    def _settle(self) -> None:
        self._guard.stop()
        if self.moving:
            self.moving = False
            self.settled.emit()

    # -- is this the moment? -----------------------------------------------------------------------------------------
    def quiet(self) -> bool:
        s = self.s
        if not s.config.get("performance.move_back", True) or s.config.get("reasoning.mode") != "local" or int(s.config.get("reasoning.local.gpu_layers", -1)) >= 0:
            return False
        if not s.runtime.is_ready() or s.runtime.asleep or s.chat.busy or s.chat.desk.studio.working is not None or s.selftest.running or s.bench.running:
            return False
        if s.speech.active or s.speech.listening or s.browser.running_task or s.governor.covered:
            return False
        now = time.monotonic()
        return now - self._last >= QUIET_S and now >= self._not_before

    def tick(self) -> None:
        if self.moving or self._looking:
            return
        if not self.quiet():
            self._seen = 0
            return
        self._looking = True
        owners = self.s.process_owners()
        run_in_background(self._look or (lambda: room_for_core(owners)), self._saw, lambda _why: self._saw(None))

    def _saw(self, room: Optional[Room]) -> None:
        self._looking = False
        if room is None or self.moving or not self.quiet():
            self._seen = 0
            return
        rt = self.s.runtime
        on, total = advice.layers(rt.load_info)
        reserve = self.s.governor.level.reserve_mb
        fits = performance.fitting_share(dict(rt.model or {}), room.mb - reserve, rt.n_ctx or 8192)
        whole = 0 < on < total and room.mb - room.own_mb - reserve >= performance.missing_mb(on, total, room.own_mb) + SPARE_MB
        known = room.mb < self._tried_mb + MORE_MB if self._tried_mb else False
        self._seen = self._seen + 1 if total and not known and (whole or fits >= on / total + GAIN) else 0
        if self._seen < LOOKS:
            return
        self._seen, self._was, self._moved_with, self.moving = 0, (on, total), room.mb, True
        self._timer.stop()
        self._guard.start(GIVE_UP_MS)
        log.info("the graphics card has room for %s, %d of %d layers are there: loading it again", "the whole model" if whole else f"{100 * fits:.0f} % of the model", on, total)
        self.s.reload_local_model()


def room_for_core(owners) -> Optional[Room]:
    """What the big model could have of the card. (blocking)"""
    reader = monitor.Reader()
    try:
        shot = reader.read()
    finally:
        reader.close()
    if shot.gpu is None:
        return None
    own = next((p.vram_mb for p in monitor.parts(shot, owners) if p.key == "core"), 0.0)
    return Room(shot.gpu.free_mb + own, own) if own else None         # without its share nothing can be said
