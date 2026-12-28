"""The visual engine without Qt: lenient reading of model output, normalization of every type,
data-driven chart choice, the cue-word chooser, templates and planning.

Fixture evidence only (no model runs here); the model replies below are shapes observed from
small local models and API models, written out by hand.
"""
from __future__ import annotations

import copy
import json
import random
from pathlib import Path

import pytest

from arnold.visual import catalog, choose, composer, geo, lenient, normalize, planner, sets, templates
from arnold.visual.spec import VisualError, checked_proposal, item_ids

FIX = Path(__file__).parent / "fixtures" / "visual"


# -- lenient JSON --------------------------------------------------------------------------------
@pytest.mark.parametrize("raw, want", [
    ('{"a": 1, "b": [1,2,3,],}', {"a": 1, "b": [1, 2, 3]}),
    ("<think>plan {x}</think> Sure! ```json\n{'title': 'Earth\\'s orbit', 'ok': True, 'n': None}\n```",
     {"title": "Earth's orbit", "ok": True, "n": None}),
    ('{title: "Hi", values: [1 2 3] // comment\n , "z": NaN}', {"title": "Hi", "values": [1, 2, 3], "z": None}),
    ('{"nodes": [{"id": "a"} {"id": "b"}], "edges": [{"from": "a", "to": "b"}',
     {"nodes": [{"id": "a"}, {"id": "b"}], "edges": [{"from": "a", "to": "b"}]}),
    ('{“title”: “Smart quotes”, “v”: 3.5}', {"title": "Smart quotes", "v": 3.5}),
    ("Here:\n{\"chart\": \"pie\", \"items\": [{\"label\": \"A\", \"value\": \"40%\"}]}\nHope it helps {no}",
     {"chart": "pie", "items": [{"label": "A", "value": "40%"}]}),
    ("{'label': \"It's fine\", 'detail': 'Earth's moon'}", {"label": "It's fine", "detail": "Earth's moon"}),
    ('{"a": "unterminated\n, "b": 2}', {"a": "unterminated", "b": 2}),
    ('{"x" = 1, "y" => 2}', {"x": 1, "y": 2}),
    ('{"title": "cut off mid stri', {"title": "cut off mid stri"}),
    ('/* lead */ {"v": 1e3, "w": -.5, "big": 1_000}', {"v": 1000.0, "w": -0.5, "big": 1000}),
])
def test_lenient_reads_what_the_model_meant(raw, want):
    assert lenient.loads(raw) == want


def test_lenient_is_bounded_and_never_evaluates():
    with pytest.raises(lenient.LenientError):
        lenient.loads("no json at all")
    with pytest.raises(lenient.LenientError):                       # depth is bounded (no recursion blow-up)
        lenient.loads("{\"a\": " + "[" * 500 + "]" * 500 + "}")
    # names that would mean something to Python are only ever text
    value = lenient.loads("{a: __import__('os').system('x')}")["a"]
    assert isinstance(value, str) and value.startswith("__import__")
    assert lenient.loads_object('[{"only": 1}]') == {"only": 1}


@pytest.mark.parametrize("text, value", [
    ("1,234.5", 1234.5), ("1.234,5", 1234.5), ("$3.5B", 3.5e9), ("12%", 12), ("3.5 million", 3.5e6), ("−4", -4),
    ("(5)", -5), ("~70", 70), ("R$ 1.200,00", 1200), ("2 bilhões", 2e9), ("1.234.567", 1234567), ("1e3", 1000),
    ("abc", None), (True, None), (float("nan"), None), ("17.1 million km²", 17.1e6),
])
def test_numbers_are_read_from_text(text, value):
    assert normalize.num(text) == value


