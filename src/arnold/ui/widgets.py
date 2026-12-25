"""Small reusable widgets and helpers shared by all pages."""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLayout, QPushButton, QScrollArea, QSizePolicy,
                               QVBoxLayout, QWidget)

from . import theme


class _WrapLabel(QLabel):
    """A word-wrapped label that reports the height its text needs at the width it has (0.44). A plain QLabel
    reports the height of a narrow guess, and inside a scrolling column nothing asks again at the real width:
    Settings' notes sat in rows four to six times taller than their text."""

    def _fit(self, hint: QSize) -> QSize:
        if self.wordWrap() and self.width() > 0:
            hint.setHeight(self.heightForWidth(self.width()))
        return hint

    def sizeHint(self) -> QSize:  # noqa: N802
        return self._fit(super().sizeHint())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self._fit(super().minimumSizeHint())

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
        self.setProperty("role", "pill")
        self.set(text, state)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

    def set(self, text: str, state: str) -> None:
        self.setText(text)
        if self.property("state") != state:
            self.setProperty("state", state)
            theme.repolish(self)


class Card(QFrame):
    def __init__(self, parent: Optional[QWidget] = None, horizontal: bool = False, margins: int = 14,
                 spacing: int = 8) -> None:
        super().__init__(parent)
        self.setProperty("role", "card")
        self.box = QHBoxLayout(self) if horizontal else QVBoxLayout(self)
        self.box.setContentsMargins(margins, margins, margins, margins)
        self.box.setSpacing(spacing)


class _ColumnBody(QWidget):
    """The scrolled body. Its height is what its children need at the width it has now: word-wrapped
    text reports a minimum height measured at a narrower width, and once the pane widened that stale
    minimum left blank space under the last message, so "scroll to the end" showed nothing."""

    def _fitted(self, hint: QSize) -> QSize:
        h = self.heightForWidth(self.width()) if self.width() > 0 else -1
        return QSize(hint.width(), h) if h >= 0 else hint

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self._fitted(super().minimumSizeHint())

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
    box.setContentsMargins(0, 0, 0, 4)
    box.setSpacing(2)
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
