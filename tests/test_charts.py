"""The catalogue of chart types (``visual.charts``), what a model may write for them, and which one the data asks for."""
import hashlib
import json
import sys
from pathlib import Path

import pytest

from arnold.visual import best, catalog, charts, choose, ensemble, fit, geo, intent, normalize, planner
from arnold.visual.spec import VisualError, checked_proposal, countries, item_ids, items

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures" / "visual"
ALL = sorted(charts.CHARTS)


def fixture(name: str) -> dict:
    return json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))


def table(cats, chart="bar", title="Title", unit="", **series) -> dict:
    out = {"version": 2, "kind": "plot", "chart": chart, "title": title, "summary": "Summary.", "source": "Test", "categories": cats,
           "series": [{"name": k.replace("_", " "), "values": v} for k, v in series.items()]}
    return {**out, "unit": unit} if unit else out


def picked(spec: dict, question: str = "") -> str:
    return best.pick(checked_proposal(spec), question)["chart"]


YEARS = [str(y) for y in range(2010, 2020)]


# -- the catalogue ------------------------------------------------------------------------------------------------------
def test_the_page_was_built_from_this_catalogue():
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import build_visual_stage as build
    finally:
        sys.path.pop(0)
    manifest = json.loads((ROOT / "src/arnold/visual/assets/manifest.json").read_text(encoding="utf-8"))
    assert manifest["charts_sha256"] == hashlib.sha256(build.charts_js().encode("utf-8")).hexdigest(), "charts.py changed: run scripts/build_visual_stage.py"


@pytest.mark.parametrize("chart", ALL)
def test_every_type_is_whole(chart):
    """A name in both languages, a place in the model's catalogue, a drawing in the page, a picture to test it with,
    a sketch for its card, and an example the checks accept."""
    from arnold.ui import visual_sketch

    entry = charts.CHARTS[chart]
    assert entry["name"].count("~") == 1 and entry["use"] and entry["shape"] in charts.NEEDS
    assert catalog.CATALOG[chart]["kind"] == "plot" and catalog.compose_prompt(chart)
    assert visual_sketch.name({"kind": "plot", "chart": chart}, "en") == entry["name"].split("~")[0]
    spec = checked_proposal(fixture(f"plot_{chart}"))
    told = items(spec)
    assert told and len({i for i, _, _ in told}) == len(told) and all(name and detail for _, name, detail in told)


def test_the_page_draws_every_type():
    web = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "src/arnold/visual/web").glob("forms*.js"))
    by_the_library = {"bar_percent", "spline", "step"}                       # (bars and lines of the charts already there)
    assert [c for c in ALL if f'"{c}"' not in web and c not in by_the_library] == []


def test_every_example_the_model_sees_is_accepted_and_never_passes_as_an_answer():
    for chart in ALL:
        text = catalog.example_for(chart)
        if not text:
            continue
        obj = json.loads(text)
        spec = normalize.normalize(chart, obj)
        if charts.CHARTS[chart]["shape"] not in ("table", "items"):
            checked_proposal(spec)
        assert catalog.copies_example(spec, "something else"), chart


def test_names_are_understood_in_both_languages_and_ordinary_words_are_not_names():
    for text, chart in (("show it as a waffle chart", "waffle"), ("a violin plot of this", "violin"), ("um diagrama de venn de sapos e peixes", "venn"),
                        ("draw a gantt chart", "gantt"), ("population pyramid of Japan", "population_pyramid"), ("gráfico de inclinação", "slope"),
                        ("a candlestick chart of the week", "candlestick"), ("chord diagram of trade", "chord")):
        assert fit.named_type(text) == chart, text
    for text in ("how do I make waffles", "make it orange", "the great pyramid of Giza", "who plays the violin", "I need a word", "a stream near my house",
                 "what is a step function", "the range of a lion", "jitter in my network"):
        assert fit.named_type(text) not in charts.CHARTS, text


