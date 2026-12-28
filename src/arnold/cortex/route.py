"""Who answers a turn: the Conversational Cortex alone (small talk), or the reasoning model, with or without
an opener from the Cortex while it works. Deterministic rules: free, testable and predictable (stage 1)."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

MAX_WORDS = 8

# Whole phrases, matched after lowercasing, removing accents, apostrophes, emoji and punctuation.
_ENGLISH = """
hi|hello|hey|heya|hiya|yo|howdy|greetings|sup|whats up|good morning|good afternoon|good evening|morning|evening
how are you|how are you doing|how is it going|hows it going|how you doing|how are things|you good|are you ok
how do you do|how have you been|hows life|how is your day|hows your day
thanks|thank you|thx|ty|cheers|much appreciated|appreciate it|many thanks|thanks a lot|that helps|that helped|helpful
ok|okay|cool|nice|great|awesome|perfect|got it|i see|alright|all right|fine|good|excellent|amazing|wow|neat
sweet|lovely|interesting|makes sense|fair enough|noted|understood|good to know|im good|im fine|not bad
haha|hahaha|hahahaha|lol|lmao|hehe|rofl|kkk|kkkk|kkkkk|rs|rsrs
bye|goodbye|bye bye|see you|see ya|see you later|see you soon|later|good night|goodnight|take care|talk later
gotta go|good job|well done|nice job|great job|you are awesome|youre awesome|you rock|love it|i love it
you are the best|youre the best|nice one|brilliant|you are great|youre great
"""
_PORTUGUESE = """
oi|ola|opa|eai|e ai|eae|salve|bom dia|boa tarde|boa noite|fala|falae
tudo bem|tudo bom|tudo certo|tudo joia|td bem|como vai|como voce esta|como vai voce|como esta|como estas
como ta|beleza|blz|suave|de boa|tranquilo|e voce|e com voce|estou bem|to bem|tudo otimo
obrigado|obrigada|obg|brigado|brigada|valeu|vlw|muito obrigado|muito obrigada|agradeco|grato|grata|ajudou
certo|entendi|show|massa|legal|otimo|perfeito|maravilha|top|joia|demais|bacana|combinado|firmeza|boa
muito bom|que bom|incrivel|show de bola|tchau|ate mais|ate logo|falou|fui|ate amanha|abraco|flw
bom trabalho|mandou bem|voce e demais|voce e o melhor|adorei|amei|muito bem|parabens
"""
def _phrases(block: str) -> set[str]:
    return {p.strip() for line in block.split("\n") for p in line.split("|") if p.strip()}


PHRASES = _phrases(_ENGLISH) | _phrases(_PORTUGUESE)
PT_PHRASES = _phrases(_PORTUGUESE) - _phrases(_ENGLISH)
FILLERS = {"hey", "so", "well", "oh", "ah", "and", "also", "really", "very", "much", "again", "then", "just", "um",
           "uh", "buddy", "man", "dude", "friend", "mate", "pal", "there", "all", "everyone", "arnold", "e",
           "entao", "bem", "ai", "cara", "mano", "amigo", "meu", "ne", "mesmo", "tambem", "muito", "de", "novo"}
NEVER = {"yes", "no", "yeah", "yep", "nope", "nah", "sim", "nao"}   # answers: they may mean "go ahead"
_LONGEST = max(len(p.split()) for p in PHRASES)


@dataclass
class Route:
    by: str            # "cortex" | "model"
    why: str
    opener: bool = False
    solo: bool = False  # the Cortex tries to answer by itself; the reasoning model takes over when it is not sure


def _words(text: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(c for c in plain if not unicodedata.combining(c)).replace("'", "").replace("\u2019", "")
    return re.findall(r"[a-z0-9]+", plain)


def is_small_talk(text: str, name: str = "") -> bool:
    """The whole message is greetings, thanks, how-are-you, acknowledgements, laughs, farewells or praise
    (English and Portuguese), with "Arnold" (or ``name``, the brain's name when renamed) and fillers, in at most
    eight words."""
    words = _words(text)
    fillers = FILLERS | set(_words(name))
    if not words or len(words) > MAX_WORDS or any(w.isdigit() or w in NEVER for w in words):
        return False
    i, social = 0, False
    while i < len(words):
        for n in range(min(_LONGEST, len(words) - i), 0, -1):
            if " ".join(words[i:i + n]) in PHRASES:
                i, social = i + n, True
                break
        else:
            if words[i] not in fillers:
                return False
            i += 1
    return social


def portuguese(text: str) -> bool:
    """Does the small talk use a phrase only Portuguese has ("valeu", "tchau", "e ai")? The Cortex is then told to
    reply in Portuguese (the real check: a 1.5B model answered "valeu!" in English)."""
    words = _words(text)
    return any(" ".join(words[i:i + n]) in PT_PHRASES for i in range(len(words)) for n in range(1, _LONGEST + 1))


def asked(reply: str) -> bool:
    """Did Arnold's reply end with a question? Then "ok" or "great" answers it, and the model must hear it."""
    return bool(re.search(r"\?[\s\W_]*$", (reply or "").strip()))


SLOW_WHY = {"search": "searching the web", "visual": "drawing first", "thinking": "the model thinks first"}


def route(text: str, *, last_reply: str = "", planned: bool = False, slow: str = "", small_talk: bool = True,
          openers: bool = True, name: str = "", simple: bool = False) -> Route:
    """``simple``: a question the Cortex may answer alone (cortex/triage.py). ``planned``: the turn has more to do than talk (a visual, a search, a picture, a rule to learn, a task).
    ``slow``: why the reasoning model will take a while ("search" | "visual" | "thinking" | ""). A thinking model
    is no reason to keep small talk from the Cortex: it is the reason the Cortex answers it."""
    if small_talk and not planned and slow in ("", "thinking") and not asked(last_reply) and is_small_talk(text, name):
        return Route("cortex", "small talk")
    if simple and slow in ("", "thinking"):
        return Route("cortex", "a simple question", solo=True)
    if slow and openers:
        return Route("model", f"a slow turn ({SLOW_WHY.get(slow, slow)}): the Cortex opens", True)
    return Route("model", "for the reasoning model")
