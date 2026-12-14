"""Mocked routing tests: which backend a chat request reaches, and with what.

No real endpoint is contacted. Every HTTP exchange goes through a mock network
manager, and the local runtime is a stub with a controllable state, so Local
routing can be exercised without launching llama-server.
"""
from __future__ import annotations

import json
import sys

import pytest
from PySide6.QtCore import QEventLoop, QIODevice, QTimer
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QApplication

from src.arnold.local_runtime import STATE_FAILED, STATE_READY, STATE_STARTING, STATE_STOPPED
from src.arnold.routing import (
    BACKEND_API,
    BACKEND_DISABLED,
    BACKEND_LOCAL,
    ChatRouter,
    LocalUnavailable,
    RemoteProfile,
    chat_endpoint,
    choose_model_id,
    extract_model_ids,
    is_loopback_url,
    models_endpoint,
)


# ---------------------------------------------------------------------------
# Qt application
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def pump(ms: int = 400) -> None:
    """Run the event loop briefly so queued replies are delivered."""
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def all_headers(request: QNetworkRequest) -> dict[str, bytes]:
    """Every raw header on the request, lowercased.

    PySide6 wants a ``str`` header name and is lenient about case, so we
    enumerate ``rawHeaderList()`` (which yields QByteArray) and normalise.
    """
    out: dict[str, bytes] = {}
    for raw_name in request.rawHeaderList():
        name = bytes(raw_name).decode("latin-1")
        value = request.rawHeader(name)
        if value is None:
            value = request.rawHeader(name.encode("latin-1"))
        out[name.lower()] = bytes(value) if value is not None else b""
    return out


# ---------------------------------------------------------------------------
# Mock HTTP
# ---------------------------------------------------------------------------
class MockReply(QNetworkReply):
    def __init__(self, request, data: bytes = b"", error=QNetworkReply.NoError,
                 error_string: str = "") -> None:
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
        chunk = self._data[self._offset: self._offset + maxlen]
        self._offset += len(chunk)
        return chunk

    def abort(self) -> None:
        pass


class MockManager(QNetworkAccessManager):
    """Records every request so tests can assert exactly where traffic went."""

    def __init__(self, response: bytes = b"{}", status: int = 200) -> None:
        super().__init__()
        self.response = response
        self.status = status
        self.gets: list[tuple[str, QNetworkRequest]] = []
        self.posts: list[tuple[str, QNetworkRequest, bytes]] = []

    def get(self, request):
        self.gets.append((request.url().toString(), request))
        reply = MockReply(request, self.response)
        reply.setAttribute(QNetworkRequest.HttpStatusCodeAttribute, self.status)
        QTimer.singleShot(10, reply.finished)
        return reply

    def post(self, request, data):
        self.posts.append((request.url().toString(), request, bytes(data)))
        reply = MockReply(request, self.response)
        reply.setAttribute(QNetworkRequest.HttpStatusCodeAttribute, self.status)
        QTimer.singleShot(10, reply.finished)
        return reply

    @property
    def urls(self) -> list[str]:
        return [u for u, _ in self.gets] + [u for u, _, _ in self.posts]


ASSISTANT_REPLY = json.dumps(
    {"choices": [{"message": {"role": "assistant", "content": "hi there"}}]}
).encode("utf-8")

MODELS_REPLY = json.dumps(
    {"object": "list", "data": [{"id": "my-local-model", "object": "model"}]}
).encode("utf-8")


# ---------------------------------------------------------------------------
# Stub runtime
# ---------------------------------------------------------------------------
class StubRuntime:
    """A runtime whose state we control directly; no process is launched."""

    def __init__(self, state: str = STATE_READY, port=51234) -> None:
        self.state = state
        self.port = port


def make_router(
    qapp,
    runtime=None,
    response: bytes = ASSISTANT_REPLY,
    status: int = 200,
    local_model_id: str | None = "my-local-model",
):
    manager = MockManager(response, status)
    router = ChatRouter(runtime if runtime is not None else StubRuntime(), manager=manager)
    results: list[tuple[str, dict]] = []
    discovered: list[tuple[str, dict]] = []
    router.result_ready.connect(lambda rid, res: results.append((rid, res)))
    router.models_discovered.connect(lambda rid, res: discovered.append((rid, res)))
    # Tests stand in for a completed discovery: Arnold never invents an id.
    router.set_local_model_id(local_model_id)
    return router, manager, results, discovered


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------
def test_chat_endpoint_accepts_several_shapes():
    assert chat_endpoint("http://127.0.0.1:8080") == "http://127.0.0.1:8080/v1/chat/completions"
    assert chat_endpoint("https://api.x.com/v1") == "https://api.x.com/v1/chat/completions"
    assert chat_endpoint("https://api.x.com/v1/") == "https://api.x.com/v1/chat/completions"
    already = "https://api.x.com/v1/chat/completions"
    assert chat_endpoint(already) == already


