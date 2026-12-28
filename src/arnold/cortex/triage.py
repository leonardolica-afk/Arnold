"""Which questions the small model may answer by itself (pure, no Qt, no model).

``simple`` is a short list of forms a small model is good at: a word's meaning, a translation, a capital, how many legs
a spider has. Everything else stays with the big model: anything that asks why or how, needs today's facts, is about a
person's life, Arnold or the user, or leans on what was said before. ``sure`` then reads from the small model's own word
probabilities whether it knew or guessed; a guess becomes the first take, never the answer.

The two thresholds are a first setting: they were not calibrated against a real model yet."""
from __future__ import annotations

import re
import unicodedata

MAX_WORDS = 14
MEAN = -0.25           # the average log-probability of its words: below, it was choosing between several answers
WORST = -2.3           # one word it gave less than a 10 % chance
_FORMS = tuple(re.compile(p) for p in (
    r"what(?: is|s| are) (?:the )?(?:capital|currency|language|plural|past tense|opposite|antonym|synonym|abbreviation|chemical symbol|symbol|"
    r"meaning|definition|formula|colou?r|shape|continent)s? (?:of|for) .+",
    r"what (?:colou?r|continent|language) (?:is|are|do they speak in) .+",
    r"what does .+ (?:mean|stand for)", r"what is meant by .+", r"define .+", r"(?:a |another |give me a )?(?:synonym|antonym|word) for .+",
    r"what(?: is|s| are) an? [a-z' -]{3,40}", r"who (?:wrote|painted|composed|invented|discovered|sculpted) .+",
    r"how do (?:you|i) (?:say|spell) .+", r"translate .+", r"how many (?:legs|sides|corners|wings|arms|letters|strings|players|planets|continents|"
    r"oceans|colou?rs|keys|teeth|bones|hearts|eyes|states) .+", r"is .+ an? (?:fruit|vegetable|mammal|planet|metal|verb|noun|country|continent|reptile|bird|fish|insect)",
    r"qual (?:e )?(?:a|o) (?:capital|moeda|lingua|idioma|plural|sinonimo|antonimo|contrario|simbolo|significado|formula|cor) (?:de|do|da|dos|das) .+",
    r"o que (?:significa|quer dizer) .+", r"o que e uma? [a-z' -]{3,40}", r"quem (?:escreveu|pintou|compos|inventou|descobriu) .+",
    r"como se (?:diz|escreve) .+", r"traduz[ae]? .+", r"quant[oa]s (?:patas|pernas|lados|letras|planetas|continentes|oceanos|dentes|ossos|jogadores|cores|estados) .+",
    r"(?:um )?(?:sinonimo|antonimo) (?:de|para) .+"))
_NOT = re.compile(r"\b(?:why|how (?:does|do i make|can|to)|explain|compare|versus|vs|difference|best|better|should|code|script|function|because|and then|"
                  r"good|bad|today|now|current|currently|latest|newest|recent|price|cost|news|weather|score|won|president|minister|ceo|king|queen|stock|version|"
                  r"you|your|yours|yourself|arnold|my|mine|me|we|our|it|this|that|these|those|he|she|they|him|her|them|"
                  r"hoje|agora|atual|atualmente|recente|preco|noticias|clima|presidente|ministro|voce|voces|seu|sua|teu|meu|minha|"
                  r"isso|isto|aquilo|ele|ela|eles|elas|por que|porque|explique|explica|compare|diferenca|melhor)\b")
_ALLOWED = re.compile(r"^(?:how do (?:you|i) (?:say|spell)|give me a)\b")


def _fold(text: str) -> str:
    plain = unicodedata.normalize("NFKD", (text or "").lower().replace("\u2019", "'"))
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    plain = re.sub(r"\bwhat's\b", "what is", re.sub(r"\bwho's\b", "who is", plain))
    plain = re.sub(r"^(?:(?:hey|hi|hello|so|ok|okay|and|oi|ola|e|quick question|please|por favor|arnold)[\s,!:.]+)+", "", plain)
    return re.sub(r"\s+", " ", re.sub(r"[\"\u201c\u201d]", "", plain)).strip(" ?!.")


def simple(text: str) -> bool:
    """One short question of a kind the small model is good at, standing by itself."""
    if not text or re.search(r"[.?!]\s+\S", text.strip()) or "\n" in text or "://" in text:
        return False                                  # more than one sentence
    q = _fold(text)
    if len(q.split()) > MAX_WORDS or not any(p.fullmatch(q) for p in _FORMS):
        return False
    rest = _ALLOWED.sub("", q)
    if q.startswith(("translate", "traduz", "define", "how do you say", "how do i say", "como se diz", "what does", "o que significa", "o que quer dizer")):
        return True                                   # what is asked about are words: any word may be among them
    return not _NOT.search(rest)


def sure(logprobs: list[float], text: str = "") -> bool:
    """Did the small model know, by its own word probabilities? Without any, no."""
    if not logprobs or re.search(r"(?i)\bnot (?:entirely |quite |really )?sure\b|\bi (?:don'?t|do not) know\b|\bn[a\u00e3]o (?:sei|tenho certeza)\b", text or ""):
        return False
    return sum(logprobs) / len(logprobs) >= MEAN and min(logprobs) >= WORST
