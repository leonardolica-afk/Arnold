"""Running text of a reply: paragraphs, headings, lists and quotes, with formulas, code and links inside the lines.

``paragraphs`` reads Markdown into what stands where, ``Para`` lays one of them out with ``QTextLayout`` and ``Prose`` shows them in a
column. Every letter knows the place in the source it came from: what the voice has not said yet is painted paler without laying a
line out again, and a selection copies formulas as they were written. While a reply is being written only the paragraph that
changed is made anew. Links are shown, never opened.
"""
from __future__ import annotations

import re
from bisect import bisect_left
from dataclasses import dataclass, replace
from typing import Optional

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QAction, QColor, QFont, QFontMetricsF, QGuiApplication, QKeySequence, QPainter, QPen, QTextCharFormat, QTextLayout, QTextOption
from PySide6.QtWidgets import QMenu, QSizePolicy, QToolTip, QWidget

from ..maths.find import Found, flat, formulas
from . import theme
from .formula import Formula, pieces as formula_pieces
from .widgets import as_text

BOLD, ITALIC, CODE, STRIKE, SUB, SUP, LINK = 1, 2, 4, 8, 16, 32, 64
HOLD, JOINT, BREAK = "\u00a0", "\u200b", "\u2028"             # a formula's place in the line, where a long one may break, a line break
EDGE = "\u2009"                                               # the air at both ends of code inside a line
_VEIL = "\ue000"
_MARKS = re.compile(r"\*\*\*(?=\S)(?P<both>[^*\n]+?)(?<=\S)\*\*\*|\*\*(?=\S)(?P<bold>.+?)(?<=\S)\*\*(?!\*)|(?<!\w)__(?=\S)(?P<bold2>[^\n]+?)(?<=\S)__(?!\w)|"
                    r"~~(?=\S)(?P<gone>[^\n]+?)(?<=\S)~~|(?<![\w*])\*(?![\s*])(?P<ital>[^*\n]+?)(?<!\s)\*(?![\w*])|(?<!\w)_(?![\s_])(?P<ital2>[^_\n]+?)(?<!\s)_(?!\w)|"
                    r"!?\[(?P<name>[^\]\n]+)\]\((?P<url>[^)\s]+)(?:[ ]+\"[^\"\n]*\")?\)|<(?P<tag>sub|sup)>(?P<small>[^<\n]*)</(?P=tag)>|(?P<br><br[ ]*/?>)", re.I)
_CODE = re.compile(r"(`+)(?!`)(.+?)(?<!`)\1(?!`)")
_ESCAPE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|~$<>])")
_ITEM = re.compile(r"^([ \t]*)([-*+•]|\d{1,4}[.)])[ \t]+")
_HEAD = re.compile(r"^[ ]{0,3}(#{1,6})[ \t]+")
_RULE = re.compile(r"^[ \t]*(?:(?:-[ \t]*){3,}|(?:\*[ \t]*){3,}|(?:_[ \t]*){3,})$")
_QUOTE = re.compile(r"^[ \t]*(>[ \t]?)+")
_BOX = re.compile(r"\[([ xX])\][ \t]+")
_TAIL = re.compile(r"(?:\*{1,3}|`{1,2}|_{1,2}|~{1,2}|\\|\$|<[a-z/]{0,3})$")


@dataclass(frozen=True)
class Piece:
    """Letters that look alike. ``at``: where they stand in the source, from the paragraph's beginning."""
    text: str
    at: int
    marks: int = 0
    link: str = ""
    formula: str = ""                       # not empty: a formula instead of letters
    end: int = 0                            # where its source ends


@dataclass(frozen=True)
class Spec:
    """A paragraph as it was read."""
    kind: str                               # p | head | item | quote | rule
    pieces: tuple[Piece, ...] = ()
    level: int = 0                          # a heading's rank, an item's depth
    marker: str = ""                        # "3.", "•", "☐", "☑"
    source: str = ""                        # the lines it was read from
    tight: bool = False                     # follows another item: little space above


