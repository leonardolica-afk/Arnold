"""Read the JSON a model *meant* to write (pure, no eval, bounded).

Models, small local ones especially, often return almost-JSON: a ``<think>`` block or prose around
it, a code fence, ``//`` comments, single or typographic quotes, unquoted keys, Python literals
(``True``, ``None``), ``NaN``, trailing or missing commas, ``=`` instead of ``:``, or a reply cut off
by the token limit. ``loads`` accepts all of that with a small recursive-descent parser and
returns plain data (dict, list, str, float/int, bool, None). It never evaluates anything: the
input is only ever tokenised, and depth and size are bounded.

Strict validation happens later (``spec.checked_proposal``); this module only recovers structure.
"""
from __future__ import annotations

import json
import re
from typing import Any

MAX_CHARS = 200_000
MAX_DEPTH = 40
_THINK = re.compile(r"<think>.*?(?:</think>|$)", re.S | re.I)
_QUOTES = {'"': '"', "'": "'", "“": "”", "‘": "’", "”": "”", "«": "»"}
_WORDS = {"true": True, "false": False, "null": None, "none": None, "nil": None, "undefined": None,
          "nan": None, "infinity": None, "inf": None, "yes": True, "no": False}


class LenientError(ValueError):
    pass


class _Parser:
    def __init__(self, text: str) -> None:
        self.s = text
        self.i = 0
        self.n = len(text)

    # -- whitespace and comments ------------------------------------------------------------
    def ws(self) -> None:
        s, n = self.s, self.n
        while self.i < n:
            c = s[self.i]
            if c in " \t\r\n﻿ ":
                self.i += 1
            elif s.startswith("//", self.i) or c == "#":
                end = s.find("\n", self.i)
                self.i = n if end < 0 else end + 1
            elif s.startswith("/*", self.i):
                end = s.find("*/", self.i + 2)
                self.i = n if end < 0 else end + 2
            else:
                return

    def peek(self) -> str:
        self.ws()
        return self.s[self.i] if self.i < self.n else ""

    # -- values -------------------------------------------------------------------------------
    def value(self, depth: int) -> Any:
        if depth > MAX_DEPTH:
            raise LenientError("too deeply nested")
        c = self.peek()
        if c == "{":
            return self.obj(depth + 1)
        if c == "[" or c == "(":
            return self.arr(depth + 1)
        if c in _QUOTES:
            return self.string()
        if c == "" :
            raise LenientError("unexpected end")
        if c in "+-.0123456789":
            num = self.number()
            if num is not None:
                return num
        return self.bare()

    def obj(self, depth: int) -> dict:
        self.i += 1
        out: dict = {}
        while True:
            c = self.peek()
            if c == "" or c == "}":
                self.i += 1 if c else 0
                return out
            if c in ",;":
                self.i += 1
                continue
            if c in "])":                     # mismatched closer: end this object
                return out
            key = self.string() if c in _QUOTES else self.key()
            if key is None:
                self.i += 1                   # an unexpected character: skip it
                continue
            c = self.peek()
            if c in (":", "="):
                self.i += 1
                if self.s.startswith(">", self.i):          # "=>"
                    self.i += 1
            elif c in ",}" or c == "":
                out[str(key)] = None
                continue
            if self.peek() in ("", "}"):
                out[str(key)] = None
                continue
            out[str(key)] = self.value(depth)

    def arr(self, depth: int) -> list:
        close = "]" if self.s[self.i] == "[" else ")"
        self.i += 1
        out: list = []
        while True:
            c = self.peek()
            if c == "" or c == close or (c in "])" and c != close):
                self.i += 1 if c == close else 0
                return out
            if c in ",;":
                self.i += 1
                continue
            if c == "}":                      # stray closer inside a list
                self.i += 1
                continue
            out.append(self.value(depth))
            if len(out) > 5000:
                raise LenientError("list too long")

    def key(self):
        m = re.compile(r"[A-Za-z_$À-￿][\w$\- À-￿]*").match(self.s, self.i)
        if not m:
            m = re.compile(r"-?\d+(?:\.\d+)?").match(self.s, self.i)
            if not m:
                return None
        self.i = m.end()
        return m.group(0).strip()

    def string(self) -> str:
        open_q = self.s[self.i]
        close_q = _QUOTES[open_q]
        self.i += 1
        out = []
        s, n = self.s, self.n
        while self.i < n:
            c = s[self.i]
            if c == "\\" and self.i + 1 < n:
                nxt = s[self.i + 1]
                if nxt == "u" and re.fullmatch(r"[0-9a-fA-F]{4}", s[self.i + 2:self.i + 6] or ""):
                    out.append(chr(int(s[self.i + 2:self.i + 6], 16)))
                    self.i += 6
                    continue
                out.append({"n": "\n", "t": "\t", "r": "", "b": "", "f": ""}.get(nxt, nxt))
                self.i += 2
                continue
            if c == close_q or (open_q in "“”" and c in "“”\""):
                # A quote inside a word ("Earth's") is not the end of a single-quoted string.
                if close_q == "'" and self.i + 1 < n and s[self.i + 1].isalpha() and self.i > 0 and s[self.i - 1].isalpha():
                    out.append(c)
                    self.i += 1
                    continue
                self.i += 1
                return "".join(out)
            if c == "\n" and close_q in "\"'":
                # an unterminated string: stop at the line end if the next line looks like JSON again
                rest = s[self.i + 1:self.i + 40].lstrip()
                if re.match(r",?\s*(?:[\"'}\]]|[A-Za-z_]\w*\s*:)", rest):
                    self.i += 1
                    return "".join(out)
            out.append(c)
            self.i += 1
        return "".join(out)                   # cut off at the end of the reply

    def number(self):
        m = re.compile(r"[+-]?(?:\d[\d_]*(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?").match(self.s, self.i)
        if not m:
            return None
        end = m.end()
        if end < self.n and (self.s[end].isalpha() or self.s[end] in "%$"):
            return None                       # "3.5 billion"-like: read as a bare word instead
        self.i = end
        text = m.group(0).replace("_", "")
        try:
            value = float(text)
        except ValueError:
            return None
        if re.fullmatch(r"[+-]?\d+", text) and abs(value) < 2 ** 53:
            return int(text)
        return value

    def bare(self) -> Any:
        """An unquoted word or phrase up to the next structural character."""
        m = re.compile(r"[^,:\]\}\)\n=]+").match(self.s, self.i)
        if not m:
            self.i += 1
            return None
        self.i = m.end()
        word = m.group(0).strip()
        low = word.lower()
        if low in _WORDS:
            return _WORDS[low]
        try:
            return float(word) if re.fullmatch(r"[+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?", low) else word
        except ValueError:
            return word


