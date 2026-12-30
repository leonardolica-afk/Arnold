"""What Arnold is doing right now, in words, and the row a reply shows until its first word.

``words(chat.doing())`` is the one wording of a running turn: the header and the reply's row say the same. The row
replaces a bare "…": thinking can take a minute, and three still dots look the same as a program that hangs.
"""
from __future__ import annotations

import math
from typing import Callable, Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QConicalGradient, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QWidget

from . import motion, theme, visual_sketch
from .animated import driver, reduced_motion
from .widgets import button

WORDS = {"guessing": "Having a first guess", "searching": "Searching the web", "drawing": "Drawing",
         "room": "Making room on the graphics card", "reading": "Reading your message", "thinking": "Thinking",
         "writing": "Writing", "waiting": "The provider is busy, asking again shortly", "noting": "Writing the note", "talking": "Answering"}
TIMED = ("waiting", "noting", "searching", "drawing", "room", "reading", "thinking")      # how long matters while nothing else is seen
OFFER_AFTER_S = 5.0            # "Answer now" appears once the thinking is long enough to be impatient about
FRAME_S = 1.0 / 32.0
SWEEP_S = 2.4                  # one pass of the light over the words


def clock(seconds: float) -> str:
    """"14 s", "1 min 05 s"; nothing for the first two seconds."""
    s = int(seconds)
    return "" if s < 2 else f"{s} s" if s < 60 else f"{s // 60} min {s % 60:02d} s"


def words(what: str, seconds: float = 0.0, detail: str = "") -> tuple[str, str]:
    """(what Arnold does, for how long) of a running turn: ("Thinking", "14 s"), ("Reading your message · 40 %", "")."""
    text = WORDS.get(what, "Working")
    if what == "drawing" and detail:
        text = f"{text} \u00b7 {visual_sketch.type_name(detail).lower() or detail}"
    elif what == "reading" and detail:
        return f"{text} \u00b7 {detail}", ""
    return text, clock(seconds) if what in TIMED else ""


def line(what: str, seconds: float = 0.0, detail: str = "") -> str:
    text, time = words(what, seconds, detail)
    return f"{text} \u00b7 {time}" if time else text


