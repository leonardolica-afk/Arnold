"""How the map of the notes looks, chosen by its owner: a ready palette or one made from three sliders, what a colour says, which
group has which colour, how large the dots are and what is on the map at all.

The sliders choose hue, spread and strength; how light each colour is follows from them (``palette.py``), so no choice made here
can leave two groups looking alike or a dot sinking into the ground. A line under the sliders says how far apart the colours are.
Everything shows at once; it is saved when the hand lets go.
"""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from ..core.config import DEFAULTS
from . import motion, palette, theme
from .animated import Anim
from .forms import SwitchRow
from .knowledge_graph import PLAIN
from .updates_page import _Tabs
from .widgets import ScrollColumn, button, label

WIDE, TALLEST = 316, 560
FIRST = DEFAULTS["knowledge"]["look"]


class _Row(QWidget):
    """Words at the left and eight dots at the right. As a palette the whole row is one button; for a group every dot is one."""

    picked = Signal(int)                                      # -1: the row itself

    def __init__(self, words: str, tip: str = "", each: bool = False) -> None:
        super().__init__()
        self.words, self.each, self.colors, self.on, self.step, self._over = words, each, (), False, -1, -1
        self.setFixedHeight(24 if each else 28)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setToolTip(tip)
        self.setAccessibleName(f"Colour of {words}" if each else f"Palette {words}")
        self.anim = Anim(self)
        self.anim.track("hover")

    def show_state(self, colors, on: bool = False, step: int = -1) -> None:
        self.colors, self.on, self.step = tuple(colors), on, step
        self.update()

    def _dot(self, i: int) -> QPointF:
        return QPointF(self.width() - 12 - (len(self.colors) - 1 - i) * 17, self.height() / 2)

    def _at(self, x: float) -> int:
        return next((i for i in range(len(self.colors)) if abs(self._dot(i).x() - x) <= 8.5), -1)

    def enterEvent(self, _e) -> None:  # noqa: N802
        self.anim.go("hover", 1.0, 120)

    def leaveEvent(self, _e) -> None:  # noqa: N802
        self._over = -1
        self.anim.go("hover", 0.0, 160)

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        over = self._at(e.position().x()) if self.each else -1
        if over != self._over:
            self._over = over
            self.update()

    def mousePressEvent(self, e) -> None:  # noqa: N802
        i = self._at(e.position().x())
        if not self.each:
            self.picked.emit(-1)
        elif i >= 0:
            self.picked.emit(i)

    def keyPressEvent(self, e) -> None:  # noqa: N802
        turn = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(e.key())
        if self.each and turn and self.colors:
            self.picked.emit((self.step + turn) % len(self.colors))
        elif not self.each and e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Space):
            self.picked.emit(-1)
        else:
            super().keyPressEvent(e)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r, hover = QRectF(self.rect()), self.anim.value("hover")
        p.setPen(Qt.PenStyle.NoPen)
        if not self.each and (self.on or hover > 0):
            back = QColor(theme.SELECTED if self.on else theme.RAISED)
            back.setAlphaF(1.0 if self.on else hover)
            p.setBrush(back)
            p.drawRoundedRect(r, theme.R_CONTROL, theme.R_CONTROL)
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(155, 223, 255, 90), 1))
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), theme.R_CONTROL, theme.R_CONTROL)
        font = theme.ui_font(13)
        p.setFont(font)
        p.setPen(QColor(theme.TEXT if self.on else theme.TEXT_2))
        room = self._dot(0).x() - 26 if self.colors else r.width() - 20
        p.drawText(QRectF(10, 0, room, r.height()), int(Qt.AlignmentFlag.AlignVCenter), QFontMetricsF(font).elidedText(self.words, Qt.TextElideMode.ElideRight, room))
        for i, color in enumerate(self.colors):
            mine = self.each and i == self.step
            c = QColor(color)
            c.setAlphaF(1.0 if not self.each or mine or i == self._over else 0.42)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawEllipse(self._dot(i), 5.5, 5.5)
            if mine:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor(theme.TITLE_INK), 1.4))
                p.drawEllipse(self._dot(i), 8, 8)