def _depth(value: Any, level: int = 0) -> None:
    """Refuse nesting deeper than MAX_DEPTH (raises LenientError, a ValueError)."""
    if level > MAX_DEPTH:
        raise LenientError("too deeply nested")
    if isinstance(value, dict):
        for v in value.values():
            _depth(v, level + 1)
    elif isinstance(value, list):
        for v in value:
            _depth(v, level + 1)


def _start(text: str) -> int:
    """Where the JSON value most likely starts: a fenced block, else the first '{' (or '[')."""
    fence = re.search(r"```[a-zA-Z]*\s*([\{\[])", text)
    if fence:
        return fence.start(1)
    brace = text.find("{")
    bracket = text.find("[")
    candidates = [p for p in (brace, bracket) if p >= 0]
    if not candidates:
        raise LenientError("no JSON object in the reply")
    # Prefer an object; a '[' that comes first may be prose ("[1] see ...").
    return brace if brace >= 0 else min(candidates)


def loads(text: str) -> Any:
    """Parse a model reply into plain data, tolerating the usual mistakes (raises LenientError)."""
    if not isinstance(text, str):
        raise LenientError("not text")
    text = _THINK.sub("", text)[:MAX_CHARS]
    stripped = text.strip()
    try:                                       # the common, well-formed case first
        value = json.loads(stripped)
        _depth(value)
        return value
    except LenientError:
        raise
    except (ValueError, RecursionError):
        pass
    fence = re.search(r"```(?:json|JSON)?\s*(.*?)```", text, re.S)
    if fence:
        try:
            value = json.loads(fence.group(1).strip())
            _depth(value)
            return value
        except LenientError:
            raise
        except (ValueError, RecursionError):
            pass
    start = _start(text)
    try:
        return _Parser(text[start:]).value(0)
    except RecursionError:
        raise LenientError("too deeply nested") from None


def loads_object(text: str) -> dict:
    """Like ``loads`` but the result must be an object (a one-element list holding one is unwrapped)."""
    value = loads(text)
    if isinstance(value, list) and len(value) == 1 and isinstance(value[0], dict):
        value = value[0]
    if not isinstance(value, dict):
        raise LenientError("the reply is not a JSON object")
    return value
