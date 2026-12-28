"""Draws formulas: the tree of ``maths.tex`` becomes letters, rules and curves at exact places.

    f = lay(r"\\frac{a}{b}", 15)          # beside text of 15 px; ``display=True``: on a line of its own
    f.width, f.ascent, f.depth           # what it needs, from its baseline
    f.paint(painter, x, baseline, color)

The proportions are those of TeX (The TeXbook, appendix G: how far an exponent rises, how a fraction hangs on the axis, what
space stands beside a plus), with the letters KaTeX uses, read from ``maths/fonts``. Words inside a formula take the letters of the
sentence around it. A laid-out formula is kept, so a page of them costs nothing when it is drawn again.
"""
from __future__ import annotations

import logging
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGlyphRun, QPainter, QPainterPath, QPen, QRawFont, QTransform

from .. import maths
from ..maths import tex
from ..maths.tex import BIN, CLOSE, INNER, OP, OPEN, ORD, PUNCT, REL
from . import theme

log = logging.getLogger(__name__)
FOLDER = Path(maths.__file__).resolve().parent / "fonts"
SCALE = 1.17                             # these letters are drawn small: at this size their x is as tall as the sentence's
DISPLAY, TEXT, SCRIPT, TINY = range(4)
SIZE = (1.0, 1.0, 0.7, 0.5)
AXIS, XHEIGHT, RULE = 0.25, 0.431, 0.045
# how far things move, for text, script and tiny (TeX's font constants)
NUM1, NUM2, NUM3 = (0.677, 0.732, 0.925), (0.394, 0.384, 0.387), (0.444, 0.471, 0.504)
DEN1, DEN2 = (0.686, 0.752, 1.025), (0.345, 0.344, 0.532)
SUP1, SUP2, SUP3 = (0.413, 0.503, 0.504), (0.363, 0.431, 0.404), (0.289, 0.286, 0.294)
SUB1, SUB2 = (0.150, 0.143, 0.200), (0.247, 0.286, 0.400)
SUP_DROP, SUB_DROP = (0.386, 0.353, 0.494), (0.050, 0.071, 0.100)
THIN, MEDIUM, THICK = 3 / 18, 4 / 18, 5 / 18
# the space between two neighbours; "loose" ones vanish in exponents
_TIGHT = {(ORD, OP): THIN, (OP, ORD): THIN, (OP, OP): THIN, (CLOSE, OP): THIN, (INNER, OP): THIN}
_LOOSE = {**{(a, BIN): MEDIUM for a in (ORD, CLOSE, INNER)}, **{(BIN, b): MEDIUM for b in (ORD, OP, OPEN, INNER)},
          **{(a, REL): THICK for a in (ORD, OP, CLOSE, INNER)}, **{(REL, b): THICK for b in (ORD, OP, OPEN, INNER)},
          **{(a, INNER): THIN for a in (ORD, OP, CLOSE)}, **{(PUNCT, b): THIN for b in (ORD, OP, REL, OPEN, CLOSE, PUNCT, INNER)},
          **{(INNER, b): THIN for b in (ORD, OPEN, PUNCT, INNER)}}
FACES = {"rm": ("Main-Regular",), "it": ("Main-Italic", "Math-Italic"), "bf": ("Main-Bold",), "bfit": ("Math-BoldItalic", "Main-Bold"),
         "bb": ("AMS-Regular",), "cal": ("Caligraphic-Regular",), "frak": ("Fraktur-Regular",), "sf": ("SansSerif-Regular",), "tt": ("Typewriter-Regular",),
         "scr": ("Script-Regular",), "": ("Main-Regular",)}
_REST = ("Main-Regular", "AMS-Regular", "Math-Italic", "Size1-Regular")            # where a sign may be found otherwise
_DOUBLE = dict(zip("ℝℕℤℚℂℙℍ𝔼𝔽𝟙", "RNZQCPHEF1"))
_PIECES = {"(": "⎛⎜ ⎝", ")": "⎞⎟ ⎠", "[": "⎡⎢ ⎣", "]": "⎤⎥ ⎦", "{": "⎧⎪⎨⎩", "}": "⎫⎪⎬⎭", "⌊": "⎢⎢ ⎣", "⌋": "⎥⎥ ⎦", "⌈": "⎡⎢ ⎢", "⌉": "⎤⎥ ⎥",
           "⟮": "⎛⎜ ⎝", "⟯": "⎞⎟ ⎠"}
_MARKS = {"hat": "ˆ", "bar": "ˉ", "vec": "\u20d7", "dot": "˙", "ddot": "¨", "tilde": "˜", "check": "ˇ", "breve": "˘", "acute": "ˊ", "grave": "ˋ", "ring": "˚"}


# -- letters ----------------------------------------------------------------------------------------------
@lru_cache(maxsize=None)
def _bytes(face: str) -> bytes:
    path = FOLDER / f"KaTeX_{face}.ttf"
    if not path.is_file():
        log.warning("formula letters missing: %s", path.name)
        return b""
    return path.read_bytes()


