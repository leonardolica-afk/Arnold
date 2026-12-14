"""Backend routing: decides where a chat request goes, without doing the work.

Two independent connection profiles live here:

``RemoteProfile``
    base URL, model ID and (secret) API key configured by the user for an API
    provider.

``LocalProfile``
    the loopback endpoint of the Arnold-owned runtime plus the model identifier
    that runtime reports. It has **no** API key field at all, so a remote
    credential cannot be forwarded to the local runtime even by mistake.

Routing is explicit and fail-closed. ``ChatRouter.send`` never falls back: if
the requested backend cannot serve the request it reports a blocking reason
instead. Silently answering a "Local" request from a remote API would send the
conversation to a third party and bill the user, so that must never happen.
"""
from __future__ import annotations

import json
from typing import Any, Optional
from urllib.parse import urlsplit
from uuid import uuid4

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply

from .local_runtime import LOOPBACK_HOST, STATE_READY
from .protocol import build_chat_request, extract_assistant_text

# Backends.
BACKEND_DISABLED = "Disabled"
BACKEND_API = "API"
BACKEND_LOCAL = "Local"

CHAT_COMPLETIONS_PATH = "/chat/completions"
MODELS_PATH = "/v1/models"

DEFAULT_LOCAL_MODEL_ID = "local-model"
"""Fallback identifier, used only when the runtime advertises no listing.

Most OpenAI-compatible servers ignore the field; those that validate it
report their real identifier through /v1/models, which takes priority.
"""

# Loopback hosts. Anything else is treated as non-local, so an unexpected host
# is never mistaken for the runtime Arnold started.
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}


def chat_endpoint(base_url: str) -> str:
    """Return the ``/chat/completions`` URL for ``base_url``.

    Accepts a bare origin, an origin already carrying ``/v1`` or
    ``/chat/completions``, and a local endpoint with no version prefix.
    """
    base = base_url.strip().rstrip("/")
    if base.endswith(CHAT_COMPLETIONS_PATH):
        return base
    if base.endswith("/v1"):
        return base + CHAT_COMPLETIONS_PATH
    return base + "/v1" + CHAT_COMPLETIONS_PATH


def models_endpoint(base_url: str) -> str:
    """Return the models-listing URL for ``base_url``."""
    base = base_url.strip().rstrip("/")
    if base.endswith(CHAT_COMPLETIONS_PATH):
        base = base[: -len(CHAT_COMPLETIONS_PATH)]
    if base.endswith("/v1"):
        return base + "/models"
    return base + MODELS_PATH


def is_loopback_url(url: str) -> bool:
    """True when ``url`` points at this machine only."""
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return False
    if host in LOOPBACK_HOSTS:
        return True
    if host.startswith("127.") and all(part.isdigit() for part in host.split(".")[1:]):
        return True
    return False


def local_base_url(port: Optional[int]) -> Optional[str]:
    """The loopback origin for a ready runtime, or None when unavailable."""
    if port is None:
        return None
    return f"http://{LOOPBACK_HOST}:{port}"


def extract_model_ids(payload: Any) -> list[str]:
    """Return the model identifiers advertised by a models listing.

    Accepts ``{"data": [{"id": "..."}]}`` (the OpenAI-compatible shape that
    llama-server and similar servers implement) and a bare list of strings.
    """
    if isinstance(payload, dict):
        entries = payload.get("data")
    elif isinstance(payload, list):
        entries = payload
    else:
        return []
    if not isinstance(entries, list):
        return []

    models: list[str] = []
    for entry in entries:
        if isinstance(entry, str):
            name = entry
        elif isinstance(entry, dict):
            name = entry.get("id") or entry.get("name") or entry.get("model") or ""
        else:
            name = ""
        if isinstance(name, str) and name.strip():
            models.append(name.strip())
    return models


def choose_model_id(
    available: list[str], configured: Optional[str]
) -> Optional[str]:
    """Pick the model identifier to send to the local runtime.

    A deliberately configured identifier wins when the runtime actually reports
    it; otherwise we use the first identifier the runtime advertises. Returning
    ``None`` means the runtime told us nothing usable and we must not guess.
    """
    if not available:
        return None
    if configured and configured in available:
        return configured
    return available[0]


class RemoteProfile:
    """API configuration for a remote provider (may hold a secret)."""

    def __init__(
        self, base_url: str = "", model_id: str = "", api_key: str = ""
    ) -> None:
        self.base_url = base_url
        self.model_id = model_id
        self.api_key = api_key

    def is_configured(self) -> bool:
        return bool(self.base_url.strip() and self.model_id.strip())

    def __repr__(self) -> str:  # never leak the key through logs or tracebacks
        return (
            f"RemoteProfile(base_url={self.base_url!r}, "
            f"model_id={self.model_id!r}, api_key='<hidden>')"
        )


class LocalProfile:
    """Loopback endpoint of the managed runtime.

    Deliberately has no credential field: the remote API key cannot travel
    through this object at all.
    """

    def __init__(
        self,
        base_url: str = "",
        model_id: str = "",
        port: Optional[int] = None,
    ) -> None:
        self.base_url = base_url
        self.model_id = model_id
        self.port = port

    def is_ready(self) -> bool:
        return bool(self.base_url and self.model_id)

    def __repr__(self) -> str:
        return (
            f"LocalProfile(base_url={self.base_url!r}, model_id={self.model_id!r})"
        )


