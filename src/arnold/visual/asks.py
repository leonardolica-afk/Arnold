"""What a message says about visuals themselves, before any subject is looked for (pure, no Qt, no model).

People wrap these requests in thanks, praise and complaints: "now it worked! thanks app, so now draw me another
one", "cool, another one", "ok, I can only see the mind map, no signs of the gravity diagram". Read as a whole such a
message seemed to have a subject ("worked", "app") and the wrong thing was drawn, or nothing. Here a message is cut
into clauses, the clauses that only comment are set aside, and what is left is one of:

``any``       any visual will do ("show me something cool", "surprise me with three simulations")
``another``   one more of what was just shown ("another one", "hit me with one more, now with gravity")
``missing``   a visual the reply spoke of is not there ("where is the diagram?", "nothing showed up")

``Ask.text`` is the clause that asks, for the words that narrow it down; ``Ask.count`` how many were asked for.
English and Portuguese, accents optional.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import labs

MOST = 4


@dataclass(frozen=True)
class Ask:
    kind: str = ""
    text: str = ""
    count: int = 1

    def __bool__(self) -> bool:
        return bool(self.kind)


# Where one clause ends: punctuation, a dash, or the words that turn from a comment to the request.
_BREAK = re.compile(
    r"[.!?;:\n]+|\s[-–—]\s|,\s*(?=(?:so|now|but|and|then|please|pls|can|could|would|let|show|draw|give|make|hit|do|how about|what about"
    r"|another|one more|two more|three more|next|something|surprise|where|i|no|nothing|the|it|you"
    r"|agora|entao|mas|e|por favor|pode|mostr\w+|desenh\w+|faz\w*|faca|mais|outr[oa]|um|uma|algo|cade|onde|nao|so|me)\b)"
    r"|\b(?:so now|and now|but now|now then|e agora|mas agora|entao agora)\b")
# Words that comment, thank, greet or hesitate; a clause made of these alone asks for nothing.
_COMMENT = frozenset("""
ok okay okey k cool nice great good wow lol haha hahaha hehe yes yeah yep yup no nope well fair enough enought perfect awesome amazing
brilliant excellent lovely sweet neat beautiful wonderful fantastic incredible impressive love loved like liked it that this was is are
were now worked works working finally thanks thank thx ty you u your so much very really a lot app arnold man bro dude mate buddy friend
hmm hm uh um oh ah ahh alright right sure fine got i im am happy with the result weird weard strange funny interesting job done well-done
hello hi hey there please again glad see fun satisfying cute sick dope and or but then
obrigado obrigada valeu brigado legal massa show beleza certo otimo otima perfeito perfeita incrivel lindo linda bonito bonita bom boa
adorei gostei amei agora funcionou sim nao pois ta tudo bem muito demais cara mano oi ola por favor isso ai esse essa foi e mas entao
""".split())
_VISUAL = (r"(?:(?:diagram|visual|simulation|animation|graph|chart|picture|drawing|plot|lab|demo|image|figure|map|model|toy|thing)s?|visuali[sz]ations?"
           r"|(?:diagrama|visua(?:l|is)|simulac(?:ao|oes)|animac(?:ao|oes)|grafico|imagem|imagens|desenho|figura|mapa|modelo)s?)")
# "can you", "let's see", "draw me", "how about": what may stand before "another one".
_LEAD = (r"(?:(?:and|now|then|so|but|please|pls|ok|okay|hey|arnold|can|could|would|will|you|i|we|may|might|let|lets|let's|us|me|see|have|get|want|wanna|to|like|do"
         r"|i'd|i'll|show|draw|give|make|create|build|play|open|try|how|what|about|hit|with|bring|on|just|got|any|for|there|be|cool|nice|great"
         r"|e|agora|entao|mas|por|favor|pode|poderia|voce|mostr\w*|desenh\w*|d[ae]|faz\w*|faca|quero|queria|ver|abr[ae]|vamos|que|tal|manda\w*|cria\w*|gera\w*|tem)\W+)*")
_ONE_MORE = (r"(?:(?:yet\s+)?another(?:\s+one)?|(?:one|two|three|four|1|2|3|4|a few|a couple|some)\s+more|a\s+(?:final|last|new|different|second|third)\s+one|(?:the\s+)?next(?:\s+one)?"
             r"|something\s+(?:else|different|new)|more\s+(?:of\s+(?:these|those|them)|" + _VISUAL + r")|keep\s+(?:them|it)\s+coming|again\W*$"
             r"|mais\s+(?:um[a]?|dois|duas|tres|alguns|algumas)|outr[oa]s?|um[a]?\s+(?:nov[oa]|diferente|ultim[oa])|(?:[oa]\s+)?proxim[oa]|algo\s+(?:diferente|novo)|mais\s+" + _VISUAL + r")")
_ANOTHER = re.compile(rf"^\W*{_LEAD}{_ONE_MORE}\b")
_DRAWS = re.compile(r"\b(?:show|draw|make|create|build|open|play|see|visuali[sz]e|mostr\w*|desenh\w*|faz\w*|faca|cri[ae]\w*|abr[ae]|ver)\b|\b" + _VISUAL + r"\b")
_COUNT = (("a couple", 2), ("two", 2), ("2", 2), ("dois", 2), ("duas", 2), ("a few", 3), ("three", 3), ("3", 3), ("tres", 3), ("some", 3),
          ("several", 3), ("alguns", 3), ("algumas", 3), ("varios", 3), ("varias", 3), ("four", 4), ("4", 4), ("quatro", 4))
_COUNTED = re.compile(r"\b(" + "|".join(w for w, _n in _COUNT) + r")\s+(?:more\s+|mais\s+|other\s+|different\s+|new\s+)?(?:\w+\s+){0,3}?" + _VISUAL + r"\b"
                      r"|\b(" + "|".join(w for w, _n in _COUNT) + r")\s+more\b|\bmais\s+(dois|duas|tres|alguns|algumas)\b")
_THERE = r"(?:there|here|visible|showing(?: up)?|on (?:the |my )?(?:screen|stage)|appearing|loading|displayed|working)"
_MISSING = re.compile(
    rf"\bwhere(?:'s| is| are| did| s)?\b.{{0,40}}\b{_VISUAL}\b"
    rf"|\bi\s+(?:can'?t|cannot|can not|don'?t|do not|didn'?t|did not|couldn'?t)\s+(?:even\s+|really\s+)?(?:see|find)\s+(?:the|any|a|an|it|your|that|this|anything|nothing)\b"
    r"|\bi\s+(?:can\s+)?(?:only|just)\s+(?:can\s+)?see\b"
    r"|\bno\s+si(?:gn|ghn|ng)s?\s+(?:of|o|from)\b"
    rf"|\b(?:it|that|there|{_VISUAL})(?:'s|\s+is|\s+are|\s+was|\s+were)?\s*(?:not|n't|isn'?t|aren'?t|wasn'?t|weren'?t)\s+(?:anything\s+)?{_THERE}\b"
    rf"|\b(?:it|that|nothing|{_VISUAL})\s+(?:did\s?n'?t|did not|never|does\s?n'?t|has\s?n'?t|have\s?n'?t|not)\s+(?:yet\s+)?(?:appear\w*|show\w*|load\w*|come|came|open\w*|draw\w*|display\w*|happen\w*)\b"
    r"|\bnothing\s+(?:appear\w*|show\w*|happen\w*|load\w*|was drawn|on (?:the |my )?(?:screen|stage)|there|came up)\b"
    rf"|\byou\s+(?:did\s?n'?t|did not|never|forgot to)\s+(?:draw|show|make|create|open)\w*\b"
    r"|\b(?:stage|screen|panel)\s+(?:is|'s)\s+(?:empty|blank|black)\b"
    rf"|\b(?:cade|onde (?:esta|ta|ficou|foi))\b.{{0,40}}\b{_VISUAL}\b"
    rf"|\bnao\s+(?:estou\s+|to\s+|consigo\s+)?(?:vejo|vendo|ver|vi|encontr\w+|ach\w+)\s+(?:o|a|os|as|nenhum\w*|nada|esse|essa)\b"
    rf"|\b(?:nada|nao)\s+(?:apareceu|aparece|carregou|abriu|mostrou|surgiu|foi desenhad\w)\b|\bso\s+(?:vejo|estou vendo|aparece)\b|\bvoce\s+nao\s+(?:desenhou|mostrou|fez|abriu)\b"
    rf"|\btela\s+(?:esta\s+|ficou\s+)?(?:vazia|preta|em branco)\b")
# a model that thinks is none that is drawn: "where does the decision model fit in?" asks for no picture
_THINKS = re.compile(r"\b(?:decision|language|search|reasoning|small|big|large|ai|embedding) models?\b|\bmodelos? de (?:decisao|linguagem|busca)\b")
# "I can't see why", "I don't see the point": nothing is missing from the screen.
_FIGURATIVE = re.compile(r"\bsee\s+(?:the|any|a)\s+(?:point|reason|problem|difference|connection|relation\w*|logic|sense|issue|need)\b|\bsee\s+(?:why|how|what|that)\b"
                         r"|\bver?\s+(?:o|a|nenhum\w*)\s+(?:sentido|motivo|razao|problema|diferenca|relacao|logica)\b")


def clauses(text: str) -> list[str]:
    """The message in pieces, folded to plain lower case, without the pieces that only comment on something."""
    out = []
    for piece in _BREAK.split(labs.fold(text)):
        words = re.findall(r"[\w'-]+", piece)
        if words and not all(w in _COMMENT for w in words):
            out.append(piece.strip(" ,"))
    return out


_POLITE = re.compile(r"\b(?:please|pls|por favor|now|agora)\b")
_NOUN = re.compile(rf"\b{_VISUAL}\b|\b(?:the|a|an|one|last|o|a|os|as|um|uma|ultim[oa])\b")


def remark(text: str) -> bool:
    """Only praise or thanks for a visual ("nice diagram", "thanks, great simulation"): nothing is asked for."""
    t = labs.fold(text or "")
    words = re.findall(r"[\w'-]+", _NOUN.sub(" ", t))
    return bool(words) and not _POLITE.search(t) and "?" not in t and all(w in _COMMENT for w in words)


def counted(clause: str) -> int:
    """How many visuals a clause asks for ("three cool simulations", "two more"); 1 when it does not say."""
    m = _COUNTED.search(clause)
    word = next((g for g in m.groups() if g), "") if m else ""
    return min(MOST, dict(_COUNT).get(word, 1))


def _another(clause: str) -> bool:
    """Only the words after "another one" can name a subject of its own ("another chart of the GDP")."""
    m = _ANOTHER.search(clause) if len(clause.split()) <= 16 else None
    return m is not None and not labs.own_subject(_plain(clause[m.end():]))


def _plain(clause: str) -> str:
    return re.sub(r"\b(?:" + "|".join(w for w, _n in _COUNT) + r")\b", " ", clause)


def missing(text: str) -> bool:
    """Does the message say that a visual which should be on screen is not?"""
    t = _THINKS.sub(" ", " ".join(labs.fold(text).split()))
    if len(t) > 600 or _FIGURATIVE.search(t):
        return False
    return _MISSING.search(t) is not None


_ORDER = re.compile(r"^.*?(?:\byou\s+(?:did\s?n['\u2019]?t|did not|never|forgot to)\s+(?:\w+\s+)??(?:draw|show|make|create|open|plot)\w*\b|\bwhere(?:['\u2019]s| is| are)?\b|\bcad[e\u00ea]\b|\bonde (?:est[a\u00e1]|ficou|foi parar)\b|"
                    r"\bvoc[e\u00ea]\s+n[a\u00e3]o\s+(?:me\s+)?(?:desenhou|mostrou|fez|abriu)\b|\bi (?:can['\u2019]?t|cannot|don['\u2019]?t|didn['\u2019]?t) (?:see|find)\b)\s*(?:me\s+)?", re.I | re.S)
_AS_ASKED = re.compile(r"[\s,]*\b(?:(?:like|as|that|which)\s+)?(?:i\s+(?:had\s+)?(?:asked|told|wanted|said)|(?:como |que )?eu\s+(?:te\s+)?(?:pedi|falei|disse))\b.*$", re.I | re.S)
_OF_WHAT = re.compile(r"\b(?:of|about|sobre|d[eao]s?)\s+(?!(?:it|that|this|them|which|the (?:right|left|screen|stage|answer|reply))\b)\w|\w['\u2019]s\s+\w|\b(?:my|meus?|minhas?)\s+\w", re.I)


def names_its_own(text: str) -> str:
    """"You didn't draw the timeline of the Moon landing as I asked": what it names ("" when it only says that something is missing)."""
    order = _ORDER.search(text or "")
    left = _AS_ASKED.sub("", (text or "")[order.end():]).strip(" .,!?") if order else ""
    return left if left and len(left) <= 200 and _OF_WHAT.search(left) else ""


def read(text: str, after_visual: bool = False) -> Ask:
    """What the message asks about visuals. ``after_visual``: the last reply showed one, so "another one" on its own
    means one more of those; otherwise it needs a word that asks to see something ("draw me another one"), since it may
    just as well be another joke."""
    if len(text or "") > 600:                       # a pasted text or a log is not a request like these
        return Ask()
    left = clauses(text)
    if missing(text) and not any(labs.wants_any(_plain(c)) for c in left):
        return Ask("missing", " ".join(left) or labs.fold(text))
    for i in range(len(left) - 1, -1, -1):          # the request comes last: "that was cool. another one"
        clause, whole = left[i], " ".join(left[i:])   # (what follows it narrows it down: "now with gravity")
        if _another(clause) and (after_visual or _DRAWS.search(clause)):
            return Ask("another", whole, counted(clause))
        if labs.wants_any(_plain(clause)):
            return Ask("any", whole, counted(clause))
    return Ask()


# -- what a reply spoke of ----------------------------------------------------------------------------------------
_SPOKEN = re.compile(
    rf"\b(?:here(?:'s| is| are)|this is|i(?:'ve| have) (?:drawn|made|opened|put)|i(?:'ll| will)? (?:draw|show)\w*|you(?:'re| are) (?:seeing|looking at)|you can see|look at|watch"
    rf"|on (?:the |your )?(?:screen|stage|right|left)|beside (?:this|the)|next to (?:this|the))\b.{{0,90}}\b{_VISUAL}\b"
    rf"|\b(?:the|this|that|your)\s+(?:\w+\s+){{0,4}}?{_VISUAL}\s+(?:shows?|is showing|runs?|displays?|on (?:the |your )?(?:screen|stage|right)|beside|starts?|will)\b"
    r"|\b(?:drag|move|click|try|change|turn|adjust)\s+(?:the\s+)?(?:\w+\s+){0,3}(?:slider|control|button|knob|mouse|viscosity|speed|gravity)\b"
    rf"|\b(?:aqui esta|eis|este e|esta e|voce (?:esta vendo|pode ver)|veja|observe|na tela|ao lado)\b.{{0,90}}\b{_VISUAL}\b"
    rf"|\b[oae]st[ea]\s+(?:\w+\s+){{0,3}}?{_VISUAL}\s+(?:mostra|exibe|roda|na tela|ao lado)\b")


_VISUALS = re.compile(rf"\b{_VISUAL}\b|\b(?:stage|screen|palco|tela|draw\w*|desenh\w*)\b")
_LOOSE_WORDS = re.compile(r"\b(?:things?|toys?|figures?|images?|models?|modelos?|figuras?)\b")
_DRAWN = (r"(?:(?:diagram|simulation|animation|graph|chart|drawing|plot|visual|visuali[sz]ation|flowchart|mind map|timeline)s?"
          r"|(?:diagrama|simulacao|animacao|grafico|desenho|visual|fluxograma|mapa mental|linha do tempo)s?)")
_WHERE = (r"(?:on (?:the |your |my )?(?:screen|stage|right|left)|in the (?:panel|stage)|beside (?:this|the|our|you)|next to (?:this|the)|to (?:the|your) (?:right|left)"
          r"|na tela|no palco|ao lado|a direita|a esquerda)")
_PLACED = re.compile(rf"\b{_DRAWN}\b[^.!?\n]{{0,80}}\b{_WHERE}\b|\b{_WHERE}\b[^.!?\n]{{0,60}}\b{_DRAWN}\b"
                     r"|\b(?:drag|move|slide|arraste|mova)\s+(?:the\s+|o\s+|a\s+)?(?:\w+\s+){0,3}(?:slider|control|knob|controle)\b")


def about_visuals(text: str) -> bool:
    """Does the message speak of a picture, a diagram, the stage?"""
    return _VISUALS.search(_LOOSE_WORDS.sub(" ", labs.fold(text or ""))) is not None


def placed(reply: str) -> str:
    """The words with which a reply puts a visual on the stage ("the simulation on your right"), or ""."""
    m = _PLACED.search(labs.fold(reply or ""))
    return m[0].strip() if m else ""


def speaks_of_a_visual(reply: str) -> bool:
    """Does a reply describe a picture as if it were on screen? Used when there is none: a small model did that after
    "cool, another one" and invented a fluid simulation. What it described is then really drawn."""
    return _SPOKEN.search(" ".join(labs.fold(reply or "").split())) is not None
