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
from arnold.visual import fit, sets
from helpers import FakeRuntime, instructions, pump, wait_until

GRAPH = json.loads((Path(__file__).parent / "fixtures" / "visual" / "graph.json").read_text(encoding="utf-8"))
ANSWER = "Your voice is transcribed, the model reasons, and the answer is spoken back."


def same_graph(spec, want=GRAPH):
    """The model's diagram arrived intact (the app adds a layout and a version)."""
    return ([(n["id"], n["label"], n["detail"]) for n in spec["nodes"]] ==
            [(n["id"], n["label"], n["detail"]) for n in want["nodes"]] and
            [(e["source"], e["target"]) for e in spec["edges"]] == [(e["source"], e["target"]) for e in want["edges"]]
            and spec["title"] == want["title"])


def front(message):
    """The view a reply is about: the first of its set (companions stand beside it)."""
    return sets.views(message["visual"]["spec"])[0]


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


def test_show_me_draws_a_validated_diagram_before_the_answer(qapp, world):
    # An explicit request is drawn FIRST: the answer is then told what is really on screen, so it can
    # neither claim a picture that does not exist ("I just sent a 3D torus") nor end before it appears.
    world.server.script = [json.dumps(GRAPH), ANSWER]
    posts = turn(qapp, world, "Show me how voice input becomes an answer.")
    assert len(posts) == 2
    visual_req, answer_req = posts[0]["payload"], posts[1]["payload"]
    fmt = visual_req["response_format"]
    props = fmt["json_schema"]["schema"]["properties"]                  # the narrow flowchart schema
    assert fmt["type"] == "json_schema" and {"nodes", "edges", "title", "summary"} <= set(props)
    assert props["nodes"]["items"]["properties"]["shape"]["enum"][0] == "start"
    assert visual_req["stream"] is True and "No answer has been written yet" in visual_req["messages"][1]["content"]
    assert visual_req["chat_template_kwargs"] == {"enable_thinking": False, "reasoning_effort": "low"}  # no thinking first (Qwen, Muse)
    last_user = answer_req["messages"][-1]["content"]
    assert last_user.startswith("Show me how voice input becomes an answer.\n\n[Screen note: An interactive "
                                "diagram is on screen")
    assert f"Diagram: {GRAPH['title']}." in last_user                    # what is shown, from the real spec
    assert "Never write JSON" in answer_req["messages"][0]["content"]
    assert "never say that you drew" in answer_req["messages"][0]["content"]
    assert "response_format" not in answer_req and "chat_template_kwargs" not in answer_req
    messages = world.chat.conversation.messages
    assert [m["role"] for m in messages] == ["user", "assistant"]           # no duplicated history
    assert messages[0]["content"] == "Show me how voice input becomes an answer."   # the note never shows
    reply = messages[1]
    assert reply["content"] == ANSWER and "{" not in reply["content"]       # JSON never in the transcript
    assert same_graph(reply["visual"]["spec"]) and reply["visual"]["spec"]["layout"] == "flow"
    assert reply["visual"]["rev"] == 1 and reply["visual"]["origin"] == "model"
    assert world.ready == [(world.chat.conversation.id, reply["id"], True)]
    assert world.busy == [True, False]
    saved = world.s.conversations.load(world.chat.conversation.id)          # survives a restart, offline
    assert same_graph(saved.find(reply["id"])["visual"]["spec"])
    assert world.chat.conversation.context_messages()[-1] == {"role": "assistant", "content": ANSWER}


def test_one_repair_then_the_text_answer_stands(qapp, world):
    world.server.script = ['{"kind": "graph", "title": "x"}', json.dumps(GRAPH), ANSWER]
    posts = turn(qapp, world, "Help me visualize how voice input becomes an answer")
    assert len(posts) == 3 and "That is not valid" in posts[1]["payload"]["messages"][-1]["content"]
    assert same_graph(world.chat.conversation.messages[-1]["visual"]["spec"])
    world.server.script = ["no json here", '{"also": "bad"}', ANSWER]
    posts = turn(qapp, world, "Draw a diagram of the voice pipeline")
    assert len(posts) == 3                                                   # pass + one repair, then the answer
    told = posts[2]["payload"]["messages"][-1]["content"]
    assert "No visual could be drawn for this request" in told           # the answer itself explains it
    last = world.chat.conversation.messages
    assert last[-1]["role"] == "assistant" and last[-1]["content"] == ANSWER and "visual" not in last[-1]


