"""Forms: groups of rows, one setting a row, its name at the left and what changes it at the right.

    box = Group("Start-up and window")
    box.add("Open on start", combo)                 # a name and a control
    box.add("", SwitchRow("Remember the window"))   # a switch: the whole row turns it
    box.add("", label("what this means", "faint"))  # a note: belongs to the row above, no line between
    box.add("Notes", QPlainTextEdit())              # something tall goes under its name, as wide as the group

Rows are separated by a hairline, controls end on one edge, and every control of a kind has the same
size. A row goes away with its control (``hide()``) and a note with its last word.
"""
from __future__ import annotations

from typing import Optional, Union

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QAbstractSpinBox, QCheckBox, QComboBox, QGroupBox, QHBoxLayout, QLabel,
                               QLayout, QLineEdit, QPlainTextEdit, QProgressBar, QPushButton, QSizePolicy, QSlider,
                               QTextEdit, QVBoxLayout, QWidget)

from . import motion, theme
from .animated import Anim
from .switches import SWITCH, paint_switch
from .tuning import T
from .widgets import label

SIDE = theme.GAP_L                       # from the group's edge to its words
LEAST, FIELD, MOST = 180, 420, 480       # a choice is as wide as its words, between the first two; a line of text
NUMBER = 150                             # ... is FIELD wide, a number this, a value or a line with buttons at most MOST
NOTE = 96                                # what a note leaves free at the right, under the controls


class SwitchRow(QCheckBox):
    """A setting that is on or off: words at the left, the switch at the right, one big target."""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.anim = Anim(self)
        self.anim.track("on")
        self.anim.track("hover")
        self.toggled.connect(self._moved)

    def _moved(self, on: bool) -> None:
        if self.isVisible():
            self.anim.go("on", 1.0 if on else 0.0, 170, motion.RELEASE)

    def setChecked(self, on: bool) -> None:  # noqa: N802
        super().setChecked(on)
        if self.signalsBlocked():              # a setting that follows a change made elsewhere
            self._moved(on)

    def _words(self, width: int) -> QRect:
        room = max(80, width - SWITCH.width() - theme.GAP_L)
        return QFontMetrics(self.font()).boundingRect(QRect(0, 0, room, 2000), int(Qt.TextFlag.TextWordWrap), self.text())

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return max(SWITCH.height(), self._words(width).height())

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def sizeHint(self) -> QSize:  # noqa: N802
        width = self.width() if self.width() > 120 and self.isVisible() else 420
        return QSize(420, self.heightForWidth(width))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(180, self.heightForWidth(max(180, self.width())))

    def hitButton(self, pos: QPoint) -> bool:  # noqa: N802
        return self.rect().contains(pos)

    def enterEvent(self, event) -> None:  # noqa: N802
        self.anim.go("hover", 1.0, T.motion.hover_ms, motion.RELEASE)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.anim.go("hover", 0.0, T.motion.hover_ms, motion.RELEASE)
        super().leaveEvent(event)

    def showEvent(self, event) -> None:  # noqa: N802
        self.anim.track("on").set(1.0 if self.isChecked() else 0.0)
        super().showEvent(event)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(QColor(theme.TEXT if self.isEnabled() else theme.FAINT))
        room = max(80, self.width() - SWITCH.width() - theme.GAP_L)
        p.drawText(QRect(0, 0, room, self.height()), int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignVCenter), self.text())
        r = QRectF(self.width() - SWITCH.width(), (self.height() - SWITCH.height()) / 2, SWITCH.width(), SWITCH.height())
        paint_switch(p, r, self.anim.value("on"), self.isEnabled(), self.anim.value("hover"))
        if self.hasFocus() and self._keyed:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(theme.FOCUS), 1.2))
            p.drawRoundedRect(r.adjusted(-2.5, -2.5, 2.5, 2.5), 12.5, 12.5)

    _keyed = False

    def focusInEvent(self, event) -> None:  # noqa: N802
        self._keyed = event.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason,
                                                       Qt.FocusReason.ShortcutFocusReason)
        super().focusInEvent(event)


