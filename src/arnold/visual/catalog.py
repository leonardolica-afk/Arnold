"""The catalog of visual types a model may choose, and what it fills in for each (pure).

Each entry maps a *type id* (what a person would call it: "flowchart", "donut", "globe",
"double_slit") to the spec kind it becomes, a one-line rule for when it fits (used in the decide
prompt), and either ``template`` (built without the model: known science, math, geography) or a
small per-type JSON schema the model fills. The per-type schemas are deliberately narrower than
the full spec schema (no version/kind/source fields, smaller lists): small local models fill a
narrow, constrained schema far more reliably. ``normalize`` maps the reply onto the real spec.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Optional

from . import charts, kind_catalog


def _s(n: int) -> dict:
    return {"type": "string", "maxLength": n}


_N = {"type": "number"}


def _arr(items: dict, lo: int, hi: int) -> dict:
    return {"type": "array", "items": items, "minItems": lo, "maxItems": hi}


def _obj(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


HEAD = {"title": _s(72), "summary": _s(200)}
GRAPH_SCHEMA = _obj({**HEAD,
                     "nodes": _arr(_obj({"id": _s(32), "label": _s(30), "detail": _s(200)}, ["id", "label", "detail"]),
                                   3, 14),
                     "edges": _arr(_obj({"source": _s(32), "target": _s(32)}, ["source", "target"]), 1, 28)},
                    ["title", "summary", "nodes", "edges"])
FLOW_SCHEMA = _obj({**HEAD,
                    "nodes": _arr(_obj({"id": _s(32), "label": _s(30), "detail": _s(200),
                                        "shape": {"enum": ["start", "process", "decision", "data", "end"]}},
                                       ["id", "label", "detail", "shape"]), 3, 14),
                    "edges": _arr(_obj({"source": _s(32), "target": _s(32), "label": _s(20)}, ["source", "target"]),
                                  1, 28)},
                   ["title", "summary", "nodes", "edges"])
CATEGORICAL_SCHEMA = _obj({**HEAD, "unit": _s(16), "x_label": _s(40), "y_label": _s(40),
                           "categories": _arr(_s(32), 2, 30),
                           "series": _arr(_obj({"name": _s(32), "values": _arr(_N, 2, 30)}, ["name", "values"]), 1, 5)},
                          ["title", "summary", "unit", "categories", "series"])
TWO_SERIES_SCHEMA = _obj({**HEAD, "unit": _s(16), "categories": _arr(_s(32), 2, 16),
                          "series": _arr(_obj({"name": _s(32), "values": _arr(_N, 2, 16)}, ["name", "values"]), 2, 2)},
                         ["title", "summary", "unit", "categories", "series"])
PARTS_SCHEMA = _obj({**HEAD, "unit": _s(16),
                     "items": _arr(_obj({"label": _s(32), "value": _N}, ["label", "value"]), 2, 12)},
                    ["title", "summary", "unit", "items"])
NESTED_SCHEMA = _obj({**HEAD, "unit": _s(16),
                      "items": _arr(_obj({"label": _s(32), "value": _N,
                                          "children": _arr(_obj({"label": _s(32), "value": _N}, ["label", "value"]), 1, 6)},
                                         ["label", "value"]), 2, 8)},
                     ["title", "summary", "unit", "items"])
POINTS_SCHEMA = _obj({**HEAD, "x_label": _s(40), "y_label": _s(40),
                      "groups": _arr(_obj({"name": _s(32),
                                           "points": _arr(_obj({"x": _N, "y": _N, "label": _s(32)}, ["x", "y"]), 3, 40)},
                                          ["name", "points"]), 1, 4)},
                     ["title", "summary", "x_label", "y_label", "groups"])
BUBBLE_SCHEMA = _obj({**HEAD, "x_label": _s(40), "y_label": _s(40),
                      "groups": _arr(_obj({"name": _s(32),
                                           "points": _arr(_obj({"x": _N, "y": _N, "size": _N, "label": _s(32)},
                                                               ["x", "y", "size", "label"]), 3, 30)},
                                          ["name", "points"]), 1, 4)},
                     ["title", "summary", "x_label", "y_label", "groups"])
BOX_SCHEMA = _obj({**HEAD, "unit": _s(16),
                   "boxes": _arr(_obj({"label": _s(32), "min": _N, "q1": _N, "median": _N, "q3": _N, "max": _N},
                                      ["label", "min", "q1", "median", "q3", "max"]), 2, 10)},
                  ["title", "summary", "unit", "boxes"])
HEAT_SCHEMA = _obj({**HEAD, "unit": _s(16),
                    "matrix": _obj({"x": _arr(_s(24), 2, 12), "y": _arr(_s(24), 2, 12),
                                    "values": _arr(_arr(_N, 2, 12), 2, 12)}, ["x", "y", "values"])},
                   ["title", "summary", "matrix"])
GAUGE_SCHEMA = _obj({**HEAD, "label": _s(40), "value": _N, "min": _N, "max": _N, "unit": _s(16),
                     "bands": _arr(_obj({"to": _N, "label": _s(24)}, ["to", "label"]), 2, 6)},
                    ["title", "summary", "label", "value", "min", "max", "unit"])
SANKEY_SCHEMA = _obj({**HEAD, "unit": _s(16),
                      "links": _arr(_obj({"source": _s(32), "target": _s(32), "value": _N}, ["source", "target", "value"]),
                                    2, 24)},
                     ["title", "summary", "unit", "links"])
RACE_SCHEMA = _obj({**HEAD, "unit": _s(16), "categories": _arr(_s(32), 3, 10),
                    "frames": _arr(_obj({"label": _s(24), "values": _arr(_N, 3, 10)}, ["label", "values"]), 3, 16)},
                   ["title", "summary", "unit", "categories", "frames"])
FUNCTION_SCHEMA = _obj({"title": _s(72), "expressions": _arr(_s(60), 1, 4), "x_min": _N, "x_max": _N},
                       ["title", "expressions", "x_min", "x_max"])
PLACES_SCHEMA = _obj({**HEAD, "unit": _s(16), "countries": _arr(_obj({"name": _s(40), "detail": _s(200), "value": _N}, ["name", "detail"]), 0, 40),
                      "markers": _arr(_obj({"label": _s(40), "lat": _N, "lon": _N, "value": _N}, ["label", "lat", "lon"]), 0, 40)},
                     ["title", "summary", "countries"])
GEO_SCHEMA = _obj({**HEAD, "unit": _s(16),
                   "countries": _arr(_obj({"name": _s(40), "detail": _s(200), "value": _N}, ["name", "detail"]), 1, 24),
                   "markers": _arr(_obj({"label": _s(40), "lat": _N, "lon": _N, "detail": _s(200)},
                                        ["label", "lat", "lon"]), 0, 10)},
                  ["title", "summary", "countries"])
SHAPES_SCHEMA = _obj({"shapes": _arr({"enum": ["cube", "cuboid", "sphere", "cylinder", "cone", "torus", "pyramid",
                                               "prism", "tetrahedron", "octahedron", "dodecahedron", "icosahedron"]},
                                     1, 6)}, ["shapes"])
ATOM_SCHEMA = _obj({"element": _s(24)}, ["element"])
_INDEX = {"type": "integer", "minimum": 0}
MOLECULE_SCHEMA = _obj({"name": _s(40), "formula": _s(24), "atoms": _arr(_s(2), 1, 60),
                        "bonds": _arr(_obj({"a": _INDEX, "b": _INDEX, "order": {"enum": [1, 2, 3]}},
                                           ["a", "b", "order"]), 0, 80)},
                       ["name", "formula", "atoms", "bonds"])
_VEC3 = _arr(_N, 3, 3)
MODEL_SCHEMA = _obj({**HEAD,
                     "parts": _arr(_obj({"shape": {"enum": ["box", "sphere", "cylinder", "cone", "torus", "capsule",
                                                            "pyramid", "hemisphere", "torus_knot", "tetrahedron",
                                                            "octahedron", "dodecahedron", "icosahedron", "prism"]},
                                         "label": _s(32), "position": _VEC3, "size": _VEC3, "rotation": _VEC3,
                                         "color": _s(24),
                                         "finish": {"enum": ["matte", "glossy", "metal", "glass", "glow"]}},
                                        ["shape", "label", "position", "size", "color"]), 1, 30),
                     "motion": {"enum": ["none", "spin", "float"]}},
                    ["title", "summary", "parts"])
SURFACE_SCHEMA = _obj({"title": _s(72), "expression": _s(80), "x_min": _N, "x_max": _N, "y_min": _N, "y_max": _N},
                      ["title", "expression", "x_min", "x_max", "y_min", "y_max"])
PLANET_SCHEMA = _obj({"highlight": {"enum": ["none", "mercury", "venus", "earth", "mars", "jupiter", "saturn",
                                             "uranus", "neptune"]}}, ["highlight"])
STATS_SCHEMA = _obj({**HEAD,
                     "items": _arr(_obj({"label": _s(40), "value": _N, "unit": _s(12), "detail": _s(160)},
                                        ["label", "value", "unit", "detail"]), 2, 6)},
                    ["title", "summary", "items"])
TIMELINE_SCHEMA = _obj({**HEAD,
                        "events": _arr(_obj({"date": _s(24), "label": _s(40), "detail": _s(200)},
                                            ["date", "label", "detail"]), 3, 12)},
                       ["title", "summary", "events"])
COMPARE_SCHEMA = _obj({**HEAD, "columns": _arr(_s(24), 2, 4),
                       "rows": _arr(_obj({"label": _s(32), "values": _arr(_s(60), 2, 4)}, ["label", "values"]), 3, 10)},
                      ["title", "summary", "columns", "rows"])
PROPORTION_SCHEMA = _obj({**HEAD,
                          "items": _arr(_obj({"label": _s(40), "value": {"type": "number", "minimum": 0, "maximum": 100},
                                              "detail": _s(160)}, ["label", "value"]), 1, 4)},
                         ["title", "summary", "items"])


def _e(kind: str, use: str, schema: Optional[dict] = None, hint: str = "", **extra) -> dict:
    return {"kind": kind, "use": use, "schema": schema, "hint": hint, **extra}


CATALOG: dict[str, dict] = {
    # diagrams
    "flowchart": _e("graph", "the steps of a process or algorithm, with decisions and branches", FLOW_SCHEMA,
                    "Use shape start for the first step, end for the last, decision for yes/no questions (label "
                    "their outgoing edges \"yes\"/\"no\"), data for inputs/outputs, process otherwise."),
    "cycle": _e("graph", "a repeating cycle (water cycle, life cycle, feedback loop)", GRAPH_SCHEMA,
                "List the stages in order; the last stage connects back to the first."),
    "hierarchy": _e("graph", "a classification, taxonomy, family tree or organisation chart", GRAPH_SCHEMA,
                    "Edges go from parent to child; one root."),
    "mind_map": _e("graph", "ideas or aspects around one central topic", GRAPH_SCHEMA,
                   "The first node is the central topic; edges go from it to each idea (and idea to sub-idea)."),
    "network": _e("graph", "things connected in many directions (systems, relationships, architecture)",
                  GRAPH_SCHEMA, "Edges point in the direction of flow or dependency."),
    # charts
    "bar": _e("plot", "one measure compared across a few categories", CATEGORICAL_SCHEMA,
              "One series. Categories are the things compared.", chart="bar"),
    "bar_horizontal": _e("plot", "a ranking, many categories, or long category names", CATEGORICAL_SCHEMA,
                         "One series, sorted from largest to smallest.", chart="bar_horizontal"),
    "bar_grouped": _e("plot", "two to four measures side by side for each category (double bar)", CATEGORICAL_SCHEMA,
                      "One series per measure; every series has one value per category.", chart="bar_grouped"),
    "bar_stacked": _e("plot", "parts that add up to a total within each category", CATEGORICAL_SCHEMA,
                      "One series per part; every series has one value per category.", chart="bar_stacked"),
    "line": _e("plot", "how one or several measures change over time (a trend since some year)", CATEGORICAL_SCHEMA,
               "Categories are the time points in order (years, months); one series per measure.", chart="line"),
    "area": _e("plot", "one quantity over time, emphasising volume", CATEGORICAL_SCHEMA,
               "Categories are time points in order.", chart="area"),
    "area_stacked": _e("plot", "how the parts of a total change over time", CATEGORICAL_SCHEMA,
                       "Categories are time points; one series per part.", chart="area_stacked"),
    "combo": _e("plot", "two measures with different units over the same categories (bars plus a line)",
                TWO_SERIES_SCHEMA, "Exactly two series: first drawn as bars, second as a line.", chart="combo"),
    "pie": _e("plot", "the shares of one whole, 2 to 6 parts", PARTS_SCHEMA,
              "Items are the parts; values are amounts or percentages of the same whole.", chart="pie"),
    "donut": _e("plot", "the shares of one whole, 2 to 8 parts (budget, composition, market share)", PARTS_SCHEMA,
                "Items are the parts of the same whole.", chart="donut"),
    "treemap": _e("plot", "many parts of a whole, sized by value", PARTS_SCHEMA, "Items are the parts.",
                  chart="treemap"),
    "sunburst": _e("plot", "a whole split in two levels (categories and their sub-parts)", NESTED_SCHEMA,
                   "Each item may have children; a parent's value is the sum of its children.", chart="sunburst"),
    "funnel": _e("plot", "stages that narrow down (conversion, recruitment, selection)", PARTS_SCHEMA,
                 "Items are the stages in order, from the largest to the smallest.", chart="funnel"),
    "scatter": _e("plot", "the relationship between two numeric measures across many items", POINTS_SCHEMA,
                  "Each point is one item with x and y; label the notable points.", chart="scatter"),
    "bubble": _e("plot", "two numeric measures plus a third shown as bubble size", BUBBLE_SCHEMA,
                 "Each point has x, y, size and a label.", chart="bubble"),
    "histogram": _e("plot", "the distribution of one numeric measure", CATEGORICAL_SCHEMA,
                    "Categories are value ranges (bins) in order, like \"0-10\"; one series of counts.",
                    chart="histogram"),
    "boxplot": _e("plot", "the spread of a measure across groups (median, quartiles, range)", BOX_SCHEMA,
                  "One box per group with min <= q1 <= median <= q3 <= max.", chart="boxplot"),
    "heatmap": _e("plot", "a value across two dimensions (grid, schedule, correlation)", HEAT_SCHEMA,
                  "values has one row per y label, each row one value per x label.", chart="heatmap"),
    "radar": _e("plot", "several attributes compared for one to three subjects", CATEGORICAL_SCHEMA,
                "Categories are the attributes (3 to 8); one series per subject on the same scale.", chart="radar"),
    "gauge": _e("plot", "one value on a scale (progress, a percentage, a score)", GAUGE_SCHEMA, "bands only when the scale has known levels (good, fair, poor).", chart="gauge"),
    "waterfall": _e("plot", "how a starting value becomes a final value through gains and losses", CATEGORICAL_SCHEMA,
                    "One series: the first value is the start, then positive gains and negative losses.",
                    chart="waterfall"),
    "pareto": _e("plot", "causes or categories ranked by size with their cumulative share", CATEGORICAL_SCHEMA,
                 "One series of counts or amounts.", chart="pareto"),
    "sankey": _e("plot", "flows from sources to destinations (energy, money, people, materials)", SANKEY_SCHEMA,
                 "Each link goes from a source to a target with a value; flows never loop back.", chart="sankey"),
    "dumbbell": _e("plot", "two values per category, such as before and after", TWO_SERIES_SCHEMA,
                   "Exactly two series (for example the two years compared).", chart="dumbbell"),
    "bar_race": _e("plot", "a ranking that changes over time, animated", RACE_SCHEMA,
                   "Categories are the competitors; each frame is a time point with one value per category.",
                   chart="bar_race"),
    "polar_bar": _e("plot", "values over cyclic categories (months, hours, compass directions)", CATEGORICAL_SCHEMA,
                    "Categories in their cyclic order.", chart="polar_bar"),
    "function": _e("plot", "a mathematical function y = f(x), a curve or an equation", FUNCTION_SCHEMA,
                   "expressions use x, + - * / ^, parentheses, sin cos tan exp ln log sqrt abs, pi.", chart="xy"),
    # geography
    "globe": _e("globe", "where a country or place is on Earth (3D globe)", GEO_SCHEMA,
                "Countries by their English name. Markers only for well-known places with their real coordinates."),
    "map": _e("map", "values or places across several countries, or where many places crowd together (flat world map)", PLACES_SCHEMA,
              "Countries by their English name; give a value per country when comparing a measure."),
    # 3D science (templates: figures come from fixed tables)
    "solar_system": _e("scene", "the planets, their orbits and sizes", PLANET_SCHEMA, template=True,
                       scene="solar_system"),
    "atom": _e("scene", "the structure of an atom of one element", ATOM_SCHEMA, template=True, scene="atom"),
    "shapes": _e("scene", "3D geometric solids (cube, sphere, pyramid...)", SHAPES_SCHEMA, template=True,
                 scene="shapes"),
    "molecule": _e("scene", "the 3D structure of one molecule (water, CO2, caffeine...): its atoms and bonds",
                   MOLECULE_SCHEMA, "atoms: every atom's element symbol, hydrogens included (the first atom is index 0). "
                   "bonds: two atom indexes and the order 1, 2 or 3; every atom keeps its usual number of bonds (C 4, "
                   "N 3, O 2, H 1).", scene="molecule"),
    "model": _e("scene", "a 3D model of an object built from simple solids (a rocket, a house, a rainbow torus)",
                MODEL_SCHEMA, "Build the object from 2 to 30 solids that touch. position is the centre [x, y, z] with "
                "y up, size the width, height and depth, rotation in degrees [x, y, z]. A sloped roof is a prism: a triangle "
                "as wide and tall as its size, as deep as the house, ridge on top. color: a colour name, "
                "\"#rrggbb\" or \"rainbow\". Label every part (\"Wheel\", \"Roof\").", scene="model"),
    "surface": _e("scene", "a 3D surface z = f(x, y) (a saddle, a paraboloid, ripples)", SURFACE_SCHEMA,
                  "expression uses x and y with + - * / ^, parentheses, sin cos tan exp ln log sqrt abs, pi "
                  "(for example \"sin(x) * cos(y)\").", scene="surface"),
    # simulations (templates)
    "double_slit": _e("sim", "wave interference, the double-slit experiment, diffraction", template=True,
                      sim="double_slit"),
    "pendulum": _e("sim", "a pendulum, its period and gravity", template=True, sim="pendulum"),
    "projectile": _e("sim", "thrown or launched objects and their trajectory", template=True, sim="projectile"),
    "vectorscope": _e("sim", "Lissajous figures, phase between two signals, oscilloscope XY", template=True,
                      sim="vectorscope"),
    "harmonics": _e("sim", "Fourier series, harmonics, how sine waves add into other waves", template=True,
                    sim="harmonics"),
    "spring": _e("sim", "springs and simple harmonic motion", template=True, sim="spring"),
    "wave": _e("sim", "standing waves, vibrating strings, resonance", template=True, sim="wave"),
    "orbit": _e("orbit", "orbits, satellites, orbital speed and escape velocity", template=True),
    # infographics
    "stats": _e("stats", "two to six key figures shown as big numbers", STATS_SCHEMA),
    "timeline": _e("timeline", "dated events in order (a history, a biography, milestones)", TIMELINE_SCHEMA,
                   "Dates as written (\"1969\", \"May 1945\", \"300 BC\"), oldest first."),
    "compare": _e("compare", "a qualitative comparison of 2 to 4 options across criteria (X vs Y, pros and cons)",
                  COMPARE_SCHEMA, "Columns are the options; each row is one criterion with one short value per option."),
    "proportion": _e("proportion", "how common something is: one to four separate rates in a population (\"1 in 4 "
                     "people\", \"30% of adults\"), never the parts of one whole", PROPORTION_SCHEMA,
                     "Values are percentages from 0 to 100."),
}

for _id, _chart in charts.CHARTS.items():        # one entry per chart type of charts.py
    CATALOG[_id] = _e("plot", _chart["use"], _chart["schema"] or CATEGORICAL_SCHEMA, _chart["hint"], chart=_id)
CATALOG.update(kind_catalog.ENTRIES)     # labs, dynamics, maths, motion, lessons, logic, sheets, calendars
TYPE_IDS = tuple(CATALOG)
DATA_TYPES = tuple(t for t, e in CATALOG.items() if e["kind"] in ("plot", "stats", "proportion", "map")
                   and t != "function")


def catalog_text(types: Optional[list[str]] = None) -> str:
    """One line per type for the decide prompt."""
    return "\n".join(f"- {t}: {CATALOG[t]['use']}" for t in (types or TYPE_IDS) if t in CATALOG)


DECIDE_RULES = """You choose the visual that best explains an answer on Arnold's screen, next to the text.
Return exactly one compact JSON object (one line, no indentation): {"visual": true or false, "title": "...", "panels": [{"type": "...", "focus": "..."}]}
- "visual": false when a picture adds nothing: greetings, small talk, a single fact or number (a price, a date,
  a name, a definition), translations, code, jokes, opinions, or a short answer.
