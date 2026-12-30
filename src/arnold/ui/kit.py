"""Shared pieces of the Overview and Models screens: slide-over drawer, compatibility pill, category
badge, animated bars and gauge, and the staggered entrance of lists.

Motion follows one standard (ARNOLD_UI.md, "motion" in the 2026-12 overhaul brief):

* lists: each row fades in and rises 8 px over 320 ms, 45 ms after the previous one;
* drawers: slide in/out over 300 ms with the backdrop fading;
* bars, gauges and counters: grow from 0 to their value over 600 ms when first shown;

all on the curve ``cubic-bezier(0.22, 1, 0.36, 1)`` and shortened under reduced motion.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QFrame, QGraphicsEffect, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout,
                               QWidget)

from . import icons, motion, theme
from .animated import Anim, driver, ms, reduced_motion
from .chrome import IconButton
from .glass import Frost, Rest
from .tuning import T
from .widgets import ScrollColumn, as_text, flow, text_label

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
    """The compatibility verdict: a coloured dot and its word."""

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
        return QSize(self.fontMetrics().horizontalAdvance(self.text) + 16, 20)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.color))
        p.drawEllipse(QPointF(4, r.center().y()), 3, 3)
        p.setPen(QColor(theme.TEXT_2))
        p.drawText(QRectF(14, 0, r.width() - 14, r.height()), Qt.AlignmentFlag.AlignVCenter, self.text)


class CategoryBadge(QWidget):
    """A functional category: its icon in its colour and the name."""

    ICONS = {"conversational": "chat", "image": "image", "multimodal": "cube", "coder": "code",
             "agentic": "cursor", "voice": "wave", "decision": "chip"}

    def __init__(self, cat: str, label: str, color: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.cat, self.text, self.color = cat, label, color
        self.setFont(theme.ui_font(12))
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.fontMetrics().horizontalAdvance(self.text) + 26, 20)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        icons.paint(p, self.ICONS.get(self.cat, "chat"), QRectF(0, 2, 16, 16), QColor(self.color), 1.4)
        p.setPen(QColor(theme.TEXT_2))
        p.drawText(QRectF(22, 0, r.width() - 22, r.height()), Qt.AlignmentFlag.AlignVCenter, self.text)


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
        p.drawRoundedRect(QRectF(0, 0, 32, 32), theme.R_CONTROL, theme.R_CONTROL)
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

    def __init__(self, parent: Optional[QWidget] = None, size: int = 108) -> None:
        super().__init__(parent)
        self.value: Optional[float] = None
        self.maximum = 100.0
        self.unit = ""
        self.color = theme.FOCUS
        self.side = size
        self.anim = Anim(self)
        self.anim.track("grow", 0.0)
        self.setFixedSize(size, int(size * 0.88))

    def set(self, value: Optional[float], maximum: float, unit: str, color: str = theme.FOCUS) -> None:
        self.value, self.maximum, self.unit, self.color = value, max(1e-6, maximum), unit, color
        self.anim.track("grow").set(0.0)
        if value is not None:
            self.anim.go("grow", 1.0, GROW_MS, EASE_OUT)
        self.update()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        k = self.side / 108.0
        r = QRectF(10 * k, 8 * k, 88 * k, 88 * k)
        pen = QPen(QColor(theme.RAISED), 7 * k)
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
        p.setFont(theme.ui_font(int(17 * k), QFont.Weight.Medium))
        text = "—" if self.value is None else f"{self.value * g:.0f}"
        p.drawText(QRectF(0, 30 * k, self.width(), 26 * k), Qt.AlignmentFlag.AlignCenter, text)
        p.setFont(theme.ui_font(max(11, int(11 * k * 0.9))))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRectF(0, 54 * k, self.width(), 18 * k), Qt.AlignmentFlag.AlignCenter, self.unit)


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
                           f"border-radius: {theme.R_SHEET}px; }}")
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
                item.widget().hide()
                item.widget().deleteLater()
        for w in widgets:
            self.title_box.addWidget(w)


class EdgeTab(QAbstractButton):
    """The tab at an edge of the window: slim at rest, wider under the pointer, attached to the panel it opens."""

    SLIM, WIDE, TALL = 16, 26, 88

    def __init__(self, parent: QWidget, icon: str, name: str, keys: str, left: bool = False) -> None:
        super().__init__(parent)
        self.icon, self.left, self.live = icon, left, False
        self.setFixedSize(self.WIDE, self.TALL)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setToolTip(f"{name} ({keys})")
        self.setAccessibleName(name)
        self.anim = Anim(self)
        self.anim.track("hover", 0.0)
        self.toggled.connect(lambda _on: self.update())

    def set_live(self, on: bool) -> None:
        """A light on the tab: something is going on in the panel."""
        if on != self.live:
            self.live = on
            self.update()

    def enterEvent(self, e) -> None:  # noqa: N802
        self.anim.go("hover", 1.0, 180, motion.RELEASE)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: N802
        self.anim.go("hover", 0.0, 260, motion.RELEASE)
        super().leaveEvent(e)

    def hitButton(self, pos) -> bool:  # noqa: N802
        inward = pos.x() if self.left else self.WIDE - pos.x()
        return inward <= self.SLIM + 4 or self.anim.value("hover") > 0.5

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        hover = max(self.anim.value("hover"), 1.0 if self.hasFocus() else 0.0)
        wide = self.SLIM + (self.WIDE - self.SLIM) * hover
        shape = QPainterPath()                             # (its far side lies outside the window)
        shape.addRoundedRect(QRectF(-12.5 if self.left else self.WIDE - wide + 0.5, 0.5, wide + 12, self.TALL - 1.0),
                             theme.R_CONTROL, theme.R_CONTROL)
        fill = QColor("#16202A")
        fill.setAlphaF(0.78 + 0.14 * hover)
        p.fillPath(shape, fill)
        edge = QColor(theme.FOCUS if self.hasFocus() else "#FFFFFF")
        edge.setAlphaF(0.75 if self.hasFocus() else 0.13 + 0.12 * hover)
        p.setPen(QPen(edge, 1))
        p.drawPath(shape)
        ink = QColor(theme.FOCUS if self.isChecked() or self.live else theme.TEXT_2)
        ink.setAlphaF(0.72 + 0.28 * hover)
        side, middle = 12 + 4 * hover, wide / 2 - 0.5
        cx = middle if self.left else self.WIDE - middle
        icons.paint(p, self.icon, QRectF(cx - side / 2, self.TALL / 2 - side / 2, side, side), ink, 1.5)
        if self.live:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.CONNECTED))
            p.drawEllipse(QPointF(cx, self.TALL / 2 - 20), 2.4, 2.4)


class FrostedDrawer(Drawer):
    """A Drawer of frosted glass: what lies behind it shows through, blurred and tinted (``glass.Frost``). It is made
    from the frame just painted underneath, so it moves with a dragged canvas instead of behind it, and it rests while
    nothing moves (``glass.Rest``)."""

    rest = None

    def __init__(self, host: QWidget, width: int = 400, **kwargs) -> None:
        super().__init__(host, width=width, **kwargs)
        self.frost = Frost()
        self.rest = Rest(self)
        self.setStyleSheet("QFrame#drawer { background: transparent; border: none; } "
                           "QFrame#drawer QFrame[role=\"card\"] { background: rgba(255, 255, 255, 0.035); "
                           "border: 1px solid rgba(255, 255, 255, 0.07); border-radius: 12px; }")

    def _place(self, t: float) -> None:
        if self.rest is not None and self.isVisible():
            self.rest.wake()                       # it slides over the page: live glass
        super()._place(t)

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        if self.rest is not None:
            self.rest.start()

    def hideEvent(self, e) -> None:  # noqa: N802
        super().hideEvent(e)
        if self.rest is not None:
            self.rest.stop()

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        self.frost.paint(self, p, e.region())
        p.end()


def section_title(text: str) -> QLabel:
    lab = text_label(text)
    lab.setStyleSheet(f"color: {theme.TEXT}; font-size: 15px; font-weight: 600;")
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


# -- filters: popover and chips (Models → My models and Discover) -----------------------------------
FILTER_GROUPS = [("cat", "Model type"), ("tier", "On this computer"), ("state", "Availability")]
# Discover adds a "Chat models only" option (on by default): models that cannot chat are hidden unless
# their type (Image Generation, Voice Engine, System 1) is picked on purpose.
DISCOVER_GROUPS = FILTER_GROUPS + [("opt", "Show")]


def filter_options() -> dict:
    """{group: [(value, label, colour)]} from the shared categories and tiers."""
    from ..models import fit

    return {"cat": [(k, text, color) for k, (text, color) in fit.CATEGORIES.items()],
            "tier": [(k, fit.TIERS[k][0], fit.TIERS[k][1]) for k in fit.TIER_ORDER[:-1]],
            "state": [("installed", "Installed", theme.FOCUS), ("available", "Not installed", theme.MUTED)],
            "opt": [("chat", "Chat models only", theme.ACCENT)]}


class _Check(QWidget):
    """One checkbox row: box, coloured icon (category) or dot (tier), text."""

    toggled = Signal(bool)

    def __init__(self, group: str, value: str, text: str, color: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.group, self.value, self.text, self.color = group, value, text, color
        self.checked = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(32)
        self.setMinimumWidth(220)

    def set_checked(self, on: bool) -> None:
        self.checked = bool(on)
        self.update()

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self.set_checked(not self.checked)
            self.toggled.emit(self.checked)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(2, 8, 16, 16)
        if self.checked:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.GLOW))
            p.drawRoundedRect(box, 4, 4)
            pen = QPen(QColor("#04111A"), 2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawPolyline([QPointF(6, 16), QPointF(9, 19), QPointF(14.5, 12.5)])
        else:
            p.setPen(QPen(QColor(theme.HAIRLINE), 1.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(box, 4, 4)
        p.setFont(theme.ui_font(13))
        x = 30
        if self.group == "cat":
            icons.paint(p, CategoryBadge.ICONS.get(self.value, "chat"), QRectF(x, 8, 16, 16), QColor(self.color), 1.5)
            p.setPen(QColor(theme.TEXT_2))
            p.drawText(QRectF(x + 24, 0, self.width() - x - 24, 32), Qt.AlignmentFlag.AlignVCenter, self.text)
        elif self.group == "tier":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(self.color))
            p.drawEllipse(QPointF(x + 8, 16), 3.5, 3.5)
            p.setPen(QColor(theme.TEXT_2))
            p.drawText(QRectF(x + 24, 0, self.width() - x - 24, 32), Qt.AlignmentFlag.AlignVCenter, self.text)
        else:
            p.setPen(QColor(theme.TEXT_2))
            p.drawText(QRectF(x, 0, self.width() - x, 32), Qt.AlignmentFlag.AlignVCenter, self.text)


class FilterPopover(QFrame):
    """The Filter popover: a "Filters" header with Reset all, three sections of checkboxes and
    Apply Filters / Cancel. Nothing changes until Apply (Cancel keeps the filters as they were)."""

    applied = Signal(dict)

    def __init__(self, parent: Optional[QWidget] = None, groups: Optional[list] = None) -> None:
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.groups = list(groups or FILTER_GROUPS)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setObjectName("filterPop")
        self.setStyleSheet(f"QFrame#filterPopInner {{ background: #121821; border: 1px solid {theme.HAIRLINE}; "
                           f"border-radius: {theme.R_CARD}px; }}")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        inner = QFrame()
        inner.setObjectName("filterPopInner")
        outer.addWidget(inner)
        box = QVBoxLayout(inner)
        box.setContentsMargins(20, 16, 20, 16)
        box.setSpacing(6)
        head = QHBoxLayout()
        title = text_label("Filters")
        title.setStyleSheet(f"color: {theme.TEXT}; font-size: 15px; font-weight: 600;")
        head.addWidget(title)
        head.addStretch(1)
        reset = QPushButton("Reset all")
        reset.setProperty("variant", "link")
        reset.setCursor(Qt.CursorShape.PointingHandCursor)
        reset.clicked.connect(lambda: self._set({g: set() for g, _ in self.groups}))
        head.addWidget(reset)
        box.addLayout(head)
        self.checks: list[_Check] = []
        for group, heading in self.groups:
            line = QFrame()
            line.setFixedHeight(1)
            line.setStyleSheet(f"background: {theme.HAIRLINE_SOFT};")
            box.addSpacing(4)
            box.addWidget(line)
            box.addSpacing(6)
            h = text_label(heading)
            h.setStyleSheet(f"color: {theme.MUTED}; font-size: {theme.SMALL}px;")
            box.addWidget(h)
            for value, text, color in filter_options()[group]:
                c = _Check(group, value, text, color)
                self.checks.append(c)
                box.addWidget(c)
        box.addSpacing(10)
        foot = QHBoxLayout()
        foot.setSpacing(10)
        ok = QPushButton("Apply Filters")
        ok.setProperty("variant", "primary")
        ok.setCursor(Qt.CursorShape.PointingHandCursor)
        ok.clicked.connect(self._apply)
        cancel = QPushButton("Cancel")
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.clicked.connect(self.close)
        foot.addWidget(ok)
        foot.addWidget(cancel)
        foot.addStretch(1)
        box.addLayout(foot)

    def _set(self, filters: dict) -> None:
        for c in self.checks:
            c.set_checked(c.value in filters.get(c.group, set()))

    def current(self) -> dict:
        out = {g: set() for g, _ in self.groups}
        for c in self.checks:
            if c.checked:
                out[c.group].add(c.value)
        return out

    def _apply(self) -> None:
        self.applied.emit(self.current())
        self.close()

    def open_at(self, anchor: QWidget, filters: dict) -> None:
        self._set(filters)
        self.adjustSize()
        pos = anchor.mapToGlobal(QPoint(anchor.width() - self.width(), anchor.height() + 6))
        screen = anchor.screen().availableGeometry() if anchor.screen() else None
        if screen is not None:
            pos.setX(max(screen.left() + 8, min(pos.x(), screen.right() - self.width() - 8)))
            if pos.y() + self.height() > screen.bottom() - 8:
                pos.setY(anchor.mapToGlobal(QPoint(0, 0)).y() - self.height() - 6)
        self.move(pos)
        self.show()


class FilterChips(QWidget):
    """The active filters as removable chips ("Conversational ×") and a Reset all link."""

    removed = Signal(str, str)        # group, value
    reset = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.box = flow()
        self.setLayout(self.box)

    def set_filters(self, filters: dict) -> None:
        while self.box.count():
            item = self.box.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()
                item.widget().deleteLater()
        labels = {g: {v: (t, c) for v, t, c in opts} for g, opts in filter_options().items()}
        n = 0
        for group, _ in DISCOVER_GROUPS:
            for value in sorted(filters.get(group, ())):
                text, color = labels[group].get(value, (value, theme.MUTED))
                chip = QPushButton(f"  {text}   ×")
                chip.setCursor(Qt.CursorShape.PointingHandCursor)
                chip.setToolTip(as_text(f"Remove the filter “{text}”"))
                chip.setIcon(_dot_icon(color))
                chip.setStyleSheet(f"QPushButton {{ background: {theme.RAISED}; border: 1px solid {theme.HAIRLINE}; "
                                   f"border-radius: 13px; padding: 4px 12px; color: {theme.TEXT_2}; font-size: 12px; }} "
                                   f"QPushButton:hover {{ border-color: {theme.SELECTED_EDGE}; color: {theme.TEXT}; }}")
                chip.clicked.connect(lambda _c=False, g=group, v=value: self.removed.emit(g, v))
                self.box.addWidget(chip)
                n += 1
        if n:
            reset = QPushButton("Reset all")
            reset.setProperty("variant", "link")
            reset.setCursor(Qt.CursorShape.PointingHandCursor)
            reset.clicked.connect(self.reset.emit)
            self.box.addWidget(reset)
        self.setVisible(bool(n))


def _dot_icon(color: str):
    from PySide6.QtGui import QIcon, QPixmap

    pm = QPixmap(10, 10)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(QRectF(1, 1, 8, 8))
    p.end()
    return QIcon(pm)


def matches(view: dict, filters: dict) -> bool:
    """Does a model view (``model_view``) pass the filters? Empty groups pass everything."""
    if filters.get("cat") and view["cat"] not in filters["cat"]:
        return False
    if filters.get("tier") and view["verdict"]["tier"] not in filters["tier"]:
        return False
    state = "installed" if view["installed"] else "available"
    if filters.get("state") and state not in filters["state"]:
        return False
    if "chat" in filters.get("opt", ()) and not view.get("chat", True):
        return view["cat"] in filters.get("cat", ())   # a non-chat type the user picked on purpose
    return True


# -- the "Recommended for this PC" banner and segmented tabs ----------------------------------------
class RecBanner(QFrame):
    """A slim card: "Recommended for this PC", why, and "More info →"."""

    clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(68)
        self.anim = Anim(self)
        self.anim.track("hover")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(56, 12, 16, 12)
        lay.setSpacing(16)
        texts = QVBoxLayout()
        texts.setSpacing(3)
        texts.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.title = text_label("Recommended for this PC")
        self.title.setStyleSheet(f"color: {theme.TEXT}; font-size: 15px; font-weight: 600; background: transparent;")
        self.sub = text_label("")
        self.sub.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px; background: transparent;")
        texts.addWidget(self.title)
        texts.addWidget(self.sub)
        lay.addLayout(texts, 1)
        self.more = QPushButton("More info  →")
        self.more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more.clicked.connect(self.clicked.emit)
        lay.addWidget(self.more, 0, Qt.AlignmentFlag.AlignVCenter)
        for w in (self.title, self.sub):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()

    def enterEvent(self, event) -> None:  # noqa: N802
        self.anim.go("hover", 1.0, T.motion.hover_ms, EASE_OUT)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.anim.go("hover", 0.0, T.motion.hover_ms, EASE_OUT)
        super().leaveEvent(event)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        hover = self.anim.value("hover")
        p.setBrush(QColor(theme.SELECTED if hover > 0.99 else theme.PANEL))
        p.setPen(QPen(QColor(theme.HAIRLINE_SOFT), 1))
        p.drawRoundedRect(r, theme.R_CARD, theme.R_CARD)
        if 0.0 < hover <= 0.99:
            p.setOpacity(hover)
            p.setBrush(QColor(theme.SELECTED))
            p.drawRoundedRect(r, theme.R_CARD, theme.R_CARD)
            p.setOpacity(1.0)
        icons.paint(p, "spark", QRectF(20, r.center().y() - 10, 20, 20), QColor(theme.FOCUS), 1.5)


class Segmented(QWidget):
    """A row of pill tabs with icons ("All Picks", "Conversational"…); one is current."""

    changed = Signal(str)

    def __init__(self, items: list, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        lay = flow(spacing=4)                        # a second line rather than words cut in half
        self.setLayout(lay)
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.buttons: dict[str, QPushButton] = {}
        for key, text, icon_name, color in items:
            b = QPushButton(f"  {text}")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setIcon(icons.icon(icon_name, color, 16))
            b.setStyleSheet(f"QPushButton {{ background: transparent; border: 1px solid transparent; "
                            f"border-radius: {theme.R_CONTROL}px; padding: 6px 12px; color: {theme.TEXT_2}; }} "
                            f"QPushButton:hover {{ background: {theme.RAISED}; color: {theme.TEXT}; }} "
                            f"QPushButton:checked {{ background: {theme.SELECTED}; color: {theme.TEXT}; }}")
            b.clicked.connect(lambda _c=False, k=key: self.select(k))
            lay.addWidget(b)
            self.buttons[key] = b
        self.current = items[0][0] if items else ""
        if items:
            self.buttons[self.current].setChecked(True)

    def select(self, key: str) -> None:
        self.current = key
        for k, b in self.buttons.items():
            b.setChecked(k == key)
        self.changed.emit(key)
