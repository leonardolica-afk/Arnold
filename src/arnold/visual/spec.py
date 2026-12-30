"""Visual specifications: the schema, the strict validator and small helpers.

A visual is data, as defined by ``visual.schema.json`` next to this file (the same schema the stage
page validates again before drawing). Version 1 kinds: ``graph``, ``chart``, ``orbit``. Version 2
adds ``plot`` (80 chart types), ``globe``, ``map``, ``scene`` (solar system, 3D shapes, atom),
``sim`` (interactive physics), ``stats``, ``timeline``, ``compare``, ``proportion`` and ``board``
(2 to 4 of those panels shown together). The newer kinds (``lab``, ``dynamics``, ``math``, ``motion``,
``lesson``, ``logic``, ``sheet``, ``calendar``) keep their rules in ``kinds.py``.

``checked_proposal`` is the only way a spec reaches the screen. It rejects, rather than repairs:
unknown keys, wrong types, out-of-range or non-finite numbers, markup and control characters,
URLs, duplicate ids or categories, dangling or repeated edges, self-loops, series whose length
does not match their categories, cyclic flows, unknown countries or planets, and anything over the
size limit. Nothing executable can be expressed: no code, renderer options, shaders, file paths,
URLs or callbacks. Repairs of a model's imperfect output happen before, in ``normalize``.
"""
from __future__ import annotations

import copy
import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import charts, kinds

SCHEMA_PATH = Path(__file__).with_name("visual.schema.json")
COUNTRIES_PATH = Path(__file__).with_name("countries.json")
MAX_BYTES = 65536
MAX_BOARD_BYTES = 196608
KINDS = ("graph", "chart", "orbit", "plot", "globe", "map", "scene", "sim", "stats", "timeline", "compare",
         "proportion", "code", "image", *kinds.KINDS, "board")
PANEL_KINDS = tuple(k for k in KINDS if k not in ("board", "image", *kinds.SINGLE))
_URLISH = re.compile(r"\b[a-z][a-z0-9+.-]{1,15}://|\bjavascript:|\bdata:[a-z]+/", re.I)
# A line of a code panel ("x-verbatim" in the schema) is shown as written, as text (the page never runs or
# links it): indentation, "<" and URLs in strings are kept; control characters other than a tab are not.
_CONTROL = re.compile(r"[\x00-\x08\x0A-\x1F\x7F]")
# The page typesets TeX with KaTeX (links and HTML off); commands that define, load or link are refused here too.
_NOT_PLAIN = re.compile(r"[<>\x00-\x1F\x7F]")
_ANY_CONTROL = re.compile(r"[\x00-\x1F\x7F]")
_TEX_BAD = re.compile(r"\\(?:href|url|html\w*|includegraphics|def|gdef|edef|xdef|let|futurelet|global|newcommand|renewcommand|"
                      r"providecommand|csname|char|input|write|require)(?![A-Za-z])")
_FORMULA = re.compile(r"[A-Za-z0-9_ .,+\-*/^()|<>=!&~'²³·×÷√−–≤≥≠¬∧∨⊕→↔⇒⇔\u0370-\u03ff]*")
_VALUE_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,23}")

# Plot types by the data they need (mirrors r_chart.js); the newer ones are described in charts.py.
CATEGORICAL = ("bar", "bar_horizontal", "bar_grouped", "bar_stacked", "line", "area", "area_stacked", "combo",
               "histogram", "radar", "waterfall", "pareto", "polar_bar", "dumbbell", *charts.TABLE)
PARTS_OF_WHOLE = ("pie", "donut", "rose", "funnel", "treemap", "sunburst", *charts.AMOUNTS)
POINTS = ("scatter", "bubble", "xy", *charts.POINTS)
PLANETS = ("mercury", "venus", "earth", "mars", "jupiter", "saturn", "uranus", "neptune")
SIM_PARTS = {
    "double_slit": [("source", "Light source", "A single wave of one wavelength arrives at the barrier."),
                    ("slits", "Slits", "Each slit acts as a new source; with two, their waves overlap."),
                    ("pattern", "Screen pattern", "Bright fringes where the paths differ by whole wavelengths, "
                                                  "dark where they differ by half.")],
    "pendulum": [("bob", "Bob", "Its swing period depends on length and gravity, not on mass (for small angles)."),
                 ("period", "Period", "For small swings T = 2π√(L/g).")],
    "projectile": [("path", "Trajectory", "A parabola without air resistance: horizontal speed stays constant, "
                                          "gravity bends the path."),
                   ("range", "Range", "R = v² sin(2θ) / g, largest at 45 degrees on flat ground.")],
    "vectorscope": [("trace", "Trace", "x and y are two sine waves; their frequency ratio and phase draw the figure."),
                    ("ratio", "Frequency ratio", "Whole-number ratios give closed, stable figures.")],
    "harmonics": [("circles", "Rotating circles", "Each circle is one sine harmonic; adding them builds the wave."),
                  ("wave", "Resulting wave", "More harmonics get closer to the target shape (Fourier series).")],
    "spring": [("mass", "Mass", "Pulled by the spring toward rest; heavier masses oscillate more slowly."),
               ("trace", "Position over time", "T = 2π√(m/k); damping makes the swing die out.")],
    "wave": [("waves", "Two travelling waves", "Equal waves moving in opposite directions."),
             ("standing", "Standing wave", "Their sum has fixed nodes and antinodes.")],
}
ORBIT_PARTS = {"planet": ("Central body", "Gravity controls the central attraction."),
               "satellite": ("Satellite", "Launch speed is tangential at one unit of distance."),
               "path": ("Orbit path", "A circular path needs speed squared = gravity; "
                                      "speed squared of at least 2 x gravity escapes.")}


