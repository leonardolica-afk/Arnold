"""Visuals read straight from the answer, without the model (pure).

The fallback when the model's panel cannot be used (a small model that never returns valid data,
a provider error, the request budget spent): the answer itself often already holds the visual.
Nothing is added: every date, step and idea is a phrase of the answer, shortened at a word
boundary, so the picture can only say what the text says.

``timeline``  dated sentences or list items, oldest first (3 to 12 events)
``steps``     a numbered list, or a first/then/finally sequence, as a flowchart
``ideas``     list items around the subject as a mind map
``places``    the countries named, on a globe (one or two) or a flat map (three or more)
``for_type(type_id, question, answer, pt)`` picks the extractor for a catalog type (or None).
"""
from __future__ import annotations

import re
from typing import Optional

from . import geo, numwords, templates
from .normalize import clean

_SENT = re.compile(r"(?<=[.!?])\s+(?=[\"'“(\[]?[A-Z0-9À-Ý])|\n+")
_ITEM = re.compile(r"^\s*(?:[-*•▪◦]|\d{1,2}[.)]|[a-z][.)])\s+(.+)$", re.M)
_NUM_ITEM = re.compile(r"^\s*(?:\d{1,2}[.)]|step \d+[:.]?|passo \d+[:.]?|etapa \d+[:.]?)\s+(.+)$", re.M | re.I)
_ORDINAL = re.compile(r"^(?:\*\*)?(first(?:ly)?|second(?:ly)?|third(?:ly)?|fourth|fifth|then|next|after that|afterwards|"
                      r"finally|lastly|primeiro|segundo|terceiro|depois|em seguida|por fim|finalmente|por [uú]ltimo)"
                      r"\b[,:]?\s*", re.I)
_DATE = re.compile(r"\b(?:(?:in|by|on|from|since|around|circa|c\.|em|no ano de|desde|por volta de)\s+)?"
                   r"(\d{1,4}\s*(?:BC|AD|BCE|CE|a\.\s?C\.|d\.\s?C\.)|\d{1,2}(?:st|nd|rd|th)[\s-]+century|"
                   r"s[eé]culo\s+(?:[IVXLC]+|\d{1,2})|(?:1[0-9]{3}|20[0-9]{2})s?)\b", re.I)
_LEAD = re.compile(r"^(?:(?:can|could) you\s+)?(?:please\s+)?(?:tell me about|tell me|explain(?: to me)?|describe|"
                   r"show me|give me|me (?:fale|conte) sobre|fale sobre|explique|expli(?:ca|que)|descreva|mostre)\s+",
                   re.I)
_WH = re.compile(r"^(?:what (?:is|are|was|were)|how (?:does|do|did|is|are|can|could)|why (?:did|does|do|is|are|was|"
                 r"were)|when (?:did|was|were)|o que (?:[eé]|s[aã]o|foi|foram)|"
                 r"como (?:funcionam?|[eé] feit[oa]|s[aã]o feit[oa]s|se faz|acontece|ocorre)|como|por ?que)\s+", re.I)
_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def _plain(text: str) -> str:
    text = re.sub(r"\*\*|__|`|\[(?:\d+)\]", "", text or "")
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    return re.sub(r"\s+", " ", text).strip(" -–—:;,")


def subject(question: str, limit: int = 72) -> str:
    """The question as a title, without a request lead ("Tell me about the history of the internet" -> "The
    history of the internet"; "How does binary search work?" stays as it is)."""
    q = _plain(question).rstrip("!. ")
    q = _LEAD.sub("", q).strip()
    return clean(q[:1].upper() + q[1:], limit) if q else ""


def topic(question: str, limit: int = 30) -> str:
    """The thing the question is about, for the centre of a mind map ("Why did the Roman Empire fall?" ->
    "The Roman Empire"; "How does binary search work?" -> "Binary search")."""
    q = _LEAD.sub("", _plain(question).rstrip("?!. ")).strip()
    wh = _WH.match(q)
    q = _WH.sub("", q).strip()
    if wh and re.match(r"(?:how|why|when)\b|(?:como|por ?que)\s*$", wh.group(0).strip() + " ", re.I) and \
            not re.match(r"como \w", wh.group(0), re.I):
        words = q.split()
        if len(words) >= 2 and words[-1].islower():
            q = " ".join(words[:-1])                  # the trailing verb: "... work", "... fall", "... happen"
            q = re.sub(r"\s+(?:is|are|was|were|[eé]|s[aã]o|foi|foram)$", "", q, flags=re.I)
    return clean(q[:1].upper() + q[1:], limit) if q else ""


def _label(text: str, limit: int) -> str:
    """A short label: the phrase before a colon or dash when there is one, else the start, cut at a word."""
    text = re.sub(r"\s+([.,;:!?])", r"\1", _plain(text))
    head = re.split(r"\s[-–—]\s|:\s|\.\s", text, maxsplit=1)[0].strip().rstrip(".;,")
    if 2 <= len(head) <= limit:
        return head
    return clean(head or text, limit).rstrip(".;,")


def _sentences(answer: str) -> list[str]:
    return [p.strip() for p in _SENT.split(answer or "") if p and p.strip()]


def _year_value(date: str) -> Optional[float]:
    d = date.lower().replace(" ", "")
    m = re.match(r"(\d{1,4})(bc|bce|a\.c\.)", d)
    if m:
        return -float(m.group(1))
    m = re.match(r"(\d{1,4})(ad|ce|d\.c\.)", d)
    if m:
        return float(m.group(1))
    m = re.match(r"(\d{1,2})(?:st|nd|rd|th)[-]?century", d)
    if m:
        return (int(m.group(1)) - 1) * 100 + 50.0
    m = re.match(r"s[eé]culo([ivxlc]+|\d{1,2})", d)
    if m:
        token = m.group(1).upper()
        n = int(token) if token.isdigit() else _roman(token)
        return (n - 1) * 100 + 50.0 if n else None
    m = re.match(r"(\d{4})s?$", d)
    return float(m.group(1)) if m else None


