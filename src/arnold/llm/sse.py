"""Incremental parser for OpenAI-compatible chat-completion Server-Sent Events.

Bytes are buffered until a complete line (``\\n``) is available and only then
decoded. A newline byte never occurs inside a UTF-8 multi-byte sequence, so
characters split across network chunks are reassembled correctly, and a
genuinely invalid byte sequence is replaced instead of stalling the stream
(the previous parser re-buffered such a line forever).

``parse()`` yields ``(event, text)`` tuples:
    ("delta", text)      assistant content
    ("reasoning", text)  thinking content (``reasoning_content``), kept separate
    ("progress", share)  how much of the prompt was read ("0.42"; llama-server, when ``return_progress`` was asked for)
    ("error", message)   malformed data or a server-side error object
    ("done", "")         the ``[DONE]`` marker; nothing is parsed afterwards
``finish_reason``, ``usage``, ``timings`` and ``id`` (the completion's, needed to end its thinking) are recorded as
attributes.
"""
from __future__ import annotations

import json
from typing import Iterator, Literal, Optional

EventType = Literal["delta", "reasoning", "progress", "done", "error"]


class SSEParser:
    def __init__(self) -> None:
        self._buffer = bytearray()
        self.done = False
        self.finish_reason: Optional[str] = None
        self.usage: Optional[dict] = None
        self.timings: Optional[dict] = None
        self.id = ""

    def parse(self, chunk: bytes) -> Iterator[tuple[EventType, str]]:
        if self.done:
            return
        self._buffer.extend(chunk)
        while not self.done:
            idx = self._buffer.find(b"\n")
            if idx < 0:
                break
            raw = bytes(self._buffer[:idx])
            del self._buffer[: idx + 1]
            yield from self._line(raw.rstrip(b"\r").decode("utf-8", "replace"))

    def flush(self) -> Iterator[tuple[EventType, str]]:
        """Process a final line that arrived without a trailing newline."""
        if self._buffer and not self.done:
            raw = bytes(self._buffer)
            self._buffer.clear()
            yield from self._line(raw.rstrip(b"\r").decode("utf-8", "replace"))

    def _line(self, line: str) -> Iterator[tuple[EventType, str]]:
        if not line or line.startswith(":") or not line.startswith("data:"):
            return
        data = line[5:].strip()
        if not data:
            return
        if data == "[DONE]":
            self.done = True
            yield "done", ""
            return
        try:
            obj = json.loads(data)
        except json.JSONDecodeError as exc:
            yield "error", f"Malformed JSON in SSE data: {exc} (Data: {data[:200]})"
            return
        if not isinstance(obj, dict):
            return
        if obj.get("error") is not None:
            err = obj["error"]
            message = err.get("message") if isinstance(err, dict) else str(err)
            yield "error", f"Server error: {message}"
            return
        if isinstance(obj.get("usage"), dict):
            self.usage = obj["usage"]
        if isinstance(obj.get("timings"), dict):
            self.timings = obj["timings"]
        if isinstance(obj.get("id"), str):
            self.id = obj["id"]
        read = obj.get("prompt_progress")
        if isinstance(read, dict):
            try:
                total, cached = float(read.get("total") or 0), float(read.get("cache") or 0)
                if total > cached:                       # what the cache held was not read again
                    yield "progress", f"{min(1.0, max(0.0, (float(read.get('processed') or 0) - cached) / (total - cached))):.3f}"
            except (TypeError, ValueError):
                pass
        choices = obj.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            return
        choice = choices[0]
        delta = choice.get("delta")
        if not isinstance(delta, dict):
            delta = {}
        reasoning = delta.get("reasoning_content") or delta.get("reasoning")
        if isinstance(reasoning, str) and reasoning:
            yield "reasoning", reasoning
        content = delta.get("content")
        if isinstance(content, str) and content:
            yield "delta", content
        if choice.get("finish_reason"):
            self.finish_reason = str(choice["finish_reason"])
