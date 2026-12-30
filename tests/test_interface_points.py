"""The list of interface points of December 2026 (0.91): each was seen in a picture of a page, each has its check here."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QEnterEvent, QFontMetrics
from PySide6.QtWidgets import QListWidget, QWidget

from arnold.ui import floating_chat, lists, meters, palette, theme, visual_sketch
from arnold.ui.chat_page import SHORT
from helpers import pump, wait_until
from test_mind import a_turn
from test_thought_panel import begin
from test_visual_host import env, js, show  # noqa: F401 - env is a fixture
from test_visual_ui import win  # noqa: F401 - fixture

SIZES = ((960, 620), (1600, 900))


def things(desk: QWidget, but: QWidget) -> list[QWidget]:
    """Everything one can read or press on a page: the widgets that hold no others."""
    return [w for w in desk.findChildren(QWidget) if w.isVisible() and not w.visibleRegion().isEmpty() and w is not but
            and not but.isAncestorOf(w) and not any(c.isVisible() for c in w.findChildren(QWidget))]


@pytest.mark.parametrize("size", SIZES)
def test_the_chat_button_at_rest_covers_nothing_on_any_page(qapp, win, size):  # noqa: F811
    w = win.w
    w.resize(*size)
    for name in w.pages:
        if name in ("home", "chat"):
            continue
        w.show_page(name, animated=False)
        pump(qapp, 0.05)
        place = w.bubble.geometry()
        assert place.left() == w.desk.width() - floating_chat.PEEK and place.bottom() < w.desk.height()
        for thing in things(w.desk, w.bubble):
            seen = thing.visibleRegion().boundingRect().translated(thing.mapTo(w.desk, QPoint(0, 0)))
            assert not seen.intersects(place), (name, type(thing).__name__, seen, place)


def test_the_chat_button_comes_out_for_the_pointer_and_stays_while_its_chat_is_open(qapp, win):  # noqa: F811
    w = win.w
    w.show_page("logs", animated=False)
    pump(qapp, 0.05)
    rest, whole = w.desk.width() - floating_chat.PEEK, w.desk.width() - floating_chat.BUBBLE
    at = QPointF(5, 20)
    qapp.sendEvent(w.bubble, QEnterEvent(at, at, at))
    assert wait_until(qapp, lambda: w.bubble.x() == whole, 2)
    w.bubble.click()
    qapp.sendEvent(w.bubble, QEvent(QEvent.Type.Leave))
    pump(qapp, 0.4)
    assert w.float_chat.is_open and w.bubble.x() == whole
    w.bubble.click()
    assert wait_until(qapp, lambda: w.bubble.x() == rest, 2)


def test_a_list_breaks_lines_between_words(qapp):
    text = "No memories yet: tell Arnold about yourself (my name is so and so)."
    fm = QFontMetrics(theme.ui_font(theme.BODY))
    assert not lists._wrap(fm, text, 200) & Qt.TextFlag.TextWrapAnywhere
    assert lists._wrap(fm, "C:/" + "a_very_long_folder/" * 12, 200) & Qt.TextFlag.TextWrapAnywhere      # (a path has no other place)


def test_an_empty_list_shows_no_scroll_bar(qapp, win):  # noqa: F811
    w = win.w
    w.resize(960, 620)
    w.show_page("memory", animated=False)
    pump(qapp, 0.1)
    for one in (w.memory.rules, w.memory.memories):
        assert one.count() == 1 and not one.verticalScrollBar().isVisible()
        assert one.visualItemRect(one.item(0)).height() <= one.viewport().height()             # and its sentence is there whole
    many = QListWidget()
    lists.nothing_to_scroll(many, False)
    assert many.verticalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAsNeeded


def test_no_bubble_of_the_map_lies_under_its_switch(qapp, win):  # noqa: F811
    w = win.w
    w.resize(960, 620)
    w.side.set_open(True, animated=False)
    begin(w, a_turn())
    view, switch = w.thoughts.view, w.thoughts.switch

    def free() -> bool:
        under = switch.geometry()
        return bool(view.bodies) and not view.queue and not any(
            b.sx + b.sr > under.left() and b.sx - b.sr < under.right() and b.sy - b.sr < under.bottom() for b in view.bodies.values())

    assert view.pad[1] >= switch.geometry().bottom()
    pump(qapp, 3.0)
    assert wait_until(qapp, free, 4)


def test_without_a_model_the_box_says_so_in_words_that_fit(qapp, win):  # noqa: F811
    box = win.w.chat.selector
    assert box.itemText(0) == "Disabled (no model)" and box.itemData(0, SHORT) == "No model"


@pytest.mark.parametrize("size", SIZES)
def test_the_two_password_fields_keep_their_distance(qapp, win, size):  # noqa: F811
    w = win.w
    w.resize(*size)
    w.show_page("vault", animated=False)
    pump(qapp, 0.1)
    page = w.vault
    assert page.repeat.isVisible() and page.repeat.y() - page.password.geometry().bottom() > 8
    assert page.lock_hint.y() - page.repeat.geometry().bottom() > 8 and page.btn_unlock.geometry().bottom() == page.repeat.geometry().bottom()


def test_only_the_page_you_are_on_is_lit(qapp, win):  # noqa: F811
    w = win.w
    for name in ("memory", "vault"):
        w.show_page(name, animated=False)
        assert [k for k, b in w.rail.buttons.items() if b.anim.value("checked") > 0] == [name]      # at once, before any frame


# -- the colours of charts ---------------------------------------------------------------------------------------------
def test_charts_have_the_applications_own_colours_everywhere():
    code = (Path(visual_sketch.__file__).parents[1] / "visual" / "web" / "core.js").read_text(encoding="utf-8")
    page = re.findall(r"#[0-9a-f]{6}", re.search(r"AV\.PALETTE = \[(.*?)\]", code).group(1))
    assert [c.upper() for c in page] == list(palette.CHART) == list(visual_sketch.PALETTE) == list(meters.PART_COLORS.values())[:8]


def test_the_colours_of_charts_can_be_told_apart():
    c = palette.CHART
    first, beside = palette.apart(c[:4]), [palette.apart(pair) for pair in zip(c, c[1:])]
    assert first[0] >= 15 and first[1] >= 10                              # any two of the first four, for every eye
    assert min(p[0] for p in beside) >= 15 and min(p[1] for p in beside) >= 10
    assert min(palette.contrast(x, "#080b0f") for x in c) >= 4
    inks = (meters.CPU_INK, meters.GPU_INK)
    assert min(palette.apart([ink, x])[0] for ink in inks for x in c) >= 11      # processor and card are never taken for a part


def test_the_names_on_a_timeline_stay_on_the_page(qapp, env):  # noqa: F811
    host, log = env[0], env[1]
    events = [{"date": f"2026-{m:02d}-{d:02d}", "label": name, "detail": "."} for m, d, name in
              ((1, 1, "The start"), *((12, 20 + i // 2, f"Quite a long name, no. {i}") for i in range(17)))]
    show(qapp, host, log, {"version": 2, "kind": "timeline", "title": "T", "summary": "S", "events": events})
    pump(qapp, 0.8)
    got = js(qapp, host, """JSON.stringify((function(){var r=document.querySelector('.av-time-roll').getBoundingClientRect();
        return [...document.querySelectorAll('.av-event.strip')].map(function(b){var q=b.getBoundingClientRect(),
        d=b.querySelector('i').getBoundingClientRect(); return [q.left-r.left, r.right-q.right, d.left-q.left]})})())""")
    import json

    rows = json.loads(got)
    assert len(rows) == 18 and all(left >= 0 and right >= 0 for left, right, _ in rows), rows
    assert any(dot > 40 for *_, dot in rows)                              # (where it has to, a name stands at the left of its dot)