class VisualError(ValueError):
    """The proposal cannot be shown (the message is safe to show to the user)."""


@lru_cache(maxsize=1)
def schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def countries() -> dict[str, str]:
    """ISO 3166 numeric id -> Natural Earth name (the shapes the page can highlight)."""
    out: dict[str, str] = {}
    for row in json.loads(COUNTRIES_PATH.read_text(encoding="utf-8")):
        out.setdefault(row["id"], row["name"])
    out["036"] = "Australia"
    return out


def branch(kind: str) -> dict:
    """The schema branch for one kind (what a model is asked to produce)."""
    for option in schema()["oneOf"]:
        if option["properties"]["kind"].get("const") == kind:
            return option
    raise VisualError(f"Unsupported visual kind: {kind!r}")


def model_schema(kind: str) -> dict:
    """The branch in the subset local grammars and API providers accept: no regex patterns
    (they are enforced here afterwards), lengths and counts kept."""
    def strip(node: Any) -> Any:
        if isinstance(node, dict):
            return {k: strip(v) for k, v in node.items() if k != "pattern"}
        if isinstance(node, list):
            return [strip(v) for v in node]
        return node
    return strip(branch(kind))


def _plain(node: str, path: str) -> None:
    if _NOT_PLAIN.search(node) or _URLISH.search(node):
        raise VisualError(f"{path} contains characters that are not allowed.")


def _tex(node: str, path: str) -> None:
    if _ANY_CONTROL.search(node) or _TEX_BAD.search(node) or _URLISH.search(node):
        raise VisualError(f"{path} contains a command that is not allowed.")


def _values(node: Any, rule: dict, path: str) -> None:
    """Named settings with one plain value each; what they mean is checked per kind."""
    if not isinstance(node, dict):
        raise VisualError(f"{path} must be an object.")
    if len(node) > rule.get("maxProperties", 32):
        raise VisualError(f"{path} has too many fields.")
    for key, value in node.items():
        if not isinstance(key, str) or not _VALUE_NAME.fullmatch(key):
            raise VisualError(f"{path} has a bad field name.")
        if isinstance(value, str):
            if len(value) > 160:
                raise VisualError(f"{path}.{key} is too long.")
            _plain(value, f"{path}.{key}")
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            if not math.isfinite(value):
                raise VisualError(f"{path}.{key} must be a finite number.")
        elif not isinstance(value, bool):
            raise VisualError(f"{path}.{key} must be a number, a word or true/false.")


def _written(node: Any, rule: dict, path: str) -> None:
    """Arnold's own kinds of text: TeX, text with $TeX$, and formulas."""
    if not isinstance(node, str) or not node.strip():
        raise VisualError(f"{path} must be text.")
    if len(node) > rule.get("maxLength", 1 << 30):
        raise VisualError(f"{path} must be at most {rule.get('maxLength')} characters.")
    if rule.get("x-tex"):
        _tex(node, path)
    elif rule.get("x-rich"):
        for i, part in enumerate(node.split("$")):
            (_tex if i % 2 else _plain)(part, path)
    elif not _FORMULA.fullmatch(node):
        raise VisualError(f"{path} contains characters that are not allowed.")


def _cell(node: Any, rule: dict, path: str) -> None:
    if node is None:
        return
    if isinstance(node, str):
        if len(node) > rule.get("maxLength", 1 << 30):
            raise VisualError(f"{path} is too long.")
        _plain(node, path)
    elif isinstance(node, bool) or not isinstance(node, (int, float)) or not math.isfinite(node):
        raise VisualError(f"{path} must be a number or a text.")


