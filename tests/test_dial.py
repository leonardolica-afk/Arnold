"""The performance dial (ui/dial.py) in its three places, and who tells the governor that Arnold is in the background."""
import math

import pytest
from helpers import pump
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from arnold.core import governor as gov
from arnold.core import limits
from arnold.core.config import ConfigStore
from arnold.ui import dial


@pytest.fixture
def governor(tmp_path, monkeypatch, qapp):
    for name in ("set_cpu_priority", "set_gpu_priority", "set_cores"):
        monkeypatch.setattr(limits, name, lambda pid, value: True)
    monkeypatch.setattr(limits, "physical_cpus", lambda: 12)
    return gov.Governor(ConfigStore(tmp_path / "config.json"), graphics=lambda: None)


def mouse(knob, kind, value, reach=0.8):
    a, c = math.radians(dial.angle_of(value)), knob.side / 2
    at = QPointF(c + reach * c * math.cos(a), c - reach * c * math.sin(a))
    held = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton
    QApplication.sendEvent(knob, QMouseEvent(kind, at, knob.mapToGlobal(at), Qt.MouseButton.LeftButton, held,
                                             Qt.KeyboardModifier.NoModifier))


def test_the_ring_and_the_angle_agree():
    for v in (0.0, 0.7, 2.0, 3.4, 4.0):
        a = math.radians(dial.angle_of(v))
        assert dial.value_at(math.cos(a), -math.sin(a)) == pytest.approx(v, abs=1e-9)
    assert dial.value_at(-0.1, 1.0) == 0.0 and dial.value_at(0.1, 1.0) == 4.0       # the gap at the bottom


def test_the_knob_clings_to_a_detent_and_snaps_over_halfway():
    assert dial.pulled(2.0) == 2.0 and abs(dial.pulled(2.2) - 2.0) < 0.06
    assert dial.pulled(2.499) == pytest.approx(2.5, abs=0.01) == pytest.approx(dial.pulled(2.501), abs=0.02)
    steps = [dial.pulled(v / 50) for v in range(201)]
    assert steps == sorted(steps)                                                      # never backwards


def test_dragging_changes_the_level_at_every_detent(governor):
    d = dial.PerformanceDial(governor)
    d.show()
    seen = []
    governor.changed.connect(lambda: seen.append(governor.level.id))
    mouse(d.knob, QEvent.Type.MouseButtonPress, 2.0)
    for v in (2.3, 2.6, 3.0, 3.4, 3.6, 4.0):
        mouse(d.knob, QEvent.Type.MouseMove, v)
    mouse(d.knob, QEvent.Type.MouseButtonRelease, 4.0)
    assert seen == ["strong", "full"] and d.name.text() == "Full power"
    assert "Stays in the memory" in d.numbers.text() and "12 of 12" in d.numbers.text()
    assert d.knob.accessibleDescription() == "Full power" and d.knob.anim.track("at").target == 4.0
    d.hide()


def test_the_keyboard_turns_it_and_the_wheel_does_not(governor):
    d = dial.PerformanceDial(governor)
    d.show()
    QTest.keyClick(d.knob, Qt.Key.Key_Up)
    assert governor.level.id == "strong"
    QTest.keyClick(d.knob, Qt.Key.Key_Home)
    assert governor.level.id == "background"
    turn = QWheelEvent(QPointF(40, 40), QPointF(40, 40), QPointF(0, 0).toPoint(), QPointF(0, 240).toPoint(),
                       Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(d.knob, turn)
    assert governor.level.id == "background"
    d.hide()


def test_every_dial_shows_the_same_level(governor, qapp):
    from PySide6.QtWidgets import QWidget

    stage = QWidget()
    stage.resize(600, 400)
    a, b, corner = dial.PerformanceDial(governor), dial.PerformanceDial(governor, side=184), dial.CornerDial(governor, stage)
    a.knob.setValue(1)
    assert governor.level.id == "light" and b.knob.value() == corner.knob.value() == 1 and b.name.text() == "Light"
    corner.place()
    assert corner.y() + corner.height() == 400 - corner.MARGIN
    stage.show()
    pump(qapp, 0.05)
    stage.hide()


def test_it_offers_to_load_again_only_when_that_changes_something(governor):
    asked = []
    d = dial.PerformanceDial(governor, lambda: asked.append(1))
    assert d.btn_reload.isHidden()
    governor.server_args(gov.CORE, "x")
    governor.adopt(4321, gov.CORE)
    governor.set_index(4)
    assert not d.btn_reload.isHidden()
    d.btn_reload.click()
    governor.set_index(2)                                               # back to the level it was loaded at
    assert asked == [1] and d.btn_reload.isHidden()
    governor.set_away(True)
    assert "Right now Light" in d.now.text() and not d.now.isHidden()
    governor.set_away(False)
    assert d.now.isHidden()


def test_another_program_in_front_makes_arnold_step_back(governor):
    from arnold.ui.presence import Presence

    asked = []
    p = Presence(governor, covered=lambda: asked.append(1) or True)
    p.follow(Qt.ApplicationState.ApplicationInactive)
    assert governor.now.id == "light" and not asked and p._timer.isActive()          # no model runs: nobody is asked
    governor.adopt(4321, gov.CORE)
    p.look()
    assert governor.now.id == "background" and asked
    p.follow(Qt.ApplicationState.ApplicationActive)
    assert governor.now.id == "balanced" and not p._timer.isActive()
