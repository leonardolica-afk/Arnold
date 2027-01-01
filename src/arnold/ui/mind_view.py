"""The map of a thought, alive: bubbles for what a reply is made of, joined as one led to another.

``MindView`` shows a ``core.mind.Mind``. Bubbles push each other away and links pull them together, so the map arranges
itself and rearranges when something comes or goes; what is used lights up like a neuron that fires, and a spark runs along
the link to the next one. Two ideas that turn out to be one flow into each other.

The same map is flat or has depth: the third coordinate is always there and ``flat`` (0 to 1) presses it into the plane, so
the switch is a movement and not another picture. In 2D the mouse moves the map, in 3D it turns it (the right or middle
button moves it there); the wheel zooms toward the pointer; until somebody does so the map keeps itself inside its frame.

Names appear where there is room for them; where there is none the icon says what a bubble is. Everything is painted with
QPainter from a few small cached pictures (glass, glow), a frame costs a few milliseconds. The clock runs while a turn runs,
while something moves and while a hand is on it; a finished thought comes to rest and then costs nothing.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
                           QRadialGradient)
from PySide6.QtWidgets import QToolTip, QWidget

from ..core.mind import Mind, Node
from . import icons, motion, theme
from .animated import driver, reduced_motion
from .blit import blit, plain
from .widgets import as_text

# kind -> (icon, colour, radius, name). Few hues, each with a meaning: silver for who thinks, cyan for thought, blue for the
# web, violet for what was remembered, amber for a doubt, green for what became the answer.
SILVER, CYAN, BLUE, VIOLET, AMBER, GREEN, ROSE = "#D7E1EA", "#65D8E7", "#5AA2F2", "#A79AF2", "#E6B062", "#5FD39A", "#E98AA8"
LOOK = {
    "question": ("chat", SILVER, 25, "Your question"), "model": ("brain", SILVER, 30, "Big model"), "small": ("brain", SILVER, 21, "Small model"),
    "take": ("spark", SILVER, 18, "First take"),
    "idea": ("idea", CYAN, 17, "Idea"), "goal": ("goal", CYAN, 19, "Goal"), "check": ("check", CYAN, 17, "Check"),
    "sum": ("sum", CYAN, 17, "Sum"), "code": ("code", CYAN, 18, "Code"), "turn": ("fork", AMBER, 17, "Another way"),
    "doubt": ("doubt", AMBER, 18, "Second thought"), "result": ("star", GREEN, 21, "Conclusion"), "answer": ("answer", GREEN, 27, "Answer"),
    "web": ("globe", BLUE, 21, "Web search"), "article": ("page", BLUE, 15, "Page"), "memory": ("memory", VIOLET, 16, "Memory"),
    "rule": ("lock", VIOLET, 16, "Your rule"), "record": ("journal", VIOLET, 17, "Own record"), "note": ("book", VIOLET, 17, "Your note"), "visual": ("image", ROSE, 20, "Visual"),
    "voice": ("speaker", SILVER, 17, "Voice"),
}
# where each kind likes to be along the way from question to answer (-1 to 1) and across it
HOME = {"question": (-1.0, 0.0), "web": (-0.62, -0.62), "article": (-0.3, -0.95), "memory": (-0.55, 0.75), "rule": (-0.6, 0.9),
        "record": (-0.45, 0.85), "note": (-0.5, 0.8), "small": (-0.52, 0.5), "take": (-0.2, 0.62), "model": (-0.3, 0.0), "answer": (0.95, 0.0), "visual": (1.0, 0.7), "voice": (1.05, -0.6),
        "result": (0.66, 0.0)}
ROOM = 92.0                     # the side of the square a bubble and its name need
CALM_S = 7.0                    # a finished thought goes on breathing this long
FRAME = 1 / 60
ZOOM = (0.3, 3.2)


@dataclass
class Body:
    node: Node
    x: float
    y: float
    z: float
    r: float
    born: float
    seed: float
    vx: float = 0.0
    vy: float = 0.0
    vz: float = 0.0
    size: float = 0.0           # 0 to 1: how far it has grown
    charge: float = 0.0         # lit by use, fades by itself
    ripple: float = -1.0        # when it last fired
    work: float = 0.0           # at work: breathes
    working: bool = False
    named: float = 0.0          # how visible its name is
    dim: float = 1.0
    into: str = ""              # it flows into this one and is gone
    gone: float = 0.0
    lines: tuple = ()
    wide: float = 0.0
    # on the screen, this frame
    sx: float = 0.0
    sy: float = 0.0
    sr: float = 0.0
    depth: float = 0.0
    near: float = 1.0


@dataclass
class Wire:
    a: str
    b: str
    kind: str
    born: float
    bend: float
    heat: float = 0.0


@dataclass
class Spark:
    a: str
    b: str
    start: float
    lasts: float
    fires: bool = True
    points: list = field(default_factory=list)


class _Art:
    """The small pictures everything is painted from, made once for each colour, size and screen."""

    def __init__(self) -> None:
        self.store: dict = {}

    def glow(self, color: str) -> QPixmap:
        key = ("glow", color)
        if key not in self.store:
            pm = QPixmap(128, 128)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            g = QRadialGradient(64, 64, 64)
            c = QColor(color)
            for at, a in ((0.0, 0.62), (0.18, 0.44), (0.4, 0.17), (0.7, 0.045), (1.0, 0.0)):
                c.setAlphaF(a)
                g.setColorAt(at, c)
            p.fillRect(0, 0, 128, 128, g)
            p.end()
            self.store[key] = pm
        return self.store[key]

    def spark(self, color: str) -> QPixmap:
        key = ("spark", color)
        if key not in self.store:
            pm = QPixmap(48, 48)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            g = QRadialGradient(24, 24, 24)
            g.setColorAt(0.0, QColor(255, 255, 255, 255))
            g.setColorAt(0.14, QColor(236, 250, 255, 230))
            c = QColor(color)
            c.setAlphaF(0.42)
            g.setColorAt(0.3, c)
            c.setAlphaF(0.0)
            g.setColorAt(1.0, c)
            p.fillRect(0, 0, 48, 48, g)
            p.end()
            self.store[key] = pm
        return self.store[key]

    def bubble(self, kind: str, size: int, dpr: float) -> QPixmap:
        """A dark glass bead with a lit rim and its icon; ``size`` is the diameter, a multiple of 8."""
        key = (kind, size, dpr)
        if key not in self.store:
            icon, color, _r, _n = LOOK[kind]
            side = size + 4
            pm = QPixmap(max(4, round(side * dpr)), max(4, round(side * dpr)))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            r, c = size / 2, QPointF(side / 2, side / 2)
            tint = QColor(color)

            def mixed(k: float, base: str = "#0A1016") -> QColor:
                b = QColor(base)
                return QColor.fromRgbF(b.redF() + (tint.redF() - b.redF()) * k, b.greenF() + (tint.greenF() - b.greenF()) * k, b.blueF() + (tint.blueF() - b.blueF()) * k)

            body = QRadialGradient(QPointF(c.x(), c.y() - r * 0.35), r * 1.45)
            body.setColorAt(0.0, mixed(0.25))
            body.setColorAt(0.55, mixed(0.12))
            body.setColorAt(1.0, mixed(0.26))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(body)
            p.drawEllipse(c, r, r)
            low = QRadialGradient(QPointF(c.x(), c.y() + r * 0.95), r * 0.95)        # light that collects at the bottom of the glass
            glow = QColor(tint)
            glow.setAlphaF(0.34)
            low.setColorAt(0.0, glow)
            glow.setAlphaF(0.0)
            low.setColorAt(1.0, glow)
            p.setBrush(low)
            p.drawEllipse(c, r, r)
            rim = QLinearGradient(QPointF(0, c.y() - r), QPointF(0, c.y() + r))
            edge = QColor(tint)
            edge.setAlphaF(0.85)
            rim.setColorAt(0.0, edge)
            edge.setAlphaF(0.3)
            rim.setColorAt(0.65, edge)
            edge.setAlphaF(0.6)
            rim.setColorAt(1.0, edge)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(rim, max(0.9, r * 0.055)))
            p.drawEllipse(c, r - 0.6, r - 0.6)
            shine = QPainterPath()                                                   # the window's reflection
            shine.addEllipse(QPointF(c.x() - r * 0.02, c.y() - r * 0.56), r * 0.56, r * 0.27)
            sheen = QLinearGradient(QPointF(0, c.y() - r * 0.85), QPointF(0, c.y() - r * 0.28))
            sheen.setColorAt(0.0, QColor(255, 255, 255, 46))
            sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillPath(shine, sheen)
            ink = mixed(0.55, theme.TEXT)
            s = r * (0.98 if r > 11 else 1.12)
            icons.paint(p, icon, QRectF(c.x() - s / 2, c.y() - s / 2 + r * 0.03, s, s), ink, max(1.0, min(1.7, r / 13)))
            p.end()
            self.store[key] = pm
        return self.store[key]


    def name(self, lines: tuple, strong: bool, size: int, dpr: float) -> QPixmap:
        """A name with a dark edge, so that it stays legible over a link."""
        key = ("name", lines, strong, size, dpr)
        if key not in self.store:
            if len(self.store) > 400:                     # (long sessions: names of thoughts gone by)
                self.store = {k: v for k, v in self.store.items() if k[0] != "name"}
            font = theme.ui_font(size, theme.QFont.Weight.Medium)
            fm = QFontMetricsF(font)
            step = round(size * 1.18)
            w, h = math.ceil(max(fm.horizontalAdvance(x) for x in lines)) + 8, step * len(lines) + 6
            pm = QPixmap(round(w * dpr), round(h * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            path = QPainterPath()
            for i, line in enumerate(lines):
                path.addText(QPointF((w - fm.horizontalAdvance(line)) / 2, 2 + fm.ascent() + i * step), font, line)
            edge = QPen(QColor(6, 9, 13, 190), 3.2)
            edge.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.strokePath(path, edge)
            p.setFont(font)
            p.setPen(QColor(theme.TEXT if strong else theme.TEXT_2))
            for i, line in enumerate(lines):
                p.drawText(QPointF((w - fm.horizontalAdvance(line)) / 2, 2 + fm.ascent() + i * step), line)
            p.end()
            self.store[key] = pm
        return self.store[key]


def _ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def _spring(t: float) -> float:
    """0 to 1 with a small overshoot: how a bubble comes into being."""
    if t >= 1:
        return 1.0
    return 1 - math.exp(-6.5 * t) * math.cos(8.0 * t)


class MindView(QWidget):
    picked = Signal(int)                # an event of the trace: the panel goes to its passage
    opened = Signal(str)                # the address of a page (double click)
    mode_changed = Signal(bool)         # True: with depth

    def __init__(self, parent: Optional[QWidget] = None, deep: bool = False) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumSize(200, 150)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setAccessibleName("Map of the thought")
        self.mind: Optional[Mind] = None
        self.bodies: dict[str, Body] = {}
        self.wires: dict[tuple[str, str], Wire] = {}
        self.sparks: list[Spark] = []
        self.queue: deque = deque()
        self.deep = deep
        self.flat = 0.0 if deep else 1.0                 # 1: pressed into the plane
        self.yaw, self.pitch = (0.35, -0.18) if deep else (0.0, 0.0)
        self.zoom, self.cx, self.cy = 1.0, 0.0, 0.0       # the camera: scale, and the world's point in the middle
        self.mine = False                                # the user moved it: it no longer frames itself
        self.hover = ""
        self.chosen = ""
        self.life = 1.0                                  # 1 while a turn runs, then it calms down
        self._quiet_at = 0.0
        self._stirred = 0.0
        self._grab: Optional[tuple] = None
        self._moved = False
        self._token: Optional[int] = None
        self._last = 0.0
        self._next = 0.0                                 # when the next beat may be shown
        self._forming = 0.0
        self._forming_at: Optional[tuple] = None
        self._art = _Art()
        self._back: Optional[QImage] = None
        self._order = 0
        self._names_at = 0.0
        self._fits: set[str] = set()
        self._lively = True
        self._turns = 0
        self.frame_ms = 0.0
        self.behind = ""                                 # the colour around it: its corners are rounded over this
        self.pad = (14, 14, 14, 16)                      # left, top, right, bottom: what the map keeps free of itself

    # -- what is shown -------------------------------------------------------------------------------------------------
    def show_mind(self, mind: Optional[Mind], live: bool = True) -> None:
        """Another thought: the old map leaves at once. A finished one is laid out before it is seen."""
        self.mind = mind
        self.bodies.clear()
        self.wires.clear()
        self.sparks.clear()
        self.queue.clear()
        self.hover = self.chosen = ""
        self.mine, self._forming, self._forming_at, self._order = False, 0.0, None, 0
        self.life = 1.0 if live else 0.0
        self._quiet_at = motion.clock() if not live else 0.0
        if mind is not None:
            self.look()
            if not live or reduced_motion():
                self._settle()
        self.kick()

    def look(self) -> None:
        """Read on in the trace; what is new is shown one after the other."""
        if self.mind is None:
            return
        beats = self.mind.follow()
        self.queue.extend(beats)
        if self.mind.done:
            if not self._quiet_at:
                self._quiet_at = motion.clock()
        elif beats:
            self._quiet_at = 0.0
        if reduced_motion():
            self._settle()
        self.kick()

    def _settle(self) -> None:
        """Everything in its place at once (reduced motion, or a thought from before)."""
        now = motion.clock()
        while self.queue:
            self._beat(self.queue.popleft(), now)
        for b in list(self.bodies.values()):
            if b.into:
                self._remove(b)
            b.size, b.charge, b.ripple, b.gone = 1.0, 0.0, -1.0, 0.0
        for w in self.wires.values():
            w.born, w.heat = now - 9, 0.0
        self.sparks.clear()
        life, self.life = self.life, 1.0                  # (as loose as while it grows)
        for _ in range(260):
            self._push(1 / 50)
        self.life = life
        self._frame_camera(1.0)
        self._names(now, at_once=True)
        self.update()

    def _beat(self, beat, now: float) -> None:
        if beat.what == "node":
            node = self.mind.nodes.get(beat.node) if self.mind is not None else None
            if node is None or beat.node in self.bodies:
                return                                    # (it became another one before its turn came)
            self._add(node, beat.other, now)
        elif beat.what == "link":
            if beat.node in self.bodies and beat.other in self.bodies and (beat.node, beat.other) not in self.wires:
                kind = self.mind.links.get((beat.node, beat.other)) if self.mind is not None else None
                n = len(self.wires) + 1
                self.wires[(beat.node, beat.other)] = Wire(beat.node, beat.other, kind.kind if kind else "flow", now,
                                                          (0.10 + 0.07 * (n % 3)) * (1 if n % 2 else -1))
        elif beat.what == "pulse":
            if beat.node in self.bodies and beat.other in self.bodies:
                a, b = self.bodies[beat.node], self.bodies[beat.other]
                far = math.hypot(a.x - b.x, a.y - b.y)
                self.sparks.append(Spark(beat.node, beat.other, now, 0.34 + min(0.5, far / 700)))
                a.charge = max(a.charge, 0.55)
        elif beat.what == "fire":
            self._fire(beat.node, now)
        elif beat.what == "work":
            if beat.node in self.bodies:
                self.bodies[beat.node].working = beat.on
        elif beat.what == "merge":
            body = self.bodies.get(beat.node)
            if body is not None and beat.other in self.bodies:
                body.into, body.gone = beat.other, now
            elif body is not None:
                self._remove(body)
            for key in [k for k in self.wires if beat.node in k]:
                w = self.wires.pop(key)
                a, b = (beat.other if k == beat.node else k for k in key)
                if a != b and a in self.bodies and b in self.bodies and (a, b) not in self.wires and (b, a) not in self.wires:
                    self.wires[(a, b)] = Wire(a, b, w.kind, now - 9, w.bend)

    def _add(self, node: Node, out_of: str, now: float) -> None:
        self._order += 1
        seed = (self._order * 0.61803398875) % 1.0
        start = self.bodies.get(out_of)
        angle = seed * math.tau
        ax, ay = self._home(node)
        if start is not None:                             # it is born out of what led to it
            far = math.hypot(ax - start.x, ay - start.y) or 1.0      # already on its way to where it belongs
            x = start.x + math.cos(angle) * 10 + (ax - start.x) / far * 26
            y, z = start.y + math.sin(angle) * 10 + (ay - start.y) / far * 26, start.z
        else:
            x, y, z = ax * 0.6 + math.cos(angle) * 20, ay * 0.6 + math.sin(angle) * 20, 0.0
        z += (seed - 0.5) * 120
        r = LOOK[node.kind][2]
        self.bodies[node.id] = Body(node, x, y, z, float(r), now, seed, dim=1.0)
        self._name(self.bodies[node.id])

    def _fire(self, ident: str, now: float) -> None:
        b = self.bodies.get(ident)
        if b is not None:
            b.charge, b.ripple = 1.0, now
            for w in self.wires.values():
                if ident in (w.a, w.b):
                    w.heat = max(w.heat, 0.35)

    def _remove(self, body: Body) -> None:
        self.bodies.pop(body.node.id, None)
        for key in [k for k in self.wires if body.node.id in k]:
            del self.wires[key]
        self.sparks = [s for s in self.sparks if body.node.id not in (s.a, s.b)]

    def _name(self, b: Body) -> None:
        """The name in at most two lines."""
        text = b.node.label + (f"  ×{b.node.count}" if b.node.count > 1 else "")
        if b.lines and "".join(b.lines).replace(" ", "") == text.replace(" ", ""):
            return
        fm = QFontMetricsF(theme.ui_font(12, theme.QFont.Weight.Medium))
        words, lines = text.split(), [""]
        for w in words:
            joined = f"{lines[-1]} {w}".strip()
            if lines[-1] and fm.horizontalAdvance(joined) > 104 and len(lines) < 2:
                lines.append(w)
            else:
                lines[-1] = joined
        lines = [fm.elidedText(x, Qt.TextElideMode.ElideRight, 132) for x in lines]
        b.lines, b.wide = tuple(lines), max(fm.horizontalAdvance(x) for x in lines)

    # -- the way from question to answer ----------------------------------------------------------------------------------
    def _spread(self) -> tuple[float, float, bool]:
        """How far the map stretches along its way and across it, and whether the way goes down (a tall frame)."""
        n = max(5, len(self.bodies))
        down = self.height() > self.width() * 1.12
        shape = min(2.3, max(self.width(), self.height()) / max(1, min(self.width(), self.height())))
        area = n * ROOM * ROOM                            # room for each of them, in the frame's own shape
        return math.sqrt(area * shape) / 2, math.sqrt(area / shape) / 2, down

    def _home(self, node: Node) -> tuple[float, float]:
        along, across, down = self._spread()
        u, v = HOME.get(node.kind, (0.28, 0.0))
        if node.thought and node.kind != "result":        # ideas advance as the thought does
            v = ((node.order * 0.618) % 1.0 - 0.5) * 1.8
            u = 0.02 + 0.6 * ((node.order * 0.382) % 1.0)
        elif node.kind in ("article", "memory", "rule", "record", "note"):
            u += ((node.order * 0.618) % 1.0 - 0.5) * 0.5
        return (v * across, u * along) if down else (u * along, v * across)

    def _push(self, dt: float) -> None:
        """One step of the forces."""
        bodies = [b for b in self.bodies.values() if not b.into]
        n = len(bodies)
        deep = 0.7 * (1.0 - self.flat)                    # pressed flat, what lies behind another one is in its way too
        for i in range(n):
            a = bodies[i]
            ax, ay, az, ar = a.x, a.y, a.z, a.r
            for k in range(i + 1, n):
                b = bodies[k]
                dx, dy, dz = ax - b.x, ay - b.y, (az - b.z) * deep
                d2 = dx * dx + dy * dy + dz * dz
                if d2 > 90000:
                    continue
                if d2 < 1:
                    dx, dy, d2 = 0.7 + a.seed, 0.4 - b.seed, 1.0
                reach = ar + b.r + 30
                f = 58 * reach / (d2 + 260)
                d = math.sqrt(d2)
                if d < reach:                             # too close to read: apart firmly
                    f += (reach - d) * 26.0 / d
                fx, fy, fz = dx * f, dy * f, dz * f
                a.vx += fx * dt
                a.vy += fy * dt
                a.vz += fz * dt
                b.vx -= fx * dt
                b.vy -= fy * dt
                b.vz -= fz * dt
        for w in self.wires.values():
            a, b = self.bodies.get(w.a), self.bodies.get(w.b)
            if a is None or b is None:
                continue
            dx, dy, dz = b.x - a.x, b.y - a.y, b.z - a.z
            d = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
            want = a.r + b.r + (46 if w.kind == "flow" else 62)
            f = (d - want) * (5.2 if w.kind == "flow" else 1.7) / d * dt
            ma, mb = 24 / (a.r + 8), 24 / (b.r + 8)
            a.vx += dx * f * ma
            a.vy += dy * f * ma
            a.vz += dz * f * ma
            b.vx -= dx * f * mb
            b.vy -= dy * f * mb
            b.vz -= dz * f * mb
        slow = math.exp(-(5.2 + 16.0 * (1.0 - self.life)) * dt)      # a finished map stiffens until it stands still
        for b in bodies:
            if self._grab is not None and self._grab[0] == "node" and self._grab[1] is b:
                continue
            hx, hy = self._home(b.node)
            firm = 1.9 if b.node.kind in HOME else 0.8
            b.vx = (b.vx + (hx - b.x) * firm * dt) * slow
            b.vy = (b.vy + (hy - b.y) * firm * dt) * slow
            b.vz = (b.vz - b.z * 1.1 * dt) * slow
            v = math.sqrt(b.vx * b.vx + b.vy * b.vy + b.vz * b.vz)
            if v > 900:
                b.vx, b.vy, b.vz = b.vx * 900 / v, b.vy * 900 / v, b.vz * 900 / v
            b.x += b.vx * dt
            b.y += b.vy * dt
            b.z += b.vz * dt

    # -- the camera -------------------------------------------------------------------------------------------------------
    def _project(self, x: float, y: float, z: float) -> tuple[float, float, float]:
        """World to the plane of the picture (before the camera's place and zoom), and how near it is (1 = middle)."""
        k = 1.0 - self.flat
        if k <= 0.001:
            return x, y, 1.0
        z *= k * 1.55
        cy, sy, cp, sp = self._turn
        x1, z1 = x * cy + z * sy, -x * sy + z * cy
        y1, z2 = y * cp - z1 * sp, y * sp + z1 * cp
        near = 760 / (760 + z2 * k)
        return x1 * near, y1 * near, near

    @property
    def _turn(self) -> tuple[float, float, float, float]:
        k = 1.0 - self.flat
        return math.cos(self.yaw * k), math.sin(self.yaw * k), math.cos(self.pitch * k), math.sin(self.pitch * k)

    def _frame_camera(self, share: float) -> None:
        """Move the camera toward a picture that holds everything."""
        if self.mine or not self.bodies:
            return
        x0 = y0 = 1e9
        x1 = y1 = -1e9
        for b in self.bodies.values():
            x, y, near = self._project(b.x, b.y, b.z)
            r = b.r * near
            half = max(r, 50.0)                            # room for a name
            x0, x1 = min(x0, x - half), max(x1, x + half)
            y0, y1 = min(y0, y - r - 8), max(y1, y + r + 32)
        w, h = max(60.0, x1 - x0), max(60.0, y1 - y0)
        left, top, right, bottom = self.pad
        zoom = min((self.width() - left - right) / w, (self.height() - top - bottom) / h)
        zoom = max(ZOOM[0], min(1.7, zoom))
        self.zoom += (zoom - self.zoom) * share
        self.cx += ((x0 + x1) / 2 + (right - left) / 2 / zoom - self.cx) * share
        self.cy += ((y0 + y1) / 2 + (bottom - top) / 2 / zoom - self.cy) * share

    def fit(self) -> None:
        """Back to the picture that holds everything."""
        self.mine = False
        if reduced_motion():
            self._frame_camera(1.0)
        self.kick()

    def set_deep(self, on: bool) -> None:
        if on != self.deep:
            self.deep = on
            if on and abs(self.yaw) < 0.05:
                self.yaw, self.pitch = 0.42, -0.2
            if reduced_motion():
                self.flat = 0.0 if on else 1.0
                self._frame_camera(1.0)
            self.mode_changed.emit(on)
            self.stir()

    # -- the clock ------------------------------------------------------------------------------------------------------------
    def stir(self) -> None:
        """Something changed on a map at rest: it may arrange itself for a while."""
        self._stirred = motion.clock() + 2.5
        self.kick()

    def kick(self) -> None:
        if self._token is None and self.isVisible():
            self._last = motion.clock()
            self._token = driver().register(self._tick)
        driver().wake()
        self.update()

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        self.kick()

    def hideEvent(self, e) -> None:  # noqa: N802
        super().hideEvent(e)
        self._stop()

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._back = None
        self.stir()

    def _stop(self) -> None:
        if self._token is not None:
            driver().unregister(self._token)
            self._token = None

    @property
    def running(self) -> bool:
        return self._token is not None

    def _tick(self, now: float) -> bool:
        if not self.isVisible() or self.window().isMinimized():
            self._stop()
            return False
        dt = min(0.05, max(0.0, now - self._last))
        self._last = now
        busy = self._advance(now, dt)
        self._turns += 1
        if self._lively or self._turns % 2:               # a slow sway needs half the pictures
            self.update()
        if not busy:
            self._stop()
        return busy

    def _advance(self, now: float, dt: float) -> bool:
        still = reduced_motion()
        if self.queue and now >= self._next:
            one = self.queue.popleft()
            self._beat(one, now)
            while self.queue and (one.what not in ("node", "merge") or len(self.queue) > 40):      # a new bubble takes the stage alone for a moment
                one = self.queue.popleft()
                self._beat(one, now)
                if one.what in ("node", "merge") and len(self.queue) <= 40:
                    break
            self._next = now + (0.09 if len(self.queue) < 12 else 0.03)
        ended = self._quiet_at and now - self._quiet_at > CALM_S
        goal = 0.0 if (ended or still) else 1.0
        self.life += (goal - self.life) * (1 - math.exp(-dt * 1.4))
        if self.life < 0.004 and goal == 0.0:
            self.life = 0.0
        flat = 0.0 if self.deep else 1.0
        turning = abs(self.flat - flat) > 0.002
        self.flat = flat if not turning else self.flat + (flat - self.flat) * (1 - math.exp(-dt * 5.5))
        if self.deep and self._grab is None and not self.mine:
            self.yaw += dt * 0.11 * self.life
        pushing = self.life > 0 or now < self._stirred or self._grab is not None
        if pushing:
            steps = 2 if dt > 0.02 else 1
            for _ in range(steps):
                self._push(dt / steps)
        else:
            for b in self.bodies.values():
                b.vx = b.vy = b.vz = 0.0
        moving = 0.0
        for b in list(self.bodies.values()):
            if b.into:
                goal_body = self.bodies.get(b.into)
                t = (now - b.gone) / 0.5
                if goal_body is None or t >= 1:
                    into = b.into
                    self._remove(b)
                    self._fire(into, now)
                    if into in self.bodies:
                        self._name(self.bodies[into])
                    continue
                k = t * t * (3 - 2 * t)
                pull = 1 - math.exp(-dt * (4 + 22 * k))
                b.x += (goal_body.x - b.x) * pull
                b.y += (goal_body.y - b.y) * pull
                b.z += (goal_body.z - b.z) * pull
                b.size = max(0.15, 1 - k * 0.8)
                moving = 99
                continue
            age = now - b.born
            b.size = 1.0 if still or age > 1.1 else _spring(age)
            want = LOOK[b.node.kind][2] * min(1.45, 0.94 + 0.06 * b.node.weight + 0.05 * (b.node.count - 1))
            b.r += (want - b.r) * (1 - math.exp(-dt * 4))
            b.charge *= math.exp(-dt * 1.9)
            b.work += ((1.0 if b.working else 0.0) - b.work) * (1 - math.exp(-dt * 5))
            b.dim += (self._shown(b) - b.dim) * (1 - math.exp(-dt * 7))
            moving = max(moving, abs(b.vx) + abs(b.vy) + abs(b.vz), 9 if age < 1.2 or b.charge > 0.02 or b.work > 0.02 or abs(self._shown(b) - b.dim) > 0.02 else 0)
        for w in self.wires.values():
            w.heat *= math.exp(-dt * 1.6)
        for s in list(self.sparks):
            if now - s.start >= s.lasts:
                self.sparks.remove(s)
                if s.fires:
                    self._fire(s.b, now)
                w = self.wires.get((s.a, s.b)) or self.wires.get((s.b, s.a))
                if w is not None:
                    w.heat = 1.0
        # the thought that is being written, before it has a name
        writing = self.mind is not None and bool(self.mind.forming)
        self._forming += ((1.0 if writing else 0.0) - self._forming) * (1 - math.exp(-dt * 6))
        zoom, cx, cy = self.zoom, self.cx, self.cy
        self._frame_camera(1.0 if still else 1 - math.exp(-dt * 2.6))
        gliding = abs(zoom - self.zoom) > 0.0004 or abs(cx - self.cx) + abs(cy - self.cy) > 0.05
        self._names(now)
        fading = any(abs(b.named - round(b.named)) > 0.02 for b in self.bodies.values())
        self._lively = bool(self.queue or self.sparks or moving > 12 or turning or self._grab is not None or self._forming > 0.02 or fading)
        return bool(self.queue or self.sparks or self.life > 0 or moving > 1.2 or turning or self._grab is not None or gliding or fading
                    or self._forming > 0.02)

    def _shown(self, b: Body) -> float:
        """How strongly a bubble is shown: all alike, or what belongs to the one under the pointer; at the end what is in the answer."""
        focus = self.hover or self.chosen
        if focus and focus in self.bodies:
            if b.node.id == focus or (focus, b.node.id) in self.wires or (b.node.id, focus) in self.wires:
                return 1.0
            return 0.26
        if self.mind is not None and self.mind.done and b.node.thought and not b.node.used and any(n.used for n in self.mind.nodes.values()):
            return 0.62
        return 1.0

    # -- on the screen -----------------------------------------------------------------------------------------------------------
    def _place(self, now: float) -> list[Body]:
        w, h, z = self.width() / 2, self.height() / 2, self.zoom
        amp = 2.1 * self.life if not reduced_motion() else 0.0
        for b in self.bodies.values():
            x, y, zz = b.x, b.y, b.z
            if amp:                                       # never quite still: two slow waves that do not repeat together
                s = b.seed * math.tau
                x += amp * (math.sin(now * 0.83 + s) + 0.6 * math.sin(now * 1.37 + 2.1 * s))
                y += amp * (math.cos(now * 0.71 + 1.7 * s) + 0.6 * math.sin(now * 1.19 + 0.6 * s))
            px, py, near = self._project(x, y, zz)
            b.sx, b.sy, b.near = w + (px - self.cx) * z, h + (py - self.cy) * z, near
            b.sr = max(1.5, b.r * z * near * max(0.02, b.size) * (1 + 0.05 * b.charge + 0.035 * b.work * math.sin(now * 4.2)))
            b.depth = near
        return sorted(self.bodies.values(), key=lambda b: b.near)

    def _curve(self, w: Wire) -> Optional[tuple]:
        a, b = self.bodies.get(w.a), self.bodies.get(w.b)
        if a is None or b is None:
            return None
        dx, dy = b.sx - a.sx, b.sy - a.sy
        d = math.hypot(dx, dy)
        if d < a.sr + b.sr:
            return None
        ux, uy = dx / d, dy / d
        x0, y0, x1, y1 = a.sx + ux * a.sr, a.sy + uy * a.sr, b.sx - ux * b.sr, b.sy - uy * b.sr
        return x0, y0, (x0 + x1) / 2 - uy * d * w.bend, (y0 + y1) / 2 + ux * d * w.bend, x1, y1

    @staticmethod
    def _on(c: tuple, t: float) -> tuple[float, float]:
        u = 1 - t
        return u * u * c[0] + 2 * u * t * c[2] + t * t * c[4], u * u * c[1] + 2 * u * t * c[3] + t * t * c[5]

    def _names(self, now: float, at_once: bool = False) -> None:
        """Which names have room: the ones that matter most first; the others keep their icon."""
        if at_once or now - self._names_at > 0.16:
            self._names_at = now
            taken = [QRectF(b.sx - b.sr, b.sy - b.sr, 2 * b.sr, 2 * b.sr) for b in self._place(now) if not b.into]
            frame = QRectF(self.rect()).adjusted(3, 3, -3, -3)
            rank = {"question": 9, "answer": 9, "model": 8, "result": 6, "web": 5, "visual": 5}
            fits = set()
            for b in sorted(self.bodies.values(), key=lambda b: (b.node.id not in (self.hover, self.chosen), -rank.get(b.node.kind, 0), -b.node.weight - (b.named > 0.5), b.node.order)):
                self._name(b)
                k = self._scale(b)
                own = QRectF(b.sx - b.wide * k / 2 - 2, b.sy + b.sr + 3, b.wide * k + 4, len(b.lines) * 14 * k + 1)
                b_wanted = b.node.id in (self.hover, self.chosen)
                if b.into or (b.sr < 8.5 and not b_wanted) or not frame.contains(own):
                    continue
                if b_wanted or not any(own.intersects(t) for t in taken):
                    taken.append(own)
                    fits.add(b.node.id)
            self._fits = fits
        for b in self.bodies.values():
            want = 1.0 if b.node.id in self._fits else 0.0
            b.named = want if at_once else b.named + (want - b.named) * 0.16

    def _scale(self, b: Body) -> float:
        return max(0.86, min(1.18, 0.72 + 0.3 * self.zoom * b.near))

    # -- painting -------------------------------------------------------------------------------------------------------------------
    def paintEvent(self, _e) -> None:  # noqa: N802
        import time

        t0 = time.perf_counter()
        now = motion.clock()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self._paint_back(p)
        order = self._place(now)
        dpr = self.devicePixelRatioF()
        curves = {}
        for key, w in self.wires.items():
            c = self._curve(w)
            if c is not None:
                curves[key] = c
                self._paint_wire(p, w, c, now)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        for b in order:
            lit = min(1.0, 0.13 + 0.8 * b.charge + (0.28 + 0.14 * math.sin(now * 4.2)) * b.work) * b.dim * min(1.0, b.size) * min(1.0, b.near)
            if lit > 0.02:
                r = b.sr * (1.9 + 1.7 * b.charge + 0.9 * b.work)
                p.setOpacity(lit)
                p.drawPixmap(QRectF(b.sx - r, b.sy - r, 2 * r, 2 * r), self._art.glow(LOOK[b.node.kind][1]), QRectF(0, 0, 128, 128))
        self._paint_sparks(p, curves, now)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setOpacity(1.0)
        self._paint_forming(p, now)
        for b in order:
            self._paint_bubble(p, b, now, dpr)
        self._paint_names(p, order)
        if not self.bodies:
            p.setOpacity(1.0)
            p.setPen(QColor(theme.MUTED))
            p.setFont(theme.ui_font(13))
            p.drawText(QRectF(self.rect()).adjusted(24, 0, -24, 0), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                       "The next question draws its map here.")
        if self.behind:
            p.setOpacity(1.0)
            around, inside = QPainterPath(), QPainterPath()
            around.addRect(QRectF(self.rect()))
            inside.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
            p.fillPath(around - inside, QColor(self.behind))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(theme.HAIRLINE_SOFT), 1))
            p.drawPath(inside)
        p.end()
        self.frame_ms += (1000 * (time.perf_counter() - t0) - self.frame_ms) * 0.1

    def _paint_back(self, p: QPainter) -> None:
        """Night with a little light in the middle and a few far points, painted once."""
        dpr = self.devicePixelRatioF()
        size = QSize(max(1, round(self.width() * dpr)), max(1, round(self.height() * dpr)))
        if self._back is None or self._back.size() != size:
            image = QImage(size, QImage.Format.Format_RGB32)
            image.setDevicePixelRatio(dpr)
            q = QPainter(image)
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            w, h = self.width(), self.height()
            q.fillRect(0, 0, w, h, QColor("#070A0E"))
            g = QRadialGradient(QPointF(w * 0.5, h * 0.46), max(w, h) * 0.62)
            g.setColorAt(0.0, QColor(20, 32, 44, 255))
            g.setColorAt(0.5, QColor(11, 17, 24, 255))
            g.setColorAt(1.0, QColor(7, 10, 14, 255))
            q.fillRect(0, 0, w, h, g)
            q.setPen(Qt.PenStyle.NoPen)
            for i in range(int(w * h / 5200)):
                u, v, s = (i * 0.754877666) % 1.0, (i * 0.569840291) % 1.0, (i * 0.381966) % 1.0
                q.setBrush(QColor(170, 200, 220, int(10 + 26 * s)))
                q.drawEllipse(QPointF(u * w, v * h), 0.5 + 0.5 * s, 0.5 + 0.5 * s)
            q.end()
            self._back = plain(image)
        blit(p, QPointF(0, 0), self._back, dpr)

    def _paint_wire(self, p: QPainter, w: Wire, c: tuple, now: float) -> None:
        a, b = self.bodies[w.a], self.bodies[w.b]
        grown = _ease((now - w.born) / 0.42)
        if grown <= 0.01:
            return
        if grown < 1:                                     # it grows out of the first one
            x, y = self._on(c, grown)
            c = (c[0], c[1], c[0] + (c[2] - c[0]) * grown, c[1] + (c[3] - c[1]) * grown, x, y)
        path = QPainterPath(QPointF(c[0], c[1]))
        path.quadTo(c[2], c[3], c[4], c[5])
        heat, seen = w.heat, min(a.dim, b.dim) * min(1.0, (a.near + b.near) / 2)
        ca, cb = QColor(LOOK[a.node.kind][1]), QColor(LOOK[b.node.kind][1])
        base = 0.2 if w.kind == "like" else 0.3 if w.kind == "gave" else 0.42
        g = QColor(cb)
        g.setAlphaF(min(1.0, base + 0.5 * heat) * seen)
        if ca != cb:                                      # from the one's colour to the other's
            g = QLinearGradient(QPointF(c[0], c[1]), QPointF(c[4], c[5]))
            for at, color in ((0.0, ca), (1.0, cb)):
                color.setAlphaF(min(1.0, base + 0.5 * heat) * seen)
                g.setColorAt(at, color)
        wide = max(0.7, min(2.0, 1.15 * self.zoom)) * (1 + 0.5 * heat)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if heat > 0.05:                                   # a warm halo while a signal has just gone through
            soft = QColor(cb)
            soft.setAlphaF(0.13 * heat * seen)
            pen = QPen(soft, wide * 5)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawPath(path)
        pen = QPen(g, wide)
        if w.kind == "like":
            pen.setDashPattern([2.0, 3.2])
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawPath(path)

    def _paint_sparks(self, p: QPainter, curves: dict, now: float) -> None:
        for s in self.sparks:
            back = (s.a, s.b) not in curves
            c = curves.get((s.b, s.a)) if back else curves[(s.a, s.b)]
            if c is None:
                continue
            t = (now - s.start) / s.lasts
            if t < 0:
                continue
            art = self._art.spark(LOOK[self.bodies[s.b].node.kind][1])
            for k in range(7):                            # a head and its tail
                u = t - k * 0.045
                if not 0 <= u <= 1:
                    continue
                e = u * u * (3 - 2 * u)
                x, y = self._on(c, 1 - e if back else e)
                r = (8.5 - k * 0.9) * max(0.7, min(1.5, self.zoom))
                p.setOpacity((1 - k / 7) ** 1.4 * 0.95)
                p.drawPixmap(QRectF(x - r, y - r, 2 * r, 2 * r), art, QRectF(0, 0, 48, 48))

    def _paint_forming(self, p: QPainter, now: float) -> None:
        """Three small lights near the last thought: another one is being written."""
        if self._forming < 0.03 or self.mind is None:
            self._forming_at = None
            return
        source = self.bodies.get(self.mind._last) or self.bodies.get(self.mind.thinker)
        if source is None:
            return
        angle = source.seed * math.tau
        tx, ty = source.sx + math.cos(angle) * (source.sr + 30), source.sy - abs(math.sin(angle)) * 12 - source.sr - 18
        tx, ty = max(24.0, min(self.width() - 24.0, tx)), max(16.0, min(self.height() - 16.0, ty))
        x, y = self._forming_at or (tx, ty)
        x, y = x + (tx - x) * 0.08, y + (ty - y) * 0.08
        self._forming_at = (x, y)
        c = QColor(CYAN)
        for k in range(3):
            wave = 0.5 + 0.5 * math.sin(now * 5.4 - k * 0.95)
            c.setAlphaF((0.25 + 0.7 * wave) * self._forming)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawEllipse(QPointF(x + (k - 1) * 9, y - 2.4 * wave), 2.3 + 0.7 * wave, 2.3 + 0.7 * wave)

    def _paint_bubble(self, p: QPainter, b: Body, now: float, dpr: float) -> None:
        fog = max(0.35, min(1.0, 0.25 + b.near * 0.78)) if self.flat < 0.999 else 1.0
        p.setOpacity(b.dim * fog * min(1.0, 0.25 + b.size))
        size = max(8, int(math.ceil(2 * b.sr / 8)) * 8)
        art = self._art.bubble(b.node.kind, min(size, 176), dpr)
        side = 2 * b.sr * (min(size, 176) + 4) / min(size, 176)
        p.drawPixmap(QRectF(b.sx - side / 2, b.sy - side / 2, side, side), art, QRectF(art.rect()))
        color = QColor(LOOK[b.node.kind][1])
        if b.charge > 0.03:                               # it fires: the glass fills with light
            g = QRadialGradient(QPointF(b.sx, b.sy), b.sr)
            c = QColor(255, 255, 255)
            c.setAlphaF(0.34 * b.charge)
            g.setColorAt(0.0, c)
            c = QColor(color)
            c.setAlphaF(0.42 * b.charge)
            g.setColorAt(0.75, c)
            c.setAlphaF(0.2 * b.charge)
            g.setColorAt(1.0, c)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawEllipse(QPointF(b.sx, b.sy), b.sr, b.sr)
        u = (now - b.ripple) / 0.85 if b.ripple >= 0 else 1
        p.setBrush(Qt.BrushStyle.NoBrush)
        if 0 <= u < 1:                                    # and a wave leaves it
            c = QColor(color)
            c.setAlphaF(0.6 * (1 - u) ** 2)
            p.setPen(QPen(c, 1.4))
            r = b.sr * (1.02 + 0.95 * _ease(u))
            p.drawEllipse(QPointF(b.sx, b.sy), r, r)
        if b.work > 0.03:                                 # at work: a light runs round it
            c = QColor(color)
            c.setAlphaF(0.85 * b.work)
            pen = QPen(c, 1.7)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            r = b.sr + 4.5
            p.drawArc(QRectF(b.sx - r, b.sy - r, 2 * r, 2 * r), int(-now * 200 % 360 * 16), 74 * 16)
        if b.node.id == self.chosen:
            c = QColor(theme.FOCUS)
            c.setAlphaF(0.9)
            p.setPen(QPen(c, 1.6))
            p.drawEllipse(QPointF(b.sx, b.sy), b.sr + 3, b.sr + 3)

    def _paint_names(self, p: QPainter, order: list) -> None:
        for b in order:
            if b.named < 0.03:
                continue
            k = self._scale(b)
            size = 11 if k < 0.96 else 12 if k < 1.05 else 13 if k < 1.13 else 14
            pm = self._art.name(b.lines, b.node.kind in ("question", "answer", "model", "result"), size, self.devicePixelRatioF())
            grow = 12 * k / size                          # the letters are cut for a few sizes and drawn at any
            w, h = pm.width() / pm.devicePixelRatio() * grow, pm.height() / pm.devicePixelRatio() * grow
            p.setOpacity(b.named * b.dim)
            p.drawPixmap(QRectF(b.sx - w / 2, b.sy + b.sr + 2 + (1 - b.named) * 4, w, h), pm, QRectF(pm.rect()))

    # -- the hand -----------------------------------------------------------------------------------------------------------------------
    def at(self, pos: QPointF) -> Optional[Body]:
        best = None
        for b in self.bodies.values():
            if not b.into and math.hypot(pos.x() - b.sx, pos.y() - b.sy) <= b.sr + 4 and (best is None or b.near > best.near):
                best = b
        return best

    def mousePressEvent(self, e) -> None:  # noqa: N802
        b = self.at(e.position())
        self._moved = False
        if e.button() == Qt.MouseButton.LeftButton and b is not None:
            self._grab = ("node", b, e.position())
        elif e.button() == Qt.MouseButton.LeftButton and self.deep:
            self._grab = ("turn", None, e.position())
        else:
            self._grab = ("move", None, e.position())
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self.kick()
        e.accept()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        pos = e.position()
        if self._grab is None:
            b = self.at(pos)
            hover = b.node.id if b is not None else ""
            if hover != self.hover:
                self.hover = hover
                self.setCursor(Qt.CursorShape.PointingHandCursor if hover else Qt.CursorShape.OpenHandCursor)
                self.kick()
            return
        kind, body, last = self._grab
        dx, dy = pos.x() - last.x(), pos.y() - last.y()
        if not self._moved and abs(dx) + abs(dy) < 4:
            return
        self._moved = True
        if kind == "node" and body.node.id in self.bodies:
            k = self.zoom * body.near
            cy, sy, _cp, _sp = self._turn
            body.x += dx / k * cy
            body.z -= dx / k * sy * (1.0 - self.flat)
            body.y += dy / k
            body.vx = body.vy = body.vz = 0.0
        elif kind == "turn":
            self.yaw += dx * 0.0075
            self.pitch = max(-1.25, min(1.25, self.pitch - dy * 0.006))
            self.mine = True
        else:
            self.cx -= dx / self.zoom
            self.cy -= dy / self.zoom
            self.mine = True
        self._grab = (kind, body, pos)
        self.kick()

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        kind, body, _last = self._grab or ("", None, None)
        self._grab = None
        if kind == "node" and self._moved:
            self.stir()
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if not self._moved:
            if kind == "node" and body is not None:
                self.chosen = "" if self.chosen == body.node.id else body.node.id
                if self.chosen:
                    self.picked.emit(body.node.event)
            else:
                self.chosen = ""
        self.kick()
        e.accept()

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802
        b = self.at(e.position())
        if b is not None and b.node.url:
            self.opened.emit(b.node.url)
        elif b is None:
            self.fit()
        e.accept()

    def wheelEvent(self, e) -> None:  # noqa: N802
        z = max(ZOOM[0], min(ZOOM[1], self.zoom * math.exp(max(-240, min(240, e.angleDelta().y())) * 0.0013)))
        px, py = e.position().x() - self.width() / 2, e.position().y() - self.height() / 2
        self.cx += px / self.zoom - px / z
        self.cy += py / self.zoom - py / z
        self.zoom, self.mine = z, True
        self.kick()
        e.accept()

    def leaveEvent(self, e) -> None:  # noqa: N802
        if self.hover:
            self.hover = ""
            self.kick()
        super().leaveEvent(e)

    def event(self, e) -> bool:
        if e.type() == QEvent.Type.ToolTip:
            b = self.at(QPointF(e.pos()))
            if b is None:
                QToolTip.hideText()
            else:
                QToolTip.showText(e.globalPos(), as_text(self.told(b.node)), self)
            return True
        return super().event(e)

    @staticmethod
    def told(node: Node) -> str:
        """What a bubble is, for its tooltip and for a screen reader."""
        from html import escape

        text = node.detail if len(node.detail) <= 420 else node.detail[:419].rstrip() + "…"
        kind = LOOK[node.kind][3]
        head = kind if node.label == kind else f"{kind}: {node.label}"
        return f"<b>{escape(head)}</b>" + (f"<br>{escape(text)}".replace("\n", "<br>") if text and text != node.label else "")
