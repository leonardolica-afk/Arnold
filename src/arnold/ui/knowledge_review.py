"""Review, in Knowledge: what Arnold would add to the notes (nothing is written without a yes), what in them deserves a look, and
what Arnold wrote. Every row opens its note."""
from __future__ import annotations

import re
from typing import Callable, Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QMenu, QMessageBox, QVBoxLayout, QWidget

from ..core.background import run_in_background
from ..knowledge import gate
from ..knowledge.files import VaultError
from ..knowledge.review import KINDS, review
from . import theme
from .kit import card
from .widgets import ScrollColumn, _Flow, as_text, button, label

ROWS = 8                                                   # of one kind before "Show all"
HOW = {gate.TOLD: "You said this in a conversation", gate.INFERRED: "Arnold concluded this; you did not say it", gate.WRITTEN: "You asked for this to be written down"}
MEANS = {"against": "Two lines that cannot both be true, as far as words can tell.", "open": "Unticked boxes in your notes.", "stale": "Not looked at for longer than their kind keeps.",
         "missing": "Click one to go where it is linked.", "twice": "Nearly the same line in two notes.", "alone": "No link leads to them or away from them.", "broken": "The block at the top of the note is not valid."}


def _words(line: str) -> str:
    return gate.plain(re.sub(r"\*\*|__|`", "", line))


def _name(path: str) -> str:
    return path.rsplit("/", 1)[-1].removesuffix(".md")