# -- what is refused --------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name, change", [
    ("slope", lambda s: s["series"].append({"name": "2030", "values": [1, 2, 3, 4, 5]})),
    ("candlestick", lambda s: s["series"][1]["values"].__setitem__(0, 1)),
    ("range", lambda s: s["series"][0]["values"].__setitem__(0, 99)),
    ("matrix_dots", lambda s: s["matrix"]["values"][0].__setitem__(0, 2)),
    ("euler", lambda s: s["overlaps"][0].__setitem__("size", 70)),
    ("venn", lambda s: s["overlaps"].append({"of": [1, 0], "items": ["Again"]})),
    ("gantt", lambda s: s["tasks"][0].__setitem__("end", "2026-01-01")),
    ("bullet", lambda s: s["measures"][0].__setitem__("ranges", [200, 100])),
    ("bar_percent", lambda s: s["series"][0]["values"].__setitem__(0, -5)),
    ("icon_array", lambda s: s["items"][0].__setitem__("value", 90)),
    ("violin", lambda s: s["samples"][0].__setitem__("values", [4, 4, 4])),
    ("chord", lambda s: s["links"].append({"source": "Lisbon", "target": "Lisbon", "value": 3})),
    ("gauge_bands", lambda s: s["bands"][0].__setitem__("to", 150)),
])
def test_a_chart_that_would_mislead_is_refused(name, change):
    spec = fixture(f"plot_{name}")
    checked_proposal(json.loads(json.dumps(spec)))
    change(spec)
    with pytest.raises(VisualError):
        checked_proposal(spec)


# -- what a model writes ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("chart, obj, look", [
    ("violin", {"groups": [{"name": "A", "values": [1, 2, 3, "4"]}, {"name": "B", "values": [2, 3, 9]}]}, lambda s: s["samples"][0]["values"] == [1, 2, 3, 4]),
    ("bullet", {"items": [{"name": "Books", "actual": "270", "goal": 250}]}, lambda s: s["measures"] == [{"label": "Books", "value": 270, "target": 250}]),
    ("gantt", {"tasks": [{"name": "Dig", "start": "2026-03-01", "end": "2026-03-05"}, {"name": "Build", "start": "2026-03-05", "end": "2026-04-01"}]}, lambda s: len(s["tasks"]) == 2),
    ("matrix_dots", {"columns": ["Rope", "Lamp"], "rows": [{"label": "Small", "values": ["yes", "no"]}, {"label": "Large", "values": [True, True]}]}, lambda s: s["matrix"]["values"] == [[1, 0], [1, 1]]),
    ("tile_map", {"items": [{"label": "São Paulo", "value": 46}, {"label": "Bahia", "value": 14}, {"label": "RJ", "value": 16}]}, lambda s: {t["label"] for t in s["tiles"]} == {"SP", "BA", "RJ"}),
    ("slope", {"categories": ["2015", "2025"], "series": [{"name": n, "values": [i, 2 * i]} for i, n in enumerate(("Tea", "Milk", "Rum"), 1)]},
     lambda s: s["categories"] == ["Tea", "Milk", "Rum"] and [x["name"] for x in s["series"]] == ["2015", "2025"]),
    ("candlestick", {"categories": ["Mon", "Tue"], "series": [{"name": "Close", "values": [5, 6]}, {"name": "Open", "values": [4, 5]}, {"name": "Low", "values": [3, 4]}, {"name": "High", "values": [7, 8]}]},
     lambda s: [x["name"] for x in s["series"]] == ["Open", "High", "Low", "Close"]),
    ("gauge", {"label": "Air", "value": 64, "min": 0, "max": 200, "bands": [{"to": 50, "label": "Good"}, {"to": 100, "label": "Fair"}, {"to": 300, "label": "Poor"}]}, lambda s: s["bands"][-1] == {"to": 200, "label": "Poor"}),
])
def test_loose_data_becomes_a_checked_chart(chart, obj, look):
    spec = normalize.normalize(chart, {"title": "A title", "summary": "A summary.", **obj}, source="Test")
    assert look(checked_proposal(spec)), spec