- otherwise "visual": true and 1 panel. Use 2 to 4 panels when the answer covers clearly different things
  one after the other (for example where a country is, then how its population changed); list them in the order
  the answer talks about them: they are shown in that order while Arnold speaks.
- "type" is one id from the catalog below (only the types that fit this answer are listed); pick the one whose
  rule fits best: a place -> globe (several places, or values by country -> map); change over time -> line;
  where something comes from and where it goes (energy, money, materials) -> sankey;
  shares of a whole -> donut; ranking -> bar_horizontal; dated events -> timeline; X vs Y in words -> compare;
  causes, factors or aspects of a topic -> mind_map; kinds of something -> hierarchy; a procedure with steps or
  decisions -> flowchart; a physical phenomenon with a simulation in the catalog -> that simulation; quantities that
  change by a rule (growth, cooling, savings) -> dynamics; a shape, a path or a mechanism that formulas describe
  (a curve or surface in 3D, a field, particles in motion) -> space; what happens inside a machine, a body, a piece
  of software or an organisation, part by part -> system; a derivation or a worked solution -> math; an idea that is
  best seen moving -> motion; figures to compute with -> sheet; a plan with dates -> calendar.
- Never use a flowchart for something that is not a procedure: not for a place, a history, a list of facts, or
  the reasoning behind your answer.
