"""Into which note a picture goes: the notes whose names fit, the ones touched last, or a new one."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from ..core import learn
from .widgets import button, label

SHOWN = 40


def fitting(notes: dict, about: str) -> list[str]:
    """The notes' paths: those that share words with ``about`` first, then the ones changed last."""
    asked = learn._stems(about)
    return sorted(notes, key=lambda p: (-len(asked & learn._stems(notes[p].name)), [-ord(c) for c in notes[p].updated], notes[p].name.lower()))


class KeepInNote(QDialog):
    chosen = Signal(str, str)                             # the note's path ("": a new one), the new one's name

    def __init__(self, vault, about: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.notes, self.about = dict(vault.index.notes) if vault.index is not None else {}, " ".join(about.split())
        self.setWindowTitle("Keep in a note")
        self.resize(440, 420)
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 18, 20, 18)
        box.setSpacing(10)
        what = label(f"\u201c{self.about}\u201d goes to the end of the note you choose, with its source.", "faint")
        what.setTextFormat(Qt.TextFormat.PlainText)
        box.addWidget(what)
        self.q = QLineEdit()
        self.q.setPlaceholderText("Find a note, or name a new one")
        self.q.setAccessibleName("Find a note, or name a new one")
        self.q.textChanged.connect(self._fill)
        self.q.returnPressed.connect(self._take)
        box.addWidget(self.q)
        self.list = QListWidget()
        self.list.setUniformItemSizes(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.list.itemDoubleClicked.connect(lambda _i: self._take())
        box.addWidget(self.list, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        no, self.yes = button("Cancel", None, self.reject), button("Keep it", "primary", self._take)
        no.setAutoDefault(False)
        self.yes.setAutoDefault(False)
        row.addWidget(no)
        row.addWidget(self.yes)
        box.addLayout(row)
        self._fill("")
        self.q.setFocus()

    def _fill(self, words: str) -> None:
        words = " ".join(words.split())
        low = words.lower()
        there = [p for p in fitting(self.notes, words or self.about) if low in f"{self.notes[p].name} {p}".lower()][:SHOWN]
        self.list.clear()
        new = words or self.about
        fits = bool(there) and (bool(words) or bool(learn._stems(new) & learn._stems(self.notes[there[0]].name)))
        fresh = bool(new) and not any(n.name.lower() == new.lower() for n in self.notes.values())
        if fresh and not fits:                             # no note is about this: a new one is the first choice, not some other note
            self._row(f"New note: {new}", "", "", new)
        for path in there:
            self._row(self.notes[path].name, path, path.rpartition("/")[0])
        if fresh and fits:
            self._row(f"New note: {new}", "", "", new)
        self.list.setCurrentRow(0)
        self.yes.setEnabled(self.list.count() > 0)

    def _row(self, words: str, path: str, folder: str, new: str = "") -> None:
        item = QListWidgetItem(words + (f"   \u00b7   {folder}" if folder else ""))
        item.setData(Qt.ItemDataRole.UserRole, (path, new))
        item.setSizeHint(QSize(0, 34))
        self.list.addItem(item)

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up) and self.list.count():
            self.list.setCurrentRow(max(0, min(self.list.count() - 1, self.list.currentRow() + (1 if e.key() == Qt.Key.Key_Down else -1))))
        else:
            super().keyPressEvent(e)

    def _take(self) -> None:
        item = self.list.currentItem()
        if item is not None:
            self.chosen.emit(*item.data(Qt.ItemDataRole.UserRole))
            self.accept()
