"""The Conversational Cortex on a slow turn: after its first take, one second thought at most, grounded in what is really
happening (a long thinking so far, the search results' titles), until the reasoning model's first word. The line passes
the guard; a refused one is simply not said.

Fixture evidence only: both "models" are tests/helpers.FakeOpenAI servers replaying scripted replies."""
from __future__ import annotations

import pytest

from arnold.cortex import narration
from helpers import pump, wait_until
from test_cortex_chat import FakeCortex, cortex_server, turn, world  # noqa: F401  (shared fixtures)

OPENER = "I think ice is just roomier than water, like a badly packed suitcase. Let me check."
THOUGHTS = ["The user asks why ice floats. Key idea: density, because hydrogen bonds hold the molecules apart. ",
            "In ice the molecules lock into a hexagonal lattice, more open than liquid water. ",
            "So the solid is less dense and floats. Mention the lattice and the bonds. "]


@pytest.fixture
def quick(monkeypatch):
    """Lines are due as soon as the last one is said, so a test needs no real speaking time."""
    monkeypatch.setattr(narration, "WORDS_PER_S", 100.0)
    monkeypatch.setattr(narration, "LEAD_S", 0.0)
    monkeypatch.setattr(narration, "POLL_S", 0.05)
    monkeypatch.setattr(narration, "MIN_NEW", 20)
    monkeypatch.setattr(narration, "PAUSE_S", 0.0)
    monkeypatch.setattr(narration, "LONG_S", 0.0)


def thinking(world, monkeypatch):
    monkeypatch.setattr(world.chat, "_local_thinks", lambda: True)
    world.cortex.reply = "Argentina, I think."          # past its script, the Cortex says only what is refused


def test_the_cortex_talks_from_the_models_thinking_until_its_first_word(qapp, world, quick, monkeypatch):
    thinking(world, monkeypatch)
    world.cortex.script = [OPENER, "I'm working through how the hydrogen bonds hold the molecules apart.",
                           "Now I'm on the open lattice that ice makes."]
    world.model.script = [("think_slow", THOUGHTS, 0.5, "Ice floats because it is less dense than water.")]
    seen = []
    world.chat.message_updated.connect(
        lambda mid: seen.append((list((world.chat.conversation.find(mid) or {}).get("opener_lines") or []),
                                 (world.chat.conversation.find(mid) or {}).get("content", ""))))
    reply = turn(qapp, world, "why does ice float on water?")
    assert reply["content"] == "Ice floats because it is less dense than water."
    lines = reply["opener_lines"]
    assert lines[0] == OPENER and len(lines) == 2
    assert "hydrogen bonds" in lines[1]
    assert reply["opener"] == " ".join(lines)
    times = reply["opener_times"]                                         # when each was said (debug copy)
    assert len(times) == len(lines) and times == sorted(times) and times[0] == reply["opener_s"]
    first_seen = {}
    for said, content in seen:
        first_seen.setdefault(len(said), content)
    assert all(not first_seen[n] for n in range(1, len(lines) + 1))       # every line came before the reply
    progress = world.cortex.posts()[1]["payload"]["messages"]
    assert "hydrogen bonds" in progress[-1]["content"]                     # the model's thinking so far
    assert OPENER in progress[-1]["content"]                               # and what was already said
    assert progress[-1]["content"].count("why does ice float on water?") == 1


def test_no_cortex_line_is_asked_for_after_the_first_word(qapp, world, quick, monkeypatch):
    thinking(world, monkeypatch)
    world.cortex.script = [OPENER] + ["I'm going over the hydrogen bonds."] * 6
    world.model.script = [("think_slow", THOUGHTS[:1], 0.4, "Because it is less dense.")]
    reply = turn(qapp, world, "why does ice float on water?")
    asked = len(world.cortex.posts())
    pump(qapp, 1.0)
    assert len(world.cortex.posts()) == asked
    assert reply["content"] == "Because it is less dense."


def test_one_second_thought_is_the_most(qapp, world, quick, monkeypatch):
    thinking(world, monkeypatch)
    world.cortex.script = [OPENER] + [f"I'm looking at the {w} part now." for w in
                                      ("bonds", "lattice", "density", "molecules", "water", "solid")]
    parts = [f"Thinking about {w} and how it matters here, more and more detail. " for w in
             ("bonds", "lattice", "density", "molecules", "water", "solid", "liquid", "heat")]
    world.model.script = [("think_slow", parts, 0.3, "Because it is less dense.")]
    reply = turn(qapp, world, "why does ice float on water?")
    assert len(reply["opener_lines"]) == narration.MAX_LINES == 2


def test_an_ordinary_while_of_thinking_gets_no_comment(qapp, world, quick, monkeypatch):
    thinking(world, monkeypatch)
    monkeypatch.setattr(narration, "LONG_S", 30.0)
    world.cortex.script = [OPENER, "I'm working through the hydrogen bonds."]
    world.model.script = [("think_slow", THOUGHTS, 0.3, "Because it is less dense.")]
    reply = turn(qapp, world, "why does ice float on water?")
    assert reply["opener_lines"] == [OPENER] and len(world.cortex.posts()) == 1


