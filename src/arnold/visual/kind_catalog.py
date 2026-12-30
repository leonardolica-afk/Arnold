"""What a model may choose, and fills in, for the newer visual kinds (pure; merged into ``catalog.CATALOG``).

Same shape as the entries of ``catalog.py``: a one-line rule for when the type fits, a narrow schema (smaller than
the page's own), a hint and a worked example. Two fields are new:

``tokens``  how much the reply may take (a lesson or an animation is longer than a chart);
``level``   how hard the type is to write well, 0-3 (``router.py`` picks the model from it).

The model writes data only: formulas for ``expr.py``, TeX for the page's KaTeX, moves from a fixed list. Nothing it
writes is ever run as code. ``kind_normalize.py`` turns its reply into the real visual.
"""
from __future__ import annotations

from typing import Optional

from . import space, system


def _s(n: int) -> dict:
    return {"type": "string", "maxLength": n}


_N, _B = {"type": "number"}, {"type": "boolean"}


def _arr(items: dict, lo: int, hi: int) -> dict:
    return {"type": "array", "items": items, "minItems": lo, "maxItems": hi}


def _obj(props: dict, required: Optional[list[str]] = None) -> dict:
    return {"type": "object", "properties": props, "required": list(props) if required is None else required, "additionalProperties": False}


HEAD = {"title": _s(72), "summary": _s(200)}
COLOURS = ["white", "grey", "blue", "amber", "teal", "rose", "violet", "orange", "green"]
DYNAMICS_SCHEMA = _obj({**HEAD,
                        "variables": _arr(_obj({"id": _s(12), "label": _s(40), "start": _N, "rate": _s(120), "unit": _s(12)}, ["id", "label", "start", "rate"]), 1, 5),
                        "parameters": _arr(_obj({"id": _s(12), "label": _s(40), "value": _N, "min": _N, "max": _N, "unit": _s(12)}, ["id", "label", "value", "min", "max"]), 0, 6),
                        "duration": _N, "time_unit": _s(12), "view": {"enum": ["time", "phase", "both"]}, "notes": _arr(_s(200), 0, 3)},
                       ["title", "summary", "variables", "parameters", "duration"])
MATH_SCHEMA = _obj({**HEAD, "steps": _arr(_obj({"tex": _s(300), "note": _s(200)}), 2, 12), "plot": _s(80), "from": _N, "to": _N}, ["title", "summary", "steps"])
MOTION_SCHEMA = _obj({**HEAD,
                      "objects": _arr(_obj({"id": _s(16), "type": {"enum": ["text", "tex", "dot", "circle", "rect", "line", "arrow", "polygon", "axes", "curve", "area"]},
                                            "x": _N, "y": _N, "x2": _N, "y2": _N, "w": _N, "h": _N, "r": _N, "size": _N, "text": _s(80), "tex": _s(160), "points": _arr(_N, 6, 24),
                                            "on": _s(16), "formula": _s(80), "at": _N, "from": _N, "to": _N, "low": _N, "high": _N, "color": {"enum": COLOURS}, "fill": _B}, ["id", "type"]), 2, 20),
                      "steps": _arr(_obj({"note": _s(200),
                                          "actions": _arr(_obj({"do": {"enum": ["draw", "fade_in", "fade_out", "move", "morph", "turn", "grow", "paint", "flash", "travel", "wait"]},
                                                                "id": _s(16), "x": _N, "y": _N, "to": _s(16), "by": _N, "at": _N, "color": {"enum": COLOURS}, "seconds": _N, "after": _B}, ["do"]), 1, 8)}), 2, 12)})
LESSON_SCHEMA = _obj({**HEAD,
                      "steps": _arr(_obj({"type": {"enum": ["explain", "choice", "number", "order"]}, "text": _s(500), "tex": _s(200), "options": _arr(_s(80), 2, 5), "answer": _N, "tolerance": _N,
                                          "unit": _s(12), "items": _arr(_s(80), 3, 6), "hint": _s(200), "why": _s(240)}, ["type", "text"]), 4, 10)})
LOGIC_SCHEMA = _obj({**HEAD, "inputs": _arr(_obj({"id": _s(8), "label": _s(32)}, ["id"]), 1, 5), "outputs": _arr(_obj({"label": _s(24), "formula": _s(160)}), 1, 4)})
SHEET_SCHEMA = _obj({**HEAD, "columns": _arr(_obj({"name": _s(32), "unit": _s(12), "formula": _s(80)}, ["name"]), 2, 8),
                     "rows": _arr(_arr({"type": ["string", "number", "null"]}, 2, 8), 2, 40), "chart": {"enum": ["none", "bar", "line", "scatter"]}}, ["title", "summary", "columns", "rows"])
CALENDAR_SCHEMA = _obj({**HEAD, "month": _s(7),
                        "events": _arr(_obj({"date": _s(10), "end": _s(10), "time": _s(5), "until": _s(5), "label": _s(40), "detail": _s(160), "group": _s(24)}, ["date", "label"]), 1, 60)})

