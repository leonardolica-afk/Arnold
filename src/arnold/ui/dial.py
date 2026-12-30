"""The two knobs: how much of the computer Arnold may take (``core/governor.py``) and how long the big model may think
(``core/effort.py``).

They stand together in the hardware panel and on the Home stage; Settings has the first with all its words. A knob is
drawn like the eye: a dark disc with a silver rim and fine ridges, one small light, rays around it that light up as it
is turned, and in its middle the sign of what it is for. What a position is called and does is said while a knob is
pointed at or has the keyboard. Between its detents a knob follows the hand and falls into the nearest one, and every
detent takes effect at once.
The wheel never turns it (a scrolled page must not change a setting): drag, click a place on the ring, or the arrow keys.
"""
from __future__ import annotations

import math
from typing import Optional

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QFont, QLinearGradient, QPainter, QPen, QPixmap,
                           QRadialGradient)
from PySide6.QtWidgets import QDial, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from ..core.effort import LEVELS as EFFORTS
from ..core.governor import LEVELS, facts
from . import icons, motion, theme
from .animated import Anim
from .widgets import button, label, text_label

START, SPAN = 225.0, 270.0                  # degrees: seven o'clock, clockwise to five o'clock
SETTLE_MS, HOVER_MS = 260, 160
LAST = len(LEVELS) - 1


def angle_of(value: float, last: int = LAST) -> float:
    """Degrees (counter-clockwise from three o'clock, as Qt counts) of a position from 0 to ``last``."""
    return START - SPAN * value / last


def value_at(dx: float, dy: float, last: int = LAST) -> float:
    """The position under a point (relative to the centre, y down); the gap at the bottom goes to the nearer end."""
    turned = (START - math.degrees(math.atan2(-dy, dx))) % 360.0
    if turned > SPAN:
        return 0.0 if turned > SPAN + (360.0 - SPAN) / 2 else float(last)
    return last * turned / SPAN


def pulled(value: float) -> float:
    """What the knob shows while it is dragged: it clings to a detent and snaps over halfway, like a real one."""
    near = round(value)
    away = 2.0 * (value - near)                                        # -1 .. 1 between two detents
    return near + 0.5 * math.copysign(abs(away) ** 2.4, away)


class Knob(QDial):
    """The knob itself (a real QDial underneath, so keyboards and screen readers know it)."""

    hovered = Signal(bool)

    def __init__(self, side: int = 120, parent: Optional[QWidget] = None, levels: tuple = LEVELS, sign: str = "pulse",
                 name: str = "Performance dial") -> None:
        super().__init__(parent)
        self.side, self.levels, self.last, self.sign = side, levels, len(levels) - 1, sign
        self.setRange(0, self.last)
        self.setPageStep(1)
        self.setFixedSize(side, side)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(name)
        self.setAccessibleDescription(levels[0].name)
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
        self.setAccessibleDescription(self.levels[index].name)
        if not self._drag:
            self.anim.go("at", float(index), SETTLE_MS, motion.RELEASE)

    def _under(self, event) -> float:
        c, p = self.side / 2.0, event.position()
        return value_at(p.x() - c, p.y() - c, self.last)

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
        if self._keyboard:
            self.hovered.emit(True)

    def focusOutEvent(self, e) -> None:  # noqa: N802
        super().focusOutEvent(e)
        if self._keyboard and not self.underMouse():
            self.hovered.emit(False)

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
        turn = angle_of(at, self.last)
        ink = QColor(theme.TEXT_2)
        ink.setAlphaF(0.62 + 0.38 * hover)
        mark = (0.62 if s >= 72 else 0.94) * r                          # what the knob is for
        icons.paint(p, self.sign, QRectF(c.x() - mark / 2, c.y() - mark / 2, mark, mark), ink, 1.5 if s >= 72 else 1.2)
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
        count = self.last * (between + 1)
        off = QColor("#33404C") if hover < 0.5 else QColor("#3E4D5B")
        dim, lit = QColor("#4C9DBB"), QColor("#DFF5FF")
        for i in range(count + 1):
            v = self.last * i / count
            detent = i % (between + 1) == 0
            a = math.radians(angle_of(v, self.last))
            x, y = math.cos(a), -math.sin(a)
            share = max(0.0, min(1.0, (at - v) * (between + 1) + 1.0))         # the ray at the edge lights up softly
            k = v / self.last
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
        self.name = text_label()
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


def _knob_of(source, side: int, parent: Optional[QWidget] = None) -> Knob:
    """The knob of a governor or of the thinking effort, turned with it wherever else it is turned."""
    if hasattr(source, "server_args"):
        knob = Knob(side, parent)
    else:
        knob = Knob(side, parent, EFFORTS, "brain", "Thinking effort")
    knob.source = source
    knob.put(source.index)
    knob.valueChanged.connect(source.set_index)
    source.changed.connect(lambda: knob.put(source.index))
    return knob


