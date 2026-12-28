"""The performance dial: one knob for how much of the computer Arnold may take (``core/governor.py``).

The same knob stands in Settings, in the hardware panel and on the Home stage. It is drawn like the eye: a dark disc
with a silver rim and fine ridges, one small light, and rays around it that light up as it is turned. It has five
detents; between them it follows the hand and falls into the nearest one, and every detent takes effect at once.
The wheel never turns it (a scrolled page must not change a setting): drag, click a place on the ring, or the arrow keys.
"""
from __future__ import annotations

import math
from typing import Optional

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QFont, QLinearGradient, QPainter, QPen, QPixmap,
                           QRadialGradient)
from PySide6.QtWidgets import QDial, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ..core.governor import LEVELS, facts
from . import motion, theme
from .animated import Anim
from .widgets import button, label

START, SPAN = 225.0, 270.0                  # degrees: seven o'clock, clockwise to five o'clock
SETTLE_MS, HOVER_MS = 260, 160
LAST = len(LEVELS) - 1


def angle_of(value: float) -> float:
    """Degrees (counter-clockwise from three o'clock, as Qt counts) of a position from 0 to 4."""
    return START - SPAN * value / LAST


def value_at(dx: float, dy: float) -> float:
    """The position under a point (relative to the centre, y down); the gap at the bottom goes to the nearer end."""
    turned = (START - math.degrees(math.atan2(-dy, dx))) % 360.0
    if turned > SPAN:
        return 0.0 if turned > SPAN + (360.0 - SPAN) / 2 else float(LAST)
    return LAST * turned / SPAN


def pulled(value: float) -> float:
    """What the knob shows while it is dragged: it clings to a detent and snaps over halfway, like a real one."""
    near = round(value)
    away = 2.0 * (value - near)                                        # -1 .. 1 between two detents
    return near + 0.5 * math.copysign(abs(away) ** 2.4, away)


