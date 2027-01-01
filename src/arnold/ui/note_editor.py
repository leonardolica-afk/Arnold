"""One open note: written, read, or both side by side (``ui/knowledge_page.py`` holds it).

The words in the editor are never lost: they are saved a moment after the last key, off the window's thread, and only onto the
file they came from. When somebody else changed the file meanwhile, nothing is written and a bar asks what to do. A note is
shown as data: no HTML, no scripts, pictures only from inside the vault, web links only through the browser.
"""
from __future__ import annotations

import datetime as _dt
import difflib
import re
import sys
from pathlib import Path
from typing import Optional
from urllib.parse import quote, unquote

import shiboken6
from PySide6.QtCore import QEvent, QPoint, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QGuiApplication, QImage, QKeySequence, QShortcut, QSyntaxHighlighter, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLineEdit, QListWidget, QMenu, QPlainTextEdit, QSplitter, QTextEdit, QToolButton, QToolTip, QVBoxLayout,
                               QWidget)

from ..core.background import run_in_background
from ..knowledge import aloud
from ..knowledge import note as N
from ..knowledge import pictures as P
from ..knowledge.files import Conflict, Text, VaultError
from . import codetext, theme
from .blocks import BlockView
from .chrome import IconButton
from .picture import Picture
from .prose import Prose
from .updates_page import _Tabs
from .widgets import OneLine, Pill, ScrollColumn, as_text, button, flow, label

SAVE_MS, PREVIEW_MS = 900, 160
ALOUD = "Read aloud, or only what is chosen   Ctrl+Shift+R"
NARROW = 620                                              # side by side needs this much; else one above the other
_FRONT, _FENCED = 1, 100
_LANGS = [None, *codetext.LANGS.values()]
_ITEM = re.compile(r"^(\s*)([-*+]|\d{1,4}[.)])(\s+)(\[[ xX]\]\s+)?")
_INLINE = [("code", re.compile(r"(`+)(?!`).+?(?<!`)\1(?!`)")), ("link", re.compile(r"!?\[\[[^\[\]\n]+\]\]|!?\[[^\]\n]*\]\([^)\n]*\)|https?://[^\s)>\]]+")),
           ("bold", re.compile(r"\*\*(?=\S).+?(?<=\S)\*\*|(?<!\w)__(?=\S).+?(?<=\S)__(?!\w)")), ("italic", re.compile(r"(?<![\w*])\*(?![\s*])[^*\n]+?(?<!\s)\*(?![\w*])|(?<!\w)_(?![\s_])[^_\n]+?(?<!\s)_(?!\w)")),
           ("gone", re.compile(r"~~(?=\S).+?(?<=\S)~~")), ("tag", re.compile(r"(?<![\w/#&\[])#[^\W\d_][\w/-]*"))]


def _format(color: str = "", weight: int = 0, size: int = 0, mono: bool = False, italic: bool = False, gone: bool = False) -> QTextCharFormat:
    f = QTextCharFormat()
    if color:
        f.setForeground(QColor(color))
    if weight:
        f.setFontWeight(weight)
    if size:
        f.setProperty(QTextCharFormat.Property.FontPixelSize, size)
    if mono:
        f.setFontFamilies(theme.MONO_FAMILIES)
        f.setProperty(QTextCharFormat.Property.FontPixelSize, size or 13)
    f.setFontItalic(italic)
    f.setFontStrikeOut(gone)
    return f


class Highlighter(QSyntaxHighlighter):
    def __init__(self, document) -> None:
        super().__init__(document)
        bold = QFont.Weight.DemiBold
        self.f = {"code": _format(codetext.COLORS["text"], mono=True), "link": _format(theme.FOCUS), "bold": _format(theme.TEXT, bold), "italic": _format(italic=True),
                  "gone": _format(theme.MUTED, gone=True), "tag": _format(codetext.COLORS["type"]), "mark": _format(theme.FAINT), "quote": _format(theme.TEXT_2, italic=True),
                  "plain": _format(codetext.PLAIN, mono=True), "front": _format(theme.MUTED, mono=True), "done": _format(theme.MUTED)}
        self.heads = {n: _format(theme.TEXT, bold, size) for n, size in ((1, 21), (2, 18), (3, 16), (4, 15), (5, 15), (6, 15))}
        self.code = {k: _format(c, mono=True) for k, c in codetext.COLORS.items()}

    def _spans(self, text: str, lang, state: int) -> int:
        parts, state = codetext.spans(text, lang, state)
        for a, n, what in parts:
            self.setFormat(a, n, self.code[what])
        return state

    def highlightBlock(self, text: str) -> None:  # noqa: N802
        state, first = max(0, self.previousBlockState()), self.currentBlock().blockNumber() == 0
        if state == _FRONT or first and text.rstrip() == "---":
            self.setFormat(0, len(text), self.f["front"])
            if not first and text.rstrip() in ("---", "..."):
                self.setCurrentBlockState(0)
                return
            if not first:
                self._spans(text, codetext.LANGS["yaml"], 0)
            self.setCurrentBlockState(_FRONT)
            return
        fence = re.match(r"^\s{0,3}(`{3,}|~{3,})\s*([\w+#-]*)", text)
        if state >= _FENCED:
            self.setFormat(0, len(text), self.f["plain"])
            if fence and not fence.group(2):
                self.setFormat(0, len(text), self.f["mark"])
                self.setCurrentBlockState(0)
                return
            which, inner = divmod(state - _FENCED, 10)
            self.setCurrentBlockState(_FENCED + which * 10 + self._spans(text, _LANGS[which], inner))
            return
        if fence:
            self.setFormat(0, len(text), self.f["mark"])
            lang = codetext.language(fence.group(2))
            self.setCurrentBlockState(_FENCED + 10 * next((i for i, x in enumerate(_LANGS) if x is lang), 0))
            return
        self.setCurrentBlockState(0)
        head, item = re.match(r"^\s{0,3}(#{1,6})\s+", text), _ITEM.match(text)
        if head:
            self.setFormat(0, len(text), self.heads[len(head.group(1))])
            self.setFormat(0, head.end(), self.f["mark"])
        elif text.lstrip().startswith(">"):
            self.setFormat(0, len(text), self.f["quote"])
        elif item:
            if item.group(4) and item.group(4)[1] != " ":
                self.setFormat(0, len(text), self.f["done"])
            self.setFormat(0, item.end(), self.f["link"] if item.group(4) else self.f["mark"])
        taken: list[tuple[int, int]] = []
        for what, pattern in _INLINE:
            for m in pattern.finditer(text):
                if what != "bold" and any(a < m.end() and m.start() < b for a, b in taken):
                    continue
                for i in range(m.start(), m.end()) if head else ():               # a heading keeps its size
                    mixed = QTextCharFormat(self.format(i))
                    mixed.merge(self.f[what])
                    mixed.setProperty(QTextCharFormat.Property.FontPixelSize, self.heads[len(head.group(1))].property(QTextCharFormat.Property.FontPixelSize))
                    self.setFormat(i, 1, mixed)
                if not head:
                    self.setFormat(m.start(), m.end() - m.start(), self.f[what])
                if what != "bold":
                    taken.append((m.start(), m.end()))