# -- reading ------------------------------------------------------------------------------------------------
def inline(text: str, found: tuple[Found, ...] = (), start: int = 0, open_end: bool = False) -> tuple[Piece, ...]:
    """``text`` cut into pieces. ``found``: its formulas, with offsets that count from ``start`` characters before it."""
    veiled = list(text)
    solid: list[Piece] = []
    for f in found:
        a, b = f.start - start, f.end - start
        if 0 <= a and b <= len(text):
            solid.append(Piece("", a, 0, "", text[f.inner - start:f.stop - start].strip() or " ", b))
            veiled[a:b] = _VEIL * (b - a)
    veil = "".join(veiled)
    for m in _CODE.finditer(veil):
        if _VEIL in m.group(0):
            continue
        inside = m.group(2)
        lead = 1 if len(inside) > 2 and inside[0] == inside[-1] == " " else 0
        solid.append(Piece(inside[lead:len(inside) - lead], m.start(2) + lead, CODE, "", "", m.end()))
        veil = veil[:m.start()] + _VEIL * (m.end() - m.start()) + veil[m.end():]
    veil = _ESCAPE.sub("\ue001\ue001", veil)                        # "\\*" is a star, not the beginning of italics
    if open_end:                                                    # "**this is" while it is being written
        last = veil[veil.rfind("\n") + 1:]
        if last.count("`") % 2:
            k = veil.rfind("`")
            solid.append(Piece(text[k + 1:], k + 1, CODE, "", "", len(text)))
            veil = veil[:k] + _VEIL * (len(text) - k)
        elif last.count("**") % 2 and re.search(r"\*\*\S[^*]*$", last):
            veil += "**"
    solid.sort(key=lambda p: p.at)
    out: list[Piece] = []
    _walk(veil, text, 0, len(veil), 0, "", solid, out)
    return tuple(p for p in out if p.text or p.formula)


def _walk(veil: str, text: str, a: int, b: int, marks: int, link: str, solid: list, out: list) -> None:
    pos = a
    for m in _MARKS.finditer(veil, a, b):
        _plain(veil, text, pos, m.start(), marks, link, solid, out)
        kind = next(k for k in ("both", "bold", "bold2", "gone", "ital", "ital2", "name", "small", "br") if m.group(k) is not None)
        if kind == "br":
            out.append(Piece(BREAK, m.start(), marks, link))
        else:
            more = {"both": BOLD | ITALIC, "bold": BOLD, "bold2": BOLD, "gone": STRIKE, "ital": ITALIC, "ital2": ITALIC, "name": LINK}.get(kind, 0)
            if kind == "small":
                more = SUB if m.group("tag").lower() == "sub" else SUP
            _walk(veil, text, m.start(kind), m.end(kind), marks | more, m.group("url") if kind == "name" else link, solid, out)
        pos = m.end()
    _plain(veil, text, pos, b, marks, link, solid, out)


def _plain(veil: str, text: str, a: int, b: int, marks: int, link: str, solid: list, out: list) -> None:
    b = min(b, len(text))
    while a < b:
        if veil[a] == _VEIL:
            piece = next((p for p in solid if (p.at <= a or p.marks & CODE and p.at - 3 <= a) and a < p.end), None)
            if piece is None:                                       # (the veil's own sign in the text)
                a += 1
                continue
            out.append(replace(piece, marks=piece.marks | marks, link=link))
            a = piece.end
            continue
        k = veil.find(_VEIL, a, b)
        k = b if k < 0 else k
        m = _ESCAPE.search(text, a, k)
        if m:
            if m.start() > a:
                out.append(Piece(text[a:m.start()], a, marks, link))
            out.append(Piece(m.group(1), m.start(1), marks, link))
            a = m.end()
            continue
        out.append(Piece(text[a:k].replace("\n", BREAK), a, marks, link))
        a = k


def _wide(space: str) -> int:
    return len(space.expandtabs(4))


