"""The instruments of the hardware panel: stacked memory bars, a ring, the table of parts, live graphs and tiles.

Every instrument is painted from numbers that were really measured (``core/monitor.py``); what nobody reports is said to
be "not reported" and never drawn. A new look arrives once a second: values glide to it, and the graphs scroll with the
clock, so the panel moves evenly instead of jumping. ``advance`` is called at most 30 times a second by the panel, and
an instrument only repaints when something on it moves and it can be seen.

Colour belongs to a part of Arnold and never to a rank, so a part keeps its colour when another one stops. The eight
colours are the visual engine's (checked for colour blindness on this surface); grey is everything that is not Arnold.
"""
from __future__ import annotations

import math
import time
from typing import Callable, Optional

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from . import icons, motion, theme
from .animated import ms, reduced_motion
from .motion import GestureTrack

PART_COLORS = {"window": "#338ced", "drawing": "#e76624", "core": "#00a888", "cortex": "#d28e05", "voice": "#e24d8b",
               "decision": "#0aac23", "browser": "#9887ef", "other": "#eb6263", "rest": "#4b5763"}
CPU_INK, GPU_INK = "#c58f4e", "#29a3bf"          # two series, never the colours of parts
TRACK = QColor(255, 255, 255, 15)
LINE = QColor(255, 255, 255, 20)
GLIDE_MS = 620
WINDOW_S = 120.0
LAG_S = 1.15                                # the newest look enters from the right edge instead of popping up there


def gb(mb: float) -> str:
    if mb >= 1000:
        return f"{mb / 1024:.1f} GB"
    return f"{mb:.0f} MB" if mb >= 0.5 else "–"


def percent(value: Optional[float]) -> str:
    return "–" if value is None or value < 0.05 else "< 1 %" if value < 0.95 else f"{value:.0f} %"


class Shared(QObject):
    """Which part the pointer is on: the bars, the ring and the table light up together."""

    changed = Signal()

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.key = ""

    def point(self, key: str) -> None:
        if key != self.key:
            self.key = key
            self.changed.emit()

    def fade(self, key: str) -> float:
        return 1.0 if not self.key or self.key == key else 0.32


class Flow:
    """Named values that glide to where they are sent."""

    def __init__(self) -> None:
        self.tracks: dict[str, GestureTrack] = {}

    def to(self, name: str, value: float, start: float = 0.0) -> None:
        now = motion.clock()
        track = self.tracks.get(name)
        if track is None:
            track = self.tracks[name] = GestureTrack(start)
        if abs(track.target - value) > 1e-6:
            track.go(now, value, ms(GLIDE_MS), motion.RELEASE)

    def at(self, name: str) -> float:
        track = self.tracks.get(name)
        return track.value(motion.clock()) if track else 0.0

    def settle(self) -> None:
        """Be there at once, without the way."""
        self.tracks = {name: GestureTrack(t.target) for name, t in self.tracks.items()}

    def moving(self, now: float) -> bool:
        return any(t.active(now) for t in self.tracks.values())