def _check(node: Any, rule: dict, path: str) -> None:
    if "const" in rule:
        if node != rule["const"] or isinstance(node, bool) != isinstance(rule["const"], bool):
            raise VisualError(f"{path} must be {rule['const']!r}.")
        return
    if "enum" in rule:
        if node not in rule["enum"] or isinstance(node, bool):
            raise VisualError(f"{path} must be one of {', '.join(map(str, rule['enum']))}.")
        return
    kind = rule.get("type")
    if isinstance(kind, list):
        _cell(node, rule, path)
    elif rule.get("x-values"):
        _values(node, rule, path)
    elif rule.get("x-tex") or rule.get("x-rich") or rule.get("x-formula"):
        _written(node, rule, path)
    elif kind == "object":
        if not isinstance(node, dict):
            raise VisualError(f"{path} must be an object.")
        props = rule.get("properties", {})
        for key in node:
            if not isinstance(key, str) or (rule.get("additionalProperties") is False and key not in props):
                raise VisualError(f"{path} has an unknown field {str(key)[:32]!r}.")
        for key in rule.get("required", []):
            if key not in node:
                raise VisualError(f"{path} is missing {key!r}.")
        for key, value in node.items():
            if key in props:
                _check(value, props[key], f"{path}.{key}")
    elif kind == "array":
        if not isinstance(node, list):
            raise VisualError(f"{path} must be a list.")
        if len(node) < rule.get("minItems", 0):
            raise VisualError(f"{path} needs at least {rule['minItems']} items.")
        if len(node) > rule.get("maxItems", 1 << 30):
            raise VisualError(f"{path} has more than {rule['maxItems']} items.")
        for i, item in enumerate(node):
            _check(item, rule["items"], f"{path}[{i}]")
    elif kind == "string":
        if not isinstance(node, str):
            raise VisualError(f"{path} must be text.")
        if rule.get("x-verbatim"):
            if len(node) > rule.get("maxLength", 1 << 30):
                raise VisualError(f"{path} must be at most {rule.get('maxLength')} characters.")
            if _CONTROL.search(node):
                raise VisualError(f"{path} contains characters that are not allowed.")
            return
        if not node.strip():
            raise VisualError(f"{path} is empty.")
        if len(node) > rule.get("maxLength", 1 << 30) or len(node) < rule.get("minLength", 0):
            raise VisualError(f"{path} must be {rule.get('minLength', 0)}-{rule.get('maxLength')} characters.")
        if "pattern" in rule and not re.search(rule["pattern"], node):
            raise VisualError(f"{path} contains characters that are not allowed.")
        if _URLISH.search(node):
            raise VisualError(f"{path} must not contain links.")
    elif kind == "number":
        if isinstance(node, bool) or not isinstance(node, (int, float)) or not math.isfinite(node):
            raise VisualError(f"{path} must be a finite number.")
        if node < rule.get("minimum", -math.inf) or node > rule.get("maximum", math.inf):
            raise VisualError(f"{path} must be between {rule.get('minimum')} and {rule.get('maximum')}.")
    elif kind == "boolean":
        if not isinstance(node, bool):
            raise VisualError(f"{path} must be true or false.")
    else:                                      # pragma: no cover - schema shape guard
        raise VisualError(f"{path}: unsupported schema rule")


def _tidy(node: Any) -> Any:
    """Collapse runs of whitespace in text (a model's line breaks are not content); the lines of a code
    panel are kept as written (indentation is content there)."""
    if isinstance(node, str):
        return " ".join(node.split())
    if isinstance(node, list):
        return [_tidy(v) for v in node]
    if isinstance(node, dict):
        verbatim = node.get("kind") == "code"
        return {k: (v if verbatim and k == "lines" and isinstance(v, list) else _tidy(v)) for k, v in node.items()}
    return node


def _unique(values: list, what: str) -> None:
    if len(set(values)) != len(values):
        raise VisualError(f"The visual repeats {what}.")


def _need(spec: dict, *keys: str) -> None:
    for key in keys:
        if key not in spec:
            raise VisualError(f"A {spec['chart'].replace('_', ' ')} chart needs {key!r}.")


def _acyclic(links: list[dict]) -> bool:
    out: dict[str, list[str]] = {}
    for link in links:
        out.setdefault(link["source"], []).append(link["target"])
    state: dict[str, int] = {}

    def visit(n: str) -> bool:
        state[n] = 1
        for m in out.get(n, []):
            if state.get(m) == 1 or (state.get(m) is None and not visit(m)):
                return False
        state[n] = 2
        return True
    return all(state.get(n) == 2 or visit(n) for n in list(out))


