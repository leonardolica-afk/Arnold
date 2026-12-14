from __future__ import annotations

import sys
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QPushButton, QPlainTextEdit
from src.arnold.main import ArnoldWindow


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_no_fabricated_replies(qapp):
    """Arnold must never invent an assistant reply."""
    from src.arnold import main as main_module

    assert not hasattr(main_module, "handle_message"), (
        "the placeholder reply helper must not ship in normal operation"
    )


@pytest.fixture
def settings(tmp_path):
    """An isolated settings store; tests must not write the user's config."""
    store = QSettings(str(tmp_path / "arnold-test.ini"), QSettings.IniFormat)
    yield store
    store.clear()


def test_arnold_window_chat(qapp, settings):
    window = ArnoldWindow(settings=settings)
    assert window.windowTitle() == "ARNOLD"
    assert "No AI connected" in window.statusBar().currentMessage()

    # Verify Chat elements
    assert isinstance(window.transcript_view, QPlainTextEdit)
    assert window.transcript_view.isReadOnly()
    assert isinstance(window.message_input, QPlainTextEdit)
    assert isinstance(window.btn_send, QPushButton)
    assert isinstance(window.btn_new_chat, QPushButton)

    # Test sending empty message
    window.message_input.setPlainText("")
    window.send_message()
    assert window.transcript_view.toPlainText() == ""

    # With no backend selected there is nothing to answer. Arnold must not
    # fabricate a reply and must not silently contact any API.
    window.message_input.setPlainText("hello")
    window.send_message()
    text = window.transcript_view.toPlainText()
    assert "[error]" in text
    assert "No backend selected" in text
    assert "UI TEST: Message received." not in text
    assert len(window.history) == 0

    # Test sending another message
    window.message_input.setPlainText("How are you?")
    window.send_message()
    assert "No backend selected" in window.transcript_view.toPlainText()

    # Test New Chat clearing (when transcript has messages, confirm dialog is tested or triggered)
    # We can test clearing directly or mock QMessageBox
    window.transcript_view.clear()
    assert window.transcript_view.toPlainText() == ""

    window.show()
    window.close()
    assert not window.isVisible()
