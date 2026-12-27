"""The chat core (ported from test_ui.py, test_local_routing_ui.py and test_use_in_chat_r6.py,
which tested the removed window directly).

Deliberate change: switching model or backend no longer clears or asks to clear the history.
The Phase 1 requirement is one persistent identity and context across model swaps and
local/API switches, so the history is kept and sent to the newly selected model.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from arnold.chat import ChatSession
from arnold.core import tasks as T
from arnold.core.config import ConfigStore
from arnold.core.conversations import ConversationStore
from arnold.core.credentials import CredentialStore
from arnold.core.identity import Brain
from helpers import FakeRuntime, instructions, pump, wait_until

API_KEY = "sk-remote-abcdefghijklmnop"


@pytest.fixture
def world(qapp, fake_openai, keyring_backend):
    cfg = ConfigStore()
    brain = Brain()
    brain.update("user", {"name": "Sam", "notes": ["likes teal"]})
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=brain,
                               conversations=ConversationStore(), tasks=T.TaskStore(),
                               runtime=FakeRuntime(fake_openai.url, ready=True))
    session = ChatSession(services)
    added = []
    session.message_added.connect(added.append)
    return SimpleNamespace(s=services, chat=session, server=fake_openai, added=added)


def send_and_wait(qapp, world, text):
    assert world.chat.send(text)
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    pump(qapp, 0.05)
    return world.chat.conversation.messages[-1]


def add_api_profile(world, url="https://api.example.com/v1"):
    cfg = world.s.config
    profile = cfg.upsert_api_profile({"name": "Remote", "base_url": url, "model": "big"})
    cfg.set("reasoning.active_api_profile", profile["id"])
    world.s.credentials.remember(profile["id"], url, API_KEY)
    return profile


def test_disabled_backend_never_fabricates_a_reply(qapp, world):
    assert world.chat.send("hello") is False
    roles = [(m["role"], m.get("status")) for m in world.chat.conversation.messages]
    assert roles == [("user", "unsent"), ("notice", "error")]
    assert "disabled" in world.chat.conversation.messages[-1]["content"].lower()
    assert world.server.posts() == []


def test_local_not_ready_does_not_fall_back_to_the_api(qapp, world):
    add_api_profile(world)
    world.s.config.set("reasoning.mode", "local")
    world.s.runtime.state = "stopped"
    assert world.chat.send("hello") is False
    assert world.chat.conversation.messages[-1]["role"] == "notice"
    assert world.server.posts() == []


def test_local_chat_uses_the_runtime_key_and_private_context(qapp, world):
    add_api_profile(world)
    world.s.config.set("reasoning.mode", "local")
    world.s.config.set("reasoning.stream", False)
    reply = send_and_wait(qapp, world, "first question")
    assert reply["role"] == "assistant" and reply["status"] == "ok" and reply["content"] == world.server.reply
    assert reply["endpoint_kind"] == "local" and reply["backend"].startswith("Local ·")
    request = world.server.posts()[-1]
    assert request["headers"]["Authorization"] == "Bearer local-runtime-key-123456"
    assert API_KEY not in str(request)
    system = request["payload"]["messages"][0]
    assert system["role"] == "system" and "Sam" in system["content"] and "likes teal" in system["content"]


def test_history_survives_a_model_switch(qapp, world):
    world.s.config.set("reasoning.mode", "local")
    send_and_wait(qapp, world, "my favourite colour is teal")
    world.s.runtime.model = {"filename": "Other-3B-Q8_0.gguf", "key": "k2"}       # another model now loaded
    reply = send_and_wait(qapp, world, "what is my favourite colour?")
    messages = world.server.posts()[-1]["payload"]["messages"]
    assert [m["content"] for m in messages if m["role"] == "user"] == ["my favourite colour is teal",
                                                                       "what is my favourite colour?"]
    assert "Other-3B-Q8_0" in reply["backend"]


def test_api_mode_keeps_the_private_profile_unless_allowed(qapp, world):
    add_api_profile(world, url=world.server.url + "/v1")
    world.s.config.set("reasoning.mode", "api")
    send_and_wait(qapp, world, "hi")
    request = world.server.posts()[-1]
    assert request["headers"]["Authorization"] == f"Bearer {API_KEY}"
    assert "Sam" not in instructions(request["payload"]["messages"][0]["content"])     # (the record may say "Same")
    world.s.config.set("privacy.share_profile_with_api", True)
    send_and_wait(qapp, world, "hi again")
    assert "Sam" in world.server.posts()[-1]["payload"]["messages"][0]["content"]


def test_errors_are_shown_as_errors(qapp, world):
    world.s.config.set("reasoning.mode", "local")
    world.server.behaviour = "http500"
    reply = send_and_wait(qapp, world, "hi")
    assert reply["status"] == "error" and reply["error_kind"] == "server" and world.server.reply not in reply["content"]
    user = world.chat.conversation.messages[-2]
    assert user["status"] == "failed"


def test_stop_keeps_a_partial_answer_out_of_the_context(qapp, world):
    world.s.config.set("reasoning.mode", "local")
    world.server.behaviour = "slow_stream"
    world.server.reply = "one two three four five six"
    assert world.chat.send("tell me a story")
    assert wait_until(qapp, lambda: world.chat.conversation.messages[-1]["content"], 10)
    world.chat.stop()
    assert wait_until(qapp, lambda: not world.chat.busy, 10)
    stopped = world.chat.conversation.messages[-1]
    assert stopped["status"] == "stopped" and stopped["content"]
    world.server.behaviour = "ok"
    world.server.reply = "fine"
    send_and_wait(qapp, world, "next")
    sent = [m["content"] for m in world.server.posts()[-1]["payload"]["messages"]]
    assert "tell me a story" not in sent


def test_only_one_request_at_a_time(qapp, world):
    world.s.config.set("reasoning.mode", "local")
    world.server.behaviour = "slow_stream"
    assert world.chat.send("one")
    assert world.chat.send("two") is False
    world.chat.stop()
    assert wait_until(qapp, lambda: not world.chat.busy, 10)


def test_conversations_persist_and_reopen(qapp, world):
    world.s.config.set("reasoning.mode", "local")
    send_and_wait(qapp, world, "remember this")
    conv_id = world.chat.conversation.id
    again = ChatSession(world.s)
    assert again.conversation.id == conv_id and again.conversation.messages[0]["content"] == "remember this"
    again.new_conversation()
    assert again.conversation.messages == [] and again.open(conv_id)


def test_chats_never_write_to_the_brain(qapp, world):
    before = world.s.brain.path.read_bytes()
    world.s.config.set("reasoning.mode", "local")
    send_and_wait(qapp, world, "my name is actually Alex and I live in Lisbon")
    assert world.s.brain.path.read_bytes() == before


def test_browser_task_result_comes_back_into_the_chat(qapp, world):
    task = world.chat.propose_browser_task("Find the port on https://docs.python.org/3/")
    card = world.chat.conversation.messages[-1]
    assert card["role"] == "task" and card["status"] == T.PROPOSED and card["task_id"] == task["id"]
    assert "docs.python.org" in card["plan"] and "read-only" in card["plan"]
    world.s.tasks.update(task["id"], status=T.RUNNING)
    world.s.tasks.update(task["id"], status=T.SUCCEEDED, result="Port 8765.")
    pump(qapp, 0.05)
    last = world.chat.conversation.messages[-1]
    assert last["role"] == "assistant" and last["status"] == "browser_result" and "Port 8765." in last["content"]
    assert card["status"] == T.SUCCEEDED
    world.s.tasks.update(task["id"], status=T.SUCCEEDED)               # no duplicate result message
    assert sum(1 for m in world.chat.conversation.messages if m.get("status") == "browser_result") == 1
    context = world.chat.conversation.context_messages()
    assert context[-1]["content"].endswith("Port 8765.")


def test_rejected_tasks_add_no_result(qapp, world):
    task = world.chat.propose_browser_task("do something")
    world.s.tasks.update(task["id"], status=T.REJECTED)
    pump(qapp, 0.05)
    assert world.chat.conversation.messages[-1]["role"] == "task"
    assert world.chat.propose_browser_task("   ") is None
