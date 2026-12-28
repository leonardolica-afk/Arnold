"""A model's reply for one of the newer chart types, turned into the exact data shape of ``charts.py`` (pure).

``normalize.normalize_plot`` handles what these types share with the older ones (tables, named amounts, points); the
shapes that are new are read here: measurements, targets, sets, plans, yes-or-no grids, links, tiles. As there, nothing is
invented: what cannot be read is left out, and the check that follows says what is missing.
"""
from __future__ import annotations

import re
from typing import Any, Optional

from . import charts
from . import normalize as n

_YES = re.compile(r"(?:yes|y|true|x|✓|✔|●|sim|s|has|full|1)", re.I)
_NO = re.compile(r"(?:no|n|false|✗|✘|○|-|–|n[aã]o|none|0|)", re.I)
_OPEN = [("open", "abertura"), ("high", "alta", "máxima", "maxima"), ("low", "baixa", "mínima", "minima"), ("close", "fechamento")]
_LOW, _HIGH = ("low", "min", "lowest", "minimum", "from", "start", "mínim", "minim", "menor"), ("high", "max", "highest", "maximum", "to", "end", "máxim", "maxim", "maior")


def _numbers(seq: Any, most: int) -> list[float]:
    return [v for v in (n.num(x) for x in seq[:most]) if v is not None] if isinstance(seq, list) else []


def _texts(seq: Any, limit: int, most: int) -> list[str]:
    if isinstance(seq, str):
        seq = re.split(r"[;\n]|, ", seq)
    return [t for t in (n.clean(x.get("label") if isinstance(x, dict) else x, limit) for x in seq[:most]) if t] if isinstance(seq, list) else []


def _samples(obj: dict) -> list[dict]:
    seq = n._first(obj, "samples", "groups", "series", "data", "items", "boxes", "amostras", "grupos")
    if isinstance(seq, dict):
        seq = [{"name": k, "values": v} for k, v in seq.items()]
    if isinstance(seq, list) and seq and not isinstance(seq[0], (dict, list)):
        seq = [{"name": n._first(obj, "name", "y_label", "unit") or "Values", "values": seq}]
    if not isinstance(seq, list):
        values = n._first(obj, "values", "observations", "raw", "events")
        seq = [{"name": n._first(obj, "y_label", "unit", "title") or "Values", "values": values}] if isinstance(values, list) else []
    out = []
    for i, g in enumerate(seq[:12]):
        if isinstance(g, list):
            g = {"values": g}
        values = _numbers(n._first(g, "values", "samples", "data", "points", "observations", "events", "valores"), 400) if isinstance(g, dict) else []
        if values:
            out.append({"name": n.clean(n._first(g, "name", "label", "group", "title") or f"Group {i + 1}", 32), "values": values})
    for g, name in zip(out, n._dedupe([g["name"] for g in out], 32)):
        g["name"] = name
    return out


def _measures(obj: dict) -> list[dict]:
    seq = n._first(obj, "measures", "items", "data", "bullets", "metas")
    if isinstance(seq, dict):
        seq = [seq]
    if seq is None and n._first(obj, "value", "actual") is not None:
        seq = [obj]
    out = []
    for m in seq[:12] if isinstance(seq, list) else []:
        if not isinstance(m, dict):
            continue
        label, value = n.clean(n._label_of(m) or n._first(m, "measure") or "", 32), n.num(n._first(m, "value", "actual", "current", "real", "valor"))
        if not label or value is None:
            continue
        row: dict = {"label": label, "value": value}
        target = n.num(n._first(m, "target", "goal", "plan", "budget", "meta"))
        if target is not None:
            row["target"] = target
        ends = sorted({v for v in _numbers(n._first(m, "ranges", "bands", "thresholds", "faixas"), 4) if v > 0})
        if ends:
            row["ranges"] = ends
        out.append(row)
    if not out:                                               # a table with two series: what is, and what was wanted
        cats, series = n._drop_gaps(*n.table(obj))
        if cats and len(series) >= 2:
            goal = next((i for i, (name, _) in enumerate(series) if re.search(r"target|goal|plan|budget|quota|meta|or[cç]amento", name, re.I)), 1)
            real = next(i for i in range(len(series)) if i != goal)
            out = [{"label": n.clean(c, 32), "value": a, "target": b} for c, a, b in zip(cats, series[real][1], series[goal][1])][:12]
    return out


