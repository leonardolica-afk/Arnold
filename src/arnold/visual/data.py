"""Charts from values the user actually gave (pure).

A factual chart is built here, in Python, from the user's own message: labels, values, order and
unit are parsed from the text, the summary is computed from the numbers, and the source says
where they came from. A model never supplies or "remembers" the values of a factual chart.
``series(text)`` returns ``None`` when the message does not contain a clean list of at least two
label/value pairs; then nothing is plotted and the answer asks for the numbers instead.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from .spec import format_number

MAX_POINTS = 120
_ITEM = re.compile(
    r"(?P<label>(?:[^\s,;:.=()]+\s){0,2}[^\s,;:.=()]+)(?:\s*[:=]\s*|\s+)(?P<num>[-−]?\d+(?:[.,]\d+)?)\s*"
    r"(?P<unit>%|[^\W\d_]{1,12}(?:\s[^\W\d_]{1,12})?)?\s*[.!?]?\s*$", re.U)
_SPLIT = re.compile(r"\s*(?:;|\n|,\s+|\s+and\s+|\s+e\s+)\s*")
_LEAD = re.compile(r"^(?:please\s+|por favor\s+)?(?:can you\s+|could you\s+|pode\s+|voc[eê] pode\s+)?"
                   r"(?:plot|chart|graph|show(?: me)?|visuali[sz]e|draw|compare|make (?:a |me a )?(?:line |bar )?"
                   r"(?:chart|graph|plot) (?:of|for|with)|plote|mostr[ae](?: me)?|fa[cç]a um gr[aá]fico (?:de|com|dos?|das?)|"
                   r"desenhe|compare)\s+(?:these|the|my|this|our|os|as|esses|essas|estes|estas|meus|minhas|o|a)?\s*",
                   re.I | re.U)
UNITS = [
    (r"milliseconds?|ms\b|milissegundos?", "ms"), (r"seconds?|secs?\b|segundos?", "s"),
    (r"minutes?|mins?\b|minutos?", "min"), (r"hours?|horas?", "h"), (r"days?|dias?", "days"),
    (r"percent(?:age)?|%|por ?cento|porcentagem", "%"), (r"dollars?|usd|us\$", "USD"), (r"euros?|eur|€", "EUR"),
    (r"reais|brl|r\$", "BRL"), (r"gigabytes?|gb\b", "GB"), (r"megabytes?|mb\b", "MB"), (r"kilograms?|kg\b|quilos?", "kg"),
    (r"kilometers?|kilometres?|km\b|quil[oô]metros?", "km"), (r"meters?|metres?|metros?", "m"),
    (r"frames per second|fps\b", "fps"), (r"degrees?|°c|graus?", "°C"), (r"tokens? per second|tok/s", "tok/s"),
    (r"people|persons|pessoas", "people"), (r"units?|unidades?", "units"),
]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


@dataclass
class Series:
    title: str
    unit: str
    style: str
    points: list            # [{"label": str, "value": float}]
    source: str
    too_many: bool = False


def _value(text: str) -> float:
    return float(text.replace("−", "-").replace(",", "."))


def _unit(text: str, item_units: list[str]) -> str:
    lowered = text.lower()
    written = [u.strip() for u in item_units if u and u.strip()]
    if written and len(written[-1]) <= 16 and re.search(
            r"\b(thousand|million|billion|trillion|mil|milh[oõ]es|milh[aã]o|bilh[oõ]es|bilh[aã]o|bn)\b",
            written[-1], re.I):
        return written[-1]                           # "29.2 million people": the magnitude is part of the unit
    m = re.search(r"\b(?:in|em|of|de)\s+([^\s.,;:]+(?:\s+per\s+\w+)?)", lowered)
    candidates = [m.group(1)] if m else []
    candidates += [u.lower() for u in item_units if u]
    for cand in candidates:
        for pattern, unit in UNITS:
            if re.fullmatch(pattern, cand, re.I):
                return unit
    for pattern, unit in UNITS:                      # a unit named anywhere ("render times in seconds")
        if re.search(r"(?<![\w])(?:" + pattern + r")(?![\w])", lowered):
            return unit
    written = [u.strip() for u in item_units if u and u.strip()]
    if written and len(written[-1]) <= 16:           # the words after the last value ("million people")
        return written[-1]
    return "value"


def _ordered(labels: list[str]) -> bool:
    low = [label.lower().strip() for label in labels]
    try:
        nums = [float(x.replace(",", ".")) for x in low]
        return all(a < b for a, b in zip(nums, nums[1:]))
    except ValueError:
        pass
    if all(len(x) == 1 and x.isalpha() for x in low):
        return all(ord(b) - ord(a) == 1 for a, b in zip(low, low[1:]))
    for seq in (MONTHS, MESES, DAYS):
        idx = [next((i for i, m in enumerate(seq) if x.startswith(m)), -1) for x in low]
        if all(i >= 0 for i in idx) and all(a < b for a, b in zip(idx, idx[1:])):
            return True
    m = [re.fullmatch(r"(q|t|week|semana|day|dia|step|passo|shot|v)\s?(\d+)", x) for x in low]
    if all(m):
        n = [int(x.group(2)) for x in m]
        return all(a < b for a, b in zip(n, n[1:]))
    return False


def _title(text: str, unit: str) -> str:
    head = re.split(r"(?<=[^\d])[.:](?:\s|$)|\n", text.strip(), maxsplit=1)[0]
    head = _LEAD.sub("", head).strip()
    head = re.split(r"\s+(?:in|em)\s+\S+\s*$", head)[0]
    head = re.sub(r"[^\w\s%/()'’-]", "", head, flags=re.U).strip()
    if not head or len(head) > 60 or re.search(r"\d", head):
        return "Your values"
    return (head[0].upper() + head[1:])[:72]


def series(text: str, style_hint: Optional[str] = None) -> Optional[Series]:
    """Label/value pairs written in the message, or None (never guesses missing values)."""
    if not text:
        return None
    body = text.strip()
    items = [p for p in _SPLIT.split(body) if p]
    points, units = [], []
    for item in items:
        # Sentences inside one item: before the list starts the pair is in the last one ("Data: A 84"),
        # once inside it, in the first ("fun 120. Show them as a pie chart.").
        frags = [f for f in re.split(r"(?<=[^\d])\.\s+|(?<=\d)\.\s+(?=[A-Z\u00C0-\u00DD])|:\s+", item) if f]
        tail = (_LEAD.sub("", frags[-1]) if not points else frags[0]) if frags else ""
        m = _ITEM.search(tail)
        if not m:
            if points:
                break                                # the list ended
            continue
        label = m.group("label").strip(" -–—'\"")
        if not label or len(label) > 24:
            continue
        points.append({"label": label, "value": _value(m.group("num"))})
        units.append(m.group("unit") or "")
    if len(points) < 2:
        return None
    labels = [p["label"] for p in points]
    if len(set(labels)) != len(labels):
        return None
    unit = _unit(body, units)
    style = style_hint or ("line" if _ordered(labels) else "bar")
    pt = looks_portuguese(body)
    source = "Valores da sua mensagem" if pt else "Values from your message"
    return Series(title=_title(body, unit), unit=unit, style=style, points=points[:MAX_POINTS], source=source,
                  too_many=len(points) > MAX_POINTS)


def summary(points: list, unit: str, style: str, portuguese: bool = False) -> str:
    """Computed from the data, never written by a model."""
    hi = max(points, key=lambda p: p["value"])
    lo = min(points, key=lambda p: p["value"])
    u = "" if unit in ("value", "valor", "") else f" {unit}"
    f = lambda p: f"{p['label']} ({format_number(p['value'])}{u})"  # noqa: E731
    if portuguese:
        text = f"Maior: {f(hi)}. Menor: {f(lo)}."
        if style == "line":
            text = (f"De {points[0]['label']} a {points[-1]['label']}: {format_number(points[0]['value'])} → "
                    f"{format_number(points[-1]['value'])}{u}. " + text)
        return (text + " Selecione um ponto para ver o valor.")[:210]
    text = f"Highest: {f(hi)}. Lowest: {f(lo)}."
    if style == "line":
        text = (f"From {points[0]['label']} to {points[-1]['label']}: {format_number(points[0]['value'])} → "
                f"{format_number(points[-1]['value'])}{u}. " + text)
    return (text + " Select a mark for its value.")[:210]


def chart_spec(s: Series, portuguese: bool = False) -> dict:
    return {"version": 1, "kind": "chart", "title": s.title, "summary": summary(s.points, s.unit, s.style, portuguese),
            "style": s.style, "source": s.source, "illustrative": False, "unit": s.unit, "points": s.points}


def looks_portuguese(text: str) -> bool:
    from ..voice.segmenter import looks_portuguese as lp

    return lp(text)