def _semantic_plot(spec: dict) -> None:
    chart = spec["chart"]
    if chart in CATEGORICAL or chart == "bar_race":
        _need(spec, "categories")
        _unique(spec["categories"], "a category")
    if chart in CATEGORICAL:
        _need(spec, "series")
        for s in spec["series"]:
            if len(s["values"]) != len(spec["categories"]):
                raise VisualError("A series and its categories differ in length.")
        _unique([s["name"] for s in spec["series"]], "a series name")
        if chart in ("dumbbell", "combo") and len(spec["series"]) < 2:
            raise VisualError(f"A {chart} chart needs two series.")
        if chart == "radar" and len(spec["categories"]) < 3:
            raise VisualError("A radar chart needs at least three categories.")
    elif chart in PARTS_OF_WHOLE:
        _need(spec, "items")
        _unique([x["label"] for x in spec["items"]], "a label")
        if any(x["value"] < 0 for x in spec["items"]):
            raise VisualError("Parts of a whole cannot be negative.")
        if not any(x["value"] > 0 for x in spec["items"]):
            raise VisualError("The parts add up to nothing.")
        for x in spec["items"]:
            if "children" in x:
                if chart not in ("sunburst", "treemap", *charts.NESTING):
                    raise VisualError(f"A {chart.replace('_', ' ')} chart has no nested parts.")
                _unique([c["label"] for c in x["children"]], "a label")
                if any(c["value"] < 0 for c in x["children"]):
                    raise VisualError("Parts of a whole cannot be negative.")
    elif chart in POINTS:
        _need(spec, "groups")
        _unique([g["name"] for g in spec["groups"]], "a group name")
        if chart == "bubble" and any("size" not in p for g in spec["groups"] for p in g["points"]):
            raise VisualError("Every bubble needs a size.")
    elif chart == "boxplot":
        _need(spec, "boxes")
        _unique([b["label"] for b in spec["boxes"]], "a label")
        for b in spec["boxes"]:
            if not b["min"] <= b["q1"] <= b["median"] <= b["q3"] <= b["max"]:
                raise VisualError("A box must be ordered min <= q1 <= median <= q3 <= max.")
    elif chart == "heatmap" or chart in charts.MATRICES:
        _need(spec, "matrix")
        m = spec["matrix"]
        if len(m["values"]) != len(m["y"]) or any(len(row) != len(m["x"]) for row in m["values"]):
            raise VisualError("The heatmap values do not match its rows and columns.")
        _unique(m["x"], "a column")
        _unique(m["y"], "a row")
    elif chart == "gauge":
        _need(spec, "value")
        lo, hi = spec.get("min", 0), spec.get("max", 100)
        if not lo < hi or not lo <= spec["value"] <= hi:
            raise VisualError("The gauge value must lie between its minimum and maximum.")
        ends = [b["to"] for b in spec.get("bands", [])]
        if any(b <= a for a, b in zip([lo, *ends], ends)) or (ends and ends[-1] > hi):
            raise VisualError("The bands of a gauge must grow from its minimum to its maximum.")
    elif chart == "sankey":
        _need(spec, "links")
        seen = set()
        for link in spec["links"]:
            if link["source"] == link["target"]:
                raise VisualError("A flow cannot go to itself.")
            if (link["source"], link["target"]) in seen:
                raise VisualError("The flow diagram repeats a link.")
            seen.add((link["source"], link["target"]))
        if not _acyclic(spec["links"]):
            raise VisualError("A flow diagram cannot loop back.")
        if not any(link["value"] > 0 for link in spec["links"]):
            raise VisualError("The flows add up to nothing.")
    if chart in charts.CHARTS:
        try:
            charts.check(spec)
        except ValueError as exc:
            raise VisualError(str(exc)) from None
    if chart == "bar_race":
        _need(spec, "frames")
        if any(len(f["values"]) != len(spec["categories"]) for f in spec["frames"]):
            raise VisualError("A frame and the categories differ in length.")
        _unique([f["label"] for f in spec["frames"]], "a frame")


