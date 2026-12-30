"""Turn a model's imperfect visual into a valid spec (pure).

Small models write the right *content* in many shapes: ``{"labels": [...], "values": [...]}``,
rows like ``[{"year": 1970, "wages": 100, "productivity": 100}]``, ``"value": "$3.5 billion"``,
``"chart": "Bar Chart"``, countries by name, ``"from"/"to"`` edges, a missing summary... Each
``normalize_*`` function maps those onto the exact schema shape: aliases and fuzzy enum names,
numbers parsed from text, rows pivoted into series, unknown keys dropped, text cleaned and clipped
at a word boundary, lists capped, duplicates merged, gaps interpolated only *between* the model's
own values. Content is never invented: when something essential is missing the result is left
incomplete and ``spec.checked_proposal`` rejects it with a reason the composer can send back.

``normalize(type_id, obj, ...)`` dispatches on the catalog type the panel was asked for.
"""
from __future__ import annotations

import difflib
import math
import re
from typing import Any, Optional

from . import charts, chem, geo, templates
from .spec import CATEGORICAL, PARTS_OF_WHOLE, POINTS, PLANETS, SIM_PARTS

MODEL_SOURCE = ("Approximate figures from the model's knowledge; not verified",
                "Valores aproximados do conhecimento do modelo; não verificados")
EXAMPLE_SOURCE = ("Illustrative example", "Exemplo ilustrativo")


