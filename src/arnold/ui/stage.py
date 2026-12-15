"""The stage: Arnold's eye, the diagram host and the lower-right light, in one widget.

Geometry comes from this widget's own rectangle, which the layout host sizes from the
single chat-width track, so the eye recentres continuously while chat opens or the divider
is dragged (no second animation). One reversible progress value ``p`` (0 = eye, 1 = graphic)
drives every channel of the handoff (ARNOLD_UI.md section 10):

    shell & guides  1 - s(0.00, 0.50, p)      eye point   1 - s(0.00, 0.38, p)
    graphic           s(0.20, 1.00, p)         corner point  s(0.40, 0.88, p)

so there is never a second light: the centre point is gone before the corner point appears.
Activity (red, white, voice level) is the same for both anchors; only the eye glances and
contracts.
"""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from . import graphic as G
from . import motion, theme
from .animated import driver, reduced_motion
from .chrome import IconButton
from .eye import geometry as EG
from .eye.choreography import EyeController
from .eye.renderer import EyeRenderer
from .motion import GESTURE, LIGHT, GestureTrack, smoothstep
from .tuning import T


class Stage(QWidget):
    graphic_closed = Signal()
    graphic_failed = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None, seed: Optional[int] = None) -> None:
        super().__init__(parent)
        self.setObjectName("stage")
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setMinimumSize(120, 120)
        self.setAccessibleName("Arnold")
        self.eye = EyeController(seed=seed, reduced_motion=reduced_motion())
        self.renderer = EyeRenderer()
        self.p = GestureTrack(0.0)
        self.reveal = GestureTrack(0.0)
        self.xfade = GestureTrack(1.0)
        self.graphic: Optional[G.GraphicView] = None
        self._outgoing: Optional[G.GraphicView] = None
        self._revision = 0
        self._token: Optional[int] = None
        self._last_full = True
        self._drag: Optional[QPointF] = None
        self.paint_times: list = []
        self._wake = QTimer(self)
        self._wake.setSingleShot(True)
        self._wake.timeout.connect(self.kick)
        self.close_btn = IconButton("close", "Close diagram (Esc)", size=QSize(34, 34), parent=self)
        self.close_btn.clicked.connect(self.close_graphic)
        self.fit_btn = IconButton("fit", "Fit diagram (double-click)", size=QSize(34, 34), parent=self)
        self.fit_btn.clicked.connect(self.fit_graphic)
        for b in (self.close_btn, self.fit_btn):
            b.hide()
        self.on_activity: Optional[Callable[[str], None]] = None

    # -- geometry ---------------------------------------------------------------------------
    def dims(self) -> EG.Dimensions:
        return EG.dimensions(self.width(), self.height(), T.eye)

    def center(self) -> QPointF:
        return QPointF(self.width() / 2.0, self.height() / 2.0)     # exact float centre (half-open rect)

    def corner(self) -> QPointF:
        inset = T.graphic.corner_inset
        return QPointF(self.width() - inset, self.height() - inset)

    def graphic_target(self) -> QRectF:
        inset = T.layout.graphic_inset
        return QRectF(inset, 64, max(10.0, self.width() - 2 * inset), max(10.0, self.height() - 64 - 60))

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self.graphic is not None:
            self.graphic.resize(self.graphic_target())
        if self._outgoing is not None:
            self._outgoing.resize(self.graphic_target())
        self.close_btn.move(self.width() - 34 - 18, 18)
        self.fit_btn.move(self.width() - 2 * 34 - 24, 18)
        self._last_full = True

    # -- frame scheduling --------------------------------------------------------------------
    def kick(self) -> None:
        if self._token is None:
            self._token = driver().register(self._tick)
        driver().wake()

    def _tick(self, now: float) -> bool:
        busy = (self.eye.animating(now) or self.p.active(now) or self.reveal.active(now)
                or self.xfade.active(now))
        if self.xfade.active(now) is False and self._outgoing is not None and self.xfade.value(now) >= 1.0:
            self._outgoing = None
        if self.isVisible():
            self.update(self._dirty_rect(now))
        if not busy:
            self.p.settle(now)
            self._token = None
            nxt = self.eye.next_wakeup()
            if nxt is not None:      # a scheduled decision while nothing moves: a cancellable one-shot
                self._wake.start(max(1, int((nxt - now) * 1000)))
        return busy

    def _dirty_rect(self, now: float) -> QRect:
        p = self.p.value(now)
        if self._last_full or self.p.active(now) or self.reveal.active(now) or self.xfade.active(now) or (
                0.0 < p < 1.0):
            self._last_full = False
            return self.rect()
        if p >= 1.0:
            c = self.corner()
            r = T.graphic.corner_halo * 2 + 8
            return QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r).toAlignedRect()
        return self.renderer.eye_rect(self.center(), self.dims()).toAlignedRect().intersected(self.rect())

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._last_full = True
        self.kick()

    def tuning_changed(self) -> None:
        self.renderer.invalidate()
        self._last_full = True
        self.kick()

    # -- graphics ------------------------------------------------------------------------------
    @property
    def graphic_visible(self) -> bool:
        return self.graphic is not None and self.p.target > 0.5

    def show_diagram(self, spec, message_id: str = "") -> bool:
        """Show a diagram (a parsed Diagram or an untrusted dict). A failure keeps the stage intact."""
        try:
            diagram = spec if isinstance(spec, G.Diagram) else G.parse(spec)
        except G.DiagramError as exc:
            self.graphic_failed.emit(str(exc))
            return False
        self._revision += 1
        diagram.revision = self._revision
        diagram.message_id = message_id
        view = G.GraphicView(diagram)          # measured layout: renderable before it is shown
        view.fit(self.graphic_target())
        now = motion.clock()
        if self.graphic is not None and self.p.target > 0.5:
            self._outgoing = self.graphic      # graphic-to-graphic: crossfade, corner light continuous
            self.xfade.set(0.0)
            self.xfade.go(now, 1.0, self._ms(T.graphic.handoff_ms), LIGHT)
        self.graphic = view
        self.reveal.set(0.0)
        self.reveal.go(now, 1.0, self._ms(T.graphic.reveal_ms + T.graphic.stagger_ms), LIGHT)
        self.p.go(now, 1.0, self._ms(T.graphic.handoff_ms), GESTURE)
        self.eye.on_stop_glances()
        for b in (self.close_btn, self.fit_btn):
            b.show()
            b.raise_()
        self.setAccessibleDescription(G.describe(diagram))
        self._last_full = True
        self.kick()
        return True

    def close_graphic(self) -> None:
        if self.graphic is None or self.p.target < 0.5:
            return
        self.p.go(motion.clock(), 0.0, self._ms(T.graphic.handoff_ms), GESTURE)   # from the current value
        for b in (self.close_btn, self.fit_btn):
            b.hide()
        self.setAccessibleDescription("")
        self._last_full = True
        self.kick()
        self.graphic_closed.emit()

    def fit_graphic(self) -> None:
        if self.graphic is not None:
            self.graphic.fit(self.graphic_target())
            self._last_full = True
            self.update()

    def _ms(self, value: float) -> float:
        return min(value, 120.0) / 1000.0 if reduced_motion() else value / 1000.0

    # -- input on a diagram ----------------------------------------------------------------------
    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape and self.graphic_visible:
            self.close_graphic()
            return
        super().keyPressEvent(event)

    def wheelEvent(self, event) -> None:  # noqa: N802
        if self.graphic_visible:
            self.graphic.zoom(1.0015 ** event.angleDelta().y(), event.position())
            self.update()
            return
        super().wheelEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self.graphic_visible and event.button() == Qt.MouseButton.LeftButton:
            self._drag = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag is not None and self.graphic_visible:
            self.graphic.pan(event.position() - self._drag)
            self._drag = event.position()
            self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag = None
        self.unsetCursor()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if self.graphic_visible:
            self.fit_graphic()
            return
        super().mouseDoubleClickEvent(event)

    # -- painting -------------------------------------------------------------------------------
    def channels(self, now: float) -> dict:
        p = self.p.value(now)
        return {"p": p, "shell": 1.0 - smoothstep(0.0, 0.50, p), "eye_point": 1.0 - smoothstep(0.0, 0.38, p),
                "graphic": smoothstep(0.20, 1.00, p), "corner": smoothstep(0.40, 0.88, p)}

    def paintEvent(self, event) -> None:  # noqa: N802
        t0 = motion.clock()
        now = t0
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setClipRegion(event.region())
        painter.fillRect(event.rect(), QColor(theme.CANVAS))
        dpr = self.devicePixelRatioF()
        dims = self.dims()
        center = self.center()
        ch = self.channels(now)
        self.eye.eye_visible = ch["p"] < 0.5
        pose = self.eye.sample(now)
        self.renderer.paint_atmosphere(painter, center, dims, dpr, QRectF(event.rect()))
        if ch["shell"] > 0.002 or ch["eye_point"] > 0.002:
            self.renderer.paint_eye(painter, center, dims, pose, dpr, shell_alpha=ch["shell"],
                                    point_alpha=ch["eye_point"])
        if self.graphic is not None and ch["graphic"] > 0.002:
            reveal = self.reveal.value(now)
            offset = 6.0 * (1.0 - ch["graphic"])
            if self._outgoing is not None and self.xfade.value(now) < 1.0:
                self._outgoing.paint(painter, ch["graphic"] * (1.0 - self.xfade.value(now)), 0.0, 1.0)
            alpha = ch["graphic"] * (self.xfade.value(now) if self._outgoing is not None else 1.0)
            painter.setFont(G.title_font())
            painter.setPen(QColor(241, 244, 247, int(255 * ch["graphic"])))
            painter.drawText(QRectF(28, 18 + offset, self.width() - 140, 36),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.graphic.diagram.title)
            self.graphic.paint(painter, alpha, offset, reveal)
        if ch["corner"] > 0.002:
            g = T.graphic
            self.renderer.paint_light(painter, self.corner(), None, pose.intensity, pose.red,
                                      ch["corner"] * max(pose.point_alpha, 0.0), g.corner_halo, g.corner_halo * 1.2,
                                      g.corner_core, spill=0.35)
        painter.end()
        self.paint_times.append(motion.clock() - t0)
        del self.paint_times[:-300]
        if self.on_activity is not None:
            self.on_activity(pose.activity)
