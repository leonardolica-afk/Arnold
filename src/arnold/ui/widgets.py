"""Small reusable widgets and helpers shared by all pages."""
from __future__ import annotations

import html
from typing import Callable, Optional

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtGui import Qt as GuiQt
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QLayout, QPushButton, QScrollArea, QSizePolicy,
                               QStyle, QStyleOptionComboBox, QStylePainter, QToolTip, QVBoxLayout, QWidget)

from . import theme


def text_label(text: str = "", parent: Optional[QWidget] = None) -> QLabel:
    """A label that shows letters as letters. A bare ``QLabel`` takes words that look like HTML for HTML, and opens the file a picture in
    them names: a page title could make Windows sign in to a stranger's computer (\\\\server\\share). No bare one is made anywhere
    (``tests/test_attacks.py``)."""
    widget = QLabel(text, parent)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    return widget


def as_text(text: str) -> str:
    """Words from outside for a tooltip or a message box, which guess like a bare label: what looks like HTML is shown as it is written."""
    text = str(text)
    return "<qt>" + html.escape(text).replace("\n", "<br>") + "</qt>" if GuiQt.mightBeRichText(text) else text


def harmless(markdown: str) -> str:
    """Markdown from outside without its pictures and HTML: both name files and addresses."""
    return markdown.replace("![", "[").replace("<", "&lt;")


class _WrapLabel(QLabel):
    """A word-wrapped label that reports the height its text needs at the width it has (0.44). A plain QLabel
    reports the height of a narrow guess, and inside a scrolling column nothing asks again at the real width:
    Settings' notes sat in rows four to six times taller than their text."""

    on_text = None                       # called with "are there any words?" (forms.py: an empty note leaves)

    def setText(self, text: str) -> None:  # noqa: N802
        super().setText(text)
        if self.on_text is not None:
            self.on_text(bool(text))

    def _fit(self, hint: QSize, most: int = 1 << 20) -> QSize:
        if self.wordWrap():
            hint.setWidth(min(hint.width(), most))
            if self.width() > 0:
                hint.setHeight(self.heightForWidth(self.width()))
        return hint

    def sizeHint(self) -> QSize:  # noqa: N802
        return self._fit(super().sizeHint())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self._fit(super().minimumSizeHint(), 240)     # one endless word (a path) must not widen a page

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self.wordWrap() and event.size().width() != event.oldSize().width():
            self.updateGeometry()                    # a new width: a new height (the width never depends on it)


def label(text: str = "", role: Optional[str] = None, wrap: bool = True, selectable: bool = False,
          rich: bool = False) -> QLabel:
    widget = _WrapLabel(text) if wrap else QLabel(text)
    if role:
        widget.setProperty("role", role)
    widget.setWordWrap(wrap)
    widget.setTextFormat(Qt.TextFormat.RichText if rich else Qt.TextFormat.PlainText)
    if selectable:
        widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    if rich:
        widget.setOpenExternalLinks(False)
    return widget


class OneLine(QLabel):
    """A path, an id or a checksum on one line: too long, its middle gives way. The whole text is in the
    tooltip, and a click copies it."""

    def __init__(self, text: str = "", role: Optional[str] = "muted",
                 cut: Qt.TextElideMode = Qt.TextElideMode.ElideMiddle) -> None:
        super().__init__()
        self.cut = cut
        if role:
            self.setProperty("role", role)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self.whole = ""
        self.setText(text)

    def setText(self, text: str) -> None:  # noqa: N802
        self.whole = text
        self.setAccessibleName(text)
        self.setToolTip(as_text(f"{text}\nClick to copy.") if text else "")
        self._fit()
        self.updateGeometry()

    def _fit(self) -> None:
        room = self.contentsRect().width()
        super().setText(self.fontMetrics().elidedText(self.whole, self.cut, room) if room > 0 else self.whole)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.fontMetrics().horizontalAdvance(self.whole) + 4, self.fontMetrics().height() + 2)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(min(110, self.sizeHint().width()), self.sizeHint().height())

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._fit()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()) and self.whole:
            QGuiApplication.clipboard().setText(self.whole)
            QToolTip.showText(event.globalPosition().toPoint(), "Copied", self)
        super().mouseReleaseEvent(event)


class _Flow(QLayout):
    """Side by side while there is room, then on the next line."""

    def __init__(self, gap: int = 8) -> None:
        super().__init__()
        self._items: list = []
        self.setSpacing(gap)
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, i: int):  # noqa: N802
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i: int):  # noqa: N802
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._lay(QRect(0, 0, width, 0), False)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._lay(rect, True)

    def sizeHint(self) -> QSize:  # noqa: N802
        shown = [i.sizeHint() for i in self._items if not i.isEmpty()]
        return QSize(sum(s.width() for s in shown) + self.spacing() * max(0, len(shown) - 1), max((s.height() for s in shown), default=0))

    def minimumSize(self) -> QSize:  # noqa: N802
        shown = [i.minimumSize() for i in self._items if not i.isEmpty()]
        return QSize(max((s.width() for s in shown), default=0), max((s.height() for s in shown), default=0))

    def _lay(self, rect: QRect, place: bool) -> int:
        x, y, line, gap = rect.x(), rect.y(), 0, self.spacing()
        for item in self._items:
            if item.isEmpty():
                continue
            size = item.sizeHint()
            size.setWidth(min(size.width(), max(rect.width(), item.minimumSize().width())))
            if x > rect.x() and x + size.width() > rect.x() + rect.width():
                x, y, line = rect.x(), y + line + gap, 0
            if place:
                item.setGeometry(QRect(QPoint(x, y), size))
            x, line = x + size.width() + gap, max(line, size.height())
        return y + line - rect.y()


