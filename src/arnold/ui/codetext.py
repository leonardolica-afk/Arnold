"""Code inside a text: coloured, copyable, and cheap while it is still being written.

``spans`` splits one line into comments, strings, numbers, keywords and names for the languages models write most; what it
does not know it leaves plain. ``CodeBlock`` shows a listing with its language and a copy button. Text that only grew is
appended, so a listing that streams in is never laid out again from the start. Code is shown, never run.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QSyntaxHighlighter, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPlainTextEdit, QSizePolicy, QVBoxLayout, QWidget

from . import theme
from .chrome import IconButton
from .widgets import text_label

COLORS = {"word": "#8CCBF2", "type": "#7FD6D0", "text": "#A9D49A", "number": "#E8B878", "comment": "#76828E", "call": "#C9BDF5",
          "mark": "#E39AB4", "key": "#8CCBF2"}
PLAIN = theme.TEXT


@dataclass(frozen=True)
class Lang:
    words: frozenset
    types: frozenset = frozenset()
    line: tuple = ()                 # what begins a comment to the end of the line
    block: tuple = ()                # (begin, end) of a comment over several lines
    quotes: str = "\"'"
    triple: bool = False
    folded: bool = False             # keywords in any case (SQL, PowerShell)
    keys: bool = False               # "name:" at the start of a line is a key (YAML, TOML, CSS)
    tags: bool = False               # <tags> (HTML)


def _w(text: str) -> frozenset:
    return frozenset(text.split())


_C = ("if else for while do switch case default break continue return goto struct union enum typedef static const extern volatile inline sizeof "
      "class public private protected virtual override final new delete this throw try catch using namespace template typename operator true false "
      "nullptr NULL null import package interface implements extends abstract async await var let yield in is as out ref readonly")
_CT = "int long short char float double bool boolean void string String auto unsigned signed size_t uint8_t uint32_t int32_t int64_t byte object"
LANGS = {
    "python": Lang(_w("and as assert async await break class continue def del elif else except finally for from global if import in is lambda "
                      "match case nonlocal not or pass raise return try while with yield True False None self"),
                   _w("int float str bool list dict set tuple bytes object type"), ("#",), triple=True),
    "javascript": Lang(_w("async await break case catch class const continue default delete do else export extends finally for from function if import in "
                          "instanceof let new of return static super switch this throw try typeof var void while yield true false null undefined "
                          "interface type enum implements private public readonly as"), _w("string number boolean any unknown never Array Object Map Set Promise"),
                       ("//",), ("/*", "*/"), "\"'`"),
    "c": Lang(_w(_C), _w(_CT), ("//",), ("/*", "*/")),
    "rust": Lang(_w("as async await break const continue crate dyn else enum extern false fn for if impl in let loop match mod move mut pub ref return "
                    "self Self static struct super trait true type unsafe use where while"),
                 _w("i8 i16 i32 i64 u8 u16 u32 u64 usize isize f32 f64 bool char str String Vec Option Result Box"), ("//",), ("/*", "*/"), "\""),
    "go": Lang(_w("break case chan const continue default defer else fallthrough for func go goto if import interface map package range return select "
                  "struct switch type var true false nil"), _w("int int64 float64 string bool byte rune error any"), ("//",), ("/*", "*/"), "\"'`"),
    "sql": Lang(_w("select from where join left right inner outer on group by order having limit offset insert into values update set delete create "
                   "table view index primary key foreign references not null unique default and or in is as distinct union all case when then else end "
                   "with exists between like asc desc drop alter add"), _w("integer int text real varchar date timestamp boolean numeric"), ("--",), ("/*", "*/"), "'\"", folded=True),
    "shell": Lang(_w("if then else elif fi for while do done case esac in function return export local echo cd exit set source sudo"), frozenset(), ("#",)),
    "powershell": Lang(_w("if else elseif foreach for while do switch function param return try catch finally throw in begin process end"), frozenset(), ("#",), ("<#", "#>"), folded=True),
    "json": Lang(_w("true false null"), quotes="\""),
    "yaml": Lang(_w("true false null yes no on off"), frozenset(), ("#",), keys=True),
    "css": Lang(_w("important media keyframes supports from to var calc"), frozenset(), (), ("/*", "*/"), keys=True),
    "html": Lang(frozenset(), frozenset(), (), ("<!--", "-->"), tags=True),
}
_SAME = {"py": "python", "python3": "python", "js": "javascript", "ts": "javascript", "typescript": "javascript", "jsx": "javascript", "tsx": "javascript",
         "node": "javascript", "cpp": "c", "c++": "c", "h": "c", "hpp": "c", "cs": "c", "csharp": "c", "c#": "c", "java": "c", "kotlin": "c", "swift": "c",
         "glsl": "c", "hlsl": "c", "cuda": "c", "php": "c", "rs": "rust", "golang": "go", "sqlite": "sql", "postgresql": "sql", "bash": "shell", "sh": "shell",
         "zsh": "shell", "console": "shell", "dockerfile": "shell", "ps1": "powershell", "pwsh": "powershell", "toml": "yaml", "ini": "yaml", "yml": "yaml",
         "conf": "yaml", "scss": "css", "xml": "html", "svg": "html", "jsonc": "json", "json5": "json", "ruby": "python", "rb": "python", "r": "python",
         "julia": "python", "lua": "python"}
_NAMES = {"python": "Python", "javascript": "JavaScript", "js": "JavaScript", "typescript": "TypeScript", "ts": "TypeScript", "cpp": "C++", "c++": "C++", "cs": "C#",
          "csharp": "C#", "c#": "C#", "json": "JSON", "html": "HTML", "css": "CSS", "sql": "SQL", "yaml": "YAML", "yml": "YAML", "toml": "TOML", "xml": "XML",
          "bash": "Shell", "sh": "Shell", "shell": "Shell", "powershell": "PowerShell", "ps1": "PowerShell", "py": "Python", "php": "PHP", "rs": "Rust", "glsl": "GLSL",
          "": "Code", "text": "Text", "txt": "Text"}
_BLOCK, _TRIPLE2, _TRIPLE1, _TICK = 1, 2, 3, 4
_PIECE = re.compile(r"(?P<number>\b(?:0[xXbB][\da-fA-F_]+|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?)[a-zA-Z%]*\b)|(?P<name>[A-Za-z_$][\w$]*)|(?P<mark>@[\w.]+|#\[[^\]]*\])")


def language(name: str) -> Optional[Lang]:
    key = name.strip().lower()
    return LANGS.get(_SAME.get(key, key))


def title(name: str) -> str:
    key = name.strip().lower()
    return _NAMES.get(key) or name.strip().capitalize()


def spans(line: str, lang: Optional[Lang], state: int = 0) -> tuple[list[tuple[int, int, str]], int]:
    """(start, length, what) for the coloured parts of a line, and what is still open at its end."""
    out: list[tuple[int, int, str]] = []
    if lang is None:
        return out, 0
    i, n = 0, len(line)

    def until(end: str, start: int, look: int, what: str, open_state: int) -> tuple[int, int]:
        at = look
        while True:
            at = line.find(end, at)
            if at > 0 and line[at - 1] == "\\" and what == "text":
                at += 1
                continue
            break
        stop = n if at < 0 else at + len(end)
        if stop > start:
            out.append((start, stop - start, what))
        return stop, (open_state if at < 0 else 0)

    if state == _BLOCK:
        i, state = until(lang.block[1], 0, 0, "comment", _BLOCK)
    elif state in (_TRIPLE1, _TRIPLE2, _TICK):
        i, state = until({_TRIPLE2: '"""', _TRIPLE1: "'''", _TICK: "`"}[state], 0, 0, "text", state)
    if state:
        return out, state
    if lang.keys and i == 0:
        m = re.match(r"\s*(?:- )?([\w.$\"'-]+)\s*(?=[:=]|\{)|\s*(\[[^\]]+\])\s*$", line)
        if m:
            g = 1 if m.group(1) else 2
            out.append((m.start(g), m.end(g) - m.start(g), "key" if g == 1 else "type"))
            i = m.end(g)
    while i < n:
        if any(line.startswith(c, i) for c in lang.line):
            out.append((i, n - i, "comment"))
            break
        if lang.block and line.startswith(lang.block[0], i):
            i, state = until(lang.block[1], i, i + len(lang.block[0]), "comment", _BLOCK)
            continue
        ch = line[i]
        if lang.triple and line.startswith(('"""', "'''"), i):
            i, state = until(line[i:i + 3], i, i + 3, "text", _TRIPLE2 if ch == '"' else _TRIPLE1)
            continue
        if ch in lang.quotes:
            start = i
            i += 1
            while i < n and line[i] != ch:
                i += 2 if line[i] == "\\" else 1
            closed = i < n
            i = min(n, i + 1)
            key = lang is LANGS["json"] and line[i:].lstrip().startswith(":")
            out.append((start, i - start, "key" if key else "text"))
            if ch == "`" and not closed:
                state = _TICK
            continue
        if lang.tags and ch == "<":
            m = re.compile(r"</?([\w:-]+)|<!\w+").match(line, i)
            if m:
                out.append((i, m.end() - i, "word"))
                i = m.end()
                continue
        m = _PIECE.match(line, i)
        if m is None:
            i += 1
            continue
        word = m.group()
        if m.group("number"):
            out.append((i, len(word), "number"))
        elif m.group("mark"):
            out.append((i, len(word), "mark"))
        else:
            known = word.lower() if lang.folded else word
            if known in lang.words:
                out.append((i, len(word), "word"))
            elif known in lang.types:
                out.append((i, len(word), "type"))
            elif lang.tags and line[m.end():m.end() + 1] == "=":
                out.append((i, len(word), "type"))
            elif line[m.end():m.end() + 1] == "(":
                out.append((i, len(word), "call"))
        i = m.end()
    return out, state