# -- normalization of every type ---------------------------------------------------------------------
MESSY = {
    "line": '```json\n{"title": "Productivity vs wages", "data": [{"year": 1979, "productivity": "100", "wages": 100}, '
            '{"year": "1989", "productivity": 117.6, "wages": 104}, {"year": 1999, "productivity": 140, "wages": 108}, '
            '{"year": 2009, "productivity": 165, "wages": null}, {"year": 2019, "productivity": "180", "wages": 117}]}\n```',
    "donut": "{'title': 'Atmosphere', items: [{name: 'Nitrogen', percentage: '78%'}, {name: 'Oxygen', percentage: '21%'},"
             " {name: 'Other', percentage: '1%'},]}",
    "pie": '{"title": "Many slices", "data": {"A": 5, "B": 4, "C": 3, "D": 3, "E": 2, "F": 2, "G": 1, "H": 1, "I": 1}}',
    "bar": '{"title": "Biggest countries", "labels": ["Russia", "Canada", "China", "United States", "Brazil"], '
           '"values": ["17.1 million", "9.98 million", "9.6 million", "9.5 million", "8.5 million"], "unit": "km²"}',
    "bar_grouped": '{"title": "Two", "categories": ["A", "B"], "series": {"2010": [1, 2], "2020": [3, 4]}}',
    "flowchart": '{"title": "Bubble sort", "steps": ["Start", "Compare neighbours", "Swap if out of order", "End"]}',
    "cycle": '{"title": "Water cycle", "nodes": [{"label": "Evaporation"}, {"label": "Condensation"}, '
             '{"label": "Precipitation"}, {"label": "Collection"}]}',
    "hierarchy": '{"title": "Energy", "nodes": ["Energy", "Renewable", "Fossil"], "edges": ["Energy -> Renewable", '
                 '"Energy -> Fossil"]}',
    "globe": '{"title": "Italy", "countries": ["Italia"], "markers": [{"name": "Rome"}, '
             '{"label": "Milan", "coords": ["45.46 N", "9.19 E"]}]}',
    "map": '{"title": "GDP", "countries": [{"name": "Brazil", "value": "$2.1 trillion"}, {"name": "Argentina", '
           '"value": "630 billion"}, {"name": "Atlantis", "value": 5}], "unit": "US$"}',
    "timeline": '{"title": "Space", "events": [{"year": 1969, "event": "Apollo 11", "description": "Moon landing"}, '
                '{"year": 1957, "event": "Sputnik"}, {"year": 1961, "title": "Gagarin"}]}',
    "compare": '{"title": "Cats vs dogs", "columns": ["Cats", "Dogs"], "rows": [{"criterion": "Exercise", "Cats": "low",'
               ' "Dogs": "high"}, ["Cost", "Lower", "Higher"], {"label": "Independent", "values": [true, false]}]}',
    "stats": '{"title": "Moon", "stats": [{"label": "Distance", "value": "384,400 km"}, {"label": "Gravity", '
             '"value": "16.5%", "detail": "of Earth"}]}',
    "proportion": '{"title": "Fresh water", "items": [{"label": "Fresh water", "value": 0.025}]}',
    "sankey": '{"title": "Energy", "flows": [["Coal", "Electricity", 30], ["Gas", "Electricity", 25], '
              '["Electricity", "Homes", 35], ["Electricity", "Industry", 20], ["Homes", "Coal", 5]]}',
    "boxplot": '{"title": "Heights", "boxes": [{"label": "Men", "min": 160, "q1": 172, "median": 176, "q3": 181, '
               '"max": 195}, {"label": "Women", "samples": [150, 155, 160, 162, 163, 165, 170, 178]}]}',
    "scatter": '{"title": "GDP vs life", "x_label": "GDP", "y_label": "Life", "points": [[1000, 60], [5000, 70], '
               '{"x": "40k", "y": 80, "label": "Rich"}]}',
    "bubble": '{"title": "B", "groups": [{"name": "G", "points": [{"x": 1, "y": 2, "size": 3, "label": "a"}, '
              '{"x": 2, "y": 3, "r": 4, "label": "b"}]}]}',
    "histogram": '{"title": "Ages", "samples": [23, 25, 31, 35, 35, 40, 41, 44, 52, 58, 60, 61, 67]}',
    "heatmap": '{"title": "Traffic", "matrix": {"x": ["Mon", "Tue"], "y": ["AM", "PM", "Night"], '
               '"values": [[1, 2], [3, null], [0, 1]]}}',
    "gauge": '{"title": "Renewables", "value": "29%", "label": "Share of renewables"}',
    "bar_race": '{"title": "GDP race", "categories": ["1990", "2000", "2020"], "series": [{"name": "US", "values": '
                '[6, 10, 21]}, {"name": "China", "values": [0.4, 1.2, 14.7]}, {"name": "Japan", "values": [3, 4.9, 5]}]}',
    "radar": '{"title": "Skills", "categories": ["Speed", "Power", "Skill", "Stamina"], "series": [{"name": "A", '
             '"values": [5, 7, 8, 6]}]}',
    "waterfall": '{"title": "Profit", "data": [{"label": "Revenue", "value": 100}, {"label": "Costs", "value": -60}, '
                 '{"label": "Tax", "value": -10}]}',
    "atom": '{"element": "gold"}', "shapes": '{"shapes": ["Cube", "ball", "pyramids"]}',
    "solar_system": '{"highlight": "Mars"}', "double_slit": '{"params": {"lambda": "5", "d": 2}}',
    "function": '{"expressions": ["y = sin(x)/x"], "x_min": -20, "x_max": 20}',
    "combo": '{"title": "Rev", "categories": ["Q1", "Q2", "Q3"], "series": [{"name": "Revenue", "values": [100, 120, '
             '130]}, {"name": "Margin %", "values": [9, 12, 14]}]}',
}


