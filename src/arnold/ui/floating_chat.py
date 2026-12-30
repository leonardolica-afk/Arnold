"""The floating chat: on every page but Home, a round button with Arnold's mark in the bottom-right
corner opens a compact chat (360 × 480) anchored above it. At rest the button stands half behind the window's
edge, inside the margin every page keeps, so it covers nothing; under the pointer, with the keyboard or while
its chat is open it comes out whole.

It is the same conversation as Home's chat pane (``services.chat``): messages typed here go through
the same ``submit`` path, replies stream in here and in the pane alike. "Go to Home Visuals" switches
to Home, where the stage shows any visual the answer drew. The popover opens on a spring
(stiffness 340, damping 24, mass 0.9: a small overshoot), or instantly under reduced motion.
"""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLineEdit,
                               QPushButton, QVBoxLayout, QWidget)

from ..visual import claims
from . import at_work, icons, motion, theme
from .animated import Anim, driver, reduced_motion
from .blocks import BlockView
from .chrome import IconButton
from .widgets import ScrollColumn, label, text_label

STIFFNESS, DAMPING, MASS = 340.0, 24.0, 0.9
POP_W, POP_H, BUBBLE = 360, 480, 52
PEEK = 28                                   # what shows of the button at rest: less than the margin of a page (theme.PAGE)


def spring_step(x: float, v: float, target: float, dt: float) -> tuple[float, float]:
    """One semi-implicit Euler step of a damped spring (sub-stepped by the caller)."""
    a = (-STIFFNESS * (x - target) - DAMPING * v) / MASS
    v += a * dt
    x += v * dt
    return x, v