def _semantic(spec: dict) -> None:
    kind = spec["kind"]
    if kind in kinds.KINDS:
        try:
            kinds.semantic(spec)
        except kinds.KindError as exc:
            raise VisualError(str(exc)) from None
    elif kind == "graph":
        ids = [n["id"] for n in spec["nodes"]]
        if len(set(ids)) != len(ids):
            raise VisualError("The diagram repeats a node id.")
        known, seen = set(ids), set()
        for edge in spec["edges"]:
            a, b = edge["source"], edge["target"]
            if a not in known or b not in known:
                raise VisualError("A connection points to a step that does not exist.")
            if a == b:
                raise VisualError("A step cannot connect to itself.")
            if (a, b) in seen:
                raise VisualError("The diagram repeats a connection.")
            seen.add((a, b))
    elif kind == "chart":
        labels = [p["label"] for p in spec["points"]]
        if len(set(labels)) != len(labels):
            raise VisualError("The chart repeats a category.")
    elif kind == "plot":
        _semantic_plot(spec)
    elif kind in ("globe", "map"):
        known = countries()
        ids = [c["id"] for c in spec.get("countries", [])]
        _unique(ids, "a country")
        for cid in ids:
            if cid not in known:
                raise VisualError(f"Unknown country code {cid}.")
        if kind == "map" and not (spec.get("countries") or spec.get("markers") or spec.get("arcs")):
            raise VisualError("A map needs countries, places or routes to show.")
        if spec.get("style") == "tiles" and sum("value" in c for c in spec.get("countries", [])) < 3:
            raise VisualError("A map of blocks needs values for at least three countries.")
        if spec.get("style") == "heat" and len(spec.get("markers", [])) < 5:
            raise VisualError("A heat map of places needs at least five of them.")
    elif kind == "image":
        _unique([i["ref"] for i in spec["images"]], "a picture")
    elif kind == "scene":
        scene = spec["scene"]
        if scene == "solar_system":
            bodies = spec.get("bodies")
            if not bodies:
                raise VisualError("The solar system needs its planets.")
            ids = [b["id"] for b in bodies]
            _unique(ids, "a planet")
            if any(i not in PLANETS for i in ids):
                raise VisualError("Only the eight planets can be shown.")
            if "highlight" in spec and spec["highlight"] not in ids:
                raise VisualError("The highlighted planet is not shown.")
        elif scene == "shapes":
            if not spec.get("shapes"):
                raise VisualError("The scene needs shapes.")
            _unique([s["label"] for s in spec["shapes"]], "a shape label")
        elif scene == "atom":
            atom = spec.get("atom")
            if not atom:
                raise VisualError("The atom needs its element.")
            if any(int(v) != v for v in [atom["protons"], atom["neutrons"], *atom["shells"]]):
                raise VisualError("Particle counts must be whole numbers.")
            if sum(atom["shells"]) != atom["protons"]:
                raise VisualError("A neutral atom has as many electrons as protons.")
        elif scene == "molecule":
            _semantic_molecule(spec.get("molecule"))
        elif scene == "model":
            if not spec.get("parts"):
                raise VisualError("The 3D model needs its parts.")
        elif scene == "surface":
            _semantic_surface(spec.get("surface"))
    elif kind == "sim":
        if "waveform" in spec and spec["sim"] != "harmonics":
            raise VisualError("Only the harmonics simulation has a waveform.")
    elif kind == "stats":
        _unique([x["label"] for x in spec["items"]], "a label")
    elif kind == "compare":
        _unique(spec["columns"], "a column")
        _unique([r["label"] for r in spec["rows"]], "a row")
        if any(len(r["values"]) != len(spec["columns"]) for r in spec["rows"]):
            raise VisualError("Every comparison row needs one value per column.")
    elif kind == "proportion":
        _unique([x["label"] for x in spec["items"]], "a label")
    elif kind == "code":
        if not any(line.strip() for line in spec["lines"]):
            raise VisualError("The code panel has no code.")


def _semantic_molecule(mol: Any) -> None:
    from .templates import ELEMENTS

    if not mol:
        raise VisualError("The molecule needs its atoms and bonds.")
    symbols = {s for s, _, _ in ELEMENTS}
    atoms, n = mol["atoms"], len(mol["atoms"])
    for a in atoms:
        if a["el"] not in symbols:
            raise VisualError(f"Unknown element {a['el']}.")
        if int(a.get("charge", 0)) != a.get("charge", 0):
            raise VisualError("A charge must be a whole number.")
    degree = [0] * n
    seen = set()
    for b in mol["bonds"]:
        i, j = b["a"], b["b"]
        if int(i) != i or int(j) != j or not (0 <= i < n and 0 <= j < n):
            raise VisualError("A bond points to an atom that does not exist.")
        if i == j:
            raise VisualError("An atom cannot bond to itself.")
        key = (min(i, j), max(i, j))
        if key in seen:
            raise VisualError("The molecule repeats a bond.")
        seen.add(key)
        degree[int(i)] += 1
        degree[int(j)] += 1
    for k, a in enumerate(atoms):
        if a["el"] == "H" and degree[k] > 1 or degree[k] > 8:
            raise VisualError(f"Atom {k} ({a['el']}) has too many bonds.")
    for i in range(n):
        for j in range(i + 1, n):
            if math.dist((atoms[i]["x"], atoms[i]["y"], atoms[i]["z"]), (atoms[j]["x"], atoms[j]["y"], atoms[j]["z"])) < 0.4:
                raise VisualError("Two atoms of the molecule overlap.")
    ids = [x["id"] for x in mol["legend"]]
    _unique(ids, "a legend entry")
    present = {a["el"] for a in atoms}
    if {i[3:] for i in ids if i.startswith("el-")} != present:
        raise VisualError("The legend must list each element of the molecule once.")


def _semantic_surface(s: Any) -> None:
    if not s:
        raise VisualError("The surface needs its values.")
    n = s["n"]
    if int(n) != n or len(s["z"]) != n * n:
        raise VisualError("The surface grid is incomplete.")
    if not (s["x_min"] < s["x_max"] and s["y_min"] < s["y_max"]):
        raise VisualError("The surface needs an x and y range.")
    if s["z_min"] > s["z_max"]:
        raise VisualError("The surface's z range is reversed.")
    holes = s.get("holes", [])
    if any(int(h) != h or h >= n * n for h in holes) or len(set(holes)) != len(holes):
        raise VisualError("The surface lists a gap outside its grid.")
    _unique([p["id"] for p in s["points"]], "a marked point")


