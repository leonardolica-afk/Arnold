"""A text with Markdown as a column of blocks, of which only the one that changed is laid out again.

``split`` cuts a text into paragraphs and listings. ``BlockView`` shows them: while a model writes, everything above the last
block stays as it is, so a long thought costs no more per word at its end than at its beginning.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

from . import mdlite, theme
from .codetext import CodeBlock
from .widgets import label

_FENCE = re.compile(r"^[ \t]*(```+|~~~+)[ \t]*([\w+#.-]*)")
ENOUGH = 700                    # characters: a run of paragraphs longer than this is closed and never touched again


@dataclass(frozen=True)
class Block:
    kind: str                   # text | code
    text: str
    start: int = 0              # where it begins in the source
    lang: str = ""


def split(raw: str) -> list[Block]:
    out: list[Block] = []
    lines = raw.split("\n")
    at, i = 0, 0
    text: list[str] = []
    begin = 0

    def close() -> None:
        joined = "\n".join(text)
        if joined.strip():
            out.append(Block("text", joined.rstrip("\n"), begin))
        text.clear()

    while i < len(lines):
        line = lines[i]
        fence = _FENCE.match(line)
        if fence:
            close()
            start, at, i = at + len(line) + 1, at + len(line) + 1, i + 1
            body = []
            while i < len(lines) and not (lines[i].strip().startswith(fence.group(1)) and not lines[i].strip().strip(fence.group(1)[0])):
                body.append(lines[i])
                at += len(lines[i]) + 1
                i += 1
            out.append(Block("code", "\n".join(body), start, fence.group(2)))
            if i < len(lines):
                at += len(lines[i]) + 1
                i += 1
            begin = at
            continue
        if not text:
            begin = at
        text.append(line)
        at += len(line) + 1
        i += 1
        if not line.strip() and sum(map(len, text)) > ENOUGH and not (i < len(lines) and re.match(r"\s*(?:[-*+•]|\d+[.)])\s|\s{2,}\S", lines[i])):
            close()                                       # (never inside a list: its numbers would begin again)
    close()
    return out


class BlockView(QWidget):
    def __init__(self, color: str = theme.TEXT, size: int = 14, code_size: int = 13, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.color, self.size_px, self.code_size = color, size, code_size
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(6)
        self.raw = ""
        self.shown: list[tuple[Block, QWidget]] = []
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)

    def set_text(self, raw: str) -> None:
        if raw == self.raw:
            return
        self.raw = raw
        blocks = split(raw)
        for i, block in enumerate(blocks):
            if i < len(self.shown):
                old, widget = self.shown[i]
                if old == block:
                    continue
                if old.kind == block.kind:
                    self._fill(widget, block)
                    self.shown[i] = (block, widget)
                    continue
                self._drop(i)
            widget = self._make(block)
            self.box.addWidget(widget)
            self.shown.append((block, widget))
        if len(self.shown) > len(blocks):
            self._drop(len(blocks))

    def _drop(self, start: int) -> None:
        for _block, widget in self.shown[start:]:
            self.box.removeWidget(widget)
            widget.hide()
            widget.deleteLater()
        del self.shown[start:]

    def _make(self, block: Block) -> QWidget:
        if block.kind == "code":
            return CodeBlock(block.text, block.lang, self.code_size)
        widget = label("", wrap=True, selectable=True, rich=True)
        widget.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        widget.setStyleSheet(f"color: {self.color}; font-size: {self.size_px}px; background: transparent;")
        self._fill(widget, block)
        return widget

    def _fill(self, widget: QWidget, block: Block) -> None:
        if block.kind == "code":
            widget.set_code(block.text, block.lang)
        else:
            widget.setText(mdlite.render(block.text, full=self.color))
