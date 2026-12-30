"""The newer visual kinds: what their schema cannot say, their selectable parts and their description.

``spec.py`` stays the only door to the screen; it calls ``semantic``, ``items`` and ``describe`` here for the kinds
in ``KINDS``. The page repeats the same rules (``AV.semantics`` in each ``web/r_*.js``).

* ``lab``       an interactive simulation from the catalogue (``labs.py``)
* ``dynamics``  quantities that change over time by formulas (a system of differential equations)
* ``math``      a derivation, one line at a time, in TeX
* ``motion``    an animated explanation: objects on a stage and what they do, step by step
* ``lesson``    a short course: explanations, questions, exploration goals
* ``logic``     boolean formulas as a circuit and a truth table
* ``sheet``     a table with formulas, sorting, statistics and a chart
* ``calendar``  events on a month, a week or a list
* ``space``     a scene in 3D (or flat) whose shapes are formulas, with sliders (``space.py``)
* ``system``    parts, links and the steps something takes through them (``system.py``)
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from . import expr, labs, logic_expr, space, system

KINDS = ("lab", "dynamics", "math", "motion", "lesson", "logic", "sheet", "calendar", "space", "system")
SINGLE = ("lesson",)                             # kinds that need the whole stage (never a panel of a board)
_RESERVED = {*expr.F, *expr.ALIAS, *expr.CONST, "and", "or", "not", "t"}
# What each kind of object in a motion scene needs besides its id and type.
MOTION_NEEDS = {"text": ("text",), "tex": ("tex",), "dot": (), "circle": ("r",), "rect": ("w", "h"), "line": ("x2", "y2"), "arrow": ("x2", "y2"),
                "polygon": ("points",), "axes": ("w", "h", "from", "to", "low", "high"), "curve": ("on", "formula"), "area": ("on", "from", "to")}
MOTION_ACTS = {"draw": (), "fade_in": (), "fade_out": (), "move": ("x", "y"), "morph": ("to",), "turn": ("by",), "grow": ("by",), "paint": ("color",),
               "flash": (), "travel": ("at",), "wait": ()}
MAX_MOTION_SECONDS = 240


class KindError(ValueError):
    """The visual breaks a rule of its kind (the message is safe to show)."""


def _unique(values: list, what: str) -> None:
    if len(set(values)) != len(values):
        raise KindError(f"The visual repeats {what}.")


def _formula(text: str, names: list[str], where: str) -> Any:
    try:
        return expr.compile(text, names)
    except expr.ExprError as exc:
        raise KindError(f"{where}: {exc}.") from None


def _lab(spec: dict) -> None:
    try:
        labs.check(spec)
    except labs.LabError as exc:
        raise KindError(str(exc)) from None


def _dynamics(spec: dict) -> None:
    rows = spec["variables"] + spec.get("parameters", []) + spec.get("derived", [])
    ids = [r["id"] for r in rows]
    _unique(ids, "a name")
    for i in ids:
        if i in _RESERVED:                       # exact: T (temperature) is not t (time), E is not e
            raise KindError(f"{i!r} already means something in a formula.")
    names = [r["id"] for r in spec["variables"] + spec.get("parameters", [])] + ["t"]
    for source, what in [(v["rate"], f"The rate of {v['id']}") for v in spec["variables"]] + [(d["formula"], d["id"]) for d in spec.get("derived", [])]:
        for w in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", source):      # exact again: "T" must not pass as t, nor "rate" as r*a*t*e
            if w not in names and w.lower() not in _RESERVED - {"t"}:
                raise KindError(f"{what}: unknown name {w[:16]}.")
    for v in spec["variables"]:
        _formula(v["rate"], names, f"The rate of {v['id']}")
    for d in spec.get("derived", []):
        _formula(d["formula"], names, d["id"])
    for p in spec.get("parameters", []):
        if not p["min"] < p["max"] or not p["min"] <= p["value"] <= p["max"]:
            raise KindError(f"The range of {p['id']} does not contain its value.")
    if spec.get("view") == "phase" and len(spec["variables"]) < 2:
        raise KindError("A phase view needs two quantities.")


def _math(spec: dict) -> None:
    plot = spec.get("plot")
    if plot:
        if not plot["from"] < plot["to"]:
            raise KindError("The plot's range is reversed.")
        _formula(plot["formula"], ["x"], "The plot")


def _motion(spec: dict) -> None:
    objects = {o["id"]: o for o in spec["objects"]}
    _unique([o["id"] for o in spec["objects"]], "an object")
    for o in spec["objects"]:
        missing = [k for k in MOTION_NEEDS[o["type"]] if k not in o]
        if missing:
            raise KindError(f"The {o['type']} {o['id']!r} needs {', '.join(missing)}.")
        if o["type"] == "polygon" and len(o["points"]) % 2:
            raise KindError(f"The polygon {o['id']!r} has half a point.")
        if o["type"] == "axes" and not (o["from"] < o["to"] and o["low"] < o["high"]):
            raise KindError(f"The axes {o['id']!r} have a reversed range.")
        host = objects.get(o.get("on", ""))
        if o["type"] == "curve":
            if not host or host["type"] != "axes":
                raise KindError(f"The curve {o['id']!r} needs axes to stand on.")
            _formula(o["formula"], ["x"], f"The curve {o['id']!r}")
        elif o["type"] == "area" and (not host or host["type"] != "curve"):
            raise KindError(f"The area {o['id']!r} needs a curve above it.")
        elif o["type"] == "dot" and "on" in o and (not host or host["type"] not in ("curve", "axes")):
            raise KindError(f"The dot {o['id']!r} rides on something that is not a curve.")
        if "from" in o and "to" in o and not o["from"] < o["to"]:
            raise KindError(f"The range of {o['id']!r} is reversed.")
    total = 0.0
    for step in spec["steps"]:
        for a in step["actions"]:
            missing = [k for k in MOTION_ACTS[a["do"]] if k not in a]
            if a["do"] != "wait" and "id" not in a:
                missing.append("id")
            if missing:
                raise KindError(f"The action {a['do']!r} needs {', '.join(missing)}.")
            for key in ("id", "to"):
                if key in a and a[key] not in objects:
                    raise KindError(f"An action uses {a[key]!r}, which is not on the stage.")
            if a["do"] == "travel" and "on" not in objects[a["id"]]:
                raise KindError(f"Only a dot on a curve can travel ({a['id']!r} is not one).")
            total += a.get("seconds", 1)
    if total > MAX_MOTION_SECONDS:
        raise KindError("The animation is too long.")


def _lesson(spec: dict) -> None:
    needs = {"explain": (), "choice": ("options", "answer"), "number": ("answer",), "order": ("items",), "explore": ("lab", "goal")}
    for i, s in enumerate(spec["steps"]):
        missing = [k for k in needs[s["type"]] if k not in s]
        if missing:
            raise KindError(f"Step {i + 1} of the lesson needs {', '.join(missing)}.")
        if s["type"] == "choice":
            _unique(s["options"], "an answer")
            if int(s["answer"]) != s["answer"] or not 0 <= s["answer"] < len(s["options"]):
                raise KindError(f"Step {i + 1} marks an answer that does not exist.")
        if s["type"] == "order":
            _unique(s["items"], "an item to put in order")
        if "lab" in s:
            _lab({"lab": s["lab"], **{k: s[k] for k in ("preset", "params") if k in s}})
        if "goal" in s:
            goal, lab = s["goal"], labs.get(s.get("lab", ""))
            if lab is None:
                raise KindError(f"Step {i + 1} has a goal but nothing to explore.")
            if goal["figure"] not in {x[0] for x in lab.get("stats", [])} | set(labs.controls(lab)):
                raise KindError(f"Step {i + 1} measures {goal['figure']!r}, which the simulation does not show.")
            if "min" not in goal and "max" not in goal or goal.get("min", -1e300) > goal.get("max", 1e300):
                raise KindError(f"Step {i + 1} has a goal that cannot be reached.")
            c = labs.controls(lab).get(goal["figure"])
            if c and c["t"] != "slider":
                raise KindError(f"Step {i + 1} measures {goal['figure']!r}, which is not a number.")
            if c and (goal.get("min", c["min"]) > c["max"] or goal.get("max", c["max"]) < c["min"]):
                raise KindError(f"Step {i + 1} has a goal that cannot be reached.")
            if c and goal.get("min", -1e300) <= labs.opening(s)[goal["figure"]] <= goal.get("max", 1e300):
                raise KindError(f"Step {i + 1} has a goal that is met before anything is done.")


def _logic(spec: dict) -> None:
    names = [i["id"] for i in spec["inputs"]]
    _unique([n.lower() for n in names], "an input")
    _unique([o["label"] for o in spec["outputs"]], "an output")
    for o in spec["outputs"]:
        try:
            logic_expr.parse(o["formula"], names)
        except logic_expr.LogicError as exc:
            raise KindError(f"{o['label']}: {exc}.") from None


def letters(n: int) -> list[str]:
    return [chr(65 + i) for i in range(n)]


def _sheet(spec: dict) -> None:
    n = len(spec["columns"])
    _unique([c["name"] for c in spec["columns"]], "a column")
    if any(len(row) != n for row in spec["rows"]):
        raise KindError("Every row of a sheet needs one cell per column.")
    for i, c in enumerate(spec["columns"]):
        if "formula" in c:
            tree = _formula(c["formula"].lstrip("="), letters(n) + ["row"], f"Column {c['name']}").tree
            if expr.uses(tree, chr(65 + i)):
                raise KindError(f"Column {c['name']} is computed from itself.")


def day(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise KindError(f"{text} is not a date.") from None


def _calendar(spec: dict) -> None:
    if "today" in spec:
        day(spec["today"])
    for e in spec["events"]:
        first = day(e["date"])
        last = day(e["end"]) if "end" in e else first
        if last < first or (last - first).days > 400:
            raise KindError(f"{e['label']} ends before it starts.")
        for key in ("time", "until"):
            if key in e and not ("00:00" <= e[key] <= "23:59" and e[key][3:] <= "59"):
                raise KindError(f"{e[key]} is not a time of day.")
        if "until" in e and ("time" not in e or (first == last and e["until"] <= e["time"])):
            raise KindError(f"{e['label']} ends before it starts.")


def _space(spec: dict) -> None:
    try:
        space.semantic(spec)
    except space.SpaceError as exc:
        raise KindError(str(exc)) from None


def _system(spec: dict) -> None:
    try:
        system.semantic(spec)
    except system.SystemRuleError as exc:
        raise KindError(str(exc)) from None


_SEMANTIC = {"space": _space, "system": _system, "lab": _lab, "dynamics": _dynamics, "math": _math, "motion": _motion, "lesson": _lesson, "logic": _logic, "sheet": _sheet, "calendar": _calendar}


def semantic(spec: dict) -> None:
    _SEMANTIC[spec["kind"]](spec)


# -- parts and descriptions ------------------------------------------------------------------------------------
def _number(v: float) -> str:
    from .spec import format_number

    return format_number(v)


def plain(rich: str) -> str:
    """Text with $TeX$ as plain words (for descriptions and labels)."""
    s = re.sub(r"\\d?dot\s*(?:\{(\w+)\}|(\w))", lambda m: f"{m[1] or m[2]}′" + ("′" if m[0].startswith("\\ddot") else ""), rich.replace("$", ""))
    s = re.sub(r"\\(?:(?:mathbf|mathrm|text|operatorname|vec|hat|bar)\s*\{([^{}]*)\}|(?:left|right|quad|qquad)(?![A-Za-z]) ?|[,;!] ?)", lambda m: m[1] or "", s)
    for _ in range(4):                                # from the inside out: a fraction may hold another
        s = re.sub(r"\\d?frac\{([^{}]*)\}\{([^{}]*)\}", r"(\1)/(\2)", s)
        s = re.sub(r"([\^_])\{([^{}\\]{1,60})\}", lambda m: m[1] + (m[2] if re.fullmatch(r"\w+", m[2]) else f"({m[2]})"), s)
        s = re.sub(r"\\sqrt\{([^{}]*)\}", r"sqrt(\1)", s)
    s = s.replace("\\cdot", "·").replace("\\times", "×")
    return " ".join(re.sub(r"[{}\\]", "", s).split())


def items(spec: dict) -> list[tuple[str, str, str]]:
    kind = spec["kind"]
    clip = lambda s, n: s if len(s) <= n else s[:n - 1].rstrip() + "…"  # noqa: E731
    if kind == "lab":
        return labs.items(spec)
    if kind in ("space", "system"):
        return (space if kind == "space" else system).items(spec)
    if kind == "dynamics":
        return [(f"var-{i}", v["label"], f"{v['id']}′ = {v['rate']}, starts at {_number(v['start'])}{(' ' + v['unit']) if v.get('unit') else ''}")
                for i, v in enumerate(spec["variables"])]
    if kind == "math":
        return [(f"step-{i}", f"{i + 1}", plain(s.get("note") or s["tex"])) for i, s in enumerate(spec["steps"])]
    if kind == "motion":
        return [(f"scene-{i}", f"{i + 1}", plain(s["note"])) for i, s in enumerate(spec["steps"])]
    if kind == "lesson":
        return [(f"step-{i}", f"{i + 1}", clip(plain(s["text"]), 200)) for i, s in enumerate(spec["steps"])]
    if kind == "logic":
        return ([(f"in-{i}", x.get("label") or x["id"], f"Input {x['id']}") for i, x in enumerate(spec["inputs"])]
                + [(f"out-{i}", x["label"], x["formula"]) for i, x in enumerate(spec["outputs"])])
    if kind == "sheet":
        return ([(f"col-{i}", c["name"], c["formula"] if "formula" in c else c.get("unit") or c["name"]) for i, c in enumerate(spec["columns"])]
                + [(f"row-{i}", str(r[0]) if r[0] is not None else f"Row {i + 1}",
                    " · ".join(f"{c['name']} {_number(v) if isinstance(v, (int, float)) else v}" for c, v in zip(spec["columns"], r) if v is not None))
                   for i, r in enumerate(spec["rows"])])
    return [(f"event-{i}", e["label"], when(e) + (f" · {e['detail']}" if e.get("detail") else "")) for i, e in enumerate(spec["events"])]


def when(e: dict) -> str:
    out = e["date"] + (f" to {e['end']}" if e.get("end") and e["end"] != e["date"] else "")
    return out + (f", {e['time']}" if e.get("time") else "") + (f"–{e['until']}" if e.get("until") else "")


def describe(spec: dict) -> str:
    kind = spec["kind"]
    head = f"{spec['title']}. {spec['summary']}".strip()
    if kind == "lab":
        return labs.describe(spec)
    if kind in ("space", "system"):
        return (space if kind == "space" else system).describe(spec)
    if kind == "dynamics":
        return (f"Model over time: {head} " + " ".join(f"{v['id']} ({v['label']}) starts at {_number(v['start'])} and changes by {v['rate']}." for v in spec["variables"])
                + "".join(f" {p['id']} = {_number(p['value'])} ({p['label']})." for p in spec.get("parameters", [])))
    if kind == "math":
        return f"Derivation: {head} " + " ".join(f"({i + 1}) {plain(s['tex'])}." for i, s in enumerate(spec["steps"][:16]))
    if kind == "motion":
        return f"Animation: {head} " + " ".join(f"({i + 1}) {plain(s['note'])}" for i, s in enumerate(spec["steps"]))
    if kind == "lesson":
        return f"Interactive lesson: {head} " + " ".join(f"({i + 1}, {s['type']}) {plain(s['text'])}" for i, s in enumerate(spec["steps"]))[:1800]
    if kind == "logic":
        return f"Logic circuit: {head} Inputs {', '.join(i['id'] for i in spec['inputs'])}. " + " ".join(f"{o['label']} = {o['formula']}." for o in spec["outputs"])
    if kind == "sheet":
        names = ", ".join(c["name"] + (f" ({c['unit']})" if c.get("unit") else "") for c in spec["columns"])
        rows = "; ".join(d for i, _, d in items(spec) if i.startswith("row-"))[:1500]
        return f"Table with {len(spec['rows'])} rows: {head} Columns: {names}. {rows}."
    return f"Calendar of {spec['month']}: {head} " + "; ".join(f"{when(e)}: {e['label']}" for e in spec["events"][:60]) + "."