class NoteText(QPlainTextEdit):
    """The Markdown itself."""

    follow = Signal(str)                                  # a link's target, Ctrl+click
    pictures = Signal(list)                               # pasted or dropped: (a file's path or a QImage, a name) each
    names = staticmethod(lambda: [])                      # the notes a "[[" can be completed with

    def __init__(self) -> None:
        super().__init__()
        self.setFont(theme.ui_font(15))
        self.setPlaceholderText("Write here. [[ links to another note, # makes a heading, - [ ] a task.")
        self.setAccessibleName("The note's text")
        self.setCursorWidth(2)
        self.highlighter = Highlighter(self.document())
        self._said: Optional[tuple[int, int]] = None      # the sentence that is being read aloud
        self.offered = QListWidget(self)                  # the notes that fit what follows "[[": a part of the page, no window
        self.offered.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.offered.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.offered.itemClicked.connect(lambda item: self._complete(item.text()))
        self.offered.hide()

    # -- changing the text -----------------------------------------------------------------------------------------
    def replace_all(self, text: str) -> None:
        """Another text, as one step that can be undone; the cursor and the view stay where they are."""
        old = self.toPlainText()
        if old == text:
            return
        a = 0
        while a < min(len(old), len(text)) and old[a] == text[a]:
            a += 1
        b = 0
        while b < min(len(old), len(text)) - a and old[-1 - b] == text[-1 - b]:
            b += 1
        bar = self.verticalScrollBar()
        at = bar.value()
        c = QTextCursor(self.document())
        c.beginEditBlock()
        c.setPosition(_units(old[:a]))
        c.setPosition(_units(old[:len(old) - b]), QTextCursor.MoveMode.KeepAnchor)
        c.insertText(text[a:len(text) - b])
        c.endEditBlock()
        bar.setValue(at)

    def wrap(self, mark: str, end: str = "") -> None:
        """**bold** and its like around what is chosen; a second time takes it away."""
        end, c = end or mark, self.textCursor()
        if not c.hasSelection():
            c.select(QTextCursor.SelectionType.WordUnderCursor)
        text = c.selectedText()
        if len(text) >= len(mark) + len(end) and text.startswith(mark) and text.endswith(end):
            new, lead = text[len(mark):len(text) - len(end)], 0
        else:
            new, lead = mark + text + end, len(mark)
        start = c.selectionStart()
        c.insertText(new)
        if not text:
            c.setPosition(start + lead)
        else:
            c.setPosition(start)
            c.setPosition(start + _units(new.replace("\u2029", "\n")), QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(c)
        self.setFocus()

    def lines(self, change) -> None:
        """``change(line)`` for every chosen line, as one step."""
        c = self.textCursor()
        first, last = self.document().findBlock(c.selectionStart()), self.document().findBlock(max(c.selectionStart(), c.selectionEnd() - (1 if c.hasSelection() else 0)))
        c.beginEditBlock()
        block = first
        while block.isValid() and block.blockNumber() <= last.blockNumber():
            new = change(block.text())
            if new != block.text():
                d = QTextCursor(block)
                d.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
                d.insertText(new)
            block = block.next()
        c.endEditBlock()
        self.setFocus()

    def heading(self) -> None:
        def turn(line: str) -> str:
            m = re.match(r"^(#{1,6})\s+", line)
            return f"# {line}" if not m else line[m.end():] if len(m.group(1)) >= 3 else f"#{line}"

        self.lines(turn)

    def prefix(self, mark: str) -> None:
        self.lines(lambda line: line[len(mark):] if line.startswith(mark) else mark + line)

    def task(self) -> None:
        """A line becomes a task; a task is done; a done one is open again."""
        def turn(line: str) -> str:
            m = _ITEM.match(line)
            if m and m.group(4):
                at = m.start(4) + 1
                return line[:at] + ("x" if line[at] == " " else " ") + line[at + 1:]
            return line[:m.end()] + "[ ] " + line[m.end():] if m else f"- [ ] {line}"

        self.lines(turn)

    def link(self) -> None:
        text = self.textCursor().selectedText()
        if re.match(r"https?://\S+$", text):
            self.textCursor().insertText(f"[]({text})")
        else:
            self.wrap("[[", "]]")
            self._offer()

    def table(self) -> None:
        self.textCursor().insertText("\n| Name | Value |\n| --- | --- |\n|  |  |\n")
        self.setFocus()

    def code(self) -> None:
        if "\u2029" in self.textCursor().selectedText():
            text = self.textCursor().selectedText().replace("\u2029", "\n")
            self.textCursor().insertText(f"```\n{text}\n```")
        else:
            self.wrap("`")

    def said(self, span: Optional[tuple[int, int]]) -> None:
        """The sentence that is being read aloud has a light behind it, and stays in sight as long as the reader does not look elsewhere."""
        if span == self._said:
            return
        before, self._said = self.extraSelections(), span
        if span is None:
            self.setExtraSelections([])
            return
        text, mark = self.toPlainText(), QTextEdit.ExtraSelection()
        mark.cursor = QTextCursor(self.document())
        mark.cursor.setPosition(_units(text[:span[0]]))
        mark.cursor.setPosition(_units(text[:span[0]] + text[span[0]:span[1]].rstrip()), QTextCursor.MoveMode.KeepAnchor)
        mark.format.setBackground(QColor(theme.SELECTED_EDGE))
        followed = not before or self._in_sight(before[0].cursor)
        self.setExtraSelections([mark])
        if followed and not self._in_sight(mark.cursor):
            line = self.document().findBlock(mark.cursor.selectionStart()).firstLineNumber()
            self.verticalScrollBar().setValue(max(0, line - 2))

    def _in_sight(self, c: QTextCursor) -> bool:
        end = QTextCursor(c)
        end.clearSelection()
        r = self.cursorRect(end)
        return r.top() >= 0 and r.bottom() <= self.viewport().height()

    def canInsertFromMimeData(self, source) -> bool:  # noqa: N802
        return bool(brought(source)) or super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source) -> None:  # noqa: N802
        found = brought(source)
        if found:
            self.pictures.emit(found)
        else:
            super().insertFromMimeData(source)

    # -- keys --------------------------------------------------------------------------------------------------------
    def keyPressEvent(self, e) -> None:  # noqa: N802
        key, offered = e.key(), self.offered
        if offered.isVisible():
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Tab):
                self._complete(offered.currentItem().text())
                return
            if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                offered.setCurrentRow((offered.currentRow() + (1 if key == Qt.Key.Key_Down else -1)) % offered.count())
                return
            if key == Qt.Key.Key_Escape:
                offered.hide()
                return
        plain = e.modifiers() in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.KeypadModifier)
        c = self.textCursor()
        m = _ITEM.match(c.block().text())
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and plain and m and not c.hasSelection() and c.positionInBlock() >= m.end():
            if not c.block().text()[m.end():].strip():                              # an empty item ends the list
                c.movePosition(QTextCursor.MoveOperation.StartOfBlock)
                c.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
                c.removeSelectedText()
            else:
                mark = m.group(2)
                mark = f"{int(mark[:-1]) + 1}{mark[-1]}" if mark[0].isdigit() else mark
                c.insertText(f"\n{m.group(1)}{mark}{m.group(3)}{'[ ] ' if m.group(4) else ''}")
            self.setTextCursor(c)
            self.ensureCursorVisible()
            return
        if key == Qt.Key.Key_Tab and plain and (m or c.hasSelection()):
            self.lines(lambda line: "    " + line)
            return
        if key == Qt.Key.Key_Backtab:
            self.lines(lambda line: re.sub(r"^(?: {1,4}|\t)", "", line))
            return
        super().keyPressEvent(e)
        if e.text() and (e.text().isprintable() or key == Qt.Key.Key_Backspace):
            self._offer()

    def _typed(self) -> Optional[re.Match]:
        c = self.textCursor()
        return re.search(r"\[\[([^\[\]\n|#]*)$", c.block().text()[:c.positionInBlock()])

    def _offer(self) -> None:
        m = self._typed()
        want = m.group(1).strip().lower() if m else ""
        fits = sorted((n for n in self.names() if want in n.lower()), key=lambda n: (not n.lower().startswith(want), n.lower()))[:40] if m else []
        if not fits:
            self.offered.hide()
            return
        self.offered.clear()
        self.offered.addItems(fits)
        self.offered.setCurrentRow(0)
        r, h = self.cursorRect(), min(6, len(fits)) * 38 + 12
        w = min(300, self.viewport().width() - 8)
        y = r.bottom() + 6 if r.bottom() + 6 + h < self.height() else max(0, r.top() - h - 2)
        self.offered.setGeometry(max(4, min(r.left(), self.width() - w - 8)), y, w, h)
        self.offered.show()
        self.offered.raise_()

    def focusOutEvent(self, e) -> None:  # noqa: N802
        super().focusOutEvent(e)
        self.offered.hide()

    def _complete(self, name: str) -> None:
        m, c = self._typed(), self.textCursor()
        self.offered.hide()
        if m is None:
            return
        c.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.KeepAnchor, _units(m.group(1)))
        after = self.textCursor().block().text()[self.textCursor().positionInBlock():]
        c.insertText(name + ("" if after.startswith("]]") else "]]"))
        if after.startswith("]]"):
            c.movePosition(QTextCursor.MoveOperation.Right, n=2)
        self.setTextCursor(c)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        super().mouseReleaseEvent(e)
        if e.button() == Qt.MouseButton.LeftButton and e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            c = self.cursorForPosition(e.position().toPoint())
            at = c.positionInBlock()
            for m in re.finditer(r"\[\[([^\[\]\n|]+)(?:\|[^\[\]\n]*)?\]\]|\[[^\]\n]*\]\(([^)\s]+)\)", c.block().text()):
                if m.start() <= at <= m.end():
                    self.follow.emit(m.group(1) or unquote(m.group(2)))
                    return


