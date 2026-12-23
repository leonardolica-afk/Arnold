"""Shared pieces of the Overview and Models screens: slide-over drawer, compatibility pill, category
badge, animated bars and gauge, and the staggered entrance of lists.

Motion follows one standard (ARNOLD_UI.md, "motion" in the 2026-12 overhaul brief):

* lists: each row fades in and rises 8 px over 320 ms, 45 ms after the previous one;
* drawers: slide in/out over 300 ms with the backdrop fading;
* bars, gauges and counters: grow from 0 to their value over 600 ms when first shown;

all on the curve ``cubic-bezier(0.22, 1, 0.36, 1)`` and shortened under reduced motion.
"""
from __future__ import annotations

import math
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QGraphicsEffect, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from . import icons, motion, theme
from .animated import Anim, driver, ms, reduced_motion
from .chrome import IconButton
from .widgets import ScrollColumn

EASE_OUT = motion.CubicBezier(0.22, 1.0, 0.36, 1.0)
STAGGER_MS, ENTER_MS, ENTER_LIFT = 45, 320, 8
DRAWER_MS, GROW_MS = 300, 600
SURFACE = "#111620"
EDGE = "rgba(255, 255, 255, 0.08)"


# -- staggered entrance ----------------------------------------------------------------------------
class _Enter(QGraphicsEffect):
    def __init__(self, widget: QWidget, lift: float) -> None:
        super().__init__(widget)
        self.t = 0.0
        self.lift = lift

    def boundingRectFor(self, rect: QRectF) -> QRectF:  # noqa: N802
        return rect.adjusted(0, 0, 0, self.lift + 1)

    def draw(self, painter: QPainter) -> None:
        e = EASE_OUT(self.t)
        painter.save()
        painter.setOpacity(e)
        painter.translate(0, self.lift * (1.0 - e))
        self.drawSource(painter)
        painter.restore()


def stagger_in(widgets: list[QWidget], step_ms: float = STAGGER_MS, duration_ms: float = ENTER_MS,
               lift: float = ENTER_LIFT) -> None:
    """Rows appear top to bottom: opacity 0 → 1 and 8 px → 0, ``step_ms`` apart."""
    if reduced_motion() or not widgets:
        return
    start = motion.clock()
    duration = ms(duration_ms)
    effects = []
    for w in widgets:
        effect = _Enter(w, lift)
        w.setGraphicsEffect(effect)
        effects.append(effect)
    token = {"id": None}

    def tick(now: float) -> bool:
        busy = False
        for i, (w, effect) in enumerate(zip(widgets, effects)):
            try:
                if w.graphicsEffect() is not effect:
                    continue
                t = (now - start - i * step_ms / 1000.0) / max(duration, 1e-3)
                effect.t = min(1.0, max(0.0, t))
                effect.update()
                if effect.t >= 1.0:
                    w.setGraphicsEffect(None)
                else:
                    busy = True
            except RuntimeError:              # deleted mid-flight
                continue
        if not busy:
            driver().unregister(token["id"])
        return busy

    token["id"] = driver().register(tick)
    driver().wake()


# -- pills and badges -----------------------------------------------------------------------------
class TierPill(QWidget):
    """The compatibility verdict: a coloured dot and label in a tinted capsule."""

    def __init__(self, label: str = "", color: str = theme.MUTED, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.text, self.color = label, color
        self.setFont(theme.ui_font(12))
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set(self, label: str, color: str, tooltip: str = "") -> None:
        self.text, self.color = label, color
        self.setToolTip(tooltip)
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.fontMetrics().horizontalAdvance(self.text) + 36, 26)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QColor(self.color)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        fill = QColor(c)
        fill.setAlphaF(0.12)
        edge = QColor(c)
        edge.setAlphaF(0.45)
        p.setPen(QPen(edge, 1))
        p.setBrush(fill)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(14, r.center().y()), 3.5, 3.5)
        text = QColor(c).lighter(115)
        p.setPen(text)
        p.drawText(QRectF(24, 0, r.width() - 28, r.height()), Qt.AlignmentFlag.AlignVCenter, self.text)