def test_providers_without_json_schema_get_one_plain_retry(qapp, world):
    world.server.script = [("needs_plain", json.dumps(GRAPH)), ANSWER]
    posts = turn(qapp, world, "Show me how voice input becomes an answer.")
    assert [("response_format" in p["payload"]) for p in posts] == [True, False, False]
    assert same_graph(world.chat.conversation.messages[-1]["visual"]["spec"])


def test_a_new_turn_supersedes_a_visual_still_being_drawn(qapp, world):
    # After the answer (a process question, drawn from the answer's steps): a new turn takes over.
    long = "First, the mic records.\n1. Record\n2. Transcribe\n3. Reason\n4. Speak\nThen it is done. " * 4
    world.server.script = [long, ("delay", 1.0, json.dumps(GRAPH)), "Second answer."]
    assert world.chat.send("How does the voice pipeline work?")
    assert wait_until(qapp, lambda: world.busy == [True], 10)
    first = world.chat.conversation.messages[-1]
    assert world.chat.send("Never mind, what time is it?")
    assert wait_until(qapp, lambda: not world.chat.busy, 10)
    pump(qapp, 1.5)                                                          # the slow visual reply arrives late
    assert "visual" not in first and world.ready == [] and world.busy == [True, False]


@pytest.mark.parametrize("finish", ["length", "stop"])
def test_a_reasoning_model_that_thinks_but_writes_no_answer_is_asked_again_without_thinking(qapp, world, finish,
                                                                                            monkeypatch):
    # Seen with a 27B reasoning model: about 2000 tokens of thinking, then the end of the turn with no answer
    # ("stop"), or the token limit ("length"). Either way the user would see an empty reply.
    monkeypatch.setattr(world.chat, "_local_thinks", lambda: True)
    world.server.script = [("think", "Cats are independent, dogs need walks...", "", finish), "Cats: calm. Dogs: active."]
    posts = turn(qapp, world, "hello there, how are you today, and how was the long quiet evening for you?", settle=False)
    assert len(posts) == 2
    first = posts[0]["payload"].get("chat_template_kwargs") or {}
    assert first.get("enable_thinking") is not False and first.get("reasoning_effort") != "low"   # it thought
    assert posts[1]["payload"]["chat_template_kwargs"] == {"enable_thinking": False, "reasoning_effort": "low"}
    reply = world.chat.conversation.messages[-1]
    assert reply["content"] == "Cats: calm. Dogs: active." and reply["status"] == "ok" and reply["thinking_cut"]


def test_an_empty_reply_without_thinking_is_not_asked_again(qapp, world, monkeypatch):
    monkeypatch.setattr(world.chat, "_local_thinks", lambda: True)
    world.server.script = [("think", "", "", "stop")]                  # nothing at all: asking again changes nothing
    posts = turn(qapp, world, "hello there, how are you today?", settle=False)
    assert len(posts) == 1 and world.chat.conversation.messages[-1]["status"] == "ok"


def test_stop_while_an_explicit_visual_is_drawn_first(qapp, world):
    world.server.script = [("delay", 1.0, json.dumps(GRAPH)), ANSWER]
    assert world.chat.send("Show me how voice input becomes an answer.")
    assert wait_until(qapp, lambda: world.busy == [True] and len(world.server.posts()) == 1, 10)
    assert world.chat.busy and world.chat.drawing_first                      # the visual request is in flight
    assert world.chat.send("what time is it?") is False                      # one turn at a time, as while answering
    world.chat.stop()
    assert not world.chat.busy
    pump(qapp, 1.5)                                                          # the late visual reply is ignored
    user, reply = world.chat.conversation.messages[-2:]
    assert reply["status"] == "stopped" and "visual" not in reply and world.ready == []
    assert len(world.server.posts()) == 1                                    # no answer was requested


