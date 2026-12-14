from __future__ import annotations

import pytest
from src.arnold.protocol import build_chat_request, extract_assistant_text


def test_build_chat_request_success():
    messages = [{"role": "user", "content": "Hello"}]
    req = build_chat_request("gpt-4", messages, stream=False)
    assert req == {
        "model": "gpt-4",
        "messages": [{"role": "user", "content": "Hello"}],
        "stream": False,
    }


def test_build_chat_request_validation():
    with pytest.raises(ValueError):
        build_chat_request("", [{"role": "user", "content": "Hi"}])
    with pytest.raises(ValueError):
        build_chat_request("gpt-4", "not a list")
    with pytest.raises(ValueError):
        build_chat_request("gpt-4", [{"content": "Hi"}])  # missing role
    with pytest.raises(ValueError):
        build_chat_request("gpt-4", [{"role": "user", "content": 123}])  # content not string


def test_extract_assistant_text_success():
    resp = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": "Hello there!",
                }
            }
        ]
    }
    assert extract_assistant_text(resp) == "Hello there!"


def test_extract_assistant_text_validation():
    with pytest.raises(ValueError):
        extract_assistant_text("not a dict")
    with pytest.raises(ValueError):
        extract_assistant_text({"choices": "not a list"})
    with pytest.raises(ValueError):
        extract_assistant_text({"choices": []})
    with pytest.raises(ValueError):
        extract_assistant_text({"choices": [{"message": {"role": "assistant", "content": None}}]})
