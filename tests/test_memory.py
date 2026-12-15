"""Long-term memory store (.Brain/arnold.db): append-only event log, reviewed memories with
provenance, full-text search, forgetting, one-time import, and its wiring into chat and tasks."""
from __future__ import annotations

import sqlite3
from types import SimpleNamespace

import pytest

from arnold.chat import ChatSession
from arnold.core import tasks as T
from arnold.core.config import ConfigStore
from arnold.core.conversations import Conversation, ConversationStore
from arnold.core.credentials import CredentialStore
from arnold.core.identity import Brain
from arnold.core.memory import SCHEMA_VERSION, MemoryStore, fts_query, message_event
from helpers import FakeRuntime, pump, wait_until


@pytest.fixture
def store():
    s = MemoryStore()
    yield s
    s.close()


# -- schema and events ---------------------------------------------------------------------
def test_lives_next_to_the_identity_file(store, isolated_data_dir):
    assert store.path == isolated_data_dir / ".Brain" / "arnold.db"
    assert store.schema_version == SCHEMA_VERSION == 1
    assert store._db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_events_are_ordered_and_round_trip(store):
    a = store.append_event("chat.user", "hello", conversation_id="c1", payload={"status": "ok"},
                           ts="2026-12-15T10:00:00+00:00")
    b = store.append_event("chat.assistant", "hi there", conversation_id="c1", ts="2026-12-15T10:00:05+00:00")
    store.append_event("chat.user", "other", conversation_id="c2", ts="2026-12-15T09:00:00+00:00")
    events = store.events(conversation_id="c1")
    assert [e["id"] for e in events] == [a, b]
    assert events[0]["payload"] == {"status": "ok"} and events[0]["source"] == "chat"
    assert [e["text"] for e in store.events()] == ["other", "hello", "hi there"]          # by time
    assert [e["text"] for e in store.events(limit=1)] == ["hi there"]                     # most recent
    assert [e["text"] for e in store.events(kinds=["chat.user"], since="2026-12-15T09:30:00+00:00")] == ["hello"]


def test_events_are_append_only(store):
    event_id = store.append_event("chat.user", "original")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        with store._db:
            store._db.execute("UPDATE events SET text = 'rewritten' WHERE id = ?", (event_id,))
    assert store.events()[0]["text"] == "original"


def test_a_referenced_event_is_recorded_once(store):
    assert store.append_event("chat.user", "x", ref="m1") is not None
    assert store.append_event("chat.user", "x", ref="m1") is None
    assert store.append_event("chat.assistant", "y", ref="m1") is not None   # (kind, ref) is the identity
    assert len(store.events()) == 2


def test_search_is_ranked_diacritic_insensitive_and_safe(store):
    store.append_event("chat.user", "My favourite colour is teal")
    store.append_event("chat.user", "I had a café au lait in Lisboa")
    store.append_event("chat.user", "teal teal teal ducks")
    assert [e["text"] for e in store.search_events("teal")][0] == "teal teal teal ducks"
    assert store.search_events("cafe")[0]["text"].startswith("I had a café")
    for nasty in ('C++ "quoted" NEAR(a b) -x *', "OR AND NOT", ")", ""):
        store.search_events(nasty)           # never an FTS syntax error
    assert store.search_events("") == [] and fts_query("a b") == ""


# -- memories ----------------------------------------------------------------------------------
def test_memories_need_review_and_keep_provenance(store):
    source = store.append_event("chat.user", "I live in Lisbon", conversation_id="c1")
    memory_id = store.add_memory("The user lives in Lisbon.", "semantic", sources=[source], origin="model:qwen3")
    assert store.memory(memory_id)["status"] == "proposed" and store.memory(memory_id)["sources"] == [source]
    assert store.search_memories("Lisbon") == []                                   # not accepted yet
    assert store.search_memories("Lisbon", statuses=("proposed",))[0]["id"] == memory_id
    store.set_memory_status(memory_id, "accepted")
    assert store.search_memories("lisbon")[0]["origin"] == "model:qwen3"
    with pytest.raises(ValueError):
        store.add_memory("x", "imagined")
    with pytest.raises(ValueError):
        store.set_memory_status(memory_id, "believed")
    with pytest.raises(sqlite3.IntegrityError):
        store.add_memory("   ")