class Meter(QWidget):
    def __init__(self, height: int, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.flow = Flow()
        self._was = False

    def advance(self, now: float) -> None:
        """One step of the panel's clock: repaint while something moves, and once more when it stopped."""
        moving = self.flow.moving(now)
        if (moving or self._was) and not self.visibleRegion().isEmpty():
            self.update()
        self._was = moving

    def painter(self) -> QPainter:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        return p


def _text(p: QPainter, rect: QRectF, text: str, size: int, color: str, right: bool = False, medium: bool = False,
          center: bool = False) -> None:
    p.setFont(theme.number_font(size, QFont.Weight.Medium if medium else QFont.Weight.Normal))
    p.setPen(QColor(color))
    side = Qt.AlignmentFlag.AlignHCenter if center else Qt.AlignmentFlag.AlignRight if right else Qt.AlignmentFlag.AlignLeft
    p.drawText(rect, side | Qt.AlignmentFlag.AlignVCenter, text)


# -- memory ---------------------------------------------------------------------------------------------------------
class MemoryBar(Meter):
    """One kind of memory as one bar: Arnold's parts, the other programs, what is free, and what the dial keeps free."""

    def __init__(self, title: str, shared: Shared, parent: Optional[QWidget] = None) -> None:
        super().__init__(46, parent)
        self.title, self.shared = title, shared
        self.total = self.used = self.reserve = 0.0
        self.fed = False                             # nothing looked at yet
        self.names: dict[str, str] = {}
        self.sizes: dict[str, float] = {}
        self.setMouseTracking(True)
        shared.changed.connect(self.update)

    def feed(self, sizes: dict[str, float], names: dict[str, str], used: float, total: float, reserve: float = 0.0) -> None:
        self.sizes, self.names, self.used, self.total, self.reserve = dict(sizes), names, used, total, reserve
        self.fed = True
        for key in PART_COLORS:
            self.flow.to(key, sizes.get(key, 0.0) / total if total else 0.0)
        self.setAccessibleName(f"{self.title}: {gb(used)} of {gb(total)} in use")
        if reduced_motion():
            self.update()

    def _pieces(self) -> list[tuple[str, float, float]]:
        """(part, left, right) in pixels."""
        x, out, w = 0.0, [], float(self.width())
        for key in PART_COLORS:
            size = self.flow.at(key) * w
            if size > 0.6:
                out.append((key, x, min(w, x + size)))
                x += size
        return out

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        x = e.position().x()
        key = next((k for k, a, b in self._pieces() if a <= x < max(b, a + 4)), "") if e.position().y() > 20 else ""
        self.shared.point(key)
        if key:
            QToolTip.showText(e.globalPosition().toPoint(), f"{self.names.get(key, key)}: {gb(self.sizes.get(key, 0))}", self)
        elif e.position().y() > 20 and self.total:
            QToolTip.showText(e.globalPosition().toPoint(), f"Free: {gb(self.total - self.used)}", self)

    def leaveEvent(self, _e) -> None:  # noqa: N802
        self.shared.point("")

    def paintEvent(self, _e) -> None:  # noqa: N802
        p, w = self.painter(), float(self.width())
        _text(p, QRectF(0, 0, w, 20), self.title, 13, theme.TEXT_2)
        said = f"{self.used / 1024:.1f} of {self.total / 1024:.0f} GB" if self.total else "not reported" if self.fed else "…"
        _text(p, QRectF(0, 0, w, 20), said, 13, theme.TEXT, right=True)
        bar = QRectF(0, 28, w, 14)
        clip = QPainterPath()
        clip.addRoundedRect(bar, 4, 4)
        p.setClipPath(clip)
        p.fillRect(bar, TRACK)
        if self.reserve and self.total:                                # what the dial keeps free: hatched
            left = w * (1 - self.reserve / self.total)
            p.setPen(QPen(QColor(255, 255, 255, 34), 1))
            x = left
            while x < w + 14:
                p.drawLine(QPointF(x, 42), QPointF(x + 10, 28))
                x += 5
        pieces = self._pieces()
        for i, (key, a, b) in enumerate(pieces):
            c = QColor(PART_COLORS[key])
            c.setAlphaF(self.shared.fade(key))
            p.fillRect(QRectF(a, 28, max(1.0, b - a - (2 if i < len(pieces) - 1 or b < w - 2 else 0)), 14), c)


class Ring(Meter):
    """The same memory as a ring ("pizza"), with the part under the pointer, or the whole, in the middle."""

    def __init__(self, shared: Shared, side: int = 148, parent: Optional[QWidget] = None) -> None:
        super().__init__(side, parent)
        self.setFixedWidth(side)
        self.side, self.shared = side, shared
        self.sizes: dict[str, float] = {}
        self.names: dict[str, str] = {}
        self.used = self.total = 0.0
        self.setMouseTracking(True)
        shared.changed.connect(self.update)

    def feed(self, sizes: dict[str, float], names: dict[str, str], used: float, total: float) -> None:
        self.sizes, self.names, self.used, self.total = dict(sizes), names, used, total
        for key in PART_COLORS:
            self.flow.to(key, sizes.get(key, 0.0) / total if total else 0.0)
        if reduced_motion():
            self.update()

    def _arcs(self) -> list[tuple[str, float, float]]:
        at, out = 0.0, []
        for key in PART_COLORS:
            share = self.flow.at(key)
            if share > 0.002:
                out.append((key, at, share))
                at += share
        return out

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        c, p = self.side / 2, e.position()
        dx, dy = p.x() - c, p.y() - c
        key = ""
        if 0.55 * c < math.hypot(dx, dy) <= c:
            turn = (math.degrees(math.atan2(dx, -dy)) % 360) / 360
            key = next((k for k, a, share in self._arcs() if a <= turn < a + share), "")
        self.shared.point(key)

    def leaveEvent(self, _e) -> None:  # noqa: N802
        self.shared.point("")

    def paintEvent(self, _e) -> None:  # noqa: N802
        p, s = self.painter(), float(self.side)
        thick = 0.115 * s
        r = QRectF(thick / 2 + 1, thick / 2 + 1, s - thick - 2, s - thick - 2)
        pen = QPen(TRACK, thick)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        p.setPen(pen)
        p.drawEllipse(r)
        arcs = self._arcs()
        gap = math.degrees(2.0 / (r.width() / 2)) if len(arcs) > 1 else 0.0
        for key, at, share in arcs:
            c = QColor(PART_COLORS[key])
            c.setAlphaF(self.shared.fade(key))
            pen.setColor(c)
            p.setPen(pen)
            span = max(0.6, share * 360 - gap)
            p.drawArc(r, round((90 - at * 360) * 16), -round(span * 16))
        key = self.shared.key if self.shared.key in self.sizes else ""
        value = self.sizes[key] if key else self.used
        whole = f"of {self.total / 1024:.0f} GB" if self.total else ""
        name = self.names.get(key, "") if key else whole
        middle = QRectF(0.20 * s, 0.33 * s, 0.60 * s, 0.20 * s)
        _text(p, middle, gb(value) if self.total else "–", 19, theme.TEXT, center=True, medium=True)
        p.setFont(theme.ui_font(11))
        small = p.fontMetrics().elidedText(name, Qt.TextElideMode.ElideMiddle, round(0.62 * s))
        _text(p, QRectF(0.16 * s, 0.53 * s, 0.68 * s, 0.13 * s), small, 11, theme.MUTED, center=True)


class PartsTable(Meter):
    """Every part with its colour and its numbers: the legend of the bars, and the figures behind them."""

    ROW, HEAD = 25, 22
    COLUMNS = (("VRAM", 62), ("RAM", 62), ("CPU", 44), ("GPU", 44))

    def __init__(self, shared: Shared, parent: Optional[QWidget] = None, columns: Optional[tuple] = None) -> None:
        super().__init__(self.HEAD, parent)
        self.shared, self.columns = shared, columns or self.COLUMNS
        self.rows: list[tuple[str, str, tuple[str, ...]]] = []
        self.setMouseTracking(True)
        shared.changed.connect(self.update)

    def feed(self, rows: list[tuple[str, str, tuple[str, ...]]]) -> None:
        if rows != self.rows:
            self.rows = rows
            self.setFixedHeight(self.HEAD + self.ROW * len(rows))
            self.setAccessibleDescription("; ".join(f"{name}: " + ", ".join(
                f"{head} {value}" for (head, _w), value in zip(self.columns, values)) for _k, name, values in rows))
            self.update()

    def _row(self, y: float) -> Optional[tuple[str, str, tuple[str, ...]]]:
        i = int((y - self.HEAD) // self.ROW)
        return self.rows[i] if 0 <= i < len(self.rows) and y >= self.HEAD else None

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        row = self._row(e.position().y())
        self.shared.point(row[0] if row else "")
        self.setToolTip(row[1] if row else "")

    def leaveEvent(self, _e) -> None:  # noqa: N802
        self.shared.point("")

    def paintEvent(self, _e) -> None:  # noqa: N802
        p, w = self.painter(), float(self.width())
        right = w
        spots = []
        for head, width in reversed(self.columns):
            spots.insert(0, QRectF(right - width, 0, width, self.HEAD))
            _text(p, spots[0], head, 11, theme.FAINT, right=True)
            right -= width
        for i, (key, name, values) in enumerate(self.rows):
            y = self.HEAD + i * self.ROW
            if self.shared.key == key:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 13))
                p.drawRoundedRect(QRectF(-6, y, w + 12, self.ROW), 6, 6)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(PART_COLORS[key]))
            p.drawRoundedRect(QRectF(0, y + self.ROW / 2 - 4.5, 9, 9), 2.5, 2.5)
            p.setFont(theme.ui_font(13))
            short = p.fontMetrics().elidedText(name, Qt.TextElideMode.ElideMiddle, round(right - 26))
            _text(p, QRectF(17, y, right - 20, self.ROW), short, 13, theme.TEXT_2)
            for spot, value in zip(spots, values):
                _text(p, QRectF(spot.x(), y, spot.width(), self.ROW), value, 12,
                      theme.FAINT if value == "–" else theme.TEXT, right=True)


