"""The library: every type Arnold can draw has a shelf, a name, a valid example and a miniature; the page opens it."""
import re

import pytest
from helpers import pump
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter

from arnold.ui import visual_sketch
from arnold.visual import catalog, charts, labs, library
from arnold.visual.spec import checked_proposal

ITEMS = library.items()


def test_everything_arnold_can_draw_is_on_a_shelf():
    ids = [i.id for i in ITEMS]
    assert len(ids) == len(set(ids)) == len(catalog.CATALOG) - 1 + len(labs.LABS)
    assert set(library._examples()) == set(library.drawn_types()) == set(library._SHELF)      # a new type: a shelf, then scripts/build_visual_library.py
    assert all(i.name and i.use and library.find(shelf=i.shelf) for i in ITEMS)


@pytest.mark.parametrize("item", ITEMS, ids=lambda i: i.id)
def test_every_example_is_valid_and_owns_up_to_made_up_figures(qapp, item):
    spec = checked_proposal(library.spec(item.id))
    if not item.id.startswith("lab:"):
        assert catalog.CATALOG[item.id]["kind"] == spec["kind"]
        said = f"{spec.get('source', '')} {spec['summary']}".lower()
        assert spec["kind"] not in ("plot", "map", "stats") or item.id == "function" or "not real" in said
        assert "fixture" not in said
    image = QImage(200, 100, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    assert visual_sketch.paint(p, QRectF(8, 8, 184, 84), spec), "no miniature"
    p.end()


@pytest.mark.parametrize("item", [i for i in ITEMS if i.id in charts.CHARTS], ids=lambda i: i.id)
def test_the_offered_question_names_the_chart_it_stands_under(item):
    assert re.search(charts.CHARTS[item.id]["named"], item.ask, re.I), item.ask


def test_searching_by_name_use_and_other_names():
    assert "sankey" in [i.id for i in library.find("flows energy")]
    assert [i.id for i in library.find("pirulito")] == ["lollipop"]
    assert library.find("nothing at all like this") == [] and {i.shelf for i in library.find(shelf="maps")} == {"maps"}


# -- the page ---------------------------------------------------------------------------------------------------------
from test_monitor_panel import window  # noqa: E402,F401 - the window fixture


def test_the_page_filters_opens_and_asks(qapp, window, monkeypatch):
    win, page = window, window.library
    shown = []
    monkeypatch.setattr(win.stage, "show_visual", lambda spec, owner: shown.append((spec["kind"], owner["visual_id"])) or True)
    win.show_page("library", animated=False)
    pump(qapp, 0.05)
    assert page.deck.count() == len(ITEMS)
    page.show_shelf("maps")
    assert [c.ident for c in page.deck.cards] == ["map", "tile_map", "globe"] and "3 kinds" in page.count.text()
    page.deck.clicked.emit(page.deck.cards[2].view["model"])
    assert shown == [("globe", "library-globe")] and win.rail.current == "home"
    page.deck.asked.emit(page.deck.cards[0].item.ask)
    assert win.chat.input.toPlainText() == "Show me a map of "


def test_the_corner_of_a_card_asks_instead_of_opening(qapp, window):
    from PySide6.QtTest import QTest

    win, page = window, window.library
    win.show_page("library", animated=False)
    page.show_shelf("maps")
    pump(qapp, 0.6)
    deck, asked, opened = page.deck, [], []
    deck.asked.connect(asked.append)
    deck.clicked.connect(opened.append)
    r = deck.rect_of(1)
    QTest.mouseClick(deck.canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, deck._ask_box(r).center().toPoint())
    assert asked and not opened and not deck.grab().isNull()
