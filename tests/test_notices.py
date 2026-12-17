"""Notifications: the centre (no widgets) and the bell + panel in the real window."""
from __future__ import annotations

import pytest

from arnold.core.notices import ERROR, INFO, SUCCESS, WARNING, NoticeCenter
from helpers import pump


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def test_notices_are_newest_first_and_repeats_fold_into_a_counter(qapp):
    clock = Clock()
    c = NoticeCenter(clock=clock)
    c.post(INFO, "model", "Model ready: A")
    clock.t += 1
    c.post(ERROR, "download", "Download failed: x.gguf", "disk full")
    clock.t += 1
    again = c.post(ERROR, "download", "Download failed: x.gguf", "disk full")
    assert again.count == 2 and len(c.items()) == 2
    assert [n.title for n in c.items()] == ["Download failed: x.gguf", "Model ready: A"]
    assert c.unread == 2 and c.worst_unread == ERROR
    clock.t += 60                                   # outside the window: a new notice
    c.post(ERROR, "download", "Download failed: x.gguf", "disk full")
    assert len(c.items()) == 3
    c.mark_all_read()
    assert c.unread == 0 and c.worst_unread == ""
    c.clear()
    assert c.items() == []


def test_the_network_baseline_is_silent_and_changes_are_reported(qapp):
    c = NoticeCenter()
    c.set_online(True)
    assert c.items() == []                          # starting online is not news
    c.set_online(True)
    c.set_online(False)
    c.set_online(False)
    c.set_online(True)
    assert [(n.level, n.title) for n in c.items()] == [(SUCCESS, "Internet connection is back"),
                                                       (WARNING, "Internet connection lost")]
    offline = NoticeCenter()
    offline.set_online(False)
    assert [n.title for n in offline.items()] == ["No internet connection"]


def test_long_text_is_bounded(qapp):
    c = NoticeCenter()
    n = c.post("bogus", "x", "t " * 500, "d" * 5000)
    assert n.level == INFO and len(n.title) <= 160 and len(n.detail) <= 600


@pytest.fixture
def window(qapp, keyring_backend):
    from arnold.core.credentials import CredentialStore
    from arnold.services import Services
    from arnold.ui import theme
    from arnold.ui.main_window import MainWindow

    theme.apply(qapp)
    services = Services(credentials=CredentialStore(backend=keyring_backend))
    services.start(scan_cache=False)
    win = MainWindow(services)
    win.show()
    pump(qapp, 0.1)
    yield win, services
    win.close()
    pump(qapp, 0.1)


def test_events_reach_the_bell_and_the_panel(qapp, window):
    win, services = window
    assert win.header.bell.badge == ""
    services.runtime.failed.emit("llama-server exited with code 3")
    services.speech.voice_error.emit("The voice is off")
    services.chat.send("hello")                      # reasoning is off: a real error notice
    pump(qapp, 0.05)
    assert win.header.bell.badge == ERROR and services.notices.unread == 3
    win.header.bell.click()
    pump(qapp, 0.1)
    panel = win.notices_panel
    assert panel.isVisible()
    texts = [w.text() for w in panel.body.findChildren(type(win.header.activity))]
    assert any("The local model stopped" in t for t in texts) and any("exited with code 3" in t for t in texts)
    panel.hide()
    pump(qapp, 0.05)
    assert services.notices.unread == 0 and win.header.bell.badge == ""


def test_a_finished_download_is_reported_once(qapp, window):
    from arnold.models.downloads import COMPLETED, DownloadJob

    win, services = window
    job = DownloadJob("org/repo", "a" * 40, "m.gguf", state=COMPLETED)
    services.downloads._jobs[job.id] = job
    for _ in range(3):
        services.downloads.job_changed.emit(job.id)
    titles = [n.title for n in services.notices.items()]
    assert titles.count("Download finished: m.gguf") == 1
