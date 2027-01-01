"""What the owner corrects is corrected (0.116). A favourite was learned only where the sentence began with it, and a told fact never took the
place of an older one: Arnold said "got it" and kept both. Everything told here is invented."""
from __future__ import annotations

import json

import pytest
from helpers import wait_until

from arnold.core import learn
from arnold.core.memory import MemoryStore, holds_now
from arnold.knowledge import mend
from test_cortex_chat import cortex_server, world  # noqa: F401
from test_knowledge_mind import known, vault  # noqa: F401
from test_orders import turn, window  # noqa: F401


@pytest.fixture
def store(tmp_path):
    s = MemoryStore(tmp_path / "brain.db")
    yield s
    s.close()


def now(store):
    return [m["text"] for m in store.memories(("accepted",)) if m["kind"] == "semantic"]


@pytest.mark.parametrize("text, fact", [
    ("my favorite drink is lemonade", "The user's favorite drink is lemonade."),
    ("i actualy lied, my favorite drink is ginger beer", "The user's favorite drink is ginger beer."),
    ("I lied. My favourite drink is ginger beer.", "The user's favourite drink is ginger beer."),
    ("no wait, I was joking, my real favorite drink is ginger beer", "The user's favorite drink is ginger beer."),
    ("I lied about my favorite drink, it's ginger beer", "The user's favorite drink is ginger beer."),
    ("I changed my mind, my favorite drink is now ginger beer", "The user's favorite drink is ginger beer."),
    ("my favorite drink is not lemonade but ginger beer", "The user's favorite drink is ginger beer."),
    ("my favorite drink isn't lemonade, it's ginger beer", "The user's favorite drink is ginger beer."),
    ("my favirute drink is ginger beer", "The user's favorite drink is ginger beer."),
    ("my favorite drink is ginger beer, not lemonade", "The user's favorite drink is ginger beer."),
    ("actually my favorite drink is ginger beer instead of lemonade", "The user's favorite drink is ginger beer."),
    ("na verdade minha bebida favorita \u00e9 o mate, n\u00e3o o caf\u00e9", "A bebida favorita do usu\u00e1rio \u00e9 o mate."),
    ("my favorite film is Forget Me Not", "The user's favorite film is Forget Me Not."),
    ("ginger beer is my favorite drink", "The user's favorite drink is ginger beer."),
    ("i LOVE lemonade, it is my favorite drink.", "The user's favorite drink is lemonade."),
    ("minha bebida favorita é guaraná", "A bebida favorita do usuário é guaraná."),
    ("na verdade eu menti, minha bebida favorita é guaraná", "A bebida favorita do usuário é guaraná."),
    ("guaraná é a minha bebida preferida", "A bebida favorita do usuário é guaraná."),
])
def test_a_favourite_is_learned_however_it_is_said(text, fact):
    assert learn.extract(text)["facts"] == [fact]


@pytest.mark.parametrize("text", [
    "what is my favorite drink?", "do you remember my favorite drink", "is ginger beer my favorite drink?", "that is my favorite part", "this one is my favorite drink",
    "I lied to my boss about the report", "my sister says her favorite drink is cocoa", "I was wrong about the equation", "if my favorite drink is cocoa, what would you cook?",
    "draw my favorite drink", "my favorite is the second one", "it was my favorite film for years, tell me about its director"])
def test_what_says_no_favourite_teaches_none(text):
    assert learn.extract(text)["facts"] == []


def test_the_new_answer_takes_the_place_of_the_old_one(store):
    learn.learn(store, "i LOVE lemonade, it is my favorite drink.")
    changes = learn.learn(store, "i actualy lied, my favorite drink is ginger beer")
    assert [c["action"] for c in changes] == ["replaced"] and "lemonade" in changes[0]["old"]
    assert now(store) == ["The user's favorite drink is ginger beer."]           # a lie was never so: no "before that"
    assert "lemonade" in store.memories(("superseded",))[0]["text"]              # and it can still be looked up


def test_what_changed_says_what_it_was_before(store):
    learn.learn(store, "My favorite drink is lemonade.")
    learn.learn(store, "My favorite drink is cocoa.")
    learn.learn(store, "My favorite drink is ginger beer.")
    assert now(store) == ["The user's favorite drink is ginger beer. (Before: The user's favorite drink is cocoa.)"]
    assert learn.learn(store, "My favorite drink is ginger beer.") == []         # said again: nothing new