def test_editing_and_superseding_update_the_index(store):
    first = store.add_memory("The user works nights.", status="accepted")
    store.edit_memory(first, "The user works night shifts.")
    assert store.search_memories("shifts")[0]["id"] == first
    second = store.add_memory("The user now works days.", status="accepted", supersedes=first)
    assert store.memory(first)["status"] == "superseded" and store.memory(second)["supersedes"] == first
    assert [m["id"] for m in store.memories()] == [second]


def test_forgetting_a_conversation_removes_its_events_and_only_derived_memories(store):
    e1 = store.append_event("chat.user", "secret plan", conversation_id="c1")
    e2 = store.append_event("chat.user", "public fact", conversation_id="c2")
    only_c1 = store.add_memory("From c1 only.", status="accepted", sources=[e1])
    mixed = store.add_memory("From both.", status="accepted", sources=[e1, e2])
    assert store.forget_conversation("c1") == (1, 1)
    assert store.memory(only_c1) is None
    assert store.memory(mixed)["sources"] == [e2]
    assert store.search_events("secret") == [] and [e["text"] for e in store.events()] == ["public fact"]
    assert store.forget_conversation("") == (0, 0)


def test_persists_across_restarts():
    first = MemoryStore()
    first.append_event("chat.user", "remember me")
    first.add_memory("A memory.", status="accepted")
    first.close()
    again = MemoryStore()
    assert again.stats()["events"] == 1 and again.stats()["accepted_memories"] == 1
    again.close()


def test_a_newer_schema_is_refused(isolated_data_dir):
    path = isolated_data_dir / ".Brain" / "arnold.db"
    path.parent.mkdir(parents=True)
    db = sqlite3.connect(path)
    db.execute("PRAGMA user_version = 99")
    db.close()
    with pytest.raises(RuntimeError, match="newer Arnold"):
        MemoryStore()


# -- shaping chat messages ------------------------------------------------------------------------
def test_message_event_mapping():
    assert message_event({"role": "user", "content": "q", "status": "pending"}) is None
    assert message_event({"role": "user", "content": "q", "status": "unsent"}) == ("chat.user", "q", {"status": "unsent"})
    assert message_event({"role": "assistant", "content": "…", "status": "streaming"}) is None
    kind, text, payload = message_event({"role": "assistant", "content": "a", "status": "ok", "backend": "Local · X"})
    assert (kind, text, payload["backend"]) == ("chat.assistant", "a", "Local · X")
    assert message_event({"role": "assistant", "content": "HTTP 500", "status": "error"})[1] == ""
    assert message_event({"role": "assistant", "content": "r", "status": "browser_result", "task_id": "t"})[0] == \
        "chat.browser_result"
    assert message_event({"role": "notice", "content": "disabled"}) is None


def test_import_of_existing_history_happens_once(store, qapp):
    conversations, tasks = ConversationStore(), T.TaskStore()
    conv = Conversation()
    conv.add("user", "old question", status="ok")
    conv.add("assistant", "old answer", status="ok", backend="Local · Old")
    conv.add("notice", "ignored", status="error")
    conversations.save(conv)
    task = tasks.create("Find the port", origin="chat", conversation_id=conv.id)
    tasks.update(task["id"], status=T.SUCCEEDED, result="8765")
    result = store.import_existing(conversations, tasks)
    assert result == {"conversations": 1, "events": 4, "skipped": False}
    assert [e["kind"] for e in store.events()][:2] == ["chat.user", "chat.assistant"]
    assert store.search_events("8765")[0]["kind"] == "task.finished"
    assert store.import_existing(conversations, tasks)["skipped"] is True
    assert len(store.events()) == 4


