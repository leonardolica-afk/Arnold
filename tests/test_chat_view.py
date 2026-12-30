"""The chat view: the transcript keeps the latest reply on screen (no blank space below it, a long reply
shown from its start rather than scrolled past), and long code in a bubble shows only its first lines."""
from __future__ import annotations

import sys

import pytest

from arnold.core.credentials import CredentialStore
from arnold.models import hub_client
from helpers import FAKES, pump

LONG = " ".join(["Inequality in the United States has grown for decades, with the top decile "
                 "taking a rising share of income."] * 14)


@pytest.fixture
def app_window(qapp, keyring_backend, monkeypatch):
    from arnold.services import Services
    from arnold.ui import theme
    from arnold.ui.main_window import MainWindow

    monkeypatch.setattr(hub_client, "helper_argv",
                        lambda *args: (sys.executable, ["-I", str(FAKES / "fake_hub_helper.py"), *args]))
    theme.apply(qapp)
    services = Services(credentials=CredentialStore(backend=keyring_backend))
    services.start(scan_cache=False)
    window = MainWindow(services)
    window.resize(1000, 640)
    window.show()
    pump(qapp, 0.2)
    yield window, services
    window.close()
    pump(qapp, 0.2)


def _bottom_of_content(column) -> int:
    lay = column.body.layout()
    last = lay.itemAt(lay.count() - 2).widget()
    return last.geometry().bottom() + 1 + lay.contentsMargins().bottom()


def test_widening_the_transcript_leaves_no_blank_space_below_the_last_message(qapp):
    from arnold.ui.chat_page import MessageBubble
    from arnold.ui.widgets import ScrollColumn

    column = ScrollColumn(spacing=14)
    column.resize(320, 500)
    column.show()
    bubbles = []
    for i in range(4):
        bubble = MessageBubble({"id": f"a{i}", "role": "assistant", "content": LONG,
                                "ts": "2026-12-18T10:00:00", "status": "ok"}, "Arnold")
        bubble.fit_to(300)
        column.add(bubble)
        bubbles.append(bubble)
    pump(qapp, 0.1)
    column.resize(900, 500)               # e.g. the visual pane closes and the chat gets wider
    for bubble in bubbles:
        bubble.fit_to(880)
    pump(qapp, 0.2)
    assert column.body.height() <= max(column.viewport().height(), _bottom_of_content(column)) + 2
    column.scroll_to_bottom()
    pump(qapp, 0.05)
    bar = column.verticalScrollBar()
    assert bar.value() + column.viewport().height() <= _bottom_of_content(column) + 2


def test_a_long_latest_reply_is_shown_from_its_start(qapp, app_window):
    window, services = app_window
    window.show_page("chat")
    chat = window.chat
    pump(qapp, 0.1)
    for i, (role, text) in enumerate((("user", "hi"), ("assistant", "Hello."), ("user", "tell me about inequality"),
                                      ("assistant", LONG + "\n\n" + LONG))):
        chat._add_message({"id": f"m{i}", "role": role, "content": text,
                           "ts": "2026-12-18T10:00:00", "status": "ok"}, animate=False)
    pump(qapp, 0.3)
    bar = chat.transcript.verticalScrollBar()
    reply = chat._bubbles["m3"]
    assert bar.maximum() > reply.y()                       # the reply is taller than the view
    top = bar.value()
    assert top <= reply.y() <= top + chat.transcript.viewport().height() // 3   # its first lines are on screen


def test_a_short_latest_reply_follows_to_the_end(qapp, app_window):
    window, services = app_window
    window.show_page("chat")
    chat = window.chat
    pump(qapp, 0.1)
    for i in range(12):
        chat._add_message({"id": f"s{i}", "role": "user" if i % 2 == 0 else "assistant", "content": f"line {i}",
                           "ts": "2026-12-18T10:00:00", "status": "ok"}, animate=False)
    pump(qapp, 0.3)
    bar = chat.transcript.verticalScrollBar()
    assert bar.value() == bar.maximum()


def test_long_code_in_a_bubble_shows_its_first_lines_and_points_to_the_view(qapp):
    from arnold.ui.blocks import BlockView

    code = "\n".join(f"line_{i} = {i}" for i in range(40))
    raw = f"Here:\n\n```python\n{code}\n```\n\nDone."
    view = BlockView()
    view.set_text(raw)
    listing = view.shown[1][1]
    assert "line_39" in listing.text.toPlainText() and listing.name.text() == "Python"      # without the view: all of it
    assert listing.more.isHidden()
    view.limit_code(16, "the whole code is in the view")
    short = listing.text.toPlainText()
    assert "line_7" in short and "line_8 " not in short and "line_39" not in short
    assert "32 more lines" in listing.more.text() and "the whole code is in the view" in listing.more.text()
    assert not listing.more.isHidden() and view.shown[2][1].text() == "Done."
    listing.copy.click()                                                                     # the button still copies all of it
    assert "line_39" in qapp.clipboard().text()
    view.limit_code(0)
    assert "line_39" in listing.text.toPlainText() and listing.more.isHidden()
    view.limit_code(16)
    view.set_text("```python\nprint('hi')\n```")
    small = view.shown[0][1]
    assert small.text.toPlainText() == "print('hi')" and small.more.isHidden()                # short code stays whole
