"""The vault as a map: every note a dot, every link a line (``knowledge/graph.py`` says what stands where).

Drag the ground to move, the wheel to zoom at the pointer, a dot to put it elsewhere, a click opens the note. Over a dot its
own links light up, and a light runs along them the way they lead: those it makes in one colour, those that lead to it in another.

What Arnold did looks like nothing the owner did: a note it wrote is a small eye, whatever colours are chosen; a thing it learned
without writing a note is a small ring that circles the note it belongs to, or Arnold's own dot; a click shows it in Memory.

Notes appear from the middle outwards, glide when the vault changes, a new one sends out a ring. Between two such moments the map
is quietly alive: the dots drift a little around their places, a light goes along a link now and then, what circles a note goes
round. The names and the glow behind the groups stand still and are drawn once (``_layer``), so such a picture costs little; it is
drawn less often where it costs more (``_pace``), and not at all while the map is not seen, another program is in front, movement
is reduced, or the owner switched it off.

A name shows while there is room around its dot: zoomed out, the names of crowded dots go first, those of the best linked last,
and then the groups say what they are.
"""
from __future__ import annotations

import math
import random
import time
from typing import Callable, Optional

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QPainter, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QWidget

from ..core.background import run_in_background
from ..knowledge import gate
from ..knowledge import graph as G
from ..knowledge import note as N
from . import motion, palette, theme
from .animated import Anim, driver, reduced_motion
from .chrome import _mixc
from .widgets import as_text

UNIT = 46.0                                               # pixels between neighbours at zoom 1
OUT, IN = theme.FOCUS, theme.WARN                         # links it makes, links that lead to it
MOST_LABELS = 90
HELD, PICKED = 0.62, 1.3                                  # how far the others step back while a note is open (0.78 under the pointer); how much larger the open one is
LEAST = 0.03                                              # the smallest zoom
SMALL = 460                                               # narrower than this: the map beside a note, its key under it
STEADY = motion.CubicBezier(1 / 3, 1 / 3, 2 / 3, 2 / 3)   # time itself; the parts have their own curves
PLAIN = ("Index", "Other notes", "Top level", "Notes")    # what holds the vault together has no colour of its own
SURE = [N.SURE[k] for k in (N.CONFIRMED, N.PREFERENCE, N.DATED, N.MIXED, N.INFERRED)]
AGES = [("This week", 7), ("This month", 31), ("This quarter", 92), ("Older", 1e9)]
RINGS = ((10, 9.0), (16, 15.0), (24, 21.0))               # how many facts circle a note, and how far out
FRAME_S, SHARE = 1 / 30, 0.12                             # the quiet life: at most so often, and at most so much of one processor
MOST_LIGHTS = 4                                           # on their way along links at a time
CROWDED = ((38.0, 46.0), (15.0, 20.0))                    # pixels to its neighbours where a name goes, and where it comes: a dot with few links, one with many
FAR_OUT = (14.0, 16.0)                                    # ... and where the groups say their names instead, and stop again


def _out(t: float) -> float:
    """Quick, a little too far, back."""
    t = motion.clamp(t) - 1.0
    return 1.0 + 2.0 * t * t * t + 1.0 * t * t


def _gaps(spots: list[tuple[float, float]]) -> list[float]:
    """How much room each dot has: the mean way to its three nearest neighbours."""
    if len(spots) < 2:
        return [99.0] * len(spots)
    by_x, out = sorted(range(len(spots)), key=lambda i: spots[i][0]), [99.0] * len(spots)
    for at, i in enumerate(by_x):
        x, y, best = *spots[i], [1e9] * min(3, len(spots) - 1)
        for way in (range(at + 1, len(by_x)), range(at - 1, -1, -1)):          # outwards, until nothing nearer can come
            for k in way:
                a, b = spots[by_x[k]]
                if abs(a - x) >= best[-1]:
                    break
                d = math.hypot(a - x, b - y)
                if d < best[-1]:
                    best[-1] = d
                    best.sort()
        out[i] = sum(best) / len(best)
    return out


def mark(p: QPainter, c: QPointF, r: float, color: QColor | str, own: bool = False, missing: bool = False, ground: str = theme.PANEL) -> None:
    """The sign of a note, the same on the map, in the list and in the key: a dot; an eye if Arnold wrote it; a dotted ring if it is not there."""
    color = QColor(color)
    if missing:
        p.setBrush(QColor(ground))
        p.setPen(QPen(QColor(theme.MUTED), 1.2, Qt.PenStyle.DotLine))
        p.drawEllipse(c, r, r)
        return
    p.setPen(QPen(QColor(ground), 2.0))                    # a gap to the lines and to its neighbour
    p.setBrush(color if not own else QColor(ground))
    p.drawEllipse(c, r + 1.0, r + 1.0)
    if own:
        p.setPen(QPen(QColor(palette.ARNOLD), max(1.2, r * 0.2)))
        p.drawEllipse(c, r * 0.9, r * 0.9)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(palette.ARNOLD))
        p.drawEllipse(c, r * 0.42, r * 0.42)