MEMORY = "memory:"                                         # a link to what Arnold remembers: "memory:m12", "memory:t4"
_TOLD = re.compile(r"\*\(((?:told|from what you said)(?:, \d{4}-\d\d-\d\d)?)\)\*[ \t]+\^([mt]\d+)[ \t]*$", re.M)
_MARK = re.compile(r"(?<=\s)\^[\w-]+[ \t]*$", re.M)


def _index(text: str, units: int) -> int:
    """A place in Qt's text (UTF-16) as a place in Python's."""
    return len(text.encode("utf-16-le", "surrogatepass")[:2 * units].decode("utf-16-le", "ignore"))


def brought(source) -> list[tuple]:
    """The pictures in what is pasted or dropped: files, or the picture itself. Words that come with one (cells of a table) go first."""
    files = [Path(u.toLocalFile()) for u in source.urls() if u.isLocalFile() and P.is_picture(u.toLocalFile())] if source.hasUrls() else []
    if files:
        return [(f, f.stem) for f in files[:20]]
    if source.hasImage() and not (source.hasText() and source.text().strip()):
        image = QImage(source.imageData())
        return [] if image.isNull() else [(image, "")]
    return []


def _units(text: str) -> int:
    """Qt counts UTF-16 units: an emoji is two."""
    return len(text) + sum(ch > "\uffff" for ch in text)


