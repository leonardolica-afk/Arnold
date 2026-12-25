"""The opener guard: the Cortex never states a number, a link or a name it was not given (rule 2), and never
answers (rule 1: an opener that begins "yes" or "no" is an answer).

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
_ALLOWED = {"i", "im", "ill", "ive", "id", "ok", "okay"}
_ANSWERS = {"yes", "yeah", "yep", "yup", "no", "nope", "nah", "sim", "nao", "correct", "exactly", "exatamente",
            "indeed"}
_NARRATION = re.compile(r"(?i)\b(?:the user|o usu[aá]rio|a usu[aá]ria)\b")     # it talks about, not to, the user
_TOKEN = re.compile(r"[\w'\u2019]+")
# A sentence's first word is capitalized anyway, and it is where a small model puts the answer it must not give
# ("Argentina, probably!", "Lula is the president"): it must be one of these common openers or a word the user
# used. A false refusal costs only a fixed line instead of the model's.
STARTERS = set("""
let lets sure okay ok hmm hm um uh ah oh ooh wow well so right alright got gotcha one just give hold hang on
looking searching checking drawing thinking digging pulling fetching working coming getting finding sketching
great good nice cool awesome love that this these those it its i im ill ive you your youre we were what
interesting fun fair ha haha hehe no not quick be back almost here now there all any some absolutely
definitely certainly happy glad thanks thank hi hello hey morning evening bye see take have enjoy how why
cheers sounds ready aha of course
deixa deixe vou vamos so um uma ja estou to tou pesquisando procurando desenhando pensando buscando olhando
verificando calculando preparando boa bom otima otimo hum claro certo beleza opa que isso olha nossa eita
legal show perfeito entendi entendido pode espera espere segura ta tudo oi ola obrigado obrigada valeu de com
pra para e o a os as voce eu ai bem muito adoro adorei interessante momentinho momento rapidinho tchau ate
agradeco ainda agora aguarde anotado combinado
starting first next then also still after before reading comparing weighing sorting figuring exploring analyzing
considering pondering focusing writing drafting refining crafting putting going trying making building breaking
laying picking reviewing lining wrapping narrowing almost
comecando primeiro depois tambem lendo comparando analisando escrevendo montando organizando separando
conferindo juntando revisando quase encontrei achei descobri the
""".split())

FALLBACKS = {
    "search": ("Let me look that up.", "Deixa eu pesquisar isso."),
    "visual": ("Let me draw that for you.", "Deixa eu desenhar isso pra você."),
    "thinking": ("Let me think about that for a moment.", "Deixa eu pensar um pouco nisso."),
}
GENERAL = ("One moment.", "Só um momento.")


def _fold(word: str) -> str:
    """Lower case, no accents, no apostrophes, no possessive ("Brazil's" -> "brazil")."""
    plain = unicodedata.normalize("NFKD", re.sub(r"['\u2019]s$", "", word.lower()))
    return "".join(c for c in plain if not unicodedata.combining(c) and c.isalnum())


def clean(text: str, given: str, own: str = "") -> str:
    """The opener, tidied (markup and quotes removed, at most two sentences and 25 words), or "" when it
    states a number, a link, or a capitalized name that is not in ``given`` (the user's words and the action),
    begins with a yes or a no, talks about "the user", or says ``own`` (the assistant's own name: it either
    talks about itself by name or calls the user by it)."""
    out = _MARKUP.sub("", text or "").strip().strip("\"'\u201c\u201d").strip()
    if not out or _LINK.search(out) or _NARRATION.search(out):
        return ""
    names = {_fold(w) for w in _TOKEN.findall(own or "") if w[:1].isupper()} - STARTERS
    if names & {_fold(w) for w in _TOKEN.findall(out)}:
        return ""
    known = {_fold(w) for w in _TOKEN.findall(given or "")}
    if any(re.search(r"\d", w) and _fold(w) not in known for w in _TOKEN.findall(out)):
        return ""                                    # a number the user did not give
    sentences = [s.strip() for s in _SENTENCE.split(out) if s.strip()][:2]
    if len(" ".join(sentences).split()) > MAX_WORDS:
        sentences = sentences[:1]
    out = " ".join(sentences)
    if (out.count('"') + out.count("\u201c") + out.count("\u201d")) % 2:
        out = re.sub(r'\s*["\u201c\u201d]\s*', " ", out).replace(" .", ".").strip()   # a quote left open
    if not out or len(out.split()) > MAX_WORDS:
        return ""
    for sentence in sentences:
        words = _TOKEN.findall(sentence)
        if words and (_fold(words[0]) in _ANSWERS or _fold(words[0]) not in STARTERS | known | _ALLOWED):
            return ""
        for word in words[1:]:
            if word[:1].isupper() and _fold(word) not in known and _fold(word) not in _ALLOWED:
                return ""
    return greetings(_active(out))


# The owner, 0.34: the small model "is most of the time just saying 'ok i will think about this'". The real 1.5B
# began 6 of 24 openers with "I'm considering" or "I'm pondering"; told not to, it answered the question instead.
_MULLING = r"(?:I'm|I\u2019m|I am|Im)\s+(?:considering|pondering|contemplating|thinking about)\s+"
_MULL_WH = re.compile(_MULLING + r"(?=(?:why|how|what|which|who|where|when|whether)\b)", re.I)
_MULL_THE = re.compile(_MULLING + r"(?=(?:the|a|an|your)\b)", re.I)


def _active(line: str) -> str:
    """ "I'm considering why ice floats" -> "Let me work out why ice floats"; "... the physics" -> "Let me look at
    the physics". Anything else is left as it was."""
    line = _MULL_WH.sub("Let me work out ", line)
    return _MULL_THE.sub("Let me look at ", line)


# The real 1.5B wrote "Bom noite" (0.36). Small talk streams unguarded, so only fixes of the same length are made:
# the voice follows the text by its offsets.
_GREETING_FIXES = ((re.compile(r"\b([Bb])om(\s+)(noite|tarde)\b"), r"\1oa\2\3"),
                   (re.compile(r"\b([Bb])oa(\s+)(dia)\b"), r"\1om\2\3"))


def greetings(text: str) -> str:
    """Portuguese greetings with the right gender ("Bom noite" -> "Boa noite", "Boa dia" -> "Bom dia")."""
    for pattern, repl in _GREETING_FIXES:
        text = pattern.sub(repl, text)
    return text


def fallback(action: str, portuguese: bool) -> str:
    """A fixed line that says what Arnold is doing, in the user's language."""
    pair = FALLBACKS.get(action, GENERAL)
    return pair[1] if portuguese else pair[0]
