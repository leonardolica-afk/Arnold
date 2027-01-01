"""What the Cortex may say before the reasoning model has answered.

``take`` (since 0.61) checks a *first take*, a guess at the answer that the reasoning model will be told about: it must
hold a real thought, be marked as a guess and end with the promise of a proper look; what is missing of the last two is
added in words from here. It is refused when it only announces ("let me think about it"), quotes its examples, talks about
itself or about "the user", or holds a link, or a number before a web search.

``clean`` checks a later line, which reaches nobody but the user: no number, link or name it was not given, and no
answer. ``fallback`` is what is said when a line was refused."""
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
# "Sorry, I can't draw, I'm only a virtual assistant": it knows nothing of what Arnold can do, and the drawing appears a moment later
_UNABLE = re.compile(r"(?i)\b(?:i(?: am|'?m)? (?:can ?not|can'?t|unable to|not able to|(?:don'?t|do not) have (?:the |any )?(?:ability|abilities|capabilit(?:y|ies)|capacity|means|tools) (?:to|for|of)) (?:\w+ )?(?:draw|show|display|create|see|sketch|make|note|save|write|remember)|"
                     r"(?:as|i'?m|i am) (?:just |only )?an? (?:[\w-]+ )?(?:ai|assistant|(?:language )?model|bot)\b|"
                     r"n[a\u00e3]o (?:posso|consigo|sou capaz de|tenho como|d[a\u00e1] pra eu) (?:\w+ )?(?:desenhar|mostrar|exibir|criar|ver|fazer|anotar|salvar|guardar|lembrar)|n[a\u00e3]o tenho (?:\w+ )?capacidade|"
                     r"(?:como|sou) (?:apenas |s[o\u00f3] )?um[a]? (?:ia|assistente|modelo|rob[o\u00f4])\b)")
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

# Said when the small model's own line was refused, and only where it says what is being done; while the reasoning model
# thinks, nothing is said (the screen shows that it does).
FALLBACKS = {
    "search": (("Let me look that up.", "Off to the web I go, back in a moment.", "I'd rather check that than guess: looking it up now."),
               ("Deixa eu pesquisar isso.", "Vou ali na web e já volto.", "Prefiro conferir a chutar: pesquisando agora.")),
    "visual": (("Let me draw that for you.", "Pencils out, I'm sketching it now.", "This one is better seen than said: drawing it now."),
               ("Deixa eu desenhar isso pra você.", "Lápis na mão, já estou desenhando.", "Isso é melhor ver do que ouvir: desenhando agora.")),
}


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


def fallback(action: str, portuguese: bool, turn: int = 0) -> str:
    """A fixed line that says what Arnold is doing, in the user's language, another one each time; "" while it only
    thinks."""
    lines = FALLBACKS.get(action)
    return lines[1 if portuguese else 0][turn % len(lines[0])] if lines else ""


# -- the first take ------------------------------------------------------------------------------------------------
TAKE_WORDS = 46
_HANDOFF = re.compile(
    r"(?i)^(?:but |though |still,? |now,? |so,? |right,? |ok(?:ay)?,? |anyway,? |mas |s\u00f3 que |ent\u00e3o,? |bom,? )*"
    r"(?:let me|let's|lemme|i'll|i will|i'm going to|i am going to|give me|hold on|hang on|one (?:moment|sec|second)|just a (?:moment|sec|second)|"
    r"bear with me|i should|i'd better|i need to|deixa? eu|deixe-me|vou |me d\u00e1|s\u00f3 um|um (?:momento|segundo|instante)|j\u00e1 (?:volto|confiro|vejo)|espera|preciso)")
_WORKS = re.compile(r"(?i)\b(?:look|check|think|see|dig|weigh|work|verify|confirm|double|research|consider|find|explore|get back|moment|sec(?:ond)?|proper|"
                    r"draw|sketch|search|ver|conferir|pensar|olhar|pesar|pesquisar|verificar|confirmar|desenhar|momento|segundo|instante|direit\w*|calma)\b")
_HEDGE = re.compile(
    r"(?i)\b(?:i (?:think|reckon|suspect|believe|guess|imagine|fancy|suppose)|i'd (?:say|wager|guess|bet|start|go|lean|expect|put|pick)|i would (?:say|guess|bet)|"
    r"my (?:gut|guess|hunch|money|first|bet|instinct)|probably|possibly|perhaps|maybe|might|may be|could (?:be|well)|likely|sounds like|"
    r"if (?:memory|i)|off the top|seems|presumably|surely|thinking it's|acho|creio|talvez|provavelmente|possivelmente|deve(?:m)?|meu palpite|chuto|chutaria|suspeito|"
    r"aposto|apostaria|imagino|parece|diria|pode ser|se n\u00e3o me engano|de cabe\u00e7a)\b")
