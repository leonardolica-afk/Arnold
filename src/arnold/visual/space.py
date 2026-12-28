"""Scenes written as formulas: what a ``space`` visual is, how it is checked, and how a model writes one.

A scene is made of a few kinds of object (a curve, a surface, balls, rods, arrows, a current) whose positions are
formulas (``expr.py``) of sliders, of time and of quantities that change by rules of their own. That is enough for a
knot, a Möbius strip, waves on water, an orbital, a strange attractor, a particle in a magnetic field, a helix of DNA:
a model that knows the mathematics can make a new interactive 3D visual while it answers, and nothing it writes is
ever run as code. The page's half is ``web/space.js`` and ``web/r_space.js``, which repeat these rules.
"""
from __future__ import annotations

import math
import re
from typing import Any, Callable, Iterable, Optional

from . import expr

OWN = {"curve": ("s",), "surface": ("u", "v"), "ball": ("i", "n"), "rod": ("i", "n"), "arrow": ("i", "n"), "flow": ("x", "y", "z"), "field": ("x", "y", "z")}
NEED = {"curve": ("x", "y"), "surface": ("x", "y", "z"), "ball": ("x", "y"), "rod": ("x", "y", "x2", "y2"), "arrow": ("x", "y", "x2", "y2"), "flow": ("dx", "dy"),
        "field": ("dx", "dy")}
PLAIN = ("count", "from", "to", "from2", "to2")            # formulas of the sliders and of time only
PLACED = ("x", "y", "z", "x2", "y2", "z2", "dx", "dy", "dz", "size", "shade")
PARTS = PLACED + PLAIN
COLOURS = ("white", "grey", "blue", "cyan", "teal", "green", "amber", "orange", "red", "rose", "violet", "indigo")
_LOCAL = {"t", "s", "u", "v", "i", "n"}
_WORDS = {*expr.F, *expr.ALIAS, *expr.CONST, "and", "or", "not"}


class SpaceError(ValueError):
    """The scene breaks a rule (the message is safe to show, and to send back to the model)."""


def scope(spec: dict, kind: str) -> list[str]:
    """The names a formula of this kind of object may use, in the order of its values."""
    own = OWN.get(kind, ())
    names = [p["id"] for p in spec.get("parameters", [])] + ["t"] + [q["id"] for q in spec.get("state", [])]
    return [n for n in names if n not in own] + list(own)


def _compile(source: str, names: list[str], where: str) -> Callable[..., float]:
    for w in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", source):          # exact: T must not pass as t
        if w not in names and w.lower() not in _WORDS:
            raise SpaceError(f"{where}: unknown name {w[:16]}.")
    try:
        return expr.compile(source, names)
    except expr.ExprError as exc:
        raise SpaceError(f"{where}: {exc}.") from None


def values(spec: dict) -> dict[str, float]:
    """The scene's sliders and quantities as it opens, with ``t`` = 0."""
    out = {p["id"]: float(p["value"]) for p in spec.get("parameters", [])}
    out["t"] = 0.0
    names = [*out]
    for q in spec.get("state", []):
        out[q["id"]] = 0.0
    for q in spec.get("state", []):
        out[q["id"]] = _compile(q["start"], [*names, *[r["id"] for r in spec["state"]]], f"The start of {q['id']}")(*[out[n] for n in names], *[0.0] * len(spec["state"]))
    return out


def _samples(kind: str, o: dict, plain: Callable[[str, float], float]) -> Iterable[dict[str, float]]:
    if kind == "curve":
        a, b = plain("from", 0.0), plain("to", 2 * math.pi)
        return [{"s": a + (b - a) * (k + 0.37) / 24} for k in range(24)]
    if kind == "surface":
        a, b, c, d = plain("from", 0.0), plain("to", 2 * math.pi), plain("from2", 0.0), plain("to2", 2 * math.pi)
        return [{"u": a + (b - a) * (k + 0.37) / 7, "v": c + (d - c) * (j + 0.41) / 7} for k in range(7) for j in range(7)]
    if kind in ("ball", "rod", "arrow"):
        n = max(0, min(600, round(plain("count", 1.0)))) if math.isfinite(plain("count", 1.0)) else 0
        return [{"i": float(k), "n": float(n)} for k in range(min(n, 24))]
    r = float(o.get("reach", 2))
    return [{"x": r * a, "y": r * b, "z": r * c} for a in (-0.7, 0.31, 0.83) for b in (-0.6, 0.23, 0.9) for c in (-0.5, 0.41)]