def _said(source) -> tuple[str, str, list[str]]:
    """(what the knob is for, the level's name, what it means in numbers)."""
    if hasattr(source, "server_args"):
        return "Power", source.level.name, facts(source.level)
    return "Thinking", source.level.name, source.facts()


class _Words(QWidget):
    """What the knob under the pointer says: its position and what that means. Empty while no knob is touched."""

    def __init__(self, knobs: list[Knob], parent: Optional[QWidget] = None, full: bool = False) -> None:
        super().__init__(parent)
        self.full, self.of = full, knobs[0]
        self.anim = Anim(self)
        self.anim.track("words", 0.0)
        for knob in knobs:
            knob.hovered.connect(lambda on, k=knob: self._point(k, on))
            knob.source.changed.connect(self.update)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def _point(self, knob: Knob, on: bool) -> None:
        if on:
            self.of = knob
            self.update()
        elif knob is not self.of:
            return
        self.anim.go("words", 1.0 if on else 0.0, 180 if on else 420, motion.RELEASE)

    def paintEvent(self, _e) -> None:  # noqa: N802
        shown = self.anim.value("words")
        if shown <= 0.01:
            return
        p = QPainter(self)
        p.setOpacity(shown)
        what, name, lines = _said(self.of.source)
        w, h, x = float(self.width()), float(self.height()), -6.0 * (1.0 - shown)
        head, small = theme.ui_font(14 if self.full else 13, QFont.Weight.DemiBold), theme.ui_font(12)
        text = self.of.source.level.note + "\n" + "\n".join(x[0].upper() + x[1:] for x in lines) if self.full else lines[0][0].upper() + lines[0][1:]
        wrap = int(Qt.TextFlag.TextWordWrap) if self.full else int(Qt.TextFlag.TextSingleLine)
        p.setFont(small)
        body = p.fontMetrics().boundingRect(QRect(0, 0, int(w), 400), wrap, text).height()
        p.setFont(head)
        top = max(0.0, (h - 20 - body) / 2)
        p.setPen(QColor(theme.TEXT))
        p.drawText(QRectF(x, top, w, 19), Qt.AlignmentFlag.AlignVCenter, name)
        at = p.fontMetrics().horizontalAdvance(name) + 7
        p.setFont(small)
        p.setPen(QColor(theme.FAINT))
        p.drawText(QRectF(x + at, top, w - at, 19), Qt.AlignmentFlag.AlignVCenter, what)
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRectF(x, top + 20, w, h - top - 20), wrap, text)


class KnobPair(QWidget):
    """Both knobs side by side, their words on the right while one is touched, and "load again" when that is needed."""

    def __init__(self, governor, effort, reload=None, side: int = 84, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.governor = governor
        self.knob, self.effort = _knob_of(governor, side), _knob_of(effort, side)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        line = QHBoxLayout()
        line.setSpacing(12)
        line.addWidget(self.knob)
        line.addWidget(self.effort)
        self.words = _Words([self.knob, self.effort], full=True)
        self.words.setMinimumHeight(side + 6)
        line.addWidget(self.words, 1)
        box.addLayout(line)
        self.now = label("", "faint")
        box.addWidget(self.now)
        self.btn_reload = button("Load the model again to apply", "link", reload)
        self.btn_reload.setStyleSheet("padding: 2px 0;")
        box.addWidget(self.btn_reload, 0, Qt.AlignmentFlag.AlignLeft)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        governor.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        now = self.governor.now
        self.now.setText(f"Right now {now.name}: another program is in front." if now is not self.governor.level else "")
        self.now.setVisible(now is not self.governor.level)
        self.btn_reload.setVisible(self.governor.outdated)


class CornerDial(QWidget):
    """The small ones on the Home stage. At rest only the knobs; what one says appears while it is touched."""

    MARGIN, SIDE = 18, 42

    def __init__(self, governor, parent: QWidget, effort=None) -> None:
        super().__init__(parent)
        self.governor = governor
        self.knob = _knob_of(governor, self.SIDE, self)
        self.knob.setToolTip("How much of the computer Arnold may take. Drag it, or press an arrow key.")
        knobs = [self.knob]
        if effort is not None:
            self.effort = _knob_of(effort, self.SIDE, self)
            self.effort.setToolTip("How long the big model may think before it answers. Drag it, or press an arrow key.")
            knobs.append(self.effort)
        for i, knob in enumerate(knobs):
            knob.move(4 + i * (self.SIDE + 6), 4)
        self.words = _Words(knobs, self)
        left = 4 + len(knobs) * (self.SIDE + 6) + 6
        self.words.setGeometry(left, 0, 250, self.SIDE + 8)
        self.setFixedSize(left + 250, self.SIDE + 8)

    def place(self) -> None:
        host = self.parentWidget()
        self.move(self.MARGIN, host.height() - self.height() - self.MARGIN)

    def mousePressEvent(self, e) -> None:  # noqa: N802 - beside the knobs the stage gets the click
        e.ignore()
