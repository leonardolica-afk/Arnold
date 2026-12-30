"""Pictures from the web for a note: Wikipedia's and Wikimedia's, looked for with words the owner sees and sends."""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QDialog, QGridLayout, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ..core.background import run_in_background
from ..visual import images
from .picture import Picture
from .widgets import ScrollColumn, button, label

COLUMNS, WIDE = 3, 640


class PictureSearch(QDialog):
    picked = Signal(object, str, str, str)                # the bytes, a name, a caption, where it is from

    def __init__(self, services, words: str = "", parent: Optional[QWidget] = None, look: Optional[Callable] = None) -> None:
        super().__init__(parent)
        self.s, self.look, self._run, self.found = services, look or images.wikimedia, 0, []
        self.setWindowTitle("A picture from the web")
        self.resize(WIDE, 520)
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 18, 20, 18)
        box.setSpacing(10)
        line = QHBoxLayout()
        self.q = QLineEdit(words)
        self.q.setPlaceholderText("What should it show?")
        self.q.setAccessibleName("What the picture should show")
        self.q.returnPressed.connect(self.search)
        line.addWidget(self.q, 1)
        self.go = button("Search", "primary", self.search)
        self.go.setAutoDefault(False)
        line.addWidget(self.go)
        box.addLayout(line)
        box.addWidget(label("These words, and nothing else, go to Wikipedia. Its pictures are free to use when their source is named; it is kept under the picture.", "faint"))
        self.say = label("", "muted")
        box.addWidget(self.say)
        self.allow = button("Switch web search on", None, self._allow)
        box.addWidget(self.allow, 0, Qt.AlignmentFlag.AlignLeft)
        self.column = ScrollColumn()
        self.grid = QGridLayout()
        self.grid.setSpacing(12)
        for k in range(COLUMNS):
            self.grid.setColumnStretch(k, 1)
        self.column.add(self.grid)
        box.addWidget(self.column, 1)
        self._ready()
        self.q.selectAll()

    @property
    def allowed(self) -> bool:
        return getattr(self.s, "web_search", None) is not False

    def _ready(self) -> None:
        self.allow.setVisible(not self.allowed)
        self.go.setEnabled(self.allowed)
        self.say.setText("" if self.allowed else "Web search is switched off, so nothing is asked of the web.")
        self.say.setVisible(not self.allowed)

    def _allow(self) -> None:
        self.s.set_web_search(True)
        self._ready()
        self.search()

    def search(self) -> None:
        words = " ".join(self.q.text().split())
        if not words or not self.allowed:
            return
        self._run += 1
        run, look = self._run, self.look
        self._clear()
        self.say.setText(f"Looking for \u201c{words}\u201d\u2026")
        self.say.show()
        lang = str(self.s.config.get("search.language", "en") or "en")

        def work():
            found, error = look(words, lang, 6)
            return [(x, QImage.fromData(images.redraw(x["bytes"], 640)[0])) for x in found if images.redraw(x["bytes"], 640)], error

        run_in_background(work, lambda got: self._show(run, *got), lambda e: self._show(run, [], f"The web could not be asked ({e})."))

    def _show(self, run: int, found: list, error: str) -> None:
        try:
            if run != self._run:
                return
            self.found = found
            self.say.setText(error if not found else "Click the one you want.")
            for n, (x, image) in enumerate(found):
                cell = QVBoxLayout()
                cell.setSpacing(4)
                pic = Picture(lambda i=image: i, QSize(image.size()), x["caption"], tall=150, tip="Take this one")
                pic.opened.connect(lambda one=x: self._pick(one))
                cell.addWidget(pic)
                words = label(x["caption"][:90], "faint")
                words.setTextFormat(Qt.TextFormat.PlainText)
                cell.addWidget(words)
                cell.addStretch(1)
                self.grid.addLayout(cell, n // COLUMNS, n % COLUMNS)
        except RuntimeError:                               # closed meanwhile
            pass

    def _pick(self, x: dict) -> None:
        name = x.get("title") or x["caption"].partition(":")[0]
        self.picked.emit(x["bytes"], name, x["caption"], x.get("credit", ""))
        self.accept()

    def _clear(self) -> None:
        self.found = []
        while self.grid.count():
            cell = self.grid.takeAt(0).layout()
            while cell is not None and cell.count():
                w = cell.takeAt(0).widget()
                if w is not None:
                    w.hide()
                    w.deleteLater()


__all__ = ["PictureSearch"]
