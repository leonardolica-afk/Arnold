"""The keeper of the vault: what may be written into it, where, and with which words about where it came from.

Seven questions are asked of every statement: is it useful beyond this conversation, does the vault have it already, is it
confirmed or guessed, does it contradict something, is it sensitive, which note does it belong to, and should it be written
at all. Nothing contradicting and nothing guessed is ever written by itself; a statement keeps who said it and when.
Arnold's own notes (``own.py``, folder ``Arnold``) follow its memory and are not asked about here.
"""
from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass, field
from functools import lru_cache

from ..core import learn
from . import note as N
from .index import Index
from .recall import _GENERIC, _SECRET, _terms

NEW, KNOWN, AGAINST, SENSITIVE, REFUSED, PASSING = "new", "known", "against", "sensitive", "refused", "passing"
MEND = "mend"                                                        # the owner corrected something, and lines of theirs still say the old (``mend.py``)
TOLD, INFERRED, WRITTEN = "told", "inferred", "written"              # said by the owner; concluded by Arnold; dictated for the vault
INBOX, HEADING = "Learned in conversation.md", "Noted by Arnold"

_NUMBERS = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b|\b\d{2}\.?\d{3}\.?\d{3}-?[\dxX]\b|\b(?:\d[ -]?){13,19}\b")
_PAPERS = re.compile(r"\b(?:cpf|rg|passport|passaporte|cnh|social security|ssn|iban|account number|n[uú]mero da conta|conta banc[aá]ria|ag[eê]ncia|credit card|cart[aã]o de cr[eé]dito|cvv|pix)\b[^.\n]{0,24}\d", re.I)
_STREET = re.compile(r"\b(?:rua|avenida|av\.|travessa|alameda|street|avenue|road)\s+[^\n,]{2,50},?\s*(?:n[ºo°.]*\s*)?\d+|\b\d{1,5}\s+[A-Z]\w+(?:\s\w+)?\s(?:street|avenue|road|lane|drive)\b", re.I)
_PRIVATE = re.compile(r"\b(?:diagnos\w+|diagn[oó]stic\w+|depress\w+|bipolar|hiv|cancer|c[aâ]ncer|therap\w+|terapia|medicat\w+|medica[cç][aã]o|divorce\w*|div[oó]rcio|custody|cust[oó]dia|guarda (?:dos|das|do|da)|lawsuit|"
                      r"processo judicial|abuse\w*|abuso|affair|debts?|d[ií]vidas?)\b", re.I)
_PASSING = re.compile(r"\b(?:right now|today|tonight|tomorrow|this (?:morning|afternoon|evening|week)|at the moment|currently (?:tired|hungry)|agora|hoje|amanh[aã]|esta (?:semana|tarde|noite)|neste momento|"
                      r"(?:is|are|feels?) (?:anxious|upset|excited|nervous today|in a hurry)|est[a\u00e1] (?:ansios|nervos|trist|chatead|animad|atrasad|com pressa)\w*|"
                      r"tired|hungry|cansad[oa]|com fome|com sono)\b", re.I)
_NOT = re.compile(r"\b(?:not|never|no longer|don't|doesn't|isn't|won't|stopped|dislikes?|hates?|avoids?|n[aã]o|nunca|parei|deixei|odei[oa]|detest[oa]|evit[oa])\b", re.I)
_RULES = re.compile(r"index|moc|map|readme|guide|playbook|policy|privacy|framework|maintenance|glossary|architecture|agent|template", re.I)     # notes about notes or about Arnold: no place for facts
_SLOTS = {"where they live": re.compile(r"\b(?:lives? in|based in|(?:moved|relocated) to|mora em|moro em|vive em|mudou-se para|mudei para)\s+(.{2,40})", re.I),
          "where they work": re.compile(r"\b(?:works? (?:at|for)|employed (?:at|by)|trabalha (?:na|no|para a?)|trabalho (?:na|no|para a?))\s+(.{2,40})", re.I),
          "their name": re.compile(r"\b(?:name is|is called|nome é|se chama|chama-se)\s+(.{2,40})", re.I)}