def test_chart_from_the_users_values_and_bars_without_inference(qapp, world):
    world.server.script = ["D is the slowest."]
    posts = turn(qapp, world, "Plot these render times in seconds. A 84, B 91, C 126, D 145.")
    assert len(posts) == 1                                                   # no visual pass: built in Python
    reply = world.chat.conversation.messages[-1]
    spec = front(reply)
    assert [(p["label"], p["value"]) for p in spec["points"]] == [("A", 84), ("B", 91), ("C", 126), ("D", 145)]
    assert spec["unit"] == "s" and spec["illustrative"] is False and spec["source"] == "Values from your message"
    assert world.ready[-1] == (world.chat.conversation.id, reply["id"], True)
    before = len(world.server.posts())
    assert world.chat.send("Show it as bars", visual=ctx_for(world, reply))
    assert len(world.server.posts()) == before                               # zero inference calls
    edit = world.chat.conversation.messages[-1]
    assert edit["backend"] == "Arnold (local)" and edit["content"] == "Bars."
    assert edit["visual"]["id"] == reply["visual"]["id"] and edit["visual"]["rev"] == 2   # same logical visual
    assert front(edit)["style"] == "bar" and front(edit)["points"] == spec["points"]


def test_orbit_edits_keep_the_live_gravity(qapp, world):
    world.server.script = ["Speed against gravity decides the path."]
    turn(qapp, world, "Show me an orbit")
    orbit_msg = world.chat.conversation.messages[-1]
    assert front(orbit_msg)["kind"] == "orbit"
    before = len(world.server.posts())
    live = ctx_for(world, orbit_msg, panel=0, views=[{"speed": 1.0, "gravity": 1.32}])                # the user moved the gravity slider
    assert world.chat.send("Keep gravity the same and change speed to 1.15", visual=live)
    edit = world.chat.conversation.messages[-1]
    assert front(edit)["speed"] == 1.15 and front(edit)["gravity"] == 1.32
    assert world.chat.send("speed 3", visual=ctx_for(world, edit))
    assert "0.65 to 1.35" in world.chat.conversation.messages[-1]["content"]
    assert "visual" not in world.chat.conversation.messages[-1]
    assert len(world.server.posts()) == before


def test_follow_up_about_a_selection_sends_only_verified_context(qapp, world):
    world.server.script = [json.dumps(GRAPH), ANSWER, "It checks the request before drawing."]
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
    assert reply["backend"] == "Arnold (local)" and front(reply)["kind"] == "chart"
    assert world.server.posts() == []
    assert world.chat.send("Show me how voice input becomes an answer.") is False    # needs a model: unsent
    assert world.chat.conversation.messages[-1]["role"] == "notice"


def test_mode_off_and_auto_with_an_api_make_no_extra_requests(qapp, world):
    world.s.config.set("visual.mode", "off")
    world.server.script = [ANSWER]
    posts = turn(qapp, world, "Show me how voice input becomes an answer.")
    assert len(posts) == 1 and "[" not in posts[0]["payload"]["messages"][-1]["content"]
    assert "Never write JSON" not in instructions(posts[0]["payload"]["messages"][0]["content"])
    world.s.config.set("visual.mode", "auto")
    long = "First, the mic records.\n1. Record\n2. Transcribe\n3. Reason\n4. Speak\nThen it is done. " * 4
    world.server.script = [long, json.dumps(GRAPH)]
    posts = turn(qapp, world, "How does the voice pipeline work?")
    assert len(posts) == 2 and world.ready[-1][2] is True                  # a new subject: shown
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
    assert "words only" in system and "can show" not in instructions(system)
    assert "square brackets" not in instructions(system)
    assert "never tell the user that you are unable to show" in system           # no "I can't show 3D" refusals
    assert posts[0]["payload"]["messages"][-1]["content"] == USER_ASK     # no "a diagram will follow" note
    assert "Screen shows" not in posts[1]["payload"]["messages"][1]["content"]   # never drawn from the fake claim
    reply = world.chat.conversation.messages[-1]
    assert same_graph(reply["visual"]["spec"]) and world.ready[-1][2] is True    # a new subject: shown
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


# -- the v2 engine in the real pipeline --------------------------------------------------------------
def test_where_is_italy_shows_a_globe_at_once_with_no_extra_request(qapp, world):
    world.s.config.set("visual.mode", "auto")
    world.server.script = ["Italy is in southern Europe, a peninsula in the Mediterranean."]
    posts = turn(qapp, world, "Where is Italy located?")
    assert len(posts) == 1                                              # the globe needs no model at all
    assert "3D globe" in posts[0]["payload"]["messages"][-1]["content"]  # the model knows what is on screen
    reply = world.chat.conversation.messages[-1]
    spec = front(reply)
    assert spec["kind"] == "globe" and spec["countries"][0]["id"] == "380" and reply["visual"]["origin"] == "template"
    assert world.ready[-1] == (world.chat.conversation.id, reply["id"], True)


