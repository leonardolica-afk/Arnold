"""Page stack with a short, interruptible transition.

Switching is immediate in logic (the new page is current and receives input at once); only
the picture transitions: the outgoing page fades out over ``page_out_ms`` while the incoming
one fades in over ``page_in_ms`` travelling ``page_travel`` px upward. Both are drawn from
snapshots on a mouse-transparent overlay, so a click during the transition reaches the live
page underneath. A switch during a transition starts from what is on screen.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QStackedWidget, QWidget

from . import motion, theme
from .animated import Anim, reduced_motion
from .blit import blit, plain
from .tuning import T


class _Overlay(QWidget):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.old: Optional[QPixmap] = None
        self.new: Optional[QPixmap] = None
        self.ratio = 1.0
        self.anim = Anim(self, on_frame=self._frame)
        self.anim.track("out", 1.0)
        self.anim.track("in", 1.0)
        self.hide()

    def start(self, old: QPixmap, new: QPixmap) -> None:
        now = motion.clock()
        self.ratio = new.devicePixelRatio()
        self.old, self.new = plain(old), plain(new)
        self.anim.track("out").set(1.0)
        self.anim.track("out").go(now, 0.0, T.motion.page_out_ms / 1000.0, motion.LIGHT)
        self.anim.track("in").set(0.0)
        self.anim.track("in").go(now, 1.0, T.motion.page_in_ms / 1000.0, motion.GESTURE)
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.anim.kick()

    def _frame(self, now: float) -> None:
        if not self.anim.tracks["in"].active(now) and not self.anim.tracks["out"].active(now):
            self.old = self.new = None
            self.hide()

    def paintEvent(self, _e) -> None:  # noqa: N802
        if self.new is None:
            return
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(theme.CANVAS))
        out_a = self.anim.value("out")
        in_a = self.anim.value("in")
        if self.old is not None and out_a > 0.001:
            p.setOpacity(out_a)
            blit(p, QPointF(0, 0), self.old, self.ratio)
        p.setOpacity(in_a)
        blit(p, QPointF(0, T.motion.page_travel * (1.0 - in_a)), self.new, self.ratio)


class PageStack(QStackedWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.overlay = _Overlay(self)

    def switch_to(self, page: QWidget, animated: bool = True) -> None:
        old = self.currentWidget()
        if page is old:
            return
        snapshot = None
        if animated and not reduced_motion() and old is not None and self.isVisible():
            snapshot = self.overlay.grab() if self.overlay.isVisible() else old.grab()
        self.setCurrentWidget(page)
        if snapshot is not None:
            self.overlay.hide()
            self.overlay.start(snapshot, page.grab())

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.overlay.setGeometry(self.rect())