def test_an_old_memory_in_the_owners_own_words_is_the_same_favourite(store):
    """Up to 0.115 "I love X, they are my favorite Y" was kept as it was typed, slips and all."""
    store.add_memory("The user likes lemons, they are my favorite froit.", status="accepted", origin="auto")
    learn.learn(store, "i lied, my favorite fruit is quinces")
    assert now(store) == ["The user's favorite fruit is quinces."]


@pytest.mark.parametrize("first, second, left", [
    ("My favorite drink is cocoa.", "My favorite book is Momo.", 2), ("My favorite film is Alien.", "My favorite film director is Varda.", 2),
    ("I live in Porto.", "I live in Lisbon.", 1), ("I live in Porto.", "I live in a small flat.", 2), ("My name is Ana.", "My name is Anna.", 1),
    ("My dog is called Rex.", "My dog is called Bea.", 2), ("My dog is called Rex.", "I was wrong, my dog is called Bea.", 1),
    ("I like tea.", "I like cocoa.", 2), ("I work at the harbour.", "I work at the market.", 2), ("My birthday is 3 May.", "My birthday is 4 May.", 1)])
def test_only_what_has_one_answer_is_replaced(store, first, second, left):
    learn.learn(store, first)
    learn.learn(store, second)
    assert len(now(store)) == left


def test_a_favourite_that_is_denied_goes(store):
    learn.learn(store, "My favorite drink is cocoa.")
    assert learn.learn(store, "my favorite drink is not cocoa")[0]["action"] == "forgot"
    assert now(store) == [] and learn.learn(store, "my favorite drink is not tea") == []


def test_the_reply_knows_what_was_done(store):
    learn.learn(store, "My favorite drink is cocoa.")
    told = learn.saved_note(learn.learn(store, "I lied, my favorite drink is tea."))
    assert "favorite drink is tea" in told and "in place of" in told
    assert learn.nothing_saved("i lied, my dog hates the snow") and not learn.nothing_saved("I was wrong about the equation") and not learn.nothing_saved("hello")


def test_learned_before_the_reply_and_linked_after_it(store):
    learn.learn(store, "My favorite drink is cocoa.")
    learn.learn(store, "I prefer tea now. My favorite drink is tea.", None)
    event = store.append_event("chat.user", "I prefer tea now. My favorite drink is tea.", conversation_id="c")
    assert learn.learn(store, "I prefer tea now. My favorite drink is tea.", event, link_only=True) == []
    mine = next(m for m in store.memories() if "drink" in m["text"])
    assert store.memory(mine["id"])["sources"] == [event] and holds_now(mine["text"]) == "The user's favorite drink is tea."


@pytest.mark.parametrize("text", ["I like the one about the lighthouse, tell me more about it", "i like the second one", "I love that one"])
def test_liking_one_of_arnolds_proposals_is_no_taste(text):
    assert learn.extract(text)["facts"] == []


# -- the owner's own notes ---------------------------------------------------------------------------------------------
TASTES = ("---\ntype: interests\n---\n# Tastes\n- Favorite drink: cocoa\n- **Favorite color:** green\n- Plays the cello.\n\n## Noted by Arnold\n"
          "- The user likes cocoa, it is my favorite drink. *(told in conversation, 2026-12-29)*\n")


@pytest.fixture
def mind(world, known, vault):  # noqa: F811
    world.s.knowledge = known
    known.config = world.s.config
    world.s.config.set("visual.mode", "off")
    known.create("Tastes", text=TASTES)
    known.create("Party", text="# Party\nThe user's favorite drink is cocoa, so bring a pot. Cocoa for the guests too.\n")
    return world


def read(vault, name):  # noqa: F811
    return (vault / f"{name}.md").read_text(encoding="utf-8")


def test_the_lines_that_still_say_the_old_thing_are_found_and_keep_their_wording(mind, known):
    found = {p.line: p.new for p in mend.find(known.index, "The user's favorite drink is ginger beer.", "The user likes cocoa, it is my favorite drink.")}
    assert found["Favorite drink: cocoa"] == "Favorite drink: ginger beer"
    assert found["The user likes cocoa, it is my favorite drink. *(told in conversation, 2026-12-29)*"].startswith("The user likes ginger beer, it is my favorite drink.")
    assert not any("color" in line or "cello" in line for line in found)
    assert mend.find(known.index, "The user's favorite color is green.") == [] and mend.find(known.index, "The user likes tea.") == []


