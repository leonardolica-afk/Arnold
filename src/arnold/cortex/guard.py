"""The opener guard: the Cortex never states a number, a link or a name it was not given (rule 2).

An opener that breaks the rule is refused (``clean`` returns ""), and the turn uses a fixed line instead
(``fallback``): a guess said aloud and then corrected by the reasoning model is the contradiction this stage
must not produce."""
from __future__ import annotations

import re
import unicodedata

MAX_WORDS = 25
_SENTENCE = re.compile(r"(?<=[.!?\u2026])\s+")
_MARKUP = re.compile(r"[*_`#>]+")
_LINK = re.compile(r"(?i)\b(?:https?://|www\.)|\b[\w-]+\.(?:com|org|net|io|br|gov|edu)\b")
_ALLOWED = {"i", "im", "ill", "ive", "id", "arnold", "ok", "okay"}
# A sentence's first word is capitalized anyway, and it is where a small model puts the answer it must not give
# ("Argentina, probably!", "Lula is the president"): it must be one of these common openers or a word the user
# used. A false refusal costs only a fixed line instead of the model's.
STARTERS = set("""
let lets sure okay ok hmm hm um uh ah oh ooh wow well so right alright got gotcha one just give hold hang on
looking searching checking drawing thinking digging pulling fetching working coming getting finding sketching
great good nice cool awesome love that this these those it its i im ill ive you your youre we were what
interesting fun fair ha haha hehe no not quick be back almost here now there all any some absolutely
definitely certainly happy glad thanks thank hi hello hey morning evening bye see take have enjoy how why
cheers sounds ready aha yes indeed of course
deixa deixe vou vamos so um uma ja estou to tou pesquisando procurando desenhando pensando buscando olhando
verificando calculando preparando boa bom otima otimo hum claro certo beleza opa que isso olha nossa eita
legal show perfeito entendi pode espera espere segura ta tudo oi ola obrigado obrigada valeu de com pra para
e o a os as voce eu ai bem muito adoro adorei interessante momentinho momento rapidinho tchau ate sim nao
""".split())

FALLBACKS = {
    "search": ("Let me look that up.", "Deixa eu pesquisar isso."),
    "visual": ("Let me draw that for you.", "Deixa eu desenhar isso pra você."),
    "thinking": ("Let me think about that for a moment.", "Deixa eu pensar um pouco nisso."),
}
GENERAL = ("One moment.", "Só um momento.")


def _fold(word: str) -> str:
    plain = unicodedata.normalize("NFKD", word.lower())
    return "".join(c for c in plain if not unicodedata.combining(c) and c.isalnum())


def clean(text: str, given: str) -> str:
    """The opener, tidied (markup and quotes removed, at most two sentences and 25 words), or "" when it
    states a number, a link, or a capitalized name that is not in ``given`` (the user's words and the action)."""
    out = _MARKUP.sub("", text or "").strip().strip("\"'\u201c\u201d").strip()
    if not out or re.search(r"\d", out) or _LINK.search(out):
        return ""
    sentences = [s.strip() for s in _SENTENCE.split(out) if s.strip()][:2]
    if len(" ".join(sentences).split()) > MAX_WORDS:
        sentences = sentences[:1]
    out = " ".join(sentences)
    if not out or len(out.split()) > MAX_WORDS:
        return ""
    known = {_fold(w) for w in re.findall(r"[\w'\u2019]+", given or "")}
    for sentence in sentences:
        words = re.findall(r"[\w'\u2019]+", sentence)
        if words and _fold(words[0]) not in STARTERS | known | _ALLOWED:
            return ""
        for word in words[1:]:
            if word[:1].isupper() and _fold(word) not in known and _fold(word) not in _ALLOWED:
                return ""
    return out


def fallback(action: str, portuguese: bool) -> str:
    """A fixed line that says what Arnold is doing, in the user's language."""
    pair = FALLBACKS.get(action, GENERAL)
    return pair[1] if portuguese else pair[0]
