"""A sense of time (0.86): how long it has been, and what "tomorrow" meant when it was said."""
from __future__ import annotations

import datetime as dt
from types import SimpleNamespace

import pytest

from arnold.core import clock, learn
from arnold.core.memory import MemoryStore
from helpers import wait_until

TZ = dt.timezone(dt.timedelta(hours=-3))
NOW = dt.datetime(2026, 12, 29, 9, 30, tzinfo=TZ)


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setattr(clock, "local_now", lambda: NOW)


def at(**back) -> str:
    return (NOW - dt.timedelta(**back)).astimezone(dt.timezone.utc).isoformat()


@pytest.mark.parametrize("back, said", [({"seconds": 20}, "a moment"), ({"minutes": 1}, "1 minute"), ({"minutes": 45}, "45 minutes"), ({"hours": 1}, "1 hour"), ({"hours": 30}, "30 hours"),
                                        ({"days": 2}, "2 days"), ({"days": 9}, "9 days"), ({"days": 30}, "4 weeks"), ({"days": 92}, "3 months"), ({"days": 800}, "2 years"), ({"seconds": -50}, "a moment")])
def test_how_long_ago_in_words(back, said):
    assert clock.ago(dt.timedelta(**back).total_seconds()) == said


@pytest.mark.parametrize("text", ["how long has it been since we talked?", "How long since we last spoke?", "when did we last talk?", "when was our last conversation?", "how long has it been?",
                                  "how long ago did we chat?", "when was the last time we spoke", "quanto tempo faz que a gente conversou?", "quando foi a última vez que falamos?", "quando foi nossa última conversa?", "quando foi a nossa última conversa?"])
def test_questions_about_the_pause(text):
    assert clock.asks_the_gap(text)


@pytest.mark.parametrize("text", ["how long has it been since the moon landing?", "when did we land on the moon?", "how long is it to Lisbon?", "how long ago was the big bang?", "when was our solar system formed?",
                                  "quanto tempo faz que o Brasil foi campeão?", "how long since the last ice age?", "when did the last dinosaur die?", "quando foi a última copa?", "how long should we talk to plants?"])
def test_other_questions_about_time(text):
    assert not clock.asks_the_gap(text)


def test_coming_back_after_days_says_which_day_tomorrow_was_counted_from():
    said = [{"role": "user", "ts": at(days=9), "content": "my exam is tomorrow"}, {"role": "assistant", "ts": at(minutes=1), "content": "Hello again."}]
    note = clock.pause(said)
    assert "9 days" in note and "Sunday 20 December at 09:30" in note and "2026" not in note
    assert clock.pause([{"role": "user", "ts": at(hours=2)}]) == "" and clock.pause([]) == "" and clock.pause([{"role": "user", "ts": "broken"}]) == ""


def test_the_answer_names_both_pauses_or_says_that_there_is_no_record():
    note = clock.gap_answer([{"role": "user", "ts": at(minutes=4)}], at(days=2))
    assert "4 minutes ago" in note and "2 days ago (Sunday 27 December, 09:30)" in note
    assert "first conversation" in clock.gap_answer([], "")


@pytest.mark.parametrize("fact, back, said", [
    ("The user's exam is tomorrow", {"days": 9}, "told on 20 December 2026: \"tomorrow\" counts from that day"), ("O usuário viaja semana que vem", {"days": 3}, "semana que vem"),
    ("The user lives in Lisbon", {"days": 90}, "(told in September 2026)"), ("The user lives in Lisbon", {"days": 20}, ""), ("The user's exam is tomorrow", {"hours": 1}, ""), ("The user reads Tomorrowland comics", {"days": 5}, "")])
def test_a_fact_carries_its_day_only_where_that_matters(fact, back, said):
    out = clock.dated(fact, at(**back))
    assert out.startswith(fact) and (said in out if said else out == fact)


def test_the_facts_reach_the_prompt_with_their_day(tmp_path, monkeypatch):
    store = MemoryStore(tmp_path / "m.db")
    monkeypatch.setattr("arnold.core.memory.now", lambda: at(days=9))
    store.add_memory("The user's exam is tomorrow", "semantic", status="accepted")
    monkeypatch.undo()
    monkeypatch.setattr(clock, "local_now", lambda: NOW)
    rules, facts = learn.recall(store, asked="how did my exam go?")
    assert facts == ["The user's exam is tomorrow"]                    # what the map of the memory lights up stays the fact itself
    assert "20 December 2026" in learn.with_age(store, facts)[0]
    assert learn.with_age(SimpleNamespace(), facts) == facts           # a closed store changes nothing
    store.close()


@pytest.fixture
def world(qapp, fake_openai, keyring_backend):
    from arnold.chat import ChatSession
    from arnold.core import tasks as T
    from arnold.core.config import ConfigStore
    from arnold.core.conversations import ConversationStore
    from arnold.core.credentials import CredentialStore
    from arnold.core.identity import Brain
    from helpers import FakeRuntime

    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    cfg.set("visual.mode", "off")
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(), conversations=ConversationStore(),
                               tasks=T.TaskStore(), runtime=FakeRuntime(fake_openai.url, ready=True))
    return SimpleNamespace(chat=ChatSession(services), server=fake_openai, s=services)


def sent(qapp, world, text) -> str:
    assert world.chat.send(text)
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    return world.server.posts()[-1]["payload"]["messages"][-1]["content"]


def test_the_model_hears_of_the_pause_and_the_transcript_does_not(qapp, world):
    sent(qapp, world, "my exam is tomorrow")
    for m in world.chat.conversation.messages:
        m["ts"] = at(days=9)
    prompt = sent(qapp, world, "hello again")
    assert prompt.startswith("hello again") and "9 days have passed" in prompt
    assert all("Time:" not in m["content"] for m in world.chat.conversation.messages)
    world.chat.conversation.messages[-2]["ts"] = at(minutes=1)
    assert "Time:" not in sent(qapp, world, "and now?")                  # said once, not in every turn after it


def test_a_question_about_the_pause_is_answered_from_the_records(qapp, world):
    sent(qapp, world, "good evening")
    world.chat.conversation.updated = at(days=2)
    world.chat.store.save(world.chat.conversation)
    world.chat.new_conversation()
    assert "ended 2 days ago" in sent(qapp, world, "how long has it been since we talked?")
