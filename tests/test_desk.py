"""Where Arnold stands and what comes next are told from its record, at once (``record/desk.py``), and the small mind has the same on a card."""
from __future__ import annotations

import re

import pytest
from test_record import lib, turn, world  # noqa: F401 - the fixtures of the turn

from arnold import turn_prompt
from arnold.core import about
from arnold.cortex import guard, prompts
from arnold.record import ahead, complete, desk, news, speak, story
from arnold.visual import sets
from arnold.visual.spec import checked_proposal

ONE = """show me the update|what's the update?|show me the lastest updats|tell me about the new update|what is in this update?|explain the update|is there any update?|did you get an update?|what did the update bring?|me mostra a atualização|
show me your newest update|qual foi a atualização?|what did you get in the last update?|i want to see the update|new update?|explain your latest verison"""
STAND = """where do you stand?|what stage are you in?|how far along are you?|what's your current status?|how is your development going?|what are the main iterations of your development so far?|what were your major milestones?|em que fase você está?|
como anda o seu desenvolvimento?|what is the current state of your development?|where are you now in your development?|status report on yourself please|what is the current state of arnold's development, the main past versions and the next steps?"""
NEXT = """what's next for you?|what are your next steps?|show me your roadmap|what is the next update?|what are you going to get next?|quais são os seus próximos passos?|o que vem a seguir para você?|what will come in the next version?|what are your next stages?"""
NEITHER = """what are the next steps?|what's next?|give me an update on the project|show me the update on my notes|thanks for the update|can you update my notes?|i have an update for you|update the note|what is the status of my order?|what stage is the moon in?|
how is the development of the vaccine going?|what are the main stages of sleep?|where do you stand on abortion?|what is the state of california?|ok, update|we got an update|what is the next version of windows?|what phase is the project in?|why did you update?|
what are the next steps of the recipe?|you are the best|the update broke my computer|how are you?|what are my chances?|why do you need a roadmap with so many stages?|what do you think of your next version?"""


def each(words: str) -> list[str]:
    return [w.strip() for w in words.split("|")]


@pytest.mark.parametrize("text, what", [*((t, desk.NEW) for t in each(ONE)), *((t, desk.STAND) for t in each(STAND)), *((t, desk.NEXT) for t in each(NEXT))])
def test_a_direct_question_about_arnold_is_known_as_one(text, what):
    found = desk.asked(text)
    assert found is not None and found.what == what, text
    assert speak.subject(text) == text                       # what is said next goes on about Arnold


@pytest.mark.parametrize("text", each(NEITHER))
def test_what_is_about_something_else_is_left_alone(text):
    assert desk.asked(text) is None, text


def test_what_comes_next_right_after_arnold_was_the_subject():
    assert desk.asked("and what's next?", None, True) == desk.Ask(desk.NEXT) and desk.asked("and what's next?") is None


def test_the_update_is_the_one_that_runs_now():
    """The newest one in full, not the weightiest of the last four ("show me the updates", half an hour after 0.117 was greeted, told 0.116)."""
    for since in ((about.VERSION, "2027-01-01T08:00:00+00:00"), (about.CHANGELOG[3][0], "2026-12-31T20:00:00+00:00")):
        assert desk.tell(desk.asked("show me the update"), "show me the update", since).main == about.VERSION
    still = desk.tell(desk.asked("show me the updates"), "show me the updates", (about.VERSION, "2027-01-01T08:00:00+00:00"))
    assert still.main == about.VERSION and "Nothing new since we last spoke" in still.words and "Also new" not in still.words


def test_a_day_is_that_day_west_of_greenwich_too():
    assert news.day("2027-01-01", False) == "1 January" and news.day("2027-01-01", True) == "1 de janeiro"


