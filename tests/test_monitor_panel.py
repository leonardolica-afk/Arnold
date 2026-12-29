"""The hardware panel (ui/monitor_panel.py, ui/meters.py): the tab on every page, the numbers, what it costs at rest."""
import time

import pytest
from helpers import pump, wait_until
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from arnold.core import monitor as M
from arnold.ui import meters, monitor_panel


def shot(at=None, core=7400.0, load=80.0, **more) -> M.Snapshot:
    procs = (M.Proc(1, 0, "python.exe", 600, 2, 200, 10, 4), M.Proc(2, 1, "QtWebEngineProcess.exe", 400, 1, 300, 5, 3),
             M.Proc(3, 1, "llama-server.exe", 3900, 25, core, 110, 88))
    given = {"cpu": 40.0, "cores": tuple([40.0] * 24), "ram_used_mb": 40000.0, "ram_total_mb": 98000.0,
             "gpu": M.Gpu("RTX 4070 Ti", 10200, 12282, load, 61, 210, 285, 2700, 3105, 40), "procs": procs, "cost_ms": 4.0}
    return M.Snapshot(at if at is not None else time.monotonic(), **{**given, **more})


OWNERS = [(3, "core", "Qwen3.8-27B")]


# -- numbers ----------------------------------------------------------------------------------------------------
def test_the_pieces_of_a_bar_add_up_to_what_is_in_use():
    s = shot()
    f = monitor_panel.figures(s, M.parts(s, OWNERS))
    assert sum(f["vram"].values()) == pytest.approx(10200) and f["vram"]["rest"] == pytest.approx(10200 - 7900)
    assert sum(f["ram"].values()) == pytest.approx(40000)
    assert f["rows"][-1][1] == "Other programs" and f["rows"][-1][2][2] == "12 %"        # 40 - 28
    assert [r[0] for r in f["rows"]] == ["window", "drawing", "core", "rest"]


def test_shared_pages_never_make_more_than_what_is_in_use():
    s = shot(ram_used_mb=3000.0)
    f = monitor_panel.figures(s, M.parts(s, OWNERS))
    assert sum(f["ram"].values()) == pytest.approx(3000) and "rest" not in f["ram"]


class Counted:
    """Windows' counters: "Dedicated Usage" of a window that sends pictures to the card climbs and never falls again."""

    def __init__(self, **values):
        self.of = values

    def collect(self):
        pass

    def values(self, key):
        return self.of.get(key, [])


def reader(**values) -> M.Reader:
    r = M.Reader.__new__(M.Reader)
    r._counters = Counted(**values)
    return r


def test_a_counter_that_only_climbs_is_not_believed():
    mb = 2.0 ** 20
    vram, shared, _engine = reader(
        vram=[("pid_1_luid_0x0_0xAA_phys_0", 11709 * mb), ("pid_3_luid_0x0_0xAA_phys_0", 5824 * mb)],
        local=[("pid_1_luid_0x0_0xAA_phys_0", 276 * mb), ("pid_3_luid_0x0_0xAA_phys_0", 5824 * mb)],
        shared=[("pid_1_luid_0x0_0xAA_phys_0", 40 * mb)])._gpu_by_process()
    assert vram == {1: 276.0, 3: 5824.0} and shared == {1: 40.0}


def test_a_chip_without_memory_of_its_own_counts_for_nothing():
    """There "local" is the computer's ordinary memory; its dedicated share is what counts."""
    mb = 2.0 ** 20
    vram, _shared, _engine = reader(vram=[("pid_1_luid_0x0_0xBB_phys_0", 0.0), ("pid_1_luid_0x0_0xAA_phys_0", 300 * mb)],
                                    local=[("pid_1_luid_0x0_0xBB_phys_0", 900 * mb),
                                           ("pid_1_luid_0x0_0xAA_phys_0", 250 * mb)])._gpu_by_process()
    assert vram == {1: 250.0}


def test_a_windows_without_the_second_counter_still_answers():
    vram, _shared, _engine = reader(vram=[("pid_1_luid_0x0_0xAA_phys_0", 300 * 2.0 ** 20)])._gpu_by_process()
    assert vram == {1: 300.0}


def test_the_table_never_says_more_than_the_bar():
    s = shot(ram_used_mb=3000.0)
    f = monitor_panel.figures(s, M.parts(s, OWNERS))
    for key, _label, cells in f["rows"]:
        assert cells[1] == meters.gb(f["ram"].get(key, 0.0)) and cells[0] == meters.gb(f["vram"].get(key, 0.0))


def test_no_graphics_card_is_said_and_not_drawn():
    s = shot(gpu=None)
    f = monitor_panel.figures(s, M.parts(s, OWNERS))
    assert f["vram_total"] == 0 and f["rows"][0][2][0] == "–"


def test_words_for_sizes_and_shares():
    assert [meters.gb(x) for x in (0, 210, 7400, 1024)] == ["–", "210 MB", "7.2 GB", "1.0 GB"]
    assert [meters.percent(x) for x in (None, 0, 0.4, 33.4)] == ["–", "–", "< 1 %", "33 %"]


