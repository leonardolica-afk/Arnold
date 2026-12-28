"""Where each panel of a board starts in the answer: the storyboard Arnold walks through as it speaks.

The decide pass asks for a board's panels in the order the answer talks about them ("where Hungary
is, then how its population changed"). ``anchors(answer, board)`` returns, per panel, the raw
offset in the answer where its part begins, so the stage can show the flowchart first and turn to
the line chart when the voice reaches the figures (``SpeechDirector.heard_until`` is real playback).

A panel's part starts at the first sentence, after the previous panel's start, that names more of
this panel's own words (its title, and the labels of its items: places, dates, steps, series) than
of the previous panel's or a later one's. Words every panel shares say nothing and are ignored.
Without such a sentence the panel starts at the sentence nearest to its share of the answer, so
the voice still walks through every panel, in order. Pure functions; no Qt, no model.
"""
from __future__ import annotations

import re

from .spec import _items as spec_items

_WORD = re.compile(r"[^\W_]+(?:['’-][^\W_]+)*", re.U)
_SENTENCE = re.compile(r"[^.!?\n]+(?:[.!?]+|\n|$)")
_STOP = {
    # English
    "about", "after", "also", "been", "before", "being", "between", "both", "but", "came", "could", "does",
    "each", "even", "from", "have", "here", "into", "just", "like", "made", "many", "more", "most", "much",
    "only", "other", "over", "same", "some", "such", "than", "that", "their", "them", "then", "there", "these",
    "they", "this", "those", "through", "very", "were", "what", "when", "where", "which", "while", "with",
    "would", "your", "will", "shows", "show", "chart", "panel", "graph", "diagram", "overview", "main",
    # Portuguese
    "como", "para", "pela", "pelo", "pelas", "pelos", "uma", "umas", "uns", "mais", "muito", "muita", "isso",
    "esta", "este", "essa", "esse", "também", "quando", "onde", "qual", "quais", "entre", "sobre", "depois",
    "antes", "ainda", "mostra", "gráfico", "painel", "diagrama",
}


def _words(text: str) -> set[str]:
    out = set()
    for w in _WORD.findall((text or "").lower()):
        if (len(w) >= 4 and w not in _STOP) or (w.isdigit() and len(w) in (3, 4)):
            out.add(w)
    return out


def keywords(panel: dict) -> set[str]:
    """The words that say "this part is about this panel": its title and its items' labels."""
    texts = [str(panel.get("title", ""))]
    try:
        texts += [label for _, label, _ in spec_items(panel)]
    except (KeyError, TypeError, ValueError):
        pass
    return _words(" ".join(texts))


def sentence_texts(answer: str) -> list[tuple[int, str]]:
    """(start offset, text) of each sentence or line of the answer."""
    out = []
    for m in _SENTENCE.finditer(answer or ""):
        body = m.group(0)
        if body.strip():
            out.append((m.start() + len(body) - len(body.lstrip()), body.strip()))
    return out


def sentences(answer: str) -> list[tuple[int, set[str]]]:
    """(start offset, words) of each sentence or line of the answer."""
    return [(at, _words(body)) for at, body in sentence_texts(answer)]


def anchors(answer: str, board: dict, final: bool = True) -> list[int]:
    """Raw offset in ``answer`` where each panel's part starts (strictly increasing, first = 0). While the answer is
    still being written (``final`` False) only the parts it has clearly reached are given: the list is then shorter
    than the board, and grows with the answer."""
    panels = (board.get("panels") or []) if board.get("kind") == "board" else [board]
    n = len(panels)
    if n < 2:
        return [0] * n
    sents = sentences(answer)
    kws = [keywords(p) for p in panels]
    shared = set.intersection(*kws)
    kws = [k - shared for k in kws]
    out, at = [0], 0                                  # at: index of the sentence where the last part began
    for i in range(1, n):
        found = None
        for j in range(at + 1, len(sents)):
            words = sents[j][1]
            own = len(kws[i] & words)
            if own == 0:
                continue
            before = len(kws[i - 1] & words)
            later = max((len(kws[k] & words) for k in range(i + 1, n)), default=0)
            if own > before and own >= later:
                found = j
                break
        if found is None and not final:
            break
        if found is None:                             # no sign in the text: its share of the answer
            target = len(answer) * i / n
            rest = [j for j in range(at + 1, len(sents)) if sents[j][0] > out[-1]]
            found = min(rest, key=lambda j: abs(sents[j][0] - target)) if rest else None
        if found is None:                             # the answer ran out of sentences: near its end
            out.append(max(out[-1] + 1, len(answer) - (n - i)))
            continue
        out.append(sents[found][0])
        at = found
    return out


def mentions(answer: str, labels: list[tuple[str, str]], loose: bool = False) -> list[tuple[int, str]]:
    """(raw offset, item id) of every place where the answer names an item, in order: what lights up while Arnold speaks.
    ``loose``: a name of several words that never appears whole is also heard by its own longest word ("the thermostat"
    for "Room thermostat"), as long as no other item has that word."""
    out = []
    owners: dict[str, int] = {}
    for label, _ in labels:
        for w in _words(label):
            owners[w] = owners.get(w, 0) + 1
    for label, item in labels:
        found = [m.start() for m in re.finditer(r"(?<!\w)" + re.escape(label) + r"(?!\w)", answer, re.I)]
        if not found and loose:
            own = sorted((w for w in _words(label) if len(w) >= 5 and owners[w] == 1), key=len, reverse=True)
            found = next((hits for w in own if (hits := [m.start() for m in re.finditer(r"(?<!\w)" + re.escape(w) + r"s?(?!\w)", answer, re.I)])), [])
        out += [(at, item) for at in found]
    return sorted(out)


def panel_at(offsets: list[int], heard: int) -> int:
    """The panel whose part the voice is in."""
    current = 0
    for i, start in enumerate(offsets):
        if start <= heard:
            current = i
    return current
