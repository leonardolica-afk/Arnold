"""Whose subject is a message about: the owner's own, somebody else's, or nobody's in particular (pure, no model).

A "me" is not always about the owner. "You forgot to show me the photo of Tarkovsky I asked for" holds two words for its
writer, and both only speak about the talk itself. Taken as "this is about the owner", such words brought the notes on the
owner's own studies to a drawing of a film director. So what people say *to* Arnold is taken out first; what is left decides.
"""
from __future__ import annotations

import re

from ..core import learn

OWNER, OTHER, NOBODY = "owner", "other", ""

_SEEN = (r"(?:timelines?|charts?|graphs?|diagrams?|maps?|mind maps?|photos?|photographs?|pictures?|images?|drawings?|visuals?|tables?|plots?|simulations?|animations?|lessons?|explanations?|"
         r"summary|summaries|lists?|videos?|portraits?|linhas? do tempo|gr[a\u00e1]ficos?|diagramas?|mapas?(?: mentais| mental)?|fotos?|imagens?|imagem|desenhos?|tabelas?|simula[c\u00e7][a\u00e3]o|anima[c\u00e7][a\u00e3]o|resumos?|retratos?)")
_END = r"(?=\s*(?:$|[.,;:!?]|\b(?:of|about|for|with|on|showing|that|from|as|comparing|de|d[oae]s?|sobre|com|para|que|mostrando)\b))"
_VERB = r"(?:show|give|tell|draw|make|send|get|find|bring|explain|read|write|help|remind|teach|plot|sketch)"
_DID = r"(?:show(?:ed|n|ing)?|g[ai]ve[n]?|told|tell|dr[ae]wn?|ma[dk]e|sen[dt]|g[eo]t|f[io]u?nd|br(?:ing|ought)|explain(?:ed)?|read|wr[io]te|help(?:ed)?|remind(?:ed)?|plot(?:ted)?)"
# what is said to Arnold about the talk: no word of it tells whom the subject belongs to
_TALK = [re.compile(p, re.I) for p in (
    rf"\b{_VERB} (?:it |that |this |them )?(?:to )?me\b", rf"\b(?:show|explain|describe|send|read)\b(?: [\w'-]+){{1,4}} to me\b",
    r"\b(?:let|excuse) me\b|\bcan i\b|\bmay i\b|\bcould i (?:see|have|get)\b",
    rf"\byou\b(?: [\w'\u2019]+){{0,3}} {_DID} (?:it |that |this )?(?:to )?me\b",
    r"\b(?:(?:just )?(?:like|as|what|that|which|when|since) )?i(?:'ve| have| had)?(?: just| already| never| also| even)? (?:asked|meant|mean|requested|mentioned|prompted|typed|said|told you|(?:wrote|repeated) (?:to you|above|before))\b"
    r"(?: (?:you|to you|for|about|before|again|earlier))*(?: to\b)?",
    r"\bdid(?:n'?t| not)? i (?:not )?(?:just |already )?(?:ask|tell) (?:you|about|for)\b",
    r"\bi(?:'d| would)(?: really)? like (?:to (?:see|know|have|hear|understand|look at|get)|you)\b",
    r"\bi (?:just |really |only )?(?:want(?:ed)?|need(?:ed)?) (?:to (?:see|know|hear|understand|look at)|you)\b",
    rf"\bi(?:'d| would)? (?:just |really |only )?(?:want(?:ed)?|need(?:ed)?|like) (?:(?:a|an|the|some|another|one|that|this|new) )*(?:[\w-]+ )?{_SEEN}{_END}",
    r"\bi(?:'m| am| was)(?: just| only| very| really)? (?:curious|wondering|talking|referring|asking|interested to know)(?: (?:about|of|to|if|for|how|why|what))?\b|\bi wonder\b",
    r"\bi (?:think|guess|believe|suppose|bet|hope) (?:that )?(?=you\b|it\b|there\b|the\b|this\b|that\b)|\bi find (?:it|this|that)(?= (?:so |very |really )?(?:interesting|fascinating|curious|cool|beautiful|funny|odd|strange)\b|\s*(?:$|[.,;!?]))",
    r"\bi (?:still |only |just |really )?(?:see|can'?t see|cannot see|can not see|don'?t see|do not see|didn'?t see|can'?t find)\b",
    r"\bmy (?:last |first |previous |earlier |original )?(?:question|request|message|prompt)s?\b",
    # the same in Portuguese
    r"\b(?:para |pra |a )?me (?:diga|diz|dizer|disse|fale|fala|falar|falou|conte|conta|contar|contou|explique|explica|explicar|explicou|mostre|mostra|mostrar|mostrou|mostrado|ajude|ajuda|ajudar|"
    r"d[e\u00ea]|d[a\u00e1]|dar|deu|mande|manda|mandar|mandou|envie|envia|enviar|enviou|fa[c\u00e7]a|faz|fazer|fez|desenhe|desenha|desenhar|desenhou)\b",
    r"\b(?:diga|fale|conte|explique|mostre|ajude|fa[c\u00e7]a|desenhe|mande)-me\b",
    r"\b(?:(?:como|conforme|que|o que) )?(?:eu )?(?:j[a\u00e1] )?(?:te |lhe )?(?:pedi|falei|disse|perguntei|solicitei|mencionei|quis dizer)\b(?: (?:para|pra|a|por) (?:voc[e\u00ea]|vc|isso))?",
    r"\b(?:eu )?(?:s[o\u00f3] )?(?:quero|queria|gostaria de|preciso(?: de)?|posso) (?:ver|saber|entender|conhecer|ouvir)\b",
    rf"\b(?:eu )?(?:quero|queria|gostaria de|preciso(?: de)?) (?:(?:um|uma|o|a|outr[oa]|nov[oa]) )*{_SEEN}{_END}",
    r"\b(?:eu )?(?:estou|t[o\u00f4]|estava) (?:curios[oa]|falando|perguntando|me referindo)(?: (?:sobre|a|d[eoa]))?\b|\beu acho (?:que )?(?=voc[e\u00ea]\b|vc\b|[oa]s?\b|isso\b)|\beu (?:n[a\u00e3]o )?(?:vejo|vi|estou vendo)\b")]
