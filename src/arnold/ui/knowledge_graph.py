"""The vault as a map: every note a dot, every link a line (``knowledge/graph.py`` says what stands where).

Drag the ground to move, the wheel to zoom at the pointer, a dot to put it elsewhere, a click opens the note. Over a dot its
own links light up: those it makes in one colour, those that lead to it in another. Drawn only when something changes.
"""
from __future__ import annotations

import math
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from ..core.background import run_in_background
from ..knowledge import graph as G
from . import motion, theme
from .animated import Anim
from .chrome import _mixc
from .meters import PART_COLORS

UNIT = 46.0                                               # pixels between neighbours at zoom 1
OUT, IN = theme.FOCUS, theme.WARN                         # links it makes, links that lead to it
MOST_LABELS = 90


class GraphView(QWidget):
    opened = Signal(str, str)                             # path, or "" and the name of a note that is not there

    def __init__(self, knowledge) -> None:
        super().__init__()
        self.k = knowledge
        self.graph, self.spots = G.Graph(), []
        self.zoom, self.pan = 1.0, QPointF()
        self.over, self.chosen = -1, ""
        self.off: set[str] = set()                         # groups put out by a click on their name
        self.found: Optional[set[str]] = None              # what the search leaves lit
        self.missing = True
        self._drag, self._stale, self._run, self._fit = None, True, 0, True
        self._links: tuple[set[int], set[int]] = (set(), set())
        self._names: list[tuple[QRectF, str]] = []
        self.anim = Anim(self)
        self.setMouseTracking(True)
        self.setMinimumSize(240, 200)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Map of the notes")

    # -- what it shows ------------------------------------------------------------------------------------------------
    def refresh(self) -> None:
        """The vault changed: worked out again in the background, once somebody looks."""
        self._stale = True
        if self.isVisible():
            self._build()

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        if self._stale:
            self._build()

    def _build(self) -> None:
        index = self.k.index
        self._stale = False
        self._run += 1
        run, missing = self._run, self.missing
        if index is None:
            self._take(run, (G.Graph(), []))
            return
        before = {d.name: p for d, p in zip(self.graph.dots, self.spots)}

        def work():
            g = G.build(index, missing)
            return g, G.places(g, before)

        run_in_background(work, lambda got: self._take(run, got))

    def _take(self, run: int, got) -> None:
        if run != self._run:
            return                                         # a newer one is on its way
        try:
            first = not self.graph.dots
            self.graph, self.spots = got
            self._drag, self.over, self._links = None, -1, (set(), set())
            if first or self._fit:
                self.fit()
            self.anim.track("in", 0.0 if first else 1.0)
            if first:
                self.anim.go("in", 1.0, 420, motion.RELEASE)
            self.update()
        except RuntimeError:                               # the page is gone
            pass

    def set_missing(self, on: bool) -> None:
        self.missing = on
        self.refresh()

    def set_found(self, paths: Optional[set[str]]) -> None:
        if paths != self.found:
            self.found = paths
            self.update()

    def choose(self, path: str) -> None:
        if path != self.chosen:
            self.chosen = path
            self.update()

    def color(self, group: str) -> str:
        colors = list(PART_COLORS.values())
        at = self.graph.groups.index(group) if group in self.graph.groups else 0
        return colors[at] if at < len(colors) else theme.MUTED

    def lit(self, i: int) -> bool:
        d = self.graph.dots[i]
        return d.group not in self.off and (self.found is None or d.path in self.found)

    # -- places --------------------------------------------------------------------------------------------------------
    def fit(self) -> None:
        self._fit = True
        if not self.spots:
            self.zoom, self.pan = 1.0, QPointF()
            return
        xs, ys = [x for x, _y in self.spots], [y for _x, y in self.spots]
        w, h = max(1.0, max(xs) - min(xs)) * UNIT, max(1.0, max(ys) - min(ys)) * UNIT
        self.zoom = max(0.08, min(1.8, (self.width() - 150) / w, (self.height() - 130) / h))
        self.pan = QPointF(-(max(xs) + min(xs)) / 2 * UNIT * self.zoom, -(max(ys) + min(ys)) / 2 * UNIT * self.zoom - 8)
        self.update()

    def at(self, i: int) -> QPointF:
        x, y = self.spots[i]
        s = UNIT * self.zoom
        return QPointF(self.width() / 2 + self.pan.x() + x * s, self.height() / 2 + self.pan.y() + y * s)

    def size_of(self, i: int) -> float:
        return (5.0 + 2.1 * math.sqrt(self.graph.dots[i].weight)) * max(0.55, min(1.5, math.sqrt(self.zoom)))

    def hit(self, pos: QPointF) -> int:
        best, at = 1e9, -1
        for i in range(len(self.spots)):
            c = self.at(i)
            d = math.hypot(c.x() - pos.x(), c.y() - pos.y()) - self.size_of(i)
            if d < min(best, 6) and self.lit(i):
                best, at = d, i
        return at

    # -- the hand ---------------------------------------------------------------------------------------------------------
    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        if self._fit:
            self.fit()

    def wheelEvent(self, e) -> None:  # noqa: N802
        old = self.zoom
        self.zoom = max(0.08, min(5.0, old * math.pow(1.0015, e.angleDelta().y())))
        mid = QPointF(self.width() / 2, self.height() / 2)
        p = e.position() - mid
        self.pan = p - (p - self.pan) * (self.zoom / old)
        self._fit = False
        self.update()
        e.accept()

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() != Qt.MouseButton.LeftButton:
            return
        group = next((g for r, g in self._names if r.contains(e.position())), None)
        if group is not None:
            self.off ^= {group}
            self.update()
            return
        self._drag = (self.hit(e.position()), e.position(), QPointF(self.pan), False)

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        pos = e.position()
        if self._drag is None:
            over = self.hit(pos)
            if over != self.over:
                self.over = over
                if over >= 0:
                    self._links = self.graph.around(over)
                    self.anim.track("lit", 0.0)
                    self.anim.go("lit", 1.0, 140)
                self.setToolTip(self._words(over) if over >= 0 else "")
                self.update()
            hand = over >= 0 or any(r.contains(pos) for r, _g in self._names)
            self.setCursor(Qt.CursorShape.PointingHandCursor if hand else Qt.CursorShape.ArrowCursor)
            return
        i, start, pan, moved = self._drag
        if not moved and (pos - start).manhattanLength() < 5:
            return
        self._drag = (i, start, pan, True)
        if i >= 0:
            s = UNIT * self.zoom
            self.spots[i] = ((pos.x() - self.width() / 2 - self.pan.x()) / s, (pos.y() - self.height() / 2 - self.pan.y()) / s)
        else:
            self.pan = pan + (pos - start)
            self._fit = False
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self.update()

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if self._drag is None:
            return
        i, _s, _p, moved = self._drag
        self._drag = None
        if i >= 0 and not moved:
            d = self.graph.dots[i]
            self.opened.emit(d.path, d.name)
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802
        if self.hit(e.position()) < 0:
            self.fit()

    def leaveEvent(self, _e) -> None:  # noqa: N802
        if self.over >= 0:
            self.over = -1
            self.update()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        step = {Qt.Key.Key_Left: (60, 0), Qt.Key.Key_Right: (-60, 0), Qt.Key.Key_Up: (0, 60), Qt.Key.Key_Down: (0, -60)}.get(e.key())
        if step:
            self.pan += QPointF(*step)
            self._fit = False
        elif e.text() in ("+", "-"):
            self.zoom = max(0.08, min(5.0, self.zoom * (1.2 if e.text() == "+" else 1 / 1.2)))
            self._fit = False
        elif e.text() == "0":
            self.fit()
        else:
            super().keyPressEvent(e)
            return
        self.update()

    def _words(self, i: int) -> str:
        d, (out, back) = self.graph.dots[i], self._links
        return f"{d.name}\nNo note yet: click to make it" if d.missing else f"{d.name}\n{d.group}\nLinks to {len(out)}, linked from {len(back)}"

    # -- the picture --------------------------------------------------------------------------------------------------------
    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        whole = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.PANEL))
        p.drawRoundedRect(whole, theme.R_CARD, theme.R_CARD)
        p.setClipRect(whole.adjusted(1, 1, -1, -1))
        dots = self.graph.dots
        if not dots:
            p.setPen(QColor(theme.MUTED))
            p.setFont(theme.ui_font(14))
            p.drawText(whole, int(Qt.AlignmentFlag.AlignCenter), "No notes yet." if self.k.ready else "No folder is open.")
            p.end()
            return
        come, glow = self.anim.value("in", 1.0), self.anim.value("lit", 1.0) if self.over >= 0 else 0.0
        middle = QPointF(self.width() / 2, self.height() / 2)
        at = [middle + (self.at(i) - middle) * (0.86 + 0.14 * come) for i in range(len(dots))]
        lit = [self.lit(i) for i in range(len(dots))]
        sizes = [self.size_of(i) for i in range(len(dots))]
        near = {self.over} | self._links[0] | self._links[1] if self.over >= 0 else set()
        p.setOpacity(come)
        quiet, faint = QPen(QColor(150, 172, 192, 70), 1.0), QPen(QColor(150, 172, 192, 16), 1.0)
        for a, b in self.graph.lines:
            own = self.over in (a, b)
            if own:
                continue
            p.setPen(faint if self.over >= 0 or not (lit[a] and lit[b]) else quiet)
            p.drawLine(at[a], at[b])
        if self.over >= 0:
            for a, b in self.graph.lines:
                if self.over in (a, b):
                    color = QColor(OUT if a == self.over else IN)
                    color.setAlphaF(0.25 + 0.6 * glow)
                    p.setPen(QPen(color, 1.6))
                    p.drawLine(at[a], at[b])
                    self._arrow(p, at[a], at[b], sizes[b], color)
        for i, d in enumerate(dots):
            shown = lit[i] and (self.over < 0 or i in near)
            color = QColor(self.color(d.group))
            r = sizes[i]
            p.setOpacity(come * (1.0 if shown else 0.16))
            if d.path and d.path == self.chosen or i == self.over:
                halo = QRadialGradient(at[i], r * 2.6)
                soft = QColor(color)
                soft.setAlpha(110)
                halo.setColorAt(0.3, soft)
                soft.setAlpha(0)
                halo.setColorAt(1, soft)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(halo)
                p.drawEllipse(at[i], r * 2.6, r * 2.6)
            if d.missing:
                p.setBrush(QColor(theme.PANEL))
                p.setPen(QPen(QColor(theme.MUTED), 1.2, Qt.PenStyle.DotLine))
            else:
                p.setBrush(color)
                p.setPen(QPen(QColor(theme.TEXT if d.path == self.chosen else _mixc(theme.PANEL, color, 0.25)), 1.6))
            p.drawEllipse(at[i], r, r)
        self._labels(p, at, sizes, lit, near, come)
        p.setOpacity(1.0)
        self._legend(p)
        p.end()

    @staticmethod
    def _arrow(p: QPainter, a: QPointF, b: QPointF, r: float, color: QColor) -> None:
        d = b - a
        n = math.hypot(d.x(), d.y())
        if n < r + 14:
            return
        u = d / n
        tip, side = b - u * (r + 3), QPointF(-u.y(), u.x())
        p.setBrush(color)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPolygon([tip, tip - u * 8 + side * 3.6, tip - u * 8 - side * 3.6])

    def _labels(self, p: QPainter, at, sizes, lit, near, come: float) -> None:
        """The names that find room: the pointer's and its neighbours' first, then the best linked."""
        font = theme.ui_font(12, QFont.Weight.Medium)
        fm = QFontMetricsF(font)
        p.setFont(font)
        dots, taken, n = self.graph.dots, [], 0
        order = sorted(range(len(dots)), key=lambda i: (i != self.over, dots[i].path != self.chosen or not self.chosen, i not in near, -dots[i].weight))
        for i in order:
            if n >= MOST_LABELS or not lit[i] or self.over >= 0 and i not in near:
                continue
            if not -40 < at[i].x() < self.width() + 40 or not -20 < at[i].y() < self.height() + 20:
                continue
            words = fm.elidedText(dots[i].name, Qt.TextElideMode.ElideRight, 210 if i == self.over else 150)
            w = fm.horizontalAdvance(words) + 6
            r = QRectF(at[i].x() - w / 2, at[i].y() + sizes[i] + 3, w, 16)
            if i != self.over and any(r.intersects(t) for t in taken):
                continue
            taken.append(r)
            n += 1
            p.setOpacity(come * 0.75)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.PANEL))
            p.drawRoundedRect(r, 4, 4)
            p.setOpacity(come)
            p.setPen(QColor(theme.TEXT if i == self.over or dots[i].path == self.chosen else theme.MUTED if dots[i].missing else theme.TEXT_2))
            p.drawText(r, int(Qt.AlignmentFlag.AlignCenter), words)

    def _legend(self, p: QPainter) -> None:
        font = theme.ui_font(12)
        fm = QFontMetricsF(font)
        p.setFont(font)
        rows, self._names = self.graph.groups[:len(PART_COLORS)], []
        wide = min(190.0, max((fm.horizontalAdvance(g) for g in rows), default=0) + 40)
        box = QRectF(12, 12, wide, len(rows) * 22 + 10)
        if len(rows) > 1 and box.height() < self.height() - 60:
            p.setPen(Qt.PenStyle.NoPen)
            back = QColor(theme.CANVAS)
            back.setAlpha(205)
            p.setBrush(back)
            p.drawRoundedRect(box, theme.R_CONTROL, theme.R_CONTROL)
            for i, g in enumerate(rows):
                r, on = QRectF(box.left(), box.top() + 5 + i * 22, wide, 22), g not in self.off
                self._names.append((r, g))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(self.color(g)) if on else QColor(theme.HAIRLINE))
                p.drawEllipse(QPointF(r.left() + 14, r.center().y()), 4.5, 4.5)
                p.setPen(QColor(theme.TEXT_2 if on else theme.FAINT))
                p.drawText(r.adjusted(26, 0, -6, 0), int(Qt.AlignmentFlag.AlignVCenter), fm.elidedText(g, Qt.TextElideMode.ElideRight, wide - 34))
        if self.over >= 0:
            x = 16.0
            for color, words in ((OUT, "links to"), (IN, "linked from")):
                p.setPen(QPen(QColor(color), 2))
                y = self.height() - 18.0
                p.drawLine(QPointF(x, y), QPointF(x + 16, y))
                p.setPen(QColor(theme.TEXT_2))
                p.drawText(QRectF(x + 22, y - 9, 90, 18), int(Qt.AlignmentFlag.AlignVCenter), words)
                x += 30 + fm.horizontalAdvance(words) + 14