ENTRIES: dict[str, dict] = {
    "lab": {"kind": "lab", "use": "an interactive simulation or experiment from Arnold's own collection, about its own subject", "schema": None, "hint": "", "template": True, "level": 0},
    "dynamics": {"kind": "dynamics", "schema": DYNAMICS_SCHEMA, "level": 2, "tokens": 2400,
                 "use": "a simulation of quantities that change over time by a rule: populations, cooling, savings, a drug in the blood, a chemical reaction",
                 "hint": "Each variable has a rate: how much it changes per unit of time (d/dt), as a formula of the variable ids, the parameter ids and t, with + - * / ^ ( ) and sin cos exp ln sqrt abs min max. "
                         "Ids are short names of letters (N, T, rabbits), never the word t. Put every constant the user may want to change into parameters with a range around its value. duration is long enough to see "
                         "what happens. Use well-known models (logistic growth, Newton's cooling, predator and prey, SIR) with plausible values; view \"both\" also draws one variable against another."},
    "math": {"kind": "math", "schema": MATH_SCHEMA, "level": 2, "tokens": 2400, "tex": True,
             "use": "a derivation, a proof or a worked solution, one line at a time",
             "hint": "Each step is one line of mathematics in TeX (tex, without $ signs) and a short note saying what was done and why. Every line follows from the one before; check each step. "
                     "Write backslashes twice, as JSON needs (\\\\frac{a}{b}). In a note, mathematics goes between $ signs. plot (optional) is a function of x worth drawing beside it, with its range from, to."},
    "motion": {"kind": "motion", "schema": MOTION_SCHEMA, "level": 3, "tokens": 5000, "tex": True,
               "use": "an animated explanation: shapes, curves and formulas that appear, move and turn into each other, step by step",
               "hint": "The stage is 16 wide and 9 high, centre (0, 0), y up: keep x between -7 and 7, y between -3.8 and 3.8, and leave room so that nothing overlaps. objects are everything that will ever be seen; "
                       "they start hidden and appear when a step draws them or fades them in. axes need w, h, from, to (x range), low, high (y range); a curve is \"on\" axes with a formula of x; a dot \"on\" a curve sits "
                       "at x = at and can travel; an area is under a curve from, to; polygon points are x, y pairs. morph turns the object id into the object named by to. Actions of one step play together, except those "
                       "with after true. 3 to 8 steps, each with one plain sentence as its note."},
    "lesson": {"kind": "lesson", "schema": LESSON_SCHEMA, "level": 3, "tokens": 4500, "tex": True,
               "use": "a short interactive lesson with questions the user answers (teach me, quiz me, practise)",
               "hint": "5 to 8 steps that build on each other: start with something concrete and surprising, ask before telling, one idea per step. choice: 3 or 4 options and answer = the index of the right one, counting "
                       "from 0; vary its position; wrong options are real misconceptions. number: answer is a number, tolerance how far off still counts. order: items in the right order (they are shuffled). Every "
                       "question has a hint that helps without giving it away and a why that explains the answer. Check every answer yourself. Mathematics goes between $ signs, with backslashes written twice."},
    "logic": {"kind": "logic", "schema": LOGIC_SCHEMA, "level": 1,
              "use": "a logic circuit and its truth table",
              "hint": "inputs are single letters; each output is a formula of them with and, or, not, xor, nand, nor, parentheses."},
    "sheet": {"kind": "sheet", "schema": SHEET_SCHEMA, "level": 2, "tokens": 3600,
              "use": "a table of figures to sort, compute with and chart (a budget, a plan, a data set)",
              "hint": "Each row has one cell per column: a number (no units, no thousands separators), a short text, or null. A column with a formula is computed from the others by letter (the first column is A: "
                      "\"B - C\", \"100*D/B\"); its cells are null."},
    "calendar": {"kind": "calendar", "schema": CALENDAR_SCHEMA, "level": 1, "tokens": 3600,
                 "use": "events or a plan on a calendar (a schedule, a study plan, a trip)",
                 "hint": "month is YYYY-MM, dates are YYYY-MM-DD, times are 24-hour HH:MM. end is the last day of an event of several days. group names what an event belongs to (at most 5 groups)."},
    "space": {"kind": "space", "schema": space.MODEL_SCHEMA, "level": 3, "tokens": 4200,
              "use": "an interactive 3D scene (or a flat curve) built from formulas, with sliders: knots, surfaces, parametric and polar curves, waves, orbits, fields, orbitals, helices, attractors, lattices, mechanisms",
              "hint": space.HINT},
    "system": {"kind": "system", "schema": system.MODEL_SCHEMA, "level": 2, "tokens": 3600,
               "use": "how a thing works inside: its parts as pictures, the links between them and a point of light that walks through it step by step (a machine, a pipeline, an architecture, an organ, a protocol)",
               "hint": system.HINT},
}

