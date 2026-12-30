"""The Home layout host: stage on the left, chat on the right, one animated width.

ARNOLD_UI.md section 07. A single presentation width ``w`` (the right pane, its 1 px divider
included) is the only geometric degree of freedom: the stage, the eye's centre, the diagram,
the divider and the corner light are all derived from it, so the eye recentres continuously
while chat opens or the divider is dragged. ``w`` is a critically damped spring that retargets
from its displayed value; a drag takes it over directly (no easing between pointer and edge).

Split math (half-open edges, A = available width)::

    canSplit  = A >= stage_min + chat_min + 1
    preferred = user width if set else chat_fraction * A
    openWidth = clamp(preferred, chat_min + 1, A - stage_min)
    stage     = [0, A - w)          chat = [A - w, A)

At 1,200 px and the default fraction: chat 408, stage 792, eye centre 396, corner light 756.
Below ``compact_below`` the two take turns full-width (the same spring slides the pane over
the stage), and re-entry to split mode needs ``compact_hysteresis`` extra pixels.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPointF, QRect, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QPainter
from PySide6.QtWidgets import QWidget

from . import motion, theme
from .animated import Anim, driver, reduced_motion
from .motion import SpringTrack
from .tuning import T


# -- pure geometry (unit-tested) ----------------------------------------------------------------
def can_split(available: int) -> bool:
    L = T.layout
    return available >= L.stage_min + L.chat_min + 1


def open_width(available: int, user_width: int = 0) -> int:
    """The chat width (divider included) when open in split mode."""
    L = T.layout
    preferred = user_width if user_width > 0 else round(L.chat_fraction * available)
    return int(max(L.chat_min + 1, min(preferred, available - L.stage_min)))


def split_rects(available: int, height: int, w: float) -> tuple[QRect, QRect]:
    """(stage, chat) rectangles for a presentation width ``w`` (rounded once, here)."""
    w = int(round(max(0.0, min(float(available), w))))
    return QRect(0, 0, available - w, height), QRect(available - w, 0, w, height)


class Divider(QWidget):
    """A visible 1 px rule with a wider hit area; draggable and keyboard-operable."""

    def __init__(self, host: "SplitHost") -> None:
        super().__init__(host)
        self.host = host
        self.setCursor(Qt.CursorShape.SplitHCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName("Chat width")
        self.anim = Anim(self)
        self.anim.track("hover")
        self._grab: Optional[float] = None       # pointer-to-edge offset while dragging
        self._last_x = 0.0
        self._direction = 0.0

    # the rule sits on this x inside the widget
    def rule_x(self) -> float:
        return self.width() / 2.0

    def enterEvent(self, e) -> None:  # noqa: N802
        self.anim.go("hover", 1.0, T.motion.hover_ms, motion.RELEASE)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: N802
        if self._grab is None:
            self.anim.go("hover", 0.0, T.motion.hover_ms, motion.RELEASE)
        super().leaveEvent(e)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(e)
        x = self.mapTo(self.host, e.position().toPoint()).x() + (e.position().x() % 1)
        edge = self.host.edge_x()                  # the displayed edge, sampled now
        self._grab = x - edge
        self._last_x = x
        self._direction = 0.0
        self.host.begin_drag()
        e.accept()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self._grab is None:
            return super().mouseMoveEvent(e)
        x = self.mapTo(self.host, e.position().toPoint()).x() + (e.position().x() % 1)
        if x != self._last_x:
            self._direction = x - self._last_x
        self._last_x = x
        self.host.drag_to(x - self._grab)
        e.accept()

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if self._grab is None:
            return super().mouseReleaseEvent(e)
        self._grab = None
        self.host.end_drag(self._direction)
        if not self.underMouse():
            self.anim.go("hover", 0.0, T.motion.hover_ms, motion.RELEASE)
        e.accept()

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802
        self.host.reset_width()
        e.accept()

    def keyPressEvent(self, e: QKeyEvent) -> None:  # noqa: N802
        step = T.layout.key_step_large if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else T.layout.key_step
        if e.key() == Qt.Key.Key_Left:
            self.host.step_width(+step)            # the divider moves left: chat grows
        elif e.key() == Qt.Key.Key_Right:
            self.host.step_width(-step)
        elif e.key() in (Qt.Key.Key_Home, Qt.Key.Key_End):
            self.host.reset_width()
        else:
            return super().keyPressEvent(e)
        e.accept()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        hover = self.anim.value("hover")
        x = int(self.rule_x())
        p.fillRect(QRect(x, 0, 1, self.height()), QColor(theme.HAIRLINE))
        if hover > 0.01 or self.hasFocus():
            c = QColor(theme.FOCUS)
            c.setAlphaF(0.55 * max(hover, 1.0 if self.hasFocus() else 0.0))
            p.fillRect(QRect(x - 1, 0, 3, self.height()), c)


class SplitHost(QWidget):
    """Owns the geometry of the stage, the chat pane and the divider (no QLayout involved)."""

    chat_visibility_changed = Signal(bool)     # the requested state (the header toggle follows it)
    compact_changed = Signal(bool)

    def __init__(self, stage: QWidget, pane: QWidget, config=None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("home")
        self.config = config
        self.stage = stage
        self.pane = pane
        stage.setParent(self)
        # the pane lives in a clipping viewport: laid out at its open width, anchored to the right
        # edge and revealed by the moving divider (no one-word-per-line squeeze mid-transition)
        self.viewport = QWidget(self)
        self.viewport.setObjectName("chatViewport")
        pane.setParent(self.viewport)
        stage.setMinimumSize(0, 0)
        pane.setMinimumSize(0, 0)
        self.viewport.hide()
        self.divider = Divider(self)
        self.spring = SpringTrack(0.0, T.motion.drawer_settle_s, eps=0.5, veps=4.0)
        self.chat_requested = False
        self.compact = False
        self.dragging = False
        self._token: Optional[int] = None
        self.user_width = int(config.get("ui.chat_width", 0) or 0) if config is not None else 0

    # -- derived geometry --------------------------------------------------------------------
    @property
    def available(self) -> int:
        return self.width()

    def open_width(self) -> int:
        if self.compact:
            return self.available
        return open_width(self.available, self.user_width)

    def target_width(self) -> float:
        return float(self.open_width()) if self.chat_requested else 0.0

    @property
    def displayed_width(self) -> float:
        return self.spring.x

    def edge_x(self) -> float:
        return self.available - self.spring.x

    def stage_rect(self) -> QRect:
        return split_rects(self.available, self.height(), self.spring.x)[0]

    def chat_rect(self) -> QRect:
        return split_rects(self.available, self.height(), self.spring.x)[1]

    # -- open / close ----------------------------------------------------------------------------
    def set_chat_open(self, on: bool, animated: bool = True) -> None:
        if on == self.chat_requested:
            return
        self.chat_requested = on
        self._retarget(animated)
        self.chat_visibility_changed.emit(on)

    def toggle_chat(self) -> None:
        self.set_chat_open(not self.chat_requested)

    @property
    def chat_open(self) -> bool:
        return self.chat_requested

    def _retarget(self, animated: bool = True) -> None:
        now = motion.clock()
        target = self.target_width()
        if not animated or reduced_motion() or not self.isVisible():
            self.spring.jump(target, now)
            self._apply()
            return
        self.spring.set_target(now, target)
        self._apply()
        self._kick()

    def _kick(self) -> None:
        if self._token is None:
            self._token = driver().register(self._tick)
        driver().wake()

    def _tick(self, now: float) -> bool:
        if not self.dragging:
            self.spring.advance(now)
        self._apply()
        busy = not self.spring.at_rest and not self.dragging
        if not busy and self._token is not None:
            driver().unregister(self._token)
            self._token = None
        return busy

    # -- direct manipulation -----------------------------------------------------------------------
    def begin_drag(self) -> None:
        self.dragging = True
        self.spring.take_over(self.spring.x, motion.clock())   # cancel the spring, keep the edge

    def drag_to(self, edge: float) -> None:
        """Track the pointer exactly; widths below the minimum are allowed while dragging."""
        w = self.available - edge
        w = max(0.0, min(w, float(self.available - T.layout.stage_min)))
        self.spring.jump(w, motion.clock())
        self._apply()

    def end_drag(self, direction: float) -> None:
        self.dragging = False
        w = self.spring.x
        minimum = T.layout.chat_min + 1
        if w < minimum:
            # settle closed or to the minimum, by direction and proximity (never a jump)
            close = direction > 0 or (direction == 0 and w < minimum / 2)
            if close:
                self.chat_requested = False
                self.chat_visibility_changed.emit(False)
            else:
                self._persist(minimum)
        else:
            self._persist(int(round(w)))
        self._retarget(animated=True)

    def step_width(self, delta: int) -> None:
        if not self.chat_requested or self.compact:
            return
        current = self.open_width()
        new = max(T.layout.chat_min + 1, min(current + delta, self.available - T.layout.stage_min))
        self._persist(new)
        self._retarget(animated=True)

    def reset_width(self) -> None:
        self._persist(0)
        self._retarget(animated=True)

    def _persist(self, width: int) -> None:
        """Only a final valid user choice is stored (never a window constraint or an animation)."""
        self.user_width = width
        if self.config is not None:
            self.config.set("ui.chat_width", int(width))
        self.divider.setAccessibleDescription(f"{self.open_width()} pixels")

    # -- layout --------------------------------------------------------------------------------------
    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        L = T.layout
        A = self.available
        compact = A < L.compact_below or (self.compact and A < L.compact_below + L.compact_hysteresis)
        if compact != self.compact:
            self.compact = compact
            self.compact_changed.emit(compact)
        if not self.dragging:
            # a window resize is not an animation: the open width follows immediately
            self.spring.jump(self.target_width(), motion.clock())
        self._apply()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.spring.jump(self.target_width(), motion.clock())
        self._apply()

    def _apply(self) -> None:
        A, H = self.available, self.height()
        w = self.spring.x
        stage, chat = split_rects(A, H, w)
        if self.compact:
            # the chat covers a stage that keeps its full size (no reflow of the eye)
            self.stage.setGeometry(0, 0, A, H)
            pane_w = A
        else:
            self.stage.setGeometry(stage)
            # while it slides the pane keeps the width it is going to have; under the hand it has the width of its edge
            pane_w = max(chat.width(), T.layout.chat_min + 1 if self.dragging else self.open_width())
        # the viewport is the visible part [A - w, A); the 1 px divider is its first column
        inset = 0 if self.compact else 1
        self.viewport.setGeometry(chat.x() + inset, 0, max(0, chat.width() - inset), H)
        self.pane.setGeometry(chat.width() - pane_w, 0, max(1, pane_w - inset), H)
        visible = chat.width() > 0
        if self.viewport.isVisible() != visible:
            self.viewport.setVisible(visible)
            if visible:
                self.viewport.raise_()
        hit = T.layout.divider_hit
        show_divider = visible and not self.compact
        self.divider.setGeometry(chat.x() - hit // 2, 0, hit, H)
        self.divider.setVisible(show_divider)
        if show_divider:
            self.divider.raise_()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(theme.CANVAS))


def corner_point(stage: QRect) -> QPointF:
    inset = T.graphic.corner_inset
    return QPointF(stage.x() + stage.width() - inset, stage.y() + stage.height() - inset)
