"""The bicameral mind, stage 2 (0.52): each turn's route, recorded from the chat's own signals and drawn live on
the Overview."""
from __future__ import annotations

import pytest

from helpers import pump


class Clock:
    def __init__(self) -> None:
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


# -- the record -------------------------------------------------------------------------------------------
def test_a_route_keeps_its_steps_in_the_order_they_happened():
    from arnold.core.turn_route import TurnRoute

    clock = Clock()
    route = TurnRoute(clock)
    route.begin()
    route.note("hippocampus", "3 memories")
    route.enter("core", "working")
    clock.t += 1.0
    route.enter("prefrontal", "web search")
    clock.t += 2.5
    route.leave("prefrontal")
    route.enter("core", "answering")                  # a new step of the same node closes the one before
    clock.t += 4.0
    assert route.active() == {"core"}
    route.leave("core")
    route.finish()
    assert route.done and route.active() == set()
    assert route.order() == ["hippocampus", "core", "prefrontal"]
    assert [(s.node, s.what, s.start, s.end) for s in route.steps] == [
        ("hippocampus", "3 memories", 0.0, 0.0), ("core", "working", 0.0, 3.5), ("prefrontal", "web search", 1.0, 3.5),
        ("core", "answering", 3.5, 7.5)]
    assert route.summary() == "Hippocampus 3 memories \u2192 CORE working, answering 7.5 s \u2192 Web search 2.5 s"


def test_entering_the_same_step_again_changes_nothing():
    from arnold.core.turn_route import TurnRoute

    clock = Clock()
    route = TurnRoute(clock)
    route.begin()
    route.enter("cortex", "talking")
    clock.t += 1.0
    route.enter("cortex", "talking")                  # the next progress line: still the same step
    assert len(route.steps) == 1 and route.steps[0].end is None


def test_an_open_step_counts_until_now_and_a_new_turn_starts_clean():
    from arnold.core.turn_route import TurnRoute

    clock = Clock()
    route = TurnRoute(clock)
    route.begin()
    route.enter("visual", "drawing")
    clock.t += 2.0
    assert route.summary() == "Visual drawing 2.0 s"
    route.rename("visual", "drawing a chart")
    assert route.steps[0].what == "drawing a chart"
    route.begin()
    assert route.steps == [] and not route.done and route.summary() == ""


def test_a_step_after_the_turn_ended_still_joins_its_route():
    from arnold.core.turn_route import TurnRoute

    clock = Clock()
    route = TurnRoute(clock)
    route.begin()
    route.enter("core", "answering")
    clock.t += 1.0
    route.leave("core")
    route.finish()
    route.enter("auditory", "speaking")              # the voice reads the reply after the text is done
    clock.t += 3.0
    route.leave("auditory")
    assert route.order() == ["core", "auditory"] and route.done
    assert route.summary().endswith("Auditory speaking 3.0 s")


def test_nothing_is_recorded_before_a_turn_begins():
    from arnold.core.turn_route import TurnRoute

    route = TurnRoute(Clock())
    route.enter("auditory", "speaking")               # the greeting at start: no turn yet
    route.note("hippocampus", "learned 1")
    assert route.steps == [] and route.summary() == ""


# -- the watcher: the chat's signals become steps -----------------------------------------------------------
@pytest.fixture
def services(qapp, keyring_backend):
    from arnold.core.credentials import CredentialStore
    from arnold.services import Services

    s = Services(credentials=CredentialStore(backend=keyring_backend))
    yield s
    s.shutdown()
    pump(qapp, 0.1)


def _turn(chat, text="what is new?", via=""):
    chat.turn_started.emit(via)                       # 0.53: the turn begins when the message is sent
    user = chat.conversation.add("user", text, status="pending", **({"via": via} if via else {}))
    chat.message_added.emit(user)
    return user


