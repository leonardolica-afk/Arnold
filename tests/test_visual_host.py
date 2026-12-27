"""The real visual page in Qt WebEngine (offscreen, software rendering: ``--disable-gpu``).

These run the built ``stage.html`` with the bundled renderers; nothing reaches the network (the
page's CSP and the host's request interceptor both refuse it). With the GPU disabled WebGL 2 is
unavailable, so the orbit uses its Canvas 2D fallback here.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from helpers import pump, wait_until

pytestmark = pytest.mark.webengine

FIX = Path(__file__).parent / "fixtures" / "visual"


def fixture(kind: str) -> dict:
    return json.loads((FIX / f"{kind}.json").read_text(encoding="utf-8"))


@pytest.fixture
def env(qapp):
    from PySide6.QtWidgets import QWidget

    from arnold.ui.visual_host import VisualHost, available

    if not available():
        pytest.skip("Qt WebEngine or the built stage page is not available")
    parent = QWidget()
    parent.resize(900, 600)
    parent.show()
    host = VisualHost(parent)
    log = {"rendered": [], "failed": [], "selected": [], "changed": [], "closed": 0, "snap": []}
    host.rendered.connect(lambda r: log["rendered"].append(r))
    host.failed.connect(lambda r, m: log["failed"].append((r, m)))
    host.selected.connect(lambda r, i: log["selected"].append((r, i)))
    host.changed.connect(lambda r, v: log["changed"].append((r, v)))
    host.close_requested.connect(lambda: log.__setitem__("closed", log["closed"] + 1))
    host.snapshot_ready.connect(lambda q, s: log["snap"].append((q, s)))
    yield host, log
    host.shutdown()
    parent.close()
    parent.deleteLater()
    pump(qapp, 0.2)


def js(qapp, host, code: str, timeout: float = 5.0):
    box = {}
    host.page.runJavaScript(code, 0, lambda value: box.setdefault("v", value))
    assert wait_until(qapp, lambda: "v" in box, timeout), code
    return box["v"]


def show(qapp, host, log, spec, timeout: float = 30.0) -> int:
    rev = host.present(spec)
    assert rev
    assert wait_until(qapp, lambda: rev in log["rendered"] or any(r == rev for r, _ in log["failed"]), timeout)
    assert rev in log["rendered"], log["failed"]
    return rev


def dispatch(qapp, host, detail: dict) -> None:
    js(qapp, host, "window.dispatchEvent(new CustomEvent('arnold-viz', {detail: %s})); true" % json.dumps(detail))
    pump(qapp, 0.15)


def test_each_renderer_draws_its_fixture(qapp, env):
    host, log = env
    rev = show(qapp, host, log, fixture("graph"))
    assert host.shown_revision == rev
    assert js(qapp, host, "!!document.querySelector('canvas')")                        # Cytoscape
    assert "How Arnold explains an idea" in js(qapp, host, "document.body.innerText")
    assert host.focus_item("check")                                                   # labels live on the canvas;
    pump(qapp, 0.3)                                                                   # the detail pane names it
    assert "Validation" in js(qapp, host, "document.body.innerText")
    rev = show(qapp, host, log, fixture("chart"))
    assert js(qapp, host, "document.querySelectorAll('svg').length") > 0              # ECharts, SVG renderer
    text = js(qapp, host, "document.body.innerText")
    assert "Render time by shot" in text and "Sample sequence" in text
    rev = show(qapp, host, log, fixture("orbit"))
    assert js(qapp, host, "document.querySelectorAll('input.av-orbit-range').length") == 2
    assert host.shown_revision == rev and log["failed"] == []


def test_only_the_current_revision_is_reported(qapp, env):
    host, log = env
    show(qapp, host, log, fixture("graph"))
    first = host.present(fixture("chart"))
    second = host.present(fixture("orbit"))                        # supersedes before the chart is drawn
    assert wait_until(qapp, lambda: second in log["rendered"], 15)
    pump(qapp, 0.3)
    assert first not in log["rendered"] and host.shown_revision == second


def test_the_page_refuses_what_python_would_refuse(qapp, env):
    host, log = env
    good = show(qapp, host, log, fixture("graph"))
    bad = fixture("graph")
    bad["nodes"].append(dict(bad["nodes"][0]))                     # duplicate id, bypassing Python checks
    rev = host.present(bad)
    assert wait_until(qapp, lambda: any(r == rev for r, _ in log["failed"]), 10)
    assert rev not in log["rendered"] and host.shown_revision == good   # the last usable view stays


def test_events_are_verified_before_anyone_sees_them(qapp, env):
    host, log = env
    rev = show(qapp, host, log, fixture("graph"))
    dispatch(qapp, host, {"type": "select", "id": "nope"})          # not in this graph
    dispatch(qapp, host, {"type": "select", "id": "<img src=x>"})
    dispatch(qapp, host, {"type": "steal", "id": "check"})
    dispatch(qapp, host, {"type": "change", "speed": 1.2, "gravity": 1.1})   # not an orbit
    assert log["selected"] == [] and log["changed"] == []
    dispatch(qapp, host, {"type": "select", "id": "check"})
    assert log["selected"] == [(rev, "check")]
    # a script that talks to the channel directly cannot forge another revision
    js(qapp, host, "new QWebChannel(qt.webChannelTransport, function (c) {"
                   " c.objects.arnoldHost.event(JSON.stringify({rev: 999, type: 'close'}));"
                   " c.objects.arnoldHost.event('x'.repeat(5000)); }); true")
    pump(qapp, 0.3)
    assert log["closed"] == 0
    dispatch(qapp, host, {"type": "close"})
    assert log["closed"] == 1


def test_snapshots_report_the_live_selection(qapp, env):
    host, log = env
    rev = show(qapp, host, log, fixture("graph"))
    req = host.request_snapshot(2000)
    assert wait_until(qapp, lambda: log["snap"], 5)
    assert log["snap"][-1] == (req, {"revision": rev, "kind": "graph", "selected": None})
    assert host.focus_item("check") and not host.focus_item("missing")
    pump(qapp, 0.3)
    req = host.request_snapshot(2000)
    assert wait_until(qapp, lambda: log["snap"][-1][0] == req, 5)
    assert log["snap"][-1][1]["selected"] == "check"
    host.reset_view()                                               # the page's Reset emits no event...
    pump(qapp, 0.3)
    req = host.request_snapshot(2000)
    assert wait_until(qapp, lambda: log["snap"][-1][0] == req, 5)
    assert log["snap"][-1][1]["selected"] is None                   # ...but a fresh snapshot knows


def test_orbit_fallback_sliders_report_both_values(qapp, env):
    host, log = env
    rev = show(qapp, host, log, fixture("orbit"))
    assert js(qapp, host, "document.querySelector('[data-fallback]') ? "
                          "document.querySelector('[data-fallback]').dataset.fallback : ''") == "canvas"
    js(qapp, host, """(function () {
        var r = document.querySelectorAll('input.av-orbit-range');
        function set(el, v) { el.value = String(v); el.dispatchEvent(new Event('input', {bubbles: true}));
                              el.dispatchEvent(new Event('change', {bubbles: true})); }
        set(r[0], 1.2); set(r[1], 0.8); return r.length; })()""")
    assert wait_until(qapp, lambda: len(log["changed"]) >= 2, 5)
    assert log["changed"][-1] == (rev, {"speed": 1.2, "gravity": 0.8})
    req = host.request_snapshot(2000)
    assert wait_until(qapp, lambda: log["snap"] and log["snap"][-1][0] == req, 5)
    snap = log["snap"][-1][1]
    assert (snap["speed"], snap["gravity"], snap["kind"]) == (1.2, 0.8, "orbit")


def test_no_network_no_files_no_navigation(qapp, env):
    host, log = env
    show(qapp, host, log, fixture("graph"))
    url = host.page.url().toString()
    js(qapp, host, "window.__r = 'pending'; fetch('http://127.0.0.1:9/x').then("
                   "function () { window.__r = 'reached'; }, function () { window.__r = 'blocked'; }); true")
    assert wait_until(qapp, lambda: js(qapp, host, "window.__r") != "pending", 5)
    assert js(qapp, host, "window.__r") == "blocked"
    js(qapp, host, "window.__f = 'pending'; fetch('file:///C:/Windows/win.ini').then("
                   "function () { window.__f = 'reached'; }, function () { window.__f = 'blocked'; }); true")
    assert wait_until(qapp, lambda: js(qapp, host, "window.__f") != "pending", 5)
    assert js(qapp, host, "window.__f") == "blocked"
    assert js(qapp, host, "window.open('about:blank') === null")
    js(qapp, host, "location.href = 'http://127.0.0.1:9/'; true")
    pump(qapp, 0.5)
    assert host.page.url().toString() == url
    assert js(qapp, host, "typeof window.ArnoldViz.present") == "function"   # still the same page


def test_a_lost_renderer_is_replaced_on_the_next_visual(qapp, env):
    from PySide6.QtWebEngineCore import QWebEnginePage

    host, log = env
    show(qapp, host, log, fixture("graph"))
    profile = host.profile
    crashed = []
    host.crashed.connect(crashed.append)
    host._on_terminated(QWebEnginePage.RenderProcessTerminationStatus.CrashedTerminationStatus, 1)
    assert crashed and host.view is None and host.shown_revision == 0
    rev = show(qapp, host, log, fixture("chart"))
    assert host.shown_revision == rev and host.profile is profile    # same isolated profile, new page


def test_suspend_resume_and_dispose(qapp, env):
    from PySide6.QtWebEngineCore import QWebEnginePage

    host, log = env
    show(qapp, host, log, fixture("chart"))
    host.suspend()
    assert not host.view.isVisible()
    assert host.page.lifecycleState() == QWebEnginePage.LifecycleState.Frozen
    host.resume()
    assert host.view.isVisible() and host.page.lifecycleState() == QWebEnginePage.LifecycleState.Active
    host.dispose_current()
    assert host.shown_revision == 0 and host.request_snapshot() == 0
    dispatch(qapp, host, {"type": "close"})                          # nothing is shown: ignored
    assert log["closed"] == 0
    rev = show(qapp, host, log, fixture("graph"))                    # the same page draws again
    assert host.shown_revision == rev


ALL_FIXTURES = sorted(p.stem for p in FIX.glob("*.json"))


def test_every_kind_renders_and_python_and_the_page_agree_on_its_items(qapp, env):
    """Every fixture (all 13 kinds, every chart type, simulation and scene) is drawn by the real page,
    and every id Python accepts for a selection is one the page can select (and nothing else is)."""
    from arnold.visual.spec import checked_proposal, item_ids

    host, log = env
    assert len(ALL_FIXTURES) >= 48
    for name in ALL_FIXTURES:
        spec = checked_proposal(fixture(name))
        rev = show(qapp, host, log, spec)
        assert log["rendered"][-1] == rev and not [f for f in log["failed"] if f[0] == rev], name
        ids = item_ids(spec)
        assert ids, name
        for item in ids[:40]:
            assert js(qapp, host, f"window.ArnoldViz.focus({json.dumps(item)})") is True, (name, item)
            assert host._valid_id(spec, item), (name, item)
        assert js(qapp, host, "window.ArnoldViz.focus('nope-1')") is False, name
        assert not host._valid_id(spec, "nope-1")


CHART = "echarts.getInstanceByDom(document.querySelector('.av-body .av-fill'))"


def test_wide_positive_ranges_get_a_log_axis_and_never_a_negative_one(qapp, env):
    """GDP per person from 200 to 80 000 crowds into one corner on a linear axis: the page uses a log
    axis and says so in the axis name. Values that are never negative never get a negative axis."""
    from arnold.visual.spec import checked_proposal

    host, log = env
    xs = [200, 450, 900, 1500, 3000, 6000, 12000, 25000, 50000, 80000]
    ys = [2, 9, 15, 24, 33, 41, 55, 63, 77, 90]
    spec = {"version": 2, "kind": "plot", "chart": "scatter", "title": "Income and health", "summary": "Ten countries.",
            "source": "Test data", "x_label": "GDP per person (USD)", "y_label": "Score",
            "groups": [{"name": "Countries", "points": [{"x": x, "y": y} for x, y in zip(xs, ys)]}]}
    show(qapp, host, log, checked_proposal(spec))
    assert js(qapp, host, f"{CHART}.getOption().xAxis[0].type") == "log"
    assert "log scale" in js(qapp, host, f"{CHART}.getOption().xAxis[0].name")
    assert js(qapp, host, f"{CHART}.getOption().yAxis[0].type") == "value"           # 2 to 90: linear,
    assert js(qapp, host, f"{CHART}.getModel().getComponent('yAxis', 0).axis.scale.getExtent()[0]") == 0  # from 0
    show(qapp, host, log, checked_proposal(fixture("plot_scatter")))                 # 160 to 180 cm: linear
    assert js(qapp, host, f"{CHART}.getOption().xAxis[0].type") == "value"


def test_a_map_shades_its_values_in_one_hue_and_zooms_to_its_countries(qapp, env):
    """Values per country read as more or less of one blue (dark to light), never as two hues; and a
    map of Spain and Italy shows the Mediterranean, not the whole world."""
    from arnold.visual.spec import checked_proposal

    host, log = env
    spec = {"version": 2, "kind": "map", "title": "Population", "summary": "Two countries.", "unit": "M",
            "countries": [{"id": "380", "label": "Italy", "value": 59}, {"id": "724", "label": "Spain", "value": 48}]}
    show(qapp, host, log, checked_proposal(spec))
    pump(qapp, 1.0)                                                 # past the fade-in
    probe = """(function () {
      var cv = document.querySelector('.av-body canvas'), r = cv.width / cv.clientWidth, g = cv.getContext('2d');
      var W = cv.clientWidth, H = cv.clientHeight, w = Math.min(180, W * 0.35);
      function at(x, y) { return Array.from(g.getImageData(Math.round(x * r), Math.round(y * r), 1, 1).data); }
      return JSON.stringify({corner: at(3, 3), low: at(16, H - 23), high: at(14 + w - 3, H - 23)}); })()"""
    got = json.loads(js(qapp, host, probe))
    assert got["corner"][3] == 255, got          # zoomed in: no empty space beyond the edge of the world
    low, high = got["low"], got["high"]          # the legend's two ends
    for c in (low, high):
        assert c[2] > c[0] and c[2] >= c[1], got
    assert sum(high[:3]) > sum(low[:3]) + 150, got


def test_a_board_pages_its_panels_and_prefixes_their_ids(qapp, env):
    from arnold.visual.spec import item_ids

    host, log = env
    board = fixture("board")
    rev = show(qapp, host, log, board)
    assert log["rendered"][-1] == rev
    ids = item_ids(board)
    assert all(i.startswith(("p0.", "p1.", "p2.", "p3.")) for i in ids)
    assert js(qapp, host, f"window.ArnoldViz.focus({json.dumps(ids[-1])})") is True
    snap = js(qapp, host, "JSON.stringify(window.ArnoldViz.snapshot())")
    assert json.loads(snap)["selected"] == ids[-1]
    # a narrow window still shows every panel (stacked or paged), never a blank stage
    host.set_geometry(host.view.geometry().adjusted(0, 0, -500, -300))
    pump(qapp, 0.8)
    assert js(qapp, host, "document.querySelectorAll('.av-panel').length") == len(board["panels"])


def board_state(qapp, host, log) -> dict:
    req = host.request_snapshot(2000)
    assert wait_until(qapp, lambda: log["snap"] and log["snap"][-1][0] == req, 5)
    return log["snap"][-1][1]


def test_a_spoken_board_shows_one_panel_at_a_time_and_reports_the_users_turns(qapp, env):
    host, log = env
    turned = []
    host.panel_turned.connect(lambda r, i: turned.append((r, i)))
    board = fixture("board")
    n = len(board["panels"])
    rev = host.present(board, story=True)
    assert wait_until(qapp, lambda: rev in log["rendered"], 30)
    s = board_state(qapp, host, log)
    assert (s["mode"], s["page"], s["pages"]) == ("story", 0, n)
    assert js(qapp, host, "document.querySelectorAll('#av-dots .av-dot').length") == n      # one dot per panel
    assert js(qapp, host, "document.getElementById('av-count').textContent") == f"1 / {n}"
    assert js(qapp, host, "document.querySelectorAll('.av-panel[aria-hidden=\"false\"]').length") == 1
    assert js(qapp, host, "document.getElementById('av-pprev').disabled") is True

    assert host.show_panel(2)                                   # the voice turns the page: no event back
    pump(qapp, 0.3)
    assert board_state(qapp, host, log)["page"] == 2 and turned == []
    assert not host.show_panel(n) and not host.show_panel(-1) and not host.show_panel(True)

    js(qapp, host, "document.querySelectorAll('#av-dots .av-dot')[1].click(); true")       # the user does
    pump(qapp, 0.3)
    assert turned == [(rev, 1)] and board_state(qapp, host, log)["page"] == 1
    js(qapp, host, "document.getElementById('av-pnext').click(); true")
    pump(qapp, 0.3)
    assert turned[-1] == (rev, 2)
    js(qapp, host, "document.getElementById('av-mode').click(); true")                     # "All"
    pump(qapp, 0.3)
    s = board_state(qapp, host, log)
    assert s["mode"] == "grid" and turned[-1] == (rev, 2) and s["pages"] < n
    assert js(qapp, host, "document.querySelectorAll('.av-panel[aria-hidden=\"false\"]').length") > 1

    count = len(turned)                                         # forged turns are refused
    for bad in ({"type": "page", "index": n}, {"type": "page", "index": -1}, {"type": "page", "index": True},
                {"type": "page", "index": "1"}, {"type": "page", "index": 1.5}, {"type": "page"}):
        dispatch(qapp, host, bad)
    assert len(turned) == count

    host.show_panel(3)                                          # story again; a resize keeps the panel
    pump(qapp, 0.3)
    host.set_geometry(host.view.geometry().adjusted(0, 0, -300, -150))
    pump(qapp, 0.6)
    s = board_state(qapp, host, log)
    assert (s["mode"], s["page"]) == ("story", 3)
    assert js(qapp, host, "document.querySelectorAll('.av-panel[aria-hidden=\"false\"]').length") == 1

    show(qapp, host, log, fixture("graph"))                     # a single visual: no pager, no story
    assert js(qapp, host, "document.getElementById('av-pager').hidden") is True
    assert not host.show_panel(0) and not host.show_grid()


def test_the_history_control_pages_through_the_conversation(qapp, env):
    host, log = env
    steps = []
    host.history_requested.connect(steps.append)
    show(qapp, host, log, fixture("chart"))
    hidden = "document.getElementById('av-hist').hidden"
    assert js(qapp, host, hidden) is True                       # one visual so far: nothing to page
    host.set_history(1, 3)
    pump(qapp, 0.3)
    assert js(qapp, host, hidden) is False
    assert js(qapp, host, "document.getElementById('av-hcount').textContent") == "2 / 3"
    js(qapp, host, "document.getElementById('av-hprev').click(); true")
    js(qapp, host, "document.getElementById('av-hnext').click(); true")
    pump(qapp, 0.3)
    assert steps == [-1, 1]
    for bad in ({"type": "history", "dir": 2}, {"type": "history", "dir": True}, {"type": "history", "dir": "1"},
                {"type": "history", "dir": -1.5}, {"type": "history"}):
        dispatch(qapp, host, bad)
    assert steps == [-1, 1]
    host.set_history(2, 3)                                      # the last one: next is disabled
    pump(qapp, 0.3)
    assert js(qapp, host, "document.getElementById('av-hnext').disabled") is True
    rev = show(qapp, host, log, fixture("graph"))               # survives a new visual and a reload
    assert js(qapp, host, hidden) is False and rev
    host.set_history(0, 1)
    pump(qapp, 0.3)
    assert js(qapp, host, hidden) is True


def test_the_example_gallery_renders_in_both_languages(qapp, env):
    from arnold.visual import gallery
    from arnold.visual.spec import checked_proposal

    host, log = env
    for pt in (False, True):
        rev = show(qapp, host, log, checked_proposal(gallery.board(pt)))
        assert not [f for f in log["failed"] if f[0] == rev]
        assert js(qapp, host, "document.querySelectorAll('.av-panel').length") == 4
        assert js(qapp, host, "document.querySelectorAll('.av-error').length") == 0


def test_a_code_panel_is_shown_as_text_never_as_markup(qapp, env):
    """Long code from an answer: every line as written, with its indentation; markup in it stays text."""
    from arnold.visual.spec import checked_proposal

    host, log = env
    lines = ["<script>window.PWNED = 1</script>", "<img src=x onerror=\"window.PWNED = 2\">", "",
             "def f(x):", "    return x < 3  # see https://example.org"]
    spec = checked_proposal({"version": 2, "kind": "code", "title": "Python code", "summary": "From the answer.",
                             "language": "python", "lines": lines})
    show(qapp, host, log, spec)
    pump(qapp, 0.3)
    assert js(qapp, host, "document.querySelectorAll('.av-code-row').length") == len(lines)
    assert js(qapp, host, "document.querySelector('.av-code img, .av-code script, .av-code a') === null") is True
    assert js(qapp, host, "typeof window.PWNED") == "undefined"
    texts = json.loads(js(qapp, host, "JSON.stringify(Array.from(document.querySelectorAll('.av-code-text'))"
                          ".map(function (e) { return e.textContent; }))"))
    assert texts[0] == lines[0] and texts[4] == lines[4]                  # verbatim, indentation kept


GRAPH_POS = ("JSON.stringify(document.querySelector('.av-body .av-fill')._cyreg.cy.nodes()"
             ".map(function (n) { return [n.id(), n.position('x'), n.position('y')]; }))")


def test_a_step_with_one_way_in_and_one_way_out_sits_in_line_with_its_neighbour(qapp, env):
    """Answer -> Voice and Visual specification -> Validation: nodes of different sizes in one lane are
    lined up on each other, so a chain link is a straight arrow, never a small jog, both when the flow
    runs left to right (a wide panel) and top to bottom (a tall one)."""
    from arnold.visual.spec import checked_proposal

    host, log = env
    spec = checked_proposal(fixture("graph"))
    outs, ins = {}, {}
    for e in spec["edges"]:
        outs[e["source"]] = outs.get(e["source"], 0) + 1
        ins[e["target"]] = ins.get(e["target"], 0) + 1
    chain = [(e["source"], e["target"]) for e in spec["edges"] if outs[e["source"]] == 1 and ins[e["target"]] == 1]
    assert len(chain) >= 3

    def misaligned():
        pos = {i: (x, y) for i, x, y in json.loads(js(qapp, host, GRAPH_POS))}
        return [(a, b, round(min(abs(pos[a][0] - pos[b][0]), abs(pos[a][1] - pos[b][1])), 1))
                for a, b in chain if min(abs(pos[a][0] - pos[b][0]), abs(pos[a][1] - pos[b][1])) > 0.5]

    show(qapp, host, log, spec)
    pump(qapp, 0.3)
    assert misaligned() == []                                           # wide: left to right
    host.view.resize(380, 900)
    pump(qapp, 0.8)
    xs = sorted(x for _, x, _ in json.loads(js(qapp, host, GRAPH_POS)))
    ys = sorted(y for _, _, y in json.loads(js(qapp, host, GRAPH_POS)))
    assert ys[-1] - ys[0] > xs[-1] - xs[0]                              # it did turn to run top to bottom
    assert misaligned() == []


def test_a_scatter_axis_ends_on_its_own_ticks(qapp, env):
    """Heights 160 to 180 and weights 55 to 80 (0.35 drew 50, 60, 70, 80 and then 85 half a step above):
    the padded ends of a scatter or bubble axis are ticks of that axis, evenly spaced."""
    from arnold.visual.spec import checked_proposal

    host, log = env
    for name in ("plot_scatter", "plot_bubble"):
        show(qapp, host, log, checked_proposal(fixture(name)))
        for ax in ("xAxis", "yAxis"):
            got = json.loads(js(qapp, host, f"(function () {{ var a = {CHART}.getModel().getComponent('{ax}', 0).axis;"
                                            " return JSON.stringify([a.scale.getExtent(), a.scale.getTicks().map("
                                            "function (t) { return typeof t === 'object' ? t.value : t; })]); })()"))
            (lo, hi), ticks = got
            gaps = [round(b - a, 9) for a, b in zip(ticks, ticks[1:])]
            assert abs(ticks[0] - lo) < 1e-9 and abs(ticks[-1] - hi) < 1e-9, (name, ax, got)
            assert len(set(gaps)) == 1, (name, ax, ticks)


def test_a_combo_chart_names_its_line_once(qapp, env):
    """Revenue bars and a margin line: the legend and the line's own plot (0.59: its own axis under the bars,
    never a second scale on the same plot) already name it, so no end label repeats it on top of the last bar
    (0.35 drew "Margin %" over Q5). A plain multi-line chart keeps its end labels."""
    from arnold.visual.spec import checked_proposal

    host, log = env
    labels = ("JSON.stringify(%s.getOption().series.map(function (s) { return !!(s.endLabel && s.endLabel.show); }))"
              % CHART)
    show(qapp, host, log, checked_proposal(fixture("plot_combo")))
    assert json.loads(js(qapp, host, labels)) == [False, False]
    show(qapp, host, log, checked_proposal(fixture("plot_line")))
    assert json.loads(js(qapp, host, labels)) == [True, True]


def test_a_tree_centres_each_parent_over_its_children(qapp, env):
    """A taxonomy (one root, three groups of two): each group sits over the middle of its children, as a
    tidy tree does (0.36's first cut left Mammals 86 px right of its children's middle)."""
    from arnold.visual.spec import checked_proposal

    host, log = env
    names = {"r": "Animals", "a": "Mammals", "b": "Birds", "c": "Reptiles and amphibians", "a1": "Dogs", "a2": "Whales",
             "b1": "Eagles", "b2": "Penguins", "c1": "Lizards", "c2": "Frogs"}
    kids = {"r": ["a", "b", "c"], "a": ["a1", "a2"], "b": ["b1", "b2"], "c": ["c1", "c2"]}
    spec = checked_proposal({"version": 1, "kind": "graph", "title": "Animals", "summary": "A tree.",
                             "nodes": [{"id": k, "label": v, "detail": v + "."} for k, v in names.items()],
                             "edges": [{"source": p, "target": c} for p, cs in kids.items() for c in cs]})
    show(qapp, host, log, spec)
    pump(qapp, 0.3)
    pos = {i: (x, y) for i, x, y in json.loads(js(qapp, host, GRAPH_POS))}
    assert pos["a"][1] > pos["r"][1]                                    # top to bottom, as a tree reads
    for parent, children in kids.items():
        middle = sum(pos[c][0] for c in children) / len(children)
        assert abs(pos[parent][0] - middle) < 0.5, (parent, pos[parent][0], middle)


EDGE_PATHS = ("JSON.stringify((function (cy) { return {boxes: cy.nodes().map(function (n) { var b = n.boundingBox();"
              " return [n.id(), b.x1, b.y1, b.x2, b.y2]; }), edges: cy.edges().map(function (e) { var s = e.sourceEndpoint(),"
              " t = e.targetEndpoint(), mid = e.segmentPoints() || []; return [e.source().id(), e.target().id(),"
              " [[s.x, s.y]].concat(mid.map(function (p) { return [p.x, p.y]; })).concat([[t.x, t.y]])]; })}; })"
              "(document.querySelector('.av-body .av-fill')._cyreg.cy))")


def _crossings(data: dict) -> list:
    """(edge, node) pairs where an arrow's drawn path runs through a box that is not one of its ends."""
    boxes = {i: (x1 + 2, y1 + 2, x2 - 2, y2 - 2) for i, x1, y1, x2, y2 in data["boxes"]}
    out = []
    for a, b, path in data["edges"]:
        for (x0, y0), (x1, y1) in zip(path, path[1:]):
            for node, (bx1, by1, bx2, by2) in boxes.items():
                if node in (a, b):
                    continue
                if any(bx1 < x0 + (x1 - x0) * k / 60 < bx2 and by1 < y0 + (y1 - y0) * k / 60 < by2 for k in range(61)):
                    out.append((a, b, node))
    return sorted(set(out))


