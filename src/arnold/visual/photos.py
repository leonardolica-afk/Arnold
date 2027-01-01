"""What a message about photographs asks for, read from the words and from the conversation. No model, no network.

"Show me a picture of him" is about somebody the conversation named; "there is no photo of his" is a complaint and no order. Both were
once taken as a subject to look up, and the first articles Wikipedia has for the word "his" were shown. So a subject is a name or a
thing, a pronoun is looked up in the conversation, and when nobody can tell whom it means Arnold asks.

``read`` gives a ``Wish``; ``words_for`` writes what Arnold says about a look, from what was really found and nothing else.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Optional

from ..core.spelling import one_off

_PIC = r"(?:pictures?|photos?|photographs?|images?|pics?|portraits?|illustrations?|fotos?|fotografias?|imagem|imagens|figuras?|retratos?)"
_PICS = re.compile(rf"\b{_PIC}\b", re.I)
_SHOW = (r"(?:show(?:ing)?|find(?:ing)?|getting|giving|get|give|display|bring(?: up)?|pull up|put up|(?:have|take) a look at|look at|fetch|look up|search for|(?:can|could|may) (?:i|we) (?:see|have)|let (?:me|us) see"
         r"|(?:want|need|(?:i'?d|would) (?:like|love))(?: to (?:see|have))?|send (?:me|us)|i asked(?: you)? for|pedi|^manda|mostr[ea]r?|mostra|veja|busque|busca|procure|procura|traga|d[a\u00e1]|d[e\u00ea]|me manda|mande|ache|encontre|(?:quero|queria|gostaria de|posso|deixa eu|preciso de)(?: ver)?)")
_FILL = r"(?:[\s-]+(?:me|us|you|a|an|the|some|any|one|another|again|real|good|nice|new|old|uma?|umas|uns|a|as|o|outra|alguma|mim|pra|para)\b){0,5}"
# "... a picture of X"
_ORDER = re.compile(rf"\b{_SHOW}\b{_FILL}(?:\s+\w+)?\s+{_PIC}\s+(?:(?:of|from|showing|with|d[eoa]s?)\b|del[ea]s?\b)(?P<of>.*)$", re.I)
# "do you have a photo of X?" asks; "tem uma foto do lago no livro" tells
_HAVE = re.compile(rf"\b(?:do you have|have you(?: got)?|is there|are there|tem|t[e\u00ea]m|h[a\u00e1]|existe)\b{_FILL}(?:\s+\w+)?\s+{_PIC}\s+(?:(?:of|from|showing|d[eoa]s?)\b|del[ea]s?\b)(?P<of>.*)$", re.I)
_ASKED = re.compile(r"\b(?:asked(?: you)? for|pedi)\b", re.I)
# One slip in "photo" or "picture" right before "of", in "show" right before "me" or "a": read as the word it was meant to be. A word
# with a capital is a name ("a photo of Poto"), and one that is a word itself stays what it is.
_MEANT_PIC = re.compile(r"\b(?!(?:photon|photons|mage|mages|pictured|imager)\b)([a-z]{4,11})(?=\s+(?:of|from|d[eoa]s?)\b)")
_MEANT_SHOW = re.compile(r"\b(?:shwo|hsow|sohw|shoow|showw|shw|sho|dhow|shpw|shiw|swho)(?=\s+(?:me|us|an?|the|some)\b)", re.I)
_BARE = re.compile(rf"^(?:please\s+|now\s+|and\s+|ok(?:ay)?,?\s+|agora\s+|e\s+)?(?:an?\s+|the\s+|some\s+|uma?\s+)?{_PIC}\s+(?:(?:of|d[eoa]s?)\s+|(?=del[ea]s?\b))(?P<of>.+)$", re.I)
# "show me his picture", "show me Ada Lovelace's photo", "me mostra a foto dele"
_OWN = re.compile(rf"\b{_SHOW}\b(?:\s+(?:me|us))?\s+(?P<of>(?:his|her|their|its|(?:[^\W\d_][\w.-]*\s+){{0,4}}[^\W\d_][\w.-]*['\u2019]s?))\s+{_PIC}\b", re.I)
# "show me an axolotl picture"
_KIND = re.compile(rf"\b{_SHOW}\b(?:\s+(?:me|us))?\s+(?:an?|some|uma?)\s+(?P<of>(?:[^\W\d_][\w'-]*\s+){{1,3}}?){_PIC}\s*$", re.I)
_PLAIN = re.compile(r"\b(?:good|nice|new|old|big|small|better|different|clear|real|random|cool|beautiful|another|few|couple|more|other|boa|bonita|nova|outra)\b", re.I)
_LOOKS = re.compile(r"\bwhat(?: does|'?s| do| did) (?P<of>.{2,80}?) look like\b|\bshow (?:me|us) what (?P<of5>.{2,80}?) look(?:s|ed)? like\b|\bhow (?:does|do|did) (?P<of2>.{2,80}?) look(?: like)?\s*$"
                    r"|\bcomo [e\u00e9] (?P<of3>uma? .{2,80}?)\s*$|\bcomo (?:se parece|[e\u00e9] a (?:cara|apar[e\u00ea]ncia) d[eoa]) (?P<of4>.{2,80}?)\s*$", re.I)
_NOT_A_LOOK = re.compile(r"\b(?:day|week|month|year|future|plan|schedule|data|code|distribution|graph|curve|process|function|equation|output|result|life|"
                         r"dia|semana|futuro|plano|dados|c[o\u00f3]digo|distribui[c\u00e7][a\u00e3]o|fun[c\u00e7][a\u00e3]o|processo|vida)\b", re.I)

# -- what is wrong with the last one --
_NONE_HERE = re.compile(
    rf"\b(?:no|without(?: an?)?|nenhuma|sem)\s+(?:\w+\s+)?{_PIC}\b|\b(?:where|cad[e\u00ea]|onde)\b.{{0,30}}\b{_PIC}\b|\b{_PIC}\s+nenhuma\b"
    rf"|\b{_PIC}\b.{{0,30}}\b(?:missing|never came|(?:didn'?t|did not|doesn'?t|does not|n[a\u00e3]o)\s+(?:come|came|show|appear|load|work|aparece\w*|apareceu|veio|carreg\w+))\b"
    rf"|\b{_PIC}\s+(?:isn'?t|is not|aren'?t|are not|n[a\u00e3]o est[a\u00e1]\w*)\s+(?:there|here|showing|visible|aqui|a[i\u00ed]|aparecendo)\b"
    rf"|\b(?:can'?t|cannot|don'?t|do not|didn'?t|did not|not|n[a\u00e3]o)\s+(?:even\s+|really\s+|estou\s+)?(?:see|seeing|find|get|got|show|showing|showed|shown|give|gave|given|send|sent|vejo|vendo|veio|apareceu|achei|tem|mostrou|deu|mandou)\b"
    rf".{{0,20}}\b{_PIC}\b|\bnever\s+(?:showed|gave|sent|show|give|send)\b.{{0,20}}\b{_PIC}\b", re.I)
_OF_WHOM = re.compile(rf"\b{_PIC}\s+(?:of|d[eoa]s?)\s+(?P<of>.+)$", re.I)
_YOU_NOT = re.compile(r"\byou\s+(?:did(?:n'?t| not)|never|have(?:n'?t| not))\b|\bvoc[e\u00ea]\s+(?:n[a\u00e3]o|nunca)\b", re.I)
_WRONG = re.compile(
    rf"\bwrong\b.{{0,20}}\b(?:{_PIC}|one|person|guy|man|woman|thing)\b|\b{_PIC}\b.{{0,24}}\b(?:wrong|errad[ao]s?)\b"
    r"|\b(?:that|this|it|he|she|these|those)(?:'?s| is|'?re| are)?\s*(?:not|n'?t)\s+(?:him|her|it|them|the (?:right|same)|who|what i)\b"
    rf"|\b(?:not|n'?t) the right (?:{_PIC}|one)\b|\bn[a\u00e3]o [e\u00e9] a (?:foto|imagem) cert[ao]\b"
    r"|\bn[a\u00e3]o [e\u00e9] (?:el[ea]|ess[ea]|isso)\b|\b(?:pessoa|foto|imagem) errada\b", re.I)
# right after a picture: the same again, only not that one
_ANOTHER = re.compile(
    r"(?:(?:no|nope|nah|not (?:that|this)(?: one)?|n[a\u00e3]o(?: ess[ea])?|ok(?:ay)?|nice|good|great|thanks|legal|hmm*|and|now|e)[\s,.!]+)*(?:(?:can|could) (?:you|i) |please |(?:voc[e\u00ea] )?pode )?"
    r"(?:(?:show|give|find|get|bring)(?: me)?|try|see|let me see|i want(?: to see)?|me (?:mostra|mostre|d[a\u00e1])|mostra[r]?|mostre|quero(?: ver)?|procur[ae])?\s*"
    rf"(?:another|a different|one more|(?:uma )?outra|mais uma)(?:\s+(?:one|{_PIC}))?(?:\s+(?:of (?:it|him|her|them|that)|dele|dela|disso))?(?:[\s,]+(?:please|por favor|then|instead))?[\s.!?]*", re.I)
_WHY = re.compile(r"\b(?:why|how come|how (?:did|could|can|does|is) (?:that|this|it|you)|explain|expla\w*|what (?:happened|went wrong)"
                  r"|come to happen|por ?qu[e\u00ea]|como (?:isso|foi que)|expli\w+|o que (?:houve|aconteceu))\b", re.I)
_GAVE = re.compile(r"\b(?:you|voc[e\u00ea])\s+(?:gave|showed|show|give|pick|choose|chose|have shown|have given|picked|sent|put|displayed|mostrou|deu|mandou|colocou)\b", re.I)
_TOLD = re.compile(r"\b(?:you|voc[e\u00ea])\s+(?:just\s+)?(?:gave|showed|picked|sent|mostrou|deu|mandou)\b", re.I)
_THAT_ONE = re.compile(rf"\b(?:that|this|those|these|wrong|ess[ae]s?|est[ae]s?|aquel[ae]s?)\s+(?:\w+\s+)?{_PIC}\b", re.I)
_MEANT = re.compile(r"\b(?:i\s+(?:meant|mean|asked(?: you)? for)|(?:eu\s+)?(?:quis dizer|quero dizer|pedi))\s+(?!(?:to|that|how|what|why|when|if|que|como)\b)(?P<of>.{2,80})$", re.I)
# "you still struggle to show images", "the way you find pictures": about the showing, and no order to show
_ABOUT_SHOWING = re.compile(
    r"\b(?:struggl\w*|fail(?:s|ed|ing)?|(?:has|have|having|had) (?:a lot of |some |any |so many )?(?:trouble|problems?|difficult\w+|limit\w*)|difficult\w*|hard(?:er)?|unable|(?:not|n'?t) able|limit(?:s|ed|ations?)|bad at|good at|better at|worse at|abilit\w+|"
    r"(?:how|when|where|why|whether|if|that|way|ways|because) (?:(?:do|does|did|can|could) )?(?:you|it|he|arnold|the \w+(?: \w+)?)|(?:engine|system|arnold|it|you) (?:can(?:not|'?t)?|could|does|do|still|sometimes|never|always|should|will|would)|"
    r"dificuldade\w*|problemas?|n\u00e3o consegue|limita\w+|quando voc\u00ea|como voc\u00ea)\b", re.I)
_SOURCE = re.compile(r"^(?:the |a |o )?(?:web|internet|net|wikipedia|wikimedia|commons|openverse|google|bing|online|wikip\u00e9dia)\b", re.I)      # where pictures come from, never what is in them
_NEG = re.compile(r"\b(?:don'?t|do not|didn'?t|did not|never|not|no longer|stop|n[a\u00e3]o|nunca|pare)\b", re.I)

# -- the subject --
_POINTS = re.compile(
    r"^(?:(?:the|that|this|same|o|a|esse|essa|este|esta|aquele|aquela|d[ao]?|n[ao])\s+)*(?:him|his|her|hers|he|she|it|its|them|they|their|theirs|that|this|these|those|one|same"
    r"|el[ea]s?|del[ea]s?|isso|disso|isto|disto|esse|essa|desse|dessa|(?:guy|man|woman|person|writer|author|poet|artist|scientist|actor|actress|singer|place|"
    r"thing|animal|building|city|homem|mulher|pessoa|cara|lugar|coisa|escritora?|autora?|artista|cientista|cantora?))"
    r"(?:self)?(?:\s+(?:too|again|now|also|tamb[e\u00e9]m|de novo|agora))*$", re.I)
_CALLED = re.compile(r"^(?:.{0,40}?\b)?(?:called|named|by the name of|known as|chamad[oa]|de nome|conhecid[oa] como)\s+(?=\S)", re.I)
_TAIL = re.compile(
    r"(?:[\s,]+(?:please|pls|again|for me|to me|now|too|thanks?|thank you|if you can|if possible|i think|i guess|you know|correct me\b.*|right"
    r"|(?:from|on|in|using) (?:the )?(?:web|internet|wikipedia|wikimedia|google)|online|por favor|pra mim|para mim|de novo|agora|obrigad[oa]"
    r"|(?:da|na) (?:web|internet|wikip[e\u00e9]dia)|if i .*|se eu .*|(?:as|like|that|which) (?:i|you) .*|(?:como|que) (?:eu )?(?:pedi|falei|disse)\b.*))+$", re.I)
_AND_MORE = re.compile(
    r"[\s,]+(?:(?:and|then|but|also|e|ent[a\u00e3]o|mas)\s+)+(?:also\s+|then\s+|please\s+|me\s+|tamb[e\u00e9]m\s+)*(?=(?:tell|explain|say|describe|give|write|summari[sz]e|compare|list|"
    r"what|who|when|where|why|how|diga|conte|fale|explique|descreva|escreva|o que|quem|quando|onde|por ?que|como)\b)", re.I)
# "... with a summary of what she did": words asked for beside the picture, and no part of a name
_AND_WORDS = re.compile(
    r"[\s,]+(?:with|and|plus|along with|together with|com|e|mais)\s+(?=(?:(?:an?|the|some|um|uma|o|a)\s+)?(?:(?:short|brief|quick|small|little|simple|full|breve|pequen[oa]|curt[oa])\s+)?"
    r"(?:summ?ary|resume of|explanation|description|biography|bio|overview|few words|text about|resumo|explica[c\u00e7][a\u00e3]o|descri[c\u00e7][a\u00e3]o|biografia)\b(?:\s+(?:of|about|on|for|to|d[eoa]s?|sobre)\b|\s*[.?!]*$))", re.I)
_SOMEBODY = re.compile(r"^(?:the|an?|o|a|um|uma|whoever|quem)\b.{0,60}?\b(?:who|that|whoever|whose|que|quem)\b", re.I)
_NOTES = re.compile(r"[\s,]*\b(?:(?:in|from|out of) (?:my|the|our) (?:notes?|knowledge base|vault)|(?:n|d)[ao]s? (?:minhas?|nossas?|meu) (?:notas?|base de conhecimento|cofre))\b", re.I)
_FRONT = re.compile(r"^(?:the|an?|some|os?|as?|uma?|uns|umas)\s+(?=\S)", re.I)

_PRIVATE = re.compile(r"^(?:my|our|your|me|myself|us|ourselves|you|yourself|arnold|meus?|minhas?|nossos?|nossas?|seus?|suas?|mim|eu|voc[e\u00ea]|n[o\u00f3]s|dad|daddy|mom|mum|mommy|papai|mam[a\u00e3]e)\b", re.I)

# -- a name in a question of before: "who was X?", "tell me about X" --
_ABOUT = re.compile(
    r"\b(?:who|what|quem|o que)(?:'s|\s+(?:is|was|are|were|[e\u00e9]|foi|era|s[a\u00e3]o|foram))\s+(?P<a>[^?!.\n]{2,80})|\b(?:tell me (?:more )?about|talk about|what do you know about|"
    r"(?:me )?(?:fale|conte|fala)(?: mais)? sobre|explain|explique|heard of|do you know)\s+(?P<b>[^?!.\n]{2,80})", re.I)

_LITTLE = {"da", "de", "do", "dos", "das", "di", "van", "von", "der", "den", "del", "la", "le", "bin", "ibn", "al", "of", "the", "and", "e"}
_SHORT = {"st", "mt", "dr", "mr", "mrs", "ms", "jr", "sr", "prof", "vs", "no", "sta", "sto", "d", "fr", "ft", "sra", "gen", "lt", "col", "sgt"}
_IDLE = re.compile(r"\b(?:hi|hello|hey|ok(?:ay)?|so|well|wow|please|thanks?|thank you|arnold|yes|no|oh|ah|now|and|then|correct me\b.*|(?:tell me|let me know) if (?:i|that|it)\b.*|is (?:that|it) (?:right|correct|spelled right)|sorry|if i .*|i (?:think|guess|hope)\b.*"
                   r"|oi|ol[a\u00e1]|por favor|obrigad[oa]|sim|agora|e|ent[a\u00e3]o|me corrija\b.*|desculpe)\b", re.I)


# -- the next one: "now X", "yes, X", "what about X?" right after a look --
_LEAD = re.compile(r"^(?:(?:ok(?:ay)?|great|nice|cool|perfect|thanks|thank you|yes|yeah|yep|no|sorry|oh|now|and|then|next|also|what about|how about"
                   r"|sim|n[a\u00e3]o|isso|legal|[o\u00f3]timo|obrigad[oa]|agora|depois|que tal|e)(?:[\s,.!]+|$))+", re.I)
_TALK = re.compile(
    r"\b(?:is|are|was|were|be|am|do|does|did|don'?t|can|could|would|will|should|have|has|had|let'?s?|tell|explain|show|open|close|stop|go|play|make|give|write|read|search|look|find|draw|"
    r"i|you|we|me|my|your|what|who|whom|why|how|when|where|which|if|thanks?|good|great|nice|cool|perfect|more|enough|something|anything|nothing|everything|"
    r"today|tomorrow|yesterday|yes|no|ok|okay|please|arnold|then|that'?s|it'?s|"
    r"[e\u00e9]|foi|era|s[a\u00e3]o|pode|quero|vamos|me|eu|voc[e\u00ea]|meu|minha|qual|quem|quando|onde|por ?que|mais|hoje|amanh[a\u00e3]|obrigad[oa]|legal|abra|fa[c\u00e7]a|conte|diga)\b", re.I)
_YES = re.compile(r"^(?:yes|yeah|yep|sure|correct|exactly|right|sim|isso|exato|claro|that one|that'?s (?:it|him|her|the one)|esse|essa)(?:[\s,.!]+(?:please|por favor|mesmo|exactly))*[\s.!]*$", re.I)


@dataclass(frozen=True)
class Wish:
    """``kind``: "look" (find ``subject``), "person" (the answer has to name whom first), "whom" (nobody can tell whom a pronoun means),
    "why" (what happened with the last pictures)."""
    kind: str
    subject: str = ""
    again: bool = False            # the last look brought nothing, or the wrong one
    wrong: bool = False
    another: bool = False          # one was shown: the same again in another picture
    pointed: bool = False          # the words were "him", "it": the conversation said whom
    rest: str = ""                 # what else the message asks for: a model answers that
    notes: bool = False            # "... in my notes": never from the web
    guess: bool = False            # "now calm": a name perhaps; taken for one only when the look finds a name of that kind (``takes``)
    thing: bool = False            # "show me X", with no word of a picture: one only if X is somebody or something that can be seen (``takes``)
    looks: bool = False            # "what does X look like?": a question, and a picture is the best answer to it


def sentences(text: str) -> list[str]:
    """The sentences of a message; the stops of "J. R. R. Tolkien" and "St. Paul's" end none."""
    out, at = [], 0
    text = " ".join(re.sub(r"[\r\n]+", " \n ", str(text or "")).split(" "))
    for m in re.finditer(r"[.?!;\n]+", text):
        before = re.search(r"([^\W\d_]+)$", text[at:m.start()])
        word = before[1] if before else ""
        if m[0] == "." and (len(word) == 1 or word.lower() in _SHORT or text[m.end():m.end() + 1].strip()):
            continue
        out.append(text[at:m.end()])
        at = m.end()
    out.append(text[at:])
    return [" ".join(s.split()) for s in out if re.search(r"\w", s)]


def points(subject: str) -> bool:
    """A word that only points ("him", "that guy", "dele"): no name to look up."""
    return bool(_POINTS.match(subject.strip(" .?!,\"'\u201c\u201d")))


def of_somebody(subject: str) -> bool:
    """"His wife", "their house": the answer has to say who that is before anything can be looked up."""
    return bool(re.match(r"(?:his|her|their|its)\s+\w|(?:an?|the|o|a|uma?)?\s*\w+\s+del[ea]s?$", subject.strip(), re.I))


def clean(subject: str) -> tuple[str, str]:
    """(the subject without the words around it, what the sentence asks for besides)."""
    s = " ".join(str(subject or "").split())
    rest = ""
    more = min(filter(None, (_AND_MORE.search(s), _AND_WORDS.search(s))), key=lambda m: m.start(), default=None)
    if more:
        s, rest = s[:more.start()], s[more.end():]
    s = s.strip(" .?!,;:\"'\u201c\u201d()")
    s = _TAIL.sub("", s).strip(" .?!,;:\"'\u201c\u201d()")
    s = _CALLED.sub("", s) if len(_CALLED.sub("", s)) > 1 else s
    return s.strip(" \"'\u201c\u201d")[:120], rest


def _order(sentence: str) -> Optional[tuple[str, bool]]:
    """(the words after "a picture of", is it "what does it look like?") of a sentence that asks for a picture; None for any other."""
    s = sentence.strip(" .?!;")
    m = _LOOKS.search(s)
    if m:
        of = next(g for g in m.groups() if g)
        return None if _NOT_A_LOOK.search(of) else (of, True)
    m = _ORDER.search(s) or (_HAVE.search(s) if sentence.rstrip().endswith("?") else None)
    if m and re.match(r"(?:how|why|what|when|como|por ?que|o que)\b", m["of"].strip(), re.I):
        return None                                      # "a picture of how it works" is a drawing
    if m and (_SOURCE.match(m["of"].strip()) or _ABOUT_SHOWING.search(s[:m.start()])):
        return None
    if m:
        if _NEG.search(s[:m.start("of")]) or _TOLD.search(s[:m.start("of")]):
            return None
        own = re.search(r"\bdel[ea]s?$", s[:m.start("of")], re.I)
        return (own[0] if own else m["of"], False)
    m = _OWN.search(s)
    if m and not _NEG.search(s[:m.start("of")]):
        return re.sub(r"['\u2019]s?$", "", m["of"]), False
    m = _KIND.search(s)
    if m and not _NEG.search(s[:m.start("of")]) and not _PLAIN.search(m["of"]):
        return m["of"], False
    m = _BARE.match(s)
    if m and re.search(r"\b(?:is|are|was|were|has|have|had|looks?|shows?|makes?|\u00e9|est[a\u00e1]|foi|era|tem|mostra|ficou)\b", _AND_WORDS.split(m["of"])[0], re.I):
        return None                                      # "the picture of the lake is lovely" tells something
    return (m["of"], False) if m else None


def record_of(message: Optional[dict]) -> Optional[dict]:
    """What a reply looked up and showed: kept with it (``picture``), or read off the picture itself for a reply from before 0.97."""
    if not isinstance(message, dict) or message.get("role") != "assistant":
        return None
    kept = message.get("picture")
    if isinstance(kept, dict) and kept.get("subject"):
        return kept
    spec = (message.get("visual") or {}).get("spec") if isinstance(message.get("visual"), dict) else None
    if isinstance(spec, dict) and spec.get("kind") == "image" and str(spec.get("source", "")).startswith("Wikimedia"):
        titles = [str(i.get("caption", "")).split(": ")[0] for i in spec.get("images", []) if isinstance(i, dict)]
        return {"subject": str(spec.get("title", "")), "state": "shown", "titles": titles}
    return None


def _same_one(record: dict) -> str:
    """Whom or what a look was of: the article it came to. The title of a picture from another place is no name."""
    return record["subject"] if record.get("source") or record.get("state") != "shown" else (record.get("titles") or [record["subject"]])[0]


def titles_shown(messages: list) -> tuple:
    """Every picture of this conversation that came from a look."""
    return tuple(dict.fromkeys(t for m in messages for t in (record_of(m) or {}).get("titles") or []))


def last_look(messages: list, replies: int = 3) -> Optional[dict]:
    """The newest look among the last few replies."""
    said = [m for m in messages if m.get("role") == "assistant"][-replies:]
    return next((r for r in map(record_of, reversed(said)) if r), None)


def _name_in(reply: str) -> str:
    from .images import person_in

    return next((n for n in map(person_in, sentences(reply)[:4]) if n), "")


def _named_by(question: str) -> str:
    """The one a question was about, by name: "who was X?", "a picture of X"."""
    for s in sentences(question):
        got = _order(s)
        m = None if got else _ABOUT.search(s)
        subject = clean(got[0] if got else next(g for g in m.groups() if g) if m else "")[0]
        if subject and not points(subject) and len(subject.split()) <= 8:
            return subject
    return ""


def whom(messages: list, back: int = 4) -> str:
    """Whom "him" or "it" means: the newest name of the last exchanges, "" when there is none. A look that found its article gives
    the article's name; a question gives the name it asked about, as the reply spelled it."""
    from .images import respell

    replies = {}                                         # question -> its reply, the newest exchange first
    order, question = [], None
    for m in messages:
        if m.get("role") == "user":
            question = m
            order.append(m)
        elif m.get("role") == "assistant" and question is not None:
            replies[id(question)] = m
    for q in reversed(order[-back:]):
        reply = replies.get(id(q)) or {}
        said, record = str(reply.get("content") or ""), record_of(reply)
        if record and not points(record["subject"]):
            return _same_one(record)
        asked = _named_by(str(q.get("content") or ""))
        if asked and not (_FRONT.match(asked) and asked[asked.find(" ") + 1:][:1].islower() and _name_in(said)):
            return respell(asked, said) or asked
        name = _name_in(said)
        if name and not (record and points(record["subject"])):
            return name
    return ""