def test_the_watcher_records_a_turn_of_the_reasoning_model(services):
    route = services.route.route
    chat = services.chat
    changes = []
    services.route.changed.connect(lambda: changes.append(1))
    _turn(chat)
    assistant = chat.conversation.add("assistant", "", status="streaming")
    chat.message_added.emit(assistant)
    chat.request_started.emit("core")
    chat.searching.emit("latest news")
    chat.searching.emit("")
    chat.phase.emit()                                 # it thought, and the answer begins
    assistant["content"] = "Here"
    chat.message_updated.emit(assistant["id"])
    assert route.active() == {"core"} and route.steps[-1].what == "answering"
    chat.memory_learned.emit([{"action": "added", "text": "I live in Lisbon."}])
    chat.memory_learned.emit([{"action": "forgot", "text": "I live in Porto."},
                              {"action": "replaced", "text": "Never use emojis."}])
    chat.busy_changed.emit(False)
    assert route.done and route.active() == set()
    assert route.order() == ["core", "prefrontal", "hippocampus"]
    assert [s.what for s in route.steps if s.node == "core"] == ["thinking", "answering"]
    assert [s.what for s in route.steps if s.node == "hippocampus"] == ["learned 1", "learned 1, forgot 1"]
    assert changes


def test_the_watcher_records_small_talk_an_opener_and_the_voice(services):
    route = services.route.route
    chat = services.chat
    _turn(chat, "hi", via="voice")
    assert route.steps[0].node == "auditory" and route.steps[0].what == "heard"
    chat.request_started.emit("cortex")
    assert route.active() == {"cortex"} and route.steps[-1].what == "small talk"
    chat.busy_changed.emit(False)
    services.speech.speech_started.emit(1, False)
    assert "auditory" in route.active()
    services.speech.speech_finished.emit(1)
    assert route.active() == set() and route.done

    _turn(chat, "draw the solar system")              # a slow turn: the Cortex talks while the CORE works
    assistant = chat.conversation.add("assistant", "", status="streaming")
    chat.message_added.emit(assistant)
    chat.request_started.emit("opener")
    chat.visual_busy.emit(True)
    chat.visual_busy.emit(False)
    chat.request_started.emit("core")
    chat.request_started.emit("opener")               # a progress line: the same step
    assert route.active() == {"cortex", "core"}
    assistant["content"] = "The"
    chat.message_updated.emit(assistant["id"])         # the first word: the Cortex stops talking
    assert route.active() == {"core"}
    assert route.order() == ["cortex", "visual", "core"]
    assert [s.what for s in route.steps if s.node == "cortex"] == ["talking"]
    assert [s.what for s in route.steps if s.node == "core"] == ["working", "answering"]


def test_a_busy_end_while_the_chat_is_still_busy_keeps_the_turn_open(services, monkeypatch):
    route = services.route.route
    chat = services.chat
    _turn(chat)
    chat.request_started.emit("core")
    monkeypatch.setattr(type(chat), "busy", property(lambda self: True))
    chat.busy_changed.emit(False)                     # one part ended; another is still running
    assert not route.done and route.active() == {"core"}


def test_the_chat_says_when_it_asks_the_reasoning_model(qapp, fake_openai, keyring_backend):
    """A real turn (the "model" is tests/helpers.FakeOpenAI replaying a scripted reply): the request emits
    ``request_started("core")``."""
    from types import SimpleNamespace

    from arnold.chat import ChatSession
    from arnold.core import tasks as T
    from arnold.core.config import ConfigStore
    from arnold.core.conversations import ConversationStore
    from arnold.core.credentials import CredentialStore
    from arnold.core.identity import Brain
    from helpers import FakeRuntime, wait_until

    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    s = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                        conversations=ConversationStore(), tasks=T.TaskStore(), memory=None,
                        runtime=FakeRuntime(fake_openai.url, ready=True))
    chat = ChatSession(s)
    asked = []
    chat.request_started.connect(asked.append)
    assert chat.send("Explain what a prime number is.")
    assert wait_until(qapp, lambda: not chat.busy, 15)
    assert asked == ["core"]


# -- the Overview draws it --------------------------------------------------------------------------------
def test_the_overview_draws_the_route_live_and_keeps_the_last_one(qapp, services):
    from arnold.ui.overview_page import OverviewPage

    page = OverviewPage(services)
    page.resize(1300, 860)
    page.show()
    pump(qapp, 0.2)
    canvas = page.canvas
    assert canvas.route_text() == "" and canvas.route_numbers() == {}
    _turn(services.chat)
    services.chat.request_started.emit("core")
    services.chat.searching.emit("news today")
    assert canvas.route_text().startswith("Now: CORE working")
    assert canvas.route_numbers() == {"core": 1, "prefrontal": 2}
    canvas.grab()                                     # paints a running route
    services.chat.searching.emit("")
    services.chat.busy_changed.emit(False)
    assert canvas.route_text().startswith("Last turn: CORE working") and "Web search" in canvas.route_text()
    assert canvas.route_numbers() == {"core": 1, "prefrontal": 2}
    canvas.grab()                                     # and the last one, dimmed
    page.hide()
    page.deleteLater()


