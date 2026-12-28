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


# -- found with the 27B model (December 2026): the question asks for a measure, a whole, a comparison -------
AIR = ("Mostly nitrogen at about 78 percent, oxygen at 21, argon under one percent, plus a sprinkle of carbon "
       "dioxide and water vapor.")
PETS = ("Dogs want your schedule, your walks, your couch. Cats want your lap on their terms and will judge you if "
        "you're late. One's a co-worker who never clocks out, the other a roommate who pays rent in naps.")


@pytest.mark.parametrize("text", [
    "show me the GDP of Brazil, Argentina, Chile and Peru",
    "show me the population of France, Spain and Italy",
])
def test_a_measure_of_several_countries_is_charted_not_only_located(text):
    # A map that only highlights the countries says nothing about their GDP: the figures are a chart
    # (and the map keeps them as values per country).
    plan = planner.plan(text, "auto")
    assert plan.action == "pass" and plan.kind == "plot"
    assert [t for t, _ in plan.panels][:2] == ["bar", "map"]


@pytest.mark.parametrize("text, kind", [
    ("where are Brazil, Argentina and Chile?", "map"),
    ("show me Brazil, Argentina, Chile and Peru on a map", "map"),
    ("where is slovakya?", "globe"),
    ("show me Scandinavia", "map"),
])
def test_places_without_a_measure_are_still_shown_at_once(text, kind):
    plan = planner.plan(text, "auto")
    assert plan.action == "show" and plan.spec["kind"] == kind


def test_a_composition_in_percentages_is_quantitative_and_a_donut():
    from arnold.visual import choose

    assert choose.quantitative("what is the air made of?", AIR)           # 78 percent, 21, one percent
    s = sig("what is the air made of?", AIR)
    assert fit.best(s) == "donut"
    # "proportion" is for rates in a population ("1 in 4 people"), not for the parts of one whole
    assert not fit.fits("proportion", s)
    assert fit.check_panels([("proportion", "nitrogen, oxygen, argon")], s)[0][0] == "donut"
    rate = sig("what percentage of people are left-handed?", "About 10 percent of people are left-handed.")
    assert fit.fits("proportion", rate)
    # two figures in a sentence are not a chart
    assert not choose.quantitative("tell me about Mars", "It has 2 moons and a day of about 24 hours.")


@pytest.mark.parametrize("text", [
    "can you visualise how a neural network learns?",          # the training loop, not a drawing of a network
    "how does a neural network learn?",
    "how does a virus spread?",
    "how do plants grow?",
    "como uma rede neural aprende?",
    # how a thing does something: a mechanism (seen with a 27B model: a two-sentence answer, no visual)
    "how do vaccines train the immune system?",
    "how does the heart pump blood?",
    "how do bees make honey?",
    "how do bats find their way in the dark?",
    "como as vacinas treinam o sistema imunológico?",
])
def test_how_something_learns_grows_or_spreads_is_a_process(text):
    from arnold.visual import choose

    assert choose.PROCESS.search(text) and intent.read(text).process
    plan = planner.plan(text, "auto")
    assert plan.panels and plan.panels[0][0] in ("flowchart", "cycle", "system")


@pytest.mark.parametrize("text", [
    "how do I learn Python?", "how fast does bamboo grow?", "how much does a baby grow in a year?",
    "how are ages distributed in Brazil?",                     # "ages" the noun, not the verb
    # comparing, judging or asking about yourself is not a mechanism
    "how do cats and dogs compare as pets?", "how does Brazil rank in GDP?", "how do these two phones differ?",
    "how do you say hello in Spanish?", "how does it feel to fly?", "how do people celebrate Christmas in Brazil?",
    "how much does the new iPhone cost?", "como os dois celulares se comparam?",
])
def test_learning_plans_and_rates_are_not_processes(text):
    from arnold.visual import choose

    assert not choose.PROCESS.search(text) and not intent.read(text).process


def test_the_architecture_of_a_neural_network_is_still_a_network():
    plan = planner.plan("draw the architecture of a neural network", "auto")
    assert plan.panels[0][0] == "network"


def test_a_relationship_between_two_measures_is_a_scatter_not_a_network():
    q = "is there a relationship between GDP per person and life expectancy across countries?"
    plan = planner.plan(q, "auto")
    assert plan.panels[0][0] == "scatter" and "network" not in [t for t, _ in plan.panels]
    answer = ("Yes: richer countries live longer. Japan has about 42,000 dollars per person and 84 years, Nigeria "
              "2,200 dollars and 53 years, Brazil 9,000 dollars and 76 years.")
    assert fit.best(sig(q, answer)) == "scatter"
    # relationships between people or parts are still a network
    assert planner.plan("show me the relationships between the Greek gods", "auto").panels[0][0] == "network"
    # "X vs Y" in words is a comparison table, never a scatter plot
    for q, a in [("Python vs Java for a beginner?", "Python reads like English; Java is stricter and wordier."),
                 ("tea vs coffee", "Coffee has more caffeine; tea is gentler.")]:
        ranked = fit.ranked(sig(q, a))
        assert ranked[0] == "compare" and "scatter" not in ranked[:3]