def _sets(obj: dict) -> tuple[list[dict], list[dict]]:
    seq = n._first(obj, "sets", "circles", "groups", "conjuntos")
    if isinstance(seq, dict):
        seq = [{"name": k, "items": v} if isinstance(v, (list, str)) else {"name": k, "size": v} for k, v in seq.items()]
    sets: list[dict] = []
    for s in seq[:3] if isinstance(seq, list) else []:
        s = s if isinstance(s, dict) else {"name": s}
        name = n.clean(n._first(s, "name", "label", "title", "nome"), 32)
        if not name:
            continue
        row: dict = {"name": name}
        size, own = n.num(n._first(s, "size", "value", "count", "tamanho")), _texts(n._first(s, "items", "unique", "own", "elements", "itens"), 48, 8)
        if size is not None and size > 0:
            row["size"] = size
        if own:
            row["items"] = own
        sets.append(row)
    names = {s["name"].lower(): i for i, s in enumerate(sets)}
    seq = n._first(obj, "overlaps", "intersections", "shared", "common", "intersecoes")
    if isinstance(seq, (list, str)) and seq and all(isinstance(x, str) for x in seq) and len(sets) == 2:
        seq = [{"of": [0, 1], "items": seq}]                   # "shared": ["warm blood", "fur"]
    overlaps, seen = [], set()
    for o in seq[:4] if isinstance(seq, list) else []:
        if not isinstance(o, dict):
            continue
        of = n._first(o, "of", "sets", "between", "de")
        if isinstance(of, str):
            of = re.split(r"\s*(?:&|\+|,|∩|\band\b|\be\b)\s*", of)
        ids = sorted({names.get(str(v).strip().lower(), n.num(v)) for v in of} - {None}) if isinstance(of, list) else []
        if not ids and len(sets) == 2:
            ids = [0, 1]
        if len(ids) < 2 or any(v != int(v) or not 0 <= v < len(sets) for v in ids) or tuple(ids) in seen:
            continue
        seen.add(tuple(ids))
        row = {"of": [int(v) for v in ids]}
        size, both = n.num(n._first(o, "size", "value", "count")), _texts(n._first(o, "items", "shared", "elements", "itens"), 48, 8)
        if size is not None and size >= 0:
            row["size"] = size
        if both:
            row["items"] = both
        overlaps.append(row)
    return sets, overlaps


_NAMES = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)} | \
         {m: i for i, m in enumerate("jan fev mar abr mai jun jul ago set out nov dez".split(), 1)}


def moment(text: Any) -> str:
    """"March 2026" -> "2026-03", "12/03/2026" stays unread (two countries read it two ways), "Week 3" -> "3"."""
    t = n.clean(text, 40)
    m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})(?:[-/.](\d{1,2}))?(?:T.*)?", t)
    if m:
        return "-".join([m[1]] + [f"{int(x):02d}" for x in (m[2], m[3]) if x])
    m = re.fullmatch(r"(?:(\d{1,2})(?:st|nd|rd|th)?(?: de)? )?([A-Za-zç]{3,9})\.?(?: (\d{1,2})(?:st|nd|rd|th)?,?)?(?: de)? (\d{4})", t)
    if m and m[2][:3].lower() in _NAMES:
        day = m[1] or m[3]
        return f"{m[4]}-{_NAMES[m[2][:3].lower()]:02d}" + (f"-{int(day):02d}" if day else "")
    m = re.fullmatch(r"Q([1-4]) (\d{4})", t, re.I)
    if m:
        return f"{m[2]}-{int(m[1]) * 3 - 2:02d}"
    m = re.fullmatch(r"(?:week|day|month|year|w|d|m|y|semana|dia|m[eê]s|ano)\s*(\d{1,4})", t, re.I)
    return m[1] if m else t


def _tasks(obj: dict) -> list[dict]:
    seq = n._first(obj, "tasks", "items", "events", "bars", "phases", "data", "tarefas", "etapas")
    out, seen = [], set()
    for t in seq[:30] if isinstance(seq, list) else []:
        if not isinstance(t, dict):
            continue
        label = n.clean(n._first(t, "label", "name", "task", "title", "nome", "tarefa"), 40)
        first, last = moment(n._first(t, "start", "from", "begin", "date", "inicio")), moment(n._first(t, "end", "to", "until", "finish", "fim"))
        length = n.num(n._first(t, "duration", "length", "duracao"))
        if first and not last and length is not None and n.num(first) is not None and "-" not in first[1:]:
            last = f"{n.num(first) + length:g}"
        last = last or first
        if not label or not first or (label, first) in seen:
            continue
        seen.add((label, first))
        row = {"label": label, "start": first[:16], "end": last[:16]}
        group, done = n.clean(n._first(t, "group", "phase", "category", "owner", "grupo"), 24), n.bounded(n._first(t, "done", "progress", "complete", "feito"), 0, 100)
        if group:
            row["group"] = group
        if done is not None:
            row["done"] = done
        out.append(row)
    return out


