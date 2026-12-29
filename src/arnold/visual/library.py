"""Everything Arnold can draw, on shelves: the Library page and the answer to "what can you draw?".

One ``Item`` per type of the catalogue, with an example that is valid and can be opened, and one per live lab. The
examples stand in ``library.json`` (``scripts/build_visual_library.py`` writes it); whatever shows figures in it says
that they are made up. Nothing here asks a model.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

from . import catalog, charts, labs

FILE = Path(__file__).with_name("library.json")

SHELVES = {
    "compare": ("Comparing", "bar bar_horizontal bar_grouped bar_stacked bar_percent bar_diverging lollipop dot_plot dumbbell slope bullet range radar radial_bar polar_bar parallel pictogram "
                             "proportional small_multiples table_chart matrix_dots gauge"),
    "time": ("Over time", "line spline step area area_stacked stream combo candlestick ohlc bump bump_area bar_race horizon stripes gantt timeline calendar"),
    "parts": ("Parts of a whole", "pie donut semi_donut waffle icon_array treemap sunburst circle_pack marimekko voronoi dendrogram venn euler pyramid funnel waterfall pareto proportion"),
    "spread": ("Spread", "histogram density ridgeline violin boxplot beeswarm strip jitter barcode radial_histogram population_pyramid"),
    "relate": ("Relations", "scatter bubble connected_scatter hexbin contour heatmap category_bubble quadrant word_cloud"),
    "flows": ("Diagrams and flows", "flowchart cycle hierarchy mind_map network system sankey chord arc"),
    "maps": ("Maps", "map tile_map globe"),
    "sheets": ("Sheets and figures", "sheet compare stats"),
    "maths": ("Maths and logic", "function math motion logic lesson"),
    "space": ("3D and space", "space molecule atom shapes model surface solar_system orbit"),
    "sims": ("Simulations", "dynamics pendulum spring projectile wave harmonics double_slit vectorscope"),
    "labs": ("Live labs", ""),
}
_SHELF = {t: shelf for shelf, (_name, types) in SHELVES.items() for t in types.split()}
# What a question calls them, where neither ``charts.SPOKEN`` nor "<name> chart" is right.
SPOKEN = {"bar_horizontal": "ranking", "bar_grouped": "grouped bar chart", "bar_stacked": "stacked bar chart", "area_stacked": "stacked area chart", "sheet": "data sheet", "compare": "comparison table",
          "map": "map", "globe": "globe", "calendar": "calendar", "timeline": "timeline", "flowchart": "flow chart", "cycle": "cycle diagram", "hierarchy": "hierarchy", "mind_map": "mind map",
          "network": "network diagram", "treemap": "treemap", "histogram": "histogram", "heatmap": "heat map", "sankey": "sankey diagram", "space": "3D scene", "model": "3D model", "surface": "3D surface",
          "molecule": "3D molecule", "atom": "atom", "shapes": "3D solid", "gauge": "gauge", "bar_race": "bar race", "sunburst": "sunburst", "scatter": "scatter plot", "dumbbell": "before and after chart",
          "boxplot": "box plot", "stripes": "coloured stripes chart", "circle_pack": "circle packing chart", "proportional": "proportional circle chart", "icon_array": "icon array", "dendrogram": "dendrogram",
          "semi_donut": "half donut chart", "voronoi": "voronoi chart", "jitter": "jitter plot", "gantt": "gantt chart", "bump": "bump chart", "bump_area": "bump area chart", "matrix_dots": "yes-no grid", "ohlc": "OHLC chart", "radial_histogram": "radial histogram",
          "table_chart": "coloured table", "small_multiples": "set of small multiples"}
ASK = {"system": "Show me how this works inside: ", "proportion": "Show me the share of ", "function": "Plot the function y = ", "math": "Derive step by step ", "lesson": "Give me a lesson about ", "logic": "Show me the logic circuit of ",
       "motion": "Animate ", "dynamics": "Simulate ", "stats": "Show me the key figures of ",
       **dict.fromkeys(("pendulum", "spring", "projectile", "wave", "harmonics", "double_slit", "vectorscope", "solar_system", "orbit"), "")}


@dataclass(frozen=True)
class Item:
    id: str                      # the catalogue's type, or "lab:<id>"
    name: str
    use: str                     # what it is good for
    shelf: str
    ask: str                     # the start of a question that asks for one; "" when there is nothing to fill in
    words: str = ""              # what else finds it

    @property
    def shelf_name(self) -> str:
        return SHELVES[self.shelf][0]


def drawn_types() -> list[str]:
    """Every type of the catalogue but the door to the labs, in the order of the shelves."""
    known = [t for t in catalog.CATALOG if t != "lab"]
    order = list(_SHELF)
    return sorted(known, key=lambda t: order.index(t) if t in _SHELF else len(order))


def use_of(type_id: str) -> str:
    text = catalog.CATALOG[type_id]["use"]
    return text[:1].upper() + text[1:]


def spoken(type_id: str) -> str:
    name = SPOKEN.get(type_id) or charts.SPOKEN.get(type_id)
    return name or type_id.replace("_", " ") + " chart"


@lru_cache(maxsize=1)
def items() -> tuple[Item, ...]:
    out = []
    for t in drawn_types():
        words = " ".join([t.replace("_", " "), *charts.CHARTS.get(t, {}).get("alias", ()), spoken(t)])
        name = spoken(t)
        ask = ASK.get(t, f"Show me {'an' if name[0].lower() in 'aeiou' else 'a'} {name} of ")
        out.append(Item(t, _examples().get(t, {}).get("name", name.capitalize()), use_of(t), _SHELF.get(t, "relate"), ask, words))
    for lab in labs.LABS:
        area = labs.tr(labs.AREAS[lab["area"]])
        out.append(Item(f"lab:{lab['id']}", labs.tr(lab["title"]), labs.tr(lab["summary"]), "labs", "", f"{lab['id']} {area} lab simulation {lab['title'].partition('~')[2]}"))
    return tuple(out)


def find(text: str = "", shelf: str = "") -> list[Item]:
    """The items of a shelf ("" for all) in which every word of the search occurs."""
    asked = text.lower().split()
    return [i for i in items() if (not shelf or i.shelf == shelf) and all(w in f"{i.name} {i.use} {i.words} {i.shelf_name}".lower() for w in asked)]


@lru_cache(maxsize=1)
def _examples() -> dict[str, dict]:
    return json.loads(FILE.read_text(encoding="utf-8"))


def spec(item_id: str) -> Optional[dict]:
    """The example of an item, as a proposal still to be checked."""
    if item_id.startswith("lab:"):
        return labs.spec_for(item_id[4:])
    found = _examples().get(item_id, {}).get("spec")
    return json.loads(json.dumps(found)) if found else None