def test_a_progress_line_with_a_number_from_the_thinking_is_not_said(qapp, world, quick, monkeypatch):
    # rule 2: a number the user did not give is refused, even one from the model's own draft (drafts can be wrong)
    thinking(world, monkeypatch)
    world.cortex.script = [OPENER, "Ice is about 9% less dense than water.", "I'm on the lattice part now."]
    world.model.script = [("think_slow", [THOUGHTS[0], "Ice is about 9% less dense than water. ", THOUGHTS[2]],
                           0.5, "Because it is less dense.")]
    reply = turn(qapp, world, "why does ice float on water?")
    assert "9%" not in reply["opener"]
    assert reply["opener_lines"][0] == OPENER


def test_a_refused_progress_line_gets_no_fixed_line(qapp, world, quick, monkeypatch):
    thinking(world, monkeypatch)
    world.cortex.script = [OPENER] + ["Argentina won it, I think."] * 4
    world.model.script = [("think_slow", THOUGHTS, 0.4, "Because it is less dense.")]
    reply = turn(qapp, world, "why does ice float on water?")
    assert reply["opener_lines"] == [OPENER]                               # silence, not "One moment."


def test_search_results_give_the_cortex_its_next_line(qapp, world, quick):
    world.cortex.reply = "Argentina, I think."
    guess = "I think it is Lula, but my newspaper may be old. Let me check."
    world.cortex.script = [guess, "I found a page on Wikipedia and I'm reading it."]
    world.search["delay"] = 0.3
    world.model.script = [("delay", 1.5, "The president is Lula.")]
    reply = turn(qapp, world, "who is the president of brazil?", search=True)
    assert reply["opener_lines"] == [guess, "I found a page on Wikipedia and I'm reading it."]
    progress = world.cortex.posts()[1]["payload"]["messages"][-1]["content"]
    assert "Brazil" in progress and "example.org" in progress               # the result's title and site


def test_a_second_thought_never_reaches_a_model_or_the_memory(qapp, world, quick, monkeypatch):
    thinking(world, monkeypatch)
    line = "I'm working through how the hydrogen bonds hold the molecules apart."
    world.cortex.script = [OPENER, line]
    world.model.script = [("think_slow", THOUGHTS, 0.5, "Because it is less dense."), "It is the lattice."]
    turn(qapp, world, "why does ice float on water?")
    assert line in world.chat.conversation.messages[-1]["opener_lines"]
    turn(qapp, world, "and why is that?")
    for post in world.model.posts():
        assert all(line not in str(m.get("content")) for m in post["payload"]["messages"])
    events = world.memory.events(conversation_id=world.chat.conversation.id)
    assert events and all(line not in (e.get("text") or "") for e in events)


def test_turned_off_the_cortex_says_only_its_opener(qapp, world, quick, monkeypatch):
    thinking(world, monkeypatch)
    world.s.config.set("cortex.narrate", False)
    world.cortex.script = [OPENER, "I'm working through the hydrogen bonds."]
    world.model.script = [("think_slow", THOUGHTS, 0.4, "Because it is less dense.")]
    reply = turn(qapp, world, "why does ice float on water?")
    assert reply["opener_lines"] == [OPENER] and len(world.cortex.posts()) == 1


def test_stop_ends_the_narration(qapp, world, quick, monkeypatch):
    thinking(world, monkeypatch)
    world.cortex.script = [OPENER] + ["I'm working through the hydrogen bonds."] * 4
    world.model.script = [("think_slow", THOUGHTS * 3, 0.4, "Because it is less dense.")]
    world.chat.send("why does ice float on water?")
    assert wait_until(qapp, lambda: world.chat.conversation.messages[-1].get("opener"), 10)
    world.chat.stop()
    assert wait_until(qapp, lambda: not world.chat.busy, 10)
    asked = len(world.cortex.posts())
    pump(qapp, 1.0)
    assert len(world.cortex.posts()) == asked


def test_pacing_waits_for_the_line_being_said():
    # a line is asked for LEAD_S before the one being said ends: the Cortex writes it, the voice synthesizes it
    free_at, due = narration.pace(10.0, 0.0, "one two three four five six seven")
    assert free_at == pytest.approx(10.0 + narration.VOICE_S + 7 / narration.WORDS_PER_S)
    assert due == pytest.approx(free_at - narration.LEAD_S)
    later, _ = narration.pace(11.0, free_at, "one two")                    # queued behind the line being said
    assert later == pytest.approx(free_at + 2 / narration.WORDS_PER_S)


def test_new_thinking_is_the_recent_part_since_the_last_line():
    text = "a" * 50 + "b" * 2000
    material, seen = narration.new_thinking(text, 0)
    assert seen == len(text) and len(material) <= narration.THOUGHTS_CHARS and material.endswith("b")
    assert narration.new_thinking(text + "c" * 5, seen) == ("", seen)      # too little new to say anything about


def test_a_visual_drawn_first_gives_the_cortex_its_next_line(qapp, world, quick):
    import json

    from test_visual_chat import GRAPH

    world.cortex.reply = "Argentina, I think."
    guess = "I think it listens, turns sound into words and passes the note along. Let me sketch it."
    world.cortex.script = [guess, "The diagram is up, and I'm explaining it now."]
    world.model.script = [("delay", 0.5, json.dumps(GRAPH)), ("delay", 1.5, "Here is how it works.")]
    reply = turn(qapp, world, "Show me how voice input becomes an answer.")
    assert reply["opener_lines"] == [guess, "The diagram is up, and I'm explaining it now."]
    progress = world.cortex.posts()[1]["payload"]["messages"][-1]["content"]
    assert GRAPH["title"] in progress and "on screen" in progress
