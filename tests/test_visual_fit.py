"""Choosing the right kind of visual: the fit veto, the ranking, answer extraction and follow-ups.

No model runs here. The questions are the ones that went wrong in use ("where is Hungary in
Europe?" drawn as a flowchart, the reasoning of an answer drawn as steps, "make it a pie chart"
read as a new question); the answers are written out by hand in the shape small models give.
"""
from __future__ import annotations

import pytest

from arnold.visual import catalog, extract, fit, geo, intent, planner
from arnold.visual.spec import checked_proposal

HUNGARY_ANSWER = ("First, Hungary is a landlocked country in Central Europe. Then, it borders Austria, Slovakia, "
                  "Ukraine, Romania, Serbia, Croatia and Slovenia. Finally, its capital is Budapest, on the Danube.")
ROME_WHY = ("There was no single cause.\n1. Political instability: emperors changed often.\n"
            "2. Economic decline: taxes, inflation and slave labour.\n3. Pressure from Germanic peoples and the Huns.\n"
            "4. The split into East and West in 395 AD.\n5. An overextended army.")
REASONING = ("Here is how I see it.\n1. First, the risks grow with capability.\n2. Second, alignment is unsolved.\n"
             "3. Third, regulation is slow.\n4. Finally, cooperation helps.")
PASSPORT = ("1. Fill in the renewal form online.\n2. Pay the fee.\n3. Book an appointment.\n"
            "4. Bring your old passport and a photo.\n5. Collect the new passport.")
INTERNET = ("- 1969: ARPANET sends its first message.\n- 1983: ARPANET adopts TCP/IP.\n"
            "- 1991: Tim Berners-Lee opens the World Wide Web.\n- 2007: The iPhone brings the web to phones.")
GDP = ("Brazil's GDP was about 0.65 trillion dollars in 2000, 2.2 trillion in 2011, 1.8 trillion in 2016 and "
       "2.1 trillion in 2023.")


def sig(question: str, answer: str = "") -> fit.Signals:
    return fit.signals(question, answer)


# -- places: a globe or a map, never a diagram of the answer ------------------------------------------------
@pytest.mark.parametrize("question, best", [
    ("Where is Hungary located in Europe?", "globe"),
    ("Onde fica a Hungria na Europa?", "globe"),
    ("where is slovakya?", "globe"),                  # a misspelled country after a location word
    ("Where is Moldova in Europe?", "globe"),          # one place: the answer's neighbours do not make it a map
    ("Where is Scandinavia?", "map"),                  # a region: its member countries on a flat map
    ("Which countries border Germany?", "globe"),
])
def test_where_is_a_place_is_a_globe_or_a_map(question, best):
    s = sig(question, HUNGARY_ANSWER)
    assert s.geographic and s.location
    assert fit.best(s) == best
    for graph in fit.GRAPHS:
        assert not fit.fits(graph, s), graph            # the answer's "first, then, finally" is no flowchart
    assert all(t in ("globe", "map") or catalog.CATALOG[t]["kind"] not in ("graph", "timeline")
               for t in fit.allowed(s))


def test_a_misspelled_country_and_a_region_are_found():
    assert sig("where is slovakya?").places == ["703"]
    assert set(fit.REGIONS["scandinavia"]) <= set(c for r in sig("Where is Scandinavia?").regions
                                                    for c in fit.REGIONS[r])
    assert sig("I'm hungry").places == [] and sig("chili con carne recipe").places == []


def test_the_model_choosing_a_flowchart_for_a_place_is_overruled():
    s = sig("Where is Hungary located in Europe?", HUNGARY_ANSWER)
    assert fit.check_panels([("flowchart", "Hungary"), ("mind_map", "")], s) == [("globe", "")]
    # a fitting second panel is kept, after the place
    s = sig("Where is Hungary and how big is its economy?", HUNGARY_ANSWER + " Its GDP is 212 billion dollars, "
            "about 22,000 dollars per person.")
    panels = fit.check_panels([("stats", "economy"), ("globe", "")], s)
    assert panels[0] == ("globe", "") and ("stats", "economy") in panels


