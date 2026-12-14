"""Comprehensive test pipeline for Model Library, DetailsPanel, and Local Models workflow.
"""
from __future__ import annotations

import os
import sys
import pytest
from PySide6.QtCore import QEventLoop, QSettings, QTimer, Qt, QObject, Signal
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QLineEdit, QTabWidget, QListWidget

from src.arnold.local_runtime import STATE_READY, STATE_STOPPED
from src.arnold.main import ArnoldWindow
from src.arnold.routing import ChatRouter
from src.arnold.model_cards import ModelCard, DownloadedModelCard, DetailsPanel


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def pump(ms: int = 50) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class StubRuntime(QObject):
    state_changed = Signal(str)
    log_line = Signal(str)
    ready = Signal(int)
    failed = Signal(str)
    stopped = Signal()

    def __init__(self, state=STATE_READY, port=51234) -> None:
        super().__init__()
        self.state = state
        self.port = port

    def is_running(self) -> bool:
        return self.state == STATE_READY

    def start(self, *args, **kwargs) -> None:
        self.state = STATE_READY
        self.ready.emit(self.port)

    def stop(self) -> None:
        self.state = STATE_STOPPED
        self.stopped.emit()

    def shutdown(self) -> None:
        self.stop()


@pytest.fixture
def window(qapp, tmp_path):
    runtime = StubRuntime()
    router = ChatRouter(runtime, parent=None)
    settings = QSettings(str(tmp_path / "arnold-test.ini"), QSettings.IniFormat)
    win = ArnoldWindow(runtime=runtime, router=router, settings=settings)
    win.show()
    pump()
    yield win
    win.close()
    settings.clear()


def test_details_panel_no_text_stacking(window: ArnoldWindow):
    """Verify that switching between different model cards completely clears old text."""
    # Navigate to Models page
    window.nav_buttons[1].click()
    pump()

    details = window.details_panel

    # Select model 1
    m1 = window._synthetic_models[0]
    m2 = window._synthetic_models[1]

    window._on_model_card_clicked(m1["model_id"])
    pump()

    title_1 = details.title_label.text()
    assert m1["name"] in title_1

    # Now select model 2
    window._on_model_card_clicked(m2["model_id"])
    pump()

    title_2 = details.title_label.text()
    assert m2["name"] in title_2
    assert m1["name"] not in title_2

    # Check metadata labels count and content
    row_count = details.metadata_layout.count()
    assert row_count > 0

    # Simulate set_model_files and then set_model back
    dummy_files = [{"name": "test-q4.gguf", "size": 1024*1024, "size_text": "1 MiB"}]
    details.set_model_files(m2["repo_id"], "main", dummy_files, {})
    pump()

    # Back to model details
    details._restore_model_details()
    pump()
    assert details.title_label.text() == m2["name"]


def test_downloaded_models_tab_actions(window: ArnoldWindow, tmp_path):
    """Test full local models tab functionality: list, Use in Chat, Remove."""
    # Create a dummy model file
    model_file = tmp_path / "dummy_model.gguf"
    model_file.write_bytes(b"dummy GGUF content")

    model_data = {
        "name": "Dummy Local Model",
        "repo_id": "local/dummy",
        "filename": "dummy_model.gguf",
        "local_path": str(model_file),
        "size_text": "18 B"
    }

    # Add to registry
    window.model_registry.add_model(model_data)
    pump()

    # Navigate to Models page -> Downloaded tab
    window.nav_buttons[1].click()
    pump()
    window.model_library_tabs.setCurrentIndex(1)
    pump()

    # Check cards in downloaded container layout
    layout = window.downloaded_container_layout
    cards = []
    for i in range(layout.count()):
        widget = layout.itemAt(i).widget()
        if isinstance(widget, DownloadedModelCard):
            cards.append(widget)

    assert len(cards) >= 1
    card = next((c for c in cards if c.local_path == str(model_file)), None)
    assert card is not None

    # Click "Use in Chat"
    card.use_btn.click()
    pump()

    # Should switch to Chat page (index 0) and set local model path
    assert window.stacked_widget.currentIndex() == 0
    assert window.local_model_path == str(model_file)

    # Go back to Downloaded tab and test Remove
    window.nav_buttons[1].click()
    pump()
    window.model_library_tabs.setCurrentIndex(1)
    pump()

    # Click "Remove" button
    card.remove_btn.click()
    pump()

    # Verify model was removed from registry
    assert not any(m.get("local_path") == str(model_file) for m in window.model_registry.get_models())


def test_download_requested_flow(window: ArnoldWindow, tmp_path):
    """Test requesting a model download adds job and triggers handler."""
    window.nav_buttons[1].click()
    pump()

    file_info = {"name": "test-model.gguf", "size": 1000, "size_text": "1000 B"}
    window._on_download_requested("owner/test-repo", "main", file_info)
    pump()

    # Check that job was added to download tracker
    jobs = window.download_tracker.get_jobs()
    assert len(jobs) == 1
    assert jobs[0].filename == "test-model.gguf"
