"""Visual answers in the real chat pipeline (ChatSession + a local OpenAI-compatible fake server).

Fixture evidence only: the "model" is tests/helpers.FakeOpenAI replaying scripted replies.
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from arnold.chat import ChatSession
from arnold.core import tasks as T
from arnold.core.config import ConfigStore
from arnold.core.conversations import ConversationStore
from arnold.core.credentials import CredentialStore
from arnold.core.identity import Brain
from helpers import FakeRuntime, pump, wait_until

GRAPH = json.loads((Path(__file__).parent / "fixtures" / "visual" / "graph.json").read_text(encoding="utf-8"))
ANSWER = "Your voice is transcribed, the model reasons, and the answer is spoken back."


@pytest.fixture
def world(qapp, fake_openai, keyring_backend):
    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                               conversations=ConversationStore(), tasks=T.TaskStore(),
                               runtime=FakeRuntime(fake_openai.url, ready=True))
    chat = ChatSession(services)
    ready, busy = [], []
    chat.visual_ready.connect(lambda c, m, o: ready.append((c, m, o)))
    chat.visual_busy.connect(busy.append)
    return SimpleNamespace(s=services, chat=chat, server=fake_openai, ready=ready, busy=busy)


def turn(qapp, w, text, visual=None, settle=True):
    before = len(w.server.posts())
    assert w.chat.send(text, visual=visual)
    assert wait_until(qapp, lambda: not w.chat.busy, 15)
    if settle:
        assert wait_until(qapp, lambda: w.chat._visual_job is None, 15)
    pump(qapp, 0.05)
    return w.server.posts()[before:]


def ctx_for(w, message, **extra):
    v = message["visual"]
    return {"conversation_id": w.chat.conversation.id, "message_id": message["id"], "visual_id": v["id"],
            "rev": v["rev"], **extra}


def test_show_me_produces_a_validated_diagram_after_the_answer(qapp, world):
    world.server.script = [ANSWER, json.dumps(GRAPH)]
    posts = turn(qapp, world, "Show me how voice input becomes an answer.")
    assert len(posts) == 2
    answer_req, visual_req = posts[0]["payload"], posts[1]["payload"]
    last_user = answer_req["messages"][-1]["content"]
    assert last_user.startswith("Show me how voice input") and "[Screen note: Arnold will draw a diagram of your explanation" in last_user
    assert "Never write JSON" in answer_req["messages"][0]["content"]
    assert "response_format" not in answer_req                       # the answer itself is unconstrained text
    fmt = visual_req["response_format"]
    assert fmt["type"] == "json_schema" and fmt["json_schema"]["schema"]["properties"]["kind"] == {"const": "graph"}
    assert visual_req["stream"] is False and ANSWER in visual_req["messages"][1]["content"]
    messages = world.chat.conversation.messages
    assert [m["role"] for m in messages] == ["user", "assistant"]           # no duplicated history
    assert messages[0]["content"] == "Show me how voice input becomes an answer."   # the note never shows
    reply = messages[1]
    assert reply["content"] == ANSWER and "{" not in reply["content"]       # JSON never in the transcript
    assert reply["visual"]["spec"] == GRAPH and reply["visual"]["rev"] == 1 and reply["visual"]["origin"] == "model"
    assert world.ready == [(world.chat.conversation.id, reply["id"], True)]
    assert world.busy == [True, False]
    saved = world.s.conversations.load(world.chat.conversation.id)          # survives a restart, offline
    assert saved.find(reply["id"])["visual"]["spec"] == GRAPH
    assert world.chat.conversation.context_messages()[-1] == {"role": "assistant", "content": ANSWER}


def test_one_repair_then_the_text_answer_stands(qapp, world):
    world.server.script = [ANSWER, '{"kind": "graph", "title": "x"}', json.dumps(GRAPH)]
    posts = turn(qapp, world, "Help me visualize how voice input becomes an answer")
    assert len(posts) == 3 and "That is not valid" in posts[2]["payload"]["messages"][-1]["content"]
    assert world.chat.conversation.messages[-1]["visual"]["spec"] == GRAPH
    world.server.script = [ANSWER, "no json here", '{"also": "bad"}']
    posts = turn(qapp, world, "Draw a diagram of the voice pipeline")
    assert len(posts) == 3                                                   # answer + pass + one repair, then stop
    last = world.chat.conversation.messages
    assert last[-2]["role"] == "assistant" and last[-2]["content"] == ANSWER and "visual" not in last[-2]
    assert last[-1]["role"] == "notice" and "couldn't draw" in last[-1]["content"]


def test_providers_without_json_schema_get_one_plain_retry(qapp, world):
    world.server.script = [ANSWER, ("needs_plain", json.dumps(GRAPH))]
    posts = turn(qapp, world, "Show me how voice input becomes an answer.")
    assert [("response_format" in p["payload"]) for p in posts] == [False, True, False]
    assert world.chat.conversation.messages[-1]["visual"]["spec"] == GRAPH


def test_a_new_turn_supersedes_a_visual_still_being_drawn(qapp, world):
    world.server.script = [ANSWER, ("delay", 1.0, json.dumps(GRAPH)), "Second answer."]
    assert world.chat.send("Show me how voice input becomes an answer.")
    assert wait_until(qapp, lambda: world.busy == [True], 10)
    first = world.chat.conversation.messages[-1]
    assert world.chat.send("Never mind, what time is it?")
    assert wait_until(qapp, lambda: not world.chat.busy, 10)
    pump(qapp, 1.5)                                                          # the slow visual reply arrives late
    assert "visual" not in first and world.ready == [] and world.busy == [True, False]


def test_chart_from_the_users_values_and_bars_without_inference(qapp, world):
    world.server.script = ["D is the slowest."]
    posts = turn(qapp, world, "Plot these render times in seconds. A 84, B 91, C 126, D 145.")
    assert len(posts) == 1                                                   # no visual pass: built in Python
    reply = world.chat.conversation.messages[-1]
    spec = reply["visual"]["spec"]
    assert [(p["label"], p["value"]) for p in spec["points"]] == [("A", 84), ("B", 91), ("C", 126), ("D", 145)]
    assert spec["unit"] == "s" and spec["illustrative"] is False and spec["source"] == "Values from your message"
    assert world.ready[-1] == (world.chat.conversation.id, reply["id"], True)
    before = len(world.server.posts())
    assert world.chat.send("Show it as bars", visual=ctx_for(world, reply))
    assert len(world.server.posts()) == before                               # zero inference calls
    edit = world.chat.conversation.messages[-1]
    assert edit["backend"] == "Arnold (local)" and edit["content"] == "Bars."
    assert edit["visual"]["id"] == reply["visual"]["id"] and edit["visual"]["rev"] == 2   # same logical visual
    assert edit["visual"]["spec"]["style"] == "bar" and edit["visual"]["spec"]["points"] == spec["points"]


def test_orbit_edits_keep_the_live_gravity(qapp, world):
    world.server.script = ["Speed against gravity decides the path."]
    turn(qapp, world, "Show me an orbit")
    orbit_msg = world.chat.conversation.messages[-1]
    assert orbit_msg["visual"]["spec"]["kind"] == "orbit"
    before = len(world.server.posts())
    live = ctx_for(world, orbit_msg, speed=1.0, gravity=1.32)                # the user moved the gravity slider
    assert world.chat.send("Keep gravity the same and change speed to 1.15", visual=live)
    edit = world.chat.conversation.messages[-1]
    assert edit["visual"]["spec"]["speed"] == 1.15 and edit["visual"]["spec"]["gravity"] == 1.32
    assert world.chat.send("speed 3", visual=ctx_for(world, edit))
    assert "0.65 to 1.35" in world.chat.conversation.messages[-1]["content"]
    assert "visual" not in world.chat.conversation.messages[-1]
    assert len(world.server.posts()) == before


def test_follow_up_about_a_selection_sends_only_verified_context(qapp, world):
    world.server.script = [ANSWER, json.dumps(GRAPH), "It checks the request before drawing."]
    turn(qapp, world, "Show me how voice input becomes an answer.")
    shown = world.chat.conversation.messages[-1]
    posts = turn(qapp, world, "What happens at this step?", visual=ctx_for(world, shown, selected="check"))
    sent = posts[0]["payload"]["messages"][-1]["content"]
    assert sent.startswith("What happens at this step?") and 'selected "Validation"' in sent
    user, reply = world.chat.conversation.messages[-2:]
    assert user["content"] == "What happens at this step?"
    assert reply["visual_focus"] == {"message_id": shown["id"], "visual_id": shown["visual"]["id"], "rev": 1,
                                     "item": "check"}
    for stale in (ctx_for(world, shown, selected="check", rev=2),               # another revision
                  dict(ctx_for(world, shown, selected="check"), conversation_id="other")):
        world.server.script = ["ok"]
        posts = turn(qapp, world, "What happens at this step?", visual=stale)
        assert "[" not in posts[0]["payload"]["messages"][-1]["content"]        # discarded entirely
    world.server.script = ["ok"]                                                 # right visual, foreign id
    posts = turn(qapp, world, "What happens at this step?", visual=ctx_for(world, shown, selected="nope"))
    sent = posts[0]["payload"]["messages"][-1]["content"]
    assert "The user selected" not in sent and "Nothing is selected" in sent
    assert "visual_focus" not in world.chat.conversation.messages[-1]


def test_disabled_reasoning_still_plots_the_users_numbers(qapp, world):
    world.s.config.set("reasoning.mode", "disabled")
    assert world.chat.send("Plot these render times in seconds. A 84, B 91")
    reply = world.chat.conversation.messages[-1]
    assert reply["backend"] == "Arnold (local)" and reply["visual"]["spec"]["kind"] == "chart"
    assert world.server.posts() == []
    assert world.chat.send("Show me how voice input becomes an answer.") is False    # needs a model: unsent
    assert world.chat.conversation.messages[-1]["role"] == "notice"


def test_mode_off_and_auto_with_an_api_make_no_extra_requests(qapp, world):
    world.s.config.set("visual.mode", "off")
    world.server.script = [ANSWER]
    posts = turn(qapp, world, "Show me how voice input becomes an answer.")
    assert len(posts) == 1 and "[" not in posts[0]["payload"]["messages"][-1]["content"]
    assert "Never write JSON" not in posts[0]["payload"]["messages"][0]["content"]
    world.s.config.set("visual.mode", "auto")
    long = "First, the mic records.\n1. Record\n2. Transcribe\n3. Reason\n4. Speak\nThen it is done. " * 4
    world.server.script = [long, json.dumps(GRAPH)]
    posts = turn(qapp, world, "How does the voice pipeline work?")
    assert len(posts) == 2 and world.ready[-1][2] is False                 # auto: offered, not forced open
    world.server.script = ["hello there"]
    assert len(turn(qapp, world, "hi")) == 1


# The reply a real Qwen3-4B gave on 2026-12-15 when the old prompt said "the screen can show visuals".
REAL_REPLY = ("Hey there. I run on your computer—no cloud, no middlemen. Just pure local code, like a trusted "
              "sidekick in your own system. I watch your commands, process them, and give you clear, honest answers. "
              "No data ever leaves your machine. Simple, safe, and totally under your control.\n\n"
              "[Screen shows a simple diagram: a local computer with a small icon labeled \"Arnold\" feeding into it, "
              "with a red line going out to \"user\" and a big \"no internet\" sign.]")
USER_ASK = "hi Arnold, explane me how you work"


@pytest.mark.parametrize("mode", ["request", "auto"])
def test_explain_how_you_work_draws_a_diagram_and_hides_the_fake_one(qapp, world, mode):
    world.s.config.set("visual.mode", mode)
    world.server.script = [REAL_REPLY, json.dumps(GRAPH)]
    posts = turn(qapp, world, USER_ASK)
    assert len(posts) == 2                                       # a process question: the diagram pass runs
    system = posts[0]["payload"]["messages"][0]["content"]
    assert "words only" in system and "can show" not in system and "square brackets" not in system
    assert "Arnold will draw a diagram" in posts[0]["payload"]["messages"][-1]["content"]
    assert "Screen shows" not in posts[1]["payload"]["messages"][1]["content"]   # never drawn from the fake claim
    reply = world.chat.conversation.messages[-1]
    assert reply["visual"]["spec"] == GRAPH and world.ready[-1][2] is False      # opens unless a visual is up
    assert reply["content"] == REAL_REPLY                                     # stored as the model wrote it...
    history = world.chat.conversation.context_messages()[-1]["content"]
    assert "Screen shows" not in history and history.endswith("under your control.")   # ...never replayed


def test_an_external_api_draws_too_even_without_json_schema_support(qapp, world):
    """An OpenAI-compatible API profile (here the fake server behind one) that rejects
    response_format with HTTP 422, then answers in prose with the JSON inside and its own field names."""
    from test_chat_session import add_api_profile

    add_api_profile(world, url=world.server.url + "/v1")
    world.s.config.set("reasoning.mode", "api")
    other_shape = {"title": "How Arnold works", "nodes": [
        {"id": "You", "name": "Your message", "description": "What you type or say."},
        {"id": "Model", "name": "Reasoning model", "description": "Writes the answer."},
        {"id": "Voice", "name": "Voice", "description": "Speaks it."}],
        "links": [{"from": "You", "to": "Model"}, {"from": "Model", "to": "Voice"}]}
    world.server.script = [REAL_REPLY, 422, "Here you go:\n```json\n" + json.dumps(other_shape) + "\n```"]
    posts = turn(qapp, world, USER_ASK)
    assert len(posts) == 3
    assert "response_format" in posts[1]["payload"] and "response_format" not in posts[2]["payload"]
    spec = world.chat.conversation.messages[-1]["visual"]["spec"]
    assert [n["label"] for n in spec["nodes"]] == ["Your message", "Reasoning model", "Voice"]
    assert [(e["source"], e["target"]) for e in spec["edges"]] == [("you", "model"), ("model", "voice")]
    assert world.chat.conversation.messages[-1]["role"] == "assistant"         # no failure notice


def test_a_diagram_that_cannot_be_drawn_is_always_explained(qapp, world):
    world.server.script = [REAL_REPLY, "I am unable to draw.", "Still no diagram, sorry."]
    turn(qapp, world, USER_ASK)                                  # implicit (process question), not "show me"
    last = world.chat.conversation.messages[-1]
    assert last["role"] == "notice" and "couldn't draw" in last["content"]
