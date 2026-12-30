"""Guided tours: every lab can be shown and explained at once, without a model, and the stage follows the words."""
import re

import pytest

from arnold.visual import labs, story, tours
from arnold.visual.lab_catalog import LABS
from arnold.visual.spec import checked_proposal

IDS = [lab["id"] for lab in LABS]


@pytest.mark.parametrize("lab_id", IDS)
def test_every_lab_has_a_tour_in_both_languages(lab_id):
    script = tours.scripts()[lab_id]
    assert 3 <= len(script.parts) <= 5
    assert sum(p.maths for p in script.parts) == 1                      # the formulas get their moment, once
    assert not script.parts[0].maths and script.parts[0].preset         # it starts with something to see
    assert len(script.notes) == len(labs.by_id()[lab_id]["tex"])        # every formula says what it means
    assert len(script.related) == 2 and lab_id not in script.related and all(r in IDS for r in script.related)
    for lang in ("en", "pt"):
        t = tours.tour(lab_id, lang)
        assert t.spec == checked_proposal(t.spec)
        assert [p["kind"] for p in t.spec["panels"]] == ["lab", "math", "lab"]
        assert t.beats == tours.checked_beats(t.beats, t.spec, len(t.says))      # it survives being stored
        assert t.beats[0]["at"] == 0 and {b["panel"] for b in t.beats} == {0, 1, 2}
        assert 250 <= len(t.says) <= 1100, len(t.says)
        for beat, start in ((b, t.says[b["at"]:b["at"] + 1]) for b in t.beats):
            assert start.strip(), beat                                     # a beat begins at the first letter of its part
    en, pt = tours.tour(lab_id, "en").says, tours.tour(lab_id, "pt").says
    assert en != pt and "~" not in en + pt


def test_the_words_are_meant_to_be_heard():
    for lab_id in IDS:
        for lang in ("en", "pt"):
            says = tours.tour(lab_id, lang).says
            assert not re.search(r"[*_`#|\\$]|https?:|\u2014", says), (lab_id, lang)       # no markup in the voice
            for sentence in re.split(r"(?<=[.!?])\s+", says):
                assert len(sentence) <= 230, (lab_id, sentence)


def test_what_was_asked_for_comes_first():
    t = tours.tour("spacetime", preset="hole")
    assert t.says.startswith("Now a black hole") and t.beats[0]["preset"] == "hole"
    assert t.spec["panels"][0]["preset"] == "hole"
    assert t.beats[1]["panel"] == 1                                     # then why, then the other scenes
    assert {b.get("preset") for b in t.beats if b["panel"] == 0} == {"hole", "star", "binary"}
    # settings that belong to the asked part stay behind it
    t = tours.tour("explorer", preset="wave")
    assert [b.get("params") for b in t.beats[:2]] == [None, {"b": 3}]


def test_a_scene_the_tour_does_not_visit_has_words_of_its_own_and_stays():
    t = tours.tour("sorting", preset="merge")
    assert t.spec["panels"][0]["preset"] == "merge" and t.says.startswith("Merge sort.")
    assert {b.get("preset") for b in t.beats if b["panel"] == 0} == {"merge"}
    t = tours.tour("sorting", "pt", params={"algorithm": "insertion"})
    assert t.says.startswith("Ordenação por inserção") and t.beats[0]["params"] == {"algorithm": "insertion"}
    # the maths panel holds Lorenz's equations: another attractor does without it
    t = tours.tour("attractor", preset="rossler")
    assert [p["kind"] for p in t.spec["panels"]] == ["lab", "lab"] and "Lorenz" not in t.says
    # settings nobody wrote a line for still get an honest answer
    t = tours.tour("gravity", params={"G": 1.5})
    assert t.says.startswith("Here it is, set the way you asked.") and t.beats[0]["params"] == {"G": 1.5}
    for lab in LABS:                                                    # every scene can be asked for by name
        spoken = tours.scripts()[lab["id"]]
        for p in lab["presets"]:
            assert p["id"] in spoken.asked or p["id"] in {q.preset for q in spoken.parts}, (lab["id"], p["id"])
        for _, wanted in labs._SETTINGS.get(lab["id"], ()):
            if isinstance(wanted, dict):
                assert "=".join(map(str, next(iter(wanted.items())))) in spoken.asked, (lab["id"], wanted)
        for p in lab["presets"]:
            for lang in ("en", "pt"):
                t = tours.tour(lab["id"], lang, preset=p["id"])
                assert t.spec["panels"][0]["preset"] == p["id"]
                assert t.beats[0].get("preset") == p["id"] and t.beats == tours.checked_beats(t.beats, t.spec, len(t.says))


