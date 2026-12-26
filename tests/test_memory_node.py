"""The bicameral mind, stage 2 (0.53): the memory node. The Hippocampus shows what reached a turn (the standing
rules and the facts given to the model) and what the turn taught it, and lights in the route for both. Real turns
here run against tests/helpers.FakeOpenAI (scripted replies, fixture evidence only)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from helpers import pump

RULE, HOME, ALLERGY = "Never use emojis.", "I live in Lisbon.", "I am allergic to penicillin."


@pytest.fixture
def store(tmp_path):
    from arnold.core.memory import MemoryStore

    s = MemoryStore(tmp_path / "m.db")
    s.add_memory(RULE, "procedural", status="accepted")
    s.add_memory(HOME, status="accepted")
    s.add_memory(ALLERGY, status="accepted")
    yield s
    s.close()


# -- what reaches a turn ------------------------------------------------------------------------------------------
def test_recall_gives_the_rules_and_the_facts_the_question_needs(store):
    from arnold.core import learn

    rules, facts = learn.recall(store, asked="Where do I live again?")
    assert rules == [RULE] and facts == [HOME]
    assert learn.prompt_section(store, asked="Where do I live again?") == learn.section(rules, facts)
    assert learn.section([], []) == ""


@pytest.fixture
def world(qapp, fake_openai, keyring_backend, store):
    from arnold.chat import ChatSession
    from arnold.core import tasks as T
    from arnold.core.config import ConfigStore
    from arnold.core.conversations import ConversationStore
    from arnold.core.credentials import CredentialStore
    from arnold.core.identity import Brain
    from helpers import FakeRuntime

    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    s = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                        conversations=ConversationStore(), tasks=T.TaskStore(), memory=store,
                        runtime=FakeRuntime(fake_openai.url, ready=True))
    return SimpleNamespace(chat=ChatSession(s), s=s)


def test_the_chat_says_what_reached_the_turn(qapp, world):
    from helpers import wait_until

    got = []
    world.chat.recalled.connect(lambda rules, facts: got.append((list(rules), list(facts))))
    assert world.chat.send("Where do I live again?")
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    assert got == [([RULE], [HOME])]


def test_a_turn_begins_before_what_it_teaches_is_learned(qapp, world):
    """0.52's route lost what a message taught: learning runs before the reply (so the reply follows a rule it was
    just given), which was before the route began the turn."""
    from arnold.core.turn_route import RouteWatcher
    from helpers import wait_until

    watcher = RouteWatcher(world.chat)
    assert world.chat.send("Remember that I have a cat named Miso.")
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    route = watcher.route
    assert route.order()[0] == "hippocampus"
    assert any(s.node == "hippocampus" and s.what.startswith("learned") for s in route.steps)
    assert any("Miso" in line for line in watcher.learned)


# -- the watcher keeps them for the node ---------------------------------------------------------------------------
@pytest.fixture
def services(qapp, keyring_backend):
    from arnold.core.credentials import CredentialStore
    from arnold.services import Services

    s = Services(credentials=CredentialStore(backend=keyring_backend))
    yield s
    s.shutdown()
    pump(qapp, 0.1)


def test_the_route_notes_what_was_given_and_learned(services):
    chat, watcher = services.chat, services.route
    chat.turn_started.emit("")
    chat.recalled.emit([RULE], [HOME, ALLERGY])
    chat.memory_learned.emit([{"action": "added", "text": "I have a cat named Miso."}])
    steps = [s.what for s in watcher.route.steps if s.node == "hippocampus"]
    assert steps == ["2 facts, 1 rule", "learned 1"]
    assert watcher.given == ([RULE], [HOME, ALLERGY])
    assert watcher.learned == ["Remembered: I have a cat named Miso."]
    chat.turn_started.emit("")                        # a new turn starts clean
    chat.recalled.emit([], [])
    assert watcher.given == ([], []) and watcher.learned == [] and watcher.route.steps == []


def test_the_hippocampus_node_shows_the_last_turn(qapp, services):
    from PySide6.QtWidgets import QLabel

    from arnold.ui import overview_page as O

    node = {n.id: n for n in O.subsystems(services)}["hippocampus"]
    assert dict(node.facts)["Last turn"] == "nothing given yet"
    services.chat.turn_started.emit("")
    services.chat.recalled.emit([RULE], [HOME])
    services.chat.memory_learned.emit([{"action": "forgot", "text": ALLERGY}])
    node = {n.id: n for n in O.subsystems(services)}["hippocampus"]
    assert dict(node.facts)["Last turn"] == "1 fact, 1 rule given"
    assert node.lists == [("Given to the last turn", [f"Rule: {RULE}", f"Fact: {HOME}"]),
                          ("Learned from the last turn", [f"Forgot: {ALLERGY}"])]
    page = O.OverviewPage(services)
    page.inspect("hippocampus", animate=False)
    texts = [w.text() for w in page.inspector.findChildren(QLabel)]
    assert "Given to the last turn" in texts and f"Fact: {HOME}" in texts and f"Forgot: {ALLERGY}" in texts
    page.deleteLater()


def test_an_open_memory_node_follows_what_is_given_and_learned(qapp, services):
    from PySide6.QtWidgets import QLabel

    from arnold.ui.overview_page import OverviewPage

    page = OverviewPage(services)
    page.inspect("hippocampus", animate=False)
    services.chat.turn_started.emit("")
    services.chat.recalled.emit([], [HOME])
    services.chat.memory_learned.emit([{"action": "added", "text": "I have a cat named Miso."}])   # after the reply
    pump(qapp, 0.4)
    texts = [w.text() for w in page.inspector.findChildren(QLabel)]
    assert f"Fact: {HOME}" in texts and "Remembered: I have a cat named Miso." in texts
    page.deleteLater()


def test_the_memory_node_counts_in_the_singular(services, monkeypatch):
    from arnold.ui import overview_page as O

    monkeypatch.setattr(services.memory, "stats", lambda: {"accepted_memories": 1, "events": 1})
    assert {n.id: n for n in O.subsystems(services)}["hippocampus"].status == "1 memory · 1 event"
    monkeypatch.setattr(services.memory, "stats", lambda: {"accepted_memories": 0, "events": 2})
    assert {n.id: n for n in O.subsystems(services)}["hippocampus"].status == "0 memories · 2 events"
