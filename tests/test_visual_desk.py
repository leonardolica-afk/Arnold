"""Who writes a visual, and what Arnold prepares while nobody is waiting (router, ideas, studio, desk).

Fixture evidence only: the "models" are tests/helpers.FakeOpenAI servers replaying scripted replies.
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
from arnold.llm.endpoints import Endpoint
from arnold.visual import fit, ideas, planner, records, router, sets, studio
from arnold.visual.composer import Job
from arnold.visual.studio import FAILED, READY, WAITING, WORKING, Piece
from helpers import FakeOpenAI, FakeRuntime, pump, wait_until

GRAPH = json.loads((Path(__file__).parent / "fixtures" / "visual" / "graph.json").read_text(encoding="utf-8"))
LESSON = {"title": "Why the tides come twice", "summary": "Three short steps.", "steps": [
    {"type": "explain", "text": "The Moon pulls the near side of the ocean more than the far side."},
    {"type": "choice", "text": "How many bulges of water are there?", "options": ["One", "Two", "Four"], "answer": 1,
     "why": "One on the near side and one on the far side."},
    {"type": "explain", "text": "The Earth turns under both of them once a day."}]}
TIDES = ("The Moon pulls on the ocean, and it pulls harder on the side that faces it than on the side that is turned away. First the water "
         "nearest the Moon is drawn into a bulge. Then the solid Earth is pulled a little less, and the water on the far side is left behind, "
         "which makes a second bulge there. Finally the Earth turns under both bulges, so that most coasts see high water twice a day, "
         "about twelve hours and twenty-five minutes apart. The Sun does the same with less than half of the strength, and when the two "
         "line up the tides are larger than usual.")
QUESTION = "How do the tides work, step by step?"


# -- how much work a visual is ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("type_id, question, answer, panels, level", [
    ("lab", "show me a pendulum", "", 1, router.NOTHING),
    ("stats", "coffee in numbers", "short", 1, router.LIST),
    ("flowchart", "how is steel made", "", 1, router.DIAGRAM),
    ("lesson", "teach me fractions", "", 1, router.DESIGN),
    ("flowchart", "a detailed flowchart of " + "steel " * 70, "", 1, router.DESIGN),
    ("flowchart", "a detailed flowchart of steel", "", 1, router.DIAGRAM)])
def test_the_work_a_visual_is(type_id, question, answer, panels, level):
    assert router.estimate(type_id, question, answer, panels).level == level


def test_each_size_goes_to_the_smallest_model_that_can_write_it():
    small, big, design = (router.Estimate(n, "x~x") for n in (router.LIST, router.DIAGRAM, router.DESIGN))
    assert router.choose(small, holds_it=True, small=True).who == "small"
    assert router.choose(small, holds_it=True, small=True).then == ("big",)
    assert router.choose(small, holds_it=False, small=True).who == "big"        # it would have to make it up
    assert router.choose(big, small=True, frontier=True).who == "big"
    assert router.choose(big, small=True, frontier=True).then == ("frontier",)
    assert router.choose(design, frontier=True).who == "frontier" and router.choose(design, frontier=True).then == ("big",)
    assert router.choose(design).who == "big"
    assert router.choose(router.Estimate(router.NOTHING, "x~x"), small=True, frontier=True).who == "none"


def test_a_copy_is_told_from_an_invention():
    said = "Coffee is grown in 70 countries. Brazil makes 38 percent of it, and Vietnam 17 percent."
    good = {"version": 2, "kind": "stats", "title": "Coffee", "summary": "Coffee in numbers.", "items": [
        {"id": "a", "label": "Countries that grow it", "value": 70}, {"id": "b", "label": "Brazil", "value": 38, "unit": "%"}, {"id": "c", "label": "Vietnam", "value": 17, "unit": "%"}]}
    assert router.grounded(good, said)
    assert not router.grounded(dict(good, items=good["items"][:2] + [{"id": "d", "label": "Colombia", "value": 8, "unit": "%"}]), said)
    assert not router.grounded(good, "")


def test_what_is_private_is_recognised_in_other_words():
    secrets = ["Maria Oliveira", "+55 11 98765-4321", "The user's daughter Clara plays the cello in Lisbon"]
    assert router.private("Call 11 98765 4321 tomorrow", secrets)
    assert router.private("Clara could practise the cello before the concert in Lisbon", secrets)
    assert not router.private("The Moon pulls on the ocean twice a day", secrets)
    assert router.without_names("Sure, Sam: tides are easy.", ["Sam"]) == "Sure : tides are easy." or \
        "Sam" not in router.without_names("Sure, Sam: tides are easy.", ["Sam"])


# -- what is worth preparing ------------------------------------------------------------------------------------------
def test_ideas_come_only_for_what_was_explained_at_length():
    found = ideas.ideas(QUESTION, TIDES)
    assert [i.type_id for i in found] == ["space", "lesson"] and len(found) <= ideas.MOST and all(i.focus for i in found)
    assert "lesson" not in [i.type_id for i in ideas.ideas(QUESTION, TIDES, shown={"lesson"})]
    assert ideas.ideas(QUESTION, "Twice a day.") == []                               # too little to make something richer of
    assert ideas.ideas("Should I leave my job, step by step?", TIDES) == []          # the user's own affairs
    assert ideas.ideas(QUESTION, TIDES + "\n```python\nprint(1)\n```") == []         # code


@pytest.mark.parametrize("text, later, rest", [
    ("make a lesson about tides in the background", True, "make a lesson about tides"),
    ("draw a flowchart of photosynthesis, take your time", True, "draw a flowchart of photosynthesis"),
    ("prepare uma lição sobre marés em segundo plano", True, "prepare uma lição sobre marés"),
    ("draw a house with mountains in the background", False, None),
    ("what is cosmic microwave background radiation", False, None)])
def test_in_the_background_is_heard(text, later, rest):
    assert ideas.wants_later(text) is later
    if rest:
        assert ideas.without_later(text) == rest


@pytest.mark.parametrize("text, kind", [("animate the proof of the Pythagorean theorem", "motion"), ("prepare uma lição sobre marés", "lesson"),
                                        ("anime a prova do teorema de Pitágoras", "motion")])
def test_animations_and_lessons_are_known_by_their_words(text, kind):
    assert planner.plan(text, "auto", None, "local", "", None, (), "", "").panels[0][0] == kind


# -- the studio --------------------------------------------------------------------------------------------------------
@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(studio, "QUIET_MS", 5)
    monkeypatch.setattr(studio, "AGAIN_MS", 10)


@pytest.fixture
def room(qapp, fake_openai, quick):
    """A studio on its own: what it attached, and a switch for whether it may work."""
    from arnold.llm.client import ChatClient

    client, state = ChatClient(), SimpleNamespace(quiet=True, attached=[], asked=0)
    endpoint = Endpoint("local", fake_openai.url + "/v1/chat/completions", "m", "Local · M", 8192, False)

    def equip(_piece, job):
        job.hands = router.Hands(endpoint)
        return endpoint

    def quiet(_piece):
        state.asked += 1
        return state.quiet

    def attach(piece, visuals):
        state.attached.append((piece, *visuals[0]))
        return "v1"

    s = studio.Studio(client, equip, quiet, attach, client)
    yield SimpleNamespace(studio=s, state=state, server=fake_openai)
    s.drop()
    client.deleteLater()


def piece(**more) -> Piece:
    return Piece("c", more.pop("message", "m"), more.pop("type_id", "lesson"), QUESTION, TIDES, **more)


def test_the_studio_works_while_it_is_quiet_and_says_how_far_it_is(qapp, room):
    room.server.script = [json.dumps(LESSON)]
    seen = []
    room.studio.changed.connect(lambda m: seen.append((m, room.studio.pieces[0].state if room.studio.pieces else "")))
    done = []
    room.studio.ready.connect(done.append)
    room.studio.add([piece()])
    assert wait_until(qapp, lambda: done, 10)
    p = room.studio.piece(done[0])
    assert p.state == READY and p.visual_id == "v1" and p.title == LESSON["title"]
    assert room.state.attached[0][1]["kind"] == "lesson" and p.made["by"] == "big"
    assert [s for _, s in seen][0] == WAITING and WORKING in [s for _, s in seen]


def test_a_turn_puts_the_piece_aside_and_it_starts_again(qapp, room):
    room.server.script = [("delay", 1.0, json.dumps(LESSON)), json.dumps(LESSON)]
    room.studio.add([piece()])
    assert wait_until(qapp, lambda: room.studio.working is not None and room.server.posts(), 10)
    room.studio.pause()
    assert room.studio.pieces[0].state == WAITING and not room.studio.composer.busy
    pump(qapp, 0.1)
    assert room.studio.working is None                       # nothing begins until it is told that the turn is over
    room.studio.nudge()
    assert wait_until(qapp, lambda: room.state.attached, 10)
    assert room.studio.pieces[0].tries == 2


def test_what_nobody_asked_for_is_not_tried_for_ever(qapp, room):
    thought, asked = piece(), piece(message="n", asked=True)
    room.studio.pieces += [thought, asked]
    for p in (thought, asked):
        p.state, p.tries = WORKING, studio.TRIES
        room.studio.pause()
    assert room.studio.pieces == [asked]


def test_asked_for_goes_first_and_a_busy_computer_is_not_asked_for_ever(qapp, room, monkeypatch):
    monkeypatch.setattr(studio, "LOOKS", 3)
    room.state.quiet = False
    room.studio.add([piece(), piece(message="n", asked=True), piece(message="n", asked=True)])      # (the same twice)
    assert [p.asked for p in room.studio.waiting()] == [True, False]
    pump(qapp, 0.4)
    assert room.state.asked == 3 * 2 and not room.studio._timer.isActive()                          # then it waits to be told
    room.state.quiet = True
    room.server.script = [json.dumps(LESSON), json.dumps(LESSON)]
    room.studio.nudge()
    assert wait_until(qapp, lambda: len(room.state.attached) == 2, 10)
    assert room.state.attached[0][0].asked


def test_the_form_an_idea_has_is_kept(qapp, room):
    """"How do the tides work, step by step?" is worded for a flowchart, which the reply has already: the lesson that was thought of
    beside it is not turned into a second one."""
    room.server.script = [json.dumps(LESSON)]
    room.studio.add([piece()])
    assert wait_until(qapp, lambda: room.state.attached, 10)
    assert room.state.attached[0][1]["kind"] == "lesson"


def test_only_a_failure_the_user_waits_for_is_told(qapp, room):
    told = []
    room.studio.failed.connect(told.append)
    room.server.reply = "no"
    room.studio.add([piece(type_id="motion"), Piece("c", "n", "motion", "Animate it", "Too little.", asked=True)])
    assert wait_until(qapp, lambda: not any(p.open for p in room.studio.pieces), 10)
    assert len(told) == 1 and [p.state for p in room.studio.pieces] == [FAILED]


def test_switching_it_off_keeps_what_was_asked_for(qapp, room):
    room.state.quiet = False
    room.studio.add([piece(), piece(message="n", asked=True)])
    room.studio.set_enabled(False)
    assert [p.asked for p in room.studio.pieces] == [True]
    assert room.studio.add([piece(message="o")]) == 0 and room.studio.add([piece(message="p", asked=True)]) == 1
    room.studio.drop("c")
    assert room.studio.pieces == []


# -- the desk, in the real chat ------------------------------------------------------------------------------------------
class FakeCortex:
    def __init__(self, url: str) -> None:
        self.url = url
        self.last_route = {}

    def endpoint(self):
        return Endpoint("local", self.url + "/v1/chat/completions", "arnold-cortex", "Conversational Cortex · Tiny", 4096, False)


@pytest.fixture
def world(qapp, fake_openai, keyring_backend, quick):
    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(), conversations=ConversationStore(),
                               tasks=T.TaskStore(), runtime=FakeRuntime(fake_openai.url, ready=True))
    chat = ChatSession(services)
    made = SimpleNamespace(s=services, cfg=cfg, chat=chat, desk=chat.desk, server=fake_openai, ready=[], more=[], waiting=[], done=[], gave_up=[])
    chat.visual_ready.connect(lambda c, m, o: made.ready.append((m, o)))
    chat.visual_more.connect(lambda c, m, v: made.more.append((m, v)))
    chat.visual_waiting.connect(lambda c, m, v: made.waiting.append((m, v)))
    chat.desk.finished.connect(lambda *a: made.done.append(a))
    chat.desk.gave_up.connect(lambda *a: made.gave_up.append(a))
    yield made
    chat.stop()
    chat.desk.studio.drop()


@pytest.fixture
def api(world):
    """An API profile for demanding visuals: a second server, which counts as another machine."""
    server = FakeOpenAI()
    profile = world.cfg.upsert_api_profile({"name": "Gemini", "base_url": server.url, "model": "gemini-pro", "context_tokens": 32000})
    world.cfg.set("visual.frontier_profile", profile["id"])
    yield SimpleNamespace(server=server, profile=profile)
    server.close()


@pytest.fixture
def far(monkeypatch):
    """The local test server of the profile is treated as a remote one."""
    from arnold.visual import desk as module

    real = module.of_profile

    def of_profile(profile, credentials):
        found = real(profile, credentials)
        found.is_remote = True
        return found

    monkeypatch.setattr(module, "of_profile", of_profile)


def answered(qapp, w, text, timeout=15):
    assert w.chat.send(text)
    assert wait_until(qapp, lambda: not w.chat.busy, timeout)


def local(w) -> Endpoint:
    return Endpoint("local", w.server.url + "/v1/chat/completions", "arnold-local", "Local · Fake", 8192, False)


def test_a_long_explanation_gets_a_lesson_while_nobody_waits(qapp, world):
    world.cfg.set("visual.mode", "auto")
    world.server.script = [TIDES, json.dumps(GRAPH)]
    world.server.reply = json.dumps(LESSON)                                      # (no use for the 3D scene it tries first)
    answered(qapp, world, "Tell me about the tides, step by step.")
    assert wait_until(qapp, lambda: world.done, 15)
    message = world.chat.conversation.messages[-1]
    prepared = [r for r in records.of(message) if r.get("new")]
    assert [r["spec"]["kind"] for r in prepared][0] == "lesson" and prepared[0]["made"]["by"] == "big"
    assert (message["id"], prepared[0]["id"]) in world.waiting                  # it waits; nothing opened by itself
    assert not any(v == prepared[0]["id"] for _, v in world.more)
    conv, mid, vid, title, asked = world.done[0]
    assert (conv, mid, vid, title, asked) == (world.chat.conversation.id, message["id"], prepared[0]["id"], LESSON["title"], False)
    world.chat.seen(message["id"], vid)
    assert not records.find(message, vid).get("new")
    assert not records.find(world.chat.store.load(conv).find(mid), vid).get("new")


@pytest.mark.parametrize("key, value", [("visual.studio", False), ("visual.mode", "request"), ("visual.mode", "off")])
def test_nothing_is_prepared_when_it_is_switched_off(qapp, world, key, value):
    world.cfg.set(key, value)
    world.server.reply = TIDES
    answered(qapp, world, QUESTION)
    world.chat.composer.cancel()
    world.chat._end_visual_job()
    world.desk.settle()
    assert not [p for p in world.desk.studio.pieces if not p.asked]


def test_an_api_is_not_billed_for_what_nobody_asked(qapp, world):
    message = world.chat.conversation.add("assistant", TIDES, status="ok")
    remote = Endpoint("api", world.server.url + "/v1/chat/completions", "m", "API · M", 32000, True)
    world.desk.heard(message, QUESTION, remote)
    world.desk.settle()
    assert world.desk.studio.pieces == []
    world.cfg.set("visual.studio_api", True)
    world.desk.heard(message, QUESTION, remote)
    world.desk.settle()
    assert world.desk.studio.pieces and not world.desk.studio.pieces[0].local


def test_in_the_background_means_the_answer_comes_first(qapp, world):
    world.server.script = ["It is on its way. " + TIDES, json.dumps(LESSON)]
    answered(qapp, world, "Make a lesson about the tides in the background")
    first = world.server.posts()[0]["payload"]["messages"][-1]["content"]
    assert "being prepared in the background" in first and "lesson" in first
    message = world.chat.conversation.messages[-1]
    assert world.desk.of_message(message["id"]).asked
    assert "a lesson about" in world.desk.note("is it ready?") and world.desk.note("hello there") == ""
    assert wait_until(qapp, lambda: world.done, 15)
    assert world.done[0][4] is True and message["visual"]["spec"]["kind"] == "lesson"
    assert world.ready == [(message["id"], False)]                              # the only visual of the newest reply: it opens
    assert "in the background" not in json.dumps(world.server.posts()[1]["payload"]["messages"][1])


def test_a_new_message_does_not_lose_the_lesson_being_written(qapp, world):
    world.cfg.set("visual.studio", False)                                        # (only what was asked for)
    world.server.script = [TIDES, ("delay", 1.5, json.dumps(GRAPH)), "Leonardo da Vinci.", json.dumps(GRAPH)]
    world.server.reply = json.dumps(LESSON)
    answered(qapp, world, "Teach me how the tides work")
    lesson_for = world.chat.conversation.messages[-1]["id"]
    assert wait_until(qapp, lambda: len(world.server.posts()) == 2, 10)          # it is being written after the answer
    answered(qapp, world, "By the way, tell me who painted the Mona Lisa and nothing more")
    assert world.desk.of_message(lesson_for) is not None
    assert wait_until(qapp, lambda: world.done, 15)
    assert world.done[0][1] == lesson_for
    assert "lesson" in [r["spec"]["kind"] for r in records.of(world.chat.conversation.find(lesson_for))]
    assert world.ready == [] and world.more == [] and world.waiting              # the user is elsewhere by now: nothing opens


@pytest.mark.parametrize("text, meant", [("Never mind, what time is it?", True), ("forget it", True), ("deixa pra lá", True), ("Ok, cancel that", True),
                                         ("I never mind the rain", False), ("don't forget the axes", False)])
def test_never_mind_is_heard(text, meant):
    assert ideas.never_mind(text) is meant


def test_what_the_user_no_longer_wants_is_not_prepared(qapp, world):
    message = world.chat.conversation.add("assistant", TIDES, status="ok")
    world.desk.quiet = lambda _p=None: False
    world.desk.ask(world.chat.conversation.id, message["id"], QUESTION, TIDES, [("lesson", "")], local(world))
    world.server.script = ["Sure."]
    answered(qapp, world, "Never mind the lesson, who painted the Mona Lisa?")
    assert [p for p in world.desk.studio.pieces if p.asked] == []


def test_a_finished_visual_finds_its_conversation(qapp, world):
    message = world.chat.conversation.add("assistant", TIDES, status="ok")
    world.chat._save()
    first = world.chat.conversation.id
    world.server.script = [json.dumps(LESSON)]
    world.desk.ask(first, message["id"], "Teach me how the tides work", TIDES, [("lesson", "")], local(world))
    world.chat.new_conversation()
    assert wait_until(qapp, lambda: world.done, 15)
    assert world.chat.store.load(first).find(message["id"])["visual"]["spec"]["kind"] == "lesson"
    assert world.ready == [] and world.more == []


def test_a_deleted_conversation_takes_its_work_with_it(qapp, world):
    message = world.chat.conversation.add("assistant", TIDES, status="ok")
    world.chat._save()
    world.desk.ask(world.chat.conversation.id, message["id"], QUESTION, TIDES, [("lesson", "")], local(world))
    world.chat.delete_current()
    assert world.desk.studio.pieces == []


def test_what_was_said_to_a_local_model_stays_here(qapp, world):
    """The user switched to an API after the answer: the local conversation is not sent there for a visual."""
    message = world.chat.conversation.add("assistant", TIDES, status="ok")
    profile = world.cfg.upsert_api_profile({"name": "Far", "base_url": "https://api.example.com/v1", "model": "m"})
    world.cfg.set("reasoning.active_api_profile", profile["id"])
    world.cfg.set("reasoning.mode", "api")
    asked = Piece(world.chat.conversation.id, message["id"], "lesson", QUESTION, TIDES, asked=True)
    assert world.desk._equip_piece(asked, Job(QUESTION, TIDES)) is None
    asked.local = False
    assert world.desk._equip_piece(asked, Job(QUESTION, TIDES)).is_remote


def test_the_small_model_copies_a_short_list_and_the_big_one_corrects_it(qapp, world):
    tiny = FakeOpenAI()
    try:
        world.s.cortex = FakeCortex(tiny.url)
        said = "Coffee is grown in 70 countries. Brazil makes 38 percent of it, and Vietnam 17 percent."
        stats = {"title": "Coffee", "summary": "Coffee in numbers.", "items": [{"label": "Countries", "value": "70"}, {"label": "Brazil", "value": "38 %"},
                                                                             {"label": "Vietnam", "value": "17 %"}]}
        job = world.desk.equip(Job("Coffee in numbers", said, panels=[("stats", "")], force=True), local(world))
        assert job.hands.small is not None and job.hands.frontier is None
        done = []
        world.chat.composer.done.connect(lambda _t, spec: done.append(spec))
        tiny.script = [json.dumps(stats)]
        world.chat.composer.run("t", local(world), job)
        assert wait_until(qapp, lambda: done, 10)
        assert world.chat.composer.made(done[-1])["by"] == "small" and world.server.posts() == []
        assert tiny.posts()[0]["payload"]["max_tokens"] <= 1200
        tiny.script = [json.dumps(dict(stats, items=stats["items"] + [{"label": "Colombia", "value": "8 %"}]))]       # not in the answer
        world.server.script = [json.dumps(stats)]
        world.chat.composer.run("t", local(world), world.desk.equip(Job("Coffee in numbers", said, panels=[("stats", "")], force=True), local(world)))
        assert wait_until(qapp, lambda: len(done) == 2, 10)
        assert world.chat.composer.made(done[-1])["by"] == "big" and len(world.server.posts()) == 1
        world.cfg.set("visual.small_model", False)
        assert world.desk.equip(Job("Coffee in numbers", said), local(world)).hands.small is None
    finally:
        tiny.close()


def test_a_demanding_visual_goes_to_the_profile_the_user_named(qapp, world, api, far):
    world.s.brain._data["user"]["name"] = "Leonardo"
    world.cfg.set("visual.studio", False)
    api.server.script = [json.dumps(LESSON)]
    world.server.script = [f"Of course, Leonardo. {TIDES}", json.dumps(GRAPH)]
    answered(qapp, world, "Teach me how the tides work")
    assert wait_until(qapp, lambda: world.chat._visual_job is None and records.of(world.chat.conversation.messages[-1]), 15)
    made = {r["spec"]["kind"]: r["made"] for r in records.of(world.chat.conversation.messages[-1])}
    assert made["lesson"]["by"] == "frontier" and "Gemini" in made["lesson"]["model"] and made["lesson"]["remote"]
    assert [m["by"] for k, m in made.items() if k != "lesson"] == ["big"]         # the diagram beside it is written here
    sent = json.dumps(api.server.posts()[0]["payload"])
    assert "Leonardo" not in sent and "bulge" in sent
    assert len(world.server.posts()) == 2 and len(api.server.posts()) == 1        # the answer and the diagram here, the lesson there


def test_nothing_private_goes_to_that_profile(qapp, world, api, far):
    remembered = SimpleNamespace(memories=lambda *_: [{"text": "The user's daughter Clara plays the cello in Lisbon"}])
    world.s.memory = remembered
    clean = world.desk.equip(Job("Teach me how tides work", TIDES), local(world))
    assert clean.hands.frontier is not None
    about = "Clara could practise the cello before the concert in Lisbon."
    assert world.desk.equip(Job("Teach me how to help Clara", about), local(world)).hands.frontier is None
    assert world.desk.equip(Job("Teach me", TIDES, screen=about), local(world)).hands.frontier is None
    world.cfg.set("privacy.share_profile_with_api", True)
    assert world.desk.equip(Job("Teach me how to help Clara", about), local(world)).hands.frontier is not None
    world.s.vault = SimpleNamespace(unlocked=True, profile_lines=lambda: ["Phone: +55 11 98765-4321"])
    assert world.desk.equip(Job("Teach me", "Call 11 98765-4321."), local(world)).hands.frontier is None      # the vault never leaves

    def broken(*_):
        raise RuntimeError("closed")

    world.s.vault = SimpleNamespace(unlocked=True, profile_lines=broken)
    assert world.desk.equip(Job("Teach me how tides work", TIDES), local(world)).hands.frontier is None      # what cannot be checked is not sent


def test_background_work_asks_the_profile_only_when_allowed(qapp, world, api):
    thought, asked = Piece("c", "m", "lesson", QUESTION, TIDES), Piece("c", "m", "lesson", QUESTION, TIDES, asked=True)

    def frontier(p):
        job = Job(p.question, p.answer)
        world.desk._equip_piece(p, job)
        return job.hands.frontier

    assert frontier(thought) is None and frontier(asked) is not None
    world.cfg.set("visual.studio_api", True)
    assert frontier(thought) is not None
    thought.private = True
    assert frontier(thought) is None


def test_the_profile_never_answers_for_a_model_that_is_not_loaded(qapp, world, api):
    world.s.runtime.state = "stopped"
    asked = Piece("c", "m", "lesson", QUESTION, TIDES, asked=True)
    assert world.desk._equip_piece(asked, Job(QUESTION, TIDES)) is None


def test_a_deleted_profile_is_no_longer_named(world, api):
    world.cfg.remove_api_profile(api.profile["id"])
    assert world.cfg.get("visual.frontier_profile") == "" and world.desk.frontier_profile() is None


def test_quiet_means_that_nobody_needs_the_model(qapp, world):
    asked, thought = Piece("c", "m", "lesson", "q", asked=True), Piece("c", "m", "lesson", "q")
    assert world.desk.quiet(asked) and world.desk.quiet(thought)
    world.s.speech = SimpleNamespace(utterance=SimpleNamespace(finished=False))
    assert world.desk.quiet(asked) and not world.desk.quiet(thought)             # the voice comes first
    world.s.speech = SimpleNamespace(utterance=None)
    world.s.governor = SimpleNamespace(covered=True, level=SimpleNamespace(id="balanced"))
    assert not world.desk.quiet(thought)                                         # a game fills the screen
    world.s.governor = SimpleNamespace(covered=False, level=SimpleNamespace(id="balanced"))
    world.s.browser = SimpleNamespace(running_task="t")
    assert not world.desk.quiet(asked)


def test_the_lowest_level_prepares_nothing_by_itself(qapp, world):
    message = world.chat.conversation.add("assistant", TIDES, status="ok")
    world.s.governor = SimpleNamespace(covered=False, level=SimpleNamespace(id="background"))
    world.desk.heard(message, QUESTION, local(world))
    world.desk.settle()
    assert world.desk.studio.pieces == []
    world.s.governor.level.id = "light"
    world.desk.heard(message, QUESTION, local(world))
    world.desk.settle()
    assert world.desk.studio.pieces


def test_the_forms_a_reply_shows_already_are_known(world):
    from arnold.visual.desk import shown_types

    assert shown_types(None) == set()
    message = {"visual": records.new({"version": 2, "kind": "board", "title": "t", "summary": "s", "panels": [
        {"kind": "graph", "layout": "radial"}, {"kind": "lab", "lab": "tides"}]}, "model")}
    assert {"mind_map", "lab"} <= shown_types(message)
    assert sets and fit                                                          # (used by the module under test)