def semantic(spec: dict) -> None:
    """Everything the schema cannot say; also that the scene really shows something."""
    params, state = spec.get("parameters", []), spec.get("state", [])
    ids = [r["id"] for r in params + state]
    if len(set(ids)) != len(ids):
        raise SpaceError("The scene repeats a name.")
    for i in ids:
        if i in _WORDS or i in _LOCAL:
            raise SpaceError(f"{i!r} already means something in a formula of a scene.")
    for p in params:
        if "choices" in p:
            if p["value"] != int(p["value"]) or not 0 <= p["value"] < len(p["choices"]):
                raise SpaceError(f"The control {p['id']} opens on a choice it does not have.")
        elif "min" not in p or "max" not in p or not p["min"] < p["max"] or not p["min"] <= p["value"] <= p["max"]:
            raise SpaceError(f"The range of {p['id']} does not contain its value.")
    names = scope(spec, "")
    for q in state:
        _compile(q["start"], names, f"The start of {q['id']}")
        _compile(q["rate"], names, f"The rate of {q['id']}")
    now = values(spec)
    objects = [o["id"] for o in spec["objects"]]
    if len(set(objects)) != len(objects):
        raise SpaceError("The scene repeats an object.")
    seen = [[], [], []]
    for o in spec["objects"]:
        kind, what = o["type"], o["label"]
        missing = [k for k in NEED[kind] if k not in o]
        if missing:
            raise SpaceError(f"The {kind} {what!r} needs {', '.join(missing)}.")
        if spec.get("view") == "flat" and kind == "surface":
            raise SpaceError("A surface needs a scene in 3D.")
        mine = scope(spec, kind)
        made = {k: _compile(o[k], mine if k in PLACED else names, f"{what}, {k}") for k in PARTS if k in o}

        def plain(k: str, other: float) -> float:
            return made[k](*[now[n] for n in names]) if k in made else other
        if kind in ("curve", "surface"):
            for a, b in (("from", "to"), ("from2", "to2")):
                if (a in made or b in made) and not abs(plain(b, 2 * math.pi) - plain(a, 0.0)) > 0:
                    raise SpaceError(f"{what} covers no range.")
        drawn = 0
        points = list(_samples(kind, o, plain))
        for own in points:
            row = [own.get(n, now.get(n, 0.0)) for n in mine]
            at = [made[k](*row) if k in made else 0.0 for k in (("dx", "dy", "dz") if kind in ("flow", "field") else ("x", "y", "z"))]
            if all(math.isfinite(v) for v in at):
                drawn += 1
                if kind not in ("flow", "field"):
                    for axis, v in zip(seen, at):
                        axis.append(v)
                else:
                    seen[0] += [-1.0, 1.0]
                if kind in ("rod", "arrow"):
                    for axis, k in zip(seen, ("x2", "y2", "z2")):
                        axis.append(made[k](*row) if k in made else 0.0)
        if points and drawn * 4 < len(points):
            raise SpaceError(f"{what} has no value at most of its points; check its formulas and its range.")
    if not state and not any(max(a) - min(a) > 1e-9 for a in seen if a):
        raise SpaceError("Everything in the scene sits on one point.")
    for f in spec.get("figures", []):
        _compile(f["formula"], names, f"The figure {f['label']}")
    known = {p["id"]: p for p in params}
    for p in spec.get("presets", []):
        for k, v in p["set"].items():
            if k not in known:
                raise SpaceError(f"The example {p['label']!r} sets {k!r}, which is not a control.")
            q = known[k]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not (0 <= v < len(q["choices"]) and v == int(v) if "choices" in q else q["min"] <= v <= q["max"]):
                raise SpaceError(f"The example {p['label']!r} sets {k} outside its range.")


_SHOWS = {"curve": "x", "surface": "z", "ball": "x", "rod": "x", "arrow": "x2", "flow": "dx", "field": "dx"}


def items(spec: dict) -> list[tuple[str, str, str]]:
    return [(o["id"], o["label"], o.get("detail") or f"{_SHOWS[o['type']]} = {o[_SHOWS[o['type']]]}") for o in spec["objects"]]


