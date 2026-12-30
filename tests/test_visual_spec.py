"""Visual answers without Qt: schema + validator, the built stage page, intent, data and planning."""
from __future__ import annotations

import base64
import copy
import hashlib
import json
import re
from pathlib import Path

import pytest

from arnold.visual import composer, data, intent, planner
from arnold.visual.spec import (MAX_BYTES, VisualError, branch, checked_proposal, describe, item_ids, item_label,
                                model_schema, schema)

FIX = Path(__file__).parent / "fixtures" / "visual"
ASSETS = Path(__file__).resolve().parents[1] / "src" / "arnold" / "visual" / "assets"


def fixture(kind: str) -> dict:
    return json.loads((FIX / f"{kind}.json").read_text(encoding="utf-8"))


# -- schema and validator ----------------------------------------------------------------------------
@pytest.mark.parametrize("kind", ["graph", "chart", "orbit"])
def test_kit_examples_are_valid_and_unchanged(kind):
    spec = fixture(kind)
    assert checked_proposal(spec) == spec
    assert checked_proposal(json.dumps(spec)) == spec          # JSON text is accepted the same way


def _bad(mutate, kind="graph"):
    spec = copy.deepcopy(fixture(kind))
    mutate(spec)
    with pytest.raises(VisualError):
        checked_proposal(spec)


def test_validator_rejects_everything_it_should():
    _bad(lambda s: s.update(extra=1))                                         # unknown key
    _bad(lambda s: s["nodes"][0].update(color="red"))                         # unknown nested key
    _bad(lambda s: s["nodes"].append(dict(s["nodes"][0])))                     # duplicate id
    _bad(lambda s: s["edges"].append({"source": "input", "target": "nowhere"}))  # dangling edge
    _bad(lambda s: s["edges"].append({"source": "input", "target": "input"}))    # self-loop
    _bad(lambda s: s["edges"].append(dict(s["edges"][0])))                     # repeated edge
    _bad(lambda s: s.update(title="<script>alert(1)</script>"))               # markup
    _bad(lambda s: s.update(summary="see https://example.com for more"))      # links
    _bad(lambda s: s.update(title="   "))                                     # blank
    _bad(lambda s: s.update(title="x" * 73))                                  # too long
    _bad(lambda s: s["nodes"][0].update(id="Input"))                          # id pattern
    _bad(lambda s: s.update(kind="html"))                                     # unsupported template
    _bad(lambda s: s.update(version=3))
    _bad(lambda s: s.update(layout="spiral"))                                 # unknown layout
    _bad(lambda s: s["nodes"][0].update(shape="star"))                        # unknown node shape
    _bad(lambda s: s.update(nodes=s["nodes"] * 3))                            # > 20 nodes (and duplicates)
    _bad(lambda s: s["points"][0].update(value=float("nan")), "chart")        # non-finite
    _bad(lambda s: s["points"][0].update(value=float("inf")), "chart")
    _bad(lambda s: s["points"][0].update(value=True), "chart")                # a bool is not a number
    _bad(lambda s: s["points"][0].update(value=2e12), "chart")                # out of range
    _bad(lambda s: s["points"].append(dict(s["points"][0])), "chart")         # duplicate category
    _bad(lambda s: s.update(style="pie"), "chart")
    _bad(lambda s: s.update(option={"series": []}), "chart")                  # no raw renderer options
    _bad(lambda s: s.update(speed=2.0), "orbit")
    _bad(lambda s: s.update(gravity="1"), "orbit")
    _bad(lambda s: s.update(shader="void main(){}"), "orbit")
    with pytest.raises(VisualError):
        checked_proposal('{"version": 1, "kind": "orbit", "title": "t", "summary": "s", "speed": NaN, "gravity": 1}')
    with pytest.raises(VisualError):
        checked_proposal("not json")
    with pytest.raises(VisualError):
        checked_proposal({"kind": "chart"} | {"x": "y" * (MAX_BYTES + 1)})