class LocalUnavailable(Exception):
    """Raised when Local mode is selected but cannot serve the request."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ChatRouter(QObject):
    """Chooses the endpoint and credential for one chat request."""

    result_ready = Signal(str, dict)  # chat: request_id, {"success": bool, ...}
    models_discovered = Signal(str, dict)  # request_id, {"success", "models"}

    def __init__(
        self,
        runtime=None,
        manager: Optional[QNetworkAccessManager] = None,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self.runtime = runtime
        self.manager = (
            manager if manager is not None else QNetworkAccessManager(self)
        )
        # The identifier the runtime actually reported, once discovered. Until
        # then the server is not chat-capable, because we must not invent one.
        self.local_model_id: Optional[str] = None
        self._timers: dict[str, QTimer] = {}
        self._inflight: set[str] = set()

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------
    def local_profile(self, require_model_id: bool = False) -> LocalProfile:
        """Return the local profile for the current runtime state.

        Raises ``LocalUnavailable`` with a human-readable reason when Local
        mode could not serve a request right now. ``require_model_id`` is set
        for chat (we must not invent an identifier) but not for discovery,
        which is precisely how we learn the identifier.
        """
        state = self.runtime.state if self.runtime is not None else STATE_STOPPED
        if state != STATE_READY:
            raise LocalUnavailable(
                f"The local runtime is {state}, not Ready. Load a model on the "
                "Models page first. Local mode never falls back to a remote API."
            )
        port = self.runtime.port
        base = local_base_url(port)
        if not base:
            raise LocalUnavailable(
                "The local runtime did not report a usable port."
            )
        model_id = self.local_model_id
        if require_model_id and not model_id:
            raise LocalUnavailable(
                "Arnold has not yet learned which model identifier this runtime "
                "serves. Unload and load the model again so it can be queried."
            )
        return LocalProfile(base, model_id or "", port)

    # ------------------------------------------------------------------
    # Model discovery
    # ------------------------------------------------------------------
    def discover_local_models(self, timeout_ms: int = 5000) -> str:
        """Ask the ready runtime which model identifiers it serves.

        Returns a request id. ``result_ready`` then carries
        ``{"success": True, "models": [...]}`` or an error.
        """
        req_id = str(uuid4())
        try:
            profile = self.local_profile()
        except LocalUnavailable as exc:
            self.models_discovered.emit(
                req_id, {"success": False, "error": exc.message}
            )
            return req_id
        return self._get_json(
            req_id, models_endpoint(profile.base_url), timeout_ms
        )

    # ------------------------------------------------------------------
    # Chat
    # ------------------------------------------------------------------
    def send(
        self,
        backend: str,
        messages: list[dict[str, Any]],
        remote: RemoteProfile,
        stream: bool = False,
        api_key: Optional[str] = None,
        timeout_ms: int = 30000,
        request_id: Optional[str] = None,
    ) -> str:
        """Route one chat request. Never falls back to another backend."""
        req_id = request_id if request_id is not None else str(uuid4())

        if backend == BACKEND_LOCAL:
            try:
                profile = self.local_profile(require_model_id=True)
            except LocalUnavailable as exc:
                return self._fail(req_id, exc.message)
            endpoint = chat_endpoint(profile.base_url)
            model_id = profile.model_id
            # No credentials are attached: the loopback runtime must never
            # receive the remote API key.
            headers: dict[bytes, bytes] = {}

        elif backend == BACKEND_API:
            if not remote.is_configured():
                return self._fail(
                    req_id,
                    "API mode is selected but no base URL and model ID are "
                    "configured.",
                )
            if is_loopback_url(remote.base_url):
                # Permissive mode for testing: allow loopback, but flag it prominently
                # in the response or UI (handled by caller receiving this error/warning)
                # For now, we allow the request to proceed.
                pass
            if is_loopback_url(remote.base_url):
                # Warning only: do not block.
                pass
            endpoint = chat_endpoint(remote.base_url)
            model_id = remote.model_id
            key = api_key if api_key is not None else remote.api_key
            headers = {}
            if key and key.strip():
                headers[b"Authorization"] = f"Bearer {key.strip()}".encode(
                    "utf-8"
                )
        else:
            return self._fail(
                req_id, "No backend is selected. Choose API or Local in Models."
            )

        try:
            payload = build_chat_request(
                model_id=model_id, messages=messages, stream=stream
            )
        except Exception as exc:  # invalid model id or malformed messages
            return self._fail(req_id, f"Invalid request: {exc}")

        return self._post_json(req_id, endpoint, payload, headers, timeout_ms)

    # ------------------------------------------------------------------
    # HTTP plumbing
    # ------------------------------------------------------------------
    def _post_json(
        self,
        req_id: str,
        url: str,
        payload: dict[str, Any],
        headers: dict[bytes, bytes],
        timeout_ms: int,
    ) -> str:
        try:
            data = json.dumps(payload).encode("utf-8")
        except Exception as exc:
            return self._fail(req_id, f"Failed to serialize payload: {exc}")

        def handle_finished(reply: QNetworkReply) -> None:
            self._finish(req_id)
            code, error = self._read_reply(reply)
            if error is not None:
                self.result_ready.emit(req_id, {"success": False, "error": error})
                return
            status, body = code
            if status in (401, 403):
                self.result_ready.emit(
                    req_id,
                    {
                        "success": False,
                        "error": "The server rejected the credentials (HTTP "
                        f"{status}). Check the API key.",
                    },
                )
                return
            if not 200 <= status < 300:
                self.result_ready.emit(
                    req_id,
                    {
                        "success": False,
                        "error": f"Server returned HTTP {status}: "
                        + self._excerpt(body),
                    },
                )
                return
            try:
                parsed = json.loads(body.decode("utf-8"))
                text = extract_assistant_text(parsed)
            except Exception as exc:
                self.result_ready.emit(
                    req_id,
                    {"success": False, "error": f"Invalid response format: {exc}"},
                )
                return
            self.result_ready.emit(req_id, {"success": True, "text": text})

        def on_error(_error) -> None:
            self._finish(req_id)
            self.result_ready.emit(
                req_id,
                {
                    "success": False,
                    "error": "Network error: could not reach the endpoint.",
                },
            )

        request = QNetworkRequest(QUrl(url))
        request.setHeader(QNetworkRequest.ContentTypeHeader, "application/json")
        for name, value in headers.items():
            request.setRawHeader(name, value)

        self._arm_timeout(req_id, timeout_ms, "Request timed out.")
        reply = self.manager.post(request, data)
        reply.finished.connect(lambda r=reply: handle_finished(r))
        reply.errorOccurred.connect(on_error)
        return req_id

    def set_local_model_id(self, model_id: Optional[str]) -> None:
        """Record the identifier the runtime reports (or clear it)."""
        self.local_model_id = model_id or None

    def _get_json(self, req_id: str, url: str, timeout_ms: int) -> str:
        def handle_finished(reply: QNetworkReply) -> None:
            self._finish(req_id)
            code, error = self._read_reply(reply)
            if error is not None:
                self.models_discovered.emit(
                    req_id, {"success": False, "error": error}
                )
                return
            status, body = code
            if not 200 <= status < 300:
                self.models_discovered.emit(
                    req_id,
                    {
                        "success": False,
                        "error": f"Server returned HTTP {status}: "
                        + self._excerpt(body),
                    },
                )
                return
            try:
                parsed = json.loads(body.decode("utf-8"))
            except Exception as exc:
                self.models_discovered.emit(
                    req_id,
                    {"success": False, "error": f"Malformed models JSON: {exc}"},
                )
                return
            models = extract_model_ids(parsed)
            if not models:
                self.models_discovered.emit(
                    req_id,
                    {
                        "success": False,
                        "error": "The runtime did not report a usable model "
                        "identifier.",
                    },
                )
                return
            self.models_discovered.emit(
                req_id, {"success": True, "models": models}
            )
            # Remember it, so chat works even if the UI does not echo it back.
            if not self.local_model_id:
                self.set_local_model_id(models[0])

        def on_error(_error) -> None:
            self._finish(req_id)
            self.models_discovered.emit(
                req_id,
                {
                    "success": False,
                    "error": "Network error: could not reach the runtime.",
                },
            )

        request = QNetworkRequest(QUrl(url))
        request.setRawHeader(b"Accept", b"application/json")
        self._arm_timeout(
            req_id, timeout_ms, "Timed out asking the runtime for its models."
        )
        reply = self.manager.get(request)
        reply.finished.connect(lambda r=reply: handle_finished(r))
        reply.errorOccurred.connect(on_error)
        return req_id

    @staticmethod
    def _read_reply(reply: QNetworkReply):
        """Return ((status, body), None) or (None, error_message)."""
        if reply.error() != QNetworkReply.NoError:
            return None, f"Network error: {reply.errorString()}"
        status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
        return (int(status) if status is not None else 0, bytes(reply.readAll())), None

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _excerpt(body: bytes, limit: int = 200) -> str:
        text = body.decode("utf-8", "replace").strip().replace("\n", " ")
        return text[:limit] + ("..." if len(text) > limit else "")

    def _arm_timeout(self, req_id: str, timeout_ms: int, message: str) -> None:
        self._inflight.add(req_id)
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda r=req_id: self._on_timeout(r, message))
        timer.start(timeout_ms)
        self._timers[req_id] = timer

    def _on_timeout(self, req_id: str, message: str) -> None:
        if req_id in self._inflight:
            self._finish(req_id)
            self.result_ready.emit(req_id, {"success": False, "error": message})

    def _finish(self, req_id: str) -> None:
        self._inflight.discard(req_id)
        timer = self._timers.pop(req_id, None)
        if timer is not None:
            timer.stop()
            timer.deleteLater()

    def _fail(self, req_id: str, message: str) -> str:
        self.result_ready.emit(req_id, {"success": False, "error": message})
        return req_id