@pytest.mark.parametrize("type_id", sorted(MESSY))
def test_messy_replies_become_valid_visuals(type_id):
    spec = composer.finish_panel(type_id, MESSY[type_id], question="where is Italy" if type_id == "globe" else "")
    assert checked_proposal(spec) == spec
    assert item_ids(spec)
    if spec["kind"] in ("plot", "stats", "proportion") and type_id not in ("function",):
        assert "not verified" in spec["source"]                    # model figures are labelled


def test_normalization_never_invents_content():
    line = composer.finish_panel("line", MESSY["line"])
    # 2009 had no wage value: the year is left out, nothing is interpolated
    assert line["categories"] == ["1979", "1989", "1999", "2019"] and line["series"][1]["values"] == [100, 104, 108, 117]
    heat = composer.finish_panel("heatmap", MESSY["heatmap"])
    assert heat["matrix"]["y"] == ["AM", "Night"]                   # the row with a gap is left out
    geo_map = composer.finish_panel("map", MESSY["map"])
    assert [c["label"] for c in geo_map["countries"]] == ["Brazil", "Argentina"]   # "Atlantis" is dropped
    sankey = composer.finish_panel("sankey", MESSY["sankey"])
    assert ("Homes", "Coal") not in [(lk["source"], lk["target"]) for lk in sankey["links"]]   # loop removed
    many = {"title": "Big", "nodes": [{"label": f"Step {i}"} for i in range(25)]}
    with pytest.raises(VisualError):                                 # over 20: a repair is asked, not a silent cut
        composer.finish_panel("flowchart", json.dumps(many))
    assert len(composer.finish_panel("flowchart", json.dumps(many), last=True)["nodes"]) == 20
    with pytest.raises(VisualError):
        composer.finish_panel("bar", '{"title": "No data"}')
    with pytest.raises(VisualError):
        composer.finish_panel("globe", '{"countries": ["Narnia"]}')
    assert composer.finish_panel("donut", MESSY["donut"])["unit"] == "%"       # "78%" -> unit inferred


@pytest.mark.parametrize("chart, data, want", [
    ("pie", {"items": [{"label": c, "value": 1} for c in "ABCDEFGHIJ"]}, "treemap"),        # too many slices
    ("pie", {"items": [{"label": "A", "value": 5}, {"label": "B", "value": -2}]}, "bar"),    # negative part
    ("funnel", {"items": [{"label": "A", "value": 5}, {"label": "B", "value": 9}]}, "bar"),   # not narrowing
    ("line", {"categories": ["Cats", "Dogs", "Fish"], "series": [{"name": "n", "values": [1, 2, 3]}]}, "bar"),
    ("line", {"categories": ["2010", "2020"], "series": [{"name": "a", "values": [1, 2]},
                                                         {"name": "b", "values": [2, 1]}]}, "dumbbell"),
    ("bar", {"categories": [str(y) for y in range(1990, 2015)], "series": [{"name": "v", "values": list(range(25))}]},
     "line"),
    ("bar", {"categories": ["A very long category name", "Another long category name"],
             "series": [{"name": "v", "values": [1, 2]}]}, "bar_horizontal"),
    ("radar", {"categories": ["A", "B"], "series": [{"name": "v", "values": [1, 2]}]}, "bar"),
    ("combo", {"categories": ["Q1", "Q2"], "series": [{"name": "a", "values": [10, 12]},
                                                       {"name": "b", "values": [11, 13]}]}, "line"),
    ("bar_grouped", {"categories": ["A", "B"], "series": [{"name": "v", "values": [1, 2]}]}, "bar"),
    ("area_stacked", {"categories": ["2001", "2002"], "series": [{"name": "a", "values": [1, -2]}]}, "line"),
])
def test_the_data_corrects_a_poor_chart_choice(chart, data, want):
    spec = {"version": 2, "kind": "plot", "chart": chart, "title": "t", "summary": "s", "source": "x", **data}
    fixed = choose.refine_plot(copy.deepcopy(spec))
    assert fixed["chart"] == want
    checked_proposal(fixed)
    assert spec["chart"] == chart                                     # the input is never modified


def test_horizontal_rankings_are_sorted_and_conversions_keep_values():
    spec = {"version": 2, "kind": "plot", "chart": "bar", "title": "t", "summary": "s", "source": "x",
            "categories": [f"Long country name {i}" for i in range(3)], "series": [{"name": "v", "values": [1, 3, 2]}]}
    fixed = choose.refine_plot(spec)
    assert fixed["chart"] == "bar_horizontal" and fixed["series"][0]["values"] == [3, 2, 1]
    pie = choose.convert_plot(checked_proposal(json.loads((FIX / "plot_bar.json").read_text())), "pie")
    assert pie["chart"] == "pie" and [i["value"] for i in pie["items"]] == [12, 18, 15, 22, 30]
    checked_proposal(pie)