def test_models_endpoint_accepts_several_shapes():
    assert models_endpoint("http://127.0.0.1:8080") == "http://127.0.0.1:8080/v1/models"
    assert models_endpoint("https://api.x.com/v1") == "https://api.x.com/v1/models"
    full = "https://api.x.com/v1/chat/completions"
    assert models_endpoint(full) == "https://api.x.com/v1/models"


def test_is_loopback_url():
    assert is_loopback_url("http://127.0.0.1:1234/v1")
    assert is_loopback_url("http://localhost:1234")
    assert not is_loopback_url("https://api.openai.com/v1")
    assert not is_loopback_url("http://127.0.0.1.evil.com/v1")


def test_extract_model_ids_handles_openai_shape_and_junk():
    assert extract_model_ids({"data": [{"id": "m1"}]}) == ["m1"]
    assert extract_model_ids({"data": ["m2"]}) == ["m2"]
    assert extract_model_ids({"nothing": 1}) == []
    assert extract_model_ids("nonsense") == []
    assert extract_model_ids({"data": [{"id": "  "}]}) == []


def test_choose_model_id_prefers_configured_but_only_if_advertised():
    assert choose_model_id(["a", "b"], "b") == "b"
    assert choose_model_id(["a", "b"], "zzz") == "a"
    assert choose_model_id(["a"], None) == "a"
    assert choose_model_id([], "a") is None


def test_local_profile_never_holds_a_credential():
    from src.arnold.routing import LocalProfile

    assert not hasattr(LocalProfile(), "api_key")
    assert "api_key" not in LocalProfile.__init__.__code__.co_varnames


def test_remote_profile_repr_hides_the_key():
    p = RemoteProfile("https://api.x.com/v1", "m", "sk-super-secret")
    assert "sk-super-secret" not in repr(p)


# ---------------------------------------------------------------------------
# Routing: Local
# ---------------------------------------------------------------------------
def test_local_chat_goes_to_the_loopback_endpoint(qapp):
    router, manager, results, discovered = make_router(qapp)
    remote = RemoteProfile("https://api.openai.com/v1", "gpt-4", "sk-remote-key")

    router.send(
        BACKEND_LOCAL,
        [{"role": "user", "content": "hello"}],
        remote=remote,
    )
    pump()

    assert len(manager.posts) == 1
    url, request, body = manager.posts[0]
    assert url == "http://127.0.0.1:51234/v1/chat/completions"
    assert results[0][1]["success"] is True
    assert results[0][1]["text"] == "hi there"


def test_local_request_never_carries_the_remote_api_key(qapp):
    """The single most important routing rule: no credential to loopback."""
    router, manager, results, discovered = make_router(qapp)
    remote = RemoteProfile("https://api.openai.com/v1", "gpt-4", "sk-remote-key")

    router.send(BACKEND_LOCAL, [{"role": "user", "content": "hi"}], remote=remote)
    pump()

    _url, request, _body = manager.posts[0]
    headers = all_headers(request)
    assert "authorization" not in headers
    assert "api-key" not in headers
    assert "x-api-key" not in headers
    # Nothing about the key leaked into the URL or the request body either.
    assert "sk-remote-key" not in request.url().toString()
    assert b"sk-remote-key" not in _body
    for value in headers.values():
        assert b"sk-remote-key" not in value


def test_api_key_is_never_sent_to_the_local_models_endpoint(qapp):
    router, manager, results, discovered = make_router(qapp, response=MODELS_REPLY)
    router.discover_local_models()
    pump()
    assert manager.gets
    url, request = manager.gets[0]
    assert url == "http://127.0.0.1:51234/v1/models"
    assert "authorization" not in all_headers(request)
    assert discovered[0][1]["success"] is True
    assert discovered[0][1]["models"] == ["my-local-model"]
    assert results == [], "discovery must not look like a chat reply"


# ---------------------------------------------------------------------------
# Routing: no silent fallback
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "state",
    [STATE_STOPPED, STATE_STARTING, STATE_FAILED],
)
def test_local_never_falls_back_to_an_api_when_the_runtime_is_unusable(qapp, state):
    router, manager, results, discovered = make_router(qapp, runtime=StubRuntime(state=state))
    remote = RemoteProfile("https://api.openai.com/v1", "gpt-4", "sk-remote-key")

    router.send(BACKEND_LOCAL, [{"role": "user", "content": "hi"}], remote=remote)
    pump()

    assert manager.urls == [], "no HTTP request may be made at all"
    assert results[0][1]["success"] is False
    assert "never falls back" in results[0][1]["error"]


def test_local_reports_a_clear_error_when_unavailable(qapp):
    router, manager, results, discovered = make_router(qapp, runtime=StubRuntime(state=STATE_STOPPED))
    router.send(BACKEND_LOCAL, [{"role": "user", "content": "hi"}], remote=RemoteProfile())
    pump()
    error = results[0][1]["error"]
    assert "Stopped" in error and "Ready" in error


def test_disabled_backend_sends_nothing(qapp):
    router, manager, results, discovered = make_router(qapp)
    router.send(BACKEND_DISABLED, [{"role": "user", "content": "hi"}], remote=RemoteProfile())
    pump()
    assert manager.urls == []
    assert results[0][1]["success"] is False


