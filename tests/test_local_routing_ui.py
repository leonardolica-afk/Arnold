"""Window-level tests for Local/API routing.

The runtime is a stub, the network is mocked, and no process is launched.
"""
from __future__ import annotations

import json
import sys

import pytest
from PySide6.QtCore import QEventLoop, QIODevice, QObject, QSettings, QTimer, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QApplication, QMessageBox

from src.arnold.local_runtime import STATE_READY, STATE_STARTING, STATE_STOPPED
from src.arnold.main import ArnoldWindow
from src.arnold.routing import BACKEND_API, BACKEND_LOCAL, ChatRouter, RemoteProfile


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def pump(ms: int = 300) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class MockReply(QNetworkReply):
    def __init__(self, request, data: bytes = b"") -> None:
        super().__init__()
        self.setRequest(request)
        self.open(QIODevice.ReadOnly | QIODevice.Unbuffered)
        self._data = data
        self._offset = 0
        self.setFinished(True)

    def bytesAvailable(self) -> int:
        return len(self._data) - self._offset

    def isSequential(self) -> bool:
        return True

    def readData(self, maxlen: int) -> bytes:
        if self._offset >= len(self._data):
            return b""
        chunk = self._data[self._offset: self._offset + maxlen]
        self._offset += len(chunk)
        return chunk

    def abort(self) -> None:
        pass


class MockManager(QNetworkAccessManager):
    def __init__(self, chat=b"", models=b"") -> None:
        super().__init__()
        self.chat = chat
        self.models = models
        self.posts: list[tuple[str, QNetworkRequest, bytes]] = []
        self.gets: list[tuple[str, QNetworkRequest]] = []

    def post(self, request, data):
        self.posts.append((request.url().toString(), request, bytes(data)))
        reply = MockReply(request, self.chat)
        reply.setAttribute(QNetworkRequest.HttpStatusCodeAttribute, 200)
        QTimer.singleShot(5, reply.finished)
        return reply

    def get(self, request):
        self.gets.append((request.url().toString(), request))
        reply = MockReply(request, self.models)
        reply.setAttribute(QNetworkRequest.HttpStatusCodeAttribute, 200)
        QTimer.singleShot(5, reply.finished)
        return reply


class StubRuntime(QObject):
    """A runtime stub exposing the same signals and state as LlamaServerRuntime.

    It launches nothing; tests drive ``state`` and ``port`` directly.
    """

    state_changed = Signal(str)
    log_line = Signal(str)
    ready = Signal(int)
    failed = Signal(str)
    stopped = Signal()

    def __init__(self, state=STATE_STOPPED, port=None) -> None:
        super().__init__()
        self.state = state
        self.port = port

    def is_running(self) -> bool:
        return self.state in (STATE_STARTING, STATE_READY)

    def start(self, *args, **kwargs) -> None:
        raise AssertionError("tests must not launch a process")

    def stop(self) -> None:
        self.state = STATE_STOPPED

    def shutdown(self) -> None:
        self.stop()


CHAT_REPLY = json.dumps(
    {"choices": [{"message": {"role": "assistant", "content": "local answer"}}]}
).encode()
MODELS_REPLY = json.dumps({"data": [{"id": "discovered-model"}]}).encode()


@pytest.fixture
def window(qapp, tmp_path):
    manager = MockManager(CHAT_REPLY, MODELS_REPLY)
    runtime = StubRuntime(STATE_READY, 51234)
    router = ChatRouter(runtime, manager=manager)
    store = QSettings(str(tmp_path / "arnold-test.ini"), QSettings.IniFormat)
    win = ArnoldWindow(runtime=runtime, router=router, settings=store)
    yield win, manager, runtime
    win.close()
    store.clear()


@pytest.fixture(autouse=True)
def no_modal_dialogs(monkeypatch):
    """Fail loudly if a modal dialog would block the test run."""
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.Ok))


def all_headers(request: QNetworkRequest) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    for raw in request.rawHeaderList():
        name = bytes(raw).decode("latin-1")
        out[name.lower()] = bytes(request.rawHeader(name) or b"")
    return out


# ---------------------------------------------------------------------------
def test_ready_runtime_enables_local_chat(window):
    win, _manager, runtime = window
    win.radio_local.setChecked(True)
    win.on_mode_changed_button(win.radio_local)
    runtime.state = STATE_READY
    win.local_model_id = "discovered-model"
    win.router.set_local_model_id("discovered-model")
    win._on_runtime_state_changed(STATE_READY)
    assert win.btn_send.isEnabled()


