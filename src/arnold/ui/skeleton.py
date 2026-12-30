"""Placeholders for things that are still on their way, in the shape they will have when they are there.

``Skeleton("tiles", 6)`` stands where a list of models will be, ``Skeleton("table", 5)`` where a table's rows
will be: soft blocks with one light passing over all of them together. Nothing is written on them and
nothing in them can be clicked; what they stand for says so beside them ("Searching Hugging Face…").

Each shape is a function of the width and a count: a list of blocks (x, y, width, height, corner). The
light is a function of ``motion.clock`` and is drawn about 30 times a second, only while the placeholder
can be seen, and not at all with reduced motion.
"""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import motion, theme
from .animated import driver, reduced_motion

BASE, LIT = QColor("#171E25"), QColor("#2A3641")
SWEEP, REST = 1.35, 0.35                    # seconds the light takes, and waits
FRAME_S = 1 / 30

Block = tuple[float, float, float, float, float]          # x, y, width, height, corner


# -- shapes ------------------------------------------------------------------------------------------------
def tiles(width: float, n: int) -> tuple[list[Block], list[Block], float]:
    """Models → a list: emblem, name, two words, one line of facts (as ``ModelTile``)."""
    frames, blocks, tall, gap = [], [], 78.0, 8.0
    names = (0.30, 0.24, 0.34, 0.21, 0.27, 0.31)
    for i in range(n):
        y = i * (tall + gap)
        frames.append((0.5, y + 0.5, width - 1, tall - 1, theme.R_CARD))
        blocks += [(14, y + 17, 44, 44, theme.R_CARD), (72, y + 16, max(90, width * names[i % 6]), 13, 4),
                   (72, y + 38, 96, 9, 4), (182, y + 38, 84, 9, 4), (72, y + 56, 150, 8, 4)]
        if width > 460:
            blocks.append((width - 96, y + 33, 72, 11, 4))
    return frames, blocks, n * tall + (n - 1) * gap


def cards(width: float, n: int) -> tuple[list[Block], list[Block], float]:
    """Models → the grid (as ``model_deck.grid``)."""
    from .model_deck import grid

    places, tall = grid(width, n)
    frames, blocks = [], []
    for i, r in enumerate(places):
        x, y, w = r.x(), r.y(), r.width()
        frames.append((x + 0.5, y + 0.5, w - 1, r.height() - 1, theme.R_CARD))
        blocks += [(x + 16, y + 16, 44, 44, theme.R_CARD), (x + 74, y + 22, w * (0.42, 0.34, 0.5)[i % 3], 13, 4), (x + 74, y + 44, w - 100, 8, 4),
                   (x + 16, y + 84, 96, 9, 4), (x + 16, y + 107, 120, 9, 4), (x + 16, y + 144, w * 0.6, 8, 4)]
    return frames, blocks, tall