# -- choosing from the question ------------------------------------------------------------------------
CORPUS = [   # (question, gate, best type or "")
    ("Where is Italy located?", True, "globe"), ("onde fica o Japão?", True, "globe"),
    ("how much costs a lamburgini", False, ""), ("how much does a Lamborghini Huracan cost?", False, ""),
    ("quanto custa um iphone", False, ""), ("hi!", False, ""), ("thanks a lot", False, ""),
    ("translate 'good morning' to French", False, ""), ("write a python function to reverse a list", False, ""),
    ("tell me a joke", False, ""), ("what time is it?", False, ""), ("who invented the telephone?", False, ""),
    ("What is the capital of France?", False, ""),
    ("How did worker productivity and wages change since the 70's?", True, "line"),
    ("qual a população do Brasil desde 1950?", True, "line"),
    ("How does the double slit experiment work?", True, "double_slit"),
    ("explain how bubble sort works", True, "flowchart"), ("show me the solar system", True, "solar_system"),
    ("what does a carbon atom look like?", True, "atom"), ("What is the composition of Earth's atmosphere?", True, "donut"),
    ("What are the largest countries by area?", True, "bar_horizontal"), ("compare cats and dogs as pets", True, "compare"),
    ("plot y = x^2 - 4", True, "function"), ("explain the water cycle", True, "cycle"),
    ("types of renewable energy", True, "hierarchy"), ("history of the internet", True, "timeline"),
    ("como funciona a fotossíntese?", True, "flowchart"), ("show me the platonic solids", True, "shapes"),
    ("how does a pendulum clock keep time", True, "pendulum"), ("explain fourier series", True, "harmonics"),
    ("GDP of Brazil, Argentina, Chile and Peru", True, "bar"),
    ("how is energy produced and used in the US?", True, "sankey"),
    ("how much does a Ferrari cost compared to a Porsche?", True, "compare"),
    ("what is a standing wave on a guitar string?", True, "wave"), ("throw a ball at 45 degrees: how far?", True, "projectile"),
    ("lissajous figures on an oscilloscope", True, "vectorscope"), ("how do satellites stay in orbit?", True, "orbit"),
    # found by the real-model run (2026-12-16)
    ("How is coffee processed from the farm to the cup?", True, "flowchart"),
    ("Tell me about the rise and fall of the Roman Empire.", True, "timeline"),
    ("Explain photosynthesis.", True, "flowchart"), ("What is the carbon cycle?", True, "cycle"),
]


@pytest.mark.parametrize("question, gate, best", CORPUS)
def test_the_question_suggests_the_right_visual(question, gate, best):
    assert choose.gate(question) is gate
    if gate:
        assert choose.suggest(question).best == best


def test_country_names_codes_and_portuguese_resolve():
    for text, cid in (("Italy", "380"), ("Itália", "380"), ("USA", "840"), ("ITA", "380"), ("380", "380"),
                      ("the UK", "826"), ("Côte d'Ivoire", "384"), ("Dem. Rep. Congo", "180"), ("Coreia do Sul", "410"),
                      ("Czech Republic", "203"), ("Narnia", None)):
        assert geo.resolve(text) == cid, text
    assert geo.mentioned("Compare Brazil and Argentina with South America; onde fica a Alemanha?") == \
        ["076", "032", "276"]
    from arnold.visual.spec import countries
    assert set(geo.CAPITALS) <= set(countries()) and {c for c in geo.ALIASES.values() if c} <= set(countries())


# -- templates ---------------------------------------------------------------------------------------
def test_every_element_has_a_valid_neutral_atom():
    for z in range(1, 119):
        spec = checked_proposal(templates.atom(z))
        assert sum(spec["atom"]["shells"]) == z
    assert templates.shells(29) == [2, 8, 18, 1] and templates.shells(26) == [2, 8, 14, 2]
    assert templates.element_in("átomo de ouro") == 79 and templates.element_in("structure of the atom of Fe") == 26


def test_function_plots_parse_math_and_nothing_else():
    assert templates.expressions_in("plot y = x^2 - 3x + 2") == ["x^2 - 3x + 2"]
    assert templates.expressions_in("graph sin(x) and cos(x)") == ["sin(x)", "cos(x)"]
    f = templates.compile_expr("2x³ - |x| + sqrt(4) + pi - pi")
    assert f(2) == 2 * 8 - 2 + 2
    for bad in ("__import__('os')", "x.__class__", "open(x)", "exec(x)", "lambda: 1", "x; import os", "[x]"):
        with pytest.raises(templates.ExprError):
            templates.compile_expr(bad)
    spec = checked_proposal(templates.function_plot(["1/x"], -5, 5))
    assert all(abs(p["y"]) < 1e9 for p in spec["groups"][0]["points"])           # the asymptote leaves a gap
    assert templates.range_in("from -5 to 5") == (-5.0, 5.0)