@lru_cache(maxsize=256)
def _font(face: str, px: float) -> QRawFont:
    return QRawFont(_bytes(face), px, QFont.HintingPreference.PreferNoHinting)


@lru_cache(maxsize=4096)
def _measure(face: str, char: str) -> Optional[tuple[int, float, float, float, float, float]]:
    """(glyph, advance, left, right, height, depth) in ems, or None when this face does not know the sign."""
    font = _font(face, 1000.0)
    got = font.glyphIndexesForString(char) if font.isValid() else []
    if not got or not got[0]:
        return None
    r = font.boundingRect(got[0])
    return got[0], font.advancesForGlyphIndexes([got[0]])[0].x() / 1000, r.left() / 1000, r.right() / 1000, -r.top() / 1000, r.bottom() / 1000


def words_font(face: str, px: float) -> QFont:
    font = theme.ui_font(max(1, round(px)), QFont.Weight.DemiBold if face.endswith("bf") else QFont.Weight.Normal)
    font.setPixelSize(max(1, round(px)))
    font.setItalic(face.endswith("it"))
    return font


# -- boxes ------------------------------------------------------------------------------------------------
class Box:
    """Something with a width, a height above and a depth below its baseline, and what to draw in it."""

    __slots__ = ("w", "h", "d", "ops", "slant", "single")

    def __init__(self, w: float = 0.0, h: float = 0.0, d: float = 0.0) -> None:
        self.w, self.h, self.d = w, h, d
        self.ops: list[tuple] = []           # (kind, x, y, colour, ...)
        self.slant = 0.0                     # how far a slanted letter leans over its right edge
        self.single = False                  # one letter: exponents sit lower on it

    def put(self, other: "Box", x: float, y: float = 0.0) -> None:
        """Another box with its baseline ``y`` below this one's."""
        self.ops += [(op[0], op[1] + x, op[2] + y, *op[3:]) for op in other.ops]
        self.h, self.d = max(self.h, other.h - y), max(self.d, other.d + y)

    def rule(self, x: float, y: float, w: float, h: float) -> None:
        self.ops.append(("rule", x, y, "", w, h))

    def path(self, path: QPainterPath, width: float = 0.0) -> None:
        """``width`` 0: filled."""
        self.ops.append(("path", 0.0, 0.0, "", path, width))