def describe(spec: dict) -> str:
    out = f"Interactive {'flat' if spec.get('view') == 'flat' else '3D'} scene: {spec['title']}. {spec['summary']} "
    out += "Shows " + "; ".join(f"{o['label']} ({o['type']}{': ' + o['detail'] if o.get('detail') else ''})" for o in spec["objects"]) + "."
    if spec.get("parameters"):
        out += " Controls: " + ", ".join(f"{p['id']} = {p['choices'][int(p['value'])] if 'choices' in p else expr._num(p['value'])} ({p['label']})" for p in spec["parameters"]) + "."
    if spec.get("state"):
        out += " " + " ".join(f"{q['id']}' = {q['rate']}." for q in spec["state"])
    return out[:1800]


# -- what a model is asked for -----------------------------------------------------------------------------------
def _s(n: int) -> dict:
    return {"type": "string", "maxLength": n}


_N = {"type": "number"}


def _obj(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


def _arr(of: dict, lo: int, hi: int) -> dict:
    return {"type": "array", "items": of, "minItems": lo, "maxItems": hi}


MODEL_SCHEMA = _obj({
    "title": _s(72), "summary": _s(200), "view": {"enum": ["3d", "flat"]},
    "parameters": _arr(_obj({"id": _s(12), "label": _s(40), "value": _N, "min": _N, "max": _N, "unit": _s(12), "choices": _arr(_s(24), 2, 6)}, ["id", "label", "value"]), 0, 6),
    "state": _arr(_obj({"id": _s(12), "start": _s(60), "rate": _s(160)}, ["id", "start", "rate"]), 0, 8),
    "objects": _arr(_obj({"type": {"enum": list(OWN)}, "label": _s(40), "detail": _s(160), "color": {"enum": list(COLOURS)}, "color2": {"enum": list(COLOURS)},
                          **{k: _s(180) for k in ("x", "y", "z", "x2", "y2", "z2", "dx", "dy", "dz", "size", "shade")}, **{k: _s(60) for k in PLAIN},
                          "thick": _N, "trail": _N, "reach": _N, "trace": {"type": "boolean"}, "opacity": _N}, ["type", "label"]), 1, 10),
    "pace": _N, "figures": _arr(_obj({"label": _s(28), "formula": _s(120), "unit": _s(10)}, ["label", "formula"]), 0, 4),
    "presets": _arr(_obj({"label": _s(32), "set": {"type": "object", "additionalProperties": _N}}, ["label", "set"]), 0, 5),
    "notes": _arr(_s(200), 0, 4), "look": _arr(_s(200), 0, 3)}, ["title", "summary", "objects"])

HINT = (
    "You write a small scene in formulas, and Arnold draws it, lights it, scales it to the window and gives it its controls. Formulas use + - * / ^ ( ), sin cos tan exp ln sqrt abs min max floor mod atan2 if(c, a, b), "
    "pi, the ids of your parameters and state, and t (seconds, for movement). x is to the right, y goes away, z is up (view \"flat\" has only x and y). Objects: "
    "curve: x, y, z of s, from s = from to s = to (trace: true sends a pen along it). surface: x, y, z of u (from, to) and v (from2, to2); for z = f(x, y) write x \"u\", y \"v\". "
    "ball: one at x, y, z, or count of them, each a formula of its number i (0, 1, 2...) and n (how many); trail: how many points of path it leaves (50 to 3000). "
    "rod and arrow: from x, y, z to x2, y2, z2, also with count. flow: particles carried by dx, dy, dz, a formula of the place x, y, z, inside a box of half-size reach. field: arrows of the same. "
    "size is a radius, shade a value 0 to 1 between color and color2. state is for things that follow a law of motion: each quantity has a start and a rate (its d/dt), and a ball with x, y, z set to those "
    "quantities and a trail draws the path; pace is how many units of time pass each second. Never name a parameter or a state t, s, u, v, i or n. Give 2 to 5 parameters worth playing with, 2 or 3 presets, "
    "and up to 3 figures (numbers worth watching). Use the real mathematics of the subject and check each formula at two points.")

EXAMPLE = (
    '{"title": "A tired spiral stair (pattern only)", "summary": "Steps climb round a pole; a lamp slides along the rail.", "view": "3d", "parameters": [{"id": "R", "label": "Width", "value": 1.5, "min": 0.5, "max": 3}, '
    '{"id": "turns", "label": "Turns", "value": 2, "min": 1, "max": 5}, {"id": "side", "label": "Climbs", "value": 0, "choices": ["Left", "Right"]}], "objects": [{"type": "rod", "label": "Steps", "color": "amber", "color2": '
    '"rose", "count": "round(12*turns)", "x": "0", "y": "0", "z": "i/6", "x2": "R*cos(tau*i/12)", "y2": "if(side == 0, 1, -1)*R*sin(tau*i/12)", "z2": "i/6", "size": "0.3"}, {"type": "curve", "label": "Rail", "color": '
    '"blue", "x": "R*cos(tau*s)", "y": "if(side == 0, 1, -1)*R*sin(tau*s)", "z": "2*s", "from": "0", "to": "turns", "trace": true}], "figures": [{"label": "Height", "formula": "2*turns", "unit": "m"}], "presets": [{"label": '
    '"Narrow tower", "set": {"R": 0.7, "turns": 5}}], "notes": ["Every step turns a little further than the one before."]}')


# -- a model's reply -> a valid scene ---------------------------------------------------------------------------
_TYPES = {"line": "curve", "path": "curve", "parametric": "curve", "parametric_curve": "curve", "knot": "curve", "helix": "curve", "sphere": "ball", "point": "ball", "points": "ball", "dot": "ball", "dots": "ball",
          "balls": "ball", "particle": "ball", "body": "ball", "scatter": "ball", "segment": "rod", "edge": "rod", "bar": "rod", "bond": "rod", "vector": "arrow", "vectors": "arrow", "arrows": "arrow",
          "vector_field": "field", "particles": "flow", "stream": "flow", "current": "flow", "streamlines": "flow", "mesh": "surface", "parametric_surface": "surface", "plane": "surface", "sheet": "surface"}
_COLOUR = {"gray": "grey", "yellow": "amber", "gold": "amber", "pink": "rose", "magenta": "rose", "purple": "violet", "turquoise": "teal", "aqua": "cyan", "lime": "green", "silver": "grey", "black": "grey"}
_ALIAS = {"start": "from", "min": "from", "end": "to", "max": "to", "s_min": "from", "s_max": "to", "t_min": "from", "t_max": "to", "u_min": "from", "u_max": "to", "v_min": "from2", "v_max": "to2",
          "u_from": "from", "u_to": "to", "v_from": "from2", "v_to": "to2", "radius": "size", "r": "size", "vx": "dx", "vy": "dy", "vz": "dz", "u": "dx", "w": "dz", "number": "count", "colour": "color", "colour2": "color2",
          "x1": "x", "y1": "y", "z1": "z"}


def normalize(obj: dict, pt: bool) -> dict:
    """What the model meant, in Arnold's names; ``semantic`` decides whether it is a scene."""
    from .kind_normalize import _name, _ok, _rows, _spelled, formula
    from .normalize import _first, clean, num, slug

    taken = set(_LOCAL)
    renamed: dict[str, str] = {}
    source_ids: list[str] = []

    def named(r: dict, fallback: str) -> str:
        old = str(_first(r, "id", "symbol", "name", "label") or "").strip()
        new = _name(old, taken, fallback)
        if new in _LOCAL or new in _WORDS:
            new = _name(new + "0", taken, fallback)
        renamed.setdefault(old, new)
        source_ids.append(old)
        return new

    params, state = [], []
    for r in _rows(obj, "parameters", "params", "controls", "sliders")[:8]:
        new = named(r, "k")
        label = clean(_first(r, "label", "name", "id"), 40) or new
        choices = [c for c in (clean(x.get("label") if isinstance(x, dict) else x, 28) for x in (_first(r, "choices", "options") or []) if x is not None) if c][:6]
        value = num(_first(r, "value", "default", "start"))
        if len(choices) >= 2:
            params.append({"id": new, "label": label, "value": min(max(int(value or 0), 0), len(choices) - 1), "choices": choices})
            continue
        if value is None:
            continue
        lo, hi = num(_first(r, "min", "minimum", "from")), num(_first(r, "max", "maximum", "to"))
        if lo is None or hi is None or not lo < hi:
            lo, hi = (value / 4, value * 3) if value > 0 else (value * 3, value / 4) if value < 0 else (0.0, 1.0)
        row = {"id": new, "label": label, "value": value, "min": min(lo, value), "max": max(hi, value)}
        unit, step = clean(_first(r, "unit", "units"), 12), num(_first(r, "step"))
        if step and 0 < step <= (row["max"] - row["min"]) / 2:
            row["step"] = step
        params.append({**row, "unit": unit} if unit else row)
    for r in _rows(obj, "state", "variables", "states", "system")[:8]:
        state.append((named(r, "q"), r))
    names = [p["id"] for p in params] + ["t"] + [q for q, _ in state]

    def read(value: Any, own: tuple[str, ...], plain: bool = False) -> str:
        table = {k: v for k, v in renamed.items() if k not in own}
        return _spelled(formula(value, table), [n for n in names if n not in own] + list(() if plain else own))

    out: dict[str, Any] = {}
    if params:
        out["parameters"] = params
    if state:
        out["state"] = [{"id": q, "start": read(_first(r, "start", "initial", "value", "x0") if _first(r, "start", "initial", "value", "x0") is not None else 0, ()) or "0",
                         "rate": read(_first(r, "rate", "equation", "derivative", "formula", "change", "dt"), ()) or "0"} for q, r in state]
        pace = num(_first(obj, "pace", "speed", "time_scale"))
        if pace and 1e-6 <= abs(pace) <= 1e6:
            out["pace"] = abs(pace)
    objects, ids = [], set()
    for r in _rows(obj, "objects", "items", "elements", "shapes")[:14]:
        kind = str(_first(r, "type", "kind", "shape") or "").lower().strip().replace(" ", "_").replace("-", "_")
        kind = _TYPES.get(kind, kind)
        if kind not in OWN:
            kind = "surface" if "v" in r or "to2" in r else "curve" if "to" in r else "ball" if "x" in r else ""
        if kind not in OWN:
            continue
        own = OWN[kind]
        low = {str(k).lower().strip(): v for k, v in r.items()}
        for a, b in _ALIAS.items():
            if a in low and b not in low and not (a in ("u", "w") and kind not in ("flow", "field")) and not (a == "r" and "size" in low):
                low[b] = low.pop(a)
        for pair, (a, b) in (("range", ("from", "to")), ("s_range", ("from", "to")), ("t_range", ("from", "to")), ("u_range", ("from", "to")), ("v_range", ("from2", "to2"))):
            if isinstance(low.get(pair), list) and len(low[pair]) == 2:
                low.setdefault(a, low[pair][0]), low.setdefault(b, low[pair][1])
        for key, parts in (("position", ("x", "y", "z")), ("start", ("x", "y", "z")), ("end", ("x2", "y2", "z2")), ("from", ("x", "y", "z")), ("to", ("x2", "y2", "z2")), ("velocity", ("dx", "dy", "dz"))):
            if isinstance(low.get(key), list) and len(low[key]) in (2, 3):
                for k, v in zip(parts, low.pop(key)):
                    low.setdefault(k, v)
        raw = {k: str(low[k]) for k in PARTS if low.get(k) not in (None, "") and not isinstance(low[k], (dict, list, bool))}
        raw = _own_names(raw, kind, {*source_ids, *names})
        moves = raw.pop("_moves", "") and kind == "curve"
        o: dict[str, Any] = {"type": kind}
        for k, v in raw.items():
            text = read(v, own, plain=k in PLAIN)
            if text:
                o[k] = text
        if kind == "surface" and "z" in o:
            o.setdefault("x", "u"), o.setdefault("y", "v")
        for k in ("size", "shade", "count"):             # an extra that cannot be read is left out, the shape stays
            if k in o and not _ok(o[k], [n for n in names if n not in own] + (list(own) if k != "count" else [])):
                del o[k]
        label = clean(_first(r, "label", "name", "title", "id"), 40) or kind.capitalize()
        base = slug(_first(r, "id") or label)[:28] or kind
        ident, k = base, 2
        while ident in ids:
            ident, k = f"{base[:26]}-{k}", k + 1
        ids.add(ident)
        o.update(id=ident, label=label)
        detail = clean(_first(r, "detail", "description", "note"), 200)
        if detail:
            o["detail"] = detail
        for key in ("color", "color2"):
            c = str(low.get(key) or "").lower().strip()
            c = _COLOUR.get(c, c)
            if c in COLOURS:
                o[key] = c
        for key, lo, hi, kinds in (("thick", 0.01, 0.6, ("curve",)), ("trail", 2, 5000, ("ball", "flow")), ("reach", 0.01, 1e6, ("flow", "field")), ("opacity", 0.05, 1, ("surface",))):
            v = num(low.get(key))
            if v is not None and kind in kinds:
                o[key] = int(max(lo, min(hi if key != "trail" or kind == "ball" else 40, v))) if key == "trail" else max(lo, min(hi, v))
        for key, kinds in (("trace", ("curve",)), ("wire", ("surface",)), ("name", ("ball",))):
            if isinstance(low.get(key), bool) and low[key] and kind in kinds:
                o[key] = True
        if moves:
            o["trace"] = True
        objects.append(o)
    out["objects"] = objects
    view = str(_first(obj, "view") or "").lower()
    if view in ("flat", "2d") and not any(o["type"] == "surface" for o in objects):
        out["view"] = "flat"
    elif view not in ("3d", "") or not any(k in o for o in objects for k in ("z", "z2", "dz")):
        out["view"] = "flat"
    if out.get("view") == "flat":
        for o in objects:
            for k in ("z", "z2", "dz"):
                o.pop(k, None)
    figures = []
    for r in _rows(obj, "figures", "stats", "readouts")[:4]:
        text = read(_first(r, "formula", "value", "expression"), ())
        if text and _ok(text, names):
            row = {"label": clean(_first(r, "label", "name", "id"), 28) or "–", "formula": text}
            unit = clean(_first(r, "unit", "units"), 12)
            figures.append({**row, "unit": unit} if unit else row)
    if figures:
        out["figures"] = figures
    known = {p["id"]: p for p in params}
    presets = []
    for r in _rows(obj, "presets", "examples", "scenes")[:6]:
        given = _first(r, "set", "values", "params", "parameters")
        kept = {}
        for k, v in (given.items() if isinstance(given, dict) else []):
            p, v = known.get(renamed.get(str(k), str(k))), num(v) if not isinstance(v, str) else v
            if p is None:
                continue
            if "choices" in p:
                v = p["choices"].index(v) if v in p["choices"] else num(v)
                if v is not None and 0 <= int(v) < len(p["choices"]):
                    kept[p["id"]] = int(v)
            else:
                v = num(v)
                if v is not None:
                    kept[p["id"]] = min(p["max"], max(p["min"], v))
        label = clean(_first(r, "label", "name", "title"), 40)
        if kept and label:
            presets.append({"label": label, "set": kept})
    if presets:
        out["presets"] = presets
    for key, most in (("notes", 5), ("look", 4)):
        lines = [x for x in (clean(v, 210) for v in (_first(obj, key) or []) if isinstance(v, str)) if x][:most]
        if lines:
            out[key] = lines
    return out


_WORD = re.compile(r"(?<![A-Za-z0-9_])([A-Za-z_\u03b1-\u03c9][A-Za-z0-9_]*)")


def _own_names(raw: dict[str, str], kind: str, known: set[str]) -> dict[str, str]:
    """A model often calls the running value of a curve t or θ, and those of a surface θ and φ or x and y: give them the
    scene's own names. A name that is a slider or a quantity of the scene is left alone."""
    own = OWN[kind]
    if kind not in ("curve", "surface"):
        return raw
    keys = [k for k in PLACED if k in raw]
    text = " ".join(raw[k] for k in keys)
    used = list(dict.fromkeys(w for w in _WORD.findall(text) if w not in known and w.lower() not in _WORDS))
    if any(w in own for w in used):
        return raw
    free = [w for w in used if w != "t"]
    swap: dict[str, str] = {}
    if kind == "curve":
        if not free and re.search(r"(?<![A-Za-z0-9_])t(?![A-Za-z0-9_])", text):
            swap["t"] = "s"
        elif len(free) == 1:
            swap[free[0]] = "s"
    elif len(free) == 2:
        order = sorted(free) if set(free) in ({"x", "y"}, {"phi", "theta"}) and free[0] in ("y",) else free
        swap = dict(zip(order, own))
    elif len(free) == 1 and "t" in used:
        swap = {free[0]: "u", "t": "v"}
    if not swap:
        return raw
    out = {k: _WORD.sub(lambda m: swap.get(m[1], m[1]), v) if k in keys else v for k, v in raw.items()}
    if "t" in swap and kind == "curve":
        out["_moves"] = "1"
    return out
