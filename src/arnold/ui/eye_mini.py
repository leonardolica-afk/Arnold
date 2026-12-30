"""A small copy of Arnold's eye (the floating chat bubble, the header logo).

It has no state of its own: every frame it asks the home stage for the eye's current pose
(``Stage.pose``: the same controller, so idle drift, glances, thinking, speaking and the
white-to-red travel match the big eye exactly) and draws it with the same renderer at a small
radius. Hidden, it does no work; at most 30 frames a second while visible, 10 when the eye only
drifts.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from . import motion
from .eye import geometry as EG
from .eye.renderer import EyeRenderer
from .tuning import T


def mini_dimensions(d: float) -> EG.Dimensions:
    """The eye's proportions at a small diameter (the stage clamps its own to 88 px and up)."""
    e = T.eye
    R = d / 2.0
    return EG.Dimensions(D=d, R=R, base_opening=e.opening * R, core_d=max(2.2, e.core_ratio * d * 1.6),
                         white_halo=e.white_halo * R, red_halo=e.red_halo * R, guide_extent=e.guide_extent * R)


class MiniEye(QWidget):
    def __init__(self, diameter: int = 36, parent: Optional[QWidget] = None, source=None) -> None:
        super().__init__(parent)
        self.diameter = diameter
        self.source = source                 # the home Stage (set later when it exists)
        self.renderer = EyeRenderer()
        self.setFixedSize(diameter, diameter)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._frame)
        self._last = 0.0

    def set_source(self, stage) -> None:
        self.source = stage
        self.update()

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        self._timer.start(33)

    def hideEvent(self, e) -> None:  # noqa: N802
        self._timer.stop()
        super().hideEvent(e)

    def _frame(self) -> None:
        if self.window().isMinimized():
            return
        now = motion.clock()
        calm = self.source is not None and hasattr(self.source, "eye") and self.source.eye.calm(now)
        if calm and now - self._last < 0.1:
            return
        self._last = now
        self.update()

    def paintEvent(self, _e) -> None:  # noqa: N802
        stage = self.source
        if stage is None or not hasattr(stage, "pose"):
            return
        pose = stage.pose(motion.clock())
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        d = float(min(self.width(), self.height())) * 0.9
        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        self.renderer.paint_eye(p, center, mini_dimensions(d), pose, self.devicePixelRatioF())
        p.end()