# "I'm considering your question carefully": an announcement, unless it goes on to say something ("I'm thinking it's the wings")
_BUSY = re.compile(r"(?i)^(?:so,? |well,? |hmm,? |ok(?:ay)?,? |right,? )*(?:i'm|i am|i\u2019m|estou|t\u00f4|to)\s+(?:still |now |ainda |agora )?"
                   r"(?:consider|ponder|contemplat|think|look|work|analy[sz]|process|search|draw|check|explor|pens|analis|procur|pesquis|desenh|verific)\w*\b"
                   r"(?!.*\b(?:it's|it is|that's|that it|because|probably|maybe|might|\u00e9|que|porque|talvez)\b)")
_LEAK = re.compile(r"(?i)\b(?:as an ai|language model|my instructions?|the prompt|first guess at the answer|short sentences?|modelo de linguagem|"
                   r"minhas instru\w+|frases? curtas?|british humou?r)\b")
_GREETS = re.compile(r"(?i)^(?:hi|hello|hey|oi|ol\u00e1|good (?:morning|afternoon|evening)|bom dia|boa (?:tarde|noite))\b[^.!?]{0,30}[.!?,]\s*")
HEDGES = (("My first guess: ", "Off the top of my head: ", "If I had to bet: "), ("Meu primeiro palpite: ", "Assim, de cabe\u00e7a: ", "Se eu tivesse que apostar: "))
HANDOFFS = (("But let me have a proper look.", "Let me check that before you quote me.", "Give me a moment to do it justice.",
             "Let me think it through properly.", "Don't print that on a mug yet, let me check."),
            ("Mas deixa eu ver isso direito.", "Deixa eu conferir antes que voc\u00ea me cite.", "Me d\u00e1 um momento para fazer jus a isso.",
             "Mas deixa eu pensar com calma.", "S\u00f3 n\u00e3o estampa isso numa caneca ainda, deixa eu conferir."))


def solo(text: str, own: str = "") -> str:
    """A short answer of its own to a simple question, tidied; "" when it cannot be used."""
    out = re.sub(r"\s+", " ", _MARKUP.sub("", text or "")).strip().strip("\u201c\u201d").strip()
    if not out or _LINK.search(out) or _NARRATION.search(out) or _LEAK.search(out) or len(out.split()) > TAKE_WORDS:
        return ""
    return "" if {_fold(w) for w in _TOKEN.findall(own or "") if w[:1].isupper()} & {_fold(w) for w in _TOKEN.findall(out)} else out


def _runs(text: str, n: int = 5) -> set[tuple[str, ...]]:
    words = [_fold(w) for w in _TOKEN.findall(text)]
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def take(text: str, given: str, own: str = "", slow: str = "thinking", portuguese: bool = False, turn: int = 0) -> str:
    """The first take, ready to be said, or "" when there is no usable thought in it."""
    from .prompts import EXAMPLES

    out = re.sub(r"\s+", " ", _MARKUP.sub("", text or "")).strip().strip("\"'\u201c\u201d").strip()
    out = _GREETS.sub("", out)
    if not out or _LINK.search(out) or _NARRATION.search(out) or _LEAK.search(out) or _UNABLE.search(out):
        return ""
    words = {_fold(w) for w in _TOKEN.findall(out)}
    if ({_fold(w) for w in _TOKEN.findall(own or "") if w[:1].isupper()} - STARTERS) & words:
        return ""                                    # it calls the user by its own name, or talks about itself
    known = {_fold(w) for w in _TOKEN.findall(given or "")}
    if slow == "search" and any(re.search(r"\d", w) and _fold(w) not in known for w in _TOKEN.findall(out)):
        return ""                                    # a figure, just before looking it up
    said = [s.strip() for s in _SENTENCE.split(out) if s.strip()]
    if len(said) > 1 and not re.search(r"[.!?\u2026][\"'\u201d)]*$", said[-1]):
        said.pop()                                   # cut off by the token limit
    end = next((s for s in reversed(said) if _HANDOFF.search(s) and _WORKS.search(s) and len(s.split()) <= 16), "")
    body = [s for s in said if not (_HANDOFF.search(s) and _WORKS.search(s)) and not _BUSY.search(s) and not s.endswith("?")]
    kept: list[str] = []
    for sentence in body[:3]:
        if sum(len(s.split()) for s in kept) + len(sentence.split()) > TAKE_WORDS:
            break
        kept.append(sentence)
    thought = " ".join(kept)
    fresh = {_fold(w) for w in _TOKEN.findall(thought)} - known - STARTERS
    if len(thought.split()) < 4 or len(fresh) < 2:
        return ""                                    # it repeats the question or only says that it is working on it
    shown = set().union(*(_runs(answer.rsplit(". ", 1)[0]) for pairs in EXAMPLES.values() for _asked, answer in pairs))
    if _runs(thought) & shown:
        return ""
    if not re.search(r"[.!?\u2026][\"'\u201d)]*$", thought):
        thought += "."
    lang = 1 if portuguese else 0
    if not _HEDGE.search(thought):
        thought = HEDGES[lang][turn % len(HEDGES[lang])] + thought
    if not end:
        end = HANDOFFS[lang][turn % len(HANDOFFS[lang])]
    return greetings(f"{thought} {end}")