def spotlights(width: float, n: int) -> tuple[list[Block], list[Block], float]:
    """Models → Recommended: cards side by side (as ``SpotlightCard``)."""
    cols, gap, tall = (2 if width >= 860 else 1), 20.0, 320.0
    w = (width - gap * (cols - 1)) / cols
    frames, blocks = [], []
    for i in range(n):
        x, y = (i % cols) * (w + gap), (i // cols) * (tall + gap)
        frames.append((x + 0.5, y + 0.5, w - 1, tall - 1, theme.R_CARD))
        blocks += [(x + 22, y + 22, w * 0.34, 12, 4), (x + 22, y + 54, 48, 48, theme.R_CARD), (x + 84, y + 58, w * 0.44, 14, 4),
                   (x + 84, y + 82, 110, 9, 4), (x + 22, y + 126, w - 44, 64, theme.R_CONTROL), (x + 22, y + 210, w * 0.38, 9, 4),
                   (x + 22, y + 230, w * 0.32, 9, 4), (x + w / 2, y + 210, w * 0.36, 9, 4), (x + w / 2, y + 230, w * 0.28, 9, 4),
                   (x + 22, y + tall - 54, 92, 32, theme.R_CONTROL), (x + w - 172, y + tall - 54, 150, 32, theme.R_CONTROL)]
    rows = (n + cols - 1) // cols
    return frames, blocks, rows * tall + (rows - 1) * gap


def table(width: float, n: int) -> tuple[list[Block], list[Block], float]:
    """Rows of a table: a name, two numbers, a button."""
    blocks, tall = [], 40.0
    names = (0.30, 0.26, 0.33, 0.24, 0.29)
    for i in range(n):
        y = i * tall
        blocks += [(12, y + 15, width * names[i % 5], 10, 4), (width * 0.46, y + 15, 54, 10, 4), (width * 0.62, y + 15, 84, 10, 4)]
        if width > 420:
            blocks.append((width - 104, y + 7, 92, 26, theme.R_MARK))
    return [], blocks, n * tall


def lines(width: float, n: int) -> tuple[list[Block], list[Block], float]:
    """Lines of text, the last one shorter."""
    share = (0.86, 0.74, 0.92, 0.66, 0.80)
    return [], [(0, 6 + i * 24, width * (share[i % 5] if i < n - 1 or n == 1 else 0.42), 10, 4) for i in range(n)], n * 24


SHAPES: dict[str, Callable[[float, int], tuple[list[Block], list[Block], float]]] = {
    "tiles": tiles, "cards": cards, "spotlights": spotlights, "table": table, "lines": lines}


def paint(p: QPainter, frames: list[Block], blocks: list[Block], width: float, now: Optional[float]) -> None:
    """Draw a shape; ``now`` places the light (None: no light)."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(theme.HAIRLINE_SOFT), 1))
    p.setBrush(QColor(theme.PANEL))
    for x, y, w, h, r in frames:
        p.drawRoundedRect(QRectF(x, y, w, h), r, r)
    p.setPen(Qt.PenStyle.NoPen)
    if now is None:
        p.setBrush(BASE)
    else:
        t = (now % (SWEEP + REST)) / SWEEP              # past 1: the light has left, the pause
        band = max(180.0, width * 0.28)
        at = -band + min(t, 1.0) * (width + 2 * band)
        g = QLinearGradient(at - band, 0, at + band, band * 0.35)
        g.setColorAt(0.0, BASE)
        g.setColorAt(0.5, LIT)
        g.setColorAt(1.0, BASE)
        p.setBrush(g)
    for x, y, w, h, r in blocks:
        p.drawRoundedRect(QRectF(x, y, w, h), r, r)


class Skeleton(QWidget):
    def __init__(self, shape: str, count: int = 4, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.shape, self.count = SHAPES[shape], max(1, count)
        self._token: Optional[int] = None
        self._last = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAccessibleName("Loading")
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return int(self.shape(width, self.count)[2]) + 1

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(400, self.heightForWidth(self.width() if self.width() > 50 else 400))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(120, self.heightForWidth(self.width() if self.width() > 50 else 400))

    # -- the light ------------------------------------------------------------------------------------------
    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._token is None and not reduced_motion():
            self._token = driver().register(self._tick)
            driver().wake()

    def hideEvent(self, event) -> None:  # noqa: N802
        self.rest()
        super().hideEvent(event)

    def rest(self) -> None:
        if self._token is not None:
            driver().unregister(self._token)
            self._token = None

    def _tick(self, now: float) -> bool:
        try:
            if not self.isVisible() or self.window().isMinimized():
                return False
            if now - self._last >= FRAME_S - 0.002:
                self._last = now
                self.update()
        except RuntimeError:                            # deleted between two frames
            self.rest()
            return False
        return True

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        frames, blocks, _ = self.shape(self.width(), self.count)
        seen = event.rect().adjusted(0, -2, 0, 2)        # inside a scrolling column only what shows is drawn
        inside = lambda b: b[1] + b[3] >= seen.top() and b[1] <= seen.bottom()      # noqa: E731
        paint(p, [f for f in frames if inside(f)], [b for b in blocks if inside(b)], self.width(),
              motion.clock() if self._token is not None else None)
