"""Window chrome: icon buttons, the navigation rail and the header.

Buttons respond on the next frame: hover eases in, a press darkens and compresses the icon
to 0.97 (hit box fixed), release restores over ~160 ms; all of it interruptible. The rail's
selection highlight is one spring that slides between items and retargets mid-flight on rapid
selection. Status text is always the real state (no "Thinking. Analyzing. Connecting.").
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QKeyEvent, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QFrame, QHBoxLayout, QLabel, QSizePolicy,
                               QVBoxLayout, QWidget)

from . import icons, motion, theme
from .animated import Anim, ms
from .tuning import T


_KEYBOARD_REASONS = (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason,
                     Qt.FocusReason.ShortcutFocusReason)


class _KeyboardFocus:
    """Focus rings only for keyboard focus (a click or the start-up focus shows none)."""

    _kb_focus = False

    def focusInEvent(self, event) -> None:  # noqa: N802
        self._kb_focus = event.reason() in _KEYBOARD_REASONS
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        self._kb_focus = False
        super().focusOutEvent(event)
        self.update()


def _mixc(a: str | QColor, b: str | QColor, t: float) -> QColor:
    a, b = QColor(a), QColor(b)
    t = max(0.0, min(1.0, t))
    return QColor.fromRgbF(a.redF() + (b.redF() - a.redF()) * t, a.greenF() + (b.greenF() - a.greenF()) * t,
                           a.blueF() + (b.blueF() - a.blueF()) * t, a.alphaF() + (b.alphaF() - a.alphaF()) * t)


class IconButton(_KeyboardFocus, QAbstractButton):
    """Stroke icon (+ optional label below) with hover/press feedback."""

    def __init__(self, icon_name: str, tooltip: str = "", label: str = "", size: QSize = QSize(36, 36),
                 parent: Optional[QWidget] = None, danger_hover: bool = False) -> None:
        super().__init__(parent)
        self.icon_name = icon_name
        self.label = label
        self.danger_hover = danger_hover
        self.draw_checked_bg = True
        self.active_tint: Optional[str] = None       # e.g. the mic while recording
        self.setFixedSize(size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        if tooltip:
            self.setToolTip(tooltip)
        self.setAccessibleName(tooltip or label or icon_name)
        self.anim = Anim(self)
        self.anim.track("hover")
        self.anim.track("press")
        self.anim.track("checked")
        self.toggled.connect(lambda on: self.anim.go("checked", 1.0 if on else 0.0, T.motion.hover_ms))

    def set_icon(self, name: str) -> None:
        if name != self.icon_name:
            self.icon_name = name
            self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self.anim.go("hover", 1.0, T.motion.hover_ms, motion.RELEASE)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.anim.go("hover", 0.0, T.motion.hover_ms, motion.RELEASE)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self.anim.go("press", 1.0, T.motion.press_ms, motion.PRESS)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self.anim.go("press", 0.0, T.motion.release_ms, motion.RELEASE)
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
            return
        super().keyPressEvent(event)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.size()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        hover, press = self.anim.value("hover"), self.anim.value("press")
        checked = self.anim.value("checked") if self.draw_checked_bg else 0.0
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        bg = QColor(theme.RAISED)
        bg.setAlphaF(0.0)
        if self.danger_hover:
            bg = _mixc(bg, QColor("#3A1C19"), hover)
        else:
            bg = _mixc(bg, QColor(theme.RAISED), hover * 0.9)
        bg = _mixc(bg, QColor(theme.SELECTED), checked)
        bg = _mixc(bg, QColor("#11161C"), press * 0.6)
        if bg.alphaF() > 0.01:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(r, 10, 10)
        if self._kb_focus and self.hasFocus():
            pen = QPen(QColor(theme.FOCUS))
            pen.setWidthF(1.0)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r, 10, 10)
        base = QColor(theme.TEXT_2) if self.isEnabled() else QColor(theme.FAINT)
        color = _mixc(base, QColor(theme.TEXT), max(hover, checked))
        if self.active_tint:
            color = QColor(self.active_tint)
        scale = 1.0 - (1.0 - T.motion.press_scale) * press
        if self.label:
            icon_box = QRectF(0, 7, self.width(), 22)
            p.save()
            p.translate(icon_box.center())
            p.scale(scale, scale)
            p.translate(-icon_box.center())
            icons.paint(p, self.icon_name, QRectF(icon_box.center().x() - 11, icon_box.y(), 22, 22), color, 1.4)
            p.restore()
            font = theme.ui_font(11, QFont.Weight.Medium if checked > 0.5 else QFont.Weight.Normal)
            p.setFont(font)
            p.setPen(color)
            p.drawText(QRectF(0, 32, self.width(), 18), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                       self.label)
        else:
            side = min(self.width(), self.height()) * 0.56
            box = QRectF(0, 0, side, side)
            box.moveCenter(QRectF(self.rect()).center())
            p.translate(box.center())
            p.scale(scale, scale)
            p.translate(-box.center())
            icons.paint(p, self.icon_name, box, color, 1.5)


class NavRail(QWidget):
    """Slim icon rail. Selection = one spring-driven highlight with a narrow cyan edge."""

    selected = Signal(str)

    def __init__(self, items: list[tuple[str, str, str]], bottom: list[tuple[str, str, str]],
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("rail")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.buttons: dict[str, IconButton] = {}
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self._box = QVBoxLayout(self)
        self._box.setContentsMargins(8, 14, 8, 12)
        self._box.setSpacing(6)
        for key, icon, label in items:
            self._box.addWidget(self._make(key, icon, label), 0, Qt.AlignmentFlag.AlignHCenter)
        self._box.addStretch(1)
        self._rule_y = 0
        for key, icon, label, *caption in bottom:
            if caption:                  # a small caption under the icon (the version on the Logs button)
                b = self._make(key, icon, caption[0])
                b.setToolTip(f"{label} · Arnold {caption[0]}")
                b.setAccessibleName(f"{label}, Arnold {caption[0]}")
            else:
                b = self._make(key, icon, label, show_label=False)
            self._box.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
        self.current = ""
        self.compact = False
        self.anim = Anim(self)
        self.spring = self.anim.spring("y", 0.0, T.motion.nav_settle_s)
        self.anim.spring("h", 0.0, T.motion.nav_settle_s)
        self.anim.track("alpha", 0.0)

    def _make(self, key: str, icon: str, label: str, show_label: bool = True) -> IconButton:
        b = IconButton(icon, label, label if show_label else "",
                       QSize(68, 62) if show_label else QSize(44, 40), self)
        b.setCheckable(True)
        b.draw_checked_bg = False       # the rail draws the moving selection
        b.clicked.connect(lambda _c=False, k=key: self.select(k, emit=True))
        self.group.addButton(b)
        self.buttons[key] = b
        return b

    def set_compact(self, compact: bool) -> None:
        if compact == self.compact:
            return
        self.compact = compact
        for b in self.buttons.values():
            if b.label or b.property("full_label"):
                if compact:
                    b.setProperty("full_label", b.label)
                    b.label = ""
                    b.setFixedSize(QSize(44, 42))
                else:
                    b.label = b.property("full_label") or b.label
                    b.setFixedSize(QSize(68, 62))
        self.updateGeometry()
        self._retarget(animated=False)

    def select(self, key: str, emit: bool = False, animated: bool = True) -> None:
        if key not in self.buttons:
            return
        self.buttons[key].setChecked(True)
        self.current = key
        self._retarget(animated)
        if emit:
            self.selected.emit(key)

    def _retarget(self, animated: bool = True) -> None:
        b = self.buttons.get(self.current)
        if b is None:
            return
        now = motion.clock()
        geo = b.geometry()
        y, h = self.anim.springs["y"], self.anim.springs["h"]
        if not animated or self.anim.value("alpha") < 0.01 or geo.height() <= 0:
            y.jump(geo.y(), now)
            h.jump(geo.height(), now)
            self.anim.track("alpha").set(1.0)
            self.update()
        else:
            y.set_target(now, geo.y())
            h.set_target(now, geo.height())
            self.anim.kick()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._retarget(animated=False)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._retarget(animated=False)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(theme.RAIL))
        p.setPen(QColor(theme.HAIRLINE_SOFT))
        p.drawLine(self.width() - 1, 0, self.width() - 1, self.height())
        if self.buttons.get(self.current) is None:
            return
        y, h = self.anim.springs["y"].x, self.anim.springs["h"].x
        if h <= 0:
            return
        rect = QRectF(6, y, self.width() - 13, h)
        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, QColor("#1D2C38"))
        grad.setColorAt(1.0, QColor("#141D25"))
        p.setPen(QPen(QColor(theme.SELECTED_EDGE), 1.0))
        p.setBrush(grad)
        p.drawRoundedRect(rect, 11, 11)
        edge = QRectF(rect.x() + 0.5, rect.y() + 12, 2.0, max(0.0, rect.height() - 24))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.FOCUS))
        p.drawRoundedRect(edge, 1, 1)


class StatusDot(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(10, 10)
        self.color = QColor(theme.FAINT)

    def set_color(self, color: str) -> None:
        if QColor(color) != self.color:
            self.color = QColor(color)
            self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self.color)
        p.drawEllipse(QPointF(5, 5), 3, 3)


class WebSearchSwitch(_KeyboardFocus, QAbstractButton):
    """The header's "Web search" switch: may the models look things up on the web this session?
    Off at every start (never saved); the composer, Settings and the chat follow it."""

    ON = "#38BDF8"

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setFixedSize(158, 34)
        self.setAccessibleName("Web search")
        self.anim = Anim(self)
        self.anim.track("hover")
        self.anim.track("on")
        self.toggled.connect(self._on_toggled)
        self._on_toggled(False)

    def _on_toggled(self, on: bool) -> None:
        self.anim.go("on", 1.0 if on else 0.0, 240, motion.RELEASE)
        self.setToolTip("Web search is on: questions about live facts are looked up (Settings → Web search "
                        "chooses where). Click to turn it off." if on else
                        "Web search is off: models answer from what they know, and Arnold asks before a question "
                        "that needs live facts. Click to turn it on for this session.")

    def enterEvent(self, event) -> None:  # noqa: N802
        self.anim.go("hover", 1.0, T.motion.hover_ms, motion.RELEASE)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.anim.go("hover", 0.0, T.motion.hover_ms, motion.RELEASE)
        super().leaveEvent(event)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on, hover = self.anim.value("on"), self.anim.value("hover")
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        edge = QColor(theme.HAIRLINE)
        if on > 0:
            tint = QColor(self.ON)
            edge = QColor(int(edge.red() + (tint.red() - edge.red()) * on * 0.55),
                          int(edge.green() + (tint.green() - edge.green()) * on * 0.55),
                          int(edge.blue() + (tint.blue() - edge.blue()) * on * 0.55))
        fill = QColor(theme.RAISED)
        fill.setAlphaF(0.35 + 0.4 * hover)
        p.setPen(QPen(edge, 1))
        p.setBrush(fill)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        color = theme.TEXT if on > 0.5 else theme.TEXT_2
        icons.icon("globe", self.ON if on > 0.5 else theme.MUTED, 16).paint(p, 12, 9, 16, 16)
        p.setPen(QColor(color))
        p.setFont(theme.ui_font(13))
        p.drawText(QRectF(34, 0, 84, r.height()), Qt.AlignmentFlag.AlignVCenter, "Web search")
        track = QRectF(self.width() - 42, 10, 28, 15)
        off_c, on_c = QColor("#2A323B"), QColor(self.ON)
        mix = QColor(int(off_c.red() + (on_c.red() - off_c.red()) * on),
                     int(off_c.green() + (on_c.green() - off_c.green()) * on),
                     int(off_c.blue() + (on_c.blue() - off_c.blue()) * on))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(mix)
        p.drawRoundedRect(track, 7.5, 7.5)
        p.setBrush(QColor(theme.TEXT))
        x = track.left() + 7.5 + (track.width() - 15) * on
        p.drawEllipse(QPointF(x, track.center().y()), 5.5, 5.5)
        if self.hasFocus():
            p.setPen(QPen(QColor(theme.FOCUS), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), r.height() / 2 - 1, r.height() / 2 - 1)


class Header(QWidget):
    """Mark, wordmark, truthful status; mic/stop, chat toggle; window controls when frameless."""

    status_clicked = Signal()

    def __init__(self, name: str, parent: Optional[QWidget] = None, window_controls: bool = True) -> None:
        super().__init__(parent)
        self.setFixedHeight(T.layout.header_h)
        self.name = name
        box = QHBoxLayout(self)
        box.setContentsMargins(20, 0, 12, 0)
        box.setSpacing(10)
        self.mark = _Mark(self)
        box.addWidget(self.mark)
        self.wordmark = QLabel(name)
        self.wordmark.setFont(theme.ui_font(20, QFont.Weight.Normal))
        self.wordmark.setStyleSheet(f"color: {theme.TEXT};")
        box.addWidget(self.wordmark)
        box.addSpacing(14)
        self.status_button = _StatusButton(self)
        self.status_button.clicked.connect(self.status_clicked.emit)
        box.addWidget(self.status_button)
        box.addStretch(1)
        self.activity = QLabel("")
        self.activity.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px;")
        box.addWidget(self.activity)
        box.addSpacing(8)
        self.mic = IconButton("mic", "Talk to Arnold (Ctrl+Space)", size=QSize(38, 38))
        self.stop = IconButton("stop", "Stop (Esc)", size=QSize(38, 38))
        self.stop.hide()
        self.chat = IconButton("chat", "Chat (Ctrl+J)", size=QSize(38, 38))
        self.chat.setCheckable(True)
        self.bell = BellButton()
        self.web = WebSearchSwitch()
        box.addWidget(self.web)
        box.addSpacing(6)
        for b in (self.bell, self.mic, self.stop, self.chat):
            box.addWidget(b)
        self.window_buttons: list[IconButton] = []
        if window_controls:
            box.addSpacing(10)
            self.btn_min = IconButton("minimize", "Minimize", size=QSize(42, 36))
            self.btn_max = IconButton("maximize", "Maximize", size=QSize(42, 36))
            self.btn_close = IconButton("close", "Close", size=QSize(42, 36), danger_hover=True)
            for b in (self.btn_min, self.btn_max, self.btn_close):
                b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                box.addWidget(b)
                self.window_buttons.append(b)

    def interactive_at(self, pos) -> bool:
        """True where a click belongs to a control (elsewhere the header drags the window)."""
        child = self.childAt(pos)
        return isinstance(child, (QAbstractButton,)) or (child is not None and child.parent() is self.status_button)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(theme.HEADER))
        p.setPen(QColor(theme.HAIRLINE_SOFT))
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)


class _Mark(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(30, 30)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        icons.paint_mark(p, QRectF(2, 3, 26, 24), QColor(theme.TEXT))


class _StatusButton(_KeyboardFocus, QAbstractButton):
    """'● Ready · model' — opens the status details (every subsystem, real states)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.text_value = ""
        self.color = QColor(theme.FAINT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(30)
        self.anim = Anim(self)
        self.anim.track("hover")

    def set_status(self, text: str, color: str) -> None:
        if text != self.text_value or QColor(color) != self.color:
            self.text_value, self.color = text, QColor(color)
            self.setAccessibleName(f"Status: {text}")
            self.updateGeometry()
            self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        fm = QFontMetricsF(theme.ui_font(13))
        return QSize(int(fm.horizontalAdvance(self.text_value)) + 34, 30)

    def enterEvent(self, e) -> None:  # noqa: N802
        self.anim.go("hover", 1.0, T.motion.hover_ms, motion.RELEASE)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: N802
        self.anim.go("hover", 0.0, T.motion.hover_ms, motion.RELEASE)
        super().leaveEvent(e)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        hover = self.anim.value("hover")
        if hover > 0.01:
            bg = QColor(theme.RAISED)
            bg.setAlphaF(0.8 * hover)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0, 2, 0, -2), 8, 8)
        if self._kb_focus and self.hasFocus():
            p.setPen(QPen(QColor(theme.FOCUS), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5), 8, 8)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self.color)
        p.drawEllipse(QPointF(12, self.height() / 2), 3, 3)
        p.setFont(theme.ui_font(13))
        p.setPen(_mixc(theme.TEXT_2, theme.TEXT, hover))
        p.drawText(QRectF(22, 0, self.width() - 22, self.height()), Qt.AlignmentFlag.AlignVCenter, self.text_value)