# -- wiring ---------------------------------------------------------------------------------------
@pytest.fixture
def chat_world(qapp, fake_openai, keyring_backend, store):
    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                               conversations=ConversationStore(), tasks=T.TaskStore(), memory=store,
                               runtime=FakeRuntime(fake_openai.url, ready=True))
    return SimpleNamespace(chat=ChatSession(services), s=services, server=fake_openai, memory=store)


def test_chat_turns_are_recorded_with_the_model_that_answered(qapp, chat_world):
    w = chat_world
    assert w.chat.send("My favourite colour is teal.")
    assert wait_until(qapp, lambda: not w.chat.busy, 15)
    events = w.memory.events(conversation_id=w.chat.conversation.id)
    assert [(e["kind"], e["payload"].get("status")) for e in events] == [("chat.user", "ok"), ("chat.assistant", "ok")]
    assert events[1]["payload"]["backend"].startswith("Local · Fake-7B") and events[1]["text"] == w.server.reply
    w.s.runtime.model = {"filename": "Other-3B.gguf", "key": "k2"}          # model swap
    assert w.chat.send("Anything else?")
    assert wait_until(qapp, lambda: not w.chat.busy, 15)
    backends = [e["payload"].get("backend") for e in w.memory.events(kinds=["chat.assistant"])]
    assert backends[0].startswith("Local · Fake-7B") and backends[1].startswith("Local · Other-3B")
    assert w.memory.search_events("teal")[0]["kind"] == "chat.user"


def test_stopped_and_unsent_messages_are_recorded_honestly(qapp, chat_world):
    w = chat_world
    w.server.behaviour = "slow_stream"
    w.server.reply = "one two three four five"
    assert w.chat.send("tell me a story")
    assert wait_until(qapp, lambda: w.chat.conversation.messages[-1]["content"], 10)
    w.chat.stop()
    assert wait_until(qapp, lambda: not w.chat.busy, 10)
    assert w.memory.events(kinds=["chat.assistant"])[-1]["payload"]["status"] == "stopped"
    w.s.config.set("reasoning.mode", "disabled")
    assert w.chat.send("are you there?") is False
    assert w.memory.events(kinds=["chat.user"])[-1]["payload"]["status"] == "unsent"


def test_deleting_a_conversation_forgets_it(qapp, chat_world):
    w = chat_world
    assert w.chat.send("a private thought")
    assert wait_until(qapp, lambda: not w.chat.busy, 15)
    assert w.memory.search_events("private thought")
    w.chat.delete_current()
    assert w.memory.search_events("private thought") == []


def test_tasks_and_browser_results_enter_the_log(qapp, chat_world):
    w = chat_world
    task = w.chat.propose_browser_task("Find the port on the docs site")
    w.memory.record_task(w.s.tasks.get(task["id"]))
    w.s.tasks.update(task["id"], status=T.SUCCEEDED, result="Port 8765.")
    pump(qapp, 0.05)
    w.memory.record_task(w.s.tasks.get(task["id"]))
    kinds = [e["kind"] for e in w.memory.events(conversation_id=w.chat.conversation.id)]
    assert kinds == ["chat.task", "task.created", "chat.browser_result", "task.finished"]


def test_services_import_and_record_tasks(qapp, keyring_backend):
    from arnold.services import Services

    conversations = ConversationStore()
    old = Conversation()
    old.add("user", "from before the memory existed", status="ok")
    old.add("assistant", "noted", status="ok")
    conversations.save(old)
    services = Services(credentials=CredentialStore(backend=keyring_backend))
    notes = services.start(scan_cache=False)
    assert any("Memory: imported 2 events" in n for n in notes)
    task = services.tasks.create("Open the docs", origin="browser")
    services.tasks.update(task["id"], status=T.FAILED, error="no browser")
    assert [e["kind"] for e in services.memory.events(kinds=["task.created", "task.finished"])] == \
        ["task.created", "task.finished"]
    assert services.memory.search_events("before the memory")
    services.shutdown()
