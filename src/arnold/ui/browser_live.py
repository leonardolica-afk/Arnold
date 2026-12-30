"""The live view: the automation browser inside Arnold's window.

The browser worker sends about one frame a second while the view is open (``Page.captureScreenshot``
of the viewport, plus the boxes of the page's links and of the element the current step acts on).
This widget paints the frame scaled to fit, the links as faint cyan outlines and the step's target
as a bright outline with a label ("Clicking: Sign in"), in Arnold's palette. It only shows: mouse
and keyboard never reach the page, so the task runs on its own whatever the user does here.
"""
from __future__ import annotations

import base64
import time
from typing import Optional

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from . import theme

ACTION_WORDS = {"click": "Clicking", "type": "Typing into", "select": "Choosing in", "press_enter": "Submitting",
                "scroll_down": "Scrolling", "scroll_up": "Scrolling", "navigate": "Opening", "go_back": "Going back",
                "wait": "Waiting"}
MAX_FRAME_BYTES = 6_000_000


def decode_frame(event: dict) -> Optional[QImage]:
    data = event.get("jpeg") or ""
    if not isinstance(data, str) or not data or len(data) > MAX_FRAME_BYTES:
        return None
    try:
        raw = base64.b64decode(data, validate=True)
    except (ValueError, TypeError):
        return None
    img = QImage.fromData(raw, "JPG")
    return None if img.isNull() else img


def tag_rect(rect: QRectF, width: float, bounds: QRectF) -> QRectF:
    """Where the "Clicking: ..." label of the agent's target goes: just above the element (below it when
    there is no room), moved and narrowed so it stays inside the view."""
    width = min(width, bounds.width() - 12)
    tag = QRectF(rect.x() - 3, rect.y() - 28, width, 22)
    if tag.y() < bounds.top() + 4:
        tag.moveTop(rect.bottom() + 6)
    tag.moveLeft(max(bounds.left() + 6, min(tag.left(), bounds.right() - 6 - width)))
    return tag


class LiveView(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(320, 220)
        self.image: Optional[QImage] = None
        self.css = (0.0, 0.0)
        self.boxes: list[dict] = []
        self.focus: dict = {}
        self.url = ""
        self.message = "The live view appears here while the browser runs."
        self._t_frame = 0.0
        self._pulse = QTimer(self)
        self._pulse.setInterval(50)
        self._pulse.timeout.connect(self.update)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)

    def set_message(self, text: str) -> None:
        self.message = text
        self.update()

    def set_frame(self, event: dict) -> bool:
        img = decode_frame(event)
        if img is None:
            return False
        self.image = img
        w, h = float(event.get("width") or 0), float(event.get("height") or 0)
        self.css = (w or img.width(), h or img.height())
        self.boxes = [b for b in (event.get("boxes") or []) if isinstance(b, dict)][:80]
        self.focus = event.get("focus") if isinstance(event.get("focus"), dict) else {}
        self._t_frame = time.monotonic()
        if any(b.get("kind") == "target" for b in self.boxes):
            if not self._pulse.isActive():
                self._pulse.start()
        else:
            self._pulse.stop()
        self.update()
        return True

    def clear(self) -> None:
        self.image = None
        self.boxes = []
        self._pulse.stop()
        self.update()

    def hideEvent(self, e) -> None:  # noqa: N802
        self._pulse.stop()
        super().hideEvent(e)

    # -- painting --------------------------------------------------------------------------------
    def _target_rect(self) -> QRectF:
        if self.image is None:
            return QRectF()
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        iw, ih = self.image.width(), self.image.height()
        scale = min(r.width() / iw, r.height() / ih)
        w, h = iw * scale, ih * scale
        return QRectF(r.x() + (r.width() - w) / 2, r.y() + (r.height() - h) / 2, w, h)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        frame = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        clip = QPainterPath()
        clip.addRoundedRect(frame, theme.R_CARD, theme.R_CARD)
        p.fillPath(clip, QColor(theme.CANVAS))
        if self.image is None:
            p.setPen(QColor(theme.MUTED))
            p.setFont(theme.ui_font(13))
            p.drawText(self.rect().adjusted(24, 0, -24, 0), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                       self.message)
        else:
            p.save()
            p.setClipPath(clip)
            target = self._target_rect()
            p.drawImage(target, self.image)
            sx = target.width() / max(1.0, self.css[0])
            sy = target.height() / max(1.0, self.css[1])
            now = time.monotonic()
            for b in self.boxes:
                try:
                    rect = QRectF(target.x() + float(b["x"]) * sx, target.y() + float(b["y"]) * sy,
                                  float(b["w"]) * sx, float(b["h"]) * sy)
                except (KeyError, TypeError, ValueError):
                    continue
                if b.get("kind") == "target":
                    self._paint_target(p, rect, b, now)
                else:
                    c = QColor(theme.CONNECTED)
                    c.setAlphaF(0.55)
                    p.setPen(QPen(c, 1.2))
                    fill = QColor(theme.CONNECTED)
                    fill.setAlphaF(0.07)
                    p.setBrush(fill)
                    p.drawRoundedRect(rect.adjusted(-2, -1, 2, 1), 4, 4)
            p.restore()
        p.setPen(QPen(QColor(theme.HAIRLINE), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(frame, theme.R_CARD, theme.R_CARD)

    def _paint_target(self, p: QPainter, rect: QRectF, box: dict, now: float) -> None:
        pulse = 0.5 + 0.5 * abs(((now * 1.6) % 2.0) - 1.0)
        accent = QColor("#F2A65A")                      # the one warm mark on a page of cool links
        glow = QColor(accent)
        glow.setAlphaF(0.18 + 0.18 * pulse)
        p.setPen(QPen(glow, 7))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect.adjusted(-4, -3, 4, 3), 6, 6)
        p.setPen(QPen(accent, 2))
        fill = QColor(accent)
        fill.setAlphaF(0.12)
        p.setBrush(fill)
        p.drawRoundedRect(rect.adjusted(-3, -2, 3, 2), 6, 6)
        word = ACTION_WORDS.get(str(box.get("action") or self.focus.get("type") or ""), "Acting on")
        text = f"{word}: {box.get('label') or 'this element'}"[:70]
        p.setFont(theme.ui_font(12, QFont.Weight.Medium))
        fm = p.fontMetrics()
        tag = tag_rect(rect, fm.horizontalAdvance(text) + 18, QRectF(self.rect()))
        text = fm.elidedText(text, Qt.TextElideMode.ElideRight, int(tag.width()) - 14)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(17, 22, 32, 235))
        p.drawRoundedRect(tag, theme.R_MARK, theme.R_MARK)
        p.setPen(QPen(accent, 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(tag, theme.R_MARK, theme.R_MARK)
        p.setPen(QColor(theme.TEXT))
        p.drawText(tag, Qt.AlignmentFlag.AlignCenter, text)
