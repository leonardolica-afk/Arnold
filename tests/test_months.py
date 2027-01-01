"""What five invented months with the real models showed (0.110, scripts/memory_months.py): what is known grows, changes, and is asked for in
the other language. Everything here is invented."""
from __future__ import annotations

import json

import pytest

from arnold.core import clock, learn, meant, websearch
from arnold.llm import answer_now
from arnold.past import keeper as K
from arnold.past import search
from arnold.past import turn as past_turn
from helpers import wait_until
from test_at_work import window  # noqa: F401
from test_cortex_chat import cortex_server, world  # noqa: F401
from test_keeper import alone, answer, fact  # noqa: F401
from test_past import ask, sent, w  # noqa: F401


# -- the keeper, when much is known ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("said, told, kept", [("He wants the rent on the 5th.", "The user pays the rent on the 5th.", 1), ("He wants the rent on the 5th.", "The user pays the rent on the 6th.", 0), ("It costs 300 a year.", "The user pays 30 a year.", 0),
                                              ("My train leaves at 7h15 every day.", "The user's train leaves at 7:15 every day.", 1)])
def test_a_figure_is_the_same_however_it_is_written(said, told, kept):
    assert len(K.check(answer([fact(told, said)]), [(1, "chat.user", said)], []).facts) == kept


def test_among_hundreds_of_facts_the_one_that_changed_is_shown_to_the_model(qapp, alone):  # noqa: F811
    store = alone.s.memory
    event = store.unread_chats()[0][1]
    old = store.add_memory("The user chose oak for the boat.", status="accepted", origin="concluded", sources=[1])
    for n in range(120):
        store.add_memory(f"The user keeps box number {n} in the cellar.", status="accepted", origin="concluded", sources=[event])
    known = alone.keeper._known(store.chat_lines(alone.first))
    assert old in [k["id"] for k in known] and len(known) <= K.KNOWN
    assert known[0]["text"].endswith("119 in the cellar.") or any("119" in k["text"] for k in known)      # and the newest, which a round has just found


def test_an_open_thing_of_long_ago_can_be_settled(qapp, alone):  # noqa: F811
    store = alone.s.memory
    store.add_thread("Choose the wood for the boat", 1)
    for n in range(15):
        store.add_thread(f"Sort box number {n}", 3)
    assert "Choose the wood for the boat" in [t["text"] for t in alone.keeper._open(store.chat_lines(alone.first))]


# -- which question it is ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", ["what were we talking about last week?", "What have we been discussing lately about the boat?", "what was I telling you about on Monday?", "sobre o que a gente estava falando semana passada?", "do que a gente falava ontem?", "o que n\u00f3s est\u00e1vamos discutindo na segunda?"])
def test_what_we_were_talking_about_is_looked_up(text):
    found = search.asks(text)
    assert found is not None and found.ours


@pytest.mark.parametrize("text, last", [("what were we talking about?", True), ("do que a gente estava falando?", True), ("what are they talking about?", None), ("People were talking about the storm.", None)])
def test_in_a_new_chat_it_is_the_one_before(text, last):
    found = search.asks(text)
    assert (found.last if found else None) is last
    assert search.asks(text, [{"role": "user", "content": "How do bees sleep?"}]) is None                 # in the middle of a talk it is this one


@pytest.mark.parametrize("text", ["There's a big thunderstorm coming tonight.", "It's getting dark so early today.", "Vai chover hoje \u00e0 noite.", "T\u00e1 um calor danado hoje.", "The game was cancelled tonight."])
def test_a_remark_about_the_day_does_not_ask_for_the_web(text):
    assert meant.just_says(text) and not websearch.needs_web(text)


@pytest.mark.parametrize("text", ["Is there a storm coming tonight?", "weather tonight", "What is happening in Lisbon today?", "news today", "vai chover hoje?"])
def test_a_question_about_the_day_still_does(text):
    assert websearch.needs_web(text)


# -- what stands beside it --------------------------------------------------------------------------------------------------------
def test_asked_for_everything_the_facts_answer_and_not_four_sayings_that_happen_to_be_near(qapp, w):  # noqa: F811
    w.memory.add_memory("The user is a translator.", status="accepted")
    w.memory.add_memory("The user's colleague Martin has a dog.", status="accepted")
    ask(qapp, w, "What do you know about me?")
    asked = sent(w.model)
    assert "translator" in asked[0]["content"] and "<earlier" not in asked[-1]["content"]


