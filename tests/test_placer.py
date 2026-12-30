"""The big model goes back to the graphics card by itself: only when it helps, only when nobody waits."""
import time
from types import SimpleNamespace

import pytest
from helpers import pump, wait_until
from test_at_work import window  # noqa: F401 - a loaded model that is the fake server

from arnold.core import placer as P

MODEL = {"key": "k1", "filename": "Fake-27B-IQ2.gguf", "quant": "IQ2", "size": 7.8e9, "parameters": 27e9, "n_layers": 64}


@pytest.fixture
def bad(window, monkeypatch):
    """A model with 13 of 65 layers on the card, and a card that has room now."""
    s = window.s
    s.runtime.model, s.runtime.load_info, s.runtime.n_ctx = dict(MODEL), {"gpu_layers": "13/65"}, 8192
    room, loads = {"mb": 11500.0, "own": 1600.0}, []
    s.placer._look = lambda: room["mb"] and P.Room(room["mb"], room["own"])
    monkeypatch.setattr(s, "reload_local_model", lambda: loads.append(1))
    monkeypatch.setattr(P, "QUIET_S", 0.0)
    s.placer._ready()
    yield SimpleNamespace(s=s, p=s.placer, room=room, loads=loads, chat=window.chat, w=window)
    s.placer.moving = False


def looks(qapp, b, n):
    for _ in range(n):
        b.p.tick()
        assert wait_until(qapp, lambda: not b.p._looking, 3)


def test_room_that_lasts_brings_the_model_back_and_says_so(qapp, bad):
    assert bad.p._timer.isActive()
    looks(qapp, bad, P.LOOKS - 1)
    assert not bad.loads and not bad.p.moving
    looks(qapp, bad, 1)
    assert bad.loads == [1] and bad.p.moving
    looks(qapp, bad, 3)
    assert bad.loads == [1]                                                     # one at a time
    bad.s.runtime.load_info = {"gpu_layers": "65/65"}
    bad.p._ready()
    told = bad.s.notices.items()[0]
    assert "65 of its 65 layers" in told.detail and "13" in told.detail and not bad.p.moving and not bad.p._timer.isActive()


def test_it_does_not_load_in_circles(qapp, bad):
    before = len(bad.s.notices.items())
    looks(qapp, bad, P.LOOKS)
    bad.p._ready()                                                              # came back no better
    assert len(bad.s.notices.items()) == before and bad.p._pause == 2 * P.PAUSE_S
    looks(qapp, bad, 2 * P.LOOKS)
    assert bad.loads == [1]


def test_room_that_comes_and_goes_or_is_small_moves_nothing(qapp, bad):
    looks(qapp, bad, P.LOOKS - 1)
    bad.room["mb"] = 3000.0
    looks(qapp, bad, 1)
    bad.room["mb"] = 11500.0
    looks(qapp, bad, P.LOOKS - 1)
    bad.room["mb"] = None
    looks(qapp, bad, 2)
    assert not bad.loads


# -- the last few layers (0.92) ---------------------------------------------------------------------------------------------
@pytest.fixture
def almost(bad):
    """48 of 53 layers on the card, 9,600 MB of it: the five that are missing need 1,000 MB, and 2,048 stay free."""
    bad.s.runtime.load_info = {"gpu_layers": "48/53"}
    bad.room.update(mb=9600.0 + 2048 + 1000 + P.SPARE_MB + 1, own=9600.0)
    bad.p._ready()
    return bad


def test_the_last_layers_are_worth_a_move_when_all_of_them_fit(qapp, almost):
    assert almost.s.governor.level.reserve_mb == 2048 and almost.p._timer.isActive()              # it used to look away from 85 % on
    looks(qapp, almost, P.LOOKS)
    assert almost.loads == [1] and almost.p.moving
    almost.s.runtime.load_info = {"gpu_layers": "53/53"}
    almost.p._ready()
    told = almost.s.notices.items()[0]
    assert "53 of its 53 layers" in told.detail and "48" in told.detail
    assert almost.p._pause == P.PAUSE_S and not almost.p._timer.isActive()


def test_a_little_more_that_does_not_finish_it_moves_nothing(qapp, almost):
    almost.room["mb"] -= 2                                                       # one more layer or four: not worth a minute without a model
    looks(qapp, almost, 2 * P.LOOKS)
    assert not almost.loads