def paragraphs(raw: str, open_end: bool = False) -> list[tuple[Spec, int]]:
    """The paragraphs of a text without listings and tables, each with where it begins."""
    found = formulas(raw)
    text = flat(raw, found)
    out: list[tuple[Spec, int]] = []
    group: list[tuple[int, int]] = []                               # (where a line's words begin, where it ends)
    kind, level, marker, tight = "p", 0, "", False
    indents: list[int] = []
    count = [0] * 12

    def close() -> None:
        nonlocal kind, level, marker, tight
        if group:
            first, last = group[0][0], group[-1][1]
            # words of several lines, with what stands before each line (spaces, ">") left out
            parts: list[Piece] = []
            ends = last >= len(text)
            inner = tuple(f for f in found if first <= f.start and f.end <= last)
            if all(a == b_prev + 1 for (_, b_prev), (a, _) in zip(group, group[1:])):
                parts = list(inline(text[first:last], inner, first, open_end and ends))
            else:
                for k, (a, b) in enumerate(group):
                    if k:
                        parts.append(Piece(BREAK, group[k - 1][1] - first))
                    parts += [replace(p, at=p.at + a - first, end=p.end + a - first if p.end else 0)
                              for p in inline(text[a:b], tuple(f for f in inner if a <= f.start and f.end <= b), a, open_end and ends and k == len(group) - 1)]
            out.append((Spec(kind, tuple(parts), level, marker, text[first:last], tight), first))
        group.clear()
        kind, level, marker, tight = "p", 0, "", False

    at = 0
    blank = False
    for line in text.split("\n"):
        begin, at = at, at + len(line) + 1
        end = begin + len(line.rstrip())
        if not line.strip():
            close()
            blank = True
            continue
        after_blank, blank = blank, False
        head, item = _HEAD.match(line), _ITEM.match(line)
        if _RULE.match(line):
            close()
            out.append((Spec("rule", source=line), begin))
            indents = []
            continue
        if head:
            close()
            indents = []
            stop = begin + len(line.rstrip().rstrip("#").rstrip()) if line.rstrip().endswith("#") else end
            group.append((begin + head.end(), max(stop, begin + head.end())))
            kind, level = "head", len(head.group(1))
            close()
            continue
        if item:
            follows = bool(out) and (kind == "item" or not group and out[-1][0].kind == "item")
            close()
            wide = _wide(item.group(1))
            while indents and wide < indents[-1]:
                indents.pop()
            if not indents or wide > indents[-1] + (1 if indents else -1):
                indents.append(wide)
                count[min(len(indents), 11)] = 0
            depth = min(len(indents), 6)
            mark = item.group(2)
            begin_words = begin + item.end()
            if mark[0].isdigit():
                number = int(mark[:-1])
                if follows and number <= count[depth]:                # "1. 1. 1." counts on
                    number = count[depth] + 1
                count[depth] = number
                mark = f"{number}{mark[-1]}"
            else:
                mark = "•"
                box = _BOX.match(line[item.end():])
                if box:
                    mark, begin_words = "☐" if box.group(1) == " " else "☑", begin_words + box.end()
            kind, level, marker, tight = "item", depth, mark, follows
            group.append((begin_words, max(end, begin_words)))
            continue
        quote = _QUOTE.match(line)
        if quote:
            if kind != "quote":
                close()
            kind = "quote"
            if begin + quote.end() < end:
                group.append((begin + quote.end(), end))
            else:
                close()
            continue
        lead = len(line) - len(line.lstrip())
        if kind == "quote":
            close()
        if kind == "item" and group and lead >= 2:                    # the item goes on in the next line
            group.append((begin + lead, end))
            continue
        if indents and after_blank and lead >= 2:                     # a second paragraph of an item
            close()
            kind, level = "item", min(len(indents), 6)
            group.append((begin + lead, end))
            continue
        if kind == "item":
            close()
        if not group:
            indents = []
        group.append((begin + min(lead, 3) if lead < 4 else begin + lead, end))
    close()
    return out


# -- one paragraph, laid out ----------------------------------------------------------------------------------
_HEADS = {1: 18, 2: 17, 3: 16}