# -- the form the data asks for -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("question, spec, chart", [
    ("average global temperature across the decades", table([str(1900 + 10 * i) for i in range(13)], "bar", unit="°C", Temperature=[13.7, 13.7, 13.8, 13.9, 14, 13.9, 13.9, 14, 14.2, 14.4, 14.6, 14.8, 15.1]), "line"),
    ("how did the interest rate change?", table(YEARS, "bar", Rate=[1, 1, 1, 2, 2, 2, 2, 5, 5, 5]), "step"),
    ("population in 1990 and 2020", table(["Peru", "Chile", "Cuba", "Haiti"], "bar_grouped", **{"1990": [22, 13, 11, 7], "2020": [33, 19, 11, 11]}), "slope"),
    ("como mudou a população de 1990 a 2020?", table(["Peru", "Chile", "Cuba", "Haiti"], "bar_grouped", **{"1990": [22, 13, 11, 7], "2020": [33, 19, 11, 11]}), "slope"),
    ("how heavy are they?", table(["Ant", "Dog", "Whale"], Weight=[0.001, 30, 100000]), "proportional"),
    ("the most visited", table([f"Town {chr(65 + i)}" for i in range(20)], Visits=[20 - i % 7 for i in range(20)]), "lollipop"),
    ("sales against the target", table(["North", "South", "East"], "bar_grouped", Actual=[5, 6, 7], Target=[6, 6, 6]), "bullet"),
    ("where does each one get its power", table(["Peru", "Chile", "Cuba"], "bar_grouped", Coal=[10, 20, 60], Gas=[20, 40, 10], Water=[70, 40, 30]), "bar_percent"),
    ("lows and highs each month", table(["Jan", "Feb", "Mar", "Apr"], "line", Minimum=[1, 2, 3, 4], Maximum=[11, 12, 13, 14]), "range"),
    ("seven shops", table(YEARS, "line", **{f"Shop {c}": [j + i * (j % 3) for i in range(10)] for j, c in enumerate("ABCDEFG")}), "small_multiples"),
    ("three fruits", table(["Fig", "Pear", "Plum"], Sold=[3, 5, 4]), "bar"),
    ("temperature over the day", table(["0h", "4h", "8h", "12h", "16h", "20h"], Garden=[9, 8, 11, 19, 21, 14]), "line"),
])
def test_the_data_and_the_question_pick_the_form(question, spec, chart):
    out = best.pick(checked_proposal(spec), question)
    assert out["chart"] == chart, best.rank(spec, question)[:4]
    checked_proposal(out)
    assert ("why" in out) == (chart != spec["chart"])


def test_the_reason_is_told_in_the_visuals_language():
    spec = table(YEARS, "bar", "Taxa de juros: evolução", Taxa=[1, 1, 1, 2, 2, 2, 2, 5, 5, 5])
    assert "muda de uma vez" in best.pick(checked_proposal(spec), "juros")["why"]


def test_what_carries_a_meaning_of_its_own_is_never_swapped():
    for name in ("plot_population_pyramid", "plot_bar_diverging", "plot_stripes", "plot_stream", "plot_pyramid", "plot_word_cloud", "plot_quadrant", "plot_funnel", "plot_radar", "plot_gantt", "plot_venn"):
        spec = checked_proposal(fixture(name))
        assert best.pick(spec, "show me") == spec, name


def test_the_eye_catching_forms_are_never_picked_alone():
    for name in ALL:
        spec = checked_proposal(fixture(f"plot_{name}"))
        assert not {x.chart for x in best.rank(spec, "")} & set(best.PLAYFUL), name


def test_no_number_changes_when_the_form_does():
    spec = checked_proposal(fixture("plot_slope"))
    flat = sorted(v for s in spec["series"] for v in s["values"])
    for x in best.rank(spec, ""):
        out = best.possible(spec, x.chart)
        assert sorted(v for s in out.get("series", []) for v in s["values"]) == flat, x.chart


