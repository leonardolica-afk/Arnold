"""Bug hunt (0.28+): a rule the owner gives reaches the reply that confirms it, and Arnold says truthfully what
it keeps. The owner's rule (conversation eec524823ef24392) was saved, but the reply said "I can't carry that
across sessions": learning ran after the reply, and the self-description said it could not remember.

Fixture evidence only: the "model" is tests/helpers.FakeOpenAI replaying scripted replies.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from arnold.chat import ChatSession
from arnold.core import about
from arnold.core import tasks as T
from arnold.core.config import ConfigStore
from arnold.core.conversations import ConversationStore
from arnold.core.credentials import CredentialStore
from arnold.core.identity import Brain
from arnold.core.memory import MemoryStore
from helpers import FakeRuntime, wait_until

RULE = ("always when i tell you to do something in the same graph, do not draw a diferent graph type or put diferent "
        "information in it, only add information in the existing graph.\nCan you remember it to me? that's kind of "
        "important.")


@pytest.fixture
def store():
    s = MemoryStore()
    yield s
    s.close()


@pytest.fixture
def world(qapp, fake_openai, keyring_backend, store):
    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                               conversations=ConversationStore(), tasks=T.TaskStore(), memory=store,
                               runtime=FakeRuntime(fake_openai.url, ready=True))
    return SimpleNamespace(chat=ChatSession(services), s=services, server=fake_openai, memory=store)


def sent(w):
    """The system prompt and the last user message of the newest request."""
    messages = w.server.posts()[-1]["payload"]["messages"]
    return messages[0]["content"], messages[-1]["content"]


def test_the_reply_to_a_rule_already_follows_it_and_knows_it_was_saved(qapp, world):
    assert world.chat.send(RULE)
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    system, user = sent(world)
    assert "Standing rules the user gave you" in system and "the same graph" in system
    assert "Saved to your memory" in user and "every conversation" in user


def test_the_rule_is_linked_to_the_message_that_gave_it(qapp, world):
    # deleting that conversation forgets a rule learned only from it
    assert world.chat.send(RULE)
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    rule = [m for m in world.memory.memories() if m["kind"] == "procedural"]
    assert len(rule) == 1 and world.memory.memory(rule[0]["id"])["sources"]
    world.chat.delete_current()
    assert world.memory.memories() == []


def test_a_rule_given_again_elsewhere_survives_deleting_the_first_conversation(qapp, world):
    assert world.chat.send("Never use emojis in your replies.")
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    first = world.chat.conversation.id
    world.chat.new_conversation()
    assert world.chat.send("Never use emojis in your replies.")
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    assert world.chat.open(first)
    world.chat.delete_current()
    rules = [m for m in world.memory.memories() if m["kind"] == "procedural"]
    assert [r["text"] for r in rules] == ["Never use emojis in your replies."]


def test_the_self_description_says_rules_and_facts_carry_over():
    text = about.brief()
    assert "cannot yet remember earlier conversations" not in text
    assert "rules" in text and "every conversation" in text


def test_a_forget_learned_before_the_reply_is_not_applied_twice(qapp, world):
    # learning runs before the reply and again (link only) when the message is recorded: a second "forget"
    # would reject another memory that matches the phrase
    world.memory.add_memory("I live in Lisbon.", "semantic", status="accepted", origin="auto")
    world.memory.add_memory("I live in Lisbon near the river.", "semantic", status="accepted", origin="auto")
    assert world.chat.send("Forget that I live in Lisbon.")
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    assert len(world.memory.memories()) == 1
    assert "Removed from your memory just now" in sent(world)[1]


SINCE = ("very smart point of you, already surprising me, by the way, tell me more about this long session of coding, "
         "tell me about the updates since 0.10")


@pytest.mark.parametrize("text", [SINCE, "tell me about the newest updates", "what changed since 0.20?",
                                  "quais as novidades desde a 0.10?", "Hello Arnold, tell me about the latest updates "
                                  "on your code"])
def test_questions_about_arnolds_updates_are_about_arnold(text):
    # "the updates since 0.10" got "I do not have a version by version changelog from 0.10 to here"
    assert about.about_me(text)


def test_updates_of_something_else_are_not_about_arnold():
    assert not about.about_me("tell me about the newest updates on the war in Sudan")


def test_the_updates_since_a_version_are_all_given():
    text = about.details(SINCE)
    later = [v for v, _d, _n in about.CHANGELOG if tuple(map(int, v.split("."))) >= (0, 10)]
    assert all(f"- {v} (" in text for v in later)
    assert len(text) < 9000                          # compact: an 8k-token context still has room


def test_who_are_you_stays_short():
    assert "- 0.05 (" not in about.details("who are you?")


def test_the_reply_gets_the_updates_it_was_asked_about(qapp, world):
    assert world.chat.send(SINCE)
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    assert "- 0.12 (" in sent(world)[0]


@pytest.mark.parametrize("text, rule", [
    ("from now on, never draw a pie chart", "Never draw a pie chart."),          # was "Always never draw a pie chart."
    ("From now on don't use emojis", "Never use emojis."),
    ("a partir de agora, nunca use emojis", "Nunca use emojis."),
    ("whenever I ask for a chart, use bars", "Always, whenever I ask for a chart, use bars."),   # was not learned
    ("every time I say hi, answer in Portuguese", "Always, every time I say hi, answer in Portuguese."),
    ("toda vez que eu pedir um gráfico, use barras", "Sempre, toda vez que eu pedir um gráfico, use barras."),
])
def test_standing_rules_are_read_as_given(text, rule):
    from arnold.core import learn
    assert [r[2] for r in learn.extract(text)["rules"]] == [rule]


@pytest.mark.parametrize("text", ["whenever I go to Paris, I eat croissants", "every time it rains, the street floods",
                                  "toda vez que eu viajo, eu levo um livro"])
def test_a_habit_is_not_a_rule(text):
    from arnold.core import learn
    assert learn.extract(text)["rules"] == []


def test_the_updates_since_a_version_stay_within_budget_as_versions_come(monkeypatch):
    # 0.30 took "the updates since 0.10" past 9000 characters: every release adds a line
    long_note = "A long release note that goes on about many fixes. " * 30
    more = [(f"0.{n}", "2027-01-01", [long_note, long_note]) for n in range(60, 30, -1)]
    monkeypatch.setattr(about, "CHANGELOG", more + list(about.CHANGELOG))
    text = about.details(SINCE)
    assert len(text) <= about.DETAILS_BUDGET and all(f"- {v} (" in text for v, _d, _n in more)
    assert "- 0.10 (" in text