class _Highlighter(QSyntaxHighlighter):
    def __init__(self, document, lang: Optional[Lang]) -> None:
        super().__init__(document)
        self.lang = lang
        self.formats = {}
        for what, color in COLORS.items():
            f = QTextCharFormat()
            f.setForeground(QColor(color))
            f.setFontItalic(what == "comment")
            self.formats[what] = f

    def highlightBlock(self, text: str) -> None:  # noqa: N802
        parts, state = spans(text, self.lang, max(0, self.previousBlockState()))
        for start, length, what in parts:
            self.setFormat(start, length, self.formats[what])
        self.setCurrentBlockState(state)


class _Listing(QPlainTextEdit):
    """The text of a listing: as tall as its lines; only a sideways turn of the wheel is its own."""

    def __init__(self, size: int) -> None:
        super().__init__()
        self.setReadOnly(True)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFont(theme.mono_font(size))
        self.setTabStopDistance(4 * QFontMetricsF(self.font()).horizontalAdvance(" "))
        self.document().setDocumentMargin(0)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.viewport().setCursor(Qt.CursorShape.IBeamCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(f"QPlainTextEdit {{ background: transparent; border: none; padding: 0; color: {PLAIN}; "
                           f"selection-background-color: #2C4658; }}")

    def fit(self) -> None:
        lines = self.document().blockCount()
        wide = self.horizontalScrollBar().maximum() > 0
        h = math.ceil(lines * QFontMetricsF(self.font()).lineSpacing()) + (16 if wide else 0) + 2
        if h != self.height():
            self.setFixedHeight(h)

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self.fit()

    def wheelEvent(self, e) -> None:  # noqa: N802
        if e.angleDelta().x() or e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            super().wheelEvent(e)
        else:
            e.ignore()                                   # the page scrolls, not the listing


class CodeBlock(QFrame):
    """A listing with its language and a copy button. ``limit``: a longer one shows its first lines and says how many more."""

    grew = Signal()

    def __init__(self, code: str = "", lang: str = "", size: int = 13, limit: int = 0, note: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("codeBlock")
        self.setStyleSheet(f"QFrame#codeBlock {{ background: #0B1016; border: 1px solid {theme.HAIRLINE_SOFT}; border-radius: {theme.R_CONTROL}px; }}")
        self.code, self.lang, self.limit, self.note = "", lang, limit, note
        self._cut = False
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 5, 6, 10)
        box.setSpacing(3)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        self.name = text_label(title(lang))
        self.name.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px; border: none; background: transparent;")
        self.copy = IconButton("copy", "Copy this code", size=QSize(26, 26))
        self.copy.clicked.connect(self._copy)
        top.addWidget(self.name)
        top.addStretch(1)
        top.addWidget(self.copy)
        box.addLayout(top)
        self.text = _Listing(size)
        self._high = _Highlighter(self.text.document(), language(lang))
        box.addWidget(self.text)
        self.more = text_label("")
        self.more.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px; border: none; background: transparent;")
        self.more.hide()
        box.addWidget(self.more)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        if code:
            self.set_code(code)

    def set_code(self, code: str, lang: Optional[str] = None) -> None:
        if lang is not None and lang != self.lang:
            self.lang = lang
            self.name.setText(title(lang))
            self._high.lang = language(lang)
            self._high.rehighlight()
        if code == self.code:
            return
        lines = code.split("\n")
        cut = 0 < self.limit < len(lines)
        if cut:
            shown = "\n".join(lines[:max(1, self.limit // 2)])
        else:
            shown = code
        before = self.text.toPlainText()
        if shown.startswith(before) and before:
            if len(shown) > len(before):
                cursor = QTextCursor(self.text.document())
                cursor.movePosition(QTextCursor.MoveOperation.End)
                cursor.insertText(shown[len(before):])
        else:
            self.text.setPlainText(shown)
        self.code = code
        if cut:
            more = len(lines) - max(1, self.limit // 2)
            self.more.setText(f"… {more} more lines" + (f" \u00b7 {self.note}" if self.note else ""))
        self.more.setVisible(cut)
        self.text.fit()
        self.grew.emit()

    def set_limit(self, limit: int, note: str = "") -> None:
        self.limit, self.note = limit, note
        code, self.code = self.code, ""
        if code:
            self.set_code(code)

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self.code)
        self.copy.set_icon("check")
        self.copy.setToolTip("Copied")
        QTimer.singleShot(1500, self.copy, lambda: (self.copy.set_icon("copy"), self.copy.setToolTip("Copy this code")))
