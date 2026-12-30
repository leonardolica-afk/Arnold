"""0.94: the map of the notes is alive while nothing happens and costs little; names leave a crowd; its height is the owner's."""
import pytest
from helpers import pump, wait_until
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from arnold.ui import animated
from arnold.ui import knowledge_graph as KG
from arnold.ui import knowledge_page as KP
from test_knowledge import folder  # noqa: F401 - the made-up vault
from test_knowledge_page import mapped, page  # noqa: F401 - fixture


@pytest.fixture
def alive(qapp, page, monkeypatch):  # noqa: F811
    monkeypatch.setattr(KG.GraphView, "_seen_now", lambda self: self.isVisible() and not getattr(self, "away", False))
    animated.set_reduced_motion(False)
    mapped(qapp, page)
    assert wait_until(qapp, lambda: page.map._life >= 1.0, 6)
    yield page.map


def off(m):
    return max(abs(m.at(i).x() - m._rest(i).x()) + abs(m.at(i).y() - m._rest(i).y()) for i in range(len(m.spots)))


def test_the_dots_drift_around_their_places(qapp, alive):
    m = alive
    first, places = [m.at(i) for i in range(len(m.spots))], list(m.spots)
    pump(qapp, 1.2)
    assert any((a - m.at(i)).manhattanLength() > 0.3 for i, a in enumerate(first))
    assert m.spots == places and off(m) < 16                                   # near them, and the places themselves stay
    for i in range(len(m.spots)):
        assert m.hit(m.at(i)) == i                                             # one hits what one sees


def test_what_stands_still_is_drawn_once(qapp, alive, monkeypatch):
    m, drawn = alive, []
    assert wait_until(qapp, lambda: m.anim._token is None, 4)
    pump(qapp, 0.3)
    was = KG.GraphView._labels
    monkeypatch.setattr(KG.GraphView, "_labels", lambda self, *a, **k: (drawn.append(1), was(self, *a, **k)))
    t = m._t
    pump(qapp, 0.8)
    assert m._t > t + 0.4 and not drawn                                        # it moved, and no name was written again
    m.choose("Food.md")
    pump(qapp, 0.2)
    assert drawn


@pytest.mark.parametrize("why", ["away", "reduced", "switched off", "hidden"])
def test_nothing_is_drawn_when_nobody_looks_or_it_is_not_wanted(qapp, alive, why):
    m = alive
    if why == "away":
        m.away = True
    elif why == "reduced":
        animated.set_reduced_motion(True)
    elif why == "switched off":
        m.set_look({**m.look, "alive": False})
    else:
        m.hide()
    try:
        assert wait_until(qapp, lambda: m._beats is None and m.anim._token is None, 4)
        t = m._t
        pump(qapp, 0.2)
        assert m._t == t
        if why in ("reduced", "switched off"):
            assert off(m) == 0.0                                               # every dot is at its place
    finally:
        animated.set_reduced_motion(False)
    if why == "away":
        m.away = False
        m._front()
        assert wait_until(qapp, lambda: m._t > t, 2)                           # and it goes on when the window is in front again


def test_a_costly_map_is_drawn_less_often(qapp, page):  # noqa: F811
    m = page.map
    m._cost = 0.002
    assert m._pace == KG.FRAME_S
    m._cost = 0.012
    assert m._pace == pytest.approx(0.1)
    m._cost = 9.0
    assert m._pace == 0.2


def test_lights_go_along_the_links(qapp, alive):
    m = alive
    m._next_light = 0.0
    assert wait_until(qapp, lambda: bool(m._lights), 4)
    n, _since, takes = m._lights[0]
    assert 0 <= n < len(m.graph.lines) and takes > 0
    assert wait_until(qapp, lambda: all(one[0] != n or one[1] != _since for one in m._lights), 6)


def test_what_is_joined_leans_after_a_dot_that_is_dragged_and_comes_back(qapp, alive):
    m = alive
    a, b = m.graph.lines[0]
    m._enter(a)
    pump(qapp, 0.3)
    at = m.at(a).toPoint()
    QTest.mousePress(m, Qt.MouseButton.LeftButton, pos=at)
    assert m._drag[0] == a
    for k in range(1, 6):
        QTest.mouseMove(m, at + QPoint(8 * k, 5 * k))
        pump(qapp, 0.03)
    assert m._lean and all(max(map(abs, lean[:2])) < 40 for lean in m._lean.values())
    QTest.mouseRelease(m, Qt.MouseButton.LeftButton, pos=at + QPoint(40, 25))
    assert wait_until(qapp, lambda: not m._lean, 5)