_FOR_ME = re.compile(r"(\b(?:draw|make|create|plot|sketch|build|find|search|look up|write|summari[sz]e|desenhe|desenha|fa[c\u00e7]a|faz|crie|cria|monte|procure|busque)\b.{0,90}?) (?:for me|(?:para|pra) mim)\b", re.I)
_MINE = re.compile(r"\b(?:my|mine|myself|about me|meus?|minhas?|mim)\b", re.I)
_MY_WHAT = re.compile(r"\b(?:my|meus?|minhas?) ([\w-]+(?: [\w-]+)?)|\b(mine|myself|about me|mim)\b", re.I)
_FIRST = re.compile(r"\b(?:i|i'm|i've|i'd|i'll|me|eu|comigo|sou|tenho|estou|devo|quero|preciso|posso)\b", re.I)
# what a person has: "Picasso's education", "the career of Marie Curie", "a carreira do Pel\u00e9"
_HAD = learn._stems("""career job jobs work works role salary skill skills ability goal goals plan plans project projects tool portfolio photography photo photos picture portrait interest hobby value values motivation
    history timeline education study studies course school degree college training strength strengths style family life biography film films book books childhood
    carreira trabalho emprego sal\u00e1rio habilidade habilidades compet\u00eancia objetivo objetivos plano projeto projetos fotografia foto fotos retrato interesse hist\u00f3ria educa\u00e7\u00e3o estudo estudos curso escola forma\u00e7\u00e3o faculdade estilo fam\u00edlia vida biografia filme filmes livro livros""")
_NO_NAME = {"it", "what", "that", "who", "where", "when", "how", "why", "there", "here", "he", "she", "let", "one", "today", "yesterday", "tomorrow", "week", "month", "year", "day"}
_OWNS = re.compile(r"\b([^\W\d_][\w-]*)(?:['\u2019]s|s['\u2019]) ((?:[\w-]+[ ,.!?]*){1,3})")
_OF = re.compile(r"\b([\w-]+) (?:of|by|d[eoa]s?) (?:the |o |a )?([A-Z\u00c0-\u00dc][\w-]+)")
_CALENDAR = {"january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "i"}


def without_talk(text: str) -> str:
    """The message without what it says to Arnold about the talk itself ("as I asked you", "show me", "me mostre")."""
    text = (text or "").replace("\u2019", "'")
    for pattern in _TALK:
        text = pattern.sub(" ", text)
    return re.sub(r"[ \t]+", " ", _FOR_ME.sub(r"\1", text)).strip()


def _somebody_else(text: str) -> bool:
    for m in _OWNS.finditer(text):
        if m.group(1).lower() not in _NO_NAME and learn._stems(m.group(2)) & _HAD:
            return True
    return any(learn._stems(m.group(1)) & _HAD and m.group(2).lower() not in _CALENDAR for m in _OF.finditer(text))


def whose(text: str) -> str:
    """``OWNER``, ``OTHER`` (it names whose it is) or ``NOBODY``."""
    left = without_talk(text)
    if _somebody_else(left):                                          # "compare my career with Bowie's" is about both; "my teacher wants Bowie's career" is not
        return OWNER if any(m.group(2) or learn._stems(m.group(1)) & _HAD for m in _MY_WHAT.finditer(left)) else OTHER
    return OWNER if _MINE.search(left) or _FIRST.search(left) else NOBODY
