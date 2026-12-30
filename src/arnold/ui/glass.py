"""Frosted glass that never lags: the blur is made from the very pixels Qt has just painted underneath.

Qt has no backdrop filter. The first version grabbed the widget behind the panel (painting it a second time) and did so
15 times a second, so the glass trailed behind a dragged canvas. But a panel that is not opaque is painted *after* what
lies under it, in the same pass and into the same image, the window's backing store. When the panel's turn comes, that
image already holds the current frame: it is copied, made small and drawn large again. Measured at 3660 x 1995 pixels:
about 3 ms, always in step, and nothing is painted twice.

Only what was just painted may be read: where a paint does not reach (a button under the pointer repaints a corner), the
image still shows the panel itself. So the panel keeps its own copy of what lies under it and refreshes the painted part;
the blur is made again when that part is more than a corner.

A glass that is always live is dear when the page under it never rests or the panel itself shows live numbers: each
small repaint then paints page, blur and panel again (89 % of a processor core over the Overview). So the glass rests:
while nobody touches the page it covers it like a solid surface, with the last blur, and looks underneath twice a second.
The hand on the mouse or the wheel makes it live again at once. The hardware panel over the Overview: 10 % instead of 55.
"""
from __future__ import annotations

import math
from typing import Optional

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QRegion, QTransform
from PySide6.QtWidgets import QApplication, QWidget

from . import motion, theme
from .blit import blit, plain

TINT = QColor(13, 18, 28, 184)
CORNER = 0.12                  # a repaint of less than this share of the panel cannot change its blur visibly
SHRINK, SOFTEN = 16, 4         # the copy at 1/16 of its size, then at 1/4: what is left is a wide, even blur


def look(widget: QWidget, p: QPainter, region: QRegion, seen: Optional[QImage]) -> Optional[QImage]:
    """``seen`` (what lies under ``widget``) with the part in ``region`` replaced by what is painted there right now;
    only inside the widget's own paint event, with its painter. None when the window's image cannot be read."""
    store = widget.backingStore()
    image = store.paintDevice() if store is not None else None
    if not isinstance(image, QImage) or image.isNull():
        return None
    target = p.paintEngine().paintDevice() if p.paintEngine() is not None else None
    if not isinstance(target, QImage) or target.cacheKey() != image.cacheKey():
        return seen                                # painted somewhere else (a screenshot): the window shows the panel
    dpr = widget.devicePixelRatioF()
    at = widget.mapTo(widget.window(), QPoint(0, 0))
    w, h = max(1, round(widget.width() * dpr)), max(1, round(widget.height() * dpr))
    if seen is None or seen.width() != w or seen.height() != h:
        seen = QImage(w, h, QImage.Format.Format_RGB32)
        seen.fill(QColor(theme.CANVAS))
    q = QPainter(seen)
    q.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
    for r in region:
        x0, y0, x1, y1 = (math.ceil(r.left() * dpr), math.ceil(r.top() * dpr),
                          math.floor((r.right() + 1) * dpr), math.floor((r.bottom() + 1) * dpr))
        if x1 > x0 and y1 > y0:
            q.drawImage(QPoint(x0, y0), image, QRect(round(at.x() * dpr) + x0, round(at.y() * dpr) + y0, x1 - x0, y1 - y0))
    q.end()
    return seen


