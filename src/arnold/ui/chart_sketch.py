"""Miniatures of the chart types ``visual.charts`` names: a few strokes each, drawn from the chart's own data.

``visual_sketch`` keeps the pens and the older types; ``paint`` here draws the rest, by the shape of the data first
(a set is circles, a plan is bars that start where they start) and by the type where one shape has several looks.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPainterPath, QPolygonF

from ..visual import charts
from . import visual_sketch as s


def paint(p: QPainter, spec: dict, r: QRectF) -> None:
    shape = charts.CHARTS[spec["chart"]]["shape"]
    {"table": _table, "items": _items, "groups": _points, "matrix": _matrix, "samples": _samples, "measures": _measures,
     "sets": _sets, "tasks": _tasks, "tiles": _tiles, "links": _links}[shape](p, spec, r)


def _place(v: float, lo: float, hi: float, a: float, b: float) -> float:
    return a + (v - lo) / ((hi - lo) or 1.0) * (b - a)


def _table(p: QPainter, spec: dict, r: QRectF) -> None:
    chart, rows = spec["chart"], [s._numbers(x["values"]) for x in spec["series"]]
    if chart in ("lollipop", "radial_histogram"):
        v = s._thin(rows[0], 10)
        lo, hi, w = min(0.0, *v), max(0.0, *v), r.width() / len(v)
        for i, x in enumerate(v):
            at, y = r.left() + (i + 0.5) * w, _place(x, lo, hi, r.bottom(), r.top() + 3)
            s._line(p, [(at, _place(0, lo, hi, r.bottom(), r.top() + 3)), (at, y)], s.FAINT, 1.5)
            s._dot(p, at, y, 2.4, s.PALETTE[0])
    elif chart in ("range", "dot_plot"):
        lo, hi, n = min(map(min, rows)), max(map(max, rows)), min(6, len(rows[0]))
        for i in range(n):
            y, at = r.top() + (i + 0.5) / n * r.height(), [_place(x[i], lo, hi, r.left() + 3, r.right() - 3) for x in rows]
            s._line(p, [(min(at), y), (max(at), y)], s.PALETTE[0] if chart == "range" else s.FAINT, 3.5 if chart == "range" else 1.5)
            if chart == "dot_plot":
                for k, x in enumerate(at):
                    s._dot(p, x, y, 2.4, s.PALETTE[k % 8])
    elif chart == "radial_bar":
        d, top = min(r.width(), r.height()), max(rows[0]) or 1.0
        for i, v in enumerate(rows[0][:4]):
            box = QRectF(r.center().x() - d / 2 + 2 + i * 4, r.center().y() - d / 2 + 2 + i * 4, d - 4 - i * 8, d - 4 - i * 8)
            if box.width() > 4:
                p.setPen(s._pen(s.PALETTE[0], 2.5))
                p.drawArc(box, 90 * 16, round(-270 * 16 * max(0.0, v) / top))
    elif chart in ("candlestick", "ohlc"):
        opened, high, low, close = [s._thin(x, 10) for x in rows]
        lo, hi, w = min(low), max(high), r.width() / len(low)
        for i in range(len(low)):
            x, y = r.left() + (i + 0.5) * w, [_place(v[i], lo, hi, r.bottom(), r.top()) for v in (opened, high, low, close)]
            color = s.PALETTE[0] if close[i] >= opened[i] else s.PALETTE[1]
            s._line(p, [(x, y[1]), (x, y[2])], color, 1.0)
            s._fill(p, color)
            p.drawRect(QRectF(x - w * 0.3, min(y[0], y[3]), w * 0.6, max(1.5, abs(y[0] - y[3]))))
    elif chart == "population_pyramid":
        n, top, mid = min(7, len(rows[0])), max(map(max, rows)) or 1.0, r.center().x()
        for i in range(n):
            y, h = r.bottom() - (i + 1) * r.height() / n, r.height() / n - 1.5
            for k in (0, 1):
                w = rows[k][i] / top * r.width() / 2
                s._fill(p, s.PALETTE[k])
                p.drawRect(QRectF(mid + 1 if k else mid - w - 1, y, w, h))
    elif chart in ("bar_percent", "marimekko", "bar_diverging"):
        n = min(6, len(rows[0]))
        for i in range(n):
            total, at = sum(abs(x[i]) for x in rows) or 1.0, 0.0
            for k, x in enumerate(rows):
                part = abs(x[i]) / total
                s._fill(p, s.PALETTE[k % 8])
                if chart == "bar_diverging":
                    p.drawRect(QRectF(r.left() + at * r.width(), r.top() + i * r.height() / n, part * r.width() - 1, r.height() / n - 2))
                else:
                    p.drawRect(QRectF(r.left() + i * r.width() / n, r.bottom() - (at + part) * r.height(), r.width() / n - 2, part * r.height() - 1))
                at += part
    elif chart == "stripes":
        v = s._thin(rows[0], 24)
        for i, x in enumerate(v):
            t = _place(x, min(v), max(v), -1.0, 1.0)
            s._fill(p, s.PALETTE[1] if t > 0 else s.PALETTE[0], 50 + round(200 * abs(t)))
            p.drawRect(QRectF(r.left() + i * r.width() / len(v), r.top(), r.width() / len(v) + 0.5, r.height()))
    elif chart == "table_chart":
        _cells(p, [list(q) for q in zip(*[[_place(v, min(x), max(x), 0, 1) for v in x] for x in rows])], r)
    elif chart in ("stream", "bump_area"):
        cut = [s._thin(x, 20) for x in rows[:5]]
        top = max(sum(q) for q in zip(*cut)) or 1.0
        for k in range(len(cut)):
            edge = [[(r.left() + i / max(1, len(cut[0]) - 1) * r.width(), r.center().y() + (sum(q[:k + d]) - sum(q) / 2) / top * r.height()) for i, q in enumerate(zip(*cut))] for d in (0, 1)]
            s._fill(p, s.PALETTE[k % 8])
            p.drawPolygon(QPolygonF([QPointF(*q) for q in edge[0] + edge[1][::-1]]))
    else:                                                 # lines: spline, step, slope, bump, parallel, small multiples, horizon
        cut = [s._thin(x, 24) for x in rows[:6]]
        if chart == "slope":
            cut = [list(q) for q in zip(*cut)][:6]
        elif chart == "bump":
            cut = [[-sorted(q, reverse=True).index(x[i]) for i, q in enumerate(zip(*cut))] for x in cut]
        elif chart == "parallel":
            cut = [[_place(v, min(q), max(q), 0, 1) for v, q in zip(x, zip(*cut))] for x in cut]
        lines = [[(i, v) for i, v in enumerate(x)] for x in cut]
        if chart == "step":
            lines = [[q for i, v in x for q in ((i, v), (i + 1, v))] for x in lines]
        for i, line in enumerate(s._fit(lines, r)):
            s._line(p, line, s.PALETTE[i % 8])


def _cells(p: QPainter, grid: list[list[float]], r: QRectF, dots: bool = False) -> None:
    grid = [row[:9] for row in grid[:6]]
    flat = [v for row in grid for v in row]
    lo, hi, w, h = min(flat), max(flat), r.width() / len(grid[0]), r.height() / len(grid)
    for y, row in enumerate(grid):
        for x, v in enumerate(row):
            t = _place(v, lo, hi, 0, 1)
            if dots:
                s._dot(p, r.left() + (x + 0.5) * w, r.top() + (y + 0.5) * h, max(1.0, min(w, h) * 0.45 * math.sqrt(max(0.05, t))), s.PALETTE[0] if t > 0.05 else s.FAINT)
            else:
                s._fill(p, s.PALETTE[0], 30 + round(220 * t))
                p.drawRect(QRectF(r.left() + x * w, r.top() + y * h, w - 1, h - 1))


def _matrix(p: QPainter, spec: dict, r: QRectF) -> None:
    _cells(p, [s._numbers(row) for row in spec["matrix"]["values"]], r, True)


def _items(p: QPainter, spec: dict, r: QRectF) -> None:
    chart, v = spec["chart"], [max(0.0, x) for x in s._numbers(i["value"] for i in spec["items"])][:8]
    total, d = sum(v) or 1.0, min(r.width(), r.height())
    if chart in ("waffle", "icon_array", "pictogram"):
        cols, rows = 10, 5
        cell, at, k = min(r.width() / cols, r.height() / rows), v[0] / total, 0
        for i in range(cols * rows):
            while k < len(v) - 1 and (i + 0.5) / (cols * rows) > at:
                k += 1
                at += v[k] / total
            s._fill(p, s.PALETTE[k % 8])
            p.drawRoundedRect(QRectF(r.center().x() - cell * cols / 2 + i % cols * cell, r.center().y() - cell * rows / 2 + i // cols * cell, cell - 1.5, cell - 1.5), 1, 1)
    elif chart == "semi_donut":
        d, at = min(r.width(), r.height() * 1.8), 180.0
        box = QRectF(r.center().x() - d / 2 + 3, r.bottom() - d / 2 + 2, d - 6, d - 6)
        for i, x in enumerate(v):
            p.setPen(s._pen(s.PALETTE[i % 8], 5.0))
            p.drawArc(box, round(at * 16), round(-180 * 16 * x / total) + 24)
            at -= 180 * x / total
    elif chart == "pyramid":
        n = len(v)
        for i in range(n):
            y, w = [r.top() + (i + k) * r.height() / n - k * 1.5 for k in (0, 1)], [(i + k) / n * d * 0.6 for k in (0, 1)]
            s._fill(p, s.PALETTE[0], 110 + round(145 * (i + 1) / n))
            p.drawPolygon(QPolygonF([QPointF(r.center().x() + a, b) for a, b in ((-w[0], y[0]), (w[0], y[0]), (w[1], y[1]), (-w[1], y[1]))]))
    elif chart == "dendrogram":
        for i in range(len(v)):
            y = r.top() + (i + 0.5) / len(v) * r.height()
            path = QPainterPath(QPointF(r.left(), r.center().y()))
            path.cubicTo(QPointF(r.center().x(), r.center().y()), QPointF(r.center().x(), y), QPointF(r.right() - 4, y))
            p.setPen(s._pen(s.PALETTE[i % 8], 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
            s._dot(p, r.right() - 3, y, 2.2, s.PALETTE[i % 8])
    elif chart == "word_cloud":
        order = sorted(v, reverse=True)[:6]
        for i, x in enumerate(order):
            h = max(2.0, r.height() / 6 * math.sqrt(x / (order[0] or 1.0)))
            w = r.width() * (0.3 + 0.35 * x / (order[0] or 1.0))
            s._fill(p, s.PALETTE[0], 255 - 30 * i)
            p.drawRoundedRect(QRectF(r.left() if i % 2 else r.right() - w, r.top() + (i + 0.5) * r.height() / 6 - h / 2, w, h), h / 2, h / 2)
    else:                                                 # circles by area: proportional, circle_pack, voronoi
        order = sorted(v, reverse=True)[:5]
        size = [math.sqrt(x / (order[0] or 1.0)) for x in order]
        k = min(r.height(), (r.width() - 2 * len(size)) / sum(size))
        x = r.center().x() - (sum(size) * k + 2 * (len(size) - 1)) / 2
        for i, q in enumerate(size):
            s._dot(p, x + q * k / 2, r.center().y(), max(1.0, q * k / 2), s.PALETTE[0 if chart == "proportional" else i % 8])
            x += q * k + 2


def _points(p: QPainter, spec: dict, r: QRectF) -> None:
    rows = s._fit([[(q["x"], q["y"]) for q in s._thin(g["points"], 60)] for g in spec["groups"][:4]], r)
    if spec["chart"] == "quadrant":
        s._line(p, [(r.center().x(), r.top()), (r.center().x(), r.bottom())], s.FAINT, 1.0)
        s._line(p, [(r.left(), r.center().y()), (r.right(), r.center().y())], s.FAINT, 1.0)
    for i, row in enumerate(rows):
        if spec["chart"] == "connected_scatter":
            s._line(p, row, s.PALETTE[i % 8])
        for x, y in row:
            s._dot(p, x, y, 1.7, s.PALETTE[i % 8])


def _samples(p: QPainter, spec: dict, r: QRectF) -> None:
    rows = [sorted(s._numbers(g["values"])) for g in spec["samples"][:4]]
    lo, hi, h = min(q[0] for q in rows), max(q[-1] for q in rows), r.height() / len(rows)
    curves = spec["chart"] in ("density", "ridgeline", "violin")
    for i, row in enumerate(rows):
        mid, color = r.top() + (i + 0.5) * h, s.PALETTE[i % 8]
        if curves:
            bins = [0] * 12
            for v in row:
                bins[min(11, int(_place(v, lo, hi, 0, 12)))] += 1
            soft = [(bins[max(0, k - 1)] + 2 * bins[k] + bins[min(11, k + 1)]) for k in range(12)]
            top = [(r.left() + (k + 0.5) / 12 * r.width(), mid + h * 0.45 - soft[k] / max(soft) * h * 0.85) for k in range(12)]
            s._fill(p, color, 110)
            p.drawPolygon(QPolygonF([QPointF(*q) for q in [(top[0][0], mid + h * 0.45), *top, (top[-1][0], mid + h * 0.45)]]))
            s._line(p, top, color)
        else:
            for k, v in enumerate(s._thin(row, 40)):
                x = _place(v, lo, hi, r.left() + 2, r.right() - 2)
                if spec["chart"] == "barcode":
                    s._line(p, [(x, mid - h * 0.36), (x, mid + h * 0.36)], color, 1.0)
                else:
                    s._dot(p, x, mid + (0 if spec["chart"] == "strip" else ((k * 7) % 5 - 2) / 2 * h * 0.28), 1.6, color, 200)


def _measures(p: QPainter, spec: dict, r: QRectF) -> None:
    rows = spec["measures"][:5]
    top, h = max([x["value"] for x in rows] + [x.get("target", 0) for x in rows]) or 1.0, r.height() / len(rows)
    for i, x in enumerate(rows):
        y = r.top() + i * h
        s._fill(p, s.FAINT)
        p.drawRect(QRectF(r.left(), y + 1, r.width(), h - 3))
        s._fill(p, s.PALETTE[0])
        p.drawRect(QRectF(r.left(), y + h * 0.35, r.width() * x["value"] / top, max(1.5, h * 0.25)))
        if "target" in x:
            at = r.left() + r.width() * x["target"] / top - 1
            s._line(p, [(at, y + 1), (at, y + h - 2)], "#ffffff", 1.5)


def _sets(p: QPainter, spec: dict, r: QRectF) -> None:
    n, d = len(spec["sets"]), min(r.height() * (0.62 if len(spec["sets"]) == 3 else 0.9), r.width() * 0.6)
    at = [(-0.3, 0.0), (0.3, 0.0)] if n == 2 else [(-0.3, -0.26), (0.3, -0.26), (0.0, 0.26)]
    for i, (x, y) in enumerate(at):
        s._dot(p, r.center().x() + x * d, r.center().y() + y * d, d / 2, s.PALETTE[i], 120)


def _tasks(p: QPainter, spec: dict, r: QRectF) -> None:
    rows = spec["tasks"]
    scale = charts.scale_of([t for x in rows for t in (x["start"], x["end"])])
    ends = [(charts.moment(x["start"], scale), charts.moment(x["end"], scale, True)) for x in rows][:6]
    lo, hi, h = min(a for a, _ in ends), max(b for _, b in ends), r.height() / len(ends)
    for i, (a, b) in enumerate(ends):
        x = [_place(v, lo, hi, r.left(), r.right()) for v in (a, b)]
        s._fill(p, s.PALETTE[0])
        p.drawRoundedRect(QRectF(x[0], r.top() + i * h, max(2.0, x[1] - x[0]), h - 2), 1.5, 1.5)


def _tiles(p: QPainter, spec: dict, r: QRectF) -> None:
    rows = spec["tiles"]
    cols, lines, v = max(t["col"] for t in rows) + 1, max(t["row"] for t in rows) + 1, [t["value"] for t in rows]
    cell = min(r.width() / cols, r.height() / lines)
    for t in rows:
        s._fill(p, s.PALETTE[0], 50 + round(205 * _place(t["value"], min(v), max(v), 0, 1)))
        p.drawRect(QRectF(r.center().x() + (t["col"] - cols / 2) * cell, r.center().y() + (t["row"] - lines / 2) * cell, cell - 0.8, cell - 0.8))


def _links(p: QPainter, spec: dict, r: QRectF) -> None:
    names = list(dict.fromkeys(n for k in spec["links"] for n in (k["source"], k["target"])))
    x = {n: r.left() + (i + 0.5) / len(names) * r.width() for i, n in enumerate(names)}
    for i, k in enumerate(spec["links"][:10]):
        a, b = x[k["source"]], x[k["target"]]
        path = QPainterPath(QPointF(a, r.bottom() - 3))
        lift = r.bottom() - 3 - abs(a - b) / r.width() * r.height() * 1.25
        path.cubicTo(QPointF(a, lift), QPointF(b, lift), QPointF(b, r.bottom() - 3))
        p.setPen(s._pen(s.PALETTE[names.index(k["source"]) % 8], 1.5, 200))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
    for at in x.values():
        s._dot(p, at, r.bottom() - 3, 2.2, s.INK)
