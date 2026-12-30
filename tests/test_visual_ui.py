"""Visual answers in the window: stage handoff, controller, follow-ups, highlights (fake host, offscreen)."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from arnold.core.credentials import CredentialStore
from arnold.ui import motion
from helpers import pump, wait_until

FIX = Path(__file__).parent / "fixtures" / "visual"


def fixture(kind: str) -> dict:
    return json.loads((FIX / f"{kind}.json").read_text(encoding="utf-8"))


@pytest.fixture
def win(qapp, keyring_backend):
    from arnold.services import Services
    from arnold.ui import theme
    from arnold.ui.main_window import MainWindow

    theme.apply(qapp)
    services = Services(credentials=CredentialStore(backend=keyring_backend))
    services.start(scan_cache=False)
    window = MainWindow(services)
    window.resize(1300, 820)
    window.show()
    sent = []
    services.chat.send = lambda text, via="", visual=None: sent.append((text, via, visual)) or True
    yield SimpleNamespace(w=window, s=services, stage=window.stage, ctl=window.visuals, sent=sent)
    window.close()
    pump(qapp, 0.1)


def add_visual_message(env, spec, text="Here is how it works."):
    conv = env.s.chat.conversation
    conv.add("user", "Show me", status="ok")
    return conv.add("assistant", text, status="ok", visual={"id": "v1", "rev": 1, "spec": spec, "origin": "model"})


def open_and_render(qapp, env, message):
    assert env.ctl.open_message(message["id"])
    assert wait_until(qapp, lambda: env.stage.graphic_visible, 2)
    assert wait_until(qapp, lambda: not env.stage.p.active(motion.clock()), 2)


def test_the_eye_stays_until_the_page_has_rendered(qapp, win):
    stage = win.stage
    host = stage._ensure_host()
    host.auto_render = False
    msg = add_visual_message(win, fixture("graph"))
    assert win.ctl.open_message(msg["id"])
    pump(qapp, 0.6)
    assert stage.preparing and not stage.graphic_visible and stage.p.value(motion.clock()) == 0.0
    assert host.opacity == 0.0                                           # composited but invisible meanwhile
    host.render(host.current_revision)
    assert stage.graphic_visible and stage.owner["message_id"] == msg["id"]
    assert wait_until(qapp, lambda: host.opacity == 1.0, 2)
    assert host.presented[-1][1] == fixture("graph")
    assert "Validation" in stage.accessibleDescription()


def test_close_reverses_from_the_displayed_value_and_retires_the_view(qapp, win):
    stage = win.stage
    msg = add_visual_message(win, fixture("chart"))
    assert win.ctl.open_message(msg["id"])
    assert wait_until(qapp, lambda: stage.graphic_visible, 2)
    pump(qapp, 0.12)                                                     # mid-appearance
    shown = stage.p.value(motion.clock())
    assert 0.0 < shown < 1.0
    stage.close_graphic()
    t0 = motion.clock()
    path = [stage.p.value(t0 + i / 240) for i in range(97)]             # the closing trajectory itself
    assert path[0] == pytest.approx(shown, abs=0.02)                     # no jump: continues from here
    assert max(path) < shown + 0.1 and path[-1] == 0.0                  # barely carried on, then back to the eye
    assert stage.p.target == 0.0 and not stage.graphic_visible
    host = stage.host
    assert wait_until(qapp, lambda: stage.owner is None, 2)
    assert host.disposed == 1 and host.suspended and host.opacity == 0.0
    open_and_render(qapp, win, msg)                                      # reopen: no model, from saved data
    assert len(host.presented) == 2 and host.presented[-1][1] == fixture("chart")


def test_the_card_reopens_a_saved_visual_without_a_request(qapp, win):
    msg = add_visual_message(win, fixture("chart"))
    win.s.chat.conversation_changed.emit()                              # the transcript is rebuilt
    pump(qapp, 0.3)
    bubble = win.w.chat._bubbles[msg["id"]]
    card, = bubble.visuals.cards.values()
    assert bubble.visuals.isVisibleTo(bubble) and card.title == fixture("chart")["title"] and card.meta == "Chart"
    plain = win.s.chat.conversation.add("assistant", "Just text.", status="ok")
    win.w.chat._add_message(plain, scroll=False, animate=False)
    assert not win.w.chat._bubbles[plain["id"]].visuals.isVisibleTo(win.w.chat._bubbles[plain["id"]])
    QTest.mouseClick(card, Qt.MouseButton.LeftButton)
    assert wait_until(qapp, lambda: win.stage.graphic_visible, 2)
    assert win.stage.owner["message_id"] == msg["id"] and win.sent == []          # no model involved


def test_the_answer_shows_that_a_visual_is_being_drawn(qapp, win):
    msg = win.s.chat.conversation.add("assistant", "Here is the idea.", status="ok")
    win.w.chat._add_message(msg, scroll=False, animate=False)
    win.s.chat._visual_job = {"message_id": msg["id"]}
    win.s.chat.visual_busy.emit(True)
    pump(qapp, 0.2)
    bubble = win.w.chat._bubbles[msg["id"]]
    assert bubble.visuals.isVisibleTo(bubble) and "Drawing a visual" in bubble.visuals.pending.text()
    win.s.chat.visual_busy.emit(False)
    pump(qapp, 0.2)
    assert bubble.visuals.pending is None and not bubble.visuals.isVisibleTo(bubble)


def test_older_diagram_blocks_are_only_offered(qapp, win):
    legacy = 'Here.\n```diagram\n{"title": "Plan", "root": "Me", "branches": ["A", "B"]}\n```'
    current = add_visual_message(win, fixture("graph"))
    open_and_render(qapp, win, current)
    reply = win.s.chat.conversation.add("assistant", legacy, status="ok")
    assert not win.ctl.offer_reply(reply)                                # never over the current visual
    assert win.stage.owner["message_id"] == current["id"]
    win.stage.close_graphic()
    assert wait_until(qapp, lambda: win.stage.owner is None, 2)
    win.s.config.set("visual.mode", "off")
    assert not win.ctl.offer_reply(reply)                                # visuals off: text only
    win.s.config.set("visual.mode", "request")
    assert win.ctl.offer_reply(reply)
    assert wait_until(qapp, lambda: win.stage.graphic_visible, 2)


def test_visual_motion_never_touches_audio(qapp, win, monkeypatch):
    """Acceptance case 4 (fixture level): open, resize the chat, close halfway, reopen and switch
    visuals while speech would be playing: no call ever starts or stops audio."""
    calls = []
    monkeypatch.setattr(win.s.voice, "speak", lambda *a, **k: calls.append("speak") or "")
    monkeypatch.setattr(win.s.voice, "stop", lambda *a, **k: calls.append("stop"))
    monkeypatch.setattr(win.ctl.director, "stop_speaking", lambda *a, **k: calls.append("stop_speaking"))
    first = add_visual_message(win, fixture("graph"))
    assert win.ctl.open_message(first["id"])
    assert wait_until(qapp, lambda: win.stage.graphic_visible, 2)
    win.w.home.set_chat_open(True)                                      # chat opens over the stage width
    pump(qapp, 0.15)
    rect = win.stage.rect()
    assert win.stage.host.geometry == rect                              # one live stage rectangle, no resend
    assert len(win.stage.host.presented) == 1
    win.stage.close_graphic()                                           # halfway through the appearance
    pump(qapp, 0.1)
    assert win.ctl.open_message(first["id"])                            # a change of mind: reverses, no re-render
    assert len(win.stage.host.presented) == 1
    second = add_visual_message(win, fixture("orbit"))
    assert win.ctl.open_message(second["id"])                           # graphic to graphic
    assert wait_until(qapp, lambda: win.stage.owner["message_id"] == second["id"], 2)
    assert win.stage.p.target == 1.0
    win.w.home.set_chat_open(False)
    pump(qapp, 0.4)
    assert calls == []


def test_a_saved_visual_reopens_after_a_restart(qapp, win, keyring_backend):
    """Acceptance case 5 (fixture level): saved with its message, reopened from disk by a new
    window, validated again and drawn with no model and no network."""
    from arnold.services import Services
    from arnold.ui.main_window import MainWindow

    msg = add_visual_message(win, fixture("orbit"))
    conv_id = win.s.chat.conversation.id
    win.s.conversations.save(win.s.chat.conversation)
    win.w.close()
    pump(qapp, 0.1)
    services = Services(credentials=CredentialStore(backend=keyring_backend))
    services.start(scan_cache=False)
    window = MainWindow(services)
    window.show()
    try:
        sent = []
        services.chat.send = lambda *a, **k: sent.append(a) or True
        assert services.chat.open(conv_id)
        assert window.visuals.open_message(msg["id"])
        assert wait_until(qapp, lambda: window.stage.graphic_visible, 2)
        assert window.stage.owner["spec"] == fixture("orbit") and sent == []
    finally:
        window.close()
        pump(qapp, 0.1)


def test_stored_visuals_are_validated_again_before_showing(qapp, win):
    tampered = dict(fixture("graph"), script="alert(1)")
    msg = add_visual_message(win, tampered)
    assert not win.ctl.open_message(msg["id"])
    assert win.stage.host is None or not win.stage.host.presented


def test_follow_up_queries_a_fresh_snapshot_first(qapp, win):
    msg = add_visual_message(win, fixture("graph"))
    open_and_render(qapp, win, msg)
    host = win.stage.host
    host.user_selects("check")
    assert win.ctl.context["selected"] == "check" and win.sent == []    # a click never calls a model
    assert win.ctl.submit("What happens at this step?")
    assert host.snapshot_requests == 1
    assert wait_until(qapp, lambda: win.sent, 1)
    text, via, ctx = win.sent[-1]
    assert text == "What happens at this step?" and ctx["selected"] == "check"
    assert (ctx["message_id"], ctx["visual_id"], ctx["rev"]) == (msg["id"], "v1", 1)
    host.user_resets()                                                   # Reset sends no event...
    assert win.ctl.submit("Explain this")
    assert wait_until(qapp, lambda: len(win.sent) == 2, 1)
    assert win.sent[-1][2]["selected"] is None                           # ...the fresh snapshot knows
    assert win.ctl.submit("What is the weather like?")                  # unrelated: sent at once, no snapshot
    assert host.snapshot_requests == 2 and win.sent[-1] == ("What is the weather like?", "", None)


def test_a_late_snapshot_is_discarded(qapp, win):
    msg = add_visual_message(win, fixture("orbit"))
    open_and_render(qapp, win, msg)
    host = win.stage.host
    host.user_changes(1.2, 1.4)
    assert win.ctl.context["gravity"] == 1.4
    host.snapshot_delay_ms = 2000
    assert win.ctl.submit("keep gravity, speed 1.1")
    assert not win.ctl.submit("speed 1.0")                               # one at a time
    assert wait_until(qapp, lambda: win.sent, 1.5)
    ctx = win.sent[-1][2]
    assert ctx["speed"] is None and ctx["gravity"] is None and ctx["selected"] is None   # spec values, not stale


def test_switching_conversations_closes_a_visual_from_another_one(qapp, win):
    msg = add_visual_message(win, fixture("graph"))
    open_and_render(qapp, win, msg)
    win.s.chat.new_conversation()
    assert not win.stage.graphic_visible
    assert wait_until(qapp, lambda: win.stage.owner is None, 2)
    assert win.ctl.context is None


def test_a_late_visual_of_an_older_reply_never_covers_the_newest_one(qapp, win):
    conv = win.s.chat.conversation
    first = add_visual_message(win, fixture("graph"))
    second = add_visual_message(win, fixture("chart"))
    open_and_render(qapp, win, second)                                    # the newest reply's visual
    win.s.chat.visual_ready.emit(conv.id, first["id"], False)              # an older reply's visual, late (auto)
    pump(qapp, 0.2)
    assert win.stage.owner["message_id"] == second["id"]
    # A new reply's visual replaces what is on screen even when it was not asked for explicitly: the
    # screen follows the conversation (a visual that stayed behind read as "it failed to update").
    third = add_visual_message(win, fixture("plot_line"))
    win.s.chat.visual_ready.emit(conv.id, third["id"], False)
    assert wait_until(qapp, lambda: win.stage.owner["message_id"] == third["id"], 2)
    assert win.stage.p.target == 1.0                                    # graphic to graphic: corner light stays
    win.s.chat.visual_ready.emit(conv.id, second["id"], True)            # explicit (the chip): always shown
    assert wait_until(qapp, lambda: win.stage.owner["message_id"] == second["id"], 2)


def test_hidden_stage_suspends_the_page(qapp, win):
    msg = add_visual_message(win, fixture("graph"))
    open_and_render(qapp, win, msg)
    win.w.show_page("settings", animated=False)
    pump(qapp, 0.1)
    assert win.stage.host.suspended
    win.w.show_page("home", animated=False)
    pump(qapp, 0.1)
    assert not win.stage.host.suspended and win.stage.graphic_visible


def test_highlights_follow_real_playback_only(qapp, win, monkeypatch):
    msg = add_visual_message(win, fixture("graph"))
    open_and_render(qapp, win, msg)
    host = win.stage.host
    conv = win.s.chat.conversation
    focus = conv.add("assistant", "It checks the request.", status="ok",
                     visual_focus={"message_id": msg["id"], "visual_id": "v1", "rev": 1, "item": "check"})
    win.ctl._on_message_added(focus)
    assert host.focused == ["check"]                                    # the item the follow-up was about
    reply = conv.add("assistant", "First the Question arrives. Later the Validation runs, then the Interactive view.",
                     status="ok")
    heard = {"at": 0}
    d = win.ctl.director
    monkeypatch.setattr(d, "utterance", SimpleNamespace(message_id=reply["id"], finished=False, started=True, paused=False))
    monkeypatch.setattr(d, "heard_until", lambda mid: heard["at"] if mid == reply["id"] else None)
    win.ctl._on_message_added(reply)
    win.ctl._advance_cues()
    assert host.focused == ["check"]                                    # nothing heard yet: no highlight
    heard["at"] = reply["content"].index("Question") + 3
    win.ctl._advance_cues()
    assert host.focused[-1] == "input"
    heard["at"] = reply["content"].index("Validation") + 3
    win.ctl._advance_cues()
    assert host.focused[-1] == "check"
    heard["at"] = len(reply["content"])
    win.ctl._advance_cues()
    assert host.focused[1:] == ["input", "check", "view"]               # once each, in spoken order


def test_what_is_written_while_arnold_speaks_lights_up_too(qapp, win, monkeypatch):
    msg = add_visual_message(win, fixture("graph"))
    open_and_render(qapp, win, msg)
    host, d = win.stage.host, win.ctl.director
    reply = win.s.chat.conversation.add("assistant", "First the Question arrives. ", status="ok")
    heard = {"at": len(reply["content"])}
    monkeypatch.setattr(d, "utterance", SimpleNamespace(message_id=reply["id"], finished=False, started=True, paused=False))
    monkeypatch.setattr(d, "heard_until", lambda mid: heard["at"])
    win.ctl._on_message_added(reply)
    win.ctl._advance_cues()
    assert host.focused == ["input"]
    reply["content"] += "Then the Validation runs."                      # the model was still writing
    win.ctl._advance_cues()
    assert host.focused == ["input"]                                      # not said yet, and nothing lights up twice
    heard["at"] = len(reply["content"])
    win.ctl._advance_cues()
    assert host.focused == ["input", "check"]


def test_what_the_answer_names_lights_up_every_time_it_is_named():
    from arnold.visual import story

    labels = [("Room thermostat", "t"), ("Boiler", "b"), ("Room sensor", "s"), ("Sala", "x")]
    text = "The thermostat asks the boiler for heat. The room warms up, the sensor says so, and the thermostat stops the boiler."
    loose = story.mentions(text, labels, loose=True)
    assert [i for _, i in loose] == ["t", "b", "s", "t", "b"]               # "room" belongs to two of them: it names neither
    assert all(text[at:].lower().startswith(("thermostat", "boiler", "sensor")) for at, _ in loose)
    assert [i for _, i in story.mentions(text, labels)] == ["b", "b"]       # strictly: whole names only
    assert story.mentions("boilers and boilermakers", [("Boiler", "b")]) == []


# -- storyboards: a board's panels follow the voice; history pages through the conversation --------------------
STORY_ANSWER = ("Productivity grew far faster than wages since 1970; by 2020 the gap was wide. "
                "The market share is split four ways, with A holding the most. "
                "In the space race, Sputnik flew in 1957, Gagarin in 1961 and Apollo landed in 1969. "
                "Key figures: revenue and users both grew.")


def test_story_anchors_follow_the_order_the_answer_talks_in():
    from arnold.visual import story

    board = fixture("board")
    offsets = story.anchors(STORY_ANSWER, board)
    assert offsets[0] == 0 and offsets == sorted(offsets) and len(set(offsets)) == 4
    assert STORY_ANSWER[offsets[1]:].startswith("The market share")
    assert STORY_ANSWER[offsets[2]:].startswith("In the space race")
    assert STORY_ANSWER[offsets[3]:].startswith("Key figures")
    assert story.panel_at(offsets, STORY_ANSWER.index("Gagarin")) == 2
    # no sign in the text: the panels still come in order, spread over the answer
    vague = "One. Two. Three. Four. Five. Six. Seven. Eight."
    spread = story.anchors(vague, board)
    assert spread[0] == 0 and spread == sorted(spread) and len(set(spread)) == 4


def _speaking_reply(win, monkeypatch, spec, text):
    conv = win.s.chat.conversation
    conv.add("user", "Tell me everything", status="ok")
    reply = conv.add("assistant", text, status="ok", visual={"id": "v1", "rev": 1, "spec": spec, "origin": "model"})
    heard = {"at": 0}
    d = win.ctl.director
    monkeypatch.setattr(d, "utterance", SimpleNamespace(message_id=reply["id"], finished=False, started=True, paused=False))
    monkeypatch.setattr(d, "heard_until", lambda mid: heard["at"] if mid == reply["id"] else None)
    return reply, heard


def test_a_spoken_board_turns_its_pages_with_the_voice(qapp, win, monkeypatch):
    reply, heard = _speaking_reply(win, monkeypatch, fixture("board"), STORY_ANSWER)
    open_and_render(qapp, win, reply)
    host = win.stage.host
    assert host.stories == [host.shown_revision]                       # opened one panel at a time
    for word, panel in (("market share", 1), ("Sputnik", 2), ("Key figures", 3)):
        heard["at"] = STORY_ANSWER.index(word) + 2
        win.ctl._advance_story()
        assert host.panels[-1] == panel, word
    assert host.panels == [1, 2, 3]                                     # each page once, in order


def test_the_user_takes_the_pages_and_the_voice_stops_turning_them(qapp, win, monkeypatch):
    reply, heard = _speaking_reply(win, monkeypatch, fixture("board"), STORY_ANSWER)
    open_and_render(qapp, win, reply)
    host = win.stage.host
    host.user_turns_page(3)
    heard["at"] = STORY_ANSWER.index("Sputnik")
    win.ctl._advance_story()
    assert host.panels == []                                            # the user's page stays


def test_a_board_that_is_not_being_spoken_shows_all_its_panels(qapp, win):
    msg = add_visual_message(win, fixture("board"), text=STORY_ANSWER)
    open_and_render(qapp, win, msg)
    host = win.stage.host
    assert host.stories == [] and host.panels == []


def test_the_page_pages_through_the_conversations_visuals(qapp, win):
    conv = win.s.chat.conversation
    first = add_visual_message(win, fixture("graph"))
    conv.add("assistant", "No picture here.", status="ok")
    second = conv.add("assistant", "And a chart.", status="ok",
                      visual={"id": "v2", "rev": 1, "spec": fixture("chart"), "origin": "model"})
    open_and_render(qapp, win, second)
    host = win.stage.host
    assert host.history[-1] == (1, 2)                                   # "2 / 2"
    host.user_asks_history(-1)
    assert wait_until(qapp, lambda: win.stage.owner and win.stage.owner["message_id"] == first["id"], 2)
    assert host.history[-1] == (0, 2) and win.sent == []                # no model involved
    host.user_asks_history(-1)                                          # nothing before the first
    pump(qapp, 0.2)
    assert win.stage.owner["message_id"] == first["id"]


def test_a_reply_offers_copy_and_repeat_on_hover(qapp, win):
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QEnterEvent, QGuiApplication

    conv = win.s.chat.conversation
    conv.add("user", "Hi", status="ok")
    reply = conv.add("assistant", "Hello **there**.\n[Screen shows a fake window]\nBye.", status="ok")
    pane = win.w.chat
    pane._rebuild()
    bubble = pane._bubbles[reply["id"]]
    assert bubble.tools is not None and not bubble.tools.isVisible()
    user_bubble = pane._bubbles[conv.messages[0]["id"]]
    assert user_bubble.tools is None                              # only Arnold's replies
    qapp.sendEvent(bubble, QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
    assert bubble.tools.isVisibleTo(bubble)
    bubble.btn_copy.click()
    copied = QGuiApplication.clipboard().text()
    assert "Hello **there**." in copied and "Screen shows" not in copied
    asked = []
    win.s.speech.replay = lambda mid: asked.append(mid) or True
    pane.repeat_requested.disconnect()
    pane.repeat_requested.connect(win.s.speech.replay)
    bubble.btn_repeat.click()
    assert asked == [reply["id"]]
    qapp.sendEvent(bubble, QEvent(QEvent.Type.Leave))
    assert not bubble.tools.isVisibleTo(bubble)


def test_narrowing_the_window_never_clips_the_chat(qapp, win):
    from arnold.ui.main_window import MIN_WINDOW_H, MIN_WINDOW_W

    conv = win.s.chat.conversation
    conv.add("user", "Hello Arnold, we are testing your capacity to generate diagrams and graphs through "
                     "your Visual Engine, so you can express your thoughts in a visual interactive manner.", status="ok")
    conv.add("assistant", "Sure, let's spin it up. " * 12, status="ok")
    pane = win.w.chat
    win.w.resize(1600, 900)
    win.w.open_chat()
    pane._rebuild()
    pump(qapp, 1.0)
    win.w.resize(200, 200)                                   # asks for less than the minimum
    pump(qapp, 1.0)
    assert (win.w.width(), win.w.height()) == (MIN_WINDOW_W, MIN_WINDOW_H)
    view = pane.transcript.viewport()
    assert pane.isVisible() and view.width() > 250
    assert pane.transcript.body.width() <= view.width()     # no column wider than what is shown
    for bubble in pane._bubbles.values():
        right = bubble.surface.mapTo(view, bubble.surface.rect().topRight()).x()
        assert right <= view.width(), bubble.role


def test_a_new_explicit_visual_never_leaves_the_old_one_standing_in(qapp, win):
    # Seen by the user: "it says it will draw a 3D visualization and then shows the same flowchart". While
    # a new visual asked for explicitly is drawn, the one on screen is not it, so it goes.
    msg = add_visual_message(win, fixture("graph"))
    open_and_render(qapp, win, msg)
    chat = win.s.chat
    chat._visual_job = {"message_id": "next", "first": False}             # an automatic visual: no reason to close
    chat.visual_busy.emit(True)
    assert win.stage.graphic_visible
    chat._visual_job = {"message_id": "next", "first": True}              # an explicit request, drawn first
    chat.visual_busy.emit(True)
    assert not win.stage.graphic_visible
    chat._visual_job = None
    chat.visual_busy.emit(False)


def test_a_new_visual_that_cannot_be_shown_closes_the_old_one_and_says_why(qapp, win):
    conv = win.s.chat.conversation
    first = add_visual_message(win, fixture("graph"))
    open_and_render(qapp, win, first)
    second = add_visual_message(win, fixture("chart"))
    win.stage.host.fail_next = "Unknown chart style"                     # rejected by the page itself
    assert win.ctl.open_message(second["id"])
    assert wait_until(qapp, lambda: not win.stage.graphic_visible, 2)
    notices = [m for m in conv.messages if m["role"] == "notice"]
    assert len(notices) == 1 and "Unknown chart style" in notices[0]["content"]
    open_and_render(qapp, win, first)                                    # an older visual still reopens
    win.stage.host.fail_next = "Broken"                                  # an older one that fails: the current stays
    assert win.ctl.open_message(first["id"]) is True
    pump(qapp, 0.2)
    assert win.stage.graphic_visible and len([m for m in conv.messages if m["role"] == "notice"]) == 1


def test_a_visual_asked_for_while_the_last_one_closes_still_appears(qapp, win):
    # An explicit request closes what is on screen; a template can be ready at once, before the close has
    # finished. The closed view is retired without taking the new one with it.
    first = add_visual_message(win, fixture("graph"))
    open_and_render(qapp, win, first)
    second = add_visual_message(win, fixture("chart"))
    host = win.stage.host
    host.auto_render = False
    win.stage.close_graphic()
    assert win.ctl.open_message(second["id"])                            # requested mid-close
    pump(qapp, 0.6)                                                      # the close has finished meanwhile
    assert win.stage.preparing and not host.suspended
    host.render(host.current_revision)
    assert wait_until(qapp, lambda: win.stage.graphic_visible, 2)
    assert win.stage.owner["message_id"] == second["id"]
    assert wait_until(qapp, lambda: host.opacity == 1.0, 2)
