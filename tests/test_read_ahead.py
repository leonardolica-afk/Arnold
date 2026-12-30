"""The big model reads the conversation while the small one guesses: when it may, that it is the same prompt, and that nothing
waits for it, breaks with it or outlives a stopped turn."""
import time
from types import SimpleNamespace

import pytest
from helpers import pump, wait_until
from test_cortex_chat import cortex_server, turn, world  # noqa: F401 - two fake servers and a session

from arnold.llm import ahead
from arnold.llm.endpoints import Endpoint

TAKE = "I think the wings push air down and the air politely pushes back. Let me weigh that up."
ASKED = "how does a plane stay in the air?"
LOCAL = Endpoint("local", "http://127.0.0.1:1/v1/chat/completions", "arnold-local", "Fake", 8192, False, {})


@pytest.fixture
def slow_take(world, monkeypatch):  # noqa: F811
    """A model mostly on the card that thinks first, and a small one that needs a moment for its take."""
    monkeypatch.setattr(world.chat, "_local_thinks", lambda: True)
    world.s.runtime.load_info = {"gpu_layers": "45/53"}
    world.cortex.script = [("delay", 0.5, TAKE)]
    return world


def sent(w):
    return [p["payload"] for p in w.model.posts()]


def test_it_reads_the_same_prompt_before_the_take_is_there(qapp, slow_take):
    w = slow_take
    w.model.script = ["nobody reads this", "It is pushed up."]
    assert w.chat.send(ASKED)
    assert wait_until(qapp, lambda: len(sent(w)) == 1, 3) and w.chat.doing()[0] == "guessing"
    assert wait_until(qapp, lambda: not w.chat.busy, 10)
    first, real = sent(w)
    assert first["max_tokens"] == 1 and not first["stream"] and "return_progress" not in first
    assert first["messages"][:-1] == real["messages"][:-1]
    assert real["messages"][-1]["content"].startswith(first["messages"][-1]["content"]) and TAKE in real["messages"][-1]["content"]
    assert first["chat_template_kwargs"] == real["chat_template_kwargs"]                  # or the prompt would be written differently
    reply = w.chat.conversation.messages[-1]
    assert reply["content"] == "It is pushed up." and reply["opener"] == TAKE and "nobody" not in str(w.chat.conversation.messages)


def test_it_reads_while_the_web_is_searched(qapp, slow_take):
    w = slow_take
    w.search["delay"] = 0.4
    w.model.script = ["nobody reads this", "Lula."]
    reply = turn(qapp, w, "who is the president of brazil?", search=True)
    first, real = sent(w)
    assert first["max_tokens"] == 1 and real["messages"][-1]["content"].startswith(first["messages"][-1]["content"])
    assert reply["content"] == "Lula." and reply["sources"]


def test_a_reading_that_fails_changes_nothing(qapp, slow_take):
    slow_take.model.script = [500, "It is pushed up."]
    reply = turn(qapp, slow_take, ASKED)
    assert reply["content"] == "It is pushed up." and reply["status"] == "ok" and not reply.get("read_ahead_s")


def test_a_stopped_turn_ends_the_reading(qapp, slow_take):
    w = slow_take
    w.model.script = [("delay", 3.0, "late")]
    assert w.chat.send(ASKED) and wait_until(qapp, lambda: len(sent(w)) == 1, 3) and w.chat.ahead.reading
    w.chat.stop()
    assert not w.chat.ahead.reading and not w.chat.busy
    pump(qapp, 0.2)
    assert len(sent(w)) == 1 and w.chat.conversation.messages[-1]["status"] == "stopped"


def test_the_take_may_come_later_while_the_model_still_reads(qapp, slow_take, monkeypatch):
    from arnold import chat as chat_module

    monkeypatch.setattr(chat_module, "TAKE_WAIT_MS", 400)                                 # the take needs 500 ms, the reading 700
    slow_take.model.script = [("delay", 0.7, "x"), "It is pushed up."]
    assert turn(qapp, slow_take, ASKED)["opener"] == TAKE


@pytest.mark.parametrize("what", ["switch", "api", "both_on_card", "processor", "unknown", "test", "bench"])
def test_whoever_would_be_in_the_way_comes_first(what):
    cfg = {ahead.KEY: what != "switch"}
    s = SimpleNamespace(config=cfg, cortex=SimpleNamespace(on_gpu=what == "both_on_card"), selftest=SimpleNamespace(running=what == "test"), bench=SimpleNamespace(running=what == "bench"),
                        runtime=SimpleNamespace(load_info={"gpu_layers": {"processor": "13/65", "unknown": ""}.get(what, "45/53")}))
    endpoint = Endpoint("api", "https://api.example/v1/chat/completions", "m", "API", 8192, False, {}) if what == "api" else LOCAL
    assert not ahead.allowed(s, endpoint)
    good = SimpleNamespace(config={}, cortex=None, runtime=SimpleNamespace(load_info={"gpu_layers": "53/53"}))
    assert ahead.allowed(good, LOCAL)


def test_no_reading_where_nothing_is_waited_for(qapp, slow_take):
    slow_take.cortex.script, slow_take.cortex.reply = [], "Hi Sam! Good to see you."
    turn(qapp, slow_take, "hi Arnold")
    assert sent(slow_take) == []                                                          # small talk needs no big model


def test_the_time_saved_is_what_was_read_before_the_question(monkeypatch):
    now = {"t": 100.0}
    monkeypatch.setattr(time, "monotonic", lambda: now["t"])
    made = []

    class Client:
        def send(self, *a, **k):
            made.append(SimpleNamespace(finished=SimpleNamespace(connect=lambda fn: made.append(fn)), release=lambda: None, cancel=lambda: None))
            return made[-1]

    r = ahead.ReadAhead(Client())
    r.start(LOCAL, [{"role": "user", "content": "x"}], {"return_progress": True})
    now["t"] = 103.0
    r.asked()
    assert r.saved_s() == 0.0                                                             # not over yet: unknown
    made[1]({"ok": True, "timings": {"prompt_ms": 5600.0, "prompt_n": 3300, "prompt_per_second": 589.3}})
    assert r.saved_s() == 3.0 and r.read_speed() == 589.3 and not r.reading               # three of its 5.6 seconds
    now["t"] = 120.0
    r.asked()
    assert r.saved_s() == 3.0                                                             # asked again without thinking: still the first time counts


def test_a_kept_prompt_tells_no_reading_speed():
    assert ahead.speed({"prompt_n": 60, "prompt_per_second": 15.7}) is None and ahead.speed({}) is None
    assert ahead.speed({"prompt_n": 3300, "prompt_per_second": 584.0}) == 584.0
