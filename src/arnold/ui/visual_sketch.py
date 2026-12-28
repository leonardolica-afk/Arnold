"""Miniatures of visuals: a few strokes drawn from the visual's own data.

The cards under a reply show what they open: the bars of *this* chart, the days of *this* calendar, the shape of
*this* simulation. ``paint(painter, rect, spec)`` draws one; ``name(spec, lang)`` says what kind of visual it is.
Pure painting from validated data, no page and no model involved. Whatever cannot be sketched falls back to a plain
glyph, never to an error.
"""
from __future__ import annotations

import logging
import math
from typing import Callable, Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF

from ..visual import charts
from . import icons, theme

log = logging.getLogger(__name__)

# the page's categorical colours, in their fixed order (web/core.js, AV.PALETTE)
PALETTE = ("#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263")
LINE, FAINT, INK = "#8fd0ff", "#33404c", "#afb9c3"

_PLOTS = {"bar": "Bar chart~Gráfico de barras", "bar_horizontal": "Ranking~Ranking", "bar_grouped": "Grouped bars~Barras agrupadas",
          "bar_stacked": "Stacked bars~Barras empilhadas", "bar_race": "Bar race~Corrida de barras", "line": "Line chart~Gráfico de linhas",
          "area": "Area chart~Gráfico de área", "area_stacked": "Stacked areas~Áreas empilhadas", "combo": "Two measures~Duas medidas",
          "pie": "Pie chart~Gráfico de pizza", "donut": "Donut chart~Gráfico de rosca", "rose": "Rose chart~Gráfico de rosa",
          "treemap": "Treemap~Treemap", "sunburst": "Sunburst~Sunburst", "funnel": "Funnel~Funil", "scatter": "Scatter plot~Dispersão",
          "bubble": "Bubble chart~Gráfico de bolhas", "xy": "Function~Função", "histogram": "Histogram~Histograma",
          "boxplot": "Box plot~Diagrama de caixa", "heatmap": "Heat map~Mapa de calor", "radar": "Radar chart~Gráfico de radar",
          "gauge": "Gauge~Medidor", "waterfall": "Waterfall~Cascata", "pareto": "Pareto chart~Pareto", "sankey": "Flows~Fluxos",
          "dumbbell": "Before and after~Antes e depois", "polar_bar": "Polar bars~Barras polares",
          **{k: c["name"] for k, c in charts.CHARTS.items()}}
_KINDS = {"graph": "Diagram~Diagrama", "chart": "Chart~Gráfico", "orbit": "Simulation~Simulação", "globe": "Globe~Globo", "map": "Map~Mapa",
          "scene": "3D scene~Cena 3D", "sim": "Simulation~Simulação", "stats": "Key figures~Números principais", "timeline": "Timeline~Linha do tempo",
          "compare": "Comparison~Comparação", "proportion": "Proportions~Proporções", "code": "Code~Código", "image": "Pictures~Imagens",
          "board": "Board~Painel", "lab": "Interactive lab~Laboratório interativo", "dynamics": "Simulation~Simulação", "space": "3D scene~Cena 3D", "system": "How it works~Como funciona", "math": "Derivation~Dedução",
          "motion": "Animation~Animação", "lesson": "Lesson~Lição", "logic": "Logic circuit~Circuito lógico", "sheet": "Data sheet~Planilha",
          "calendar": "Calendar~Calendário"}
_LAYOUTS = {"flow": "Flow chart~Fluxograma", "flow_down": "Flow chart~Fluxograma", "tree": "Hierarchy~Hierarquia", "radial": "Mind map~Mapa mental",
            "cycle": "Cycle~Ciclo", "network": "Network~Rede"}
_SCENES = {"molecule": "Molecule~Molécula", "surface": "3D surface~Superfície 3D", "solar_system": "Solar system~Sistema solar", "atom": "Atom~Átomo",
           "model": "3D model~Modelo 3D", "shapes": "3D solids~Sólidos 3D"}


def name(spec: dict, lang: str = "") -> str:
    """What kind of visual it is, in the words of the reply's language."""
    kind = spec.get("kind", "")
    words = (_PLOTS.get(spec.get("chart", "")) if kind == "plot" else _LAYOUTS.get(spec.get("layout", "")) if kind == "graph"
             else _SCENES.get(spec.get("scene", "")) if kind == "scene" else None) or _KINDS.get(kind, "Visual~Visual")
    en, _, pt = words.partition("~")
    return pt if (lang or spec.get("lang")) == "pt" else en


def type_name(type_id: str, lang: str = "") -> str:
    """The same for a catalogue type, before the visual exists ("Flow chart" while one is being drawn)."""
    graphs = {"flowchart": "flow", "cycle": "cycle", "hierarchy": "tree", "mind_map": "radial", "network": "network"}
    if type_id in graphs:
        return name({"kind": "graph", "layout": graphs[type_id]}, lang)
    if type_id in _PLOTS or type_id == "function":
        return name({"kind": "plot", "chart": "xy" if type_id == "function" else type_id}, lang)
    if type_id in _SCENES:
        return name({"kind": "scene", "scene": type_id}, lang)
    return name({"kind": type_id if type_id in _KINDS else "sim"}, lang) if type_id else ""


# -- strokes ------------------------------------------------------------------------------------------------------
def _pen(color: str, width: float = 1.5, alpha: int = 255) -> QPen:
    c = QColor(color)
    c.setAlpha(alpha)
    return QPen(c, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)


def _fill(p: QPainter, color: str, alpha: int = 255) -> None:
    c = QColor(color)
    c.setAlpha(alpha)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)


def _line(p: QPainter, points: list, color: str = LINE, width: float = 1.5, alpha: int = 255) -> None:
    p.setPen(_pen(color, width, alpha))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points]))


def _dot(p: QPainter, x: float, y: float, r: float, color: str, alpha: int = 255) -> None:
    _fill(p, color, alpha)
    p.drawEllipse(QPointF(x, y), r, r)


def _numbers(values) -> list[float]:
    return [float(v) for v in values if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)]


def _thin(values: list, n: int) -> list:
    """At most ``n`` of them, evenly chosen, first and last included."""
    if len(values) <= n:
        return list(values)
    return [values[round(i * (len(values) - 1) / (n - 1))] for i in range(n)]


def _fit(rows: list[list[tuple[float, float]]], r: QRectF) -> list[list[tuple[float, float]]]:
    """Curves in data units placed in the rectangle, all on one scale."""
    flat = [q for row in rows for q in row]
    x0, x1 = min(q[0] for q in flat), max(q[0] for q in flat)
    y0, y1 = min(q[1] for q in flat), max(q[1] for q in flat)
    dx, dy = (x1 - x0) or 1.0, (y1 - y0) or 1.0
    return [[(r.left() + (x - x0) / dx * r.width(), r.bottom() - (y - y0) / dy * r.height()) for x, y in row] for row in rows]


def _curve(p: QPainter, f: Callable[[float], float], r: QRectF, color: str = LINE, n: int = 40, alpha: int = 255, width: float = 1.5) -> None:
    """``f(0..1)`` in -1..1 across the rectangle."""
    _line(p, [(r.left() + i / n * r.width(), r.center().y() - f(i / n) * r.height() / 2) for i in range(n + 1)], color, width, alpha)