def _spelled(text: str) -> str:
    """The message with a slip in the words that ask for a picture put right ("shwo me a pciture of")."""
    def word(m) -> str:
        return m[0] if _PICS.fullmatch(m[0]) else next((w for w in ("photo", "picture", "image", "photograph", "portrait") if one_off(m[0], w)), m[0])
    return _MEANT_PIC.sub(word, _MEANT_SHOW.sub("show", text))


def read(text: str, messages: Optional[list] = None) -> Optional[Wish]:
    """What the message wants of a photograph; None when it wants none."""
    text = _spelled(text or "")
    plain = _NOTES.sub("", text)
    wish = _read(plain, messages)
    return replace(wish, notes=True) if wish is not None and plain != text else wish


def _read(text: str, messages: Optional[list] = None) -> Optional[Wish]:
    messages = messages or []
    said, last = sentences(text), last_look(messages)
    just = last if last_look(messages, 1) is not None else None        # the reply before this message was the look
    spoken = " ".join(said)
    about = bool(_PICS.search(spoken))
    if last is not None and _WHY.search(spoken) and not any(_order(s) for s in said):
        if about and (_GAVE.search(spoken) or _THAT_ONE.search(spoken) or _NONE_HERE.search(spoken) or _WRONG.search(spoken)) or just and _GAVE.search(spoken):
            return Wish("why", last["subject"])
    for i, s in enumerate(said):
        meant = _MEANT.search(s.strip(" .?!")) if just is not None else None
        got = _order(s)
        if meant is not None and (got is None or _ASKED.search(s)) and not points(meant["of"]):
            subject = clean(re.sub(rf"^(?:(?:an?|the|uma?|a)\s+)?{_PIC}\s+(?:of|d[eoa]s?)\s+", "", meant["of"], flags=re.I))[0]
            return Wish("look", subject, again=True, wrong=True) if subject else None
        if got is None:
            continue
        subject, more = clean(got[0])
        others = [x for j, x in enumerate(said) if j != i and len(re.findall(r"\w+", _IDLE.sub(" ", x))) >= 2]
        rest = " ".join([*others, more]).strip()
        if _SOMEBODY.match(subject) or of_somebody(subject):
            return Wish("person", subject, rest=rest)
        if not subject or points(subject):
            name = whom(messages)
            return Wish("look", name, pointed=True, rest=rest, looks=got[1]) if name else None if got[1] else Wish("whom", rest=rest)
        return Wish("look", subject, rest=rest, looks=got[1])
    if just is not None and just.get("state") == "shown" and _ANOTHER.fullmatch(spoken.strip()):
        return Wish("look", _same_one(just), another=True)
    after = _next(said, just) if just is not None else None
    if after is not None:
        return after
    named = _OF_WHOM.search(said[-1].strip(" .?!")) if said and _NONE_HERE.search(spoken) else None
    if named is not None and (last is not None or _asked_before(messages) or _YOU_NOT.search(spoken)):
        subject = clean(named["of"])[0]                       # "you did not show me a photo of X": of X, whoever came last
        if subject and not (points(subject) or of_somebody(subject) or private(subject)):
            before = [last["subject"], *(last.get("titles") or [])] if last is not None else []
            return Wish("look", subject, again=subject.casefold() in [b.casefold() for b in before])
    wrong = (just is not None or last is not None and about) and bool(_WRONG.search(spoken))
    if wrong or (about and _NONE_HERE.search(spoken) and (last is not None or _asked_before(messages))):
        subject = last["subject"] if last is not None else ""
        if not subject or points(subject):
            subject = whom(messages)
        return Wish("look", subject, again=True, wrong=wrong) if subject else Wish("whom")
    return None


