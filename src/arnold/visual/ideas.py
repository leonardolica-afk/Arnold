"""What is worth preparing while nobody is waiting (pure).

A reply has finished and the chat is quiet. Arnold can then make one or two richer visuals of the same subject: a
short lesson about a mechanism, an animation of a proof, a model of something that changes, a sheet of the figures.
The rules are cautious on purpose, since nobody asked for these: only for something that was explained at length,
never for small talk, a price, code or the user's own affairs, and never in a form the reply already shows.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Optional

from . import choose, fit

LEAST_WORDS = 70                          # shorter answers hold too little to make something richer of
MOST = 2


@dataclass(frozen=True)
class Idea:
    type_id: str
    focus: str                            # what this visual should be about, told to the model that writes it


_F = re.I | re.U
_MATHS = re.compile(r"\b(derivatives?|integrals?|calculus|theorems?|proofs?|prove|equations?|algebra|matri(?:x|ces)|vectors?|eigen\w+|geometry|trigonometr\w+|"
                    r"triangles?|polynomials?|logarithms?|exponentials?|probabilit\w+|bayes\w*|limits?|series|fourier|gradients?|complex numbers?|"
                    r"derivadas?|integra(?:l|is)|c[aá]lculo|teoremas?|provas?|demonstra[cç][aã]o|equa[cç](?:[aã]o|[oõ]es)|[aá]lgebra|matriz(?:es)?|vetor(?:es)?|"
                    r"geometria|trigonometria|tri[aâ]ngulos?|polin[oô]mios?|logaritmos?|probabilidade)\b", _F)
_TEX = re.compile(r"\$[^$\n]{2,}\$|\\\(|\\\[|\\frac|\\int|\\sum")
_OBJECT = re.compile(r"\b(anatomy|structure of|parts of (?:a|an|the)|inside (?:a|an|the)|what does .{2,40} look like|shape of|components? of|"
                     r"anatomia|estrutura d[aeo]s?|partes d[aeo]s?|dentro d[aeo]|como [eé] um|formato d[aeo]|componentes? d[aeo]s?)\b", _F)
# "show me", "teach me", "I want to understand" are about the subject; "should I leave my job?" is about the user
_ASKING = re.compile(r"\b(?:show|tell|teach|give|help|explain(?: it)?(?: to)?|walk) me\b|\bi (?:want|need|would like|'d like) to (?:know|learn|understand|see)\b|\bcan i\b|"
                     r"\bi don'?t (?:get|understand)\b|\b(?:me (?:mostre|mostra|explique|explica|ensine|ensina|conte|fale)|(?:mostre|explique|ensine)-me|"
                     r"(?:eu )?(?:quero|queria|gostaria de) (?:saber|aprender|entender|ver))\b", _F)
_SELF = re.compile(r"\b(?:i|i'm|i've|i'll|me|my|mine|we|our|us|eu|meu|minha|meus|minhas|mim|n[oó]s|nosso|nossa)\b", _F)


def personal(question: str) -> bool:
    """The question is about the user's own life, work or things: nothing to make a lesson of."""
    return bool(_SELF.search(_ASKING.sub(" ", question or "")))


def _subject(question: str, s: "fit.Signals", answer: str) -> list[Idea]:
    """Every form that would show this subject in a way the words cannot, best first."""
    q = question or ""
    out: list[Idea] = []

    def add(type_id: str, focus: str) -> None:
        if all(i.type_id != type_id for i in out):
            out.append(Idea(type_id, focus))

    if _MATHS.search(q) or len(_TEX.findall(answer)) >= 3:
        add("motion", "the central idea made visible: things move, step by step, until it is obvious why it holds")
        add("math", "the key result worked out, one line at a time")
        add("lesson", "the idea in small steps, with two or three questions to try")
    if fit.CHANGES.search(q) and (s.process or s.quantities or s.time_series or s.relations or s.topic):
        add("dynamics", "how the quantities change each other over time, with the rates as sliders")
    if fit.MOVES.search(q) and (s.process or s.topic):
        add("space", "the thing in motion in three dimensions, written as formulas, with the two or three quantities that matter as sliders")
    if _OBJECT.search(q):
        add("model", "the thing itself in three dimensions, its main parts named")
    if s.history or s.dates >= 4:
        add("timeline", "the turning points in order, each with its consequence")
        if len(s.answer_places) >= 3:
            add("map", "where it happened")
        add("lesson", "what happened and why, with questions that ask for the reason, not the date")
    if s.process:
        add("lesson", "how it works in small steps, with two or three questions to try")
        add("motion", "the mechanism in motion, one step after another")
    if s.quantities and s.numbers >= 6:
        add("sheet", "every figure of the answer in one table, with the totals or ratios that matter")
    if s.kinds or s.aspects or s.relations or s.topic:
        add("mind_map" if s.aspects or s.kinds else "lesson", "the main parts and how they belong together" if s.aspects or s.kinds else
            "the idea in small steps, with two or three questions to try")
        add("lesson", "the idea in small steps, with two or three questions to try")
    return out


def ideas(question: str, answer: str, shown: Iterable[str] = (), limit: int = MOST, signals: Optional["fit.Signals"] = None) -> list[Idea]:
    """What to prepare for a finished reply, best first; nothing for most replies. ``shown``: the catalogue types the
    reply has already."""
    if limit <= 0 or "```" in (answer or "") or len(re.findall(r"\w+", answer or "")) < LEAST_WORDS:
        return []
    if not choose.gate(question or "") or personal(question):
        return []
    s = signals or fit.signals(question, answer)
    seen = set(shown)
    return [i for i in _subject(question, s, answer) if i.type_id not in seen][:limit]


_LATER = re.compile(r"\bin (?:the )?background\b|\bmeanwhile\b|\bwhile (?:i|we) (?:talk|chat|read|work|wait|do)\w*\b|\bwhen (?:you have|you've got|there is) time\b|"
                    r"\btake your time\b|\b(?:em|no) segundo plano\b|\benquanto (?:isso|(?:a gente|n[oó]s|eu) \w+)\b|\bquando (?:puder|tiver tempo)\b|\bsem pressa\b", _F)


# "a house with mountains in the background" says where the mountains are
_BEHIND = re.compile(r"\b(?:with|and|has|com|e|tem)\s+(?:[\w'-]+\s+){1,6}?(?:in (?:the )?background|(?:em|no) segundo plano)\b", _F)


def wants_later(text: str) -> bool:
    """The user asks for it to be made on the side ("...in the background", "take your time")."""
    return bool(_LATER.search(_BEHIND.sub(" ", text or "")))


_NEVER_MIND = re.compile(r"^\W*(?:oh,? |ok(?:ay)?,? |actually,? |no,? |n[aã]o,? )?(?:never ?mind|forget (?:it|that|about (?:it|that))|scrap that|drop (?:it|that)|don'?t bother|"
                         r"cancel (?:it|that)|leave it|deix[ae] (?:pra|para) l[aá]|esque[cç][ae](?: isso)?|n[aã]o precisa(?: mais)?|cancela(?: isso)?)\b", _F)


def never_mind(text: str) -> bool:
    """The user no longer wants what was being made ("never mind, what time is it?")."""
    return bool(_NEVER_MIND.search(text or ""))


def without_later(text: str) -> str:
    """The request itself, without the words about when ("make a lesson on tides in the background")."""
    return re.sub(r"\s{2,}", " ", _LATER.sub(" ", text or "")).strip(" ,.;") or (text or "")
