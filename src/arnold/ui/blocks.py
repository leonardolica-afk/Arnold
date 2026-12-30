"""A text with Markdown as a column of blocks, of which only the one that changed is laid out again.

``split`` cuts a text into running text, listings, equations and tables. ``BlockView`` shows them: while a model writes, everything
above the last block stays as it is, so a long answer costs no more per word at its end than at its beginning. What is not finished
yet is drawn as far as it makes sense (an equation, a table's rows) or waits a moment (half a formula inside a sentence), so that
no raw marks flash by. ``diagram`` fences are never shown: the stage draws them.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

from ..knowledge import pictures
from ..maths.find import formulas
from . import theme
from .codetext import CodeBlock
from .picture import Picture
from .prose import Prose
from .wide import RULE, Equation, Table
from .widgets import label

_FENCE = re.compile(r"^[ \t]*(```+|~~~+)[ \t]*([\w+#.-]*)")
_LISTED = re.compile(r"\s*(?:[-*+•]|\d+[.)])\s|\s{2,}\S")
_MATHS = {"math", "katex"}
ENOUGH = 700                    # characters: a run of paragraphs longer than this is closed and never touched again
PATIENCE = 240                  # characters: half a formula inside a sentence waits no longer than this


@dataclass(frozen=True)
class Block:
    kind: str                   # text | code | math | table | picture (a line that shows one of the vault)
    text: str
    start: int = 0              # where it begins in the source
    lang: str = ""


def _is_row(line: str) -> bool:
    return "|" in line and bool(line.strip())


def split(raw: str, streaming: bool = False) -> list[Block]:
    """The blocks of a text. ``streaming``: more will come, so what cannot be judged yet is left out."""
    found = formulas(raw, streaming)
    if streaming and found and not found[-1].closed and not found[-1].display and len(raw) - found[-1].start < PATIENCE:
        raw = raw[:found[-1].start]
        found = found[:-1]
    shown = [f for f in found if f.display]
    out: list[Block] = []
    text: list[str] = []
    begin = pos = 0

    def close() -> None:
        joined = "\n".join(text)
        if joined.strip():
            out.append(Block("text", joined.rstrip(), begin))
        text.clear()

    def line_at(k: int) -> tuple[str, int]:
        end = raw.find("\n", k)
        return (raw[k:], len(raw)) if end < 0 else (raw[k:end], end)

    while pos <= len(raw):
        line, end = line_at(pos)
        last = end >= len(raw)
        fence = _FENCE.match(line)
        if fence:
            close()
            if last and streaming:                            # "```py": which language is not certain yet
                break
            start = pos = end + 1
            body, stop = [], len(raw)
            lead = len(line) - len(line.lstrip())             # a listing inside a list item stands as far in as its fence
            while pos <= len(raw) and not last:
                inside, end = line_at(pos)
                bare = inside.strip()
                if bare.startswith(fence.group(1)) and not bare.strip(fence.group(1)[0]):
                    pos = end + 1
                    break
                body.append(inside[min(lead, len(inside) - len(inside.lstrip())):])
                last, pos = end >= len(raw), end + 1
            lang = fence.group(2)
            if lang.lower() in _MATHS:
                if "".join(body).strip():
                    out.append(Block("math", "\n".join(body), start))
            elif lang.lower() != "diagram":
                out.append(Block("code", "\n".join(body), start, lang))
            begin = min(pos, stop)
            continue
        if _is_row(line):
            under, under_end = line_at(end + 1) if not last else ("", len(raw))
            if not last and "-" in under and "|" in under and RULE.match(under):
                close()
                rows, start, pos = [line, under], pos, under_end + 1
                while pos <= len(raw):
                    row, end = line_at(pos)
                    if not _is_row(row) or _FENCE.match(row):
                        break
                    rows.append(row)
                    pos = end + 1
                out.append(Block("table", "\n".join(rows), start))
                begin = pos
                continue
            if streaming and line.lstrip().startswith("|") and (last or under_end >= len(raw) and not under.strip(" \t|:-")):
                break                                         # a table's first line, or a sentence: the next line tells
        here = next((f for f in shown if pos <= f.start <= end), None)
        if here is not None:
            if raw[pos:here.start].strip():
                if not text:
                    begin = pos
                text.append(raw[pos:here.start].rstrip())
            close()
            rest, end = line_at(here.end)
            formula = here.of(raw)
            if rest.strip() in (".", ",", ";", ":"):          # the sentence's own full stop belongs to the equation
                formula, rest = formula.rstrip() + ("" if rest.strip() == ":" else rest.strip()), ""
            if formula.strip():
                out.append(Block("math", formula, here.start))
            pos = here.end if rest.strip() else end + 1
            begin = pos
            continue
        if line.lstrip().startswith("!["):
            if last and streaming:                            # its name is still being written
                break
            if pictures.of_line(line):
                close()
                out.append(Block("picture", line.strip(), pos))
                begin = pos = end + 1
                continue
        if not text:
            begin = pos
        text.append(line)
        pos = end + 1
        if not line.strip() and sum(map(len, text)) > ENOUGH and not _LISTED.match(line_at(pos)[0] if pos <= len(raw) else ""):
            close()                                           # (never inside a list: its numbers would begin again)
    close()
    return out


class _Shown(QWidget):
    """A picture of the vault inside a text, or a word about one that is not there. Nothing outside the vault is ever opened."""

    def __init__(self, view: "BlockView") -> None:
        super().__init__()
        self.view, self.line, self.pic = view, "", None
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 2, 0, 2)

    def set_source(self, line: str, again: bool = False) -> None:
        if line == self.line and not again:
            return
        self.line = line
        while self.box.count():
            old = self.box.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        target, said, wide = pictures.of_line(line)
        path = self.view.where(target) if self.view.where is not None else None
        if path is None:
            self.pic = None
            words = label(f"(No picture called \u201c{target}\u201d in the notes.)", "faint")
            words.setTextFormat(Qt.TextFormat.PlainText)
            self.box.addWidget(words)
            return
        self.pic = Picture.of_file(path, said or path.stem, wide, 340)
        self.pic.opened.connect(lambda: self.view.picture.emit(target, said))
        self.box.addWidget(self.pic)

    def set_heard(self, _heard) -> None:
        pass

    def set_color(self, _color: str) -> None:
        pass


class BlockView(QWidget):
    picture = Signal(str, str)                                # one was clicked: what the text calls it, its words

    def __init__(self, color: str = theme.TEXT, size: int = 14, code_size: int = 13, dim: float = 0.5, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.color, self.size_px, self.code_size, self.dim = color, size, code_size, dim
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(9)
        self.raw = ""
        self.streaming = False
        self.heard: Optional[int] = None
        self.where: Optional[Callable] = None                 # a picture's name -> its file in the vault, or None
        self.code_limit, self.code_note = 0, ""
        self.shown: list[tuple[Block, QWidget]] = []
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)

    def set_text(self, raw: str, streaming: bool = False) -> None:
        if raw == self.raw and streaming == self.streaming:
            return
        self.raw, self.streaming = raw, streaming
        blocks = split(raw, streaming)
        for i, block in enumerate(blocks):
            open_end = streaming and i == len(blocks) - 1
            if i < len(self.shown):
                old, widget = self.shown[i]
                if old == block and not (block.kind == "text" and widget._open != open_end):
                    continue
                if old.kind == block.kind:
                    self._fill(widget, block, open_end)
                    self.shown[i] = (block, widget)
                    continue
                self._drop(i)
            widget = self._make(block)
            self._fill(widget, block, open_end)
            self.box.addWidget(widget)
            self.shown.append((block, widget))
        if len(self.shown) > len(blocks):
            self._drop(len(blocks))
        self._say()

    def look_in(self, where: Callable) -> None:
        """Where the pictures a text names are looked up."""
        self.where = where
        for block, widget in self.shown:
            if block.kind == "picture":
                widget.set_source(block.text, True)

    def text(self) -> str:
        """What is on screen, as plain letters (formulas as they were written)."""
        return "\n".join(w.text() if b.kind == "text" else b.text for b, w in self.shown)

    # -- how it looks ------------------------------------------------------------------------------------------------
    def set_heard(self, heard: Optional[int]) -> None:
        """How far the voice has come (an offset in the source); None: nothing is being read, all of it is at full strength."""
        if heard != self.heard:
            self.heard = heard
            self._say()

    def _say(self) -> None:
        for block, widget in self.shown:
            if block.kind == "text":
                widget.set_heard(None if self.heard is None else max(0, self.heard - block.start))
            elif block.kind != "code":                        # code is never read aloud: it does not wait for the voice
                widget.set_heard(self.heard is None or self.heard > block.start)

    def set_color(self, color: str) -> None:
        if color != self.color:
            self.color = color
            for block, widget in self.shown:
                if block.kind != "code":
                    widget.set_color(color)

    def limit_code(self, lines: int, note: str = "") -> None:
        """Listings longer than this show their first lines and ``note`` (the whole listing is somewhere else). 0: all of it."""
        if (lines, note) == (self.code_limit, self.code_note):
            return
        self.code_limit, self.code_note = lines, note
        for block, widget in self.shown:
            if block.kind == "code":
                widget.set_limit(lines, note)

    # -- blocks ----------------------------------------------------------------------------------------------------------
    def _drop(self, start: int) -> None:
        for _block, widget in self.shown[start:]:
            self.box.removeWidget(widget)
            widget.hide()
            widget.deleteLater()
        del self.shown[start:]

    def _make(self, block: Block) -> QWidget:
        if block.kind == "code":
            return CodeBlock("", block.lang, self.code_size, self.code_limit, self.code_note)
        if block.kind == "math":
            return Equation("", self.color, self.size_px, self.dim)
        if block.kind == "table":
            return Table("", self.color, max(12, self.size_px - 1), self.dim)
        if block.kind == "picture":
            return _Shown(self)
        return Prose(self.color, self.size_px, self.dim)

    def _fill(self, widget: QWidget, block: Block, open_end: bool) -> None:
        if block.kind == "code":
            widget.set_code(block.text, block.lang)
        elif block.kind == "text":
            widget.set_text(block.text, open_end)
        else:
            widget.set_source(block.text)
