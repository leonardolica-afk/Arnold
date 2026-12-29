"""The model in use as one small bubble, and everything behind it.

In the header stands a bubble: the maker's logo, the model's short name, how it is packed, and a light that says whether it is
ready. A click gives it room for its whole name and opens a sheet under it with the models that can take its place, as bubbles
that arrange themselves in as many lines as they need. "All parts" unfolds the sheet to the other parts of Arnold (the small
model, hearing and speech, drawing, the browser, the reflex) with what runs there and what could.

The sheet lies in the window, not in a window of its own: it can grow smoothly, and a click beside it or Escape closes it.
"""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QApplication, QFrame, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from ..models import choices as model_choices
from ..models.names import quant_of, short_name
from ..models.registry import display_name
from . import icons, motion, theme
from .animated import Anim
from .brands import brand_for, logo_pixmap
from .chrome import StatusDot, _KeyboardFocus, _mixc
from .kit import EASE_OUT
from .tuning import T
from .widgets import ScrollColumn, button, flow, label

OPEN_MS = 280


def _logo(p: QPainter, widget: QWidget, model: dict, box: QRectF, color: str, sign: str = "models") -> None:
    brand = brand_for(model)
    pic = logo_pixmap(brand, round(box.width()), color, widget.devicePixelRatioF()) if brand else None
    if pic is not None:
        p.drawPixmap(box.topLeft(), pic)
    else:
        icons.paint(p, sign, box, QColor(color), 1.3)


class Bubble(_KeyboardFocus, QAbstractButton):
    """One model to choose: logo, short name, quantization. The one in use is lit."""

    HIGH = 30

    def __init__(self, text: str, quant: str = "", model: Optional[dict] = None, current: bool = False, sign: str = "models",
                 tip: str = "", on_click: Optional[Callable] = None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.text_value, self.quant, self.model, self.current, self.sign = text, quant, model or {}, current, sign
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setToolTip(tip or text)
        self.setAccessibleName(f"{tip or text}{', in use' if current else ''}")
        self.anim = Anim(self)
        self.anim.track("hover", 0.0)
        if on_click is not None:
            self.clicked.connect(lambda _c=False: on_click())

    def _fonts(self) -> tuple[QFont, QFont]:
        return theme.ui_font(13, QFont.Weight.Medium if self.current else QFont.Weight.Normal), theme.ui_font(11)

    def sizeHint(self) -> QSize:  # noqa: N802
        name, small = self._fonts()
        w = 34 + QFontMetricsF(name).horizontalAdvance(self.text_value) + 13
        if self.quant:
            w += QFontMetricsF(small).horizontalAdvance(self.quant) + 7
        return QSize(int(w + 0.99), self.HIGH)

    minimumSizeHint = lambda self: QSize(60, self.HIGH)  # noqa: E731, N815

    def enterEvent(self, e) -> None:  # noqa: N802
        self.anim.go("hover", 1.0, T.motion.hover_ms, motion.RELEASE)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: N802
        self.anim.go("hover", 0.0, T.motion.hover_ms, motion.RELEASE)
        super().leaveEvent(e)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        hover, r = self.anim.value("hover"), QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        fill = QColor(theme.SELECTED) if self.current else _mixc(theme.RAISED, theme.BUTTON, hover)
        edge = QColor(theme.FOCUS if self._kb_focus else theme.GLOW if self.current else theme.HAIRLINE)
        if self.current and not self._kb_focus:
            edge.setAlphaF(0.65)
        p.setPen(QPen(edge, 1))
        p.setBrush(fill)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        ink = theme.TEXT if self.current else _mixc(theme.TEXT_2, theme.TEXT, hover).name()
        _logo(p, self, self.model, QRectF(12, 7.5, 15, 15), ink, self.sign)
        name, small = self._fonts()
        quant_w = QFontMetricsF(small).horizontalAdvance(self.quant) + 7 if self.quant else 0
        room = self.width() - 34 - 13 - quant_w
        p.setFont(name)
        p.setPen(QColor(ink))
        fm = QFontMetricsF(name)
        text = fm.elidedText(self.text_value, Qt.TextElideMode.ElideRight, room + 1)
        p.drawText(QRectF(34, 0, room + 2, self.height()), Qt.AlignmentFlag.AlignVCenter, text)
        if self.quant:
            p.setFont(small)
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(34 + fm.horizontalAdvance(text) + 7, 0.5, quant_w, self.height()), Qt.AlignmentFlag.AlignVCenter, self.quant)


