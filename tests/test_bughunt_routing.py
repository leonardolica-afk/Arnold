"""Bug hunt (0.28+): what a message about the visual on screen is planned as.

The phrasings are the owner's own, from their conversations (Dec 23-24 2026), typos included. The planner is
pure: these tests need no model.
"""
from __future__ import annotations

import pytest

from arnold.visual import planner
from arnold.visual.spec import checked_proposal

# The bar chart of conversation eec524823ef24392 after the owner's edits
SCORES = {"version": 2, "kind": "plot", "title": "Frontier model scores on a coding benchmark",
          "summary": "Three models compared.", "chart": "bar", "source": "Model's knowledge",
          "categories": ["Claude Fable 5.2", "GPT-6.2 Astra", "Claude Opus 5.5"],
          "series": [{"name": "Score", "values": [0.472, 0.462, 0.374]}]}
# ... the donut before it
OLD = {"version": 2, "kind": "plot", "title": "Frontier model scores on synthetic benchmarks (Dec 2026)",
       "summary": "Three models.", "chart": "donut", "source": "Model's knowledge",
       "items": [{"label": "Claude Fable 5.2", "value": 0.472}, {"label": "GPT-6.2 Astra", "value": 0.462},
                 {"label": "Claude Opus 5.5", "value": 0.374}]}
WAGE = {"version": 2, "kind": "plot", "title": "US Minimum Wage (nominal, 1938-2025)", "summary": "The wage.",
        "chart": "line", "source": "en.wikipedia.org", "categories": ["1938", "1968", "2009", "2025"],
        "series": [{"name": "Wage", "values": [0.25, 1.6, 7.25, 7.25]}]}
PROD = {"version": 2, "kind": "plot", "title": "Productivity vs Wages Over Decades", "summary": "Two lines.",
        "chart": "line", "source": "Model's knowledge", "categories": ["1960s", "1980s", "2000s", "2020s"],
        "series": [{"name": "Productivity", "values": [1.5, 2, 3, 4]}, {"name": "Wages", "values": [2.5, 2.6, 2.8, 3]}]}
GDP = {"version": 2, "kind": "plot", "title": "USSR GDP per capita (1917-1990)", "summary": "A rise.", "chart": "line",
       "source": "en.wikipedia.org", "categories": ["1917", "1990"], "series": [{"name": "GDP", "values": [1488, 6871]}]}


def plan(text, spec):
    cur = {"spec": checked_proposal(spec), "message_id": "m", "visual_id": "v", "rev": 1, "selected": None}
    return planner.plan(text, "auto", cur, "local", "", None)


@pytest.mark.parametrize("text", [
    "show me 5 models in this same graph",
    "nice Arnold, so now add one more model to this same graph.",
    "add two more models to the graph",
    "put 5 models in this graph",
    "use the same graph and show 5 models",
    "now show the top 5 in this chart",
    "coloque mais dois modelos nesse mesmo gráfico",
])
def test_a_change_to_this_graph_edits_the_chart_on_screen_and_keeps_its_type(text):
    p = plan(text, SCORES)
    assert p.edit_of and p.revise is not None and p.revise[0] == "bar", p
    assert not p.web_query                           # the old title is not searched for it


def test_putting_more_data_in_the_graph_adds_it_to_the_chart_on_screen():
    # it drew a new "Productivity rates by country" chart instead
    p = plan("serch harder to put the productivity rates in the graph", WAGE)
    assert p.edit_of and p.revise is not None and p.revise[0] == "line", p


def test_updating_the_graph_by_its_subject_edits_it():
    # the reply said "Done. The graph now shows GDP per capita at 10-year intervals" and nothing changed
    p = plan("update the gdp of URSS across time since its foundation graph each 10 years.", GDP)
    assert p.edit_of and p.revise is not None and p.revise[0] == "line", p


@pytest.mark.parametrize("text", [
    "what does this graph show?",
    "how many models are in this graph?",
    "the graph data is incorrect",                  # drew a new chart titled "Incorrect Graph Data"
])
def test_talking_about_the_graph_on_screen_draws_nothing_new(text):
    p = plan(text, SCORES)
    assert p.action == "none" and not p.explicit and not p.edit_of, p
    assert "On screen now" in p.note


def test_a_new_subject_is_still_a_new_chart():
    p = plan("show me a graph of the population of Brazil", SCORES)
    assert p.action == "pass" and p.explicit and not p.edit_of