def test_a_link_that_skips_steps_goes_around_them(qapp, env):
    """Plan -> Build -> Test -> Ship, and Plan -> Ship directly: the skip link gets a lane of its own beside the
    steps it skips (it ran straight through Build and Test, all four boxes on one line), and a hotfix branch
    that joins at the end does not cross Test either; wide (left to right) and tall (top to bottom)."""
    from arnold.visual.spec import checked_proposal

    host, log = env

    def graph(nodes, edges):
        return checked_proposal({"version": 1, "kind": "graph", "title": "Release", "summary": "Steps.",
                                 "nodes": [{"id": n, "label": n.title(), "detail": n + "."} for n in nodes],
                                 "edges": [{"source": a, "target": b} for a, b in edges]})

    chain = [("plan", "build"), ("build", "test"), ("test", "ship")]
    for spec in (graph(["plan", "build", "test", "ship"], chain + [("plan", "ship")]),
                 graph(["plan", "build", "test", "ship", "hotfix"], chain + [("plan", "hotfix"), ("hotfix", "ship")])):
        if host.view is not None:
            host.view.resize(900, 600)                                  # wide again for the next graph
        show(qapp, host, log, spec)
        pump(qapp, 0.3)
        assert _crossings(json.loads(js(qapp, host, EDGE_PATHS))) == []
        host.view.resize(380, 900)
        pump(qapp, 0.8)
        assert _crossings(json.loads(js(qapp, host, EDGE_PATHS))) == []