# -- procedures, reasons, opinions -----------------------------------------------------------------------------
def test_a_procedure_is_a_flowchart_and_reasons_are_not():
    assert fit.best(sig("How does binary search work?")) == "flowchart"
    assert fit.best(sig("How is paper made?")) == "flowchart"
    assert not fit.fits("mind_map", sig("How does binary search work?"))
    why = sig("Why did the Roman Empire fall?", ROME_WHY)
    assert not fit.fits("flowchart", why)               # causes are not steps, even written as a numbered list
    assert fit.best(why) == "mind_map"


def test_reasoning_written_as_a_numbered_list_is_never_a_flowchart():
    opinion = sig("What do you think about AI safety?", REASONING)
    assert not fit.fits("flowchart", opinion)
    assert fit.allowed(opinion) == []                   # an opinion: nothing to draw
    howto = sig("How do I renew my passport?", PASSPORT)
    assert fit.fits("flowchart", howto) and fit.best(howto) == "flowchart"


def test_small_talk_has_no_visual():
    for text in ("I'm hungry", "What's the weather like?", "thanks!"):
        assert fit.allowed(sig(text, "Sure, happy to help with that.")) == []


# -- time, figures, kinds, cycles -------------------------------------------------------------------------------
def test_dates_make_a_timeline_and_figures_over_time_a_line():
    s = sig("What is the history of the internet?", INTERNET)
    assert fit.best(s) == "timeline" and not fit.fits("flowchart", s)
    g = sig("How has Brazil's GDP changed since 2000?", GDP)
    assert fit.best(g) == "line" and not fit.fits("flowchart", g) and not fit.fits("pie", g)


def test_parts_kinds_and_cycles_get_their_own_shapes():
    energy = sig("What share of the world's energy comes from coal, oil and gas?",
                 "Oil is about 31%, coal 27%, gas 23%, and the rest 19%.")
    assert fit.best(energy) == "donut" and not fit.fits("line", energy)
    assert fit.best(sig("What are the types of rocks?")) == "hierarchy"
    assert fit.best(sig("Explain the water cycle")) == "cycle"


def test_a_chart_without_figures_is_not_allowed_unless_named():
    s = sig("Tell me about jazz", "Jazz began in New Orleans. It mixes blues and ragtime.")
    assert not any(fit.fits(t, s) for t in ("bar", "line", "pie", "scatter", "histogram"))
    named = sig("Show me a pie chart of the world population by continent")
    assert named.named == "pie" and fit.fits("pie", named) and fit.best(named) == "pie"


@pytest.mark.parametrize("text, named", [
    ("show it as a mind map", "mind_map"), ("faça um mapa mental", "mind_map"), ("as a timeline", "timeline"),
    ("on a world map", "map"), ("draw a flowchart", "flowchart"), ("as bars", "bar"), ("a donut please", "donut"),
    ("the poverty line in Brazil", None),
])
def test_named_types(text, named):
    assert fit.named_type(text) == named


def test_check_panels_keeps_order_drops_repeats_and_caps_at_three():
    s = sig("Compare the GDP of Brazil, Mexico and Argentina since 2000",
            "Brazil 2.1 trillion, Mexico 1.8 trillion and Argentina 0.6 trillion in 2023; in 2000 they were "
            "0.65, 0.74 and 0.28 trillion.")
    panels = fit.check_panels([("bar_grouped", "a"), ("flowchart", "b"), ("bar_grouped", "c"), ("line", "d"),
                               ("map", "e")], s)
    types = [t for t, _ in panels]
    assert len(panels) <= 3 and len(set(types)) == len(types) and types[0] == "bar_grouped"
    assert "flowchart" not in types and panels[0] == ("bar_grouped", "a")


# -- the visual built from the answer alone (no model) ----------------------------------------------------------
def test_extract_builds_valid_visuals_from_the_answer():
    tl = extract.for_type("timeline", "What is the history of the internet?", INTERNET)
    tl = checked_proposal(tl)
    assert [e["date"] for e in tl["events"]] == ["1969", "1983", "1991", "2007"]
    assert tl["events"][0]["label"].startswith("ARPANET")
    flow = checked_proposal(extract.for_type("flowchart", "How do I renew my passport?", PASSPORT))
    assert [n["shape"] for n in flow["nodes"]] == ["start", "process", "process", "process", "end"]
    assert len(flow["edges"]) == 4
    mind = checked_proposal(extract.for_type("mind_map", "Why did the Roman Empire fall?", ROME_WHY))
    assert mind["nodes"][0]["label"] == "The Roman Empire" and len(mind["nodes"]) == 6
    assert all(len(n["label"]) <= 30 for n in mind["nodes"])
    place = checked_proposal(extract.for_type("globe", "where is slovakya?", ""))
    assert place["kind"] == "globe" and "703" in [c["id"] for c in place["countries"]]
    assert extract.for_type("timeline", "Tell me a joke", "Why did the chicken cross the road?") is None
    assert extract.for_type("bar", "x", "y") is None   # charts need the model's values, never guessed ones


