"""0.112: "show me X" without the word picture, a name out of Arnold's own reply, talk about its pictures, and a best guess that is called one."""
from __future__ import annotations

import pytest
from test_photo_requests import captions, look, page, talk, world  # noqa: F401 - the stand-in Wikipedia and the turn

from arnold.visual import finder, images, photos
from helpers import pump, wait_until


# -- a name out of its own reply -------------------------------------------------------------------------------------------
@pytest.mark.parametrize("reply", ["That's Mary Shelley \u2014 with an e before the y.", "It\u2019s Mary Shelley.", "Here's Mary Shelley, the novelist.", "She's Mary Shelley."])
def test_a_shortened_word_is_no_part_of_the_name(reply):
    assert images.person_in(reply) == "Mary Shelley"
    assert photos.read("can i see a picture of her? with a summary of her work", talk(("can you show me Mary Sheley?", reply))).subject == "Mary Shelley"


def test_a_name_with_an_apostrophe_stays_whole():
    assert images.person_in("Sinead O'Connor sang it.") == "Sinead O'Connor"


# -- talk about showing is no order ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "it seems the visual engine still struggles to show images from the web, don't you think?", "you have trouble finding pictures of people", "you are still bad at finding photos of buildings", "I wonder why you can't get images from the internet",
    "how do you find pictures of people?", "is it hard for you to find a photo of an animal?", "the engine sometimes gives me pictures of strangers", "show me images from the web", "voc\u00ea tem dificuldade para mostrar fotos da internet",
    "you are better at finding pictures of animals now"])
def test_talk_about_finding_pictures_orders_none(text):
    assert photos.read(text) is None and photos.thing(text) is None


def test_such_talk_is_told_what_the_last_look_did():
    missed = talk(("show me a picture of Mary Sheley", "I found none."))
    missed[1]["picture"] = {"subject": "That's Mary Shelley", "state": "none", "titles": [], "near": ["Mary Shelley"]}
    told = photos.about_looking("you still struggle with pictures, why?", missed)
    assert "\u201cThat's Mary Shelley\u201d" in told and "showed nothing" in told and "Mary Shelley" in told.split("near it were")[1]
    assert photos.about_looking("you still struggle with dates", missed) == "" == photos.about_looking("you struggle with pictures", [])


# -- "show me X" -----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, subject, rest", [
    ("can you show me Mary Shelley?", "Mary Shelley", ""), ("show me marie curie", "marie curie", ""), ("show me the Eiffel Tower please", "the Eiffel Tower", ""), ("let me see the Golden Gate Bridge", "the Golden Gate Bridge", ""),
    ("I want to see a pangolin", "a pangolin", ""), ("me mostra o Cristo Redentor", "o Cristo Redentor", ""), ("show me Ada Lovelace and tell me what she did", "Ada Lovelace", "tell me what she did"),
    ("can you show me Mary Shelley? What did she write?", "Mary Shelley", "What did she write?")])
def test_what_show_me_may_mean(text, subject, rest):
    wish = photos.thing(text)
    assert wish is not None and wish.thing and wish.subject.removeprefix("the ") == subject.removeprefix("the ") and wish.rest == rest


@pytest.mark.parametrize("text", ["show me how it works", "show me the difference between a fox and a wolf", "show me my notes", "show me something cool", "show me more", "show me an example", "show me what you can do", "show me the code", "don't show me spiders",
                                  "show me a picture of a fox", "I will show you Paris", "show me your eye", "show me a map of Lisbon", "I see a red door", "let me see", "show me 42", "show me the steps", "the show must go on"])
def test_what_show_me_never_means(text):
    assert photos.thing(text) is None


def test_him_after_show_me_is_whom_the_talk_was_about():
    before = talk(("who wrote Frankenstein?", "Mary Shelley wrote it in 1818."))
    assert photos.thing("show me her", before).subject == "Mary Shelley" and photos.thing("show me her", []) is None


@pytest.mark.parametrize("about, seen", [("English writer (1797\u20131851)", True), ("City in Portugal", True), ("Species of mammal", True), ("Brazilian footballer (born 1992)", True), ("Tower in Paris, France", True),
                                         ("Organ found in humans and other animals", False), ("General-purpose programming language", False), ("Number divisible only by 1 and itself", False), ("1939\u20131945 global conflict", False), ("", False)])
