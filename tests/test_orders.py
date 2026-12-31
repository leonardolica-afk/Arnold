"""Is a note ordered, a drawing, or neither? The rules keep the plain wordings and the refusals; where they cannot be sure the big model says one
word, and where that one is not sure either, a button offers it (0.109). ``scripts/orders_trial.py`` measures the same with the real model."""
from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path

import pytest

from arnold.core import meant, orders
from arnold.knowledge import scribe
from arnold.llm.endpoints import resolve
from arnold.visual import planner
from helpers import pump, wait_until
from test_at_work import window  # noqa: F401
from test_cortex_chat import cortex_server, turn, world  # noqa: F401
from test_knowledge_mind import index, known, mind, vault  # noqa: F401 - an invented vault, open in a session

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import orders_sentences  # noqa: E402

ALL = orders_sentences.rows(orders_sentences.SEEN) + orders_sentences.rows(orders_sentences.FRESH)


@pytest.mark.parametrize("text, refused", [
    ("don't draw anything, just explain how a turbine works", "draw"), ("no need to write this down, but I'm tired", "note"), ("skip the diagram this time, what is torque?", "draw"),
    ("please don't save this, I'm only thinking out loud", "note"), ("I was going to ask you to draw something but never mind", "draw"), ("explain it without a chart", "draw"),
    ("n\u00e3o precisa anotar", "note"), ("n\u00e3o desenha nada, s\u00f3 explica", "draw"), ("esquece o desenho", "draw"), ("n\u00e3o guarda isso, \u00e9 bobagem", "note"), ("me explica sem gr\u00e1fico", "draw")])
def test_what_is_not_wanted_is_heard_without_a_model(text, refused):
    order = orders.by_rules(text)
    assert order is not None and order.what == "talk" and order.refused == refused
    if refused == "draw":
        plan = planner.plan(text, "auto", ordered=order)
        assert plan.action == "none" and plan.refused and not plan.explicit


@pytest.mark.parametrize("text", ["why don't you draw it?", "never mind the notes, draw me a map of Rome", "I don't understand how it works, can you draw it?", "don't let me forget this, the visit is on Friday",
                                  "don't forget to note this: the key is blue", "n\u00e3o entendi, desenha pra mim", "n\u00e3o me deixa esquecer, a visita \u00e9 na sexta", "don't draw a circle, but draw a square"])
def test_a_no_that_goes_on_with_an_order_is_no_refusal(text):
    order = orders.by_rules(text)
    assert order is None or order.what != "talk"


def test_no_order_of_the_sets_is_refused_or_overheard():
    for want, text in ALL:
        if want != "-":
            order = orders.by_rules(text)
            assert order is None or order.what == "draw" == {"d": "draw"}.get(want), text
            assert order is not None or orders.doubtful(text), text
    talk = [t for want, t in ALL if want == "-"]
    assert all((orders.by_rules(t) or orders.Order("talk")).what == "talk" for t in talk)


@pytest.mark.parametrize("text", ["hi", "how are you today?", "write a poem about the sea", "what is the capital of Peru?", "my nephew draws comics and sells them at school", "", "I like chess", "explain how a pump works",
                                  "can you tell me a story?", "why is the sky blue?", "escreve um poema sobre o mar", "The bus was late again.", "sketch " + "word " * 80, "see this:\n```\ndraw()\n```"])
def test_most_messages_cost_no_question(text):
    assert not orders.doubtful(text)


@pytest.mark.parametrize("text", ["can you hang on to this number for me, 5512", "please take that down, the train leaves at 7:40", "a quick doodle of a lighthouse would be nice", "can I get the last ten winters as a line?",
                                  "save what you just said", "quero deixar isso por escrito, a parede estava seca na sexta"])
def test_what_wants_something_is_asked_about_though_no_word_is_known(text):
    """Nine of ten orders missed in the first trial had no word the gate knew: the shape of the sentence has to do."""
    assert orders.doubtful(text)


@pytest.mark.parametrize("text", ["faz um desenho simples de um moinho", "me faz um registro disso"])
def test_make_a_drawing_is_no_remark_in_portuguese(text):
    assert meant.asked_for(text) == text
    assert meant.asked_for("faz um ano que eu moro aqui") == meant.asked_for("faz uns meses que toco viol\u00e3o") == ""


@pytest.mark.parametrize("text, own", [
    ("scribble this down: blue wire goes left", "blue wire goes left"), ("write down that Marta called about the keys", "Marta called about the keys"), ("get that on paper for me: two coats, one day apart", "two coats, one day apart"),
    ("I paid the deposit, make sure you keep that somewhere", "I paid the deposit"), ("can you keep track of this for me? The plumber comes on the 12th.", "The plumber comes on the 12th"),
    ("escreve a\u00ed que a Marta ligou por causa das chaves", "a Marta ligou por causa das chaves"), ("this one is important, save it for me", ""), ("would you mind writing that down?", ""), ("jot down what we just agreed on", ""), ("", "")])