class _Light(QWidget):
    """The words with a light passing over them, after a small copy of the eye's working ring. It repaints about 30
    times a second and only while it can be seen."""

    RING = 15

    def __init__(self) -> None:
        super().__init__()
        self.setFont(theme.ui_font(14))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.text, self.time = "Thinking", ""
        self.each: Optional[Callable[[], None]] = None      # called once a frame: refreshes the words
        self._token: Optional[int] = None
        self._last = 0.0

    def set_words(self, text: str, time: str) -> None:
        if (text, time) != (self.text, self.time):
            self.text, self.time = text, time
            self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        fm = self.fontMetrics()
        return QSize(self.RING + 10 + fm.horizontalAdvance(self.text) + 10 + 9 * fm.horizontalAdvance("0"), 26)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(80, 26)

    # -- frames -------------------------------------------------------------------------------------
    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        if self._token is None:
            self._token = driver().register(self._tick)
        driver().wake()

    def hideEvent(self, e) -> None:  # noqa: N802
        self.rest()
        super().hideEvent(e)

    def rest(self) -> None:
        if self._token is not None:
            driver().unregister(self._token)
            self._token = None

    def _tick(self, now: float) -> bool:
        try:
            if not self.isVisible() or self.window().isMinimized():
                return False
            if now - self._last >= (1.0 if reduced_motion() else FRAME_S):
                self._last = now
                if self.each is not None:
                    self.each()
                self.update()
        except RuntimeError:                            # deleted between two frames
            self.rest()
            return False
        return True

    # -- drawing ------------------------------------------------------------------------------------
    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        now, still = motion.clock(), reduced_motion()
        mid, r = self.height() / 2.0, self.RING / 2.0 - 1.5
        turn = -math.pi / 2 if still else 2.0 * math.pi * (now % 1.6) / 1.6
        center = QPointF(self.RING / 2.0, mid)
        angle = -math.degrees(turn)
        ring = QConicalGradient(center, angle)
        bright, clear = QColor(theme.FOCUS), QColor(theme.FOCUS)
        clear.setAlpha(0)
        ring.setColorAt(0.0, bright)
        ring.setColorAt(0.72, clear)
        ring.setColorAt(0.93, clear)
        ring.setColorAt(0.931, bright)
        ring.setColorAt(1.0, bright)
        pen = QPen(QBrush(ring), 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(QRectF(center.x() - r, center.y() - r, 2 * r, 2 * r), round(angle * 16), round(0.72 * 360 * 16))
        fm = self.fontMetrics()
        x = self.RING + 10.0
        room = self.width() - x
        time_w = 9 * fm.horizontalAdvance("0") if self.time else 0
        text = fm.elidedText(self.text, Qt.TextElideMode.ElideRight, max(20, int(room - time_w)))
        w = fm.horizontalAdvance(text)
        base = QColor(theme.TEXT_2)
        if still:
            p.setPen(base)
        else:
            at = (now % SWEEP_S) / SWEEP_S * 1.7 - 0.35                # it leaves the words before it comes again
            sweep = QLinearGradient(x, 0, x + max(60, w), 0)
            for stop, color in ((at - 0.28, base), (at, QColor(theme.TEXT)), (at + 0.28, base)):
                if 0.0 <= stop <= 1.0:
                    sweep.setColorAt(stop, color)
            for edge in (0.0, 1.0):
                near = max(0.0, 1.0 - abs(edge - at) / 0.28)
                sweep.setColorAt(edge, _blend(base, QColor(theme.TEXT), near))
            p.setPen(QPen(QBrush(sweep), 1))
        rect = QRectF(x, 0, w + 4, self.height())
        p.drawText(rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        if self.time:
            p.setPen(QColor(theme.MUTED))
            cell, cx = fm.horizontalAdvance("0"), x + w + 10
            for ch in self.time:                                        # digits in cells: the line never shivers
                adv = cell if ch.isdigit() else fm.horizontalAdvance(ch)
                p.drawText(QRectF(cx, 0, adv + 1, self.height()),
                           Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignHCenter, ch)
                cx += adv
        p.end()


def _blend(a: QColor, b: QColor, t: float) -> QColor:
    return QColor(*(round(x + (y - x) * t) for x, y in zip((a.red(), a.green(), a.blue()),
                                                          (b.red(), b.green(), b.blue()))))


class AtWork(QWidget):
    """A reply without a word yet: what Arnold is doing, for how long, and a way to have the answer now."""

    answer_now = Signal()
    follow = Signal()                       # a click on the words: the chain of thought

    def __init__(self) -> None:
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 2, 0, 2)
        row.setSpacing(8)
        self.light = _Light()
        self.light.each = self.refresh
        self.light.setCursor(Qt.CursorShape.PointingHandCursor)
        self.light.setToolTip("Watch the chain of thought (Ctrl+T)")
        self.light.mouseReleaseEvent = lambda _e: self.follow.emit()
        self.btn = button("Answer now", "link", self.answer_now.emit,
                          "Stop thinking and answer with what there is so far")
        self.btn.hide()
        row.addWidget(self.light, 1)
        row.addWidget(self.btn)
        self.doing: Optional[Callable[[], tuple]] = None      # ChatSession.doing
        self.can_answer: Optional[Callable[[], bool]] = None
        self.setAccessibleName("Thinking")

    def text(self) -> str:
        return f"{self.light.text} \u00b7 {self.light.time}" if self.light.time else self.light.text

    def refresh(self) -> None:
        what, seconds, detail = self.doing() if self.doing is not None else ("thinking", 0.0, "")
        if not what:
            return
        text, time = words(what, seconds, detail)
        self.light.set_words(text, time)
        if self.accessibleName() != text:
            self.setAccessibleName(text)
        offer = what == "thinking" and seconds >= OFFER_AFTER_S and self.can_answer is not None and self.can_answer()
        if self.btn.isHidden() == offer:
            self.btn.setVisible(offer)