def test_histograms_and_boxes_are_computed_from_raw_numbers():
    labels, counts = templates.histogram_data([1, 2, 2, 3, 3, 3, 4, 4, 5, 9, 10, 12, 15, 15, 16])
    assert sum(counts) == 15 and len(labels) == len(counts)
    assert templates.quartiles([1, 2, 3, 4, 5, 6, 7, 8]) == {"min": 1, "q1": 2.75, "median": 4.5, "q3": 6.25, "max": 8}


# -- planning ----------------------------------------------------------------------------------------
def test_auto_mode_shows_templates_at_once_and_skips_single_facts():
    p = planner.plan("Where is Italy located?", "auto")
    assert p.action == "show" and p.spec["kind"] == "globe" and p.spec["countries"][0]["id"] == "380"
    assert p.spec["markers"][0]["label"] == "Rome" and "3D globe" in p.note
    for text, kind in (("How does the double slit experiment work?", "sim"), ("show me the solar system", "scene"),
                       ("what does a carbon atom look like?", "scene"), ("plot y = x^2 - 4", "plot"),
                       ("explain fourier series", "lab"), ("show me a pendulum", "sim")):
        p = planner.plan(text, "auto")
        assert p.action == "show" and sets.views(p.spec)[0]["kind"] == kind, text      # (a simulation opens as a set of views)
        checked_proposal(p.spec)
    assert planner.plan("how much costs a lamburgini", "auto").action == "none"
    assert planner.plan("Where is Italy located?", "request").action == "none"      # request: only when asked
    assert planner.plan("Show me where Italy is", "request").action == "show"


def test_auto_mode_promises_a_data_visual_or_lets_the_model_decide():
    p = planner.plan("How did worker productivity and wages change since the 70's?", "auto")
    # No note about a visual that does not exist yet (small models wrote their answer for it): plain question.
    assert p.action == "pass" and p.panels == [("line", "")] and p.note == ""
    p = planner.plan("Tell me about the Roman Empire", "auto")
    assert p.action == "maybe" and p.kind == "timeline"     # a weak cue: only a hint, the model decides later
    p = planner.plan("GDP of Brazil, Argentina, Chile and Peru", "auto")
    assert p.panels and p.panels[0][0] == "bar" and ("map", "") in p.panels          # a data + map board
    assert planner.plan("Plot my monthly revenue", "request").action == "none"       # your data: ask, never invent
    p = planner.plan("Show me a chart of world population since 1950", "request")
    assert p.action == "pass" and p.panels[0][0] == "line"                          # public data: approximate, labelled


def test_users_values_are_drawn_exactly_as_the_asked_chart_type():
    p = planner.plan("Make a pie chart of my budget: rent 1200, food 500, fun 300", "request")
    assert p.action == "show" and p.spec["kind"] == "plot" and p.spec["chart"] == "pie"
    assert [(i["label"], i["value"]) for i in p.spec["items"]] == [("rent", 1200), ("food", 500), ("fun", 300)]
    assert p.spec["source"] == "Values from your message"


def test_a_closing_sentence_does_not_lose_the_last_value_and_no_value_unit_is_shown():
    p = planner.plan("My expenses this month: rent 1200, food 450, transport 180, fun 120. Show them as a pie chart.",
                     "auto")
    assert [(i["label"], i["value"]) for i in p.spec["items"]] == [
        ("rent", 1200), ("food", 450), ("transport", 180), ("fun", 120)]
    assert "value)" not in p.spec["summary"]


@pytest.mark.parametrize("question, action", [
    ("How is coffee processed from the farm to the cup?", "pass"), ("How are cars made?", "pass"),
    ("How much money is made by Apple?", "maybe"), ("How long is the Nile?", "maybe"),
    ("Drive from Paris to Rome distance?", "maybe")])
def test_production_processes_are_diagrams_but_quantities_are_not(question, action):
    assert planner.plan(question, "auto").action == action


def test_a_subject_explained_at_length_lets_the_model_decide():
    long = "Photosynthesis turns light into chemical energy in plants. " * 8
    assert planner.worth_a_visual("Explain photosynthesis.", long)
    assert not planner.worth_a_visual("how much costs a lamburgini?", long)