def test_schema_file_is_the_source_of_the_limits():
    assert {b["properties"]["kind"]["const"] for b in schema()["oneOf"]} == {
        "graph", "chart", "orbit", "plot", "globe", "map", "scene", "sim", "stats", "timeline", "compare",
        "proportion", "code", "image", "board",
        "lab", "dynamics", "math", "motion", "lesson", "logic", "sheet", "calendar", "space", "system"}
    assert branch("graph")["properties"]["nodes"]["maxItems"] == 20
    m = model_schema("graph")
    assert "pattern" not in json.dumps(m) and m["properties"]["nodes"]["maxItems"] == 20
    spec = fixture("graph")
    assert item_ids(spec)[0] == "input" and item_label(spec, "check")[0] == "Validation"
    assert item_label(spec, "nope") == ("", "")
    assert item_ids(fixture("chart"))[-1] == "point-11" and item_label(fixture("chart"), "point-3") == ("04", "145 sec")
    assert "Validation" in describe(spec) and "145" in describe(fixture("chart"))


def test_built_stage_page_matches_its_manifest_and_policy():
    page = (ASSETS / "stage.html").read_bytes()
    manifest = json.loads((ASSETS / "manifest.json").read_text(encoding="utf-8"))
    assert hashlib.sha256(page).hexdigest() == manifest["stage_sha256"]
    html = page.decode("utf-8")
    scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
    assert len(scripts) == len(manifest["script_hashes"]) >= 7
    csp = re.search(r'Content-Security-Policy" content="([^"]+)"', html).group(1)
    for body in scripts:                                             # only these exact scripts may run
        digest = base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
        assert f"'sha256-{digest}'" in csp
    assert "unsafe-eval" not in csp and "unsafe-inline" not in csp.split("script-src")[1].split(";")[0]
    for rule in ("default-src 'none'", "connect-src 'none'", "object-src 'none'", "img-src data: blob:",
                 "form-action 'none'", "base-uri 'none'", "frame-src 'none'", "worker-src 'none'"):
        assert rule in csp
    assert "<script src" not in html and "http://" not in html.split("<script>")[0]   # nothing fetched
    notices = (ASSETS / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")
    for lib in ("echarts 6.1.0", "cytoscape 3.35.1", "three 0.187.0", "d3 7.9.2", "topojson-client 3.1.0",
                "world-atlas 2.0.2"):
        assert lib in notices, lib
    assert "Natural Earth" in notices
    # the page validates with the very same schema file
    assert manifest["schema_sha256"] == hashlib.sha256((ASSETS.parent / "visual.schema.json").read_bytes()).hexdigest()
    for name in ("present", "focus", "reset", "snapshot", "setReducedMotion", "dispose"):
        assert name in html


# -- intent and data -------------------------------------------------------------------------------------
def test_intent_reads_requests_in_english_and_portuguese():
    assert intent.read("Show me how voice input becomes an answer.").explicit
    assert intent.read("Help me visualize the pipeline").explicit
    assert intent.read("Show me an orbit").kind == "orbit"
    assert intent.read("mostre um gráfico das vendas").kind == "chart"
    it = intent.read("Keep gravity the same and change speed to 1.15")
    assert it.speed == 1.15 and it.gravity is None and it.keep == {"gravity"}
    assert intent.read("keep gravity, speed 1.2").gravity is None       # 1.2 is the speed
    assert intent.read("What happens at this step?").deictic
    assert intent.read("o que acontece nessa etapa?").deictic
    assert not intent.read("what is this project?").deictic
    assert intent.read("Show it as bars").style == "bar"
    for plain in ("hello!", "Translate good morning to French", "What is the capital of France?",
                  "Write a Python function that reverses a list"):
        it = intent.read(plain)
        assert not it.explicit and not it.deictic, plain


def test_chart_values_come_exactly_from_the_message():
    s = data.series("Plot these render times in seconds. A 84, B 91, C 126, D 145.")
    assert [(p["label"], p["value"]) for p in s.points] == [("A", 84), ("B", 91), ("C", 126), ("D", 145)]
    assert s.unit == "s" and s.style == "line" and s.title == "Render times"
    spec = checked_proposal(data.chart_spec(s))
    assert spec["illustrative"] is False and spec["source"] == "Values from your message"
    assert "D (145 s)" in spec["summary"] and "A (84 s)" in spec["summary"]      # computed, not written
    pt = data.series("Plote os tempos em segundos: A 1,5; B 2,5; C 3")
    assert [p["value"] for p in pt.points] == [1.5, 2.5, 3.0] and pt.unit == "s"
    big = data.series("Compare Tokyo 37.4, Delhi 32.9 and Shanghai 29.2 million people")
    assert big.unit == "million people" and big.style == "bar"
    assert data.series("show me a chart of my revenue") is None          # no values: nothing is invented
    assert data.series("I have 3 cats and 2 dogs") is None
    many = data.series(", ".join(f"p{i} {i}" for i in range(130)))
    assert many.too_many and len(many.points) == 120


# -- planning --------------------------------------------------------------------------------------------
def test_explicit_requests_pick_the_right_visual():
    p = planner.plan("Plot these render times in seconds. A 84, B 91, C 126, D 145.", "request")
    assert p.action == "show" and p.kind == "chart" and p.spec["points"][3]["value"] == 145
    assert "do not add numbers" in p.note
    p = planner.plan("Show me an orbit", "request")
    assert p.action == "show" and p.kind == "orbit" and p.spec["speed"] == 1.0
    p = planner.plan("Show me how voice input becomes an answer.", "request")
    assert p.action == "pass" and p.kind == "graph" and p.explicit
    p = planner.plan("Plot my monthly revenue", "request")
    assert p.action == "none" and "Do not invent numbers" in p.note
    p = planner.plan("Plot an example of exponential growth", "request")
    assert p.action == "pass" and p.kind == "chart" and p.illustrative


def test_no_visual_for_ordinary_turns_or_when_off():
    for text in ("hi", "What is the capital of France?", "Translate this to Portuguese: good night",
                 "Write a Python function that reverses a list"):
        for mode in ("request", "auto"):
            assert planner.plan(text, mode).action == "none", (text, mode)
    assert planner.plan("Show me an orbit", "off").action == "none"
    assert planner.plan("How does the pipeline work, step by step?", "off", endpoint_kind="api").action == "none"
    for kind in ("local", "api"):
        assert planner.plan("Tell me about the pipeline architecture", "auto", endpoint_kind=kind).action == "maybe"
        assert planner.plan("Tell me about the pipeline architecture", "request", endpoint_kind=kind).action == "none"
    assert not planner.worth_a_diagram("hello", "Hi there!")
    assert planner.worth_a_diagram("How does it work?", "It works like this:\n" + "\n".join(
        f"{i}. Step number {i} does a specific thing in the pipeline and hands over." for i in range(1, 6)) + " " * 40)


def test_process_questions_are_drawn_with_any_model():
    asks = ("hi Arnold, explane me how you work", "How does the pipeline work, step by step?",
            "how does photosynthesis work?", "Can you walk me through the build?", "explain to me how a compiler works",
            "como funciona a fotossíntese?", "me explica como você funciona", "quais são as etapas do processo?")
    for text in asks:
        assert intent.read(text).process, text
        for mode in ("request", "auto"):
            for endpoint in ("local", "api"):              # the same with a local model or an external API
                p = planner.plan(text, mode, endpoint_kind=endpoint)
                kind, type_id = ("system", "system") if "compiler" in text else ("graph", "flowchart")       # a machine has parts
                assert (p.action, p.kind, p.explicit) == ("pass", kind, False), (text, mode, endpoint)
                assert p.panels[0][0] == type_id and p.note == ""    # drawn after a normal answer
        assert planner.plan(text, "off").action == "none", text
    for text in ("how are you?", "how much is 2+2?", "how old is the universe?", "hi", "thanks, that works"):
        assert not intent.read(text).process, text


def test_imaginary_screen_descriptions_are_masked_not_rewritten():
    from arnold.visual import claims
    from arnold.voice.segmenter import SpeechSegmenter

    text = ("I run on your computer. No data leaves it.\n\n[Screen shows a simple diagram: a local computer "
            "with a small icon labeled \"Arnold\".]")
    masked = claims.mask(text)
    assert len(masked) == len(text) and "Screen" not in masked and masked.startswith("I run on your computer.")
    assert claims.strip(text) == "I run on your computer. No data leaves it."
    spoken = " ".join(c.text for c in SpeechSegmenter().feed(text, final=True))
    assert spoken == "I run on your computer. No data leaves it."
    streaming = "Sure.\n\n[Diagram: input, then the model, then"                  # not closed yet: hidden already
    assert "Diagram" not in claims.mask(streaming)
    assert " ".join(c.text for c in SpeechSegmenter().feed(streaming)) == "Sure."
    for keep in ("See [Image](https://example.org/a.png) here.", "[Image](x.png)", "Cite [1] and [2].",
                 "Use list[int] in Python.", "[Note: the server restarts at night.]", "[1] Smith, 2020.",
                 "As the chart shows, sales rose."):
        assert claims.mask(keep) == keep, keep
    assert "Imagem" not in claims.mask("Pronto.\n[Imagem: um diagrama com três etapas]")
    # whatever note the app sends, a model that echoes it (Qwen3-4B did) never shows or speaks it
    from arnold.visual.spec import checked_proposal as _cp

    graph = _cp(json.loads((FIX / "graph.json").read_text(encoding="utf-8")))
    current = {"spec": graph, "selected": "check", "message_id": "m", "visual_id": "v", "rev": 1}
    sent = [planner.GRAPH_NOTE, planner.plan("What happens at this step?", "request", current).note,
            planner.plan("Plot A 1, B 2, C 3", "request").note, planner.plan("Show me an orbit", "request").note,
            planner.plan("Show me a chart", "request").note, planner.plan("Draw an example chart", "request").note]
    for n in sent:
        assert n.startswith(planner.NOTE_PREFIX) and n.count("[") == 1, n
        echoed = "Sure, here it is.\n\n" + n
        assert claims.mask(echoed).strip() == "Sure, here it is.", n
        assert " ".join(c.text for c in SpeechSegmenter().feed(echoed, final=True)) == "Sure, here it is.", n
    inline = "Sure. " + planner.GRAPH_NOTE                    # echoed on the same line, after the answer
    assert "Screen note" not in claims.mask(inline)


def test_diagram_replies_from_different_models_are_read_the_same():
    """Shapes seen from different model families; each must become the same valid diagram, or fail
    cleanly, never pass through unchecked."""
    want_labels = ["Microphone", "Speech to text", "Reasoning model"]
    clean = {"version": 1, "kind": "graph", "title": "Voice to answer", "summary": "Select a step.",
             "nodes": [{"id": "mic", "label": "Microphone", "detail": "Records your voice."},
                       {"id": "stt", "label": "Speech to text", "detail": "Turns audio into text."},
                       {"id": "llm", "label": "Reasoning model", "detail": "Writes the answer."}],
             "edges": [{"source": "mic", "target": "stt"}, {"source": "stt", "target": "llm"}]}
    variants = {
        "plain": json.dumps(clean),
        "fenced with prose": "Sure! Here is the diagram {as requested}:\n```json\n" + json.dumps(clean) + "\n```\nHope it helps.",
        "thinking model": "<think>The user wants {nodes}. Let me plan: mic -> stt -> llm.</think>\n" + json.dumps(clean),
        "unclosed think": "<think>planning " + json.dumps(clean),       # cut-off reasoning, then nothing usable
        "aliases": json.dumps({"title": "Voice to answer", "summary": "Select a step.", "nodes": [
            {"id": "Mic Input", "name": "Microphone", "description": "Records your voice."},
            {"id": "STT", "name": "Speech to text", "description": "Turns audio into text."},
            {"id": "2llm", "name": "Reasoning model", "description": "Writes the answer."}],
            "links": [{"from": "Mic Input", "to": "STT"}, {"from": "STT", "to": "2llm"}, {"from": "STT", "to": "STT"},
                      {"from": "STT", "to": "ghost"}]}),
        "edge pairs, label refs, extra keys": json.dumps({"kind": "diagram", "title": "Voice to answer",
            "nodes": [{"label": "Microphone", "detail": "Records your voice.", "color": "red"},
                      {"label": "Speech to text", "detail": "Turns audio into text.", "shape": "box"},
                      {"label": "Reasoning model", "detail": "Writes the answer."}],
            "edges": [["Microphone", "Speech to text"], ["speech to text", "Reasoning model"]], "layout": "LR"}),
    }
    for name, raw in variants.items():
        if name == "unclosed think":
            with pytest.raises(VisualError):
                composer.finish("graph", raw, question="How does voice become an answer?")
            continue
        spec = composer.finish("graph", raw, question="How does voice become an answer?")
        assert [n["label"] for n in spec["nodes"]] == want_labels, name
        assert len(spec["edges"]) == 2, name
        assert all(re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", n["id"]) for n in spec["nodes"]), name
    long = dict(clean, title="A " * 60, nodes=[dict(n, label=n["label"] + " component of the system", detail="x " * 150)
                                               for n in clean["nodes"]])
    spec = composer.finish("graph", json.dumps(long))
    assert all(len(n["label"]) <= 30 and n["label"].endswith("…") for n in spec["nodes"])
    assert len(spec["title"]) <= 72
    markup = dict(clean, nodes=[dict(clean["nodes"][0], label="<b>Mic</b>")] + clean["nodes"][1:])
    tidy = composer.finish("graph", json.dumps(markup))
    assert tidy["nodes"][0]["label"] == "Mic" and "<" not in json.dumps(tidy)       # tags dropped, never rendered
    with pytest.raises(VisualError):
        composer.finish("graph", json.dumps({"kind": "graph", "nodes": [{"label": "Only one"}], "edges": []}))
    with pytest.raises(VisualError):
        composer.finish("graph", json.dumps(dict(clean, nodes=clean["nodes"] * 8)))   # 24 > 20: repair, not cut
    with pytest.raises(VisualError):
        composer.finish("graph", "I can't draw, but here is an explanation.")


def _current(spec, **live):
    return {"spec": spec, "message_id": "m1", "visual_id": "v1", "rev": 1, "selected": live.pop("selected", None),
            "speed": live.get("speed"), "gravity": live.get("gravity")}


def test_local_edits_need_no_model_and_keep_values():
    chart = checked_proposal(data.chart_spec(data.series("Plot these render times in seconds. A 84, B 91, C 126, D 145.")))
    p = planner.plan("Show it as bars", "request", _current(chart))
    assert p.action == "edit" and p.edit_of and p.spec["style"] == "bar"
    assert p.spec["points"] == chart["points"] and p.spec["unit"] == "s"
    orbit = planner.orbit_spec()
    p = planner.plan("Keep gravity the same and change speed to 1.15", "request", _current(orbit, speed=1.0, gravity=1.32))
    assert p.action == "edit" and p.spec["speed"] == 1.15 and p.spec["gravity"] == 1.32   # the live gravity
    p = planner.plan("set the speed to 2", "request", _current(orbit))
    assert p.action == "reject" and "0.65 to 1.35" in p.reply
    p = planner.plan("gravity 0.9", "request", _current(orbit, speed=1.2, gravity=1.0))
    assert p.spec == dict(orbit, speed=1.2, gravity=0.9)


def test_follow_ups_use_the_verified_selection():
    graph = fixture("graph")
    p = planner.plan("What happens at this step?", "request", _current(graph, selected="check"))
    assert p.focus == "check" and "Validation" in p.note and "Checks the shape" in p.note and p.action == "none"
    p = planner.plan("What happens at this step?", "request", _current(graph))
    assert p.focus is None and "Nothing is selected" in p.note
    p = planner.plan("Add a step for logging", "request", _current(graph))
    assert p.action == "pass" and p.edit_of


# -- the model's structured reply ------------------------------------------------------------------------
def test_model_replies_are_parsed_strictly():
    g = fixture("graph")
    assert composer.finish("graph", "```json\n" + json.dumps(g) + "\n```") == g
    lazy = {k: v for k, v in g.items() if k not in ("version", "kind")}
    assert composer.finish("graph", "Sure! " + json.dumps(lazy)) == g       # constant fields may be omitted
    with pytest.raises(VisualError):
        composer.finish("graph", json.dumps(fixture("orbit")))                # wrong kind
    with pytest.raises(VisualError):
        composer.finish("chart", json.dumps(fixture("chart")))                # factual charts never from a model
    example = composer.finish("chart", json.dumps({k: v for k, v in fixture("chart").items()
                                                   if k not in ("source", "illustrative")}), illustrative=True)
    assert example["illustrative"] is True and example["source"] == "Illustrative example"
    with pytest.raises(VisualError):
        composer.finish("graph", "I cannot draw that.")


def test_a_code_panel_keeps_its_lines_verbatim_and_never_carries_control_characters():
    spec = {"version": 2, "kind": "code", "title": "Fetch", "summary": "A helper.", "language": "python",
            "lines": ["import requests", "", "def get(url):", "    return requests.get('https://example.org').text  # a < b"]}
    clean = checked_proposal(spec)
    assert clean["lines"] == spec["lines"]                                # indentation, "<" and a URL in a string kept
    for bad in ({"lines": ["a\nb"]}, {"lines": ["x\x1b[31m"]}, {"lines": ["", "  "]}, {"language": "py thon"},
                {"lines": ["x"] * 601}, {"title": "<b>T</b>"}, {"lines": ["x" * 401]}):
        with pytest.raises(VisualError):
            checked_proposal(spec | bad)


def test_text_fields_outside_code_lines_still_refuse_links():
    with pytest.raises(VisualError):
        checked_proposal({"version": 2, "kind": "code", "title": "See https://example.org", "summary": "S",
                          "lines": ["x = 1"]})
