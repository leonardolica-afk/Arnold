"""Asynchronous, cancellable chat-completion client (Qt networking).

One :class:`ChatRequest` per call. It emits ``delta``/``reasoning`` while
streaming and exactly one ``finished`` with a result dict:

    ok, text, reasoning, finish_reason, cancelled, error, kind, status,
    elapsed_s, first_token_s, usage, timings, endpoint_kind

Failures are classified (auth, not_found, rate_limit, server, network,
timeout, protocol, cancelled) and never turned into fake answers. Cancelling
aborts the HTTP request, so a local server stops generating too.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Callable, Optional

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from ..core import net
from ..core.qtlife import retire
from . import remote
from .endpoints import Endpoint
from .protocol import build_chat_request, extract_assistant_text, extract_reasoning_text
from .sse import SSEParser

log = logging.getLogger(__name__)

LOCAL_IDLE_TIMEOUT_MS = 180_000   # prompt processing on CPU can be slow
API_IDLE_TIMEOUT_MS = 90_000
CONTROL_TIMEOUT_MS = 5_000


def describe_http_error(status: int, body: bytes) -> tuple[str, str]:
    excerpt = body.decode("utf-8", "replace").strip().replace("\n", " ")
    try:
        parsed = json.loads(body.decode("utf-8", "replace"))
        if isinstance(parsed, list):                       # Google wraps its errors in a list
            parsed = next((x for x in parsed if isinstance(x, dict)), None)
        err = parsed.get("error") if isinstance(parsed, dict) else None
        if isinstance(err, dict) and err.get("message"):
            excerpt = str(err["message"])
        elif isinstance(err, str):
            excerpt = err
    except ValueError:
        pass
    excerpt = excerpt[:300]
    if net.sent_on(status):
        return "protocol", net.sent_on(status)
    if status in (401, 403):
        return "auth", f"The server rejected the credentials (HTTP {status}). Check the API key. {excerpt}".strip()
    if status == 404:
        return "not_found", f"Endpoint or model not found (HTTP 404). Check the base URL and model id. {excerpt}".strip()
    if status == 429:
        return "rate_limit", f"Rate limited by the provider (HTTP 429). {excerpt}".strip()
    if status == 400:
        return "bad_request", f"The server rejected the request (HTTP 400): {excerpt}"
    if status >= 500:
        return "server", f"Server error (HTTP {status}): {excerpt}"
    return "protocol", f"Unexpected HTTP {status}: {excerpt}"


def word_logprobs(choice: dict) -> list[float]:
    """The log-probability of each token of an answer, when they were asked for (``logprobs``); the end mark left out."""
    held = choice.get("logprobs")
    out = []
    for token in (held.get("content") or []) if isinstance(held, dict) else []:
        value = token.get("logprob") if isinstance(token, dict) else None
        if isinstance(value, (int, float)) and str(token.get("token", "")).strip() and not str(token["token"]).startswith("<|"):
            out.append(float(value))
    return out


class ChatRequest(QObject):
    delta = Signal(str)
    reasoning = Signal(str)
    progress = Signal(float)               # how much of the prompt a local model has read (0..1)
    finished = Signal(dict)

    def __init__(self, manager: QNetworkAccessManager, endpoint: Endpoint, payload: dict,
                 parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.endpoint = endpoint
        self.what = "reply"
        self.stream = bool(payload.get("stream"))
        self.asked_effort = "reasoning_effort" in payload      # a word some API models refuse
        self._parser = SSEParser()
        self._text: list[str] = []
        self._reasoning: list[str] = []
        self._done = False
        self._cancelled = False
        self._started = time.monotonic()
        self._first_token: Optional[float] = None
        self._status = 0
        self._stream_error = ""
        self._manager = manager
        req = net.request(endpoint.url, endpoint.headers, LOCAL_IDLE_TIMEOUT_MS if endpoint.kind == "local" else API_IDLE_TIMEOUT_MS)
        req.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        req.setRawHeader(b"Accept", b"text/event-stream" if self.stream else b"application/json")
        req.setAttribute(QNetworkRequest.Attribute.CacheLoadControlAttribute,
                         QNetworkRequest.CacheLoadControl.AlwaysNetwork)
        self._reply = manager.post(req, json.dumps(payload).encode("utf-8"))
        self._reply.readyRead.connect(self._on_ready_read)
        self._reply.finished.connect(self._on_finished)

    @property
    def text(self) -> str:
        return "".join(self._text)

    @property
    def active(self) -> bool:
        return not self._done

    def end_thinking(self, then: Optional[Callable[[bool], None]] = None) -> bool:
        """Ask a local llama-server to end this request's thinking now; the answer follows, from the thoughts so far.
        False when there is nothing to ask yet (no word came back). ``then`` hears whether the server did it: only one
        that was asked with ``reasoning_control`` does."""
        if self._done or not self._parser.id or self.endpoint.kind != "local":
            return False
        req = net.request(self.endpoint.url.rstrip("/") + "/control", self.endpoint.headers, CONTROL_TIMEOUT_MS)
        req.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        reply = self._manager.post(req, json.dumps({"id": self._parser.id, "action": "reasoning_end"}).encode("utf-8"))

        def heard() -> None:
            try:
                body = json.loads(bytes(reply.readAll()).decode("utf-8") or "{}")
                done = reply.error() == QNetworkReply.NetworkError.NoError and body.get("success") is True
            except (ValueError, AttributeError):
                done = False
            retire(reply)
            if then is not None:
                then(done)

        reply.finished.connect(heard)
        return True

    def cancel(self) -> None:
        if self._done:
            return
        self._cancelled = True
        self._reply.abort()  # triggers finished -> _on_finished

    def release(self) -> None:
        """Delete a request that is over, instead of a bare ``deleteLater()``.

        It leaves its owner first (``core/qtlife.py``): a slot connected to this request may hold the last reference to that
        owner."""
        retire(self)

    # -- streaming -------------------------------------------------------------
    def _status_code(self) -> int:
        value = self._reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        return int(value) if value is not None else 0

    def _on_ready_read(self) -> None:
        if self._done:
            return
        self._status = self._status_code()
        if not self.stream or not (200 <= self._status < 300):
            return  # buffered; handled when finished
        self._consume(self._parser.parse(bytes(self._reply.readAll())))

    def _consume(self, events) -> None:
        for kind, value in events:
            if kind == "delta":
                if self._first_token is None:
                    self._first_token = time.monotonic() - self._started
                self._text.append(value)
                self.delta.emit(value)
            elif kind == "reasoning":
                if self._first_token is None:
                    self._first_token = time.monotonic() - self._started
                self._reasoning.append(value)
                self.reasoning.emit(value)
            elif kind == "progress":
                self.progress.emit(float(value))
            elif kind == "error":
                self._stream_error = value

    def _on_finished(self) -> None:
        if self._done:
            return
        reply = self._reply
        status = self._status_code() or self._status
        error = reply.error()
        result = {"ok": False, "text": "", "reasoning": "", "finish_reason": None, "cancelled": False,
                  "error": "", "kind": "", "status": status, "usage": None, "timings": None,
                  "endpoint_kind": self.endpoint.kind}
        if self.stream and 200 <= status < 300:
            self._consume(self._parser.parse(bytes(reply.readAll())))
            self._consume(self._parser.flush())
        if self._cancelled:
            result.update(cancelled=True, kind="cancelled", error="Stopped by the user.")
        elif error == QNetworkReply.NetworkError.OperationCanceledError:
            result.update(kind="timeout", error="The model stopped responding (no data received in time).")
        elif status and not (200 <= status < 300):
            body = bytes(reply.readAll())
            kind, message = describe_http_error(status, body)
            result.update(kind=kind, error=message, **remote.trouble(status, body, bytes(reply.rawHeader("Retry-After")).decode("ascii", "replace")))
        elif error != QNetworkReply.NetworkError.NoError:
            result.update(kind="network", error=f"Network error: {reply.errorString()}")
        elif self.stream:
            if self._stream_error and not self._text:
                result.update(kind="protocol", error=self._stream_error)
            elif not self._parser.done and not self._text:
                result.update(kind="protocol", error="The stream ended without any content.")
            else:
                result.update(ok=True)
                if self._stream_error:
                    result["warning"] = self._stream_error
            result.update(finish_reason=self._parser.finish_reason, usage=self._parser.usage,
                          timings=self._parser.timings)
        else:
            body = bytes(reply.readAll())
            try:
                parsed = json.loads(body.decode("utf-8"))
                text = extract_assistant_text(parsed)
            except Exception as exc:  # noqa: BLE001 - reported as a protocol error
                result.update(kind="protocol", error=f"Invalid response from the server: {exc}")
            else:
                self._text = [text]
                self._reasoning = [extract_reasoning_text(parsed)]
                self._first_token = time.monotonic() - self._started
                choice = (parsed.get("choices") or [{}])[0]
                result.update(ok=True, finish_reason=choice.get("finish_reason"), usage=parsed.get("usage"),
                              timings=parsed.get("timings"), logprobs=word_logprobs(choice), tokens=(choice.get("logprobs") or {}).get("content") or [])
        result["text"] = self.text
        result["reasoning"] = "".join(self._reasoning)
        result["elapsed_s"] = round(time.monotonic() - self._started, 3)
        result["first_token_s"] = round(self._first_token, 3) if self._first_token is not None else None
        self._done = True
        retire(reply)
        self.finished.emit(result)


class ChatClient(QObject):
    sent = Signal(object, object)          # ChatRequest, its payload: before anything can come back (core/evidence.py)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.manager = QNetworkAccessManager(self)

    def send(self, endpoint: Endpoint, messages: list[dict], *, stream: bool = True,
             temperature: Optional[float] = None, max_tokens: Optional[int] = None,
             response_format: Optional[dict] = None, extra: Optional[dict] = None, what: str = "reply") -> ChatRequest:
        """``what`` the request is for, in a word; the server never sees it."""
        payload = build_chat_request(endpoint.model, messages, stream, temperature=temperature,
                                     max_tokens=max_tokens, response_format=response_format, extra=extra)
        request = ChatRequest(self.manager, endpoint, payload, self)
        request.what = what
        self.sent.emit(request, payload)
        return request