# The subjects are made up or trivial on purpose; a reply that repeats one is refused ("pattern only").
EXAMPLES: dict[str, str] = {
    "space": space.EXAMPLE,
    "system": system.EXAMPLE,
    "dynamics": '{"title": "A leaking bucket (pattern only)", "summary": "Water runs in at a steady rate and out through a hole.", "variables": [{"id": "W", "label": "Water", "start": 2, "rate": "inflow - leak*W", '
                '"unit": "L"}], "parameters": [{"id": "inflow", "label": "Tap", "value": 1.5, "min": 0, "max": 5, "unit": "L/min"}, {"id": "leak", "label": "Leak", "value": 0.25, "min": 0.05, "max": 1, "unit": '
                '"/min"}], "duration": 20, "time_unit": "min", "view": "time", "notes": ["The level settles where the leak is as fast as the tap."]}',
    "math": '{"title": "An even and an odd number (pattern only)", "summary": "Their sum is always odd.", "steps": [{"tex": "a = 2m, \\\\quad b = 2n + 1", "note": "Write the even one as $2m$ and the odd one as '
            '$2n + 1$."}, {"tex": "a + b = 2m + 2n + 1", "note": "Add them."}, {"tex": "a + b = 2(m + n) + 1", "note": "Twice a whole number, plus one: odd."}]}',
    "motion": '{"title": "A circle opens (pattern only)", "summary": "A line becomes the radius of a circle.", "objects": [{"id": "c", "type": "circle", "x": -3, "y": 0, "r": 2, "color": "blue"}, {"id": "r", "type": '
              '"line", "x": -3, "y": 0, "x2": -1, "y2": 0, "color": "amber"}, {"id": "a", "type": "tex", "x": 3, "y": 0, "tex": "2 \\\\pi r"}, {"id": "b", "type": "tex", "x": 3, "y": 0, "tex": "\\\\pi r^2"}], "steps": '
              '[{"note": "Take a radius.", "actions": [{"do": "draw", "id": "r"}]}, {"note": "Swing it around: the edge has this length.", "actions": [{"do": "draw", "id": "c", "seconds": 1.6}, {"do": "draw", "id": '
              '"a", "after": true}]}, {"note": "The inside has this area.", "actions": [{"do": "morph", "id": "a", "to": "b"}, {"do": "flash", "id": "c"}]}]}',
    "lesson": '{"title": "Reading a bus timetable (pattern only)", "summary": "Three quick steps.", "steps": [{"type": "explain", "text": "Every row is a stop and every column a bus. Read down a column to follow one bus."}, '
              '{"type": "choice", "text": "You want to know when the second bus reaches the park. Where do you look?", "options": ["First row, second column", "The park\'s row, second column", "The last column"], '
              '"answer": 1, "hint": "Rows are stops.", "why": "The row picks the stop, the column picks the bus."}, {"type": "number", "text": "A bus leaves at 10:40 and arrives at 11:05. How many minutes is that?", '
              '"answer": 25, "tolerance": 0, "unit": "min", "hint": "How far is it to 11:00?", "why": "20 minutes to the full hour, then 5 more."}, {"type": "order", "text": "Put these in the order you do them.", '
              '"items": ["Find your stop", "Find the next departure", "Walk to the stop", "Get on"], "why": "You need the time before you leave."}]}',
    "logic": '{"title": "A door alarm (pattern only)", "summary": "It rings when the door is open and nobody turned it off.", "inputs": [{"id": "D", "label": "Door open"}, {"id": "M", "label": "Muted"}], "outputs": '
             '[{"label": "Alarm", "formula": "D and not M"}]}',
    "sheet": '{"title": "A school bake sale (pattern only)", "summary": "What each cake cost and brought in.", "columns": [{"name": "Cake"}, {"name": "Cost", "unit": "€"}, {"name": "Sold for", "unit": "€"}, {"name": '
             '"Left over", "unit": "€", "formula": "C - B"}], "rows": [["Lemon", 4, 11, null], ["Carrot", 5, 9, null], ["Plum", 3, 8, null]], "chart": "bar"}',
    "calendar": '{"title": "Painting the shed (pattern only)", "summary": "A small job over one week.", "month": "2031-05", "events": [{"date": "2031-05-03", "label": "Buy paint", "group": "Shopping"}, {"date": '
                '"2031-05-05", "end": "2031-05-07", "label": "Paint", "group": "Work"}, {"date": "2031-05-08", "time": "15:00", "until": "16:00", "label": "Second look", "group": "Work"}]}',
}
# How hard the older types are to write well (types not listed: 1 for infographics, 2 for the rest).
LEVELS = {"stats": 1, "compare": 1, "proportion": 1, "timeline": 1, "gauge": 1, "pie": 1, "donut": 1, "bar": 1, "bar_horizontal": 1, "model": 3, "molecule": 2, "sankey": 2, "bar_race": 2, "sunburst": 2}