def test_different_measures_on_one_axis_become_one_panel_each():
    spec = {"version": 2, "kind": "plot", "chart": "bar_grouped", "title": "Brazil vs Mexico", "summary": "s",
            "categories": ["Population", "GDP (USD)"], "unit": "million",
            "source": "Approximate figures from the model's knowledge; not verified",
            "series": [{"name": "Brazil", "values": [213, 2.1e12]}, {"name": "Mexico", "values": [129, 1.8e12]}]}
    parts = choose.split_scales(spec)
    assert [p["title"] for p in parts] == ["Population", "GDP (USD)"]
    assert parts[0]["series"][0]["values"] == [213, 129] and parts[0]["unit"] == "million"
    assert parts[1]["series"][0]["values"] == [2.1e12, 1.8e12] and "unit" not in parts[1]   # not "2e12 million"
    assert all(p["source"] == spec["source"] for p in parts) and all(checked_proposal(p) for p in parts)
    same = copy.deepcopy(spec)                                  # one measure, comparable scales: one chart
    same["categories"] = ["Coffee", "Tea"]
    same["series"] = [{"name": "Brazil", "values": [213, 180]}, {"name": "Mexico", "values": [129, 150]}]
    assert choose.split_scales(same) == [same]
    raw = json.dumps({"categories": spec["categories"], "series": spec["series"], "unit": "million"})
    board = composer.finish_panel("bar_grouped", raw, question="Compare Brazil and Mexico")
    assert board["kind"] == "board" and len(board["panels"]) == 2


def test_placeholder_coordinates_are_never_drawn_and_countries_get_their_capital():
    raw = json.dumps({"countries": ["Brazil", "Mexico"], "markers": [
        {"label": "Brazil", "lat": 0, "lon": 0}, {"label": "Atlantis", "lat": 0.0, "lon": 0.0},
        {"label": "Somewhere", "lat": 10, "lon": 20}]})
    spec = composer.finish_panel("map", raw, question="Compare Brazil and Mexico")
    marks = {m["label"]: (m["lat"], m["lon"]) for m in spec["markers"]}
    assert "Atlantis" not in marks and (0, 0) not in marks.values()
    assert marks["Somewhere"] == (10, 20) and any(abs(lat + 15.8) < 1 for lat, _ in marks.values())   # Brasilia


def test_invented_or_mixed_up_tables_are_sent_back_for_repair():
    made_up = json.dumps({"categories": ["Light", "Water", "Energy", "CO2"], "unit": "index", "series": [
        {"name": "A", "values": [100, 110, 120, 130]}, {"name": "B", "values": [100, 105, 110, 115]}]})
    with pytest.raises(VisualError, match="made up"):
        composer.finish_panel("bar_grouped", made_up, question="Explain photosynthesis")
    mixed = json.dumps({"categories": ["Population", "GDP"], "series": [
        {"name": "Population", "values": [214, 130]}, {"name": "GDP", "values": [14000, 12000]}]})
    with pytest.raises(VisualError, match="repeat the series names"):
        composer.finish_panel("bar_grouped", mixed, question="Compare Brazil and Mexico")
    real = json.dumps({"categories": ["1970", "1990", "2010", "2020"], "series": [
        {"name": "Productivity", "values": [100, 140, 210, 240]}, {"name": "Wages", "values": [100, 105, 112, 117]}]})
    assert composer.finish_panel("line", real, question="productivity and wages since 1970")["chart"] == "line"


@pytest.mark.parametrize("question, answer, want", [
    ("Explain photosynthesis.", "Plants turn light, water and CO2 into sugar and oxygen.", False),
    ("Compare the population of Brazil and Mexico", "", True), ("How many moons does Jupiter have?", "", True),
    ("Tell me about the Roman Empire", "It lasted from 27 BC to 476 AD, peaked in 117 AD with 60 million people.",
     False),                                                            # dates are when, not how much
    ("Tell me about the Roman Empire", "About 60 million people, 5 million km2, 400,000 km of roads, 30 legions.",
     True)])
def test_data_charts_need_something_measurable(question, answer, want):
    assert choose.quantitative(question, answer) is want