def test_the_simulation_next_door_is_one_not_seen_yet():
    assert tours.tour("fluid").spec["panels"][2]["lab"] == "vector_field"
    assert tours.tour("fluid", seen=("vector_field",)).spec["panels"][2]["lab"] == "patterns"
    alone = tours.tour("fluid", seen=("vector_field", "patterns"))
    assert [p["kind"] for p in alone.spec["panels"]] == ["lab", "math"]
    assert {b["panel"] for b in alone.beats} == {0, 1}


def test_a_lead_is_said_first_and_moves_nothing():
    t = tours.tour("gravity", lead="Quite right, it was not there.")
    assert t.says.startswith("Quite right, it was not there. Three equal bodies")
    assert t.beats[0] == {"at": 0, "panel": 0, "preset": "eight"}


def test_several_simulations_side_by_side():
    t = tours.several(["fluid", "gravity", "boids"], "pt", lead="Três, então.")
    assert [p["lab"] for p in t.spec["panels"]] == ["fluid", "gravity", "boids"]
    assert [b["panel"] for b in t.beats] == [0, 1, 2] and t.says.startswith("Três, então.")


def test_stored_beats_are_checked_like_everything_else():
    t = tours.tour("gravity")
    good = {"at": 5, "panel": 0, "preset": "planets"}
    bad = [None, 3, {"at": -1, "panel": 0}, {"at": True, "panel": 0}, {"at": 9, "panel": 7}, {"at": 10, "panel": 0, "preset": "nope"},
           {"at": 11, "panel": 0, "params": {"speed": 1e9}}, {"at": 12, "panel": 0, "params": "x"}, {"at": 4, "panel": 1}]
    assert tours.checked_beats([good, *bad], t.spec) == [good]
    assert tours.checked_beats("no", t.spec) == [] and tours.checked_beats(None, t.spec) == []
    assert tours.checked_beats([{"at": 0, "panel": 1, "preset": "eight"}], t.spec) == [{"at": 0, "panel": 1}]    # formulas have no preset


def test_a_written_answer_moves_the_simulation_too():
    spec = labs.spec_for("spacetime", preset="star")
    answer = ("Mass bends space, and light follows it. Around a star the bend is small and hard to see at all. "
              "Around a black hole it is so strong that light can go round. When two of them merge, gravitational waves run outwards.")
    beats = tours.follow(answer, spec)
    assert [b.get("preset") for b in beats] == [None, "hole", "binary"]
    assert answer[beats[1]["at"]:].startswith("Around a black hole")
    assert [tours.beat_at(beats, h) for h in (-1, 0, beats[1]["at"] - 1, beats[1]["at"], 9999)] == [-1, 0, 0, 1, 2]
    assert tours.follow("", spec) == [{"at": 0, "panel": 0}]


def test_a_board_turns_only_to_parts_the_answer_has_reached():
    spec = tours.views("gravity")
    said = "Every body pulls on every other one, and the closer they are the stronger it is."
    assert story.anchors(said, spec, final=False) == [0]                # still being written: nothing is guessed
    assert len(story.anchors(said, spec)) == len(spec["panels"])        # finished: every view gets its share