def test_a_data_question_gets_an_approximate_labelled_chart(qapp, world):
    world.s.config.set("visual.mode", "auto")
    rows = {"title": "Productivity vs wages", "data": [{"year": y, "productivity": p, "wages": w} for y, p, w in
                                                      ((1973, 100, 100), (1990, 125, 105), (2010, 165, 112),
                                                       (2020, 180, 117))]}
    world.server.script = ["Productivity grew much faster than pay.", "```json\n" + json.dumps(rows) + "\n```"]
    posts = turn(qapp, world, "How did worker productivity and wages change since the 70's?")
    assert len(posts) == 2
    schema = posts[1]["payload"]["response_format"]["json_schema"]["schema"]
    assert {"categories", "series"} <= set(schema["properties"])          # the narrow chart schema
    spec = front(world.chat.conversation.messages[-1])
    assert spec["kind"] == "plot" and spec["chart"] == "line" and spec["categories"] == ["1973", "1990", "2010", "2020"]
    assert [s["name"] for s in spec["series"]] == ["Productivity", "Wages"]
    assert "not verified" in spec["source"]


def test_the_model_decides_and_two_panels_become_a_board(qapp, world):
    world.s.config.set("visual.mode", "auto")
    long = ("Rome grew from a city state into an empire. " * 6 + "In 27 BC Augustus became emperor; in 117 AD the "
            "empire was largest; in 476 AD the west fell. It spanned Italy, Spain, France, Egypt and Turkey.")
    decide = {"visual": True, "title": "The Roman Empire", "panels": [{"type": "Time line", "focus": "key dates"},
                                                                      {"type": "map", "focus": "where it ruled"}]}
    timeline = {"title": "Rome", "events": [{"date": "27 BC", "label": "Augustus", "detail": "First emperor."},
                                           {"date": "117 AD", "label": "Largest extent", "detail": "Under Trajan."},
                                           {"date": "476 AD", "label": "Fall of the West", "detail": "Last emperor deposed."}]}
    places = {"title": "Lands of Rome", "countries": [{"name": "Italy"}, {"name": "Spain"}, {"name": "Egypt"}, "Turkey"]}
    world.server.script = [long, json.dumps(decide), json.dumps(timeline), json.dumps(places)]
    posts = turn(qapp, world, "Tell me about the Roman Empire")
    assert len(posts) == 4
    assert posts[1]["payload"]["response_format"]["json_schema"]["schema"]["properties"]["panels"]
    spec = world.chat.conversation.messages[-1]["visual"]["spec"]
    assert spec["kind"] == "board" and [p["kind"] for p in spec["panels"]] == ["timeline", "map"]
    assert spec["title"] == "The Roman Empire"


def test_the_model_may_decide_that_no_visual_helps(qapp, world):
    world.s.config.set("visual.mode", "auto")
    long = "Love is a mix of attachment, care and commitment, described differently by many traditions. " * 5
    world.server.script = [long + " In 1950, 1970 and 1990 researchers studied it.", '{"visual": false}']
    posts = turn(qapp, world, "Tell me about love")
    assert len(posts) == 2
    assert "visual" not in world.chat.conversation.messages[-1]
    assert world.chat.conversation.messages[-1]["role"] == "assistant"   # no failure notice for a choice
    world.server.script = ["A Lamborghini Huracán starts around 250,000 dollars."]
    assert len(turn(qapp, world, "how much costs a lamburgini")) == 1     # a single fact: no extra request


def test_a_chart_of_nothing_measurable_is_not_requested(qapp, world):
    # Found with qwen2-7b: "Explain photosynthesis." -> a cycle plus a bar chart of invented "index" values.
    world.s.config.set("visual.mode", "auto")
    long = "Plants capture light with chlorophyll, split water, release oxygen and fix carbon dioxide into sugar. " * 3
    decide = {"visual": True, "panels": [{"type": "cycle"}, {"type": "bar_grouped"}]}
    cycle = {"title": "Photosynthesis", "nodes": ["Light", "Water splitting", "Oxygen", "Sugar"]}
    world.server.script = [long, json.dumps(decide), json.dumps(cycle)]
    posts = turn(qapp, world, "Explain photosynthesis.")
    assert len(posts) == 3                                               # answer, decide, the cycle only
    spec = world.chat.conversation.messages[-1]["visual"]["spec"]
    assert spec["kind"] == "graph"