def flow(*widgets, spacing: int = 8) -> QLayout:
    """Buttons that break into a second line when the place is too narrow for one."""
    layout = _Flow(spacing)
    for widget in widgets:
        layout.addWidget(widget)
    return layout


SHORT = int(Qt.ItemDataRole.UserRole) + 7            # an item's words for the closed box, when the list says more


class Choice(QComboBox):
    """A combo box whose chosen words end in "…" when there is no room for them, instead of being cut."""

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QStylePainter(self)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        p.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, option)
        room = self.style().subControlRect(QStyle.ComplexControl.CC_ComboBox, option, QStyle.SubControl.SC_ComboBoxEditField, self).width()
        short = self.currentData(SHORT)
        option.currentText = option.fontMetrics.elidedText(short or option.currentText, Qt.TextElideMode.ElideRight, room - 6)
        p.drawControl(QStyle.ControlElement.CE_ComboBoxLabel, option)


def button(text: str, variant: Optional[str] = None, on_click: Optional[Callable] = None,
           tooltip: str = "") -> QPushButton:
    widget = QPushButton(text)
    if variant:
        widget.setProperty("variant", variant)
    if tooltip:
        widget.setToolTip(tooltip)
    if on_click is not None:
        widget.clicked.connect(lambda _checked=False: on_click())
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    return widget


class Pill(QLabel):
    """A small coloured status badge (state: ok/warn/bad/busy/idle)."""

    def __init__(self, text: str = "", state: str = "idle") -> None:
        super().__init__(text)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setProperty("role", "pill")
        self.set(text, state)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

    def set(self, text: str, state: str) -> None:
        self.setText(text)
        if self.property("state") != state:
            self.setProperty("state", state)
            theme.repolish(self)


class Card(QFrame):
    def __init__(self, parent: Optional[QWidget] = None, horizontal: bool = False, margins: int = 16,
                 spacing: int = 8) -> None:
        super().__init__(parent)
        self.setProperty("role", "card")
        self.box = QHBoxLayout(self) if horizontal else QVBoxLayout(self)
        self.box.setContentsMargins(margins, margins, margins, margins)
        self.box.setSpacing(spacing)


class _ColumnBody(QWidget):
    """The scrolled body. Its height is what its children need at the width it has now: word-wrapped
    text reports a minimum height measured at a narrower width, and once the pane widened that stale
    minimum left blank space under the last message, so "scroll to the end" showed nothing.
    Its width is the column's, whatever is in it: one name that cannot be broken used to widen the body, and since a column has
    no way to scroll sideways, the right end of everything in it was cut."""

    def _fitted(self, hint: QSize) -> QSize:
        h = self.heightForWidth(self.width()) if self.width() > 0 else -1
        return QSize(hint.width(), h) if h >= 0 else hint

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(0, self._fitted(super().minimumSizeHint()).height())

    def sizeHint(self) -> QSize:  # noqa: N802
        return self._fitted(super().sizeHint())


class ScrollColumn(QScrollArea):
    """A vertically scrolling column; add widgets to ``.box``. ``width_changed`` reports the
    viewport width (what content may use) so children can size from it, not from themselves."""

    width_changed = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None, spacing: int = 10, margins: int = 0) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.body = _ColumnBody()
        self.body.setObjectName("scrollBody")
        self.box = QVBoxLayout(self.body)
        self.box.setContentsMargins(margins, margins, margins, margins)
        self.box.setSpacing(spacing)
        self.box.addStretch(1)
        self.setWidget(self.body)

    def add(self, item) -> None:
        """Append a widget or a layout above the trailing stretch."""
        if isinstance(item, QLayout):
            self.box.insertLayout(self.box.count() - 1, item)
        else:
            self.box.insertWidget(self.box.count() - 1, item)

    def clear(self) -> None:
        while self.box.count() > 1:
            item = self.box.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()          # gone now, not when the deferred delete runs
                item.widget().deleteLater()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.width_changed.emit(self.viewport().width())

    def scroll_to_bottom(self) -> None:
        bar = self.verticalScrollBar()
        bar.setValue(bar.maximum())


def clear_layout(layout: QLayout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if item.widget() is not None:
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


def row(*widgets, spacing: int = 8, stretch_last: bool = False) -> QHBoxLayout:
    layout = QHBoxLayout()
    layout.setSpacing(spacing)
    for widget in widgets:
        if widget is None:
            layout.addStretch(1)
        elif isinstance(widget, QLayout):
            layout.addLayout(widget)
        else:
            layout.addWidget(widget)
    if stretch_last:
        layout.addStretch(1)
    return layout


def page_header(title: str, subtitle: str = "") -> QWidget:
    holder = QWidget()
    box = QVBoxLayout(holder)
    box.setContentsMargins(0, 0, 0, 6)
    box.setSpacing(4)
    box.addWidget(label(title, "title", wrap=False))
    if subtitle:
        box.addWidget(label(subtitle, "muted"))
    return holder


def format_duration(seconds: Optional[float]) -> str:
    if seconds is None:
        return "-"
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m {seconds % 60:02d}s"
    return f"{seconds // 3600}h {(seconds % 3600) // 60:02d}m"
