"""The visual page's own reading and reckoning, run in the real page (offscreen): formulas as in Python, dates, the
equation solver, the code behind a visual, the other forms of a chart, the panels and controls of a lab."""
from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from arnold.visual import labs
from arnold.visual.spec import checked_proposal
from helpers import pump, wait_until
from test_visual_host import js, show

pytestmark = pytest.mark.webengine
FIX = Path(__file__).parent / "fixtures"
NAMES = sorted(p.stem for p in (FIX / "visual").glob("*.json"))


def fixture(name: str) -> dict:
    return json.loads((FIX / "visual" / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def page(qapp):
    """One page for the whole file: what is tested here does not depend on what was shown before."""
    from PySide6.QtWidgets import QWidget

    from arnold.ui.visual_host import VisualHost, available

    if not available():
        pytest.skip("Qt WebEngine or the built stage page is not available")
    parent = QWidget()
    parent.resize(1100, 700)
    parent.show()
    host = VisualHost(parent)
    log = {"rendered": [], "failed": [], "selected": [], "changed": []}
    host.rendered.connect(lambda r: log["rendered"].append(r))
    host.failed.connect(lambda r, m: log["failed"].append((r, m)))
    show(qapp, host, log, fixture("graph"))
    js(qapp, host, "window.__errors = []; window.addEventListener('error', function (e) { window.__errors.push(String(e.message)); }); true")
    yield host, log
    host.shutdown()
    parent.close()
    parent.deleteLater()
    pump(qapp, 0.2)


def ask(qapp, page, code: str):
    """The value of a JavaScript expression, as Python data."""
    return json.loads(js(qapp, page[0], f"JSON.stringify((function () {{ return {code}; }})())", 20))


def test_the_page_reads_every_formula_as_python_does(qapp, page):
    cases = json.loads((FIX / "expr_cases.json").read_text(encoding="utf-8"))
    got = ask(qapp, page, "(%s).map(function (c) { var f = AV.expr.compile(c.text, c.names), v = f.apply(null, c.values);"
                          " return [v !== v ? 'nan' : v === Infinity ? 'inf' : v === -Infinity ? '-inf' : v, AV.expr.tex(c.text, c.names), AV.expr.python(c.text, c.names)]; })"
              % json.dumps(cases["values"]))
    for case, (value, tex, python) in zip(cases["values"], got, strict=True):
        assert (value == case["result"] if isinstance(case["result"], str) else value == pytest.approx(case["result"], rel=1e-12, abs=1e-12)), case["text"]
        assert (tex, python) == (case["tex"], case["python"]), case["text"]
    refused = ask(qapp, page, "(%s).map(function (t) { try { AV.expr.compile(t, ['x']); return false; } catch (e) { return true; } })" % json.dumps(cases["refused"]))
    assert all(refused)


@pytest.mark.parametrize("said,at", [
    ("1969", 1969), ("July 1969", 1969.5), ("20 July 1969", 1969.55), ("20 de julho de 1969", 1969.55), ("44 BC", -43), ("500 a.C.", -499),
    ("c. 1450", 1450), ("1960s", 1965), ("19th century", 1850), ("século XIX", 1850), ("66 million years ago", -66e6), ("há 66 milhões de anos", -66e6)])
def test_dates_as_people_write_them(qapp, page, said, at):
    got = ask(qapp, page, f"AV.readDate({json.dumps(said)})")
    value = got["at"] if isinstance(got, dict) and "at" in got else next(v for v in got.values() if isinstance(v, (int, float)))
    assert abs(value - at) <= max(51, abs(at) * 0.002) if abs(at) > 1e5 or "entury" in said or "século" in said or said.endswith("s") else abs(value - at) < 1.01


@pytest.mark.parametrize("said", ["Setup", "Decision", "Marco Polo"])
def test_what_is_no_date(qapp, page, said):
    assert ask(qapp, page, f"AV.readDate({json.dumps(said)})") is None


def test_the_solver_agrees_with_exact_solutions(qapp, page):
    got = ask(qapp, page, """(function () {
        var n = 400, out = [];
        [[function (t, y, o) { o[0] = -0.7 * y[0]; }, [3], 10, function (t) { return 3 * Math.exp(-0.7 * t); }],
         [function (t, y, o) { o[0] = y[1]; o[1] = -y[0]; }, [1, 0], 20 * Math.PI, function (t) { return Math.cos(t); }],
         [function (t, y, o) { o[0] = 0.5 * y[0] * (1 - y[0] / 100); }, [2], 40, function (t) { return 100 / (1 + 49 * Math.exp(-0.5 * t)); }],
         [function (t, y, o) { o[0] = -1000 * (y[0] - Math.cos(t)) - Math.sin(t); }, [1], 6, function (t) { return Math.cos(t); }]].forEach(function (c) {
          var s = AV.solveOde(c[0], c[1], c[2], n), worst = 0;
          for (var k = 0; k <= n; k++) worst = Math.max(worst, Math.abs(s.y[0][k] - c[3](k * c[2] / n)));
          out.push(worst);
        });
        return out; })()""")
    assert max(got) < 1e-3
    end = ask(qapp, page, "AV.solveOde(function (t, y, o) { o[0] = y[0] * y[0]; }, [1], 2, 400).end")
    assert end < 1.05                                                    # it blows up at t = 1: the curve stops there, nothing is made up


# a board's views each have their own; these list only their data and the engine's own source
NO_LISTING = {"board", "dynamics", "dynamics_one", "dynamics_units", "lesson", "orbit", "scene_atom", "scene_solar", *(n for n in NAMES if n.startswith(("space_", "system_")))}


@pytest.mark.parametrize("name", [n for n in NAMES if n not in NO_LISTING])
def test_every_visual_can_show_its_code(qapp, page, name):
    tabs = ask(qapp, page, f"AV.codegen({json.dumps(fixture(name))})")
    assert tabs, name
    for tab in tabs:
        text = "\n".join(tab["lines"])
        assert tab["name"] and text.strip() and "undefined" not in text and "[object" not in text and "NaN" not in text, (name, tab)
        if tab["lang"] == "python":
            ast.parse(text)                                              # it is Python, whatever the title or labels hold


def test_labels_cannot_break_out_of_the_code(qapp, page):
    spec = fixture("plot_bar")
    spec["title"] = 'He said "hi"\\ \'\'\' and # more'
    spec["categories"][0] = "a'b\"c\\"
    python = ["\n".join(tab["lines"]) for tab in ask(qapp, page, f"AV.codegen({json.dumps(spec)})") if tab["lang"] == "python"]
    assert python
    for text in python:
        written = [n.value for n in ast.walk(ast.parse(text)) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
        assert spec["title"] in written and spec["categories"][0] in written                                   # as text, whole and unchanged


def test_a_chart_offers_only_the_forms_its_data_suits(qapp, page):
    forms = {n: ask(qapp, page, f"AV.chartForms({json.dumps(fixture(n))})") for n in NAMES if n.startswith("plot_")}
    assert {"line", "bar_grouped", "area_stacked"} <= set(forms["plot_line"]) and "donut" not in forms["plot_line"]       # two series are no whole
    assert "line" in forms["plot_bar"] and "line" not in forms["plot_donut"] and "line" not in forms["plot_dumbbell"]     # quarters are in order, parts are not
    assert forms["plot_combo"] == ["combo", "table"]                                                                      # two units: never on one axis
    for name, offered in forms.items():
        assert offered[0] == fixture(name)["chart"] and offered[-1] == "table" and len(set(offered)) == len(offered), name


@pytest.mark.parametrize("part", range(4))
def test_every_chart_turns_into_every_form_it_offers(qapp, page, part):
    """Each form is drawn, a part of it can be picked, and nothing breaks on the way there and back."""
    host, log = page
    names = [n for n in NAMES if n.startswith("plot_") and n != "plot_race"][part::4]
    for name in names:
        show(qapp, host, log, fixture(name))
        assert wait_until(qapp, lambda: ask(qapp, page, "!!AV.activePanel() && !!AV.activePanel().inst && !!AV.activePanel().inst.turn"), 5), name
        for form in ask(qapp, page, "AV.activePanel().inst.forms")[1:]:
            ask(qapp, page, f"(AV.activePanel().inst.turn({json.dumps(form)}), true)")
            layer = ".av-table tbody tr" if form == "table" else ".av-form [data-i], .av-form .in"
            drawn = ask(qapp, page, f"(AV.shapes[{json.dumps(form)}] || {json.dumps(form)} === 'table') ? 1 : 0")
            if drawn:
                assert wait_until(qapp, lambda: ask(qapp, page, f"document.querySelectorAll('{layer}').length") > 0, 5), (name, form)
            else:
                assert wait_until(qapp, lambda: ask(qapp, page, "!document.querySelector('.av-form') && !document.querySelector('.av-table') && AV.activePanel().inst.chart.getOption().series.length") > 0, 5), (name, form)
            ask(qapp, page, "(AV.activePanel().inst.focus(AV.activePanel().inst.items[0].id), AV.activePanel().inst.resize(), true)")
        ask(qapp, page, "(AV.activePanel().inst.reset(), true)")
        assert ask(qapp, page, "window.__errors") == [], name


@pytest.mark.parametrize("branches", [6, 11, 16])
def test_a_mind_map_never_lays_one_box_over_another(qapp, page, branches):
    """0.59's first gallery had eleven branches, and five of its boxes overlapped: the ring kept its size."""
    host, log = page
    names = ["Diagrams", "Globe and maps", "Calendars and timelines", "3D scenes", "Tables and figures", "Live labs"]
    nodes = [{"id": f"n{i}", "label": f"{names[i % 6]} {i}", "detail": "A branch."} for i in range(branches)]
    show(qapp, host, log, checked_proposal({
        "version": 2, "kind": "graph", "layout": "radial", "title": "Branches", "summary": "One idea and its parts.",
        "nodes": [{"id": "root", "label": "The idea", "detail": "The middle."}] + nodes,
        "edges": [{"source": "root", "target": n["id"]} for n in nodes]}))
    boxes = ask(qapp, page, """document.querySelector('.av-body .av-fill')._cyreg.cy.nodes().map(function (n) {
        var b = n.boundingBox({includeLabels: false, includeOverlays: false}); return [n.id(), b.x1, b.y1, b.x2, b.y2]; })""")
    assert len(boxes) == branches + 1
    over = [(a[0], b[0]) for i, a in enumerate(boxes) for b in boxes[i + 1:]
            if a[1] < b[3] and b[1] < a[3] and a[2] < b[4] and b[2] < a[4]]
    assert not over, over


def test_a_lab_answers_its_controls_and_reports_its_settings(qapp, page):
    host, log = page
    show(qapp, host, log, labs.spec_for("double_pendulum"))
    assert wait_until(qapp, lambda: ask(qapp, page, "!!AV.activePanel() && !!AV.activePanel().inst"), 5)
    before = ask(qapp, page, "AV.activePanel().inst.snapshot()")
    assert before["lab"] == "double_pendulum" and before["values"]["damping"] == 0
    assert ask(qapp, page, "document.querySelectorAll('.av-panel input[type=range]').length") >= 3
    moved = ask(qapp, page, """(function () {
        var s = Array.prototype.find.call(document.querySelectorAll('.av-panel input[type=range]'), function (x) { return parseFloat(x.max) === 180; });
        s.value = 30; s.dispatchEvent(new Event('input', {bubbles: true})); s.dispatchEvent(new Event('change', {bubbles: true}));
        return AV.activePanel().inst.snapshot().values; })()""")
    assert 30 in moved.values() and set(moved) == set(before["values"])


@pytest.mark.parametrize("name", ["lab", "dynamics", "math", "lesson", "logic", "sheet", "calendar", "motion", "timeline_lanes", "space_knot", "system_thought"])
def test_the_side_panel_explains_and_shows_the_code(qapp, page, name):
    host, log = page
    show(qapp, host, log, labs.spec_for("epicycles") if name == "lab" else fixture(name))
    for button, least in (("av-b-about", 40), ("av-b-code", 40)):
        js(qapp, host, f"document.getElementById('{button}').click(); true")
        assert wait_until(qapp, lambda: js(qapp, host, "document.getElementById('av-side').innerText.length") > least, 5), (name, button)
        js(qapp, host, f"document.getElementById('{button}').click(); true")
    assert js(qapp, host, "document.querySelectorAll('#av-side script, #av-side iframe, #av-side a[href]').length") == 0
    assert ask(qapp, page, "window.__errors") == []


def test_reduced_motion_is_respected(qapp, page):
    host, log = page
    host.set_reduced_motion(True)
    show(qapp, host, log, fixture("motion"))
    assert wait_until(qapp, lambda: js(qapp, host, "AV.quiet()") is True, 5)
    host.set_reduced_motion(False)
    assert wait_until(qapp, lambda: js(qapp, host, "AV.quiet()") is False, 5)


def test_a_set_named_after_a_view_says_the_name_once(qapp, page):
    """A set takes the title of its first view: the page showed both, one right above the other."""
    from arnold.visual import sets

    host, log = page
    first, second = fixture("system_plain"), fixture("system_thought")
    show(qapp, host, log, sets.combine([first, second]))
    heads = ("[].slice.call(document.querySelectorAll('.av-scene.on .av-panel-head')).map(function (h) {"
             " return getComputedStyle(h).display !== 'none'; })")
    ask(qapp, page, "document.querySelector('.av-scene.on').classList.contains('av-story') ? document.getElementById('av-mode').click() : 1")
    assert wait_until(qapp, lambda: ask(qapp, page, heads) == [False, True], 5), ask(qapp, page, heads)
    show(qapp, host, log, {**sets.combine([first, second]), "title": "Two ways to look at it"})
    ask(qapp, page, "document.querySelector('.av-scene.on').classList.contains('av-story') ? document.getElementById('av-mode').click() : 1")
    assert wait_until(qapp, lambda: ask(qapp, page, heads) == [True, True], 5), ask(qapp, page, heads)


def test_what_sends_a_link_back_stands_on_the_side_where_it_leaves(qapp, page):
    """The way back runs below the parts: from a part with a brother under it, it would run behind that brother."""
    parts = [{"id": i, "label": i} for i in ("air", "evap", "comp", "cond", "valve", "house")]
    links = [{"from": a, "to": b} for a, b in (("air", "evap"), ("evap", "comp"), ("comp", "cond"), ("cond", "valve"), ("cond", "house"))]
    back = {"from": "valve", "to": "evap", "kind": "back"}
    for order in (links + [back], [back] + links):
        for listed in (parts, [parts[i] for i in (0, 1, 2, 3, 5, 4)]):
            plan = ask(qapp, page, f"AV.systemLayout({json.dumps({'parts': listed, 'links': order})})")
            spot = {p["id"]: xy for p, xy in zip(listed, plan["pos"])}
            assert spot["valve"][0] == spot["house"][0] and spot["valve"][1] > spot["house"][1]


# -- scenes of formulas and systems of parts -------------------------------------------------------------------------------
def test_a_system_lays_out_its_parts_without_overlaps(qapp, page):
    for name in ("system_arnold", "system_plain", "system_thought"):
        spec = fixture(name)
        plan = ask(qapp, page, f"AV.systemLayout({json.dumps(spec)})")
        spots = [tuple(p) for p in plan["pos"]]
        assert len(spots) == len(spec["parts"]) and all(abs(a[1] - b[1]) > 0.9 for i, a in enumerate(spots) for b in spots[:i] if a[0] == b[0]), name
        rank = {p["id"]: r for p, r in zip(spec["parts"], plan["rank"])}
        assert all(rank[a["from"]] < rank[a["to"]] for a in spec["links"] if a.get("kind") != "back"), name
        for g in plan["groups"]:                                          # a frame holds its own parts and nobody else's
            for p, (x, y) in zip(spec["parts"], spots):
                inside = g["lo"] <= x <= g["hi"] and g["y0"] < y < g["y1"]
                assert inside == (p.get("group") == g["id"]), (name, g["id"], p["id"])


def test_no_link_runs_behind_another_part(qapp, page):
    """The densest diagrams there are: every link finds a free way, and no word stands on a part or on another word."""
    from arnold.record import entries

    host, log = page
    kept = entries.by_id()
    dense = [v for i in ("chapter.record", "chapter.mirror", "decision.two-speeds", "version.0.65", "part.voice", "part.chat")
             for v in kept[i].visuals if v["kind"] == "system"]
    assert len(dense) >= 6
    said = 0
    for spec in (*dense, fixture("system_arnold"), fixture("system_thought")):
        show(qapp, host, log, spec)
        g = ask(qapp, page, "AV.activePanel().inst.geometry()")
        cards = [(c["x"], c["y"], c["x"] + c["w"], c["y"] + c["h"]) for c in g["cards"]]
        for link in g["links"]:
            pts = list(zip(link["points"][::2], link["points"][1::2]))
            for i, (x0, y0, x1, y1) in enumerate(cards):
                assert i in (link["a"], link["b"]) or not any(x0 < x < x1 and y0 < y < y1 for x, y in pts), (spec["title"], link["a"], link["b"], i)
        words = [link["word"] for link in g["links"] if link["word"]]
        meet = lambda p, q: p[0] < q[2] and p[2] > q[0] and p[1] < q[3] and p[3] > q[1]        # noqa: E731
        assert not [1 for i, p in enumerate(words) for q in (*words[:i], *cards) if meet(p, q)], spec["title"]
        said += len(words)
    assert said >= 25                                                                   # a very small diagram leaves them out


def test_a_way_round_leaves_and_arrives_straight(qapp, page):
    """Three in a row and one link past the middle one: it takes the lane, and its last piece runs straight into the side."""
    cards = [{"a": 100, "b": 100}, {"a": 260, "b": 100}, {"a": 420, "b": 100}]
    size = {"ha": 50, "hb": 40, "ma": 18, "mb": 18, "room": [0, 0, 520, 220], "titles": []}
    way = ask(qapp, page, f"AV.lanes({json.dumps(cards)}, {json.dumps(size)}).way(2, 0, true)")
    assert way[0][1] == way[-1][1] and way[0][1] in (60, 140) and way[1][0] == way[0][0] and way[-2][0] == way[-1][0]
    assert all(a[0] == b[0] or a[1] == b[1] for a, b in zip(way, way[1:])) and abs(way[1][1] - 100) >= 58
    shut = {**size, "room": [40, 55, 480, 145]}                                        # no lane fits: the caller keeps its curve
    assert ask(qapp, page, f"AV.lanes({json.dumps(cards)}, {json.dumps(shut)}).way(2, 0, true)") is None


def test_a_system_walks_through_its_steps(qapp, page):
    host, log = page
    spec = fixture("system_thought")
    show(qapp, host, log, spec)
    snap = ask(qapp, page, "AV.activePanel().inst.snapshot()")
    assert snap["values"] == {"mode": 0, "step": 1} and snap["at"] == "picture"
    assert wait_until(qapp, lambda: ask(qapp, page, "AV.activePanel().inst.snapshot().values.step") >= 2, 12)      # by itself
    ask(qapp, page, "AV.activePanel().inst.tune({params: {mode: 1, step: 5}}) || 1")
    assert wait_until(qapp, lambda: ask(qapp, page, "AV.activePanel().inst.snapshot().at") == spec["modes"][1]["steps"][4]["at"], 6)
    assert wait_until(qapp, lambda: ask(qapp, page, "AV.activePanel().inst.figure('f0')") == "560 tok", 8)
    assert ask(qapp, page, "window.__errors") == []


def test_the_light_goes_where_the_voice_is_and_waits_there(qapp, page):
    host, log = page
    spec = fixture("system_thought")
    show(qapp, host, log, fixture("stats"))
    show(qapp, host, log, spec)
    steps = [s["at"] for s in spec["modes"][0]["steps"]]
    snap = "AV.activePanel().inst.snapshot()"
    assert wait_until(qapp, lambda: ask(qapp, page, f"{snap}.at") == steps[0], 5)
    pump(qapp, 0.4)
    host.focus_item(steps[3])                                             # Arnold has just said its name
    assert wait_until(qapp, lambda: ask(qapp, page, f"{snap}.values.step") == steps.index(steps[3], 0) + 1, 3)
    pump(qapp, 4.0)
    assert ask(qapp, page, f"{snap}.at") == steps[3]                      # left alone, a step lasts about three seconds
    assert ask(qapp, page, "window.__errors") == []


@pytest.mark.parametrize("preset,answer,steps", [
    ("glasses", "found", "3 / 3"), ("twin", "fooled", "2 / 2"), ("under", "found", "2 / 2"), ("coarse", "not seen", "7 / 7"), ("dark", "found", "4 / 4"),
    ("gone", "not seen", "7 / 7"), ("easy", "fooled", "2 / 2")])
def test_the_search_lab_ends_as_its_texts_say(qapp, page, preset, answer, steps):
    host, log = page
    show(qapp, host, log, fixture("stats"))
    show(qapp, host, log, labs.spec_for("search", preset=preset, params={"step": 7}))
    assert wait_until(qapp, lambda: ask(qapp, page, "AV.activePanel().inst.figure('answer')") == answer, 8), ask(qapp, page, "AV.activePanel().inst.figure('answer')")
    assert ask(qapp, page, "AV.activePanel().inst.figure('step')") == steps
    assert ask(qapp, page, "window.__errors") == []


def test_the_outlines_for_the_graphics_card_are_whole(qapp, page):
    """What the globe and the map draw without the 2D canvas: every country in triangles that cover it exactly, once."""
    got = ask(qapp, page, """(function () {
        function of(topo) { var o = topo.objects.countries; return {fc: topojson.feature(topo, o), borders: topojson.mesh(topo, o, function (a, b) { return a !== b; }), coast: topojson.mesh(topo, o, function (a, b) { return a === b; })}; }
        var set = of(window.ARNOLD_GEO.c110), M = AV.earthMesh('test', set), slices = 0;
        while (!M.work(2) && slices < 5000) slices++;
        function sums(id) { var at = M.at[id], flat = 0, ball = 0, side = 0, d = M.land, k = Math.PI / 180;
            for (var i = at[0]; i < at[0] + at[1]; i += 3) { var p = []; for (var j = 0; j < 3; j++) p.push([d[(i + j) * 2], d[(i + j) * 2 + 1]]);
                var a = Math.abs((p[1][0] - p[0][0]) * (p[2][1] - p[0][1]) - (p[2][0] - p[0][0]) * (p[1][1] - p[0][1])) / 2; flat += a; ball += a * k * k * Math.cos((p[0][1] + p[1][1] + p[2][1]) / 3 * k);
                for (j = 0; j < 3; j++) side = Math.max(side, Math.hypot(p[j][0] - p[(j + 1) % 3][0], p[j][1] - p[(j + 1) % 3][1])); }
            return [ball, side]; }
        return {slices: slices, countries: set.fc.features.length, made: Object.keys(M.at).length, noid: set.fc.features.filter(function (f) { return f.id == null; }).length,
                areas: ['076', '643', '710', '010', '250'].map(function (id) { var f = set.fc.features.filter(function (x) { return String(x.id) === id; })[0]; return [id, d3.geoArea(f)].concat(sums(id)); }),
                lines: M.coast.length % 4 + M.borders.length % 4, many: M.coast.length > 4000}; })()""")
    assert got["made"] + got["noid"] == got["countries"] and got["slices"] > 1 and got["lines"] == 0 and got["many"]
    for ident, area, covered, side in got["areas"]:                       # Brazil, Russia over the date line, South Africa with its hole, Antarctica round the pole, France
        assert covered == pytest.approx(area, rel=0.02), ident
        assert side <= 6.001, ident


def test_a_scene_of_formulas_answers_its_sliders(qapp, page):
    host, log = page
    show(qapp, host, log, fixture("space_curve"))
    first = ask(qapp, page, "AV.activePanel().inst.snapshot().values")
    names = [p["id"] for p in fixture("space_curve")["parameters"]]
    assert all(f"p_{n}" in first for n in names)
    ask(qapp, page, f"AV.activePanel().inst.tune({{params: {{{names[0]}: 5}}}}) || 1")
    assert wait_until(qapp, lambda: ask(qapp, page, "AV.activePanel().inst.snapshot().values")[f"p_{names[0]}"] == 5, 6)
    assert ask(qapp, page, "window.__errors") == []


# -- layouts that stay readable ---------------------------------------------------------------------------------------------
def test_every_name_in_a_system_has_room(qapp, page):
    """Arnold's own architecture is the densest system there is: no name wider than its box, no group title under a part,
    nothing outside the stage."""
    from arnold.record import entries

    host, log = page
    dense = next(v for v in entries.by_id()["chapter.record"].visuals if v["kind"] == "system")
    for spec in (dense, fixture("system_thought"), fixture("system_arnold")):
        show(qapp, host, log, spec)
        g = ask(qapp, page, "AV.activePanel().inst.geometry()")
        assert all(c["wide"] <= c["w"] - 8 and c["size"] >= 9 for c in g["cards"]), spec["title"]
        for f in g["frames"]:
            middle = f["x"] + f["w"] / 2
            over = [c for c in g["cards"] if c["x"] < middle + 30 and c["x"] + c["w"] > middle - 30 and c["y"] < f["title"] + 4 and c["y"] + c["h"] > f["title"] - 9]
            assert not over, (spec["title"], over)
        tall = ask(qapp, page, "document.querySelector('.av-lab-view, .av-body').clientHeight")
        assert all(c["x"] >= 0 and c["y"] >= 0 and c["y"] + c["h"] <= tall for c in g["cards"]), spec["title"]


def test_a_long_flow_is_drawn_as_large_as_the_panel_allows(qapp, page):
    chain = {"version": 2, "kind": "graph", "title": "A long way", "summary": "For a test.", "nodes": [{"id": f"n{i}", "label": f"Step number {i}", "detail": ""} for i in range(8)],
             "edges": [{"source": f"n{i}", "target": f"n{i + 1}"} for i in range(7)]}
    plan = ask(qapp, page, f"AV.graphPlan({json.dumps(chain)}, 960, 550)")
    assert plan["dir"] == "WRAP" and plan["scale"] >= 1
    skip = dict(chain, edges=[*chain["edges"], {"source": "n0", "target": "n2", "label": "no"}])          # in rows this link would run over the step between
    assert ask(qapp, page, f"AV.graphPlan({json.dumps(skip)}, 960, 550)")["dir"] != "WRAP"


def test_a_short_table_fills_its_stage(qapp, page):
    host, log = page
    rows = [{"label": f"Row {i}", "values": ["one thing", "another"]} for i in range(12)]
    heights = []
    for n in (3, 12):
        show(qapp, host, log, {"version": 2, "kind": "compare", "title": "Two ways", "summary": "For a test.", "columns": ["This", "That"], "rows": rows[:n]})
        heights.append(ask(qapp, page, "[document.querySelector('.av-table table').offsetHeight / 3, document.querySelector('.av-table table').offsetHeight, document.querySelector('.av-table').clientHeight]"))
    assert heights[0][1] > 200 and heights[1][1] <= heights[1][2]              # larger rows for a few, and no scrolling for many


def test_events_of_one_day_never_cover_each_other(qapp, page):
    host, log = page
    days = ["2026-12-17", "2026-12-23", "2026-12-23", "2026-12-23", "2026-12-25"]
    spec = {"version": 2, "kind": "timeline", "title": "Five events", "summary": "For a test.", "events": [{"date": d, "label": f"Event {i}", "detail": "What happened then, in a few words."} for i, d in enumerate(days)]}
    clash = """(function () { var r = Array.prototype.map.call(document.querySelectorAll('.av-event'), function (e) { return e.getBoundingClientRect(); });
      return [r.length, r.some(function (a, i) { return r.some(function (b, k) { return k < i && a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1; }); })]; })()"""
    show(qapp, host, log, spec)
    pump(qapp, 0.6)
    assert ask(qapp, page, clash) == [5, False] and ask(qapp, page, "AV.activePanel().inst.snapshot().to_scale") is False
    ask(qapp, page, "document.querySelector('.av-seg button').click() || 1")                                # the reader wants the scale all the same
    pump(qapp, 0.8)
    assert ask(qapp, page, "AV.activePanel().inst.snapshot().to_scale") is True and ask(qapp, page, clash) == [5, False]
    assert ask(qapp, page, "window.__errors") == []