def test_a_board_keeps_the_panels_that_worked(qapp, world):
    world.s.config.set("visual.mode", "auto")
    world.server.script = ["Brazil's economy is larger; Argentina's GDP per person is higher.",
                           '{"title": "GDP", "categories": ["Brazil", "Argentina"], "series": [{"name": "GDP", '
                           '"values": [2.1, 0.63]}], "unit": "T$"}',
                           "not json", "still not json"]
    posts = turn(qapp, world, "Compare the GDP of Brazil and Argentina")
    spec = world.chat.conversation.messages[-1]["visual"]["spec"]
    assert len(posts) == 4                                               # answer, bar, map, one map repair
    # The model's map failed twice: the map is read from the countries the question names, and the bar
    # the model made stays beside it. No value is invented: the map shows exactly the bar's own figures,
    # with the bar's unit and its "approximate" source label.
    assert spec["kind"] == "board" and [p["kind"] for p in spec["panels"]] == ["plot", "map", "stats"]   # (the last worked out from the bar)
    bar, where, _figures = spec["panels"]
    assert bar["categories"] == ["Brazil", "Argentina"]
    assert [c["label"] for c in where["countries"]] == ["Brazil", "Argentina"]
    assert [c["value"] for c in where["countries"]] == bar["series"][0]["values"] == [2.1, 0.63]
    assert where["unit"] == bar["unit"] and where["source"] == bar["source"] and "pprox" in where["source"]


US_ENERGY = ("In the United States, energy comes mostly from fossil fuels, nuclear power and renewables. Oil powers "
             "most vehicles, natural gas heats buildings and makes electricity, and much of it is lost as heat.")


def test_a_measured_flow_keeps_the_sankey_the_model_chose(qapp, world):
    # Seen with a 27B model: it chose a Sankey for "where does the energy come from and go", and the
    # composer dropped it as "nothing quantitative" (its own check ignored that energy is measured).
    world.s.config.set("visual.mode", "auto")
    decide = {"visual": True, "title": "US energy flows", "panels": [{"type": "sankey", "focus": "sources to uses"}]}
    sankey = {"title": "US energy flows", "summary": "Where the energy comes from and where it goes.", "unit": "%",
              "links": [{"source": "Oil", "target": "Transport", "value": 28},
                        {"source": "Natural gas", "target": "Buildings", "value": 20},
                        {"source": "Natural gas", "target": "Industry", "value": 13},
                        {"source": "Coal", "target": "Industry", "value": 10}]}
    world.server.script = [US_ENERGY, json.dumps(decide), json.dumps(sankey)]
    posts = turn(qapp, world, "where does the energy used in the US come from and where does it go?")
    assert len(posts) == 3                                               # answer, decide, the sankey
    spec = front(world.chat.conversation.messages[-1])
    assert spec["kind"] == "plot" and spec["chart"] == "sankey" and "pprox" in spec["source"]


# -- the right kind of visual: the fit veto and the fallbacks ---------------------------------------------------
ROME_WHY = ("There was no single cause; historians list several that worked together.\n"
            "1. Political instability: emperors changed often and civil wars drained the treasury.\n"
            "2. Economic decline: heavy taxes, inflation and shrinking trade.\n"
            "3. Pressure from Germanic peoples and the Huns on the frontiers.\n"
            "4. The split into an eastern and a western empire in 395 AD.\n")


