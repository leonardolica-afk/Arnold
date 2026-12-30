"""The colours that tell things apart are made by a rule, and the rule keeps what it promises."""
import re

import pytest

from arnold.core.config import ConfigStore
from arnold.models import fit
from arnold.ui import palette as P
from arnold.ui import theme


@pytest.mark.parametrize("name", P.PRESETS)
def test_every_ready_palette_can_be_told_apart(name):
    colors = P.of({"preset": name})
    everybody, colour_blind = P.apart(colors)
    assert len(set(colors)) == P.STEPS and all(re.fullmatch(r"#[0-9A-F]{6}", c) for c in colors)
    assert everybody >= (5.5 if name == "ink" else 8.5) and colour_blind >= 5.0
    assert min(P.contrast(c) for c in colors) >= 3.0                                    # a dot is never lost in the ground


def test_the_first_palette_is_clear_to_every_eye():
    assert P.of({}) == P.of({"preset": "arnold"}) == P.steps()
    assert P.apart(P.steps())[0] >= 11 and P.apart(P.steps())[1] >= 7.9


@pytest.mark.parametrize("base", range(0, 360, 60))
def test_no_choice_of_the_sliders_breaks_it(base):
    for spread in (0.0, 0.3, 0.6, 1.0):
        for strength in (0.3, 1.0, 1.3):
            colors = P.steps(float(base), spread, strength)
            assert P.apart(colors)[0] >= 4.0 and min(P.contrast(c) for c in colors) >= 3.0, (base, spread, strength)


def test_it_is_measured_right():
    assert P.apart(["#000000", "#FFFFFF"])[0] == pytest.approx(100, abs=0.1)
    assert P.contrast("#FFFFFF", "#000000") == pytest.approx(21, abs=0.01)
    assert P.apart(["#FF0000", "#7A6A00"])[1] < P.apart(["#FF0000", "#7A6A00"])[0]        # red and olive: far for most, near for some
    assert P.oklch(1.0, 0.0, 0) == "#FFFFFF" and P.tint("#FFFFFF", 0.0) == theme.PANEL.upper()


def test_a_name_keeps_its_step():
    first = P.slots(["a", "b", "c"], {})
    assert first == {"a": 0, "b": 1, "c": 2}
    assert P.slots(["c", "new", "a"], first) == {"c": 2, "a": 0, "new": 1}                 # b is gone, its step is free
    assert P.slots(["x", "Index"], {}, plain=("Index",)) == {"x": 0}
    many = P.slots([str(i) for i in range(10)], {})
    assert sorted(many.values()) == [-1, -1, *range(8)]                                     # never a ninth colour


def test_the_kinds_of_models_are_steps_of_the_same_palette():
    colors = [c for _t, c in fit.CATEGORIES.values()]
    assert set(colors) <= set(P.steps()) and len(set(colors)) == len(colors)


def test_what_is_ordered_goes_from_dim_to_bright():
    light = [P.contrast(c) for c in P.ramp(5)]
    assert light == sorted(light) and light[0] >= 2.5


def test_a_look_that_makes_no_sense_is_mended(tmp_path):
    c = ConfigStore(tmp_path / "config.json")
    c.set("knowledge.look", {**c.get("knowledge.look"), "base": 400.0, "spread": 7, "strength": 0, "by": "mood", "size": 9, "map_width": 3, "slots": [["a", 1], "b", ["c"]]})
    look = c.get("knowledge.look")
    assert (look["base"], look["spread"], look["strength"], look["by"], look["size"], look["map_width"], look["slots"]) == (40.0, 1.0, 0.3, "group", 1.6, 240, [["a", 1]])
    assert ConfigStore(tmp_path / "config.json").get("knowledge.look.slots") == [["a", 1]]
