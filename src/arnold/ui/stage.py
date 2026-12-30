"""The stage: Arnold's eye, the visual answer and the lower-right light, in one widget.

Geometry comes from this widget's own rectangle, which the layout host sizes from the
single chat-width track, so the eye recentres continuously while chat opens or the divider
is dragged (no second animation). One reversible progress value ``p`` (0 = eye, 1 = visual)
drives every channel of the handoff (ARNOLD_UI.md section 10):

    shell & guides  1 - s(0.00, 0.50, p)      eye point   1 - s(0.00, 0.38, p)
    visual            s(0.20, 1.00, p)         corner point  s(0.40, 0.88, p)

so there is never a second light: the centre point is gone before the corner point appears.
The corner light is painted here, natively, by the same light controller as the eye (same
voice envelope and red/white activity); the visual page draws no light of its own.

Visual answers are drawn by ``VisualHost`` (an isolated web view over this widget, with a
transparent background). ``p`` only starts moving once the host reports ``rendered`` for the
requested revision, so the eye never fades into an empty page; a failure keeps whatever was on
screen. Closing reverses from the displayed value; when fully closed the page's view is
disposed and the host frozen until the next visual.
"""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from . import motion, theme
from .animated import driver, reduced_motion
from .eye import geometry as EG
from .eye.choreography import EyeController
from .eye.renderer import EyeRenderer
from .motion import GESTURE, GestureTrack, smoothstep
from .tuning import T
from .visual_host import VisualHost


CALM_FRAME_S = 1.0 / 30.0 - 0.002      # (a little less, or rounding makes every fourth frame of 120 the fifth)
AWAY_FRAME_S = 1.0 / 12.0 - 0.002      # the same drift while another program is in front
WORK_FRAME_S = 1.0 / 75.0              # at work: every frame of a 60 Hz screen, every second one at 120 Hz
COVERED_CALM_S = 1.0 / 12.0
COVERED_BUSY_S = 1.0 / 30.0


