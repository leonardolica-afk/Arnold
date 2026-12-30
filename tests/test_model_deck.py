"""Models as cards: four arrangements, gliding between them, painted by one surface that is idle at rest."""
import pytest
from helpers import pump, wait_until
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from test_monitor_panel import window  # noqa: F401 - the window fixture

from arnold.models import fit
from arnold.ui import brands, model_deck as D
from arnold.ui.animated import reduced_motion, set_reduced_motion


def view(i, **more):
    ident = f"maker/Qwen3-{i}B-GGUF"
    return {"name": f"Qwen3-{i}B", "model": {"id": ident}, "installed": False, "verdict": {"label": "Fully Supported", "color": "#00FF88", "why": "It fits.", "tier": "full"},
            "cat": "conversational", "cat_label": "Conversational", "cat_color": fit.CATEGORIES[next(iter(fit.CATEGORIES))][1], "speed": 20.0, "speed_how": "", "active": False,
            "ready": False, "quant": "", "size": 5e9, "key": "", "params": i * 1e9, "estimated_at": "Q4_K_M", "downloads": 1000, "on_disk": False, "tested": None, **more}


@pytest.fixture
def deck(qapp):
    was = reduced_motion()
    set_reduced_motion(False)
    d = D.ModelDeck()
    d.resize(900, 520)
    d.set_views([view(i) for i in range(1, 31)], animate=False)
    d.show()
    pump(qapp, 0.05)
    yield d
    set_reduced_motion(was)
    d.close()


# -- where the cards go -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("width", [240, 500, 760, 1200, 2400])
def test_no_arrangement_overlaps_or_leaves_its_width(width):
    for rects, tall in (D.grid(width, 23), D.rows(width, 23), D.hero(width, 500, 23)[1:]):
        assert len(rects) == 23
        for i, a in enumerate(rects):
            assert a.left() >= -0.01 and a.right() <= width + 0.01 and a.bottom() <= tall + 0.01
            assert not any(a.adjusted(0.5, 0.5, -0.5, -0.5).intersects(b) for b in rects[i + 1:])


def test_columns_follow_the_width_and_the_carousel_has_one_in_front():
    assert [D.columns(w) for w in (100, 236, 485, 486, 1200)] == [1, 1, 1, 2, 4]
    around = D.fan(900, 500, 5, 2.0)
    assert around[2][1] == 1.0 and around[2][0].center().x() == 450 and max(r.width() for r, _ in around) == around[2][0].width()
    assert D.fan(900, 190, 1, 0)[0][0].bottom() <= 190                        # a low window


# -- moving ---------------------------------------------------------------------------------------------------------------
def test_a_change_of_columns_glides_and_a_change_of_width_alone_does_not(qapp, deck):
    before = deck.rect_of(4)
    deck.resize(880, 520)
    assert deck._cols == 3 and not deck.anim.track("go").active(D.motion.clock())
    deck.resize(1300, 520)
    assert deck._cols == 5
    now = deck.rect_of(4)
    assert abs(now.y() - before.y()) < 60 and deck._targets()[4].y() == 0     # still near where it was, on its way to the first line
    assert wait_until(qapp, lambda: deck.anim._token is None, 3)
    assert deck.rect_of(4) == deck._targets()[4]


def test_every_view_shows_the_same_models_and_comes_to_rest(qapp, deck):
    for mode in ("carousel", "hero", "list", "grid"):
        deck.set_mode(mode)
        assert deck.count() == 30
        assert wait_until(qapp, lambda: deck.anim._token is None, 3), mode
        assert deck.placed() == deck._targets()
        assert not deck.grab().isNull()


def test_with_reduced_motion_everything_is_there_at_once(qapp, deck):
    set_reduced_motion(True)
    deck.set_mode("list")
    assert deck.placed() == deck._targets()


def test_filtering_keeps_the_cards_that_stay(qapp, deck):
    old = deck.rect_of(5)
    deck.set_views([view(6), view(9)])
    assert deck.count() == 2 and (deck.rect_of(0).topLeft() - old.topLeft()).manhattanLength() < 40
    deck.set_views([])
    deck.say("Nothing here")
    assert not deck.grab().isNull() and deck.hit(QPointF(5, 5)) == -1


def test_only_what_is_in_sight_is_painted(qapp, deck):
    drawn = []
    real = deck._card
    deck._card = lambda *a: (drawn.append(a[1].ident), real(*a))
    pump(qapp, 0.6)
    drawn.clear()
    deck.canvas.repaint()
    assert 9 <= len(drawn) <= 12                                              # of thirty


# -- choosing -----------------------------------------------------------------------------------------------------------------
def test_a_card_in_front_opens_and_one_beside_it_comes_to_the_front(qapp, deck):
    opened = []
    deck.clicked.connect(lambda m: opened.append(m["id"]))
    deck.set_mode("carousel")
    wait_until(qapp, lambda: deck.anim._token is None, 3)
    beside = deck.rect_of(1)
    QTest.mouseClick(deck.canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(int(beside.right()) - 8, int(beside.center().y())))
    assert deck.at == 1 and not opened
    wait_until(qapp, lambda: deck.anim._token is None, 3)
    QTest.mouseClick(deck.canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, deck.rect_of(1).center().toPoint())
    assert opened == ["maker/Qwen3-2B-GGUF"]


def test_a_card_shows_the_colour_of_its_kind(qapp):
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor, QImage, QPainter

    from arnold.ui.model_deck import ModelDeck

    seen = {}
    for kind in ("", *(color for _t, color in fit.CATEGORIES.values())):
        pic = QImage(200, 120, QImage.Format.Format_RGB32)
        p = QPainter(pic)
        ModelDeck._plate(p, QRectF(0, 0, 200, 120), 0.0, False, tint=kind)
        p.end()
        seen[kind] = QColor(pic.pixel(14, 14))
    plain = seen.pop("")
    assert len({c.name() for c in seen.values()}) == len(fit.CATEGORIES) and plain.name() == "#0c1116"
    for kind, c in seen.items():                                                     # towards its colour, and still a dark ground for the words
        assert all(abs(getattr(c, k)() - getattr(plain, k)()) < 45 for k in ("red", "green", "blue")) and c.lightness() < 45, kind


def test_the_keyboard_walks_and_opens(qapp, deck):
    opened = []
    deck.clicked.connect(lambda m: opened.append(m["id"]))
    for key in (Qt.Key.Key_Right, Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Return):
        QTest.keyClick(deck.canvas, key)
    assert deck.at == 3 and opened == ["maker/Qwen3-4B-GGUF"]


def test_one_choice_for_both_pages_and_it_is_kept(qapp, window):
    win = window
    services = win.s
    mine, found = win.models.library_view, win.models
    mine.switch.buttons["hero"].click()
    assert services.config.get("ui.models_view") == "hero" and mine.deck.mode == found.results.mode == "hero"
    assert found.switch.buttons["hero"].isChecked() and not found.switch.buttons["grid"].isChecked()


# -- logos -----------------------------------------------------------------------------------------------------------------------
def test_every_rule_has_its_logo_and_every_logo_its_rule(qapp):
    named = {r[0] for r in brands._RULES}
    assert named == {p.stem for p in brands.ASSETS.glob("*.svg")}
    assert all(brands.logo_pixmap(n, 24) is not None for n in named)
    assert brands.letter_for({"id": "openbmb/MiniCPM-V-4-gguf"}) == "M"