def test_a_guess_that_was_wrong_is_not_tried_again_with_the_same_room(qapp, almost, monkeypatch):
    monkeypatch.setattr(P, "PAUSE_S", 0.0)
    almost.p._pause = 0.0
    looks(qapp, almost, P.LOOKS)
    almost.s.runtime.load_info = {"gpu_layers": "49/53"}
    almost.p._ready()                                                            # it said "all fit", and one more did
    looks(qapp, almost, 3 * P.LOOKS)
    assert almost.loads == [1] and almost.p._timer.isActive()
    almost.room["mb"] += P.MORE_MB + 1                                           # something else was closed: now it is worth another try
    looks(qapp, almost, P.LOOKS)
    assert almost.loads == [1, 1]


def test_room_that_was_taken_in_the_same_second_may_come_back(qapp, almost, monkeypatch):
    monkeypatch.setattr(P, "PAUSE_S", 0.0)
    almost.p._pause = 0.0
    looks(qapp, almost, P.LOOKS)
    almost.s.runtime.load_info = {"gpu_layers": "40/53"}
    almost.room.update(mb=8000.0 + 2048 + 2600 + P.SPARE_MB + 1, own=8000.0)
    almost.p._ready()
    looks(qapp, almost, P.LOOKS)
    assert almost.loads == [1, 1]


def test_a_model_that_is_whole_is_left_alone(qapp, almost):
    almost.s.runtime.load_info = {"gpu_layers": "53/53"}
    almost.p._ready()
    assert not almost.p._timer.isActive()


@pytest.mark.parametrize("what", ["switch", "layers", "asleep", "test", "film", "typing", "api"])
def test_whoever_is_busy_comes_first(qapp, bad, monkeypatch, what):
    s = bad.s
    if what == "switch":
        s.config.set("performance.move_back", False)
    elif what == "layers":
        s.config.set("reasoning.local.gpu_layers", 20)
    elif what == "asleep":
        s.runtime.asleep = True
    elif what == "test":
        s.selftest.running = True
    elif what == "film":
        s.governor._covered = True
    elif what == "api":
        s.config.set("reasoning.mode", "api")
    else:
        monkeypatch.setattr(P, "QUIET_S", 60.0)
        bad.p._last = time.monotonic() - 100
        assert bad.p.quiet()
        bad.w.win.chat.input.setPlainText("wait, one more thing")
    assert not bad.p.quiet()
    looks(qapp, bad, P.LOOKS + 1)
    s.selftest.running = s.runtime.asleep = False
    assert not bad.loads


def test_a_message_sent_meanwhile_waits_and_is_answered(qapp, bad):
    looks(qapp, bad, P.LOOKS)
    count = len(bad.chat.conversation.messages)
    bad.s.runtime._set_state("starting")
    bad.w.server.script = ["Because it is less dense."]
    assert bad.chat.send("why does ice float on the ocean in the winter months?")
    assert bad.chat.busy and bad.chat.doing()[0] == "room" and len(bad.chat.conversation.messages) == count
    bad.s.runtime._set_state("ready")
    bad.p._ready()
    assert wait_until(qapp, lambda: not bad.chat.busy, 10)
    assert "less dense" in bad.chat.conversation.messages[-1]["content"]


def test_a_model_that_does_not_come_back_lets_the_message_go(qapp, bad):
    looks(qapp, bad, P.LOOKS)
    bad.s.runtime._set_state("failed")
    ended = []
    bad.chat.busy_changed.connect(ended.append)
    assert bad.chat.send("why does ice float?") and bad.chat.busy
    bad.p._settle()
    assert not bad.chat.busy and ended[-1] is False and bad.chat.conversation.messages[-1]["role"] == "notice"
    bad.s.runtime._set_state("ready")


def test_stopping_a_message_that_waits_leaves_the_last_reply_alone(qapp, bad):
    bad.w.server.script = ["First."]
    assert bad.chat.send("tell me about the way a river finds its bed in the hills")
    assert wait_until(qapp, lambda: not bad.chat.busy, 10)
    last = bad.chat.conversation.messages[-1]
    looks(qapp, bad, P.LOOKS)
    assert bad.p.moving and bad.chat.send("and then?")
    bad.chat.stop()
    assert not bad.chat.busy and last["status"] == "ok" and last["content"] == "First."
    bad.p._settle()
    pump(qapp, 0.05)
    assert bad.chat.conversation.messages[-1] is last