- "focus": a few words saying what this panel shows.
- "title": at most 72 characters.
Catalog:
@CATALOG@
Examples:
Q: how much does a Lamborghini cost? -> {"visual": false, "title": "", "panels": []}
Q: thanks, that's great -> {"visual": false, "title": "", "panels": []}
Q: where is Hungary in Europe? -> {"visual": true, "title": "Hungary in Central Europe", "panels": [{"type": "globe", "focus": "Hungary and its neighbours"}]}
Q: how did productivity and wages change since the 1970s? -> {"visual": true, "title": "Productivity vs wages since 1970", "panels": [{"type": "line", "focus": "productivity and wage indexes by decade"}]}
Q: how does binary search work? -> {"visual": true, "title": "Binary search", "panels": [{"type": "flowchart", "focus": "the loop that halves the range"}]}
Q: why did the Roman Empire fall? -> {"visual": true, "title": "Why Rome fell", "panels": [{"type": "mind_map", "focus": "the main causes"}]}
Q: explain the double slit experiment -> {"visual": true, "title": "Double-slit interference", "panels": [{"type": "double_slit", "focus": "interference fringes"}]}
Q: compare the economies of Brazil and Mexico -> {"visual": true, "title": "Brazil and Mexico", "panels": [{"type": "map", "focus": "the two countries"}, {"type": "bar_grouped", "focus": "GDP, population and GDP per person"}]}
Q: what shape is a methane molecule? -> {"visual": true, "title": "Methane", "panels": [{"type": "molecule", "focus": "CH4, a tetrahedron"}]}
Q: make a 3D model of a rocket -> {"visual": true, "title": "A rocket", "panels": [{"type": "model", "focus": "body, fins and nose cone"}]}"""

COMPOSE_RULES = """You fill in one panel of an interactive visual on Arnold's screen, next to the answer.
Return exactly one compact JSON object (one line, no indentation) with the requested fields and nothing else
(no prose, no code fences).
Type: @TYPE@ - @USE@
@HINT@
Rules:
- Use the facts and numbers in the answer first; add only well-established general knowledge, and only
  when you are confident of it. Never invent precise statistics: if you only know rough values, round them.