def _parse(proposal: Any, limit: int) -> Any:
    if isinstance(proposal, (str, bytes)):
        if len(proposal) > limit:
            raise VisualError("The visual is too large.")
        try:
            return json.loads(proposal, parse_constant=lambda c: (_ for _ in ()).throw(VisualError(
                "The visual contains a number that is not finite.")))
        except ValueError as exc:
            raise VisualError(f"The visual is not valid JSON ({str(exc)[:80]}).") from None
    return proposal


def checked_proposal(proposal: Any) -> dict:
    """Validate an untrusted visual (dict or JSON text) and return a clean copy, or raise VisualError."""
    proposal = _parse(proposal, MAX_BOARD_BYTES)
    if not isinstance(proposal, dict):
        raise VisualError("A visual must be a JSON object.")
    kind = proposal.get("kind")
    if kind not in KINDS:
        raise VisualError(f"Unsupported visual kind: {str(kind)[:24]!r}.")
    spec = _tidy(copy.deepcopy(proposal))
    try:
        size = len(json.dumps(spec, ensure_ascii=False, allow_nan=False).encode("utf-8"))
    except (TypeError, ValueError):
        raise VisualError("The visual contains values that are not plain data.") from None
    if size > (MAX_BOARD_BYTES if kind in ("board", "sheet") else MAX_BYTES):
        raise VisualError("The visual is too large.")
    _check(spec, branch(kind), "visual")
    if kind == "board":
        for i, panel in enumerate(spec["panels"]):
            if not isinstance(panel, dict) or panel.get("kind") not in PANEL_KINDS:
                raise VisualError(f"Panel {i + 1} is not a visual that can be shown in a board.")
            _check(panel, branch(panel["kind"]), f"panel{i}")
            _semantic(panel)
    else:
        _semantic(spec)
    return spec


# -- selection ids, labels and descriptions (mirror the page's renderers) -------------------------
def _plot_items(spec: dict) -> list[tuple[str, str, str]]:
    chart, unit = spec["chart"], (" " + spec["unit"]) if spec.get("unit") else ""
    named = charts.items(spec, format_number) if chart in charts.CHARTS else None
    if named is not None:
        return named[:400]
    if chart in PARTS_OF_WHOLE:
        total = sum(max(0, x["value"]) for x in spec["items"]) or 1
        return [(f"item-{i}", x["label"], f"{format_number(x['value'])}{unit} · "
                 f"{format_number(round(100 * max(0, x['value']) / total, 1))}%") for i, x in enumerate(spec["items"])]
    if chart == "sankey" or chart in charts.LINKED:
        names: list[str] = []
        for link in spec["links"]:
            for n in (link["source"], link["target"]):
                if n not in names:
                    names.append(n)
        out = []
        for i, n in enumerate(names):
            inn = sum(lk["value"] for lk in spec["links"] if lk["target"] == n)
            outv = sum(lk["value"] for lk in spec["links"] if lk["source"] == n)
            parts = ([f"in {format_number(inn)}{unit}"] if inn else []) + ([f"out {format_number(outv)}{unit}"]
                                                                          if outv else [])
            out.append((f"node-{i}", n, " · ".join(parts)))
        return out
    if chart in POINTS:
        out = []
        for gi, g in enumerate(spec["groups"]):
            for pi, p in enumerate(g["points"]):
                label = p.get("label") or (g["name"] if len(spec["groups"]) > 1 else f"Point {pi + 1}")
                out.append((f"pt-{gi}-{pi}", label, f"{spec.get('x_label', 'x')} {format_number(p['x'])} · "
                                                    f"{spec.get('y_label', 'y')} {format_number(p['y'])}"))
        return out[:400]
    if chart == "boxplot":
        return [(f"box-{i}", b["label"], f"median {format_number(b['median'])}{unit} · quartiles "
                 f"{format_number(b['q1'])}-{format_number(b['q3'])}") for i, b in enumerate(spec["boxes"])]
    if chart in ("heatmap", "category_bubble"):
        m = spec["matrix"]
        return [(f"row-{i}", y, " · ".join(f"{x} {format_number(m['values'][i][j])}" for j, x in enumerate(m["x"])))
                for i, y in enumerate(m["y"])]
    if chart == "gauge":
        return [("value", spec.get("y_label") or spec["title"], f"{format_number(spec['value'])}{unit}")]
    if chart == "bar_race":
        last = spec["frames"][-1]
        return [(f"cat-{i}", c, f"{last['label']}: {format_number(last['values'][i])}{unit}")
                for i, c in enumerate(spec["categories"])]
    series = spec["series"]
    return [(f"cat-{i}", c, " · ".join((f"{s['name']} " if len(series) > 1 else "") +
                                       f"{format_number(s['values'][i])}{unit}" for s in series))
            for i, c in enumerate(spec["categories"])]


