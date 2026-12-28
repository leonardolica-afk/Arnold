"""What may be wider than the column it stands in: equations on a line of their own, and tables.

Both first try to fit: an equation breaks after its relations or gets a little smaller, a table gives its columns less room. What is
still too wide moves sideways (drag it, Shift and the wheel, or a touchpad), and the page around it never does. A small button copies
the equation as LaTeX, and the table as cells that a spreadsheet takes.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QMenu, QSizePolicy, QWidget

from ..maths import tex
from ..maths.find import formulas
from . import theme
from .chrome import IconButton
from .formula import DISPLAY, SCALE, Formula, _Setter, lay
from .prose import Para, inline

BAR = 9                                      # the room under a thing that moves sideways


class Wide(QWidget):
    """A picture with a size of its own in a column that may be narrower."""

    what = "Copy"

    def __init__(self, color: str = theme.TEXT, size: int = 15, dim: float = 0.5, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.color, self.size_px, self.dim = color, size, dim
        self.heard = True
        self.shift = 0.0
        self._grab: Optional[tuple[float, float]] = None
        self._laid = -1
        self._high = 20
        self._asked: dict[int, int] = {}      # heights at other widths
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.btn = IconButton("copy", self.what, size=QSize(26, 26))
        self.btn.setParent(self)
        self.btn.setStyleSheet(f"background: {theme.RAISED}; border-radius: 6px;")
        self.btn.clicked.connect(self.copy)
        self.btn.hide()

    # what a kind of thing fills in
    def measure(self, width: int) -> tuple[float, float]:
        """How wide and how high it is in a column of this width."""
        raise NotImplementedError

    def draw(self, p: QPainter, ink: QColor, pale: float) -> None:
        raise NotImplementedError

    def source(self) -> str:
        raise NotImplementedError

    # -- size ------------------------------------------------------------------------------------------------------
    def changed(self) -> None:
        self._laid = -1
        self._asked.clear()
        self._fit(self.width())
        self.updateGeometry()
        self.update()

    def _fit(self, width: int) -> int:
        if width != self._laid:
            self.wide, high = self.measure(max(40, width))
            self._laid, self._high = width, int(high + 0.999) + (BAR if self.wide > width + 0.5 else 0)
            self.shift = max(0.0, min(self.shift, self.most()))
        return self._high

    def most(self) -> float:
        return max(0.0, self.wide - self._laid)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        keep = self._laid
        if width == keep:
            return self._high
        if width not in self._asked:
            self._asked[width] = self._fit(width)
            if keep >= 0:
                self._fit(keep)
        return self._asked[width]

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.width() if self.width() > 0 else 200, self._fit(self.width()) if self.width() > 0 else 20)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(40, self._fit(self.width()) if self.width() > 0 else 20)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self._fit(self.width())
            self.updateGeometry()
        self.btn.move(self.width() - self.btn.width() - 4, 4)

    # -- picture -----------------------------------------------------------------------------------------------------
    def set_heard(self, heard: bool) -> None:
        if heard != self.heard:
            self.heard = heard
            self.update()

    def set_color(self, color: str) -> None:
        if color != self.color:
            self.color = color
            self.changed()

    def paintEvent(self, _e) -> None:  # noqa: N802
        self._fit(self.width())
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        pale = 1.0 if self.heard else self.dim
        ink = QColor(self.color)
        ink.setAlphaF(pale)
        p.save()
        p.translate(-self.shift, 0)
        self.draw(p, ink, pale)
        p.restore()
        most = self.most()
        if most > 0.5:
            track, y = self.width() - 4.0, self.height() - 4.0
            length = max(28.0, track * self.width() / self.wide)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.HAIRLINE))
            p.drawRoundedRect(QRectF(2, y, track, 3), 1.5, 1.5)
            p.setBrush(QColor(theme.FAINT))
            p.drawRoundedRect(QRectF(2 + (track - length) * self.shift / most, y, length, 3), 1.5, 1.5)

    # -- moving sideways -----------------------------------------------------------------------------------------------
    def move_to(self, shift: float) -> None:
        shift = max(0.0, min(shift, self.most()))
        if shift != self.shift:
            self.shift = shift
            self.update()

    def wheelEvent(self, e) -> None:  # noqa: N802
        d = e.pixelDelta() if not e.pixelDelta().isNull() else e.angleDelta() / 2
        side = d.x() or (d.y() if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else 0)
        if self.most() > 0.5 and side and abs(d.x()) >= abs(d.y()) or side and e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.move_to(self.shift - side)
            e.accept()
        else:
            e.ignore()                                                # up and down belongs to the page

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton and self.most() > 0.5:
            self._grab = (e.position().x(), self.shift)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        else:
            super().mousePressEvent(e)

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self._grab is not None:
            self.move_to(self._grab[1] - (e.position().x() - self._grab[0]))

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        self._grab = None
        self.setCursor(Qt.CursorShape.OpenHandCursor if self.most() > 0.5 else Qt.CursorShape.ArrowCursor)

    # -- copying ---------------------------------------------------------------------------------------------------------
    def enterEvent(self, e) -> None:  # noqa: N802
        super().enterEvent(e)
        self.setCursor(Qt.CursorShape.OpenHandCursor if self.most() > 0.5 else Qt.CursorShape.ArrowCursor)
        self.btn.show()
        self.btn.raise_()

    def leaveEvent(self, e) -> None:  # noqa: N802
        super().leaveEvent(e)
        self.btn.hide()

    def copy(self) -> None:
        QGuiApplication.clipboard().setText(self.source())
        self.btn.set_icon("check")
        self.btn.setToolTip("Copied")
        QTimer.singleShot(1500, self.btn, lambda: (self.btn.set_icon("copy"), self.btn.setToolTip(self.what)))

    def contextMenuEvent(self, e) -> None:  # noqa: N802
        menu = QMenu(self)
        menu.addAction(self.what).triggered.connect(lambda: self.copy())
        menu.exec(e.globalPos())
        menu.deleteLater()


# -- equations ----------------------------------------------------------------------------------------------------
def _broken(source: str, px: float, width: float) -> Optional[list[tuple[float, Formula]]]:
    """An equation in lines that fit, each with its indent; None when it has no place to break."""
    tree = tex.parse(source)
    items = [i for i in tree.items if not isinstance(i, tex.Tag)]
    if len(items) == 1 and isinstance(items[0], tex.Row):
        items = list(items[0].items)
    parts: list[list] = [[]]
    for item in items:
        if tex.atom_class(item) == tex.REL and any(not isinstance(i, tex.Space) for i in parts[-1]):
            parts.append([])
        parts[-1].append(item)
    if len(parts) < 2:
        return None
    setter, indent = _Setter(px * SCALE), 1.6 * px
    lines: list[list] = []
    for part in parts:
        trial = (lines[-1] if lines else []) + part
        if lines and setter.row(trial, DISPLAY).w + (indent if len(lines) > 1 else 0) <= width:
            lines[-1] = trial
        else:
            lines.append(list(part))
    if len(lines) < 2:
        return None
    out = [(indent if k else 0.0, Formula(setter.row(line, DISPLAY), "")) for k, line in enumerate(lines)]
    return out if all(x + f.width <= width for x, f in out) else None


class Equation(Wide):
    what = "Copy as LaTeX"

    def __init__(self, source: str = "", color: str = theme.TEXT, size: int = 15, dim: float = 0.5, parent: Optional[QWidget] = None) -> None:
        super().__init__(color, size, dim, parent)
        self.tex = ""
        self.lines: list[tuple[float, float, Formula]] = []
        self.scale = 1.0
        self.wide = 0.0
        self.set_source(source)

    def set_source(self, source: str) -> None:
        source = source.strip()
        if source != self.tex or not self.lines:
            self.tex = source
            self.setAccessibleName(source)
            self.changed()

    def source(self) -> str:
        return self.tex

    def measure(self, width: int) -> tuple[float, float]:
        px, pad = self.size_px + 1, 7.0
        whole = lay(self.tex, px, True)
        self.tag = lay(rf"\text{{({whole.tag})}}", self.size_px) if whole.tag else None
        side = self.tag.width + 18 if self.tag else 0.0
        room = width - side - 2
        self.scale, placed = 1.0, [(0.0, whole)]
        if whole.width > room:
            broken = _broken(self.tex, px, room) if whole.width * 0.86 > room else None
            if broken:
                placed = broken
            else:
                self.scale = max(0.74, room / whole.width)
        k, y, self.lines = self.scale, pad, []
        wide = max(x + f.width for x, f in placed) * k
        left = max(0.0, (room - wide) / 2)
        for x, f in placed:
            y += f.ascent * k
            self.lines.append((left + x, y, f))
            y += f.depth * k + (8 if len(placed) > 1 else 0)
        high = max(y + pad - (8 if len(placed) > 1 else 0), 24.0)
        return (width if wide <= room else wide + side + 4), high

    def draw(self, p: QPainter, ink: QColor, pale: float) -> None:
        for x, y, f in self.lines:
            p.save()
            p.translate(x, y)
            p.scale(self.scale, self.scale)
            f.paint(p, 0, 0, ink)
            p.restore()
        if self.tag is not None:
            soft = QColor(theme.MUTED)
            soft.setAlphaF(pale)
            self.tag.paint(p, max(self.width(), self.wide) - self.tag.width - 2, self.lines[len(self.lines) // 2][1], soft)


# -- tables ---------------------------------------------------------------------------------------------------------
RULE = re.compile(r"^[ \t]*\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$")
_NUMBER = re.compile(r"[-+−±≈~<>≤≥]?\s?(?:[$€£¥]|R\$|US\$)?\s?\d[\d.,\s]*(?:\s?(?:%|[a-zA-Zµ°]{1,4}(?:/[a-zA-Z]{1,3}[²³]?)?|×))?|[-–—]|")


@dataclass(frozen=True)
class Cell:
    text: str
    at: int                                 # where it begins in the table's source


def cells(line: str, at: int = 0) -> list[Cell]:
    """A row's cells. A bar inside a formula, inside code or after a backslash divides nothing."""
    solid = [(f.start, f.end) for f in formulas(line)] + [m.span() for m in re.finditer(r"`[^`]*`|\\\|", line)]
    bars = [k for k, c in enumerate(line) if c == "|" and not any(a <= k < b for a, b in solid)]
    stop = len(line.rstrip())
    edges = [-1, *bars, stop]
    out = []
    for a, b in zip(edges, edges[1:]):
        words = line[a + 1:b]
        lead = len(words) - len(words.lstrip())
        out.append(Cell(words.strip().replace("\\|", "|"), at + a + 1 + lead))
    if bars and not line[:bars[0]].strip():
        out.pop(0)
    if bars and bars[-1] == stop - 1:
        out.pop()
    return out


