"""What a message is: something that is told, something that is asked for, a question about the owner. Pure, English and Portuguese.

Arnold reads many wishes from single words ("draw", "show", "note"). A word says nothing about who does it: "I like to draw" tells about
a hobby, "draw it" is an order. Until 0.103 every such rule looked at the whole message, so a remark about a guitar opened the lab of
the plucked string, and an order behind a remark was not seen. Here a message is taken apart first. ``asked_for`` is what is left of
it without the remarks: only that may be taken for an order. ``about_owner`` is a question whose answer the owner told once.
"""
from __future__ import annotations

import re
from functools import lru_cache

_F = re.I | re.U
# what a request begins with, also in the middle of a sentence without a full stop ("my hobbies are draughts and pottery, can you note that")
_TURN = (r"(?:(?:can|could|would|will) you\b|please\b|(?:make|take|keep|write|create|add|save|note|jot)\b(?= (?:me |us )?(?:an? |this\b|that\b|it\b|down\b|to my\b))|"
         r"(?:voc[eê] )?(?:pode|poderia|consegue)\b|por favor\b|(?:anot[ae]|cri[ae]|faz|fa[cç]a|escrev[ae]|salv[ae]|guard[ae]|registr[ae])\b(?= (?:me |a[ií]\b|isso\b|isto\b|uma? |nas? |pra |para )))")
_SPLIT = re.compile(rf"(?<=[.!?;…])\s+|\n+|,?\s+(?:and |so |then |e |ent[aã]o )(?={_TURN})|,\s*(?={_TURN})", _F)
_LEAD = (r"(?:(?:(?:good|bad|great|big|sad) news|guess what|funny thing|update|boas? not[i\u00ed]cias?|m[a\u00e1]s? not[i\u00ed]cias?|adivinha|novidade|well|so|oh|ah|hey|hi|hello|ok(?:ay)?|yes|yeah|yep|no|and|but|also|actually|anyway|honestly|btw|by the way|you know|just so you know|fyi|for the record|today|yesterday|lately|recently|"
         r"last (?:night|week|month|year)|this (?:morning|week|year)|these days|now|then|because|when i was \w+|as a (?:kid|child)|arnold|"
         r"bem|bom|ent[aã]o|ah|oi|ol[aá]|sim|n[aã]o|e|mas|tamb[eé]m|na verdade|ali[aá]s|hoje|ontem|ultimamente|agora|s[oó] pra (?:voc[eê] )?saber|quando eu era \w+|(?:na )?semana passada|m[eê]s passado|ano passado)[,.:!]*\s+)*")
_MINE = r"(?:i|i'?m|i'?ve|i'?d|i'?ll|we|we'?re|we'?ve|he|she|they|(?:my|our|his|her|their) [\w'-]+)"
_MEU = (r"(?:eu|n[oó]s|a gente|ele|ela|eles|elas|(?:(?:o|a|os|as) )?(?:meus?|minhas?|nossos?|nossas?) [\w-]+|(?:me )?(?:adoro|amo|gosto|odeio|detesto|prefiro|costumo|moro|trabalho|estudo|toco|jogo|leio|corro|"
        r"cozinho|desenho|pinto|tenho|sou|estou|t[oô]|fui|vi|fiz|comprei|vendi|comecei|parei|ganhei|perdi|aprendi|decidi|estava|tava|era|tinha|nasci|cresci|faz (?:(?:uns|umas|um|uma|\d+|muitos?|alguns|algumas|pouco) (?:\w+ )?(?:anos?|m[eê]s(?:es)?|semanas?|dias?|horas?|tempo|tempinho)|anos|meses|tempo)|h[aá] (?:uns|anos|\d+)|"
        r"n[aã]o (?:como|bebo|gosto|tenho|posso|sou|uso|consigo|suporto)))")
_TELLS = re.compile(rf"^\W*{_LEAD}(?:{_MINE}|{_MEU})\b", _F)
# the same beginning, and yet something is wanted, or it is about Arnold and what it shows
_WANTS = re.compile(r"\b(?:you|your|yours|arnold|please|let me|let'?s|want|need|wish|would (?:like|love)|i'?d (?:like|love)|wanna|looking for|show me|give me|tell me|help|"
                    r"(?:don'?t|can'?t|cannot|didn'?t|do not|only|just|still|never|no longer) (?:see|get)|see (?:no|nothing|only)|asked|said|told|meant|wonder\w*|curious|"
                    r"voc[eê]s?|vc|tu|teu|tua|seu desenho|por favor|quero|queria|gostaria|preciso|me (?:mostr|d[aáeê]|diz|diga|fal|cont|ajud|expli)\w*|vamos|"
                    r"n[aã]o (?:vejo|estou vendo|apareceu|aparece|entendi)|pedi|disse|falei|quis dizer|"
                    r"charts?|graphs?|diagrams?|plots?|visuals?|timelines?|maps?|tables?|gr[aá]ficos?|diagramas?|mapas?|tabelas?|linha do tempo)\b", _F)