def _next(said: list[str], look: dict) -> Optional[Wish]:
    """What a few words right after a look mean: the next name, or the one that was offered."""
    if len(said) != 1:
        return None
    s, near = said[0].strip(" .?!"), look.get("near") or []
    if look.get("state") != "shown" and near and _YES.match(s):
        return Wish("look", near[0])
    name = clean(_LEAD.sub("", s))[0]
    led, words = name != s and bool(_LEAD.match(s)), re.findall(r"[^\W_][\w.'\u2019-]*", name)
    if led and re.match(r"(?:an?|the|o|a|os|as)\s+[A-Z\u00c0-\u00dd]", name):
        name, words = name.split(" ", 1)[1], words[1:]
    if not words or len(words) > 5 or _TALK.search(name) or points(name) or private(name):
        return None
    if of_somebody(name):
        return Wish("person", name)
    capital = all(w[0].isupper() or w.lower() in _LITTLE for w in words) and words[0][0].isupper()
    if not led and not (capital and (len(words) > 1 or look.get("state") != "shown")):
        return None                                          # a bare word after a picture is a remark
    return Wish("look", name, guess=not (led and capital))


# "can you show me Ada Lovelace?": nobody said "picture"
_SHOW_IT = re.compile(r"^(?:(?:ok(?:ay)?|hey|hi|please|now|and|so|arnold|agora|e|por favor)[\s,]+)*(?:(?:can|could|would|will|may) (?:you|i|we)(?: please)? |(?:voc\u00ea )?pode(?:ria)? |(?:i(?:'d| would) (?:like|love)|i want) to |quero |queria )?(?:please )?"
                      r"(?:show(?: me| us)?|see|let (?:me|us) see|have a look at|me mostr[ae]r?|mostr[ae]r?(?: me)?|ver|me deixa ver|deixa eu ver)\s+(?P<of>.{2,90})$", re.I)