# -- text --------------------------------------------------------------------------------------
def clean(value: Any, limit: int) -> str:
    """Plain one-line text within ``limit`` characters, cut at a word boundary with an ellipsis."""
    if value is None or isinstance(value, (dict, list)):
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = str(value)
    text = text.replace("->", "→").replace("<-", "←")
    text = re.sub(r"</?[a-zA-Z][^<>]{0,40}>", "", text)          # markup tags dropped, never rendered
    text = text.replace("<", "‹").replace(">", "›")
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", text)
    text = re.sub(r"\*\*|__|`|^#+\s*", "", text)
    text = re.sub(r"\b[a-z][a-z0-9+.-]{1,15}://\S*|\bjavascript:\S*|\bdata:[a-z]+/\S*", "", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip()
    if text.count("(") > text.count(")") and text.rfind("(") > 0:
        # a parenthesis left open: the model's output stopped at a schema's length (measured: the unit
        # "index points (19", from "index points (1948 = 100)" under maxLength 16)
        text = text[:text.rfind("(")].rstrip(" ,;:-")
    if len(text) <= limit:
        return text
    cut = text[:limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return (cut if len(cut) >= limit // 2 else text[:limit - 1]) + "…"


def _first(obj: dict, *keys: str, default=None):
    """The first present, non-empty value among ``keys`` (case-insensitive key match)."""
    if not isinstance(obj, dict):
        return default
    lower = {str(k).lower().strip(): v for k, v in obj.items()}
    for key in keys:
        v = lower.get(key)
        if v is not None and v != "" and v != []:
            return v
    return default


def slug(text: Any) -> str:
    s = re.sub(r"[^a-z0-9_-]+", "_", str(text).lower()).strip("_-")
    if not s or not s[0].isalpha():
        s = "n" + s
    return s[:32]


# -- numbers -----------------------------------------------------------------------------------
_MULT = {"k": 1e3, "thousand": 1e3, "mil": 1e3, "m": 1e6, "mn": 1e6, "mm": 1e6, "million": 1e6, "millions": 1e6,
         "milhao": 1e6, "milhoes": 1e6, "milhão": 1e6, "milhões": 1e6, "b": 1e9, "bn": 1e9, "billion": 1e9,
         "billions": 1e9, "bilhao": 1e9, "bilhoes": 1e9, "bilhão": 1e9, "bilhões": 1e9, "t": 1e12, "tn": 1e12,
         "trillion": 1e12, "trilhao": 1e12, "trilhoes": 1e12, "trilhão": 1e12, "trilhões": 1e12}
_NUM_RE = re.compile(r"([-+−]?)\s*(\d[\d\s,.'’_]*\d|\d)(?:[eE]([-+]?\d{1,3}))?(?:\s*([a-zA-Zçãõé]+))?")


def num(value: Any) -> Optional[float]:
    """A finite number from a number or from text such as "1,234.5", "1.234,5", "$3.5B", "12%",
    "3.5 million", "−4", "(5)" or "~70"; None when there is no clear number."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) else None
    if isinstance(value, dict):
        return num(_first(value, "value", "y", "amount", "count", "total"))
    if isinstance(value, list):
        return num(value[0]) if len(value) == 1 else None
    text = str(value).strip()
    if not text or len(text) > 60:
        return None
    negative = bool(re.fullmatch(r"\(\s*[^()]+\s*\)", text))
    m = _NUM_RE.search(text.replace(" ", " "))
    if not m:
        return None
    sign, digits, exp, word = m.groups()
    digits = re.sub(r"[\s'’_]", "", digits)
    if "," in digits and "." in digits:
        if digits.rfind(",") > digits.rfind("."):          # 1.234,5 (European)
            digits = digits.replace(".", "").replace(",", ".")
        else:                                               # 1,234.5
            digits = digits.replace(",", "")
    elif "," in digits:
        parts = digits.split(",")
        digits = digits.replace(",", "") if all(len(p) == 3 for p in parts[1:]) else digits.replace(",", ".")
    elif digits.count(".") > 1:
        digits = digits.replace(".", "")                    # 1.234.567
    try:
        out = float(digits)
    except ValueError:
        return None
    if exp:
        out *= 10 ** int(exp)
    if word:
        mult = _MULT.get(word.lower())
        if mult:
            out *= mult
    if sign in ("-", "−") or negative:
        out = -out
    return out if math.isfinite(out) and abs(out) <= 1e15 else None


def bounded(value: Any, lo: float, hi: float) -> Optional[float]:
    v = num(value)
    return None if v is None else min(hi, max(lo, v))


# -- fuzzy enums -------------------------------------------------------------------------------
CHART_ALIASES = {
    "bar": ["bar", "bars", "bar chart", "bar graph", "column", "columns", "column chart", "vertical bar", "barras",
            "grafico de barras", "colunas", "histogram of categories", "ranking"],
    "bar_horizontal": ["horizontal bar", "hbar", "bar h", "barh", "horizontal bars", "row chart", "barras horizontais",
                       "ranked bar"],
    "bar_grouped": ["grouped bar", "grouped bars", "clustered bar", "clustered column", "double bar", "side by side",
                    "multi bar", "multiple bar", "comparison bar", "paired bar", "barras agrupadas", "double bar chart"],
    "bar_stacked": ["stacked bar", "stacked bars", "stacked column", "stacked columns", "barras empilhadas",
                    "stacked bar chart"],
    "line": ["line", "lines", "line chart", "line graph", "multi line", "multiline", "multiple line", "trend",
             "time series", "timeseries", "linha", "grafico de linha", "linhas", "sparkline"],
    "area": ["area", "area chart", "filled line", "mountain", "grafico de area"],
    "area_stacked": ["stacked area", "area stacked", "stacked areas", "area empilhada"],
    "combo": ["combo", "combination", "bar line", "bar and line", "mixed", "dual axis", "dual axes", "combined"],
    "pie": ["pie", "pie chart", "pizza", "grafico de pizza", "setores", "share"],
    "donut": ["donut", "doughnut", "ring", "ring chart", "rosca", "donut chart"],
    "rose": ["rose", "nightingale", "coxcomb", "polar area"],
    "funnel": ["funnel", "conversion funnel", "pipeline funnel", "funil"],
    "treemap": ["treemap", "tree map"],
    "sunburst": ["sunburst", "sun burst", "multi level pie", "radial tree"],
    "scatter": ["scatter", "scatter plot", "scatterplot", "xy scatter", "dispersao", "correlation",
                "point chart"],
    "bubble": ["bubble", "bubble chart", "bubbles", "bolhas"],
    "xy": ["xy", "function", "function plot", "curve", "cartesian", "plot", "equation", "graph of function"],
    "histogram": ["histogram", "hist", "distribution", "frequency", "histograma", "frequency distribution"],
    "boxplot": ["boxplot", "box plot", "box and whisker", "box whisker", "whisker"],
    "heatmap": ["heatmap", "heat map", "matrix", "calendar heatmap", "mapa de calor", "correlation matrix"],
    "radar": ["radar", "spider", "spider chart", "web chart", "star chart", "radar chart", "teia"],
    "gauge": ["gauge", "speedometer", "meter", "dial", "progress", "kpi gauge", "velocimetro"],
    "waterfall": ["waterfall", "bridge", "cascade", "cascata", "variance"],
    "pareto": ["pareto", "pareto chart", "80 20"],
    "sankey": ["sankey", "flow diagram", "alluvial", "energy flow", "flows", "fluxo"],
    "polar_bar": ["polar bar", "polar", "radial column"],
    "dumbbell": ["dumbbell", "barbell", "before after", "dot range", "connected dot"],
    "bar_race": ["bar race", "race", "racing bar", "racing bars", "animated bar", "bar chart race", "corrida"],
    **{chart: entry["alias"] for chart, entry in charts.CHARTS.items()},
}


def _fold(text: Any) -> str:
    return geo._fold(str(text)).replace("_", " ")


def fuzzy(value: Any, aliases: dict[str, list[str]], default: Optional[str] = None) -> Optional[str]:
    """Map free text to one enum value: exact id, alias, words contained, then close spelling."""
    if value is None:
        return default
    key = _fold(value)
    if not key:
        return default
    key_id = key.replace(" ", "_")
    if key_id in aliases:
        return key_id
    for target, names in aliases.items():
        if key in names:
            return target
    stripped = re.sub(r"\b(chart|graph|plot|diagram|grafico|de|do|da|the|a|an)\b", " ", key)
    stripped = " ".join(stripped.split())
    for target, names in aliases.items():
        if stripped and (stripped in names or stripped == target.replace("_", " ")):
            return target
    # (a slip of the finger keeps the first letter, and the short names of the newer charts count only when written
    # exactly: "make it orange" is neither a range chart nor a dot range)
    table = {n: t for t, names in aliases.items() for n in names + [t.replace("_", " ")] if (len(n) >= 7 or t not in charts.CHARTS) and n[:1] in (key[:1], stripped[:1])}
    close = difflib.get_close_matches(key, table, n=1, cutoff=0.78) or \
        (difflib.get_close_matches(stripped, table, n=1, cutoff=0.78) if stripped else [])
    return table[close[0]] if close else default


# -- tables: categories + series from many shapes ----------------------------------------------
_LABEL_KEYS = ("label", "name", "category", "x", "year", "date", "period", "time", "key", "item", "country",
               "group", "month", "quarter", "decade", "title", "stage", "step", "rotulo", "nome", "categoria", "ano")
_VALUE_KEYS = ("value", "y", "count", "amount", "total", "share", "percent", "percentage", "score", "number",
               "quantity", "size", "valor", "quantidade", "data", "values")


def _label_of(row: dict) -> Optional[str]:
    v = _first(row, *_LABEL_KEYS)
    return None if v is None or isinstance(v, (dict, list)) else clean(v, 64)


def _pairs(seq: Any) -> Optional[list[tuple[str, Optional[float]]]]:
    """[(label, value)] from a list of {label, value} dicts or [label, value] pairs, or a {label: value} dict."""
    if isinstance(seq, dict):
        out = [(clean(k, 64), num(v)) for k, v in seq.items() if not isinstance(v, (dict, list))]
        return out or None
    if not isinstance(seq, list) or not seq:
        return None
    out = []
    for row in seq:
        if isinstance(row, dict):
            label = _label_of(row)
            value = num(_first(row, *_VALUE_KEYS))
            if label is None and len(row) == 1:
                (k, v), = row.items()
                label, value = clean(k, 64), num(v)
            if label:
                out.append((label, value))
        elif isinstance(row, (list, tuple)) and len(row) == 2 and not isinstance(row[0], (dict, list)):
            out.append((clean(row[0], 64), num(row[1])))
        else:
            return None
    return out or None


def _rows_pivot(rows: Any) -> Optional[tuple[list[str], list[tuple[str, list]]]]:
    """[{"year": 1970, "wages": 100, "productivity": 100}, ...] -> categories + one series per numeric key."""
    if not isinstance(rows, list) or len(rows) < 2 or not all(isinstance(r, dict) for r in rows):
        return None
    label_key = None
    for key in rows[0]:
        if str(key).lower() in _LABEL_KEYS or num(rows[0][key]) is None:
            label_key = key
            break
    if label_key is None:
        label_key = next(iter(rows[0]))
    numeric = [k for k in rows[0] if k != label_key and num(rows[0][k]) is not None]
    if len(numeric) < 1:
        return None
    cats = [clean(r.get(label_key), 64) for r in rows]
    series = [(clean(k, 32).replace("_", " ").capitalize() if k.islower() else clean(k, 32),
               [num(r.get(k)) for r in rows]) for k in numeric[:8]]
    return cats, series


def table(obj: dict) -> tuple[list[str], list[tuple[str, list]]]:
    """(categories, [(series name, values)]) from whatever tabular shape the model used."""
    cats = _first(obj, "categories", "labels", "x", "x_values", "xaxis", "x_axis", "years", "periods", "names",
                  "categorias", "rotulos")
    series = _first(obj, "series", "datasets", "lines", "bars", "dados")
    if isinstance(cats, list) and cats and all(not isinstance(c, (dict, list)) for c in cats):
        cats = [clean(c, 64) for c in cats]
        out = []
        if isinstance(series, dict):
            series = [{"name": k, "values": v} for k, v in series.items()]
        if isinstance(series, list):
            for i, s in enumerate(series[:8]):
                if isinstance(s, dict):
                    vals = _first(s, "values", "data", "y", "points", "valores")
                    name = _first(s, "name", "label", "title", "series", "nome") or f"Series {i + 1}"
                elif isinstance(s, list):
                    vals, name = s, f"Series {i + 1}"
                else:
                    continue
                if isinstance(vals, list):
                    out.append((clean(name, 32), [num(v) for v in vals]))
        if not out:
            vals = _first(obj, "values", "data", "y", "y_values", "counts", "valores")
            if isinstance(vals, list):
                if vals and all(isinstance(v, list) for v in vals):           # values: [[...], [...]]
                    out = [(f"Series {i + 1}", [num(x) for x in v]) for i, v in enumerate(vals[:8])]
                else:
                    out = [(clean(_first(obj, "series_name", "y_label", "unit", "title") or "Value", 32),
                            [num(v) for v in vals])]
        if out:
            return cats, out
    # series with their own points: [{"name": "A", "data": [{"x": "1970", "y": 1}, ...]}]
    if isinstance(series, dict):
        series = [{"name": k, "data": v} for k, v in series.items()]
    if isinstance(series, list) and series and all(isinstance(s, dict) for s in series):
        built, order = [], []
        for i, s in enumerate(series[:8]):
            pairs = _pairs(_first(s, "data", "values", "points", "dados", "valores"))
            if pairs:
                built.append((clean(_first(s, "name", "label", "title") or f"Series {i + 1}", 32), dict(pairs)))
                order += [p[0] for p in pairs if p[0] not in order]
        if built:
            return order, [(name, [d.get(c) for c in order]) for name, d in built]
        pivot = _rows_pivot(series)
        if pivot:
            return pivot
    for key in ("data", "items", "points", "values", "rows", "records", "entries", "slices", "segments", "bars",
                "dados", "itens", "valores"):
        seq = _first(obj, key)
        if seq is None:
            continue
        if isinstance(seq, list) and seq and isinstance(seq[0], dict) and \
                sum(1 for k in seq[0] if num(seq[0][k]) is not None) >= 2:
            pivot = _rows_pivot(seq)
            if pivot:
                return pivot
        pairs = _pairs(seq)
        if pairs:
            name = clean(_first(obj, "series_name", "y_label", "unit", "title") or "Value", 32)
            return [p[0] for p in pairs], [(name, [p[1] for p in pairs])]
    return [], []


def _complete(values: list) -> Optional[list[float]]:
    """The values when every one is known; None otherwise (a gap is never filled with a made-up value)."""
    return [round(v, 6) for v in values] if values and all(v is not None for v in values) else None


def _drop_gaps(cats: list[str], series: list[tuple[str, list]]) -> tuple[list[str], list[tuple[str, list]]]:
    """Keep the categories where every series has a value. A series missing more than half of its values
    is dropped instead (so one sparse series cannot empty the chart). Nothing is interpolated."""
    n = len(cats)
    series = [(name, (v + [None] * n)[:n]) for name, v in series]
    series = [(name, v) for name, v in series if sum(x is not None for x in v) * 2 >= n]
    keep = [i for i in range(n) if cats[i] and all(v[i] is not None for _, v in series)]
    return [cats[i] for i in keep], [(name, [round(v[i], 6) for i in keep]) for name, v in series]


def _year_key(label: str) -> Optional[float]:
    m = re.fullmatch(r"\s*(?:c\.\s*|~)?(\d{3,4})(?:s|'s)?\s*", label or "")
    if m:
        return float(m.group(1))
    m = re.fullmatch(r"\s*'?(\d{2})s\s*", label or "")
    if m:
        y = int(m.group(1))
        return float(1900 + y if y >= 20 else 2000 + y)
    return num(label) if re.fullmatch(r"\s*-?\d+(?:[.,]\d+)?\s*", label or "") else None


def ordered(cats: list[str]) -> bool:
    """Do the categories look like an ordered axis (years, numbers, quarters, months)?"""
    if len(cats) < 2:
        return False
    keys = [_year_key(c) for c in cats]
    if all(k is not None for k in keys):
        return True
    joined = " ".join(c.lower() for c in cats)
    return bool(re.search(r"\b(q[1-4]|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|fev|abr|mai|ago|set|out|dez|"
                          r"week|day|month|year|semana|dia|mes|ano|h\d|\d{1,2}:\d\d)\b", joined))


def _dedupe(labels: list[str], limit: int) -> list[str]:
    out, seen = [], {}
    for raw in labels:
        base = clean(raw, limit) or "?"
        lab, n = base, 2
        while lab in seen:
            lab = clean(f"{base[:limit - 4]} ({n})", limit)
            n += 1
        seen[lab] = 1
        out.append(lab)
    return out


def _cap_points(cats: list[str], series: list[tuple[str, list[float]]], limit: int):
    """At most ``limit`` categories: an ordered axis is thinned evenly (first and last kept)."""
    if len(cats) <= limit:
        return cats, series
    idx = sorted({round(i * (len(cats) - 1) / (limit - 1)) for i in range(limit)})
    return [cats[i] for i in idx], [(n, [v[i] for i in idx]) for n, v in series]


# A long series keeps up to 240 points in the forms that are read as one shape.
LONG = ("line", "area", "spline", "step", "stripes", "horizon", "candlestick", "ohlc", "stream")


# -- per-kind normalizers ------------------------------------------------------------------------
def _head(obj: dict, title: str, summary: str) -> tuple[str, str]:
    t = clean(_first(obj, "title", "name", "titulo", "heading") or title, 72) or clean(title, 72) or "Visual"
    s = clean(_first(obj, "summary", "description", "subtitle", "caption", "resumo", "descricao") or summary, 210)
    return t, s or clean(summary, 210) or t


def normalize_plot(obj: dict, chart: str, *, pt: bool = False, source: Optional[str] = None,
                   illustrative: bool = False, title: str = "", summary: str = "") -> dict:
    """A plot of the given chart type (``chart`` from the catalog; the model's own "chart" field may
    refine it within the same data family)."""
    from . import chart_normalize

    asked = fuzzy(_first(obj, "chart", "chart_type", "type", "style"), CHART_ALIASES)
    if asked and _family(asked) == _family(chart):
        chart = asked
    t, s = _head(obj, title, summary or ("Passe o mouse para ver os valores." if pt else "Hover for the values."))
    spec: dict = {"version": 2, "kind": "plot", "chart": chart, "title": t, "summary": s,
                  "source": clean(source or MODEL_SOURCE[pt], 96)}
    if illustrative:
        spec["illustrative"] = True
    unit = clean(_first(obj, "unit", "units", "unidade", "currency"), 16) or _implied_unit(obj)
    if unit:
        spec["unit"] = unit
    for key, names in (("x_label", ("x_label", "xlabel", "x_axis_label", "x_title", "x_name")),
                       ("y_label", ("y_label", "ylabel", "y_axis_label", "y_title", "y_name"))):
        v = clean(_first(obj, *names), 40)
        if v:
            spec[key] = v

    if chart in CATEGORICAL or chart == "bar_race":
        if chart == "histogram":
            samples = _first(obj, "samples", "observations", "raw", "amostras")
            if isinstance(samples, list) and len(samples) >= 5:
                nums = [v for v in (num(x) for x in samples[:5000]) if v is not None]
                if len(nums) >= 5:
                    labels, counts = templates.histogram_data(nums)
                    spec["categories"] = labels
                    spec["series"] = [{"name": "Contagem" if pt else "Count", "values": counts}]
                    return spec
        if chart == "bar_race":
            return _bar_race(obj, spec)
        cats, series = table(obj)
        cats, series = _drop_gaps(cats, series)
        if len(cats) >= 1 and series:
            if ordered(cats) and all(_year_key(c) is not None for c in cats):
                order = sorted(range(len(cats)), key=lambda i: _year_key(cats[i]))
                cats = [cats[i] for i in order]
                series = [(n, [v[i] for i in order]) for n, v in series]
            cats, series = _cap_points(cats, series, 240 if chart in LONG else 60)
            spec["categories"] = _dedupe(cats, 32)
            names = _dedupe([n for n, _ in series[:8]], 32)
            spec["series"] = [{"name": nm, "values": v} for nm, (_, v) in zip(names, series[:8])]
            if chart == "slope":
                spec = charts.turned(spec)
            if chart in charts.TABLE:
                spec["series"] = chart_normalize.order_series(chart, spec["series"])
        return spec
    if chart in PARTS_OF_WHOLE:
        items = _parts(obj, nested=chart in ("sunburst", "treemap", *charts.NESTING))
        if items:
            spec["items"] = items
        return chart_normalize.fill(spec, obj, chart) if chart in charts.AMOUNTS else spec
    if chart in POINTS:
        groups = _groups(obj, chart)
        if groups:
            spec["groups"] = groups
        return chart_normalize.fill(spec, obj, chart) if chart in charts.POINTS else spec
    if chart in charts.CHARTS:
        return chart_normalize.fill(spec, obj, chart)
    if chart == "boxplot":
        boxes = _boxes(obj)
        if boxes:
            spec["boxes"] = boxes
        return spec
    if chart == "heatmap":
        matrix = _matrix(obj)
        if matrix:
            spec["matrix"] = matrix
        return spec
    if chart == "gauge":
        value = num(_first(obj, "value", "current", "reading", "valor", "score", "percent"))
        lo = num(_first(obj, "min", "minimum", "low"))
        hi = num(_first(obj, "max", "maximum", "high", "target"))
        lo = 0.0 if lo is None else lo
        if hi is None:
            hi = 100.0 if value is None or value <= 100 else 10 ** math.ceil(math.log10(abs(value) + 1))
        if value is not None:
            spec["value"] = min(hi, max(lo, value))
            spec["min"], spec["max"] = lo, hi
            bands = _bands(obj, lo, hi)
            if bands:
                spec["bands"] = bands
        label = clean(_first(obj, "label", "name"), 40)
        if label and "y_label" not in spec:
            spec["y_label"] = label
        return spec
    if chart == "sankey":
        links = _links(obj)
        if links:
            spec["links"] = links
        return spec
    return spec


def _bands(obj: dict, lo: float, hi: float) -> list[dict]:
    """The named stretches of a dial ("good up to 50, fair up to 100"), or none when they do not grow."""
    raw, out = _first(obj, "bands", "zones", "ranges", "faixas"), []
    for b in raw[:6] if isinstance(raw, list) else []:
        to = num(_first(b, "to", "max", "end", "until", "ate")) if isinstance(b, dict) else num(b)
        if to is None or not (out[-1]["to"] if out else lo) < to:
            return []
        name = clean(_first(b, "label", "name", "nome"), 24) if isinstance(b, dict) else ""
        out.append({"to": min(to, hi), **({"label": name} if name else {})})
        if to >= hi:
            break
    return out if len(out) >= 2 else []


_PCT = re.compile(r"^\s*[-+]?\d[\d.,]*\s*%\s*$")
_CUR = re.compile(r"^\s*(R\$|US\$|[$€£¥])\s*[-+]?\d|^\s*[-+]?\d[\d.,]*\s*(€|R\$)\s*$")


def _implied_unit(obj: Any) -> str:
    """"%" or a currency symbol when the model wrote its numbers as text like "21%" or "$40"."""
    strings: list[str] = []

    def walk(node, depth=0):
        if depth > 6 or len(strings) > 200:
            return
        if isinstance(node, str):
            strings.append(node)
        elif isinstance(node, dict):
            for v in node.values():
                walk(v, depth + 1)
        elif isinstance(node, list):
            for v in node:
                walk(v, depth + 1)
    walk(obj)
    if strings and sum(bool(_PCT.match(x)) for x in strings) >= max(1, len([x for x in strings if num(x) is not None]) // 2):
        if any(_PCT.match(x) for x in strings):
            return "%"
    for x in strings:
        m = _CUR.match(x)
        if m:
            return (m.group(1) or m.group(2)).strip()
    return ""


def _family(chart: str) -> str:
    if chart in CATEGORICAL:
        return "categorical"
    if chart in PARTS_OF_WHOLE:
        return "parts"
    if chart in POINTS:
        return "points"
    return "matrix" if chart == "heatmap" or chart in charts.MATRICES else charts.CHARTS[chart]["shape"] if chart in charts.CHARTS else chart


def _parts(obj: dict, nested: bool) -> list[dict]:
    seq = _first(obj, "items", "data", "slices", "segments", "parts", "values", "categories", "stages", "itens",
                 "dados", "fatias")
    out = []
    if isinstance(seq, list) and seq and all(isinstance(x, dict) for x in seq):
        for x in seq[:40]:
            label = _label_of(x)
            value = num(_first(x, *_VALUE_KEYS))
            children = _first(x, "children", "items", "parts", "sub", "subitems") if nested else None
            kids = []
            if isinstance(children, list):
                for c in children[:12]:
                    if isinstance(c, dict):
                        cl, cv = _label_of(c), num(_first(c, *_VALUE_KEYS))
                        if cl and cv is not None and cv >= 0:
                            kids.append({"label": clean(cl, 32), "value": cv})
            if value is None and kids:
                value = sum(k["value"] for k in kids)
            if label and value is not None and value >= 0:
                item = {"label": clean(label, 32), "value": value}
                if kids:
                    item["children"] = _dedupe_items(kids)
                out.append(item)
    if not out:
        cats, series = table(obj)
        if cats and series:
            out = [{"label": clean(c, 32), "value": v} for c, v in zip(cats, series[0][1])
                   if c and v is not None and v >= 0][:40]
    return _dedupe_items(out)


def _dedupe_items(items: list[dict]) -> list[dict]:
    merged: dict[str, dict] = {}
    for item in items:
        if item["label"] in merged:
            merged[item["label"]]["value"] += item["value"]
        else:
            merged[item["label"]] = dict(item)
    return list(merged.values())


def _point(p: Any) -> Optional[dict]:
    if isinstance(p, (list, tuple)) and len(p) in (2, 3):
        x, y = num(p[0]), num(p[1])
        out = {"x": x, "y": y}
        if len(p) == 3 and num(p[2]) is not None:
            out["size"] = num(p[2])
    elif isinstance(p, dict):
        out = {"x": num(_first(p, "x", "x_value", "xvalue", "a")), "y": num(_first(p, "y", "y_value", "yvalue", "b",
                                                                                  "value"))}
        size = num(_first(p, "size", "r", "radius", "z", "weight", "population", "tamanho"))
        if size is not None:
            out["size"] = size
        label = clean(_first(p, "label", "name", "title", "country", "id"), 32)
        if label:
            out["label"] = label
    else:
        return None
    return out if out["x"] is not None and out["y"] is not None else None


def _groups(obj: dict, chart: str) -> list[dict]:
    seq = _first(obj, "groups", "series", "datasets", "grupos")
    groups = []
    if isinstance(seq, dict):
        seq = [{"name": k, "points": v} for k, v in seq.items()]
    if isinstance(seq, list) and seq and all(isinstance(g, dict) for g in seq) and \
            any(isinstance(_first(g, "points", "data", "values"), list) for g in seq):
        for i, g in enumerate(seq[:6]):
            pts = [q for q in (_point(p) for p in (_first(g, "points", "data", "values") or [])[:600]) if q]
            if pts:
                groups.append({"name": clean(_first(g, "name", "label", "title") or f"Group {i + 1}", 32), "points": pts})
    if not groups:
        pts_raw = _first(obj, "points", "data", "values", "pontos", "dados")
        if isinstance(pts_raw, list):
            pts = [q for q in (_point(p) for p in pts_raw[:600]) if q]
            if pts:
                groups = [{"name": clean(_first(obj, "series_name", "title") or "Data", 32), "points": pts}]
        xs, ys = _first(obj, "x", "x_values"), _first(obj, "y", "y_values")
        if not groups and isinstance(xs, list) and isinstance(ys, list):
            pts = [{"x": num(a), "y": num(b)} for a, b in zip(xs, ys) if num(a) is not None and num(b) is not None]
            if pts:
                groups = [{"name": "Data", "points": pts[:200]}]
    if chart == "bubble":
        for g in groups:
            g["points"] = [p for p in g["points"] if "size" in p and p["size"] >= 0]
        groups = [g for g in groups if g["points"]]
    names = _dedupe([g["name"] for g in groups], 32)
    for g, n in zip(groups, names):
        g["name"] = n
    return groups


def _boxes(obj: dict) -> list[dict]:
    seq = _first(obj, "boxes", "groups", "data", "items", "series", "caixas")
    out = []
    if isinstance(seq, dict):
        seq = [{"label": k, "samples": v} if isinstance(v, list) else dict(v, label=k) for k, v in seq.items()
               if isinstance(v, (list, dict))]
    for i, b in enumerate(seq[:20] if isinstance(seq, list) else []):
        if not isinstance(b, dict):
            continue
        label = clean(_label_of(b) or f"Group {i + 1}", 32)
        samples = _first(b, "samples", "values", "data", "observations")
        stats = None
        if isinstance(samples, list) and len(samples) >= 3:
            nums = [v for v in (num(x) for x in samples) if v is not None]
            if len(nums) >= 3:
                stats = templates.quartiles(nums)
        if stats is None:
            vals = [num(_first(b, *keys)) for keys in (("min", "minimum", "low", "lower_whisker"),
                                                       ("q1", "lower_quartile", "p25", "first_quartile"),
                                                       ("median", "q2", "p50", "mediana"),
                                                       ("q3", "upper_quartile", "p75", "third_quartile"),
                                                       ("max", "maximum", "high", "upper_whisker"))]
            if any(v is None for v in vals):
                continue
            vals = sorted(vals)                       # a swapped pair is still the same five numbers
            stats = dict(zip(("min", "q1", "median", "q3", "max"), vals))
        out.append({"label": label, **stats})
    return out


def _matrix(obj: dict) -> Optional[dict]:
    m = _first(obj, "matrix", "heatmap", "grid")
    m = m if isinstance(m, dict) else obj
    xs = _first(m, "x", "columns", "x_labels", "cols", "colunas")
    ys = _first(m, "y", "rows", "y_labels", "linhas")
    values = _first(m, "values", "data", "z", "cells", "valores")
    if isinstance(values, list) and values and all(isinstance(r, dict) for r in values):
        # cells: [{"x": "Mon", "y": "AM", "value": 3}]
        cells = [(clean(_first(c, "x", "column", "col"), 24), clean(_first(c, "y", "row"), 24),
                  num(_first(c, "value", "v", "z"))) for c in values]
        xs = list(dict.fromkeys(c[0] for c in cells if c[0]))
        ys = list(dict.fromkeys(c[1] for c in cells if c[1]))
        grid = {(a, b): v for a, b, v in cells}
        values = [[grid.get((x, y)) for x in xs] for y in ys]
    if not (isinstance(xs, list) and isinstance(ys, list) and isinstance(values, list)):
        return None
    xs = [clean(x, 24) for x in xs[:30]]
    ys = [clean(y, 24) for y in ys[:30]]
    rows, kept = [], []
    for y, row in zip(ys, values):
        if not isinstance(row, list):
            return None
        full = _complete([num(v) for v in row[:len(xs)]] + [None] * (len(xs) - len(row[:len(xs)])))
        if full is not None:                     # a row with a missing cell is left out, not guessed
            rows.append(full)
            kept.append(y)
    if not rows or not xs:
        return None
    return {"x": _dedupe(xs, 24), "y": _dedupe(kept, 24), "values": rows}


def _links(obj: dict) -> list[dict]:
    seq = _first(obj, "links", "flows", "edges", "connections", "fluxos")
    out, seen = [], set()
    for raw in seq[:80] if isinstance(seq, list) else []:
        if isinstance(raw, (list, tuple)) and len(raw) == 3:
            a, b, v = raw
        elif isinstance(raw, dict):
            a = _first(raw, "source", "from", "origin", "src", "de")
            b = _first(raw, "target", "to", "destination", "dst", "para")
            v = _first(raw, "value", "amount", "weight", "flow", "valor")
        else:
            continue
        a, b, v = clean(a, 32), clean(b, 32), num(v)
        if a and b and a != b and v is not None and v >= 0 and (a, b) not in seen:
            seen.add((a, b))
            out.append({"source": a, "target": b, "value": v})
    # Drop links that would close a loop (a sankey must flow one way), keeping the earlier ones.
    kept: list[dict] = []
    for link in out:
        reach = {link["target"]}
        frontier = [link["target"]]
        while frontier:
            n = frontier.pop()
            for k in kept:
                if k["source"] == n and k["target"] not in reach:
                    reach.add(k["target"])
                    frontier.append(k["target"])
        if link["source"] not in reach:
            kept.append(link)
    return kept[:60]


def _bar_race(obj: dict, spec: dict) -> dict:
    cats = _first(obj, "categories", "labels", "names", "bars")
    frames = _first(obj, "frames", "steps", "years", "periods", "snapshots")
    if isinstance(frames, dict):
        frames = [{"label": k, "values": v} for k, v in frames.items()]
    if isinstance(cats, list) and isinstance(frames, list):
        cats = [clean(c, 32) for c in cats[:30] if not isinstance(c, (dict, list))]
        built = []
        for f in frames[:40]:
            if not isinstance(f, dict):
                continue
            label = clean(_first(f, "label", "year", "date", "period", "name", "time"), 24)
            vals = _first(f, "values", "data")
            if isinstance(vals, dict):
                vals = [vals.get(c) for c in cats]
            if label and isinstance(vals, list):
                full = _complete([num(v) for v in vals[:len(cats)]] + [None] * (len(cats) - len(vals[:len(cats)])))
                if full:                         # a frame with a gap is skipped
                    built.append({"label": label, "values": full})
        if cats and len(built) >= 2:
            spec["categories"] = _dedupe(cats, 32)
            spec["frames"] = built
            return spec
    # A plain time table (categories = time, series = competitors) pivots into frames.
    tcats, series = table(obj)
    if tcats and len(series) >= 2:
        frames = [{"label": clean(c, 24), "values": [v[i] for _, v in series]} for i, c in enumerate(tcats[:40])]
        frames = [f for f in frames if all(x is not None for x in f["values"])]
        if len(frames) >= 2:
            spec["categories"] = _dedupe([n for n, _ in series], 32)
            spec["frames"] = frames
    return spec


# -- graphs ------------------------------------------------------------------------------------
SHAPE_ALIASES = {"process": ["process", "step", "action", "task", "rectangle", "box", "processo", "acao"],
                 "decision": ["decision", "diamond", "condition", "if", "check", "question", "choice", "branch",
                              "decisao", "condicao"],
                 "start": ["start", "begin", "terminal", "oval", "entry", "inicio", "comeco"],
                 "end": ["end", "stop", "finish", "exit", "done", "return", "fim", "final"],
                 "data": ["data", "io", "input", "output", "parallelogram", "read", "print", "entrada", "saida", "dados"],
                 "note": ["note", "comment", "annotation", "nota", "comentario"]}
LAYOUTS = {"flowchart": "flow", "cycle": "cycle", "hierarchy": "tree", "mind_map": "radial", "network": "network",
           "process": "flow"}


def normalize_graph(obj: dict, type_id: str = "flowchart", *, question: str = "", pt: bool = False,
                    title: str = "", summary: str = "") -> dict:
    """A diagram: aliases (steps/items, name/description, from/to/links, [a, b] pairs), ids made valid and
    unique, text clipped, self-links and duplicate or dangling edges removed. When the model listed
    ordered steps but no connections, a flowchart/cycle chains them in that order and a hierarchy
    or mind map hangs them from the first node: the structure the model's list already states."""
    nodes_in = _first(obj, "nodes", "steps", "items", "stages", "parts", "boxes", "elements", "etapas", "passos") or []
    edges_in = _first(obj, "edges", "links", "connections", "arrows", "transitions", "flows", "conexoes") or []
    if isinstance(nodes_in, dict):
        nodes_in = [{"id": k, **(v if isinstance(v, dict) else {"label": v})} for k, v in nodes_in.items()]
    nodes, ref = [], {}
    pending_children: list[tuple[str, Any]] = []
    for raw in nodes_in if isinstance(nodes_in, list) else []:
        if isinstance(raw, str):
            raw = {"label": raw}
        if not isinstance(raw, dict):
            continue
        label = _first(raw, "label", "name", "title", "text", "step", "nome") or raw.get("id")
        if not label or isinstance(label, (dict, list)):
            continue
        detail = _first(raw, "detail", "details", "description", "desc", "summary", "role", "explanation",
                        "info", "descricao") or label
        base = slug(raw.get("id") or label)
        node_id, n = base, 2
        while any(x["id"] == node_id for x in nodes):
            node_id = f"{base[:29]}_{n}"
            n += 1
        node = {"id": node_id, "label": clean(label, 30), "detail": clean(detail, 200) or clean(label, 200)}
        shape = fuzzy(_first(raw, "shape", "type", "kind", "tipo"), SHAPE_ALIASES)
        if shape and shape != "process":
            node["shape"] = shape
        group = clean(_first(raw, "group", "category", "lane", "grupo"), 24)
        if group:
            node["group"] = group
        nodes.append(node)
        for key in (raw.get("id"), label):
            if key is not None and not isinstance(key, (dict, list)):
                ref.setdefault(str(key), node_id)
                ref.setdefault(str(key).lower().strip(), node_id)
                ref.setdefault(slug(key), node_id)
        for key in ("next", "to", "children", "leads_to", "targets", "then"):
            if key in raw:
                pending_children.append((node_id, raw[key]))
        if len(nodes) >= 60:                    # over 20 is refused later (repair), never silently cut here
            break
    edges, seen = [], set()

    def add(a, b, label=None):
        a = ref.get(str(a), ref.get(str(a).lower().strip(), ref.get(slug(a)))) if a is not None else None
        b = ref.get(str(b), ref.get(str(b).lower().strip(), ref.get(slug(b)))) if b is not None else None
        if a and b and a != b and (a, b) not in seen and len(edges) < 36:
            seen.add((a, b))
            edge = {"source": a, "target": b}
            lab = clean(label, 24)
            if lab:
                edge["label"] = lab
            edges.append(edge)

    for raw in edges_in if isinstance(edges_in, list) else []:
        if isinstance(raw, (list, tuple)) and len(raw) in (2, 3):
            add(raw[0], raw[1], raw[2] if len(raw) == 3 else None)
        elif isinstance(raw, dict):
            a = _first(raw, "source", "from", "src", "start", "origin", "de", "parent")
            b = _first(raw, "target", "to", "dst", "end", "destination", "para", "child")
            add(a, b, _first(raw, "label", "condition", "text", "when", "rotulo"))
        elif isinstance(raw, str):
            m = re.match(r"\s*(.+?)\s*(?:->|→|=>|-->)\s*(.+?)\s*$", raw)
            if m:
                add(m.group(1), m.group(2))
    for src, targets in pending_children:
        for tgt in targets if isinstance(targets, list) else [targets]:
            if isinstance(tgt, dict):
                add(src, _first(tgt, "id", "target", "to", "label"), _first(tgt, "label", "condition"))
            elif tgt is not None:
                add(src, tgt)
    ids = [n["id"] for n in nodes]
    if not edges and len(ids) >= 2:
        if type_id in ("hierarchy", "mind_map"):
            for b in ids[1:]:
                add(ids[0], b)
        elif type_id != "network":
            for a, b in zip(ids, ids[1:]):
                add(a, b)
            if type_id == "cycle" and len(ids) >= 3:
                add(ids[-1], ids[0])
    t, s = _head(obj, title or question or ("Diagrama" if pt else "Diagram"),
                 summary or ("Selecione uma etapa para ver os detalhes." if pt else "Select a step to see its details."))
    spec = {"version": 2, "kind": "graph", "title": t, "summary": s, "nodes": nodes, "edges": edges}
    layout = LAYOUTS.get(type_id)
    if layout:
        spec["layout"] = layout
    if type_id != "flowchart":
        for n in nodes:
            n.pop("shape", None)
    return spec


# -- geography ---------------------------------------------------------------------------------
def _latlon(m: dict) -> tuple[Optional[float], Optional[float]]:
    coords = _first(m, "coords", "coordinates", "position", "latlon", "location")
    if isinstance(coords, (list, tuple)) and len(coords) == 2:
        return _deg(coords[0], "NS"), _deg(coords[1], "EW")
    if isinstance(coords, dict):
        m = coords
    return _deg(_first(m, "lat", "latitude"), "NS"), _deg(_first(m, "lon", "lng", "long", "longitude"), "EW")


def _deg(value: Any, axis: str) -> Optional[float]:
    if value is None:
        return None
    v = num(value)
    if v is None:
        return None
    if isinstance(value, str) and re.search(r"\b[SW]\b|[\d°º]\s*[SW]\b", value.upper()):
        v = -abs(v)
    lim = 90 if axis == "NS" else 180
    return v if -lim <= v <= lim else None


_CAPITAL_BY_NAME = {geo._fold(city): (city, lat, lon) for city, lat, lon in geo.CAPITALS.values()}


def normalize_geo(obj: dict, kind: str = "globe", *, pt: bool = False, title: str = "", summary: str = "",
                  source: Optional[str] = None) -> dict:
    t, s = _head(obj, title, summary or ("Selecione um país ou local." if pt else "Select a country or place."))
    spec: dict = {"version": 2, "kind": kind, "title": t, "summary": s}
    seq = _first(obj, "countries", "regions", "highlight", "highlights", "paises", "items", "data")
    if isinstance(seq, (str, dict)):
        seq = [seq]
    countries_, has_value = [], False
    for raw in seq[:60] if isinstance(seq, list) else []:
        if isinstance(raw, dict):
            cid = geo.resolve(_first(raw, "id", "iso", "code", "iso3", "iso_a3", "name", "country", "label", "pais"))
            if cid is None:
                cid = geo.resolve(_first(raw, "name", "country", "label", "pais"))
            label = clean(_first(raw, "label", "name", "country") or (geo.name(cid) if cid else ""), 40)
            detail = clean(_first(raw, "detail", "description", "info", "note", "descricao"), 200)
            value = num(_first(raw, "value", "amount", "count", "valor"))
        else:
            cid, label, detail, value = geo.resolve(raw), "", "", None
        if not cid or any(c["id"] == cid for c in countries_):
            continue
        if not label or re.fullmatch(r"[A-Z]{2,3}|\d{3}", label):
            label = geo.name(cid)
        entry = {"id": cid, "label": label}
        if detail:
            entry["detail"] = detail
        if value is not None:
            entry["value"] = value
            has_value = True
        countries_.append(entry)
    if countries_:
        spec["countries"] = countries_
    markers = []
    for raw in (_first(obj, "markers", "places", "cities", "points", "locations", "locais", "cidades") or [])[:80 if kind == "map" else 30]:
        if isinstance(raw, str):
            raw = {"label": raw}
        if not isinstance(raw, dict):
            continue
        label = clean(_first(raw, "label", "name", "city", "place", "nome"), 40)
        lat, lon = _latlon(raw)
        if lat == 0 and lon == 0:
            lat = lon = None                     # "0, 0" is a placeholder, not a place (open sea off Africa)
        if (lat is None or lon is None) and label and geo._fold(label) in _CAPITAL_BY_NAME:
            _, lat, lon = _CAPITAL_BY_NAME[geo._fold(label)]
        if (lat is None or lon is None) and label and geo.resolve(label) in geo.CAPITALS:
            label, lat, lon = geo.CAPITALS[geo.resolve(label)]   # a country named as a place: its capital
        if label and lat is not None and lon is not None:
            mk = {"lat": round(lat, 4), "lon": round(lon, 4), "label": label}
            detail = clean(_first(raw, "detail", "description", "info"), 200)
            if detail:
                mk["detail"] = detail
            weight = num(_first(raw, "value", "amount", "count", "magnitude", "valor")) if kind == "map" else None
            if weight is not None:
                mk["value"] = weight
            markers.append(mk)
    shown = {c["id"] for c in spec.get("countries", [])}
    markers = [m for m in markers if geo.resolve(m["label"]) not in shown or geo._fold(m["label"]) in _CAPITAL_BY_NAME]
    if markers:                       # a marker named after a highlighted country adds nothing (and was often misplaced)
        spec["markers"] = markers
    arcs = []
    for raw in (_first(obj, "arcs", "routes", "connections", "flights", "rotas") or [])[:20]:
        if not isinstance(raw, dict):
            continue
        ends = []
        for side in (("from", "source", "origin", "de"), ("to", "target", "destination", "para")):
            v = _first(raw, *side)
            pos = None
            if isinstance(v, dict):
                pos = _latlon(v)
            elif isinstance(v, (list, tuple)) and len(v) == 2:
                pos = (_deg(v[0], "NS"), _deg(v[1], "EW"))
            elif isinstance(v, str):
                if geo._fold(v) in _CAPITAL_BY_NAME:
                    pos = _CAPITAL_BY_NAME[geo._fold(v)][1:]
                else:
                    cid = geo.resolve(v)
                    if cid in geo.CAPITALS:
                        pos = geo.CAPITALS[cid][1:]
            ends.append(pos)
        flat = {"from_lat": num(raw.get("from_lat")), "from_lon": num(raw.get("from_lon")),
                "to_lat": num(raw.get("to_lat")), "to_lon": num(raw.get("to_lon"))}
        if ends[0] and ends[1] and None not in ends[0] and None not in ends[1]:
            flat = {"from_lat": ends[0][0], "from_lon": ends[0][1], "to_lat": ends[1][0], "to_lon": ends[1][1]}
        if all(v is not None for v in flat.values()) and abs(flat["from_lat"]) <= 90 and abs(flat["to_lat"]) <= 90 \
                and abs(flat["from_lon"]) <= 180 and abs(flat["to_lon"]) <= 180:
            label = clean(_first(raw, "label", "name"), 24)
            if label:
                flat["label"] = label
            arcs.append(flat)
    if arcs:
        spec["arcs"] = arcs
    unit = clean(_first(obj, "unit", "units"), 16)
    if unit:
        spec["unit"] = unit
    if has_value or source:
        spec["source"] = clean(source or MODEL_SOURCE[pt], 96)
    return spec


# -- scenes, simulations, infographics ------------------------------------------------------------
SIM_ALIASES = {"double_slit": ["double slit", "two slit", "young", "interference", "diffraction", "fenda dupla",
                               "dupla fenda", "slit"],
               "pendulum": ["pendulum", "pendulo", "swing"],
               "projectile": ["projectile", "trajectory", "ballistic", "throw", "cannon", "projetil", "lancamento"],
               "vectorscope": ["vectorscope", "lissajous", "oscilloscope", "xy scope", "osciloscopio"],
               "harmonics": ["harmonics", "fourier", "fourier series", "square wave", "harmonicos", "epicycles"],
               "spring": ["spring", "mass spring", "hooke", "oscillator", "harmonic oscillator", "mola"],
               "wave": ["wave", "standing wave", "waves", "onda", "ondas", "onda estacionaria", "string vibration"]}
SIM_PARAM_ALIASES = {"wavelength": ("wavelength", "lambda", "λ", "comprimento de onda"),
                     "separation": ("separation", "slit_separation", "d", "distance", "spacing", "separacao"),
                     "slits": ("slits", "slit_count", "number_of_slits", "fendas"),
                     "length": ("length", "l", "rope", "comprimento"), "gravity": ("gravity", "g", "gravidade"),
                     "damping": ("damping", "friction", "drag", "amortecimento"),
                     "angle": ("angle", "theta", "launch_angle", "angulo"),
                     "speed": ("speed", "v", "velocity", "initial_speed", "v0", "velocidade"),
                     "freq_x": ("freq_x", "fx", "a", "x_frequency"), "freq_y": ("freq_y", "fy", "b", "y_frequency"),
                     "phase": ("phase", "delta", "fase"), "harmonics": ("harmonics", "n", "terms", "harmonicos"),
                     "mass": ("mass", "m", "massa"), "stiffness": ("stiffness", "k", "spring_constant", "rigidez"),
                     "amplitude": ("amplitude", "a0"), "frequency": ("frequency", "f", "freq", "frequencia")}


def sim_params(sim: str, raw: Any) -> dict:
    """Named parameters clamped into the schema ranges (out-of-range values are clamped, not refused)."""
    from .spec import branch

    ranges = branch("sim")["properties"]["params"]["properties"]
    out = {}
    if isinstance(raw, dict):
        for name, aliases in SIM_PARAM_ALIASES.items():
            v = bounded(_first(raw, *aliases), ranges[name]["minimum"], ranges[name]["maximum"])
            if v is not None:
                out[name] = round(v, 4)
    if "slits" in out:
        out["slits"] = 1 if out["slits"] < 1.5 else 2
    if "harmonics" in out:
        out["harmonics"] = round(out["harmonics"])
    return out


def normalize_scene(obj: dict, scene: str, *, pt: bool = False, question: str = "", title: str = "",
                    summary: str = "") -> Optional[dict]:
    if scene == "molecule":
        return normalize_molecule(obj, pt=pt, question=question)
    if scene == "model":
        return normalize_model(obj, pt=pt, title=title, summary=summary)
    if scene == "surface":
        return normalize_surface(obj, pt=pt, question=question)
    if scene == "solar_system":
        hl = _first(obj, "highlight", "planet", "focus", "selected")
        pid = templates.planet_in(str(hl)) if hl else templates.planet_in(question)
        return templates.solar_system(pid if pid in PLANETS else None, pt)
    if scene == "atom":
        z = templates.element(_first(obj, "element", "symbol", "atom", "name", "elemento", "protons", "z"))
        if z is None:
            z = templates.element_in(question)
        return templates.atom(z, pt) if z else None
    names = []
    for raw in (_first(obj, "shapes", "solids", "objects", "items", "formas") or [])[:6]:
        label = raw if isinstance(raw, str) else _first(raw, "shape", "type", "name", "label") if isinstance(raw, dict) \
            else None
        found = templates.shapes_in(str(label or ""))
        if found and found[0] not in names:
            names.append(found[0])
    if not names:
        names = templates.shapes_in(question)
    return templates.shapes(names, pt)


def normalize_molecule(obj: dict, *, pt: bool = False, question: str = "") -> Optional[dict]:
    """A molecule: a table molecule when the reply or the question names one (exact by construction),
    otherwise the model's atoms and bonds, checked against valence (raises VisualError for a repair)."""
    from .spec import VisualError

    name = clean(_first(obj, "name", "molecule", "title", "nome"), 40)
    formula = clean(_first(obj, "formula", "formula_text", "formula_molecular"), 24)
    key = chem.molecule_in(name) or chem.molecule_in(formula) or chem.molecule_in(question)
    if key:
        return chem.molecule(key, pt)
    atoms = _first(obj, "atoms", "elements", "atomos")
    bonds = _first(obj, "bonds", "links", "connections", "ligacoes") or []
    if not isinstance(atoms, list) or not atoms:
        return None
    try:
        atoms_, bonds_ = chem.from_model(name, atoms, bonds if isinstance(bonds, list) else [], formula)
    except chem.ChemError as exc:
        raise VisualError(str(exc)) from None
    have = chem.counts(atoms_)
    shown = formula if chem.formula_counts(formula) == have else chem.hill(have)
    note = ("Átomos e ligações descritos pelo modelo (valências conferidas); forma 3D aproximada." if pt else
            "Atoms and bonds as the model described them (valences checked); 3D shape approximated.")
    return chem.spec_for(atoms_, bonds_, name or shown, shown, note, pt)


def _vec3(value: Any, default: list[float], lo: float, hi: float) -> list[float]:
    if isinstance(value, dict):
        value = [_first(value, "x", "width", "w"), _first(value, "y", "height", "h"), _first(value, "z", "depth", "d")]
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        value = [value, value, value]
    if not isinstance(value, list):
        return list(default)
    out = []
    for k in range(3):
        v = num(value[k]) if k < len(value) else None
        out.append(round(min(hi, max(lo, v)), 4) if v is not None and math.isfinite(v) else default[k])
    return out


def normalize_model(obj: dict, *, pt: bool = False, title: str = "", summary: str = "") -> Optional[dict]:
    """A 3D object built from simple solids (typed parts only: shape, place, size, turn, colour, finish).
    The whole model is centred and scaled to a standard size, so any units the model used work."""
    from .spec import VisualError

    t, s = _head(obj, title, summary or ("Arraste para girar; selecione uma parte." if pt else
                                         "Drag to turn; select a part."))
    raw_parts = _first(obj, "parts", "objects", "shapes", "items", "components", "pecas", "partes") or []
    parts = []
    for i, raw in enumerate(raw_parts[:40] if isinstance(raw_parts, list) else []):
        if not isinstance(raw, dict):
            continue
        shape = fuzzy(_first(raw, "shape", "type", "geometry", "primitive", "forma"), templates.SHAPE_ALIASES)
        if shape is None:
            shape = fuzzy(_first(raw, "label", "name"), templates.SHAPE_ALIASES, "box")
        label = clean(_first(raw, "label", "name", "part", "nome") or shape.replace("_", " ").capitalize(), 32)
        part = {"shape": shape, "label": label or "Part",
                "position": _vec3(_first(raw, "position", "pos", "center", "centre", "at", "posicao"), [0, 0, 0],
                                  -1000, 1000),
                "size": _vec3(_first(raw, "size", "scale", "dimensions", "dims", "tamanho"), [1, 1, 1], 0.001, 1000),
                "color": templates.model_color(_first(raw, "color", "colour", "cor"), i)}
        rot = _first(raw, "rotation", "rotate", "rot", "angles", "rotacao")
        if rot is not None:
            r = _vec3(rot, [0, 0, 0], -720, 720)
            if any(r):
                part["rotation"] = [round(((v + 180) % 360) - 180, 2) for v in r]
        finish = fuzzy(_first(raw, "finish", "material", "surface", "acabamento"), templates.FINISH_ALIASES)
        if finish is None and isinstance(_first(raw, "color", "colour"), str):
            finish = fuzzy(_first(raw, "color", "colour"), templates.FINISH_ALIASES)   # "gold", "glass"
        if finish:
            part["finish"] = finish
        detail = clean(_first(raw, "detail", "description", "note", "descricao"), 160)
        if detail:
            part["detail"] = detail
        parts.append(part)
    if not parts:
        raise VisualError("The 3D model needs its parts (shape, position, size and colour for each).")
    for p in parts:
        if "detail" not in p:
            same = sum(1 for q in parts if q["label"] == p["label"])
            p["detail"] = templates.part_detail(p["shape"], p.get("finish"), same, pt)
    # centre on the ground at the origin and scale the largest extent to 6 units
    lo = [min(p["position"][k] - p["size"][k] / 2 for p in parts) for k in range(3)]
    hi = [max(p["position"][k] + p["size"][k] / 2 for p in parts) for k in range(3)]
    extent = max(hi[k] - lo[k] for k in range(3)) or 1.0
    scale = 6.0 / extent
    centre = [(lo[k] + hi[k]) / 2 for k in range(3)]
    for p in parts:
        p["position"] = [round((p["position"][k] - centre[k]) * scale, 3) for k in range(3)]
        p["size"] = [round(max(0.01, min(50.0, p["size"][k] * scale)), 3) for k in range(3)]
    spec = {"version": 2, "kind": "scene", "scene": "model", "title": t, "summary": s, "parts": parts}
    motion = fuzzy(_first(obj, "motion", "animation", "animate", "movimento"),
                   {"spin": ["spin", "rotate", "turn", "spinning", "girar", "rotating"],
                    "float": ["float", "hover", "bob", "flutuar"], "none": ["none", "static", "still", "nenhum"]})
    if motion and motion != "none":
        spec["motion"] = motion
    return spec


def normalize_surface(obj: dict, *, pt: bool = False, question: str = "") -> Optional[dict]:
    """z = f(x, y) from the model's formula (or the question's), sampled here."""
    from .spec import VisualError

    expr = _first(obj, "expression", "function", "formula", "equation", "z", "f")
    exprs = [str(expr)] if isinstance(expr, (str, int, float)) and not isinstance(expr, bool) else []
    exprs += templates.surface_expressions_in(question)
    lo, hi = num(_first(obj, "x_min", "xmin", "from")), num(_first(obj, "x_max", "xmax", "to"))
    ylo, yhi = num(_first(obj, "y_min", "ymin")), num(_first(obj, "y_max", "ymax"))
    if lo is None or hi is None:
        lo, hi = templates.range_in(question)
    for e in exprs:
        e = re.sub(r"^\s*(?:z|f\s*\(\s*x\s*,\s*y\s*\))\s*=\s*", "", e.strip())[:80]
        spec = templates.surface_plot(e, lo, hi, pt, clean(_first(obj, "title"), 72), ylo, yhi)
        if spec is not None:
            return spec
    if exprs:
        raise VisualError("The formula could not be read: write z as a function of x and y with + - * / ^, "
                          "parentheses and sin, cos, exp, sqrt, abs (for example \"sin(x) * cos(y)\").")
    return None


def normalize_stats(obj: dict, *, pt: bool = False, title: str = "", summary: str = "",
                    source: Optional[str] = None) -> dict:
    t, s = _head(obj, title, summary or ("Números principais." if pt else "Key numbers."))
    items = []
    for raw in (_first(obj, "items", "stats", "figures", "numbers", "kpis", "metrics", "data", "dados") or [])[:8]:
        if not isinstance(raw, dict):
            continue
        label = clean(_label_of(raw) or _first(raw, "metric", "stat"), 40)
        value_raw = _first(raw, "value", "number", "amount", "figure", "valor")
        value = num(value_raw)
        if not label or value is None:
            continue
        item = {"label": label, "value": value}
        unit = clean(_first(raw, "unit", "units", "suffix"), 12)
        if not unit and isinstance(value_raw, str):
            if "%" in value_raw:
                unit = "%"
            else:
                m = re.search(r"[$€£¥]|R\$", value_raw)
                unit = m.group(0) if m else ""
        if unit:
            item["unit"] = unit
        delta = num(_first(raw, "delta", "change", "variation", "variacao"))
        if delta is not None:
            item["delta"] = delta
        detail = clean(_first(raw, "detail", "description", "note", "context"), 200)
        if detail:
            item["detail"] = detail
        if not any(x["label"] == label for x in items):
            items.append(item)
    return {"version": 2, "kind": "stats", "title": t, "summary": s, "items": items,
            "source": clean(source or MODEL_SOURCE[pt], 96)}


def _date_key(text: str) -> Optional[float]:
    m = re.search(r"(-?\d{1,4})\s*(BC|BCE|a\.?\s?C\.?)?", text or "", re.I)
    if not m:
        return None
    year = float(m.group(1))
    return -year if m.group(2) else year


def normalize_timeline(obj: dict, *, pt: bool = False, title: str = "", summary: str = "") -> dict:
    t, s = _head(obj, title, summary or ("Selecione um evento." if pt else "Select an event."))
    events = []
    for raw in (_first(obj, "events", "items", "milestones", "timeline", "steps", "eventos", "marcos") or [])[:16]:
        if not isinstance(raw, dict):
            continue
        date = clean(_first(raw, "date", "year", "when", "time", "period", "data", "ano"), 24)
        label = clean(_first(raw, "label", "title", "event", "name", "what", "evento", "titulo"), 40)
        detail = clean(_first(raw, "detail", "description", "details", "summary", "descricao"), 200)
        if date and label:
            events.append({"date": date, "label": label, "detail": detail or label})
    keys = [_date_key(e["date"]) for e in events]
    if events and all(k is not None for k in keys):
        events = [e for _, e in sorted(zip(keys, events), key=lambda p: p[0])]
    return {"version": 2, "kind": "timeline", "title": t, "summary": s, "events": events}


def _cell(v: Any) -> str:
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, list):
        v = ", ".join(str(x) for x in v if not isinstance(x, (dict, list)))
    return clean(v, 60) or "–"


def normalize_compare(obj: dict, *, pt: bool = False, title: str = "", summary: str = "") -> dict:
    t, s = _head(obj, title, summary or ("Selecione uma linha." if pt else "Select a row."))
    cols = _first(obj, "columns", "headers", "options", "subjects", "compare", "colunas", "opcoes")
    rows_in = _first(obj, "rows", "criteria", "aspects", "features", "items", "linhas", "criterios") or []
    cols = [clean(c if not isinstance(c, dict) else _label_of(c), 24) for c in cols[:4]] if isinstance(cols, list) else []
    rows = []
    for raw in rows_in[:12] if isinstance(rows_in, list) else []:
        if isinstance(raw, list) and len(raw) >= 2:
            label, values = raw[0], raw[1:]
        elif isinstance(raw, dict):
            label = _first(raw, "label", "criterion", "aspect", "feature", "name", "criterio")
            values = _first(raw, "values", "cells", "valores")
            if values is None and cols:
                lower = {str(k).lower().strip(): v for k, v in raw.items()}
                values = [lower.get(c.lower()) for c in cols]
        else:
            continue
        if isinstance(values, dict):
            if not cols:
                cols = [clean(k, 24) for k in list(values)[:4]]
            lower = {str(k).lower().strip(): v for k, v in values.items()}
            values = [lower.get(c.lower()) for c in cols]
        label = clean(label, 32)
        if label and isinstance(values, list):
            rows.append({"label": label, "values": [_cell(v) for v in values]})
    width = len(cols) if cols else max((len(r["values"]) for r in rows), default=0)
    if not cols:
        cols = [f"Option {i + 1}" for i in range(width)]
    for r in rows:
        r["values"] = (r["values"] + ["–"] * width)[:width]
    seen, unique = set(), []
    for r in rows:
        if r["label"] not in seen:
            seen.add(r["label"])
            unique.append(r)
    return {"version": 2, "kind": "compare", "title": t, "summary": s, "columns": _dedupe(cols, 24), "rows": unique}


def normalize_proportion(obj: dict, *, pt: bool = False, title: str = "", summary: str = "",
                         source: Optional[str] = None) -> dict:
    t, s = _head(obj, title, summary or ("Cada quadrado é 1%." if pt else "Each square is 1%."))
    raw_items = _first(obj, "items", "data", "parts", "values", "itens") or []
    if isinstance(raw_items, dict):
        raw_items = [{"label": k, "value": v} for k, v in raw_items.items()]
    parsed = []
    for raw in raw_items[:4] if isinstance(raw_items, list) else []:
        if not isinstance(raw, dict):
            continue
        label = clean(_label_of(raw), 40)
        v = _first(raw, "value", "percent", "percentage", "share", "fraction", "valor")
        value = num(v)
        if label and value is not None:
            parsed.append([label, value, clean(_first(raw, "detail", "description"), 200)])
    if parsed and all(0 <= p[1] <= 1 for p in parsed) and not any(isinstance(r, dict) and isinstance(
            _first(r, "value", "percent"), str) and "%" in str(_first(r, "value", "percent")) for r in raw_items):
        for p in parsed:
            p[1] *= 100                               # fractions given as 0..1
    items = []
    for label, value, detail in parsed:
        if 0 <= value <= 100:
            item = {"label": label, "value": round(value, 2)}
            if detail:
                item["detail"] = detail
            items.append(item)
    spec = {"version": 2, "kind": "proportion", "title": t, "summary": s, "items": items}
    spec["source"] = clean(source or MODEL_SOURCE[pt], 96)
    return spec


def normalize_function(obj: dict, *, pt: bool = False, question: str = "") -> Optional[dict]:
    exprs = _first(obj, "expressions", "functions", "expression", "function", "equation", "equations", "formula", "y")
    if isinstance(exprs, str):
        exprs = [exprs]
    exprs = [str(e) for e in exprs if isinstance(e, (str, int, float))] if isinstance(exprs, list) else []
    good = []
    for e in exprs[:6]:
        try:
            templates.compile_expr(e)
            good.append(re.sub(r"^\s*(?:y|f\s*\(\s*x\s*\))\s*=\s*", "", e.strip())[:60])
        except templates.ExprError:
            continue
    if not good:
        good = templates.expressions_in(question)
    lo, hi = num(_first(obj, "x_min", "xmin", "from", "start")), num(_first(obj, "x_max", "xmax", "to", "end"))
    if lo is None or hi is None:
        lo, hi = templates.range_in(question)
    spec = templates.function_plot(good, lo, hi, pt) if good else None
    if spec is not None:
        title = clean(_first(obj, "title"), 72)
        if title:
            spec["title"] = title
    return spec


_OWN_KINDS = ("dynamics", "math", "motion", "lesson", "logic", "sheet", "calendar", "space", "system")


def normalize(type_id: str, obj: Any, *, pt: bool = False, question: str = "", title: str = "",
              summary: str = "", source: Optional[str] = None, illustrative: bool = False) -> Optional[dict]:
    """Dispatch on the catalog type. Returns a candidate spec (to be validated) or None."""
    from .catalog import CATALOG

    if not isinstance(obj, dict):
        obj = {"items": obj} if isinstance(obj, list) else {}
    entry = CATALOG.get(type_id)
    if entry is None:
        return None
    kind = entry["kind"]
    if kind in _OWN_KINDS:
        from . import kind_normalize
        return kind_normalize.normalize(kind, obj, pt=pt, question=question, title=title, summary=summary, source=source, illustrative=illustrative)
    if kind == "graph":
        return normalize_graph(obj, type_id, question=question, pt=pt, title=title, summary=summary)
    if kind == "plot":
        if type_id == "function":
            return normalize_function(obj, pt=pt, question=question)
        return normalize_plot(obj, entry["chart"], pt=pt, source=source, illustrative=illustrative,
                              title=title, summary=summary)
    if kind in ("globe", "map"):
        return normalize_geo(obj, kind, pt=pt, title=title, summary=summary, source=source)
    if kind == "scene":
        return normalize_scene(obj, entry["scene"], pt=pt, question=question, title=title, summary=summary)
    if kind == "sim":
        params = sim_params(entry["sim"], _first(obj, "params", "parameters") or obj)
        waveform = fuzzy(_first(obj, "waveform", "wave", "shape"),
                         {"square": ["square", "quadrada"], "sawtooth": ["sawtooth", "saw", "dente de serra"],
                          "triangle": ["triangle", "triangular"]})
        return templates.simulation(entry["sim"], params, pt, waveform)
    if kind == "orbit":
        from .planner import orbit_spec
        return orbit_spec(bounded(_first(obj, "speed"), 0.65, 1.35) or 1.0,
                          bounded(_first(obj, "gravity"), 0.65, 1.5) or 1.0, pt)
    if kind == "stats":
        return normalize_stats(obj, pt=pt, title=title, summary=summary, source=source)
    if kind == "timeline":
        return normalize_timeline(obj, pt=pt, title=title, summary=summary)
    if kind == "compare":
        return normalize_compare(obj, pt=pt, title=title, summary=summary)
    if kind == "proportion":
        return normalize_proportion(obj, pt=pt, title=title, summary=summary, source=source)
    return None