def test_a_portuguese_question_with_english_facts_is_answered_in_portuguese(qapp, w):  # noqa: F811
    w.memory.add_memory("The user painted the kitchen wall sage green.", status="accepted")
    ask(qapp, w, "de que cor eu pintei a parede da cozinha?")
    told = [m["content"] for m in sent(w.model) if m["role"] == "user"][-1]
    assert told.count("Responda em portugu\u00eas") == 1


def test_a_fact_brings_the_words_it_was_told_in(qapp, w, monkeypatch):  # noqa: F811
    event = w.memory.append_event("chat.user", "I bought the neutral ones, the other pair pinched my toes.", conversation_id="shoes", ref="s1")
    w.memory.append_event("chat.assistant", "Then your toes have decided.", conversation_id="shoes", ref="s2")
    w.memory.add_memory("The user bought neutral running shoes.", status="accepted", sources=[event])
    monkeypatch.setattr(past_turn, "facts_near", lambda chat, text: {"The user bought neutral running shoes.": 0.8})
    ask(qapp, w, "por que eu n\u00e3o quis o outro t\u00eanis?")
    assert "pinched my toes" in json.dumps(sent(w.model))


def test_what_was_still_to_do_then_is_marked_when_it_is_done(qapp, w):  # noqa: F811
    event = w.memory.append_event("chat.user", "I still have to change the lock of the back door.", conversation_id="lock", ref="l1")
    w.memory.append_event("chat.assistant", "Measure the cylinder first.", conversation_id="lock", ref="l2")
    w.memory.add_thread("Change the lock of the back door", event)
    ask(qapp, w, "do I still have to change the lock?")
    assert "done or given up" not in json.dumps(sent(w.model))
    w.memory.close_thread(w.memory.threads()[0]["id"])
    w.chat.new_conversation()
    ask(qapp, w, "do I still have to change my lock?")
    assert "done or given up since" in sent(w.model)[-1]["content"]


def test_what_was_planned_and_then_happened_replaces_the_plan():
    known = [{"id": 5, "text": "The user is moving to a ground floor flat with a small garden.", "origin": "concluded", "at": 0}]
    found = K.check(answer([fact("The user moved to a ground floor flat with a small garden.", "We moved to the ground floor flat", 1)]), [(9, "chat.user", "We moved to the ground floor flat with the small garden!")], known)
    assert [(f[0], f[2]) for f in found.facts] == [("The user moved to a ground floor flat with a small garden.", 5)]


# -- the days of the week in the other language ------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, portuguese, there", [
    ("O usu\u00e1rio aprende libras \u00e0s quartas \u00e0 noite.", False, "quartas [Wednesday]"), ("na ter\u00e7a-feira", False, "ter\u00e7a-feira [Tuesday]"), ("todo s\u00e1bado", False, "s\u00e1bado [Saturday]"),
    ("The user calls Ana on Thursdays.", True, "Thursdays [quinta-feira]"), ("na segunda vez", False, None), ("uma quarta parte", False, None), ("\u00e0s quartas", True, None), ("on Thursdays", False, None), ("a sexta sinfonia", False, None)])
def test_a_day_of_the_week_is_named_in_the_language_of_the_answer(text, portuguese, there):
    said = clock.week_in(text, portuguese)
    assert (there in said) if there else said == text


# -- replies that are none ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, asked, is_echo", [("a padaria da esquina fechou", "a padaria da esquina fechou", True), ("\nA padaria da esquina fechou.", "a padaria da esquina fechou", True), ("Good morning!", "good morning", False),
                                                 ("A padaria da esquina fechou? Que pena.", "a padaria da esquina fechou", False), ("Oh no.", "a padaria da esquina fechou", False)])
def test_the_message_said_back_is_no_reply(text, asked, is_echo):
    assert answer_now.echoes(text, asked) is is_echo


def test_an_echo_is_asked_again_and_may_be_thought_about(qapp, w, monkeypatch):  # noqa: F811
    monkeypatch.setattr(type(w.chat), "_begins", lambda self, endpoint, think: not (self._turn_ctx or {}).get("thinks"))
    w.model.script = ["The corner bakery has closed down", "What a pity. Was it a good one?"]
    ask(qapp, w, "The corner bakery has closed down")
    assert w.chat.conversation.messages[-1]["content"] == "What a pity. Was it a good one?"