# -- graphs ---------------------------------------------------------------------------------------------------------
def curve(points: list[QPointF]) -> QPainterPath:
    """A line through every point that never swings past one (level at each point)."""
    path = QPainterPath(points[0])
    for a, b in zip(points, points[1:]):
        mid = (a.x() + b.x()) / 2
        path.cubicTo(QPointF(mid, a.y()), QPointF(mid, b.y()), b)
    return path


def runs(samples: list[tuple[float, Optional[float]]], longest: float = 4.0) -> list[list[tuple[float, float]]]:
    """The samples cut where a value or a stretch of time is missing: a gap stays a gap."""
    out: list[list[tuple[float, float]]] = []
    last = None
    for at, value in samples:
        if value is None:
            last = None
            continue
        if last is None or at - last > longest:
            out.append([])
        out[-1].append((at, value))
        last = at
    return out


class Graph(Meter):
    """The last two minutes of one or two percentages on one scale, scrolling with the clock. The lines are drawn once
    for every look and then only moved: they travel three pixels a second."""

    LEFT, FOOT = 0.0, 18.0
    STEP_S = 1 / 15

    def __init__(self, series: list[tuple[str, str, Callable]], height: int = 138, parent: Optional[QWidget] = None) -> None:
        super().__init__(height, parent)
        self.series = series                                       # (name, colour, snapshot -> value)
        self.history: list = []
        self._hover: Optional[float] = None
        self._lines: Optional[QImage] = None
        self._moved = 0.0
        self._offset = motion.clock() - time.monotonic()
        self.setMouseTracking(True)

    def feed(self, history: list) -> None:
        self.history = history
        self._offset = motion.clock() - time.monotonic()
        self._lines = None
        last = history[-1] if history else None
        self.setAccessibleName(", ".join(f"{n}: {percent(f(last)) if last else 'not reported'}" for n, _c, f in self.series))
        if reduced_motion():
            self.update()

    def advance(self, now: float) -> None:
        if self.history and now - self._moved >= self.STEP_S and not self.visibleRegion().isEmpty():
            self._moved = now
            self.update()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        self._hover = e.position().x()
        self.update()

    def leaveEvent(self, _e) -> None:  # noqa: N802
        self._hover = None
        self.update()

    def _plot(self) -> QRectF:
        return QRectF(self.LEFT, 24, self.width() - self.LEFT, self.height() - 24 - self.FOOT)

    def _x(self, at: float, plot: QRectF, now: float) -> float:
        lag = 0.0 if reduced_motion() else LAG_S
        return plot.right() - (now - (at + self._offset) - lag) / WINDOW_S * plot.width()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p, plot = self.painter(), self._plot()
        now = motion.clock() if not reduced_motion() else (self.history[-1].at + self._offset if self.history else 0.0)
        shown = [s for s in self.history if self._x(s.at, plot, now) > plot.left() - 40]
        spot = None
        if self._hover is not None and shown:
            spot = min(shown, key=lambda s: abs(self._x(s.at, plot, now) - self._hover))
        said = spot or (self.history[-1] if self.history else None)
        x = 0.0
        for name, color, value in self.series:                     # the legend is the read-out
            p.setPen(QPen(QColor(color), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(x + 1, 9), QPointF(x + 11, 9))
            p.setFont(theme.ui_font(12))
            width = p.fontMetrics().horizontalAdvance(name)
            _text(p, QRectF(x + 18, 0, width + 4, 18), name, 12, theme.TEXT_2)
            _text(p, QRectF(x + 24 + width, 0, 46, 18), percent(value(said)) if said else "–", 12, theme.TEXT, medium=True)
            x += width + 24 + 54
        if spot is not None:
            ago = max(0, round(self.history[-1].at - spot.at))
            _text(p, QRectF(0, 0, self.width(), 18), f"{ago} s ago" if ago else "now", 11, theme.MUTED, right=True)
        p.setPen(QPen(LINE, 1))
        for share in (0.0, 0.5, 1.0):
            y = round(plot.bottom() - share * plot.height()) + 0.5
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
        for text, share, right in (("2 min ago", 0.0, False), ("1 min", 0.5, False), ("now", 1.0, True)):
            r = QRectF(plot.left(), plot.bottom() + 3, plot.width(), 14)
            _text(p, r, text, 10, theme.FAINT, right=right, center=share == 0.5)
        _text(p, QRectF(plot.left(), plot.top() - 1, plot.width(), 13), "100 %", 10, theme.FAINT)
        if not shown:
            return
        if self._lines is None or self._lines.width() != math.ceil((plot.width() + 24) * self.devicePixelRatioF()):
            self._lines = self._draw(plot)
        p.setClipRect(plot.adjusted(0, -2, 0, 2))
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        ahead = self._x(self.history[-1].at, plot, now) - plot.right()
        p.drawImage(QPointF(plot.left() - 16 + ahead, plot.top() - 3), self._lines)
        p.setClipping(False)
        if spot is not None:
            hx = self._x(spot.at, plot, now)
            p.setPen(QPen(QColor(255, 255, 255, 70), 1))
            p.drawLine(QPointF(hx, plot.top()), QPointF(hx, plot.bottom()))
            for _name, color, value in self.series:
                v = value(spot)
                if v is not None:
                    p.setPen(QPen(QColor("#0d121c"), 2))
                    p.setBrush(QColor(color))
                    p.drawEllipse(QPointF(hx, plot.bottom() - max(0.0, min(100.0, v)) / 100 * plot.height()), 4.5, 4.5)


    def _draw(self, plot: QRectF) -> QImage:
        """Every line with its shade, the newest look 8 px from the right edge of the picture."""
        dpr = self.devicePixelRatioF()
        pic = QImage(math.ceil((plot.width() + 24) * dpr), math.ceil((plot.height() + 6) * dpr),
                     QImage.Format.Format_ARGB32_Premultiplied)
        pic.setDevicePixelRatio(dpr)
        pic.fill(Qt.GlobalColor.transparent)
        p = QPainter(pic)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        end, right, foot = self.history[-1].at, plot.width() + 16, plot.height() + 3
        for _name, color, value in reversed(self.series):
            for run in runs([(s.at, value(s)) for s in self.history if end - s.at <= WINDOW_S + 6]):
                if len(run) < 2:
                    continue
                pts = [QPointF(right - (end - at) / WINDOW_S * plot.width(),
                               foot - max(0.0, min(100.0, v)) / 100 * plot.height()) for at, v in run]
                line = curve(pts)
                under = QPainterPath(line)
                under.lineTo(pts[-1].x(), foot)
                under.lineTo(pts[0].x(), foot)
                shade = QLinearGradient(QPointF(0, 3), QPointF(0, foot))
                c = QColor(color)
                c.setAlphaF(0.26)
                shade.setColorAt(0.0, c)
                c.setAlphaF(0.02)
                shade.setColorAt(1.0, c)
                p.fillPath(under, shade)
                p.setPen(QPen(QColor(color), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                p.drawPath(line)
        p.end()
        return pic


class Tile(Meter):
    """One number with its unit, a word about its limit and its last two minutes as a thin line."""

    def __init__(self, title: str, value: Callable, unit: str, limit: Callable = lambda _s: "", low: float = 0.0,
                 high: Callable = lambda _s: 100.0, parent: Optional[QWidget] = None) -> None:
        super().__init__(66, parent)
        self.title, self.value, self.unit, self.limit, self.low, self.high = title, value, unit, limit, low, high
        self.history: list = []

    def feed(self, history: list) -> None:
        self.history = history
        value = self.value(history[-1]) if history else None
        if value is not None:
            self.flow.to("value", float(value), start=float(value))
        self.setAccessibleName(f"{self.title}: " + (f"{value:.0f} {self.unit}" if value is not None else "not reported"))
        self.update()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p, w = self.painter(), float(self.width())
        _text(p, QRectF(0, 0, w, 16), self.title, 12, theme.MUTED)
        last = self.history[-1] if self.history else None
        value = self.value(last) if last else None
        if value is None:
            _text(p, QRectF(0, 18, w, 26), "not reported" if last else "…", 13, theme.FAINT)
            return
        number = f"{self.flow.at('value'):,.0f}".replace(",", "\u202f")
        _text(p, QRectF(0, 17, w, 26), number, 20, theme.TEXT, medium=True)
        p.setFont(theme.number_font(20, QFont.Weight.Medium))
        x = p.fontMetrics().horizontalAdvance(number) + 5
        _text(p, QRectF(x, 21, w - x, 22), f"{self.unit}  {self.limit(last)}".rstrip(), 11, theme.MUTED)
        top = max(self.low + 1, float(self.high(last) or 100.0))
        end = last.at
        for run in runs([(s.at, self.value(s)) for s in self.history if end - s.at <= WINDOW_S]):
            if len(run) > 1:
                pts = [QPointF(w - (end - at) / WINDOW_S * w,
                               62 - 15 * max(0.0, min(1.0, (v - self.low) / (top - self.low)))) for at, v in run]
                p.setPen(QPen(QColor(175, 185, 195, 130), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(curve(pts))


class Cores(Meter):
    """Every logical core as a thin column; a line under the ones the big model may use."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(54, parent)
        self.loads: tuple[float, ...] = ()
        self.allowed = 0

    def feed(self, loads: tuple[float, ...], allowed: int) -> None:
        self.loads, self.allowed = loads, allowed
        for i, load in enumerate(loads):
            self.flow.to(str(i), load / 100.0)
        self.setAccessibleName(f"{len(loads)} logical cores, busiest at {max(loads, default=0):.0f} %")
        self.update()

    def paintEvent(self, _e) -> None:  # noqa: N802
        if not self.loads:
            return
        p, w, n = self.painter(), float(self.width()), len(self.loads)
        step = w / n
        bar = min(11.0, step - 2.5)
        for i in range(n):
            x, h = i * step + (step - bar) / 2, 42 * min(1.0, self.flow.at(str(i)))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(TRACK)
            p.drawRoundedRect(QRectF(x, 0, bar, 42), 2.5, 2.5)
            c = QColor(CPU_INK)
            c.setAlphaF(0.45 + 0.5 * min(1.0, self.flow.at(str(i))))
            p.setBrush(c)
            if h > 0.8:
                p.drawRoundedRect(QRectF(x, 42 - h, bar, h), min(2.5, h / 2), min(2.5, h / 2))
        if self.allowed:
            c = QColor(PART_COLORS["core"])
            p.setPen(QPen(c, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            first = n - min(n, self.allowed)
            p.drawLine(QPointF(first * step + 2, 49), QPointF(w - 2, 49))


class Layers(Meter):
    """The running model as its layers: lit ones are on the graphics card, dark ones wait for the processor."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(26, parent)
        self.on = self.total = 0

    def feed(self, on: int, total: int) -> None:
        self.on, self.total = on, total
        self.flow.to("on", float(on))
        self.setAccessibleName(f"{on} of {total} layers on the graphics card")
        self.update()

    def paintEvent(self, _e) -> None:  # noqa: N802
        if not self.total:
            return
        p, w = self.painter(), float(self.width())
        step, on = w / self.total, self.flow.at("on")
        bar = max(1.2, min(9.0, step - 1.6))
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(self.total):
            c = QColor(PART_COLORS["core"]) if i + 0.5 < on else QColor(255, 255, 255, 30)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(i * step + (step - bar) / 2, 2, bar, 22), min(2.0, bar / 2), min(2.0, bar / 2))


class Said(QWidget):
    """One sentence of advice with its sign (never the colour alone)."""

    SIGNS = {"good": ("check", "#5FD39A"), "note": ("bell", theme.FOCUS), "warn": ("warn", theme.WARN),
             "bad": ("warn", theme.ERROR_TEXT)}

    def __init__(self, level: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.icon, self.color = self.SIGNS.get(level, self.SIGNS["note"])
        self.setFixedSize(18, 20)

    def paintEvent(self, _e) -> None:  # noqa: N802
        icons.paint(QPainter(self), self.icon, QRectF(0, 1, 17, 17), QColor(self.color), 1.5)