- Plain text only (no markdown, no "<" or ">", no links). Short labels. Write in the language of the question.
- "title": at most 72 characters. "summary": one sentence saying what the panel shows."""

COMPOSE_EXAMPLE = {
    # Deliberately fictional subjects: these show the format only. A reply that repeats their numbers or
    # steps is rejected (``copies_example``), so a model cannot pass the pattern off as an answer.
    "line": '{"title": "Visitors to Hill Park (pattern only)", "summary": "Weekend visits grew faster than weekday '
            'visits.", "unit": "thousand", "categories": ["2018", "2019", "2020", "2021", "2022", "2023"], '
            '"series": [{"name": "Weekends", "values": [41, 47, 23, 52, 58, 63]}, {"name": "Weekdays", '
            '"values": [33, 34, 19, 36, 37, 39]}]}',
    "flowchart": '{"title": "Making tea", "summary": "Boil, steep, check, serve.", "nodes": '
                 '[{"id": "start", "label": "Start", "detail": "Kettle, cup and a tea bag.", "shape": "start"}, '
                 '{"id": "boil", "label": "Boil water", "detail": "Heat the water to boiling.", "shape": "process"}, '
                 '{"id": "steep", "label": "Steep", "detail": "Leave the bag in the cup for a while.", '
                 '"shape": "process"}, {"id": "strong", "label": "Strong enough?", "detail": "Taste or look at the '
                 'colour.", "shape": "decision"}, {"id": "serve", "label": "Serve", "detail": "Remove the bag.", '
                 '"shape": "end"}], "edges": [{"source": "start", "target": "boil"}, {"source": "boil", "target": '
                 '"steep"}, {"source": "steep", "target": "strong"}, {"source": "strong", "target": "serve", '
                 '"label": "yes"}, {"source": "strong", "target": "steep", "label": "no"}]}',
    # One example per diagram shape: given the flowchart's chain of steps as the pattern for every
    # diagram, small models drew causes, kinds and cycles as a chain of steps too.
    "mind_map": '{"title": "Planning a picnic (pattern only)", "summary": "What to think about before a picnic.", '
                '"nodes": [{"id": "picnic", "label": "Picnic", "detail": "The central topic."}, {"id": "food", '
                '"label": "Food and drink", "detail": "Easy to carry, nothing that melts."}, {"id": "place", "label": '
                '"Place", "detail": "Shade and a flat spot."}, {"id": "weather", "label": "Weather", "detail": '
                '"Check the forecast the day before."}, {"id": "rain", "label": "Rain plan", "detail": "A covered '
                'spot or another day."}], "edges": [{"source": "picnic", "target": "food"}, {"source": "picnic", '
                '"target": "place"}, {"source": "picnic", "target": "weather"}, {"source": "weather", "target": '
                '"rain"}]}',
    "hierarchy": '{"title": "Clubs of a school (pattern only)", "summary": "The clubs grouped by kind.", "nodes": '
                 '[{"id": "clubs", "label": "School clubs", "detail": "Every club of the school."}, {"id": "sports", '
                 '"label": "Sports", "detail": "Clubs that train and compete."}, {"id": "arts", "label": "Arts", '
                 '"detail": "Clubs that make and perform."}, {"id": "chess", "label": "Chess club", "detail": '
                 '"Meets on Mondays."}, {"id": "football", "label": "Football club", "detail": "Trains twice a '
                 'week."}, {"id": "drama", "label": "Drama club", "detail": "Puts on a play each term."}], "edges": '
                 '[{"source": "clubs", "target": "sports"}, {"source": "clubs", "target": "arts"}, {"source": '
                 '"sports", "target": "chess"}, {"source": "sports", "target": "football"}, {"source": "arts", '
                 '"target": "drama"}]}',
    "cycle": '{"title": "A library book on loan (pattern only)", "summary": "A book goes out and comes back to the '
             'shelf.", "nodes": [{"id": "shelf", "label": "On the shelf", "detail": "Ready to borrow."}, {"id": '
             '"borrowed", "label": "Borrowed", "detail": "Checked out for three weeks."}, {"id": "returned", '
             '"label": "Returned", "detail": "Dropped at the desk."}, {"id": "sorted", "label": "Sorted", "detail": '
             '"Checked and put on the cart."}], "edges": [{"source": "shelf", "target": "borrowed"}, {"source": '
             '"borrowed", "target": "returned"}, {"source": "returned", "target": "sorted"}, {"source": "sorted", '
             '"target": "shelf"}]}',
    "network": '{"title": "A community garden (pattern only)", "summary": "Who and what the garden connects.", '
               '"nodes": [{"id": "gardeners", "label": "Gardeners", "detail": "Volunteers who share the work."}, '
               '{"id": "shed", "label": "Tool shed", "detail": "Shared tools."}, {"id": "beds", "label": "Raised '
               'beds", "detail": "Vegetables and herbs."}, {"id": "compost", "label": "Compost", "detail": "Made '
               'from garden waste."}, {"id": "tank", "label": "Rain tank", "detail": "Collects water from the '
               'roof."}], "edges": [{"source": "gardeners", "target": "shed"}, {"source": "gardeners", "target": '
               '"beds"}, {"source": "beds", "target": "compost", "label": "waste"}, {"source": "compost", "target": '
               '"beds", "label": "soil"}, {"source": "tank", "target": "beds", "label": "water"}]}',
    "donut": '{"title": "A sample monthly budget (pattern only)", "summary": "Housing takes the largest share.", '
             '"unit": "%", "items": [{"label": "Housing", "value": 37}, {"label": "Food", "value": 23}, '
             '{"label": "Transport", "value": 14}, {"label": "Other", "value": 26}]}',
    "globe": '{"title": "Where Italy is", "summary": "Italy is a peninsula in southern Europe.", "countries": '
             '[{"name": "Italy", "detail": "A boot-shaped peninsula in the Mediterranean."}], "markers": '
             '[{"label": "Rome", "lat": 41.9, "lon": 12.5, "detail": "The capital."}]}',
    "timeline": '{"title": "The space race", "summary": "Key firsts from 1957 to 1969.", "events": [{"date": "1957", '
                '"label": "Sputnik 1", "detail": "First artificial satellite."}, {"date": "1961", "label": "Gagarin", '
                '"detail": "First human in space."}, {"date": "1969", "label": "Apollo 11", "detail": "First Moon '
                'landing."}]}',
    "compare": '{"title": "Cats vs dogs", "summary": "Care needs compared.", "columns": ["Cats", "Dogs"], "rows": '
               '[{"label": "Exercise", "values": ["Low", "High"]}, {"label": "Training", "values": ["Hard", "Easier"]}, '
               '{"label": "Alone time", "values": ["Fine", "Needs company"]}]}',
    "stats": '{"title": "The Moon in numbers", "summary": "Size, distance and gravity.", "items": [{"label": '
             '"Distance", "value": 384400, "unit": "km", "detail": "Average distance from Earth."}, {"label": '
             '"Diameter", "value": 3474, "unit": "km", "detail": "About a quarter of Earth\'s."}]}',
    "molecule": '{"name": "Formaldehyde", "formula": "CH2O", "atoms": ["C", "O", "H", "H"], "bonds": [{"a": 0, '
                '"b": 1, "order": 2}, {"a": 0, "b": 2, "order": 1}, {"a": 0, "b": 3, "order": 1}]}',
    "model": '{"title": "A desk lamp (pattern only)", "summary": "Base, arm, shade and bulb.", "parts": [{"shape": '
             '"cylinder", "label": "Base", "position": [0, 0.1, 0], "size": [1.6, 0.2, 1.6], "rotation": [0, 0, 0], '
             '"color": "#333333", "finish": "metal"}, {"shape": "cylinder", "label": "Arm", "position": [0.3, 1.2, 0], '
             '"size": [0.12, 2.2, 0.12], "rotation": [0, 0, -15], "color": "silver", "finish": "metal"}, {"shape": '
             '"cone", "label": "Shade", "position": [0.6, 2.4, 0], "size": [1.2, 0.8, 1.2], "rotation": [0, 0, 0], '
             '"color": "red", "finish": "glossy"}, {"shape": "sphere", "label": "Bulb", "position": [0.6, 2.1, 0], '
             '"size": [0.4, 0.4, 0.4], "rotation": [0, 0, 0], "color": "#fff2b0", "finish": "glow"}], "motion": '
             '"spin"}',
    "surface": '{"title": "A saddle", "expression": "x^2 - y^2", "x_min": -2, "x_max": 2, "y_min": -2, "y_max": 2}',
}


# One pattern per new shape of data. Fictional and marked, like the others.
_SHAPE_EXAMPLE = {
    "samples": '{"title": "Waiting times at two counters (pattern only)", "summary": "Counter A is quicker and steadier.", "unit": "min", "samples": '
               '[{"name": "Counter A", "values": [3, 4, 4, 5, 6, 6, 7, 9]}, {"name": "Counter B", "values": [2, 6, 8, 9, 11, 13, 17, 21]}]}',
    "measures": '{"title": "A bakery week (pattern only)", "summary": "Bread is over its target, cake is under.", "unit": "sold", "measures": '
                '[{"label": "Bread", "value": 214, "target": 190, "ranges": [100, 170, 240]}, {"label": "Cake", "value": 37, "target": 52, "ranges": [25, 45, 65]}]}',
    "sets": '{"title": "Tents and cabins (pattern only)", "summary": "What the two share.", "sets": [{"name": "Tent", "items": ["Carried on your back", "Cheap"]}, '
            '{"name": "Cabin", "items": ["Stays in one place", "Has a stove"]}], "overlaps": [{"of": [0, 1], "items": ["Keeps the rain off", "Sleeps a family"]}]}',
    "tasks": '{"title": "Painting a fence (pattern only)", "summary": "Six days, drying included.", "tasks": [{"label": "Sand the boards", "start": "1", "end": "2"}, '
             '{"label": "First coat", "start": "2", "end": "3"}, {"label": "Drying", "start": "3", "end": "5"}, {"label": "Second coat", "start": "5", "end": "6"}]}',
    "matrix": '{"title": "What three kits include (pattern only)", "summary": "Only the large kit has everything.", "matrix": {"x": ["Rope", "Lamp", "Map"], '
              '"y": ["Small kit", "Large kit"], "values": [[1, 0, 0], [1, 1, 1]]}}',
    "links": '{"title": "Books lent between three houses (pattern only)", "summary": "The red house lends the most.", "unit": "books", "links": '
             '[{"source": "Red house", "target": "Blue house", "value": 14}, {"source": "Blue house", "target": "Red house", "value": 5}, {"source": "Red house", "target": "Mill", "value": 9}]}',
    "quadrant": '{"title": "Chores for a Saturday (pattern only)", "summary": "Start with what is quick and matters.", "x_label": "Effort", "y_label": "Gain", '
                '"quadrants": ["Do first", "Plan", "Fill in", "Skip"], "groups": [{"name": "Chores", "points": [{"x": 2, "y": 8, "label": "Fix the tap"}, '
                '{"x": 8, "y": 9, "label": "Tidy the shed"}, {"x": 3, "y": 2, "label": "Sort screws"}]}]}',
    "tiles": '{"title": "Lakes by state (pattern only)", "summary": "One tile for each state.", "unit": "lakes", "items": [{"label": "Ohio", "value": 12}, {"label": "Iowa", "value": 7}, {"label": "Utah", "value": 4}]}',
}
COMPOSE_EXAMPLE.update(kind_catalog.EXAMPLES)


def _example_numbers() -> set:
    found = set()
    for text in COMPOSE_EXAMPLE.values():
        for m in re.finditer(r'"values":\s*\[([\d.,\s-]+)\]', text):
            found.add(tuple(float(x) for x in m.group(1).split(",") if x.strip()))
        vals = [float(x) for x in re.findall(r'"value":\s*([\d.]+)', text)]
        if len(vals) >= 2:
            found.add(tuple(vals))
    return found


EXAMPLE_NUMBERS = _example_numbers()
# Each fictional example's subject (words of a question about it, accents folded) and its own labels. A diagram
# about that very subject shares labels with it by being right (the real 27B's tea flowchart, 0.35): there, the
# labels are no sign of a copy.
EXAMPLE_SUBJECTS = (
    (("tea", "cha"), {"making tea", "boil water", "steep", "strong enough?"}),
    (("park", "parque"), {"hill park", "weekends", "weekdays"}),
    (("picnic", "piquenique"), {"picnic", "food and drink", "rain plan"}),
    (("club", "clubs", "clube", "clubes"), {"school clubs", "chess club", "football club", "drama club"}),
    (("library", "book", "books", "biblioteca", "livro", "livros"), {"on the shelf", "borrowed", "returned", "sorted"}),
    (("garden", "gardens", "gardening", "jardim", "horta"), {"gardeners", "tool shed", "raised beds", "rain tank"}),
)
EXAMPLE_LABELS = set().union(*(labels for _subject, labels in EXAMPLE_SUBJECTS))


def _folded_words(text: str) -> set:
    plain = unicodedata.normalize("NFKD", (text or "").lower())
    return set(re.findall(r"\w+", "".join(c for c in plain if not unicodedata.combining(c))))


def copies_example(spec: dict, question: str = "") -> bool:
    """Did the reply repeat a format example instead of answering? (numbers, the example's own steps, or for a
    3D model, which has neither, the example's title kept word for word). The steps of an example whose own
    subject the ``question`` is about do not count."""
    if (spec.get("parts") or spec.get("kind") in kind_catalog.ENTRIES or spec.get("chart") in charts.CHARTS) and "pattern only" in str(spec.get("title", "")).lower():
        return True
    seqs = [tuple(float(v) for v in s.get("values", [])) for s in spec.get("series") or []]
    if spec.get("items"):
        seqs.append(tuple(float(i.get("value", 0)) for i in spec["items"]))
    if any(len(q) >= 3 and q in EXAMPLE_NUMBERS for q in seqs):
        return True
    labels = {str(n.get("label", "")).strip().lower() for n in spec.get("nodes") or []}
    asked = _folded_words(question)
    shown = set().union(*(own for subject, own in EXAMPLE_SUBJECTS if not asked & set(subject)))
    return len(labels & shown) >= 3


def example_for(type_id: str) -> str:
    """A short worked example in the same family (shown to the model as a pattern, not as data)."""
    entry = CATALOG[type_id]
    if type_id in COMPOSE_EXAMPLE:
        return COMPOSE_EXAMPLE[type_id]
    if type_id in charts.CHARTS:
        shape = type_id if type_id in _SHAPE_EXAMPLE else charts.CHARTS[type_id]["shape"]
        return _SHAPE_EXAMPLE.get(shape) or COMPOSE_EXAMPLE["line" if shape == "table" else "donut" if shape == "items" else "line"] if shape != "groups" else ""
    if entry["schema"] is CATEGORICAL_SCHEMA or entry["schema"] is TWO_SERIES_SCHEMA:
        return COMPOSE_EXAMPLE["line"]
    if entry["schema"] in (PARTS_SCHEMA, NESTED_SCHEMA):
        return COMPOSE_EXAMPLE["donut"]
    if entry["kind"] == "graph":
        return re.sub(r', "shape": "\w+"', "", COMPOSE_EXAMPLE["flowchart"]).replace(', "label": "yes"', "") \
            .replace(', "label": "no"', "")
    if entry["kind"] in ("globe", "map"):
        return COMPOSE_EXAMPLE["globe"]
    return ""


def decide_prompt(types: Optional[list[str]] = None) -> str:
    return DECIDE_RULES.replace("@CATALOG@", catalog_text(types))


def compose_prompt(type_id: str) -> str:
    entry = CATALOG[type_id]
    text = COMPOSE_RULES.replace("@TYPE@", type_id).replace("@USE@", entry["use"]).replace("@HINT@", entry["hint"])
    if entry.get("tex"):
        text = text.replace("- Plain text only (no markdown,", "- Plain text and TeX only (mathematics between $ signs; no markdown,")
    example = example_for(type_id)
    if example:
        text += f"\nExample of the format (a different subject; do not copy its content):\n{example}"
    return text


def decide_schema(types: Optional[list[str]] = None) -> dict:
    return _obj({"visual": {"type": "boolean"}, "title": _s(72),
                 "panels": _arr(_obj({"type": {"enum": list(types or TYPE_IDS)}, "focus": _s(120)}, ["type", "focus"]),
                                0, 4)},
                ["visual", "title", "panels"])
