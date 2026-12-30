"""The one chat client against a local fake OpenAI-compatible server
(replaces test_transport.py, which tested the removed blocking transport)."""
from __future__ import annotations

import pytest

from arnold.llm.client import ChatClient, describe_http_error
from arnold.llm.endpoints import Endpoint, chat_endpoint
from helpers import pump, wait_until


def endpoint(server, kind="local", headers=None) -> Endpoint:
    return Endpoint(kind, chat_endpoint(server.url), "fake-model", "Fake", 4096, kind == "api",
                    headers if headers is not None else {"Authorization": "Bearer local-key-123456"})


def run(qapp, client, ep, stream, cancel_after_delta=False, timeout=15):
    results, deltas = [], []
    request = client.send(ep, [{"role": "user", "content": "hi"}], stream=stream, max_tokens=64)
    request.delta.connect(deltas.append)
    request.finished.connect(results.append)
    if cancel_after_delta:
        assert wait_until(qapp, lambda: deltas, timeout)
        request.cancel()
    assert wait_until(qapp, lambda: results, timeout), "the request never finished"
    pump(qapp, 0.05)
    assert len(results) == 1, "finished must be emitted exactly once"
    return results[0], deltas


def test_non_streaming_success(qapp, fake_openai):
    result, deltas = run(qapp, ChatClient(), endpoint(fake_openai), stream=False)
    assert result["ok"] and result["text"] == fake_openai.reply and result["finish_reason"] == "stop"
    assert result["usage"]["completion_tokens"] == 7 and result["endpoint_kind"] == "local"
    sent = fake_openai.posts()[-1]
    assert sent["path"] == "/v1/chat/completions"
    assert sent["payload"]["model"] == "fake-model" and sent["payload"]["stream"] is False
    assert sent["headers"]["Authorization"] == "Bearer local-key-123456"


def test_streaming_emits_deltas_in_order(qapp, fake_openai):
    fake_openai.behaviour = "stream"
    result, deltas = run(qapp, ChatClient(), endpoint(fake_openai), stream=True)
    assert result["ok"] and "".join(deltas) == fake_openai.reply == result["text"]
    assert result["first_token_s"] is not None and result["timings"] == {"predicted_per_second": 42.0}
    assert fake_openai.posts()[-1]["headers"]["Accept"] == "text/event-stream"


@pytest.mark.parametrize("behaviour, kind", [("http401", "auth"), ("http404", "not_found"), ("http500", "server"),
                                             ("malformed", "protocol")])
def test_failures_are_classified_and_never_become_a_reply(qapp, fake_openai, behaviour, kind):
    fake_openai.behaviour = behaviour
    result, deltas = run(qapp, ChatClient(), endpoint(fake_openai, "api"), stream=False)
    assert result["ok"] is False and result["kind"] == kind
    assert result["text"] == "" and deltas == [] and result["error"]


def test_an_empty_stream_is_an_error(qapp, fake_openai):
    fake_openai.behaviour = "empty_stream"
    result, _ = run(qapp, ChatClient(), endpoint(fake_openai), stream=True)
    assert result["ok"] is False and result["kind"] == "protocol"


def test_a_server_error_event_is_reported(qapp, fake_openai):
    fake_openai.behaviour = "server_error_event"
    result, _ = run(qapp, ChatClient(), endpoint(fake_openai), stream=True)
    assert result["ok"] is False and "model crashed" in result["error"]


def test_cancel_keeps_the_partial_text(qapp, fake_openai):
    fake_openai.behaviour = "slow_stream"
    fake_openai.reply = "one two three four five six seven"
    result, deltas = run(qapp, ChatClient(), endpoint(fake_openai), stream=True, cancel_after_delta=True)
    assert result["cancelled"] is True and result["kind"] == "cancelled" and result["ok"] is False
    assert result["text"] and result["text"] != fake_openai.reply


def test_connection_refused_is_a_network_error(qapp):
    import socket

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    ep = Endpoint("local", f"http://127.0.0.1:{port}/v1/chat/completions", "m", "x", 4096, False, {})
    results = []
    client = ChatClient()   # keep a reference: the request is the client's child
    client.send(ep, [{"role": "user", "content": "hi"}], stream=False).finished.connect(results.append)
    assert wait_until(qapp, lambda: results, 15)
    assert results[0]["ok"] is False and results[0]["kind"] == "network"


def test_http_error_text():
    assert describe_http_error(401, b'{"error": {"message": "invalid key"}}')[0] == "auth"
    kind, message = describe_http_error(429, b"slow down")
    assert kind == "rate_limit" and "429" in message
    assert describe_http_error(400, b'{"error": "context too long"}') == (
        "bad_request", "The server rejected the request (HTTP 400): context too long")


ORPHAN = """
import sys, time
sys.path[:0] = [{src!r}, {tests!r}]
from PySide6.QtCore import QCoreApplication, QObject
from arnold.llm.client import ChatClient
from arnold.llm.endpoints import Endpoint
from helpers import FakeOpenAI, flush_deletes, wait_until

class Owner(QObject):
    result = None
    def __init__(self):
        super().__init__()
        self.client = ChatClient(self)
    def ask(self, endpoint):
        request = self.client.send(endpoint, [{{"role": "user", "content": "hi"}}], stream=False)
        request.finished.connect(lambda result, r=request: self.over(r, result))
    def over(self, request, result):
        self.result = result
        time.sleep(0.05)                    # longer than one pass of the event loop: the delete stays queued
        request.release()

app = QCoreApplication([])
owner = Owner()
owner.ask(Endpoint("local", FakeOpenAI().url + "/v1/chat/completions", "m", "x", 4096, False))
assert wait_until(app, lambda: owner.result is not None, 10)
del owner                                   # only the request's own connection still holds it
flush_deletes()
print("alive")
"""


def test_a_finished_request_can_outlive_its_owner():
    """The suite's rare abort (up to 0.59): the owner died inside the destructor of its own request, by the last
    reference a connected slot held, and deleted that request a second time. A process of its own: it aborts."""
    import subprocess
    import sys
    from pathlib import Path

    here = Path(__file__).resolve().parent
    code = ORPHAN.format(src=str(here.parent / "src"), tests=str(here))
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert (run.returncode, run.stdout.strip()) == (0, "alive"), run.stderr[-600:]
