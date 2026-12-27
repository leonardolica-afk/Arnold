"""Replies with several visuals: what is shown at once, what joins later, what never covers the user's view; labs and
other visuals that need no model; pictures added afterwards."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from arnold.visual import labs, planner, records
from arnold.visual.spec import checked_proposal
from helpers import pump, wait_until
from test_visual_chat import ANSWER, GRAPH, same_graph, turn, world  # noqa: F401 (the chat fixture)
from test_visual_ui import add_visual_message, open_and_render, win  # noqa: F401 (the window fixture)

FIX = Path(__file__).parent / "fixtures" / "visual"


def fixture(name: str) -> dict:
    return json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))


def shape(p) -> tuple:
    s = p.spec or {}
    return (p.action, s.get("lab") or s.get("sim") or s.get("kind"), [t for t, _ in p.panels or []], [e.get("lab") or e["kind"] for e in p.extras])


# -- the records of a message ----------------------------------------------------------------------------
def test_the_first_visual_stays_where_older_conversations_have_it():
    message: dict = {}
    first, second = records.new(fixture("chart"), "model"), records.new(fixture("graph"), "model")
    assert records.of(message) == [] and records.add(message, first) and records.add(message, second)
    assert message["visual"] is first and message["visuals"] == [second] and records.of(message) == [first, second]
    better = dict(second, rev=2)
    assert records.add(message, better) and records.of(message) == [first, better]             # in its place
    assert records.find(message, first["id"]) is first and records.find(message, "nothing") is None


def test_a_message_holds_six_at_most_and_survives_odd_data():
    message: dict = {}
    assert [records.add(message, records.new(fixture("chart"), "model")) for _ in range(7)] == [True] * 6 + [False]
    assert records.of({"visual": "x", "visuals": [None, {"id": "a"}, {"id": "b", "spec": {}}]}) == [{"id": "b", "spec": {}}]
    assert records.of(None) == [] and records.of({"visuals": "x"}) == []


def test_the_labs_a_conversation_has_seen():
    messages = [{"visual": records.new(labs.spec_for(i), "template")} for i in ("epicycles", "gravity", "epicycles")]
    assert records.labs_shown(messages) == ("gravity", "epicycles")


# -- what the planner decides -----------------------------------------------------------------------------
@pytest.mark.parametrize("text,want", [
    ("show me a cool interactive diagram", ("show", "epicycles", [], [])),
    ("show me a black hole bending light", ("show", "spacetime", [], [])),
    ("explain fourier series", ("show", "epicycles", [], [])),
    ("how does a neural network learn?", ("pass", None, ["flowchart"], ["neural_net"])),                  # the steps, and the thing itself
    ("show me how herd immunity works", ("pass", None, ["flowchart"], ["epidemic"])),
    ("how does a half adder work?", ("pass", None, ["flowchart"], ["logic"])),
    ("truth table of A and (B or not C)", ("show", "logic", [], [])),
    ("show me the calendar of March 2027", ("show", "calendar", [], [])),
    ("solve x^2 - 5x + 6 = 0", ("show", "math", [], [])),
    ("teach me fractions", ("pass", None, ["lesson"], [])),
    ("animate the pythagorean theorem", ("pass", None, ["motion"], [])),
    ("simulate a rabbit population", ("pass", None, ["dynamics"], [])),
    ("make a spreadsheet for my monthly budget", ("pass", None, ["sheet"], [])),
    ("make a study plan for calculus, 4 weeks", ("pass", None, ["calendar"], [])),
    ("a bar chart and a map of the GDP of Brazil and Chile", ("pass", None, ["bar", "map"], [])),
    ("hello", ("none", None, [], [])), ("what's the capital of France?", ("none", None, [], [])),
    ("write a python function that solves x^2-5x+6=0", ("none", None, [], []))])
def test_what_is_shown_at_once_what_is_drawn_and_what_stays_in_words(text, want):
    assert shape(planner.plan(text, "auto")) == want


def test_on_request_only_a_wish_draws():
    assert planner.plan("explain fourier series", "request").action == "none"
    assert planner.plan("solve x^2 - 5x + 6 = 0", "request").action == "none"
    assert shape(planner.plan("show me a fractal", "request"))[:2] == ("show", "fractal")
    assert planner.plan("show me a fractal", "off").action == "none"


def test_another_one_is_another_one():
    asked = ["show me a cool interactive diagram", "another one", "Another one, now with gravity", "a final one, give me the most satisfying one"]
    recent, shown = None, ()
    for text in asked:
        plan = planner.plan(text, "auto", recent=recent, shown=shown)
        assert plan.action == "show" and plan.explicit and plan.spec["lab"] not in shown
        recent, shown = plan.spec, (*shown, plan.spec["lab"])
    assert shown == ("epicycles", "linear_map", "gravity", "pendulum_wave")


@pytest.mark.parametrize("spec,text,check", [
    (labs.spec_for("double_pendulum"), "set the damping to 0.3", lambda s: s["params"]["damping"] == 0.3),
    (labs.spec_for("double_pendulum"), "now on the moon", lambda s: labs.opening(s)["gravity"] < 2),
    (fixture("dynamics"), "set Hunting to 0.2", lambda s: s["parameters"][1]["value"] == 0.2),
    (fixture("dynamics"), "increase the Rabbit births", lambda s: s["parameters"][0]["value"] > 1.1),
    (fixture("calendar"), "next month", lambda s: s["month"] == "2026-11"),
    (fixture("sheet"), "show it as a line", lambda s: s["chart"] == "line")])
def test_what_is_on_screen_is_changed_without_a_model(spec, text, check):
    plan = planner.plan(text, "auto", current={"spec": spec, "selected": None})
    assert plan.action == "edit" and plan.edit_of and check(checked_proposal(plan.spec)) and plan.reply


def test_a_question_about_the_lab_on_screen_is_no_edit():
    assert planner.plan("why is it chaotic?", "auto", current={"spec": labs.spec_for("double_pendulum"), "selected": None}).action != "edit"


def test_what_the_user_set_on_the_page_is_what_an_edit_starts_from():
    current = {"spec": labs.spec_for("double_pendulum"), "selected": None, "values": {"a1": 45, "gravity": 3.0, "nothing": 1}, "figures": {}}
    spec = checked_proposal(planner.plan("set the damping to 0.3", "auto", current=current).spec)
    assert spec["params"]["a1"] == 45 and spec["params"]["gravity"] == 3.0 and spec["params"]["damping"] == 0.3
    assert "nothing" not in spec["params"]


def test_pictures_are_a_wish_of_their_own():
    plan = planner.plan("timeline of the space race with photos", "auto")
    assert plan.pictures and [t for t, _ in plan.panels] == ["timeline"]
    plan = planner.plan("add pictures to this diagram", "auto", current={"spec": fixture("graph"), "selected": None})
    assert plan.pictures and plan.action == "edit"
    assert not planner.plan("timeline of the space race", "auto").pictures


# -- in the chat --------------------------------------------------------------------------------------------
def test_a_lab_needs_no_model_to_be_on_screen(qapp, world):  # noqa: F811
    world.server.script = [ANSWER]
    posts = turn(qapp, world, "show me something cool")
    reply = world.chat.conversation.messages[-1]
    assert len(posts) == 1 and reply["visual"]["spec"]["lab"] == "epicycles" and reply["visual"]["origin"] == "template"
    told = posts[0]["payload"]["messages"][-1]["content"]
    assert "interactive simulation runs on screen" in told and world.ready[0][1:] == (reply["id"], True)
    world.server.script = [ANSWER]
    turn(qapp, world, "another one")
    assert world.chat.conversation.messages[-1]["visual"]["spec"]["lab"] == "linear_map"                       # it remembers what was shown


def test_a_process_question_gets_the_lab_at_once_and_its_diagram_after_the_answer(qapp, world):  # noqa: F811
    more = []
    world.chat.visual_more.connect(lambda *a: more.append(a))
    answer = "It adjusts weights.\n1. Guess\n2. Measure the error\n3. Push it back\n4. Adjust\n" * 3
    world.server.script = [answer, json.dumps(GRAPH)]
    turn(qapp, world, "How does a neural network learn?")
    reply = world.chat.conversation.messages[-1]
    first, second = records.of(reply)
    assert first["spec"]["lab"] == "neural_net" and same_graph(second["spec"]) and first["id"] != second["id"]
    assert world.ready == [(world.chat.conversation.id, reply["id"], True)]                                    # the lab opened, once
    assert more == [(world.chat.conversation.id, reply["id"], second["id"])]                                   # the diagram only joined
    saved = world.s.conversations.load(world.chat.conversation.id).find(reply["id"])
    assert [r["id"] for r in records.of(saved)] == [first["id"], second["id"]]


def test_the_answer_knows_both_visuals_of_an_explicit_request(qapp, world):  # noqa: F811
    world.server.script = [json.dumps(GRAPH), ANSWER]
    posts = turn(qapp, world, "Show me how herd immunity works")
    told = posts[-1]["payload"]["messages"][-1]["content"]
    assert GRAPH["title"] in told and "The reply also has an interactive" in told
    world.server.script = ["no json", "still none", ANSWER]
    posts = turn(qapp, world, "Show me how herd immunity works")
    told = posts[-1]["payload"]["messages"][-1]["content"]
    assert "No visual could be drawn" not in told and "outbreak" in told and "interactive interactive" not in told   # it hears what is there
    assert world.chat.conversation.messages[-1]["role"] == "assistant"                                         # and no notice contradicts it


def test_a_lesson_comes_after_the_answer(qapp, world):  # noqa: F811
    lesson = {k: v for k, v in fixture("lesson").items() if k in ("title", "summary", "steps")}
    world.server.script = [ANSWER, json.dumps(lesson)]
    posts = turn(qapp, world, "Teach me fractions")
    assert len(posts) == 2 and "response_format" not in posts[0]["payload"]                                    # words first
    assert "without exercises" in posts[0]["payload"]["messages"][-1]["content"]
    assert [r["spec"]["kind"] for r in records.of(world.chat.conversation.messages[-1])] == ["lesson"]
    world.server.script = [ANSWER, json.dumps(GRAPH), json.dumps(lesson)]
    turn(qapp, world, "Teach me how electric circuits work")                                                   # its steps, and the lesson
    assert [r["spec"]["kind"] for r in records.of(world.chat.conversation.messages[-1])] == ["graph", "lesson"]


def test_only_a_visual_of_this_message_counts_as_the_one_on_screen(qapp, world):  # noqa: F811
    world.server.script = [ANSWER]
    turn(qapp, world, "show me something cool")
    conv = world.chat.conversation
    message = conv.messages[-1]
    records.add(message, records.new(fixture("dynamics"), "model", "second"))
    ask = {"conversation_id": conv.id, "message_id": message["id"], "visual_id": "second", "rev": 1, "values": {"p_a": 2.0}, "figures": {"R": 12.5}}
    current = world.chat.verified_visual(ask)
    assert current["spec"]["kind"] == "dynamics" and current["values"] == {"p_a": 2.0} and current["figures"] == {"R": 12.5}
    assert world.chat.verified_visual(dict(ask, visual_id="third")) is None and world.chat.verified_visual(dict(ask, rev=2)) is None


# -- pictures afterwards ------------------------------------------------------------------------------------------
@pytest.fixture
def pictures(world, monkeypatch):  # noqa: F811
    """A finder that needs no network: every item gets the same stored picture."""
    from arnold.visual import images

    world.s.config.set("search.mode", "auto")
    world.s.web_search = True
    calls = []

    def illustrate(spec, lang="en", find=None, store=None):
        calls.append((spec["title"], lang))
        fresh = json.loads(json.dumps(spec))
        for node in fresh["nodes"][:2]:
            node["image"] = {"ref": "ab" * 8, "credit": "Someone, CC BY 4.0"}
        return (fresh if calls and world.found else None), 2 * bool(world.found), ""

    world.found = True
    monkeypatch.setattr(images, "illustrate", illustrate)
    monkeypatch.setattr(world.chat, "_may_fetch_pictures", lambda: True)
    return calls


def test_pictures_join_a_visual_in_place(qapp, world, pictures):  # noqa: F811
    message = world.chat.conversation.add("assistant", "x", status="ok", visual=records.new(fixture("graph"), "model", "v"))
    more = []
    world.chat.visual_more.connect(lambda *a: more.append(a))
    world.chat._illustrate(world.chat.conversation.id, message["id"], "v")
    assert world.busy == [True] and world.chat.visual_work() == (message["id"], "pictures")
    assert wait_until(qapp, lambda: more, 5)
    record = message["visual"]
    assert record["rev"] == 2 and record["id"] == "v" and record["spec"]["nodes"][0]["image"]["credit"].startswith("Someone")
    assert world.busy == [True, False] and more == [(world.chat.conversation.id, message["id"], "v")]


def test_pictures_for_a_visual_that_changed_meanwhile_are_dropped(qapp, world, pictures):  # noqa: F811
    message = world.chat.conversation.add("assistant", "x", status="ok", visual=records.new(fixture("graph"), "model", "v"))
    world.chat._illustrate(world.chat.conversation.id, message["id"], "v")
    message["visual"] = dict(message["visual"], rev=2)                                                         # edited while they were looked up
    assert wait_until(qapp, lambda: world.busy == [True, False], 5)
    assert "image" not in message["visual"]["spec"]["nodes"][0]


def test_no_picture_found_is_said_only_when_asked_for(qapp, world, pictures):  # noqa: F811
    world.found = False
    message = world.chat.conversation.add("assistant", "x", status="ok", visual=records.new(fixture("graph"), "model", "v"))
    world.chat._illustrate(world.chat.conversation.id, message["id"], "v")
    assert wait_until(qapp, lambda: world.busy == [True, False], 5)
    assert world.chat.conversation.messages[-1] is message
    world.chat._illustrate(world.chat.conversation.id, message["id"], "v", asked=True)
    assert wait_until(qapp, lambda: "found no pictures" in world.chat.conversation.messages[-1]["content"], 5)


def test_pictures_do_not_end_the_indicator_of_a_visual_being_drawn(qapp, world, pictures):  # noqa: F811
    message = world.chat.conversation.add("assistant", "x", status="ok", visual=records.new(fixture("graph"), "model", "v"))
    world.chat._visual_job = {"message_id": message["id"], "plan": planner.Plan(action="pass", panels=[("timeline", "")])}
    world.chat._illustrate(world.chat.conversation.id, message["id"], "v")
    assert world.chat.visual_work() == (message["id"], "timeline")
    assert wait_until(qapp, lambda: message["visual"]["rev"] == 2, 5)
    assert world.busy == []
    world.chat._visual_job = None


def test_without_the_opt_ins_nothing_is_looked_up(qapp, world, monkeypatch):  # noqa: F811
    from arnold.visual import images

    monkeypatch.setattr(images, "illustrate", lambda *a, **k: pytest.fail("a picture was looked up"))
    message = world.chat.conversation.add("assistant", "x", status="ok", visual=records.new(fixture("graph"), "model", "v"))
    world.s.config.set("search.mode", "off")
    world.chat._illustrate(world.chat.conversation.id, message["id"], "v")
    world.s.config.set("search.mode", "auto")
    world.s.config.set("visual.web_images", False)
    world.chat._illustrate(world.chat.conversation.id, message["id"], "v")
    pump(qapp, 0.1)
    assert world.busy == []


# -- on the stage -----------------------------------------------------------------------------------------------------
def test_the_pager_walks_through_every_visual_of_every_reply(qapp, win):  # noqa: F811
    one = add_visual_message(win, fixture("chart"))
    one["visuals"] = [records.new(fixture("timeline"), "model", "v2")]
    two = add_visual_message(win, fixture("orbit"))
    assert win.ctl._visuals() == [(one["id"], "v1"), (one["id"], "v2"), (two["id"], "v1")]
    open_and_render(qapp, win, one)
    win.ctl._on_history(1)
    win.stage.host.render(win.stage.host.current_revision)
    assert wait_until(qapp, lambda: win.ctl.on_screen() == (one["id"], "v2"), 2)
    win.ctl._on_history(1)
    win.stage.host.render(win.stage.host.current_revision)
    assert wait_until(qapp, lambda: win.ctl.on_screen() == (two["id"], "v1"), 2)
    win.ctl._on_history(1)                                                                                     # the end: nothing happens
    assert win.ctl.on_screen() == (two["id"], "v1")


def test_a_late_visual_never_covers_what_is_on_screen(qapp, win):  # noqa: F811
    msg = add_visual_message(win, fixture("chart"))
    open_and_render(qapp, win, msg)
    shown = len(win.stage.host.presented)
    records.add(msg, records.new(fixture("timeline"), "model", "late"))
    win.s.chat.visual_more.emit(win.s.chat.conversation.id, msg["id"], "late")
    pump(qapp, 0.1)
    assert len(win.stage.host.presented) == shown and win.ctl.on_screen() == (msg["id"], "v1")
    win.stage.close_graphic()
    assert wait_until(qapp, lambda: win.stage.owner is None, 2)
    win.s.chat.visual_more.emit(win.s.chat.conversation.id, msg["id"], "late")                                 # nothing there: it may open
    assert win.stage.host.presented[-1][1]["kind"] == "timeline"


def test_a_completed_version_of_the_visual_on_screen_takes_its_place(qapp, win):  # noqa: F811
    msg = add_visual_message(win, fixture("graph"))
    open_and_render(qapp, win, msg)
    better = fixture("graph")
    better["title"] = "With pictures"
    msg["visual"] = dict(msg["visual"], rev=2, spec=better)
    win.s.chat.visual_more.emit(win.s.chat.conversation.id, msg["id"], "v1")
    assert win.stage.host.presented[-1][1]["title"] == "With pictures"


@pytest.mark.parametrize("raw,values,figures", [
    ({"a": 1, "b": 2.5, "c": True, "d": "moon", "e": None, "f": float("nan"), "g": [1], "h" * 40: 1}, {"a": 1, "b": 2.5, "c": True, "d": "moon"}, None),
    ("text", {}, {}), (None, {}, {}), ({f"k{i}": i for i in range(200)}, None, None)])
def test_what_the_page_says_about_its_controls_is_checked(raw, values, figures):
    from arnold.ui.visual_host import _settings

    got = _settings(raw)
    assert isinstance(got, dict) and len(got) <= 40
    if values is not None:
        assert got == values
    assert isinstance(_settings(raw, figures=True), dict)