class Stage(QWidget):
    graphic_closed = Signal()
    graphic_failed = Signal(str)
    graphic_shown = Signal(dict)           # owner of the visual now on screen
    host_factory = VisualHost              # tests substitute a fake with the same interface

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
        self.host = None
        self.owner: Optional[dict] = None   # {conversation_id, message_id, visual_id, rev, spec} on screen
        self._pending: Optional[tuple[int, dict]] = None   # (host revision, owner) being prepared
        self._token: Optional[int] = None
        self._last_full = True
        self.paint_times: list = []
        self._wake = QTimer(self)
        self._wake.setSingleShot(True)
        self._wake.timeout.connect(self.kick)
        self.on_activity: Optional[Callable[[str], None]] = None
        self._last_paint = -1.0
        self._pose: Optional[tuple] = None   # (time, pose) of the last frame: what the mini eyes draw

    def pose(self, now: float):
        """The eye's pose for a small copy of it (chat bubble, header): the frame just painted when
        there is a recent one, else a fresh sample (the home page is hidden: nobody else samples)."""
        if self._pose is not None and 0.0 <= now - self._pose[0] < 0.045:
            return self._pose[1]
        if self._pose is not None and now < self._pose[0]:
            return self._pose[1]
        pose = self.eye.sample(now)
        self._pose = (now, pose)
        return pose

    # -- geometry ---------------------------------------------------------------------------
    def dims(self) -> EG.Dimensions:
        return EG.dimensions(self.width(), self.height(), T.eye)

    def center(self) -> QPointF:
        return QPointF(self.width() / 2.0, self.height() / 2.0)     # exact float centre (half-open rect)

    def corner(self) -> QPointF:
        inset = T.graphic.corner_inset
        return QPointF(self.width() - inset, self.height() - inset)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self.host is not None:
            self.host.set_geometry(self.rect())     # the page re-lays out itself; nothing is re-requested
        self._last_full = True

    # -- frame scheduling --------------------------------------------------------------------
    def kick(self) -> None:
        if self._token is None:
            self._token = driver().register(self._tick)
        driver().wake()

    def _release(self) -> None:
        # The driver keeps a tick until it is unregistered (returning False only means "not busy this
        # frame"); forgetting the token alone left the old registration running beside the next kick's.
        if self._token is not None:
            driver().unregister(self._token)
            self._token = None

    def _tick(self, now: float) -> bool:
        if not self.isVisible() or self.window().isMinimized():
            # Hidden (another page, minimized, closed): no frames at all. Every value is a function
            # of time, so showing the stage again (showEvent -> kick) resumes exactly where it is.
            self._release()
            self._wake.stop()
            return False
        busy = self.eye.animating(now) or self.p.active(now)
        if self.host is not None and self.owner is not None:
            self.host.set_opacity(self.channels(now)["graphic"])
        calm = self.eye.calm(now)
        covered = self.owner is not None and not self.p.active(now) and self.p.value(now) >= 0.999
        if covered:
            # A visual covers the stage: only the corner light shows, under the web page. Repainting under the
            # page recomposites it, so the light gets 12 (drifting) to 30 (thinking, speaking) frames a second
            # and the visual keeps the rest (it stuttered while both ran at 60).
            if busy and now - self._last_paint < (COVERED_CALM_S if calm else COVERED_BUSY_S):
                return True
        elif busy and not self.p.active(now) and now - self._last_paint < (
                (CALM_FRAME_S if self.isActiveWindow() else AWAY_FRAME_S) if calm else WORK_FRAME_S if self.eye.activity == "thinking" else 0.0):
            return True                             # the idle drift: 30 frames a second is plenty; at work: 60
        if self.isVisible():
            self._last_paint = now
            self.update(self._dirty_rect(now))
        if not self.p.active(now) and self.p.target < 0.5 and self.owner is not None and self.p.value(now) <= 0.0:
            self._retire()                          # fully closed: free the page's view
        if not busy:
            self.p.settle(now)
            self._release()
            nxt = self.eye.next_wakeup()
            if nxt is not None:      # a scheduled decision while nothing moves: a cancellable one-shot
                self._wake.start(max(1, int((nxt - now) * 1000)))
        return busy

    def _dirty_rect(self, now: float) -> QRect:
        p = self.p.value(now)
        if self._last_full or self.p.active(now) or 0.0 < p < 1.0:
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
        if self.host is not None and (self.owner is not None or self._pending is not None):
            self.host.resume()
        self.kick()

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        self._release()                             # at once: a closed window may be deleted before a frame
        if self.host is not None:
            self.host.suspend()                     # no work while another page is shown

    def tuning_changed(self) -> None:
        self.renderer.invalidate()
        self._last_full = True
        self.kick()

    # -- visuals -------------------------------------------------------------------------------
    def _ensure_host(self):
        if self.host is None:
            host = type(self).host_factory(self)
            if not host.active and not getattr(host, "view", None) and not _webengine_ok():
                return None
            host.rendered.connect(self._on_rendered)
            host.failed.connect(self._on_failed)
            host.close_requested.connect(self.close_graphic)
            host.crashed.connect(lambda _s: self._on_failed(0, "The visual view stopped."))
            host.set_geometry(self.rect())
            self.host = host
        return self.host

    @property
    def graphic_visible(self) -> bool:
        return self.owner is not None and self.p.target > 0.5

    @property
    def preparing(self) -> bool:
        return self._pending is not None

    def show_visual(self, spec: dict, owner: Optional[dict] = None, story: bool = False) -> bool:
        """Request a visual. ``spec`` must already be validated (``checked_proposal``). Returns False
        (and emits ``graphic_failed``) when it cannot be requested; the current view is kept.
        ``story``: a board opens on its first panel alone (the voice turns its pages)."""
        owner = dict(owner or {}, spec=spec)
        if (self.owner is not None and self._same(self.owner, owner) and self.host is not None
                and self.host.shown_revision and self._pending is None):
            self._open(motion.clock())               # same visual, maybe mid-close: reverse, no re-render
            return True
        host = self._ensure_host()
        if host is None:
            self.graphic_failed.emit("Visual answers need Qt WebEngine, which is not available.")
            return False
        host.set_reduced_motion(reduced_motion())
        rev = host.present(spec, story=story)
        if not rev:
            self.graphic_failed.emit("The visual view could not be created.")
            return False
        self._pending = (rev, owner)
        self.kick()
        return True

    def picture_of(self, message_id: str, visual_id: str):
        """What the stage shows of this visual, as an image; None while it is not (yet) there, or nothing but one colour came back."""
        if self.owner is None or self._pending is not None or self.host is None or not self.graphic_visible:
            return None
        if (self.owner.get("message_id"), self.owner.get("visual_id")) != (message_id, visual_id) or self.host.view is None:
            return None
        image = self.host.view.grab().toImage()
        w, h = image.width(), image.height()
        if len({image.pixel(x * w // 24, y * h // 24) for x in range(24) for y in range(24)} if w > 24 and h > 24 else {0}) < 2:
            return None
        return image

    @staticmethod
    def _same(a: dict, b: dict) -> bool:
        keys = ("conversation_id", "message_id", "visual_id", "rev")
        return all(a.get(k) == b.get(k) for k in keys) and a.get("spec") == b.get("spec")

    def _on_rendered(self, rev: int) -> None:
        if self._pending is None or self._pending[0] != rev:
            return                                    # an older request finished late
        _, owner = self._pending
        self._pending = None
        owner["host_revision"] = rev
        self.owner = owner
        from ..visual.spec import describe

        self.setAccessibleDescription(describe(owner["spec"]))
        self._open(motion.clock())
        self.graphic_shown.emit(owner)

    def _open(self, now: float) -> None:
        if self.p.target < 0.5:
            self.p.go(now, 1.0, self._ms(T.graphic.handoff_ms), GESTURE,  # from the displayed value
                      reverse_carry=T.graphic.reverse_carry)
        self.eye.on_stop_glances()
        self._last_full = True
        self.kick()

    def _on_failed(self, rev: int, message: str) -> None:
        if rev and (self._pending is None or self._pending[0] != rev):
            return
        self._pending = None
        if rev == 0:                                  # the renderer itself went away
            self.owner = None
            self.p.go(motion.clock(), 0.0, self._ms(T.graphic.handoff_ms), GESTURE,
                      reverse_carry=T.graphic.reverse_carry)
            self.host = None
            self.kick()
        self.graphic_failed.emit(message)

    def close_graphic(self) -> None:
        if self._pending is not None and self.owner is None:
            self._pending = None                      # closing before it appeared: nothing to reverse
            return
        if self.owner is None or self.p.target < 0.5:
            return
        self._pending = None
        self.p.go(motion.clock(), 0.0, self._ms(T.graphic.handoff_ms), GESTURE,   # from the current value
                  reverse_carry=T.graphic.reverse_carry)
        self.setAccessibleDescription("")
        self._last_full = True
        self.kick()
        self.graphic_closed.emit()

    def _retire(self) -> None:
        self.owner = None
        if self.host is not None:
            self.host.set_opacity(0.0)
            if self._pending is None:                 # a visual asked for meanwhile keeps the page awake
                self.host.dispose_current()
                self.host.suspend()

    def fit_graphic(self) -> None:
        if self.host is not None and self.owner is not None:
            self.host.reset_view()

    def show_diagram(self, spec, message_id: str = "") -> bool:
        """An older ```diagram block ({title, root, branches}) shown as a v1 graph."""
        from ..visual.spec import VisualError, from_legacy_diagram

        try:
            visual = from_legacy_diagram(spec)
        except VisualError as exc:
            self.graphic_failed.emit(str(exc))
            return False
        return self.show_visual(visual, {"message_id": message_id, "visual_id": "legacy", "rev": 1})

    def _ms(self, value: float) -> float:
        return min(value, 120.0) / 1000.0 if reduced_motion() else value / 1000.0

    # -- touch: the eye follows a press in the empty stage ------------------------------------------
    def _pointer(self, event, phase: str) -> None:
        if self.graphic_visible:
            return
        R = max(1.0, self.dims().R)
        c = self.center()
        pos = event.position()
        if self.eye.on_pointer(motion.clock(), (pos.x() - c.x()) / R, (pos.y() - c.y()) / R, phase):
            self.kick()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        super().mousePressEvent(event)
        if event.button() == Qt.MouseButton.LeftButton:
            self._pointer(event, "press")

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        super().mouseMoveEvent(event)
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._pointer(event, "move")

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton:
            self._pointer(event, "release")

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape and self.graphic_visible:
            self.close_graphic()
            return
        super().keyPressEvent(event)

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
        dpr = self.devicePixelRatioF()
        dims = self.dims()
        center = self.center()
        ch = self.channels(now)
        self.eye.eye_visible = ch["p"] < 0.5
        pose = self.eye.sample(now)
        self._pose = (now, pose)
        self.renderer.paint_ground(painter, self.size(), center, dims, dpr, QColor(theme.CANVAS))
        if ch["shell"] > 0.002 or ch["eye_point"] > 0.002:
            self.renderer.paint_eye(painter, center, dims, pose, dpr, shell_alpha=ch["shell"],
                                    point_alpha=ch["eye_point"])
        if ch["corner"] > 0.002:
            g = T.graphic
            if pose.work > 0.002:
                self.renderer.paint_orbit(painter, self.corner(), g.corner_core * 1.9, pose,
                                          ch["corner"] * max(pose.point_alpha, 0.0))
            self.renderer.paint_light(painter, self.corner(), None, pose.intensity, pose.red,
                                      ch["corner"] * max(pose.point_alpha, 0.0), g.corner_halo, g.corner_halo * 1.2,
                                      g.corner_core, spill=0.35)
        painter.end()
        self.paint_times.append(motion.clock() - t0)
        del self.paint_times[:-300]
        if self.on_activity is not None:
            self.on_activity(pose.activity)


def _webengine_ok() -> bool:
    from . import visual_host

    return visual_host.available()