_NO_THING = re.compile(r"\b(?:how|why|what|when|where|who|which|if|whether|that|this|these|those|more|another|again|something|anything|everything|example|examples|code|notes?|steps?|difference|list|table|chart|graph|diagram|map|plot|timeline|simulation|lab|model|3d|animation|"
                       r"result|results|settings?|page|memor\w+|updates?|versions?|way|stage|screen|visual\w*|como|por ?que|qual|onde|quando|quem|algo|mais|outr[oa]|exemplos?|notas?|diferen\u00e7a|lista|tabela|gr\u00e1fico|mapa|isso|isto)\b", re.I)
_SOMEONE = re.compile(r"^(?:him|her|them|ele|ela|eles|elas)$", re.I)


def thing(text: str, messages: Optional[list] = None) -> Optional[Wish]:
    """"Show me X" where X may be somebody or something that has a photograph. Only the look itself can tell."""
    said = sentences(text)
    m = _SHOW_IT.search(said[0].strip(" .?!")) if said and not _PICS.search(text) else None
    if m is None or _NEG.search(said[0]):
        return None
    subject, more = clean(m["of"])
    rest = " ".join([*(x for x in said[1:] if len(re.findall(r"\w+", _IDLE.sub(" ", x))) >= 2), more]).strip()
    if _SOMEONE.match(subject):
        name = whom(messages or [])
        return Wish("look", name, pointed=True, rest=rest, thing=True) if name else None
    if not subject or len(subject.split()) > 6 or points(subject) or of_somebody(subject) or private(subject) or _NO_THING.search(subject) or _TALK.search(subject) or not re.search(r"[^\W\d_]{3}", subject):
        return None
    return Wish("look", subject, rest=rest, thing=True)


