"""Is something ordered here: a note, or something to look at? Pure, English and Portuguese; ``llm/judge.py`` asks the model.

Up to 0.108 a list of words decided alone. "Sketch the water cycle" was drawn; so was "don't draw anything, just explain", and "scribble
this down: ..." was no note, because nobody had thought of that verb. A list of words is quick and good where the wording is plain, and
it never ends elsewhere. So the rules keep the plain cases, a refusal among them (``by_rules``). Where a message has such a word and the
rules cannot be sure (``doubtful``), the big model on this computer is asked for one word (``question``, ``read``). It says how sure it
is: sure, and it is done; in doubt, the message is answered like any other, with a button under the reply that offers it (``offer``).
Without a local model the rules stand alone, as before.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Optional

from . import meant

_F = re.I | re.U
NOTE, DRAW, TALK = "note", "draw", "talk"
MEND = "mend"                      # offered only: to change the owner's notes where they still say what was just corrected (knowledge/mend.py)
SURE = 0.80                        # so much of its trust in one word, and it is done without asking back
SURE_NOTE = 0.85                   # a note is written into the owner's files: a little more
OFFER = 0.20                       # so much for a note or a drawing that was not done, and a button offers it
LONGEST = 240                      # an order is short; what is longer brings its own matter, and the rules read it
_LABELS = {"KEEP": NOTE, "SHOW": DRAW, "TALK": TALK}


@dataclass(frozen=True)
class Order:
    what: str                      # note | draw | talk
    sure: bool = True
    refused: str = ""              # talk, because this was said not to be wanted: note | draw
    offer: str = ""                # what a button under the reply offers
    trust: float = 1.0
    leans: str = ""                # unsure, but this comes first: with the rules on its side it is enough


# -- the plain cases ---------------------------------------------------------------------------------------------------
_KEEPING = (r"(?:notes?|noted|noting|memos?|jot\w*|scribbl\w*|reminders?|"
            r"(?:write|writing|written|put|pop|stick|add|save|saving|keep|keeping|store|record|log|file|track)\b(?= (?:[\w'-]+ ){0,3}?(?:this|that|it|down|these|those|safe|somewhere|track|record|list|notes?|memo)\b)|"
            r"hold on(?:to| to)|\w*(?:not|n'?t) (?:want to |let me |let us )?(?:forget|lose|get lost)|want (?:this|that|it) written|on paper|in writing|"
            r"anot\w+|notas?|(?:registr|regist)[aeor]\w*|guard[ae]\w*|salv[ae]\w*|(?:escrev[ae]\w*|bot[ae]r?|coloc[ae]r?|coloque|p[oõ]e|joga)\b(?= (?:[\w-]+ ){0,3}?(?:a[ií]|isso|isto|notas?|pra|para|lista)\b)|"
            r"n[aã]o (?:me )?(?:deix[ae]\w* (?:eu )?|quero |posso )?(?:me )?esquecer|(?:deix[ae]\w* )?isso se perder|lembretes?)")
_SHOWING = (r"(?:draw|drawing|drawn|draws|drew|sketch\w*|diagrams?|(?:flow ?)?charts?|charted|graphs?|plot\w*|maps?|mapped|timelines?|tables?|pictures?|picturing|images?|illustrat\w+|visuali[sz]\w*|visuals?|"
            r"simulat\w+|animat\w+|models?|show(?:s|n|ed|ing)?|see|(?:a )?look at|side by side|in(?:to)? (?:bars|columns|a tree)|view|figures?|schematics?|floor ?plans?|lay\b(?= .*\bout\b)|"
            r"desenh\w+|esbo[cç]\w+|diagramas?|fluxogramas?|gr[aá]ficos?|mapas?|enxergar|olhada|linhas? do tempo|tabelas?|imag(?:em|ens)|figuras?|ilustr\w+|visualiz\w+|simul\w+|modelos?|mostr\w+|ver|esquemas?|plot[ae]\w*)")
_KEEPS, _SHOWS = re.compile(rf"\b{_KEEPING}", _F), re.compile(rf"\b{_SHOWING}\b", _F)
# "don't draw anything", "no need to write this down", "skip the diagram", "não precisa anotar", "esquece o desenho"
_LITTLE = r"(?:(?:you|to|have|need|want|wish|bother|bothering|a|an|any|anything|the|that|this|it|me|for|with|another|more|please|voc[eê]|precisa|precisas|quero|queria|tem|que|[eé]|necess[aá]rio|um|uma|o|a|os|as|nenhum|nenhuma|me|mais|fa[cç]a|faz|fazer|make|making|do|save|keep|take|taking)[ ]+){0,5}?"
_REFUSED_NOTE = r"(?:not(?:e|es|ed|ing)\b|memo|jot|scribble|write (?:this|that|it|any|them|anything) ?down|write (?:this|that|it)\b|writ(?:e|ing) (?:it |this |that )?down|save (?:this|that|it)|keep (?:this|that)|remember (?:this|that)|record (?:this|that|it)|anot\w+|notas?\b|guard\w+|salv\w+|registr\w+|escrev\w+ (?:isso|isto|nada))"
_REFUSED_DRAWING = r"(?:draw\w*|sketch\w*|diagrams?|charts?|graphs?|plots?|pictures?|images?|visuals?|visuali[sz]\w*|illustrat\w+|simulations?|timelines?|maps?|desenh\w+|gr[aá]ficos?|diagramas?|imag(?:em|ens)|ilustr\w+|figuras?|esquemas?|visuais|simula\w+)"
_NO = (r"(?:(?<!why )(?:do not|don'?t|please not)|no need|needn'?t|don'?t need|without|skip|never ?mind|(?<!n't )(?<!nt )(?<!not )forget(?: about)?|(?:rather|prefer) (?:you )?(?:not|didn'?t|no)|stop|no more|"
       r"n[aã]o|sem|(?<!n[aã]o )esque[cç][ae]|chega de|nada de|para de|pare de|dispenso|deixa pra l[aá])")
_NO_NOTE = re.compile(rf"(?:^|(?<=[\s,;.!?]))\b{_NO}[ ]+{_LITTLE}{_REFUSED_NOTE}(?: ?(?:down|a[ií]|isso|isto|anything|nothing|nada|any of (?:this|that)|of (?:this|that|it)))*\b", _F)
_NO_DRAWING = re.compile(rf"(?:^|(?<=[\s,;.!?]))\b{_NO}[ ]+{_LITTLE}{_REFUSED_DRAWING}(?: ?(?:anything|nothing|nada|it|that|this|this time|isso|now|agora))*\b", _F)
_NEVER_MIND = re.compile(r"\b(?:never ?mind|forget (?:it|that)|deixa (?:pra|para) l[aá]|esquece(?: isso)?)\s*[.!]*$", _F)
_WHY_NOT = re.compile(r"\b(?:why (?:do|did|can|would)n'?t you|why not|por ?que (?:voc[eê] )?n[aã]o|how about)\b", _F)
_STILL = re.compile(r"\b(?:instead|but (?:draw|show|sketch|note)|mas (?:desenh|mostr|anot))\b", _F)
# "Draw ...", "can you sketch ...", "me mostra ...": the wording that was always understood
_DRAWS = re.compile(r"^\W*(?:(?:please|arnold|hey|ok(?:ay)?|now|so|and|then|por favor|agora|ent[aã]o|e)[\s,]+)*(?:(?:can|could|would|will) you (?:please )?|(?:voc[eê] )?(?:pode|poderia|consegue) )?"
                    r"(?:(?:draw|sketch|plot|illustrate|visuali[sz]e) (?:me |us |it\b|this|that|an? |the |some |how |what |out )|show me (?!(?:some )?(?:respect|mercy|love)\b)|"
                    r"(?:me )?(?:desenh[ae]r?|ilustr[ae]r?|mostr[ae]r?|plot[ae]r?) (?!respeito))", _F)


def by_rules(text: str) -> Optional[Order]:
    """What needs no asking: a drawing in the plainest words, or something that is said not to be wanted. None: see ``doubtful``."""
    if not text or len(text) > LONGEST or "\n" in text:
        return None
    if _DRAWS.match(text):
        return Order(DRAW)
    if _WHY_NOT.search(text) or _STILL.search(text):
        return None
    for what, pattern in ((DRAW, _NO_DRAWING), (NOTE, _NO_NOTE)):
        m = pattern.search(text)
        rest = f"{text[:m.start()]} {text[m.end():]}" if m else ""
        if m and not _hint(rest):                              # "never mind the notes, draw me a map" goes on with an order
            return Order(TALK, refused=what)
    end = _NEVER_MIND.search(text)
    if end is not None and _hint(text[:end.start()]):
        return Order(TALK, refused=DRAW if _SHOWS.search(text) else NOTE)
    return None


def _hint(text: str) -> bool:
    return _KEEPS.search(text) is not None or _SHOWS.search(text) is not None


# "Tell me ...", "can you explain ...": wanted is an answer in words, no note and no drawing
_IN_WORDS = re.compile(r"^\W*(?:(?:please|arnold|hey|ok(?:ay)?|now|so|and|then|por favor|agora|ent[aã]o|e)[\s,]+)*(?:(?:can|could|would|will) you (?:please )?|(?:voc[eê] )?(?:pode|poderia|consegue) )?"
                       r"(?:(?:me )?(?:tell|explain|describe|say|write|rewrite|rephrase|translate|summari[sz]e|proofread|correct|fix|check|calculate|solve|count|name|suggest|recommend|answer|teach|remind|remember|help|search|look up|google|"
                       r"diz|diga|fala|fale|cont[ae]|explica|explique|descrev[ae]|escrev[ae]|reescrev[ae]|traduz[ae]?|resum[ae]|corri[gj][ae]|revis[ae]|calcul[ae]|resolv[ae]|sugir[ae]|sugere|recomend[ae]|respond[ae]|ensin[ae]|ajud[ae]|procur[ae]|pesquis[ae]|lembr[ae]))\b", _F)
_MAY = re.compile(r"\b(?:(?:can|could|would|will|may) (?:i|we|you)|any (?:chance|way)|how about|(?:voc[eê] )?(?:pode|poderia|consegue)|d[aá] pr?a|tem como|posso)\b", _F)
_WORDS = re.compile(r"[^\W\d_]{2,}")


def doubtful(text: str) -> bool:
    """Is it worth a question to the model? A message with a word of keeping or showing in it, and any other that wants something without
    saying plainly that it wants words. (Up to the first trial only those with a known word were asked: of ten orders that were missed
    then, nine had none. So the shape of the sentence decides, not a longer list.)"""
    if not text or len(text) > LONGEST or "\n" in text or "```" in text or len(_WORDS.findall(text)) < 3 or not meant.asked_for(text):
        return False
    return _hint(text) or not meant.just_says(text) and any(_wants(p) for p in meant.parts(text) if not meant.tells(p))


def _wants(part: str) -> bool:
    if _IN_WORDS.match(part):
        return False
    return _MAY.search(part) is not None if meant.question(part) else True


# -- asking the model --------------------------------------------------------------------------------------------------
_RULE = ("You sort messages to a personal assistant. Answer with one word.\n"
         "KEEP: the user orders that something is written into their notes or kept for later.\n"
         "SHOW: the user wants to see something: a drawing, chart, diagram, map, table, timeline or simulation.\n"
         "TALK: anything else. Also when they only talk about notes or drawings, ask how something is done, or say that they do NOT want one.\n\nExamples:\n")
_EXAMPLES = (
    ("KEEP", ("note this", "put this in my notes", "can you keep a record of this?", "don't let me forget this, the visit is on Friday", "file this under house: the roof was fixed in April",
              "anota isso", "guarda essa informa\u00e7\u00e3o pra mim", "toma nota, a encomenda chega na ter\u00e7a")),
    ("SHOW", ("draw a volcano", "can you show me the planets?", "make a chart of the sales per month", "visualise the steps of the process", "I'd like a picture of the structure",
              "desenha um vulc\u00e3o", "faz um gr\u00e1fico das vendas por m\u00eas", "queria ver como \u00e9 um motor por dentro")),
    ("TALK", ("my sister draws very well", "the chart in the newspaper was wrong", "don't draw anything, just explain it", "what is a chart good for?", "tell me a story about a lighthouse",
              "she kept a record of every bird she saw", "what was the picture about?", "n\u00e3o precisa anotar", "escreve um poema sobre o mar", "I drew a cat yesterday", "I need to take better notes")))
PROMPT = _RULE + "\n".join(f'"{t}" -> {label}' for label, texts in _EXAMPLES for t in texts) + "\n"
ASKED = {"grammar": 'root ::= "\\n"? ("KEEP" | "SHOW" | "TALK")', "logprobs": True, "top_logprobs": 12}


def question(text: str) -> list[dict]:
    """The model hears the message as something to sort, never as something to do; the answer can only be one of three words."""
    said = " ".join(text.replace('"', "'").split())
    return [{"role": "system", "content": PROMPT}, {"role": "user", "content": f'"{said}" ->'}, {"role": "assistant", "content": "\n"}]


def read(tokens: list) -> Optional[Order]:
    """The verdict from the first word that tells one from another: how the trust falls on the three. None: no such answer."""
    for token in tokens or []:
        if not isinstance(token, dict) or not str(token.get("token", "")).strip():
            continue
        share = dict.fromkeys(_LABELS, 0.0)
        others = [t for t in token.get("top_logprobs") or [] if isinstance(t, dict)]
        for one in others or [token]:
            word, logprob = str(one.get("token", "")).strip(), one.get("logprob")
            label = next((x for x in _LABELS if word and x.startswith(word)), None)
            if label and isinstance(logprob, (int, float)):
                share[label] += math.exp(min(0.0, logprob))
        whole = sum(share.values()) if others else 1.0         # (only the word itself: its own trust counts)
        return verdict({_LABELS[k]: v / whole for k, v in share.items()}) if whole > 0 and any(share.values()) else None
    return None


def verdict(share: dict[str, float]) -> Order:
    best = max(share, key=share.get)
    trust, wish = share[best], max((NOTE, DRAW), key=lambda k: share.get(k, 0.0))
    if trust >= (SURE_NOTE if best == NOTE else SURE):
        return Order(best, trust=trust)
    return Order(TALK, sure=False, offer=wish if share.get(wish, 0.0) >= OFFER else "", trust=trust, leans=best)


def said(offer: str, portuguese: bool) -> str:
    """The words a button under a reply says for the owner: the plain ones, which no rule doubts."""
    return {NOTE: ("note this", "anota isso"), DRAW: ("draw it", "desenha isso"), MEND: ("yes, change my notes", "sim, muda minhas notas")}[offer][portuguese]


# -- a note that was ordered in other words ----------------------------------------------------------------------------
_PIECE = re.compile(r"\s*:\s+|[.!;?]+\s+|,\s+", _F)
_THAT = re.compile(r"\s(?:that|que)\s+(?=\S+\s+\S)", _F)
_POINTS = re.compile(r"(?<!\w)(?:this|these|those|that|it|is[st]o|ess[ae]s?|est[ae]s?)\b", _F)        # "this one is important": what it is stands in the talk before


def matter(text: str) -> str:
    """What is to be noted when the message says it itself ("scribble this down: blue wire goes left"), or ""."""
    text, kept, at = (text or "").strip(), [], 0
    for end, following in [*((m.start(), m.end()) for m in _PIECE.finditer(text)), (len(text), len(text))]:
        piece = text[at:end]
        if _KEEPS.search(piece):
            m = _THAT.search(piece)                            # "write down that ..."
            if m is not None and not _KEEPS.search(piece[m.end():]):
                kept.append((at + m.end(), end))
        elif piece.strip() and not (_POINTS.search(piece) and len(piece.split()) <= 6):
            kept.append((at, end))
        at = following
    if not kept:
        return ""
    whole = _PIECE.split(text[kept[0][0]:kept[-1][1]])
    said = text[kept[0][0]:kept[-1][1]] if len(whole) == len(kept) else ". ".join(text[a:b] for a, b in kept)
    return said.strip(" .!") if len(said.split()) >= 2 and not text[kept[-1][1]:].startswith("?") else ""