class StatusPanel(QFrame):
    """Details behind the header status: one truthful line per subsystem."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("statusPanel")
        self.setStyleSheet(f"QFrame#statusPanel {{ background: #11161C; border: 1px solid {theme.HAIRLINE}; "
                           f"border-radius: 12px; }} QLabel {{ color: {theme.TEXT_2}; font-size: 13px; }}")
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 14, 16, 14)
        box.setSpacing(7)
        self.reasoning = QLabel()
        self.decision = QLabel()
        self.browser = QLabel()
        self.voice = QLabel()
        self.download = QLabel()
        self.perf = QLabel()
        self.perf.setStyleSheet(f"color: {theme.FAINT}; font-size: 12px;")
        for w in (self.reasoning, self.decision, self.browser, self.voice, self.download, self.perf):
            w.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            box.addWidget(w)
        self.setMinimumWidth(340)


_LEVEL_COLORS = {"error": theme.ERROR_TEXT, "warning": theme.WARN, "success": theme.CONNECTED,
                 "info": theme.MUTED}


class BellButton(IconButton):
    """The notifications button: a small dot in the worst unread level's colour."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__("bell", "Notifications", size=QSize(38, 38), parent=parent)
        self.badge = ""          # "" (none) or a notice level

    def set_badge(self, level: str, count: int) -> None:
        self.badge = level if count else ""
        self.setToolTip(f"Notifications ({count} unread)" if count else "Notifications")
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        if not self.badge:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(theme.HEADER), 2.0))
        p.setBrush(QColor(_LEVEL_COLORS.get(self.badge, theme.MUTED)))
        p.drawEllipse(QPointF(self.width() * 0.68, self.height() * 0.30), 4.2, 4.2)


