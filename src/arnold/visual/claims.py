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
    r"|[*_]*\[[ \t]*(?:screen[ \t]+note[ \t]*:|your quick first take)", re.I)   # the app's own notes echoed back: anywhere in a line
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


# A reply that says it is drawing something ("Let's paint that globe with a 3D heat map", "I'll plot the
# trend for you", "vou desenhar um gráfico"). Unlike a bracketed claim this is an intention, not a fake
# picture: Arnold keeps it by drawing (the sentence then tells the visual pass what was promised).
_WILL = (r"(?:i[’']ll|i will|i[’']m going to|i am going to|let me|let[’']s|let us|we[’']ll|"
         r"vou|vamos|deixa eu|deixe-me)")
_DRAW = (r"(?:draw|sketch|plot|chart|graph|paint|map|show|visuali[sz]e|render|illustrate|build|create|make|"
         r"put|desenh\w*|mostr\w*|plot\w*|cri\w*|fazer|fa[cç]o|montar|ilustr\w*|visualiz\w*)")
_NOUN = (r"(?:chart|graph|plot|diagram|heat ?map|map|globe|visual(?:i[sz]ation)?|3d|model|timeline|flowchart|"
         r"mind ?map|table|histogram|scatter|pie|bars?|lines?|animation|simulation|gr[aá]fico|diagrama|mapa|"
         r"globo|tabela|linha do tempo|fluxograma|modelo|anima[cç][aã]o|simula[cç][aã]o)")
_HERE = r"(?:here[’']s|here is|here are|below is|aqui est[aá]|segue)"
_STRONG = r"(?:draw|sketch|plot|chart|graph|paint|visuali[sz]e|render|desenh\w*|plot\w*|ilustr\w*|visualiz\w*)"
_PROMISE = re.compile(rf"\b{_WILL}\s+(?:\S+\s+){{0,3}}?{_DRAW}\b[^.!?\n]{{0,120}}?\b{_NOUN}\b"
                      rf"|\b{_WILL}\s+(?:\S+\s+){{0,1}}?{_STRONG}\b"
                      rf"|\b{_HERE}\s+(?:a|an|the|um|uma|o)\s+(?:\S+\s+){{0,3}}?{_NOUN}\b", re.I)


# A reply that says the visual already changed ("I've corrected the graph", "the graph now shows…",
# "Added Grok 4.20 … to the chart", "atualizei o gráfico"): true only when an edit was made this turn.
_IN = r"(?:[^.!?\n]|(?<=\d)\.(?=\d))"     # a sentence's characters: "4.20" does not end it
_DID = r"(?:updated|added|changed|replaced|removed|corrected|fixed|redrew|redrawn|adjusted|swapped|switched|trimmed|cut)"
_DID_PT = r"(?:atualizei|adicionei|mudei|troquei|corrigi|removi|ajustei|refiz|redesenhei|coloquei|inclu[ií])"
_CHANGED = re.compile(
    rf"\b(?:i[’']ve|i have|i)\s+(?:just\s+|now\s+)?{_DID}\b{_IN}{{0,120}}?\b{_NOUN}\b"
    rf"|(?:^|[.!?]\s+|\n)(?:done[,.!]?\s+)?{_DID}\b{_IN}{{0,120}}?\b(?:to|in|on|from|into)\s+(?:the|this|that|your)\s+"
    rf"(?:\S+\s+){{0,2}}?{_NOUN}\b"
    rf"|\b(?:the|this|that|o|este|esse)\s+(?:\S+\s+){{0,2}}?{_NOUN}\s+(?:now|agora)\s+(?:shows|has|holds|includes|lists|"
    rf"covers|mostra|tem|inclui|traz)\b"
    rf"|\b{_NOUN}\b{_IN}{{0,40}}?\b(?:has been|have been|was|is now|foi)\s+(?:updated|changed|corrected|fixed|"
    rf"redrawn|atualizado|corrigido|alterado)\b"
    rf"|\b{_DID_PT}\b{_IN}{{0,60}}?\b{_NOUN}\b", re.I)


def changed(text: str) -> str:
    """The sentence in which a reply says the visual has been changed, or ''."""
    clean = mask(text or "")
    m = _CHANGED.search(clean)
    if m is None:
        return ""
    start = max(clean.rfind(".", 0, m.start()), clean.rfind("\n", 0, m.start()),
                clean.rfind("!", 0, m.start()), clean.rfind("?", 0, m.start())) + 1
    ends = [i for i in (clean.find(c, m.end()) for c in ".!?\n") if i >= 0]
    return clean[start:min(ends) + 1 if ends else len(clean)].strip()[:240]


def promise(text: str) -> str:
    """The sentence in which a reply says it is drawing or showing a visual, or ''."""
    clean = mask(text or "")
    m = _PROMISE.search(clean)
    if m is None:
        return ""
    start = max(clean.rfind(".", 0, m.start()), clean.rfind("\n", 0, m.start()),
                clean.rfind("!", 0, m.start()), clean.rfind("?", 0, m.start())) + 1
    ends = [i for i in (clean.find(c, m.end()) for c in ".!?\n") if i >= 0]
    return clean[start:min(ends) + 1 if ends else len(clean)].strip()[:240]
