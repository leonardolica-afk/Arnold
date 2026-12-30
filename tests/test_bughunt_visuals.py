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


@pytest.mark.parametrize("chart, name", [("bar_horizontal", "horizontal bar chart"), ("bar_grouped", "grouped bar chart"),
                                         ("bar_stacked", "stacked bar chart"), ("area_stacked", "stacked area chart"),
                                         ("bar_race", "bar chart race"), ("boxplot", "box plot"),
                                         ("heatmap", "heat map"), ("sankey", "Sankey diagram"), ("bar", "bar chart")])
def test_the_reply_is_told_the_chart_by_its_everyday_name(chart, name):
    # both Muse runs told the owner about "the bar horizontal chart beside this"
    from arnold.visual import planner
    assert planner.what_is({"kind": "plot", "chart": chart}) == name


# -- the pipeline replay with the owner's 27B (2026-12-24, real model, the search replayed) ----------------------
# The first chart held eight models read from benchmarkalmanac.com; "show me 5 models" cut it to five; then
# "add one more model" got Llama 4.1 at 0.241 (invented) in one run and Grok 4.20 at 0.25 (the page says 0.22)
# in the other: the dropped figures were nowhere in what the model saw. And the five-model chart, figures from
# the web, was labelled "Approximate figures from the model's knowledge; not verified".
WEB = "Figures from benchmarkalmanac.com (web, read by the model)"
EIGHT = {"version": 2, "kind": "plot", "title": "Frontier-Eng coding benchmark scores (Dec 2026)",
         "summary": "Eight models.", "chart": "bar_horizontal", "source": WEB,
         "categories": ["Claude Opus 4.6", "GPT-5.4", "GLM-5", "Gemini 3.1 Pro", "DeepSeek-V3.2", "Grok 4.20",
                        "Seed2.0 Pro", "Qwen3-Coder-Next"],
         "series": [{"name": "Score", "values": [0.533, 0.454, 0.347, 0.284, 0.269, 0.22, 0.206, 0.17]}]}


def trimmed(spec, n, **extra):
    return dict(spec, categories=spec["categories"][:n], series=[{"name": "Score", "values":
                                                                  spec["series"][0]["values"][:n]}], **extra)


def chart_history(w):
    """Rev 1 (eight models, from the web) and rev 2 (the top five) of one chart; the UI's context for rev 2."""
    w.chat.conversation.add("user", "now a bar chart with the models and its scores", status="ok")
    first = _visual_record(EIGHT, "model")
    first["hosts"] = ["benchmarkalmanac.com"]
    w.chat.conversation.add("assistant", "Claude Opus 4.6 leads at 0.533.", status="ok", visual=first)
    w.chat.conversation.add("user", "show me 5 models in this same graph", status="ok")
    second = _visual_record(trimmed(EIGHT, 5), "edit", first["id"], 2)
    second["hosts"] = ["benchmarkalmanac.com"]
    reply = w.chat.conversation.add("assistant", "Top five.", status="ok", visual=second)
    return {"conversation_id": w.chat.conversation.id, "message_id": reply["id"], "visual_id": first["id"], "rev": 2}


def test_the_reply_is_told_the_figures_the_chart_showed_before(qapp, world):
    ctx = chart_history(world)
    world.server.script = ["Added Grok 4.20 at 0.22.", json.dumps(trimmed(EIGHT, 6))]
    posts = turn(qapp, world, "nice Arnold, so now add one more model to this same graph.", visual=ctx)
    told = asked(posts[0])
    assert "Grok 4.20 0.22" in told and "Seed2.0 Pro 0.206" in told and "benchmarkalmanac.com" in told
    assert told.count("Claude Opus 4.6") == 1                            # what is still on screen is not repeated


def test_an_edit_that_only_brings_back_earlier_figures_keeps_their_source(qapp, world):
    ctx = chart_history(world)
    world.server.script = ["Added Grok 4.20 at 0.22.", json.dumps(trimmed(EIGHT, 6))]
    turn(qapp, world, "nice Arnold, so now add one more model to this same graph.", visual=ctx)
    shown = world.chat.conversation.messages[-1]["visual"]
    assert shown["rev"] == 3 and shown["spec"]["source"] == WEB and shown["hosts"] == ["benchmarkalmanac.com"]