def test_names_leave_a_crowd_and_come_back(qapp, alive):
    m = alive
    m.resize(700, 500)
    m._look_at(1.0, QPointF())
    pump(qapp, 0.5)
    m.grab()
    near = set(m._ink)
    assert len(near) >= 4
    m._look_at(0.09, QPointF())
    pump(qapp, 0.4)
    m.grab()
    assert len(m._ink) < len(near) and m.graph.arnold not in range(len(m.spots)) or len(m._ink) <= 2
    m.choose("Food.md")                                                        # the open note keeps its name
    pump(qapp, 0.4)
    m.grab()
    assert m._at_path["Food.md"] in m._ink
    m._look_at(1.0, QPointF())
    pump(qapp, 0.5)
    m.grab()
    assert set(m._ink) >= near


def test_a_name_does_not_flicker_at_the_border(page):  # noqa: F811
    m = page.map
    m._gap, m._rank, m._ink = [1.0], [0.0], {}
    (out, come), _hub = KG.CROWDED
    middle = (out + come) / 2
    assert not m._has_room(0, middle)
    m._ink = {0: 1.0}
    assert m._has_room(0, middle) and not m._has_room(0, out - 1)


def test_the_room_around_a_dot_is_measured():
    import math
    import random
    r = random.Random(2)
    spots = [(r.uniform(0, 9), r.uniform(0, 9)) for _ in range(120)]
    plain = [sum(sorted(math.dist(a, b) for k, b in enumerate(spots) if k != i)[:3]) / 3 for i, a in enumerate(spots)]
    assert KG._gaps(spots) == pytest.approx(plain)
    assert KG._gaps([]) == [] and len(KG._gaps([(0, 0)])) == 1 and KG._gaps([(0, 0), (3, 4)]) == [5.0, 5.0]


def test_the_line_under_the_map_can_be_dragged_and_is_kept(qapp, page):  # noqa: F811
    mapped(qapp, page)
    page.open_note("Career.md")
    pump(qapp, 0.1)
    assert page.sill.isVisible() and not page.low_sill.isVisible() and page.info.isVisible()
    before, whole = page.map_box.height(), page.right.height()
    at = QPoint(40, 4)
    QTest.mousePress(page.sill, Qt.MouseButton.LeftButton, pos=at)
    page.sill.dragged.emit(page.sill.y() + 90.0)
    pump(qapp, 0.05)
    assert abs(page.map_box.height() - before - 90) <= 12
    page.sill.dragged.emit(5000.0)
    pump(qapp, 0.05)
    assert page.info.height() >= 60 and page.map_box.height() < whole            # the list keeps a few lines
    page.sill.dragged.emit(-100.0)
    pump(qapp, 0.05)
    assert page.map_box.height() >= KP.MAP_TALL
    page.sill.dragged.emit(page._beside.geometry().top() + 0.75 * page._beside.geometry().height())
    QTest.mouseRelease(page.sill, Qt.MouseButton.LeftButton, pos=at)
    pump(qapp, 0.05)
    assert page.s.config.get("knowledge.look.map_share") == pytest.approx(0.75, abs=0.03)
    kept = page.map_box.height()
    page.enlarge(True)
    assert not page.sill.isVisible()
    page.enlarge(False)
    pump(qapp, 0.05)
    assert page.map_box.height() == kept


def test_in_a_narrow_window_the_line_over_the_map_can_be_dragged(qapp, page):  # noqa: F811
    mapped(qapp, page)
    page.resize(840, 640)
    pump(qapp, 0.05)
    assert page.low_sill.isVisible() and not page.sill.isVisible()
    before = page.map_box.height()
    QTest.mousePress(page.low_sill, Qt.MouseButton.LeftButton, pos=QPoint(40, 4))
    page.low_sill.dragged.emit(page.low_sill.y() - 80.0)
    QTest.mouseRelease(page.low_sill, Qt.MouseButton.LeftButton, pos=QPoint(40, 4))
    pump(qapp, 0.05)
    assert page.map_box.height() > before + 50 and page.tree.height() >= 60
    assert page.s.config.get("knowledge.look.map_low") > 0.45
    page.resize(840, 480)
    pump(qapp, 0.05)
    assert page.minimumSizeHint().height() <= 540 and page.map_box.geometry().bottom() <= page._files_side.height()