def test_only_what_a_camera_can_see_is_taken(about, seen):
    wish = photos.Wish("look", "x", thing=True)
    assert photos.takes(wish, finder.Found("shown", "x", "X", about, b"1")) is seen
    assert not photos.takes(wish, finder.Found("none", "x")) and not photos.takes(wish, finder.Found("bare", "x", "X", about))


# -- the best guess --------------------------------------------------------------------------------------------------------
def test_the_nearest_name_is_shown_and_called_a_guess():
    found, _ = look("Marei Curie", near=[page("Marie Curie"), page("Maria Curie-Sk\u0142odowska University", 2), page("Marie Currie", 3)])
    assert (found.state, found.title, found.guess, found.near[0]) == ("shown", "Marie Curie", True, "Marie Currie")
    wish = photos.Wish("look", "Marei Curie")
    assert "My guess: **Marie Curie**" in photos.words_for(wish, found) and "Meu palpite" in photos.words_for(wish, found, True)
    assert "It is a guess" in photos.note_for(wish, found) and found.record()["guess"]


def test_what_is_sure_is_no_guess():
    found, _ = look("Franz Kafca", near=[page("Franz Kafka")])
    assert found.respelled and not found.guess and "guess" not in found.record()


@pytest.mark.parametrize("subject, title", [("Ada Lovelorne Smith", "Ada Lovelace"), ("Zorblat Quinn", "Anthony Quinn"), ("Maria Silva", "Mario Salieri")])
def test_a_stranger_is_not_even_a_guess(subject, title):
    found, asked = look(subject, near=[page(title)], search=[page(title)])
    assert found.state == "none" and not any("upload" in u for u in asked)


def test_a_wrong_guess_is_not_shown_twice():
    found, _ = look("Marei Curie", avoid=("Marie Curie",), near=[page("Marie Curie"), page("Marie Currie", 2)])
    assert found.title == "Marie Currie" and found.guess


# -- in a turn -------------------------------------------------------------------------------------------------------------
def test_show_me_somebody_brings_the_picture_and_no_drawing(world):  # noqa: F811
    reply = world.say("can you show me Frida Kahlo?")
    assert captions(reply) == ["Frida Kahlo: Mexican painter"] or captions(reply)[0].startswith("Frida Kahlo")
    assert world.server.posts() == [] and "Here is Frida Kahlo" in reply["content"]


def test_show_me_what_cannot_be_seen_goes_on_as_before(world):  # noqa: F811
    world.server.script = ["Calm is a state of mind.", "none"]
    reply = world.say("show me calm")
    assert world.looked and "picture" not in reply and not captions(reply) and world.server.posts()
    assert [m["role"] for m in world.chat.conversation.messages].count("user") == 1


def test_with_the_web_off_nobody_is_asked(world):  # noqa: F811
    world.s.web_search = False
    world.server.script = ["A painter.", "none"]
    world.say("can you show me Frida Kahlo?")
    assert world.looked == []


def test_stop_while_it_looks_leaves_the_message_unsent(qapp, world, monkeypatch):  # noqa: F811
    import threading
    hold = threading.Event()
    monkeypatch.setattr(finder, "find", lambda *a, **k: (hold.wait(5), finder.Found("shown", "x", "Frida Kahlo", "Mexican painter", b""))[1])
    assert world.chat.send("can you show me Frida Kahlo?") and world.chat.busy
    world.chat.stop()
    hold.set()
    assert not world.chat.busy
    pump(qapp, 0.3)
    assert [(m["role"], m["status"]) for m in world.chat.conversation.messages] == [("user", "unsent")]


def test_the_other_names_can_be_clicked(qapp, world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(finder, "find", lambda subject, *a, **k: finder.Found("none", subject, near=["Franz Kafka", "Franz Liszt"]))
    reply = world.say("show me a picture of Franzl")
    assert [i["say"] for i in reply["picks"]["items"]] == ["Show me a picture of Franz Kafka", "Show me a picture of Franz Liszt"]
