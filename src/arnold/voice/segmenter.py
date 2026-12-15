"""Turn a streaming reply into speakable chunks (pure, no Qt).

The reply arrives token by token. ``SpeechSegmenter.feed(text, final)`` is called with the
whole text so far and returns the new chunks whose end is certain: a sentence ending, a line
break, or a long clause. Every chunk keeps its *raw* span ``[start, end)`` in the reply, so
the chat can highlight exactly what has been spoken. Fenced blocks (code, ``diagram``) are
never spoken. ``speakable()`` removes markdown so the voice does not read symbols.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..visual import claims

_ABBREV = {"e.g", "i.e", "etc", "vs", "mr", "mrs", "ms", "dr", "sr", "jr", "st", "no", "fig", "approx", "ex",
           "sra", "srta", "pág", "obs", "aprox"}
_END = re.compile(r"[.!?…]+[\"')\]]*(?=\s)|\n")
_FENCE = re.compile(r"^[ \t]*```", re.M)
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_URL = re.compile(r"https?://\S+")
_EMPH = re.compile(r"(\*\*|__|\*|~~|`)")
_LIST = re.compile(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+", re.M)
_HEAD = re.compile(r"^[ \t]*#{1,6}[ \t]*", re.M)
_SPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class Chunk:
    index: int
    start: int
    end: int
    text: str           # what the voice says


def speakable(raw: str) -> str:
    text = _LINK.sub(r"\1", raw)
    text = _URL.sub("link", text)
    text = _HEAD.sub("", text)
    text = _LIST.sub("", text)
    text = _EMPH.sub("", text)
    text = re.sub(r"(?<!\w)_(\S[^_]*?)_(?!\w)", r"\1", text)      # _italic_ but not snake_case
    return _SPACE.sub(" ", text).strip()


def _is_abbreviation(text: str, dot: int) -> bool:
    j = dot
    while j > 0 and (text[j - 1].isalpha() or text[j - 1] == "."):
        j -= 1
    word = text[j:dot].lower().strip(".")
    return (len(word) == 1 and word.isalpha()) or word in _ABBREV


class SpeechSegmenter:
    FIRST_MIN = 2          # speak the very first sentence as soon as it ends (latency)
    MERGE_BELOW = 10       # later tiny sentences ride along with the next one
    LONG = 220             # no boundary this long: cut at a comma or a space

    def __init__(self) -> None:
        self.pos = 0
        self.count = 0
        self.in_fence = False

    def feed(self, text: str, final: bool = False) -> list[Chunk]:
        text = claims.mask(text)        # imaginary "[Screen shows …]" blocks are never spoken (same offsets)
        chunks: list[Chunk] = []
        while self.pos < len(text):
            if self.in_fence:
                close = _FENCE.search(text, self.pos)
                if close is None:
                    if final:
                        self.pos = len(text)
                    break
                line_end = text.find("\n", close.end())
                if line_end < 0 and not final:
                    break
                self.pos = len(text) if line_end < 0 else line_end + 1
                self.in_fence = False
                continue
            fence = _FENCE.search(text, self.pos)
            if fence is not None and fence.start() <= self.pos:
                # a fence opens right here: skip its opening line, then its body (never spoken)
                line_end = text.find("\n", fence.end())
                if line_end < 0:
                    if not final:
                        break
                    self.pos = len(text)
                    break
                self.pos = line_end + 1
                self.in_fence = True
                continue
            limit = fence.start() if fence else len(text)
            cut = self._boundary(text, self.pos, limit, final or fence is not None)
            if cut is None:
                break
            raw = text[self.pos:cut]
            said = speakable(raw)
            if said and any(ch.isalnum() for ch in said):
                chunks.append(Chunk(self.count, self.pos, cut, said))
                self.count += 1
            self.pos = cut          # a fence starting here is skipped by the branch above
        return chunks

    def _boundary(self, text: str, start: int, limit: int, closed: bool):
        """End offset of the next chunk in text[start:limit], or None if not certain yet."""
        segment_min = self.FIRST_MIN if self.count == 0 else self.MERGE_BELOW
        for m in _END.finditer(text, start, limit):
            end = m.end()
            if m.group(0) != "\n" and m.group(0).startswith(".") and _is_abbreviation(text, m.start()):
                continue
            body = text[start:end].strip()
            if len(body) < segment_min and m.group(0) != "\n":
                continue
            if not body:
                return end      # blank line: consume it
            return end
        if closed and limit > start:
            return limit
        if limit - start > self.LONG:
            window = text[start:start + self.LONG]
            for sep in (", ", "; ", " - ", " "):
                k = window.rfind(sep)
                if k > 40:
                    return start + k + len(sep)
        return None


_PT_HINTS = re.compile(r"\b(você|não|está|são|também|então|porque|obrigad[oa]|olá|bom dia|boa noite|eu|isso|"
                       r"para|com|uma|mas|tudo|aqui|agora|ainda)\b", re.I)
_EN_HINTS = re.compile(r"\b(the|you|and|is|are|it|that|this|with|for|what|have|not|of)\b", re.I)


def looks_portuguese(text: str) -> bool:
    sample = text[:400]
    pt = len(_PT_HINTS.findall(sample)) + 2 * len(re.findall(r"[ãõçáéíóúâêô]", sample))
    en = len(_EN_HINTS.findall(sample))
    return pt > en
