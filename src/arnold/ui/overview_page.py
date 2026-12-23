"""Overview: Arnold's subsystems as a living map around the CORE (the reasoning model).

Every node is a real part of Arnold, named after the brain region it plays, with its live state:

* Visual Cortex: the visual engine (charts, diagrams, 3D, globes, drawn locally);
* Auditory Cortex: speech (Whisper listens, Kokoro speaks);
* Motor Cortex: the browser (Playwright automation);
* Hippocampus: memory (the event log and reviewed memories in ``.Brain/arnold.db``);
* Brainstem Reflex: the fast decision model (Laya);
* Prefrontal Execution: web search and typed tools (a coder/agent model is on the roadmap);
* CORE: the reasoning model, with its measured speed and its hardware verdict (``models.fit``).

Nodes can be dragged; positions persist in ``overview.layout`` and "Reset layout" restores them.
Links are cubic Béziers from each node to the CORE's rim that follow the drag; small pulses travel
along links of running subsystems. Hover lights a node's border in its compatibility/state
colour; a click opens the inspector drawer. Nothing on this page is sample data: a subsystem that
is off or not installed says so.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..models import fit
from ..models.hub import format_params
from ..models.registry import display_name
from . import icons, motion, theme
from .animated import reduced_motion
from .chrome import IconButton
from .kit import Drawer, MeterBar, TierPill, card, section_title, stagger_in
from .model_drawer import Switch
from .widgets import button, label

STATE_COLORS = {"ok": "#34D399", "warn": "#FBBF24", "bad": "#F87171", "off": "#8A949E", "planned": "#8A949E"}
STATE_WORDS = {"ok": "Running", "warn": "Needs attention", "bad": "Failed", "off": "Off", "planned": "Planned"}
NODE_W, NODE_H = 236, 64
CORE_R = 74.0

DEFAULT_POS = {"visual": (0.19, 0.27), "auditory": (0.56, 0.13), "motor": (0.81, 0.40),
               "hippocampus": (0.16, 0.60), "brainstem": (0.30, 0.86), "prefrontal": (0.74, 0.82)}


@dataclass
class Node:
    id: str
    title: str
    engine: str
    status: str
    state: str                       # ok | warn | bad | off | planned
    icon: str
    color: str                       # hover / selection colour
    details: list = field(default_factory=list)
    target: Optional[dict] = None    # where it is configured
    pos: tuple = (0.5, 0.5)          # relative centre (0..1)


def core_info(services) -> dict:
    """The CORE: what reasons, how fast it was measured, and how it fits this PC."""
    cfg = services.config
    mode = cfg.get("reasoning.mode", "disabled")
    rt = services.runtime
    info = {"mode": mode, "title": "Reasoning off", "lines": ["Choose a model in Models"], "verdict": None,
            "key": "", "entry": None, "speed": None, "state": "off"}
    if mode == "local":
        entry = rt.model or (services.registry.get(cfg.get("reasoning.local.model_key", "")) or {})
        if entry:
            name = display_name(entry)
            params = format_params(entry.get("parameters"))
            speed = fit.measured(cfg.get("models.speed", []), entry.get("key", ""))
            bench = fit.measured(cfg.get("models.bench", []), entry.get("key", ""))
            tok = (speed or {}).get("tok_s") or (bench or {}).get("tok_s")
            state_word = {"ready": "Active", "loading": "Loading", "starting": "Starting",
                          "failed": "Failed"}.get(rt.state, "Not loaded")
            bits = [b for b in [params if params != "?" else "", state_word, f"{tok:.0f} tok/s" if tok else ""] if b]
            ctx = int(cfg.get("reasoning.local.ctx_size", 8192) or 8192)
            rec = {i.get("id") for i in services.recommender.items}
            info.update(title=name, lines=[" • ".join(bits)], key=entry.get("key", ""), entry=entry, speed=tok,
                        verdict=fit.model_compatibility(entry, services.hardware, ctx,
                                                        recommended=entry.get("repo_id") in rec),
                        state="ok" if rt.state == "ready" else "bad" if rt.state == "failed" else "warn")
        else:
            info.update(title="No local model", lines=["Pick one in Models"], state="warn")
    elif mode == "api":
        profile = cfg.active_api_profile()
        info.update(title=profile["name"] if profile else "API (no profile)",
                    lines=["Remote API model" if profile else "Add a profile in Settings"],
                    state="ok" if profile else "warn")
    return info


def subsystems(services) -> list[Node]:
    """The peripheral nodes, each with its real state."""
    cfg = services.config
    nodes: list[Node] = []
    vmode = cfg.get("visual.mode", "auto")
    nodes.append(Node("visual", "Visual Cortex", "Visual engine", "Ready" if vmode != "off" else "Off",
                      "ok" if vmode != "off" else "off", "image", "",
                      ["Charts, diagrams, 3D models, globes and simulations, drawn locally in the stage.",
                       "No image-generation model yet: that is on the roadmap."],
                      {"page": "settings", "section": "Voice & appearance", "setting": "visual",
                       "action": "Open settings"}))
    voice = services.voice
    vstate = {"ready": "ok", "starting": "warn", "failed": "bad", "off": "off"}.get(voice.state, "warn")
    wants = cfg.get("voice.output") or cfg.get("voice.input")
    if not wants and vstate != "bad":
        vstate = "off"
    nodes.append(Node("auditory", "Auditory Cortex", "Whisper small · Kokoro-82M", _short(voice.describe()), vstate,
                      "wave", "", ["Listens with Whisper (faster-whisper, small) and speaks with Kokoro-82M, in a "
                                   "local worker process on the CPU."],
                      {"page": "settings", "section": "Voice & appearance", "setting": "voice",
                       "action": "Fix in Settings"}))
    bstate = services.browser.session_state
    nodes.append(Node("motor", "Motor Cortex", "Browser · Playwright", bstate.replace("_", " ").capitalize(),
                      {"ready": "ok", "running": "ok", "off": "off", "failed": "bad"}.get(bstate, "warn"),
                      "browser", "", ["Reads and acts on web pages in a separate automation profile, only for "
                                      "tasks you authorize."], {"page": "browser", "action": "Open Browser"}))
    try:
        st = services.memory.stats()
        mem = f"{st['accepted_memories']} memories · {st['events']} events"
        mstate = "ok"
    except Exception:  # noqa: BLE001 - a closed or unreadable store is shown, not raised
        mem, mstate = "Memory store unavailable", "bad"
    nodes.append(Node("hippocampus", "Hippocampus", "Memory · SQLite", mem, mstate, "memory", "",
                      ["Append-only event log and reviewed memories in .Brain/arnold.db.",
                       "Recall of past conversations in a new chat is roadmap step 2."],
                      {"page": "memory", "action": "Open Memory"}))
    dstate = services.decision.state or "stopped"
    nodes.append(Node("brainstem", "Brainstem Reflex", "Decision model · Laya", dstate.replace("_", " ").capitalize(),
                      {"ready": "ok", "failed": "bad", "not_installed": "off", "stopped": "off"}.get(dstate, "warn"),
                      "chip", "", ["A small fast model that routes browser steps before the reasoning model is "
                                   "asked (System 1)."],
                      {"page": "settings", "section": "Decision model", "setting": "decision", "action": "Configure"}))
    smode = cfg.get("search.mode", "off")
    nodes.append(Node("prefrontal", "Prefrontal Execution", "Web search · typed tools",
                      {"off": "Search off", "ask": "Search on request", "auto": "Search automatic"}.get(smode, smode),
                      "ok" if smode != "off" else "off", "code", "",
                      ["Typed, validated actions only: model-generated code is never executed.",
                       "A dedicated coder/agent model is planned."],
                      {"page": "settings", "section": "Web search", "setting": "search", "action": "Configure"}))
    for n in nodes:
        n.color = STATE_COLORS[n.state]
        n.pos = DEFAULT_POS[n.id]
    return nodes


def _short(text: str, n: int = 38) -> str:
    text = text.split(" (")[0]
    return text if len(text) <= n else text[: n - 1] + "…"


# -- the canvas -------------------------------------------------------------------------------------------
class TopologyCanvas(QWidget):
    node_clicked = Signal(str)          # node id ("core" for the hub)
    layout_changed = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumSize(520, 420)
        self.nodes: list[Node] = []
        self.core: dict = {"title": "", "lines": [], "verdict": None, "state": "off"}
        self.hover: Optional[str] = None
        self.selected: Optional[str] = None
        self._drag: Optional[tuple] = None        # (node id, offset, press point, moved)
        self._grid: Optional[QPixmap] = None
        self._t0 = motion.clock()
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

    # geometry
    def center(self) -> QPointF:
        return QPointF(self.width() / 2, self.height() / 2)

    def node_rect(self, n: Node) -> QRectF:
        x = n.pos[0] * self.width()
        y = n.pos[1] * self.height()
        return QRectF(x - NODE_W / 2, y - NODE_H / 2, NODE_W, NODE_H)

    def core_rect(self) -> QRectF:
        c = self.center()
        return QRectF(c.x() - CORE_R, c.y() - CORE_R, 2 * CORE_R, 2 * CORE_R)

    def hit(self, pos: QPointF) -> Optional[str]:
        for n in reversed(self.nodes):
            if self.node_rect(n).contains(pos):
                return n.id
        c = self.center()
        if math.hypot(pos.x() - c.x(), pos.y() - c.y()) <= CORE_R:
            return "core"
        return None

    def link_path(self, n: Node) -> QPainterPath:
        """Cubic Bézier from the node's facing edge to the CORE's rim; control points follow the drag."""
        r = self.node_rect(n)
        c = self.center()
        dx, dy = c.x() - r.center().x(), c.y() - r.center().y()
        if abs(dy) > abs(dx) * 1.35:                      # mostly above/below: leave from top/bottom
            a = QPointF(r.center().x(), r.bottom() if dy > 0 else r.top())
            out = QPointF(0, 1 if dy > 0 else -1)
        else:
            a = QPointF(r.right() if dx > 0 else r.left(), r.center().y())
            out = QPointF(1 if dx > 0 else -1, 0)
        vx, vy = a.x() - c.x(), a.y() - c.y()
        d = math.hypot(vx, vy) or 1.0
        rim = QPointF(c.x() + vx / d * (CORE_R + 6), c.y() + vy / d * (CORE_R + 6))
        k = max(30.0, d * 0.38)
        c1 = QPointF(a.x() + out.x() * k, a.y() + out.y() * k)
        c2 = QPointF(rim.x() + vx / d * k * 0.7, rim.y() + vy / d * k * 0.7)
        path = QPainterPath(a)
        path.cubicTo(c1, c2, rim)
        return path

    # life
    def set_data(self, nodes: list[Node], core: dict, layout: list) -> None:
        saved = {d.get("id"): (d.get("x"), d.get("y")) for d in layout or [] if isinstance(d, dict)}
        for n in nodes:
            x, y = saved.get(n.id, (None, None))
            if isinstance(x, (int, float)) and isinstance(y, (int, float)):
                n.pos = (min(0.95, max(0.05, float(x))), min(0.95, max(0.05, float(y))))
        self.nodes, self.core = nodes, core
        self.update()

    def positions(self) -> list[dict]:
        return [{"id": n.id, "x": round(n.pos[0], 4), "y": round(n.pos[1], 4)} for n in self.nodes
                if n.pos != DEFAULT_POS.get(n.id)]

    def _tick(self) -> None:
        if not self.window().isMinimized():          # pulses and breathing only while someone can see them
            self.update()

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        if not reduced_motion():
            self._timer.start()

    def hideEvent(self, e) -> None:  # noqa: N802
        super().hideEvent(e)
        self._timer.stop()

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._grid = None

    # input
    def mousePressEvent(self, e) -> None:  # noqa: N802
        hit = self.hit(e.position())
        if hit and hit != "core":
            n = next(x for x in self.nodes if x.id == hit)
            r = self.node_rect(n)
            self._drag = (hit, e.position() - r.center(), e.position(), False)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        elif hit == "core":
            self._drag = ("core", QPointF(), e.position(), False)

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        pos = e.position()
        if self._drag and self._drag[0] != "core":
            nid, off, start, moved = self._drag
            if moved or (pos - start).manhattanLength() > 4:
                n = next(x for x in self.nodes if x.id == nid)
                cx = (pos.x() - off.x()) / max(1, self.width())
                cy = (pos.y() - off.y()) / max(1, self.height())
                mx, my = NODE_W / 2 / max(1, self.width()), NODE_H / 2 / max(1, self.height())
                n.pos = (min(1 - mx, max(mx, cx)), min(1 - my, max(my, cy)))
                self._drag = (nid, off, start, True)
                self.update()
            return
        hit = self.hit(pos)
        if hit != self.hover:
            self.hover = hit
            self.setCursor(Qt.CursorShape.OpenHandCursor if hit and hit != "core" else
                           Qt.CursorShape.PointingHandCursor if hit else Qt.CursorShape.ArrowCursor)
            self.update()

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        drag, self._drag = self._drag, None
        if drag is None:
            return
        nid, _off, _start, moved = drag
        self.setCursor(Qt.CursorShape.OpenHandCursor if self.hit(e.position()) not in (None, "core")
                       else Qt.CursorShape.ArrowCursor)
        if moved:
            self.layout_changed.emit()
        else:
            self.selected = nid
            self.node_clicked.emit(nid)
            self.update()

    def leaveEvent(self, e) -> None:  # noqa: N802
        self.hover = None
        self.update()

    # painting
    def _paint_grid(self) -> QPixmap:
        dpr = self.devicePixelRatioF()
        pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(QColor(theme.CANVAS))
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self.center()
        diag = math.hypot(self.width(), self.height()) / 2
        p.setPen(Qt.PenStyle.NoPen)
        step = 24
        for gx in range(step // 2, self.width(), step):
            for gy in range(step // 2, self.height(), step):
                d = math.hypot(gx - c.x(), gy - c.y()) / diag
                a = 0.16 * motion.smoothstep(0.18, 0.55, d) * (1 - motion.smoothstep(0.80, 1.0, d))
                if a > 0.01:
                    p.setBrush(QColor(255, 255, 255, int(255 * a)))
                    p.drawEllipse(QPointF(gx, gy), 0.75, 0.75)
        g = QRadialGradient(c, diag * 0.6)              # a soft light behind the core; the edges stay canvas
        g.setColorAt(0.0, QColor(12, 19, 27, 150))
        g.setColorAt(1.0, QColor(6, 8, 11, 0))
        p.fillRect(QRectF(0, 0, self.width(), self.height()), g)
        p.end()
        return pm

    def paintEvent(self, _e) -> None:  # noqa: N802
        if self._grid is None or self._grid.size() != self.size() * self.devicePixelRatioF():
            self._grid = self._paint_grid()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.drawPixmap(0, 0, self._grid)
        now = motion.clock() - self._t0
        for n in self.nodes:
            self._paint_link(p, n, now)
        self._paint_core(p, now)
        for n in self.nodes:
            self._paint_node(p, n)

    def _paint_link(self, p: QPainter, n: Node, now: float) -> None:
        path = self.link_path(n)
        live = n.state == "ok"
        hot = n.id in (self.hover, self.selected)
        col = QColor(n.color if hot else "#7FB8D8")
        col.setAlphaF(0.75 if hot else 0.42 if live else 0.18)
        pen = QPen(col, 1.6 if hot else 1.2)
        if n.state in ("off", "planned"):
            pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        for end in (path.pointAtPercent(0.0), path.pointAtPercent(1.0)):        # terminal anchors
            glow = QColor(col)
            glow.setAlphaF(0.18)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawEllipse(end, 6, 6)
            dot = QColor(col)
            dot.setAlphaF(min(1.0, col.alphaF() + 0.35))
            p.setBrush(dot)
            p.drawEllipse(end, 2.6, 2.6)
        if live and not reduced_motion():                                     # data pulses toward the core
            seed = (sum(map(ord, n.id)) % 97) / 97.0
            for k in (0.0, 0.5):
                t = (now * 0.28 + seed + k) % 1.0
                pt = path.pointAtPercent(t)
                a = math.sin(math.pi * t)
                pulse = QColor("#9BDFFF")
                pulse.setAlphaF(0.55 * a)
                p.setBrush(pulse)
                p.drawEllipse(pt, 2.2, 2.2)

    def _paint_core(self, p: QPainter, now: float) -> None:
        c = self.center()
        breathe = 0.0 if reduced_motion() else math.sin(now * 1.3)
        state_col = QColor(STATE_COLORS.get(self.core.get("state", "off"), theme.MUTED))
        hot = self.hover == "core" or self.selected == "core"
        g = QRadialGradient(c, CORE_R * 1.9)
        g.setColorAt(0.0, QColor(56, 189, 248, 70 if hot else 46))
        g.setColorAt(1.0, QColor(56, 189, 248, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(c, CORE_R * 1.9, CORE_R * 1.9)
        for i, (extra, alpha) in enumerate(((22, 0.10), (12, 0.20), (0, 0.85))):
            r = CORE_R + extra + (breathe * (3 - i) * 1.2 if extra else 0)
            ring = QColor("#38BDF8")
            ring.setAlphaF(alpha)
            pen = QPen(ring, 1.0 if extra else 2.2)
            if extra == 22:
                pen.setStyle(Qt.PenStyle.DotLine)
            p.setPen(pen)
            p.setBrush(QColor("#0A1018") if not extra else Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, r, r)
        p.setPen(QColor(theme.TEXT))
        font = theme.ui_font(19, QFont.Weight.Bold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 4.0)
        p.setFont(font)
        p.drawText(QRectF(c.x() - CORE_R, c.y() - 34, 2 * CORE_R, 26), Qt.AlignmentFlag.AlignCenter, "CORE")
        p.setFont(theme.ui_font(11))
        p.setPen(QColor(theme.TEXT_2))
        title = self.core.get("title", "")
        fm = p.fontMetrics()
        p.drawText(QRectF(c.x() - CORE_R + 8, c.y() - 4, 2 * CORE_R - 16, 16), Qt.AlignmentFlag.AlignCenter,
                   fm.elidedText(title, Qt.TextElideMode.ElideMiddle, int(2 * CORE_R - 20)))
        p.setPen(QColor(theme.MUTED))
        for i, line in enumerate(self.core.get("lines", [])[:2]):
            p.drawText(QRectF(c.x() - CORE_R + 8, c.y() + 13 + 15 * i, 2 * CORE_R - 16, 16),
                       Qt.AlignmentFlag.AlignCenter, fm.elidedText(line, Qt.TextElideMode.ElideRight,
                                                                   int(2 * CORE_R - 20)))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(state_col)
        p.drawEllipse(QPointF(c.x(), c.y() + CORE_R - 12), 3, 3)

    def _paint_node(self, p: QPainter, n: Node) -> None:
        r = self.node_rect(n)
        hot = n.id == self.hover or (self._drag is not None and self._drag[0] == n.id)
        chosen = n.id == self.selected
        col = QColor(n.color)
        if hot or chosen:                                   # soft outer glow in the verdict colour
            for i, a in enumerate((0.10, 0.06, 0.03)):
                glow = QColor(col)
                glow.setAlphaF(a)
                p.setPen(QPen(glow, 2 + 3 * i))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r.adjusted(-2 - 2 * i, -2 - 2 * i, 2 + 2 * i, 2 + 2 * i), 14 + 2 * i, 14 + 2 * i)
        fill = QColor(17, 22, 32, 235)
        edge = QColor(col) if (hot or chosen) else QColor(255, 255, 255, 22)
        pen = QPen(edge, 1.5 if (hot or chosen) else 1.0)
        if n.state == "planned":
            pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(fill)
        p.drawRoundedRect(r, 12, 12)
        icons.paint(p, "grip", QRectF(r.left() + 4, r.center().y() - 9, 18, 18), QColor(theme.FAINT), 1.2, fill=True)
        box = QRectF(r.left() + 24, r.center().y() - 17, 34, 34)
        p.setPen(QPen(QColor(255, 255, 255, 26), 1))
        p.setBrush(QColor(theme.RAISED))
        p.drawRoundedRect(box, 9, 9)
        icons.paint(p, n.icon, box.adjusted(8, 8, -8, -8), QColor(theme.TEXT_2), 1.4)
        p.setPen(QColor(theme.TEXT))
        p.setFont(theme.ui_font(14, QFont.Weight.Medium))
        tx = box.right() + 12
        p.drawText(QRectF(tx, r.top() + 11, r.right() - tx - 22, 20), Qt.AlignmentFlag.AlignVCenter, n.title)
        p.setFont(theme.ui_font(11))
        p.setPen(QColor(theme.MUTED))
        sub = p.fontMetrics().elidedText(f"{n.engine} • {n.status}", Qt.TextElideMode.ElideRight,
                                         int(r.right() - tx - 14))
        p.drawText(QRectF(tx, r.top() + 33, r.right() - tx - 10, 18), Qt.AlignmentFlag.AlignVCenter, sub)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(STATE_COLORS[n.state]))
        p.drawEllipse(QPointF(r.right() - 14, r.top() + 21), 3.2, 3.2)


# -- the page -----------------------------------------------------------------------------------------------
class OverviewPage(QWidget):
    navigate = Signal(dict)             # a notice-style target: {"page", "section"?, "setting"?}
    open_model = Signal(str)            # a library model key: Models → details drawer

    def __init__(self, services) -> None:
        super().__init__()
        self.setObjectName("page")
        self.s = services
        box = QVBoxLayout(self)
        box.setContentsMargins(32, 24, 32, 24)
        box.setSpacing(16)
        head = QHBoxLayout()
        head.setSpacing(16)
        texts = QVBoxLayout()
        texts.setSpacing(4)
        title = QLabel("Overview")
        title.setProperty("role", "title")
        texts.addWidget(title)
        texts.addWidget(label("Arnold's subsystems around the reasoning core, live. Drag a region to arrange the "
                              "map; click it for details.", "faint"))
        head.addLayout(texts, 1)
        self.btn_reset = IconButton("reset", "Reset layout", size=QSize(34, 34))
        self.btn_reset.clicked.connect(self.reset_layout)
        head.addWidget(self.btn_reset, 0, Qt.AlignmentFlag.AlignTop)
        box.addLayout(head)
        self.canvas = TopologyCanvas()
        box.addWidget(self.canvas, 1)
        self.canvas.layout_changed.connect(self._save_layout)
        self.canvas.node_clicked.connect(self.inspect)
        self.inspector = Drawer(self, width=390, backdrop=False)
        self.inspector.closed.connect(self._deselect)
        self._current: Optional[str] = None
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(120)
        self._refresh_timer.timeout.connect(self.refresh)
        s = services
        for sig in (s.runtime.state_changed, s.voice.state_changed, s.browser.session_changed,
                    s.decision.state_changed):
            sig.connect(lambda _x: self._refresh_timer.start())
        s.registry.changed.connect(self._refresh_timer.start)
        s.hardware_changed.connect(self._refresh_timer.start)
        s.config.subscribe(lambda key: self._refresh_timer.start()
                           if key.split(".")[0] in ("reasoning", "voice", "search", "visual", "models") else None)
        self.refresh()

    def refresh(self) -> None:
        nodes = subsystems(self.s)
        core = core_info(self.s)
        self.canvas.set_data(nodes, core, self.s.config.get("overview.layout", []))
        if self.inspector.is_open and self._current:
            self.inspect(self._current, animate=False)

    def reset_layout(self) -> None:
        self.s.config.set("overview.layout", [])
        self.refresh()

    def _save_layout(self) -> None:
        self.s.config.set("overview.layout", self.canvas.positions())

    def _deselect(self) -> None:
        self._current = None
        self.canvas.selected = None
        self.canvas.update()

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self.inspector.relayout()

    # -- inspector ------------------------------------------------------------------------------------------
    def inspect(self, node_id: str, animate: bool = True) -> None:
        self._current = node_id
        self.canvas.selected = node_id
        d = self.inspector
        d.body.clear()
        while d.footer.count():
            item = d.footer.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        if node_id == "core":
            self._inspect_core(animate)
        else:
            node = next((n for n in self.canvas.nodes if n.id == node_id), None)
            if node is None:
                return
            self._inspect_node(node)
        if animate:
            stagger_in([d.body.box.itemAt(i).widget() for i in range(d.body.box.count())
                        if d.body.box.itemAt(i).widget() is not None])
        d.open_drawer()

    def _inspect_node(self, n: Node) -> None:
        d = self.inspector
        title = QLabel(n.title)
        title.setStyleSheet(f"color: {theme.TEXT}; font-size: 20px; font-weight: 500;")
        d.set_title(title, label(n.engine, "faint"), _pill_row(TierPill(STATE_WORDS[n.state] + f" • {n.status}",
                                                                          STATE_COLORS[n.state])))
        box = card(20, 10)
        box.layout().addWidget(section_title("What it does"))
        for line in n.details:
            box.layout().addWidget(label(line, "muted"))
        d.body.add(box)
        if n.target:
            act = n.target.get("action") or "Open"
            d.footer.addWidget(button(f"{act} →", "primary", lambda t=dict(n.target): self.navigate.emit(t)))
        d.footer.addStretch(1)

    def _inspect_core(self, animate: bool) -> None:
        d = self.inspector
        core = core_info(self.s)
        title = QLabel("Core")
        title.setStyleSheet(f"color: {theme.TEXT}; font-size: 20px; font-weight: 500;")
        entry = core.get("entry")
        sub = core["title"] + (f" • {format_params(entry.get('parameters'))} • {entry.get('quant') or ''}"
                               if entry else "")
        widgets = [title, label(sub.strip(" •"), "faint")]
        v = core.get("verdict")
        if v:
            widgets.append(_pill_row(TierPill(f"Hardware: {v['label']}", v["color"])))
        d.set_title(*widgets)
        if v and v.get("need_gb") is not None:
            box = card(20, 12)
            box.layout().addWidget(section_title("Resource Profile"))
            total = v["vram_total_gb"]
            vram = MeterBar("VRAM allocation")
            vram.set(v["vram_gb"] / total if total else 0,
                     f"{v['vram_gb']:.1f} GB / {total:.0f} GB" + (f" ({v['vram_gb'] / total * 100:.0f}%)" if total
                                                                  else ""), "#38BDF8", animate)
            box.layout().addWidget(vram)
            spill = MeterBar("System RAM spillover")
            spill.set(v["ram_gb"] / (v["ram_total_gb"] or 1), f"{v['ram_gb']:.1f} GB",
                      "#FBBF24" if v["ram_gb"] else theme.FAINT, animate)
            box.layout().addWidget(spill)
            if v["ram_gb"]:
                box.layout().addWidget(label("Slower execution: part of the model runs from system RAM.", "faint"))
            d.body.add(box)
        perf = card(20, 10)
        perf.layout().addWidget(section_title("Performance Metrics"))
        bench = fit.measured(self.s.config.get("models.bench", []), core.get("key", "")) if core.get("key") else None
        speed = core.get("speed")
        if speed is None and entry:
            est = fit.estimate_speed(entry, self.s.hardware)
            speed_text = f"≈{est:.0f} tok/s (estimate)" if est else "not measured yet"
        else:
            speed_text = f"{speed:.0f} tok/s (measured)" if speed else "—"
        rows = [("Speed", speed_text),
                ("Smartness score", f"{bench['score']}/100 (quick check)" if bench else "not checked yet"),
                ("Memory footprint", f"≈{v['need_gb']:.1f} GB total" if v and v.get("need_gb") else "—")]
        for name, value in rows:
            line = QHBoxLayout()
            line.addWidget(label(name, "muted", wrap=False))
            line.addStretch(1)
            val = label(value, None, wrap=False)
            line.addWidget(val)
            holder = QWidget()
            holder.setLayout(line)
            perf.layout().addWidget(holder)
        d.body.add(perf)
        if entry and entry.get("key"):
            pair = fit.abliterated_pair(entry, self.s.registry.entries())
            ab = card(20, 10)
            top = QHBoxLayout()
            texts = QVBoxLayout()
            texts.addWidget(section_title("Abliterated Alternative"))
            texts.addWidget(label(f"Installed: {display_name(pair)}. Switching reloads the core." if pair else
                                  "No abliterated variant of this model is installed.", "faint"))
            top.addLayout(texts, 1)
            sw = Switch()
            sw.setChecked(fit.is_abliterated(entry))
            sw.setEnabled(pair is not None)
            sw.setToolTip("Enable Abliterated Mode: load the refusal-free variant of this model")
            sw.toggled.connect(lambda _on, p=pair: p is not None and self.s.load_local_model(p["key"]))
            top.addWidget(sw, 0, Qt.AlignmentFlag.AlignTop)
            ab.layout().addLayout(top)
            d.body.add(ab)
            d.footer.addWidget(button("More info →", "link", lambda k=entry["key"]: self.open_model.emit(k)))
        d.footer.addStretch(1)
        d.footer.addWidget(button("View Model in Models Tab", None,
                                  lambda: self.navigate.emit({"page": "models"})))


def _pill_row(*widgets: QWidget) -> QWidget:
    holder = QWidget()
    lay = QHBoxLayout(holder)
    lay.setContentsMargins(0, 6, 0, 0)
    lay.setSpacing(10)
    for w in widgets:
        lay.addWidget(w)
    lay.addStretch(1)
    return holder