def test_a_flowchart_the_model_picks_for_reasons_becomes_a_mind_map(qapp, world):
    # Seen in use: asked why something happened, small models drew their own reasoning as a flowchart.
    world.s.config.set("visual.mode", "auto")
    decide = {"visual": True, "title": "Why Rome fell", "panels": [{"type": "flowchart", "focus": "my reasoning"}]}
    mind = {"title": "Why Rome fell", "summary": "Four causes that worked together.",
            "nodes": [{"id": "rome", "label": "Fall of Rome", "detail": "The western empire ended in 476."},
                      {"id": "politics", "label": "Unstable politics", "detail": "Emperors changed often."},
                      {"id": "economy", "label": "Economic decline", "detail": "Taxes and inflation."},
                      {"id": "invasions", "label": "Invasions", "detail": "Germanic peoples and the Huns."},
                      {"id": "split", "label": "East-West split", "detail": "Two empires from 395."}],
            "edges": [{"source": "rome", "target": t} for t in ("politics", "economy", "invasions", "split")]}
    world.server.script = [ROME_WHY, json.dumps(decide), json.dumps(mind)]
    posts = turn(qapp, world, "Why did the Roman Empire fall?")
    assert len(posts) == 3                                               # answer, decide, the mind map
    schema = posts[1]["payload"]["response_format"]["json_schema"]["schema"]
    offered = schema["properties"]["panels"]["items"]["properties"]["type"]["enum"]
    assert "flowchart" not in offered and "mind_map" in offered         # only the types that fit are offered
    prompt = posts[2]["payload"]["messages"][0]["content"]
    assert "Type: mind_map" in prompt and "Making tea" not in prompt    # its own pattern, not a chain of steps
    spec = world.chat.conversation.messages[-1]["visual"]["spec"]
    assert spec["kind"] == "graph" and spec["layout"] == "radial" and spec["nodes"][0]["label"] == "Fall of Rome"


def test_an_opinion_gets_no_visual_and_no_extra_request(qapp, world):
    world.s.config.set("visual.mode", "auto")
    world.server.script = ["Here is how I see it.\n1. First, the risks grow with capability.\n2. Second, alignment "
                           "is not solved yet.\n3. Third, regulation moves slowly.\n4. Finally, cooperation between "
                           "labs helps a lot, and that is why I am cautiously optimistic about it overall."]
    posts = turn(qapp, world, "What do you think about AI safety?")
    assert len(posts) == 1                                               # reasoning is not drawn
    assert "visual" not in world.chat.conversation.messages[-1]


def test_where_is_a_country_in_europe_is_a_globe_in_both_languages(qapp, world):
    world.s.config.set("visual.mode", "auto")
    for question, country in (("Where is Hungary located in Europe?", "348"), ("Onde fica a Hungria na Europa?", "348"),
                              ("where is slovakya?", "703")):
        world.server.script = ["It is a landlocked country in Central Europe. First it borders Austria; then "
                               "Slovakia; finally Romania and Serbia."]
        posts = turn(qapp, world, question)
        assert len(posts) == 1, question                                 # the globe needs no model at all
        spec = front(world.chat.conversation.messages[-1])
        assert spec["kind"] == "globe" and spec["countries"][0]["id"] == country, question


def test_a_panel_the_model_cannot_write_is_read_from_the_answer(qapp, world):
    world.s.config.set("visual.mode", "auto")
    answer = ("The internet grew out of research networks.\n- 1969: ARPANET sends its first message.\n"
              "- 1983: ARPANET adopts TCP/IP.\n- 1991: Tim Berners-Lee opens the World Wide Web.\n"
              "- 2007: The iPhone brings the web to phones.")
    decide = {"visual": True, "title": "The internet", "panels": [{"type": "timeline", "focus": "milestones"}]}
    world.server.script = [answer, json.dumps(decide), "not json", "still not json"]
    posts = turn(qapp, world, "What is the history of the internet?")
    assert len(posts) == 4                                               # answer, decide, panel, one repair
    spec = front(world.chat.conversation.messages[-1])
    # the dates and events are the answer's own (nothing invented), in order
    assert spec["kind"] == "timeline" and [e["date"] for e in spec["events"]] == ["1969", "1983", "1991", "2007"]


def test_drawing_is_shown_only_while_a_visual_is_really_being_drawn(qapp, world):
    # Seen by the user: "it says it is drawing and then nothing happens". An automatic visual first asks the
    # model whether a picture helps; "drawing a visual" appears only once one is actually being drawn.
    world.s.config.set("visual.mode", "auto")
    long = "Love is a mix of attachment, care and commitment, described differently by many traditions. " * 5
    world.server.script = [long + " In 1950, 1970 and 1990 researchers studied it.", '{"visual": false}']
    assert len(turn(qapp, world, "Tell me about love")) == 2              # the model was asked, and said no
    assert world.busy == []                                               # ... and nothing claimed to be drawing
    long = ("Rome grew from a city state into an empire. " * 6 + "In 27 BC Augustus became emperor; in 117 AD the "
            "empire was largest; in 476 AD the west fell.")
    decide = {"visual": True, "title": "Rome", "panels": [{"type": "timeline", "focus": "key dates"}]}
    timeline = {"title": "Rome", "events": [{"date": "27 BC", "label": "Augustus", "detail": "First emperor."},
                                           {"date": "117 AD", "label": "Largest extent", "detail": "Under Trajan."},
                                           {"date": "476 AD", "label": "Fall of the West", "detail": "Deposed."}]}
    world.server.script = [long, json.dumps(decide), json.dumps(timeline)]
    assert len(turn(qapp, world, "Tell me about the Roman Empire")) == 3
    assert world.busy == [True, False]
    assert world.chat.conversation.messages[-1]["visual"]["spec"]["kind"] == "timeline"


