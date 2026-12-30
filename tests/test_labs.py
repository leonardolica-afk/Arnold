"""Arnold's own labs: a sound catalogue, the right words open the right one, and plain words turn its controls."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

from arnold.visual import lab_catalog, labs
from arnold.visual.spec import VisualError, checked_proposal, describe, items

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "arnold" / "visual" / "web"
IDS = [lab["id"] for lab in lab_catalog.LABS]


# -- the catalogue -------------------------------------------------------------------------------------
def test_the_page_was_built_from_this_catalogue():
    import sys

    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import build_visual_stage as build
    finally:
        sys.path.pop(0)
    manifest = json.loads((ROOT / "src/arnold/visual/assets/manifest.json").read_text(encoding="utf-8"))
    assert manifest["labs_sha256"] == hashlib.sha256(build.labs_js().encode("utf-8")).hexdigest(), \
        "lab_catalog.py changed: run scripts/build_visual_stage.py"
    for name, digest in manifest["sources"].items():
        assert digest == hashlib.sha256((WEB / name).read_bytes()).hexdigest(), f"{name} changed: rebuild the page"


def test_every_lab_has_an_engine_and_the_engine_knows_its_controls():
    source = "".join(p.read_text(encoding="utf-8") for p in sorted(WEB.glob("labs_*.js")))
    engines = {part[:part.index('"')]: part for part in source.split('AV.lab("')[1:]}
    assert len(IDS) == len(set(IDS)) >= 39 and set(engines) == set(IDS)
    for lab in lab_catalog.LABS:
        own = {c["id"] for c in lab["controls"] if c["t"] != "button"}
        read = set(re.findall(r"L\.p\.(\w+)", engines[lab["id"]])) | set(re.findall(r"L\.p\[(?:q\.)?[\"'](\w+)", engines[lab["id"]]))
        assert read <= own, f"{lab['id']}: the engine reads {read - own}, which is no control"


@pytest.mark.parametrize("lab_id", IDS)
def test_every_preset_opens_in_both_languages(lab_id):
    lab = labs.get(lab_id)
    assert lab["area"] in lab_catalog.AREAS and lab["presets"]
    for lang in ("en", "pt"):
        for preset in lab["presets"]:
            spec = labs.spec_for(lab_id, lang, preset["id"])
            assert checked_proposal(spec) == spec and "~" not in spec["title"] + spec["summary"]
            assert lab["title"].split("~")[lang == "pt"] in describe(spec) and isinstance(items(spec), list)
    first = lab["presets"][0]["set"]
    defaults = {c["id"]: c["value"] for c in lab["controls"] if c["t"] != "button"}
    assert {k: defaults[k] for k in first} == first           # the first preset is how the lab opens


@pytest.mark.parametrize("lab_id", IDS)
def test_the_listing_of_a_lab_is_python(lab_id):
    lab = labs.get(lab_id)
    values = {c["id"]: c["value"] for c in lab["controls"] if c["t"] != "button"}
    text = "\n".join(re.sub(r"\{\{(\w+)\}\}", lambda m: str(values[m[1]]).replace("^", "**"), line) for line in lab["code"])
    compile(text, lab_id, "exec")


@pytest.mark.parametrize("bad", [
    {"lab": "nothing"}, {"lab": "gravity", "preset": "nothing"}, {"lab": "gravity", "params": {"nothing": 1}},
    {"lab": "double_pendulum", "params": {"damping": 99}}, {"lab": "double_pendulum", "params": {"damping": "high"}}])
def test_a_lab_that_does_not_exist_or_cannot_be_set_so_is_refused(bad):
    spec = {**labs.spec_for("gravity"), **bad}
    with pytest.raises(VisualError):
        checked_proposal(spec)


# -- words -> lab ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,lab,outright", [
    ("show me the lorenz attractor", "attractor", True), ("simulate a double pendulum on the moon", "double_pendulum", True),
    ("let me play with a fluid", "fluid", True), ("visualize dijkstra in a maze", "pathfinding", True),
    ("show me a black hole bending light", "spacetime", True), ("show me the taylor series of e^x", "taylor", True),
    ("how do vaccines stop an epidemic?", "epidemic", False), ("light transport simulation", "light_room", True),
    ("mostre o conjunto de Julia", "fractal", True), ("simule um pêndulo duplo na lua", "double_pendulum", True),
    ("show me how a computer sees", "search", True), ("me mostra visão computacional", "search", True), ("how do robots recognise things?", "search", False),
    ("como se forma um arco-íris?", "optics", False), ("what is a fractal?", "fractal", False)])
def test_what_names_a_lab(text, lab, outright):
    found = labs.match(text)
    assert found and found[0] == lab and (found[1] or not outright)


@pytest.mark.parametrize("text", [
    "I love Taylor Swift", "show me Taylor Swift", "what is the price of a prism?", "draw a rainbow torus", "show me the history of fractals",
    "is gas expensive today?", "my tax return for 2025", "show me a graph of liquid fuel consumption",
    "search the web for cheap flights", "help me look for my keys", "how do computers work?", "how does AI find a job for me",
    "another cup of coffee please", "write a quicksort in python", "tell me something cool", "hello"])
def test_what_does_not(text):
    assert labs.match(text) is None and not labs.wants_any(text)


def test_any_lab_and_another_one_never_repeat_themselves():
    assert labs.wants_any("show me a cool interactive diagram") and labs.wants_any("me mostra algo legal")
    assert not labs.wants_any("show me a cool graph of social inequality in USA")
    assert labs.wants_another("another one") and labs.wants_another("Another one, now with gravity")
    assert not labs.wants_another("another bar chart with the same data")
    assert labs.pick("Another one, now with gravity", ["epicycles"]) == "gravity"
    assert labs.pick("a final one, give me the most satisfying one", ["epicycles"]) == "pendulum_wave"
    shown: list[str] = []
    for _ in labs.SHOWCASE:
        shown.append(labs.pick("another one", shown))
    assert len(set(shown)) == len(labs.SHOWCASE)
    assert labs.pick("another one", shown) in IDS             # all seen: it starts over, it never runs dry


# -- words -> settings ------------------------------------------------------------------------------------
def test_every_setting_rule_names_a_real_preset_or_control():
    for lab_id, rules in labs._SETTINGS.items():
        for _, wanted in rules:
            named = isinstance(wanted, str)
            checked_proposal(labs.spec_for(lab_id, "en", wanted if named else None, None if named else dict(wanted)))


@pytest.mark.parametrize("lab,text,want", [
    ("double_pendulum", "set the damping to 0.3", {"damping": 0.3}), ("double_pendulum", "mude o atrito para 0,3", {"damping": 0.3}),
    ("double_pendulum", "what is gravity?", {}), ("gravity", "hello there", {})])
def test_a_control_is_set_in_plain_words(lab, text, want):
    assert labs.changes(labs.spec_for(lab), text) == want


def test_a_value_out_of_range_stays_within_the_control():
    for lab_id in IDS:
        spec = labs.spec_for(lab_id)
        for c in labs.get(lab_id)["controls"]:
            if c["t"] != "slider":
                continue
            label = labs.tr(c["label"], "en")
            for number in (-1e6, 1e6):
                got = labs.changes(spec, f"set the {label} to {number:.0f}")
                checked_proposal(labs.changed(spec, got))


def test_the_catalogue_can_be_listed():
    lines = labs.catalogue_lines("en")
    assert len(lines) >= len(IDS) and all("~" not in line for line in lines)
    assert sum(len(group) for _, _, group in labs.areas("pt")) == len(IDS)