def test_main_causes_are_a_mind_map_not_a_pareto_chart():
    plan = planner.plan("what are the main causes of climate change?", "auto")
    assert plan.panels[0][0] == "mind_map"
    assert planner.plan("show me a pareto chart of the causes of defects", "auto").panels[0][0] == "pareto"


def test_a_salary_range_by_group_is_a_spread():
    from arnold.visual import choose

    q = "what is the typical salary range of software engineers by seniority?"
    assert choose.quantitative(q)
    s = sig(q, "Juniors earn 60 to 90 thousand dollars, mid-level 90 to 130, seniors 130 to 190 and staff "
               "engineers 180 to 260.")
    assert fit.fits("boxplot", s) and fit.best(s) == "boxplot"


@pytest.mark.parametrize("question", [
    "what does the distribution of adult heights look like?",
    "show me the distribution of exam scores in a class",
    "qual é a distribuição das alturas dos adultos?",
])
def test_the_distribution_of_a_measure_is_a_histogram_not_a_donut(question):
    # the spread of one measured quantity; its 68% / 95% are not the parts of a whole
    s = sig(question, "Heights follow a bell curve: about 68% of adults are within one standard deviation of the "
                      "mean and 95% within two.")
    assert not s.parts and fit.best(s) == "histogram"


def test_how_something_is_distributed_among_groups_is_still_parts_of_a_whole():
    s = sig("what is the distribution of seats by party in the parliament?",
            "The Social Democrats hold 40%, the Greens 25%, the Liberals 20% and the rest 15%.")
    assert s.parts and fit.best(s) == "donut"


def test_where_energy_comes_from_and_goes_is_a_sankey_not_a_globe():
    q = "where does the energy used in the US come from and where does it go?"
    a = ("Most of it comes from natural gas and petroleum, with renewables, coal, and nuclear making up the rest. It "
         "ends up mostly in transportation, heating or cooling buildings, and running industry.")
    s = sig(q, a)
    assert fit.fits("sankey", s) and fit.best(s) == "sankey"
    assert "sankey" in catalog.DECIDE_RULES
    # a flow of something that is not measured is not a chart
    assert not fit.fits("sankey", sig("where does the soul go after death?", "Traditions differ: some say heaven."))


def test_a_map_beside_a_chart_of_the_same_countries_gets_its_values():
    from arnold.visual import composer

    bar = checked_proposal({"version": 2, "kind": "plot", "chart": "bar", "title": "GDP", "summary": "GDP in 2023.",
                            "unit": "trillion USD", "source": "Approximate figures from the model's knowledge; not verified",
                            "categories": ["Brazil", "Argentina", "Chile", "Peru"],
                            "series": [{"name": "GDP", "values": [2.17, 0.62, 0.37, 0.26]}]})
    where = {"version": 2, "kind": "map", "title": "Where", "summary": "The four countries.",
             "countries": [{"id": "076", "label": "Brazil"}, {"id": "032", "label": "Argentina"},
                           {"id": "152", "label": "Chile"}, {"id": "604", "label": "Peru"}]}
    out = composer.fill_map_values([bar, checked_proposal(where)])
    m = checked_proposal(out[1])
    assert [c.get("value") for c in m["countries"]] == [2.17, 0.62, 0.37, 0.26]
    assert m["unit"] == "trillion USD" and m["source"] == bar["source"] and out[0] == bar
    # different countries, two series, or values already there: unchanged
    other = dict(where, countries=[{"id": "076", "label": "Brazil"}, {"id": "484", "label": "Mexico"}])
    assert composer.fill_map_values([bar, checked_proposal(other)])[1] == checked_proposal(other)
    two = dict(bar, series=bar["series"] + [{"name": "Debt", "values": [1, 2, 3, 4]}])
    assert "value" not in composer.fill_map_values([two, checked_proposal(where)])[1]["countries"][0]


def test_how_a_market_is_split_between_brands_is_a_donut():
    from arnold.visual import choose

    q = "how is the global smartphone market split between brands?"
    a = ("Samsung and Apple basically split the top, each hovering around twenty percent, with Xiaomi a clear third "
         "at roughly thirteen. After that it gets fragmented: OPPO, vivo, and Transsion's brands each pick up a few "
         "percent, and the long tail of smaller players fills in the rest.")
    assert choose.quantitative(q) and planner.worth_a_visual(q, a)
    assert fit.best(sig(q, a)) == "donut"
    assert planner.plan("como o mercado de celulares é dividido entre as marcas?", "auto").panels[0][0] == "donut"
    assert not choose.quantitative("how do I split a string in Python?")


def test_comparing_two_options_is_worth_a_visual_even_after_a_short_answer():
    assert planner.worth_a_visual("compare cats and dogs as pets", PETS)
    assert planner.worth_a_visual("pros and cons of renting vs buying a house",
                                  "Renting keeps you flexible; buying builds equity but ties you down for years.")
    # "better" on its own is not a comparison of options
    assert not planner.worth_a_visual("how can I sleep better?", "Keep a regular schedule and a dark, cool room.")