def test_a_follow_up_in_3d_is_drawn_with_the_previous_subject(qapp, world):
    # "now draw it in 3d" names no subject: the visual pass is given the previous question, so the model
    # draws a 3D model of the water cycle instead of the gallery or the same cycle diagram again.
    world.s.config.set("visual.mode", "auto")
    world.server.script = ["Water evaporates, condenses into clouds and falls as rain. " * 4]
    turn(qapp, world, "How does the water cycle work?", settle=False)
    world.chat.composer.cancel()
    world.chat._end_visual_job()
    scene = {"title": "The water cycle", "objects": [{"shape": "sphere", "label": "Cloud", "color": "#dddddd",
                                                      "position": [0, 2, 0], "size": [1, 1, 1]}]}
    world.server.script = [json.dumps(scene), "Here it is in 3D."]
    posts = turn(qapp, world, "now draw it in 3d")
    first = json.dumps(posts[0]["payload"]["messages"])
    assert "water cycle" in first.lower()                                # the subject reached the visual request


def test_a_graph_of_something_offers_the_model_only_charts(qapp, world):
    # Seen by the user: "even when I explicitly ask for a line or a bar chart I get flowcharts". "A graph of
    # inflation" names no exact chart: the model chooses, but only among charts (a map may accompany one).
    world.s.config.set("visual.mode", "auto")
    decide = {"visual": True, "title": "Inflation in Brazil", "panels": [{"type": "line", "focus": "yearly rate"}]}
    line = {"title": "Inflation in Brazil", "summary": "Yearly rate.", "unit": "%", "source": "Approximate figures",
            "categories": ["2019", "2020", "2021", "2022", "2023"], "series": [{"name": "Rate", "values": [4.3, 4.5, 10.1, 5.8, 4.6]}]}
    world.server.script = [json.dumps(decide), json.dumps(line), "Inflation peaked in 2021."]
    posts = turn(qapp, world, "graph of inflation in brazil over the last 5 years")
    offered = posts[0]["payload"]["response_format"]["json_schema"]["schema"]["properties"]["panels"]["items"][
        "properties"]["type"]["enum"]
    charts = set(fit.FAMILIES["chart"]) | {"map"}
    assert offered and set(offered) <= charts and "line" in offered
    assert not {"flowchart", "mind_map", "globe", "cycle", "network"} & set(offered)
    spec = front(world.chat.conversation.messages[-1])
    assert spec["kind"] == "plot" and spec["chart"] == "line"


def test_now_a_tetrahedron_after_a_cube_draws_the_tetrahedron(qapp, world):
    # Seen by the user: a 3D cube, then "now a tetrahedron" -> it seemed to try, and no new visual.
    world.s.config.set("visual.mode", "auto")
    world.server.script = ["Here is a cube: six square faces."]
    turn(qapp, world, "draw a 3d cube")
    assert front(world.chat.conversation.messages[-1])["shapes"][0]["shape"] == "cube"
    world.server.script = ["A tetrahedron has four triangular faces."]
    turn(qapp, world, "now a tetrahedron")                                 # no on-screen context sent
    spec = front(world.chat.conversation.messages[-1])
    assert spec["kind"] == "scene" and [s["shape"] for s in spec["shapes"]] == ["tetrahedron"]
    assert world.ready[-1][2] is True                                      # shown at once, over the cube