@pytest.mark.parametrize("question, topic", [
    ("Why did the Roman Empire fall?", "The Roman Empire"),
    ("How does binary search work?", "Binary search"),
    ("How is paper made?", "Paper"),
    ("Como funciona a busca binária?", "A busca binária"),
    ("Por que o Império Romano caiu?", "O Império Romano"),
])
def test_the_centre_of_a_mind_map_is_the_subject(question, topic):
    assert extract.topic(question) == topic


def test_geo_fuzzy_needs_a_close_spelling_of_a_real_country():
    assert geo.fuzzy_mentioned("where is slovakya") == ["703"]
    assert geo.fuzzy_mentioned("where is my hungry cat") == []


# -- a follow-up about the visual vs a new question -------------------------------------------------------------
@pytest.mark.parametrize("text, kind, labels, about", [
    ("make it a pie chart", "plot", (), True),
    ("as bars", "plot", (), True),
    ("show it on a flat map", "globe", (), True),
    ("add a step for testing to the diagram", "graph", (), True),
    ("remove Atrium", "graph", ("Atrium", "Ventricle"), True),
    ("what is this step?", "graph", (), True),
    ("Now tell me where Spain is", "globe", (), False),
    ("What is the poverty line in Brazil?", "plot", (), False),
    ("Can you explain in more detail how the heart works?", "graph", (), False),
])
def test_about_visual(text, kind, labels, about):
    assert intent.about_visual(text, kind, labels) is about


def test_make_it_a_pie_chart_edits_the_chart_on_screen():
    spec = checked_proposal({"version": 2, "kind": "plot", "chart": "bar", "title": "Energy mix",
                             "summary": "Shares of world energy.", "categories": ["Oil", "Coal", "Gas", "Other"],
                             "series": [{"name": "Share", "values": [31, 27, 23, 19]}], "unit": "%",
                             "source": "Test values"})
    p = planner.plan("make it a pie chart", "auto", {"spec": spec})
    assert p.action == "edit" and p.spec["chart"] == "pie"
    assert [i["label"] for i in p.spec["items"]] == ["Oil", "Coal", "Gas", "Other"]


# -- "show me examples": the built-in gallery ------------------------------------------------------------
USER_DEMO = ("Hello Arnold, we are testing your capacity to generate diagrams and graphs throught your Visual "
             "Engine, something i programed to you, so you can express your toughts at a visual interactive manner.\n\n"
             "Can you show me some examples of what cam be done with it? like charts of diferent types, diagrams, "
             "3d representations and so.\n\nIt uses Tree.js if i not mistaken\n\nso go ahead, be creative and show me something")


@pytest.mark.parametrize("text, pt", [
    (USER_DEMO, False),
    ("What kinds of charts can you draw?", False),
    ("show me a demo of your visual engine", False),
    ("Me mostre alguns exemplos de gráficos e diagramas", True),
])
def test_asking_for_examples_shows_the_gallery_without_the_model(text, pt):
    from arnold.visual import planner
    from arnold.visual.spec import checked_proposal

    plan = planner.plan(text, "auto")
    assert plan.action == "show" and plan.kind == "board" and plan.explicit
    spec = checked_proposal(plan.spec)
    kinds = [p["kind"] for p in spec["panels"]]
    assert kinds == ["plot", "graph", "globe", "scene"]                 # varied, never four flowcharts
    assert spec["panels"][0]["illustrative"] and "not real" in spec["panels"][0]["source"].lower() or pt
    assert "Do not promise" in plan.note


@pytest.mark.parametrize("text", [
    "show me examples of renaissance painters",            # examples of a subject, not of visuals
    "can you show me the population of Brazil as a chart",
    "what can you do?",
])
def test_ordinary_requests_are_not_the_gallery(text):
    from arnold.visual import planner

    plan = planner.plan(text, "auto")
    assert plan.kind != "board" or plan.action != "show"