class ChatBubble(QAbstractButton):
    """52 px round button: Arnold's eye, small (the home eye's own state and motion), and a status dot. ``place`` puts it
    in its corner; how far it is out follows the pointer, the keyboard and the chat it opens (``held``)."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setFixedSize(BUBBLE, BUBBLE)
        from .eye_mini import MiniEye

        self.eye = MiniEye(BUBBLE - 10, self)
        self.eye.move(5, 5)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setToolTip("Chat with Arnold")
        self.setAccessibleName("Open the chat")
        self.status = theme.GOOD
        self._hover = self._held = False
        self.anim = Anim(self, on_frame=lambda _now: self.place())
        self.anim.track("out", 0.0)

    def enterEvent(self, e) -> None:  # noqa: N802
        self._hover = True
        self._turn()

    def leaveEvent(self, e) -> None:  # noqa: N802
        self._hover = False
        self._turn()

    def focusInEvent(self, e) -> None:  # noqa: N802
        super().focusInEvent(e)
        self._turn()

    def focusOutEvent(self, e) -> None:  # noqa: N802
        super().focusOutEvent(e)
        self._turn()

    def hold(self, on: bool) -> None:
        """Its chat is open: the button stays out."""
        self._held = on
        self._turn()

    def _turn(self) -> None:
        self.anim.go("out", 1.0 if self._hover or self._held or self.hasFocus() else 0.0, 200, motion.RELEASE)
        self.update()

    def place(self) -> None:
        """Out, it touches the edge: the pointer that called it stays on it."""
        parent = self.parentWidget()
        if parent is not None:
            shown = PEEK + (BUBBLE - PEEK) * self.anim.value("out")
            self.move(round(parent.width() - shown), parent.height() - BUBBLE - 24)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(1, 1, BUBBLE - 2, BUBBLE - 2)
        glow = QColor(theme.GLOW)
        glow.setAlphaF(0.55 if self._hover else 0.32)
        p.setPen(QPen(glow, 1.2))
        p.setBrush(QColor("#111620"))
        p.drawEllipse(r)
        if self.eye.source is None:
            icons.paint_mark(p, QRectF(15, 14, 22, 22), QColor(theme.TEXT))
        p.setPen(QPen(QColor("#111620"), 2))
        p.setBrush(QColor(self.status))
        p.drawEllipse(QPointF(11, 11), 5, 5)            # at the side that is always seen


class _Reply(QWidget):
    """A reply: what the small model said first (or what Arnold is doing), and under it the answer."""

    def __init__(self) -> None:
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(2, 2, 2, 2)
        box.setSpacing(4)
        self.head = label("", wrap=True, selectable=True, rich=True)
        self.head.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        self.body = BlockView(theme.TEXT, 14, 12)
        box.addWidget(self.head)
        box.addWidget(self.body)

    def show_message(self, head: str, content: str, streaming: bool) -> None:
        self.head.setText(head)
        self.head.setVisible(bool(head))
        self.body.set_text(content, streaming)
        self.body.setVisible(bool(content))


class FloatingChat(QFrame):
    go_home = Signal()
    opened = Signal(bool)

    def __init__(self, parent: QWidget, services, submit: Callable[[str], bool]) -> None:
        super().__init__(parent)
        self.s = services
        self.submit = submit
        self.setObjectName("floatChat")
        self.setStyleSheet(f"QFrame#floatChat {{ background: #111620; border: 1px solid {theme.HAIRLINE}; "
                           f"border-radius: {theme.R_SHEET}px; }}")
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 14, 12, 14)
        box.setSpacing(12)
        head = QHBoxLayout()
        head.setSpacing(8)
        title = text_label("Arnold")
        title.setStyleSheet(f"color: {theme.TEXT}; font-size: 15px; font-weight: 600;")
        head.addWidget(title)
        head.addStretch(1)
        self.btn_home = QPushButton("Go to Home Visuals")
        self.btn_home.setProperty("variant", "link")
        self.btn_home.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_home.clicked.connect(self.go_home.emit)
        head.addWidget(self.btn_home)
        self.btn_min = IconButton("minimize", "Minimize", size=QSize(28, 28))
        self.btn_min.clicked.connect(self.close_popover)
        head.addWidget(self.btn_min)
        box.addLayout(head)
        self.list = ScrollColumn(spacing=10)
        self.list.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        # only the column itself: a rule without a name would reach the scroll bar of a listing in it
        self.list.body.setStyleSheet("QWidget#scrollBody { background: transparent; }")
        box.addWidget(self.list, 1)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.input = QLineEdit()
        self.input.setPlaceholderText("Message Arnold…")
        self.input.returnPressed.connect(self._send)
        row.addWidget(self.input, 1)
        self.btn_send = IconButton("send", "Send", size=QSize(34, 34))
        self.btn_send.clicked.connect(self._send)
        row.addWidget(self.btn_send)
        box.addLayout(row)
        self.opacity = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity)
        self._x, self._v, self._target = 0.0, 0.0, 0.0
        self._token: Optional[int] = None
        self._last: Optional[float] = None
        self.is_open = False
        self._dirty = True
        self._rendered: dict[str, QWidget] = {}
        chat = services.chat
        chat.message_added.connect(lambda _m: self._changed())
        chat.message_updated.connect(self._updated)
        chat.conversation_changed.connect(self._changed)
        chat.busy_changed.connect(lambda busy: self.btn_send.setEnabled(not busy))
        self._seconds = QTimer(self)                 # "Thinking · 14 s": only while a turn runs
        self._seconds.setInterval(1000)
        self._seconds.timeout.connect(self._count)
        chat.busy_changed.connect(lambda busy: self._seconds.start() if busy else self._seconds.stop())
        self.hide()

    # -- content -------------------------------------------------------------------------------------
    def _changed(self) -> None:
        self._dirty = True
        if self.isVisible():
            self.render()

    def _updated(self, message_id: str) -> None:
        lab = self._rendered.get(message_id)
        if lab is None or not self.isVisible():
            self._changed()
            return
        msg = self.s.chat.conversation.find(message_id)
        if msg is not None:
            self._fill(lab, msg)
            QTimer.singleShot(0, self.list.scroll_to_bottom)

    def _count(self) -> None:
        last = self.s.chat.conversation.messages[-1] if self.s.chat.conversation.messages else {}
        if self.isVisible() and last.get("status") == "streaming" and not last.get("content") and last["id"] in self._rendered:
            self._fill(self._rendered[last["id"]], last)

    def _head(self, m: dict) -> str:
        """What stands above an answer, as escaped HTML."""
        from html import escape

        # the Conversational Cortex's lines: model output, escaped; one line each, as they were said
        lines = [str(x) for x in (m.get("opener_lines") or []) if str(x).strip()] or \
                ([str(m["opener"])] if m.get("opener") else [])
        head = f'<i style="color:{theme.MUTED}">{"<br>".join(escape(x) for x in lines)}</i>' if lines else ""
        if m.get("status") == "streaming" and not m.get("content"):
            doing = self.s.chat.doing()
            now = at_work.line(*doing) if doing[0] else "Thinking"
            head += ("<br>" if head else "") + f'<span style="color:{theme.MUTED}">{escape(now)}</span>'
        return head

    def _fill(self, widget: QWidget, m: dict) -> None:
        if isinstance(widget, _Reply):
            widget.show_message(self._head(m), claims.mask(m.get("content", "")), m.get("status") == "streaming")
        else:
            widget.setText(m.get("content", ""))

    def render(self) -> None:
        self._dirty = False
        self.list.clear()
        self._rendered = {}
        messages = [m for m in self.s.chat.conversation.messages if m.get("role") in ("user", "assistant", "notice")]
        if not messages:
            self.list.add(label("Ask anything. Replies appear here and in Home's chat.", "faint"))
        for m in messages[-40:]:
            role = m.get("role")
            lab = _Reply() if role == "assistant" else label("", wrap=True, selectable=True)
            self._fill(lab, m)
            if role == "user":
                lab.setStyleSheet(f"background: {theme.USER_BUBBLE}; border: 1px solid {theme.HAIRLINE_SOFT}; "
                                  f"border-radius: 12px; padding: 8px 12px; color: {theme.TEXT};")
            elif role == "notice":
                lab.setStyleSheet(f"color: {theme.WARN}; font-size: 12px;")
            self.list.add(lab)
            self._rendered[m["id"]] = lab
        QTimer.singleShot(0, self.list.scroll_to_bottom)

    def _send(self) -> None:
        text = self.input.text().strip()
        if not text or self.s.chat.busy:
            return
        if self.submit(text):
            self.input.clear()

    # -- open / close on a spring --------------------------------------------------------------------
    def open_popover(self) -> None:
        self.is_open = True
        self.opened.emit(True)
        if self._dirty:
            self.render()
        self.show()
        self.raise_()
        self._animate(1.0)
        self.input.setFocus()

    def close_popover(self) -> None:
        self.is_open = False
        self.opened.emit(False)
        self._animate(0.0)

    def toggle(self) -> None:
        self.close_popover() if self.is_open else self.open_popover()

    def _animate(self, target: float) -> None:
        self._target = target
        if reduced_motion():
            self._x, self._v = target, 0.0
            self._apply()
            return
        if self._token is None:
            self._last = None
            self._token = driver().register(self._tick)
        driver().wake()

    def _tick(self, now: float) -> bool:
        try:
            dt = 0.016 if self._last is None else min(0.05, now - self._last)
            self._last = now
            steps = max(1, int(dt / 0.002))
            for _ in range(steps):
                self._x, self._v = spring_step(self._x, self._v, self._target, dt / steps)
            done = abs(self._x - self._target) < 0.002 and abs(self._v) < 0.01
            if done:
                self._x, self._v = self._target, 0.0
            self._apply()
        except RuntimeError:
            done = True
        if done:
            driver().unregister(self._token)
            self._token = None
        return not done

    def _apply(self) -> None:
        t = self._x
        self.opacity.setOpacity(max(0.0, min(1.0, t)))
        self.place(t)
        if t <= 0.01 and not self.is_open:
            self.hide()

    def place(self, t: Optional[float] = None) -> None:
        """Anchored above the bubble; the spring lifts it in (overshoot = a few px of travel)."""
        parent = self.parentWidget()
        if parent is None:
            return
        t = self._x if t is None else t
        w, h = min(POP_W, parent.width() - 40), min(POP_H, parent.height() - BUBBLE - 56)
        x = parent.width() - w - 24
        y = parent.height() - BUBBLE - 24 - 12 - h + int(18 * (1.0 - t))
        self.setGeometry(x, y, w, h)


__all__ = ["ChatBubble", "FloatingChat", "spring_step", "motion"]
