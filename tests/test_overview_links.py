"""The bicameral mind, stage 2 (0.54): links as connections. A right-click on a link (or its node) disconnects a
part from the CORE or connects it again; each link is a switch Arnold already has, and the map, the inspector's
quick settings and Settings always agree."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from helpers import pump


@pytest.fixture
def services(qapp, keyring_backend):
    from arnold.core.credentials import CredentialStore
    from arnold.services import Services

    s = Services(credentials=CredentialStore(backend=keyring_backend))
    yield s
    s.cortex.server._set_state("stopped")
    s.shutdown()
    pump(qapp, 0.1)


def test_each_link_is_a_switch_arnold_already_has(services, monkeypatch):
    from arnold.ui import overview_page as O

    monkeypatch.setattr(services.cortex, "start", lambda: (True, ""))
    monkeypatch.setattr(services.cortex, "stop", lambda: None)
    cfg = services.config
    assert O.link_on(services, "visual") is (cfg.get("visual.mode") != "off")
    O.set_link(services, "visual", False)
    assert cfg.get("visual.mode") == "off" and O.link_on(services, "visual") is False
    O.set_link(services, "visual", True)
    assert cfg.get("visual.mode") == "auto"
    O.set_link(services, "auditory", False)
    assert cfg.get("voice.output") is False and O.link_on(services, "auditory") is False
    assert O.link_on(services, "prefrontal") is False            # web search is off at every start
    O.set_link(services, "prefrontal", True)
    assert services.web_search is True and O.link_on(services, "prefrontal") is True
    O.set_link(services, "hippocampus", False)                   # nothing given, nothing learned
    assert cfg.get("memory.recall") is False and cfg.get("memory.auto") is False
    O.set_link(services, "hippocampus", True)
    assert cfg.get("memory.recall") is True and cfg.get("memory.auto") is True
    O.set_link(services, "cortex", False)
    assert cfg.get("cortex.enabled") is False and O.link_on(services, "cortex") is False
    for fixed in ("motor", "brainstem"):                          # no switch: never cut
        assert O.link_on(services, fixed) is None
    nodes = {n.id: n for n in O.subsystems(services)}
    assert nodes["cortex"].link is False and nodes["motor"].link is None and nodes["prefrontal"].link is True


def test_memories_stay_out_of_the_prompt_when_the_hippocampus_is_disconnected(qapp, fake_openai, keyring_backend,
                                                                               tmp_path):
    from arnold.chat import ChatSession
    from arnold.core import tasks as T
    from arnold.core.config import ConfigStore
    from arnold.core.conversations import ConversationStore
    from arnold.core.credentials import CredentialStore
    from arnold.core.identity import Brain
    from arnold.core.memory import MemoryStore
    from helpers import FakeRuntime, instructions, wait_until

    store = MemoryStore(tmp_path / "m.db")
    store.add_memory("I live in Zephyrton.", status="accepted")
    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    s = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                        conversations=ConversationStore(), tasks=T.TaskStore(), memory=store,
                        runtime=FakeRuntime(fake_openai.url, ready=True))
    chat = ChatSession(s)
    assert chat.send("Where do I live?")
    assert wait_until(qapp, lambda: not chat.busy, 15)
    assert "Zephyrton" in fake_openai.posts()[-1]["payload"]["messages"][0]["content"]
    cfg.set("memory.recall", False)
    assert chat.send("Where do I live, then?")
    assert wait_until(qapp, lambda: not chat.busy, 15)
    assert "Zephyrton" not in instructions(fake_openai.posts()[-1]["payload"]["messages"][0]["content"])
    store.close()


def test_a_right_click_menu_cuts_and_joins_a_link(qapp, services):
    from arnold.ui.overview_page import OverviewPage

    page = OverviewPage(services)
    menu = page.link_menu("visual")
    acts = [a for a in menu.actions() if not a.isSeparator()]
    assert acts[0].text() == "Disconnect from the CORE"
    acts[0].trigger()
    assert services.config.get("visual.mode") == "off"
    acts = [a for a in page.link_menu("visual").actions() if not a.isSeparator()]
    assert acts[0].text() == "Connect to the CORE"
    acts[0].trigger()
    assert services.config.get("visual.mode") == "auto"
    details = [a for a in page.link_menu("motor").actions() if not a.isSeparator()]
    assert [a.text() for a in details] == ["Details"]           # no switch: nothing to cut
    details[0].trigger()
    assert page._current == "motor"
    assert page.link_menu("core") is None
    page.deleteLater()


def test_the_link_under_the_pointer_is_found_and_a_cut_link_is_drawn(qapp, services):
    from PySide6.QtCore import QPointF

    from arnold.ui.overview_page import OverviewPage

    page = OverviewPage(services)
    page.resize(1300, 860)
    page.show()
    pump(qapp, 0.2)
    canvas = page.canvas
    visual = next(n for n in canvas.nodes if n.id == "visual")
    mid = canvas.link_path(visual).pointAtPercent(0.5)
    assert canvas.link_at(canvas.to_screen(mid)) == "visual"
    assert canvas.link_at(canvas.to_screen(mid + QPointF(0, 60))) is None
    services.config.set("visual.mode", "off")
    pump(qapp, 0.4)
    assert next(n for n in canvas.nodes if n.id == "visual").link is False
    canvas.grab()                                               # paints a cut link
    page.hide()
    page.deleteLater()


def test_the_memory_page_follows_the_hippocampus_link(qapp, services):
    from arnold.ui import overview_page as O
    from arnold.ui.memory_page import MemoryPage

    page = MemoryPage(services)
    assert page.auto.isChecked() and page.recall.isChecked()
    O.set_link(services, "hippocampus", False)
    assert not page.auto.isChecked() and not page.recall.isChecked()
    page.recall.setChecked(True)
    assert services.config.get("memory.recall") is True and O.link_on(services, "hippocampus") is True
    page.deleteLater()


def _rows(page):
    box = page.inspector.body.box
    return [box.itemAt(i).widget() for i in range(box.count()) if box.itemAt(i).widget() is not None]


@pytest.mark.parametrize("node", ["core", "auditory", "visual", "hippocampus"])
def test_the_inspector_is_only_built_again_when_it_says_something_else(qapp, services, node):
    from arnold.ui.overview_page import OverviewPage

    page = OverviewPage(services)
    page.resize(1200, 620)
    page.show()
    page.inspect(node)
    pump(qapp, 0.3)
    before = _rows(page)
    assert before
    page.refresh()                                                # a signal that changes nothing here
    assert _rows(page) == before
    bar = page.inspector.body.verticalScrollBar()
    bar.setValue(bar.maximum())
    down = bar.value()
    services.config.set("reasoning.local.ctx_size", 4096)         # what it shows has changed
    services.config.set("voice.output", not services.config.get("voice.output"))
    services.config.set("visual.mode", "off")
    services.config.set("memory.recall", not services.config.get("memory.recall"))
    page.refresh()
    assert _rows(page) and not set(_rows(page)) & set(before)
    pump(qapp, 0.1)
    assert bar.value() == min(down, bar.maximum())                # and the reader's place stays
    page.close()


def test_a_switch_in_the_inspector_finishes_its_way_and_an_open_list_stays_open(qapp, services, monkeypatch):
    from arnold.ui import overview_page as O
    from arnold.ui.model_detail import Switch

    page = O.OverviewPage(services)
    page.resize(1200, 760)
    page.show()
    page.inspect("core")
    pump(qapp, 0.3)
    before = _rows(page)
    next(sw for sw in page.inspector.body.findChildren(Switch) if sw.isEnabled()).toggle()
    page.refresh()
    assert _rows(page) == before                                  # not thrown away in the middle of its slide
    pump(qapp, 0.6)
    after = _rows(page)
    assert after and not set(after) & set(before)
    monkeypatch.setattr(O.QApplication, "activePopupWidget", staticmethod(lambda: page.inspector.body))
    services.config.set("reasoning.local.ctx_size", 6144)
    page.refresh()
    assert _rows(page) == after                                   # a list is open: nothing is rebuilt under it
    monkeypatch.setattr(O.QApplication, "activePopupWidget", staticmethod(lambda: None))
    pump(qapp, 0.4)
    assert not set(_rows(page)) & set(after)
    page.close()


def test_a_dragged_map_is_drawn_once_and_then_moved(qapp, services, monkeypatch):
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    from arnold.ui import motion
    from arnold.ui.overview_page import OverviewPage

    page = OverviewPage(services)
    page.resize(1200, 760)
    page.show()
    pump(qapp, 0.2)
    canvas, drawn = page.canvas, []
    real = canvas._paint_core
    monkeypatch.setattr(canvas, "_paint_core", lambda p, now: (drawn.append(now), real(p, now))[1])

    def mouse(kind, x, y, button=Qt.MouseButton.LeftButton):
        at = QPointF(x, y)
        qapp.sendEvent(canvas, QMouseEvent(kind, at, canvas.mapToGlobal(at), button, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))

    corner = (canvas.width() * 0.03, canvas.height() * 0.95)
    assert canvas.hit(QPointF(*corner)) is None
    canvas._timer.stop()
    mouse(QEvent.Type.MouseButtonPress, *corner)
    drawn.clear()
    for i in range(1, 13):
        mouse(QEvent.Type.MouseMove, corner[0] + 9 * i, corner[1] - 5 * i, Qt.MouseButton.NoButton)
        canvas.repaint()
    assert len(drawn) == 1 and canvas.pan == QPointF(108, -60)
    moved = canvas.grab().toImage()
    stood = canvas._now
    canvas._held_at, held = None, canvas._held_at                 # the same view, drawn afresh at the same moment
    monkeypatch.setattr(canvas, "_step", lambda: None)
    fresh = canvas.grab().toImage()
    apart = [abs(moved.pixelColor(x, y).lightness() - fresh.pixelColor(x, y).lightness()) for x in range(0, moved.width(), 7) for y in range(0, moved.height(), 7)]
    assert max(apart) <= 6 and max(fresh.pixelColor(x, y).lightness() for x in range(0, moved.width(), 7) for y in range(0, moved.height(), 7)) > 90
    monkeypatch.undo()
    canvas._held_at = held
    pump(qapp, 0.3)
    mouse(QEvent.Type.MouseButtonRelease, corner[0] + 108, corner[1] - 60)
    canvas._step()
    assert canvas._sheet is None and canvas._now - stood < 0.1     # it breathes on from where it stood
    assert motion.clock() - canvas._t0 - canvas._now < 0.05
    page.close()


def test_the_map_breathes_slower_while_another_program_is_in_front(qapp, services, monkeypatch):
    from arnold.ui.overview_page import OverviewPage

    page = OverviewPage(services)
    page.resize(1200, 760)
    page.show()
    canvas, drawn = page.canvas, []
    canvas._timer.stop()
    canvas._tick()                                                # settles what the turn's route shows
    monkeypatch.setattr(canvas, "update", lambda *a: drawn.append(1))
    for front, pictures in ((True, 30), (False, 10)):
        monkeypatch.setattr(canvas, "isActiveWindow", lambda front=front: front)
        drawn.clear()
        for _ in range(30):
            canvas._tick()
        assert len(drawn) == pictures
    page.close()