class Reader(ScrollColumn):
    """The note as it is read."""

    follow = Signal(str)
    tag = Signal(str)
    picture = Signal(str, str)                            # a picture was clicked: its path in the vault, its words

    def __init__(self) -> None:
        super().__init__(spacing=10)
        self.box.setContentsMargins(2, 2, 14, 24)
        self.files, self.note, self._heads = None, None, []
        self._views: list[BlockView] = []
        self.known = lambda _target: True
        self._path = ""
        self._places: list[list[tuple[int, int]]] = []    # for each text: (a place in it, that place in the note) at every link
        self._heard: Optional[int] = None
        self._left_alone, self._went = True, 0            # the view goes along with the voice until it is moved by hand

    def show_text(self, path: str, text: str) -> None:
        note, self._path = N.parse(path, text), path
        keep = self.verticalScrollBar().value() if self.note is not None and self.note.path == path else 0
        self._places = []
        parts = self._parts(note, text, self._places)
        kinds = [k if k == "text" else (k, t) for k, t in parts]
        chips = (note.front, note.tags, note.front_error)
        if self.note is None or self.note.path != path or kinds != getattr(self, "_kinds", None) or chips != self._chips:
            self.clear()
            self._views = []
            self._add_chips(note)
            for kind, words in parts:
                if kind == "text":
                    view = BlockView(theme.TEXT, 15)
                    self._views.append(view)
                    self.add(view)
                else:
                    self._add_picture(words)
        self.note, self._kinds, self._chips = note, kinds, chips
        for view, words in zip(self._views, (t for k, t in parts if k == "text")):
            view.set_text(words)
            for child in view.findChildren(Prose):
                child.removeEventFilter(self)
                child.installEventFilter(self)
                child.setMouseTracking(True)
        self.verticalScrollBar().setValue(keep)
        if self._heard is not None:
            self.set_heard(self._heard, False)

    def set_heard(self, heard: Optional[int], follow: bool = True) -> None:
        """How far the voice has come in the note; what is not said yet is pale. None: nothing is read, all of it is as always."""
        self._heard, last = heard, None
        for view, places in zip(self._views, self._places):
            if heard is None:
                view.set_heard(None)
                continue
            at = next((p for p in reversed(places) if p[1] <= heard), None)
            nxt = next((p for p in places if p[1] > heard), None)
            here = 0 if at is None else at[0] + heard - at[1]
            view.set_heard(here if nxt is None else min(here, nxt[0]))
            if at is not None:
                last = (view, view.heard)
        if follow and last is not None:
            self._follow(*last)

    def _follow(self, view: BlockView, heard: int) -> None:
        """What is being said stays in sight, unless the reader has scrolled somewhere else."""
        block, widget = next(((b, w) for b, w in reversed(view.shown) if b.start <= heard), (None, None))
        if widget is None or widget.height() < 1:
            return
        bar, room = self.verticalScrollBar(), self.viewport().height()
        y = widget.mapTo(self.body, QPoint(0, 0)).y() + widget.height() * min(1.0, (heard - block.start) / max(1, len(block.text)))
        if self._left_alone and bar.value() != self._went:
            self._left_alone = False                      # moved by hand: it is theirs now
        if self._left_alone and not bar.value() + 0.1 * room <= y <= bar.value() + 0.8 * room:
            bar.setValue(round(y - 0.25 * room))
        if self._left_alone:
            self._went = bar.value()

    def follow_voice(self) -> None:
        self._left_alone, self._went = True, self.verticalScrollBar().value()

    def chosen_text(self) -> str:
        return next((t for v in self._views for p in v.findChildren(Prose) if (t := p.chosen_text())), "")

    @staticmethod
    def _parts(note: N.Note, text: str, places: Optional[list] = None) -> list[tuple[str, str]]:
        """The words, with links a click can be followed from, cut where a picture stands on a line of its own."""
        begin, out, at = N.split_front(text)[1], [], 0
        words, at, marks = "", begin, [(0, begin)]
        places = [] if places is None else places
        # a line of Arnold's own ends in when it was told and the mark of its memory: both become the way back to that talk
        told = list(_TOLD.finditer(text, begin)) if str(note.front.get("keeper", "")).lower() == "arnold" else []
        for k in sorted([*note.links, *told], key=lambda x: x.start() if isinstance(x, re.Match) else x.start):
            if isinstance(k, re.Match):
                if k.start() >= at:
                    words, at = words + text[at:k.start()] + f"[{k[1]}]({MEMORY}{k[2]})", k.end()
                    marks.append((len(words), at))
                continue
            if k.start < at:
                continue
            words, before = words + text[at:k.start], text[text.rfind("\n", 0, k.start) + 1:k.start]
            after = text[k.end:].split("\n", 1)[0]
            picture = k.embed and P.is_picture(k.target)
            if picture and not before.strip() and not after.strip():
                out += [("text", words), ("picture", text[k.start:k.end])]
                places.append(marks)
                words, marks = "", []
            else:
                shown = (k.label or (f"{k.target} › {k.heading}" if k.heading else k.target)).replace("[", "(").replace("]", ")")
                words += f"[{shown}](note:{quote(k.target + ('#' + k.heading if k.heading else ''), safe='')})"
            at = k.end
            marks.append((len(words), at))
        out.append(("text", words + text[at:]))
        places.append(marks)
        return [(kind, _MARK.sub(lambda m: " " * len(m.group()), part) if kind == "text" else part) for kind, part in out]      # ("^m12" at the end of a line, which Obsidian hides too)

    def _add_chips(self, note: N.Note) -> None:
        chips: list[QWidget] = []
        if note.front_error:
            chips.append(Pill("Its properties cannot be read", "warn"))
            chips[-1].setToolTip(as_text(note.front_error))
        if note.front.get("type"):
            chips.append(Pill(str(note.front["type"])[:40]))
        if note.confidence != N.UNKNOWN:
            chips.append(Pill(N.SURE[note.confidence], {N.CONFIRMED: "ok", N.DATED: "warn", N.INFERRED: "warn"}.get(note.confidence, "busy")))
        if note.updated:
            chips.append(Pill(f"Updated {note.updated}"))
        if note.stale():
            chips.append(Pill("May be outdated", "warn"))
        for t in note.tags[:14]:
            b = button(f"#{t}", "link", lambda name=t: self.tag.emit(name), f"Find notes with #{t}")
            chips.append(b)
        if chips:
            holder = QWidget()
            holder.setLayout(flow(*chips, spacing=8))
            self.add(holder)

    def _add_picture(self, words: str) -> None:
        target, said, wide = P.of_line(words) or (words, "", 0)
        rel = P.where(self.files, target, self._path) if self.files is not None else ""
        if not rel:
            where = label(f"The picture \u201c{target}\u201d is not in the vault.", "faint")
            where.setTextFormat(Qt.TextFormat.PlainText)
            self.add(where)
            return
        pic = Picture.of_file(self.files.full(rel), said or target.rsplit("/", 1)[-1], wide)
        pic.opened.connect(lambda: self.picture.emit(rel, said))
        self.add(pic)

    def go(self, heading: str) -> None:
        """Scroll to a heading."""
        want = heading.strip().lower()
        for view in self._views:
            for prose in view.findChildren(Prose):
                for r in prose.rows:
                    if r.spec.kind == "head" and r.para is not None and r.para.text.strip().lower() == want:
                        self.verticalScrollBar().setValue(prose.mapTo(self.body, prose.rect().topLeft()).y() + round(r.y) - 8)
                        return

    def eventFilter(self, prose, e) -> bool:  # noqa: N802
        kind = e.type()
        if kind == QEvent.Type.MouseMove and not e.buttons():
            prose.setCursor(Qt.CursorShape.PointingHandCursor if prose._link_at(e.position()) else Qt.CursorShape.IBeamCursor)
        elif kind == QEvent.Type.MouseButtonRelease and e.button() == Qt.MouseButton.LeftButton and not prose.chosen_text():
            url = prose._link_at(e.position())
            if url:
                self.follow.emit(unquote(url[5:]) if url.startswith("note:") else url)
                return True
        elif kind == QEvent.Type.ToolTip:
            url = prose._link_at(e.pos())
            if url.startswith(MEMORY):
                QToolTip.showText(e.globalPos(), "Show this in Memory, with what you said and the chat", prose)
                return True
            if url.startswith("note:"):
                target = unquote(url[5:])
                QToolTip.showText(e.globalPos(), as_text(target if self.known(target) else f"{target}: no note yet. Click to make it."), prose)
                return True
        return super().eventFilter(prose, e)


