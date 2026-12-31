"""Test helpers: event-loop pumping, a fake credential store, a GGUF writer and
an in-process OpenAI-compatible server. Nothing here touches the network or
real model weights."""
from __future__ import annotations

import json
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional

FAKES = Path(__file__).resolve().parent / "fakes"


# ---------------------------------------------------------------- event loop
def pump(app, seconds: float) -> None:
    from PySide6.QtCore import QEventLoop

    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
        time.sleep(0.005)


def flush_deletes() -> None:
    """Run what deleteLater() queued, the way the app's event loop does.

    Qt runs a deleteLater() only when control returns to an event loop; processEvents() (``pump``) does
    not, so a test that stops something from its own code leaves the delete queued for whoever runs a
    loop next. Call this while the objects' owners are still referenced."""
    from PySide6.QtCore import QEventLoop, QTimer

    loop = QEventLoop()
    QTimer.singleShot(0, loop.quit)
    loop.exec()


def wait_until(app, predicate, timeout: float = 10.0) -> bool:
    from PySide6.QtCore import QEventLoop

    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
        if predicate():
            return True
        time.sleep(0.005)
    return bool(predicate())


def instructions(system: str) -> str:
    """A system prompt without Arnold's own record (``about.brief()``, in every prompt since 0.41, and the longer record
    beside a question about Arnold). The record quotes the newest changes, which may hold any word: a check that a word is
    absent is a check on the instructions."""
    import re

    from arnold.core import about

    return re.sub(r"Your development record \(Arnold .*?(?=\n\n|\Z)", "", system.replace(about.brief(), ""), flags=re.S)


def front(message: dict) -> dict:
    """The view a reply is about: the first of its set (since 0.60 the views worked out from it stand beside it)."""
    from arnold.visual import sets

    return sets.views(message["visual"]["spec"])[0]


# ---------------------------------------------------------------- credentials
class FakeKeyring:
    """Stands in for the OS credential store (the real one is never written by tests)."""

    def __init__(self) -> None:
        self.data: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, name: str):
        return self.data.get((service, name))

    def set_password(self, service: str, name: str, value: str) -> None:
        self.data[(service, name)] = value

    def delete_password(self, service: str, name: str) -> None:
        if (service, name) not in self.data:
            raise KeyError(name)
        del self.data[(service, name)]


# ---------------------------------------------------------------- GGUF files
def _s(text: str) -> bytes:
    raw = text.encode("utf-8")
    return struct.pack("<Q", len(raw)) + raw


def make_gguf(path: Path, arch: str = "llama", ctx: int = 4096, layers: int = 2, heads: int = 4,
              embd: int = 64, file_type: int = 15, template: Optional[str] = "{{ messages }}",
              tensors: tuple = ((64, 64), (64,)), pad_to: int = 0, magic: bytes = b"GGUF") -> Path:
    """Write a small but well-formed GGUF v3 header (no real weights)."""
    kv = [("general.architecture", 8, _s(arch)), ("general.name", 8, _s("Test Model")),
          ("general.file_type", 4, struct.pack("<I", file_type)),
          (f"{arch}.context_length", 4, struct.pack("<I", ctx)),
          (f"{arch}.block_count", 4, struct.pack("<I", layers)),
          (f"{arch}.embedding_length", 4, struct.pack("<I", embd)),
          (f"{arch}.attention.head_count", 4, struct.pack("<I", heads))]
    if template is not None:
        kv.append(("tokenizer.chat_template", 8, _s(template)))
    body = bytearray(magic + struct.pack("<I", 3) + struct.pack("<Q", len(tensors)) + struct.pack("<Q", len(kv)))
    for key, vtype, value in kv:
        body += _s(key) + struct.pack("<I", vtype) + value
    for i, dims in enumerate(tensors):
        body += _s(f"blk.{i}.weight") + struct.pack("<I", len(dims))
        for d in dims:
            body += struct.pack("<Q", d)
        body += struct.pack("<I", 0) + struct.pack("<Q", 0)
    if pad_to and len(body) < pad_to:
        body += b"\0" * (pad_to - len(body))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(body))
    return path