@pytest.mark.parametrize("text, left", [("She is afraid of thunder.\n\nWe need respond plainly.", "She is afraid of thunder."), ("Two steps.\n\nWe need to check the oil first.", None), ("We need to answer briefly.", None),
                                        ("Fine.\n\nThe user asked about the dog, so answer plainly.", "Fine."), ("One.\n\nTwo.", None)])
def test_a_thought_behind_the_reply_is_cut(text, left):
    assert answer_now.without_afterthought(text) == (left or text)


@pytest.mark.parametrize("text, inside", [("We have memories: user moved the race. Likely in May. But no specific day. Need answer plainly with that.", True), ("In May. We need to answer the letter first.", False), ("You need to answer in English.", False), ("In May.", False)])
def test_a_thought_within_the_reply_is_known(text, inside):
    assert answer_now.thinks_inside(text) is inside


@pytest.mark.parametrize("text, thought", [("We have memories: user moved the race", True), ("We have talked about that before, on Monday.", False), ("We have notes on that: the saw needs a blade.", False)])
def test_a_reply_that_begins_with_what_is_remembered_is_a_thought(text, thought):
    assert bool(answer_now.aloud(text)) is thought


# -- what the second life showed --------------------------------------------------------------------------------------------------
def test_what_was_true_then_comes_with_what_holds_now(qapp, w):  # noqa: F811
    first = w.memory.append_event("chat.user", "My brother Tomas gets married in August, and I am the best man.", conversation_id="wed", ref="t1")
    w.memory.append_event("chat.assistant", "Congratulations.", conversation_id="wed", ref="t2")
    old = w.memory.add_memory("The user's brother Tomas gets married in August.", status="accepted", origin="concluded", sources=[first])
    middle = w.memory.add_memory("The user's brother Tomas gets married in October.", status="accepted", origin="concluded", supersedes=old)
    w.memory.add_memory("The user's brother Tomas called his wedding off.", status="accepted", origin="concluded", supersedes=middle)
    assert w.memory.since() == {first: "The user's brother Tomas called his wedding off."}
    ask(qapp, w, "Tomas called me a minute ago")
    told = sent(w.model)[-1]["content"]
    assert "best man" in told and "What holds now: The user's brother Tomas called his wedding off." in told


@pytest.mark.parametrize("text, open_", [("o que eu ainda preciso renovar?", True), ("o que ainda falta comprar?", True), ("o que eu ainda tenho que pagar?", True), ("o que eu preciso comer no caf\u00e9 da manh\u00e3?", False)])
def test_what_is_still_to_do_may_be_any_verb(text, open_):
    assert search.asks_what_is_open(text) is open_


@pytest.mark.parametrize("text", ["what have we been talking about lately?", "o que a gente conversou ultimamente?", "what did we talk about recently?"])
def test_lately_is_the_last_two_weeks(text):
    found = search.asks(text)
    assert found.span is not None and not found.terms and 13 <= (clock.local_now() - found.span.start).days <= 15


def test_an_english_question_with_portuguese_facts_keeps_its_language(qapp, w):  # noqa: F811
    w.memory.add_memory("O usu\u00e1rio tem uma m\u00e3e que gosta de flores, mas nunca l\u00edrios, por causa do gato.", status="accepted")
    ask(qapp, w, "which flowers does my mother like?")
    assert "language of the user's message" in json.dumps(sent(w.model))
    assert past_turn.tongue("which flowers?", ["The user likes tulips."]) == ""


def test_a_day_in_a_fact_counts_from_the_chat_and_not_from_when_it_was_read(tmp_path):
    from arnold.core.memory import MemoryStore

    store = MemoryStore(tmp_path / "b.db")
    event = store.append_event("chat.user", "A fox took a hen last night.", conversation_id="c", ref="r", ts="2026-11-07T10:00:00+00:00")
    store.add_memory("The user lost a hen last night.", status="accepted", sources=[event])
    assert "7 November 2026" in learn.with_age(store, ["The user lost a hen last night."])[0]
    store.close()


def test_with_the_big_model_on_the_card_the_small_one_answers_no_facts_alone(qapp, w):  # noqa: F811
    w.cortex.reply, w.model.reply = "Four legs.", "Eight."
    w.chat.judge.may = lambda services, endpoint: True
    ask(qapp, w, "what is the capital of France?")
    assert w.chat.conversation.messages[-1].get("by") != "cortex" and w.model.posts()