def test_a_new_chart_that_asks_for_new_sources_is_not_the_old_chart_searched_again():
    # the query became the old title and the chart kept the three old models
    p = plan("now a bar chart with the models and its scores, get the info from the newest source availible to "
             "you, and chose a nice fitting benchmark for coding.", OLD)
    assert not p.edit_of and p.web_query != OLD["title"], p


@pytest.mark.parametrize("text", [
    "gatherer information from the web to improve the visual",
    "redraw me the graph with the web data",         # was answered from the model's memory
])
def test_improving_the_visual_with_the_web_searches_its_subject(text):
    assert plan(text, PROD).web_query == PROD["title"]


RULE = ("always when i tell you to do something in the same graph, do not draw a diferent graph type or put diferent "
        "information in it, only add information in the existing graph.\nCan you remember it to me? that's kind of "
        "important.")


@pytest.mark.parametrize("spec", [SCORES, None])
@pytest.mark.parametrize("text", [RULE, "from now on, never draw a pie chart"])
def test_a_standing_rule_about_visuals_draws_nothing(text, spec):
    # the owner's rule drew a bar chart
    cur = {"spec": checked_proposal(spec), "message_id": "m", "visual_id": "v", "rev": 1, "selected": None} \
        if spec else None
    p = planner.plan(text, "auto", cur, "local", "", None)
    assert p.action == "none" and not p.explicit and not p.edit_of, p


def test_a_request_beside_a_rule_is_still_drawn():
    p = planner.plan("Always use bars. Show me the GDP of Brazil since 2000.", "auto", None, "local", "", None)
    assert p.action in ("pass", "show") and p.explicit


# -- continents (V5) -------------------------------------------------------------------------------------------
def shown(text):
    p = planner.plan(text, "auto", None, "local", "", None)
    assert p.action == "show" and p.spec["kind"] in ("globe", "map"), p
    return p.spec, {c["id"] for c in p.spec.get("countries", [])}


def test_a_3d_globe_with_asia_highlighted_shows_asia():
    # drew "Where Australia is": continents had no countries, and "3d" sent the request to the model
    spec, ids = shown("draw me a 3d globe with asia highlighted.")
    assert spec["kind"] == "globe" and spec["title"] == "Asia"
    assert {"156", "356", "392", "360", "682"} <= ids and "036" not in ids and "643" not in ids
    assert "markers" not in spec                     # a continent is not a list of capitals


@pytest.mark.parametrize("text, title, inside, outside", [
    ("show me asia on a globe", "Asia", {"156", "764"}, {"036"}),
    ("mostre a África no globo", "África", {"566", "818", "710"}, {"682"}),
    ("where is south america?", "South America", {"076", "032", "152"}, {"484", "840"}),
    ("highlight europe on the map", "Europe", {"250", "276", "643", "826"}, {"792"}),
])
def test_a_continent_on_a_globe_or_map_highlights_its_countries(text, title, inside, outside):
    spec, ids = shown(text)
    assert spec["title"] == title and inside <= ids and not (outside & ids)


def test_a_country_in_a_continent_is_still_the_country():
    spec, ids = shown("where is Hungary in Europe?")
    assert ids == {"348"}


def test_every_country_belongs_to_one_continent():
    from arnold.visual import fit
    from arnold.visual.spec import countries
    remote = {"086", "260", "334", "654"}            # specks far from any continent: never highlighted
    continents = ("africa", "asia", "europe", "north america", "south america", "oceania", "antarctica")
    for cid in countries():
        homes = [c for c in continents if cid in fit.CONTINENTS[c]]
        assert len(homes) == (0 if cid in remote else 1), (cid, homes)


def test_show_me_the_globe_is_a_globe_not_the_gallery():
    spec, ids = shown("show me the 3d globe")
    assert spec["kind"] == "globe"


@pytest.mark.parametrize("text", ["mostre a África no globo", "mostre o Brasil no mapa", "onde fica a Hungria?",
                                  "mostre a Ásia", "coloque mais dois modelos nesse mesmo gráfico",
                                  "qual é a capital da Hungria?"])
def test_short_portuguese_messages_are_portuguese(text):
    # visuals were titled in English ("Where Brazil is") and the voice may pick the wrong language
    from arnold.voice.segmenter import looks_portuguese
    assert looks_portuguese(text)


@pytest.mark.parametrize("text", ["show me Brazil on a map", "where is Hungary?", "do it now", "no, I don't",
                                  "Hello Arnold", "draw me a 3d globe with asia highlighted.", "Ok", "a da Vinci painting",
                                  "show me the mapa mundi"])
def test_short_english_messages_stay_english(text):
    from arnold.voice.segmenter import looks_portuguese
    assert not looks_portuguese(text)