def test_a_correction_asks_before_it_touches_the_notes_and_one_yes_changes_all(qapp, mind, vault):  # noqa: F811
    learn.learn(mind.s.memory, "My favorite drink is cocoa.")
    before = read(vault, "Tastes"), read(vault, "Party")
    reply = turn(qapp, mind, "i actualy lied, my favorite drink is ginger beer")
    assert reply["offer"] == "mend" and {p[0] for p in reply["mend"]["places"]} == {"Tastes.md", "Party.md"}
    assert (read(vault, "Tastes"), read(vault, "Party")) == before                         # nothing without a yes
    sent = json.dumps(mind.model.posts()[-1]["payload"])
    assert "without a yes" in sent and "Party" not in sent                                 # an online model may answer: no name of a note
    assert now(mind.s.memory) == ["The user's favorite drink is ginger beer."]
    asked_before = len(mind.model.posts())
    done = turn(qapp, mind, "yes please")
    assert len(mind.model.posts()) == asked_before and "Tastes" in done["content"] and done["knowledge"]
    assert "cocoa" not in read(vault, "Tastes") and "- Favorite drink: ginger beer\n" in read(vault, "Tastes") and "- Plays the cello." in read(vault, "Tastes")
    assert "favorite drink is ginger beer" in read(vault, "Party") and mind.s.knowledge.proposals() == []
    assert mind.s.knowledge.files.versions("Tastes.md")


def test_the_button_says_yes_and_another_message_leaves_it_waiting(qapp, mind, vault):  # noqa: F811
    first = turn(qapp, mind, "my favorite drink is ginger beer")
    turn(qapp, mind, "how do magnets work?")
    assert "offer" not in first and "mend" not in first and "cocoa" in read(vault, "Tastes")
    waiting = mind.s.knowledge.proposals()
    assert [p["verdict"] for p in waiting] == ["mend"]
    mind.s.knowledge.accept(waiting[0]["id"])                                              # from the page Review
    assert "cocoa" not in read(vault, "Tastes")
    again = turn(qapp, mind, "I lied, my favorite drink is tea")
    mind.chat.take_offer(again["id"])
    assert wait_until(qapp, lambda: not mind.chat.busy, 10) and "Favorite drink: tea" in read(vault, "Tastes")


def test_a_yes_to_something_else_changes_no_note(qapp, mind, vault):  # noqa: F811
    turn(qapp, mind, "my favorite drink is ginger beer")
    turn(qapp, mind, "what goes well with it?")
    turn(qapp, mind, "yes please")
    assert "cocoa" in read(vault, "Tastes")


def test_a_line_that_was_changed_meanwhile_is_left_alone(mind, known, vault):
    places = mend.find(known.index, "The user's favorite drink is tea.")
    asked = known.propose_mend("The user's favorite drink is tea.", places)
    old = known.read("Tastes.md")
    known.write("Tastes.md", old.text.replace("Favorite drink: cocoa", "Favorite drink: milk"), old.digest)
    known.mend(asked["id"])
    assert "Favorite drink: milk" in read(vault, "Tastes") and "favorite drink is tea" in read(vault, "Party")


@pytest.mark.parametrize("text, yes", [("yes", True), ("Yes, please.", True), ("sure, change them", True), ("sim, muda minhas notas", True), ("yes, change my notes", True), ("ok do it", True), ("pode mudar", True),
                                       ("yes, but tell me first what they say", False), ("no", False), ("change the subject", False), ("okay, what about tea?", False), ("", False), ("don't", False), ("yes, and draw a cup", False)])
def test_what_counts_as_a_yes(text, yes):
    assert mend.says_yes(text) is yes


def test_the_button_names_the_note(qapp, window):  # noqa: F811
    from arnold.ui.chat_page import ChatPage

    window.chat.conversation.add("user", "my favorite drink is tea", status="ok")
    said = window.chat.conversation.add("assistant", "Tea it is.", status="ok", offer="mend", mend={"id": "x", "places": [["Tastes.md", "Favorite drink: cocoa", "Favorite drink: tea"]]})
    window.chat._save()
    shown = ChatPage(window.s)
    button = shown._bubbles[said["id"]].offer
    assert button.text() == "Change it in \u201cTastes\u201d" and not button.isHidden() and "cocoa" in button.toolTip() and "tea" in button.toolTip()
    shown.deleteLater()


def test_a_deleted_chat_takes_its_question_along(mind, known):
    known.propose_mend("The user's favorite drink is tea.", mend.find(known.index, "The user's favorite drink is tea."), "chat-1")
    assert known.forget_source("chat-1") == 1 and known.proposals() == []