class Row(QWidget):
    """One line of a group. ``kind``: field, switch, note, wide or plain (buttons, a bar, a dial)."""

    def __init__(self, name: Union[str, QWidget], field, group: "Group") -> None:
        super().__init__(group)
        self.group = group
        self.field = field
        self.kind = self._kind(name, field)
        self.name: Optional[QLabel] = None
        inner: QLayout
        if self.kind == "field":
            inner = QHBoxLayout(self)
            inner.setSpacing(theme.GAP_XL)
            self.name = label(str(name))
            self.name.setStyleSheet(f"color: {theme.TEXT};")
            self.name.setMinimumWidth(130)
            inner.addWidget(self.name, 3)
            self._place(inner, field)
        else:
            inner = QVBoxLayout(self)
            inner.setSpacing(theme.GAP_S)
            if isinstance(name, str) and name:
                self.name = label(name)
                self.name.setStyleSheet(f"color: {theme.TEXT};")
                inner.addWidget(self.name)
            if isinstance(field, QLayout):
                inner.addLayout(field)
            else:
                inner.addWidget(field)
        top, bottom = {"note": (0, 12), "switch": (13, 13), "field": (8, 8)}.get(self.kind, (12, 12))
        inner.setContentsMargins(SIDE, top, SIDE + (NOTE if self.kind == "note" else 0), bottom)
        if isinstance(field, QWidget):
            if self.name is not None:
                self.name.setBuddy(field)
                if not field.accessibleName():
                    field.setAccessibleName(self.name.text())
            field.installEventFilter(self)
            if field.testAttribute(Qt.WidgetAttribute.WA_WState_ExplicitShowHide) and field.isHidden():
                self.hide()
            if isinstance(field, QLabel) and hasattr(field, "on_text") and field.property("role") != "pill":
                field.on_text = self.setVisible             # no words, no row
                if not field.text():
                    self.hide()

    @staticmethod
    def _kind(name, field) -> str:
        if isinstance(field, QCheckBox):
            return "switch"
        if isinstance(field, QLabel) and not name:
            return "note" if field.property("role") == "faint" else "plain"
        if isinstance(field, (QPlainTextEdit, QTextEdit, QAbstractItemView)):
            return "wide"
        return "field" if isinstance(name, str) and name else "plain"

    def _place(self, inner: QHBoxLayout, field) -> None:
        if isinstance(field, QLayout):
            holder = QWidget()
            field.setContentsMargins(0, 0, 0, 0)
            holder.setLayout(field)
            for i in range(field.count()):                  # "…, None" left room at the end: rows end at the right here
                item = field.itemAt(i)
                if item.spacerItem() is not None and i == field.count() - 1:
                    field.takeAt(i)
                    field.insertStretch(0, 1)
                    break
            holder.setMaximumWidth(MOST)
            inner.addWidget(holder, 5)
            return
        if isinstance(field, QAbstractSpinBox):
            words = getattr(field, "specialValueText", str)()
            field.setFixedWidth(max(NUMBER, field.fontMetrics().horizontalAdvance(words) + 78))
            inner.addWidget(field, 0)
        elif isinstance(field, QComboBox):
            field.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
            field.setMinimumWidth(LEAST)
            field.setMaximumWidth(FIELD)
            field.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            inner.addWidget(field, 0)
        elif isinstance(field, QLineEdit):
            field.setMinimumWidth(LEAST)
            field.setMaximumWidth(FIELD)
            field.setCursorPosition(0)                      # a long line shows how it begins
            inner.addWidget(field, 5)
        elif isinstance(field, QLabel) and field.property("role") != "pill":
            field.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            field.setMaximumWidth(MOST)
            inner.addWidget(field, 5)
        elif isinstance(field, (QSlider, QProgressBar)):
            field.setMaximumWidth(FIELD)
            inner.addWidget(field, 5)
        else:
            inner.addWidget(field, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if watched is self.field and self.kind != "note":
            if event.type() == QEvent.Type.HideToParent:
                self.hide()
            elif event.type() == QEvent.Type.ShowToParent:
                self.show()
        return False

    def paintEvent(self, _event) -> None:  # noqa: N802
        if self.kind == "note" or self.group.first_shown() is self:
            return
        p = QPainter(self)
        p.setPen(QColor(theme.HAIRLINE_SOFT))
        p.drawLine(SIDE, 0, self.width() - SIDE, 0)


class Group(QGroupBox):
    """A titled group of rows. ``addRow`` takes what a form layout takes."""

    def __init__(self, title: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(title, parent)
        self.setProperty("bare", not title)            # no title: no room kept for one
        self.rows: list[Row] = []
        self._box = QVBoxLayout(self)
        self._box.setContentsMargins(0, 0, 0, 0)
        self._box.setSpacing(0)

    def add(self, name, field=None) -> Row:
        if field is None:
            name, field = "", name
        row = Row(name, field, self)
        self.rows.append(row)
        self._box.addWidget(row)
        return row

    addRow = add                               # noqa: N815 - the name a QFormLayout gives it

    def first_shown(self) -> Optional[Row]:
        return next((r for r in self.rows if not r.isHidden()), None)