def test_hours_dates_and_bands_have_an_order():
    assert best.follow(["0h", "6h", "12h"]) and best.follow(["08:00", "08:30", "09:15"]) and best.follow(["28 Mar", "2 Apr", "9 Apr"]) and best.follow(["dez 2024", "jan 2025", "fev 2025"])
    assert not best.follow(["12h", "6h", "0h"]) and not best.follow(["Horse", "Hen", "Fish"])
    ages = table(["0-9", "10-19", "20-29", "30-39", "80+"], "bar_horizontal", People=[5, 9, 7, 8, 2])
    assert best.tidy(json.loads(json.dumps(ages)))["categories"] == ages["categories"]


# -- places --------------------------------------------------------------------------------------------------------------------
def test_places_that_crowd_become_heat_and_countries_become_blocks_when_asked():
    many, tiles = fixture("map_heat"), fixture("map_tiles")
    many.pop("style"), tiles.pop("style")
    assert best.pick(many, "earthquakes")["style"] == "heat"
    assert "style" not in best.pick(tiles, "population by country")
    assert best.pick(tiles, "population as a tile map of Europe")["style"] == "tiles"
    assert "style" not in best.pick(tiles, "heat map of the world population")          # values by country: shaded countries say it better
    assert fit.named_type("a heat map of the world") == "map" and fit.named_type("a heat map of the week") == "heatmap"
    for spec in (dict(tiles, style="heat"), dict(many, style="tiles")):
        with pytest.raises(VisualError):
            checked_proposal(spec)


def test_every_country_has_its_three_letters_once():
    assert len(set(geo.ALPHA3.values())) == len(geo.ALPHA3) >= 180
    assert set(geo.ALPHA3) <= set(countries()) | {"020", "028", "048", "052", "132", "174", "212", "214", "308", "438", "462", "470", "480", "492", "674", "702"}
    assert all(geo.ALPHA3[i] == code for code, i in geo.CODES.items() if len(code) == 3 and i in geo.ALPHA3)


# -- in the conversation -------------------------------------------------------------------------------------------------------
def test_a_chart_asked_for_by_its_own_name_is_drawn():
    for text, chart in (("Show a population pyramid of Japan", "population_pyramid"), ("Draw a Venn diagram of frogs and fish", "venn"), ("a violin plot of reaction times by age", "violin"),
                        ("Make a Gantt chart for renovating a kitchen", "gantt"), ("um gráfico de velas da última semana", "candlestick")):
        plan = planner.plan(text, "auto")
        assert plan.action == "pass" and plan.explicit and [t for t, _ in plan.panels] == [chart], (text, plan)


def test_a_chart_on_screen_turns_into_another_one():
    spec = checked_proposal(fixture("plot_donut"))
    for text, chart in (("as a waffle chart", "waffle"), ("make it a treemap", "treemap"), ("show it as a lollipop chart", "lollipop")):
        plan = planner._edit(text, intent.read(text), {"spec": spec}, False)
        assert plan and plan.action == "edit" and plan.spec["chart"] == chart, text
    assert planner._edit("make it orange", intent.read("make it orange"), {"spec": spec}, False) is None


def test_companions_of_the_new_forms_are_whole():
    seen = 0
    for name in ALL:
        spec = checked_proposal(fixture(f"plot_{name}"))
        for lang in ("en", "pt"):
            for view in ensemble.companions(spec, lang):
                checked_proposal(json.loads(json.dumps(view)))
                assert item_ids(view)
                seen += 1
    assert seen >= 60
    warm = table([str(y) for y in range(1990, 2010)], "line", "Temperature", "°C", Mean=[14 + i / 20 for i in range(20)])
    assert ensemble.companions(checked_proposal(warm))[0]["chart"] == "stripes"


def test_refining_never_loses_a_new_form():
    for name in ALL:
        spec = checked_proposal(fixture(f"plot_{name}"))
        assert choose.refine_plot(json.loads(json.dumps(spec)), keep=True)["chart"] == name