class ModelBubble(_KeyboardFocus, QAbstractButton):
    """The header's bubble. ``set_status`` keeps the whole truth for the tooltip and a screen reader; the bubble shows the least
    that identifies the model, and while its sheet is open the whole name."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.text_value, self.color = "", QColor(theme.FAINT)
        self.model: dict = {}
        self.short, self.quant, self.whole = "", "", ""
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(32)
        self.anim = Anim(self, on_frame=lambda _now: self._fit())
        self.anim.track("hover", 0.0)
        self.anim.track("open", 0.0)

    def set_status(self, text: str, color: str, model: Optional[dict] = None, name: str = "") -> None:
        """``model`` is the library entry in use; without one ``name`` is shown ("Reasoning off", an API profile)."""
        whole = display_name(model) if model else (name or text)
        short, quant = (short_name(whole), quant_of(model)) if model else (whole, "")
        new = (text, QColor(color), short, quant, whole)
        if new == (self.text_value, self.color, self.short, self.quant, self.whole):
            return
        self.text_value, self.color, self.short, self.quant, self.whole = new
        self.model = model or {}
        self.setAccessibleName(f"Status: {text}")
        self.setToolTip(text)
        self._fit()
        self.update()

    def set_open(self, on: bool) -> None:
        self.anim.go("open", 1.0 if on else 0.0, OPEN_MS, EASE_OUT)

    # -- how wide ------------------------------------------------------------------------------------------
    def _widths(self) -> tuple[float, float]:
        fm = QFontMetricsF(theme.ui_font(13, QFont.Weight.Medium))
        quant = QFontMetricsF(theme.ui_font(11)).horizontalAdvance(self.quant) + 16 if self.quant else 0
        short = 58 + fm.horizontalAdvance(self.short) + quant + 26
        return short, max(short, 58 + fm.horizontalAdvance(self.whole) + 26)

    def _fit(self) -> None:
        short, whole = self._widths()
        room = self.parentWidget().width() - 590 if self.parentWidget() is not None else 520      # what the header can spare
        w = round(short + (max(short, min(whole, 520, room)) - short) * self.anim.value("open"))
        if w != self.width():
            self.setFixedWidth(w)

    def enterEvent(self, e) -> None:  # noqa: N802
        self.anim.go("hover", 1.0, T.motion.hover_ms, motion.RELEASE)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: N802
        self.anim.go("hover", 0.0, T.motion.hover_ms, motion.RELEASE)
        super().leaveEvent(e)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        hover, wide = self.anim.value("hover"), self.anim.value("open")
        r, mid = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.height() / 2
        p.setPen(QPen(QColor(theme.FOCUS) if self._kb_focus else _mixc(theme.HAIRLINE_SOFT, theme.SELECTED_EDGE, max(hover, wide)), 1))
        p.setBrush(_mixc(theme.CARD, theme.BUTTON, max(hover, wide)))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self.color)
        p.drawEllipse(QPointF(15, mid), 3, 3)
        ink = _mixc(theme.TEXT_2, theme.TEXT, max(hover, wide))
        _logo(p, self, self.model, QRectF(28, mid - 8, 16, 16), ink.name(), "chip" if not self.model else "models")
        font = theme.ui_font(13, QFont.Weight.Medium)
        fm, end = QFontMetricsF(font), self.width() - 24.0
        p.setFont(font)
        for text, seen in ((self.short, 1.0 - wide), (self.whole, wide)):          # one name gives way to the other
            if seen > 0.01 and text:
                c = QColor(ink)
                c.setAlphaF(seen)
                p.setPen(c)
                p.drawText(QRectF(52, 0, end - 52, self.height()), Qt.AlignmentFlag.AlignVCenter,
                           fm.elidedText(text, Qt.TextElideMode.ElideMiddle, end - 50))
            if self.short == self.whole:
                break
        if self.quant and wide < 0.99:
            small = theme.ui_font(11)
            w = QFontMetricsF(small).horizontalAdvance(self.quant)
            box = QRectF(52 + fm.horizontalAdvance(self.short) + 8, mid - 8.5, w + 10, 17)
            p.setOpacity(1.0 - wide)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.HAIRLINE_SOFT))
            p.drawRoundedRect(box, 5, 5)
            p.setFont(small)
            p.setPen(QColor(theme.MUTED))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, self.quant)
            p.setOpacity(1.0)
        c = QPointF(self.width() - 16, mid)
        p.setPen(QPen(QColor(theme.MUTED), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        turn = 1.0 - 2.0 * wide
        p.drawPolyline([QPointF(c.x() - 3.5, c.y() - 1.8 * turn), QPointF(c.x(), c.y() + 1.8 * turn), QPointF(c.x() + 3.5, c.y() - 1.8 * turn)])


class _Head(QWidget):
    """A part of Arnold: its sign, its name, its light and its state."""

    def __init__(self, sign: str, title: str, state: str, color: str, first: bool = False) -> None:
        super().__init__()
        box = QHBoxLayout(self)
        box.setContentsMargins(0, 0 if first else 10, 0, 0)
        box.setSpacing(8)
        mark = label("", None, wrap=False)
        mark.setPixmap(icons.icon(sign, theme.MUTED, 16).pixmap(16, 16))
        box.addWidget(mark)
        name = label(title, None, wrap=False)
        name.setStyleSheet(f"color: {theme.TEXT}; font-size: 13px; font-weight: 600;")
        box.addWidget(name)
        dot = StatusDot()
        dot.set_color(color)
        box.addWidget(dot)
        box.addWidget(label(state, "faint", wrap=False))
        box.addStretch(1)


# the parts below the big model, in the order a turn meets them
PARTS = ("cortex", "auditory", "visual", "motor", "brainstem")


class ModelSheet(QFrame):
    """What opens under the bubble. It asks for nothing until it is opened, and is built anew each time."""

    navigate = Signal(dict)
    opened = Signal(bool)
    details = Signal()

    WIDE, PAD = 520, 18

    def __init__(self, window: QWidget, services, anchor: QWidget) -> None:
        super().__init__(window)
        self.s, self.anchor, self.window_, self.all_parts, self.is_open = services, anchor, window, False, False
        self.setObjectName("modelSheet")
        self.setStyleSheet(f"QFrame#modelSheet {{ background: #10161D; border: 1px solid {theme.HAIRLINE}; border-radius: {theme.R_SHEET}px; }}")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.column = ScrollColumn(self, spacing=10)
        self.column.box.setContentsMargins(0, 0, 10, 0)            # beside the scrollbar
        self.column.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.column.body.setStyleSheet("background: transparent;")
        self.anim = Anim(self, on_frame=lambda _now: self._place())
        self.anim.track("open", 0.0)
        self.anim.track("tall", 0.0)
        for signal in (services.runtime.state_changed, services.cortex.state_changed, services.registry.changed):
            signal.connect(lambda *_: self._again())
        self.hide()

    # -- open and closed -----------------------------------------------------------------------------------
    def toggle(self) -> None:
        self.close_sheet() if self.is_open else self.open_sheet()

    def open_sheet(self) -> None:
        self.is_open, self.all_parts = True, False
        self.build()
        self.anim.track("tall").set(float(self._wanted()))
        self._place()
        self.show()
        self.raise_()
        self.setFocus()
        QApplication.instance().installEventFilter(self)
        self.anim.go("open", 1.0, OPEN_MS, EASE_OUT)
        self.opened.emit(True)

    def close_sheet(self) -> None:
        if not self.is_open:
            return
        self.is_open = False
        QApplication.instance().removeEventFilter(self)
        self.anim.go("open", 0.0, 180, EASE_OUT)
        self.opened.emit(False)
        if not self.isVisible():
            self.hide()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.MouseButtonPress and isinstance(obj, QWidget):
            at = event.globalPosition().toPoint()
            inside = self.rect().contains(self.mapFromGlobal(at)) or self.anchor.rect().contains(self.anchor.mapFromGlobal(at))
            if not inside and obj.window() is self.window():
                self.close_sheet()
        return False

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() == Qt.Key.Key_Escape:
            self.close_sheet()
        else:
            super().keyPressEvent(e)

    # -- where ---------------------------------------------------------------------------------------------
    def _wide(self) -> int:
        return min(self.WIDE, self.window_.width() - 32)

    def _wanted(self) -> int:
        inner = self._wide() - 2 * self.PAD
        self.column.resize(inner + 10, 10)
        self.column.body.resize(inner + 10, 10)
        self.column.box.activate()
        return min(self.column.box.heightForWidth(inner + 10) + 2 * self.PAD, max(200, self.window_.height() - 130))

    def _place(self) -> None:
        shown = self.anim.value("open")
        if shown <= 0.002 and not self.is_open:
            self.hide()
            return
        at = self.anchor.mapTo(self.window_, QPoint(0, self.anchor.height() + 8))
        w, tall = self._wide(), self.anim.value("tall")
        self.setGeometry(max(8, min(at.x(), self.window_.width() - w - 8)), at.y(), w, max(2, round(tall * shown)))
        self.column.setGeometry(QRect(self.PAD, self.PAD, w - 2 * self.PAD + 10, max(1, round(tall) - 2 * self.PAD)))

    def relayout(self) -> None:
        if self.is_open:
            self.anim.track("tall").set(float(self._wanted()))
            self._place()

    # -- what is in it ---------------------------------------------------------------------------------------
    def _again(self) -> None:
        if self.is_open:
            self.build()
            self.anim.go("tall", float(self._wanted()), 220, EASE_OUT)

    def _add(self, layout) -> None:
        """Lines and rows go in as widgets: the column can then clear them, and they count as there from the first moment."""
        holder = QWidget()
        holder.setLayout(layout)
        self.column.add(holder)
        for w in (holder, *holder.findChildren(QWidget)):
            w.show()

    def build(self) -> None:
        self.column.clear()
        s = self.s
        mode, rt = s.config.get("reasoning.mode", "disabled"), s.runtime
        words = {"ready": ("ready", theme.GOOD), "failed": ("failed to load", theme.BAD), "starting": ("loading", theme.WARN),
                 "loading": ("loading", theme.WARN)}
        said, color = (("off", theme.FAINT) if mode == "disabled" else ("through an API", theme.GOOD) if mode == "api" else
                       words.get(rt.state, ("not loaded", theme.FAINT)))
        self.column.add(_Head("brain", "Big model", said, color, first=True))
        self._bubbles("core")
        self.fold = button("All parts  ⌄" if not self.all_parts else "Only the big model  ⌃", "link", self._unfold)
        line = QHBoxLayout()
        line.addWidget(self.fold)
        line.addStretch(1)
        line.addWidget(button("Find models", "link", lambda: self._go({"page": "models", "section": "Discover"})))
        line.addSpacing(14)
        line.addWidget(button("Details", "link", self._details))
        if self.all_parts:
            from .overview_page import subsystems
            nodes = {n.id: n for n in subsystems(s)}
            for key in PARTS:
                if key in nodes:
                    self._part(nodes[key])
        line.setContentsMargins(0, 0, 0, 0)
        self._add(line)
        for i in range(self.column.box.count()):
            if self.column.box.itemAt(i).widget() is not None:
                self.column.box.itemAt(i).widget().show()

    def _bubbles(self, node_id: str, more: Optional[tuple[str, dict]] = None) -> None:
        holder = flow(spacing=8)
        entries = {e["key"]: e for e in self.s.registry.entries()}
        for c in model_choices.node_choices(self.s, node_id):
            pick = lambda c=c: self._pick(node_id, c)        # noqa: E731
            if c.kind == "local":
                e = entries.get(c.ident, {})
                holder.addWidget(Bubble(short_name(display_name(e)), quant_of(e), e, c.current, tip=display_name(e), on_click=pick))
            else:
                text = {"off": "Off", "auto": "Automatic"}.get(c.kind) or c.label.removeprefix("API · ").split(" (")[0]
                holder.addWidget(Bubble(text, "API" if c.kind == "api" else "", {"name": c.label} if c.kind == "api" else None, c.current,
                                        {"off": "minimize", "auto": "spark"}.get(c.kind, "globe"), c.label, pick))
        if more:
            holder.addWidget(Bubble(more[0], sign="search", on_click=lambda: self._go(more[1])))
        self._add(holder)

    def _part(self, node) -> None:
        """A part with a choice of models offers them; one with a fixed model names it and leads to where it is set."""
        self.column.add(_Head(node.icon, node.title, node.status, node.color))
        if node.id == "cortex":
            return self._bubbles("cortex", ("Find small models", {"page": "models", "find": "cortex"}))
        cfg, holder = self.s.config, flow(spacing=8)
        used = {"auditory": [cfg.get("voice.stt_repo", "") or "whisper-small", cfg.get("voice.tts_repo", "") or "Kokoro-82M"],
                "visual": [str(cfg.get("visual.image_model", "") or "")], "brainstem": [str(cfg.get("decision.checkpoint_repo", "") or "")]}
        for name in used.get(node.id, []):
            if name:
                holder.addWidget(Bubble(short_name(name), "", {"id": name}, node.state == "ok", node.icon, name, lambda n=node: self._go(n.target)))
        if node.id == "motor":
            holder.addWidget(Bubble("Playwright", "", None, node.state == "ok", "browser", "The browser Arnold works in", lambda n=node: self._go(n.target)))
        for text, action in node.actions:
            if isinstance(action, dict):
                holder.addWidget(Bubble(text, sign="search", on_click=lambda a=action: self._go(a)))
        self._add(holder)

    def _unfold(self) -> None:
        self.all_parts = not self.all_parts
        self._again()

    def _pick(self, node_id: str, choice) -> None:
        ok, message = model_choices.choose(self.s, node_id, choice)
        if not ok:
            self.column.add(label(message, "error"))
        else:
            self.build()
        self.anim.go("tall", float(self._wanted()), 220, EASE_OUT)

    def _go(self, target: dict) -> None:
        self.close_sheet()
        self.navigate.emit(dict(target))

    def _details(self) -> None:
        self.close_sheet()
        self.details.emit()


__all__ = ["Bubble", "ModelBubble", "ModelSheet"]
