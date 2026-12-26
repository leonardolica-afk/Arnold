"""Identity (.Brain), conversations and the shared task store."""
from __future__ import annotations

import json

from arnold.core import tasks as T
from arnold.core.conversations import Conversation, ConversationStore
from arnold.core.identity import Brain


# -- .Brain/arnold.brain ---------------------------------------------------------------
def test_brain_is_created_with_defaults_and_persists(isolated_data_dir):
    brain = Brain()
    assert brain.path == isolated_data_dir / ".Brain" / "arnold.brain"
    assert brain.path.is_file() and brain.name == "Arnold"
    brain.update("identity", {"name": "Arnie"})
    brain.update("user", {"name": "Sam", "notes": ["likes tea", "  ", "works nights"]})
    again = Brain()
    assert again.name == "Arnie"
    assert again.get("user")["notes"] == ["likes tea", "works nights"]


def test_private_section_only_with_permission():
    # values Arnold's own record cannot contain: every prompt carries its newest changes (0.41), and 0.49's began
    # "Portuguese: ..." ("Sam" would also be found inside "Sample")
    brain = Brain()
    brain.update("user", {"name": "Zephrine", "preferred_language": "Valdorian", "notes": ["allergic to quokkas"]})
    private = brain.system_prompt(include_private=True)
    public = brain.system_prompt(include_private=False)
    for fact in ("Zephrine", "Valdorian", "allergic to quokkas"):
        assert fact in private and fact not in public
    assert "never invent memories" in public


def test_brain_normalises_bad_values(isolated_data_dir):
    path = isolated_data_dir / ".Brain" / "arnold.brain"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"identity": {"name": "  ", "role": 5}, "persona": {"humor": 400, "honesty": "x"},
                                "user": {"notes": "not a list"}, "secrets": {"key": "x"}}), encoding="utf-8")
    brain = Brain()
    assert brain.name == "Arnold"
    persona = brain.get("persona")
    assert persona["humor"] == 100 and persona["honesty"] == 95
    assert brain.get("user")["notes"] == []
    assert brain.get("secrets") == {}                 # unknown sections are not loaded
    brain.update("persona", {"humor": 10})
    assert "secrets" not in json.loads(path.read_text(encoding="utf-8"))


# -- conversations -----------------------------------------------------------------------
def test_only_completed_exchanges_become_context():
    conv = Conversation()
    conv.add("user", "q1", status="ok")
    conv.add("assistant", "a1", status="ok")
    conv.add("user", "q2", status="ok")
    conv.add("assistant", "partial", status="stopped")       # stopped: not replayed
    conv.add("user", "q3", status="failed")
    conv.add("assistant", "HTTP 500", status="error")        # errors: not replayed
    conv.add("notice", "Reasoning is disabled", status="error")
    conv.add("user", "q4", status="ok")
    conv.add("assistant", "a4", status="ok")
    assert conv.context_messages() == [{"role": "user", "content": "q1"}, {"role": "assistant", "content": "a1"},
                                       {"role": "user", "content": "q4"}, {"role": "assistant", "content": "a4"}]


def test_browser_results_become_an_exchange():
    conv = Conversation()
    conv.add("task", "Find the port", status="succeeded", task_id="t1")
    conv.add("assistant", "Browser task finished: 8765", status="browser_result", task_id="t1")
    assert conv.context_messages() == [
        {"role": "user", "content": "[Browser task I authorized] Find the port"},
        {"role": "assistant", "content": "Browser task finished: 8765"}]


def test_title_from_first_user_message():
    conv = Conversation()
    conv.add("user", "How do I bake bread?\nsecond line")
    assert conv.title == "How do I bake bread?"


def test_conversation_store_round_trip(isolated_data_dir):
    store = ConversationStore()
    conv = Conversation()
    conv.add("user", "hello", status="ok")
    store.save(conv)
    loaded = store.load(conv.id)
    assert loaded and loaded.messages[0]["content"] == "hello"
    assert store.list()[0]["id"] == conv.id
    store.delete(conv.id)
    assert store.load(conv.id) is None and store.list() == []


def test_conversation_ids_cannot_escape_the_folder(isolated_data_dir):
    store = ConversationStore()
    assert store._path("../../evil").parent == store.root
    assert store.load("../config") is None


# -- tasks -------------------------------------------------------------------------------
def test_task_lifecycle_and_final_states(qapp):
    store = T.TaskStore()
    seen = []
    store.changed.connect(seen.append)
    task = store.create("  Open docs  ", origin="chat", conversation_id="c1")
    assert task["status"] == T.PROPOSED and task["goal"] == "Open docs"
    store.update(task["id"], status=T.RUNNING)
    store.update(task["id"], status=T.SUCCEEDED, result="done")
    store.update(task["id"], status=T.FAILED)                   # a finished task never changes state again
    assert store.get(task["id"])["status"] == T.SUCCEEDED
    store.update(task["id"], metrics={"steps": 2})              # other fields may still be annotated
    assert store.get(task["id"])["metrics"] == {"steps": 2}
    assert seen and set(seen) == {task["id"]}


def test_running_tasks_are_failed_honestly_after_a_restart(qapp):
    store = T.TaskStore()
    task = store.create("x", origin="browser")
    store.update(task["id"], status=T.RUNNING)
    reloaded = T.TaskStore()
    assert reloaded.get(task["id"])["status"] == T.FAILED
    assert "closed" in reloaded.get(task["id"])["error"]


def test_steps_are_capped_and_recent_is_newest_first(qapp):
    store = T.TaskStore()
    first = store.create("a", origin="browser")
    second = store.create("b", origin="browser")
    for n in range(130):
        store.append_step(first["id"], {"n": n})
    assert len(store.get(first["id"])["steps"]) == 100
    assert [t["id"] for t in store.recent(2)] == [second["id"], first["id"]]
