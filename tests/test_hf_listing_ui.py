"""Window-level tests for the Hugging Face section in Local mode.

All lookups are mocked: no helper process is started, no network is touched,
and nothing is downloaded.
"""
from __future__ import annotations

import sys

import pytest
from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtWidgets import QApplication

from src.arnold.hf_listing import (
    KIND_INVALID,
    KIND_NOT_FOUND,
    KIND_OFFLINE,
    KIND_RESTRICTED,
    KIND_TIMEOUT,
    KIND_UNSUPPORTED,
    build_error,
    build_listing,
)
from src.arnold.main import ArnoldWindow
from tests.test_hf_listing import FakeSibling


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


class StubListing(QObject):
    """Stands in for HfListingProcess; never spawns anything."""

    finished_lookup = Signal(dict)
    busy_changed = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self.busy = False
        self.calls = []
        self.refuse_next = False
        self.shutting_down = False

    def list_files(self, repo_id, revision=None):
        self.calls.append((repo_id, revision))
        if self.refuse_next:
            self.refuse_next = False
            return build_error(repo_id, "internal", "A listing is already running.")
        self.busy = True
        self.busy_changed.emit(True)
        self.busy = False
        self.busy_changed.emit(False)
        return None

    def shutdown(self) -> None:
        self.shutting_down = True


@pytest.fixture
def win(qapp, tmp_path):
    settings = QSettings(str(tmp_path / "arnold.ini"), QSettings.IniFormat)
    window = ArnoldWindow(listing=StubListing(), settings=settings)
    yield window
    window.hf_listing.shutdown()
    window.deleteLater()


def file_rows(window):
    return [
        window.hf_file_list.item(i).text()
        for i in range(window.hf_file_list.count())
    ]


# ----------------------------------------------------------------------
# Widgets exist
# ----------------------------------------------------------------------
def test_section_widgets_exist(win):
    assert win.hf_repo_input is not None
    assert win.btn_hf_list.text() == "List Files"
    assert win.hf_file_list.count() == 0


# ----------------------------------------------------------------------
# Successful listings render
# ----------------------------------------------------------------------
def test_listing_renders_files_and_sizes(win):
    payload = build_listing(
        "owner/repo",
        [
            FakeSibling("model-Q4_K_M.gguf", 4 * 1024 ** 3),
            FakeSibling("model-Q8_0.gguf", 8 * 1024 ** 3),
        ],
        revision="abc1234",
        total_files=9,
    )

    win.hf_repo_input.setText("owner/repo")
    win.btn_hf_list.click()
    assert win.hf_listing.calls == [("owner/repo", None)]

    win._handle_hf_listing(payload)

    rows = file_rows(win)
    assert len(rows) == 2
    assert any("model-Q4_K_M.gguf" in r and "4.0 GiB" in r for r in rows)
    assert any("model-Q8_0.gguf" in r and "8.0 GiB" in r for r in rows)

    status = win.hf_status.text()
    assert "owner/repo" in status
    assert "abc1234" in status
    assert "2 candidate files" in status
    assert "Candidates only" in status


def test_listing_reports_revision_used(win):
    payload = build_listing("o/r", [FakeSibling("m.gguf", 2 * 1024 ** 3)], revision="deadbeef")
    win._handle_hf_listing(payload)
    assert "deadbeef" in win.hf_status.text()


def test_listing_stores_full_paths_as_item_data(win):
    payload = build_listing("o/r", [FakeSibling("nested/deep/m.gguf", 2 * 1024 ** 3)])
    win._handle_hf_listing(payload)
    item = win.hf_file_list.item(0)
    assert item.data(0x0100) == "nested/deep/m.gguf"  # Qt.UserRole
    assert "nested/deep/m.gguf" in item.toolTip()


def test_split_shards_reported_as_excluded(win):
    payload = build_listing(
        "o/r",
        [
            FakeSibling("m.gguf", 4 * 1024 ** 3),
            FakeSibling("m-00001-of-00002.gguf", 4 * 1024 ** 3),
        ],
    )
    win._handle_hf_listing(payload)
    assert len(file_rows(win)) == 1
    assert "1 excluded" in win.hf_status.text()


def test_empty_listing_says_so(win):
    win._handle_hf_listing(build_listing("o/r", [FakeSibling("README.md", 10)]))
    assert file_rows(win) == []
    status = win.hf_status.text()
    assert "no single-file .gguf candidates" in status
    assert "Nothing was downloaded" in status


def test_unknown_size_rendered(win):
    win._handle_hf_listing(build_listing("o/r", [FakeSibling("mystery.gguf", None)]))
    assert "unknown" in file_rows(win)[0]