# what an article's short description says of somebody, or of something a camera can stand in front of
_TO_SEE = re.compile(
    r"\b(?:born |nascid[oa] )?\(?(?:c\. ?)?\d{3,4} ?[\u2013-] ?(?:c\. ?)?\d{2,4}\)|\bborn \d{4}|\b(?:city|town|capital|village|municipality|island|archipelago|mountain|peak|volcano|lake|river|waterfall|beach|bay|park|reef|canyon|desert|glacier|forest|building|tower|bridge|church|cathedral|basilica|mosque|"
    r"castle|palace|temple|abbey|fort|museum|stadium|monument|memorial|statue|sculpture|painting|landmark|skyscraper|lighthouse|pyramid|ruins|archaeological site|species|breed|genus|subspecies|mammal|bird|fish|reptile|amphibian|insect|plant|flower|fruit|dish|"
    r"actor|actress|singer|writer|author|poet|novelist|painter|artist|musician|composer|scientist|physicist|chemist|mathematician|politician|president|footballer|player|athlete|director|philosopher|inventor|architect|photographer|king|queen|emperor|"
    r"cidade|capital|ilha|montanha|rio|lago|praia|torre|ponte|igreja|catedral|castelo|pal\u00e1cio|museu|est\u00e1dio|monumento|est\u00e1tua|pintura|esp\u00e9cie|ra\u00e7a|g\u00eanero|ator|atriz|cantora?|escritora?|poeta|pintora?|cientista|f\u00edsic[oa]|pol\u00edtic[oa]|futebolista|jogadora?)\b", re.I)


