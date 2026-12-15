"""Home layout: one chat width drives stage, divider and corner light (ARNOLD_UI.md 07)."""
from __future__ import annotations

import pytest

from arnold.ui.layout_host import can_split, corner_point, open_width, split_rects


class FakeConfig:
    def __init__(self, **values) -> None:
        self.values = dict(values)
        self.writes: list = []

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value) -> None:
        self.values[key] = value
        self.writes.append((key, value))


def test_the_1200_px_example():
    w = open_width(1200)
    stage, chat = split_rects(1200, 800, w)
    assert (chat.width(), stage.width()) == (408, 792)
    assert stage.width() / 2 == 396                         # eye centre from the stage's left edge
    assert corner_point(stage).x() == 756                    # the corner light
    assert chat.x() == stage.x() + stage.width()             # half-open edges: no gap, no overlap


@pytest.mark.parametrize("available, user, expected", [
    (1200, 0, 408), (1200, 200, 301), (1200, 1000, 840), (661, 0, 301), (2000, 500, 500)])
def test_open_width_clamps(available, user, expected):
    assert open_width(available, user) == expected


def test_split_needs_room_for_both():
    assert not can_split(660) and can_split(661)


@pytest.fixture
def host(qapp):
    from PySide6.QtWidgets import QWidget

    from arnold.ui.layout_host import SplitHost

    stage, pane = QWidget(), QWidget()
    config = FakeConfig()
    h = SplitHost(stage, pane, config)
    h.resize(1200, 800)
    h.show()
    yield h, stage, pane, config
    h.close()


def test_open_and_close_without_animation(host):
    h, stage, pane, config = host
    h.set_chat_open(True, animated=False)
    assert stage.width() == 792 and pane.isVisible() and h.divider.isVisible()
    h.set_chat_open(False, animated=False)
    assert stage.width() == 1200 and not pane.isVisible() and not h.divider.isVisible()
    assert config.writes == []                               # a programmatic open never persists


def test_animated_open_reverses_from_the_displayed_width(host, qapp):
    from helpers import pump, wait_until

    h, stage, pane, config = host
    h.set_chat_open(True)
    pump(qapp, 0.08)
    mid = h.displayed_width
    assert 0 < mid < 408
    h.set_chat_open(False)                                   # reversal mid-flight
    # the old trajectory is evaluated at the reversal's timestamp: continuous, still moving outward
    assert mid <= h.displayed_width < 408 and h.spring.v > 0
    assert wait_until(qapp, lambda: h.spring.at_rest, 3)
    assert h.displayed_width == 0.0 and stage.width() == 1200 and not pane.isVisible()


def test_drag_tracks_the_pointer_and_persists_only_the_final_width(host):
    h, stage, pane, config = host
    h.set_chat_open(True, animated=False)
    h.begin_drag()
    h.drag_to(700.0)                                         # the divider follows the pointer exactly
    assert h.displayed_width == 500.0 and stage.width() == 700
    h.drag_to(650.0)
    assert config.writes == []
    h.end_drag(direction=-1)
    assert config.values["ui.chat_width"] == 550 and h.open_width() == 550


def test_drag_below_minimum_settles_closed_or_to_the_minimum(host):
    h, stage, pane, config = host
    h.set_chat_open(True, animated=False)
    h.begin_drag()
    h.drag_to(1200 - 120.0)                                  # 120 px: below the 301 px minimum
    assert h.displayed_width == 120.0                         # takeover below the minimum is allowed
    h.end_drag(direction=+1)                                 # moving right: close
    assert not h.chat_requested and "ui.chat_width" not in config.values
    h.set_chat_open(True, animated=False)
    h.begin_drag()
    h.drag_to(1200 - 250.0)
    h.end_drag(direction=-1)                                 # moving left: settle to the minimum
    assert h.chat_requested and config.values["ui.chat_width"] == 301


def test_keyboard_steps_and_double_click_reset(host):
    h, stage, pane, config = host
    h.set_chat_open(True, animated=False)
    h.step_width(+16)
    assert config.values["ui.chat_width"] == 424
    h.step_width(+48)
    assert config.values["ui.chat_width"] == 472
    h.reset_width()
    assert config.values["ui.chat_width"] == 0 and h.open_width() == 408


def test_window_resize_never_overwrites_the_preference(host, qapp):
    from helpers import pump

    h, stage, pane, config = host
    config.values["ui.chat_width"] = 700
    h.user_width = 700
    h.set_chat_open(True, animated=False)
    h.resize(900, 800)                                       # 900 - 360 = 540 < 700: clamped for now
    pump(qapp, 0.05)
    assert h.chat_rect().width() == 540
    h.resize(1600, 800)
    pump(qapp, 0.05)
    assert h.chat_rect().width() == 700 and config.writes == []


def test_compact_mode_with_hysteresis(host, qapp):
    from helpers import pump

    h, stage, pane, config = host
    h.set_chat_open(True, animated=False)
    h.resize(640, 700)
    pump(qapp, 0.05)
    assert h.compact and pane.width() == 640 and pane.x() == 0          # chat takes the whole view
    h.resize(670, 700)
    pump(qapp, 0.05)
    assert h.compact                                                     # inside the hysteresis band
    h.resize(700, 700)
    pump(qapp, 0.05)
    assert not h.compact and h.chat_rect().width() == open_width(700)
