"""Arnold's starting character and the greeting when it opens."""
from __future__ import annotations

import datetime as dt
import json
from types import SimpleNamespace

import pytest

from arnold.chat import ChatSession
from arnold.core import tasks as T
from arnold.core.config import ConfigStore
from arnold.core.conversations import ConversationStore
from arnold.core.credentials import CredentialStore
from arnold.core.identity import _PREVIOUS_PERSONA, STYLE_NOTES, Brain
from helpers import FakeRuntime, instructions, pump, wait_until


def test_the_default_character_is_brief_and_deadpan(isolated_data_dir):
    brain = Brain()
    persona = brain.get("persona")
    assert persona["style_notes"] == STYLE_NOTES and persona["humor"] == 70 and persona["directness"] == 85
    prompt = brain.system_prompt(include_private=False)
    visual_line = "The app itself sometimes draws a visual separately"
    words_only = "You answer in words only"
    assert "short, natural replies" in prompt and "read aloud" not in instructions(prompt) and visual_line in prompt
    spoken = brain.system_prompt(include_private=False, spoken=True, diagrams=False)
    assert "read aloud" in spoken and visual_line not in spoken
    # the model may never claim to show a picture, whether visuals are on or off
    assert words_only in prompt and words_only in spoken


def test_the_model_talks_to_the_user_not_about_them(isolated_data_dir):
    # model checks, 0.35: Qwen3 4B answered "Canberra. Though I'm not sure if that's what the user meant, maybe
    # they were testing if I'd say Sydney"; the character's humor is the owner's, talking about "the user" is not
    prompt = Brain().system_prompt(include_private=False)
    assert 'Speak to the user directly, as "you"' in prompt and 'never about "the user"' in prompt
    assert "Once you have answered, stop" in prompt


def test_untouched_old_defaults_are_upgraded_once_but_custom_personas_are_kept(isolated_data_dir):
    path = isolated_data_dir / ".Brain" / "arnold.brain"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"persona": _PREVIOUS_PERSONA, "identity": {"name": "Arnold"}}), encoding="utf-8")
    assert Brain().get("persona")["style_notes"] == STYLE_NOTES
    custom = dict(_PREVIOUS_PERSONA, humor=10)
    path.write_text(json.dumps({"persona": custom}), encoding="utf-8")
    assert Brain().get("persona") == custom


@pytest.fixture
def world(qapp, fake_openai, keyring_backend):
    cfg = ConfigStore()
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                               conversations=ConversationStore(), tasks=T.TaskStore(),
                               runtime=FakeRuntime(fake_openai.url, ready=True))
    session = ChatSession(services)
    return SimpleNamespace(s=services, chat=session, server=fake_openai)


def test_a_local_model_writes_the_greeting_and_it_is_not_context(qapp, world):
    world.s.config.set("reasoning.mode", "local")
    world.server.reply = "Morning. Coffee first, or straight to work?"
    assert world.chat.greet(now_text="Tuesday 15 December 2026, 09:12 (morning)")
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    greeting = world.chat.conversation.messages[-1]
    assert greeting["role"] == "assistant" and greeting["kind"] == "greeting" and greeting["status"] == "ok"
    post = world.server.posts()[0]["payload"]
    assert post["max_tokens"] == 120
    note = post["messages"][-1]["content"]
    assert "09:12" in note and "first conversation" in note
    world.server.reply = "Sure."
    assert world.chat.send("hello")
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    sent = world.server.posts()[1]["payload"]["messages"]
    assert all("Coffee first" not in m["content"] for m in sent)          # the greeting is not context


def test_the_greeting_never_claims_arnold_thought_between_talks(qapp, world):
    # the owner's greeting of 2026-12-25, given the last conversation's title: "I've been thinking about that last
    # message of mine - turns out I was a bit ahead of myself" (Arnold was not running in between)
    old = world.chat.conversation
    old.add("user", "Hello Arnold, tell me about the latests updates")
    old.updated = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=20)).isoformat()
    world.s.conversations.save(old)
    world.chat.new_conversation()
    world.s.config.set("reasoning.mode", "local")
    world.server.reply = "Morning."
    assert world.chat.greet(now_text="Friday 25 December 2026, 09:12 (morning)")
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    note = world.server.posts()[-1]["payload"]["messages"][-1]["content"]
    assert "You last talked 20 hours ago" in note
    assert "you were not running" in note and "never say that you were thinking" in note


@pytest.mark.parametrize("mode", ["disabled", "api"])
def test_no_model_or_a_paid_api_gets_a_scripted_line_and_no_request(qapp, world, mode):
    if mode == "api":
        profile = world.s.config.upsert_api_profile({"name": "Remote", "base_url": world.server.url + "/v1",
                                                    "model": "m"})
        world.s.config.set("reasoning.active_api_profile", profile["id"])
        world.s.credentials.remember(profile["id"], world.server.url + "/v1", "sk-test-abcdefghijklmnop")
    world.s.config.set("reasoning.mode", mode)
    assert world.chat.greet()
    pump(qapp, 0.1)
    greeting = world.chat.conversation.messages[-1]
    assert greeting["backend"] == "Arnold (scripted)" and greeting["kind"] == "greeting"
    assert world.server.posts() == []                                     # nothing paid, nothing remote


def test_an_old_conversation_is_closed_before_greeting(qapp, world):
    conv = world.chat.conversation
    conv.add("user", "earlier")
    conv.updated = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=3)).isoformat()
    old_id = conv.id
    world.chat.greet()
    assert world.chat.conversation.id != old_id
    assert [m["kind"] for m in world.chat.conversation.messages] == ["greeting"]