@dataclass
class Judgement:
    verdict: str
    text: str
    path: str = INBOX                                                # where it belongs
    similar: list[tuple[str, str]] = field(default_factory=list)     # (note, its line)
    why: str = ""

def sensitive(text: str) -> str:
    """"" or what is wrong with writing this down: "refused" kinds are never written, "sensitive" ones only on the owner's word."""
    if _SECRET.search(text) or _PAPERS.search(text) or _NUMBERS.search(text):
        return REFUSED
    return SENSITIVE if _STREET.search(text) or _PRIVATE.search(text) else ""


def _lines(note: N.Note) -> list[str]:
    return [re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?", "", ln).strip() for s in note.sections for ln in s.text.split("\n") if ln.strip()]


def plain(line: str) -> str:
    """A line without the note about where it came from."""
    return re.sub(r"(?:\s*\*\([^)]*\)\*)?(?:\s+\^[\w-]+)?\s*$", "", line).strip()


@lru_cache(maxsize=60000)
def _line_stems(line: str) -> frozenset[str]:
    return frozenset(learn._stems(plain(line)))


def alike(a: str, b: str) -> float:
    x, y = _line_stems(a), _line_stems(b)
    return len(x & y) / len(x | y) if x and y else 0.0


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:[.,]\d+)*", plain(text)))


def contradicts(a: str, b: str, like: float) -> str:
    """"" or in what way two statements cannot both be true, as far as words can tell."""
    for name, slot in _SLOTS.items():
        x, y = slot.search(plain(a)), slot.search(plain(b))
        if x and y and not learn._stems(x.group(1)) & learn._stems(y.group(1)):
            return f"it says something else about {name}"
    if like >= 0.6 and bool(_NOT.search(a)) != bool(_NOT.search(plain(b))):
        return "one says yes, the other no"
    if like >= 0.5 and _numbers(a) and _numbers(b) and _numbers(a) != _numbers(b):
        return "the numbers differ"
    return ""


def judge(index: Index, statement: str, how: str = TOLD, target: str = "") -> Judgement:
    """What the keeper says about a statement. ``target``: the note the owner named."""
    text = re.sub(r"\s+", " ", statement).strip(" -*")
    bad = sensitive(text)
    if bad == REFUSED:
        return Judgement(REFUSED, text, target, why="it looks like a password, a document number or an account, which do not belong in notes; the Vault page keeps those encrypted")
    same, against = [], []
    with index.lock:
        near = {p for places in index.stems(sorted(_line_stems(text))).values() for p, _n in places}      # only a line with a word in common can be alike
        everywhere = any(slot.search(text) for slot in _SLOTS.values())                              # ... or say something else about the same thing
        for path, note in index.notes.items():
            if note.kept or path not in near and not everywhere:      # (Arnold's own notes say what it knows: no reason to keep it from the owner's)
                continue
            for line in _lines(note):
                like = alike(text, line)
                clash = contradicts(text, line, like)
                if clash:
                    against.append((like, note.path, line, clash))
                elif like >= 0.7:
                    same.append((like, note.path, line))
        path = target or place(index, text)
    if against:
        _l, where, line, clash = max(against)
        return Judgement(AGAINST, text, target or where, [(p, ln) for _x, p, ln, _c in sorted(against, reverse=True)[:3]], clash)
    if same:
        _l, where, line = max(same)
        return Judgement(KNOWN, text, where, [(where, line)], "the vault has it already")
    if bad:
        return Judgement(SENSITIVE, text, path, why="it is private, so it waits for your word")
    if how != WRITTEN and (_PASSING.search(text) or len(learn._stems(text)) < 2):
        return Judgement(PASSING, text, path, why="it is about this moment, not worth keeping")
    return Judgement(NEW, text, path)


