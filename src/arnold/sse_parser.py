"""A small, separately tested parser for chat-completion Server-Sent Events."""
from __future__ import annotations

import json
from typing import Iterator, Literal

EventType = Literal["delta", "done", "error"]

class SSEParser:
    """Parses Server-Sent Event (SSE) chunks and yields text deltas or control messages.

    Handles: 
    - Events split across chunks.
    - Multiple events in one chunk.
    - UTF-8 characters split across chunks.
    - LF and CRLF line endings.
    - Comments and empty events.
    - Empty/non-text deltas.
    - The [DONE] marker.
    - Malformed JSON as an explicit error.
    """

    def __init__(self) -> None:
        self._buffer = bytearray()
        self._decoder = "utf-8"

    def parse(self, chunk: bytes) -> Iterator[tuple[EventType, str]]:
        """Parses a chunk of bytes and yields (event_type, data) tuples.

        Args:
            chunk: A byte string received from the SSE stream.

        Yields:
            A tuple (EventType, str) where EventType is 'delta' for text, 'done' for
            completion, or 'error' for parsing errors. The string is the text delta
            or an error message.
        """
        self._buffer.extend(chunk)
        
        while True:
            newline_lf_idx = self._buffer.find(b'\n')
            newline_crlf_idx = self._buffer.find(b'\r\n')
            
            if newline_lf_idx == -1 and newline_crlf_idx == -1:
                break
            
            if newline_lf_idx != -1 and (newline_crlf_idx == -1 or newline_lf_idx < newline_crlf_idx):
                line_end_idx = newline_lf_idx
                line_delimiter_len = 1
            else:
                line_end_idx = newline_crlf_idx
                line_delimiter_len = 2

            line_bytes = self._buffer[:line_end_idx]
            delimiter_bytes = self._buffer[line_end_idx:line_end_idx + line_delimiter_len]
            self._buffer = self._buffer[line_end_idx + line_delimiter_len:]
            
            try:
                line = line_bytes.decode(self._decoder)
            except UnicodeDecodeError:
                # Put line_bytes and its delimiter back into buffer and wait for more data
                self._buffer = line_bytes + delimiter_bytes + self._buffer
                break
            
            if not line.strip():
                continue

            if line.startswith("data:"):
                data_str = line[len("data:"):].strip()
                if data_str == "[DONE]":
                    yield "done", ""
                    return
                elif not data_str:
                    continue
                
                try:
                    json_data = json.loads(data_str)
                    if "choices" in json_data and len(json_data["choices"]) > 0:
                        delta = json_data["choices"][0].get("delta", {})
                        content = delta.get("content", "")
                        if content:
                            yield "delta", content
                except json.JSONDecodeError as e:
                    yield "error", f"Malformed JSON in SSE data: {e} (Data: {data_str})"
            elif line.startswith(":"):
                continue
