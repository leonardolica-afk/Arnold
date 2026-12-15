"""Home: the stage, the chat pane and the activity adapter on the real Services (offscreen)."""
from __future__ import annotations

import pytest

from arnold.core.credentials import CredentialStore
from helpers import pump, wait_until


@pytest.fixture
def home(qapp, keyring_backend):
    from arnold.services import Services
    from arnold.ui import theme
    from arnold.ui.main_window import MainWindow

    theme.apply(qapp)
    services = Services(credentials=CredentialStore(backend=keyring_backend))
    services.start(scan_cache=False)
    window = MainWindow(services)
    window.resize(1300, 820)
    window.show()
    yield window, services
    window.close()
    pump(qapp, 0.1)


def test_starts_hollow_then_usable_with_a_truthful_status(qapp, home):
    window, services = home
    assert not window.home.chat_open                          # a normal launch starts with chat closed
    assert wait_until(qapp, lambda: window.stage.eye.usable, 3)
    assert window.header.status_button.text_value == "Reasoning off"
    assert window.header.stop.isHidden()


def test_greeting_is_spoken_first_and_only_once(qapp, home):
    window, services = home
    window.request_greeting()
    assert wait_until(qapp, lambda: services.chat.conversation.messages, 3)
    window.request_greeting()
    pump(qapp, 0.4)
    messages = services.chat.conversation.messages
    assert len(messages) == 1 and messages[0]["kind"] == "greeting"
    assert messages[0]["backend"] == "Arnold (scripted)"       # no model: honest fixed line


def test_chat_toggle_and_escape_order(qapp, home):
    window, services = home
    window.toggle_chat()
    assert window.home.chat_open and window.header.chat.isChecked()
    assert wait_until(qapp, lambda: window.home.spring.at_rest, 3)
    assert window.chat.width() > 290 and window.stage.width() + window.home.chat_rect().width() == window.home.width()
    assert window.stage.show_diagram({"title": "t", "root": "r", "branches": ["a", "b"]})
    assert wait_until(qapp, lambda: window.stage.graphic_visible, 2)      # shown once the host has rendered
    window.stage.setFocus()
    window._escape()                                            # graphic first ...
    assert not window.stage.graphic_visible and window.home.chat_open
    window._escape()                                            # ... then chat
    assert not window.home.chat_open and not window.header.chat.isChecked()


def test_a_reply_with_a_diagram_opens_it_on_the_stage(qapp, home):
    window, services = home
    message = services.chat.conversation.add(
        "assistant", 'Here.\n```diagram\n{"title": "Plan", "root": "Me", "branches": ["A", "B"]}\n```')
    window.activity._maybe_show_diagram(message)
    assert wait_until(qapp, lambda: window.stage.graphic_visible, 2)
    spec = window.stage.owner["spec"]                            # an older diagram block, as a v1 graph
    assert spec["kind"] == "graph" and spec["title"] == "Plan"
    assert {n["label"] for n in spec["nodes"]} == {"Me", "A", "B"}


def test_rail_navigation_keeps_home_alive(qapp, home):
    window, services = home
    for name in ("memory", "models", "browser", "settings", "logs", "home"):
        window.show_page(name)
        pump(qapp, 0.02)
        assert window.stack.currentWidget() is window.pages[name] and window.rail.current == name
    window.show_page("chat")
    assert window.stack.currentWidget() is window.home and window.home.chat_open