def test_real_model_slips_found_on_four_local_models_are_caught():
    # llama3.2-3b: measures as series on one axis (population 212 next to GDP 2.6e9)
    raw = json.dumps({"categories": ["Brazil", "Mexico"], "unit": "million", "series": [
        {"name": "Population", "values": [212, 127]}, {"name": "GDP", "values": [2.6e9, 1.3e9]}]})
    board = composer.finish_panel("bar_grouped", raw, question="Compare the population and GDP of Brazil and Mexico")
    assert [p["title"] for p in board["panels"]] == ["Population", "GDP"]
    assert board["panels"][0]["unit"] == "million" and "unit" not in board["panels"][1]
    # qwen2-7b: the header row read as data
    raw = json.dumps({"categories": ["Country", "Population"], "series": [
        {"name": "Brazil", "values": [1400, 212]}, {"name": "Mexico", "values": [2400, 130]}], "unit": "million"})
    spec = composer.finish_panel("bar_grouped", raw, question="Compare the population of Brazil and Mexico")
    assert spec["categories"] == ["Population"] and [s["values"] for s in spec["series"]] == [[212], [130]]
    # qwen2-7b: categories that repeat the series names with other spellings
    raw = json.dumps({"categories": ["Light Absorption", "Electron Transport", "CO2 Fixation", "Glucose"], "series": [
        {"name": n, "values": [1, 2, 3, 4]} for n in ("Light Absorption", "Electron Transport", "Carbon Dioxide Fixation")]})
    with pytest.raises(VisualError):
        composer.finish_panel("bar_grouped", raw, question="Explain photosynthesis")
    # qwen2-7b: the format example repeated as the answer
    with pytest.raises(VisualError, match="format example"):
        composer.finish_panel("line", catalog.COMPOSE_EXAMPLE["line"], question="How did wages change?")
    # qwen2.5-1.5b: a marker named after a highlighted country, misplaced
    raw = json.dumps({"countries": ["Brazil", "Mexico"], "markers": [{"label": "Brazil", "lat": 12.9, "lon": -43},
                                                                    {"label": "Mexico City", "lat": 19.43, "lon": -99.13}]})
    assert [m["label"] for m in composer.finish_panel("map", raw)["markers"]] == ["Mexico City"]
    # qwen3-4b: two measures only ~10x apart still share no axis; the one unit stays with the first measure
    raw = json.dumps({"categories": ["Population", "GDP"], "unit": "million", "series": [
        {"name": "Brazil", "values": [213, 2000]}, {"name": "Mexico", "values": [129, 1700]}]})
    board = composer.finish_panel("bar_grouped", raw, question="Compare the population and GDP of Brazil and Mexico")
    assert [p.get("unit") for p in board["panels"]] == ["million", None]
    # qwen2-7b: years in a history answer are not something to chart
    assert not choose.quantitative("Tell me about the rise and fall of the Roman Empire.",
                                   "Founded in 753 BC, an empire from 27 BC, largest in 117 AD, split in the 4th "
                                   "century, the West fell in 476 AD; Constantinople fell in 1453.")
    # chemical formulas are not figures
    assert not choose.quantitative("Explain photosynthesis.", "6CO2 + 6H2O -> C6H12O6 + 6O2 in the chloroplast.")


def _cur(spec, **extra):
    return {"spec": checked_proposal(spec), "message_id": "m", "visual_id": "v", "rev": 1, "selected": None, **extra}


def test_local_edits_of_v2_visuals_need_no_model():
    bar = json.loads((FIX / "plot_bar.json").read_text(encoding="utf-8"))
    p = planner.plan("show it as a donut", "auto", _cur(bar))
    assert p.action == "edit" and p.spec["chart"] == "donut" and [i["value"] for i in p.spec["items"]] == [12, 18, 15, 22, 30]
    globe = json.loads((FIX / "globe.json").read_text(encoding="utf-8"))
    p = planner.plan("show it on a flat map", "auto", _cur(globe))
    assert p.action == "edit" and p.spec["kind"] == "map"
    sim = json.loads((FIX / "sim_double_slit.json").read_text(encoding="utf-8"))
    p = planner.plan("set the wavelength to 2.5", "auto", _cur(sim))
    assert p.action == "edit" and p.spec["params"]["wavelength"] == 2.5
    p = planner.plan("set the wavelength to 99", "auto", _cur(sim))
    assert p.action == "edit" and p.spec["params"]["wavelength"] == 3                # clamped to the range
    timeline = json.loads((FIX / "timeline.json").read_text(encoding="utf-8"))
    p = planner.plan("add the first Moon landing", "auto", _cur(timeline))
    assert p.action == "pass" and p.revise[0] == "timeline" and p.edit_of


