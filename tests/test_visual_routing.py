"""Routing a visual request to the right kind of visual (December 2026, second pass).

Reported by the user with the 27B model: "most of the time all I see are flowcharts, even when I
explicitly ask for a line chart or a bar chart", "it says it will draw a 3D visualization and then
draws the same boring flowchart". Traced without a model to four causes, each covered here:

* a request for a NEW visual was read as an edit of the visual on screen ("add a bar chart of ...",
  "split this into a timeline" returned the flowchart on screen, edited);
* the form the user asked for ("a graph of", "a chart about", "in 3D", "a simulation of") did not
  constrain the type unless it was one exact type name, so the subject's cue words chose a diagram;
* when nothing matched, the only type left was a mind map (boxes and lines that look like a flowchart);
* a chart type the user named was redrawn as another type by the data check.

No model runs here; the planner and the fit veto are pure.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from arnold.visual import catalog, choose, fit, intent, planner, sets
from arnold.visual.spec import checked_proposal

FIX = Path(__file__).parent / "fixtures" / "visual"


def fixture(name: str) -> dict:
    return checked_proposal(json.loads((FIX / f"{name}.json").read_text(encoding="utf-8")))


def _cur(spec: dict) -> dict:
    return {"spec": spec, "message_id": "m", "visual_id": "v", "rev": 1, "selected": None}


def _types(plan) -> list:
    return [t for t, _ in (plan.panels or [])]


# -- 1. a new visual is not an edit of the one on screen --------------------------------------------------
@pytest.mark.parametrize("text, first", [
    ("add a bar chart of the population of each country", "bar"),
    ("can you break down the US budget in a pie chart", "pie"),
    ("split this into a timeline", "timeline"),
])
def test_a_new_visual_named_over_a_diagram_is_not_an_edit_of_it(text, first):
    # Before: "add", "break down" and "split" made each of these an edit of the flowchart on screen, and
    # the model was asked to return that flowchart, updated: the user saw the same flowchart again.
    plan = planner.plan(text, "auto", _cur(fixture("graph")))
    assert plan.action == "pass" and not plan.edit_of and plan.revise is None
    assert _types(plan)[0] == first


@pytest.mark.parametrize("text", [
    "expand on that with a chart of the growth of the internet",
    "can you add more detail and show a graph of electricity prices",
])
def test_a_chart_asked_for_over_a_diagram_is_a_chart(text):
    plan = planner.plan(text, "auto", _cur(fixture("graph")))
    assert plan.action == "pass" and not plan.edit_of and plan.revise is None
    assert plan.family == "chart"
    assert not _types(plan) or catalog.CATALOG[_types(plan)[0]]["kind"] == "plot"


def test_a_new_chart_named_over_a_timeline_is_not_a_revision_of_the_timeline():
    plan = planner.plan("add a bar chart of the population of each country", "auto", _cur(fixture("timeline")))
    assert plan.revise is None and not plan.edit_of and _types(plan)[0] == "bar"


@pytest.mark.parametrize("text, chart", [
    ("show me the population of brazil as a line chart", "line"),
    ("can you break down the US budget in a pie chart", "pie"),
])
def test_a_new_subject_is_not_a_conversion_of_the_chart_on_screen(text, chart):
    # Before: the sales chart on screen was converted to a line / a pie, and the new subject was ignored.
    plan = planner.plan(text, "auto", _cur(fixture("plot_bar")))
    assert plan.action == "pass" and not plan.edit_of and _types(plan)[0] == chart


def test_a_new_place_is_not_a_flat_map_of_the_globe_on_screen():
    plan = planner.plan("show me Japan on a flat map", "auto", _cur(fixture("globe")))   # Italy on screen
    assert not plan.edit_of
    assert plan.spec is not None and "392" in [c["id"] for c in plan.spec["countries"]]


@pytest.mark.parametrize("name, text, action", [
    ("plot_bar", "make it a pie chart", "edit"),
    ("plot_bar", "show the same data as a pie chart", "edit"),
    ("plot_bar", "show it as a donut", "edit"),
    ("globe", "show it on a flat map", "edit"),
    ("graph", "Add a step for logging", "pass"),
    ("graph", "remove the first step", "pass"),
    ("timeline", "add the first Moon landing", "pass"),
    ("plot_bar", "add Q6 to the chart", "pass"),
])
def test_real_edits_of_the_visual_on_screen_still_edit_it(name, text, action):
    plan = planner.plan(text, "auto", _cur(fixture(name)))
    assert plan.action == action and plan.edit_of


def test_a_visual_of_another_type_for_the_visual_on_screen_is_told_what_is_on_screen():
    # "split this into a timeline": "this" is the visual on screen, so the composer is told what it shows
    from arnold.chat import ChatSession

    current = _cur(fixture("graph"))
    plan = planner.plan("split this into a timeline", "auto", current)
    job = ChatSession._job_for(plan, "split this into a timeline", "", current)
    assert "How Arnold explains an idea" in job.screen


# -- follow-ups without a subject borrow it --------------------------------------------------------------
def test_draw_this_in_3d_draws_the_subject_on_screen_in_3d():
    current = _cur(fixture("graph"))
    assert intent.about_visual("draw this as a 3d visualization", "graph", ())
    plan = planner.plan("draw this as a 3d visualization", "auto", current)
    assert plan.kind != "board" and _types(plan)[:1] == ["model"]
    assert "How Arnold explains an idea" in plan.question


def test_make_it_a_line_chart_of_a_diagram_charts_its_subject_not_an_example():
    plan = planner.plan("make it a line chart", "auto", _cur(fixture("timeline")))
    assert plan.action == "pass" and not plan.illustrative and _types(plan) == ["line"]
    assert "Space race" in plan.question


def test_a_follow_up_without_a_subject_uses_the_previous_question():
    plan = planner.plan("now draw it in 3d", "auto", None, previous="How does the water cycle work?")
    assert plan.action == "pass" and _types(plan)[:1] == ["model"] and "water cycle" in plan.question
    # with no earlier question there is nothing to borrow: the example gallery, as before
    assert planner.plan("can you show me a 3d visualization?", "auto").kind == "board"


# -- 2. the form the user asked for ----------------------------------------------------------------------
@pytest.mark.parametrize("text, family", [
    ("show me a graph of the inflation in brazil", "chart"),
    ("plot the population of brazil over the last 50 years", "chart"),
    ("show me a chart about coffee", "chart"),
    ("me mostre um gráfico da inflação no Brasil", "chart"),
    ("draw me a 3d visualization of a DNA double helix", "3d"),
    ("show me a 3d visualization of the water cycle", "3d"),
    ("build the eiffel tower in 3D", "3d"),
    ("show me an interactive simulation of gravity", "sim"),
    ("what is a 3D printer?", None),
    ("how does a flowchart help a team?", None),
    ("tell me the plot of Hamlet", None),
    ("explain graph theory", None),
    ("draw an org chart of a startup", None),
    ("show me a knowledge graph of my notes", None),
])
def test_the_requested_family(text, family):
    assert fit.requested_family(text) == family


def _family_members(family: str) -> tuple:
    return fit.FAMILIES[family]


@pytest.mark.parametrize("text, family", [
    ("show me a graph of the inflation in brazil", "chart"),           # was: a globe or a mind map
    ("show me a chart about coffee", "chart"),                         # was: a mind map only
    ("show me a chart of electric car sales", "chart"),
    ("draw a chart of the planets by size", "chart"),                  # was: the 3D solar system
    ("plot the population of brazil over the last 50 years", "chart"),
    ("show me a 3d visualization of the water cycle", "3d"),           # was: a cycle diagram
    ("draw me a 3d visualization of a DNA double helix", "3d"),
    ("show me a 3d visualization of a black hole", "3d"),
    ("make a 3d visualization of the solar system", "3d"),
    ("show me an interactive simulation of gravity", "sim"),           # was: a network or a mind map
])
def test_the_visual_has_the_form_the_user_asked_for(text, family):
    plan = planner.plan(text, "auto")
    members = _family_members(family)
    if plan.action == "show":
        plan.spec = sets.views(plan.spec)[0]                           # (a simulation opens as a set: the first view is the one asked for)
        assert planner.type_of(plan.spec) in members or plan.spec["kind"] in ("scene", "sim", "orbit")
        return
    assert plan.action == "pass" and plan.family == family
    if plan.panels:
        assert plan.panels[0][0] in members
    else:                                                              # the model chooses, among that form only
        s = fit.signals(text)
        s.ahead = True
        offered = [t for t in fit.allowed(s, True) if fit.fits(t, s, True)]
        assert offered and all(t in members or t == "map" for t in offered)
        assert fit.best(s, True) in members


def test_line_charts_are_offered_for_a_chart_asked_for_before_the_answer():
    s = fit.signals("show me a chart of electric car sales")
    s.ahead = True
    assert fit.fits("line", s, True) and fit.fits("bar", s, True) and not fit.fits("mind_map", s, True)


def test_a_place_in_a_chart_request_is_a_companion_not_the_chart():
    s = fit.signals("show me a chart of the GDP of Brazil, Argentina and Chile")
    panels = fit.check_panels([("map", ""), ("bar", "")], s, True)
    assert panels[0][0] == "bar"


def test_interactive_is_not_a_relationship():
    s = fit.signals("show me an interactive simulation of gravity")
    assert not s.relations
    assert fit.signals("how do the parts of a cell interact?").relations


@pytest.mark.parametrize("question", [
    "how high is inflation in brazil?",
    "visualize the economy of japan",
    "how many internet users are there?",
    "unemployment in spain",
])
def test_measures_are_quantitative(question):
    assert choose.quantitative(question)


def test_the_economy_of_a_country_is_not_only_its_place_on_a_globe():
    plan = planner.plan("visualize the economy of japan", "auto")
    assert not (plan.action == "show" and plan.spec["kind"] in ("globe", "map"))


@pytest.mark.parametrize("text", [
    "draw how the heart pumps blood",
    "show me how a plane flies",
    "explain how the kidney filters blood",
])
def test_how_a_thing_does_its_job_is_a_process(text):
    assert fit.signals(text).process
    plan = planner.plan(text, "auto")
    assert _types(plan) and _types(plan)[0] in (*fit.GRAPHS, "system") and _types(plan)[0] != "mind_map"      # (parts and steps, whichever way)


@pytest.mark.parametrize("text", [
    "show me how the price of bitcoin moves",
    "how the economy affects jobs",
    "show me how the population changed",
])
def test_how_something_changes_or_affects_is_not_a_procedure(text):
    assert not fit.signals(text).process


@pytest.mark.parametrize("text, first", [
    ("draw a house", "model"),
    ("draw me a cat", "model"),
    ("draw a sine wave", "function"),
    ("draw the water cycle", "cycle"),
    ("draw a flowchart of making coffee", "flowchart"),
])
def test_drawing_an_object_builds_it_rather_than_a_mind_map(text, first):
    plan = planner.plan(text, "auto")
    got = planner.type_of(plan.spec) or plan.spec.get("scene") if plan.action == "show" else (_types(plan) or [None])[0]
    assert got == first


# -- 3. a chart type the user named is kept ----------------------------------------------------------------
G7 = {"version": 2, "kind": "plot", "chart": "line", "title": "GDP of the G7", "summary": "GDP by country.",
      "categories": ["United States", "Japan", "Germany", "United Kingdom", "France", "Italy", "Canada"],
      "series": [{"name": "GDP", "values": [27.4, 4.2, 4.5, 3.3, 3.0, 2.3, 2.1]}], "unit": "trillion $",
      "source": "Approximate figures"}
YEARS = {"version": 2, "kind": "plot", "chart": "bar", "title": "Bitcoin price", "summary": "Price by year.",
         "categories": [str(y) for y in range(2000, 2024)],
         "series": [{"name": "Price", "values": [float(i * i) for i in range(24)]}], "unit": "$",
         "source": "Approximate figures"}


def test_a_named_line_chart_stays_a_line_and_a_named_bar_chart_stays_bars():
    assert choose.refine_plot(G7)["chart"] == "bar"                      # unnamed: the data's best chart
    assert choose.refine_plot(G7, keep=True)["chart"] == "line"          # the user asked for a line
    assert choose.refine_plot(YEARS)["chart"] == "line"
    assert choose.refine_plot(YEARS, keep=True)["chart"] == "bar"


def test_keeping_the_named_chart_still_fixes_what_cannot_be_drawn():
    pie = {"version": 2, "kind": "plot", "chart": "pie", "title": "Balance", "summary": "Gains and losses.",
           "items": [{"label": "A", "value": 5}, {"label": "B", "value": -3}], "source": "x"}
    assert choose.refine_plot(pie, keep=True)["chart"] == "bar"


def test_the_composer_keeps_the_named_chart():
    from arnold.visual import composer

    raw = json.dumps({"title": G7["title"], "summary": G7["summary"], "unit": "trillion $",
                      "categories": G7["categories"], "series": G7["series"]})
    assert composer.finish_panel("line", raw, question="show me a line chart of the GDP of the G7")["chart"] == "bar"
    assert composer.finish_panel("line", raw, question="show me a line chart of the GDP of the G7",
                                 keep=True)["chart"] == "line"


# -- found by the routing evaluation (docs/STATUS.md) ------------------------------------------------
def test_a_chart_asked_for_a_place_leads_with_a_chart_not_its_map():
    s = fit.signals("show me the economy of japan in a chart")
    s.ahead = True
    assert fit.best(s, True) in fit.FAMILIES["chart"]                    # a map may follow, never lead


def test_comparing_a_measure_is_a_chart_not_a_table():
    plan = planner.plan("compare the GDP of the G7 countries", "auto")
    assert _types(plan)[:1] in (["bar"], ["bar_horizontal"], ["bar_grouped"])
    plan = planner.plan("compare cats and dogs as pets", "auto")
    assert "compare" in plan.types[:1]                                   # qualities, not figures: the table


@pytest.mark.parametrize("current", [None, "globe"])
def test_a_flat_map_named_is_a_flat_map(current):
    cur = _cur(fixture(current)) if current else None
    plan = planner.plan("show japan on a flat map", "auto", cur)
    assert plan.action == "show" and plan.spec["kind"] == "map", plan
    assert [c["label"] for c in plan.spec["countries"]] == ["Japan"]


@pytest.mark.parametrize("text", ["draw an airplane", "draw a crane", "draw a hurricane", "render a plane"])
def test_words_ending_like_a_chemical_are_not_molecules(text):
    assert "molecule" not in choose.suggest(text).scores


@pytest.mark.parametrize("text", ["draw hexane", "show me the structure of ethylene", "draw propyne",
                                  "draw the structure of cyclohexanol"])
def test_carbon_chain_names_are_still_molecules(text):
    assert choose.suggest(text).best == "molecule"


@pytest.mark.parametrize("text", ["draw the steps to make bread", "draw the process of making cheese",
                                  "draw the stages of mitosis"])
def test_drawing_steps_is_not_drawing_an_object(text):
    assert "model" not in choose.suggest(text).scores


def test_simulating_a_wave_is_the_wave_simulation():
    plan = planner.plan("simulate a wave", "auto")
    assert (plan.spec or {}).get("sim") == "wave" or _types(plan)[:1] == ["wave"], plan


@pytest.mark.parametrize("text", ["diagram of how a computer boots", "draw how a vaccine works in the body",
                                  "illustrate how a seed grows into a tree"])
def test_a_diagram_of_how_something_happens_is_a_process(text):
    assert intent.read(text).process
    assert choose.suggest(text).best in ("flowchart", "cycle")


@pytest.mark.parametrize("text", ["draw how the population of brazil grew", "show how much water we use"])
def test_how_a_measure_changed_is_not_a_process(text):
    assert not intent.read(text).process


def test_now_at_the_start_of_a_request_is_not_live_data():
    # "agora" opens a follow-up ("now make a line chart of this"); only "right now" figures are live
    cur = _cur(fixture("graph"))
    plan = planner.plan("agora faça um gráfico de linha disso", "auto", cur, previous="how did the population of brazil grow?")
    assert plan.action == "pass" and _types(plan)[:1] == ["line"], plan
    live = planner.plan("qual a temperatura em são paulo agora? faça um gráfico", "auto")
    assert live.action == "none" and "Do not invent" in live.note
    live = planner.plan("faça um gráfico do preço do bitcoin agora mesmo", "auto")
    assert live.action == "none"


@pytest.mark.parametrize("name, text", [("plot_bar", "remove the last bar"), ("plot_line", "add markers"),
                                        ("plot_bar", "add the population of india")])
def test_edits_that_name_parts_of_the_chart_stay_edits(name, text):
    # "last", "markers" are parts of the chart on screen, not a new subject: still a model edit of it
    plan = planner.plan(text, "auto", _cur(fixture(name)))
    assert plan.revise is not None and plan.edit_of, plan


@pytest.mark.parametrize("text", ["make the bars horizontal", "stack the bars"])
def test_naming_the_type_on_screen_is_not_a_new_visual(text):
    plan = planner.plan(text, "auto", _cur(fixture("plot_bar")))
    assert not (plan.action == "pass" and plan.explicit and not plan.edit_of), plan


@pytest.mark.parametrize("text, kinds", [
    ("make a chart of the steps to bake bread", ("flowchart",)),
    ("make a chart of how a bill becomes law", ("flowchart",)),
    ("draw a chart of the hierarchy of the catholic church", ("hierarchy",)),
    ("graph the relationships between the greek gods", ("network",)),
    ("make a chart about the causes of world war 1", ("mind_map", "timeline")),    # "1" is not a measure
    ("make a chart comparing cats and dogs as pets", ("compare",)),
])
def test_chart_said_loosely_of_a_structure_is_that_diagram(text, kinds):
    # people say "chart" for any diagram: with nothing to measure, the subject's own form wins
    s = fit.signals(text)
    s.ahead = True
    assert s.family is None and fit.best(s, True) in kinds, (s.family, fit.best(s, True))


def test_chart_of_a_measured_process_is_still_a_chart():
    s = fit.signals("make a chart of how the price of oil changed since 1970")
    s.ahead = True
    assert s.family == "chart" and fit.best(s, True) in ("line", "area")


def test_a_measure_of_one_place_leads_with_figures_not_the_globe():
    s = fit.signals("visualize the economy of japan")
    s.ahead = True
    assert fit.best(s, True) not in ("globe", "map")
    s = fit.signals("where is japan?")
    assert fit.best(s, True) == "globe"                                  # a place asked for is still the globe


# -- follow-ups keep the kind of visual of the conversation (2026-12-18, second report) ----------------
def _shown(text: str) -> dict:
    plan = planner.plan(text, "auto")
    assert plan.action == "show", plan
    return plan.spec


@pytest.mark.parametrize("text, shape", [
    ("now a tetrahedron", "tetrahedron"), ("and a dodecahedron?", "dodecahedron"),
    ("now an icosahedron please", "icosahedron"), ("e agora um octaedro", "octahedron"),
])
def test_after_a_3d_shape_a_follow_up_is_another_3d_shape(text, shape):
    cube = _shown("draw a 3d cube")
    # the window sends no on-screen context for "now a tetrahedron": the conversation's last visual is enough
    plan = planner.plan(text, "auto", None, previous="draw a 3d cube", recent=cube)
    assert plan.action == "show" and plan.spec["kind"] == "scene", plan
    assert [s["shape"] for s in plan.spec["shapes"]] == [shape]


def test_after_a_globe_a_follow_up_place_is_another_globe():
    italy = _shown("where is italy?")
    plan = planner.plan("what about france?", "auto", None, previous="where is italy?", recent=italy)
    assert plan.action == "show" and plan.spec["kind"] == "globe", plan
    assert [c["label"] for c in plan.spec["countries"]] == ["France"]


def test_after_a_chart_a_follow_up_subject_is_the_same_kind_of_chart():
    recent = fixture("plot_line")
    plan = planner.plan("now for argentina", "auto", None, previous="inflation in brazil as a line chart", recent=recent)
    assert plan.action == "pass" and plan.explicit and _types(plan)[:1] == ["line"], plan
    assert "argentina" in plan.question.lower()


@pytest.mark.parametrize("text", ["and why is that?", "now explain it", "ok thanks", "now in red", "and how big is it?"])
def test_a_follow_up_that_is_not_a_new_subject_draws_nothing_new(text):
    cube = _shown("draw a 3d cube")
    plan = planner.plan(text, "auto", None, previous="draw a 3d cube", recent=cube)
    assert not (plan.action == "show" and plan.spec.get("kind") == "scene"), plan


@pytest.mark.parametrize("text", ["now remove the first step", "and add a step for logging", "now make it red"])
def test_a_follow_up_that_changes_the_visual_is_not_a_new_subject(text):
    plan = planner.plan(text, "auto", _cur(fixture("graph")), previous="how does it work?")
    assert not (plan.question and plan.question.startswith("show ")), plan


def test_a_graph_of_inequality_in_a_country_is_a_chart_not_a_globe():
    # Seen by the user: "a cool graph of social inequality in USA" -> a 3D globe (the answer promised a heat map).
    plan = planner.plan("show me a cool graph of social inequality in USA", "auto")
    assert plan.action == "pass" and plan.explicit and plan.family == "chart", plan   # the model picks among charts
    assert "globe" not in _types(plan) and plan.spec is None


@pytest.mark.parametrize("answer, kept", [
    ("Let's paint that globe with a 3D heat map: states rise where inequality is worst.", True),
    ("I'll plot the trend for you.", True), ("Vou desenhar um gráfico de barras.", True),
    ("Here's a bar chart of the Gini index.", True), ("Let me show you a timeline of the war.", True),
    ("Let me know if you want a chart.", False), ("Let me explain how the map of power works.", False),
    ("I will show you why this matters.", False), ("Here are the main causes.", False),
    ("The chart shows growth.", False), ("Let's break it down step by step.", False),
])
def test_an_answer_that_says_it_draws_is_recognised(answer, kept):
    from arnold.visual import claims

    assert bool(claims.promise(answer)) is kept


@pytest.mark.parametrize("text, want", [
    ("show me a bar chart and a map of the population of brazil, argentina and chile", ["bar", "map"]),
    ("draw a timeline and a map of the roman empire", ["timeline", "map"]),
    ("show the inflation of brazil as a line chart and a pie chart", ["line", "pie"]),
    ("make a mind map and a timeline of the french revolution", ["mind_map", "timeline"]),
    ("faça uma linha do tempo e um mapa do império romano", ["timeline", "map"]),
])
def test_several_visuals_named_in_one_request_are_all_drawn(text, want):
    plan = planner.plan(text, "auto")
    assert plan.action == "pass" and plan.explicit and _types(plan) == want, plan


def test_a_flowchart_and_a_3d_model_are_both_drawn():
    plan = planner.plan("give me a flowchart of photosynthesis and a 3d model of a chlorophyll molecule", "auto")
    types = _types(plan)
    assert plan.action == "pass" and types[0] == "flowchart" and len(types) == 2, plan
    assert types[1] in fit.FAMILIES["3d"], plan


def test_a_heat_map_is_not_a_map():
    assert fit.named_type("show it as a heat map") == "heatmap"
    assert fit.named_types("a heat map and a world map") == ["heatmap", "map"]


LONG_CODE = "Here is the script:\n\n```python\n" + "\n".join(
    ["import json", "", "def load(path):", "    with open(path) as f:", "        return json.load(f)"] +
    [f"    # step {i}: check the value < {i}" for i in range(20)]) + "\n```\n\nRun it with Python 3."


def test_long_code_in_an_answer_becomes_a_code_panel():
    spec = planner.code_spec(LONG_CODE)
    assert spec is not None and spec["kind"] == "code" and spec["language"] == "python"
    assert spec["lines"][2] == "def load(path):" and spec["lines"][3] == "    with open(path) as f:"
    assert checked_proposal(spec) == spec                                 # kept verbatim, indentation included


@pytest.mark.parametrize("answer", [
    "Use `print(x)` to see it.",
    "```python\nprint('hi')\nprint('there')\n```",                         # short: stays in the chat
    "```diagram\n{\"nodes\": []}\n```",
    "No code at all, just words. " * 20,
])
def test_short_or_no_code_stays_in_the_chat(answer):
    assert planner.code_spec(answer) is None