def _roman(token: str) -> int:
    total, prev = 0, 0
    for ch in reversed(token):
        v = _ROMAN.get(ch, 0)
        total += -v if v < prev else v
        prev = max(prev, v)
    return total


def timeline(question: str, answer: str, pt: bool = False) -> Optional[dict]:
    units = [m.group(1) for m in _ITEM.finditer(answer)] or _sentences(answer)
    events, seen = [], set()
    for unit in units:
        m = _DATE.search(unit)
        if not m:
            continue
        date = m.group(1).strip()
        year = _year_value(date)
        if year is None or date.lower() in seen:
            continue
        seen.add(date.lower())
        rest = _plain((unit[:m.start()] + " " + unit[m.end():]).strip())
        rest = re.sub(r"^(?:in|by|on|from|since|around|em|no ano de|desde)\b\s*,?\s*", "", rest, flags=re.I)
        rest = re.sub(r"^[,;:\-–—]\s*", "", rest)
        if len(rest) < 3:
            continue
        events.append((year, {"date": clean(date, 24), "label": _label(rest[:1].upper() + rest[1:], 40),
                              "detail": clean(_plain(unit), 200)}))
        if len(events) >= 12:
            break
    if len(events) < 3:
        return None
    events.sort(key=lambda e: e[0])
    items = [e for _, e in events]
    title = subject(question) or ("Linha do tempo" if pt else "Timeline")
    summary = (f"{len(items)} eventos da resposta, de {items[0]['date']} a {items[-1]['date']}." if pt else
               f"{len(items)} events from the answer, {items[0]['date']} to {items[-1]['date']}.")
    return {"version": 2, "kind": "timeline", "title": title, "summary": clean(summary, 210), "events": items}


def _step_units(answer: str) -> list[str]:
    numbered = [m.group(1) for m in _NUM_ITEM.finditer(answer)]
    if len(numbered) >= 3:
        return numbered
    out = []
    for sentence in _sentences(answer):
        if _ORDINAL.match(_plain(sentence)):
            out.append(_ORDINAL.sub("", _plain(sentence), count=1))
    return out if len(out) >= 3 else []


def steps(question: str, answer: str, pt: bool = False) -> Optional[dict]:
    units = _step_units(answer)[:14]
    if len(units) < 3:
        return None
    nodes, labels = [], set()
    for i, unit in enumerate(units):
        label = _label(unit[:1].upper() + unit[1:], 30)
        if not label or label.lower() in labels:
            continue
        labels.add(label.lower())
        shape = "start" if not nodes else "process"
        nodes.append({"id": f"s{len(nodes) + 1}", "label": label, "detail": clean(_plain(unit), 200), "shape": shape})
    if len(nodes) < 3:
        return None
    nodes[-1]["shape"] = "end"
    edges = [{"source": a["id"], "target": b["id"]} for a, b in zip(nodes, nodes[1:])]
    title = subject(question) or ("Etapas" if pt else "Steps")
    summary = (f"As {len(nodes)} etapas da resposta, em ordem." if pt else f"The {len(nodes)} steps of the answer, in order.")
    return {"version": 2, "kind": "graph", "layout": "flow", "title": title, "summary": summary,
            "nodes": nodes, "edges": edges}


def ideas(question: str, answer: str, pt: bool = False) -> Optional[dict]:
    units = [m.group(1) for m in _ITEM.finditer(answer)][:10]
    if len(units) < 3:
        return None
    center = topic(question, 30) or ("Ideias" if pt else "Ideas")
    nodes = [{"id": "topic", "label": center, "detail": clean(_plain(_sentences(answer)[0]) if _sentences(answer)
                                                                else center, 200)}]
    seen = {center.lower()}
    for unit in units:
        label = _label(unit[:1].upper() + unit[1:], 30)
        if not label or label.lower() in seen:
            continue
        seen.add(label.lower())
        nodes.append({"id": f"i{len(nodes)}", "label": label, "detail": clean(_plain(unit), 200)})
    if len(nodes) < 4:
        return None
    edges = [{"source": "topic", "target": n["id"]} for n in nodes[1:]]
    title = subject(question) or center
    summary = (f"{len(nodes) - 1} ideias da resposta em torno de {center}." if pt else
               f"{len(nodes) - 1} ideas from the answer around {center}.")
    return {"version": 2, "kind": "graph", "layout": "radial", "title": title, "summary": clean(summary, 210),
            "nodes": nodes, "edges": edges}


def places(question: str, answer: str, pt: bool = False) -> Optional[dict]:
    ids = geo.mentioned(question) or geo.fuzzy_mentioned(question) or geo.mentioned(answer[:2500])
    if not ids:
        return None
    return templates.globe_for(ids, pt, flat=len(ids) >= 3)


EXTRACTORS = {"timeline": timeline, "flowchart": steps, "mind_map": ideas, "hierarchy": ideas,
              "globe": places, "map": places}


def for_type(type_id: str, question: str, answer: str, pt: bool = False) -> Optional[dict]:
    fn = EXTRACTORS.get(type_id)
    if fn is None:
        return None
    spec = fn(question, numwords.digits(answer or ""), pt)
    if spec is not None and type_id == "hierarchy":
        spec["layout"] = "tree"
    if spec is not None and type_id == "map" and spec.get("kind") == "globe":
        spec["kind"] = "map"
    return spec