def takes(wish: Wish, found) -> bool:
    """Is what was found what a guess meant? Only somebody or something with a name of its own ("Akira Kurosawa", a person with their
    years), never the article on a common word ("Calm")."""
    if wish.thing:
        return found.state == "shown" and bool(_TO_SEE.search(found.about))
    if not wish.guess:
        return True
    title = re.sub(r"\s*\(.*?\)$", "", found.title)
    return found.state == "shown" and (any(w[0].isupper() for w in title.split()[1:]) or bool(re.search(r"\((?:born |nascid[oa] |c\. )?\d{3,4}", found.about)))


def _asked_before(messages: list) -> bool:
    asked = [m for m in messages if m.get("role") == "user"][-2:]
    return any(_order(s) for m in asked for s in sentences(str(m.get("content") or "")))


# -- what is said ------------------------------------------------------------------------------------------------
def _or(names: list[str], pt: bool) -> str:
    return (" ou " if pt else " or ").join(filter(None, [", ".join(names[:-1]), names[-1]])) if names else ""


def words_for(wish: Wish, found, pt: bool = False) -> str:
    """The reply to a look, made of what was found (``finder.Found``) and of nothing else."""
    title, near = found.title, _or(found.near[:3], pt)
    if found.state == "shown" and found.named:
        return _from_elsewhere(wish, found, pt) + ((f" Ou voc\u00ea quis dizer {near}?" if pt else f" Or did you mean {near}?") if near else "")
    if found.state == "shown" and found.guess:
        what = f"**{title}**" + (f" ({found.about})" if found.about else "")
        return (f"N\u00e3o tenho certeza de quem ou do que \u00e9 \u201c{wish.subject}\u201d. Meu palpite: {what}." if pt else f"I'm not sure what you mean by \u201c{wish.subject}\u201d. My guess: {what}.")
    if found.state == "shown":
        what = f"{title}: {found.about}" if found.about else title
        read_as = f"\u201c{wish.subject}\u201d" if found.respelled else ""
        if pt:
            out = (f"Li {read_as} como {title}. " if read_as else "") + f"Aqui est\u00e1 {what}."
            return out + (f" Se voc\u00ea queria outro: {near}." if near else "")
        out = (f"I read {read_as} as {title}. " if read_as else "") + f"Here is {what}."
        return out + (f" If you meant another one: {near}." if near else "")
    name = f"\u201c{wish.subject}\u201d"
    if found.state == "error":
        return (f"N\u00e3o consegui trazer uma foto de {name}: {found.error} Nada est\u00e1 sendo mostrado." if pt else
                f"I could not get a picture of {name}: {found.error} Nothing is shown.")
    if found.first == "more":
        return (f"N\u00e3o achei outra imagem de {name}" + (f" em {_or(found.asked, pt)}." if found.asked else ".") if pt else
                f"I found no other picture of {name}" + (f" on {_or(found.asked, pt)}." if found.asked else "."))
    if found.state == "bare":
        return (f"A Wikip\u00e9dia tem um artigo sobre {title}, mas sem uma imagem livre que eu possa mostrar." if pt else
                f"Wikipedia has an article on {title}, but no free picture in it that I could show.") + _nor_there(found, pt)
    if pt:
        return f"N\u00e3o achei na Wikip\u00e9dia um artigo que corresponda a {name}, ent\u00e3o n\u00e3o mostro nada." + _nor_there(found, pt) + (
            f" Voc\u00ea quis dizer {near}?" if near else " Como se escreve o nome completo?")
    return f"I found no Wikipedia article that fits {name}, so I show nothing rather than a guess." + _nor_there(found, pt) + (
        f" Did you mean {near}?" if near else " What is the full name?")