# ---------------------------------------------------------------- fake OpenAI server
def refused(payload: dict) -> str:
    """What the real llama-server says about a field it does not take (b12977). Every request in the tests goes through it: 0.104 sent a
    value it refuses, no test noticed, and the fast way was off in every start."""
    n = payload.get("dry_penalty_last_n", 0)
    return "" if 0 <= n <= 2147483647 else f"Field 'dry_penalty_last_n': Value must be between 0 <= value <= 2147483647, but got {n}"


class FakeOpenAI:
    """In-process OpenAI-compatible server on 127.0.0.1 recording every request.

    ``logprob`` is given to every word when a request asks for them. ``/control`` ends a "think_slow" reply's thinking
    when ``control`` is set, as llama-server does.

    ``behaviour`` (settable per test): "ok" | "stream" | "http401" | "http404" | "http500" |
    "malformed" | "empty_stream" | "slow_stream" | "server_error_event".
    """

    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.behaviour = "ok"
        self.reply = "Hello from the fake model."
        self.script: list = []        # optional per-request replies (see do_POST)
        self.logprob = -0.01
        self.control = True
        self.over = threading.Event()  # "end the thinking" was asked for
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args) -> None:
                pass

            def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:  # noqa: N802
                outer.requests.append({"method": "GET", "path": self.path, "headers": dict(self.headers)})
                self._send(200, json.dumps({"data": [{"id": "fake-model"}]}).encode())

            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                payload = json.loads(self.rfile.read(length) or b"{}")
                outer.requests.append({"method": "POST", "path": self.path, "headers": dict(self.headers),
                                       "payload": payload})
                if self.path.endswith("/control"):
                    if outer.control:
                        outer.over.set()
                    return self._send(200, json.dumps({"success": outer.control}).encode())
                outer.over.clear()
                if refused(payload):
                    return self._send(400, json.dumps({"error": {"message": refused(payload)}}).encode())
                mode = outer.behaviour
                reply = outer.reply
                if outer.script:                     # per-request replies: text, or an HTTP status code
                    step = outer.script.pop(0)
                    if isinstance(step, int):
                        return self._send(step, b'{"error": {"message": "scripted failure"}}')
                    if isinstance(step, tuple) and step[0] == "delay":        # ("delay", seconds, reply)
                        time.sleep(step[1])
                        step = step[2]
                    if isinstance(step, tuple) and step[0] == "think":   # ("think", reasoning, reply, finish)
                        return self._think(step[1], step[2], step[3])
                    if isinstance(step, tuple) and step[0] == "think_slow":   # ("think_slow", parts, gap, reply)
                        return self._think_slow(step[1], step[2], step[3])
                    if isinstance(step, tuple) and step[0] == "needs_plain":   # 400 only for response_format
                        if "response_format" in payload:
                            outer.script.insert(0, step)
                            return self._send(400, b'{"error": {"message": "response_format not supported"}}')
                        step = step[1]
                    reply = step
                try:
                    if mode == "http401":
                        return self._send(401, b'{"error": {"message": "bad key"}}')
                    if mode == "http404":
                        return self._send(404, b'{"error": "no such model"}')
                    if mode == "http500":
                        return self._send(500, b"boom")
                    if mode == "malformed":
                        return self._send(200, b'{"choices": []}')
                    if payload.get("stream"):
                        return self._stream(mode, reply)
                    held = {"logprobs": {"content": [{"token": w, "logprob": outer.logprob} for w in reply.split()]}} \
                        if payload.get("logprobs") else {}
                    body = {"choices": [{"message": {"role": "assistant", "content": reply},
                                         "finish_reason": "stop", **held}],
                            "usage": {"completion_tokens": 7, "total_tokens": 20}}
                    self._send(200, json.dumps(body).encode())
                except (ConnectionError, OSError):
                    pass

            def _think(self, reasoning: str, reply: str, finish: str) -> None:
                """A reasoning model's streamed reply: thinking, then (maybe) an answer, then a finish reason."""
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Connection", "close")
                self.end_headers()
                chunks = [{"reasoning_content": reasoning}] + ([{"content": reply}] if reply else [])
                for delta in chunks:
                    self.wfile.write(f"data: {json.dumps({'choices': [{'delta': delta}]})}\n\n".encode())
                final = {"choices": [{"delta": {}, "finish_reason": finish}]}
                self.wfile.write(f"data: {json.dumps(final)}\n\ndata: [DONE]\n\n".encode())
                self.wfile.flush()

            def _think_slow(self, parts: list, gap: float, reply: str) -> None:
                """A reasoning model thinking aloud for a while: each part of its thinking ``gap`` seconds after
                the last, then the answer."""
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Connection", "close")
                self.end_headers()
                try:
                    for part in parts:
                        delta = {"id": "chatcmpl-1", "choices": [{"delta": {"reasoning_content": part}}]}
                        self.wfile.write(f"data: {json.dumps(delta)}\n\n".encode())
                        self.wfile.flush()
                        if outer.over.wait(gap):
                            break
                    delta = {"choices": [{"delta": {"content": reply}}]}
                    final = {"choices": [{"delta": {}, "finish_reason": "stop"}]}
                    self.wfile.write(f"data: {json.dumps(delta)}\n\ndata: {json.dumps(final)}\n\n"
                                     "data: [DONE]\n\n".encode())
                    self.wfile.flush()
                except (ConnectionError, OSError):
                    pass

            def _stream(self, mode: str, reply: str) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Connection", "close")
                self.end_headers()
                if mode == "empty_stream":
                    self.wfile.write(b": keep-alive\n\n")
                    self.wfile.flush()
                    return
                if mode == "server_error_event":
                    self.wfile.write(b'data: {"error": {"message": "model crashed"}}\n\n')
                    self.wfile.flush()
                    return
                if mode == "broken_stream":           # some words, then the server fails mid-reply
                    for i, word in enumerate(reply.split(" ")):
                        chunk = {"choices": [{"delta": {"content": (" " if i else "") + word}}]}
                        self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
                    self.wfile.write(b'data: {"error": {"message": "model crashed"}}\n\n')
                    self.wfile.flush()
                    return
                words = reply.split(" ")
                for i, word in enumerate(words):
                    chunk = {"choices": [{"delta": {"content": (" " if i else "") + word}}]}
                    self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
                    self.wfile.flush()
                    if mode == "slow_stream":
                        time.sleep(0.5)
                final = {"choices": [{"delta": {}, "finish_reason": "stop"}],
                         "timings": {"predicted_per_second": 42.0}}
                self.wfile.write(f"data: {json.dumps(final)}\n\ndata: [DONE]\n\n".encode())
                self.wfile.flush()

        class Server(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request, client_address) -> None:
                pass  # clients abort connections on purpose (cancel tests)

        self.server = Server(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def posts(self) -> list[dict]:
        return [r for r in self.requests if r["method"] == "POST" and not r["path"].endswith("/control")]

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class FakeRuntime:
    """The parts of LlamaServer that endpoint resolution reads."""

    def __init__(self, base_url: str = "", ready: bool = True, model: Optional[dict] = None) -> None:
        self.state = "ready" if ready else "stopped"
        self.base_url = base_url
        self.alias = "arnold-local"
        self.api_key = "local-runtime-key-123456"
        self.n_ctx = 8192
        self.model = model or {"filename": "Fake-7B-Q4_K_M.gguf", "key": "k1"}

    def is_ready(self) -> bool:
        return self.state == "ready"