def _truths(obj: dict) -> dict:
    """The grid of a yes-or-no chart, its words written as 1 and 0."""
    m = n._first(obj, "matrix", "grid")
    m = m if isinstance(m, dict) else obj

    def bit(v: Any) -> Any:
        if isinstance(v, bool):
            return int(v)
        if isinstance(v, str):
            return 1 if _YES.fullmatch(v.strip()) else 0 if _NO.fullmatch(v.strip()) else v
        return v
    rows = n._first(m, "rows", "linhas", "items")                       # [{"label": "Home", "values": [true, false]}]
    if isinstance(rows, list) and rows and all(isinstance(row, dict) for row in rows) and not any(isinstance(m.get(k), list) for k in ("values", "data", "cells")):
        m = {"x": n._first(m, "columns", "x", "cols", "colunas"), "y": [n._label_of(row) for row in rows], "values": [n._first(row, "values", "cells", "data", "valores") for row in rows]}
    for key in ("values", "data", "cells"):
        if isinstance(m.get(key), list):
            m = {**m, key: [[bit(v) for v in row] if isinstance(row, list) else {**row, "value": bit(row.get("value"))} if isinstance(row, dict) else row for row in m[key]]}
    return {"matrix": m}


def _pairs(obj: dict) -> list[dict]:
    """Links where both directions, and circles, are welcome."""
    out: dict[tuple[str, str], dict] = {}
    seq = n._first(obj, "links", "flows", "edges", "connections", "fluxos")
    for raw in seq[:60] if isinstance(seq, list) else []:
        a, b, v = (raw if isinstance(raw, (list, tuple)) and len(raw) == 3 else
                   (n._first(raw, "source", "from", "origin", "de"), n._first(raw, "target", "to", "destination", "para"), n._first(raw, "value", "amount", "weight", "valor", default=1))
                   if isinstance(raw, dict) else (None, None, None))
        a, b, v = n.clean(a, 32), n.clean(b, 32), n.num(v)
        if a and b and a != b and v is not None and v >= 0:
            out.setdefault((a, b), {"source": a, "target": b, "value": v})
    m = n._matrix(obj) if not out else None                   # a square table of who sends how much to whom
    if m and m["x"] == m["y"]:
        out = {(a, b): {"source": a, "target": b, "value": m["values"][i][j]} for i, a in enumerate(m["y"]) for j, b in enumerate(m["x"]) if i != j and m["values"][i][j] > 0}
    return list(out.values())[:60]


def _role(name: str, words: tuple) -> bool:
    return any(re.search(rf"\b{w}", name, re.I) for w in words)


def order_series(chart: str, series: list[dict]) -> list[dict]:
    """Open, high, low, close in that order; the lowest before the highest."""
    if chart in charts.OHLC and len(series) >= 4:
        found = [next((s for s in series if _role(s["name"], words)), None) for words in _OPEN]
        return found if all(found) else series[:4]
    if chart == "range" and len(series) >= 2:
        low, high = (next((s for s in series if _role(s["name"], words)), None) for words in (_LOW, _HIGH))
        if low and high and low is not high:
            return [low, high] + [s for s in series if s is not low and s is not high][:1]
        a, b = series[0]["values"], series[1]["values"]
        if all(x >= y for x, y in zip(a, b)):
            return [series[1], series[0], *series[2:3]]
    return series


def fill(spec: dict, obj: dict, chart: str, names: Optional[dict] = None) -> dict:
    """``spec`` with the data of a new shape; tables, amounts and points are filled by ``normalize_plot``."""
    shape = charts.CHARTS[chart]["shape"]
    if shape == "samples":
        spec["samples"] = _samples(obj)
    elif shape == "measures":
        spec["measures"] = _measures(obj)
    elif shape == "sets":
        spec["sets"], spec["overlaps"] = _sets(obj)
    elif shape == "tasks":
        spec["tasks"] = _tasks(obj)
    elif shape == "links":
        spec["links"] = _pairs(obj)
    elif shape == "matrix":
        spec["matrix"] = n._matrix(_truths(obj) if chart == "matrix_dots" else obj)
    elif shape == "tiles":
        spec["tiles"] = charts.tiles([(x["label"], x["value"]) for x in n._parts(obj, False)])
    elif chart == "pictogram":
        icon = n.fuzzy(n._first(obj, "icon", "symbol"), {i: [i] for i in charts.ICONS})
        if icon:
            spec["icon"] = icon
    elif chart == "quadrant":
        fields = _texts(n._first(obj, "quadrants", "fields", "quadrantes"), 32, 4)
        if len(fields) == 4:
            spec["quadrants"] = fields
        for key in ("x_split", "y_split"):
            value = n.num(n._first(obj, key))
            if value is not None:
                spec[key] = value
    for key in ("samples", "measures", "sets", "tasks", "links", "matrix", "tiles"):
        if key in spec and not spec[key]:
            spec.pop(key)
    return spec