class Table(Wide):
    what = "Copy as cells (paste into a spreadsheet)"
    PAD_X, PAD_Y, MOST = 12, 7, 340

    def __init__(self, source: str = "", color: str = theme.TEXT, size: int = 14, dim: float = 0.5, parent: Optional[QWidget] = None) -> None:
        super().__init__(color, size, dim, parent)
        self.raw = ""
        self.rows: list[list[tuple[Cell, Para]]] = []
        self.align: list[str] = []
        self.wide = 0.0
        self.columns: list[float] = []
        self.heights: list[float] = []
        self.set_source(source)

    def set_source(self, raw: str) -> None:
        if raw == self.raw and self.rows:
            return
        self.raw = raw
        lines = raw.split("\n")
        at, rows, old = 0, [], self.rows
        for k, line in enumerate(lines):
            if k != 1 and line.strip():
                row = []
                for j, cell in enumerate(cells(line, at)):
                    was = old[len(rows)][j] if len(rows) < len(old) and j < len(old[len(rows)]) else None
                    row.append(was if was is not None and was[0] == cell else (cell, self._para(cell, not rows)))
                rows.append(row)
            at += len(line) + 1
        marks = [c.text for c in cells(lines[1])] if len(lines) > 1 else []
        count = len(rows[0]) if rows else 0
        self.rows = [r[:count] for r in rows]
        self.align = []
        for j in range(count):
            m = marks[j] if j < len(marks) else ""
            told = "c" if m.startswith(":") and m.endswith(":") and len(m) > 1 else "r" if m.endswith(":") else "l" if m.startswith(":") else ""
            body = [r[j][0].text for r in self.rows[1:] if j < len(r)]
            numbers = any(re.search(r"\d", t) for t in body) and all(_NUMBER.fullmatch(t.strip("*$ ")) for t in body)
            self.align.append(told or ("r" if numbers and j else "l"))
        self.setAccessibleName("Table: " + "; ".join(", ".join(c.text for c, _p in r) for r in self.rows[:12]))
        self.changed()

    def _para(self, cell: Cell, head: bool) -> Para:
        color = theme.TEXT_2 if head and self.color == theme.TEXT else self.color
        return Para(inline(cell.text, formulas(cell.text)), self.size_px - (1 if head else 0), color,
                    QFont.Weight.DemiBold if head else QFont.Weight.Normal, 1.42)

    def set_color(self, color: str) -> None:
        if color != self.color:
            raw, self.raw, self.color, self.rows = self.raw, "", color, []
            self.set_source(raw)

    def source(self) -> str:
        clean = str.maketrans({"\t": " ", "\n": " "})
        return "\n".join("\t".join(p.copy().translate(clean) for _c, p in r) for r in self.rows)

    def measure(self, width: int) -> tuple[float, float]:
        count = len(self.align)
        if not count:
            return 0.0, 1.0
        pad = 2 * self.PAD_X
        natural = [min(self.MOST, max((r[j][1].natural() for r in self.rows if j < len(r)), default=0.0) + 1) + pad for j in range(count)]
        # a column's least: its longest word, and its heading on one line unless that is long
        least = [min(n, max([min(150.0, r[j][1].least()) for r in self.rows if j < len(r)] + [min(110.0, self.rows[0][j][1].natural())]) + 2 + pad)
                 for j, n in enumerate(natural)]
        room = float(width) - 2
        if sum(natural) <= room:
            spare = room - sum(natural)                               # a small table does not stretch over a wide page
            grow = min(spare / count, 36.0)
            self.columns = [n + grow for n in natural]
        elif sum(least) >= room:
            self.columns = [max(a, min(b, 190.0 + pad)) for a, b in zip(least, natural)]      # it moves sideways anyway: room to read
        else:                                                         # what is missing comes from the columns with room to give
            k = (room - sum(least)) / max(1e-6, sum(natural) - sum(least))
            self.columns = [a + (b - a) * k for a, b in zip(least, natural)]
        self.heights = [max((para.lay(self.columns[j] - pad) for j, (_c, para) in enumerate(r)), default=0.0) + 2 * self.PAD_Y for r in self.rows]
        return sum(self.columns) + 2, sum(self.heights) + 2

    def draw(self, p: QPainter, ink: QColor, pale: float) -> None:
        if not self.rows:
            return
        wide, high = sum(self.columns), sum(self.heights)
        frame = QRectF(0.5, 0.5, wide + 1, high + 1)
        path = QPainterPath()
        path.addRoundedRect(frame, theme.R_CONTROL, theme.R_CONTROL)
        p.save()
        p.setClipPath(path, Qt.ClipOperation.IntersectClip)
        p.fillRect(frame, QColor(theme.PANEL))
        p.fillRect(QRectF(0, 0, wide + 2, self.heights[0] + 1), QColor(theme.RAISED))
        y = 1.0
        for i, row in enumerate(self.rows):
            if i > 0:
                p.fillRect(QRectF(0, y - 0.5, wide + 2, 1), QColor(theme.HAIRLINE_SOFT if i > 1 else theme.HAIRLINE))
            x = 1.0
            for j, (_cell, para) in enumerate(row):
                inner = self.heights[i] - 2 * self.PAD_Y
                para.paint(p, x + self.PAD_X, y + self.PAD_Y + (inner - para.height) / 2, None if self.heard else 0, self.dim, align=self.align[j])
                x += self.columns[j]
            y += self.heights[i]
        p.restore()
        p.setPen(QPen(QColor(theme.HAIRLINE), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
