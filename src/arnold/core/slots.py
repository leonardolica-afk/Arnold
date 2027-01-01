"""Facts that have one answer, and what the owner takes back. Pure, English and Portuguese.

"My favourite drink is tea" has a place (the favourite drink) and an answer (tea). A new answer in the same place takes the place of the old
one; "I like tea" has no such place, and a second taste stands beside the first. Up to 0.115 only rules could replace one another: a corrected
favourite was not understood when "I lied" stood before it, and where it was understood, both answers stayed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Optional

_F = re.I | re.U
_FAV = r"(?:favou?rite|favorit[oa]|preferid[oa]|predilet[oa])s?"
_NOUN = r"(?P<noun>[^\W\d_][\w'-]*(?: (?!(?:is|are|was|were|and|but|or|so|now|has|have|é|e|são|sao)\b)[^\W\d_][\w'-]*){0,2})"
_NOT_A_THING = re.compile(r"^(?:that|this|these|those|it|they|he|she|you|your|what|which|who|how|why|where|there|one|ones|part|thing|isso|isto|aquilo|esse|essa|este|esta|ele|ela|voc[eê]|o que|qual|quem|como)\b", _F)
_ANY = re.compile(r"^(?:an?|the|my|our|your|uma?|o|a|os|as|meu|minha|nossa?|with|near|there|here|com|perto|aqui|a[ií])\b", _F)      # "I live in a flat" is no place


@dataclass(frozen=True)
class Slot:
    kind: str                       # favorite | home | name | called | work | birthday | ...
    of: str = ""                    # of what or of whom: "fruit", "dog"
    value: str = ""
    many: bool = False              # one may have several: only what is said to be wrong is replaced

    def same(self, other: Optional["Slot"]) -> bool:
        return other is not None and self.kind == other.kind and alike(self.of, other.of)


def _bare(word: str) -> str:
    word = word.lower()
    return word[:-1] if word.endswith("s") and len(word) > 3 and not word.endswith("ss") else word


def alike(a: str, b: str) -> bool:
    """The same word, a slip of the fingers allowed ("froit")?"""
    x, y = a.split(), b.split()
    return len(x) == len(y) and all(p == q or min(len(p), len(q)) >= 4 and p[0] == q[0] and SequenceMatcher(None, p, q).ratio() >= 0.8 for p, q in zip(map(_bare, x), map(_bare, y)))


def spelled(text: str) -> str:
    """``text`` with "favirute" and the like as "favorite": only a word that is meant to be it."""
    def mend(m: re.Match) -> str:
        word = m.group().lower()
        if re.fullmatch(_FAV, word):
            return m.group()
        return "favorite" if SequenceMatcher(None, word, "favorite").ratio() >= 0.75 else m.group()
    return re.sub(r"\bfa[a-z]{5,8}\b", mend, text, flags=re.I)


# -- what is taken back ------------------------------------------------------------------------------------------------
_LITTLE = r"(?:(?:no|nope|oh|wait|sorry|hmm+|well|ok|okay|hey|actually|correction|n[aã]o|ah|desculpa|espera|bem|na verdade|e|and|but)[\s,:.!]+)*"
_UNTRUE = (r"(?:i (?:\w+ ){0,2}?(?:lied|was (?:just |only )?(?:lying|joking|kidding|wrong|mistaken)|made a mistake|misspoke|made (?:that|it) up|take (?:that|it) back)|"
           r"(?:that|it)(?:'s| is| was) (?:\w+ )?(?:a lie|a joke|wrong|not true|not right|false)|(?:that|it) (?:wasn'?t|isn'?t) (?:\w+ )?(?:true|right|correct)|just kidding|"
           r"(?:eu )?(?:menti|me enganei|errei|estava (?:brincando|mentindo|errad[oa]))|(?:isso |era )?(?:[eé] |era )?(?:mentira|brincadeira))")
_MIND = r"(?:i(?:'ve| have)? changed my mind|mudei de ideia)"
_ON = r"(?:[\s,.;:!-]+(?:(?:and|but|because|so|in fact|the truth is|e|mas|porque|na verdade)[\s,]+)*|$)"
_TAKES_BACK = re.compile(rf"^{_LITTLE}{_UNTRUE}{_ON}", _F)
_TURNS = re.compile(rf"^{_LITTLE}{_MIND}{_ON}", _F)
_LIED_ABOUT = re.compile(rf"^{_LITTLE}{_UNTRUE} (?:about|sobre) (?P<what>(?:my|meu|minha) {_FAV[:-2]}s? [^,.;:]{{2,40}}?|(?:meu|minha) [^,.;:]{{2,30}}? {_FAV})[,;:]? (?:and |but )?"
                         r"(?:(?:it|they)(?:'s| is|'re| are)|the (?:real|true) one is|[eé]|s[aã]o) (?P<value>.+)$", _F)
_REAL = re.compile(r"\b(?:my|meu|minha) (?:real|true|actual)\b", _F)


def took_back(clause: str) -> tuple[str, bool]:
    """(the clause without "I lied, ...", was something said to be untrue?)."""
    m = _LIED_ABOUT.match(clause)
    if m is not None:
        return f"{m['what']} is {m['value']}", True
    m = _TAKES_BACK.match(clause)
    if m is not None:
        return clause[m.end():], True
    m = _TURNS.match(clause)
    return (clause[m.end():] if m is not None else clause), _REAL.search(clause) is not None


# -- a favourite in any order of words ---------------------------------------------------------------------------------
_HOW = r"(?:(?:new|current|actual|real|true|absolute|all[- ]time|very|own) )*"
_IS = r"(?:(?:now|actually|really|agora|na verdade) )?(?:is|are|'s|[eé]|s[aã]o)(?: (?:now|actually|really|still|agora|na verdade))*"
_MINE = re.compile(rf"^my {_HOW}(?P<fav>{_FAV}) {_NOUN}(?: now| actually| really)? (?:(?P<no>isn'?t|aren'?t|is not|are not|(?:is|are) no longer)|{_IS}) (?P<value>.+)$", _F)
_MEU = re.compile(rf"^(?:o |a )?(?:meu|minha) (?P<noun>[^\W\d_][\w'-]*(?: [^\W\d_][\w'-]*)?) (?P<fav>{_FAV}) (?P<no>n[aã]o )?{_IS} (?P<value>.+)$", _F)
_IS_MINE = re.compile(rf"^(?P<value>.{{2,80}}?)(?:,? (?:and |e )?(?:it|they|that|which|these|those|elas?|eles?|que))?(?: (?:is|are)|'s|'re| [eé]| s[aã]o) (?:(?:now|actually|still|agora) )?"
                      rf"(?:my {_HOW}{_FAV} {_NOUN}|(?:o |a )?(?:meu|minha) (?P<coisa>[^\W\d_][\w'-]*) {_FAV})(?: now| of all| agora)?$", _F)
_BUT = re.compile(r"^(?P<old>.+?)(?:,| but| mas| anymore| any more)+ (?:but |mas |rather |actually )?(?:(?:it|they)(?:'s|'re| is| are) |[eé] |s[aã]o |sim )?(?P<new>.+)$", _F)
_NOT_THAT = re.compile(r"(?:,\s*(?:and |e )?(?:not|n[a\u00e3]o) |\s+(?:and |e )?(?:not|n[a\u00e3]o) (?:the|an?|my|os?|as?|meus?|minhas?) |,?\s+(?:instead of|rather than|em vez d[eao]s?) ).+$", _F)      # "winter, not autumn"
_LIKES = re.compile(r"^(?:i (?:really |just |do )?(?:like|love|enjoy|adore)|(?:eu )?(?:gosto (?:muito )?d[eao]s?|adoro|amo))\s+", _F)


def favourite(clause: str) -> Optional[tuple[str, str, bool]]:
    """(the fact as it is kept, "" when one is only denied; the word it is about; is it Portuguese?) when a clause says what the favourite of a kind is."""
    clause = spelled(clause)
    m, pt = _MINE.match(clause), False
    if m is None:
        m, pt = _MEU.match(clause), True
    if m is not None:
        noun, fav, value = m["noun"], m["fav"].lower(), m["value"].strip(" ,.;:!")
        denied = bool(m["no"])
        if not denied and re.match(r"(?:not|n[aã]o) ", value, re.I):
            denied, value = True, value.split(" ", 1)[1]
        if denied:
            turn = _BUT.match(value)
            value = turn["new"].strip(" ,.;:!") if turn is not None else ""
        value = _NOT_THAT.sub("", value)
    else:
        m = _IS_MINE.match(clause)
        if m is None:
            return None
        pt = bool(m["coisa"])
        noun, fav = m["coisa"] or m["noun"], "favourite" if re.search(r"\bfavourite", clause, re.I) else "favorite"
        value, denied = _LIKES.sub("", m["value"]).strip(" ,.;:!"), False
        if _NOT_A_THING.match(value) or len(value.split()) > 8:
            return None
    if value and (_NOT_A_THING.match(value) or re.match(r"(?:an?|the) (?:\w+ )?(?:one|part|thing)\b", value, re.I)) or not value and not denied:
        return None
    noun = noun.lower()
    if pt:
        she = re.search(rf"\bminha {re.escape(noun)}", clause, re.I) is not None
        return (f"{'A' if she else 'O'} {noun} {'favorita' if she else 'favorito'} do usu\u00e1rio \u00e9 {value}." if value else ""), noun, True
    return (f"The user's {fav.removesuffix('s')} {noun} is {value}." if value else ""), noun, False


# -- the place of a fact that is known already -------------------------------------------------------------------------
_USER = r"(?:the user(?:'s|\u2019s)|my|their|his|her)"
_KEPT = (
    (re.compile(rf"\b{_USER} {_FAV} {_NOUN} (?:is|are) (?P<value>.+)$", _F), "favorite"),
    (re.compile(rf"^(?:the user (?:really )?(?:likes|loves) )?(?P<value>.{{2,80}}?),? (?:(?:it|they|which|that) )?(?:is|are) {_USER} {_FAV} {_NOUN}$", _F), "favorite"),
    (re.compile(rf"^{_FAV} {_NOUN}\s*(?::|is|are)\s*(?P<value>.+)$", _F), "favorite"),
    (re.compile(rf"^(?:[oa] )?(?P<noun>[^\W\d_][\w'-]*(?: [^\W\d_][\w'-]*)?) {_FAV}(?: d[oa] usu[a\u00e1]ri[oa])?\s*(?::|[e\u00e9]|s[a\u00e3]o)\s*(?P<value>.+)$", _F), "favorite"),
    (re.compile(r"^(?:the user lives in|o usu[a\u00e1]rio mora em|lives in|mora em|home:) (?P<value>.+)$", _F), "home"),
    (re.compile(r"^(?:(?:the user'?s )?name(?: is|:)|o nome do usu[a\u00e1]rio [e\u00e9]) (?P<value>.+)$", _F), "name"),
    (re.compile(r"^(?:the user wants to be called|o usu[a\u00e1]rio quer ser chamado de) (?P<value>.+)$", _F), "called by"),
    (re.compile(r"^(?:the user'?s )?(?P<kind>birthday|timezone|time zone|email|language)(?: is|:) (?P<value>.+)$", _F), ""),
    (re.compile(r"^the user'?s (?P<noun>wife|husband|partner|mother|father|mom|mum|dad|boss|girlfriend|boyfriend) is called (?P<value>.+)$", _F), "called"),
    (re.compile(r"^the user'?s (?P<noun>son|daughter|brother|sister|dog|cat|boat|car) is called (?P<value>.+)$", _F), "called+"),
    (re.compile(r"^(?:the user works (?:at|for|as)|o usu[a\u00e1]rio trabalha) (?P<value>.+)$", _F), "work+"),
    (re.compile(r"^the user'?s (?:job|role) is (?P<value>.+)$", _F), "work+"),
)


def slot(text: str) -> Optional[Slot]:
    """The place of a kept fact, or of a line in a note; None when it has no single answer."""
    said = spelled(" ".join(str(text or "").split())).strip(" .;!-*")
    for pattern, kind in _KEPT:
        m = pattern.search(said)
        if m is None:
            continue
        got = m.groupdict()
        value = got["value"].strip(" .;,!*")
        if kind == "home" and (_ANY.match(value) or not value):
            return None
        kind = kind or got["kind"].lower().replace(" ", "")
        return Slot(kind.rstrip("+"), (got.get("noun") or "").lower(), value, kind.endswith("+"))
    return None