def test_an_answer_that_promises_a_visual_gets_one(qapp, world):
    # Seen by the user: "it says it will draw something and no visual appears".
    world.s.config.set("visual.mode", "auto")
    answer = ("Let me draw a bar chart of the tallest mountains: Everest is 8849 m, K2 is 8611 m and "
              "Kangchenjunga is 8586 m.")
    decide = {"visual": True, "title": "Tallest mountains", "panels": [{"type": "bar", "focus": "heights"}]}
    rows = {"title": "Tallest mountains", "categories": ["Everest", "K2", "Kangchenjunga"],
            "series": [{"name": "Height (m)", "values": [8849, 8611, 8586]}]}
    world.server.script = [answer, json.dumps(decide), json.dumps(rows)]
    posts = turn(qapp, world, "tell me something cool")
    assert len(posts) >= 2                                               # the promise started a visual pass
    message = [m for m in world.chat.conversation.messages if m["role"] == "assistant"][-1]
    assert front(message)["kind"] == "plot"


def test_a_promised_visual_that_cannot_be_drawn_is_explained(qapp, world):
    world.s.config.set("visual.mode", "auto")
    world.server.script = ["I'll plot that for you right away, it is a great question.", "not json", "still not json",
                           "nope", "no"]
    turn(qapp, world, "tell me something cool")
    last = world.chat.conversation.messages[-1]
    assert last["role"] == "notice" and "visual" in last["content"].lower()


def test_no_promise_no_extra_request(qapp, world):
    world.s.config.set("visual.mode", "auto")
    world.server.script = ["Let me know if you want a chart of it."]
    assert len(turn(qapp, world, "tell me something cool")) == 1


def test_mode_off_never_keeps_a_promise(qapp, world):
    world.s.config.set("visual.mode", "off")
    world.server.script = ["Let me draw a bar chart of the tallest mountains."]
    assert len(turn(qapp, world, "tell me something cool")) == 1


def test_a_timeline_and_a_map_in_one_request_become_one_board(qapp, world):
    # Asked by the user: "It can be able to show more than 1 visual per reply if necessary."
    world.s.config.set("visual.mode", "auto")
    timeline = {"title": "Rome", "events": [{"date": "27 BC", "label": "Augustus", "detail": "First emperor."},
                                           {"date": "117 AD", "label": "Largest extent", "detail": "Under Trajan."},
                                           {"date": "476 AD", "label": "Fall of the West", "detail": "Last emperor."}]}
    places = {"title": "Lands of Rome", "countries": [{"name": "Italy"}, {"name": "Spain"}, {"name": "Egypt"}]}
    world.server.script = [json.dumps(timeline), json.dumps(places), "Rome rose, ruled widely and fell in the west."]
    posts = turn(qapp, world, "draw a timeline and a map of the roman empire")
    assert len(posts) == 3                                               # two panels, then the answer
    message = world.chat.conversation.messages[-1]
    spec = message["visual"]["spec"]
    assert spec["kind"] == "board" and [p["kind"] for p in spec["panels"]] == ["timeline", "map"]
    assert message["content"].startswith("Rome rose")


CODE_ANSWER = "Here is the script:\n\n```python\n" + "\n".join(
    ["import json", "", "def load(path):", "    with open(path) as f:", "        return json.load(f)"] +
    [f"    # step {i}" for i in range(20)]) + "\n```\n\nRun it with Python 3."


def test_long_code_is_shown_in_the_view_with_no_extra_request(qapp, world):
    # Asked by the user: code as a little section in the chat when short, in the view when large.
    world.s.config.set("visual.mode", "auto")
    world.server.script = [CODE_ANSWER]
    posts = turn(qapp, world, "write a python script that loads a json file")
    assert len(posts) == 1
    message = world.chat.conversation.messages[-1]
    spec = message["visual"]["spec"]
    assert spec["kind"] == "code" and spec["lines"][3] == "    with open(path) as f:"
    assert world.ready and world.ready[-1][1] == message["id"]


def test_short_code_stays_in_the_chat_only(qapp, world):
    world.s.config.set("visual.mode", "auto")
    world.server.script = ["Like this:\n\n```python\nprint('hi')\n```"]
    turn(qapp, world, "how do I print in python?")
    assert "visual" not in world.chat.conversation.messages[-1]


def test_mode_off_shows_no_code_panel(qapp, world):
    world.s.config.set("visual.mode", "off")
    world.server.script = [CODE_ANSWER]
    turn(qapp, world, "write a python script that loads a json file")
    assert "visual" not in world.chat.conversation.messages[-1]