def _items(spec: dict) -> list[tuple[str, str, str]]:
    """(id, label, detail) of every selectable item, in the page's order."""
    kind = spec.get("kind")
    if kind in kinds.KINDS:
        return kinds.items(spec)
    if kind == "graph":
        return [(n["id"], n["label"], n["detail"]) for n in spec["nodes"]]
    if kind == "chart":
        return [(f"point-{i}", p["label"], f"{format_number(p['value'])} {spec['unit']}")
                for i, p in enumerate(spec["points"])]
    if kind == "orbit":
        return [(k, *v) for k, v in ORBIT_PARTS.items()]
    if kind == "plot":
        return _plot_items(spec)
    if kind in ("globe", "map"):
        unit = (" " + spec["unit"]) if spec.get("unit") else ""
        out = [(f"country-{c['id']}", c["label"], c.get("detail") or
                (f"{format_number(c['value'])}{unit}" if "value" in c else c["label"]))
               for c in spec.get("countries", [])]
        out += [(f"marker-{i}", m["label"], m.get("detail") or m["label"]) for i, m in enumerate(spec.get("markers", []))]
        return out
    if kind == "scene":
        if spec["scene"] == "solar_system":
            return [(b["id"], b["label"], b["detail"]) for b in spec.get("bodies", [])]
        if spec["scene"] == "shapes":
            return [(f"shape-{i}", s["label"], s["detail"]) for i, s in enumerate(spec.get("shapes", []))]
        if spec["scene"] == "molecule":
            return [(x["id"], x["label"], x["detail"]) for x in spec["molecule"]["legend"]]
        if spec["scene"] == "model":
            # one entry per distinct label (four "Wheel" parts are one item), id of its first part (r_scene.js)
            out, seen = [], set()
            for i, p in enumerate(spec.get("parts", [])):
                if p["label"] not in seen:
                    seen.add(p["label"])
                    out.append((f"part-{i}", p["label"], p.get("detail") or p["label"]))
            return out
        if spec["scene"] == "surface":
            s = spec["surface"]
            return [("surface", f"z = {s['expression']}"[:40], s["detail"])] + \
                [(p["id"], p["label"], p["detail"]) for p in s["points"]]
        a = spec.get("atom") or {}
        out = [("nucleus", "Nucleus", f"{format_number(a.get('protons', 0))} protons and "
                                      f"{format_number(a.get('neutrons', 0))} neutrons")]
        return out + [(f"shell-{i}", f"Shell {i + 1}", f"{format_number(n)} electron{'s' if n != 1 else ''} in shell "
                       f"{'KLMNOPQ'[i]}") for i, n in enumerate(a.get("shells", []))]
    if kind == "sim":
        return list(SIM_PARTS.get(spec["sim"], []))
    if kind == "stats":
        return [(f"stat-{i}", x["label"], x.get("detail") or f"{format_number(x['value'])} {x.get('unit', '')}".strip())
                for i, x in enumerate(spec["items"])]
    if kind == "timeline":
        return [(f"event-{i}", f"{e['date']} · {e['label']}", e["detail"]) for i, e in enumerate(spec["events"])]
    if kind == "compare":
        return [(f"row-{i}", r["label"], " · ".join(f"{c}: {v}" for c, v in zip(spec["columns"], r["values"])))
                for i, r in enumerate(spec["rows"])]
    if kind == "proportion":
        return [(f"item-{i}", x["label"], f"{format_number(x['value'])}%" + (f" · {x['detail']}" if x.get("detail") else ""))
                for i, x in enumerate(spec["items"])]
    if kind == "board":
        return [(f"p{k}.{i}", label, detail) for k, panel in enumerate(spec["panels"])
                for i, label, detail in _items(panel)]
    if kind == "image":
        return [(f"image-{i}", x["caption"][:40], f"{x['caption']}" + (f" ({x['credit']})" if x.get("credit") else ""))
                for i, x in enumerate(spec["images"])]
    return []


def items(spec: dict) -> list[tuple[str, str, str]]:
    """(id, label, detail) of every item the visual shows, in the page's order."""
    return _items(spec)


def item_ids(spec: dict) -> list[str]:
    """Ids the stage reports for selections (``p<k>.<id>`` inside a board)."""
    return [i for i, _, _ in _items(spec)]


def item_label(spec: dict, item_id: str) -> tuple[str, str]:
    """(label, detail) of a selectable item; ('', '') when the id is not part of this spec."""
    for i, label, detail in _items(spec):
        if i == item_id:
            return label, detail
    return "", ""


def format_number(value: float) -> str:
    if float(value).is_integer():
        return f"{int(value):,}".replace(",", " ") if abs(value) >= 10000 else str(int(value))
    return f"{value:.6g}"