class ReviewView(ScrollColumn):
    opened = Signal(str, str)                              # a note, a heading
    counted = Signal(int)                                  # suggestions waiting

    def __init__(self, knowledge) -> None:
        super().__init__(spacing=8)
        self.k, self.found, self._all, self._asked, self._drawn = knowledge, None, set(), 0, 0
        self._at: Optional[int] = None                     # where the list stood, until it stands there again
        knowledge.proposals_changed.connect(self._news)

    def _news(self) -> None:
        self.counted.emit(len(self.k.proposals()))
        if self.isVisible():
            self.draw()

    def refresh(self) -> None:
        """Read the vault again, off the window's thread; what is known already shows meanwhile."""
        index = self.k.index
        if index is None:
            return
        self._asked += 1
        ticket = self._asked
        if self.found is None:
            self.draw()

        def done(found: list) -> None:
            if ticket == self._asked and self.k.index is index:
                self.found = found
                self.draw()

        run_in_background(lambda: review(index), done)

    def draw(self) -> None:
        if self._at is None:                               # (drawn again before the rows had their places: the list is short, and its place is not the reader's)
            self._at = self.verticalScrollBar().value()
        self.clear()
        if self.k.index is None:
            return
        waiting = self.k.proposals()
        self._head("Suggestions", len(waiting), "What Arnold would add or correct in your notes. Without your yes it writes only in its own folder." if waiting else
                   "Nothing waits for you. Arnold keeps what you tell it in its own notes; before it changes one of yours, it asks here.")
        for p in waiting:
            self.add(self._suggestion(p))
        if self.found is None:
            self._head("Worth a look", 0, "Reading your notes\u2026")
        else:
            for kind, title in KINDS.items():
                mine = [f for f in self.found if f.kind == kind]
                if mine:
                    self._head(title, len(mine), MEANS[kind])
                    for f in mine if kind in self._all else mine[:ROWS]:
                        self.add(self._row(_words(f.words), _name(f.path) + (f"  \u2194  {_name(f.other)}" if f.other and kind in ("against", "twice") else ""), lambda x=f: self.opened.emit(x.path, x.heading)))
                    if len(mine) > ROWS and kind not in self._all:
                        self._more(f"Show all {len(mine)}", lambda k=kind: self._show_all(k))
            if not self.found:
                self._head("Worth a look", 0, "Nothing outdated, open or contradictory.")
        wrote = self.k.written(20)
        if wrote:
            self._head("Written by Arnold", 0, "The latest first. The version before each change is kept under Earlier versions in the note's menu.")
            for w in wrote:
                self.add(self._row(_words(str(w.get("line", "")).removeprefix("- ")) or "A new note", f"{_name(str(w.get('note', '')))}, {str(w.get('when', ''))[:16].replace('T', ' ')}",
                                   lambda x=w: self.opened.emit(str(x.get("note", "")), "")))
        self._drawn += 1
        QTimer.singleShot(0, self, lambda n=self._drawn: self._back(n))        # once the rows have their places

    def _back(self, drawn: int, tries: int = 8, there: bool = False) -> None:
        """Put the list where the reader left it. It counts as there when it still is at the next look: the first may come before the
        new rows have their places, and the list is empty for a moment after it (0.100: it stayed at the top on a busy computer)."""
        if self._at is None or drawn != self._drawn:
            return
        bar = self.verticalScrollBar()
        stayed = there and bar.value() == self._at
        bar.setValue(self._at)
        if stayed or not tries:
            self._at = None
        else:
            QTimer.singleShot(25, self, lambda: self._back(drawn, tries - 1, bar.value() == self._at))

    def _show_all(self, kind: str) -> None:
        self._all.add(kind)
        self.draw()

    # -- the pieces ------------------------------------------------------------------------------------------------------
    def _head(self, title: str, n: int, words: str) -> None:
        head = label(f"{title}  {n}" if n else title, "section")
        head.setContentsMargins(4, 14 if self.box.count() > 1 else 0, 0, 0)
        self.add(head)
        about = label(words, "muted")
        about.setContentsMargins(4, 0, 0, 2)
        self.add(about)

    def _row(self, words: str, where: str, do: Callable[[], None]) -> QWidget:
        row = _Row(words, where)
        row.clicked.connect(do)
        return row

    def _more(self, words: str, do) -> None:
        line = QHBoxLayout()
        line.addWidget(button(words, "quiet", do))
        line.addStretch(1)
        self.add(line)

    def _suggestion(self, p: dict) -> QWidget:
        box = card(16, 8)
        lay = box.layout()
        lay.addWidget(label(p["text"], "subtitle"))
        lay.addWidget(label(f"{HOW.get(p['how'], '')}, {p['when'].replace('T', ' ')}." + (f" {p['why'][0].upper()}{p['why'][1:]}." if p["why"] else ""), "muted"))
        if p["verdict"] == gate.MEND:
            for path, line, new in p["places"]:
                lay.addWidget(label(f"{_name(path)}: \u201c{_words(line)}\u201d becomes \u201c{_words(new)}\u201d", "muted"))
            row = _Flow(8)
            row.addWidget(button("Change it" if len(p["places"]) == 1 else f"Change all {len(p['places'])}", "primary", lambda: self._do(lambda: self.k.mend(p["id"]))))
            row.addWidget(button("Not this", "quiet", lambda: self.k.dismiss(p["id"]), "Your notes stay as they are"))
            lay.addLayout(row)
            return box
        against = p["verdict"] == gate.AGAINST and p["similar"]
        if against:
            where, line = p["similar"][0]
            lay.addWidget(label(f"{_name(where)} says: \u201c{_words(line)}\u201d", "muted"))
        row = _Flow(8)                                    # on the next line where the page is narrow
        if against:
            row.addWidget(button("Replace the old line", "primary", lambda: self._do(lambda: self.k.accept(p["id"], instead=True))))
        new = self.k.index is not None and p["note"] not in self.k.index.notes and p["note"] != gate.INBOX
        name = _short(_name(p["note"]))
        row.addWidget(button(f"Make the note \u201c{name}\u201d" if new else f"Add to {name}", None if against else "primary", lambda: self._do(lambda: self.k.accept(p["id"])), _name(p["note"])))
        other = button("Another note\u2026", "quiet")
        other.clicked.connect(lambda: self._choose(p, other))
        row.addWidget(other)
        row.addWidget(button("Not this", "quiet", lambda: self.k.dismiss(p["id"]), "It is not suggested again"))
        lay.addLayout(row)
        return box

    def _choose(self, p: dict, at: QWidget) -> None:
        menu = QMenu(self)
        for path in sorted(self.k.index.notes, key=str.lower):
            menu.addAction(path.removesuffix(".md").replace("/", " \u203a "), lambda x=path: self._do(lambda: self.k.accept(p["id"], x)))
        menu.exec(at.mapToGlobal(at.rect().bottomLeft()))
        menu.deleteLater()

    def _do(self, what) -> None:
        try:
            what()
        except VaultError as exc:
            QMessageBox.warning(self, "Knowledge", as_text(str(exc)))


def _short(name: str) -> str:
    return name if len(name) <= 34 else name[:33].rstrip() + "\u2026"


class _Row(QWidget):
    """A line that opens its note: the words, and under them where they stand."""

    clicked = Signal()

    def __init__(self, words: str, where: str) -> None:
        super().__init__()
        self.setObjectName("reviewRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QWidget#reviewRow {{ border-radius: {theme.R_MARK}px; background: transparent; }} QWidget#reviewRow:hover, QWidget#reviewRow:focus {{ background: {theme.RAISED}; }}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(f"{words}. {where}")
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 7, 12, 8)
        box.setSpacing(1)
        for w in (label(words[:400]), label(where, "faint")):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            box.addWidget(w)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(e)
