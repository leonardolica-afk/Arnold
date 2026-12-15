"""Diagrams on the stage: a validated mind-map spec, a measured layout and its painting.

Only this structured content is rendered (no HTML, no code, no remote images):

    {"title": str, "root": str, "branches": [{"label": str, "leaves": [str, ...]}, ...]}

Layout uses real font metrics: the root pill sits in the middle, branches alternate right/left
in two columns, leaves fan outwards with gentle cubic curves. The view keeps a fit mode
(refits on resize) until the user zooms or pans; double-click fits again.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QRadialGradient

from . import theme
from .motion import clamp, smoothstep

MAX_BRANCHES, MAX_LEAVES, MAX_TEXT = 8, 8, 48


class DiagramError(ValueError):
    pass


@dataclass
class Diagram:
    title: str
    root: str
    branches: list = field(default_factory=list)   # [(label, [leaves])]
    revision: int = 0
    message_id: str = ""


def parse(spec: dict) -> Diagram:
    """Validate a model-provided spec (untrusted input) into a Diagram, or raise DiagramError."""
    if not isinstance(spec, dict):
        raise DiagramError("A diagram must be a JSON object.")

    def text(value, name: str, required: bool = True) -> str:
        if value is None and not required:
            return ""
        if not isinstance(value, str) or not value.strip():
            raise DiagramError(f"The diagram's {name} must be text.")
        value = " ".join(value.split())
        return value[:MAX_TEXT - 1] + "…" if len(value) > MAX_TEXT else value

    title = text(spec.get("title") or spec.get("root"), "title")
    root = text(spec.get("root") or title, "root")
    raw = spec.get("branches")
    if not isinstance(raw, list) or not raw:
        raise DiagramError("The diagram has no branches.")
    branches = []
    for item in raw[:MAX_BRANCHES]:
        if isinstance(item, str):
            branches.append((text(item, "branch label"), []))
            continue
        if not isinstance(item, dict):
            raise DiagramError("Each branch must be an object with a label.")
        leaves = item.get("leaves") or []
        if not isinstance(leaves, list):
            raise DiagramError("Leaves must be a list of short texts.")
        branches.append((text(item.get("label"), "branch label"),
                         [text(leaf, "leaf") for leaf in leaves[:MAX_LEAVES] if isinstance(leaf, str) and leaf.strip()]))
    return Diagram(title=title, root=root, branches=branches)


def project_map() -> Diagram:
    """Development fixture (ARNOLD_UI.md section 10): Arnold's real components. Never shown in
    normal sessions; only with ``--ui-demo`` or in tests."""
    return Diagram("Project map", "Arnold", [
        ("Voice", ["Whisper · listen", "Kokoro · speak", "Microphone", "Speaker", "Levels"]),
        ("Memory", ["Event log", "Search", "Identity", "Conversations", "Tasks"]),
        ("Models", ["Library", "Downloads", "llama.cpp", "API profiles", "Discovery"]),
        ("Browser", ["Policy", "Laya · System 1", "Reasoner · System 2", "Approvals", "Isolated profile"]),
    ])


@dataclass
class Node:
    text: str
    rect: QRectF
    level: int              # 0 root, 1 branch, 2 leaf
    side: int = 0           # -1 left, +1 right
    anchor: QPointF = field(default_factory=QPointF)   # leaf dot position
    order: int = 0


@dataclass
class Layout:
    nodes: list
    edges: list             # [(QPainterPath, level, order)]
    bounds: QRectF


def node_font(level: int) -> QFont:
    return theme.ui_font(18 if level == 0 else 15 if level == 1 else 12)


def build_layout(d: Diagram, width: float = 960.0, height: float = 620.0) -> Layout:
    """Layout in a nominal space; the view scales it to the stage (labels measured)."""
    cx, cy = width / 2, height / 2
    nodes: list[Node] = []
    edges: list = []
    fm0, fm1, fm2 = (QFontMetricsF(node_font(i)) for i in range(3))
    rw = fm0.horizontalAdvance(d.root) + 44
    root = Node(d.root, QRectF(cx - rw / 2, cy - 22, rw, 44), 0)
    nodes.append(root)
    right = [b for i, b in enumerate(d.branches) if i % 2 == 0]
    left = [b for i, b in enumerate(d.branches) if i % 2 == 1]
    bx = width * 0.235
    order = 1
    for side, group in ((1, right), (-1, left)):
        k = len(group)
        if not k:
            continue
        span = height * (0.62 if k > 1 else 0.0)
        for j, (label, leaves) in enumerate(group):
            y = cy + (span * (j / (k - 1) - 0.5) if k > 1 else 0.0)
            w = fm1.horizontalAdvance(label) + 40
            x = cx + side * bx
            rect = QRectF(x - w / 2, y - 18, w, 36)
            branch = Node(label, rect, 1, side, order=order)
            nodes.append(branch)
            start = QPointF(root.rect.right() if side > 0 else root.rect.left(), cy)
            end = QPointF(rect.left() if side > 0 else rect.right(), y)
            path = QPainterPath(start)
            mid = (end.x() - start.x()) * 0.55
            path.cubicTo(QPointF(start.x() + mid, start.y()), QPointF(end.x() - mid, end.y()), end)
            edges.append((path, 1, order))
            m = len(leaves)
            ly = min(50.0, (height * 0.30) / max(1, m - 1)) if m > 1 else 0.0
            lx = width * 0.135
            for i, leaf in enumerate(leaves):
                dot = QPointF(x + side * (w / 2 + lx), y + (i - (m - 1) / 2) * ly)
                lw = fm2.horizontalAdvance(leaf)
                tx = dot.x() + 10 if side > 0 else dot.x() - 10 - lw
                leaf_rect = QRectF(tx, dot.y() - 9, lw, 18)
                nodes.append(Node(leaf, leaf_rect, 2, side, dot, order=order))
                s = QPointF(rect.right() if side > 0 else rect.left(), y)
                p = QPainterPath(s)
                c = (dot.x() - s.x()) * 0.5
                p.cubicTo(QPointF(s.x() + c, s.y()), QPointF(dot.x() - c, dot.y()), dot)
                edges.append((p, 2, order))
            order += 1
    bounds = QRectF()
    for n in nodes:
        bounds = bounds.united(n.rect)
        if n.level == 2:
            bounds = bounds.united(QRectF(n.anchor.x() - 6, n.anchor.y() - 6, 12, 12))
    return Layout(nodes, edges, bounds.adjusted(-16, -16, 16, 16))


class GraphicView:
    """Fit/zoom/pan state and painting of one diagram inside a target rectangle."""

    def __init__(self, diagram: Diagram) -> None:
        self.diagram = diagram
        self.layout = build_layout(diagram)
        self.fit_mode = True
        self.scale = 1.0
        self.offset = QPointF(0, 0)          # content point at the centre of the target
        self.target = QRectF()

    def fit(self, target: QRectF) -> None:
        self.target = QRectF(target)
        b = self.layout.bounds
        if b.isEmpty() or target.isEmpty():
            return
        self.scale = clamp(min(target.width() / b.width(), target.height() / b.height()), 0.35, 1.25)
        self.offset = b.center()
        self.fit_mode = True

    def resize(self, target: QRectF) -> None:
        if self.fit_mode or self.target.isEmpty():
            self.fit(target)
        else:
            self.target = QRectF(target)

    def zoom(self, factor: float, at: QPointF) -> None:
        before = self.to_content(at)
        self.scale = clamp(self.scale * factor, 0.25, 3.0)
        after = self.to_content(at)
        self.offset += before - after
        self.fit_mode = False

    def pan(self, delta: QPointF) -> None:
        self.offset -= QPointF(delta.x() / self.scale, delta.y() / self.scale)
        self.fit_mode = False

    def to_content(self, p: QPointF) -> QPointF:
        c = self.target.center()
        return QPointF((p.x() - c.x()) / self.scale + self.offset.x(), (p.y() - c.y()) / self.scale + self.offset.y())

    def paint(self, p: QPainter, alpha: float, offset_y: float, reveal: float) -> None:
        if alpha <= 0.002:
            return
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setClipRect(self.target)
        c = self.target.center()
        p.translate(c.x(), c.y() + offset_y)
        p.scale(self.scale, self.scale)
        p.translate(-self.offset.x(), -self.offset.y())
        groups = max(1, max((n.order for n in self.layout.nodes), default=0))

        def group_alpha(order: int) -> float:
            delay = 0.0 if order == 0 else 0.25 * (order - 1) / max(1, groups - 1)
            return alpha * smoothstep(delay, delay + 0.75, reveal)

        root = self.layout.nodes[0]
        glow = QRadialGradient(root.rect.center(), 150)
        glow.setColorAt(0.0, QColor(28, 56, 76, int(110 * alpha)))
        glow.setColorAt(1.0, QColor(28, 56, 76, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(root.rect.center(), 150, 150)
        for path, level, order in self.layout.edges:
            a = group_alpha(order)
            pen = QPen(QColor(139, 170, 199, int((150 if level == 1 else 110) * a)))
            pen.setWidthF(1.15 / max(0.5, self.scale) if level == 1 else 1.0 / max(0.5, self.scale))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
        for node in self.layout.nodes:
            a = group_alpha(node.order)
            if a <= 0.002:
                continue
            if node.level == 2:
                g = QRadialGradient(node.anchor, 7)
                g.setColorAt(0.0, QColor(190, 230, 255, int(150 * a)))
                g.setColorAt(1.0, QColor(190, 230, 255, 0))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(g)
                p.drawEllipse(node.anchor, 7, 7)
                p.setBrush(QColor(226, 244, 255, int(255 * a)))
                p.drawEllipse(node.anchor, 2.3, 2.3)
                p.setFont(node_font(2))
                p.setPen(QColor(175, 185, 195, int(220 * a)))
                p.drawText(node.rect, Qt.AlignmentFlag.AlignVCenter |
                           (Qt.AlignmentFlag.AlignLeft if node.side > 0 else Qt.AlignmentFlag.AlignRight), node.text)
                continue
            radius = node.rect.height() / 2
            p.setPen(QPen(QColor(139, 170, 199, int((200 if node.level == 0 else 150) * a)), 1.0))
            p.setBrush(QColor(12, 17, 23, int(235 * a)))
            p.drawRoundedRect(node.rect, radius, radius)
            p.setFont(node_font(node.level))
            p.setPen(QColor(241, 244, 247, int(255 * a)))
            p.drawText(node.rect, Qt.AlignmentFlag.AlignCenter, node.text)
        p.restore()


def title_font() -> QFont:
    return theme.ui_font(22)


def describe(d: Optional[Diagram]) -> str:
    """Accessible description of a diagram."""
    if d is None:
        return ""
    parts = [f"{label}: {', '.join(leaves)}" if leaves else label for label, leaves in d.branches]
    return f"Diagram '{d.title}', centred on {d.root}. " + "; ".join(parts)
