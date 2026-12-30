"""Rows of a list whose text has a first line and smaller words under it.

An item keeps plain text ("what it is, newline, the details"), so screen readers, search and the
code around it need nothing new; ``two_lines(list)`` only changes how it is drawn: the first line
in the body's size and ink, everything after the first line break small and quiet, both wrapped to
the list's width.
"""
from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import QListWidget, QStyle, QStyledItemDelegate, QStyleOptionViewItem

from . import theme

SIDE, TOP, BETWEEN = 12, 9, 3


def _wrap(fm: QFontMetrics, text: str, width: int) -> int:
    """Lines break between words; inside one only when it is wider than the whole line (a path, a link)."""
    whole = max((fm.horizontalAdvance(w) for w in text.split()), default=0) <= width
    return int(Qt.TextFlag.TextWordWrap if whole else Qt.TextFlag.TextWordWrap | Qt.TextFlag.TextWrapAnywhere)


class TwoLines(QStyledItemDelegate):
    def __init__(self, parent: QListWidget) -> None:
        super().__init__(parent)
        self.first, self.rest = theme.ui_font(theme.BODY), theme.ui_font(theme.SMALL)
        self.strong = theme.ui_font(theme.BODY, QFont.Weight.Medium)

    def _parts(self, index) -> tuple[str, str]:
        head, _, tail = str(index.data(Qt.ItemDataRole.DisplayRole) or "").partition("\n")
        return head.strip(), tail.strip()

    def _heights(self, index, width: int) -> tuple[int, int]:
        head, tail = self._parts(index)
        room = QRect(0, 0, max(40, width - 2 * SIDE), 10000)
        one, two = QFontMetrics(self.first), QFontMetrics(self.rest)
        a = one.boundingRect(room, _wrap(one, head, room.width()), head).height()
        return a, two.boundingRect(room, _wrap(two, tail, room.width()), tail).height() if tail else 0

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:  # noqa: N802
        view = self.parent()
        width = view.viewport().width() if isinstance(view, QListWidget) else option.rect.width()
        a, b = self._heights(index, width)
        return QSize(max(80, width - 2), 2 * TOP + a + (BETWEEN + b if b else 0) + 2)

    def paint(self, p: QPainter, option: QStyleOptionViewItem, index) -> None:
        live = bool(index.flags() & Qt.ItemFlag.ItemIsEnabled)
        chosen = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = live and bool(option.state & QStyle.StateFlag.State_MouseOver)
        r = option.rect.adjusted(0, 1, 0, -1)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if chosen or hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.SELECTED if chosen else "#131A21"))
            p.drawRoundedRect(r, theme.R_MARK, theme.R_MARK)
        head, tail = self._parts(index)
        a, b = self._heights(index, option.rect.width())
        at = QRect(r.left() + SIDE, r.top() + TOP, r.width() - 2 * SIDE, a + 2)
        p.setFont(self.first)
        p.setPen(QColor(theme.TEXT if live else theme.MUTED))
        p.drawText(at, _wrap(p.fontMetrics(), head, at.width()), head)
        if tail:
            p.setFont(self.rest)
            p.setPen(QColor(theme.TEXT_2 if chosen else theme.MUTED))
            p.drawText(QRect(at.left(), at.top() + a + BETWEEN, at.width(), b + 2), _wrap(p.fontMetrics(), tail, at.width()), tail)
        p.restore()


def two_lines(widget: QListWidget) -> QListWidget:
    widget.setItemDelegate(TwoLines(widget))
    widget.setWordWrap(True)
    widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    widget.setResizeMode(QListWidget.ResizeMode.Adjust)            # a new width: new heights
    widget.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
    return widget


def nothing_to_scroll(widget: QListWidget, empty: bool) -> None:
    """A list that only says that it is empty has no scroll bar, however low the window makes it."""
    policy = Qt.ScrollBarPolicy
    widget.setVerticalScrollBarPolicy(policy.ScrollBarAlwaysOff if empty else policy.ScrollBarAsNeeded)