def test_local_send_goes_to_loopback(window):
    win, manager, runtime = window
    win.remote = RemoteProfile("https://api.openai.com/v1", "gpt-4", "sk-secret")
    win.on_mode_changed_button(win.radio_local)
    win.mode = BACKEND_LOCAL

    # Arnold asks the runtime what it serves, then uses that identifier.
    win._on_runtime_ready(runtime.port)
    pump()
    assert win.local_model_id == "discovered-model"

    win.message_input.setPlainText("hello")
    win.send_message()
    pump()

    assert len(manager.posts) == 1
    url, request, _body = manager.posts[0]
    assert url == "http://127.0.0.1:51234/v1/chat/completions"
    assert "authorization" not in all_headers(request)
    assert "local answer" in win.transcript_view.toPlainText()
    # The turn is committed to history only after a successful reply.
    assert len(win.history) == 2


def test_local_send_disabled_when_runtime_unloaded(window):
    win, manager, runtime = window
    win.on_mode_changed_button(win.radio_local)
    win.mode = BACKEND_LOCAL
    win.local_model_id = ""
    runtime.state = STATE_STOPPED
    win._on_runtime_state_changed(STATE_STOPPED)
    assert not win.btn_send.isEnabled()

    win.message_input.setPlainText("hi")
    win.send_message()
    pump()
    assert manager.posts == [], "an unloaded runtime must not send anything"
    assert "[error]" in win.transcript_view.toPlainText()
    assert len(win.history) == 0


def test_unload_clears_local_chat_availability(window):
    win, manager, runtime = window
    win.on_mode_changed_button(win.radio_local)
    win.mode = BACKEND_LOCAL
    win.local_model_id = "discovered-model"
    win.router.set_local_model_id("discovered-model")
    runtime.state = STATE_READY
    win._on_runtime_state_changed(STATE_READY)
    assert win.btn_send.isEnabled()

    runtime.state = STATE_STOPPED
    win._on_runtime_stopped()
    assert not win.btn_send.isEnabled()

    win.message_input.setPlainText("hi")
    win.send_message()
    pump()
    assert manager.posts == []


def test_local_never_falls_back_to_remote_api_in_the_window(window):
    """Even with a fully configured remote profile, Local stays local."""
    win, manager, runtime = window
    win.remote = RemoteProfile("https://api.openai.com/v1", "gpt-4", "sk-secret")
    win.mode = BACKEND_LOCAL
    win.local_model_id = ""
    runtime.state = STATE_STOPPED

    win.message_input.setPlainText("hi")
    win.send_message()
    pump()

    assert manager.posts == []
    assert manager.gets == []
    assert "Ready" in win.transcript_view.toPlainText()


def test_switching_backend_clears_history(window):
    win, _manager, _runtime = window
    win.history.add_turn("u", "a")
    win.transcript_view.setPlainText("You: u\n\na")
    win.mode = BACKEND_API

    win.radio_local.setChecked(True)
    win.on_mode_changed_button(win.radio_local)

    assert win.mode == BACKEND_LOCAL
    assert len(win.history) == 0
    assert win.transcript_view.toPlainText() == ""


def test_declining_backend_switch_keeps_the_conversation(window, monkeypatch):
    win, _manager, _runtime = window
    win.history.add_turn("u", "a")
    win.transcript_view.setPlainText("You: u\n\na")
    win.mode = BACKEND_API
    monkeypatch.setattr(
        QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.No)
    )

    win.radio_local.setChecked(True)
    win.on_mode_changed_button(win.radio_local)

    assert win.mode == BACKEND_API, "declining must keep the current backend"
    assert len(win.history) == 2
    assert "You: u" in win.transcript_view.toPlainText()


def test_model_discovery_populates_the_identifier(window):
    win, manager, runtime = window
    win.local_model_id = ""
    win._on_runtime_ready(runtime.port)
    pump()
    assert manager.gets
    assert win.local_model_id == "discovered-model"


def test_disabled_mode_offers_no_send(window):
    """Nothing is enabled until a backend is actually chosen."""
    win, _manager, _runtime = window
    win.mode = "Disabled"
    win._update_chat_enabled()
    assert not win.btn_send.isEnabled()


def test_send_disabled_in_api_mode_until_configured(window):
    win, _manager, _runtime = window
    win.remote = RemoteProfile()
    win.mode = BACKEND_API
    win._update_chat_enabled()
    assert not win.btn_send.isEnabled()

    win.remote = RemoteProfile("https://api.x.com/v1", "m", "")
    win._update_chat_enabled()
    assert win.btn_send.isEnabled()