def _from_elsewhere(wish: Wish, found, pt: bool) -> str:
    """A picture that only its title speaks for: why it is not Wikipedia's, whose it is, and how sure that makes it."""
    name, lacks = found.title or wish.subject, _or([f"\u201c{w}\u201d" for w in found.lacks], pt) if found.lacks else ""
    if pt:
        why = {"bare": f"A Wikip\u00e9dia tem um artigo sobre {name}, mas sem imagem livre.", "error": "A Wikip\u00e9dia n\u00e3o respondeu agora."}.get(
            found.first, f"A Wikip\u00e9dia n\u00e3o tem um artigo chamado \u201c{name}\u201d.")
        if found.first == "more":
            return f"Aqui est\u00e1 outra, de {found.source}, com o t\u00edtulo \u201c{found.named}\u201d. Escolhi pelo t\u00edtulo e n\u00e3o vi o que h\u00e1 nela." + (f" Ele n\u00e3o fala de {lacks}." if lacks else "")
        return f"{why} Esta imagem \u00e9 de {found.source}, com o t\u00edtulo \u201c{found.named}\u201d. Escolhi pelo t\u00edtulo e n\u00e3o vi o que h\u00e1 nela" + (
            "." if found.first == "bare" else ", ent\u00e3o \u00e9 um palpite" + (f"; ele n\u00e3o fala de {lacks}." if lacks else "."))
    why = {"bare": f"Wikipedia has an article on {name}, but no free picture.", "error": "Wikipedia did not answer just now."}.get(
        found.first, f"Wikipedia has no article called \u201c{name}\u201d.")
    if found.first == "more":
        return f"Here is another one, from {found.source}, with the title \u201c{found.named}\u201d. I chose it by that title and have not seen what is in it." + (f" It says nothing of {lacks}." if lacks else "")
    return f"{why} This one is from {found.source}, with the title \u201c{found.named}\u201d. I chose it by that title and have not seen what is in it" + (
        "." if found.first == "bare" else ", so take it as a guess" + (f"; it says nothing of {lacks}." if lacks else "."))


def _nor_there(found, pt: bool) -> str:
    """The other places that had none either."""
    if not found.asked:
        return ""
    return f" Em {_or(found.asked, pt)} tamb\u00e9m n\u00e3o h\u00e1 uma com esse nome." if pt else f" There is none of that name on {_or(found.asked, pt)} either."


def picks(near: list[str], pt: bool = False, another: bool = False) -> dict:
    """The other names, to be clicked under the reply. ``another``: and another picture of the same."""
    items = [{"label": n, "say": f"Me mostra uma foto de {n}" if pt else f"Show me a picture of {n}"} for n in near[:3]]
    if another:
        items.append({"label": "Outra imagem", "say": "Me mostra outra imagem"} if pt else {"label": "Another picture", "say": "Show me another picture"})
    lead = ("Ou quis dizer:" if pt else "Or did you mean:") if near else "N\u00e3o \u00e9 essa?" if pt else "Not the one?"
    return {"lead": lead, "items": items}


def whom_words(pt: bool = False) -> str:
    return ("De quem ou do qu\u00ea? N\u00e3o sei a quem isso se refere; diga o nome e eu procuro a foto." if pt else
            "Of whom, or of what? I can't tell whom you mean from our conversation. Give me the name and I'll look for a picture.")


def why_words(record: dict, pt: bool = False) -> str:
    """What happened with the last pictures, from the record of that look."""
    subject, titles = record.get("subject", ""), [t for t in record.get("titles") or [] if t]
    names = ", ".join(f"\u201c{t}\u201d" for t in titles)
    place = record.get("source") or ""
    if record.get("state") == "shown" and titles and place:
        return (f"Procurei \u201c{subject}\u201d e mostrei uma imagem de {place} com o t\u00edtulo {names}. Escolho pelo t\u00edtulo e n\u00e3o vejo o que h\u00e1 na foto; se ela n\u00e3o for a certa, diga e eu procuro outra." if pt else
                f"I looked up \u201c{subject}\u201d and showed a picture from {place} with the title {names}. I choose by the title and do not see what is in the picture; "
                "if it is the wrong one, say so and I'll look for another.")
    if record.get("state") == "shown" and titles:
        return (f"Procurei \u201c{subject}\u201d na Wikip\u00e9dia e mostrei a imagem principal de: {names}. Escolho pelo nome do artigo, n\u00e3o vejo o que h\u00e1 na foto; "
                "se o nome procurado estava errado, a foto tamb\u00e9m. Diga o nome completo e eu procuro de novo." if pt else
                f"I looked up \u201c{subject}\u201d on Wikipedia and showed the lead picture of: {names}. I choose by the name of the article and do not see what is "
                "in the picture, so a wrong name gives a wrong picture. Tell me the full name and I'll look again.")
    reason = record.get("error") or ("nenhum artigo correspondia ao nome." if pt else "no article fitted the name.")
    return (f"Procurei \u201c{subject}\u201d na Wikip\u00e9dia e n\u00e3o mostrei nada: {reason}" if pt else
            f"I looked up \u201c{subject}\u201d on Wikipedia and showed nothing: {reason}")