def _describe_plot(spec: dict) -> str:
    chart, unit = spec["chart"].replace("_", " "), (" " + spec["unit"]) if spec.get("unit") else ""
    parts = [f"{label} {detail}" for _, label, detail in _plot_items(spec)[:30]]
    tag = "illustrative " if spec.get("illustrative") else ""
    return f"{chart.capitalize()} chart of {tag}values{(' in' + unit) if unit else ''}: {'; '.join(parts)}."


def describe(spec: dict) -> str:
    """Plain-text description (accessibility and the model's context)."""
    kind = spec.get("kind")
    if kind in kinds.KINDS:
        return kinds.describe(spec)
    head = f"{spec.get('title', '')}. {spec.get('summary', '')}".strip()
    if kind == "graph":
        names = {n["id"]: n["label"] for n in spec["nodes"]}
        links = "; ".join(f"{names[e['source']]} -> {names[e['target']]}" for e in spec["edges"][:24])
        return f"Diagram: {head} Steps: {', '.join(names.values())}. Connections: {links}."
    if kind == "chart":
        values = ", ".join(f"{p['label']} {format_number(p['value'])}" for p in spec["points"][:40])
        tag = "illustrative " if spec.get("illustrative") else ""
        return (f"{spec['style'].capitalize()} chart of {tag}values in {spec['unit']}: {head} {values}. "
                f"Source: {spec['source']}.")
    if kind == "orbit":
        return f"Orbit simulation: {head} Launch speed {spec['speed']:.2f}, gravity {spec['gravity']:.2f}."
    if kind == "plot":
        return f"{head} {_describe_plot(spec)} Source: {spec['source']}."
    if kind == "board":
        return f"{head} " + " ".join(f"Panel {k + 1}: {describe(p)}" for k, p in enumerate(spec["panels"]))
    if kind == "code":
        lang = f" ({spec['language']})" if spec.get("language") else ""
        return f"Code{lang}: {head} {len(spec['lines'])} lines, shown as text."
    if kind == "scene" and spec.get("scene") == "molecule":
        legend = spec["molecule"]["legend"]
        return f"3D molecule: {head} " + "; ".join(f"{x['label']}: {x['detail']}" for x in legend) + "."
    if kind == "scene" and spec.get("scene") == "surface":
        s = spec["surface"]
        return f"3D surface: {head} {s['detail']}. " + " ".join(f"{p['label']}: {p['detail']}." for p in s["points"])
    labels = ", ".join(label for _, label, _ in _items(spec)[:24])
    name = {"globe": "3D globe", "map": "World map", "scene": f"3D {spec.get('scene', '').replace('_', ' ')}",
            "sim": f"Interactive {spec.get('sim', '').replace('_', ' ')} simulation", "stats": "Key figures",
            "timeline": "Timeline", "compare": "Comparison table", "proportion": "Proportions",
            "image": "Picture"}.get(kind, "Visual")
    return f"{name}: {head}" + (f" Showing: {labels}." if labels else "")


def from_legacy_diagram(data: Any) -> dict:
    """Convert an older ```diagram block ({title, root, branches:[{label, leaves}]}) to a v1 graph."""
    if not isinstance(data, dict):
        raise VisualError("A diagram must be a JSON object.")
    clip = lambda s, n: (" ".join(str(s).split()) or "?")[:n]  # noqa: E731
    title = clip(data.get("title") or data.get("root") or "Diagram", 72)
    root = clip(data.get("root") or title, 30)
    nodes = [{"id": "root", "label": root, "detail": clip(title, 200)}]
    edges = []
    branches = data.get("branches")
    if not isinstance(branches, list) or not branches:
        raise VisualError("The diagram has no branches.")
    for bi, item in enumerate(branches[:8]):
        label = item if isinstance(item, str) else (item.get("label") if isinstance(item, dict) else None)
        if not isinstance(label, str) or not label.strip() or len(nodes) >= 20:
            continue
        bid = f"b{bi}"
        nodes.append({"id": bid, "label": clip(label, 30), "detail": clip(f"{root}: {label}", 200)})
        edges.append({"source": "root", "target": bid})
        leaves = item.get("leaves") if isinstance(item, dict) else None
        for li, leaf in enumerate(leaves if isinstance(leaves, list) else []):
            if not isinstance(leaf, str) or not leaf.strip() or len(nodes) >= 20 or len(edges) >= 36:
                continue
            lid = f"b{bi}l{li}"
            nodes.append({"id": lid, "label": clip(leaf, 30), "detail": clip(f"{label}: {leaf}", 200)})
            edges.append({"source": bid, "target": lid})
    spec = {"version": 1, "kind": "graph", "title": title,
            "summary": "Select a part to see where it belongs.", "nodes": nodes, "edges": edges}
    return checked_proposal(spec)
