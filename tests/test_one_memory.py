"""One rule for the facts a message is given (0.108). Until 0.107 any word in common was enough, and a question about the owner got every fact, but
only while there were few. All people here are invented; ``scripts/memory_scale.py`` measures the same with the real search model."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from arnold import turn_prompt
from arnold.core import learn
from arnold.past import turn as past_turn
from test_cortex_chat import cortex_server, world  # noqa: F401
from test_meaning import finder, knows, read_all  # noqa: F401
from test_past import api, ask, fill, sent, w  # noqa: F401

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import memory_scale  # noqa: E402

BOAT = "The user is building a small wooden boat in the garage and named it Patience."
LARCH = "The user decided to use larch for the planks of the boat because oak was too heavy."
PAINT = "The user plans to paint the boat with Harbour Blue in two coats, with a day between the coats."
CATS = "The user has two cats, Pixel and Byte."
WELDER = "The user's neighbour Oskar works as a welder."
CARPENTER = "The user works as a carpenter."
TOMATOES = "The user waters the tomatoes on Mondays and Thursdays."
FACTS = [BOAT, LARCH, PAINT, CATS, WELDER, CARPENTER, TOMATOES]


@pytest.mark.parametrize("text", ["What is a good name for a parrot?", "I had a good day at the office.", "Write two lines about the first snow.", "How do magnets work?", "My boss praised me in front of everybody.",
                                  "What is oak used for?", "why is the sky blue?", "a internet caiu de novo", "It rained the whole afternoon.", "thanks, that was useful"])
def test_a_word_in_common_by_chance_brings_no_fact(text):
    assert learn.relevant_facts(FACTS, text) == []


@pytest.mark.parametrize("text, fact", [("which colour is the boat going to be?", PAINT), ("when do the tomatoes get water?", TOMATOES), ("What's my boat called?", BOAT), ("Is Pixel a good name for a cat?", CATS), ("Should I ask my boss for a raise?", CARPENTER)])
def test_what_is_the_owners_is_found_by_its_words(text, fact):
    assert fact in learn.relevant_facts(FACTS, text)


def test_the_work_of_a_neighbour_is_not_the_owners():
    assert WELDER not in learn.relevant_facts(FACTS, "Should I ask my boss for a raise?")
    assert learn.relevant_facts(FACTS, "what does my neighbour Oskar do?")[0] == WELDER
    assert "The user's daughter is allergic to nuts." in learn.relevant_facts([*FACTS, "The user's daughter is allergic to nuts."], "Any ideas for dinner tonight?")


@pytest.mark.parametrize("n", [20, 100, 400])
def test_the_more_is_known_the_less_must_not_be_found(n):
    """What is near in meaning comes first, whatever else is known, and the prompt does not grow with it."""
    facts = [f for _s, f in memory_scale.others(n)]
    facts[n // 2:n // 2] = [BOAT, CATS]
    near = {f: 0.5 for f in facts} | {CATS: 0.74}
    found = learn.relevant_facts(facts, "which animals live in my house?", near)
    assert CATS in found and sum(map(len, found)) <= learn.ROOM
    everything = learn.relevant_facts(facts, "What do you know about me?")
    assert sum(map(len, everything)) <= learn.ALL_ROOM
    around = [f for f in facts if learn._OTHERS.match(f)]                               # the owner first: nobody else while something of theirs is left out
    assert around and (not set(everything) & set(around) or all(f in everything for f in facts if f not in around))


def test_a_fact_near_in_meaning_is_found_without_a_common_word_and_a_remark_gets_none(qapp, knows):  # noqa: F811
    knows.memory.add_memory(CATS, "semantic", status="accepted")
    knows.memory.add_memory(CARPENTER, "semantic", status="accepted")
    read_all(knows.s.meaning)
    assert past_turn.facts_near(knows.chat, "what are my pets called?")[CATS] > 0.7
    assert turn_prompt.facts_for(knows.chat, "what do I do for a living?")[1][0] == CARPENTER
    assert turn_prompt.facts_for(knows.chat, "The shop was closed when I got there.")[1] == []


def test_a_question_that_goes_on_keeps_the_facts_and_a_new_subject_does_not(knows):  # noqa: F811
    knows.memory.add_memory("The user lives in Porto.", "semantic", status="accepted")
    knows.chat.conversation.add("user", "What will the weather be like on Friday?", status="ok")
    assert turn_prompt.facts_for(knows.chat, "and on Saturday?")[1] == ["The user lives in Porto."]
    assert turn_prompt.facts_for(knows.chat, "How do magnets work?")[1] == []


def test_a_question_about_the_world_gets_no_earlier_talk(knows):  # noqa: F811
    assert past_turn.look(knows.chat, "What is oak used for?", "local") is None
    assert "too heavy" in past_turn.look(knows.chat, "which wood is my hull made of?", "local").words
