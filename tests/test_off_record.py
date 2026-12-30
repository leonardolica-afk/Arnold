"""A chat off the record: it stays in the list until it is deleted, and nothing of it reaches the memory. The models are fixtures."""
from __future__ import annotations

import json
import sys
from types import SimpleNamespace

import pytest

from arnold.core.conversations import Conversation, ConversationStore
from arnold.core.memory import MemoryStore
from helpers import pump, wait_until
from test_cortex_chat import cortex_server, world  # noqa: F401 - a chat with a big and a small stand-in model


@pytest.fixture
def w(world):  # noqa: F811
    world.s.config.set("visual.mode", "off")
    world.s.cortex._ready = False
    return world


def say(qapp, w, text):
    assert w.chat.send(text)
    assert wait_until(qapp, lambda: not w.chat.busy, 15)
    pump(qapp, 0.05)
    return w.chat.conversation.messages[-1]


def counts(w):
    s = w.memory.stats()
    return s["events"], s["memories"]


# -- nothing is kept -----------------------------------------------------------------------------------------------------
def test_nothing_of_a_private_chat_reaches_the_memory(qapp, w):
    w.chat.new_conversation(private=True)
    assert say(qapp, w, "Always answer in French. My name is Otto.")["status"] == "ok"
    assert counts(w) == (0, 0)
    assert "Saved to your memory" not in json.dumps(w.model.posts()[-1]["payload"])      # nor is the model told that it was
    kept = w.s.conversations.list()[0]
    assert kept["private"] is True and kept["messages"] == 2                             # it can be opened again


def test_an_ordinary_chat_is_remembered_as_before(qapp, w):
    say(qapp, w, "Always answer in French.")
    assert counts(w) == (2, 1) and w.s.conversations.list()[0]["private"] is False


def test_what_was_recorded_before_is_forgotten(qapp, w):
    say(qapp, w, "I prefer trains to planes.")
    first = w.chat.conversation.id
    w.chat.new_conversation()
    say(qapp, w, "I prefer trains to planes.")
    say(qapp, w, "Never use emojis.")
    assert counts(w) == (6, 2)
    assert w.chat.go_off_record() == (4, 1)                                              # the taste was also told in the other chat
    assert [m["text"] for m in w.memory.memories()] == ["The user prefers trains to planes."]
    assert {e["conversation_id"] for e in w.memory.events()} == {first}
    assert w.s.conversations.load(w.chat.conversation.id).private and w.chat.go_off_record() == (0, 0)


def test_a_reply_still_being_written_is_not_kept_either(qapp, w):
    w.model.script = [("delay", 0.5, "Late words.")]
    assert w.chat.send("Tell me something about kites")
    pump(qapp, 0.05)
    w.chat.go_off_record()
    assert wait_until(qapp, lambda: not w.chat.busy, 15)
    pump(qapp, 0.05)
    assert w.chat.conversation.messages[-1]["content"] == "Late words." and counts(w) == (0, 0)


def test_the_next_chat_is_an_ordinary_one(qapp, w):
    w.chat.new_conversation(private=True)
    say(qapp, w, "Tell me something about kites")
    w.chat.new_conversation()
    assert not w.chat.conversation.private


def test_an_empty_chat_goes_off_the_record_too(w):
    assert w.chat.go_off_record() == (0, 0) and w.chat.conversation.private


# -- everything else that keeps or tells -----------------------------------------------------------------------------------
def test_the_mark_survives_the_disk_and_a_damaged_one_counts_as_missing(tmp_path):
    store = ConversationStore(tmp_path)
    conv = Conversation()
    conv.private = True
    conv.add("user", "hello")
    store.save(conv)
    assert store.load(conv.id).private is True
    assert Conversation({"private": "no"}).private is False and Conversation({}).private is False


def test_the_first_import_leaves_it_out(tmp_path):
    store, memory = ConversationStore(tmp_path / "c"), MemoryStore(tmp_path / "b" / "arnold.db")
    for private in (True, False):
        conv = Conversation()
        conv.private = private
        conv.add("user", "secret plan" if private else "open plan")
        store.save(conv)
    tasks = SimpleNamespace(recent=lambda _n: [{"id": "t1", "goal": "look up a clinic", "conversation_id": next(c["id"] for c in store.list() if c["private"])}])
    memory.import_existing(store, tasks)
    assert [e["text"] for e in memory.events()] == ["open plan"]
    memory.close()