class CategoryBadge(QWidget):
    """A functional category: its icon in its colour and the name, in a quiet capsule."""

    ICONS = {"conversational": "chat", "image": "image", "multimodal": "cube", "coder": "code",
             "agentic": "cursor"}

    def __init__(self, cat: str, label: str, color: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.cat, self.text, self.color = cat, label, color
        self.setFont(theme.ui_font(12))
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.fontMetrics().horizontalAdvance(self.text) + 44, 26)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor(theme.HAIRLINE), 1))
        p.setBrush(QColor(theme.RAISED))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        icons.paint(p, self.ICONS.get(self.cat, "chat"), QRectF(9, 5, 16, 16), QColor(self.color), 1.4)
        p.setPen(QColor(theme.TEXT_2))
        p.drawText(QRectF(30, 0, r.width() - 34, r.height()), Qt.AlignmentFlag.AlignVCenter, self.text)


class CategoryIcon(QWidget):
    """The coloured square icon at the start of a model row."""

    def __init__(self, cat: str, color: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.cat, self.color = cat, color
        self.setFixedSize(32, 32)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QColor(self.color)
        fill = QColor(c)
        fill.setAlphaF(0.14)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(QRectF(0, 0, 32, 32), 9, 9)
        icons.paint(p, CategoryBadge.ICONS.get(self.cat, "chat"), QRectF(7, 7, 18, 18), c, 1.5)


# -- animated bars and gauge ---------------------------------------------------------------------
class MeterBar(QWidget):
    """A label, a value text and a slim bar that grows to ``fraction`` (0..1) in 600 ms."""

    def __init__(self, title: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.title, self.value_text, self.color = title, "", theme.FOCUS
        self.target = 0.0
        self.anim = Anim(self)
        self.anim.track("grow", 0.0)
        self.setFixedHeight(40)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set(self, fraction: float, value_text: str, color: str = theme.FOCUS, animate: bool = True) -> None:
        self.target = max(0.0, min(1.0, float(fraction)))
        self.value_text, self.color = value_text, color
        if animate:
            self.anim.track("grow").set(0.0)
            self.anim.go("grow", self.target, GROW_MS, EASE_OUT)
        else:
            self.anim.track("grow").set(self.target)
        self.update()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        p.setFont(theme.ui_font(13))
        p.setPen(QColor(theme.TEXT_2))
        p.drawText(QRectF(0, 0, w * 0.65, 22), Qt.AlignmentFlag.AlignVCenter, self.title)
        p.setPen(QColor(theme.TEXT))
        p.drawText(QRectF(w * 0.35, 0, w * 0.65, 22),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, self.value_text)
        track = QRectF(0, 28, w, 6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.RAISED))
        p.drawRoundedRect(track, 3, 3)
        f = self.anim.value("grow")
        if f > 0.002:
            p.setBrush(QColor(self.color))
            p.drawRoundedRect(QRectF(0, 28, max(6.0, w * f), 6), 3, 3)


class Gauge(QWidget):
    """A 240° arc gauge with a counter that both run from 0 to the value in 600 ms."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.value: Optional[float] = None
        self.maximum = 100.0
        self.unit = ""
        self.color = theme.FOCUS
        self.anim = Anim(self)
        self.anim.track("grow", 0.0)
        self.setFixedSize(108, 92)

    def set(self, value: Optional[float], maximum: float, unit: str, color: str = theme.FOCUS) -> None:
        self.value, self.maximum, self.unit, self.color = value, max(1e-6, maximum), unit, color
        self.anim.track("grow").set(0.0)
        if value is not None:
            self.anim.go("grow", 1.0, GROW_MS, EASE_OUT)
        self.update()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(10, 8, 88, 88)
        pen = QPen(QColor(theme.RAISED), 7)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(r, 210 * 16, -240 * 16)
        g = self.anim.value("grow")
        if self.value is not None and g > 0:
            frac = max(0.0, min(1.0, self.value / self.maximum)) * g
            pen.setColor(QColor(self.color))
            p.setPen(pen)
            p.drawArc(r, 210 * 16, int(-240 * 16 * frac))
        p.setPen(QColor(theme.TEXT))
        p.setFont(theme.ui_font(17, QFont.Weight.Medium))
        text = "—" if self.value is None else f"{self.value * g:.0f}"
        p.drawText(QRectF(0, 30, self.width(), 26), Qt.AlignmentFlag.AlignCenter, text)
        p.setFont(theme.ui_font(11))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRectF(0, 54, self.width(), 18), Qt.AlignmentFlag.AlignCenter, self.unit)


# -- the slide-over drawer -----------------------------------------------------------------------
class _Backdrop(QWidget):
    clicked = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.alpha = 0.0

    def mousePressEvent(self, e) -> None:  # noqa: N802
        self.clicked.emit()

    def paintEvent(self, _e) -> None:  # noqa: N802
        if self.alpha <= 0.001:
            return
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(3, 5, 8, int(120 * self.alpha)))


class Drawer(QFrame):
    """A right-side panel that slides over ``host`` (360-420 px). Fill ``self.body`` (a ScrollColumn)
    and ``self.footer`` (a row); ``open_drawer``/``close_drawer`` animate it in 300 ms."""

    closed = Signal()

    def __init__(self, host: QWidget, width: int = 400, backdrop: bool = True, bottom: int = 92) -> None:
        super().__init__(host)
        self.host = host
        self.setObjectName("drawer")
        self.setStyleSheet(f"QFrame#drawer {{ background: {SURFACE}; border: 1px solid {theme.HAIRLINE}; "
                           f"border-radius: 18px; }}")
        self.drawer_w = width
        self.bottom = bottom            # room under the drawer for the floating chat button
        self.backdrop = _Backdrop(host) if backdrop else None
        if self.backdrop is not None:
            self.backdrop.clicked.connect(self.close_drawer)
            self.backdrop.hide()
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 20, 16, 20)
        box.setSpacing(16)
        top = QHBoxLayout()
        top.setSpacing(12)
        self.title_box = QVBoxLayout()
        self.title_box.setSpacing(4)
        top.addLayout(self.title_box, 1)
        self.btn_close = IconButton("close", "Close", size=QSize(30, 30))
        self.btn_close.clicked.connect(self.close_drawer)
        top.addWidget(self.btn_close, 0, Qt.AlignmentFlag.AlignTop)
        box.addLayout(top)
        self.body = ScrollColumn(spacing=18)
        self.body.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.body.body.setStyleSheet("background: transparent;")
        box.addWidget(self.body, 1)
        self.footer = QHBoxLayout()
        self.footer.setSpacing(10)
        box.addLayout(self.footer)
        self.anim = Anim(self, on_frame=self._frame)
        self.anim.track("open", 0.0)
        self.is_open = False
        self.hide()

    def open_drawer(self) -> None:
        self.is_open = True
        self._place(self.anim.value("open"))
        if self.backdrop is not None:
            self.backdrop.setGeometry(self.host.rect())
            self.backdrop.show()
            self.backdrop.raise_()
        self.show()
        self.raise_()
        self.anim.go("open", 1.0, DRAWER_MS, EASE_OUT)

    def close_drawer(self) -> None:
        if not self.is_open:
            return
        self.is_open = False
        self.anim.go("open", 0.0, DRAWER_MS, EASE_OUT)
        self.closed.emit()

    def _frame(self, _now: float) -> None:
        t = self.anim.value("open")
        self._place(t)
        if self.backdrop is not None:
            self.backdrop.alpha = t
            self.backdrop.update()
        if t <= 0.001 and not self.is_open:
            self.hide()
            if self.backdrop is not None:
                self.backdrop.hide()

    def _place(self, t: float) -> None:
        host = self.host.rect()
        w = min(self.drawer_w, max(300, host.width() - 48))
        margin = 16
        x_open = host.width() - w - margin
        x = int(x_open + (w + margin + 8) * (1.0 - t))
        self.setGeometry(x, margin, w, max(200, host.height() - margin - self.bottom))

    def relayout(self) -> None:
        """The host was resized: keep the drawer (and backdrop) where they belong."""
        if self.isVisible():
            self._place(self.anim.value("open"))
            if self.backdrop is not None:
                self.backdrop.setGeometry(self.host.rect())

    def set_title(self, *widgets: QWidget) -> None:
        while self.title_box.count():
            item = self.title_box.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        for w in widgets:
            self.title_box.addWidget(w)


def section_title(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setStyleSheet(f"color: {theme.TEXT}; font-size: 15px; font-weight: 500;")
    return lab


def card(margins: int = 20, spacing: int = 12, horizontal: bool = False) -> QFrame:
    """A glass card with the overhaul's generous padding."""
    frame = QFrame()
    frame.setProperty("role", "card")
    lay = QHBoxLayout(frame) if horizontal else QVBoxLayout(frame)
    lay.setContentsMargins(margins, margins, margins, margins)
    lay.setSpacing(spacing)
    return frame


def path_point(path: QPainterPath, t: float) -> QPointF:
    return path.pointAtPercent(max(0.0, min(1.0, t)))


def ease(t: float) -> float:
    return EASE_OUT(max(0.0, min(1.0, t)))


__all__ = ["EASE_OUT", "TierPill", "CategoryBadge", "CategoryIcon", "MeterBar", "Gauge", "Drawer", "stagger_in",
           "section_title", "card", "path_point", "ease", "math"]
