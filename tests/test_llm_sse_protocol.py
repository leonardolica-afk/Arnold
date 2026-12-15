"""SSE parsing and request/response shaping (ported from test_sse_parser.py / test_protocol.py,
plus cases for reasoning content, server error events, finish/usage/timings and flush)."""
from __future__ import annotations

import pytest

from arnold.llm.protocol import build_chat_request, extract_assistant_text, extract_reasoning_text, json_schema_format
from arnold.llm.sse import SSEParser


def parse(*chunks: bytes) -> list:
    parser = SSEParser()
    out = []
    for chunk in chunks:
        out.extend(parser.parse(chunk))
    return out


def test_single_event_lf_and_crlf():
    assert parse(b'data: {"choices": [{"delta": {"content": "hello"}}]}\n\n') == [("delta", "hello")]
    assert parse(b'data: {"choices": [{"delta": {"content": "world"}}]}\r\n\r\n') == [("delta", "world")]


def test_multiple_events_in_one_chunk():
    chunk = (b'data: {"choices": [{"delta": {"content": "hello"}}]}\n\n'
             b'data: {"choices": [{"delta": {"content": " world"}}]}\n\n')
    assert parse(chunk) == [("delta", "hello"), ("delta", " world")]


def test_event_split_across_chunks():
    parser = SSEParser()
    assert list(parser.parse(b'data: {"choices": [{"delta": {"content": "part1"}}')) == []
    assert list(parser.parse(b']}\n\n')) == [("delta", "part1")]


def test_data_prefix_split():
    assert parse(b"dat", b'a: {"choices": [{"delta": {"content": "hello"}}]}\n\n') == [("delta", "hello")]


def test_utf8_character_split_across_chunks():
    assert parse(b'data: {"choices": [{"delta": {"content": "caf', b'\xc3\xa9"}}]}\n\n') == [("delta", "café")]


def test_utf8_split_after_a_complete_event():
    chunk1 = b'data: {"choices": [{"delta": {"content": "test"}}]}\n\ndata: {"choices": [{"delta": {"content": "\xc3'
    assert parse(chunk1, b'\xa9"}}]}\n\n') == [("delta", "test"), ("delta", "é")]


def test_done_marker_and_nothing_after_it():
    assert parse(b'data: {"choices": [{"delta": {"content": "final"}}]}\n\ndata: [DONE]\n\n') == [
        ("delta", "final"), ("done", "")]
    assert parse(b'data: [DONE]\n\ndata: {"choices": [{"delta": {"content": "ignored"}}]}\n\n') == [("done", "")]


def test_malformed_json_is_reported_not_swallowed():
    out = parse(b'data: {"choices": [{"delta": {"content": "hello"}}]}\n\ndata: {invalid json}\n\n')
    assert out[0] == ("delta", "hello")
    assert out[1][0] == "error" and "Malformed JSON" in out[1][1]


def test_events_without_content_yield_nothing():
    assert parse(b'data: {"choices": [{"delta": {"role": "assistant"}}]}\n\n') == []
    assert parse(b'data: {"choices": [{"delta": {"tool_calls": []}}]}\n\n') == []
    assert parse(b'data:\n\ndata: {"choices": [{"delta": {"content": "test"}}]}\n\n') == [("delta", "test")]


def test_comments_and_blank_lines_are_ignored():
    chunk = (b': comment 1\n\n' b'data: {"choices": [{"delta": {"content": "first"}}]}\n\n' b'\n'
             b': comment 2\n' b'data: {"choices": [{"delta": {"content": "second"}}]}\n\n')
    assert parse(chunk) == [("delta", "first"), ("delta", "second")]


def test_split_data_then_done():
    out = parse(b'data: {"choices": [{"delta": {"content": "hello"}}]}\n\ndata: {"choices": [{"delta": {"content": " wor',
                b'ld"}}]}\n\ndata: [DONE]\n\n')
    assert out == [("delta", "hello"), ("delta", " world"), ("done", "")]


def test_reasoning_content_is_kept_separate():
    out = parse(b'data: {"choices": [{"delta": {"reasoning_content": "thinking"}}]}\n\n'
                b'data: {"choices": [{"delta": {"content": "answer"}}]}\n\n')
    assert out == [("reasoning", "thinking"), ("delta", "answer")]


def test_server_error_object_becomes_an_error_event():
    out = parse(b'data: {"error": {"message": "context overflow"}}\n\n')
    assert out == [("error", "Server error: context overflow")]


def test_finish_reason_usage_and_timings_are_recorded():
    parser = SSEParser()
    list(parser.parse(b'data: {"choices": [{"delta": {}, "finish_reason": "length"}], '
                      b'"usage": {"completion_tokens": 5}, "timings": {"predicted_per_second": 9.5}}\n\n'))
    assert parser.finish_reason == "length"
    assert parser.usage == {"completion_tokens": 5}
    assert parser.timings == {"predicted_per_second": 9.5}


def test_flush_processes_a_final_line_without_newline():
    parser = SSEParser()
    assert list(parser.parse(b'data: {"choices": [{"delta": {"content": "tail"}}]}')) == []
    assert list(parser.flush()) == [("delta", "tail")]


def test_invalid_utf8_does_not_stall_the_stream():
    out = parse(b'data: {"choices": [{"delta": {"content": "a\xff"}}]}\n\n',
                b'data: {"choices": [{"delta": {"content": "b"}}]}\n\n')
    assert [kind for kind, _ in out] == ["delta", "delta"]
    assert out[1] == ("delta", "b")


# -- protocol ---------------------------------------------------------------------
def test_build_chat_request_success():
    req = build_chat_request("gpt-4", [{"role": "user", "content": "Hello"}], stream=False)
    assert req == {"model": "gpt-4", "messages": [{"role": "user", "content": "Hello"}], "stream": False}


def test_build_chat_request_optional_fields():
    req = build_chat_request("m", [{"role": "system", "content": "s"}], True, temperature=0.2, max_tokens=50,
                             response_format=json_schema_format("x", {"type": "object"}))
    assert req["temperature"] == 0.2 and req["max_tokens"] == 50
    assert req["response_format"]["json_schema"]["name"] == "x"


@pytest.mark.parametrize("model, messages", [
    ("", [{"role": "user", "content": "Hi"}]),
    ("gpt-4", "not a list"),
    ("gpt-4", [{"content": "Hi"}]),
    ("gpt-4", [{"role": "user", "content": 123}]),
    ("gpt-4", [{"role": "tool", "content": "x"}]),
])
def test_build_chat_request_validation(model, messages):
    with pytest.raises(ValueError):
        build_chat_request(model, messages)


def test_extract_assistant_text():
    resp = {"choices": [{"message": {"role": "assistant", "content": "Hello there!",
                                     "reasoning_content": "hmm"}}]}
    assert extract_assistant_text(resp) == "Hello there!"
    assert extract_reasoning_text(resp) == "hmm"


@pytest.mark.parametrize("bad", ["not a dict", {"choices": "not a list"}, {"choices": []},
                                 {"choices": [{"message": {"role": "assistant", "content": None}}]}])
def test_extract_assistant_text_validation(bad):
    with pytest.raises(ValueError):
        extract_assistant_text(bad)