def test_a_dumbbell_leaves_room_past_its_first_and_last_dot(qapp, env):
    """Values 10 to 40: the axis ran from exactly 10 to exactly 40, so A's dot sat on the axis line against its
    label and C's last dot on the edge. Now it runs a step past both, on ticks of its own."""
    from arnold.visual.spec import checked_proposal

    host, log = env
    show(qapp, host, log, checked_proposal(fixture("plot_dumbbell")))
    (lo, hi), ticks = json.loads(js(qapp, host, f"(function () {{ var a = {CHART}.getModel().getComponent('xAxis', 0).axis;"
                                                " return JSON.stringify([a.scale.getExtent(), a.scale.getTicks().map("
                                                "function (t) { return typeof t === 'object' ? t.value : t; })]); })()"))
    assert lo < 10 and hi > 40 and ticks[0] == lo and ticks[-1] == hi


def test_a_flat_surface_map_keeps_its_axis_names_on_the_page(qapp, env):
    # 0.39: the 2D map (no WebGL) left 20 px under it and wrote its "x" 24 px down: only a sliver showed
    host, log = env
    show(qapp, host, log, fixture("scene_surface"))
    if js(qapp, host, "document.querySelector('[data-fallback]') ? 'flat' : '3d'") != "flat":
        pytest.skip("WebGL is available: the 3D surface is drawn")
    js(qapp, host, """(function () {
        window.__texts = [];
        var fill = CanvasRenderingContext2D.prototype.fillText;
        CanvasRenderingContext2D.prototype.fillText = function (t, x, y) {
            var r = this.canvas.getBoundingClientRect();
            window.__texts.push({t: String(t), x: x, y: y, w: r.width, h: r.height});
            return fill.apply(this, arguments);
        };
        return true; })()""")
    for width, height in ((900, 600), (560, 380)):
        host.view.resize(width, height)
        pump(qapp, 0.6)
        texts = json.loads(js(qapp, host, "JSON.stringify(window.__texts.splice(0))"))
        assert {"x", "y"} <= {t["t"] for t in texts}, texts
        for t in texts:                                         # the baseline, and room for the letter below it
            assert 10 <= t["y"] <= t["h"] - 4, (width, t)
