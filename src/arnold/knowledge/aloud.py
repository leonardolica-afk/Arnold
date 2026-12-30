"""A note as it is read aloud: what a reader of the note does not see is not said either. Every letter keeps its place, so that the page
can show how far the voice has come."""
from __future__ import annotations

import re
from typing import Iterator

from .note import _FRONT

PIECE = 1800                                              # letters: a long note is cut up in pieces like this, when their turn comes
_UNSEEN = (re.compile(r"<!--.*?-->", re.S), re.compile(r"%%.*?%%", re.S), re.compile(r"(?<=\s)\^[\w-]+[ \t]*$", re.M), re.compile(r"(?m)(?<=>)[ \t]*\[![\w-]+\][+-]?"),
           re.compile(r"(?m)^[ \t]*(?:[-*+]|\d+[.)])[ \t]+\[[ xX]\](?=\s)"))


def _blank(m: re.Match) -> str:
    return re.sub(r"[^\n]", " ", m.group(0))


def spoken(text: str) -> str:
    """The note without its properties, comments, marks of tasks and callouts; as long as before."""
    text = _FRONT.sub(_blank, text, count=1)
    for pattern in _UNSEEN:
        text = pattern.sub(_blank, text)
    return re.sub(r"==(?=\S)([^=\n]+?)(?<=\S)==", lambda m: f"  {m.group(1)}  ", text)


def pieces(text: str, start: int, end: int) -> Iterator[tuple[int, str]]:
    """(where it begins, its words) of a stretch, cut at empty lines and never inside a listing."""
    at, here, fence = start, start, ""
    for line in text[start:end].splitlines(keepends=True):
        bare = line.strip()
        if bare[:3] in ("```", "~~~"):
            fence = "" if fence and bare.startswith(fence) else fence or bare[:3]
        here += len(line)
        if not bare and not fence and here - at >= PIECE:
            yield at, text[at:here]
            at = here
    if text[at:end].strip():
        yield at, text[at:end]
