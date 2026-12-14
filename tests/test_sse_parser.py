from __future__ import annotations

import json
import pytest

from src.arnold.sse_parser import SSEParser

def test_parser_single_complete_event_lf():
    parser = SSEParser()
    chunk = b'data: {"choices": [{"delta": {"content": "hello"}}]}\n\n'
    results = list(parser.parse(chunk))
    assert results == [("delta", "hello")]

def test_parser_single_complete_event_crlf():
    parser = SSEParser()
    chunk = b'data: {"choices": [{"delta": {"content": "world"}}]}\r\n\r\n'
    results = list(parser.parse(chunk))
    assert results == [("delta", "world")]

def test_parser_multiple_events_in_single_chunk():
    parser = SSEParser()
    chunk = (
        b'data: {"choices": [{"delta": {"content": "hello"}}]}\n\n' +
        b'data: {"choices": [{"delta": {"content": " world"}}]}\n\n'
    )
    results = list(parser.parse(chunk))
    assert results == [("delta", "hello"), ("delta", " world")]

def test_parser_event_split_across_chunks():
    parser = SSEParser()
    chunk1 = b'data: {"choices": [{"delta": {"content": "part1"}}'
    chunk2 = b']}\n\n'
    
    results = list(parser.parse(chunk1))
    assert results == []
    
    results.extend(list(parser.parse(chunk2)))
    assert results == [("delta", "part1")]

def test_parser_data_prefix_split():
    parser = SSEParser()
    chunk1 = b"dat"
    chunk2 = b'a: {"choices": [{"delta": {"content": "hello"}}]}\n\n'

    results = list(parser.parse(chunk1))
    assert results == []

    results.extend(list(parser.parse(chunk2)))
    assert results == [("delta", "hello")]

def test_parser_utf8_character_split():
    parser = SSEParser()
    chunk1_utf8_split = b'data: {"choices": [{"delta": {"content": "caf'
    chunk2_utf8_split = b'\xc3\xa9"}}]}\n\n'
    
    results = list(parser.parse(chunk1_utf8_split))
    assert results == []

    results.extend(list(parser.parse(chunk2_utf8_split)))
    assert results == [("delta", "café")]

def test_parser_done_marker():
    parser = SSEParser()
    chunk = b'data: {"choices": [{"delta": {"content": "final"}}]}\n\ndata: [DONE]\n\n'
    results = list(parser.parse(chunk))
    assert results == [("delta", "final"), ("done", "")]

def test_parser_malformed_json():
    parser = SSEParser()
    chunk = b'data: {"choices": [{"delta": {"content": "hello"}}]}\n\ndata: {invalid json}\n\n'
    results = list(parser.parse(chunk))
    assert len(results) == 2
    assert results[0] == ("delta", "hello")
    assert results[1][0] == "error"
    assert "Malformed JSON" in results[1][1]

def test_parser_empty_delta_content():
    parser = SSEParser()
    chunk = b'data: {"choices": [{"delta": {"role": "assistant"}}]}\n\n'
    results = list(parser.parse(chunk))
    assert results == []

def test_parser_empty_data_field():
    parser = SSEParser()
    chunk = b'data:\n\ndata: {"choices": [{"delta": {"content": "test"}}]}\n\n'
    results = list(parser.parse(chunk))
    assert results == [("delta", "test")]

def test_parser_comment_lines():
    parser = SSEParser()
    chunk = b': this is a comment\n\ndata: {"choices": [{"delta": {"content": "comment test"}}]}\n\n'
    results = list(parser.parse(chunk))
    assert results == [("delta", "comment test")]

def test_parser_interspersed_comments_and_empty_lines():
    parser = SSEParser()
    chunk = (
        b': comment 1\n\n' +
        b'data: {"choices": [{"delta": {"content": "first"}}]}\n\n' +
        b'\n' +
        b': comment 2\n' +
        b'data: {"choices": [{"delta": {"content": "second"}}]}\n\n'
    )
    results = list(parser.parse(chunk))
    assert results == [("delta", "first"), ("delta", "second")]

def test_parser_no_content_in_delta_but_valid_json():
    parser = SSEParser()
    chunk = b'data: {"choices": [{"delta": {"tool_calls": []}}]}\n\n'
    results = list(parser.parse(chunk))
    assert results == []

def test_parser_multiple_events_and_split_data_then_done():
    parser = SSEParser()
    chunk1 = b'data: {"choices": [{"delta": {"content": "hello"}}]}\n\ndata: {"choices": [{"delta": {"content": " wor'
    chunk2 = b'ld"}}]}\n\ndata: [DONE]\n\n'
    
    results = list(parser.parse(chunk1))
    assert results == [("delta", "hello")]
    
    results.extend(list(parser.parse(chunk2)))
    assert results == [("delta", "hello"), ("delta", " world"), ("done", "")]

def test_parser_done_terminates_processing():
    parser = SSEParser()
    chunk = b'data: [DONE]\n\ndata: {"choices": [{"delta": {"content": "ignored"}}]}\n\n'
    results = list(parser.parse(chunk))
    assert results == [("done", "")]

def test_parser_unparsable_utf8_at_end_of_chunk():
    parser = SSEParser()
    chunk1 = b'data: {"choices": [{"delta": {"content": "test"}}]}\n\ndata: {"choices": [{"delta": {"content": "\xc3'
    chunk2 = b'\xa9"}}]}\n\n'
    
    results = list(parser.parse(chunk1))
    assert results == [("delta", "test")]
    
    results.extend(list(parser.parse(chunk2)))
    assert results == [("delta", "test"), ("delta", "é")]