def test_discover_local_models_fails_when_not_ready(qapp):
    router, manager, results, discovered = make_router(
        qapp, runtime=StubRuntime(state=STATE_FAILED), response=MODELS_REPLY
    )
    router.discover_local_models()
    pump()
    assert manager.urls == []
    assert discovered[0][1]["success"] is False


# ---------------------------------------------------------------------------
# Routing: API
# ---------------------------------------------------------------------------
def test_api_chat_uses_the_remote_endpoint_and_key(qapp):
    router, manager, results, discovered = make_router(qapp)
    remote = RemoteProfile("https://api.openai.com/v1", "gpt-4", "sk-remote-key")

    router.send(BACKEND_API, [{"role": "user", "content": "hi"}], remote=remote)
    pump()

    url, request, _body = manager.posts[0]
    assert url == "https://api.openai.com/v1/chat/completions"
    assert all_headers(request)["authorization"] == b"Bearer sk-remote-key"
    assert results[0][1]["success"] is True


def test_api_mode_allows_loopback_for_testing(qapp):
    """Loopback is allowed with a warning."""
    router, manager, results, discovered = make_router(qapp)
    remote = RemoteProfile("http://127.0.0.1:51234/v1", "local-model", "")

    router.send(BACKEND_API, [{"role": "user", "content": "hi"}], remote=remote)
    pump()

    # Manager should have called the URL
    assert manager.urls != []
    assert "127.0.0.1" in manager.urls[0]


def test_api_mode_requires_configuration(qapp):
    router, manager, results, discovered = make_router(qapp)
    router.send(BACKEND_API, [{"role": "user", "content": "hi"}], remote=RemoteProfile())
    pump()
    assert manager.urls == []
    assert results[0][1]["success"] is False


def test_http_401_is_reported_as_a_credential_problem(qapp):
    router, manager, results, discovered = make_router(qapp, response=b'{"error":"bad key"}', status=401)
    router.send(
        BACKEND_API,
        [{"role": "user", "content": "hi"}],
        remote=RemoteProfile("https://api.x.com/v1", "m", "sk-bad"),
    )
    pump()
    assert results[0][1]["success"] is False
    assert "credentials" in results[0][1]["error"]


# ---------------------------------------------------------------------------
# Payload shape
# ---------------------------------------------------------------------------
def test_local_payload_uses_the_runtime_model_and_full_history(qapp):
    router, manager, results, discovered = make_router(qapp)
    history = [
        {"role": "user", "content": "first"},
        {"role": "assistant", "content": "reply"},
        {"role": "user", "content": "second"},
    ]
    router.send(BACKEND_LOCAL, history, remote=RemoteProfile())
    pump()

    _url, _request, body = manager.posts[0]
    payload = json.loads(body.decode("utf-8"))
    # The identifier is the one the runtime reported, never an invented one.
    assert payload["model"] == "my-local-model"
    assert payload["messages"] == history
    assert payload["stream"] is False


def test_local_refuses_to_chat_before_discovery_completes(qapp):
    """Without a discovered identifier we must not guess one."""
    router, manager, results, discovered = make_router(
        qapp, local_model_id=None
    )
    router.send(BACKEND_LOCAL, [{"role": "user", "content": "hi"}], remote=RemoteProfile())
    pump()
    assert manager.urls == []
    assert results[0][1]["success"] is False
    assert "model identifier" in results[0][1]["error"]


def test_streaming_flag_is_passed_through(qapp):
    router, manager, results, discovered = make_router(qapp)
    router.send(
        BACKEND_LOCAL,
        [{"role": "user", "content": "hi"}],
        remote=RemoteProfile(),
        stream=True,
    )
    pump()
    _url, _request, body = manager.posts[0]
    assert json.loads(body.decode("utf-8"))["stream"] is True


def test_no_hugging_face_contact_anywhere_in_the_local_path(qapp):
    """Local traffic must stay on loopback; Arnold never fetches a model."""
    router, manager, results, discovered = make_router(
        qapp, response=MODELS_REPLY, local_model_id=None
    )
    router.discover_local_models()
    pump()
    router.send(
        BACKEND_LOCAL,
        [{"role": "user", "content": "hi"}],
        remote=RemoteProfile(),
    )
    pump()

    assert manager.urls, "requests were made"
    for url in manager.urls:
        assert is_loopback_url(url), f"non-loopback request: {url}"
        assert "huggingface" not in url.lower()
        assert "hf.co" not in url.lower()


def test_model_discovery_reports_a_clear_error_when_the_listing_is_empty(qapp):
    router, manager, results, discovered = make_router(
        qapp, response=json.dumps({"data": []}).encode()
    )
    router.discover_local_models()
    pump()
    assert discovered[0][1]["success"] is False
    assert "model identifier" in discovered[0][1]["error"]


def test_local_profile_raises_with_a_reason_when_not_ready():
    router = ChatRouter(StubRuntime(state=STATE_STOPPED))
    with pytest.raises(LocalUnavailable) as exc:
        router.local_profile()
    assert "Ready" in str(exc.value)
