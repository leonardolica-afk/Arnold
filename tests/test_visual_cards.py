"""The visuals of a reply as cards: miniatures, several per reply, a board's views, what is on screen, what is on its way."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QVBoxLayout, QWidget

from arnold.ui import visual_sketch as sketch
from arnold.ui.animated import driver
from arnold.ui.visual_cards import VisualStrip
from arnold.visual import catalog, labs
from helpers import pump, wait_until
from test_visual_ui import add_visual_message, fixture, open_and_render, win  # noqa: F401 (the window fixture)

FIXTURES = sorted(p.stem for p in (Path(__file__).parent / "fixtures" / "visual").glob("*.json"))


def painted(spec) -> tuple[bool, set]:
    """Whether the miniature was drawn, and where its pixels are (in a 90 x 60 image, asked for at 20,10 50x40)."""
    img = QImage(90, 60, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    ok = sketch.paint(p, QRectF(20, 10, 50, 40), spec)
    p.end()
    return ok, {(x, y) for x in range(90) for y in range(60) if img.pixelColor(x, y).alpha() > 8}


# -- miniatures ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", FIXTURES)
def test_every_kind_of_visual_has_a_miniature_inside_its_frame(qapp, name):
    ok, pixels = painted(fixture(name))
    assert ok and len(pixels) > 20
    assert all(16 <= x <= 73 and 6 <= y <= 53 for x, y in pixels)


def test_every_lab_has_one_too(qapp):
    for lab_id in labs.by_id():
        ok, pixels = painted(labs.spec_for(lab_id))
        assert ok and len(pixels) > 20 and all(16 <= x <= 73 and 6 <= y <= 53 for x, y in pixels), lab_id


def test_a_miniature_is_drawn_from_the_data(qapp):
    low, high = fixture("plot_bar"), fixture("plot_bar")
    high["series"][0]["values"] = list(reversed(high["series"][0]["values"]))
    assert painted(low)[1] != painted(high)[1]


@pytest.mark.parametrize("spec", [None, {}, {"kind": "plot", "chart": "bar"}, {"kind": "calendar", "month": "soon"}, {"kind": "graph"},
                                  {"kind": "something new"}])
def test_what_cannot_be_sketched_gets_a_plain_glyph(qapp, spec):
    ok, pixels = painted(spec)
    assert not ok and pixels


def test_every_kind_has_a_name_in_both_languages(qapp):
    for name in FIXTURES:
        spec = fixture(name)
        assert sketch.name(spec, "en") not in ("", "Visual"), name
    assert sketch.name(fixture("calendar"), "pt") == "Calendário"
    assert [t for t in catalog.CATALOG if sketch.type_name(t) in ("", "Visual")] == []
    assert sketch.type_name("flowchart") == "Flow chart" and sketch.type_name("") == ""


# -- the cards -----------------------------------------------------------------------------------------
def record(vid: str, name: str, rev: int = 1) -> dict:
    return {"id": vid, "rev": rev, "spec": fixture(name)}


@pytest.fixture
def strip(qapp):
    reply = QWidget()
    reply.resize(420, 400)
    s = VisualStrip()
    s.opens = []
    s.opened.connect(lambda vid, panel: s.opens.append((vid, panel)))
    QVBoxLayout(reply).addWidget(s)
    reply.show()
    yield s
    reply.close()
    reply.deleteLater()


def test_one_card_per_visual_and_unchanged_ones_stay(qapp, strip):
    first, second = record("a", "chart"), record("b", "timeline")
    strip.set_visuals([first])
    card = strip.cards["a"]
    strip.set_visuals([first, second])
    assert list(strip.cards) == ["a", "b"] and strip.cards["a"] is card
    better = dict(first, rev=2, spec=fixture("graph"))
    strip.set_visuals([better, second])
    assert strip.cards["a"] is not card and strip.cards["a"].title == fixture("graph")["title"]
    assert strip.box.indexOf(strip.cards["a"]) < strip.box.indexOf(strip.cards["b"])       # it kept its place
    strip.set_visuals([])
    assert not strip.cards and strip.isHidden()


def test_a_click_or_a_key_asks_for_the_visual(qapp, strip):
    strip.set_visuals([record("a", "chart"), record("b", "timeline")])
    pump(qapp, 0.05)
    QTest.mouseClick(strip.cards["b"], Qt.MouseButton.LeftButton)
    QTest.keyClick(strip.cards["a"], Qt.Key.Key_Return)
    assert strip.opens == [("b", -1), ("a", -1)]


def test_a_board_shows_its_views_and_each_can_be_opened(qapp, strip):
    strip.set_visuals([record("a", "board")])
    pump(qapp, 0.05)
    card, n = strip.cards["a"], len(fixture("board")["panels"])
    assert len(card.panels) == n and f"{n} views" in card.meta
    rects = card._strip()
    assert all(r.width() > 40 and card.rect().contains(r.toRect()) for r in rects)
    QTest.mouseClick(card, Qt.MouseButton.LeftButton, pos=rects[1].center().toPoint())
    QTest.mouseClick(card, Qt.MouseButton.LeftButton, pos=QPoint(40, 14))                  # its title: the board
    assert strip.opens == [("a", 1), ("a", -1)]


def test_the_card_of_the_visual_on_screen_says_so(qapp, strip):
    strip.set_visuals([record("a", "chart"), record("b", "timeline")])
    strip.set_on_screen("b")
    assert "on screen" in strip.cards["b"].meta and "on screen" not in strip.cards["a"].meta
    strip.set_visuals([record("a", "chart"), record("b", "timeline", rev=2)])              # a new version of it
    assert strip.cards["b"].on_screen
    strip.set_on_screen("")
    assert not any(c.on_screen for c in strip.cards.values())


def test_a_visual_on_its_way_has_a_card_that_rests_when_hidden(qapp, strip):
    assert strip.isHidden()
    strip.set_pending("Drawing a visual…", "Flow chart")
    pump(qapp, 0.1)
    card = strip.pending
    assert strip.isVisible() and "Flow chart" in card.text() and card._token is not None
    strip.set_pending("Drawing a visual…", "Timeline")
    assert strip.pending is card and "Timeline" in card.text()
    strip.hide()
    assert card._token is None                                                             # nothing moves unseen
    strip.show()
    assert card._token is not None
    strip.set_pending()
    assert strip.pending is None and card._token is None and strip.isHidden()
    assert wait_until(qapp, lambda: not driver().running, 2)


# -- in the window -------------------------------------------------------------------------------------
def test_the_stage_and_the_cards_agree(qapp, win):  # noqa: F811
    msg = add_visual_message(win, fixture("chart"))
    msg["visuals"] = [{"id": "v2", "rev": 1, "spec": fixture("timeline"), "origin": "model"},
                      {"id": "v3", "rev": 1, "spec": fixture("board"), "origin": "model"}]
    win.s.chat.conversation_changed.emit()
    pump(qapp, 0.2)
    cards = win.w.chat._bubbles[msg["id"]].visuals.cards
    assert list(cards) == ["v1", "v2", "v3"] and not any(c.on_screen for c in cards.values())
    open_and_render(qapp, win, msg)
    assert cards["v1"].on_screen
    QTest.mouseClick(cards["v2"], Qt.MouseButton.LeftButton)
    win.stage.host.render(win.stage.host.current_revision)
    assert wait_until(qapp, lambda: win.ctl.on_screen() == (msg["id"], "v2"), 2)
    assert cards["v2"].on_screen and not cards["v1"].on_screen
    QTest.mouseClick(cards["v3"], Qt.MouseButton.LeftButton, pos=cards["v3"]._strip()[1].center().toPoint())
    win.stage.host.render(win.stage.host.current_revision)
    assert wait_until(qapp, lambda: cards["v3"].on_screen, 2) and cards["v3"].panel == 1
    win.stage.close_graphic()
    assert wait_until(qapp, lambda: not any(c.on_screen for c in cards.values()), 2)


def test_a_transcript_rebuilt_while_a_visual_is_shown_keeps_its_card_lit(qapp, win):  # noqa: F811
    msg = add_visual_message(win, fixture("chart"))
    win.s.chat.conversation_changed.emit()
    pump(qapp, 0.1)
    open_and_render(qapp, win, msg)
    win.w.chat._rebuild()
    assert win.w.chat._bubbles[msg["id"]].visuals.cards["v1"].on_screen


def test_an_older_diagram_block_has_a_card(qapp, win):  # noqa: F811
    text = 'Here.\n```diagram\n{"title": "Plan", "root": "Me", "branches": ["A", "B"]}\n```'
    msg = win.s.chat.conversation.add("assistant", text, status="ok")
    win.w.chat._add_message(msg, scroll=False, animate=False)
    card = win.w.chat._bubbles[msg["id"]].visuals.cards["legacy"]
    assert card.title == "Plan"
    QTest.mouseClick(card, Qt.MouseButton.LeftButton)
    assert wait_until(qapp, lambda: win.stage.graphic_visible, 2) and win.stage.owner["message_id"] == msg["id"]


def test_the_card_says_what_is_being_drawn(qapp, win):  # noqa: F811
    from arnold.visual import planner

    msg = win.s.chat.conversation.add("assistant", "Here is the idea.", status="ok")
    win.w.chat._add_message(msg, scroll=False, animate=False)
    win.s.chat._visual_job = {"message_id": msg["id"], "plan": planner.Plan(action="pass", panels=[("timeline", "")])}
    win.s.chat.visual_busy.emit(True)
    strip = win.w.chat._bubbles[msg["id"]].visuals
    assert "Timeline" in strip.pending.text()
    win.s.chat._visual_job = None
    win.s.chat.visual_busy.emit(False)
    assert strip.pending is None
    win.s.chat._illustrating = msg["id"]
    win.s.chat.visual_busy.emit(True)
    assert "pictures" in strip.pending.text()
    win.s.chat._illustrating = ""
    win.s.chat.visual_busy.emit(False)


def test_miniature_fixtures_are_the_ones_the_page_uses():
    assert len(FIXTURES) >= 60 and all(json.loads((Path(__file__).parent / "fixtures" / "visual" / f"{n}.json").read_text(encoding="utf-8"))
                                       for n in FIXTURES)
