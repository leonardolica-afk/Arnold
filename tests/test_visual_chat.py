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


def same_graph(spec, want=GRAPH):
    """The model's diagram arrived intact (the app adds a layout and a version)."""
    return ([(n["id"], n["label"], n["detail"]) for n in spec["nodes"]] ==
            [(n["id"], n["label"], n["detail"]) for n in want["nodes"]] and
            [(e["source"], e["target"]) for e in spec["edges"]] == [(e["source"], e["target"]) for e in want["edges"]]
            and spec["title"] == want["title"])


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
    # No note about a diagram that does not exist yet: told one would follow, small models wrote their answer
    # as numbered steps of their own reasoning. The question goes to the model as the user wrote it.
    assert last_user == "Show me how voice input becomes an answer."
    assert "Never write JSON" in answer_req["messages"][0]["content"]
    assert "response_format" not in answer_req                       # the answer itself is unconstrained text
    fmt = visual_req["response_format"]
    props = fmt["json_schema"]["schema"]["properties"]                  # the narrow flowchart schema
    assert fmt["type"] == "json_schema" and {"nodes", "edges", "title", "summary"} <= set(props)
    assert props["nodes"]["items"]["properties"]["shape"]["enum"][0] == "start"
    assert visual_req["stream"] is False and ANSWER in visual_req["messages"][1]["content"]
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
    world.server.script = [ANSWER, '{"kind": "graph", "title": "x"}', json.dumps(GRAPH)]
    posts = turn(qapp, world, "Help me visualize how voice input becomes an answer")
    assert len(posts) == 3 and "That is not valid" in posts[2]["payload"]["messages"][-1]["content"]
    assert same_graph(world.chat.conversation.messages[-1]["visual"]["spec"])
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
    assert same_graph(world.chat.conversation.messages[-1]["visual"]["spec"])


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
    assert "words only" in system and "can show" not in system and "square brackets" not in system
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
    spec = reply["visual"]["spec"]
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
    spec = world.chat.conversation.messages[-1]["visual"]["spec"]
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
    # The model's map failed twice: the map is read from the countries the question names (no values
    # invented), and the bar the model made stays beside it.
    assert spec["kind"] == "board" and [p["kind"] for p in spec["panels"]] == ["plot", "map"]
    assert spec["panels"][0]["categories"] == ["Brazil", "Argentina"]
    assert [c["label"] for c in spec["panels"][1]["countries"]] == ["Brazil", "Argentina"]
    assert all("value" not in c for c in spec["panels"][1]["countries"])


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
        spec = world.chat.conversation.messages[-1]["visual"]["spec"]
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
    spec = world.chat.conversation.messages[-1]["visual"]["spec"]
    # the dates and events are the answer's own (nothing invented), in order
    assert spec["kind"] == "timeline" and [e["date"] for e in spec["events"]] == ["1969", "1983", "1991", "2007"]