_QUESTION = re.compile(r"\?\s*$|^\W*(?:and |but |so |e |mas |ent[aã]o |arnold,? |hey,? )*(?:what|which|who|whom|whose|where|when|why|how|do|does|did|is|are|am|was|were|can|could|should|have|has|may|"
                       r"que|o que|qual|quais|quem|onde|quando|por ?que|como|quant[oa]s?|ser[aá]|posso|devo|tenho)\b", _F)
_FIRST = re.compile(r"\b(?:i|i'?m|i'?ve|i'?d|me|my|mine|myself|we|we'?re|our|ours|eu|me|mim|comigo|meus?|minhas?|nossos?|nossas?|n[oó]s|a gente|"
                    r"(?:que|quais|qual|onde|quando|como|quanto|quantos|o que|quem|j[aá]|se) (?:[\w-]+ ){0,2}?(?:fa[cç]o|gosto|toco|moro|trabalho|estudo|tenho|sou|jogo|leio|comprei|escolhi|decidi|comecei|guardei|deixei|disse|falei|contei|costumo|prefiro))\b", _F)
# "how do I boil an egg?", "can I put aluminium in a microwave?": anybody's question, not one about this person
_ANYBODY = re.compile(r"^\W*(?:arnold,? |hey,? |so,? |and |e )*(?:how (?:do|can|should|would|could) (?:i|we)\b(?! (?:usually|normally|like|get (?:around|to work)|feel|take|spend|earn|make a living)\b)"
                      r"|(?:can|could|would|will) you\b(?!.*\b(?:remember|know|remind)\b)|(?:where|what) (?:can|could) (?:i|we)\b|(?:show|give|tell|teach|help|explain|write|make|draw|find) (?:me|us)\b"
                      r"(?!.*\b(?:my|our|about me)\b)|como (?:eu )?(?:fa[cç]o|posso|consigo|devo)\b(?!.*\b(?:meus?|minhas?)\b)|onde (?:eu )?posso\b)", _F)
_ADVICE = re.compile(r"\b(?:should|can|could|may|might|shall|need|would|better|ideas?|tips?|advice|recommend\w*|suggest\w*|devo|posso|poderia|preciso|deveria|dicas?|ideias?|sugest\w+|recomend\w+)\b", _F)
_FOR_ME = re.compile(r"\b(?:tell|show|give|remind|teach|help|let|explain (?:it |this |that )?to) (?:me|us)\b|\bme (?:lembr[ae]|dig[ao]|diz|cont[ae]|expli\w+|fal[ae]|mostr[ae]|ajud[ae]|d[\u00ea\u00e1])\b", _F)
_ONLY_WORDS = re.compile(r"^\W*(?:please |por favor,? )?(?:translate|traduz\w*|how do (?:you|i|we) say|como se (?:diz|fala)|como (?:eu )?(?:digo|falo))\b", _F)
_KNOWS = re.compile(r"\b(?:remind me|do you (?:still )?(?:know|remember|recall)|you know (?:what|which|where|when|how|if|who)|me lembr[ae]|voc[eê] (?:sabe|lembra)|sabe (?:se|qual|quais|onde|quando|quem|o que))\b", _F)

_ORDER = re.compile(rf"^\W*{_LEAD}(?:{_TURN}|(?:tell|explain|show|give|write|draw|find|look|search|translate|summari[sz]e|proofread|correct|fix|check|rewrite|rephrase|paraphrase|shorten|polish|compare|help|let'?s|let me|plan|"
                    r"(?:me )?(?:diz|diga|fala|fale|explica|explique|mostr[ae]|d[aáeê]|ajud[ae]|procur[ae]|busqu?[ae]|traduz[ae]?|resum[ae]|corri[gj][ae]|revis[ae]|reescrev[ae]|compar[ae]|desenh[ae]))\b)", _F)


@lru_cache(maxsize=64)
def parts(text: str) -> tuple[str, ...]:
    """The sentences of a message; a request behind a comma is one of its own."""
    return tuple(p.strip() for p in _SPLIT.split(text or "") if p and p.strip(" ,.;!?"))


def tells(part: str) -> bool:
    """Is this sentence a remark: somebody and what they do, like or did, with nothing wanted of Arnold?"""
    return _TELLS.match(part) is not None and not part.rstrip().endswith("?") and _WANTS.search(part) is None and "```" not in part


def question(part: str) -> bool:
    return _QUESTION.search(part) is not None


def asks(part: str) -> bool:
    """Is it a question, or does it begin with an order?"""
    return question(part) or _KNOWS.search(part) is not None or _ORDER.match(part) is not None