class _Setter:
    def __init__(self, px: float) -> None:
        self.px = px

    def em(self, style: int) -> float:
        return self.px * SIZE[style]

    # -- one sign ---------------------------------------------------------------------------------------------
    def glyph(self, char: str, faces: tuple, px: float) -> Optional[Box]:
        for face in faces:
            m = _measure(face, char)
            if m is None:
                continue
            index, advance, left, right, height, depth = m
            box = Box(advance * px, max(0.0, height) * px, max(0.0, depth) * px)
            box.slant = max(0.0, right - advance) * px if "Italic" in face or char in "∫∬∭∮" else 0.0
            box.single = True
            box.ops.append(("glyph", 0.0, 0.0, "", face, px, index))
            return box
        return None

    def words(self, text: str, face: str, px: float) -> Box:
        if face.startswith("ui"):
            px = px / SCALE
        font = words_font(face, px)
        m = QFontMetricsF(font)
        r = m.tightBoundingRect(text) if text.strip() else QRectF()
        box = Box(m.horizontalAdvance(text), max(0.0, -r.top()), max(0.0, r.bottom()))
        box.ops.append(("words", 0.0, 0.0, "", text, face, px))
        return box

    def sign(self, char: str, face: str, style: int) -> Box:
        px = self.em(style)
        if char in _DOUBLE:
            char, face = _DOUBLE[char], "bb"
        if face == "bb" and not (char.isascii() and char.isupper()) and char != "k":
            face = "bf"
        if not face and char.isalpha() and (char.isascii() or "α" <= char <= "ϵ" and char.islower() or char in "ϑϕϖϱϵ"):
            faces = ("Math-Italic", *_REST)
        else:
            faces = (*FACES.get(face, FACES[""]), *_REST)
        box = self.glyph(char, faces, px)
        if box is not None:
            return box
        base = unicodedata.normalize("NFD", char)
        if len(base) == 2 and base[1] == "\u0338":                 # ≠ is an = with a stroke through it
            under = self.glyph(base[0], faces, px)
            if under is not None:
                return self.stroke(under, "not", px)
        if char == "≔":
            return self.row((tex.Sym(":", ORD), tex.Sym("=", ORD)), style)
        return self.words(char, "ui", px * SCALE)

    def stroke(self, box: Box, kind: str, px: float) -> Box:
        out = Box(box.w, box.h, box.d)
        out.put(box, 0)
        path, mid = QPainterPath(), box.w / 2
        if kind == "not":
            path.moveTo(mid - 0.17 * px, 0.15 * px)
            path.lineTo(mid + 0.17 * px, -0.65 * px)
            out.h, out.d = max(out.h, 0.65 * px), max(out.d, 0.15 * px)
        elif kind == "-":
            path.moveTo(0, -AXIS * px)
            path.lineTo(box.w, -AXIS * px)
        if kind in "/x":
            path.moveTo(0, box.d)
            path.lineTo(box.w, -box.h)
        if kind in "\\x":
            path.moveTo(0, -box.h)
            path.lineTo(box.w, box.d)
        out.path(path, 0.05 * px)
        return out

    # -- brackets that grow -------------------------------------------------------------------------------------
    def bracket(self, char: str, total: float, style: int, least: int = 0) -> Box:
        """``char`` at least ``total`` tall, its middle on the axis."""
        px = self.em(style)
        middle = -AXIS * px
        if not char:
            return Box(0.12 * px)
        if char in "∣∥|":
            total = max(total, px)
            w = 0.05 * px
            out = Box((0.278 if char != "∥" else 0.5) * px, total / 2 - middle, total / 2 + middle)
            for x in ([out.w / 2 - w / 2] if char != "∥" else [out.w / 2 - 0.11 * px, out.w / 2 + 0.06 * px]):
                out.rule(x, middle - total / 2, w, total)
            return out
        sizes = ("Main-Regular", "Size1-Regular", "Size2-Regular", "Size3-Regular", "Size4-Regular")
        for i, face in enumerate(sizes):
            m = _measure(face, char)
            if m is None or i < least:
                continue
            if (m[4] + m[5]) * px >= total * 0.985 or (least and i == least) or (face == sizes[-1] and char not in _PIECES):
                box = self.glyph(char, (face,), px)
                out = Box(box.w)
                shift = middle - (box.d - box.h) / 2
                if (m[4] + m[5]) * px < total * 0.985 and not least:              # beyond the largest: stretched
                    return self.stretched(face, char, total, px)
                out.put(box, 0, shift)
                return out
        if char in _PIECES:
            return self.assembled(char, total, px)
        return self.sign(char, "", style)

    def stretched(self, face: str, char: str, total: float, px: float) -> Box:
        index, advance, left, right, height, depth = _measure(face, char)
        path = _font(face, 1000.0).pathForGlyph(index)
        k = total / ((height + depth) * px)
        middle = -AXIS * px
        t = QTransform().translate(0, middle - total / 2).scale(px / 1000, px / 1000 * k).translate(0, height * 1000)
        out = Box(advance * px, total / 2 - middle, total / 2 + middle)
        out.path(t.map(path))
        return out

    def assembled(self, char: str, total: float, px: float) -> Box:
        """Top, middle and end of a tall bracket, and as much stem between them as is needed."""
        face = "Size4-Regular"
        top, stem, waist, end = _PIECES[char]
        size = {c: _measure(face, c) for c in (top, stem, waist, end) if c.strip()}
        tall = {c: (m[4] + m[5]) * px for c, m in size.items()}
        total = max(total, sum(tall[c] for c in (top, waist, end) if c.strip()))
        middle = -AXIS * px
        first, last = middle - total / 2, middle + total / 2
        out = Box(max(m[1] for m in size.values()) * px, -first, last)

        def place(c: str, y: float) -> None:                      # its upper edge at y
            box = self.glyph(c, (face,), px)
            out.ops += [(op[0], op[1], op[2] + y + size[c][4] * px, *op[3:]) for op in box.ops]

        spots = [(first + tall[top], last - tall[end])]
        place(top, first)
        place(end, last - tall[end])
        if waist.strip():
            at = middle - tall[waist] / 2
            place(waist, at)
            spots = [(first + tall[top], at), (at + tall[waist], last - tall[end])]
        m = size[stem]
        path = _font(face, 1000.0).pathForGlyph(m[0])
        for a, b in spots:
            if b - a > 0.2:
                a, b = a - 0.6, b + 0.6                               # a hair of overlap: no gap at any zoom
                t = QTransform().translate(0, a).scale(px / 1000, (b - a) / ((m[4] + m[5]) * 1000)).translate(0, m[4] * 1000)
                out.path(t.map(path))
        return out

    # -- a row ----------------------------------------------------------------------------------------------------
    def row(self, items, style: int, cramped: bool = False, before: str = "", tall: float = 0.0) -> Box:
        out, x, left = Box(), 0.0, before
        px = self.em(style)
        for item in items:
            if isinstance(item, tex.Space):
                x += item.em * px
                continue
            if isinstance(item, tex.Tag):
                continue
            if isinstance(item, tex.Row) and not item.items:
                left = left or ORD
                continue
            box = self.bracket(item.char, tall or px, style) if isinstance(item, tex.Middle) else self.set(item, style, cramped)
            cls = tex.atom_class(item)
            gap = _TIGHT.get((left, cls), 0.0)
            if style < SCRIPT:
                gap = max(gap, _LOOSE.get((left, cls), 0.0))
            x += gap * px
            out.put(box, x)
            x += box.w
            if box.slant and not isinstance(item, tex.Script) and tex.atom_class(item) != OP:
                x += box.slant * 0.6                                  # an f does not run into the bracket after it
            left = cls
            out.slant, out.single = box.slant, box.single and len(items) == 1
        out.w = max(0.0, x)
        return out

    def set(self, node, style: int, cramped: bool = False) -> Box:
        if node is None:
            return Box()
        return getattr(self, "_" + type(node).__name__.lower())(node, style, cramped)

    def _row(self, n: tex.Row, style: int, cramped: bool) -> Box:
        return self.row(n.items, style, cramped)

    def _sym(self, n: tex.Sym, style: int, cramped: bool) -> Box:
        return self.sign(n.char, n.face, style)

    def _words(self, n: tex.Words, style: int, cramped: bool) -> Box:
        px = self.em(style)
        if n.face.startswith("ui"):
            return self.words(n.text, n.face, px)
        out, x = Box(), 0.0
        for char in n.text:
            box = Box(0.28 * px) if char == " " else self.sign(char, n.face or "rm", style)
            out.put(box, x)
            x += box.w
        out.w, out.single = x, len(n.text) == 1
        return out

    def _name(self, n: tex.Name, style: int, cramped: bool) -> Box:
        return self._words(tex.Words(n.text, "rm"), style, cramped)

    def _large(self, n: tex.Large, style: int, cramped: bool) -> Box:
        px = self.em(style)
        box = self.glyph(n.char, ("Size2-Regular" if style == DISPLAY else "Size1-Regular", "Main-Regular"), px)
        if box is None:
            return self.sign(n.char, "", style)
        out = Box(box.w)
        out.put(box, 0, (box.h - box.d) / 2 - AXIS * px)
        out.slant = box.slant
        return out

    def _middle(self, n: tex.Middle, style: int, cramped: bool) -> Box:
        return self.bracket(n.char, self.em(style), style)

    def _space(self, n: tex.Space, style: int, cramped: bool) -> Box:
        return Box(n.em * self.em(style))

    def _tag(self, n: tex.Tag, style: int, cramped: bool) -> Box:
        return Box()

    def _style(self, n: tex.Style, style: int, cramped: bool) -> Box:
        return self.set(n.body, {"display": DISPLAY, "text": TEXT, "script": SCRIPT, "tiny": TINY}[n.style], cramped)

    def _tint(self, n: tex.Tint, style: int, cramped: bool) -> Box:
        box = self.set(n.body, style, cramped)
        if n.color:
            box.ops = [(op[0], op[1], op[2], op[3] or n.color, *op[4:]) for op in box.ops]
        return box

    def _hidden(self, n: tex.Hidden, style: int, cramped: bool) -> Box:
        box = self.set(n.body, style, cramped)
        box.ops = []
        return box

    def _struck(self, n: tex.Struck, style: int, cramped: bool) -> Box:
        return self.stroke(self.set(n.body, style, cramped), n.kind, self.em(style))

    def _boxed(self, n: tex.Boxed, style: int, cramped: bool) -> Box:
        px = self.em(style)
        box, pad = self.set(n.body, style, cramped), 0.34 * px
        out = Box(box.w + 2 * pad, box.h + pad, box.d + pad)
        out.put(box, pad)
        path = QPainterPath()
        path.addRoundedRect(QRectF(0.5, -out.h + 0.5, out.w - 1, out.h + out.d - 1), 0.22 * px, 0.22 * px)
        out.path(path, 0.05 * px)
        return out

    def _big(self, n: tex.Big, style: int, cramped: bool) -> Box:
        return self.bracket(n.char, (1.2, 1.8, 2.4, 3.0)[n.size - 1] * self.em(style), style, least=n.size)

    # -- exponents and indices --------------------------------------------------------------------------------------
    def _script(self, n: tex.Script, style: int, cramped: bool) -> Box:
        base = n.base
        if isinstance(base, tex.Accent) and base.mark.endswith("brace") or isinstance(base, tex.Stack):
            return self.limits(self.set(base, style, cramped), n.sup, n.sub, style, cramped)
        if isinstance(base, (tex.Large, tex.Name)) and base.limits and style == DISPLAY:
            return self.limits(self.set(base, style, cramped), n.sup, n.sub, style, cramped)
        px, i, small = self.em(style), max(0, style - 1), min(TINY, max(SCRIPT, style + 1))
        nucleus = self.set(base, style, cramped)
        single = nucleus.single and not isinstance(base, tex.Large)
        half = min(2, small - 1)
        high = 0.0 if single else nucleus.h - SUP_DROP[half] * self.em(small)
        low = 0.0 if single else nucleus.d + SUB_DROP[half] * self.em(small)
        out = Box(nucleus.w, nucleus.h, nucleus.d)
        out.put(nucleus, 0)
        sup = self.set(n.sup, small, cramped) if n.sup is not None else None
        sub = self.set(n.sub, small, True) if n.sub is not None else None
        width = nucleus.w
        if sup is not None:
            least = SUP3[i] if cramped else SUP1[i] if style == DISPLAY else SUP2[i]
            high = max(high, least * px, sup.d + XHEIGHT * px / 4)
        if sub is not None:
            low = max(low, (SUB1[i] if sup is None else SUB2[i]) * px, sub.h - 0.8 * XHEIGHT * px)
        if sup is not None and sub is not None:
            gap = (high - sup.d) - (sub.h - low)
            if gap < 4 * RULE * px:
                low += 4 * RULE * px - gap
                lift = 0.8 * XHEIGHT * px - (high - sup.d)
                if lift > 0:
                    high, low = high + lift, low - lift
        if sup is not None:
            at = nucleus.w + nucleus.slant
            out.put(sup, at, -high)
            width = max(width, at + sup.w + 0.05 * px)
        if sub is not None:
            at = nucleus.w - (nucleus.slant * 0.55 if isinstance(base, tex.Large) else 0.0)
            out.put(sub, at, low)
            width = max(width, at + sub.w + 0.05 * px)
        out.w = width
        return out

    def limits(self, box: Box, over, under, style: int, cramped: bool) -> Box:
        """What stands above and below: a sum's bounds, a brace's label."""
        px, small = self.em(style), min(TINY, max(SCRIPT, style + 1))
        top = self.set(over, small, cramped) if over is not None else None
        low = self.set(under, small, True) if under is not None else None
        w = max(box.w, top.w if top else 0.0, low.w if low else 0.0)
        out = Box(w)
        out.put(box, (w - box.w) / 2)
        if top:
            out.put(top, (w - top.w) / 2 + box.slant / 2, -(box.h + max(0.111 * px, 0.2 * px - top.d) + top.d))
            out.h += 0.08 * px
        if low:
            out.put(low, (w - low.w) / 2 - box.slant / 2, box.d + max(0.166 * px, 0.6 * px - low.h) + low.h)
            out.d += 0.08 * px
        return out

    def _stack(self, n: tex.Stack, style: int, cramped: bool) -> Box:
        return self.limits(self.set(n.base, style, cramped), n.over, n.under, style, cramped)

    # -- fractions and roots ------------------------------------------------------------------------------------------
    def _frac(self, n: tex.Frac, style: int, cramped: bool) -> Box:
        if n.style:
            style = DISPLAY if n.style == "display" else TEXT
        px, i = self.em(style), max(0, style - 1)
        part = min(TINY, style + 1)
        num, den = self.set(n.num, part, cramped), self.set(n.den, part, True)
        axis, thick = AXIS * px, max(1.0, RULE * px)
        if style == DISPLAY:
            up, down = NUM1[i] * px, DEN1[i] * px
            gap = 3 * thick if n.rule else 7 * RULE * px
        else:
            up, down = (NUM2 if n.rule else NUM3)[i] * px, DEN2[i] * px
            gap = thick * 1.4 if n.rule else 3 * RULE * px
        if n.rule:
            up += max(0.0, gap - ((up - num.d) - (axis + thick / 2)))
            down += max(0.0, gap - ((axis - thick / 2) - (den.h - down)))
        else:
            short = gap - ((up - num.d) - (den.h - down))
            if short > 0:
                up, down = up + short / 2, down + short / 2
        w, side = max(num.w, den.w), 0.12 * px
        middle = Box(w + 2 * side)
        middle.put(num, side + (w - num.w) / 2, -up)
        middle.put(den, side + (w - den.w) / 2, down)
        if n.rule:
            middle.rule(side * 0.6, -axis - thick / 2, w + side * 0.8, thick)
        if not (n.left or n.right):
            return middle
        total = (2.39 if style == DISPLAY else 1.01) * px
        total = max(total, 2 * max(middle.h - axis, middle.d + axis) * 0.9)
        return self.beside(self.bracket(n.left, total, style), middle, self.bracket(n.right, total, style))

    @staticmethod
    def beside(*boxes: Box) -> Box:
        out, x = Box(), 0.0
        for box in boxes:
            out.put(box, x)
            x += box.w
        out.w = x
        return out

    def _root(self, n: tex.Root, style: int, cramped: bool) -> Box:
        px = self.em(style)
        body = self.set(n.body, style, True)
        thick = max(1.0, RULE * px)
        space = thick + (XHEIGHT * px if style == DISPLAY else thick) / 4
        h = max(body.h, XHEIGHT * px)
        total = h + body.d + space + thick
        face, m = "Size4-Regular", None
        for face in ("Main-Regular", "Size1-Regular", "Size2-Regular", "Size3-Regular", "Size4-Regular"):
            m = _measure(face, "√")
            if m is not None and (m[4] + m[5]) * px >= total:
                break
        if m is None:
            return body
        tall = max(total, (m[4] + m[5]) * px)
        if tall > total:
            space += (tall - total) / 2
        top = -(h + space + thick)                            # the rule's upper edge
        path = _font(face, 1000.0).pathForGlyph(m[0])
        k = tall / ((m[4] + m[5]) * px)
        t = QTransform().translate(0, top).scale(px / 1000, px / 1000 * k).translate(0, m[4] * 1000)
        lead = 0.0
        index = self.set(n.index, TINY, True) if n.index is not None else None
        if index is not None:
            lead = max(0.0, index.w - 0.42 * m[1] * px)
        out = Box(lead + m[1] * px + body.w + 0.06 * px, -top + thick, top + tall)
        t2 = QTransform().translate(lead, 0)
        out.path(t2.map(t.map(path)))
        out.rule(lead + m[3] * px - 0.02 * px, top, m[1] * px - m[3] * px + body.w + 0.08 * px, thick)
        out.put(body, lead + m[1] * px)
        if index is not None:
            out.put(index, lead + 0.42 * m[1] * px - index.w, top + tall * 0.42)
        out.h = max(out.h, -top + 2 * thick)
        return out

    # -- brackets, accents, arrows -----------------------------------------------------------------------------------------
    def _fence(self, n: tex.Fence, style: int, cramped: bool) -> Box:
        px, axis = self.em(style), AXIS * self.em(style)
        items = n.body.items if isinstance(n.body, tex.Row) else (n.body,)
        body = self.row([i for i in items if not isinstance(i, tex.Middle)], style, cramped)
        reach = 2 * max(body.h - axis, body.d + axis)
        total = max(reach * 0.901, reach - 0.5 * px)
        if any(isinstance(i, tex.Middle) for i in items):
            body = self.row(items, style, cramped, tall=total)
        return self.beside(self.bracket(n.left, total, style), body, self.bracket(n.right, total, style))

    def _accent(self, n: tex.Accent, style: int, cramped: bool) -> Box:
        px, body = self.em(style), self.set(n.body, style, True)
        thick, w = max(1.0, RULE * px), max(body.w, 0.2 * px)
        out = Box(body.w)
        out.put(body, 0)
        if n.mark in _MARKS or n.mark == "dddot":
            mark = self.glyph(_MARKS.get(n.mark, "˙"), ("Main-Regular",), px)
            if mark is None:
                return body
            m = _measure("Main-Regular", _MARKS.get(n.mark, "˙"))
            wide = (m[3] - m[2]) * px
            lift = max(0.0, body.h - XHEIGHT * px) + 0.02 * px
            lean = 0.07 * px if body.slant or body.single and body.h > 0.5 * px else 0.04 * px if body.single else 0.0
            at = (body.w - wide) / 2 - m[2] * px + lean
            for k in ((-0.17, 0.0, 0.17) if n.mark == "dddot" else (0.0,)):
                out.put(mark, at + k * px, -lift)
            out.single, out.slant = body.single, body.slant
            return out
        path, over = QPainterPath(), not n.mark.startswith("under")
        edge = -(body.h + 3 * thick) if over else body.d + 3 * thick
        if n.mark in ("over", "under"):
            out.rule(0, edge - (thick if over else 0), w, thick)
            tall = 5 * thick
        elif n.mark in ("wide-hat", "wide-tilde"):
            rise = min(0.36, 0.16 + 0.05 * w / px) * px
            y = -(body.h + 1.5 * thick)
            if n.mark == "wide-hat":
                path.moveTo(0.04 * px, y)
                path.lineTo(w / 2, y - rise)
                path.lineTo(w - 0.04 * px, y)
            else:
                path.moveTo(0, y - rise * 0.15)
                path.cubicTo(w * 0.3, y - rise * 1.6, w * 0.62, y + rise * 0.8, w, y - rise * 0.85)
            out.path(path, 0.055 * px)
            tall = rise + 3 * thick
        elif n.mark.endswith("brace"):
            r, s = 0.16 * px, -1.0 if over else 1.0
            path.moveTo(0, edge)
            path.cubicTo(0, edge + s * r, r * 0.6, edge + s * r, r * 1.6, edge + s * r)
            path.lineTo(w / 2 - r * 1.6, edge + s * r)
            path.cubicTo(w / 2 - r * 0.5, edge + s * r, w / 2, edge + s * r * 1.1, w / 2, edge + s * r * 2)
            path.cubicTo(w / 2, edge + s * r * 1.1, w / 2 + r * 0.5, edge + s * r, w / 2 + r * 1.6, edge + s * r)
            path.lineTo(w - r * 1.6, edge + s * r)
            path.cubicTo(w - r * 0.6, edge + s * r, w, edge + s * r, w, edge)
            out.path(path, 0.055 * px)
            tall = 3 * thick + 2 * r
        else:                                                   # an arrow over or under the whole
            y = edge + (-0.12 if over else 0.12) * px
            out.path(_arrow_path(0, w, y, px, n.mark.endswith(("right", "both")), n.mark.endswith(("left", "both"))), 0.05 * px)
            tall = 3 * thick + 0.26 * px
        if over:
            out.h = max(out.h, body.h + tall)
        else:
            out.d = max(out.d, body.d + tall)
        return out

    def _arrow(self, n: tex.Arrow, style: int, cramped: bool) -> Box:
        px, small = self.em(style), min(TINY, max(SCRIPT, style + 1))
        top = self.set(n.over, small, cramped) if n.over is not None else Box()
        low = self.set(n.under, small, True) if n.under is not None else Box()
        w = max(top.w, low.w) + 0.9 * px
        y = -AXIS * px
        out = Box(w, 0.4 * px, 0.0)
        if n.char == "⇌":
            out.path(_arrow_path(0, w, y - 0.09 * px, px, True, False, 0.7), 0.05 * px)
            out.path(_arrow_path(0, w, y + 0.09 * px, px, False, True, 0.7), 0.05 * px)
        elif n.char in "⇒⇐⇔":
            for k in (-0.07, 0.07):
                line = QPainterPath()
                line.moveTo((0.0 if n.char == "⇒" else 0.14) * px, y + k * px)
                line.lineTo(w - (0.0 if n.char == "⇐" else 0.14) * px, y + k * px)
                out.path(line, 0.05 * px)
            out.path(_arrow_path(0, w, y, px, n.char in "⇒⇔", n.char in "⇐⇔", 1.3, False), 0.05 * px)
        else:
            out.path(_arrow_path(0, w, y, px, n.char in "→↔↦", n.char in "←↔"), 0.05 * px)
            if n.char == "↦":
                out.rule(0, y - 0.14 * px, 0.05 * px, 0.28 * px)
        if n.over is not None:
            out.put(top, (w - top.w) / 2, y - 0.2 * px - top.d)
        if n.under is not None:
            out.put(low, (w - low.w) / 2, y + 0.24 * px + low.h)
        return out

    # -- tables of formulas ---------------------------------------------------------------------------------------------------
    def _grid(self, n: tex.Grid, style: int, cramped: bool) -> Box:
        inner = DISPLAY if n.kind == "aligned" else SCRIPT if n.kind == "small" else max(TEXT, style)
        px = self.em(max(TEXT, style) if n.kind != "small" else SCRIPT)
        cells = [[self.row(c.items if isinstance(c, tex.Row) else (c,), inner, False, before=ORD if n.kind == "aligned" and j % 2 else "")
                  for j, c in enumerate(r)] for r in n.rows]
        letters = [c for c in n.align if c != "|"]
        count = max(map(len, cells))
        letters += ["c"] * (count - len(letters))
        width = [max((r[j].w for r in cells if j < len(r)), default=0.0) for j in range(count)]
        strut = {"cases": 1.44, "aligned": 1.2, "small": 1.0}.get(n.kind, 1.28) * px
        extra = {"aligned": 0.35, "small": 0.05}.get(n.kind, 0.0) * px
        between = {"cases": 1.0, "small": 0.4}.get(n.kind, 0.95) * px
        rules, at = [], 0
        for c in n.align:
            if c == "|":
                rules.append(at)
            else:
                at += 1
        x, xs = 0.0, []
        for j in range(count):
            if j:
                x += (0.0 if j % 2 else 2.0 * px) if n.kind == "aligned" and count > 1 and n.align.startswith("r") else between
            xs.append(x)
            x += width[j]
        wide, y, ys = x, 0.0, []
        for k, r in enumerate(cells):
            up, down = max([0.7 * strut] + [c.h for c in r]), max([0.3 * strut] + [c.d for c in r])
            if k:
                y += extra
            if n.kind == "matrix" or n.kind == "small":
                up, down = max(up, max((c.h for c in r), default=0) + 0.06 * px), max(down, max((c.d for c in r), default=0) + 0.06 * px)
            ys.append((y, y + up))
            y += up + down
        top = -(y / 2 + AXIS * px)
        body = Box(wide, -top, top + y)
        for (_, base), r in zip(ys, cells):
            for j, c in enumerate(r):
                shift = {"l": 0.0, "r": width[j] - c.w}.get(letters[j], (width[j] - c.w) / 2)
                body.put(c, xs[j] + shift, top + base)
        for k in n.lines:
            edge = ys[k][0] if k < len(ys) else y
            body.rule(-0.1 * px, top + edge - 0.5, wide + 0.2 * px, max(1.0, 0.04 * px))
        for j in rules:
            at = -0.3 * px if j == 0 else wide + 0.3 * px if j >= count else (xs[j - 1] + width[j - 1] + xs[j]) / 2
            body.rule(at, top, max(1.0, 0.04 * px), y)
        if not (n.left or n.right):
            return body
        pad = Box((0.1 if n.kind == "cases" else 0.18) * px)
        end = Box(0.18 * px)
        parts = [self.bracket(n.left, y, TEXT), pad, body, end, self.bracket(n.right, y, TEXT)]
        return self.beside(*(parts if n.right else parts[:3]))


