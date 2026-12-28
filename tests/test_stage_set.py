"""The stage goes along with the words: the views of a set and their simulations while a reply is spoken or read, the
user taking over, a set that grows. First with a stand-in for the page, then on the real page."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from arnold.ui import motion
from arnold.visual import labs, records, sets, tours
from helpers import pump, wait_until
from test_visual_host import board_state, env, fixture, js, show  # noqa: F401 (the real page)
from test_visual_ui import open_and_render, win  # noqa: F401 (the window with a stand-in page)

LAB = "epicycles"


def reply_with(win, tour, status="ok"):  # noqa: F811
    conv = win.s.chat.conversation
    conv.add("user", "show me something cool", status="ok")
    record = records.new(tour.spec, "template", "v1")
    record["beats"] = tour.beats
    return conv.add("assistant", tour.says, status=status, visual=record)


def voice(win, monkeypatch, message):  # noqa: F811
    heard = {"at": 0, "utterance": SimpleNamespace(message_id=message["id"], finished=False, started=True, paused=False)}
    director = win.ctl.director
    monkeypatch.setattr(director, "utterance", heard["utterance"])
    monkeypatch.setattr(director, "heard_until", lambda mid: heard["at"] if mid == message["id"] and not heard["utterance"].finished else None)
    return heard


def test_a_spoken_tour_brings_each_view_and_sets_its_simulation(qapp, win, monkeypatch):  # noqa: F811
    tour = tours.tour(LAB)
    message = reply_with(win, tour)
    heard = voice(win, monkeypatch, message)
    open_and_render(qapp, win, message)
    host = win.stage.host
    assert host.stories == [host.shown_revision] and host.beats == []            # it opens on its first scene: nothing moves yet
    for beat in tour.beats[1:]:
        heard["at"] = beat["at"] - 1
        win.ctl._advance_story()
        before = len(host.beats)
        heard["at"] = beat["at"] + 1
        win.ctl._advance_story()
        win.ctl._advance_story()                                                 # looked at again: played once
        assert len(host.beats) == before + 1 and host.beats[-1] == (beat["panel"], {k: beat[k] for k in ("preset", "params") if k in beat})
    heard["utterance"].finished = True
    win.ctl._advance_story()
    assert win.ctl._story is None and host.at == tour.beats[-1]["panel"]         # the last view stays


def test_a_tour_without_a_voice_goes_on_at_a_reading_pace_once(qapp, win, monkeypatch):  # noqa: F811
    now = {"t": 100.0}
    tour = tours.tour(LAB)
    message = reply_with(win, tour)
    win.ctl._on_visual_ready(win.s.chat.conversation.id, message["id"], True)
    assert wait_until(qapp, lambda: win.stage.graphic_visible, 2)
    host = win.stage.host
    assert host.stories == [host.shown_revision]
    monkeypatch.setattr(motion, "clock", lambda: now["t"])
    win.ctl._story["since"] = now["t"]
    now["t"] += (tour.beats[1]["at"] + 5) / tours.READING_CPS
    win.ctl._advance_story()
    assert host.beats[-1][0] == tour.beats[1]["panel"] and len(host.beats) == 1
    now["t"] += len(tour.says) / tours.READING_CPS + 1
    win.ctl._advance_story()
    assert win.ctl._story is None and host.beats[-1][0] == tour.beats[-1]["panel"]
    monkeypatch.undo()
    win.stage.close_graphic()
    assert wait_until(qapp, lambda: win.stage.owner is None, 2)
    open_and_render(qapp, win, message)                                          # from its card later: all views, side by side
    assert len(win.stage.host.stories) == 1 and win.ctl._story is None


def test_the_user_takes_over_and_repeat_gives_it_back(qapp, win, monkeypatch):  # noqa: F811
    tour = tours.tour(LAB)
    message = reply_with(win, tour)
    heard = voice(win, monkeypatch, message)
    open_and_render(qapp, win, message)
    host = win.stage.host
    host.user_turns_page(1)
    heard["at"] = len(tour.says)
    win.ctl._advance_story()
    assert host.beats == [] and win.ctl._story is None
    win.ctl._on_visual_more(win.s.chat.conversation.id, message["id"], "v1")     # a view joining meanwhile gives nothing back
    pump(qapp, 0.1)
    assert win.ctl._story is None
    heard["at"] = 0
    win.ctl._on_speech_started()                                                 # "Repeat"
    assert win.ctl._story is not None


def test_the_answer_of_a_model_leads_the_stage_as_it_is_written(qapp, win, monkeypatch):  # noqa: F811
    board = sets.combine([fixture("chart"), labs.spec_for("sorting")])
    conv = win.s.chat.conversation
    conv.add("user", "explain", status="ok")
    message = conv.add("assistant", "", status="streaming", visual=records.new(board, "model", "v1"))
    heard = voice(win, monkeypatch, message)
    open_and_render(qapp, win, message)
    host = win.stage.host
    assert host.beats == [] and win.ctl._story is not None                        # nothing written yet: the first view waits
    first = fixture("chart")["title"] + " comes first, with its figures side by side and their order. "
    message["content"] = first
    heard["at"] = 20
    win.ctl._advance_story()
    assert host.at == 0
    second = "The sorting simulation puts bars in order, one swap after another, until none is out of place. Quick sort does it by splitting the row around a pivot again and again."
    message.update(content=first + "\n\n" + second, status="ok")
    heard["at"] = len(message["content"]) - 30
    win.ctl._advance_story()
    assert host.at == 1 and host.beats[-1][1].get("preset") == "quick"


def test_the_live_state_of_each_view_reaches_the_chat(qapp, win):  # noqa: F811
    board = sets.combine([fixture("chart"), labs.spec_for("double_pendulum")])
    conv = win.s.chat.conversation
    message = conv.add("assistant", "x", status="ok", visual=records.new(board, "model", "v1"))
    open_and_render(qapp, win, message)
    assert win.ctl.refers_to_visual("set the damping to 0.3") and not win.ctl.refers_to_visual("who was Ada Lovelace?")
    assert win.s.chat.on_stage() == board
    live = {"panel": 1, "views": [{}, {"values": {"gravity": 3.0}, "figures": {}}], "selected": None}
    sent = win.ctl._payload(live)
    assert sent["panel"] == 1 and sent["views"][1]["values"] == {"gravity": 3.0} and sent["rev"] == 1
    current = win.s.chat.verified_visual(sent, "set the damping to 0.3")
    assert current["panel"] == 1 and current["values"] == {"gravity": 3.0}


# -- the real page ---------------------------------------------------------------------------------------------------
def settle(qapp, seconds=1.6):
    pump(qapp, seconds)


def test_a_beat_turns_the_page_and_sets_the_simulation(qapp, env):  # noqa: F811
    host, log = env
    tour = tours.tour("double_pendulum")
    rev = host.present(tour.spec, story=True)
    assert wait_until(qapp, lambda: rev in log["rendered"], 30)
    for beat in tour.beats:
        change = {k: beat[k] for k in ("preset", "params") if k in beat}
        assert host.play_beat(beat["panel"], change)
        settle(qapp)
        state = board_state(qapp, host, log)
        assert state["panel"] == beat["panel"] and state["mode"] == "story"
        if beat.get("params"):
            for key, value in beat["params"].items():
                assert state["views"][beat["panel"]]["values"][key] == pytest.approx(value, rel=1e-3)
    assert log["failed"] == [] and not host.play_beat(99) and not host.play_beat(-1) and not host.play_beat(True)


def test_a_hand_on_a_control_stops_the_words_from_moving_the_stage(qapp, env):  # noqa: F811
    host, log = env
    tour = tours.tour("double_pendulum")
    rev = host.present(tour.spec, story=True)
    assert wait_until(qapp, lambda: rev in log["rendered"], 30)
    js(qapp, host, "(function () { var i = document.querySelector('input[type=range]'); i.value = i.max; i.dispatchEvent(new Event('input', {bubbles: true})); return true; })()")
    settle(qapp, 0.4)
    before = board_state(qapp, host, log)
    host.play_beat(1)
    settle(qapp)
    after = board_state(qapp, host, log)
    assert after["panel"] == before["panel"] == 0
    host.reset_view()                                                             # Reset gives the stage back
    settle(qapp, 0.4)
    host.play_beat(1)
    settle(qapp)
    assert board_state(qapp, host, log)["panel"] == 1


def test_a_set_grows_without_rebuilding_what_is_on_screen(qapp, env):  # noqa: F811
    host, log = env
    first = labs.spec_for("double_pendulum")
    show(qapp, host, log, first)
    host.set_opacity(1.0)                                                         # (only what is seen is worth keeping)
    pump(qapp, 0.1)
    js(qapp, host, "document.querySelector('.av-panel .av-body').dataset.kept = 'yes'; true")
    grown = sets.join(first, [fixture("chart")])
    show(qapp, host, log, grown)
    settle(qapp, 0.6)
    assert js(qapp, host, "document.querySelectorAll('.av-panel').length") == 2
    assert js(qapp, host, "document.querySelectorAll('.av-panel .av-body[data-kept=yes]').length") == 1
    state = board_state(qapp, host, log)
    assert len(state["views"]) == 2 and state["views"][0]["values"]


def test_a_forged_live_state_is_cleaned(qapp, env):  # noqa: F811
    host, log = env
    show(qapp, host, log, sets.combine([labs.spec_for("double_pendulum"), fixture("chart")]))
    seen = []
    host.snapshot_ready.connect(lambda q, s: seen.append(s))
    req = host.request_snapshot(2000)
    host._on_snapshot(req, '{"rev": %d, "snap": {"panel": 7, "views": [{"values": {"gravity": "<b>", "a1": 12, "__proto__": {}}, "speed": 99}, 3, 4, 5]}}' % host.shown_revision)
    assert seen[-1]["panel"] is None and len(seen[-1]["views"]) == 2 and seen[-1]["views"][0] == {"values": {"a1": 12.0}, "figures": {}, "speed": None, "gravity": None}