def test_a_request_between_turns_stays_out_of_the_last_route(services):
    """0.56: the greeting asks the reasoning model outside any turn (when a model finishes loading after the first
    message); its request must not join the last turn's route, while the voice reading that turn's reply still does."""
    route = services.route.route
    chat = services.chat
    _turn(chat)
    chat.request_started.emit("core")
    chat.busy_changed.emit(False)
    steps = len(route.steps)
    chat.request_started.emit("core")                 # the greeting
    chat.request_started.emit("cortex")
    assert len(route.steps) == steps and route.active() == set()
    services.speech.speech_started.emit(1, False)     # the reply still being read
    assert route.active() == {"auditory"}


def test_a_real_turn_shows_the_core_answering(qapp, fake_openai, keyring_backend):
    """End to end against tests/helpers.FakeOpenAI: the watcher sees the turn begin, the CORE asked, its first word
    and the end."""
    from types import SimpleNamespace

    from arnold.chat import ChatSession
    from arnold.core import tasks as T
    from arnold.core.config import ConfigStore
    from arnold.core.conversations import ConversationStore
    from arnold.core.credentials import CredentialStore
    from arnold.core.identity import Brain
    from arnold.core.turn_route import RouteWatcher
    from helpers import FakeRuntime, wait_until

    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    s = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                        conversations=ConversationStore(), tasks=T.TaskStore(), memory=None,
                        runtime=FakeRuntime(fake_openai.url, ready=True))
    chat = ChatSession(s)
    watcher = RouteWatcher(chat)
    assert chat.send("Explain what a prime number is.")
    assert wait_until(qapp, lambda: not chat.busy, 15)
    route = watcher.route
    assert route.done and route.order() == ["core"] and route.active() == set()
    assert [s.what for s in route.steps][-1] == "answering"

def _chat_world(qapp, fake_openai, keyring_backend, **extra):
    """A real ChatSession over tests/helpers.FakeOpenAI with a RouteWatcher on it."""
    from types import SimpleNamespace

    from arnold.chat import ChatSession
    from arnold.core import tasks as T
    from arnold.core.config import ConfigStore
    from arnold.core.conversations import ConversationStore
    from arnold.core.credentials import CredentialStore
    from arnold.core.identity import Brain
    from arnold.core.turn_route import RouteWatcher
    from helpers import FakeRuntime

    cfg = ConfigStore()
    cfg.set("reasoning.mode", extra.pop("mode", "local"))
    cfg.set("visual.mode", "off")
    s = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                        conversations=ConversationStore(), tasks=T.TaskStore(), memory=None,
                        runtime=FakeRuntime(fake_openai.url, ready=True), **extra)
    chat = ChatSession(s)
    return chat, RouteWatcher(chat)


def test_a_turn_answered_without_a_model_request_ends_its_route(qapp, fake_openai, keyring_backend):
    """0.57: the question to turn Web search on is answered at once, with no request and no busy signal; its route
    used to stay "Now:" until the next turn."""
    chat, watcher = _chat_world(qapp, fake_openai, keyring_backend, web_search=False)
    assert chat.send("what is the latest python version?", via="voice")
    assert chat.conversation.messages[-1]["kind"] == "web_prompt" and not chat.busy
    route = watcher.route
    assert route.done and route.order() == ["auditory"] and route.active() == set()


def test_a_turn_without_a_model_ends_its_route(qapp, fake_openai, keyring_backend):
    chat, watcher = _chat_world(qapp, fake_openai, keyring_backend, mode="disabled")
    assert not chat.send("hello there", via="voice")    # no model: the message stays unsent, with a notice
    assert watcher.route.done and watcher.route.order() == ["auditory"]


def test_the_cortex_handing_small_talk_to_the_core_stops_its_step(services):
    """0.57: when the Cortex fails at small talk the reasoning model answers instead (chat._on_finished); the
    Cortex's step ends there instead of counting the CORE's time as its own."""
    route = services.route.route
    chat = services.chat
    _turn(chat, "hi")
    chat.request_started.emit("cortex")
    chat.request_started.emit("core")                 # the fallback
    assert route.active() == {"core"}
    assert [(s.node, s.what) for s in route.steps] == [("cortex", "small talk"), ("core", "working")]
