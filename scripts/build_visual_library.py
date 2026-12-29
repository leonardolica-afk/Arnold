"""Write ``src/arnold/visual/library.json``: one example for every type Arnold can draw (the Library page).

    .venv\\Scripts\\python.exe -I scripts/build_visual_library.py

The examples come from the test fixtures, given better words where a fixture only says "Stacked"; the diagrams stand
below. Figures in them are made up and every one that shows figures says so. The live labs are not in the file: they
open from ``labs.py``. ``tests/test_visual_library.py`` fails when a new type has no example.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from arnold.ui.visual_sketch import type_name  # noqa: E402 - the words of the cards under a reply
from arnold.visual import library  # noqa: E402
from arnold.visual.spec import checked_proposal  # noqa: E402

FIXTURES, OUT = ROOT / "tests" / "fixtures" / "visual", library.FILE
MADE_UP = "Example data (not real)"
FILES = {"function": "plot_xy", "bar_grouped": "plot_grouped", "bar_horizontal": "plot_hbar", "bar_stacked": "plot_stacked", "polar_bar": "plot_polar", "bar_race": "plot_race",
         "gauge": "plot_gauge_bands", "solar_system": "scene_solar", "wave": "sim_wave", "system": "system_thought", "space": "space_knot", "timeline": "timeline_scale", "map": "map_tiles"}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun"]


def _g(title: str, summary: str, layout: str, nodes: list, edges: list) -> dict:
    return {"version": 2, "kind": "graph", "layout": layout, "title": title, "summary": summary,
            "nodes": [{"id": n[0], "label": n[1], "detail": n[2], **({"shape": n[3]} if len(n) > 3 else {})} for n in nodes],
            "edges": [{"source": e[0], "target": e[1], **({"label": e[2]} if len(e) > 2 else {})} for e in edges]}


OWN = {
    "flowchart": _g("Should I take an umbrella?", "A decision, step by step.", "flow",
                    [("s", "Going out", "You are about to leave.", "start"), ("r", "Raining now?", "Look out of the window.", "decision"), ("f", "Rain expected?", "Check the forecast.", "decision"),
                     ("y", "Take it", "Better dry than sorry.", "end"), ("n", "Leave it", "Hands free.", "end")],
                    [("s", "r"), ("r", "y", "yes"), ("r", "f", "no"), ("f", "y", "yes"), ("f", "n", "no")]),
    "cycle": _g("The water cycle", "Water goes round and never stops.", "cycle",
                [("e", "Evaporation", "The sun warms the sea and water rises as vapour."), ("c", "Clouds", "High up it cools into droplets."), ("r", "Rain", "The droplets grow heavy and fall."), ("f", "Rivers", "The water runs back to the sea.")],
                [("e", "c"), ("c", "r"), ("r", "f"), ("f", "e")]),
    "hierarchy": _g("A family of instruments", "From the whole to the parts.", "tree",
                    [("i", "Instruments", "Things that make music."), ("s", "Strings", "A string vibrates."), ("w", "Wind", "A column of air vibrates."), ("p", "Percussion", "Something is struck."),
                     ("v", "Violin", "Played with a bow."), ("g", "Guitar", "Plucked."), ("f", "Flute", "Blown across an edge."), ("d", "Drum", "A stretched skin.")],
                    [("i", "s"), ("i", "w"), ("i", "p"), ("s", "v"), ("s", "g"), ("w", "f"), ("p", "d")]),
    "mind_map": _g("Planning a trip", "One idea and what belongs to it.", "radial",
                   [("t", "A trip", "Where everything starts."), ("w", "Where", "Sea, mountains or a city."), ("h", "How", "Train, plane or car."), ("s", "Stay", "Hotel, flat or tent."), ("m", "Money", "What it may cost."), ("p", "Pack", "What must not be forgotten.")],
                   [("t", "w"), ("t", "h"), ("t", "s"), ("t", "m"), ("t", "p")]),
    "network": _g("Who knows whom", "Seven friends and the links between them.", "network",
                  [(k, n, f"{n} and friends.") for k, n in zip("abcdefg", ("Ada", "Ben", "Cleo", "Dan", "Eva", "Finn", "Gil"))],
                  [("a", "b"), ("a", "c"), ("b", "c"), ("c", "d"), ("d", "e"), ("e", "f"), ("f", "d"), ("e", "g")]),
}
SHOPS = ["Bakery", "Books", "Toys", "Garden", "Music"]
BETTER = {
    "bar": {"title": "Ice cream sold by quarter"}, "area": {"title": "Visitors through the spring", "categories": MONTHS, "series": [{"name": "Visitors", "values": [120, 150, 210, 260, 340, 410]}]},
    "area_stacked": {"title": "Visitors by ticket", "categories": MONTHS, "series": [{"name": "Adults", "values": [80, 95, 120, 150, 190, 230]}, {"name": "Children", "values": [30, 40, 65, 80, 110, 130]}, {"name": "Groups", "values": [10, 15, 25, 30, 40, 50]}]},
    "bar_stacked": {"title": "Sales by quarter and shop", "categories": ["Q1", "Q2", "Q3", "Q4"], "series": [{"name": "Bakery", "values": [42, 48, 51, 60]}, {"name": "Books", "values": [30, 26, 22, 55]}, {"name": "Garden", "values": [12, 44, 38, 9]}]},
    "bar_horizontal": {"title": "Busiest shops", "categories": SHOPS, "series": [{"name": "Customers", "values": [320, 260, 210, 150, 90]}]},
    "heatmap": {"title": "When the shop is full"}, "histogram": {"title": "How long customers stay"}, "boxplot": {"title": "Waiting times by day"},
    "treemap": {"title": "Where the budget goes", "items": [{"label": "Staff", "value": 46}, {"label": "Rent", "value": 22}, {"label": "Goods", "value": 18}, {"label": "Power", "value": 8}, {"label": "Other", "value": 6}]},
    "sunburst": {"title": "What the shops sell", "items": [{"label": "Food", "value": 50, "children": [{"label": "Bread", "value": 28}, {"label": "Cake", "value": 22}]}, {"label": "Books", "value": 30, "children": [{"label": "Novels", "value": 18}, {"label": "Comics", "value": 12}]}, {"label": "Toys", "value": 20}]},
    "funnel": {"title": "From visit to purchase", "items": [{"label": "Visited", "value": 1000}, {"label": "Looked around", "value": 640}, {"label": "Asked", "value": 280}, {"label": "Bought", "value": 170}]},
    "polar_bar": {"title": "Wind by direction"}, "rose": {"title": "Rain by season"}, "radar": {"title": "Skills of a cook"}, "gauge": {}, "dumbbell": {"title": "Before and after the course"},
    "bubble": {"title": "Three measures at once"}, "bar_race": {"title": "A race over the years"}, "proportion": {"title": "Salt water and fresh water"}, "map": {"title": "People by country"},
    "stats": {"title": "A month in figures"}, "sankey": {"title": "Where the energy goes"},
}
NAMES = {"space": "3D from formulas", "dynamics": "Change by a rule", "pendulum": "Pendulum", "spring": "Spring", "projectile": "Throw", "wave": "Standing wave", "harmonics": "Harmonics",
         "double_slit": "Double slit", "vectorscope": "Vectorscope", "orbit": "Orbit"}


def example(type_id: str) -> dict:
    if type_id in OWN:
        return OWN[type_id]
    names = [FILES.get(type_id, ""), f"plot_{type_id}", f"scene_{type_id}", f"sim_{type_id}", type_id]
    path = next(p for n in names if n and (p := FIXTURES / f"{n}.json").exists())
    spec = {**json.loads(path.read_text(encoding="utf-8")), **BETTER.get(type_id, {})}
    if str(spec.get("summary", "")).startswith("A ") and "chart" in spec["summary"] or len(spec.get("summary", "")) < 12:
        spec["summary"] = library.use_of(type_id)[:200]
    if type_id == "function":
        spec["source"] = "The formula itself"
    elif spec["kind"] in ("plot", "sheet"):
        spec["illustrative"] = True
        if spec["kind"] == "plot":
            spec["source"] = MADE_UP
    elif spec["kind"] in ("map", "stats", "calendar"):          # these have no such mark: the line under the title says it
        spec["summary"] = spec["summary"].rstrip(".")[:160] + ". " + MADE_UP + "."
        if spec["kind"] == "stats":
            spec["source"] = MADE_UP
        else:
            spec.pop("source", None)
    elif spec.get("source") == "Test fixture":
        del spec["source"]
    return spec


def main() -> int:
    out = {}
    for type_id in library.drawn_types():
        spec = example(type_id)
        try:
            checked_proposal(json.loads(json.dumps(spec)))
        except Exception as exc:  # noqa: BLE001 - say which one, then go on to the next
            print("NOT VALID", type_id, exc)
            continue
        out[type_id] = {"name": NAMES.get(type_id) or type_name(type_id, "en"), "spec": spec}
    OUT.write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=True, separators=(',', ':'))}" for k, v in out.items()) + "\n}\n", encoding="utf-8", newline="\n")
    print(len(out), "examples,", OUT.stat().st_size // 1024, "KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