def test_where_it_stands_is_told_from_the_record():
    told = desk.tell(desk.Ask(desk.STAND), "where do you stand?")
    assert about.VERSION in told.words and all(name in told.words for name, _w in ahead.SOON) and all(name in told.words for name, _ids in story.AGES)
    assert [p["label"] for p in told.picks["items"]] == [v for v, _d, _n in about.CHANGELOG[1:4]]
    assert checked_proposal(told.spec) == told.spec and [v["title"] for v in sets.views(told.spec)][:2] == [story.timeline()["title"], ahead.plan()["title"]]
    nxt = desk.tell(desk.Ask(desk.NEXT), "what's next for you?")
    assert all(name in nxt.words for name, _w in ahead.SOON) and all(name in nxt.words for _s, name, _w in ahead.STAGES) and nxt.spec["kind"] == "timeline"
    assert "em inglês" in desk.tell(desk.Ask(desk.NEXT), "quais são os seus próximos passos?").words


def test_no_model_is_asked_where_it_stands(qapp, world):  # noqa: F811
    assert turn(qapp, world, "what stage are you in?") == []
    assert turn(qapp, world, "and what comes next?") == []
    assert ahead.SOON[0][0] in world.chat.conversation.messages[-1]["content"]


# -- the small mind ----------------------------------------------------------------------------------------------------
def test_the_card_has_the_way_the_state_and_the_next_steps():
    card = desk.card()
    assert len(card) <= desk.CARD_ROOM and about.VERSION in card and all(name in card for name, _w in ahead.SOON) and [m[1] for m in about.MILESTONES if m[3] == "done"][-1] in card
    assert all(v in card for v, _d, _n in about.CHANGELOG[:4])


def test_the_small_mind_is_given_the_card_in_front_of_its_guess():
    said = prompts.take_messages(prompts.voice("Arnold", 70, "", "", [], stands=desk.card()), "how do tides work?", "thinking")
    assert about.VERSION in said[0]["content"] and "do not mention it" in said[0]["content"]
    assert about.VERSION not in prompts.voice("Arnold", 70, "", "", [])


def test_the_big_mind_knows_what_is_worked_on():
    assert all(name in about.brief() for name, _w in ahead.SOON) and len(about.brief()) <= about.BRIEF_BUDGET


def test_a_version_is_not_finished_before_the_next_steps_were_looked_at(monkeypatch):
    monkeypatch.setattr(ahead, "SOON_FOR", "0.01")
    assert any("SOON" in x for x in complete.missing(about.VERSION)) and not any("SOON" in x for x in complete.missing("0.117" if about.VERSION != "0.117" else "0.116"))
    assert 2 <= len(ahead.SOON) <= 4 and all(len(name) <= 30 and len(what) <= 160 for name, what in ahead.SOON)


@pytest.mark.parametrize("line", ["I'm sorry, but as a text-based model, I don't have the capability to draw a graph. But let me have a proper look.", "I don't have any means to show pictures, I think. Let me check.", "I do not have the capacity to display it, probably. Let me look."])
def test_it_never_says_that_it_cannot_draw(line):
    assert guard.take(line, "show me the update", "Arnold", "visual") == ""


# -- "why did you not say so at once?" ---------------------------------------------------------------------------------
TALK = [{"role": "user", "content": "show me the changes"}, {"role": "assistant", "content": "I drew a graph.", "backend": "Local", "opener": "My first guess", "route": {"by": "model", "first_word_s": 23.6, "record": False}},
        {"role": "user", "content": "show me the updates"}, {"role": "assistant", "content": "Here they are.", "backend": "Arnold (local)"}]


@pytest.mark.parametrize("text", ["why didnt you gave me that answer at the start?", "why didn't you say that before?", "how come your first answer was so slow?", "why was your answer wrong?", "por que você não falou isso antes?"])
def test_it_is_told_how_its_replies_came_about(text):
    note = turn_prompt.came_about(TALK, text)
    assert "24 s" in note and "small model had said a guess" in note and "no model wrote it" in note and "Do not invent" in note


@pytest.mark.parametrize("text", ["why is the sky blue?", "why did she say that?", "why did the first world war begin?", "what did you say?", "why do birds answer each other?"])
def test_other_whys_get_no_such_note(text):
    assert turn_prompt.came_about(TALK, text) == ""


def test_nothing_private_on_the_card():
    assert not re.search(r"@|https?:|\\Users\\", desk.card())
