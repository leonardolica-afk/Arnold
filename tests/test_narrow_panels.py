"""0.93: a panel made narrow keeps all of its content. Until then the chat and the chain of thought kept the width they had while
their edge was drawn past it, and one long model name made every message of the chat wider than the chat."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QLabel, QWidget

from arnold.ui import motion
from arnold.ui.tuning import T
from arnold.ui.widgets import ScrollColumn
from helpers import pump, wait_until
from test_mind import a_turn
from test_thought_panel import begin
from test_visual_ui import win  # noqa: F401 - fixture

LONG = "Local · A-Model-With-A-Very-Long-Name-42B-Instruct-Reasoning-Preview-IQ2_XS"
REPLY = """Here is **a list** and what follows from it, in a sentence that is long enough to need a second line.

- one thing with a_name_that_goes_on_without_any_place_to_break_it_because_it_is_a_path_or_an_address
- another

| Name | Value | Remark |
| --- | --- | --- |
| first | 12.5 | a remark that needs some room |

```python
def a_function_with_a_long_name(first_argument, second_argument, third_argument=None):
    return first_argument
```

$$ x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a} $$
"""


def past_the_edge(area: ScrollColumn) -> list[tuple]:
    """What stands outside of the part one can see, to the left or to the right."""
    room, out = area.viewport().width(), []
    for w in area.body.findChildren(QWidget):
        if w.isVisible() and w.width() > 0:
            x = w.mapTo(area.viewport(), QPoint(0, 0)).x()
            if x < 0 or x + w.width() > room:
                out.append((type(w).__name__, x, w.width(), room))
    return out


@pytest.fixture
def chat(qapp, win):  # noqa: F811
    w = win.w
    w.resize(1600, 900)
    talk = w.s.chat.conversation
    talk.add("user", "A question that is long enough to need more than one line in a narrow chat, as questions often do")
    talk.add("assistant", REPLY, backend=LONG, status="ok", tokens_per_s=24.4, visual={"id": "v1", "rev": 1, "spec": {
        "type": "timeline", "title": "A few events", "events": [{"date": "1900", "label": "First"}, {"date": "1950", "label": "Second"}]}})
    talk.add("user", "thanks")
    talk.add("assistant", "You are welcome.", backend=LONG, status="ok", tokens_per_s=30.0)
    w.s.chat.conversation_changed.emit()
    w.show_page("chat", animated=False)
    w.home.spring.jump(w.home.target_width(), motion.clock())
    w.home._apply()
    pump(qapp, 0.1)
    return w


def test_a_long_model_name_does_not_widen_the_messages(qapp, chat):
    host, column = chat.home, chat.chat.transcript
    for width in (700, 520, 420, 360, T.layout.chat_min + 1):
        host.user_width = width
        host.spring.jump(host.target_width(), motion.clock())
        host._apply()
        pump(qapp, 0.05)
        assert column.body.width() == column.viewport().width(), width
        assert not past_the_edge(column), width


def test_the_chat_follows_its_edge_while_it_is_drawn(qapp, chat):
    host = chat.home
    host.begin_drag()
    for width in (640, 480, 360, T.layout.chat_min + 1):
        host.drag_to(host.available - width)
        wait_until(qapp, lambda: abs(host.pane.width() - host.viewport.width()) <= 1 and not past_the_edge(chat.chat.transcript), 3)      # (a busy computer is slower)
        assert host.pane.x() == 0 and abs(host.pane.width() - host.viewport.width()) <= 1, width
        assert not past_the_edge(chat.chat.transcript), width
    host.drag_to(host.available - 200)                          # narrower than it can be: it slides away, and is not squeezed
    assert host.pane.width() >= T.layout.chat_min
    host.end_drag(0)


def test_the_chain_of_thought_follows_its_edge(qapp, win):  # noqa: F811
    w = win.w
    w.resize(1600, 900)
    w.show_page("home", animated=False)
    side = w.side
    side.set_open(True, animated=False)
    begin(w, a_turn())
    pump(qapp, 0.05)
    for width in (600, 480, 400, 330, 100):
        side._drag(float(width))
        assert side.panel.x() == 0 and side.panel.width() == side.shade.width() == max(320, width), width
    side._dropped()
    assert side.panel.x() == 0 and side.panel.width() == side.shade.width() == 320
    pump(qapp, 0.4)
    assert w.thoughts.view.bodies and all(0 < b.sx < w.thoughts.view.width() for b in w.thoughts.view.bodies.values())
    for label in side.panel.findChildren(QLabel):
        if label.isVisible():
            x = label.mapTo(side.panel, QPoint(0, 0)).x()
            assert x >= 0 and x + label.width() <= side.panel.width(), label.text()[:40]


def test_one_thing_that_is_too_wide_leaves_the_others_alone(qapp):
    column = ScrollColumn()
    column.resize(300, 200)
    wide, text = QLabel("x"), QLabel("words that can be broken into lines " * 4)
    wide.setMinimumWidth(700)
    text.setWordWrap(True)
    column.add(wide)
    column.add(text)
    column.show()
    pump(qapp, 0.05)
    assert column.body.width() == text.width() == column.viewport().width()