def test_a_gap_in_the_measurements_stays_a_gap():
    got = meters.runs([(0, 1.0), (1, 2.0), (2, None), (3, 4.0), (4, 5.0), (60, 6.0)])
    assert got == [[(0, 1.0), (1, 2.0)], [(3, 4.0), (4, 5.0)], [(60, 6.0)]]


def test_every_part_has_its_own_colour():
    assert len(set(meters.PART_COLORS.values())) == len(meters.PART_COLORS) == 9
    assert not set(meters.PART_COLORS.values()) & {meters.CPU_INK, meters.GPU_INK}


# -- in the window ----------------------------------------------------------------------------------------------
@pytest.fixture
def window(qapp, keyring_backend, monkeypatch):
    from arnold.core.credentials import CredentialStore
    from arnold.services import Services
    from arnold.ui.main_window import MainWindow

    services = Services(credentials=CredentialStore(backend=keyring_backend))
    services.start(scan_cache=False)
    watched = []
    monkeypatch.setattr(services.monitor, "watch", lambda who, on=True: watched.append(on))
    monkeypatch.setattr(services, "process_owners", lambda: OWNERS)
    win = MainWindow(services)
    win.watched = watched
    win.resize(1400, 900)
    win.show()
    pump(qapp, 0.05)
    yield win
    win.close()
    pump(qapp, 0.05)


def feed(win, n=5):
    now = time.monotonic()
    win.s.monitor.history.clear()
    for i in range(n):
        win.s.monitor.history.append(shot(now - n + i))
    win.s.monitor.sampled.emit(win.s.monitor.history[-1])


def test_the_tab_is_on_every_page_and_opens_the_panel(window, qapp):
    from arnold.ui.main_window import PAGES

    for page in PAGES:
        window.show_page(page, animated=False)
        assert window.edge.isVisible() and window.edge.x() + window.edge.width() == window.content.width(), page
    window.watched.clear()
    QTest.mouseClick(window.edge, Qt.MouseButton.LeftButton, pos=window.edge.rect().center())
    assert window.monitor.is_open and window.edge.isChecked() and window.watched[0] is True
    wait_until(qapp, lambda: window.monitor.anim.value("open") >= 0.999)
    assert abs(window.edge.x() + window.edge.width() - window.monitor.x()) <= 1          # attached to the panel
    window._escape()
    assert not window.monitor.is_open and not window.edge.isChecked()
    wait_until(qapp, lambda: not window.monitor.isVisible())
    assert window.watched[-1] is False and window.edge.x() + window.edge.width() == window.content.width()


def test_a_look_fills_the_instruments(window, qapp):
    window.toggle_monitor()
    feed(window)
    p = window.monitor
    assert p.vram.sizes["core"] == 7400 and p.vram.reserve == 2048 and len(p.table.rows) == 4
    assert "7.7 GB" in p.mine.text() and "Other programs 2.2 GB" in p.mine.text()
    p.show_kind("ram")
    assert "Free 56.6 GB" in p.mine.text() and p.picks["ram"].isChecked() and not p.picks["vram"].isChecked()
    assert p.words.count() == 1 and "RTX 4070 Ti" in p.foot.text()
    assert "Graphics card: 80 %" in p.load.accessibleName() and p.tiles[1].accessibleName().endswith("not reported")
    feed(window)
    assert p.words.count() == 1                                                          # nothing piles up
    pump(qapp, 0.1)
    window.toggle_monitor()


def test_a_closed_panel_draws_and_counts_nothing(window, qapp):
    p = window.monitor
    feed(window)
    assert p.table.rows == [] and p._token is None
    window.toggle_monitor()
    assert p._token is not None
    window.toggle_monitor()
    wait_until(qapp, lambda: not p.isVisible())
    pump(qapp, 0.05)
    assert p._token is None


def test_pointing_at_a_part_lights_it_up_everywhere(window, qapp):
    window.toggle_monitor()
    feed(window)
    p = window.monitor
    p.shared.point("core")
    assert p.shared.fade("core") == 1.0 and p.shared.fade("rest") < 0.5
    p.shared.point("")
    assert p.shared.fade("rest") == 1.0
    window.toggle_monitor()


def test_advice_is_followed(window, monkeypatch):
    done = []
    monkeypatch.setattr(window.s, "reload_local_model", lambda: done.append("reload"))
    monkeypatch.setattr(window.s, "load_local_model", lambda key: done.append(key) or (True, ""))
    window.monitor.asked.emit("reload")
    window.monitor.asked.emit("load:repo@rev:file.gguf")
    assert done == ["reload", "repo@rev:file.gguf"]


def test_the_small_dial_leaves_the_stage_to_a_visual(window, qapp, monkeypatch):
    window.show_page("home", animated=False)
    pump(qapp, 0.05)
    assert window.dial.isVisible()
    monkeypatch.setattr(type(window.stage), "graphic_visible", property(lambda _s: True))
    window._place_dial()
    assert window.dial.isHidden()


def test_settings_has_the_dial_and_opens_the_panel(window):
    window.show_page("settings", animated=False)
    window.settings.show_section("Performance")
    window.settings.dial.knob.setValue(3)
    assert window.s.governor.level.id == "strong" and window.dial.knob.value() == 3 == window.monitor.dial.knob.value()
    window.settings.navigate.emit({"page": "settings", "panel": "monitor"})
    assert window.monitor.is_open
    window.toggle_monitor()