class GraphView(QWidget):
    opened = Signal(str, str)                             # path, or "" and the name of a note that is not there
    learned = Signal(int)                                 # something Arnold learned was clicked: its number in the memory
    slots_changed = Signal(list)                          # a new group took a colour: [[group, step], ...]
    shown = Signal()                                      # another state of the vault is on the map: signs may have changed

    def __init__(self, knowledge) -> None:
        super().__init__()
        self.k = knowledge
        self.graph, self.spots = G.Graph(), []
        self.over, self.chosen = -1, ""
        self.off: set[str] = set()                         # groups put out by a click on their name
        self.found: Optional[set[str]] = None              # what the search leaves lit
        self.look: dict = {"preset": "arnold", "by": "group", "size": 1.0, "names": True, "missing": True, "learned": True, "alive": True, "slots": []}
        self.memory: Callable[[], list[tuple[int, str]]] = lambda: []       # what Arnold learned: (number, words)
        self._places: dict[tuple[int, str], tuple[str, int]] = {}      # ... the note each belongs to, and how many notes there were
        self._from = self._to = (1.0, 0.0, 0.0)            # the view as it was and as it will be: zoom, right, down
        self._drag, self._stale, self._run, self._fit = None, True, 0, True
        self._old: list[tuple[float, float]] = []          # where the dots glide from
        self._born: set[int] = set()
        self._turn: list[float] = []                       # when each dot appears, 0 (first) to 1
        self._was_lit: list[float] = []
        self._seen: list[float] = []                       # how lit each dot is meant to be
        self._focus, self._links = -1, (set(), set())      # the dot whose links are shown, also while they fade
        self._moon = -1
        self._let = False                                  # the open note's links were let go by a click on the ground
        self._at_path: dict[str, int] = {}
        self._keys: list[str] = []                         # for each dot what its colour says
        self._colors: dict[str, str] = {}
        self._names: list[tuple[QRectF, str]] = []
        self._gap: list[float] = []                        # the room around each dot, in units
        self._rank: list[float] = []                       # how well linked it is among them, 0 to 1
        self._ink: dict[int, float] = {}                   # how far each name has come out
        self._side: dict[int, int] = {}                    # where it stands: it does not jump from side to side
        self._inked, self._writing, self._far = 0.0, False, 0.0
        self._rev, self._layers = 0, {}                    # what stands still, drawn once for each state of the map
        self._t, self._life, self._last, self._cost = 0.0, 0.0, 0.0, 0.004
        self._beats: Optional[int] = None
        self._chance = random.Random(11)
        self._sway: list[tuple[float, float]] = []         # how far each dot is from its place just now
        self._lean: dict[int, list[float]] = {}            # the neighbours of a dot that is dragged come along a little
        self._lights: list[tuple[int, float, float]] = []  # (link, when it set out, how long it takes)
        self._next_light = 1.2
        self._fling = (0.0, QPointF(), QPointF())          # the hand's speed on the ground
        app = QGuiApplication.instance()
        if app is not None:
            app.applicationStateChanged.connect(self._front)
        self.anim = Anim(self)
        for name in ("in", "move", "cam", "seen", "news", "run", "pick"):
            self.anim.track(name, 1.0)
        self.anim.track("lit", 0.0)
        self.setMouseTracking(True)
        self.setMinimumSize(200, 150)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Map of the notes")

    # -- what it shows ------------------------------------------------------------------------------------------------
    def refresh(self) -> None:
        """The vault changed: worked out again in the background, once somebody looks."""
        self._stale = True
        if self.isVisible():
            self._build()

    def reset(self) -> None:
        """Another folder: nothing of the old one stays."""
        self.graph, self.spots, self._old, self._places = G.Graph(), [], [], {}
        self._keys, self._was_lit, self._seen, self.off, self._fit, self._at_path = [], [], [], set(), True, {}
        self._gap, self._rank, self._sway, self._lean, self._lights, self._ink, self._side = [], [], [], {}, [], {}, {}
        self._rev += 1
        self.refresh()
        self.update()

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        if self._stale:
            self._build()

    def _build(self) -> None:
        index = self.k.index
        self._stale = False
        self._run += 1
        run, missing = self._run, bool(self.look.get("missing", True))
        if index is None:
            self._take(run, (G.Graph(), [], []))
            return
        before = {d.key: self._spot(i) for i, d in enumerate(self.graph.dots)}
        facts, known = self.memory() if self.look.get("learned", True) else [], self._places
        stands = self.k.own_lines() if facts else {}        # what stands in a note of Arnold's circles that one

        def work():
            placed, count = [], len(index.notes)
            for n, text in facts:
                if stands.get(f"m{n}") in index.notes:
                    placed.append((n, text, stands[f"m{n}"]))
                    continue
                there, when = known.get((n, text), ("", -1))
                if when != count:                          # another note may suit it better
                    there = gate.place(index, text, 1.8)
                    there = there if there in index.notes else ""
                    known[(n, text)] = (there, count)
                placed.append((n, text, there))
            g = G.build(index, missing, placed)
            spots = G.places(g, before)
            return g, spots, _gaps(spots)

        run_in_background(work, lambda got: self._take(run, got))

    def _take(self, run: int, got) -> None:
        if run != self._run:
            return                                         # a newer one is on its way
        try:
            first = not self.graph.dots
            old = {d.key: self._spot(i) for i, d in enumerate(self.graph.dots)}
            was = {d.key: self._alpha(i) for i, d in enumerate(self.graph.dots)}
            chosen = self.graph.dots[self.over].key if 0 <= self.over < len(self.graph.dots) else None
            self.graph, self.spots, self._gap = got
            dots = self.graph.dots
            many = sorted((d.weight for d in dots), reverse=True)
            self._rank = [1.0 - many.index(d.weight) / max(1, len(dots) - 1) for d in dots]
            self._sway, self._lean, self._lights, self._ink, self._side = [], {}, [], {}, {}
            self._rev += 1
            self._at_path = {d.path: i for i, d in enumerate(dots) if d.path}
            self._drag, self._moon = None, -1
            self.over = next((i for i, d in enumerate(dots) if d.key == chosen), -1) if chosen is not None else -1
            self._focus = self.over if self.over >= 0 else self.held
            self._links = self.graph.around(self._focus) if self._focus >= 0 else (set(), set())
            self.anim.track("lit").set(1.0 if self._focus >= 0 else 0.0)
            self._old = [old.get(d.key, s) for d, s in zip(dots, self.spots)]
            self._born = set() if first else {i for i, d in enumerate(dots) if d.key not in old}
            self._color()
            self._was_lit = [was.get(d.key, 1.0) for d in dots]
            self._seen = [1.0 if self.lit(i) else 0.0 for i in range(len(dots))]
            far = [math.hypot(x, y) for x, y in self.spots]
            self._turn = [f / (max(far) or 1.0) for f in far]
            self._go("seen", 220)
            if first:
                self.fit()
                self._go("in", 1100, STEADY)
            else:
                if any(math.dist(a, b) > 0.02 for a, b in zip(self._old, self.spots)):
                    self._go("move", 700)
                if self._born:
                    self._go("news", 1500, STEADY)
                if self._fit:
                    self.fit(700)
            self.shown.emit()
            self.update()
        except RuntimeError:                               # the page is gone
            pass

    def _go(self, name: str, ms: float, curve=motion.RELEASE) -> None:
        """One movement from its beginning. What nobody sees, and what moves for its own sake, is skipped under reduced motion."""
        if not self.isVisible() or reduced_motion() and name in ("in", "news", "run", "pick", "move"):
            self.anim.track(name).set(1.0)
        else:
            self.anim.track(name).set(0.0)
            self.anim.go(name, 1.0, ms, curve)

    def set_look(self, look: dict) -> None:
        again = any(look.get(k) != self.look.get(k) for k in ("missing", "learned"))
        self.look = dict(look)
        self.off &= set(self.graph.groups) if look.get("by") == "group" else set()
        self._color()
        self._relight()
        if again:
            self.refresh()
        self.update()

    def set_found(self, paths: Optional[set[str]]) -> None:
        if paths != self.found:
            self.found = paths
            self._relight()

    def choose(self, path: str) -> None:
        if path != self.chosen or self._let:
            self.chosen, self._let = path, False
            self._go("pick", 620)
            self._bring()
            if self.over < 0:
                self._enter(-1)                            # its links light up as under the pointer, and stay
            self.update()

    @property
    def held(self) -> int:
        """The dot of the open note, which keeps its links, its neighbours' names and its light until another one is opened (-1: none)."""
        return -1 if self._let else self._at_path.get(self.chosen, -1)

    def _bring(self) -> None:
        """The open note is on the map one looks at: where the owner zoomed in, the view glides to it."""
        i = self._at_path.get(self.chosen, -1)
        if self._fit or i < 0 or i >= len(self.spots) or self._drag is not None or self.rect().adjusted(24, 24, -24, -24).contains(self._rest(i).toPoint()):
            return
        c, (zoom, x, y) = self._rest(i, self._to), self._to
        self._look_at(zoom, QPointF(x + self.width() / 2 - c.x(), y + self.height() / 2 - c.y()), 520)

    def point(self, path: str) -> None:
        """The pointer is over this note elsewhere on the page: the map shows where it stands."""
        i = self._at_path.get(path, -1)
        if self._drag is None and i != self.over:
            self._enter(i)

    # -- colours -------------------------------------------------------------------------------------------------------
    @property
    def by(self) -> str:
        return str(self.look.get("by", "group"))

    def _color(self) -> None:
        """What each dot's colour says, and which colour that is."""
        self._rev += 1
        dots, by, now = self.graph.dots, self.by, time.time()
        if by == "sure":
            self._keys = [N.SURE.get(d.sure, "") if d.path else "" for d in dots]
            self._colors = dict(zip(SURE, reversed(palette.ramp(len(SURE), *self._hue()))))
        elif by == "age":
            self._keys = [next(name for name, days in AGES if now - d.saved < days * 86400) if d.path else "" for d in dots]
            self._colors = dict(zip([name for name, _d in AGES], reversed(palette.ramp(len(AGES), *self._hue()))))
        else:
            self._keys = [d.group for d in dots]
            known = {str(n): int(s) for n, s in self.look.get("slots", [])}
            free = (*PLAIN, G.WROTE, "")
            steps, slots = palette.of(self.look), palette.slots(self.graph.groups, known, free)
            self._colors = {n: steps[s] if s >= 0 else palette.OTHER for n, s in slots.items()}
            self._colors |= {n: palette.PLAIN for n in ("Index", "Top level", "Notes")} | {G.WROTE: palette.ARNOLD}
            if any(known.get(n) != s for n, s in slots.items()):
                known |= slots
                self.look["slots"] = [[n, s] for n, s in known.items()]
                self.slots_changed.emit(self.look["slots"])

    def _hue(self) -> tuple[float, float]:
        _t, base, _s, strength, _w = palette.PRESETS.get(str(self.look.get("preset")), ("", self.look.get("base", palette.HUE), 1.0, self.look.get("strength", 1.0), ""))
        return float(base), float(strength)

    def color(self, key: str) -> str:
        return self._colors.get(key, palette.OTHER)

    def sign_of(self, path: str) -> Optional[tuple[str, bool]]:
        """(colour, did Arnold write it) of a note, for the lists beside the map."""
        i = self._at_path.get(path, -1)
        return (self.color(self._keys[i]), self.graph.dots[i].own) if 0 <= i < len(self._keys) else None

    def lit(self, i: int) -> bool:
        d = self.graph.dots[i]
        return self._keys[i] not in self.off and (self.found is None or d.path in self.found)

    def _relight(self) -> None:
        self._rev += 1
        if len(self._seen) == len(self.graph.dots):
            self._was_lit = [self._alpha(i) for i in range(len(self._seen))]
        self._seen = [1.0 if self.lit(i) else 0.0 for i in range(len(self.graph.dots))]
        self._was_lit = self._was_lit if len(self._was_lit) == len(self._seen) else list(self._seen)
        self._go("seen", 240)
        self.update()

    def _alpha(self, i: int) -> float:
        if i >= len(self._seen):
            return 1.0
        return motion.lerp(self._was_lit[i], self._seen[i], self.anim.value("seen", 1.0))

    # -- places --------------------------------------------------------------------------------------------------------
    @property
    def zoom(self) -> float:
        return self._view()[0]

    @property
    def pan(self) -> QPointF:
        return QPointF(*self._view()[1:])

    def _view(self) -> tuple[float, float, float]:
        t = self.anim.value("cam", 1.0)
        return tuple(motion.lerp(a, b, t) for a, b in zip(self._from, self._to))

    def _look_at(self, zoom: float, pan: QPointF, ms: float = 0.0) -> None:
        self._from, self._to = self._view(), (zoom, pan.x(), pan.y())
        if ms:
            self._go("cam", ms)
        else:
            self.anim.track("cam").set(1.0)
        self.update()

    @property
    def view(self) -> tuple[float, float, float]:
        return self._view()

    def regrow(self, view: tuple[float, float, float], by: QPointF) -> None:
        """The map got another size and place (``by``: how far its middle moved): its dots start where they stood on the screen and
        glide to where they stand now."""
        self.fit()
        self._from = (view[0], view[1] + by.x(), view[2] + by.y())
        self._go("cam", 520)
        self.update()

    @property
    def small(self) -> bool:
        return self.width() < SMALL

    def fit(self, ms: float = 0.0) -> None:
        self._fit = True
        if not self.spots:
            self._look_at(1.0, QPointF())
            return
        xs, ys = [x for x, _y in self.spots], [y for _x, y in self.spots]
        w, h = max(1.0, max(xs) - min(xs)) * UNIT, max(1.0, max(ys) - min(ys)) * UNIT
        low = self._key_height() if self.small else 0.0
        side, high = (64, 62 + low) if self.small else (150, 130)
        zoom = max(LEAST, min(1.8, (self.width() - side) / w, (self.height() - high) / h))
        key, aside = 0.0 if self.small else max((r.right() for r, _n, _k in self._key_rects()), default=0.0), 0.0
        if key:                                                # beside the key, as far as there is room for that
            free = (self.width() - w * zoom) / 2 - 60
            aside = max(0.0, min(key - free, free - 10))
        self._look_at(zoom, QPointF(-(max(xs) + min(xs)) / 2 * UNIT * zoom + aside, -(max(ys) + min(ys)) / 2 * UNIT * zoom - 4 - low / 2), ms)

    def _spot(self, i: int) -> tuple[float, float]:
        t = self.anim.value("move", 1.0)
        x, y = self.spots[i]
        if t >= 1.0 or i >= len(self._old):
            return x, y
        a, b = self._old[i]
        return motion.lerp(a, x, t), motion.lerp(b, y, t)

    def _rest(self, i: int, view: Optional[tuple] = None) -> QPointF:
        """Its place."""
        x, y = self._spot(i)
        zoom, px, py = view or self._view()
        return QPointF(self.width() / 2 + px + x * UNIT * zoom, self.height() / 2 + py + y * UNIT * zoom)

    def at(self, i: int, view: Optional[tuple] = None) -> QPointF:
        """Where it is seen: near its place."""
        c = self._rest(i, view)
        return c + QPointF(*self._sway[i]) if i < len(self._sway) else c

    def size_of(self, i: int, zoom: Optional[float] = None) -> float:
        zoom = self._view()[0] if zoom is None else zoom
        weight = max(6, self.graph.dots[i].weight) if i == self.graph.arnold else self.graph.dots[i].weight
        return (5.0 + 2.1 * math.sqrt(weight)) * max(0.42, min(1.5, math.sqrt(zoom))) * float(self.look.get("size", 1.0))

    def _come(self, i: int) -> float:
        """How far a dot has appeared: from the middle outwards the first time, by itself when it is new."""
        if i in self._born:
            return motion.clamp(self.anim.value("news", 1.0) * 3.2)
        t = self.anim.value("in", 1.0)
        return 1.0 if t >= 1.0 or i >= len(self._turn) else motion.clamp((t - 0.55 * self._turn[i]) / 0.4)

    def hit(self, pos: QPointF) -> int:
        best, at, view = 1e9, -1, self._view()
        for i in range(len(self.spots)):
            c = self.at(i, view)
            d = math.hypot(c.x() - pos.x(), c.y() - pos.y()) - self.size_of(i, view[0])
            if d < min(best, 6) and self.lit(i):
                best, at = d, i
        return at

    def _moons(self, view: Optional[tuple] = None) -> list[tuple[int, QPointF]]:
        """Where the facts stand: evenly on a ring around their note, on a second and third when there are many."""
        view, around, out = view or self._view(), {}, []
        for n, f in enumerate(self.graph.facts):
            around.setdefault(f.at, []).append(n)
        for i, mine in around.items():
            if not self.lit(i):
                continue
            c, r, near = self.at(i, view), self.size_of(i, view[0]), max(0.6, min(1.3, math.sqrt(view[0])))
            for room, away in RINGS:
                now, mine = mine[:room], mine[room:]
                for k, n in enumerate(now):
                    a = -math.pi / 2 + math.tau * k / len(now) + 0.5 * away + self._t * 0.9 / away       # (they go round, the outer ones slower)
                    out.append((n, c + QPointF(math.cos(a), math.sin(a)) * (r + away * near)))
        return out

    def hit_fact(self, pos: QPointF) -> int:
        best = min(((math.hypot(c.x() - pos.x(), c.y() - pos.y()), n) for n, c in self._moons()), default=(99.0, -1))
        return best[1] if best[0] < 6 else -1

    # -- the hand ---------------------------------------------------------------------------------------------------------
    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        if self._fit:
            self.fit()

    def wheelEvent(self, e) -> None:  # noqa: N802
        self._zoom_at(math.pow(1.0015, e.angleDelta().y()), e.position())
        e.accept()

    def _zoom_at(self, times: float, pos: QPointF) -> None:
        old, x, y = self._to
        zoom = max(LEAST, min(5.0, old * times))
        p = pos - QPointF(self.width() / 2, self.height() / 2)
        self._fit = False
        self._look_at(zoom, p - (p - QPointF(x, y)) * (zoom / old), 150)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() != Qt.MouseButton.LeftButton:
            return
        name = next((g for r, g in self._names if r.contains(e.position())), None)
        if name is not None:
            self.off ^= {name}
            self._relight()
            return
        fact = self.hit_fact(e.position())
        if fact >= 0:
            self.learned.emit(self.graph.facts[fact].id)
            return
        self._drag = (self.hit(e.position()), e.position(), self.pan, False)
        self._fling = (motion.clock(), e.position(), QPointF())

    def _enter(self, i: int) -> None:
        self.over = i
        to = i if i >= 0 else self.held                    # the pointer left: back to the open note
        if 0 <= to < len(self.graph.dots):
            if to != self._focus or self.anim.track("lit").target < 1.0:
                self._focus, self._links = to, self.graph.around(to)
                self._go("run", 900, STEADY)
            self.anim.go("lit", 1.0, 160, motion.RELEASE)
        else:
            self.anim.go("lit", 0.0, 220, motion.RELEASE)
        self.update()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        pos = e.position()
        if self._drag is None:
            fact = self.hit_fact(pos)
            over = self.graph.facts[fact].at if fact >= 0 else self.hit(pos)
            if over != self.over:
                self._enter(over)
            if fact != self._moon:
                self._moon = fact
                self.update()
            self.setToolTip(as_text(f"{self.graph.facts[fact].text}\nLearned by Arnold in a conversation" if fact >= 0 else self._words(over) if over >= 0 else ""))
            hand = over >= 0 and (over != self.graph.arnold or bool(self.graph.dots[over].path)) or fact >= 0 or any(r.contains(pos) for r, _g in self._names)
            self.setCursor(Qt.CursorShape.PointingHandCursor if hand else Qt.CursorShape.ArrowCursor)
            return
        i, start, pan, moved = self._drag
        if not moved and (pos - start).manhattanLength() < 5:
            return
        self._drag = (i, start, pan, True)
        if i >= 0:
            zoom, px, py = self._view()
            self.anim.track("move").set(1.0)
            was = self._rest(i)
            self.spots[i] = ((pos.x() - self.width() / 2 - px) / (UNIT * zoom), (pos.y() - self.height() / 2 - py) / (UNIT * zoom))
            self._rev += 1
            if self._life > 0:
                for n in self._links[0] | self._links[1] if self._focus == i else ():
                    lean = self._lean.setdefault(n, [0.0, 0.0, 0.0, 0.0])
                    lean[2] += (pos.x() - was.x()) * 1.6
                    lean[3] += (pos.y() - was.y()) * 1.6
            self.update()
        else:
            self._fit = False
            self._look_at(self.zoom, pan + (pos - start))
            now, (then, there, speed) = motion.clock(), self._fling
            if now - then > 0.004:
                self._fling = (now, pos, speed * 0.4 + (pos - there) / (now - then) * 0.6)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if self._drag is None:
            return
        i, _s, _p, moved = self._drag
        self._drag = None
        then, _there, speed = self._fling
        if i < 0 and not moved and self.chosen:                                    # a click on the ground: the whole map in full light, and back
            self._let = not self._let
            self._enter(-1)
        if i < 0 and moved and not reduced_motion() and motion.clock() - then < 0.08 and speed.manhattanLength() > 120:
            self._look_at(self.zoom, self.pan + speed * 0.14, 460)                # let go in motion: it glides to a stop
        if i >= 0 and not moved and (i != self.graph.arnold or self.graph.dots[i].path):
            d = self.graph.dots[i]
            self.opened.emit(d.path, d.name)
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802
        if self.hit(e.position()) < 0 and not any(r.contains(e.position()) for r, _g in self._names):
            self.fit(420)

    def leaveEvent(self, _e) -> None:  # noqa: N802
        self._moon = -1
        if self.over >= 0:
            self._enter(-1)

    def keyPressEvent(self, e) -> None:  # noqa: N802
        step = {Qt.Key.Key_Left: (60, 0), Qt.Key.Key_Right: (-60, 0), Qt.Key.Key_Up: (0, 60), Qt.Key.Key_Down: (0, -60)}.get(e.key())
        if step:
            self._fit = False
            self._look_at(self._to[0], QPointF(*self._to[1:]) + QPointF(*step), 160)
        elif e.text() in ("+", "-"):
            self._zoom_at(1.2 if e.text() == "+" else 1 / 1.2, QPointF(self.width() / 2, self.height() / 2))
        elif e.text() == "0":
            self.fit(420)
        else:
            super().keyPressEvent(e)

    def _words(self, i: int) -> str:
        d = self.graph.dots[i]
        facts = sum(f.at == i for f in self.graph.facts)
        more = f"\n{facts} thing{'s' * (facts != 1)} Arnold learned about this" if facts else ""
        if i == self.graph.arnold:
            wrote = sum(x.own and bool(x.path) for x in self.graph.dots)
            return f"Arnold\n{'Its own notes: ' if d.path else 'Wrote '}{wrote}{'' if d.path else ' of these notes'}" + (f"\nKnows {facts} thing{'s' * (facts != 1)} no note speaks of" if facts else "")
        if d.missing:
            return f"{d.name}\nNo note yet: click to make it"
        out, back = self.graph.around(i)
        return f"{d.name}\n{'Written by Arnold' if d.own else self._keys[i]}\nLinks to {len(out)}, linked from {len(back)}{more}"

    # -- the quiet life ------------------------------------------------------------------------------------------------------
    def _front(self, _state=None) -> None:
        """Another program came to the front, or this one again (the next picture wakes the map)."""
        try:
            self.update()
        except RuntimeError:                               # the page is gone
            pass

    def _seen_now(self) -> bool:
        return self.isVisible() and not self.window().isMinimized() and QGuiApplication.applicationState() == Qt.ApplicationState.ApplicationActive

    def _wants_life(self) -> bool:
        return bool(self.look.get("alive", True)) and not reduced_motion() and bool(self.graph.dots)

    @property
    def _pace(self) -> float:
        """Seconds between two pictures while nothing happens."""
        return min(0.2, max(FRAME_S, self._cost / SHARE))

    def _wake(self) -> None:
        if self._beats is None and self._seen_now() and (self._wants_life() or self._life > 0):
            self._last = motion.clock()
            self._beats = driver().register(self._beat)
            driver().wake()

    def _rest_now(self) -> bool:
        if self._beats is not None:
            driver().unregister(self._beats)
            self._beats = None
        return False

    def _beat(self, now: float) -> bool:
        try:
            if not self._seen_now():
                return self._rest_now()                    # it stands still where it is, and goes on from there
            if now - self._last < (0.0 if self.anim._token is not None else self._pace):
                return True
            dt, self._last = min(0.1, now - self._last), now
            wants = self._wants_life()
            self._life = 0.0 if reduced_motion() else motion.clamp(self._life + dt * (1.1 if wants else -2.0))
            if self._life <= 0 and not wants:
                self._sway, self._lights, self._lean = [], [], {}
                self.update()
                return self._rest_now()
            self._live(dt)
            self.update()
            return True
        except RuntimeError:                               # the page is gone
            return self._rest_now()

    def _live(self, dt: float) -> None:
        """One step of it: where the dots drift to, who leans, which lights are on their way."""
        self._t += dt
        t, dots, view = self._t, self.graph.dots, self._view()
        crowd = sorted(self._gap)[len(self._gap) // 2] * UNIT * view[0] if self._gap else 40.0
        wide = max(1.0, min(5.0, crowd * 0.075)) * self._life
        turn = {g: k * 2.4 for k, g in enumerate([*self.graph.groups, ""])}
        for n, lean in list(self._lean.items()):           # a soft spring back to the place
            for k in (0, 1):
                lean[k + 2] += (-90.0 * lean[k] - 11.0 * lean[k + 2]) * min(dt, 0.04)
                lean[k] += lean[k + 2] * min(dt, 0.04)
            if max(map(abs, lean)) < 0.05:
                del self._lean[n]
        calm, sway = self.anim.value("lit"), []
        for i, d in enumerate(dots):
            g, o = turn.get(d.group, 0.0), i * 2.399963
            x = 0.55 * math.sin(t * 0.31 + g) + 0.65 * math.sin(t * (0.47 + 0.05 * (i % 5)) + o)
            y = 0.55 * math.cos(t * 0.27 + g * 1.7) + 0.65 * math.cos(t * (0.41 + 0.04 * (i % 7)) + o * 1.3)
            k = wide * (1.0 - calm) if i in (self._focus, self.held) else wide                 # what the pointer is on holds still
            lx, ly = self._lean.get(i, (0.0, 0.0))[:2]
            sway.append((x * k + lx, y * k + ly))
        self._sway = sway
        self._lights = [one for one in self._lights if t - one[1] < one[2] + 0.7]
        if t >= self._next_light and self.graph.lines and self.anim.value("in", 1.0) >= 1.0:
            self._next_light = t + self._chance.uniform(0.5, 1.9)
            n = self._chance.randrange(len(self.graph.lines))
            a, b = self.graph.lines[n]
            c, e = self._rest(a, view), self._rest(b, view)
            far, room = math.hypot(c.x() - e.x(), c.y() - e.y()), self.rect()
            if len(self._lights) < MOST_LIGHTS and self.lit(a) and self.lit(b) and far > 16 and (room.contains(c.toPoint()) or room.contains(e.toPoint())):
                self._lights.append((n, t, max(0.9, min(2.6, far / 90))))
        if self._focus >= 0 and calm > 0.99 and self._drag is None and self.anim.value("run", 1.0) >= 1.0 and t - getattr(self, "_ran", 0.0) > (2.2 if self.over >= 0 else 6.0):
            self._ran = t                                  # while the pointer stays, or a note is open, the light goes along its links again
            self._go("run", 900, STEADY)

    # -- the picture --------------------------------------------------------------------------------------------------------
    def _layer(self, name: str, key: tuple, draw: Callable[[QPainter], None]) -> QPixmap:
        """What stands still, drawn once for a state of the map."""
        had = self._layers.get(name)
        if had is None or had[0] != key:
            k = self.devicePixelRatioF()
            pic = QPixmap(max(1, math.ceil(self.width() * k)), max(1, math.ceil(self.height() * k)))
            pic.setDevicePixelRatio(k)
            pic.fill(Qt.GlobalColor.transparent)
            p = QPainter(pic)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            draw(p)
            p.end()
            had = self._layers[name] = (key, pic)
        return had[1]

    def paintEvent(self, _e) -> None:  # noqa: N802
        begun, quiet = time.perf_counter(), self.anim._token is None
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
        view, glow = self._view(), self.anim.value("lit")
        n, focus = range(len(dots)), self._focus if glow > 0.001 else -1
        rest, sizes, come = [self._rest(i, view) for i in n], [self.size_of(i, view[0]) for i in n], [self._come(i) for i in n]
        at = [self.at(i, view) for i in n] if self._sway else rest
        near = {focus} | self._links[0] | self._links[1] if focus >= 0 else set()
        if focus >= 0 and focus == self.graph.arnold:
            near |= {b for _a, b in self.graph.ties}
        # how strongly each dot shows: put out by its name or the search, and set back while another one's links are shown
        back, picked = glow * (0.78 if self.over >= 0 else HELD), self._at_path.get(self.chosen, -1)
        if 0 <= picked < len(sizes):
            sizes[picked] *= PICKED
        ink = [(0.14 + 0.86 * self._alpha(i)) * (1.0 if focus < 0 or i in near or i == picked else 1.0 - back) for i in n]
        state = (self._rev, view, self.size(), self.devicePixelRatioF(), focus, glow, self.over, self.chosen)
        p.setOpacity(1.0 - 0.22 * self._life * (0.5 - 0.5 * math.cos(self._t * 0.55)))                    # the ground breathes
        if quiet:
            p.drawPixmap(0, 0, self._layer("ground", state, lambda q: self._ground(q, rest, come, ink)))
        else:
            self._ground(p, rest, come, ink, p.opacity())
        p.setOpacity(1.0)
        self._lines(p, at, sizes, come, ink, focus, glow)
        self._pass(p, at, sizes, ink)
        moons = self._moons(view)
        for i in n:
            if come[i] <= 0:
                continue
            d, c, r = dots[i], at[i], sizes[i] * _out(come[i])
            if i == focus:
                r *= 1.0 + 0.14 * glow
            elif i == self.graph.arnold and self._life > 0:
                r *= 1.0 + 0.07 * self._life * math.sin(self._t * 1.1)                                    # and Arnold with it
            color = QColor(self.color(self._keys[i]))
            p.setOpacity(ink[i] * min(1.0, come[i] * 1.6))
            strong = max(glow if i == focus else 0.0, 1.0 if d.path and d.path == self.chosen else 0.0)
            if strong:
                self._halo(p, c, r, QColor(palette.ARNOLD) if d.own else color, strong * (1.0 - 0.3 * self._life * (0.5 + 0.5 * math.sin(self._t * 1.7)) * (i != focus)))
            mark(p, c, r, color, d.own, d.missing)
            if i == picked:
                self._pick(p, c, r)
            if i in self._born:
                self._ring(p, c, r, QColor(palette.ARNOLD if d.own else color), self.anim.value("news", 1.0))
        self._facts(p, moons, ink, focus, glow)
        p.setOpacity(1.0)
        only = None if self.look.get("names", True) else near

        def words(q: QPainter) -> None:
            if only is None or focus >= 0:
                self._labels(q, rest, sizes, come, ink, near, focus, only)
            q.setOpacity(1.0)
            self._key(q, glow)

        if quiet and not self._writing:
            p.drawPixmap(0, 0, self._layer("words", state, words))
            if self._writing:                              # some are still coming out: this picture of them is not the last
                del self._layers["words"]
        else:
            words(p)
        p.end()
        if quiet:
            self._cost += 0.1 * (time.perf_counter() - begun - self._cost)
        self._wake()

    def _pick(self, p: QPainter, c: QPointF, r: float) -> None:
        """The open note: a white ring close around it, a second one in the accent that breathes, and four marks like a finder's. Nothing else on the map has any of them."""
        t, breath = self.anim.value("pick", 1.0), 0.5 + 0.5 * math.sin(self._t * 1.7) * min(1.0, self._life)
        p.setOpacity(1.0)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(theme.TITLE_INK), 2.2))
        near = r + 3.5 + 9 * (1 - t)
        p.drawEllipse(c, near, near)
        color, far = QColor(theme.FOCUS), near + 5.0 + 1.5 * breath
        color.setAlphaF((0.35 + 0.35 * breath) * t)
        p.setPen(QPen(color, 1.4))
        p.drawEllipse(c, far, far)
        p.setPen(QPen(QColor(theme.FOCUS), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            p.drawLine(c + QPointF(x, y) * (far + 3), c + QPointF(x, y) * (far + 7))

    def _pass(self, p: QPainter, at, sizes, ink) -> None:
        """The lights on their way: each goes the way its link goes, and the note it reaches answers with a ring."""
        for n, since, takes in self._lights:
            if n >= len(self.graph.lines):
                continue
            a, b = self.graph.lines[n]
            t, color = (self._t - since) / takes, QColor(self.color(self._keys[a]))
            strong = min(ink[a], ink[b]) * self._life
            if t < 1.0:
                u = motion.quintic(motion.clamp(t))
                for back, r, k in ((0.0, 2.2, 1.0), (0.035, 1.8, 0.5), (0.07, 1.4, 0.25)):               # with a short tail
                    c = at[a] + (at[b] - at[a]) * max(0.0, u - back)
                    p.setOpacity(strong * k * math.sin(math.pi * motion.clamp(t)) ** 0.5)
                    if not back:
                        self._halo(p, c, 3.4, color, 1.0)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(_mixc(color.name(), "#FFFFFF", 0.45)))
                    p.drawEllipse(c, r, r)
            else:
                u = motion.clamp((self._t - since - takes) / 0.7)
                p.setOpacity(strong * 0.55 * (1 - u))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(color, 1.3))
                r = sizes[b] + 2 + 9 * motion.RELEASE(u)
                p.drawEllipse(at[b], r, r)
        p.setOpacity(1.0)

    def _ground(self, p: QPainter, at, come, ink, breath: float = 1.0) -> None:
        """Behind each group a breath of its colour, so what belongs together is seen before anything is read."""
        if self.by != "group":
            return
        p.setPen(Qt.PenStyle.NoPen)
        places: dict[str, list[int]] = {}
        for i, d in enumerate(self.graph.dots):
            if d.path and d.group in self._colors and d.group not in PLAIN and not d.own:
                places.setdefault(d.group, []).append(i)
        for group, mine in places.items():
            if len(mine) < 2:
                continue
            x, y = sum(at[i].x() for i in mine) / len(mine), sum(at[i].y() for i in mine) / len(mine)
            wide = math.sqrt(sum((at[i].x() - x) ** 2 + (at[i].y() - y) ** 2 for i in mine) / len(mine)) * 1.5 + 36
            strong = sum(come[i] * ink[i] for i in mine) / len(mine)
            soft, color = QRadialGradient(QPointF(x, y), wide), QColor(self.color(group))
            for stop, a in ((0.0, 0.115), (0.55, 0.06), (1.0, 0.0)):
                color.setAlphaF(a * strong)
                soft.setColorAt(stop, color)
            p.setOpacity(breath)
            p.setBrush(soft)
            p.drawEllipse(QPointF(x, y), wide, wide)

    def _lines(self, p: QPainter, at, sizes, come, ink, focus: int, glow: float) -> None:
        run, dots = self.anim.value("run", 1.0), self.graph.dots
        p.setOpacity(1.0)
        chosen = next((i for i, d in enumerate(dots) if d.path and d.path == self.chosen), -1)
        for a, b in self.graph.lines:
            if focus in (a, b):
                continue
            t = min(come[a], come[b])
            if t <= 0:
                continue
            color = QColor(_mixc("#96ACC0", self.color(self._keys[a]), 0.55))
            color.setAlphaF((0.52 if chosen in (a, b) else 0.25) * min(ink[a], ink[b]) * t)
            p.setPen(QPen(color, 1.3 if chosen in (a, b) else 1.0))
            p.drawLine(at[a], at[a] + (at[b] - at[a]) * motion.quintic(t))
        dashes = QPen(QColor(palette.ARNOLD), 1.0, Qt.PenStyle.CustomDashLine)
        dashes.setDashPattern([2, 5])
        for a, b in self.graph.ties:
            color, t = QColor(palette.ARNOLD), min(come[a], come[b])
            color.setAlphaF((0.22 + 0.5 * glow * (focus in (a, b))) * min(ink[a], ink[b]) * t)
            dashes.setColor(color)
            p.setPen(dashes)
            p.drawLine(at[a], at[b])
        if focus < 0:
            return
        for a, b in self.graph.lines:
            if focus not in (a, b):
                continue
            color = QColor(OUT if a == focus else IN)
            color.setAlphaF((0.25 + 0.6 * glow * glow) * min(1.0, glow * 2))
            p.setPen(QPen(color, 1.6))
            p.drawLine(at[a], at[b])
            self._arrow(p, at[a], at[b], sizes[b], color)
            if 0.0 < run < 1.0:                              # a light that goes the way the link goes
                t = motion.quintic(run)
                c, light = at[a] + (at[b] - at[a]) * t, QColor(OUT if a == focus else IN)
                self._halo(p, c, 2.6, light, math.sin(math.pi * t))

    @staticmethod
    def _halo(p: QPainter, c: QPointF, r: float, color: QColor, strong: float) -> None:
        halo = QRadialGradient(c, r * 2.6)
        for stop, a in ((0.3, 0.45), (1.0, 0.0)):
            soft = QColor(color)
            soft.setAlphaF(a * motion.clamp(strong))
            halo.setColorAt(stop, soft)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(c, r * 2.6, r * 2.6)

    @staticmethod
    def _ring(p: QPainter, c: QPointF, r: float, color: QColor, t: float) -> None:
        """A new note says so once."""
        if not 0.0 < t < 1.0:
            return
        for late in (0.0, 0.28):
            u = motion.clamp((t - late) / 0.7)
            color.setAlphaF(0.7 * (1 - u) * (u > 0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(color, 1.6))
            p.drawEllipse(c, r + 26 * motion.RELEASE(u), r + 26 * motion.RELEASE(u))

    def _facts(self, p: QPainter, moons, ink, focus: int, glow: float) -> None:
        t = motion.clamp(self.anim.value("in", 1.0) * 4 - 3)          # after the notes they belong to
        if not moons or t <= 0:
            return
        p.setBrush(QColor(theme.PANEL))
        for n, c in moons:
            i = self.graph.facts[n].at
            over = n == self._moon
            p.setOpacity(ink[i] * t * (1.0 if over or i == focus else 0.62))
            p.setPen(QPen(QColor(palette.ARNOLD), 1.3))
            r = 3.6 if over else 2.3 + 0.4 * glow * (i == focus)
            p.drawEllipse(c, r, r)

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

    def _labels(self, p: QPainter, at, sizes, come, ink, near, focus: int, only: Optional[set] = None) -> None:
        """The names that find room: the pointer's and its neighbours' first, then the best linked. Zoomed out, a crowd keeps none."""
        small = self.small
        font = theme.ui_font(theme.TINY if small else theme.SMALL, QFont.Weight.Medium)
        fm = QFontMetricsF(font)
        p.setFont(font)
        high, low = fm.height() + 1, self.height() - (self._key_height() + 6 if small else 0)
        dots, n = self.graph.dots, 0
        taken = [QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r) for c, r in zip(at, sizes)]                       # no name covers a dot
        rings: dict[int, int] = {}
        for f in self.graph.facts:
            rings[f.at] = rings.get(f.at, 0) + 1
        now, instant = motion.clock(), not self._ink or reduced_motion() or not self.isVisible()
        dt, self._inked, self._writing, wanted = min(0.1, now - self._inked) / 0.2, now, False, set()
        scale = UNIT * self._view()[0]
        self._regions(p, at, come, ink, scale, taken, dt, instant)
        p.setFont(font)
        order = sorted(range(len(dots)), key=lambda i: (i != self.over, dots[i].path != self.chosen or not self.chosen, i not in near, -dots[i].weight))
        for i in order:
            open_one = bool(self.chosen) and dots[i].path == self.chosen
            first = i == self.over or open_one
            if n >= (18 if small else MOST_LABELS) or not self.lit(i) or only is not None and i not in only or come[i] <= 0.5:
                continue
            if not -40 < at[i].x() < self.width() + 40 or not -20 < at[i].y() < low:
                continue
            if not (first or i in near and focus >= 0 or self._has_room(i, scale)):
                continue
            words = fm.elidedText(dots[i].name, Qt.TextElideMode.ElideRight, (170 if first else 104) if small else 210 if first else 150)
            w = fm.horizontalAdvance(words) + 6
            below = next((away for room, away in reversed(RINGS) if rings.get(i, 0) > room - RINGS[0][0]), 0.0) if i in rings else 0.0      # under what circles it
            c, away = at[i], sizes[i] + (19 if open_one else 3) + below         # (outside the marks around the open one)
            places = ((c.x() - w / 2, c.y() + away), (c.x() - w / 2, c.y() - away - high), (c.x() + away, c.y() - high / 2), (c.x() - away - w, c.y() - high / 2))
            for side in sorted(range(4), key=lambda k: k != self._side.get(i, 0)):
                x, y = places[side]
                r = QRectF(min(max(3.0, x), max(3.0, self.width() - w - 3)) if small else x, y, w, high)
                if (not small or 2 < y < low - high) and not any(r.intersects(t) for t in taken):
                    self._side[i] = side
                    break
            else:                                              # under it, above it, beside it: all taken
                if not first:
                    continue
                r = QRectF(c.x() - w / 2, c.y() + away, w, high)
            taken.append(r)
            n += 1
            wanted.add(i)
            shown = self._ink[i] = 1.0 if instant else min(1.0, self._ink.get(i, 0.0) + dt)
            here = shown * min(1.0, (come[i] - 0.5) * 2) * (1.0 if first else ink[i])
            p.setOpacity(here * 0.72)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.PRIMARY_FILL if open_one else theme.PANEL))
            if open_one:
                p.setOpacity(1.0)
            p.drawRoundedRect(r.adjusted(-4, 0, 4, 0) if open_one else r, 4, 4)
            p.setOpacity(here)
            p.setPen(QColor(theme.FOCUS if open_one else theme.TEXT if first or i == focus else theme.MUTED if dots[i].missing else theme.TEXT_2))
            p.drawText(r, int(Qt.AlignmentFlag.AlignCenter), words)
        for i in [i for i in self._ink if i not in wanted]:    # (its place may be another's by now: it goes at once)
            del self._ink[i]
        if self._writing or any(self._ink[i] < 1.0 for i in wanted):
            self._writing = True
            self.anim.go("names", 1.0 - round(self.anim.track("names").value(now)), 60)                 # one more picture, until all are out

    def _has_room(self, i: int, scale: float) -> bool:
        """May it say its name, or does it stand in a crowd? A well linked one keeps its name longer, and none flickers at the border."""
        if i >= len(self._gap):
            return True
        few, many = (pair[0 if i in self._ink else 1] for pair in CROWDED)
        return self._gap[i] * scale >= few + (many - few) * self._rank[i] ** 2

    def _regions(self, p: QPainter, at, come, ink, scale: float, taken: list[QRectF], dt: float, instant: bool) -> None:
        """Far out no name can be read: there the groups say what they are."""
        if self.by != "group" or not self._gap:
            return
        want = float(sorted(self._gap)[len(self._gap) // 2] * scale < FAR_OUT[1 if self._far > 0 else 0])
        self._far = far = want if instant else min(want, self._far + dt) if want > self._far else max(want, self._far - dt)
        self._writing = self._writing or far != want
        if far <= 0:
            return
        font = theme.ui_font(theme.SMALL if self.small else theme.BODY, QFont.Weight.DemiBold)
        fm = QFontMetricsF(font)
        p.setFont(font)
        mine: dict[str, list[int]] = {}
        for i, d in enumerate(self.graph.dots):
            if d.path and d.group in self._colors and d.group not in PLAIN and d.group not in self.off:
                mine.setdefault(d.group, []).append(i)
        for group in sorted(mine, key=lambda g: -len(mine[g])):
            here = mine[group]
            if len(here) < 3:
                continue
            x, y, top = sum(at[i].x() for i in here) / len(here), sum(at[i].y() for i in here) / len(here), min(at[i].y() for i in here)
            w, h = fm.horizontalAdvance(group) + 14, fm.height() + 4
            low, left, right = max(at[i].y() for i in here), min(at[i].x() for i in here), max(at[i].x() for i in here)
            for a, b in ((x - w / 2, top - h - 8), (x - w / 2, low + 8), (right + 10, y - h / 2), (left - w - 10, y - h / 2), (right + 10, top - h / 2), (right + 10, low - h / 2),
                         (left - w - 10, top - h / 2), (left - w - 10, low - h / 2), (x - w / 2, top - 2 * h - 8), (x - w / 2, low + h + 8)):       # around it, where there is room
                r = QRectF(min(max(4.0, a), max(4.0, self.width() - w - 4)), b, w, h)
                if b > 2 and b + h < self.height() - self._key_height() - 2 and not any(r.intersects(t) for t in taken):
                    break
            else:
                continue
            taken.append(r)
            strong = far * sum(come[i] * ink[i] for i in here) / len(here)
            p.setOpacity(strong * 0.6)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.PANEL))
            p.drawRoundedRect(r, 6, 6)
            p.setOpacity(strong)
            p.setPen(QColor(_mixc(self.color(group), theme.TEXT, 0.3)))
            p.drawText(r, int(Qt.AlignmentFlag.AlignCenter), group)

    # -- the key ------------------------------------------------------------------------------------------------------------
    def _entries(self) -> list[tuple[str, str]]:
        """(name, what kind of sign it has): the groups or steps that are on the map, then what is Arnold's."""
        if self.by == "group":
            rows = [(g, "") for g in self.graph.groups if g != G.WROTE][:palette.STEPS + 2]
        else:
            order = SURE + [N.SURE[N.UNKNOWN]] if self.by == "sure" else [name for name, _d in AGES]
            rows = [(k, "") for k in order if k in self._keys]
        if any(d.own and d.path for d in self.graph.dots):
            rows.append((G.WROTE, "own"))
        if self.graph.facts:
            rows.append(("Learned by Arnold", "fact"))
        return rows

    def _key_rects(self) -> list[tuple[QRectF, str, str]]:
        """Beside a note the key runs in lines along the bottom, on the large map it stands in the corner."""
        font = QFontMetricsF(theme.ui_font(theme.TINY if self.small else theme.SMALL))
        out, rows = [], self._entries()
        if len(rows) < 2:
            return []
        if self.small:
            x, y, line = 10.0, 0.0, 20.0
            for name, kind in rows:
                w = min(150.0, font.horizontalAdvance(name) + 24)
                if x + w > self.width() - 6 and x > 10:
                    x, y = 10.0, y + line
                out.append((QRectF(x, y, w, line), name, kind))
                x += w + 4
            if y + line > self.height() * 0.3:                  # a low map: the dots need the room
                return []
            top = self.height() - (y + line) - 6
            return [(r.translated(0, top), name, kind) for r, name, kind in out]
        wide = min(210.0, max(font.horizontalAdvance(n) for n, _k in rows) + 40)
        if len(rows) * 22 + 10 >= self.height() - 60:
            return []
        return [(QRectF(12, 17 + i * 22, wide, 22), name, kind) for i, (name, kind) in enumerate(rows)]

    def _key_height(self) -> float:
        rects = self._key_rects()
        return self.height() - rects[0][0].top() if rects and self.small else 0.0

    def _key(self, p: QPainter, glow: float) -> None:
        rects, small = self._key_rects(), self.small
        font = theme.ui_font(theme.TINY if small else theme.SMALL)
        fm = QFontMetricsF(font)
        p.setFont(font)
        self._names = [(r, name) for r, name, kind in rects if kind != "fact" and (kind != "own" or self.by == "group")]
        if rects:
            box = rects[0][0].united(rects[-1][0])
            for r, _n, _k in rects:
                box = box.united(r)
            back = QColor(theme.PANEL if small else theme.CANVAS)
            back.setAlpha(225 if small else 205)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(back)
            p.drawRoundedRect(box.adjusted(-4, -3, 4, 3) if small else box.adjusted(0, -5, 0, 5), theme.R_CONTROL, theme.R_CONTROL)
        for r, name, kind in rects:
            on = name not in self.off
            c = QPointF(r.left() + (7 if small else 14), r.center().y())
            if kind == "fact":
                p.setBrush(QColor(theme.PANEL))
                p.setPen(QPen(QColor(palette.ARNOLD), 1.3))
                p.drawEllipse(c, 2.6, 2.6)
            else:
                mark(p, c, 5.0 if kind == "own" else 4.0 if small else 4.5, self.color(name) if on else theme.HAIRLINE, kind == "own" and on)
            p.setPen(QColor((theme.MUTED if small else theme.TEXT_2) if on else theme.FAINT))
            words = r.adjusted(16 if small else 26, 0, 0 if small else -6, 0)
            p.drawText(words, int(Qt.AlignmentFlag.AlignVCenter), fm.elidedText(name, Qt.TextElideMode.ElideRight, words.width()))
        if glow > 0 and self._focus >= 0 and not small:
            x = 16.0
            p.setOpacity(glow)
            for color, words in ((OUT, "links to"), (IN, "linked from")):
                p.setPen(QPen(QColor(color), 2))
                y = self.height() - 18.0
                p.drawLine(QPointF(x, y), QPointF(x + 16, y))
                p.setPen(QColor(theme.TEXT_2))
                p.drawText(QRectF(x + 22, y - 9, 90, 18), int(Qt.AlignmentFlag.AlignVCenter), words)
                x += 30 + fm.horizontalAdvance(words) + 14
