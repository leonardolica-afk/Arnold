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
    _bad(lambda s: s.update(version=2))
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
    assert {b["properties"]["kind"]["const"] for b in schema()["oneOf"]} == {"graph", "chart", "orbit"}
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
    assert len(scripts) == 1
    digest = base64.b64encode(hashlib.sha256(scripts[0].encode()).digest()).decode()
    csp = re.search(r'Content-Security-Policy" content="([^"]+)"', html).group(1)
    assert f"script-src 'sha256-{digest}'" in csp                    # only this exact script may run
    for rule in ("default-src 'none'", "connect-src 'none'", "object-src 'none'", "img-src data:", "form-action 'none'"):
        assert rule in csp
    assert "lW=false" in html and "lW=true" not in html                # demo off: no tab strip or fake light
    assert 'aria-label="Examples"' not in html and 'id="thirdparty"' not in html
    assert "background:transparent" in html
    notices = (ASSETS / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")
    for lib in ("cytoscape 3.35.1", "three 0.187.0", "echarts 6.1.0", "zrender 6.1.0", "ajv 8.20.0"):
        assert f"---- {lib} ----" in notices
    for limit in ("maxLength:72", "maxLength:210", "maxItems:20", "maxItems:36", "maxItems:120", "maximum:1.35",
                  "maximum:1.5"):
        assert limit in html                                         # the page enforces the same schema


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
    assert planner.plan("How does the pipeline work, step by step?", "auto", endpoint_kind="api").action == "none"
    assert planner.plan("How does the pipeline work, step by step?", "auto", endpoint_kind="local").action == "maybe"
    assert not planner.worth_a_diagram("hello", "Hi there!")
    assert planner.worth_a_diagram("How does it work?", "It works like this:\n" + "\n".join(
        f"{i}. Step number {i} does a specific thing in the pipeline and hands over." for i in range(1, 6)) + " " * 40)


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