def _arrow_path(a: float, b: float, y: float, px: float, right: bool, left: bool, head: float = 1.0, line: bool = True) -> QPainterPath:
    path, k = QPainterPath(), 0.13 * px * head
    if line:
        path.moveTo(a, y)
        path.lineTo(b, y)
    if right:
        path.moveTo(b - k * 1.25, y - k)
        path.quadTo(b - k * 0.5, y - k * 0.2, b, y)
        path.quadTo(b - k * 0.5, y + k * 0.2, b - k * 1.25, y + k)
    if left:
        path.moveTo(a + k * 1.25, y - k)
        path.quadTo(a + k * 0.5, y - k * 0.2, a, y)
        path.quadTo(a + k * 0.5, y + k * 0.2, a + k * 1.25, y + k)
    return path


# -- a formula, ready to draw --------------------------------------------------------------------------------
class Formula:
    def __init__(self, box: Box, source: str, tag: str = "") -> None:
        self.source, self.tag = source, tag
        self.width, self.ascent, self.depth = box.w + box.slant, box.h, box.d
        self._runs: list[tuple[str, QGlyphRun]] = []
        self._rest: list[tuple] = []
        groups: dict[tuple, tuple[list, list]] = {}
        for op in box.ops:
            if op[0] == "glyph":
                kind, x, y, color, face, px, index = op
                indexes, places = groups.setdefault((color, face, round(px, 3)), ([], []))
                indexes.append(index)
                places.append(QPointF(x, y))
            else:
                self._rest.append(op)
        for (color, face, px), (indexes, places) in groups.items():
            run = QGlyphRun()
            run.setRawFont(_font(face, px))
            run.setGlyphIndexes(indexes)
            run.setPositions(places)
            self._runs.append((color, run))

    @property
    def height(self) -> float:
        return self.ascent + self.depth

    def paint(self, p: QPainter, x: float, baseline: float, color: QColor) -> None:
        p.save()
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        p.translate(x, baseline)
        ink = self._ink(color)
        for own, run in self._runs:
            p.setPen(ink(own))
            p.drawGlyphRun(QPointF(0, 0), run)
        for op in self._rest:
            kind, ox, oy, own = op[:4]
            if kind == "rule":
                p.fillRect(QRectF(ox, oy, op[4], op[5]), ink(own))
            elif kind == "path":
                p.save()
                p.translate(ox, oy)
                if op[5]:
                    p.setPen(QPen(ink(own), max(1.0, op[5]), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawPath(op[4])
                else:
                    p.fillPath(op[4], ink(own))
                p.restore()
            else:
                p.setPen(ink(own))
                p.setFont(words_font(op[5], op[6]))
                p.drawText(QPointF(ox, oy), op[4])
        p.restore()

    @staticmethod
    def _ink(color: QColor):
        def ink(own: str) -> QColor:
            if not own:
                return color
            c = QColor(own)
            c.setAlphaF(color.alphaF())
            return c
        return ink


def _tag(row: tex.Row) -> str:
    for item in row.items:
        if isinstance(item, tex.Tag) and isinstance(item.body, tex.Words):
            return item.body.text
    return ""


@lru_cache(maxsize=1024)
def lay(source: str, px: float, display: bool = False) -> Formula:
    """A formula beside text of ``px`` pixels. Never raises: what cannot be set is shown as it was written."""
    tree = tex.parse(source)
    try:
        box = _Setter(px * SCALE).set(tree, DISPLAY if display else TEXT)
    except (RecursionError, KeyError, ValueError, IndexError, AttributeError, TypeError):
        log.warning("a formula could not be set (%d characters)", len(source), exc_info=True)
        box = _Setter(px * SCALE).words(source, "ui", px * SCALE)
    return Formula(box, source, _tag(tree))


def pieces(source: str, px: float) -> list[Formula]:
    """A long formula inside a sentence, cut after its relations (= ⇒ <), so that the line can break there."""
    whole = lay(source, px)
    if whole.width < 11 * px * SCALE:
        return [whole]
    items, parts, last = tex.parse(source).items, [], []
    for item in items:
        last.append(item)
        if tex.atom_class(item) == REL and len(last) > 1:
            parts.append(last)
            last = []
    if last:
        parts.append(last)
    if len(parts) < 2:
        return [whole]
    out = []
    setter = _Setter(px * SCALE)
    for k, part in enumerate(parts):
        box = setter.row(part, TEXT)
        if k < len(parts) - 1:
            box.w += THICK * px * SCALE
        out.append(Formula(box, source if k == 0 else ""))
    return out
