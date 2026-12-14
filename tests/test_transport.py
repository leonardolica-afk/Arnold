from __future__ import annotations

import json
import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QByteArray, QIODevice, QTimer
from PySide6.QtNetwork import QNetworkReply, QNetworkAccessManager, QNetworkRequest

from src.arnold.transport import ChatApiTransport


class MockReply(QNetworkReply):
    def __init__(
        self,
        request: QNetworkRequest,
        data: bytes = b"",
        error: QNetworkReply.NetworkError = QNetworkReply.NoError,
        error_string: str = "",
    ) -> None:
        super().__init__()
        self.setRequest(request)
        self.open(QIODevice.ReadOnly | QIODevice.Unbuffered)
        self._data = data
        self._offset = 0
        self.setError(error, error_string)
        self.setFinished(True)

    def bytesAvailable(self) -> int:
        return len(self._data) - self._offset

    def isSequential(self) -> bool:
        return True

    def readData(self, maxlen: int) -> bytes:
        if self._offset >= len(self._data):
            return b""
        chunk = self._data[self._offset : self._offset + maxlen]
        self._offset += len(chunk)
        return chunk

    def abort(self) -> None:
        pass


class MockNetworkManager(QNetworkAccessManager):
    def __init__(
        self,
        response_data: bytes = b"",
        error: QNetworkReply.NetworkError = QNetworkReply.NoError,
        error_string: str = "",
    ) -> None:
        super().__init__()
        self.response_data = response_data
        self.error = error
        self.error_string = error_string
        self.last_request = None
        self.last_data = None

    def post(self, request, data) -> QNetworkReply:
        self.last_request = request
        self.last_data = data
        reply = MockReply(request, self.response_data, self.error, self.error_string)
        QTimer.singleShot(10, reply.finished)
        return reply


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_transport_success(qapp):
    response_payload = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": "Hello from mock API!"
                }
            }
        ]
    }
    manager = MockNetworkManager(response_data=json.dumps(response_payload).encode("utf-8"))
    transport = ChatApiTransport(manager=manager)

    results = []
    def on_response(req_id, res):
        results.append((req_id, res))

    transport.response_received.connect(on_response)

    messages = [{"role": "user", "content": "Hi"}]
    req_id = transport.send_chat_completion(
        base_url="https://api.openai.com/v1",
        model_id="gpt-4",
        messages=messages,
        api_key="sk-test-key",
    )

    loop = pytest.importorskip("PySide6.QtCore").QEventLoop()
    transport.response_received.connect(lambda *_: loop.quit())
    QTimer.singleShot(500, loop.quit)
    loop.exec()

    assert len(results) == 1
    r_id, res = results[0]
    assert r_id == req_id
    assert res["success"] is True
    assert res["text"] == "Hello from mock API!"

    assert manager.last_request.url().toString() == "https://api.openai.com/v1/chat/completions"
    auth_header = manager.last_request.rawHeader("Authorization")
    assert auth_header == b"Bearer sk-test-key"


def test_transport_http_error(qapp):
    manager = MockNetworkManager(
        error=QNetworkReply.ContentAccessDenied,
        error_string="Access Denied"
    )
    transport = ChatApiTransport(manager=manager)

    results = []
    transport.response_received.connect(lambda req_id, res: results.append(res))

    transport.send_chat_completion(
        base_url="https://api.openai.com/v1/",
        model_id="gpt-4",
        messages=[{"role": "user", "content": "Hi"}],
    )

    loop = pytest.importorskip("PySide6.QtCore").QEventLoop()
    transport.response_received.connect(lambda *_: loop.quit())
    QTimer.singleShot(500, loop.quit)
    loop.exec()

    assert len(results) == 1
    assert results[0]["success"] is False
    assert "Access Denied" in results[0]["error"]


def test_transport_malformed_response(qapp):
    manager = MockNetworkManager(response_data=b"not json")
    transport = ChatApiTransport(manager=manager)

    results = []
    transport.response_received.connect(lambda req_id, res: results.append(res))

    transport.send_chat_completion(
        base_url="https://api.openai.com/v1",
        model_id="gpt-4",
        messages=[{"role": "user", "content": "Hi"}],
    )

    loop = pytest.importorskip("PySide6.QtCore").QEventLoop()
    transport.response_received.connect(lambda *_: loop.quit())
    QTimer.singleShot(500, loop.quit)
    loop.exec()

    assert len(results) == 1
    assert results[0]["success"] is False
    assert "Malformed response JSON" in results[0]["error"]
