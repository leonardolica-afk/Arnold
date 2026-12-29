"""API models (0.85): answers that are not cut, the thinking knob, and limits that are waited for."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from arnold.chat import ChatSession
from arnold.core import tasks as T
from arnold.core.config import ConfigStore
from arnold.core.conversations import ConversationStore
from arnold.core.credentials import CredentialStore
from arnold.core.identity import Brain
from arnold.llm import remote
from helpers import FakeRuntime, wait_until

G = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
O = "https://api.openai.com/v1/chat/completions"
HARD = "Compare the two proofs in detail and tell me which one holds."


def body(**err) -> bytes:
    return json.dumps([{"error": err}]).encode()                     # Google wraps its errors in a list


@pytest.mark.parametrize("url, model, effort, text, said", [
    (G, "gemini-3.8-flash", "medium", HARD, "medium"), (G, "gemini-3.8-flash", "medium", "hi there", "low"), (G, "gemini-4-hydrogen", "xhigh", "hi", "high"),
    (G, "gemini-4-carbon", "none", HARD, "low"), (G, "gemini-2.5-flash", "none", HARD, "none"), (G, "gemini-2.5-pro", "none", HARD, "low"), (G, "gemini-4-neon", "", HARD, ""),
    (G, "gemma-4-27b-it", "medium", HARD, ""), (O, "gpt-5.2", "low", HARD, "low"), (O, "gpt-4o", "low", HARD, ""), ("https://openrouter.ai/api/v1/chat/completions", "google/gemini-4-neon", "low", HARD, "")])
def test_the_thinking_knob_speaks_the_providers_words(url, model, effort, text, said):
    extra, room = remote.fields(url, model, effort, text)
    assert extra == ({"reasoning_effort": said} if said else {})
    assert (room >= 2048) == remote.thinks(model)


@pytest.mark.parametrize("model", ["gpt-4o", "claude-sonnet", "gemini-1.5-pro", "gemini-2.0-flash", "llama-3.3-70b", "fake-model"])
def test_a_model_that_does_not_think_keeps_the_limit_the_user_set(model):
    assert remote.fields(O, model, "medium", HARD) == ({}, 0)


def test_the_room_for_thoughts_leaves_half_of_a_small_context():
    assert remote.fields(G, "gemini-3.8-flash", "xhigh", HARD, 8192)[1] == 4096


@pytest.mark.parametrize("status, said, header, wait, quota", [
    (429, body(message="Quota exceeded", details=[{"@type": "x.RetryInfo", "retryDelay": "17s"}]), "", 17.0, ""),
    (429, body(message="Please retry in 3.5s."), "", 3.5, ""), (429, body(message="slow down"), "12", 12.0, ""), (429, body(message="slow down"), "Wed, 21 Oct", None, ""),
    (429, body(message="Quota exceeded", details=[{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}, {"retryDelay": "9s"}]), "", 9.0, "day"),
    (429, b'{"error": {"message": "You exceeded your current quota", "code": "insufficient_quota"}}', "", None, "money"), (503, body(message="overloaded"), "", None, ""), (429, b"<html>", "", None, "")])
def test_what_a_refusal_says_about_time(status, said, header, wait, quota):
    assert remote.trouble(status, said, header) == {"wait_s": wait, "quota": quota}


def test_patience_has_an_end():
    r = {"status": 429, "wait_s": 3.0, "quota": ""}
    assert remote.patience(r, 0) == 3.5 and remote.patience(r, 2) is None
    assert remote.patience({**r, "wait_s": 300}, 0) is None and remote.patience({**r, "quota": "day"}, 0) is None
    assert remote.patience({"status": 503, "wait_s": None}, 1) == remote.WAITS_S[1]
    assert remote.patience({"status": 401}, 0) is None and remote.patience({**r, "text": "half an answer"}, 0) is None


# -- in the chat ---------------------------------------------------------------------------------------------------------------
@pytest.fixture
def world(qapp, fake_openai, keyring_backend, monkeypatch):
    cfg = ConfigStore()
    cfg.set("visual.mode", "off")
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(), conversations=ConversationStore(),
                               tasks=T.TaskStore(), runtime=FakeRuntime(fake_openai.url, ready=False))
    p = cfg.upsert_api_profile({"name": "Cloud", "base_url": fake_openai.url + "/v1", "model": "gemini-3.8-flash"})
    cfg.set("reasoning.active_api_profile", p["id"])
    cfg.set("reasoning.mode", "api")
    monkeypatch.setattr(remote, "GOOGLE", "127.0.0.1")                 # the fake server plays Google
    monkeypatch.setattr(remote, "WAITS_S", (0.05, 0.05))
    return SimpleNamespace(s=services, chat=ChatSession(services), server=fake_openai)


def ask(qapp, world, text=HARD):
    assert world.chat.send(text)
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    return world.chat.conversation.messages[-1]


def test_an_api_model_gets_room_to_think_and_the_knobs_position(qapp, world):
    assert ask(qapp, world)["status"] == "ok"
    sent = world.server.posts()[-1]["payload"]
    assert sent["reasoning_effort"] == "medium" and sent["max_tokens"] == 1024 + remote.ROOM["medium"]
    assert "thinking_budget_tokens" not in sent and "chat_template_kwargs" not in sent


def test_a_provider_that_refuses_the_field_is_asked_without_it_and_not_offered_it_again(qapp, world):
    world.server.script = [400, "Fine.", "Good."]
    assert ask(qapp, world)["content"] == "Fine."
    assert ask(qapp, world)["content"] == "Good."
    assert ["reasoning_effort" in p["payload"] for p in world.server.posts()] == [True, False, False]
    assert all(p["payload"]["max_tokens"] > 1024 for p in world.server.posts())


def test_a_request_that_is_wrong_for_another_reason_ends_with_its_error(qapp, world):
    world.server.script = [400, 400, "never"]
    m = ask(qapp, world)
    assert m["status"] == "error" and m["error_kind"] == "bad_request" and len(world.server.posts()) == 2


def test_a_busy_provider_is_waited_for_and_the_wait_is_shown(qapp, world, monkeypatch):
    monkeypatch.setattr(remote, "WAITS_S", (0.6, 0.6))
    world.server.script = [503, "Here I am."]
    assert world.chat.send(HARD)
    assert wait_until(qapp, lambda: world.chat.doing()[0] == "waiting", 5)
    assert wait_until(qapp, lambda: not world.chat.busy, 10)
    assert world.chat.conversation.messages[-1]["content"] == "Here I am." and world.chat.doing()[0] == ""


def test_waiting_ends_after_two_tries_and_says_why(qapp, world):
    world.server.script = [429, 429, 429, "never"]
    m = ask(qapp, world)
    assert m["status"] == "error" and m["error_kind"] == "rate_limit" and "no more requests right now" in m["content"]
    assert len(world.server.posts()) == 3
    world.server.script = [429, "Better."]
    assert ask(qapp, world)["content"] == "Better."                    # the next turn counts from the beginning


def test_stop_ends_the_waiting(qapp, world, monkeypatch):
    monkeypatch.setattr(remote, "WAITS_S", (30.0, 30.0))
    world.server.script = [429, "never"]
    assert world.chat.send(HARD)
    assert wait_until(qapp, lambda: world.chat.doing()[0] == "waiting", 5)
    world.chat.stop()
    assert not world.chat.busy and world.chat.conversation.messages[-1]["status"] == "stopped"
    assert len(world.server.posts()) == 1


def test_an_answer_that_was_all_thought_is_asked_for_again_with_less_thinking(qapp, world):
    world.server.script = [("think", "hm " * 50, "", "length"), "Short and whole."]
    assert ask(qapp, world)["content"] == "Short and whole."
    first, second = (p["payload"] for p in world.server.posts())
    assert first["reasoning_effort"] == "medium" and second["reasoning_effort"] == "low" and second["max_tokens"] >= first["max_tokens"]


def test_an_empty_answer_is_never_shown_as_one(qapp, world):
    world.server.script = [("think", "hm", "", "length"), ("think", "hm", "", "length")]
    m = ask(qapp, world)
    assert m["status"] == "error" and m["content"] and len(world.server.posts()) == 2


def test_a_local_model_is_not_waited_for(qapp, world):
    world.s.config.set("reasoning.mode", "local")
    world.s.runtime.state = "ready"
    world.server.script = [503, "never"]
    assert ask(qapp, world)["status"] == "error" and len(world.server.posts()) == 1


def test_googles_own_words_for_the_day_are_explained():
    said = remote.explained({"kind": "rate_limit", "error": "Rate limited.", "quota": "day"}, G)
    assert "Today's quota" in said and "midnight Pacific" in said and said.endswith("Rate limited.")