def test_a_browser_task_of_it_is_not_recorded(qapp, w):
    from arnold.services import Services

    w.chat.new_conversation(private=True)
    w.chat.propose_browser_task("Find a clinic nearby")
    task = w.s.tasks.recent(1)[0]
    me = SimpleNamespace(tasks=w.s.tasks, memory=w.memory, conversations=w.s.conversations, chat=w.chat, _shut_down=False)
    Services._record_task(me, task["id"])
    assert counts(w) == (0, 0)
    w.chat.new_conversation()
    Services._record_task(me, task["id"])                                                # also when another chat is open by then
    assert counts(w) == (0, 0)


def test_the_greeting_does_not_name_it(qapp, w):
    w.chat.new_conversation(private=True)
    say(qapp, w, "My surprise party for Ada")
    w.chat.new_conversation()
    assert w.chat.greet()
    assert wait_until(qapp, lambda: not w.chat.busy, 15)
    asked = json.dumps(w.model.posts()[-1]["payload"])
    assert "You last talked" in asked and "surprise party" not in asked


def test_the_count_of_what_went_wrong_passes_it_by(tmp_path):
    from conftest import ROOT

    sys.path.insert(0, str(ROOT / "scripts"))
    import recent_limits

    for private in (True, False):
        (tmp_path / f"{private}.json").write_text(json.dumps({"id": str(private), "private": private, "messages": [
            {"role": "user", "content": "you didn't show me the photo", "ts": "2026-12-30T12:00:00+00:00"}]}), encoding="utf-8")
    talks, found = recent_limits.review(tmp_path, 0.0)
    assert talks == 1 and len(found) == 1


def test_what_waits_for_the_notes_goes_with_the_chat(tmp_path):
    from arnold.core.config import ConfigStore
    from arnold.knowledge import gate
    from arnold.knowledge.service import Knowledge

    k = Knowledge(ConfigStore(), data=tmp_path / "data")
    for text, source in (("Keeps bees.", "c1"), ("Plays the oboe.", "c2")):
        k.propose(gate.Judgement(gate.NEW, text), gate.TOLD, source)
    assert k.forget_source("c1") == 1 and [p["text"] for p in k.proposals()] == ["Plays the oboe."]
    assert "bees" not in (tmp_path / "data" / "proposals.json").read_text(encoding="utf-8") and k.forget_source("") == 0


# -- on the screen -----------------------------------------------------------------------------------------------------------
@pytest.fixture
def page(qapp, tmp_path, keyring_backend):
    from arnold.core.credentials import CredentialStore
    from arnold.services import Services
    from arnold.ui.chat_page import ChatPage

    s = Services(credentials=CredentialStore(backend=keyring_backend))
    p = ChatPage(s)
    yield p
    s.shutdown()


def entries(page):
    from PySide6.QtWidgets import QMenu

    menu = QMenu()
    page._fill_history(menu)
    return {a.text(): a for a in menu.actions()}, menu


def test_history_starts_one_and_marks_it(qapp, page, monkeypatch):
    found, menu = entries(page)
    found["New chat off the record"].trigger()
    assert page.session.conversation.private and page.title.text() == "Chat \u00b7 off the record"
    page.session.conversation.add("user", "a quiet word")
    page.session._save()
    found, menu = entries(page)
    assert not any(t.startswith("Take this chat off") for t in found)
    assert any("a quiet word" in t and "off the record" in t for t in found)


def test_taking_a_chat_off_the_record_is_asked_first(qapp, page, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    page.session.conversation.add("user", "hello")
    said = []
    answer = [QMessageBox.StandardButton.No]
    monkeypatch.setattr(QMessageBox, "question", lambda _p, _t, words, *a: said.append(words) or answer[0])
    found, menu = entries(page)
    found["Take this chat off the record\u2026"].trigger()
    assert not page.session.conversation.private and "cannot be undone" in said[0]
    answer[0] = QMessageBox.StandardButton.Yes
    found["Take this chat off the record\u2026"].trigger()
    assert page.session.conversation.private


def test_the_plus_button_stays_in_the_project(page):
    project = page.s.projects.create("Kites")
    page.session.new_conversation(project["id"])
    page.btn_new.click()
    assert page.session.conversation.project == project["id"] and not page.session.conversation.private
