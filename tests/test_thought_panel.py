"""The chain of thought in the window (0.64): the living map, code as code, the panel beside the stage.

Fixture evidence only: the thoughts are written by hand; no model runs."""
from __future__ import annotations

import math

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from arnold.core.mind import Mind, Trace
from arnold.ui import animated, codetext, motion
from arnold.ui.blocks import BlockView, split
from arnold.ui.codetext import CodeBlock, language, spans
from arnold.ui.mind_view import CALM_S, MindView
from helpers import pump, wait_until
from test_mind import THOUGHT, Clock, a_turn, told
from test_visual_ui import win  # noqa: F401 - fixture


@pytest.fixture
def hand(monkeypatch):
    """The time of everything that moves, turned by hand."""
    now = [500.0]
    monkeypatch.setattr(motion, "clock", lambda: now[0])
    return now


def play(view: MindView, hand: list, seconds: float) -> None:
    for _ in range(round(seconds * 60)):
        hand[0] += 1 / 60
        view._advance(hand[0], 1 / 60)


def shown(qapp, mind: Mind, size=(640, 420), deep=False, live=True) -> MindView:
    view = MindView(deep=deep)
    view.resize(*size)
    view.show()
    view._stop()
    view.show_mind(mind, live=live)
    view._stop()
    return view


# -- the map --------------------------------------------------------------------------------------------------------------------
def test_the_map_grows_with_the_thought_and_keeps_inside_its_frame(qapp, hand):
    clock = Clock()
    trace = Trace(clock)
    view = shown(qapp, Mind(trace))
    for at, kind, data in a_turn():
        clock.t = at
        trace.add(kind, **data)
        view.look()
        play(view, hand, 0.12)
    trace.done = True
    play(view, hand, 4)
    assert set(view.bodies) == set(view.mind.nodes) and not view.queue
    view._place(hand[0])
    for b in view.bodies.values():
        assert -2 <= b.sx - b.sr and b.sx + b.sr <= view.width() + 2 and -2 <= b.sy - b.sr and b.sy + b.sr <= view.height() + 2, b.node.label
    all_ = list(view.bodies.values())
    for i, a in enumerate(all_):
        for b in all_[i + 1:]:
            assert math.hypot(a.sx - b.sx, a.sy - b.sy) > 0.8 * (a.sr + b.sr), (a.node.label, b.node.label)    # none hides another
    question, answer = view.bodies["question"], view.bodies["answer"]
    assert question.sx < answer.sx                                                              # it reads from left to right
    view.close()


def test_in_a_tall_frame_the_way_goes_down(qapp, hand):
    _trace, mind, _b = told(a_turn())
    view = shown(qapp, Mind(_trace), size=(340, 640), live=False)
    view._place(hand[0])
    assert view.bodies["question"].sy < view.bodies["answer"].sy
    view.close()


def test_a_finished_map_comes_to_rest(qapp, hand):
    trace, _mind, _b = told(a_turn())
    view = shown(qapp, Mind(trace))
    play(view, hand, 3)
    assert view.life > 0.5
    play(view, hand, CALM_S + 5)
    hand[0] += 1 / 60
    assert view._advance(hand[0], 1 / 60) is False                                              # nothing left to draw: the clock stops
    view.close()


def test_a_hidden_map_does_not_run(qapp):
    trace, _mind, _b = told(a_turn())
    view = MindView()
    view.resize(400, 300)
    view.show_mind(Mind(trace))
    assert not view.running
    view.show()
    assert view.running
    view.hide()
    assert not view.running


def test_flat_and_deep_are_one_map(qapp, hand):
    trace, _mind, _b = told(a_turn())
    view = shown(qapp, Mind(trace))
    play(view, hand, 4)
    view._place(hand[0])
    flat = {k: b.near for k, b in view.bodies.items()}
    assert set(flat.values()) == {1.0}
    view.set_deep(True)
    play(view, hand, 0.1)
    assert 0 < view.flat < 1                                                                      # it unfolds, it does not jump
    play(view, hand, 3)
    view._place(hand[0])
    near = [b.near for b in view.bodies.values()]
    assert max(near) - min(near) > 0.05 and view.flat == 0.0
    yaw = view.yaw
    play(view, hand, 1)
    assert view.yaw > yaw                                                                         # it turns slowly by itself
    view.close()