def test_second_listing_clears_previous_results(win):
    win._handle_hf_listing(build_listing("o/r", [FakeSibling("a.gguf", 2 * 1024 ** 3)]))
    assert len(file_rows(win)) == 1
    win.hf_repo_input.setText("o/r2")
    win.btn_hf_list.click()
    assert file_rows(win) == []
    win._handle_hf_listing(build_listing("o/r2", [FakeSibling("b.gguf", 2 * 1024 ** 3)]))
    assert len(file_rows(win)) == 1


# ----------------------------------------------------------------------
# Failure cases render useful messages
# ----------------------------------------------------------------------
@pytest.mark.parametrize("kind,expected", [
    (KIND_INVALID, "owner/repository"),
    (KIND_NOT_FOUND, "No public model repository"),
    (KIND_RESTRICTED, "gated"),
    (KIND_OFFLINE, "network connection"),
    (KIND_UNSUPPORTED, "not a model repository"),
    (KIND_TIMEOUT, "did not finish"),
])
def test_failure_messages_are_actionable(win, kind, expected):
    message = {
        KIND_INVALID: "Enter a repository id as owner/repository.",
        KIND_NOT_FOUND: "No public model repository with that id.",
        KIND_RESTRICTED: "That repository is gated. Arnold only lists public repositories.",
        KIND_OFFLINE: "Could not reach huggingface.co.",
        KIND_UNSUPPORTED: "That is not a model repository.",
        KIND_TIMEOUT: "The listing did not finish within 20s.",
    }[kind]
    win.hf_file_list.addItem("stale")
    win._handle_hf_listing(build_error("owner/repo", kind, message))

    assert file_rows(win) == []
    assert win.hf_status.text().startswith("[error]")
    assert expected in win.hf_status.text()


def test_not_found_mentions_the_repository(win):
    win._handle_hf_listing(
        build_error("typo/repo", KIND_NOT_FOUND, "No public model repository with that id.")
    )
    assert "typo/repo" in win.hf_status.text()


def test_non_dict_result_reports_error(win):
    win._handle_hf_listing(None)
    assert file_rows(win) == []
    assert "no result" in win.hf_status.text()


def test_refused_lookup_is_reported(win):
    win.hf_listing.refuse_next = True
    win.hf_repo_input.setText("owner/repo")
    win.btn_hf_list.click()
    assert win.hf_status.text().startswith("[error]")
    assert "already running" in win.hf_status.text()


# ----------------------------------------------------------------------
# Responsiveness / duplicate prevention
# ----------------------------------------------------------------------
def test_busy_disables_button_and_input(win):
    win.hf_listing.busy = True
    win.hf_listing.busy_changed.emit(True)
    assert win.btn_hf_list.isEnabled() is False
    assert win.hf_repo_input.isEnabled() is False

    win.hf_listing.busy = False
    win.hf_listing.busy_changed.emit(False)
    assert win.btn_hf_list.isEnabled() is True
    assert win.hf_repo_input.isEnabled() is True


def test_lookup_while_busy_is_not_queued(win):
    win.hf_listing.busy = True
    win.btn_hf_list.click()
    assert win.hf_listing.calls == []
    assert win.hf_status.text() == "A listing is already running."


# ----------------------------------------------------------------------
# Persistence and shutdown
# ----------------------------------------------------------------------
def test_repo_id_round_trips_through_settings(qapp, tmp_path):
    path = tmp_path / "hf.ini"
    settings = QSettings(str(path), QSettings.IniFormat)
    first = ArnoldWindow(listing=StubListing(), settings=settings)
    first.hf_repo_input.setText("owner/repo")
    first.save_settings()
    first.deleteLater()

    settings2 = QSettings(str(path), QSettings.IniFormat)
    second = ArnoldWindow(listing=StubListing(), settings=settings2)
    assert second.hf_repo_input.text() == "owner/repo"
    second.deleteLater()


def test_no_token_is_persisted(qapp, tmp_path):
    path = tmp_path / "hf-token.ini"
    settings = QSettings(str(path), QSettings.IniFormat)
    window = ArnoldWindow(listing=StubListing(), settings=settings)
    window.hf_repo_input.setText("owner/repo")
    window.save_settings()
    settings.sync()
    window.deleteLater()

    text = path.read_text(encoding="utf-8")
    assert "token" not in text.lower()
    assert "api_key" not in text.lower()


def test_close_shuts_down_the_lookup(win):
    win.close()
    assert win.hf_listing.shutting_down is True