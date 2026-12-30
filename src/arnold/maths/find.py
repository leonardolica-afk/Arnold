"""Where a text holds formulas: ``$x^2$``, ``\\(x\\)`` beside words, ``$$x$$``, ``\\[x\\]`` and ``\\begin{align}`` on a line of their own.

Money is not maths: "$5 and $10", "R$ 20" and "US$ 3" stay words. Code is never searched. The chat draws what is found here and the
voice reads it aloud, so both always agree on what is a formula. Offsets are those of the text that was given.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

LONGEST = 4000                              # a "formula" longer than this never closed: words
_ENVIRONMENTS = "equation|align|aligned|alignat|gather|gathered|multline|eqnarray|split|cases|[pbvBV]?matrix|array|displaymath|math"
_OPEN = re.compile(r"(?P<fence>^[ \t]*(?:```+|~~~+)[^\n]*$)|(?P<code>`+)|(?P<slash>\\\\(?![(\[])|\\\$)|(?P<round>\\\()|(?P<square>\\\[)|(?P<two>\$\$)|(?P<one>\$)"
                   r"|(?P<env>\\begin\{(?P<name>" + _ENVIRONMENTS + r")\*?\})", re.M)
_SHELL = re.compile(r"[A-Z_][A-Z0-9_]{2,}\W?")
_WORD = re.compile(r"(?<![\\A-Za-z{])[A-Za-zÀ-ÿ]{2,}(?![A-Za-z}(])")
_SIGN = re.compile(r"[\\^_=<>{}]")


@dataclass(frozen=True)
class Found:
    start: int                              # with its marks
    end: int
    inner: int                              # the formula itself
    stop: int
    display: bool = False
    closed: bool = True

    def of(self, text: str) -> str:
        return text[self.inner:self.stop]


def _money(inside: str) -> bool:
    """"5 or R" out of "$5 or R$ 30": begins with a number, goes on in words."""
    if _SHELL.fullmatch(inside):
        return True
    return inside[:1].isdigit() and not _SIGN.search(inside) and _WORD.search(inside) is not None


def _one(text: str, at: int) -> int:
    """The closing ``$`` of a formula that opens at ``at``, or -1; -2: the line ends first, it may still come."""
    before, after = text[at - 1:at], text[at + 1:at + 2]
    if before.isalnum() or before == "$":
        return -1
    if not after:
        return -2
    if after.isspace() or after == "$":
        return -1
    k = at + 1
    while k < len(text) and text[k] != "\n" and k - at < LONGEST:
        c = text[k]
        if c == "\\":
            if text[k + 1:k + 2] in ("(", "["):                      # another formula begins: this was no formula
                return -1
            k += 2
            continue
        if c == "$":
            if text[k - 1].isspace() or text[k + 1:k + 2].isdigit():
                return -1
            return -1 if _money(text[at + 1:k]) else k
        if c == "`":
            return -1
        k += 1
    return -2 if k >= len(text) else -1


@lru_cache(maxsize=64)
def formulas(text: str, more: bool = False) -> tuple[Found, ...]:
    """Every formula, in order; ``closed`` is False for one that has no end. ``more``: the text is still being written, so a
    ``$`` without its partner may yet get one. In a finished text it is only a dollar sign."""
    if "$" not in text and "\\" not in text:
        return ()
    out: list[Found] = []
    at = 0
    while True:
        m = _OPEN.search(text, at)
        if m is None:
            return tuple(out)
        kind, a, b = m.lastgroup, m.start(), m.end()
        if m.group("env"):
            kind = "env"
        if kind == "fence":
            mark = m.group("fence").strip()[:3]
            close = re.compile(r"^[ \t]*" + re.escape(mark) + r"+[ \t]*$", re.M).search(text, b)
            if close is None:
                return tuple(out)
            at = close.end()
            continue
        if kind == "code":
            ticks = m.group("code")
            line = text.find("\n", b)
            close = text.find(ticks, b, line if line >= 0 else len(text))
            at = close + len(ticks) if close >= 0 else b
            continue
        if kind == "slash":
            at = b
            continue
        if kind == "one":
            stop = _one(text, a)
            if stop == -1:
                at = b
                continue
            if stop == -2:                                          # at the end of what has been written so far
                inside = text[b:]
                if not more or len(_WORD.findall(inside)) > 3 and not _SIGN.search(inside):      # "$name is a variable in PHP"
                    at = b
                    continue
                if inside and not inside[0].isdigit() and not _SHELL.match(inside) or inside and _SIGN.search(inside) and not _money(inside):
                    out.append(Found(a, len(text), b, len(text), False, False))
                return tuple(out)
            out.append(Found(a, stop + 1, b, stop))
            at = stop + 1
            continue
        if kind == "env":
            end = re.compile(r"\\end\{" + re.escape(m.group("name")) + r"\*?\}").search(text, b)
            stop, last, inner = (end.end(), end.end(), a) if end else (len(text), len(text), a)
        else:
            mark = {"round": "\\)", "square": "\\]", "two": "$$"}[kind]
            k = text.find(mark, b)
            stop, last, inner = (k, k + len(mark), b) if k >= 0 else (len(text), len(text), b)
        closed = last != stop or (kind == "env" and end is not None)
        inside = text[inner:stop]
        blank = re.search(r"\n[ \t]*\n[ \t]*(?=\S)", inside)
        if stop - inner > LONGEST or (kind == "round" and blank) or (not closed and blank):
            at = b                                                  # it never closed: the next paragraph is words
            continue
        if not inside.strip():
            if not closed:
                out.append(Found(a, last, inner, stop, kind != "round", False))
                return tuple(out)
            at = last
            continue
        out.append(Found(a, last, inner, stop, kind != "round", closed))
        at = last


def flat(text: str, found: tuple[Found, ...]) -> str:
    """The same text, same length, with the line breaks inside formulas as spaces: so that lines can be cut safely."""
    for f in found:
        if "\n" in text[f.start:f.end]:
            text = text[:f.start] + text[f.start:f.end].replace("\n", " ") + text[f.end:]
    return text
