"""Shared fixtures. Every test runs against throw-away locations:

* ``ARNOLD_DATA_DIR``     a fresh temporary data directory per test (never the real store)
* ``HF_HUB_CACHE``        an empty temporary Hugging Face cache (the real cache is never scanned)
* ``ARNOLD_RUNTIMES_DIR`` an empty folder, so no real runtime (llama-server, Laya, browser) is
  used unless a test opts in explicitly (the ``integration`` tests)
* ``HF_HUB_OFFLINE=1``    no test talks to huggingface.co

They are set before any ``arnold``/``huggingface_hub`` import because some
values (the HF cache path) are read at import time.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

_SESSION_TMP = Path(tempfile.mkdtemp(prefix="arnold-tests-"))
os.environ["ARNOLD_DATA_DIR"] = str(_SESSION_TMP / "data")
os.environ["ARNOLD_RUNTIMES_DIR"] = str(_SESSION_TMP / "no-runtimes")
os.environ["HF_HUB_CACHE"] = str(_SESSION_TMP / "hf-cache")
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["ARNOLD_AUDIO_OUTPUT"] = "fake"     # never open the real speaker from a test
# Offscreen Chromium has no usable GPU context; software rendering (and the orbit's Canvas 2D fallback).
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--disable-gpu"

from helpers import FakeKeyring  # noqa: E402


def pytest_configure(config) -> None:
    config.addinivalue_line("markers", "integration: uses a real runtime installed under runtimes/ "
                                       "(skipped, with the reason, when it is not installed)")
    config.addinivalue_line("markers", "webengine: drives the real visual stage page in Qt WebEngine "
                                       "(other tests use a fake host with the same interface)")
    config.addinivalue_line("markers", "organic: keeps the eye's organic gaze layer on (tests/test_eye.py)")


@pytest.fixture(autouse=True)
def no_picture_places(monkeypatch):
    """No test asks Commons, Openverse or a website: a look for a picture that Wikipedia's stand-in does not have ends there."""
    from arnold.visual import sources

    def nobody(_look):
        raise OSError("no network in the tests")
    real = dict(sources._ASK)
    monkeypatch.setattr(sources, "_ASK", {place: lambda look, ask=ask: ask(look) if look.fetch else nobody(look) for place, ask in real.items()})


@pytest.fixture(autouse=True)
def destroy_new_windows():
    """Destroy the top-level widgets a test created, after its own fixtures closed them.

    A closed window is never freed by Python: lambdas connected to Qt signals are held from C++, so
    the window <-> services cycle cannot be collected. Half-way through the suite 750 hidden top-level
    widgets (34 main windows) were left, and every later ``theme.apply`` restyled all of them; the
    suite's rare native abort happened in exactly that event processing."""
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    before = {id(w) for w in app.topLevelWidgets()} if app is not None else set()
    yield
    app = QApplication.instance()
    if app is None:
        return
    import shiboken6

    from helpers import flush_deletes

    # Windows only: a popup with a parent (a filter popover) is listed as top-level too, but goes with
    # its parent; touching it after the parent was deleted would use freed memory.
    new = [w for w in app.topLevelWidgets() if id(w) not in before and w.parentWidget() is None]
    for w in new:
        if shiboken6.isValid(w):
            w.close()
            w.deleteLater()
    # Always, windows or not: Qt runs a deleteLater() only when control returns to an event loop, and a
    # test that calls e.g. chat.stop() from its own code and then only pumps processEvents() leaves the
    # delete queued. It then ran in whichever later test flushed deferred deletes, on objects of a test
    # long gone (a stopped chat request: the next window's deletion aborted the process). A short run of
    # a real event loop deletes them the way the app does (forcing them with sendPostedEvents outside a
    # loop aborted on a finished QProcess).
    flush_deletes()


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path, monkeypatch) -> Path:
    path = tmp_path / "data"
    monkeypatch.setenv("ARNOLD_DATA_DIR", str(path))
    return path


@pytest.fixture(autouse=True)
def fresh_web_search(monkeypatch):
    """A DuckDuckGo refusal pauses it for the process (``websearch._refused_until``): never across tests."""
    from arnold.core import websearch

    monkeypatch.setattr(websearch, "_refused_until", 0.0)


@pytest.fixture(autouse=True)
def fail_on_slot_exceptions(request):
    """An exception raised inside a Qt slot or callback is only printed by Qt (through
    ``sys.excepthook``) and the test would pass anyway; record it and fail the test instead."""
    import traceback

    caught: list = []
    previous = sys.excepthook

    def hook(kind, value, tb):
        caught.append("".join(traceback.format_exception(kind, value, tb)))
        previous(kind, value, tb)

    sys.excepthook = hook
    yield
    sys.excepthook = previous
    if caught:
        pytest.fail("exception raised inside a Qt callback during the test:\n" + caught[0], pytrace=False)


_STRAY: list = []


def _watch_stray_windows() -> None:
    """Note every plain window that Arnold's own code opens (the main window and popups aside)."""
    import traceback

    from PySide6.QtCore import QEvent, QObject, Qt
    from PySide6.QtWidgets import QApplication, QWidget

    class Watch(QObject):
        def eventFilter(self, obj, event) -> bool:  # noqa: N802
            if event.type() == QEvent.Type.Show and isinstance(obj, QWidget) and obj.windowType() == \
                    Qt.WindowType.Window and obj.parentWidget() is None and type(obj).__name__ != "MainWindow":
                caller = traceback.extract_stack()[-2]
                if "arnold" in Path(caller.filename).parts and "src" in Path(caller.filename).parts:
                    _STRAY.append(f"{type(obj).__name__} {obj.width()}x{obj.height()} shown by "
                                  f"{Path(caller.filename).name}:{caller.lineno}")
            return False

    started = QApplication.__init__

    def init(self, *args) -> None:
        started(self, *args)
        self._stray_watch = Watch()
        self.installEventFilter(self._stray_watch)

    QApplication.__init__ = init


_watch_stray_windows()


@pytest.fixture(autouse=True)
def no_stray_windows():
    """``setVisible(True)`` on a widget that is in no window yet opens one: the owner saw small white windows flash
    over Arnold whenever a list was rebuilt while something loaded (the fit badge of each model row, until 0.60)."""
    _STRAY.clear()
    yield
    found, _STRAY[:] = list(dict.fromkeys(_STRAY)), []
    if found:
        pytest.fail("Arnold opened a stray window: " + "; ".join(found), pytrace=False)


@pytest.fixture(autouse=True)
def no_graphics_card(monkeypatch):
    """What is free on this computer's graphics card must not decide a test: the ones about it bring their own."""
    from arnold.core import monitor

    monkeypatch.setattr(monitor, "graphics", lambda: None)


@pytest.fixture(autouse=True)
def visual_host_kind(request, monkeypatch):
    """The stage uses a fake visual host unless the test is marked ``webengine``."""
    if request.node.get_closest_marker("webengine") is None:
        from fakes.fake_visual_host import FakeVisualHost
        from arnold.ui import stage

        monkeypatch.setattr(stage.Stage, "host_factory", FakeVisualHost)
    yield


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtCore import QCoreApplication, Qt
    from PySide6.QtWidgets import QApplication

    if QApplication.instance() is None:
        QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def keyring_backend() -> FakeKeyring:
    return FakeKeyring()


@pytest.fixture
def fake_openai():
    from helpers import FakeOpenAI

    server = FakeOpenAI()
    yield server
    server.close()