def only_tells(text: str) -> bool:
    found = parts(text)
    return bool(found) and all(tells(p) for p in found)


# "The bus was late again.", "a internet caiu de novo": something happened, nobody is asked anything
_HAPPENED = re.compile(rf"^\W*{_LEAD}(?:(?:the|an?|there|some|somebody|someone|everybody|nobody|o|os|as?|uma?|algu[e\u00e9]m|ningu[e\u00e9]m) (?:[\w'-]+ ){{0,4}}?)"
                       r"(?:is|are|was|were|has|had|got|went|came|broke|fell|left|lost|won|died|stopped|started|closed|opened|called|arrived|bought|sold|rained|snowed|barked|[a-z]{3,}ed|"
                       r"est[a\u00e1]|estava|foi|era|ficou|tem|teve|caiu|morreu|saiu|abriu|perdeu|quebrou|chegou|[a-z\u00e0-\u00ff]{3,}(?:ou|eu|iu|aram|eram|iram))\b", _F)
# "There's a storm coming tonight.", "vai chover hoje": how things are, nobody is asked anything
_IT_IS = re.compile(rf"^\W*{_LEAD}(?:there(?:'s|'ll be| is| are| was| were| will be)|it(?:'s| is| was|'ll be| will be) (?:(?:so|very|really|too|still|already|a bit|getting|going to be) )*(?:rain|snow|storm|pour|cold|hot|warm|dark|late|early|sunny|windy|foggy|cloudy|freez|humid|icy)\w*"
                    r"|(?:hoje |amanh[a\u00e3] )?vai (?:chover|nevar|esfriar|esquentar|ventar|fazer (?:frio|calor|sol))|(?:est[a\u00e1]|t[a\u00e1]|estava|tava) (?:um |uma |muito |t[a\u00e3]o |bem )?(?:frio|calor|quente|chovendo|nevando|ventando|escur\w+|chuva|sol)|tem (?:uma?|muit[oa]s?) )", _F)
_ABOUT_AN_ANSWER = re.compile(r"\b(?:wrong|incorrect|mistakes?|errors?|bugs?|answers?|results?|equations?|proof|code|numbers?|solutions?|crash\w*|fails?|failed|errad[oa]s?|erros?|respostas?|resultados?|c[o\u00f3]digo|conta)\b|[=<>{}]|\d", _F)


def just_says(text: str) -> bool:
    """A short remark, whoever it is about: nothing is asked, ordered or wanted, and it does not judge an answer. It gets a reply without
    a long thought. (``only_tells`` decides more: that nothing in it is an order to draw or to note.)"""
    found = parts(text)
    return bool(found) and len(text) <= 200 and "\n" not in text and all(
        tells(p) or (_HAPPENED.match(p) or _IT_IS.match(p)) is not None and not asks(p) and _WANTS.search(p) is None and _ABOUT_AN_ANSWER.search(p) is None for p in found)


def asked_for(text: str) -> str:
    """The message without its remarks: what may be an order. The same text when there is none in it, "" when there is nothing else."""
    found = parts(text)
    kept = [p for p in found if not tells(p)]
    return text if len(kept) == len(found) else " ".join(kept)


def first_person(text: str) -> bool:
    """Does the owner speak of themself in it at all ("can I eat this?")? "Tell me about the war" does not."""
    return _FIRST.search(_FOR_ME.sub(" ", text or "")) is not None


def open_question(text: str) -> bool:
    """Is something asked in it whose answer may lie in what the owner told? Not in a remark, in what they dictate, or in words that are only
    to be translated."""
    return any(asks(p) for p in parts(text)) and not dictated(text) and _ONLY_WORDS.match(text) is None


_DICTATES = re.compile(r"^.{0,60}?\b(?:notes?|notas?|remember|forget|keep in mind|lembr\w+|esque\w+|anot\w+)\b[^:.?!]{0,30}?(?:\bthat\b|\bsaying\b|\bdizendo(?: que)?\b|\bque\b|:)\s+(.{4,})", _F | re.S)


def dictated(text: str) -> str:
    """What an order to note or to remember says in its own words ("make a note that the saw needs a blade"), or ""."""
    m = _DICTATES.match(text or "") if not (text or "").rstrip().endswith("?") else None
    return m[1] if m else ""


def about_owner(text: str) -> bool:
    """Is it asked how things are in the owner's own life ("what's my boat called?", "do you know if I have hobbies?")? Then what they
    told is looked up, and where nothing is known it is said, not guessed. Advice ("what should I wear?") is another matter: it needs
    the few facts that fit it (``learn.relevant_facts``), not all that is known."""
    for p in parts(text):
        if len(p) <= 400 and (_QUESTION.search(p) or _KNOWS.search(p)) and first_person(p) and not _ANYBODY.search(p) and not _ADVICE.search(p):
            return True
    return False