# words that say how a thing is, not what it is about: "the blue wire" is no matter for the note on blue paint
_LOOKS_LIKE = learn._stems("""red blue green yellow orange purple pink brown black white grey gray left right top bottom front back side inside outside high low long short one two three four five six seven eight nine ten
    vermelho vermelha azul verde amarelo amarela laranja roxo roxa rosa marrom preto preta branco branca cinza esquerda direita cima baixo frente lado dentro fora alto alta longo curto um dois duas tres quatro cinco seis sete oito nove dez""")


def place(index: Index, text: str, least: float = 3.0) -> str:
    """The note a statement belongs to: the one that speaks most of its subject, else the inbox. ``least``: how clearly it must be
    that note (the map, which writes nothing, is content with less)."""
    terms = {t: w for t, w in _terms(text, "").items() if t not in _GENERIC and t not in _LOOKS_LIKE}
    if not terms:
        return INBOX
    rows, score, by_name = index.stems(sorted(terms)), {}, set()
    total = max(1, len(index.notes))
    for t, places in rows.items():
        paths = {p for p, _n in places if not index.notes[p].kept}
        for p in paths:
            note = index.notes[p]
            named = t in learn._stems(f"{note.name} {' '.join(note.tags)} {' '.join(s.heading for s in note.sections)}")
            if named:
                by_name.add(p)
            score[p] = score.get(p, 0.0) + terms[t] * (1 + total / len(paths)) ** 0.5 * (2 if named else 1)
    for p in list(score):
        if p not in by_name or _RULES.search(str(index.notes[p].front.get("type") or index.notes[p].name)):
            del score[p]
    best = max(score, key=lambda p: (score[p], p), default="")
    return best if best and score[best] >= least else INBOX


# -- the words that are written ----------------------------------------------------------------------------------------
_ORIGIN = {TOLD: "told in conversation, {day}", WRITTEN: "dictated, {day}", INFERRED: "inferred by Arnold, {day}, not confirmed"}


def line_for(text: str, how: str, day: str = "") -> str:
    text = text.strip().rstrip(".") + "."
    return f"- {text} *({_ORIGIN[how].format(day=day or _dt.date.today().isoformat())})*"


def add_line(text: str, line: str, heading: str = HEADING) -> str:
    """The note with one more line under Arnold's heading, at its end; everything the owner wrote stays as it is. (The date in the
    properties stays too: it says when the owner's own words were last looked at, and the line has a date of its own.)"""
    rows = text.rstrip("\n").split("\n")
    at = next((i for i, r in enumerate(rows) if re.match(rf"^#{{1,6}}\s+{re.escape(heading)}\s*$", r)), None)
    if at is None:
        return text.rstrip("\n") + f"\n\n## {heading}\n{line}\n"
    end = next((i for i in range(at + 1, len(rows)) if re.match(r"^#{1,6}\s", rows[i])), len(rows))
    while end > at + 1 and not rows[end - 1].strip():
        end -= 1
    return "\n".join(rows[:end] + [line] + rows[end:]) + "\n"


def replace_line(text: str, old: str, line: str) -> str:
    """The note with ``line`` where ``old`` stood ("" = not found). The old words stay in the earlier versions."""
    rows = text.split("\n")
    at = next((i for i, r in enumerate(rows) if old and re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?", "", r).strip() == old), None)
    if at is None:
        return ""
    mark = r"^\s*" if line.startswith("- ") else r"^\s*(?:(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?)?"      # (a line without a bullet of its own gets the old one's)
    rows[at] = re.match(mark, rows[at]).group() + line
    return "\n".join(rows)


def inbox(day: str = "") -> str:
    day = day or _dt.date.today().isoformat()
    return f"---\ntype: inbox\nauthor: arnold\nconfidence: mixed\ncreated: {day}\nupdated: {day}\ntags: [arnold, inbox]\n---\n\n# Learned in conversation\n\nWhat Arnold noted and found no better place for. Move it where it belongs.\n"