class Para:
    """Letters and formulas in lines of a given width."""

    def __init__(self, pieces: tuple[Piece, ...], px: int, color: str, weight: int = QFont.Weight.Normal, pitch: float = 1.5) -> None:
        self.px, self.color, self.weight = px, QColor(color), weight
        self.pitch = pitch
        self.pieces = pieces
        self.slots: list[tuple[int, Formula, int, int]] = []         # (place, formula, source from, to); of a cut one only the first has a source
        self.codes: list[tuple[int, int]] = []
        self.links: list[tuple[int, int, str]] = []
        words: list[str] = []
        self.map: list[int] = []                                     # source offset of every letter
        self._runs: list[tuple[int, int, int]] = []
        n = 0
        for p in pieces:
            if p.formula:
                parts = formula_pieces(p.formula, px)
                for k, part in enumerate(parts):
                    if k:
                        words.append(JOINT)
                        self.map.append(p.end - 1)
                        n += 1
                    self.slots.append((n, part, p.at, p.end if k == 0 else -1))
                    words.append(HOLD)
                    self.map.append(p.at if k == 0 else p.end - 1)
                    n += 1
                if p.link:
                    self.links.append((n - len(parts), n, p.link))
                continue
            shown = p.text.replace("\t", " ")
            places = range(p.at, p.at + len(shown))
            if p.marks & CODE:
                shown, places = EDGE + shown + EDGE, (p.at, *places, p.at + len(shown))
            words.append(shown)
            self.map += places
            if p.marks:
                self._runs.append((n, len(shown), p.marks))
                if p.marks & CODE:
                    self.codes.append((n, n + len(shown)))
                if p.link:
                    self.links.append((n, n + len(shown), p.link))
            n += len(shown)
        self.text = "".join(words)
        self.layout = QTextLayout(self.text, self._font())
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.option = option
        self.width, self.height, self.used = -1.0, 0.0, 0.0
        self._natural: Optional[float] = None
        self._scale: dict[int, float] = {}
        self._base: list[float] = []                                 # every line's baseline
        self._known: dict[float, float] = {}                         # heights at other widths, once asked

    def _font(self) -> QFont:
        return theme.ui_font(self.px, self.weight)

    # -- laying out ---------------------------------------------------------------------------------------------
    def _formats(self, width: float) -> list:
        out = []
        quiet = {a for a, _b, url in self.links if url.startswith("memory:")}        # where a line of Arnold's notes comes from: there, and quieter than the line
        for start, length, marks in self._runs:
            f = QTextCharFormat()
            if marks & CODE:
                f.setFont(theme.mono_font(max(10, round(self.px * 0.9))))
            else:
                font = theme.ui_font(self.px, QFont.Weight.DemiBold if marks & BOLD else self.weight)
                font.setItalic(bool(marks & ITALIC))
                font.setStrikeOut(bool(marks & STRIKE))
                if marks & (SUB | SUP):
                    f.setVerticalAlignment(QTextCharFormat.VerticalAlignment.AlignSubScript if marks & SUB else QTextCharFormat.VerticalAlignment.AlignSuperScript)
                f.setFont(font)
            if marks & LINK:
                f.setFontUnderline(True)
                if start in quiet:
                    f.setForeground(QColor(theme.MUTED))
            r = QTextLayout.FormatRange()
            r.start, r.length, r.format = start, length, f
            out.append(r)
        self._scale = {}
        blank = QFontMetricsF(self._font()).horizontalAdvance(HOLD)
        for place, formula, _a, _b in self.slots:
            room = formula.width + 1.0
            if room > width > 0:                                     # wider than the column: smaller, never cut
                self._scale[place] = width / room
                room = width
            f = QTextCharFormat()
            font = self._font()
            font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, max(0.0, room - blank))
            f.setFont(font)
            r = QTextLayout.FormatRange()
            r.start, r.length, r.format = place, 1, f
            out.append(r)
        return out

    def natural(self) -> float:
        """How wide it would be on one line."""
        if self._natural is None:
            self.layout.setTextOption(self.option)
            self.layout.setFormats(self._formats(0))
            self.layout.beginLayout()
            wide = 0.0
            while True:
                line = self.layout.createLine()
                if not line.isValid():
                    break
                line.setLineWidth(1e6)
                wide = max(wide, line.naturalTextWidth())
            self.layout.endLayout()
            self._natural, self.width = wide, -1.0
        return self._natural

    def least(self) -> float:
        """The width of its longest word (a very long one breaks)."""
        m = QFontMetricsF(self._font())
        words = max((m.horizontalAdvance(w) for w in re.split(r"[\s\u200b\u2028]+", self.text.replace(HOLD, " ")) if w), default=0.0)
        return max([words] + [f.width + 2 for _p, f, _a, _b in self.slots])

    def high(self, width: float) -> float:
        """How tall it would be at a width; what is laid out stays as it is."""
        width = max(12.0, width)
        if width not in self._known:
            was = self.width
            self._known[width] = self.lay(width)
            if was > 0:
                self.lay(was)
        return self._known[width]

    def lay(self, width: float) -> float:
        width = max(12.0, width)
        if width == self.width:
            return self.height
        self.width = width
        self.layout.setTextOption(self.option)
        self.layout.setFormats(self._formats(width))
        m = QFontMetricsF(self._font())
        lead = max(0.0, self.px * self.pitch - m.ascent() - m.descent()) / 2
        above, below = m.ascent() + lead, m.descent() + lead
        self._base, self.used = [], 0.0
        y = 0.0
        self.layout.beginLayout()
        while True:
            line = self.layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(width)
            a, b = line.textStart(), line.textStart() + line.textLength()
            up, down = max(above, line.ascent()), max(below, line.descent())
            for place, formula, _s, _e in self.slots:
                if a <= place < b:
                    k = self._scale.get(place, 1.0)
                    up, down = max(up, formula.ascent * k + 2), max(down, formula.depth * k + 2)
            line.setPosition(QPointF(0, y + up - line.ascent()))
            self._base.append(y + up)
            self.used = max(self.used, line.naturalTextWidth())
            y += up + down
        self.layout.endLayout()
        self.height = self._known[width] = y
        return y

    # -- painting -------------------------------------------------------------------------------------------------
    def paint(self, p: QPainter, x: float, y: float, heard: Optional[int] = None, dim: float = 0.5, chosen: Optional[tuple[int, int]] = None,
              align: str = "l") -> None:
        """``heard``: a source offset; what stands after it is paler. ``chosen``: the letters that are selected."""
        if self.width < 0:
            return
        x += (self.width - self.used) * {"r": 1.0, "c": 0.5}.get(align, 0.0)
        cut = len(self.text) if heard is None else bisect_left(self.map, heard)
        pale = QColor(self.color)
        pale.setAlphaF(self.color.alphaF() * dim)
        for a, b in self.codes:
            self._pill(p, x, y, a, b, pale if a >= cut else self.color)
        spans = []
        if cut < len(self.text):
            f = QTextCharFormat()
            f.setForeground(pale)
            spans.append(self._range(cut, len(self.text), f))
        if chosen and chosen[0] < chosen[1]:
            f = QTextCharFormat()
            f.setBackground(QColor(theme.SELECTED_EDGE))
            spans.append(self._range(*chosen, f))
        p.setPen(self.color)
        self.layout.draw(p, QPointF(x, y), spans)
        for place, formula, _a, _b in self.slots:
            line = self.layout.lineForTextPosition(place)
            if not line.isValid():
                continue
            at = QPointF(x + line.cursorToX(place)[0] + 0.5, y + self._base[line.lineNumber()])
            k = self._scale.get(place)
            ink = pale if place >= cut else self.color
            if k is None:
                formula.paint(p, at.x(), at.y(), ink)
            else:
                p.save()
                p.translate(at)
                p.scale(k, k)
                formula.paint(p, 0, 0, ink)
                p.restore()

    @staticmethod
    def _range(a: int, b: int, f: QTextCharFormat):
        r = QTextLayout.FormatRange()
        r.start, r.length, r.format = a, b - a, f
        return r

    def _pill(self, p: QPainter, x: float, y: float, a: int, b: int, ink: QColor) -> None:
        for r in self.boxes(a, b):
            p.save()
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            ground = QColor(theme.HAIRLINE)
            ground.setAlphaF(ink.alphaF())
            p.setBrush(ground)
            p.drawRoundedRect(r.translated(x, y).adjusted(-1, 0, 1, 0), 4, 4)
            p.restore()

    def boxes(self, a: int, b: int) -> list[QRectF]:
        """Where the letters from ``a`` to ``b`` stand, a box per line."""
        out = []
        for i in range(self.layout.lineCount()):
            line = self.layout.lineAt(i)
            s, e = max(a, line.textStart()), min(b, line.textStart() + line.textLength())
            if s < e:
                x1, x2 = line.cursorToX(s)[0], line.cursorToX(e)[0]
                base = self._base[i]
                out.append(QRectF(min(x1, x2), base - self.px * 1.02, abs(x2 - x1), self.px * 1.36))
        return out

    # -- finding and copying ----------------------------------------------------------------------------------------
    def hit(self, x: float, y: float) -> int:
        count = self.layout.lineCount()
        for i in range(count):
            line = self.layout.lineAt(i)
            low = self._base[i] + self.px * 0.45 if i + 1 < count else 1e9
            if y < low:
                return min(len(self.text), line.xToCursor(x))
        return len(self.text)

    def word(self, at: int) -> tuple[int, int]:
        a = b = min(at, len(self.text))
        while a > 0 and (self.text[a - 1].isalnum() or self.text[a - 1] in "_'’"):
            a -= 1
        while b < len(self.text) and (self.text[b].isalnum() or self.text[b] in "_'’"):
            b += 1
        return (a, b) if a < b else (a, min(len(self.text), a + 1))

    def link(self, x: float, y: float) -> str:
        for a, b, url in self.links:
            if any(r.contains(x, y) for r in self.boxes(a, b)):
                return url
        return ""

    def copy(self, a: int = 0, b: Optional[int] = None) -> str:
        """The letters from ``a`` to ``b``; a formula as it was written."""
        b = len(self.text) if b is None else b
        out, pos = [], a
        for place, formula, _s, end in self.slots:
            if a <= place < b:
                out.append(self.text[pos:place])
                if end >= 0:
                    out.append(f"${next(q.formula for q in self.pieces if q.formula and q.at == _s)}$")
                pos = place + 1
        out.append(self.text[pos:b])
        return "".join(out).replace(JOINT, "").replace(EDGE, "").replace(BREAK, "\n")