def _bars(p: QPainter, values: list[float], r: QRectF, colors=(PALETTE[0],), gap: float = 2.0) -> None:
    values = _thin(values, max(2, int(r.width() // 5)))
    top, low = max(0.0, *values), min(0.0, *values)
    span = (top - low) or 1.0
    w = (r.width() - gap * (len(values) - 1)) / len(values)
    base = r.top() + top / span * r.height()
    for i, v in enumerate(values):
        h = max(1.0, abs(v) / span * r.height())
        _fill(p, colors[i % len(colors)])
        p.drawRoundedRect(QRectF(r.left() + i * (w + gap), base - h if v >= 0 else base, w, h), min(1.5, w / 2), min(1.5, w / 2))


def _slices(p: QPainter, values: list[float], r: QRectF, hole: float = 0.0) -> None:
    total = sum(values) or 1.0
    d = min(r.width(), r.height())
    box = QRectF(r.center().x() - d / 2, r.center().y() - d / 2, d, d)
    at = 90.0
    for i, v in enumerate(values[:8]):
        turn = 360.0 * v / total
        _fill(p, PALETTE[i % 8])
        p.drawPie(box, round(at * 16), round(-turn * 16))
        at -= turn
    if hole:
        _fill(p, theme.RAIL)
        p.drawEllipse(box.center(), d / 2 * hole, d / 2 * hole)


def _glyph(p: QPainter, r: QRectF, icon: str) -> None:
    s = min(r.width(), r.height()) * 0.72
    icons.paint(p, icon, QRectF(r.center().x() - s / 2, r.center().y() - s / 2, s, s), QColor(INK))


# -- one per kind of visual -----------------------------------------------------------------------------------------
def _plot(p: QPainter, spec: dict, r: QRectF) -> None:
    chart = spec.get("chart", "")
    if chart in charts.CHARTS:
        from . import chart_sketch
        chart_sketch.paint(p, spec, r)
        return
    series = [_numbers(s.get("values", [])) for s in spec.get("series", [])]
    series = [s for s in series if s]
    if chart in ("scatter", "bubble", "xy"):
        rows = [[(q["x"], q["y"]) for q in _thin(g["points"], 60)] for g in spec["groups"][:4]]
        for i, row in enumerate(_fit(rows, r)):
            if chart == "xy":
                _line(p, row, PALETTE[i % 8])
            else:
                for x, y in row[:40]:
                    _dot(p, x, y, 1.7 if chart == "scatter" else 3.2, PALETTE[i % 8], 255 if chart == "scatter" else 170)
    elif chart in ("pie", "donut", "rose", "sunburst"):
        _slices(p, _numbers(i["value"] for i in spec["items"]), r, 0.58 if chart in ("donut", "sunburst") else 0.0)
    elif chart == "treemap":
        values = sorted(_numbers(i["value"] for i in spec["items"]), reverse=True)[:6]
        left, total = QRectF(r), sum(values) or 1.0
        for i, v in enumerate(values):
            share = v / total
            total -= v
            _fill(p, PALETTE[i % 8], 220)
            if i == len(values) - 1:
                p.drawRect(left.adjusted(0, 0, -1, -1))
            elif left.width() >= left.height():
                p.drawRect(QRectF(left.left(), left.top(), left.width() * share - 1, left.height() - 1))
                left.setLeft(left.left() + left.width() * share)
            else:
                p.drawRect(QRectF(left.left(), left.top(), left.width() - 1, left.height() * share - 1))
                left.setTop(left.top() + left.height() * share)
    elif chart == "funnel":
        values = _numbers(i["value"] for i in spec["items"])[:5]
        h = r.height() / len(values)
        for i, v in enumerate(values):
            w = r.width() * v / (max(values) or 1.0)
            _fill(p, PALETTE[0], 255 - 34 * i)
            p.drawRoundedRect(QRectF(r.center().x() - w / 2, r.top() + i * h, w, h - 2), 1.5, 1.5)
    elif chart == "heatmap":
        grid = [_numbers(row) for row in spec["matrix"]["values"]][:6]
        flat = [v for row in grid for v in row]
        lo, hi = min(flat), max(flat)
        for y, row in enumerate(grid):
            for x, v in enumerate(row[:10]):
                _fill(p, PALETTE[0], 40 + round(215 * ((v - lo) / ((hi - lo) or 1.0))))
                w, h = r.width() / min(10, len(row)), r.height() / len(grid)
                p.drawRect(QRectF(r.left() + x * w, r.top() + y * h, w - 1, h - 1))
    elif chart == "boxplot":
        boxes = spec["boxes"][:5]
        lo, hi = min(b["min"] for b in boxes), max(b["max"] for b in boxes)
        w = r.width() / len(boxes)
        for i, b in enumerate(boxes):
            at = {k: r.bottom() - (b[k] - lo) / ((hi - lo) or 1.0) * r.height() for k in ("min", "q1", "median", "q3", "max")}
            x = r.left() + (i + 0.5) * w
            _line(p, [(x, at["min"]), (x, at["max"])], INK, 1.0)
            _fill(p, PALETTE[0])
            p.drawRect(QRectF(x - w * 0.28, at["q3"], w * 0.56, max(2.0, at["q1"] - at["q3"])))
            _line(p, [(x - w * 0.28, at["median"]), (x + w * 0.28, at["median"])], "#ffffff", 1.0)
    elif chart == "gauge":
        d = min(r.width(), r.height() * 1.7)
        box = QRectF(r.center().x() - d / 2, r.bottom() - d / 2, d, d)
        lo, hi = spec.get("min", 0), spec.get("max", 100)
        share = max(0.0, min(1.0, (spec["value"] - lo) / ((hi - lo) or 1.0)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for color, part in ((FAINT, 1.0), (PALETTE[0], share)):
            p.setPen(_pen(color, 4.0))
            p.drawArc(box.adjusted(3, 3, -3, -3), 180 * 16, round(-180 * 16 * part))
    elif chart == "sankey":
        names = list(dict.fromkeys(n for k in spec["links"] for n in (k["source"], k["target"])))
        for i, k in enumerate(spec["links"][:6]):
            y0 = r.top() + (i + 0.5) / min(6, len(spec["links"])) * r.height()
            y1 = r.top() + (names.index(k["target"]) + 0.5) / len(names) * r.height()
            path = QPainterPath(QPointF(r.left(), y0))
            path.cubicTo(QPointF(r.center().x(), y0), QPointF(r.center().x(), y1), QPointF(r.right(), y1))
            p.setPen(_pen(PALETTE[i % 8], 3.5, 150))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
    elif chart == "radar":
        c, d = r.center(), min(r.width(), r.height()) / 2
        top = max(max(s) for s in series) or 1.0
        for i, s in enumerate(series[:3]):
            row = [(c.x() + math.sin(math.tau * j / len(s)) * d * v / top, c.y() - math.cos(math.tau * j / len(s)) * d * v / top)
                   for j, v in enumerate(s)]
            _line(p, row + row[:1], PALETTE[i % 8])
    elif chart == "polar_bar":
        c, d = r.center(), min(r.width(), r.height()) / 2
        for j, v in enumerate(series[0]):
            a = math.tau * j / len(series[0])
            size = 2 + (d - 2) * v / (max(series[0]) or 1.0)
            _line(p, [(c.x(), c.y()), (c.x() + math.sin(a) * size, c.y() - math.cos(a) * size)], PALETTE[0], 2.5)
    elif chart == "bar_race":
        _rows(p, _numbers(spec["frames"][-1]["values"]), r)
    elif chart == "bar_horizontal":
        _rows(p, series[0], r)
    elif chart == "waterfall":
        level, steps = 0.0, []
        for v in _thin(series[0], 9):
            steps.append((level, level + v))
            level += v
        lo, hi = min(min(s) for s in steps), max(max(s) for s in steps)
        w = r.width() / len(steps)
        for i, (a, b) in enumerate(steps):
            y = [r.bottom() - (v - lo) / ((hi - lo) or 1.0) * r.height() for v in (a, b)]
            _fill(p, PALETTE[0] if b >= a else PALETTE[1])
            p.drawRect(QRectF(r.left() + i * w, min(y), w - 2, max(1.5, abs(y[0] - y[1]))))
    elif chart == "dumbbell":
        a, b = (series + series)[:2]
        lo, hi = min(a + b), max(a + b)
        rows = list(zip(a, b))[:5]
        for i, pair in enumerate(rows):
            y = r.top() + (i + 0.5) / len(rows) * r.height()
            x = [r.left() + 3 + (v - lo) / ((hi - lo) or 1.0) * (r.width() - 6) for v in pair]
            _line(p, [(x[0], y), (x[1], y)], FAINT, 2.0)
            _dot(p, x[0], y, 2.6, PALETTE[0])
            _dot(p, x[1], y, 2.6, PALETTE[1])
    elif chart in ("line", "area", "area_stacked"):
        rows = [[(i, v) for i, v in enumerate(_thin(s, 40))] for s in series[:4]]
        if chart == "area_stacked":
            rows = [[(i, sum(s[i] for s in series[:k + 1] if i < len(s))) for i in range(len(series[0]))] for k in range(min(4, len(series)))]
        placed = _fit(rows + ([[(0, 0)]] if chart != "line" else []), r)[:len(rows)]
        for i, row in reversed(list(enumerate(placed))):
            if chart != "line":
                _fill(p, PALETTE[i % 8], 90)
                p.drawPolygon(QPolygonF([QPointF(*q) for q in [*row, (row[-1][0], r.bottom()), (row[0][0], r.bottom())]]))
            _line(p, row, PALETTE[i % 8])
    elif chart == "bar_stacked":
        totals = [sum(s[i] for s in series if i < len(s)) for i in range(len(series[0]))][:8]
        w = r.width() / len(totals)
        for i in range(len(totals)):
            y = r.bottom()
            for k, s in enumerate(series[:4]):
                h = s[i] / (max(totals) or 1.0) * r.height()
                _fill(p, PALETTE[k % 8])
                p.drawRect(QRectF(r.left() + i * w, y - h, w - 2, max(1.0, h - 1)))
                y -= h
    elif chart == "bar_grouped":
        _bars(p, [s[i] for i in range(min(4, len(series[0]))) for s in series[:3] if i < len(s)], r, PALETTE[:min(3, len(series))])
    else:                                                 # bar, histogram, pareto, combo
        _bars(p, series[0], r, gap=1.0 if chart == "histogram" else 2.0)
        if chart in ("combo", "pareto"):
            row = [(i + 0.5, v) for i, v in enumerate(series[1] if len(series) > 1 else
                                                      [sum(series[0][:i + 1]) for i in range(len(series[0]))])]
            _line(p, _fit([row + [(0, 0)]], r)[0][:-1], PALETTE[1])


def _rows(p: QPainter, values: list[float], r: QRectF) -> None:
    values = sorted(values, reverse=True)[:6]
    h = r.height() / len(values)
    for i, v in enumerate(values):
        _fill(p, PALETTE[0])
        p.drawRoundedRect(QRectF(r.left(), r.top() + i * h, max(2.0, r.width() * abs(v) / (max(map(abs, values)) or 1.0)), h - 2), 1.5, 1.5)


def _graph(p: QPainter, spec: dict, r: QRectF, tints: Optional[dict] = None) -> None:
    nodes = [n["id"] for n in spec["nodes"]][:12]
    layout = spec.get("layout") or "flow"
    at: dict[str, tuple[float, float]] = {}
    if layout in ("cycle", "network"):
        for i, n in enumerate(nodes):
            a = math.tau * i / len(nodes)
            at[n] = (r.center().x() + math.sin(a) * (r.width() / 2 - 4), r.center().y() - math.cos(a) * (r.height() / 2 - 3))
    elif layout == "radial":
        at[nodes[0]] = (r.center().x(), r.center().y())
        for i, n in enumerate(nodes[1:]):
            a = math.tau * i / max(1, len(nodes) - 1)
            at[n] = (r.center().x() + math.sin(a) * (r.width() / 2 - 4), r.center().y() - math.cos(a) * (r.height() / 2 - 3))
    else:                                                 # by distance from where it starts
        depth = {n: 0 for n in nodes}
        for _ in nodes:
            for e in spec.get("edges", []):
                if e["source"] in depth and e["target"] in depth and depth[e["target"]] <= depth[e["source"]] < len(nodes) - 1:
                    depth[e["target"]] = depth[e["source"]] + 1
        levels = sorted(set(depth.values()))
        for k, level in enumerate(levels):
            row = [n for n in nodes if depth[n] == level]
            for j, n in enumerate(row):
                u, v = (k + 0.5) / len(levels), (j + 0.5) / len(row)
                at[n] = (r.left() + (v if layout in ("tree", "flow_down") else u) * r.width(),
                         r.top() + (u if layout in ("tree", "flow_down") else v) * r.height())
    for e in spec.get("edges", []):
        if e["source"] in at and e["target"] in at:
            _line(p, [at[e["source"]], at[e["target"]]], "#5a6b7a", 1.0)
    for i, n in enumerate(nodes):
        x, y = at[n]
        _fill(p, (tints or {}).get(n) or (LINE if i == 0 else "#4c7fa8"))
        p.drawRoundedRect(QRectF(x - 4, y - 2.6, 8, 5.2), 1.8, 1.8)


def _timeline(p: QPainter, spec: dict, r: QRectF) -> None:
    events = _thin(spec["events"], 9)
    y = r.center().y()
    _line(p, [(r.left(), y), (r.right(), y)], FAINT, 1.5)
    groups = list(dict.fromkeys(e.get("group", "") for e in spec["events"]))
    for i, e in enumerate(events):
        x = r.left() + (i + 0.5) / len(events) * r.width()
        up = -1 if i % 2 else 1
        _line(p, [(x, y), (x, y - up * r.height() * 0.3)], "#5a6b7a", 1.0)
        _dot(p, x, y, 2.6, PALETTE[groups.index(e.get("group", "")) % 8])


def _calendar(p: QPainter, spec: dict, r: QRectF) -> None:
    year, month = (int(x) for x in spec["month"].split("-")[:2])
    import calendar

    first, days = calendar.monthrange(year, month)
    busy: dict[int, int] = {}
    groups = list(dict.fromkeys(e.get("group", "") for e in spec.get("events", [])))
    for e in spec.get("events", []):
        d0, d1 = e["date"], e.get("end") or e["date"]
        for d in range(1, days + 1):
            if d0 <= f"{year:04d}-{month:02d}-{d:02d}" <= d1:
                busy.setdefault(d, groups.index(e.get("group", "")))
    rows = math.ceil((first + days) / 7)
    w, h = r.width() / 7, r.height() / rows
    for d in range(1, days + 1):
        k = first + d - 1
        _fill(p, PALETTE[busy[d] % 8] if d in busy else FAINT, 255 if d in busy else 110)
        p.drawRoundedRect(QRectF(r.left() + k % 7 * w, r.top() + k // 7 * h, w - 1.6, h - 1.6), 1.2, 1.2)


def _table(p: QPainter, spec: dict, r: QRectF) -> None:
    cols = min(5, len(spec.get("columns", [])) + (1 if spec["kind"] == "compare" else 0)) or 3
    rows = min(5, len(spec.get("rows", [])) + 1)
    w, h = r.width() / cols, r.height() / rows
    for y in range(rows):
        for x in range(cols):
            _fill(p, LINE if y == 0 else INK if x == 0 else FAINT, 150 if y == 0 else 110 if x == 0 else 190)
            p.drawRoundedRect(QRectF(r.left() + x * w, r.top() + y * h + h * 0.2, w - 3, h * 0.55), 1.0, 1.0)


def _dynamics(p: QPainter, spec: dict, r: QRectF) -> None:
    from ..visual import expr

    names = [v["id"] for v in spec["variables"]]
    fixed = {q["id"]: float(q["value"]) for q in spec.get("parameters", [])}
    order = ["t", *names, *fixed]
    rates = [expr.compile(v["rate"], order) for v in spec["variables"]]
    state, n = [float(v["start"]) for v in spec["variables"]], 160
    dt = float(spec["duration"]) / n
    rows: list[list[tuple[float, float]]] = [[] for _ in names]

    def slope(t: float, s: list[float]) -> list[float]:
        return [f(t, *s, *fixed.values()) for f in rates]

    for i in range(n + 1):
        if not all(math.isfinite(v) and abs(v) < 1e12 for v in state):
            break
        for k, v in enumerate(state):
            rows[k].append((i, v))
        a = slope(i * dt, state)                          # midpoint rule: enough for a thumbnail
        b = slope((i + 0.5) * dt, [v + dt / 2 * d for v, d in zip(state, a)])
        state = [v + dt * d for v, d in zip(state, b)]
    for i, row in enumerate(_fit(rows[:4], r)):
        _line(p, row, PALETTE[i % 8])


def _formula(p: QPainter, spec: dict, r: QRectF) -> None:
    plot = spec.get("plot")
    if plot:
        from ..visual import expr

        f = expr.compile(plot["formula"], ["x"])
        xs = [plot["from"] + (plot["to"] - plot["from"]) * i / 50 for i in range(51)]
        row = [(x, y) for x, y in ((x, f(x)) for x in xs) if math.isfinite(y)]
        _line(p, _fit([row], r)[0])
        return
    n = min(4, len(spec["steps"]))
    for i in range(n):
        y = r.top() + (i + 0.5) / n * r.height()
        w = r.width() * (0.5 + 0.5 * min(1.0, len(spec["steps"][i]["tex"]) / 40))
        _line(p, [(r.center().x() - w / 2, y), (r.center().x() + w / 2, y)], LINE if i == n - 1 else FAINT, 2.5)


def _motion(p: QPainter, _spec: dict, r: QRectF) -> None:
    _curve(p, lambda u: 0.55 * math.sin(u * 7), r, "#4c7fa8")
    c = r.center()
    _fill(p, INK)
    p.drawPolygon(QPolygonF([QPointF(c.x() - 5, c.y() - 7), QPointF(c.x() + 8, c.y()), QPointF(c.x() - 5, c.y() + 7)]))


def _lesson(p: QPainter, spec: dict, r: QRectF) -> None:
    n = min(7, len(spec["steps"]))
    y = r.bottom() - 4
    for i in range(n):
        x = r.left() + (i + 0.5) / n * r.width()
        _dot(p, x, y - i / n * (r.height() - 8), 3.0, PALETTE[2] if i < n - 1 else LINE)
        if i:
            x0 = r.left() + (i - 0.5) / n * r.width()
            _line(p, [(x0, y - (i - 1) / n * (r.height() - 8)), (x, y - i / n * (r.height() - 8))], FAINT, 1.2)


def _logic(p: QPainter, _spec: dict, r: QRectF) -> None:
    c, h = r.center(), r.height() * 0.62
    path = QPainterPath(QPointF(c.x() - h * 0.55, c.y() - h / 2))
    path.lineTo(c.x(), c.y() - h / 2)
    path.arcTo(QRectF(c.x() - h / 2, c.y() - h / 2, h, h), 90, -180)
    path.lineTo(c.x() - h * 0.55, c.y() + h / 2)
    path.closeSubpath()
    for dy in (-h * 0.22, h * 0.22):
        _line(p, [(r.left() + 6, c.y() + dy), (c.x() - h * 0.55, c.y() + dy)], "#5a6b7a")
    _line(p, [(c.x() + h / 2, c.y()), (r.right() - 6, c.y())], PALETTE[2])
    p.setPen(_pen(LINE))
    p.setBrush(QColor(theme.RAIL))
    p.drawPath(path)


def _scene(p: QPainter, spec: dict, r: QRectF) -> None:
    c, kind = r.center(), spec.get("scene")
    if kind == "molecule":
        atoms = spec["molecule"]["atoms"][:30]
        placed = _fit([[(a["x"], a["y"]) for a in atoms]], r.adjusted(8, 3, -8, -3))[0]
        for (x, y), a in zip(placed, atoms):
            _dot(p, x, y, 1.8 if a["el"] == "H" else 3.0, {"H": "#dfe6ec", "O": "#eb6263", "N": "#5b8def", "S": "#d2b405"}.get(a["el"], "#8a96a2"))
    elif kind == "atom":
        for k, n in enumerate(spec["atom"]["shells"][:4], 1):
            d = min(r.width(), r.height()) / 2 * k / min(4, len(spec["atom"]["shells"]))
            p.setPen(_pen(FAINT, 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, d, d)
            for j in range(min(n, 8)):
                _dot(p, c.x() + math.sin(math.tau * j / min(n, 8)) * d, c.y() - math.cos(math.tau * j / min(n, 8)) * d, 1.5, LINE)
        _dot(p, c.x(), c.y(), 3.0, PALETTE[1])
    elif kind == "solar_system":
        _dot(p, r.left() + 3, c.y(), 6.0, "#ffc46b")
        for i, size in enumerate((1.2, 1.8, 2.0, 1.5, 4.4, 3.8, 2.8, 2.7)):
            _dot(p, r.left() + 14 + i * (r.width() - 16) / 8, c.y(), size, ("#a9a29a", "#d9b27a", "#6aa9ff", "#d9704b", "#d6b08c", "#e0c892",
                                                                           "#9ad8dd", "#5b7fe0")[i])
    elif kind == "surface":
        n, z = spec["surface"]["n"], spec["surface"]["z"]
        lo, hi = min(_numbers(z)), max(_numbers(z))
        for i in _thin(list(range(n)), 8):
            row = [(z[i * n + j], j) for j in _thin(list(range(n)), 14)]
            back = i / max(1, n - 1)
            _line(p, [(r.left() + 6 * back + j / max(1, n - 1) * (r.width() - 12) + 3 * back,
                       r.bottom() - back * r.height() * 0.45 - ((v or 0) - lo) / ((hi - lo) or 1.0) * r.height() * 0.5) for v, j in row],
                  LINE, 1.0, 110 + round(140 * (1 - back)))
    else:
        _glyph(p, r, "cube")


def _stats(p: QPainter, spec: dict, r: QRectF) -> None:
    from ..visual.spec import format_number

    n = min(3 if r.width() > 120 else 2, len(spec["items"]))
    words = [format_number(item["value"])[:6] for item in spec["items"][:n]]
    if n == 2 and r.width() <= 120 and sum(map(len, words)) > 8:             # two long figures do not fit a small card
        n, words = 1, words[:1]
    w = r.width() / n
    longest = max(map(len, words))
    p.setFont(theme.ui_font(max(9, int(min(r.height() * 0.42, 1.5 * w / max(2, longest))))))
    for i, text in enumerate(words):
        cell = QRectF(r.left() + i * w, r.top(), w, r.height() * 0.8)
        p.setPen(QColor(LINE))
        p.drawText(cell, int(Qt.AlignmentFlag.AlignCenter), text)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(FAINT))
        p.drawRoundedRect(QRectF(cell.center().x() - w * 0.22, r.top() + r.height() * 0.84, w * 0.44, 3), 1.5, 1.5)


def _map(p: QPainter, spec: dict, r: QRectF) -> None:
    c, d = r.center(), min(r.width(), r.height()) / 2
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(_pen("#4c7fa8", 1.2))
    p.drawEllipse(c, d, d)
    for k in (0.42, 0.0):
        p.drawEllipse(c, d * k, d)
    for y in (-0.45, 0.0, 0.45):
        half = d * math.sqrt(1 - y * y)
        _line(p, [(c.x() - half, c.y() + y * d), (c.x() + half, c.y() + y * d)], "#4c7fa8", 1.0)
    for m in (spec.get("markers") or [])[:5]:
        _dot(p, c.x() + math.radians(m["lon"]) / math.pi * d * 1.6, c.y() - math.sin(math.radians(m["lat"])) * d, 2.2, PALETTE[1])


def _orbit(p: QPainter, _spec: dict, r: QRectF) -> None:
    c, h = r.center(), r.height() / 2
    p.setPen(_pen("#4c7fa8", 1.2))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(c, h * 1.5, h * 0.8)
    _dot(p, c.x(), c.y(), h * 0.32, "#6aa9ff")
    _dot(p, c.x() + h * 1.3, c.y() - h * 0.4, 2.2, "#ffffff")


def _sim(p: QPainter, spec: dict, r: QRectF) -> None:
    kind = spec.get("sim")
    if kind == "projectile":
        _curve(p, lambda u: 1.8 * (1 - (2 * u - 1) ** 2) - 0.95, r)
    elif kind == "vectorscope":
        c = r.center()
        _line(p, [(c.x() + math.sin(3 * t / 40 * math.tau) * r.height() / 2, c.y() + math.sin(2 * t / 40 * math.tau) * r.height() / 2)
                  for t in range(41)])
    elif kind == "double_slit":
        _bars(p, [math.cos(x / 1.6) ** 2 * math.exp(-(x / 5) ** 2) + 0.03 for x in range(-8, 9)], r, gap=1.0)
    elif kind == "pendulum":
        _lab_pendulum(p, r)
    else:
        _curve(p, lambda u: 0.8 * math.sin(u * 12) * (0.6 + 0.4 * math.cos(u * 5)), r)


def _image(p: QPainter, spec: dict, r: QRectF) -> None:
    _glyph(p, r, "image")


def _code(p: QPainter, spec: dict, r: QRectF) -> None:
    lines = [s for s in str(spec.get("code", "")).splitlines() if s.strip()][:6]
    h = r.height() / max(1, len(lines))
    for i, s in enumerate(lines):
        x = r.left() + min(4, (len(s) - len(s.lstrip())) / 4) * 6
        w = max(6.0, min(r.right() - x, len(s.strip()) / 44 * r.width()))
        _fill(p, (LINE, INK, "#4c7fa8")[(len(s) + i) % 3], 190)
        p.drawRoundedRect(QRectF(x, r.top() + i * h, w, max(1.6, h * 0.45)), 1, 1)


# -- labs: the shape each one is known by ----------------------------------------------------------------------------
def _lab_curve(p: QPainter, r: QRectF) -> None:
    _line(p, [(r.left(), r.center().y()), (r.right(), r.center().y())], FAINT, 1.0)
    _curve(p, lambda u: 0.85 * math.sin(u * 6.6), r, LINE)


def _lab_taylor(p: QPainter, r: QRectF) -> None:
    _lab_curve(p, r)
    _curve(p, lambda u: 0.85 * (u * 6.6 - (u * 6.6) ** 3 / 6 + (u * 6.6) ** 5 / 120), r, "#ffc46b")


def _lab_tangent(p: QPainter, r: QRectF) -> None:
    def f(u: float) -> float:
        return 1.7 * (u - 0.15) ** 2 * 1.6 - 0.8

    _curve(p, f, r)
    at, slope = 0.62, 1.7 * 1.6 * 2 * (0.62 - 0.15)
    _curve(p, lambda u: f(at) + slope * (u - at), r, PALETTE[1])
    _dot(p, r.left() + at * r.width(), r.center().y() - f(at) * r.height() / 2, 2.8, "#ffffff")


def _lab_area(p: QPainter, r: QRectF) -> None:
    for i in range(9):
        v = 0.45 + 0.4 * math.sin(0.5 + i * 0.62)
        _fill(p, PALETTE[0], 120)
        p.drawRect(QRectF(r.left() + i * r.width() / 9, r.bottom() - v * r.height(), r.width() / 9 - 1, v * r.height()))
    _curve(p, lambda u: 2 * (0.45 + 0.4 * math.sin(0.2 + u * 5.6)) - 1, r)


def _lab_bezier(p: QPainter, r: QRectF) -> None:
    a, b, c, d = r.bottomLeft(), QPointF(r.left() + r.width() * 0.2, r.top()), QPointF(r.right() - r.width() * 0.2, r.bottom()), r.topRight()
    _line(p, [(q.x(), q.y()) for q in (a, b, c, d)], FAINT, 1.2)
    path = QPainterPath(a)
    path.cubicTo(b, c, d)
    p.setPen(_pen(LINE, 1.8))
    p.drawPath(path)
    for q in (a, b, c, d):
        _dot(p, q.x(), q.y(), 2.2, PALETTE[1])


def _lab_circle(p: QPainter, r: QRectF) -> None:
    c, d = QPointF(r.left() + r.height() / 2, r.center().y()), r.height() / 2 - 1
    p.setPen(_pen("#4c7fa8", 1.2))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(c, d, d)
    x, y = c.x() + math.cos(0.8) * d, c.y() - math.sin(0.8) * d
    _line(p, [(c.x(), c.y()), (x, y)], LINE)
    _line(p, [(x, y), (x, c.y())], PALETTE[1])
    _line(p, [(c.x(), c.y()), (x, c.y())], PALETTE[2])
    _curve(p, lambda u: math.sin(0.8 + u * 7), QRectF(r.left() + r.height() + 5, r.top() + 1, r.width() - r.height() - 5, r.height() - 2), PALETTE[1])


def _lab_epicycles(p: QPainter, r: QRectF) -> None:
    x, y, d = r.left() + r.height() * 0.5, r.center().y() + 2, r.height() * 0.3
    for k in (1, 3, 5):
        p.setPen(_pen("#4c7fa8", 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(x, y), d / k * 1.2, d / k * 1.2)
        x, y = x + math.cos(0.9 * k) * d / k * 1.2, y - math.sin(0.9 * k) * d / k * 1.2
    right = QRectF(r.left() + r.height() + 4, r.top(), r.width() - r.height() - 4, r.height())
    _curve(p, lambda u: 0.75 * sum(math.sin((0.9 + u * 9) * k) / k for k in (1, 3, 5)), right)


def _lab_grid(p: QPainter, r: QRectF) -> None:
    for i in range(-3, 4):
        for a, b in (((i, -2), (i, 2)), ((-3, i * 0.66), (3, i * 0.66))):
            _line(p, [(r.center().x() + (x + 0.4 * y) * r.width() / 9, r.center().y() - (0.2 * x + y) * r.height() / 6) for x, y in (a, b)],
                  "#33607f", 1.0)
    _line(p, [(r.center().x(), r.center().y()), (r.center().x() + r.width() * 0.26, r.center().y() - r.height() * 0.1)], PALETTE[1], 2.0)
    _line(p, [(r.center().x(), r.center().y()), (r.center().x() + r.width() * 0.08, r.center().y() - r.height() * 0.38)], PALETTE[2], 2.0)


def _lab_field(p: QPainter, r: QRectF) -> None:
    for i in range(7):
        for j in range(4):
            x, y = r.left() + (i + 0.5) / 7 * r.width(), r.top() + (j + 0.5) / 4 * r.height()
            a = math.atan2(y - r.center().y(), x - r.center().x()) + math.pi / 2
            _line(p, [(x - math.cos(a) * 3, y - math.sin(a) * 3), (x + math.cos(a) * 3, y + math.sin(a) * 3)], LINE, 1.3, 120 + 20 * j)


def _lab_attractor(p: QPainter, r: QRectF) -> None:
    x, y, z, row = 1.0, 1.0, 20.0, []
    for _ in range(1100):
        x, y, z = x + 0.012 * 10 * (y - x), y + 0.012 * (x * (28 - z) - y), z + 0.012 * (x * y - 8 / 3 * z)
        row.append((x, z))
    _line(p, _fit([row[80:]], r.adjusted(6, 0, -6, 0))[0], LINE, 0.8, 190)


def _lab_pendulum(p: QPainter, r: QRectF) -> None:
    for i in range(7):
        a = 0.62 * math.cos(i * 0.62)
        size = r.height() * (0.9 - 0.06 * i)
        x, y = r.center().x() + math.sin(a) * size, r.top() + math.cos(a) * size
        _line(p, [(r.center().x(), r.top()), (x, y)], "#3d5161", 0.9)
        _dot(p, x, y, 2.3, PALETTE[i % 8])


def _lab_orbits(p: QPainter, r: QRectF) -> None:
    c = r.center()
    p.setBrush(Qt.BrushStyle.NoBrush)
    for k, color in ((0.45, PALETTE[2]), (0.75, PALETTE[0]), (1.0, PALETTE[1])):
        p.setPen(_pen("#33404c", 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(c, r.height() * 0.95 * k, r.height() / 2 * k)
        _dot(p, c.x() + math.cos(k * 5) * r.height() * 0.95 * k, c.y() + math.sin(k * 5) * r.height() / 2 * k, 2.2, color)
    _dot(p, c.x(), c.y(), 4.0, "#ffc46b")


def _lab_well(p: QPainter, r: QRectF) -> None:
    for i in range(6):
        y = r.top() + (i + 0.4) / 6 * r.height() * 0.7
        _curve(p, lambda u, k=i: -0.75 * math.exp(-((u - 0.5) * 5) ** 2) * (1 - abs(k - 2.6) / 5), QRectF(r.left(), y - 8, r.width(), 24), "#4c7fa8", 30,
               width=1.0)
    _dot(p, r.center().x(), r.center().y() + 2, 3.4, "#ffc46b")


def _lab_dots(p: QPainter, r: QRectF) -> None:
    for i in range(26):
        u, v = (0.5 + i * 0.7548776662) % 1.0, (0.5 + i * 0.5698402910) % 1.0      # spread evenly, never in rows
        _dot(p, r.left() + 3 + u * (r.width() - 6), r.top() + 3 + v * (r.height() - 6), 2.0, PALETTE[(0, 0, 0, 1, 2)[i % 5]])


def _lab_bell(p: QPainter, r: QRectF) -> None:
    _bars(p, [math.exp(-((i - 6.5) / 2.9) ** 2) for i in range(14)], r, gap=1.0)


def _lab_waves(p: QPainter, r: QRectF) -> None:
    p.setBrush(Qt.BrushStyle.NoBrush)
    for side, color in ((0.3, PALETTE[0]), (0.7, PALETTE[2])):
        for k in range(1, 6):
            p.setPen(_pen(color, 1.2, 255 - 38 * k))
            p.drawEllipse(QPointF(r.left() + side * r.width(), r.center().y()), k * 5.5, k * 5.5)


def _lab_prism(p: QPainter, r: QRectF) -> None:
    c, h = r.center(), r.height()
    top, left, right = (c.x(), r.top() + 2), (c.x() - h * 0.5, r.bottom() - 2), (c.x() + h * 0.5, r.bottom() - 2)
    _line(p, [(r.left(), c.y() + h * 0.18), (c.x() - h * 0.2, c.y() + h * 0.02)], "#ffffff", 1.5)
    for i, color in enumerate(("#eb6263", "#ffc46b", "#0aac23", "#338ced", "#9887ef")):
        _line(p, [(c.x() + h * 0.18, c.y() + h * (0.0 + 0.02 * i)), (r.right(), c.y() + h * (0.06 + 0.09 * i))], color, 1.3)
    _line(p, [top, left, right, top], INK, 1.3)


def _lab_room(p: QPainter, r: QRectF) -> None:
    inner = r.adjusted(r.width() * 0.26, r.height() * 0.2, -r.width() * 0.26, -r.height() * 0.24)
    outer = r.adjusted(r.width() * 0.08, 0, -r.width() * 0.08, 0)
    for color, pts in ((PALETTE[7], (outer.topLeft(), inner.topLeft(), inner.bottomLeft(), outer.bottomLeft())),
                       (PALETTE[5], (outer.topRight(), inner.topRight(), inner.bottomRight(), outer.bottomRight())),
                       ("#6d767f", (outer.bottomLeft(), inner.bottomLeft(), inner.bottomRight(), outer.bottomRight()))):
        _fill(p, color, 130)
        p.drawPolygon(QPolygonF(list(pts)))
    _fill(p, "#59636c")
    p.drawRect(inner)
    _fill(p, "#fff3d6")
    p.drawRoundedRect(QRectF(r.center().x() - 6, outer.top() + 2, 12, 3), 1.5, 1.5)
    _dot(p, r.center().x() + 5, inner.bottom() + 1, 4.5, "#dfe6ec")


def _lab_cells(p: QPainter, r: QRectF) -> None:
    w = r.height() / 6
    for i in range(int(r.width() // w)):
        for j in range(6):
            if (i * 7 + j * 11 + i * j) % 5 < 2:
                _fill(p, PALETTE[2], 230)
                p.drawRect(QRectF(r.left() + i * w, r.top() + j * w, w - 1.2, w - 1.2))


def _lab_maze(p: QPainter, r: QRectF) -> None:
    w = r.height() / 5
    n = int(r.width() // w)
    walls = {(2, 0), (2, 1), (2, 2), (4, 4), (4, 3), (4, 2), (6, 0), (6, 1), (6, 2)}
    way = [(0, 0), (0, 1), (0, 2), (0, 3), (1, 3), (2, 3), (3, 3), (3, 2), (3, 1), (4, 1), (5, 1), (5, 2), (5, 3), (6, 3), (7, 3), (8, 3)]
    for i in range(n):
        for j in range(5):
            _fill(p, INK if (i, j) in walls else PALETTE[0] if (i, j) in way else FAINT, 230 if (i, j) in walls or (i, j) in way else 90)
            p.drawRect(QRectF(r.left() + i * w, r.top() + j * w, w - 1, w - 1))


def _lab_net(p: QPainter, r: QRectF) -> None:
    sizes, at = (3, 4, 4, 2), []
    for k, n in enumerate(sizes):
        at.append([(r.left() + 5 + k * (r.width() - 10) / 3, r.top() + (j + 0.5) / n * r.height()) for j in range(n)])
    for a, b in zip(at, at[1:]):
        for q in a:
            for s in b:
                _line(p, [q, s], "#33607f", 0.8)
    for k, layer in enumerate(at):
        for q in layer:
            _dot(p, *q, 2.4, PALETTE[(0, 2, 2, 1)[k]])


def _lab_fractal(p: QPainter, r: QRectF) -> None:
    _fill(p, "#4c7fa8")
    w = r.height() / 26
    for j in range(27):
        for i in range(44):
            c = complex(-2.35 + i * 0.078, -1.02 + j * 0.078)
            z, n = 0j, 0
            while n < 24 and abs(z) < 2:
                z, n = z * z + c, n + 1
            if n > 4:
                _fill(p, LINE if n < 24 else "#dff3ff", min(255, 26 + n * 9))
                p.drawRect(QRectF(r.center().x() + (i - 26) * w, r.top() + (j - 0.5) * w, w, w))


def _lab_fit(p: QPainter, r: QRectF) -> None:
    for i in range(14):
        u = (i + 0.5) / 14
        _dot(p, r.left() + u * r.width(), r.bottom() - 4 - (u * 0.72 + 0.13 * math.sin(i * 2.4)) * (r.height() - 8), 1.9, PALETTE[0])
    _line(p, [(r.left(), r.bottom() - 4), (r.right(), r.top() + r.height() * 0.24)], PALETTE[1], 1.6)


def _lab_plate(p: QPainter, r: QRectF) -> None:
    d = r.height() / 2
    for i in range(34):
        for j in range(34):
            x, y = (i + 0.5) / 17 - 1, (j + 0.5) / 17 - 1
            v = math.cos(3 * math.pi * x / 2) * math.cos(math.pi * y / 2) - math.cos(math.pi * x / 2) * math.cos(3 * math.pi * y / 2)
            if abs(v) < 0.12:
                _dot(p, r.center().x() + x * d, r.center().y() + y * d, 0.8, "#ffe2a8")


def _lab_string(p: QPainter, r: QRectF) -> None:
    for k in (1.0, 0.55, -0.55, -1.0):
        _curve(p, lambda u, a=k: 0.85 * a * math.sin(3 * math.pi * u), r, LINE if k == 1.0 else "#4c7fa8", width=1.5 if k == 1.0 else 1.0)


def _spun(points, r: QRectF, theta: float = 0.7, tilt: float = 0.42) -> list[tuple[float, float]]:
    """Points in space (x right, y away, z up) as the miniature of a scene: turned, tilted and fitted."""
    c, s, u, v = math.cos(theta), math.sin(theta), math.cos(tilt), math.sin(tilt)
    return _fit([[(x * c - y * s, z * u - (x * s + y * c) * v) for x, y, z in points]], r)[0]


def _lab_curves(p: QPainter, r: QRectF) -> None:
    _line(p, _fit([[(math.sin(3 * t / 60 + 1.57), math.sin(4 * t / 60)) for t in range(378)]], r.adjusted(8, 0, -8, 0))[0], LINE, 1.2)


def _lab_knot(p: QPainter, r: QRectF) -> None:
    row = [((1.8 + 0.75 * math.cos(3 * t / 40)) * math.cos(2 * t / 40), (1.8 + 0.75 * math.cos(3 * t / 40)) * math.sin(2 * t / 40), 0.75 * math.sin(3 * t / 40)) for t in range(253)]
    spots = _spun(row, r.adjusted(4, 0, -4, 0), 0.4, 0.9)
    for i in range(0, 252, 28):
        _line(p, spots[i:i + 29], (LINE, "#a58bff", "#3fd6b4")[i // 28 % 3], 2.6)


def _lab_strip(p: QPainter, r: QRectF) -> None:
    def at(u: float, v: float) -> tuple[float, float, float]:
        k = 2 + v * math.cos(u / 2)
        return k * math.cos(u), k * math.sin(u), v * math.sin(u / 2)
    row = [at(i * math.pi / 24, v) for i in range(49) for v in (-0.8, 0.8)]
    spots = _spun(row, r.adjusted(4, 0, -4, 0), 0.5, 0.7)
    for i in range(49):
        _line(p, [spots[2 * i], spots[2 * i + 1]], LINE if i % 2 else "#ff7fae", 1.0, 200)


def _lab_wavy(p: QPainter, r: QRectF) -> None:
    n = 17
    row = [(x / 4 - 2, y / 4 - 2, 0.42 * math.sin(3.4 * math.hypot(x / 4 - 2, y / 4 - 2)) / (0.6 + math.hypot(x / 4 - 2, y / 4 - 2))) for x in range(n) for y in range(n)]
    _net(p, _spun(row, r, 0.75, 0.55), n, LINE)


def _lab_dent(p: QPainter, r: QRectF) -> None:
    n = 17
    row = [(x / 4 - 2, y / 4 - 2, -0.7 / math.sqrt((x / 4 - 2) ** 2 + (y / 4 - 2) ** 2 + 0.2)) for x in range(n) for y in range(n)]
    _net(p, _spun(row, r, 0.75, 0.6), n, "#5b93e8")
    _dot(p, r.center().x(), r.center().y() + r.height() * 0.16, 3.4, "#ffc046")


def _lab_hills(p: QPainter, r: QRectF) -> None:
    n = 21
    row = [(x / 5 - 2, y / 5 - 2, max(-0.12, 0.5 * math.sin(x * 0.52 + 0.6) * math.cos(y * 0.43) + 0.2 * math.sin(x * 1.1 + y * 0.9))) for x in range(n) for y in range(n)]
    _net(p, _spun(row, r, 0.75, 0.6), n, "#6fae5a")


def _net(p: QPainter, spots: list, n: int, color: str) -> None:
    for i in range(n):
        _line(p, spots[i * n:(i + 1) * n], color, 0.8, 170)
        _line(p, spots[i::n], color, 0.8, 110)


def _lab_lobes(p: QPainter, r: QRectF) -> None:
    for sign, color in ((1, LINE), (-1, "#ff9d3c")):
        row = []
        for i in range(181):
            a = i * math.pi / 90
            y = (3 * math.cos(a) ** 2 - 1) / 2
            row.append((y * math.sin(a), y * math.cos(a)) if y * sign > 0 else (0.0, 0.0))
        k = r.height() / 2
        _line(p, [(r.center().x() + x * k * sign, r.center().y() - y * k * sign) for x, y in row], color, 1.5)


def _lab_coil(p: QPainter, r: QRectF) -> None:
    _line(p, _spun([(math.cos(t / 9), math.sin(t / 9), t / 60 - 2) for t in range(230)], r, 0.5, 0.35), "#ff7fae", 1.4)
    for i in range(3):
        x = r.left() + (i + 0.5) / 3 * r.width()
        _line(p, [(x, r.bottom()), (x, r.top() + 2)], "#3d6f9c", 1.0)


def _lab_tesseract(p: QPainter, r: QRectF) -> None:
    corners = [((x, y, z), k) for k in (1.0, 0.5) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    spots = _spun([(x * k, y * k, z * k) for (x, y, z), k in corners], r, 0.5, 0.35)
    for i, (a, k) in enumerate(corners):
        for j, (b, q) in enumerate(corners[:i]):
            if (k == q and sum(u != v for u, v in zip(a, b)) == 1) or (k != q and a == b):
                _line(p, [spots[i], spots[j]], LINE if k == q == 1.0 else "#ffc046" if k == q else "#4b5f70", 1.1)


def _lab_swirl(p: QPainter, r: QRectF) -> None:
    for i in range(46):
        x, y, row = (i * 0.618) % 1 * 4 - 2, (i * 0.414) % 1 * 2.4 - 1.2, []
        for _ in range(14):
            row.append((r.center().x() + x / 2 * r.width() / 2, r.center().y() - y / 1.2 * r.height() / 2))
            x, y = x + 0.06 * math.sin(2.6 * y) * 1.4, y + 0.06 * math.sin(1.9 * x) * 1.1
        _line(p, row, ("#3fd6b4", "#a58bff")[i % 2], 1.0, 190)


def _lab_cloth(p: QPainter, r: QRectF) -> None:
    _line(p, [(r.left() + 6, r.top() + 2), (r.right() - 6, r.top() + 2)], "#9aa8b6", 1.6)
    for i in range(15):
        x = r.left() + 14 + i / 14 * (r.width() - 28)
        _line(p, [(x + 3.2 * math.sin(i * 1.1 + j / 5) * j / 12, r.top() + 2 + j / 12 * (r.height() - 5)) for j in range(13)], ("#ff7fae", "#c886d6", "#a58bff")[i % 3], 1.3, 190)


def _lab_cubes(p: QPainter, r: QRectF) -> None:
    side = r.height() / 6.4
    for i, (x, y) in enumerate(((0, 0), (1, 0), (1, 1), (2, 1), (-1, 1), (-1, 2), (0, 2), (2, 2), (-2, 0), (0, -1), (1, -2), (-1, -1), (2, -1), (-2, -2), (0, -2))):
        box = QRectF(r.center().x() + x * side * 1.12 - side / 2, r.center().y() - y * side * 1.12 - side / 2, side, side)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(("#e8fbff", LINE, "#4a63ff")[i % 3]))
        p.drawRoundedRect(box, 1.5, 1.5)


def _lab_search(p: QPainter, r: QRectF) -> None:
    h = min(r.height(), r.width() / 2.0)                       # the desk, a gap and the enlarged place: 1.98 h wide
    desk = QRectF(r.center().x() - h * 0.99, r.center().y() - h * 0.42, h * 1.14, h * 0.84)
    crop = QRectF(desk.right() + h * 0.18, desk.top(), h * 0.66, h * 0.84)
    p.setPen(QPen(QColor("#2b3947"), 1))
    p.setBrush(QColor("#121a24"))
    p.drawRoundedRect(desk, 3, 3)
    for x, y, color in ((0.2, 0.26, "#e88a3a"), (0.5, 0.72, "#9a7ff0"), (0.84, 0.3, "#2fd0ae"), (0.18, 0.76, "#e24d8b"), (0.82, 0.76, "#4a93f0")):
        _dot(p, desk.x() + desk.width() * x, desk.y() + desk.height() * y, h * 0.055, color)
    box = QRectF(desk.x() + desk.width() * 0.4, desk.y() + desk.height() * 0.12, h * 0.32, h * 0.32)
    for near, far in ((box.topRight(), crop.topLeft()), (box.bottomRight(), crop.bottomLeft())):
        _line(p, [(near.x(), near.y()), (far.x(), far.y())], "#5ee0c4", 0.8, 130)
    for frame, size in ((box, 0.075), (crop, 0.19)):
        p.setPen(QPen(QColor("#5ee0c4"), 1.4))
        p.setBrush(QColor("#101a22"))
        p.drawRoundedRect(frame, 2.5, 2.5)
        p.setPen(QPen(QColor("#ffc046"), 1.2 if frame is box else 2.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(frame.center(), h * size, h * size)


def _lab_tree(p: QPainter, r: QRectF) -> None:
    def grow(x: float, y: float, a: float, length: float, left: int) -> None:
        u, v = x + math.sin(a) * length, y - math.cos(a) * length
        _line(p, [(x, y), (u, v)], "#c08a5a" if left > 2 else "#7fdc74", 0.5 + left * 0.42)
        if left > 1:
            grow(u, v, a - 0.46, length * 0.74, left - 1)
            grow(u, v, a + 0.4, length * 0.76, left - 1)
    grow(r.center().x(), r.bottom(), 0.0, r.height() * 0.3, 7)


def _lab_gyro(p: QPainter, r: QRectF) -> None:
    c, h = r.center(), r.height()
    foot, tip = (c.x() - h * 0.12, r.bottom() - h * 0.22), (c.x() + h * 0.42, r.top() + h * 0.14)
    _line(p, [(foot[0], r.bottom()), foot], "#8796a5", 2.0)
    _line(p, [foot, tip], "#f1f4f7", 1.8)
    p.save()
    p.translate(foot[0] + (tip[0] - foot[0]) * 0.62, foot[1] + (tip[1] - foot[1]) * 0.62)
    p.rotate(math.degrees(math.atan2(tip[1] - foot[1], tip[0] - foot[0])))
    p.setPen(QPen(QColor(LINE), 2.2))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QRectF(-h * 0.12, -h * 0.34, h * 0.24, h * 0.68))
    p.restore()
    _dot(p, *tip, 2.6, "#ffc046")


_LABS = {"curves": _lab_curves, "knot": _lab_knot, "one_side": _lab_strip, "tank": _lab_wavy, "well": _lab_dent, "orbitals": _lab_lobes, "lorentz": _lab_coil,
         "tesseract": _lab_tesseract, "curl": _lab_swirl, "cloth": _lab_cloth, "terrain": _lab_hills, "life3d": _lab_cubes, "tree": _lab_tree, "flock3d": _lab_dots,
         "gyroscope": _lab_gyro, "epicycles": _lab_epicycles, "epicycle_draw": _lab_epicycles, "linear_map": _lab_grid, "taylor": _lab_taylor, "vector_field": _lab_field,
         "explorer": _lab_curve, "derivative": _lab_tangent, "integral": _lab_area, "unit_circle": _lab_circle, "bezier": _lab_bezier,
         "central_limit": _lab_bell, "galton": _lab_bell, "monte_carlo": _lab_dots, "gradient_descent": _lab_well, "fractal": _lab_fractal,
         "attractor": _lab_attractor, "double_pendulum": _lab_pendulum, "pendulum_wave": _lab_pendulum, "gravity": _lab_orbits, "spacetime": _lab_well,
         "gas": _lab_dots, "sandbox": _lab_dots, "sandbox3d": _lab_dots, "ripple": _lab_waves, "optics": _lab_prism, "light_room": _lab_room,
         "charges": _lab_field, "fluid": _lab_field, "patterns": _lab_cells, "wave_packet": _lab_string, "sorting": None, "pathfinding": _lab_maze,
         "life": _lab_cells, "epidemic": _lab_dots, "neural_net": _lab_net, "search": _lab_search, "boids": _lab_dots, "regression": _lab_fit, "string": _lab_string,
         "chladni": _lab_plate}


def _lab(p: QPainter, spec: dict, r: QRectF) -> None:
    draw = _LABS.get(spec.get("lab", ""))
    if draw is not None:
        draw(p, r)
    else:
        _bars(p, [(i * 7) % 13 + 2 for i in range(13)], r)


_TINTS = {"white": "#e8f1f8", "grey": "#8d9aa6", "blue": "#4a93f0", "cyan": "#63d3ea", "teal": "#33c6b4", "green": "#54c98b", "amber": "#ffc046", "orange": "#f08a3c", "red": "#ef5d60", "rose": "#f27aa8",
          "violet": "#a987f5", "indigo": "#6f7cf2"}


def _space(p: QPainter, spec: dict, r: QRectF) -> None:
    """A scene of formulas, from one fixed point of view: curves, the lines of a surface, balls and their paths."""
    from ..visual import expr, space

    now, flat = space.values(spec), spec.get("view") == "flat"
    names, state = space.scope(spec, ""), spec.get("state", [])
    turn, tilt = math.radians(-32), math.radians(24)

    def seen(x: float, y: float, z: float) -> tuple[float, float]:
        if flat:
            return x, y
        across, away = x * math.cos(turn) - y * math.sin(turn), x * math.sin(turn) + y * math.cos(turn)
        return across, z * math.cos(tilt) + away * math.sin(tilt)

    def formula(o: dict, key: str, other: str = "0") -> Callable[..., float]:
        return expr.compile(o.get(key, other), space.scope(spec, o["type"]))

    def row(o: dict, own: dict[str, float], at: dict[str, float]) -> list[float]:
        return [own.get(n, at.get(n, 0.0)) for n in space.scope(spec, o["type"])]

    def plain(o: dict, key: str, other: str) -> float:
        return expr.compile(o.get(key, other), names)(*[now[n] for n in names])

    drawn: list[tuple[str, list[tuple[float, float]], bool]] = []      # colour, points, joined up
    for k, o in enumerate(spec["objects"]):
        tint, kind = _TINTS.get(o.get("color", ""), PALETTE[k % 8]), o["type"]
        if kind in ("curve", "surface"):
            at = [formula(o, a) for a in "xyz"]
            a, b, c, d = (plain(o, key, other) for key, other in (("from", "0"), ("to", "tau"), ("from2", "0"), ("to2", "tau")))
            lines = [[{"s": a + (b - a) * i / 220} for i in range(221)]] if kind == "curve" else [
                *[[{"u": a + (b - a) * i / 12, "v": c + (d - c) * j / 40} for j in range(41)] for i in range(13)], *[[{"u": a + (b - a) * j / 40, "v": c + (d - c) * i / 12} for j in range(41)] for i in range(13)]]
            for line in lines:
                drawn.append((tint, [seen(*[f(*row(o, own, now)) for f in at]) for own in line], True))
        elif kind in ("ball", "rod", "arrow"):
            count = max(0, min(90, round(plain(o, "count", "1"))))
            for i in range(count):
                ends = [seen(*[formula(o, a + tail)(*row(o, {"i": float(i), "n": float(count)}, now)) for a in "xyz"]) for tail in (("", "2") if kind != "ball" else ("",))]
                drawn.append((tint, ends, kind != "ball"))
        else:
            step, reach, at = [formula(o, a) for a in ("dx", "dy", "dz")], float(o.get("reach", 2)), []
            for seed in range(14):
                x, y, z = (reach * (((seed * m) % 97) / 48.5 - 1) * 0.8 for m in (37, 59, 71))
                path = []
                for _ in range(26):
                    path.append(seen(x, y, 0.0 if flat else z))
                    v = [f(*row(o, {"x": x, "y": y, "z": z}, now)) for f in step]
                    size = math.hypot(*v) or 1.0
                    x, y, z = (q + reach * 0.05 * w / size for q, w in zip((x, y, z), v))
                drawn.append((tint, path, True))
    if state:                                             # what follows a law of motion: the path it takes
        rates, y = [expr.compile(q["rate"], names) for q in state], [now[q["id"]] for q in state]
        paths: list[tuple[str, list, list]] = [(_TINTS.get(o.get("color", ""), PALETTE[k % 8]), [formula(o, a) for a in "xyz"], []) for k, o in enumerate(spec["objects"]) if o["type"] == "ball" and "count" not in o]
        dt, ids = 0.012 * float(spec.get("pace", 1)), [q["id"] for q in state]

        def slope(values: list[float]) -> list[float]:
            here = {**now, **dict(zip(ids, values))}
            return [f(*[here[n] for n in names]) for f in rates]

        for i in range(900):
            half = [v + dt / 2 * d for v, d in zip(y, slope(y))]
            y = [v + dt * d for v, d in zip(y, slope(half))]
            if not all(math.isfinite(v) and abs(v) < 1e9 for v in y):
                break
            here = {**now, **dict(zip(ids, y))}
            for _tint, at, path in paths:
                path.append(seen(*[f(*[{**here, "i": 0.0, "n": 1.0}.get(n, 0.0) for n in space.scope(spec, "ball")]) for f in at]))
        drawn += [(tint, path, True) for tint, _at, path in paths if len(path) > 2]
    good = [q for _c, pts, _j in drawn for q in pts if math.isfinite(q[0]) and math.isfinite(q[1])]
    lo_x, hi_x, lo_y, hi_y = min(q[0] for q in good), max(q[0] for q in good), min(q[1] for q in good), max(q[1] for q in good)
    scale = min(r.width() / max(hi_x - lo_x, 1e-9), r.height() / max(hi_y - lo_y, 1e-9)) * 0.94
    mid = ((lo_x + hi_x) / 2, (lo_y + hi_y) / 2)
    thin = 0.9 if len(drawn) > 12 else 1.5
    for tint, pts, joined in drawn:
        there = [(r.center().x() + (x - mid[0]) * scale, r.center().y() - (y - mid[1]) * scale) for x, y in pts if math.isfinite(x) and math.isfinite(y)]
        if joined and len(there) > 1:
            first = 0                                     # a path that starts again elsewhere is not one line
            for i in range(1, len(there) + 1):
                if i == len(there) or (len(there) > 2 and math.hypot(there[i][0] - there[i - 1][0], there[i][1] - there[i - 1][1]) > r.height() * 0.4):
                    if i - first > 1:
                        _line(p, there[first:i], tint, thin)
                    first = i
        elif there:
            _dot(p, *there[0], 2.6 if len(drawn) < 24 else 1.7, tint)


def _system(p: QPainter, spec: dict, r: QRectF) -> None:
    """Its parts in the order things pass through them, in the colours of their groups."""
    groups = [g["id"] for g in spec.get("groups", [])]
    tones = ("#ffc046", "#33c6b4", "#a987f5", "#f27aa8", "#f08a3c")
    _graph(p, {"nodes": [{"id": q["id"]} for q in spec["parts"]], "layout": "flow",
               "edges": [{"source": a["from"], "target": a["to"]} for a in spec["links"] if a.get("kind") != "back"]}, r,
           {q["id"]: _TINTS.get(q.get("color", "")) or (tones[groups.index(q["group"]) % 5] if q.get("group") in groups else PALETTE[0]) for q in spec["parts"]})


_DRAW: dict[str, Callable] = {
    "plot": _plot, "graph": _graph, "timeline": _timeline, "calendar": _calendar, "sheet": _table, "compare": _table, "dynamics": _dynamics, "space": _space, "system": _system,
    "math": _formula, "motion": _motion, "lesson": _lesson, "logic": _logic, "scene": _scene, "stats": _stats, "globe": _map, "map": _map,
    "orbit": _orbit, "sim": _sim, "image": _image, "code": _code, "lab": _lab,
    "chart": lambda p, s, r: (_line(p, _fit([[(i, q["value"]) for i, q in enumerate(s["points"])]], r)[0]) if s.get("style") == "line"
                              else _bars(p, _numbers(q["value"] for q in s["points"]), r)),
    "proportion": lambda p, s, r: _rows(p, _numbers(i["value"] for i in s["items"]), r),
    "board": lambda p, s, r: _panels(p, s, r)}


def _panels(p: QPainter, spec: dict, r: QRectF) -> None:
    w, h = r.width() / 2, r.height() / 2
    for i, panel in enumerate(spec.get("panels", [])[:4]):
        paint(p, QRectF(r.left() + i % 2 * w, r.top() + i // 2 * h, w, h).adjusted(1, 1, -1, -1), panel)


def paint(p: QPainter, rect: QRectF, spec: Optional[dict]) -> bool:
    """Draw the visual's miniature inside the rectangle. False: only its glyph could be drawn."""
    draw = _DRAW.get((spec or {}).get("kind", ""))
    p.save()
    try:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setClipRect(rect.adjusted(-3, -3, 3, 3), Qt.ClipOperation.IntersectClip)
        if draw is not None:
            draw(p, spec, rect)
            return True
    except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError, OverflowError, ArithmeticError) as exc:
        log.debug("no miniature for a %s: %s", (spec or {}).get("kind"), exc)
    finally:
        p.restore()
    _glyph(p, rect, "overview")
    return False
