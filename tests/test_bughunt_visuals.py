"""Bug hunt (0.28+): the chart and the words of a reply must agree.

Each test replays a turn from the owner's own conversations (the phrasing is theirs) through the real chat
pipeline. Fixture evidence only: the "model" is tests/helpers.FakeOpenAI replaying scripted replies, so
these tests prove what Arnold sends and does, not what a real model would answer.
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from arnold.chat import ChatSession, _visual_record
from arnold.core import tasks as T
from arnold.core.config import ConfigStore
from arnold.core.conversations import ConversationStore
from arnold.core.credentials import CredentialStore
from arnold.core.identity import Brain
from helpers import FakeRuntime, pump, wait_until

# The bar chart the owner had on screen (conversation eec524823ef24392, Dec 24 2026).
SCORES = {"version": 2, "kind": "plot", "title": "Frontier model scores on a coding benchmark",
          "summary": "Three models compared.", "chart": "bar", "source": "Model's knowledge",
          "categories": ["Claude Fable 5.2", "GPT-6.2 Astra", "Claude Opus 5.5"],
          "series": [{"name": "Score", "values": [0.472, 0.462, 0.374]}]}


@pytest.fixture
def world(qapp, fake_openai, keyring_backend):
    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                               conversations=ConversationStore(), tasks=T.TaskStore(),
                               runtime=FakeRuntime(fake_openai.url, ready=True))
    return SimpleNamespace(s=services, chat=ChatSession(services), server=fake_openai)


def turn(qapp, w, text, visual=None):
    before = len(w.server.posts())
    assert w.chat.send(text, visual=visual)
    assert wait_until(qapp, lambda: not w.chat.busy, 15)
    assert wait_until(qapp, lambda: w.chat._visual_job is None, 15)
    pump(qapp, 0.05)
    return w.server.posts()[before:]


def on_screen(w, spec):
    """A reply with ``spec`` drawn, as the conversation stores it; returns the UI's context for it."""
    w.chat.conversation.add("user", "now a bar chart of the coding benchmark", status="ok")
    reply = w.chat.conversation.add("assistant", "Here are the scores.", status="ok",
                                    visual=_visual_record(spec, "model"))
    v = reply["visual"]
    return reply, {"conversation_id": w.chat.conversation.id, "message_id": reply["id"], "visual_id": v["id"],
                   "rev": v["rev"]}


def asked(post) -> str:
    return post["payload"]["messages"][-1]["content"]


def test_a_chart_edit_is_told_the_change_the_reply_announced(qapp, world):
    """The owner's "add one more model to this same graph": the reply said Grok 4.20 at 0.22, the chart drew
    Llama 4.1 at 0.251, because the chart edit was sent only the request, never the reply."""
    _, ctx = on_screen(world, SCORES)
    answer = "Added Grok 4.20 at 0.22 to the existing bar chart."
    revised = dict(SCORES, categories=SCORES["categories"] + ["Grok 4.20"],
                   series=[{"name": "Score", "values": [0.472, 0.462, 0.374, 0.22]}])
    world.server.script = [answer, json.dumps(revised)]
    posts = turn(qapp, world, "nice Arnold, so now add one more model to this same graph.", visual=ctx)
    assert len(posts) == 2                                                 # the reply, then the chart edit
    assert "Current panel" in asked(posts[1]) and answer in asked(posts[1])
    shown = world.chat.conversation.messages[-1]["visual"]
    assert shown["rev"] == 2 and shown["spec"]["categories"][-1] == "Grok 4.20"


def test_a_diagram_edit_is_told_the_change_the_reply_announced(qapp, world):
    graph = json.loads((Path(__file__).parent / "fixtures" / "visual" / "graph.json").read_text(encoding="utf-8"))
    _, ctx = on_screen(world, graph)
    answer = "Added a spell-check step after the transcription."
    world.server.script = [answer, json.dumps(graph)]
    posts = turn(qapp, world, "add one more step to this diagram", visual=ctx)
    assert len(posts) == 2 and "Current diagram" in asked(posts[1]) and answer in asked(posts[1])