class Knob(QDial):
    """The knob itself (a real QDial underneath, so keyboards and screen readers know it)."""

    hovered = Signal(bool)

    def __init__(self, side: int = 120, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.side = side
        self.setRange(0, LAST)
        self.setPageStep(1)
        self.setFixedSize(side, side)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Performance dial")
        self._drag = False
        self._keyboard = False
        self._body: Optional[QPixmap] = None
        self.anim = Anim(self)
        self.anim.track("at", 0.0)
        self.anim.track("hover", 0.0)
        self.anim.track("press", 0.0)
        self.valueChanged.connect(self._moved)

    # -- turning ---------------------------------------------------------------------------------------------
    def put(self, index: int) -> None:
        """Show another level that was chosen elsewhere."""
        if index != self.value():
            self.blockSignals(True)
            self.setValue(index)
            self.blockSignals(False)
            self._moved(index)

    def _moved(self, index: int) -> None:
        self.setAccessibleDescription(LEVELS[index].name)
        if not self._drag:
            self.anim.go("at", float(index), SETTLE_MS, motion.RELEASE)

    def _under(self, event) -> float:
        c, p = self.side / 2.0, event.position()
        return value_at(p.x() - c, p.y() - c)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() != Qt.MouseButton.LeftButton:
            return
        c, p = self.side / 2.0, e.position()
        self._keyboard = False
        self._drag = True
        self.anim.go("press", 1.0, HOVER_MS, motion.PRESS)
        if math.hypot(p.x() - c, p.y() - c) > 0.28 * self.side / 2:    # the middle has no direction yet
            self._to(self._under(e), glide=True)
        e.accept()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self._drag:
            self._to(self._under(e))
        e.accept()

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if self._drag:
            self._drag = False
            self.anim.go("press", 0.0, HOVER_MS, motion.RELEASE)
            self.anim.go("at", float(self.value()), SETTLE_MS, motion.RELEASE)
        e.accept()

    def _to(self, value: float, glide: bool = False) -> None:
        shown = pulled(value)
        if abs(value - self.anim.value("at")) > 1.6 or glide:          # a jump across the ring travels there
            self.anim.go("at", shown, SETTLE_MS / 2, motion.RELEASE)
        else:
            self.anim.track("at").set(shown)
            self.update()
        self.setValue(round(value))

    def wheelEvent(self, e) -> None:  # noqa: N802
        e.ignore()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        self._keyboard = True
        self.update()
        super().keyPressEvent(e)

    def focusInEvent(self, e) -> None:  # noqa: N802
        self._keyboard = e.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason)
        super().focusInEvent(e)

    def enterEvent(self, e) -> None:  # noqa: N802
        self.anim.go("hover", 1.0, HOVER_MS, motion.RELEASE)
        self.hovered.emit(True)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: N802
        self.anim.go("hover", 0.0, HOVER_MS, motion.RELEASE)
        self.hovered.emit(False)
        super().leaveEvent(e)

    def changeEvent(self, e) -> None:  # noqa: N802
        if e.type() == QEvent.Type.EnabledChange:
            self.update()
        super().changeEvent(e)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.side, self.side)

    minimumSizeHint = sizeHint

    # -- drawing ---------------------------------------------------------------------------------------------
    def _plate(self) -> QPixmap:
        """The disc without its light: it only has to be drawn once for each size."""
        dpr = self.devicePixelRatioF()
        if self._body is not None and self._body.devicePixelRatio() == dpr:
            return self._body
        s = self.side
        pic = QPixmap(round(s * dpr), round(s * dpr))
        pic.setDevicePixelRatio(dpr)
        pic.fill(Qt.GlobalColor.transparent)
        p = QPainter(pic)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        c, r = QPointF(s / 2, s / 2), 0.66 * s / 2
        shade = QRadialGradient(QPointF(c.x(), c.y() + 0.10 * r), 1.28 * r)
        shade.setColorAt(0.70, QColor(0, 0, 0, 150))
        shade.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setBrush(QBrush(shade))
        p.drawEllipse(QPointF(c.x(), c.y() + 0.10 * r), 1.28 * r, 1.28 * r)
        body = QRadialGradient(QPointF(c.x() - 0.35 * r, c.y() - 0.45 * r), 1.6 * r)
        body.setColorAt(0.0, QColor("#2A343F"))
        body.setColorAt(0.5, QColor("#141A21"))
        body.setColorAt(1.0, QColor("#090D12"))
        p.setBrush(QBrush(body))
        p.drawEllipse(c, r, r)
        rim = QConicalGradient(c, 118)                                 # silver, lit from the upper left
        for at, tone in ((0.0, 235), (0.14, 120), (0.32, 60), (0.52, 130), (0.68, 52), (0.88, 110), (1.0, 235)):
            rim.setColorAt(at, QColor(222, 233, 242, tone))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QBrush(rim), max(1.0, 0.011 * s)))
        p.drawEllipse(c, r, r)
        if s >= 72:                                                    # the hollow cap of the larger ones
            cap = QLinearGradient(QPointF(c.x(), c.y() - 0.62 * r), QPointF(c.x(), c.y() + 0.62 * r))
            cap.setColorAt(0.0, QColor("#0B1015"))
            cap.setColorAt(1.0, QColor("#1D252E"))
            p.setPen(QPen(QColor(222, 233, 242, 26), 1))
            p.setBrush(QBrush(cap))
            p.drawEllipse(c, 0.60 * r, 0.60 * r)
        p.end()
        self._body = pic
        return pic

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s, on = self.side, 1.0 if self.isEnabled() else 0.4
        p.setOpacity(on)
        c, half = QPointF(s / 2, s / 2), s / 2
        at, hover, press = self.anim.value("at"), self.anim.value("hover"), self.anim.value("press")
        self._rays(p, c, half, at, hover)
        p.drawPixmap(0, 0, self._plate())
        r = 0.66 * half
        turn = angle_of(at)
        if s >= 72:                                                    # ridges that turn with the knob
            pen = QPen(QColor(222, 233, 242, round(20 + 16 * hover)), 1)
            p.setPen(pen)
            for i in range(60):
                a = math.radians(turn + i * 6.0)
                x, y = math.cos(a), -math.sin(a)
                p.drawLine(QPointF(c.x() + 0.80 * r * x, c.y() + 0.80 * r * y),
                           QPointF(c.x() + 0.93 * r * x, c.y() + 0.93 * r * y))
        a = math.radians(turn)
        q = QPointF(c.x() + 0.70 * r * math.cos(a), c.y() - 0.70 * r * math.sin(a))
        size = max(1.7, 0.026 * s)
        glow = QRadialGradient(q, size * (4.6 + 1.2 * press))
        light = QColor(theme.FOCUS)
        light.setAlphaF(0.55 + 0.25 * hover)
        glow.setColorAt(0.0, light)
        light.setAlphaF(0.0)
        glow.setColorAt(1.0, light)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(glow))
        p.drawEllipse(q, size * 5.8, size * 5.8)
        p.setBrush(QColor("#F4FBFF"))
        p.drawEllipse(q, size, size)
        if self._keyboard and self.hasFocus():
            ring = QColor(theme.FOCUS)
            ring.setAlphaF(0.75)
            p.setPen(QPen(ring, 1.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, r + 0.05 * half, r + 0.05 * half)

    def _rays(self, p: QPainter, c: QPointF, half: float, at: float, hover: float) -> None:
        between = 9 if self.side >= 110 else 6 if self.side >= 72 else 3
        count = LAST * (between + 1)
        off = QColor("#33404C") if hover < 0.5 else QColor("#3E4D5B")
        dim, lit = QColor("#4C9DBB"), QColor("#DFF5FF")
        for i in range(count + 1):
            v = LAST * i / count
            detent = i % (between + 1) == 0
            a = math.radians(angle_of(v))
            x, y = math.cos(a), -math.sin(a)
            share = max(0.0, min(1.0, (at - v) * (between + 1) + 1.0))         # the ray at the edge lights up softly
            k = v / LAST
            tone = QColor(round(dim.red() + (lit.red() - dim.red()) * k), round(dim.green() + (lit.green() - dim.green()) * k),
                          round(dim.blue() + (lit.blue() - dim.blue()) * k))
            tone = QColor(round(off.red() + (tone.red() - off.red()) * share),
                          round(off.green() + (tone.green() - off.green()) * share),
                          round(off.blue() + (tone.blue() - off.blue()) * share))
            inner, outer = 0.80 * half, (0.97 if detent else 0.89) * half
            p.setPen(QPen(tone, 1.6 if detent else 1.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(c.x() + inner * x, c.y() + inner * y), QPointF(c.x() + outer * x, c.y() + outer * y))


class PerformanceDial(QWidget):
    """The knob with its words: the level, what it means, the numbers behind it, and "load again" when it is needed."""

    def __init__(self, governor, reload=None, side: int = 132, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.governor = governor
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(20)
        self.knob = Knob(side)
        lay.addWidget(self.knob, 0, Qt.AlignmentFlag.AlignTop)
        words = QVBoxLayout()
        words.setSpacing(4)
        self.name = QLabel()
        self.name.setFont(theme.ui_font(20 if side >= 150 else 18, QFont.Weight.DemiBold))
        self.name.setStyleSheet(f"color: {theme.TEXT}; font-size: {20 if side >= 150 else 18}px;")
        self.note = label("", "muted")
        self.numbers = label("", "faint")
        words.addStretch(1)
        words.addWidget(self.name)
        words.addWidget(self.note)
        words.addSpacing(4)
        words.addWidget(self.numbers)
        self.now = label("", "faint")
        words.addWidget(self.now)
        self.btn_reload = button("Load the model again to apply", "link", reload)
        self.btn_reload.setToolTip("The room on the graphics card and the threads count from the next time a model loads. "
                                   "The rest of the level works already.")
        self.btn_reload.setStyleSheet("padding: 2px 0;")
        words.addWidget(self.btn_reload, 0, Qt.AlignmentFlag.AlignLeft)
        words.addStretch(1)
        lay.addLayout(words, 1)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self._can_reload = reload is not None
        self.knob.valueChanged.connect(governor.set_index)
        governor.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        level, now = self.governor.level, self.governor.now
        self.knob.put(self.governor.index)
        self.name.setText(level.name)
        self.note.setText(level.note)
        self.numbers.setText("\n".join(x[0].upper() + x[1:] for x in facts(level)))
        self.now.setText(f"Right now {now.name}: another program is in front." if now is not level else "")
        self.now.setVisible(now is not level)
        self.btn_reload.setVisible(self._can_reload and self.governor.outdated)


class CornerDial(QWidget):
    """The small one on the Home stage: the knob, the level's name, and a line about it while it is touched."""

    MARGIN = 18

    def __init__(self, governor, parent: QWidget) -> None:
        super().__init__(parent)
        self.governor = governor
        self.knob = Knob(48, self)
        self.knob.setToolTip("How much of the computer Arnold may take. Drag it, or press an arrow key.")
        self.anim = Anim(self)
        self.anim.track("words", 0.0)
        self.anim.track("shown", 1.0)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setFixedSize(312, 56)
        self.knob.move(4, 4)
        self.knob.valueChanged.connect(governor.set_index)
        self.knob.hovered.connect(lambda on: self.anim.go("words", 1.0 if on else 0.0, 220 if on else 420, motion.RELEASE))
        governor.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        self.knob.put(self.governor.index)
        self.update()

    def place(self) -> None:
        host = self.parentWidget()
        self.move(self.MARGIN, host.height() - self.height() - self.MARGIN)

    def mousePressEvent(self, e) -> None:  # noqa: N802 - beside the knob the stage gets the click
        e.ignore()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        words = self.anim.value("words")
        level = self.governor.level
        x, w = 62, self.width() - 62
        p.setFont(theme.ui_font(13, QFont.Weight.Medium))
        name = QColor(theme.TEXT_2)
        name.setAlphaF(0.62 + 0.38 * words)
        p.setPen(name)
        lift = 9.0 * words
        p.drawText(QRectF(x, 0, w, 56).translated(0, -lift), Qt.AlignmentFlag.AlignVCenter, level.name)
        if words > 0.01:
            p.setFont(theme.ui_font(12))
            faint = QColor(theme.MUTED)
            faint.setAlphaF(words)
            p.setPen(faint)
            first = facts(level)[0]
            p.drawText(QRectF(x, 0, w, 56).translated(0, 18.0 - lift), Qt.AlignmentFlag.AlignVCenter,
                       first[0].upper() + first[1:])