def _ago(ts: float, now: float) -> str:
    s = max(0, int(now - ts))
    if s < 60:
        return "now"
    if s < 3600:
        return f"{s // 60} min ago"
    if s < 86400:
        return f"{s // 3600} h ago"
    return f"{s // 86400} d ago"


class NotificationsPanel(QFrame):
    """Popup list behind the bell: newest first, one row per notice. A notice with a target shows
    its action ("Configure →", "Fix in Settings →"): ``act`` carries the target to the window."""

    act = Signal(dict)

    def __init__(self, center, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent, Qt.WindowType.Popup)
        from PySide6.QtWidgets import QPushButton, QScrollArea
        self.center = center
        self.setObjectName("noticePanel")
        self.setStyleSheet(f"QFrame#noticePanel {{ background: #11161C; border: 1px solid {theme.HAIRLINE}; "
                           f"border-radius: 16px; }}")
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 14, 10, 14)
        box.setSpacing(10)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 6, 0)
        title = QLabel("Notifications")
        title.setFont(theme.ui_font(15, QFont.Weight.Medium))
        title.setStyleSheet(f"color: {theme.TEXT};")
        self.btn_clear = QPushButton("Clear")
        self.btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_clear.clicked.connect(self._clear)
        top.addWidget(title)
        top.addStretch(1)
        top.addWidget(self.btn_clear)
        box.addLayout(top)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.body = QWidget()
        self.body.setStyleSheet("background: transparent;")
        self.rows = QVBoxLayout(self.body)
        self.rows.setContentsMargins(0, 0, 8, 0)
        self.rows.setSpacing(4)
        self.scroll.setWidget(self.body)
        box.addWidget(self.scroll, 1)
        self.setFixedWidth(380)

    def hideEvent(self, event) -> None:  # noqa: N802
        self.center.mark_all_read()          # seen once the list was open
        super().hideEvent(event)

    def _act(self, target: dict) -> None:
        self.hide()
        self.act.emit(target)

    def _clear(self) -> None:
        self.center.clear()
        self.rebuild()

    def rebuild(self) -> None:
        import time as _time

        from PySide6.QtWidgets import QPushButton
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        items = self.center.items()
        now = _time.time()
        if not items:
            empty = QLabel("Nothing new. Model, download, network and voice events appear here.")
            empty.setWordWrap(True)
            empty.setStyleSheet(f"color: {theme.MUTED}; font-size: 13px; padding: 10px 2px;")
            self.rows.addWidget(empty)
        for n in items[:60]:
            row = QFrame()
            row.setObjectName("noticeRow")
            unread = "" if n.read else f"background: {theme.RAISED};"
            row.setStyleSheet(f"QFrame#noticeRow {{ border-radius: 10px; {unread} }}")
            grid = QHBoxLayout(row)
            grid.setContentsMargins(10, 8, 10, 8)
            grid.setSpacing(10)
            dot = StatusDot()
            dot.set_color(_LEVEL_COLORS.get(n.level, theme.MUTED))
            grid.addWidget(dot, 0, Qt.AlignmentFlag.AlignTop)
            text = QVBoxLayout()
            text.setSpacing(2)
            head = QLabel(n.title + (f"  ×{n.count}" if n.count > 1 else ""))
            head.setWordWrap(True)
            head.setStyleSheet(f"color: {theme.TEXT}; font-size: 13px;")
            text.addWidget(head)
            if n.detail:
                detail = QLabel(n.detail)
                detail.setWordWrap(True)
                detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                detail.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px;")
                text.addWidget(detail)
            when = QLabel(f"{n.source} · {_ago(n.ts, now)}")
            when.setStyleSheet(f"color: {theme.FAINT}; font-size: 11px;")
            text.addWidget(when)
            if n.target:
                go = QPushButton(f"{n.target.get('action') or 'Open'} →")
                go.setProperty("variant", "link")
                go.setCursor(Qt.CursorShape.PointingHandCursor)
                go.clicked.connect(lambda _c=False, t=dict(n.target): self._act(t))
                text.addWidget(go, 0, Qt.AlignmentFlag.AlignLeft)
            grid.addLayout(text, 1)
            self.rows.addWidget(row)
        self.rows.addStretch(1)
        self.btn_clear.setEnabled(bool(items))
        rows_h = min(440, max(80, self.body.sizeHint().height() + 8))
        self.scroll.setFixedHeight(rows_h)
        self.adjustSize()