def _mouse(view, what, pos, button=Qt.MouseButton.LeftButton, held=Qt.MouseButton.LeftButton) -> None:
    QApplication.sendEvent(view, QMouseEvent(what, QPointF(*pos), view.mapToGlobal(QPointF(*pos)), button, held, Qt.KeyboardModifier.NoModifier))


def test_wheel_zooms_at_the_pointer_and_a_drag_moves(qapp, hand):
    trace, _mind, _b = told(a_turn())
    view = shown(qapp, Mind(trace), live=False)
    zoom, at = view.zoom, (420.0, 150.0)
    world = (view.cx + (at[0] - view.width() / 2) / zoom, view.cy + (at[1] - view.height() / 2) / zoom)
    QApplication.sendEvent(view, QWheelEvent(QPointF(*at), view.mapToGlobal(QPointF(*at)), QPoint(), QPoint(0, 240), Qt.MouseButton.NoButton,
                                             Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
    assert view.zoom > zoom and view.mine
    assert (view.cx + (at[0] - view.width() / 2) / view.zoom, view.cy + (at[1] - view.height() / 2) / view.zoom) == pytest.approx(world)
    cx = view.cx
    empty = next((x, y) for x in range(5, 640, 9) for y in range(5, 420, 9) if view.at(QPointF(x, y)) is None)
    _mouse(view, QEvent.Type.MouseButtonPress, empty)
    _mouse(view, QEvent.Type.MouseMove, (empty[0] + 60, empty[1]))
    _mouse(view, QEvent.Type.MouseButtonRelease, (empty[0] + 60, empty[1]))
    assert view.cx < cx
    view.fit()
    assert not view.mine
    view.close()


def test_a_click_on_a_bubble_names_its_step_and_a_double_click_its_page(qapp, hand):
    trace, _mind, _b = told(a_turn())
    view = shown(qapp, Mind(trace), live=False)
    view._place(hand[0])
    picked, opened = [], []
    view.picked.connect(picked.append)
    view.opened.connect(opened.append)
    page = next(b for b in view.bodies.values() if b.node.kind == "article")
    pos = (page.sx, page.sy)
    _mouse(view, QEvent.Type.MouseButtonPress, pos)
    _mouse(view, QEvent.Type.MouseButtonRelease, pos)
    assert picked and trace.events[picked[0]].kind == "found" and view.chosen == page.node.id
    _mouse(view, QEvent.Type.MouseButtonDblClick, pos)
    assert opened == [page.node.url]
    assert "wikipedia" in view.told(page.node) or "britannica" in view.told(page.node)
    view.close()


def test_reduced_motion_shows_the_result_at_once(qapp, hand, monkeypatch):
    monkeypatch.setitem(animated._reduced, "value", True)
    trace, _mind, _b = told(a_turn())
    view = shown(qapp, Mind(trace))
    assert set(view.bodies) == set(view.mind.nodes) and not view.queue and not view.sparks
    assert all(b.size == 1.0 for b in view.bodies.values())
    hand[0] += 1 / 60
    for _ in range(4):
        view._advance(hand[0], 1 / 60)
    assert view.life < 1.0 and view._advance(hand[0], 1 / 60) in (False, True)
    view.close()


def test_a_tooltip_shows_text_as_text(qapp):
    from arnold.core.mind import Node

    assert "<img" not in MindView.told(Node("a", "idea", "<img src=x>", "<b>x</b>"))


# -- code ---------------------------------------------------------------------------------------------------------------------------
def parts(line: str, lang: str, state: int = 0) -> list[tuple[str, str]]:
    return [(line[a:a + n], what) for a, n, what in spans(line, language(lang), state)[0]]


def test_code_is_coloured_by_what_its_words_are():
    assert parts("def f(x): return 42  # why", "python") == [("def", "word"), ("f", "call"), ("return", "word"), ("42", "number"), ("# why", "comment")]
    assert ("'a # b'", "text") in parts("x = 'a # b'", "python")
    assert parts("SELECT name FROM t -- all", "sql") == [("SELECT", "word"), ("FROM", "word"), ("-- all", "comment")]
    assert parts('"a": "b"', "json") == [('"a"', "key"), ('"b"', "text")]
    assert parts("const n = 0x1F; // hex", "ts") == [("const", "word"), ("0x1F", "number"), ("// hex", "comment")]
    assert parts("whatever 12", "brainfuzz") == []


def test_what_is_open_at_the_end_of_a_line_goes_on_in_the_next():
    found, state = spans('x = """a', language("python"))
    assert state and spans('b""" + 1', language("python"), state) == ([(0, 4, "text"), (7, 1, "number")], 0)
    _f, state = spans("/* a", language("c"))
    assert spans("b */ int x;", language("c"), state)[0][0] == (0, 4, "comment")


def test_a_listing_that_grows_is_not_laid_out_again(qapp):
    block = CodeBlock("def f():", "py")
    block.resize(400, 200)
    assert block.name.text() == "Python"
    resets = []
    block.text.document().contentsChange.connect(lambda _p, removed, _a: resets.append(removed))
    block.set_code("def f():\n    return 1")
    assert block.text.toPlainText() == "def f():\n    return 1" and max(resets) == 0             # nothing was taken away
    tall = block.text.height()
    block.set_code("def f():\n    return 1\n    # more\n")
    assert block.text.height() > tall
    block._copy()
    assert QApplication.clipboard().text() == block.code


def test_a_long_listing_can_be_cut_short(qapp):
    block = CodeBlock("\n".join(f"x{i} = {i}" for i in range(40)), "python", limit=12, note="shown on the stage")
    assert block.text.document().blockCount() == 6 and "34 more lines" in block.more.text() and "stage" in block.more.text()
    assert block.code.count("\n") == 39


def test_a_text_is_split_into_paragraphs_and_listings():
    blocks = split(THOUGHT)
    assert [b.kind for b in blocks] == ["text", "code", "text"] and blocks[1].lang == "python"
    for b in blocks:
        assert THOUGHT[b.start:b.start + len(b.text)] == b.text                                     # each knows its place in the source
    assert split("```js\nlet a") == [split("```js\nlet a")[0]] and split("```js\nlet a")[0].text == "let a"       # still open: shown as it is
    assert split("") == []


def test_only_the_block_that_changed_is_touched(qapp):
    view = BlockView()
    long = ("A sentence that is long enough to count. " * 20 + "\n\n") * 4
    view.set_text(long)
    before = [w for _b, w in view.shown]
    touched = []
    for w in before:
        w.set_text = lambda _t, _open=False, w=w: touched.append(w)
    view.set_text(long + "And one more")
    assert len(before) > 2 and [w for _b, w in view.shown][:len(before) - 1] == before[:-1]
    assert set(touched) <= {before[-1]}
    view.set_text("short")
    assert len(view.shown) == 1


def test_a_star_between_numbers_is_a_product_not_italics():
    from arnold.ui.prose import ITALIC, inline

    assert [p.text for p in inline("180 + 2*24.9 - 4*40.6")] == ["180 + 2*24.9 - 4*40.6"]
    assert [p.text for p in inline("an *important* word") if p.marks & ITALIC] == ["important"]


# -- the panel in the window ------------------------------------------------------------------------------------------------------------
def begin(w, events: list, message_id: str = "m1") -> Trace:
    trace, _mind, _b = told(events)
    trace.message_id = message_id
    trace.done = events[-1][1] == "end"
    w.s.mind.traces[message_id] = trace
    w.s.mind.now = trace
    w.s.mind.began.emit(trace)
    w.s.mind.grew.emit(trace)
    return trace


def test_the_tab_opens_the_panel_beside_the_stage(qapp, win):  # noqa: F811
    w = win.w
    assert not w.side.is_open and w.think_tab.isVisible() and w.think_tab.x() == 0
    before = w.stage.width()
    QTest.mouseClick(w.think_tab, Qt.MouseButton.LeftButton, pos=QPoint(4, 40))
    assert wait_until(qapp, lambda: w.side.spring.at_rest and w.side.is_open, 3)
    assert w.thoughts.isVisible() and w.stage.width() < before and w.stage.width() >= 300
    assert w.think_tab.isChecked() and w.think_tab.x() == w.side.open_width() - 1
    assert win.s.config.get("ui.thoughts_open") is True
    w.toggle_thoughts()
    assert wait_until(qapp, lambda: w.side.spring.at_rest, 3)
    assert not w.thoughts.isVisible() and w.stage.width() == before


def test_the_panel_tells_a_turn_in_order(qapp, win):  # noqa: F811
    w = win.w
    w.side.set_open(True, animated=False)
    begin(w, a_turn())
    w.thoughts.refresh()
    titles = [p.title.text() for p in w.thoughts._passages.values()]
    assert titles == ["You asked", "Remembered", "Small 1.5B has a first guess", "Searches the web", "First take", "Found 2 pages", "Big 27B answers", "Thinks",
                      "Writes the answer", "Drew a visual", "Done in 8 s"] or titles[:9] == ["You asked", "Remembered", "Small 1.5B has a first guess", "Searches the web",
                                                                                            "First take", "Found 2 pages", "Big 27B answers", "Thinks", "Writes the answer"]
    thinks = next(p for p in w.thoughts._passages.values() if p.title.text() == "Thinks")
    assert [b.kind for b, _w in thinks.blocks.shown] == ["text", "code", "text"]
    assert wait_until(qapp, lambda: len(w.thoughts.view.bodies) > 5, 3)                             # and the map of the same turn


def test_speech_in_between_does_not_cut_a_thought_in_two(qapp, win):  # noqa: F811
    w = win.w
    w.side.set_open(True, animated=False)
    begin(w, [(0, "ask", dict(text="Why?", via="typed")), (0.1, "call", dict(who="core", name="Big", alone=False)), (1, "think", dict(text="Ice floats because ")),
              (1.2, "speak", dict(on=True)), (1.5, "think", dict(text="it is less dense.")), (2, "said", dict(text="Ice is ")), (2.1, "speak", dict(on=False)),
              (2.2, "said", dict(text="less dense.")), (3, "end", dict(status="ok"))])
    w.thoughts.refresh()
    titles = [p.title.text() for p in w.thoughts._passages.values()]
    assert titles.count("Thinks") == 1 and titles.count("Writes the answer") == 1
    thinks = next(p for p in w.thoughts._passages.values() if p.title.text() == "Thinks")
    assert thinks.blocks.raw == "Ice floats because it is less dense."
    assert next(p for p in w.thoughts._passages.values() if p.title.text() == "Writes the answer").text.text() == "4 words, in the chat."


def test_a_closed_panel_costs_nothing_and_catches_up(qapp, win):  # noqa: F811
    w = win.w
    begin(w, a_turn())
    pump(qapp, 0.2)
    assert not w.thoughts._passages and not w.thoughts.view.running and not w.thoughts._timer.isActive()
    w.side.set_open(True, animated=False)
    assert len(w.thoughts._passages) > 6


def test_older_thoughts_can_be_looked_at_and_a_new_turn_does_not_take_them_away(qapp, win):  # noqa: F811
    w = win.w
    w.side.set_open(True, animated=False)
    first = begin(w, a_turn(), "m1")
    second = begin(w, a_turn(), "m2")
    assert w.thoughts.trace is second and w.thoughts.older.isEnabled() and not w.thoughts.newer.isEnabled()
    w.thoughts.older.click()
    assert w.thoughts.trace is first
    begin(w, a_turn(), "m3")
    assert w.thoughts.trace is first                                                                  # somebody is reading it
    w.show_thoughts("m2")
    assert w.thoughts.trace is second


def test_text_and_map_side_by_side_and_escape_goes_back(qapp, win):  # noqa: F811
    w = win.w
    w.resize(1500, 860)
    w.side.set_open(True, animated=False)
    begin(w, a_turn())
    small = w.thoughts.map.width()
    w.thoughts.btn_wide.click()
    assert wait_until(qapp, lambda: w.side.spring.at_rest, 3)
    assert w.thoughts.width() == w.side.width() and w.thoughts.map.width() > small * 1.4
    assert w.thoughts.map.x() >= w.thoughts.scroll.geometry().right() - 1 and w.thoughts.grip.isHidden()
    w._escape()
    assert wait_until(qapp, lambda: w.side.spring.at_rest, 3)
    assert not w.thoughts.wide and w.side.is_open and w.stage.width() >= 300


def test_a_covered_stage_is_not_drawn_and_a_visual_gets_room(qapp, win):  # noqa: F811
    w = win.w
    w.resize(1500, 860)
    w.side.set_open(True, animated=False)
    w.stage.eye.on_turn(motion.clock(), "t")
    pump(qapp, 0.2)
    w.stage.paint_times.clear()
    pump(qapp, 0.3)
    assert len(w.stage.paint_times) > 2                                                                # the eye thinks: it moves
    w.thoughts.set_wide(True)
    assert wait_until(qapp, lambda: w.side.spring.at_rest, 3)
    pump(qapp, 0.1)
    w.stage.paint_times.clear()
    pump(qapp, 0.4)
    assert len(w.stage.paint_times) == 0
    w._on_visual_shown({})
    assert not w.thoughts.wide and w.side.is_open


def test_the_map_can_be_hidden_and_remembers_flat_or_deep(qapp, win):  # noqa: F811
    w = win.w
    w.side.set_open(True, animated=False)
    begin(w, a_turn())
    tall = w.thoughts.scroll.height()
    w.thoughts.btn_map.click()
    assert w.thoughts.map.isHidden() and w.thoughts.scroll.height() > tall and win.s.config.get("ui.thoughts_map") is False
    w.thoughts.btn_map.click()
    assert not w.thoughts.map.isHidden() and w.thoughts.view.bodies or w.thoughts.view.queue
    w.thoughts.switch.click()
    assert w.thoughts.view.deep and win.s.config.get("ui.thoughts_3d") is True


def test_a_reply_leads_to_its_thought(qapp, win):  # noqa: F811
    w = win.w
    message = win.s.chat.conversation.add("assistant", "Because of the drops.", status="ok")
    win.s.chat.message_added.emit(message)
    w.open_chat()
    bubble = w.chat._bubbles[message["id"]]
    assert not bubble.has_thoughts()
    trace = begin(w, a_turn(), message["id"])
    assert bubble.has_thoughts()
    bubble.btn_mind.click()
    assert w.side.is_open and w.thoughts.trace is trace


def test_the_visual_of_a_step_opens(qapp, win):  # noqa: F811
    w = win.w
    asked = []
    w.thoughts.show_visual.connect(lambda m, v: asked.append((m, v)))
    w._show_visual = lambda *a: None
    w.side.set_open(True, animated=False)
    begin(w, a_turn())
    step = next(p for p in w.thoughts._passages.values() if p.title.text() == "Drew a visual")
    step.text.linkActivated.emit("visual")
    assert asked == [("m1", "v1")]


def test_the_model_has_a_short_name(win):  # noqa: F811
    win.s.runtime.model = {"filename": "Qwen3.8-27B-IQ3_XXS.gguf", "repo_id": "x/y"}
    said = win.s.model_said("core")
    assert "27B" in said and "IQ3" not in said and ".gguf" not in said and len(said) <= 28
    win.s.runtime.model = None
    assert win.s.model_said("core") == ""


def test_colours_of_code_are_legible_on_their_ground():
    def light(c: str) -> float:
        v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    ground = light("#0B1016")
    for color in (*codetext.COLORS.values(), codetext.PLAIN):
        assert (light(color) + 0.05) / (ground + 0.05) >= 4.5, color