def note_for(wish: Wish, found) -> str:
    """What a model is told before it answers the rest of the message: only what is there."""
    if found.state == "shown":
        about = f" ({found.about})" if found.about else ""
        if found.named:                                  # (its title was written by a stranger: the model does not get it)
            return (f"[Beside this reply Arnold is showing one photo it found for \u201c{wish.subject}\u201d on {found.source}, chosen by its title, so it may be the wrong one; say so in a few "
                    "words. The user sees it already; never say that you cannot show pictures, and do not describe what is in it: you have not seen it. Answer the rest of the message.]")
        if found.guess:
            about += f". It is a guess: the user wrote \u201c{wish.subject}\u201d, so begin by saying whom or what you took it for"
        return (f"[Beside this reply Arnold is showing one photo: the lead picture of the Wikipedia article \u201c{found.title}\u201d{about}. The user sees it already; "
                "never say that you cannot show pictures, and do not describe what is in it: you have not seen it. Answer the rest of the message.]")
    return (f"[Arnold looked for a picture of \u201c{wish.subject}\u201d and found none that fits, so no picture is shown. Say that in a few words, never that a "
            "picture is there or coming, and answer the rest of the message.]")


NO_WEB_NOTE = ("[Screen note: The user asked for a photograph. None was looked for: photographs come from the web, and Web search or \u201cWeb images\u201d (Settings) "
               "is off. Say so in one short sentence and answer the rest in words. Nothing is drawn in its place; do not describe a picture.]")
PERSON_NOTE = ("[When this reply is written, Arnold looks for a photo of the person it names. Start with the person's full name. Do not say that a picture "
               "is shown or coming, and do not say that you cannot show pictures.]")


def private(subject: str) -> bool:
    """"My mother", "you": nobody Wikipedia has a picture of, though it has films and songs of that name."""
    return bool(_PRIVATE.match(subject))


def private_words(subject: str, pt: bool = False) -> str:
    whose = f"\u201c{subject}\u201d"
    return (f"N\u00e3o tenho uma foto de {whose}: fotos de pessoas v\u00eam da Wikip\u00e9dia, de cole\u00e7\u00f5es livres e das suas notas, e nenhuma nota tem essa." if pt else
            f"I have no picture of {whose}: pictures of people come from Wikipedia, free collections and your notes, and no note has one.")


def no_note_words(subject: str, pt: bool = False) -> str:
    return f"Nenhuma nota sua tem uma imagem de \u201c{subject}\u201d." if pt else f"None of your notes has a picture of \u201c{subject}\u201d."


def described(subject: str) -> bool:
    """"the tower in Paris": words about a thing, not its name. An answer may know the name."""
    return bool(_FRONT.match(subject)) and len(subject.split()) > 2


def again_words(record: dict, pt: bool = False) -> str:
    title = (record.get("titles") or [record.get("subject", "")])[0]
    if record.get("source"):
        return (f"A imagem \u00e9 \u201c{title}\u201d, de {record['source']}. Coloquei no palco de novo." if pt else
                f"The picture is \u201c{title}\u201d, from {record['source']}. I've put it on the stage again.")
    return (f"A imagem \u00e9 a do artigo \u201c{title}\u201d da Wikip\u00e9dia. Coloquei no palco de novo." if pt else
            f"The picture is the one of the Wikipedia article \u201c{title}\u201d. I've put it on the stage again.")


def after_line(found, pt: bool = False) -> str:
    """Arnold's line under a reply whose picture was looked for after it."""
    if found.state == "shown" and found.named:
        return f"(A imagem ao lado, escolhida pelo t\u00edtulo: {found.named}, de {found.source}.)" if pt else f"(The picture beside this, chosen by its title: {found.named}, from {found.source}.)"
    if found.state == "shown":
        return f"(A imagem ao lado: {found.title}, da Wikip\u00e9dia.)" if pt else f"(The picture beside this: {found.title}, from Wikipedia.)"
    return (f"(N\u00e3o achei uma imagem de {found.subject} que eu possa mostrar.)" if pt else
            f"(I found no picture of {found.subject} that I could show.)")


def no_photo_line(pt: bool = False) -> str:
    return "(Nenhuma imagem est\u00e1 sendo mostrada com esta resposta.)" if pt else "(No picture is shown with this reply.)"


def about_looking(text: str, messages: list) -> str:
    """What the model is told when the talk is about finding pictures: what its last look really did, or nothing."""
    last = last_look(messages, 4)
    if last is None or not _PICS.search(text or ""):
        return ""
    titles = ", ".join(t for t in last.get("titles") or [] if t) or ", ".join(last.get("near") or [])
    came = ("showed the picture of" if last.get("state") == "shown" else "showed nothing" + ("; near it were" if titles else "")) + (f" {titles}" if titles else "")
    return (f"[Facts for an answer about finding pictures: Arnold's last look was for \u201c{last.get('subject', '')}\u201d and {came}. " + (f"Reason: {last['error']} " if last.get("error") else "")
            + "Nothing is looked for now. If the name it looked for is wrong, say so plainly; do not invent other causes.]")


# "the pictures are right there beside this": said of nothing
_CLAIMS = re.compile(
    rf"\b(?:here(?:'s| is| are)|(?:is|are|'s|'re) (?:right )?(?:here|there|beside|next to|on (?:the|your) (?:screen|right|left|stage))|i(?:'m| am) showing|you can see|beside this|"
    rf"(?:is|are) (?:his|hers|him|her|theirs|of)|being drawn|aqui est[a\u00e1]|ao lado|na tela|estou mostrando)\b", re.I)


def claims_photo(reply: str) -> bool:
    """Does the reply say that a photograph is there?"""
    return any(_PICS.search(s) and _CLAIMS.search(s) and not _NEG.search(s) and not re.search(r"\bno\b", s, re.I) for s in sentences(reply))


__all__ = ["PERSON_NOTE", "Wish", "after_line", "again_words", "claims_photo", "described", "last_look", "no_note_words", "no_photo_line", "note_for", "of_somebody", "points", "private",
           "private_words", "read", "record_of",
           "about_looking", "picks", "sentences", "takes", "thing", "whom", "whom_words", "why_words", "words_for"]