# -- what the third life showed ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, asked", [("What was the trick with the candle wax?", True), ("qual era o truque para a cera de vela?", True), ("what were those exercises for my back?", True), ("What is the trick with candle wax?", False), ("What was the capital of Prussia?", False)])
def test_a_trick_of_the_past_is_looked_up(text, asked):
    assert (search.asks(text) is not None) is asked


@pytest.mark.parametrize("text, web", [("Rex has been very quiet today.", False), ("Lisbon is full of tourists right now.", False), ("football matches today", True), ("What is on at the opera tonight?", True), ("show the matches of today", True)])
def test_a_name_that_did_something_today_is_not_looked_up_on_the_web(text, web):
    assert websearch.needs_web(text) is web


def test_what_harms_the_owner_comes_up_by_one_word(qapp, w):  # noqa: F811
    for n, (said, known) in enumerate([("I can't eat walnuts, my throat swells up.", "The user cannot eat walnuts because their throat swells up."), ("My cousin can't eat celery.", "The user's cousin cannot eat celery.")]):
        event = w.memory.append_event("chat.user", said, conversation_id=f"nuts{n}", ref=f"n{n}")
        w.memory.append_event("chat.assistant", "Good to know.", conversation_id=f"nuts{n}", ref=f"r{n}")
        w.memory.add_memory(known, status="accepted", sources=[event])
    ask(qapp, w, "They served a walnut cake at school.")
    assert "my throat swells up" in sent(w.model)[-1]["content"]
    w.chat.new_conversation()
    ask(qapp, w, "They served a celery soup at school.")
    assert "celery" not in sent(w.model)[-1]["content"].replace("They served a celery soup at school.", "")


def test_a_time_is_told_by_the_chats_that_were_read_not_by_those_of_today(qapp, w):  # noqa: F811
    import datetime as dt
    ago = lambda days: (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).isoformat()      # noqa: E731
    event = w.memory.append_event("chat.user", "The fireplace smokes into the room.", conversation_id="fire", ref="f1", ts=ago(2))
    w.memory.append_event("chat.assistant", "Open the damper.", conversation_id="fire", ref="f2", ts=ago(2))
    w.memory.keep_card("fire", event, "They spoke about a smoking fireplace.")
    for n in range(12):
        w.memory.append_event("chat.user", f"Question number {n} of this morning?", conversation_id=f"now{n}", ref=f"q{n}", ts=ago(0))
        w.memory.append_event("chat.assistant", "An answer.", conversation_id=f"now{n}", ref=f"a{n}", ts=ago(0))
    ask(qapp, w, "what have we talked about in the last few days?")
    assert "smoking fireplace" in sent(w.model)[-1]["content"]


def test_a_question_said_back_with_a_thought_behind_it_is_no_reply():
    assert answer_now.thinks_inside("will there be a concert? We need answer? Probably user Portuguese. We don't know.")
    assert not answer_now.thinks_inside("He will write on Monday. We need to answer him by Friday.")


def test_a_fact_that_replaces_another_keeps_what_only_the_old_one_said():
    known = [{"id": 5, "text": "The user drives a tram on line 7. (Before: The user drives a bus.)", "origin": "concluded", "at": 0}]
    said = "I changed lines, now I drive line 12"
    text, _event, old, _status = K.check(answer([fact("The user drives line 12.", said, 1)]), [(9, "chat.user", said)], known).facts[0]
    assert (text, old) == ("The user drives line 12. (Before: The user drives a tram on line 7.)", 5)
    again = K.check(answer([fact("The user drives line 12.", said)]), [(10, "chat.user", said)], [{"id": 6, "text": text, "origin": "concluded", "at": 9}])
    assert again.facts == [] and again.again == [(6, 10)]                # the same fact, not a new one


def test_what_a_fact_says_of_the_one_before_goes_when_that_one_is_deleted(w):  # noqa: F811
    store = w.memory
    first = store.append_event("chat.user", "I drive a tram on line 7.", conversation_id="old", ref="o1")
    then = store.append_event("chat.user", "I drive line 12 now.", conversation_id="new", ref="n1")
    old = store.add_memory("The user drives a tram on line 7.", status="accepted", origin="concluded", sources=[first])
    new = store.add_memory("The user drives line 12. (Before: The user drives a tram on line 7.)", status="accepted", origin="concluded", sources=[then], supersedes=old)
    other = store.add_memory("The user likes tea (Before: noon only).", status="accepted", origin="user")
    store.forget_conversation("old")
    assert store.memory(old) is None and store.memory(new)["text"] == "The user drives line 12."
    assert store.memory(other)["text"] == "The user likes tea (Before: noon only)."


