"""Hide imaginary screen descriptions a model writes into its reply (pure, no imports from Arnold).

Small models sometimes add a stage direction such as ``[Screen shows a simple diagram: ...]``
although nothing is drawn. Arnold's real visuals never come from reply text, so such a block is
a false claim: it is masked from the chat view, from speech and from the history replayed to the
model. The stored reply is kept as written (an honest record), and masking keeps every character
offset unchanged, so speech highlighting and chunk spans stay aligned.

Only a square-bracketed block that starts a line and opens with a screen/visual word is masked
(``[Screen shows…]``, ``[Diagram: …]``, ``[Imagem: …]``); markdown links (``[Image](url)``) and
ordinary brackets are left alone. While streaming, an unclosed block at the end is masked too.
"""
from __future__ import annotations

import re

_OPEN = re.compile(
    r"(?m)^[ \t]*[*_]*\[[ \t]*(?:on[ \t]+)?(?:the[ \t]+|a[ \t]+|an[ \t]+)?"
    r"(?:screen|display|diagram|image|picture|illustration|visual|figure|chart|graph|animation|"
    r"tela|diagrama|imagem|figura|gr[aá]fico|ilustra\w*|anima\w*)\b"
    r"|[*_]*\[[ \t]*screen[ \t]+note[ \t]*:", re.I)      # the app's own note echoed back: anywhere in a line
MAX_CLAIM = 800


def claim_spans(text: str) -> list[tuple[int, int]]:
    spans = []
    pos = 0
    while True:
        m = _OPEN.search(text, pos)
        if m is None:
            return spans
        close = text.find("]", m.end())
        if close < 0:
            if len(text) - m.start() <= MAX_CLAIM:
                spans.append((m.start(), len(text)))   # still being written (or never closed)
            return spans
        if close + 1 < len(text) and text[close + 1] == "(":
            pos = close + 1                             # a markdown link, not a claim
            continue
        end = close + 1
        while end < len(text) and text[end] in "*_":
            end += 1
        if end - m.start() <= MAX_CLAIM:
            spans.append((m.start(), end))
        pos = end


def mask(text: str) -> str:
    """Same length, claims replaced by spaces (line breaks kept)."""
    spans = claim_spans(text or "")
    if not spans:
        return text
    out = list(text)
    for start, end in spans:
        for i in range(start, end):
            if out[i] != "\n":
                out[i] = " "
    return "".join(out)


def strip(text: str) -> str:
    """For text sent back to a model: claims removed and the leftover blank lines tidied."""
    masked = mask(text)
    if masked is text:
        return text
    return re.sub(r"\n[ \t]*\n(?:[ \t]*\n)+", "\n\n", masked).strip()
