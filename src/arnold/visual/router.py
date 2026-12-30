"""Which model writes a visual: how much work it is, and who is there to do it (pure).

Arnold has up to three hands for the writing: the small Conversational Cortex, the model that answers (local or an
API), and an API profile the user named for demanding visuals. A visual goes to the smallest that can do it well:

* **nothing to write** (a live lab, a template, the user's own numbers): no model;
* **a short list the finished answer already holds** (key figures, a few dates, a small comparison): the small model
  copies it out. What it wrote is then held against the answer (``grounded``): one figure or name that is not there,
  and the model that answers writes it instead;
* **a diagram or a chart** with content of its own: the model that answers;
* **a design** (a lesson, an animation, a 3D object) or an unusually large request: the named API profile when there
  is one, else the model that answers.

If a visual cannot be read or does not validate, the next hand up tries (``Choice.then``). The API profile is there
only because the user chose it in Settings; it never stands in for a local model that is not loaded.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Optional, Sequence

from . import grounding, kind_catalog, spec as visual_spec

NOTHING, LIST, DIAGRAM, DESIGN = 0, 1, 2, 3
WORDS = {NOTHING: "nothing to write~nada a escrever", LIST: "a short list~uma lista curta",
         DIAGRAM: "a diagram or chart~um diagrama ou gráfico", DESIGN: "a whole design~um projeto inteiro"}
# Types drawn without a model whenever the question itself is enough (composer.local_panel): the level is for the
# rare case where it is not.
_LEVELS = {**kind_catalog.LEVELS, "lab": NOTHING, "solar_system": NOTHING, "atom": NOTHING, "shapes": NOTHING, "orbit": NOTHING,
           "double_slit": NOTHING, "pendulum": NOTHING, "projectile": NOTHING, "vectorscope": NOTHING, "harmonics": NOTHING,
           "spring": NOTHING, "wave": NOTHING, "lesson": DESIGN, "motion": DESIGN, "space": DESIGN, "system": DIAGRAM, "dynamics": DIAGRAM, "math": DIAGRAM,
           "sheet": DIAGRAM, "logic": DIAGRAM, "calendar": DIAGRAM}
_DETAIL = re.compile(r"\b(in[- ]depth|detailed|in detail|comprehensive|complete|full(?:y)?|complex|advanced|elaborate|thorough\w*|everything about|"
                     r"every (?:step|part|stage|detail)|detalhad\w+|em detalhes?|complet[oa]s?|complex[oa]s?|avan[cç]ad[oa]s?|elaborad[oa]s?|"
                     r"aprofundad\w+|tudo sobre|cada (?:passo|parte|etapa|detalhe))\b", re.I)


@dataclass(frozen=True)
class Estimate:
    level: int
    why: str                              # a few words, "English~Portuguese"


@dataclass(frozen=True)
class Choice:
    who: str                              # "none" | "small" | "big" | "frontier"
    why: str
    then: tuple[str, ...] = ()            # who tries next when this one's visual is no good


@dataclass
class Hands:
    """The endpoints there are. ``big`` is the model that answers; the others may be missing."""

    big: object
    small: Optional[object] = None
    frontier: Optional[object] = None

    def get(self, who: str):
        return getattr(self, who, None) if who in ("big", "small", "frontier") else None


def _words(text: str) -> int:
    return len(re.findall(r"\w+", text or ""))


def estimate(type_id: str, question: str = "", answer: str = "", panels: int = 1) -> Estimate:
    """How much there is to write for one catalogue type, given what was asked."""
    level = _LEVELS.get(type_id, DIAGRAM)
    if level in (NOTHING, DESIGN):
        return Estimate(level, WORDS[level])
    load = [w for w, on in (("asked for in detail~pedido em detalhes", bool(_DETAIL.search(question or ""))),
                            (f"{panels} views at once~{panels} vistas de uma vez", panels >= 3),
                            ("a long request~um pedido longo", _words(question) > 60),
                            ("a long answer to condense~uma resposta longa a resumir", _words(answer) > 700)) if on]
    if len(load) >= 2:
        en, pt = (" and ".join(w.split("~")[0] for w in load[:2]), " e ".join(w.split("~")[1] for w in load[:2]))
        return Estimate(level + 1, f"{en}~{pt}")
    return Estimate(level, WORDS[level])


def holds(type_id: str, signals) -> bool:
    """Does the finished answer already hold what a short list of this type needs?"""
    s = signals
    if s is None or getattr(s, "ahead", False):              # drawn before the answer: there is nothing to copy from
        return False
    if type_id == "timeline":
        return s.dates >= 3
    if type_id == "compare":
        return s.list_items >= 3 or s.numbers >= 4
    if type_id in ("proportion", "gauge"):
        return s.percents >= 1
    if type_id in ("pie", "donut"):
        return s.percents >= 2 or s.numbers >= 3
    return s.numbers + s.percents >= 3                        # key figures, a ranking


def choose(est: Estimate, *, holds_it: bool = False, small: bool = False, frontier: bool = False) -> Choice:
    """The hand for a visual of this size. ``small``/``frontier``: that endpoint exists and may be used."""
    if est.level <= NOTHING:
        return Choice("none", est.why)
    if est.level == LIST and small and holds_it:
        return Choice("small", "a short list the answer already holds~uma lista curta que a resposta já contém", ("big",))
    if est.level >= DESIGN and frontier:
        return Choice("frontier", est.why, ("big",))
    return Choice("big", est.why, ("frontier",) if frontier else ())


# -- was it copied, or made up? --------------------------------------------------------------------------------------
_YEAR = re.compile(r"(?<!\d)(?:1\d{3}|20\d{2})(?!\d)")
_COMMON = {"the", "and", "for", "with", "from", "that", "this", "more", "most", "less", "than", "over", "under", "about", "into", "not", "yes",
           "com", "para", "por", "dos", "das", "uma", "mais", "menos", "que", "sem", "sim", "nao"}


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text or "") if not unicodedata.combining(c)).lower()


def _stems(text: str) -> set[str]:
    """Words as a reader would match them: "countries" and "country", "lives" and "live" share a beginning."""
    return {(w[:-1] if len(w) > 3 and w.endswith("s") else w)[:5] for w in re.findall(r"[a-z]{3,}", _fold(text)) if w not in _COMMON}


def grounded(spec: dict, material: str) -> bool:
    """Every figure and year of the visual is in the material, and nearly every item is named with its words."""
    items = visual_spec.items(spec)
    if not items or not (material or "").strip():
        return False
    numbers, years, stems = grounding.stated_numbers(material), set(_YEAR.findall(material)), _stems(material)
    strange = 0
    for _, label, detail in items:
        text = f"{label} {detail}"
        if any(y not in years for y in _YEAR.findall(text)):
            return False
        if any(not grounding.is_stated(v, numbers) for v in grounding.stated_numbers(text)):
            return False
        own = _stems(label)
        strange += bool(own) and len(own & stems) * 2 < len(own)
    return strange * 5 <= len(items)                          # one item in five may be put in other words


# -- what may leave this computer ------------------------------------------------------------------------------------
def private(text: str, secrets: Sequence[str]) -> bool:
    """Does a text hold something private: a value from the vault, or a fact Arnold remembers about the user?
    A visual with such an answer is written on this computer even when an API profile is named for demanding ones."""
    folded, stems = _fold(text), _stems(text)
    digits = re.sub(r"\D", "", folded)
    for secret in secrets:
        plain = _fold(secret).strip()
        if not plain:
            continue
        if len(plain) >= 4 and plain in folded:
            return True
        long_numbers = [re.sub(r"\D", "", n) for n in re.findall(r"\d[\d .\-/]{4,}\d", plain)]
        if any(len(n) >= 6 and (n in digits or (len(n) > 9 and n[-9:] in digits)) for n in long_numbers):
            return True                                       # (a phone number is often given without its country and area)
        # a fact in other words: most of its words, or half of them with a name or two of the names it holds
        own = _stems(secret)
        names = _stems(" ".join(w for w in re.findall(r"\w+", secret)[1:] if w[:1].isupper()))
        shared, known = len(own & stems), len(names & stems)
        if len(own) >= 3 and (shared * 10 >= len(own) * 7 or known >= 2 or (known and shared * 2 >= len(own))):
            return True
    return False


def without_names(text: str, names: Sequence[str]) -> str:
    """The text with the user's own name taken out ("Sure, Sam: ..."): a visual never needs it."""
    for name in names:
        if len((name or "").strip()) >= 2:
            text = re.sub(rf",?\s*\b{re.escape(name.strip())}\b,?", " ", text, flags=re.I)
    return re.sub(r"[ \t]{2,}", " ", text)