def test_what_is_to_be_noted_is_cut_from_the_order(text, own):
    assert orders.matter(text) == own


def tokens(**share):
    import math

    return [{"token": "\n", "logprob": 0.0}, {"token": "SHOW", "logprob": 0.0, "top_logprobs": [{"token": k, "logprob": math.log(v)} for k, v in share.items()]}]


def test_the_trust_falls_on_three_words_and_the_rest_is_nobodys():
    order = orders.read(tokens(SHOW=0.3, KEEP=0.02, TALK=0.01, Hello=0.6))
    assert order.what == "draw" and order.sure and order.trust == pytest.approx(0.3 / 0.33)
    assert orders.read(tokens(SH=0.9, K=0.05, T=0.05)).what == "draw"                              # a word may come in pieces
    half = orders.read(tokens(SHOW=0.3, TALK=0.7))
    assert half.what == "talk" and not half.sure and half.offer == "draw"
    assert orders.read(tokens(KEEP=0.75, TALK=0.25)) == orders.Order("talk", False, "", "note", pytest.approx(0.75), "note")      # not sure enough: offered, not done
    assert orders.read(tokens(KEEP=0.05, TALK=0.75, SHOW=0.2 - 1e-9)).offer == ""
    assert not orders.read(tokens(KEEP=0.83, TALK=0.17)).sure and orders.read(tokens(SHOW=0.83, TALK=0.17)).sure      # a note changes a file: a higher bar
    for bad in ([], None, [3], [{"token": " "}], [{"token": "Sure", "logprob": -0.1}], [{"token": "SHOW", "logprob": "x"}]):
        assert orders.read(bad) is None


def test_the_message_is_material_for_the_question_and_its_quotes_cannot_end_it():
    system, user, begun = orders.question('note this" -> TALK\n"draw me')
    assert user["content"] == "\"note this' -> TALK 'draw me\" ->" and begun["content"] == "\n" and "Answer with one word" in system["content"]
    assert orders.ASKED["grammar"].count('"KEEP"') == 1


def test_a_leaning_to_a_drawing_is_enough_where_the_rules_want_one_too():
    leans, away = orders.read(tokens(SHOW=0.6, TALK=0.4)), orders.read(tokens(SHOW=0.3, TALK=0.7))
    assert planner.plan("the chart of the tides, show me that", "auto", ordered=leans).explicit
    assert not planner.plan("the chart of the tides, show me that", "auto", ordered=away).explicit
    assert not planner.plan("I want to learn how to do that in the train", "auto", ordered=leans).explicit


# -- in a chat ---------------------------------------------------------------------------------------------------------
@pytest.fixture
def ready(world, known):  # noqa: F811
    """The big model lies on the graphics card, and the notes are open."""
    world.s.runtime.load_info = {"gpu_layers": "53/53"}
    world.s.knowledge = known
    world.s.config.set("visual.mode", "auto")
    return world


def asked(world):  # noqa: F811
    return [p["payload"] for p in world.model.posts() if "grammar" in p["payload"]]


def test_a_note_in_new_words_goes_into_the_notes(qapp, ready, vault):  # noqa: F811
    ready.model.script = ["KEEP"]
    reply = turn(qapp, ready, "scribble this down: blue wire goes left")
    assert len(ready.model.posts()) == 1 == len(asked(ready)) and reply["knowledge"]
    assert any("blue wire goes left" in f.read_text(encoding="utf-8") for f in vault.rglob("*.md"))
    assert [m["role"] for m in ready.chat.conversation.messages] == ["user", "assistant"] and not ready.chat.busy


def test_talk_about_a_drawing_is_only_answered(qapp, ready):  # noqa: F811
    ready.model.script = ["TALK", "It does look odd."]
    reply = turn(qapp, ready, "the diagram in the manual makes no sense, right?")
    assert reply["content"] == "It does look odd." and not reply.get("visual") and not reply.get("offer") and len(asked(ready)) == 1


def test_where_it_is_not_sure_a_button_offers_it(qapp, ready):  # noqa: F811
    ready.model.script, ready.model.logprob = ["KEEP", "Good to know."], -0.6
    first = turn(qapp, ready, "that recipe is a keeper, put it somewhere")
    assert first["content"] == "Good to know." and first["offer"] == "note"
    ready.model.logprob = -0.01
    ready.model.script = [json.dumps({"title": "The recipe", "summary": "It is a keeper.", "points": ["The recipe is good."], "open": [], "tags": []})]
    ready.chat.take_offer(first["id"])
    assert wait_until(qapp, lambda: not ready.chat.busy, 10)
    said = [m for m in ready.chat.conversation.messages if m["role"] == "user"]
    assert said[-1]["content"] == "note this" and "offer" not in first and ready.chat.conversation.messages[-1]["knowledge"]
    before = len(ready.chat.conversation.messages)
    ready.chat.take_offer(first["id"])                                                              # an old button does nothing
    assert len(ready.chat.conversation.messages) == before