def blur(image: QImage) -> QImage:
    """A wide blur, a quarter of the size: smooth scaling down and up is far cheaper than a filter."""
    keep, smooth = Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation
    w, h = image.width(), image.height()
    for part in (SHRINK, SHRINK // 2, SOFTEN):         # back up in two steps: in one, thin lines turn into stairs
        image = image.scaled(max(2, w // part), max(2, h // part), keep, smooth)
    return image


class Frost:
    """The glass of one panel: ``paint`` from the panel's paint event."""

    def __init__(self, radius: float = theme.R_SHEET, tint: QColor = TINT) -> None:
        self.radius, self.tint = radius, tint
        self.image: Optional[QImage] = None        # the blur, a quarter of the size
        self._seen: Optional[QImage] = None        # what lies under the panel, in device pixels
        self._plate: Optional[QImage] = None       # the finished glass on top of it, for a panel at rest
        self._pane: Optional[QBrush] = None        # the blur with its tint and sheen, still a quarter of the size

    def paint(self, widget: QWidget, p: QPainter, region: QRegion) -> None:
        if widget.testAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent) and self._seen is not None:
            if self._plate is None or self._plate.size() != self._seen.size():       # nothing was painted below: show it
                self._plate = self._seen.copy()
                self._plate.setDevicePixelRatio(widget.devicePixelRatioF())
                q = QPainter(self._plate)
                self._glass(widget, q)
                q.end()
                plain(self._plate)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            blit(p, QPointF(), self._plate, widget.devicePixelRatioF())
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            return
        fresh, self._plate = self._seen is None, None
        self._seen = look(widget, p, region, self._seen)
        painted = sum(r.width() * r.height() for r in region)
        if self._seen is not None and (fresh or self.image is None or painted > CORNER * widget.width() * widget.height()):
            self.image = blur(self._seen)
            self._pane = self._tinted(self.image)
        self._glass(widget, p)

    def _tinted(self, blurred: QImage) -> QBrush:
        """Tint and sheen on the small picture: a sixteenth of the points, and the panel is then filled once, not four times."""
        pane = blurred.convertToFormat(QImage.Format.Format_RGB32)
        w, h = pane.width(), pane.height()
        q = QPainter(pane)
        q.fillRect(pane.rect(), self.tint)
        sheen = QLinearGradient(QPointF(0, 0), QPointF(0, h))
        sheen.setColorAt(0.0, QColor(255, 255, 255, 12))
        sheen.setColorAt(0.35, QColor(255, 255, 255, 0))
        q.fillRect(QRect(0, 0, w, h), sheen)
        q.end()
        return QBrush(pane)

    def _glass(self, widget: QWidget, p: QPainter) -> None:
        r = QRectF(widget.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, self.radius, self.radius)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self._pane is None:
            p.fillPath(path, QColor(theme.CANVAS))
            p.fillPath(path, self.tint)
        else:
            size = self._pane.textureImage().size()
            self._pane.setTransform(QTransform.fromScale(widget.width() / size.width(), widget.height() / size.height()))
            p.fillPath(path, self._pane)
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)


class Rest(QObject):
    """Lets a frosted panel rest while nobody moves what lies under it, and wakes it when somebody does."""

    LINGER_S, LOOK_MS = 0.6, 500
    TOUCH = frozenset({QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.Wheel,
                       QEvent.Type.KeyPress, QEvent.Type.Resize})

    def __init__(self, panel: QWidget) -> None:
        super().__init__(panel)
        self.panel = panel
        self._until = 0.0                          # the glass is live at least until then
        self._held = False                         # a mouse button is down outside the panel
        self._watching = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.look)

    @property
    def resting(self) -> bool:
        return self.panel.testAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    def start(self) -> None:
        if not self._watching:
            self._watching = True
            QApplication.instance().installEventFilter(self)
        self.wake()

    def stop(self) -> None:
        if self._watching:
            self._watching = False
            QApplication.instance().removeEventFilter(self)
        self._timer.stop()
        self._held = False
        self._solid(False)

    def wake(self, seconds: float = LINGER_S) -> None:
        """Live from the next frame on, for a moment."""
        self._until = max(self._until, motion.clock() + seconds)
        if self.resting:
            self._solid(False)
            self.panel.update()
        self._timer.start(120)

    def look(self) -> None:
        """At rest: one live frame, then solid again."""
        if self._held or motion.clock() < self._until:
            return
        if self.resting:
            self._solid(False)
            self.panel.repaint()
        self._solid(True)
        if self._timer.interval() != self.LOOK_MS:
            self._timer.start(self.LOOK_MS)

    def _solid(self, on: bool) -> None:
        if on != self.resting:
            self.panel.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, on)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        kind = event.type()
        if kind in self.TOUCH and isinstance(obj, QWidget) and obj.window() is self.panel.window() and \
                obj is not self.panel and not self.panel.isAncestorOf(obj):
            if kind == QEvent.Type.MouseButtonPress:
                self._held = True
            elif kind == QEvent.Type.MouseButtonRelease:
                self._held = False
            self.wake()
        return False