class NoteView(QWidget):
    follow = Signal(str)                                  # a link was clicked: its target
    tag = Signal(str)
    menu = Signal(object)                                 # a QMenu about to open: the page adds what it knows
    changed = Signal()                                    # another note, or its state
    picture = Signal(str, str)                            # a picture of the note was clicked: its path, its words

    def __init__(self, knowledge) -> None:
        super().__init__()
        self.k, self.path, self.base = knowledge, "", None
        self._job, self._gone, self._filling, self._theirs = None, False, False, None
        self.web = None                                   # opens the search for a picture on the web (the page gives it)
        self._shot: Optional[str] = None                  # the note that waits for a piece of the screen
        self._shot_over = QTimer(self, singleShot=True)
        self._shot_over.timeout.connect(self._no_shot)
        self.setAcceptDrops(True)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(10)
        names = QVBoxLayout()
        names.setSpacing(0)
        self.title, self.where = OneLine("", "subtitle"), OneLine("", "faint")
        names.addWidget(self.title)
        names.addWidget(self.where)
        head.addLayout(names, 1)
        self.modes = _Tabs([("edit", "Edit"), ("split", "Split"), ("read", "Read")], 13)
        self.modes.changed.connect(lambda _m: self._show_mode())
        head.addWidget(self.modes)
        self.speak = IconButton("speaker", ALOUD)
        self.speak.clicked.connect(self.read_aloud)
        self.speak.hide()
        head.addWidget(self.speak)
        self.voice = None                                 # the speech director, when there is one (``use_voice``)
        self._reading: Optional[tuple] = None             # (its key, the note's path, the state of its words, a piece of it only?)
        self._voice_timer = QTimer(self, interval=60)
        self._voice_timer.timeout.connect(self._voice_moved)
        self.more = IconButton("more", "More for this note")
        self.more.clicked.connect(self._open_menu)
        head.addWidget(self.more)
        box.addLayout(head)
        self.tools = QWidget()
        bar = QHBoxLayout(self.tools)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(2)
        self.text = NoteText()
        self.text.names = lambda: sorted((n.name for n in self.k.index.notes.values()), key=str.lower) if self.k.index else []
        t = self.text
        for words, tip, do in (("H", "Heading (again: smaller, then none)", t.heading), ("B", "Bold   Ctrl+B", lambda: t.wrap("**")), ("I", "Italic   Ctrl+I", lambda: t.wrap("*")),
                               ("Code", "Code", t.code), ("Link", "Link to a note   Ctrl+K", t.link), ("List", "List", lambda: t.prefix("- ")),
                               ("Task", "Task, done, open   Ctrl+L", t.task), ("Quote", "Quotation", lambda: t.prefix("> ")), ("Table", "Table", t.table), ("Picture", "Picture   Ctrl+V", self._open_pictures)):
            b = QToolButton()
            b.setText(words)
            b.setToolTip(tip)
            b.setAccessibleName(tip.split("   ")[0])
            b.setFixedHeight(28)
            b.setMinimumWidth(28)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, f=do: f())
            bar.addWidget(b)
            if words == "Picture":
                self.picture_button = b
        bar.addStretch(1)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find in this note")
        self.find.setFixedWidth(170)
        self.find.returnPressed.connect(self.find_next)
        self.find.hide()
        bar.addWidget(self.find)
        box.addWidget(self.tools)
        self.bar = QFrame()
        self.bar.setProperty("role", "notice")
        inner = QVBoxLayout(self.bar)
        inner.setContentsMargins(12, 10, 12, 10)
        self.said = label("")
        inner.addWidget(self.said)
        self.keep = button("Keep mine", "primary", self.keep_mine, "Writes your text; the other one stays in the note's earlier versions")
        self.take = button("Take theirs", None, self.take_theirs, "Shows the text as it is in the file now; Ctrl+Z brings yours back")
        self.both = button("Keep both", None, self.keep_both, "Yours becomes a new note beside this one")
        self.differ = button("Compare", "quiet", self.compare)
        choices = QWidget()
        choices.setLayout(flow(self.keep, self.take, self.both, self.differ))
        inner.addWidget(choices)
        self.bar.hide()
        box.addWidget(self.bar)
        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setObjectName("gapSplit")
        self.split.setHandleWidth(16)
        self.split.setChildrenCollapsible(False)
        self.reader = Reader()
        self.reader.follow.connect(self.follow)
        self.reader.tag.connect(self.tag)
        self.reader.known = lambda target: bool(self.k.index and self.k.index.resolve(target.partition("#")[0], self.path))
        self.reader.picture.connect(self.picture)
        self.text.follow.connect(self.follow)
        self.text.pictures.connect(self.add_pictures)
        self.split.addWidget(self.text)
        self.split.addWidget(self.reader)
        self.split.setSizes([500, 500])
        box.addWidget(self.split, 1)
        self._save = QTimer(self, interval=SAVE_MS, singleShot=True)
        self._save.timeout.connect(self.save)
        self._draw = QTimer(self, interval=PREVIEW_MS, singleShot=True)
        self._draw.timeout.connect(self._preview)
        self.text.textChanged.connect(self._typed)
        self.text.verticalScrollBar().valueChanged.connect(self._scrolled)
        for keys, do in (("Ctrl+S", self.save), ("Ctrl+B", lambda: t.wrap("**")), ("Ctrl+I", lambda: t.wrap("*")), ("Ctrl+K", t.link), ("Ctrl+L", t.task),
                         ("Ctrl+E", lambda: self.modes.select("edit" if self.modes.current == "read" else "read")), ("Ctrl+F", self.open_find), ("Ctrl+Shift+R", self.read_aloud)):
            s = QShortcut(QKeySequence(keys), self, activated=do)
            s.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.modes.select("read", tell=False)                              # a note is read more often than written
        self._show_mode()

    # -- the voice ------------------------------------------------------------------------------------------------------
    def use_voice(self, director) -> None:
        self.voice = director
        self.speak.setVisible(director is not None)

    def read_aloud(self) -> None:
        """The whole note, or only what is chosen. While something is read, the same button ends it."""
        if self.voice is None or self.base is None:
            return
        if self.voice.reading:
            self.voice.stop_speaking()
            self._voice_moved()
            return
        text, c, key = self.text.toPlainText(), self.text.textCursor(), f"note:{self.path}"
        chosen = "" if self.modes.current == "edit" else self.reader.chosen_text()
        if self.modes.current != "read" and c.hasSelection():
            a, b = _index(text, c.selectionStart()), _index(text, c.selectionEnd())
            ok, piece = self.voice.read(key, aloud.pieces(aloud.spoken(text), a, b)), True
        elif chosen:                                      # chosen where it is read: the words as they stand there
            ok, piece, key = self.voice.read("words", aloud.pieces(chosen, 0, len(chosen))), True, "words"
        else:
            ok, piece = self.voice.read(key, aloud.pieces(aloud.spoken(text), 0, len(text))), False
        if ok:
            self._reading = (key, self.path, self.text.document().revision(), piece)
            self.reader.follow_voice()
            self._voice_timer.start()
        elif self.voice.voice.output_enabled:
            self._say("There is nothing here to read aloud.", choices=False)
        self._voice_moved()

    def _voice_moved(self) -> None:
        on = bool(self.voice.reading)
        self.speak.set_icon("stop" if on else "speaker")
        self.speak.setToolTip("Stop reading" if on else ALOUD)
        self.speak.setAccessibleName("Stop reading" if on else "Read aloud")
        r = self._reading
        if not on or r is None or self.voice.reading != r[0]:
            self._voice_timer.stop()
            self._reading = None
            self.text.said(None)
            self.reader.set_heard(None)
            return
        same = r[1] == self.path and r[0] != "words" and self.text.document().revision() == r[2]      # another note, or changed since: the voice goes on, the page stands still
        heard = self.voice.heard_until(r[0]) if same else None
        self.reader.set_heard(heard if not r[3] else None)
        self.text.said(self.voice.said() if same else None)

    # -- pictures -------------------------------------------------------------------------------------------------------
    def picture_menu(self, menu: QMenu) -> None:
        """The ways a picture comes into the note."""
        menu.addAction("From a file\u2026", self._from_file)
        clip = menu.addAction("From the clipboard\tCtrl+V", lambda: self.add_pictures(brought(QGuiApplication.clipboard().mimeData())))
        clip.setEnabled(bool(brought(QGuiApplication.clipboard().mimeData())))
        if sys.platform == "win32":
            menu.addAction("A piece of the screen", self.take_shot)
        if self.web is not None:
            menu.addAction("From the web\u2026", lambda: self.web(self.title.whole))

    def _open_pictures(self) -> None:
        menu = QMenu(self)
        self.picture_menu(menu)
        menu.exec(self.picture_button.mapToGlobal(self.picture_button.rect().bottomLeft()))
        menu.deleteLater()

    def _from_file(self) -> None:
        names, _kind = QFileDialog.getOpenFileNames(self, "Pictures for this note", "", "Pictures (*.png *.jpg *.jpeg *.webp *.gif *.bmp)")
        self.add_pictures([(Path(n), Path(n).stem) for n in names])

    def take_shot(self) -> None:
        """Windows cuts a piece of the screen into the clipboard; the next picture that lies there within two minutes is it."""
        clip = QGuiApplication.clipboard()
        if self._shot is None:
            clip.dataChanged.connect(self._look_for_shot)
        self._shot = self.path
        self._shot_over.start(120_000)
        QDesktopServices.openUrl(QUrl("ms-screenclip:"))

    def _look_for_shot(self) -> None:
        found, path = brought(QGuiApplication.clipboard().mimeData()), self._shot
        if found:
            self._no_shot()
            if path == self.path:
                self.add_pictures(found)

    def _no_shot(self) -> None:
        if self._shot is not None:
            self._shot = None
            self._shot_over.stop()
            QGuiApplication.clipboard().dataChanged.disconnect(self._look_for_shot)

    def add_pictures(self, found: list[tuple]) -> None:
        """Into the vault, and into the note: where the cursor is, or at the end while it is only read. ``found``: (a path, a QImage or
        a file's bytes, a name[, caption, source]) each."""
        path, name = self.path, self.title.whole
        if self.base is None or not found:
            return
        self._state("Adding the picture\u2026" if len(found) == 1 else "Adding the pictures\u2026")
        k = self.k

        def work():
            out, wrong = [], []
            for raw, called, *more in found:
                try:
                    raw = raw.read_bytes() if isinstance(raw, Path) else raw
                    out.append(k.keep_picture(raw, called or name, path, *more))
                except (OSError, VaultError) as exc:
                    wrong.append(str(exc) if isinstance(exc, VaultError) else f"{called} could not be read.")
            return out, wrong

        run_in_background(work, lambda got: self._put(path, *got), lambda e: self._say(f"The picture could not be added ({e}).", choices=False))

    def _put(self, path: str, words: list[str], wrong: list[str]) -> None:
        try:
            if path != self.path or self.base is None:                         # another note is open by now: it goes where it was meant for
                if words:
                    self.k.add_words(path, words)
                return
            self._state("Not saved yet" if self.dirty else "Saved")
            if words:
                c = self.text.textCursor()
                if self.modes.current == "read":
                    c.movePosition(QTextCursor.MoveOperation.End)
                c.clearSelection()
                line = c.block().text()
                c.movePosition(QTextCursor.MoveOperation.EndOfBlock)
                before = "\n\n" if line.strip() else "\n" if c.block().previous().isValid() and c.block().previous().text().strip() else ""
                c.insertText(before + "\n\n".join(words) + "\n")
                self.text.setTextCursor(c)
                self._preview()
                if self.modes.current == "read":
                    QTimer.singleShot(60, self.reader.scroll_to_bottom)
            if wrong:
                self._say(" ".join(dict.fromkeys(wrong)), choices=False)
        except (RuntimeError, VaultError):                                         # the page is gone; the picture is in the vault
            pass

    def dragEnterEvent(self, e) -> None:  # noqa: N802
        if self.base is not None and brought(e.mimeData()):
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:  # noqa: N802
        self.add_pictures(brought(e.mimeData()))
        e.acceptProposedAction()

    # -- open and closed ----------------------------------------------------------------------------------------------
    @property
    def dirty(self) -> bool:
        return self.base is not None and self.text.toPlainText() != self.base.text

    def open(self, path: str, heading: str = "") -> bool:
        """Show a note. False when the one that is open could not be put away: its words come first."""
        if path == self.path and self.base is not None:
            self.go(heading)
            return True
        if not self.flush():
            return False
        try:
            text = self.k.read(path)
        except VaultError as exc:
            self._say(str(exc), choices=False)
            return False
        self.path, self.base, self._gone, self._theirs = path, text, False, None
        self.bar.hide()
        self._filling = True
        self.text.setPlainText(text.text)
        self._filling = False
        self.reader.files = self.k.files
        self._named()
        self._preview()
        self.reader.verticalScrollBar().setValue(0)
        self.go(heading)
        self.changed.emit()
        return True

    def close_note(self) -> None:
        self._save.stop()
        self.path, self.base, self._theirs, self._gone = "", None, None, False
        self.bar.hide()
        self.changed.emit()

    def moved(self, path: str) -> None:
        self.path = path
        self._named()
        self.changed.emit()

    def go(self, heading: str) -> None:
        if not heading:
            return
        QTimer.singleShot(0, lambda: self.reader.go(heading))
        for i, line in enumerate(self.text.toPlainText().split("\n")):
            if line.startswith("#") and line.lstrip("# ").rstrip("# ").lower() == heading.strip().lower():
                self.text.setTextCursor(QTextCursor(self.text.document().findBlockByNumber(i)))
                self.text.centerCursor()
                return

    def _named(self) -> None:
        folder, _, name = self.path.rpartition("/")
        self.title.setText(name.removesuffix(".md"))
        self._folder = folder.replace("/", " \u203a ")
        self._state("Saved")

    def _state(self, words: str) -> None:
        self.where.setText(" \u00b7 ".join(x for x in (self._folder, words) if x))

    # -- how it is shown ------------------------------------------------------------------------------------------------
    def _show_mode(self) -> None:
        mode = self.modes.current
        self.text.setVisible(mode != "read")
        self.tools.setVisible(mode != "read")
        self.reader.setVisible(mode != "edit")
        if mode != "edit" and self.base is not None:
            self._preview()

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self.split.setOrientation(Qt.Orientation.Horizontal if self.width() >= NARROW else Qt.Orientation.Vertical)

    def _preview(self) -> None:
        if self.base is not None and self.modes.current != "edit":
            self.reader.show_text(self.path, self.text.toPlainText())

    def _scrolled(self, value: int) -> None:
        if self.modes.current == "split":
            a, b = self.text.verticalScrollBar(), self.reader.verticalScrollBar()
            b.setValue(round(b.maximum() * value / a.maximum()) if a.maximum() else 0)

    def open_find(self) -> None:
        if self.modes.current == "read":
            self.modes.select("edit")
        self.find.show()
        self.find.setFocus()
        self.find.selectAll()

    def find_next(self) -> None:
        if not self.text.find(self.find.text()):
            self.text.moveCursor(QTextCursor.MoveOperation.Start)
            self.text.find(self.find.text())

    def _open_menu(self) -> None:
        if self.base is None:
            return
        menu = QMenu(self)
        self.menu.emit(menu)
        self.picture_menu(menu.addMenu("Add a picture"))
        old = menu.addMenu("Earlier versions")
        versions = self.k.files.versions(self.path)
        for when, file in versions[:20]:
            old.addAction(_dt.datetime.fromtimestamp(when).strftime("%Y-%m-%d  %H:%M:%S"), lambda f=file: self.restore(f))
        old.setEnabled(bool(versions))
        menu.exec(self.more.mapToGlobal(self.more.rect().bottomLeft()))
        menu.deleteLater()

    def restore(self, file) -> None:
        """An earlier version's words, as a change that can be undone and is saved like any other."""
        self.text.replace_all(file.read_bytes().decode("utf-8-sig", "replace").replace("\r\n", "\n"))

    # -- saving -----------------------------------------------------------------------------------------------------------
    def _typed(self) -> None:
        if self._filling or self.base is None:
            return
        self._state("Not saved yet")
        self._draw.start()
        if self._theirs is None and not self._gone:
            self._save.start()

    def save(self) -> None:
        self._save.stop()
        if self.base is None or self._job is not None or self._theirs is not None or self._gone:
            return
        if not self.dirty:
            self._state("Saved")
            return
        path = self.path
        try:
            self._job = self.k.write_later(path, self.text.toPlainText(), self.base.digest, self._saved)
        except VaultError as exc:
            self._say(str(exc), choices=False)

    def _saved(self, job) -> None:
        if job is not self._job or not shiboken6.isValid(self.text):
            return                                        # (flush() did not wait for this call; or the window is gone, and the note is in its file)
        self._job, got = None, job.result
        if isinstance(got, Text):
            self.base = got
            self._state("Not saved yet" if self.dirty else "Saved")
            if self.dirty:
                self._save.start()
            if self.bar.isVisible() and self._theirs is None:
                self.bar.hide()
        elif isinstance(got, Conflict):
            self._conflict(got.current)
        else:
            self._say(f"{got} Your words are still here.", choices=False)
            self._save.start(5000)
            self._save.setInterval(SAVE_MS)

    def flush(self) -> bool:
        """Everything in the file, now. False when that is not possible without a decision."""
        if self.base is None:
            return True
        self._save.stop()
        if self._job is not None:
            job = self._job
            if not job.done.wait(8):
                return False
            self._saved(job)
            self._save.stop()
        if self._theirs is not None or self._gone:
            return False
        if self.dirty:
            try:
                self.base = self.k.write(self.path, self.text.toPlainText(), self.base.digest)
            except Conflict as exc:
                self._conflict(exc.current)
                return False
            except VaultError as exc:
                self._say(f"{exc} Your words are still here.", choices=False)
                return False
            self._state("Saved")
        return True

    def rescue(self) -> None:
        """Arnold closes: what cannot be written onto its file is written beside it."""
        if not self.flush() and self.base is not None and self.dirty:
            self._beside()

    def _beside(self) -> str:
        folder, _, name = self.path.rpartition("/")
        stem = f"{name.removesuffix('.md')} (my text {_dt.datetime.now():%Y-%m-%d %H%M%S})"
        return self.k.create(stem, folder, self.text.toPlainText())

    # -- somebody else wrote it ----------------------------------------------------------------------------------------------
    def look(self) -> None:
        """The file changed: show it, unless there are words here that it does not have."""
        if self.base is None or self._job is not None:
            return
        try:
            now = self.k.read(self.path)
        except VaultError:
            self.vanished()
            return
        if self._gone:
            self._gone = False
            self.bar.hide()
        if now.digest == self.base.digest:
            return
        if self.dirty and self.text.toPlainText() != now.text:
            self._conflict(now)
            return
        self._show_theirs(now)

    def _show_theirs(self, now: Text) -> None:
        self.base, self._theirs = now, None
        self._filling = True
        self.text.replace_all(now.text)
        self._filling = False
        self.bar.hide()
        self._state("Saved")
        self._preview()
        self.changed.emit()

    def vanished(self) -> None:
        if not self.dirty and self._job is None:
            self.close_note()
            return
        self._gone = True
        self._say("This note was deleted elsewhere while you were writing.", choices=True, keep="Save it again", take="Let it go", more=False)

    def _conflict(self, theirs: Text) -> None:
        if not theirs.digest:
            self.vanished()
            return
        self._theirs = theirs
        self._save.stop()
        self._state("Not saved")
        self._say("This note was changed elsewhere while you were writing. Nothing has been overwritten.", choices=True)

    def _say(self, words: str, choices: bool, keep: str = "Keep mine", take: str = "Take theirs", more: bool = True) -> None:
        self.said.setText(words)
        self.keep.setText(keep)
        self.take.setText(take)
        for b, on in ((self.keep, choices), (self.take, choices), (self.both, choices and more), (self.differ, choices and more)):
            b.setVisible(on)
        self.bar.show()

    def keep_mine(self) -> None:
        text = self.text.toPlainText()
        try:
            self.base = self.k.write(self.path, text, None if self._gone else self._theirs.digest)
        except Conflict as exc:                                          # and once more changed in between
            self._gone = False
            self._conflict(exc.current)
            return
        except VaultError as exc:
            self._say(str(exc), choices=True)
            return
        self._theirs, self._gone = None, False
        self.bar.hide()
        self._state("Saved")

    def take_theirs(self) -> None:
        if self._gone:
            self.close_note()
        elif self._theirs is not None:
            self._show_theirs(self._theirs)

    def keep_both(self) -> None:
        try:
            self._beside()
        except VaultError as exc:
            self._say(str(exc), choices=True)
            return
        self.take_theirs()

    def compare(self) -> None:
        """What differs, line by line, on the reading side."""
        if self._theirs is None:
            return
        lines = [x for x in difflib.unified_diff(self._theirs.text.split("\n"), self.text.toPlainText().split("\n"), "in the file", "yours", lineterm="", n=2)]
        fence = "`" * 6
        self.modes.select("split")
        self.reader.show_text(self.path, f"Lines with + are yours, lines with - are in the file.\n\n{fence}text\n" + "\n".join(lines[2:]) + f"\n{fence}\n")