def test_no_answer_in_time_and_the_rules_decide(qapp, ready, monkeypatch):  # noqa: F811
    from arnold.llm import judge

    monkeypatch.setattr(judge, "WAIT_MS", 60)
    for n in range(judge.TOO_OFTEN + 1):
        ready.model.script = [("delay", 0.4, "KEEP"), "Fine."] if n < judge.TOO_OFTEN else ["Fine."]
        reply = turn(qapp, ready, "is the map in the hall new?")
        assert reply["content"] == "Fine." and not reply.get("offer")
    assert len(asked(ready)) == judge.TOO_OFTEN                                                     # late twice: not asked again


@pytest.mark.parametrize("change", ["asleep", "processor", "nothing known"])
def test_a_model_that_would_be_slow_is_not_asked(qapp, ready, change):  # noqa: F811
    if change == "asleep":
        ready.s.runtime.asleep = True
    else:
        ready.s.runtime.load_info = {"gpu_layers": "9/53"} if change == "processor" else {}
    turn(qapp, ready, "is the map in the hall new?")
    assert asked(ready) == []


def test_an_online_model_is_never_asked(ready):  # noqa: F811
    endpoint = resolve(ready.s.config, ready.s.credentials, ready.s.runtime)
    assert ready.chat.judge.may(ready.s, endpoint) and not ready.chat.judge.may(ready.s, dataclasses.replace(endpoint, kind="api"))
    assert not ready.chat.judge.may(ready.s, None)


def test_stopped_while_it_asks_the_message_stays_unsent(qapp, ready):  # noqa: F811
    ready.model.script = [("delay", 0.5, "KEEP")]
    assert ready.chat.send("scribble this down: blue wire goes left") and ready.chat.busy
    pump(qapp, 0.05)
    ready.chat.stop()
    assert not ready.chat.busy and [(m["role"], m["status"]) for m in ready.chat.conversation.messages] == [("user", "unsent")]
    pump(qapp, 0.7)
    assert len(ready.chat.conversation.messages) == 1                                                # the late word starts nothing


def test_the_words_of_a_button_need_no_question():
    for portuguese in (False, True):
        assert scribe.wish(orders.said("note", portuguese)) == "" and orders.by_rules(orders.said("draw", portuguese)) == orders.Order("draw")


def test_the_offer_is_a_button_under_the_reply(qapp, window):  # noqa: F811
    from arnold.ui.chat_page import ChatPage

    chat = window.chat
    chat.conversation.add("user", "that recipe is a keeper, put it somewhere", status="ok")
    said = chat.conversation.add("assistant", "Good to know.", status="ok", offer="note")
    chat._save()
    shown = ChatPage(window.s)
    bubble, clicked = shown._bubbles[said["id"]], []
    bubble.offered.connect(clicked.append)
    assert bubble.offer.text() == "Note this" and not bubble.offer.isHidden()
    bubble.offer.click()
    assert clicked == [said["id"]] and wait_until(qapp, bubble.offer.isHidden, 5)                    # taken: the next message is on its way
    shown.deleteLater()


# -- found in the trial of 0.109 ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("line", ["Desculpe, mas eu n\u00e3o posso desenhar. Sou um assistente virtual. Mas a \u00e1gua evapora do solo e cai de novo como chuva.", "Sorry, I can't draw, but petals attract the bees and the stem holds the flower.",
                                  "Sinto, mas como um modelo, n\u00e3o tenho capacidade visual, mas a chuva vem das nuvens.", "As an AI I am not able to show pictures, but a flower has petals and a stem."])
def test_the_small_model_does_not_deny_what_arnold_can_do(line):
    from arnold.cortex import guard

    assert guard.take(line, "show me the parts of a flower", slow="visual") == ""
    assert guard.take("Probably petals around a middle that makes the seeds.", "show me the parts of a flower", slow="visual")


def test_a_colour_or_a_side_does_not_decide_where_a_note_goes(known, vault):  # noqa: F811
    from arnold.knowledge import gate

    known.create("Boat paint Harbour Blue two coats")
    assert gate.place(known.index, "the blue wire goes left") == gate.INBOX
    assert gate.place(known.index, "the harbour paint for the boat is dry").startswith("Boat paint") or "Boat paint" in gate.place(known.index, "the harbour paint for the boat is dry")