# -- the column -------------------------------------------------------------------------------------------------
@dataclass
class _Row:
    spec: Spec
    base: int
    para: Optional[Para]
    x: float = 0.0
    y: float = 0.0
    h: float = 0.0


class Prose(QWidget):
    """Paragraphs of a text in a column."""

    def __init__(self, color: str = theme.TEXT, size: int = 14, dim: float = 0.5, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.color, self.size_px, self.dim = color, size, dim
        self.raw = ""
        self.rows: list[_Row] = []
        self.heard: Optional[int] = None
        self._laid = -1
        self._height = 0
        self._asked: dict[int, int] = {}                             # heights at other widths
        self._from: Optional[tuple[int, int]] = None
        self._to: Optional[tuple[int, int]] = None
        self._open = False
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.IBeamCursor)

    # -- what it says ---------------------------------------------------------------------------------------------
    def set_text(self, raw: str, open_end: bool = False) -> None:
        if raw == self.raw and open_end == self._open:
            return
        shown = raw
        if open_end:
            shown = _TAIL.sub("", raw)
        self.raw, self._open = raw, open_end
        rows = []
        for i, (spec, base) in enumerate(paragraphs(shown, open_end)):
            old = self.rows[i] if i < len(self.rows) else None
            if old is not None and old.spec == spec:
                old.base = base
                rows.append(old)
            else:
                rows.append(_Row(spec, base, self._para(spec)))
        self.rows = rows
        if self._from is not None and not (self._from[0] < len(rows) and self._to[0] < len(rows)):
            self._from = self._to = None
        self._laid = -1
        self._asked.clear()
        self.setAccessibleName(self.text())
        self._place(self.width())
        self.updateGeometry()
        self.update()

    def set_color(self, color: str) -> None:
        if color != self.color:
            self.color = color
            self.rows = [_Row(r.spec, r.base, self._para(r.spec)) for r in self.rows]
            self._laid = -1
            self._asked.clear()
            self._place(self.width())
            self.update()

    def _para(self, spec: Spec) -> Optional[Para]:
        if spec.kind == "rule":
            return None
        if spec.kind == "head":
            return Para(spec.pieces, _HEADS.get(spec.level, 15) + self.size_px - 15, self.color, QFont.Weight.DemiBold, 1.35)
        return Para(spec.pieces, self.size_px, theme.TEXT_2 if spec.kind == "quote" and self.color == theme.TEXT else self.color)

    def text(self) -> str:
        """The words as they are read, formulas as they were written."""
        return "\n".join((f"{r.spec.marker} " if r.spec.marker else "") + r.para.copy() for r in self.rows if r.para is not None)

    def set_heard(self, heard: Optional[int]) -> None:
        if heard == self.heard:
            return
        low = min(-1 if self.heard is None else self.heard, -1 if heard is None else heard)
        self.heard = heard
        for r in self.rows:                                          # only what changes is painted again
            if low < 0 or r.base + len(r.spec.source) >= low:
                self.update(0, int(r.y) - 2, self.width(), self.height() - int(r.y) + 4)
                return

    # -- its size -----------------------------------------------------------------------------------------------------
    def _place(self, width: int) -> int:
        if width != self._laid:
            self._laid, self._height = width, self._stack(width, True)
        return self._height

    def _stack(self, width: int, stay: bool) -> int:
        """The paragraphs one under the other. ``stay``: that is where they stand now, not only a question."""
        y, last = 0.0, None
        unit = self.size_px / 15
        for r in self.rows:
            s = r.spec
            if last is not None:
                y += {"head": 14, "rule": 12}.get(s.kind, 5 if s.tight else 6 if last == "head" else 10) * unit if last != "rule" else 12 * unit
            x = 0.0
            if s.kind == "item":
                x = ((s.level - 1) * 20 + (26 if s.marker[:1].isdigit() else 19)) * unit
            elif s.kind == "quote":
                x = 15 * unit
            room = max(40.0, width - x)
            h = 1.0 if r.para is None else r.para.lay(room) if stay else r.para.high(room)
            if stay:
                r.x, r.y, r.h = x, y, h
            y += h
            last = s.kind
        return int(y + 0.999)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        if width == self._laid:
            return self._height
        if width not in self._asked:
            self._asked[width] = self._stack(width, False)
        return self._asked[width]

    def sizeHint(self) -> QSize:  # noqa: N802
        wide = max((r.x + min(r.para.natural(), 640.0) for r in self.rows if r.para is not None), default=0.0) if self.width() <= 0 else self.width()
        return QSize(int(wide) + 1, self._place(self.width()) if self.width() > 0 else 20)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(40, self._place(self.width()) if self.width() > 0 else 20)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self._place(self.width())
            self.updateGeometry()

    # -- painting ---------------------------------------------------------------------------------------------------------
    def _chosen(self, i: int) -> Optional[tuple[int, int]]:
        if self._from is None or self._from == self._to:
            return None
        a, b = sorted((self._from, self._to))
        if not a[0] <= i <= b[0]:
            return None
        return (a[1] if i == a[0] else 0, b[1] if i == b[0] else len(self.rows[i].para.text) if self.rows[i].para else 0)

    def paintEvent(self, event) -> None:  # noqa: N802
        self._place(self.width())
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        clip = QRectF(event.rect())
        for i, r in enumerate(self.rows):
            if r.y + r.h < clip.top() - 6 or r.y > clip.bottom() + 6:
                continue
            heard = None if self.heard is None else self.heard - r.base
            if r.para is None:
                p.fillRect(QRectF(0, r.y, self.width(), 1), QColor(theme.HAIRLINE))
                continue
            pale = heard is not None and heard <= 0
            if r.spec.kind == "quote":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(theme.SELECTED_EDGE))
                p.drawRoundedRect(QRectF(0, r.y + 2, 3, r.h - 4), 1.5, 1.5)
            if r.spec.marker:
                self._marker(p, r, pale)
            r.para.paint(p, r.x, r.y, heard, self.dim, self._chosen(i))

    def _marker(self, p: QPainter, r: _Row, pale: bool) -> None:
        ink = QColor(theme.MUTED if self.color == theme.TEXT else self.color)
        if pale:
            ink.setAlphaF(ink.alphaF() * self.dim)
        mark, base = r.spec.marker, r.para._base[0] if r.para._base else r.h
        px, middle = self.size_px, r.y + base - self.size_px * 0.32
        if mark[0].isdigit():
            font = theme.number_font(px)
            p.setFont(font)
            p.setPen(ink)
            p.drawText(QPointF(r.x - 7 * px / 15 - QFontMetricsF(font).horizontalAdvance(mark), r.y + base), mark)
        elif mark in "☐☑":
            box = QRectF(r.x - 19 * px / 15, middle - px * 0.4, px * 0.8, px * 0.8)
            p.setPen(QPen(ink, 1.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(box, 3, 3)
            if mark == "☑":
                p.setPen(QPen(QColor(theme.FOCUS), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                p.drawPolyline([box.topLeft() + QPointF(box.width() * a, box.height() * b) for a, b in ((0.22, 0.52), (0.43, 0.74), (0.8, 0.28))])
        else:
            c = QPointF(r.x - 11.5 * px / 15, middle)
            if r.spec.level % 3 == 1:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(ink)
                p.drawEllipse(c, 2.2, 2.2)
            elif r.spec.level % 3 == 2:
                p.setPen(QPen(ink, 1.1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(c, 2.2, 2.2)
            else:
                p.fillRect(QRectF(c.x() - 3, c.y() - 0.6, 6, 1.2), ink)

    # -- selecting and copying -------------------------------------------------------------------------------------------------
    def _hit(self, pos) -> Optional[tuple[int, int]]:
        last = None
        for i, r in enumerate(self.rows):
            if r.para is None:
                continue
            last = (i, r.para.hit(pos.x() - r.x, pos.y() - r.y))
            if pos.y() < r.y + r.h + 3:
                return last
        return last

    def _link_at(self, pos) -> str:
        for r in self.rows:
            if r.para is not None and r.para.links and r.y <= pos.y() <= r.y + r.h:
                return r.para.link(pos.x() - r.x, pos.y() - r.y)
        return ""

    def chosen_text(self) -> str:
        out = []
        for i, r in enumerate(self.rows):
            span = self._chosen(i)
            if span is not None and r.para is not None:
                out.append((f"{r.spec.marker} " if r.spec.marker and span[0] == 0 else "") + r.para.copy(*span))
        return "\n".join(out)

    def select_all(self) -> None:
        last = next((i for i in range(len(self.rows) - 1, -1, -1) if self.rows[i].para is not None), None)
        if last is not None:
            self._from, self._to = (0, 0), (last, len(self.rows[last].para.text))
            self.update()

    def copy(self) -> None:
        text = self.chosen_text()
        if text:
            QGuiApplication.clipboard().setText(text)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self._from = self._to = self._hit(e.position())
            self.update()
        elif e.button() != Qt.MouseButton.RightButton:
            super().mousePressEvent(e)

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if e.buttons() & Qt.MouseButton.LeftButton and self._from is not None:
            self._to = self._hit(e.position())
            self.update()

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        e.accept()

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802
        at = self._hit(e.position())
        if at is not None and e.button() == Qt.MouseButton.LeftButton:
            a, b = self.rows[at[0]].para.word(at[1])
            self._from, self._to = (at[0], a), (at[0], b)
            self.update()

    def focusOutEvent(self, e) -> None:  # noqa: N802
        super().focusOutEvent(e)
        if e.reason() != Qt.FocusReason.PopupFocusReason and self._from is not None:
            self._from = self._to = None
            self.update()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.matches(QKeySequence.StandardKey.Copy):
            self.copy()
        elif e.matches(QKeySequence.StandardKey.SelectAll):
            self.select_all()
        else:
            super().keyPressEvent(e)

    def contextMenuEvent(self, e) -> None:  # noqa: N802
        menu = QMenu(self)
        if self.chosen_text():
            menu.addAction(self._action(menu, "Copy", self.copy))
        url = self._link_at(e.pos())
        if url:
            menu.addAction(self._action(menu, "Copy link address", lambda: QGuiApplication.clipboard().setText(url)))
        menu.addAction(self._action(menu, "Select all", self.select_all))
        menu.exec(e.globalPos())
        menu.deleteLater()

    @staticmethod
    def _action(menu: QMenu, text: str, do) -> QAction:
        action = QAction(text, menu)
        action.triggered.connect(lambda: do())
        return action

    def event(self, e) -> bool:
        if e.type() == QEvent.Type.ToolTip:
            url = self._link_at(e.pos())
            if url:
                QToolTip.showText(e.globalPos(), as_text(url), self)
            else:
                QToolTip.hideText()
            return True
        return super().event(e)