class Track(QWidget):
    """A slider whose groove shows what it leads to."""

    moved = Signal(float)
    dropped = Signal()

    def __init__(self, words: str, low: float, high: float, colors: Callable[[], list[str]], step: float) -> None:
        super().__init__()
        self.words, self.low, self.high, self.colors, self.step, self.value = words, low, high, colors, step, low
        self.setFixedHeight(30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(words)

    def set_value(self, value: float) -> None:
        self.value = min(self.high, max(self.low, float(value)))
        self.update()

    def _groove(self) -> QRectF:
        return QRectF(96, self.height() / 2 - 3, self.width() - 96 - 12, 6)

    def _take(self, x: float) -> None:
        g = self._groove()
        self.set_value(self.low + (self.high - self.low) * motion.clamp((x - g.left()) / g.width()))
        self.moved.emit(self.value)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        self._take(e.position().x())

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if e.buttons() & Qt.MouseButton.LeftButton:
            self._take(e.position().x())

    def mouseReleaseEvent(self, _e) -> None:  # noqa: N802
        self.dropped.emit()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        turn = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(e.key())
        if not turn:
            super().keyPressEvent(e)
            return
        self.set_value(self.value + turn * self.step)
        self.moved.emit(self.value)
        self.dropped.emit()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(theme.ui_font(13))
        p.setPen(QColor(theme.TEXT_2))
        p.drawText(QRectF(10, 0, 84, self.height()), int(Qt.AlignmentFlag.AlignVCenter), self.words)
        g, shade, colors = self._groove(), QLinearGradient(), self.colors()
        shade.setStart(g.topLeft())
        shade.setFinalStop(g.topRight())
        for i, c in enumerate(colors):
            shade.setColorAt(i / max(1, len(colors) - 1), QColor(c))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(shade)
        p.drawRoundedRect(g, 3, 3)
        x = g.left() + g.width() * (self.value - self.low) / ((self.high - self.low) or 1.0)
        p.setBrush(QColor(theme.TITLE_INK))
        p.setPen(QPen(QColor(theme.FOCUS if self.hasFocus() else theme.PANEL), 2))
        p.drawEllipse(QPointF(x, g.center().y()), 7, 7)


class MapLook(QFrame):
    changed = Signal(dict, bool)                              # the whole look; is the hand off the slider (then it is saved)

    def __init__(self, look: dict, groups: list[str], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAccessibleName("Appearance of the map")
        self.look = {**FIRST, **look}
        self.setObjectName("mapLook")
        self.setStyleSheet(f"QFrame#mapLookInner {{ background: #121821; border: 1px solid {theme.HAIRLINE}; border-radius: {theme.R_CARD}px; }}")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        inner = QFrame()
        inner.setObjectName("mapLookInner")
        outer.addWidget(inner)
        box = QVBoxLayout(inner)
        box.setContentsMargins(8, 12, 8, 12)
        box.setSpacing(0)
        self.column = ScrollColumn(spacing=2, margins=4)
        box.addWidget(self.column)

        head = QHBoxLayout()
        title = label("Appearance", "heading", wrap=False)
        title.setContentsMargins(10, 0, 0, 0)
        head.addWidget(title)
        head.addStretch(1)
        head.addWidget(button("Reset", "link", self.reset))
        head.setContentsMargins(0, 0, 10, 4)
        self.column.add(head)

        self.presets: dict[str, _Row] = {}
        for key, (name, _b, _s, _c, what) in palette.PRESETS.items():
            self.presets[key] = self._add(_Row(name, what))
            self.presets[key].picked.connect(lambda _i, k=key: self._set(preset=k))
        self.presets["own"] = self._add(_Row("Your own", "Choose hue, spread and strength yourself"))
        self.presets["own"].picked.connect(lambda _i: self._own())
        self.base = self._track("Hue", "base", 0, 359, lambda: [palette.oklch(0.76, 0.115, h) for h in range(0, 360, 24)] + [palette.oklch(0.76, 0.115, 359)], 6)
        self.spread = self._track("Spread", "spread", 0.0, 1.0, lambda: [palette.oklch(0.74, 0.12, (self.look["base"] + a) % 360) for a in (0, -23, 44, -83, 127, 172)], 0.05)
        self.strength = self._track("Strength", "strength", 0.3, 1.3, lambda: [palette.oklch(0.76, 0.125 * s, self.look["base"]) for s in (0.2, 0.75, 1.3)], 0.05)
        self.apart = label("", "faint")
        self.apart.setContentsMargins(10, 0, 10, 4)
        self.column.add(self.apart)

        self._head("What a colour says")
        self.by = _Tabs([("group", "Group"), ("sure", "How sure"), ("age", "How new")], 13)
        self.by.select(self.look["by"], tell=False)
        self.by.changed.connect(lambda k: self._set(by=k))
        line = QHBoxLayout()
        line.setContentsMargins(10, 0, 10, 4)
        line.addWidget(self.by, 1)
        self.column.add(line)
        known = {n: s for n, s in self.look["slots"]}
        self.groups: dict[str, _Row] = {}
        for g in [g for g in groups if g not in PLAIN and g in known][:palette.STEPS + 4]:
            self.groups[g] = self._add(_Row(g, "Choose its colour; a group that has it takes this one's", each=True))
            self.groups[g].picked.connect(lambda i, n=g: self._give(n, i))

        self._head("On the map")
        self.dot_size = self._track("Dots", "size", 0.6, 1.6, lambda: [theme.HAIRLINE, theme.HAIRLINE], 0.1)
        for key, words in (("names", "Names"), ("missing", "Notes that are not written yet"), ("learned", "What Arnold learned by itself"), ("alive", "Quiet movement")):
            s = SwitchRow(words)
            s.setChecked(bool(self.look[key]))
            s.toggled.connect(lambda on, k=key: self._set(**{k: on}))
            s.setContentsMargins(10, 0, 10, 0)
            hold = QHBoxLayout()
            hold.setContentsMargins(10, 4, 10, 4)
            hold.addWidget(s)
            self.column.add(hold)
            setattr(self, f"{key}_switch", s)
        self._show()

    # -- its pieces -----------------------------------------------------------------------------------------------------
    def _add(self, w: QWidget) -> QWidget:
        self.column.add(w)
        return w

    def _head(self, words: str) -> None:
        h = label(words, "section", wrap=False)
        h.setContentsMargins(10, 12, 0, 2)
        self.column.add(h)

    def _track(self, words: str, key: str, low: float, high: float, colors, step: float) -> Track:
        t = self._add(Track(words, low, high, colors, step))
        t.set_value(self.look[key])
        t.moved.connect(lambda v: self._set(False, **{key: round(v, 2)}))
        t.dropped.connect(lambda: self.changed.emit(dict(self.look), True))
        return t

    # -- what a click does ------------------------------------------------------------------------------------------------
    def _set(self, done: bool = True, **new) -> None:
        self.look.update(new)
        self._show()
        self.changed.emit(dict(self.look), done)

    def _own(self) -> None:
        """The own palette begins where the chosen one stands."""
        _t, base, spread, strength, _w = palette.PRESETS.get(self.look["preset"], ("", self.look["base"], self.look["spread"], self.look["strength"], ""))
        for t, v in ((self.base, base), (self.spread, spread), (self.strength, strength)):
            t.set_value(v)
        self._set(preset="own", base=base, spread=spread, strength=strength)

    def _give(self, group: str, step: int) -> None:
        slots = {n: s for n, s in self.look["slots"]}
        before = slots.get(group, -1)
        for n in self.groups:                                 # two groups never share a colour: they trade
            if n != group and slots.get(n) == step:
                slots[n] = before
        slots[group] = step
        self._set(slots=[[n, s] for n, s in slots.items()])

    def reset(self) -> None:
        for t, key in ((self.base, "base"), (self.spread, "spread"), (self.strength, "strength"), (self.dot_size, "size")):
            t.set_value(FIRST[key])
        for key in ("names", "missing", "learned"):
            s = getattr(self, f"{key}_switch")
            s.blockSignals(True)
            s.setChecked(FIRST[key])
            s.blockSignals(False)
        self.by.select(FIRST["by"], tell=False)
        kept = {k: self.look[k] for k in ("map", "map_width")}
        self._set(**{**FIRST, **kept, "slots": []})
        self._show()

    def _show(self) -> None:
        for key, row in self.presets.items():
            row.show_state(palette.of({**self.look, "preset": key}), key == self.look["preset"])
        own = self.look["preset"] == "own"
        for w in (self.base, self.spread, self.strength, self.apart):
            w.setVisible(own)
            w.update()
        colors = palette.of(self.look)
        all_eyes, some = palette.apart(colors)
        self.apart.setText("All eight are easy to tell apart, also for colour-blind eyes." if min(all_eyes, some) >= 6 else
                           "Told apart, though some are close for colour-blind eyes: the names help." if all_eyes >= 6.5 else "Close to each other: the names tell them apart.")
        slots = {n: s for n, s in self.look["slots"]}
        for g, row in self.groups.items():
            row.setVisible(self.look["by"] == "group")
            row.show_state(colors, step=slots.get(g, -1))

    def set_slots(self, slots: list) -> None:
        """The map gave out colours (after a reset)."""
        self.look["slots"] = [list(s) for s in slots]
        self._show()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(WIDE, min(TALLEST, self.column.body.sizeHint().height() + 28))

    def open_at(self, anchor: QWidget) -> None:
        self.adjustSize()
        self.resize(self.sizeHint())
        pos = anchor.mapToGlobal(QPoint(anchor.width() - self.width(), anchor.height() + 6))
        screen = anchor.screen().availableGeometry() if anchor.screen() else None
        if screen is not None:
            pos.setX(max(screen.left() + 8, min(pos.x(), screen.right() - self.width() - 8)))
            pos.setY(max(screen.top() + 8, min(pos.y(), screen.bottom() - self.height() - 8)))
        self.move(pos)
        self.show()