def test_an_edit_that_adds_a_figure_from_nowhere_says_so(qapp, world):
    ctx = chart_history(world)
    invented = trimmed(EIGHT, 5)
    invented = dict(invented, categories=invented["categories"] + ["Llama 4.1"],
                    series=[{"name": "Score", "values": invented["series"][0]["values"] + [0.241]}])
    world.server.script = ["Added Llama 4.1 at 0.241.", json.dumps(invented)]
    turn(qapp, world, "nice Arnold, so now add one more model to this same graph.", visual=ctx)
    assert world.chat.conversation.messages[-1]["visual"]["spec"]["source"] == \
        "5 of 6 values from benchmarkalmanac.com; the rest estimated by the model"


def test_an_edit_of_a_chart_from_memory_stays_labelled_as_memory(qapp, world):
    _, ctx = on_screen(world, SCORES)
    world.server.script = ["Added Grok 4.20 at 0.22.", json.dumps(dict(
        SCORES, categories=SCORES["categories"] + ["Grok 4.20"],
        series=[{"name": "Score", "values": [0.472, 0.462, 0.374, 0.22]}]))]
    turn(qapp, world, "nice Arnold, so now add one more model to this same graph.", visual=ctx)
    shown = world.chat.conversation.messages[-1]["visual"]
    assert "model's knowledge" in shown["spec"]["source"] and not shown.get("hosts")


@pytest.mark.parametrize("value, page, stated", [
    (0.25, [0.22], False), (0.241, [0.22, 0.269], False),          # the 27B's figures against the page's
    (0.53, [0.533], True), (72.2, [72.24], True), (1.3, [1.25], True), (400, [398.8], True), (0.22, [0.22], True),
])
def test_a_value_counts_as_stated_only_within_its_own_rounding(value, page, stated):
    # a fixed 0.051 tolerance took 0.25 for the page's 0.22 on a 0-to-1 scale
    from arnold.visual import grounding
    assert grounding.is_stated(value, page) is stated


# -- V7 part 2: a reply that says the visual changed when it did not ---------------------------------------------
def notices(w):
    return [m["content"] for m in w.chat.conversation.messages if m.get("role") == "notice"]


def test_a_reply_that_claims_a_change_nobody_made_gets_a_notice(qapp, world):
    # "the graph data is incorrect" draws nothing (0.28); a reply that says it corrected the graph is not true
    _, ctx = on_screen(world, SCORES)
    world.server.script = ["I've corrected the graph with the right scores."]
    posts = turn(qapp, world, "the graph data is incorrect", visual=ctx)
    assert len(posts) == 1 and world.chat.conversation.messages[-2]["role"] == "assistant"
    assert notices(world) and "not changed" in notices(world)[-1]


@pytest.mark.parametrize("reply", ["What looks wrong to you? I can correct the scores if you tell me which.",
                                   "The graph shows three models; Claude Fable 5.2 leads at 0.472.",
                                   "I can update the graph if you give me the right numbers."])
def test_a_reply_about_the_visual_that_claims_nothing_gets_no_notice(qapp, world, reply):
    _, ctx = on_screen(world, SCORES)
    world.server.script = [reply]
    turn(qapp, world, "the graph data is incorrect", visual=ctx)
    assert notices(world) == []


@pytest.mark.parametrize("reply, claims", [
    ("I've corrected the graph with the right scores.", True), ("Done. The graph now shows GDP every 10 years.", True),
    ("Added Grok 4.20 at 0.22 to the existing bar chart.", True), ("The chart has been updated.", True),
    ("Atualizei o gráfico com os valores certos.", True), ("O gráfico agora mostra o PIB a cada 10 anos.", True),
    ("I can update the graph if you give me the numbers.", False), ("The graph shows three models.", False),
    ("Want me to add Grok 4.20 to the chart?", False), ("Let me know what to change in the chart.", False),
])
def test_what_counts_as_saying_the_visual_was_changed(reply, claims):
    from arnold.visual import claims as C
    assert bool(C.changed(reply)) is claims


def test_a_chart_edit_that_fails_says_the_chart_was_not_updated(qapp, world):
    _, ctx = on_screen(world, SCORES)
    world.server.script = ["Added Grok 4.20 at 0.22 to the existing bar chart.", "not a chart", "still not a chart",
                           "nope"]
    turn(qapp, world, "nice Arnold, so now add one more model to this same graph.", visual=ctx)
    assert world.chat.conversation.messages[-1]["role"] == "notice"
    text = notices(world)[-1]
    assert "not updated" in text and "previous version" in text and "still stands" not in text