def test_every_catalog_type_has_a_rule_and_a_schema_or_a_template():
    for type_id, entry in catalog.CATALOG.items():
        assert entry["use"] and entry["kind"]
        assert entry["schema"] is not None or entry.get("template"), type_id
        if entry["schema"]:
            json.dumps(entry["schema"])
            assert "pattern" not in json.dumps(entry["schema"])           # grammar-friendly
    assert "@" not in catalog.decide_prompt() and "@" not in catalog.compose_prompt("line")
    for t in ("line", "flowchart", "donut", "globe", "timeline", "compare", "stats", "cycle", "mind_map",
              "hierarchy", "network"):
        json.loads(catalog.example_for(t))                               # the shown examples are valid JSON
        if t in ("line", "flowchart", "donut", "cycle", "mind_map", "hierarchy", "network"):
            # fictional patterns: a copy is refused
            with pytest.raises(VisualError, match="format example"):
                composer.finish_panel(t, catalog.example_for(t))
            assert composer.finish_panel(t, json.dumps(_not_a_copy(json.loads(catalog.example_for(t)))))
        elif catalog.CATALOG[t]["kind"] != "globe":
            assert composer.finish_panel(t, catalog.example_for(t))       # real facts: pass the whole pipeline
    # every diagram shape has its own pattern: a mind map is never shown a chain of steps to copy
    graph_examples = {t: catalog.example_for(t) for t in ("flowchart", "cycle", "mind_map", "hierarchy", "network")}
    assert len(set(graph_examples.values())) == len(graph_examples)
    for t in ("mind_map", "hierarchy"):
        edges = json.loads(graph_examples[t])["edges"]
        assert len({e["source"] for e in edges}) < len(edges)          # branches from one node, not a chain


@pytest.mark.parametrize("type_id,question", [
    ("flowchart", "Draw a flowchart of how to make a cup of tea."),
    ("flowchart", "Faça um fluxograma de como fazer chá."),
    ("cycle", "Draw the cycle of a library book on loan"),
    ("mind_map", "make a mind map for planning a picnic"),
])
def test_a_diagram_about_the_examples_own_subject_is_not_a_copy(type_id, question):
    # the real 27B, model checks 0.35: a right tea flowchart shares "Boil water", "Steep", "Strong enough?" with
    # the format example (making tea), so it was refused as a copy in two runs of three
    raw = catalog.example_for(type_id)
    assert composer.finish_panel(type_id, raw, question=question)
    with pytest.raises(VisualError, match="format example"):
        composer.finish_panel(type_id, raw, question="Draw how to change a flat tire.")


def _not_a_copy(obj):
    """The same shape with other content (for tests that start from the format examples)."""
    obj = copy.deepcopy(obj)
    for s in obj.get("series", []):
        s["values"] = [v + 2 for v in s["values"]]
    for i in obj.get("items", []):
        i["value"] = i["value"] + 1
    for n in obj.get("nodes", []):
        n["label"] = n["label"] + " now"
    return obj


# -- fuzzing: broken input never crashes, and whatever passes is valid ------------------------------------
def _mutate(node, rnd):
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            r = rnd.random()
            if r < 0.08:
                continue                                                     # drop a field
            key = k.upper() if r < 0.12 else k
            out[key] = _mutate(v, rnd)
        if rnd.random() < 0.1:
            out["junk"] = "<script>x</script>"
        return out
    if isinstance(node, list):
        items = [_mutate(v, rnd) for v in node if rnd.random() > 0.08]
        if items and rnd.random() < 0.1:
            items.append(copy.deepcopy(items[0]))                            # a duplicate
        return items
    if isinstance(node, (int, float)) and not isinstance(node, bool):
        r = rnd.random()
        return f"{node}%" if r < 0.1 else str(node) if r < 0.2 else None if r < 0.25 else node * (1 + rnd.random())
    if isinstance(node, str):
        r = rnd.random()
        return node * 30 if r < 0.05 else node + " https://x.y" if r < 0.08 else node
    return node


def test_fuzzed_replies_either_validate_or_fail_cleanly():
    rnd = random.Random(1234)
    sources = {"line": _not_a_copy(json.loads(catalog.COMPOSE_EXAMPLE["line"])),
               "flowchart": _not_a_copy(json.loads(catalog.COMPOSE_EXAMPLE["flowchart"])),
               "donut": _not_a_copy(json.loads(catalog.COMPOSE_EXAMPLE["donut"])), "globe": json.loads(catalog.COMPOSE_EXAMPLE["globe"]),
               "timeline": json.loads(catalog.COMPOSE_EXAMPLE["timeline"]), "compare": json.loads(catalog.COMPOSE_EXAMPLE["compare"]),
               "stats": json.loads(catalog.COMPOSE_EXAMPLE["stats"])}
    ok = 0
    for i in range(600):
        type_id = rnd.choice(sorted(sources))
        raw = json.dumps(_mutate(sources[type_id], rnd))
        if rnd.random() < 0.3:
            raw = raw[: rnd.randint(1, len(raw))]                           # cut off by the token limit
        if rnd.random() < 0.2:
            raw = raw.replace('"', "'")
        try:
            spec = composer.finish_panel(type_id, raw)
        except VisualError:
            continue
        assert checked_proposal(spec) == spec
        assert "<" not in json.dumps(spec) and "https://" not in json.dumps(spec)
        ok += 1
    assert ok > 300                                                          # most damaged replies still draw