@pytest.mark.parametrize("asked", ["what do I do for a living?", "What is it I do for a living, again?"])
def test_a_word_in_common_with_the_neighbours_is_no_answer_about_the_owner(asked):
    others = [f"The user's {who} lives in {town}." for who, town in [("uncle Henrik", "Graz"), ("landlord Bruno", "Turin"), *((f"neighbour Oskar {n}", "Malmo") for n in range(40))]]
    own = "O usu\u00e1rio dirige a linha 12 durante o dia. (Antes: The user drives a tram on line 7.)"
    facts = [*others, "The user keeps the black teapot in the van.", own]
    got = learn.relevant_facts(facts, asked, {own: 0.62, others[0]: 0.6, others[1]: 0.6})
    assert own in got and "The user keeps the black teapot in the van." in got
    assert others[0] in learn.relevant_facts(facts, "where does my uncle live?", {})
    assert others[1] in learn.relevant_facts(facts, "does anyone I know live in Turin?", {})


@pytest.mark.parametrize("asked, there", [("What is a good name for a parrot?", False), ("which name did I choose for my dog?", True)])
def test_a_question_about_the_world_needs_a_nearer_fact(qapp, w, monkeypatch, asked, there):  # noqa: F811
    event = w.memory.append_event("chat.user", "My colleague has a dog called Rex.", conversation_id="rex", ref="r1")
    w.memory.add_memory("The user's colleague has a dog called Rex.", status="accepted", origin="concluded", sources=[event])
    monkeypatch.setattr(past_turn, "facts_near", lambda _c, _t: {"The user's colleague has a dog called Rex.": 0.74})
    assert bool(past_turn._told_in(w.chat, w.memory, asked)) is there


@pytest.mark.parametrize("asked", ["what do I do for a living?", "remind me, what is my job?", "o que eu fa\u00e7o da vida?", "com o que eu trabalho?"])
def test_a_question_about_the_owners_work_finds_it_in_other_words(asked):
    filler = [f"The user keeps box number {n} in the cellar of the summer house." for n in range(60)]
    near = {f: 0.7 for f in filler}
    said = "O usu\u00e1rio dirige a linha 12 durante o dia no trabalho."
    assert said in learn.relevant_facts([*filler, "The user's uncle Henrik works as a florist.", said], asked, near)
    plain = "The user translates manuals from Finnish."                    # told without the word: the nearest ones still come
    assert plain in learn.relevant_facts([*filler, "The user baked a cake for the party at work.", plain], asked, {**near, plain: 0.75})


@pytest.mark.parametrize("text, more, found", [
    ("Mats is coming over on Sunday.\n\nProbably just greeting. Respond naturally.", False, True), ("Mats is coming over on Sunday.\n\nProbably", True, True), ("Mats is com", True, None), ("Mats is com", False, False),
    ("Mats is coming over? Then hide the cake.", True, False), ("Mats is bringing cake, I hope.", True, False), ("Nice, say hello to him.", True, False)])
def test_a_message_said_back_first_means_that_thinking_follows(text, more, found):
    assert answer_now.echoes(text, "Mats is coming over on Sunday.", more) is found


def test_what_follows_a_message_said_back_is_never_shown(qapp, w):  # noqa: F811
    assert w.chat._no_answer("Hello") is not True                          # (nothing was asked yet)
    ask(qapp, w, "My cousin comes over on Sunday.")
    assert w.chat._no_answer("My cousin comes over on Sunday.\n\nProbably just a greeting.") is True
    assert w.chat._no_answer("My cousin comes") is None and w.chat._no_answer("Lovely, have a good Sunday with them.") is False


@pytest.mark.parametrize("asked", ["is there anything I still need to get done?", "anything I still have to take care of?", "what is there that I haven't done yet?"])
def test_what_is_still_to_do_is_asked_in_many_ways(asked):
    assert search.asks_what_is_open(asked)


@pytest.mark.parametrize("text, web", [("The moon looks huge tonight.", False), ("It smells like rain today", False), ("news today", True), ("the weather tonight", True)])
def test_how_something_looks_tonight_is_no_question_for_the_web(text, web):
    assert websearch.needs_web(text) is web
