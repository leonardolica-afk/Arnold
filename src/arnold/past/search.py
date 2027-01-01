"""Does a message ask about an earlier conversation, and which exchanges answer it? Words and days only, no model.

A word counts by how rarely it was said. One that was never said counts most and speaks against every find: "what did we decide
about the insurance for the boat?" finds nothing where only a boat was spoken of. What was decided often stands in the exchange after
the one with the words ("which name for the boat?", "Patience!"), so a find reads on."""
from __future__ import annotations

import datetime as _dt
import math
import re
from dataclasses import dataclass
from typing import Iterable, Optional

from ..core import clock, learn, meant

SURE = 0.8                                     # ... this much when nobody spoke of an earlier talk, and it is not about the owner
LEAST = 0.55                                   # an exchange has at least this share of the question's weight
NEARBY = 0.5                                   # a word said elsewhere in the same chat counts half
LONGEST = 1500                                 # letters of a message that are read

_WE = (r"(?:sa(?:y|id)|talk(?:ed)?|sp(?:eak|oke)|chat(?:ted)?|discuss(?:ed)?|decided?|agreed?|settled?|concluded?|ch(?:oo|o)se|pick(?:ed)?|plan(?:ned)?|solved?|fix(?:ed)?|call(?:ed)?|f(?:ind|ound)"
       r"|want(?:ed)?|go(?:ne)? for|went for|come up|came up|split|work(?:ed)? (?:on|out)|name[d]?|arranged?|ma[dk]e|have (?:for|about|on))\b")
_YOU = r"(?:sa(?:y|id)|t(?:ell|old)|recommend(?:ed)?|suggest(?:ed)?|mention(?:ed)?|advised?|explain(?:ed)?|proposed?|warn(?:ed)?)\b"
_I = r"(?:sa(?:y|id)|t(?:ell|old)|mention(?:ed)?|ch(?:oo|o)se|pick(?:ed)?|decided?|go for|ask(?:ed)?|want(?:ed)?)\b"
_CHAT = r"(?:conversations?|chats?|talks?|discussions?|sessions?)\b"
_CONVERSA = r"(?:conversas?|chats?|papos?)\b"
# another conversation is named: looked up even when the words also stand in this one
_ELSEWHERE = re.compile("|".join((
    rf"\bour (?:(?:last|previous|earlier|other|past|old|first) )?{_CHAT}", rf"\b(?:in|from|of|during) (?:the|an|a|another|any|some|my)? ?(?:last|previous|earlier|other|another|past|old) {_CHAT}",
    r"\blast time (?:we|you)\b", r"\bwhat\b.{0,60}\blast time\b", rf"\b(?:have|did) (?:we|i|you) ever {_WE}", rf"\b(?:have|did) (?:i|you) ever {_YOU}",
    r"\bwhere (?:did )?we (?:left|leave|stop|stopped)\b", rf"\bwhen did (?:we|i|you) {_WE}",
    r"\bwe (?:talked|spoke|chatted|discussed)\b.{0,80}\b(?:before|earlier|once|the other day|a while ago)\b",
    rf"\bnossas? (?:ultimas? |outras? )?{_CONVERSA}", rf"\b(?:n?a|da|n?uma|de) (?:ultima|outra) {_CONVERSA}", rf"\b{_CONVERSA} (?:anterior(?:es)?|passadas?)\b", r"\bultima vez que (?:a gente|nos|voce|vc|conversamos|falamos)\b",
    r"\bonde (?:a gente |nos )?(?:parou|paramos)\b", r"\b(?:a gente|nos) (?:ja|alguma vez) (?:fal|convers|discut)\w+")))
# something that was said between the two: looked up unless it was said in this chat
_BETWEEN_US = re.compile("|".join((
    rf"\b(?:did|have|had) we (?:\w+ )?{_WE}", rf"\b(?:did|have|had) you (?:\w+ )?{_YOU}", rf"\b(?:did|have|had) i (?:\w+ )?{_I}",
    r"\b(?:what|that|which|as) we (?:said|talked|discussed|decided|agreed|settled|concluded|chose|picked|planned|worked)\b", r"\bwhat (?:was|were) (?:the|our) (?:\w+ ){1,3}(?:that |which )?we\b", r"\bthe (?:\w+ ){1,3}(?:that |which )?we (?:agreed|decided|settled|chose|picked|planned|discussed|talked)\b", r"\bremind me (?:what|which|how|where|why|when) (?:we|you|i) (?:\w+ed|said|told|chose)\b",
    r"\b(?:were|have|had) we (?:just |still |been ){0,2}(?:talk|speak|chatt|discuss)ing\b", r"\bwas i (?:just )?(?:telling you|saying|talking)\b")))
# "do you remember X?": it may be general knowledge
_REMEMBER = re.compile("|".join((
    r"\b(?:do|did|don't|didn't) you (?:still |even |also )?(?:remember|recall)\b(?! (?:me|to)\b)", r"\b(?:can|could) you (?:still )?(?:remember|recall) (?:what|when|which|how|where|why|our|the)\b",
    r"\bwhat (?:was|were) (?:the|that|those) (?:\w+ ){1,3}(?:with|for|against|about|to get|to clean) (?:the|my|that|a)\b", r"\bqual (?:era|foi) (?:mesmo )?(?:o|a|aquel[ea]) (?:\w+ ){1,3}(?:com|contra|para|pra|pro|d[aeo]s?) ",
    r"\b(?:voce|vc|tu|te|se)(?: ainda| se| te)* lembras?\b", r"^\W*lembras? (?:d[aeo]s?|quando|o que|que (?:voce|a gente|nos))\b")))
_ENTRE_NOS = re.compile(
    r"\b(?:decidimos|combinamos|escolhemos|falamos|conversamos|discutimos|planejamos|resolvemos|definimos|concluimos)\b"
    r"|\b(?:a gente|nos) (?:\w+ )?(?:falou|combinou|decidiu|escolheu|conversou|planejou|resolveu|definiu|discutiu)\b"
    r"|\b(?:voce|vc|tu) (?:(?:me|ja|tinha|nos) )*(?:disse(?:ste)?|falou|recomendou|sugeriu|contou|explicou|indicou|aconselhou)\b"
    r"|\b(?:(?:a gente|nos) (?:estava|tava|estavamos|vinha|vinhamos|andava|andavamos) |estavamos )(?:falando|conversando|discutindo|comentando)\b|\b(?:a gente|nos) (?:falava|conversava|discutia)\b|\b(?:falavamos|conversavamos|discutiamos)\b"
    r"|\beu (?:(?:te|lhe|ja|tinha) )*(?:disse|falei|contei|escolhi|perguntei|decidi)\b")
_ASKING = re.compile(r"\?|\bo que\b|^\W*(?:e |mas |entao )?(?:(?:sobre|d)[eo]? ?(?:o )?que|o que|que|qual|quais|quant\w+|como|onde|quando|por ?que)\b")
_NOT_A_TERM = frozenset("""say said says talk talked talking speak spoke chat chatted discuss discussed decide decided deciding agree agreed settle settled conclude concluded choose chose chosen pick picked plan
planned solve solved call called find found wanted end come came worked working work named arrange arranged made recommend recommended suggest suggested mention mentioned advise advised explain explained propose proposed
talking discussing chatting speaking telling saying falando conversando discutindo comentando falava conversava discutia falavamos conversavamos discutiamos estava estavamos tava vinha andava
draw drawing sketch diagram chart graph plot timeline table picture visual show summarize summarise summary recap list write read open search look bring
desenhe desenha desenho diagrama grafico tabela mostre mostra resuma resume resumo liste lista escreva leia busque procure abra
told ask asked remember recall remind conversation conversations chats talks discussion discussions session last time times previous earlier other another past old ever once again still long many much really thing things
stuff something anything leave left off stopped stop also even yes hey hello okay arnold thanks because been being doing done going know think thought same well good idea
didn doesn don isn wasn weren aren couldn wouldn shouldn haven hasn won take took taken usually normally kind sort going currently
costumo costuma normalmente sabe sei tomei peguei
lembra lembras lembrar decidimos combinamos escolhemos falamos conversamos discutimos planejamos resolvemos definimos concluimos falou combinou decidiu escolheu conversou planejou resolveu definiu discutiu disse
disseste recomendou sugeriu contou explicou indicou aconselhou falei contei escolhi perguntei decidi gente conversa conversas papo ultima ultimo outra outro vez vezes anterior passada passado parou paramos qual quais
quantas quantos quanta quanto isso isto aquilo aquele aquela esse essa este esta ele ela eles elas nos ainda tambem muito muita dia ser foi era sao estar esta estava ter tem tinha fazer faz devo deve ate sem mesmo
entao entre pela pelo pelas pelos aos num numa depois antes agora sim nao porque coisa coisas ola oi obrigado""".split()) | {clock.bare(w) for w in learn._STOP}
# "what's my daughter's name?": whoever told it said "my daughter Clara", without the word
_ASKS_A_NAME = frozenset("name names named chama chamam chamo chamado chamada nome nomes".split())
_ENDINGS = (("coes", "cao"), ("oes", "ao"), ("aes", "ao"), ("ais", "al"), ("eis", "el"), ("ens", "em"), ("ies", "y"), ("ings", ""), ("ing", ""), ("ed", ""), ("es", ""), ("s", ""))


@dataclass(frozen=True)
class Question:
    terms: tuple[str, ...]                     # what it is about, small letters without accents
    span: Optional[clock.Span] = None
    last: bool = False                         # the conversation before this one, whatever it was about
    ours: bool = True                          # it says that the two of them said it; "do you remember X?" may be about anything


@dataclass(frozen=True)
class Exchange:
    event_id: int
    conversation_id: str
    ref: str                                   # the message that asked
    ts: str
    asked: str
    replied: str
    following: int = 0                         # the next exchange of that chat
    share: float = 1.0                         # of the question's weight


def stem(word: str) -> str:
    """The part that "kite" and "kites", "opcao" and "opcoes" share. For words without accents."""
    for ending, instead in _ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= 3 - len(instead):
            word = word[:-len(ending)] + instead
            break
    if len(word) > 4 and word[-1] == word[-2]:
        word = word[:-1]                       # planned, plan
    return word[:-1] if len(word) > 3 and word[-1] in "aeoy" else word


def _words(plain: str) -> list[str]:
    return re.findall(r"\w+", plain.replace("_", " "))


def asks(text: str, here: Iterable[dict] = (), now: Optional[_dt.datetime] = None) -> Optional[Question]:
    """What to look up in earlier conversations, or None. ``here``: the messages of this chat before the new one."""
    own = learn._own_words(re.sub(r"```.*?(?:```|$)|`[^`\n]*`", " ", str(text or "")[:LONGEST], flags=re.S))
    plain = clock.bare(own).replace("\u2019", "'")
    if clock.asks_the_gap(own):
        return None
    asking, elsewhere, ours = [], False, False
    for sentence in re.split(r"(?<=[.!?;])\s+|\n+", plain):
        named = _ELSEWHERE.search(sentence) is not None
        said = named or _BETWEEN_US.search(sentence) or _ENTRE_NOS.search(sentence) and _ASKING.search(sentence)
        if said or _REMEMBER.search(sentence):
            asking.append(sentence)
            elsewhere, ours = elsewhere or named, ours or bool(said)
    if not asking:
        return None
    now = now or clock.local_now()
    span = clock.span(" ".join(asking), now)
    earlier = elsewhere or span is not None and span.start.date() < now.date()
    terms = _terms(" ".join(asking), span)
    if not terms and span is None and not earlier:
        terms = _terms(plain, span)            # "I want to fly the kite now. What did we decide?"
        if not terms:                          # "what did you say?" is about this chat; before its first word there is only the one before
            return Question((), last=True) if ours and not any(m.get("role") == "user" for m in here) and re.search(r"\b(?:talk|speak|chatt|discuss|fala|conversa|discuti)", plain) else None
    if terms and not earlier:
        said = {stem(w) for m in here if m.get("role") in ("user", "assistant") for w in _words(clock.bare(str(m.get("content") or "")))}
        if all(stem(t) in said for t in terms):
            return None                        # it stands in this very chat
    return Question(terms, span, last=not terms and span is None, ours=ours or earlier)


# "what did I still want to do?": answered from what stayed open (core/memory.py, threads)
_STILL_OPEN = re.compile("|".join((
    r"\b(?:what|which (?:things?|tasks?|questions?|points?)|anything|something|is there)\b.{0,40}\b(?:still open(?! (?:on|at|now|today|until|in|near)\b)|left open|unfinished|not finished|pending|loose ends?|(?:left|still) to (?:do|finish|decide|find out)|(?:i|we) (?:still (?:need|have|want|ought) to|(?:need|have) to still|haven'?t) (?:get done|do|done|finish(?:ed)?|take care of|sort out|see to))\b", r"\bopen threads?\b", r"\bloose ends\b",
    r"\bwhat (?:did|do) (?:i|we) still (?:have|need|want|mean)\b", r"\bwhat (?:have|did) (?:i|we) (?:not finish|n[eo]t finished|leave open|left open|forget to do|forgotten to do)\b", r"\bwhat was i (?:going|planning|meaning) to\b",
    r"\bo que\b.{0,30}\b(?:em aberto|pendente|por fazer|falta(?:va|ndo)?|faltou|ficou de)\b", r"\bo que (?:eu )?(?:ainda )?(?:queria|ia|tinha que|tenho que|preciso) (?:ainda )?(?:fazer|terminar|resolver|decidir)\b", r"\b(?:algo|alguma coisa|assuntos?|pendencias?)\b.{0,20}\b(?:em aberto|pendentes?)\b", r"\bpendencias?\b",
    r"\bo que (?:e que )?(?:eu )?ainda (?:preciso|quero|queria|ia|falta|tenho (?:que|de)) (?:eu )?\w+[aei]r\b", r"\bo que (?:e que )?(?:eu )?(?:preciso|quero|queria|ia|falta|tenho (?:que|de)) ainda \w+[aei]r\b")))
# "how was your week?", "what does your diary say?", "what do you think of our talks?": about the two of them (core/memory.py, diary)
_OUR_DAYS = re.compile("|".join((
    r"\byour (?:own )?(?:diary|journal)\b", r"\bhow (?:was|were|has|have|did) (?:your|our) (?:last )?(?:day|days|week|month|weekend|time together|talks?|chats?|conversations?)\b", r"\bhow (?:have|are) (?:we|you and (?:i|me)) (?:been |getting |doing )",
    r"\bwhat (?:do|did) you (?:think|make) (?:of|about) (?:me|us|(?:our|the) (?:talks?|chats?|conversations?|time)(?: together)?|working with me)\s*(?:$|[?.!,])", r"\bwhat (?:have you been|were you) (?:up to|doing|thinking)\b", r"\bwhat did you (?:enjoy|like|learn|get wrong)\b.{0,40}\b(?:today|yesterday|week|with me|together|our|us)\b",
    r"\b(?:seu|teu) diario\b", r"\bcomo (?:foi|foram|tem sido|anda|andam) (?:o |a |os |as )?(?:seu|sua|seus|suas|teu|tua|teus|tuas|nosso|nossa|nossos|nossas) (?:ultim[oa]s? )?(?:dias?|semana|mes|conversas?|papos?)\b",
    r"\bo que (?:voce|vc|tu) (?:acha|achou|pensa|achas|pensas) (?:de mim|da gente|de nos|(?:d?as|sobre as) nossas conversas|dos nossos papos)\b", r"\bo que (?:voce|vc) (?:tem feito|andou fazendo|aprendeu comigo)\b")))
_VIEW = re.compile(r"\b(?:what do you (?:think|recommend|suggest)|do you (?:still )?think|what(?:'s| is| was) your (?:opinion|view|take|advice|favou?rite)|your (?:opinion|view|take) on|would you (?:still )?(?:pick|choose|recommend|go for|take|say)|which (?:one )?(?:would|do) you"
                   r"|o que (?:voce|vc) (?:acha|recomenda|sugere)|(?:voce|vc) (?:ainda )?(?:acha|recomenda)|qual (?:e |foi )?(?:a )?(?:sua|tua) opiniao|(?:sua|tua) opiniao sobre|qual (?:voce|vc) (?:escolheria|prefere|recomenda))\b")


def asks_about_us(text: str) -> bool:
    return any((found := _OUR_DAYS.search(clock.bare(p).replace("\u2019", "'"))) is not None and (meant.asks(p) or "diar" in found[0]) for p in meant.parts(learn._own_words(str(text or "")[:LONGEST])) if len(p) <= 160)


def asks_a_view(text: str) -> bool:
    """Is Arnold asked what it holds of something ("what do you think of larch?")?"""
    return _VIEW.search(clock.bare(learn._own_words(str(text or "")[:LONGEST])).replace("\u2019", "'")) is not None


THREAD_DAYS = 30                               # something older is not brought up


def asks_what_is_open(text: str) -> bool:
    return any(_STILL_OPEN.search(clock.bare(p)) is not None and meant.asks(p) for p in meant.parts(learn._own_words(str(text or "")[:LONGEST])) if len(p) <= 160)


def still_open(store, without: str = "", most: int = 5) -> list[dict]:
    """What the owner still wanted to do and nobody closed, the newest first; not from the open chat, not from long ago."""
    since = _stamp(_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(days=THREAD_DAYS))
    return [t for t in store.threads(since) if t["conversation_id"] != without][:most]


def told_in(message: str) -> str:
    """What the owner tells in a message, without what they ask or order."""
    message = learn._own_words(message)
    return " ".join(p for p in meant.parts(message) if not meant.asks(p)) or meant.dictated(message)


def by_event(store, shares: dict[int, float], question: Optional[Question] = None, without: str = "") -> list[Exchange]:
    """The exchanges that were found by their meaning, the nearest first: not of the open chat, of the time that was named, and none that
    asked the same thing itself."""
    since, until = (_stamp(question.span.start), _stamp(question.span.end)) if question and question.span else ("", "")
    return [e for e in _read(store, dict(sorted(shares.items(), key=lambda x: -x[1]))) if e.conversation_id != without and since <= e.ts < (until or "9999") and asks(e.asked) is None]


def told(store, text: str, without: str = "") -> list[Exchange]:
    """What the owner told once and a question needs now, though it does not speak of an earlier talk ("what's my boat called?").
    Only what they said themselves counts, not what they asked. The bar is higher when the question is not about them."""
    own = meant.about_owner(text)
    terms = tuple(t for t in subject(text) if t not in _ASKS_A_NAME)
    if not terms:
        return []
    known = named(store, text, terms, without)
    if known or not own and len(terms) < 2:
        return known
    stems, out = {stem(t) for t in terms}, []
    for e in find(store, Question(terms, ours=False), without, 12, LEAST if own else SURE):
        if {stem(w) for w in _words(clock.bare(told_in(e.asked)))} & stems:
            out.append(e)
    return out[:3]


_NAME = r"[A-Z\u00c0-\u00dc][\w'-]+"
_CALLED = re.compile(rf"\b(?:[Mm]y|[Oo]ur|[Hh]is|[Hh]er|[Mm]eus?|[Mm]inhas?|[Nn]oss[oa]s?) (?:[a-z\u00e0-\u00ff-]+ ){{1,2}}({_NAME})|\b(?:called|named|name is|names are|named (?:it|him|her)|call (?:it|him|her)|chama(?:-se|da|do|dos|das|mos|m)?|nome [\u00e9e]) ({_NAME})(?:(?: and| e|,) ({_NAME}))?"
                     rf"|\b[a-z]+, ({_NAME}) (?:and|e) ({_NAME})\b")


def named(store, text: str, terms: tuple, without: str) -> list[Exchange]:
    """What the owner told about somebody or something they gave a name ("My sister Nora can't eat shellfish"), when a message has that
    name: "Nora is coming for dinner" says enough, though nothing else in it was ever said."""
    out = []
    for word in dict.fromkeys(re.findall(_NAME, text)):
        if clock.bare(word) not in terms or not store.places([clock.bare(word)], without=without):
            continue
        for e in find(store, Question((clock.bare(word),), ours=False), without, 12):
            names = {n for m in _CALLED.finditer(learn._own_words(e.asked)) for n in m.groups() if n}
            if word in names or any(word in x.asked and word in names for x in out):
                out.append(e)
    return list({e.event_id: e for e in out}.values())[:3]


def common(store, term: str) -> bool:
    """Was the word said so often that it tells nothing any more ("today", the name of the only project)?"""
    forms = [w for w in store.spoken_words(term[:3]) if stem(w) == stem(term)]
    return len(store.places(forms)) > max(5, store.exchanges() // 5)


def shares_a_name(text: str, said: str) -> bool:
    """Is somebody or something with a name of its own in both?"""
    names = {n for n in re.findall(_NAME, text) if clock.bare(n) in subject(text)}
    return any(re.search(rf"\b{re.escape(n)}\b", said) for n in names)


def _terms(plain: str, span: Optional[clock.Span]) -> tuple[str, ...]:
    if span is not None:
        plain = plain.replace(span.words, " ")
    return tuple(dict.fromkeys(w for w in _words(plain) if (len(w) > 2 or len(w) == 2 and re.search(r"\d", w)) and w not in _NOT_A_TERM))[:12]


def subject(text: str) -> tuple[str, ...]:
    """The words of a text that say what it is about."""
    return _terms(clock.bare(learn._own_words(str(text or "")[:LONGEST])).replace("\u2019", "'"), None)


def _stamp(moment: Optional[_dt.datetime]) -> str:
    return moment.astimezone(_dt.timezone.utc).replace(microsecond=0).isoformat() if moment else ""


def find(store, question: Question, without: str = "", most: int = 4, least: float = LEAST) -> list[Exchange]:
    """The exchanges that answer it, the best first; for a time without a subject the questions of its chats, in order."""
    since, until = (_stamp(question.span.start), _stamp(question.span.end)) if question.span else ("", "")
    if not question.terms:
        chats = store.talked(since, until, without, 1 if question.last else 4)
        return [e for ids in chats for e in _read(store, {i: 1.0 for i in (ids[-most:] if question.last else ids[:max(1, most // len(chats))])})]
    everything = max(1, store.exchanges())
    weights, places = {}, {}
    for term in {stem(t): t for t in question.terms}.items():
        forms = [w for w in store.spoken_words(term[1][:3]) if stem(w) == term[0]]
        places[term[0]] = store.places(forms, since, until, without)
        seen = places[term[0]] if not since else store.places(forms, without=without)
        weights[term[0]] = math.log(1 + everything / (len(seen) or 0.5))
    whole = sum(weights.values())
    share: dict[int, float] = {}
    chat_of = {ident: chat for found in places.values() for ident, chat in found}
    chats_of = {term: {chat for _i, chat in found} for term, found in places.items()}
    for ident, chat in chat_of.items():
        share[ident] = sum(w * (1.0 if (ident, chat) in places[t] else NEARBY if chat in chats_of[t] else 0.0) for t, w in weights.items()) / whole
    best = sorted((i for i, s in share.items() if s >= least), key=lambda i: (-round(share[i], 3), -i))[:most * 5]
    # "what did we decide about the kite?", asked before, holds the same words: the place itself comes first
    places_first = sorted(_read(store, {i: share[i] for i in best}), key=lambda e: asks(e.asked) is not None)[:most]
    found: dict[int, Exchange] = {}
    for one in places_first:
        found.setdefault(one.event_id, one)
        for after in _read(store, {one.following: share.get(one.following, 0.0)}):
            found.setdefault(after.event_id, after)
    return list(found.values())[:most]


def _read(store, shares: dict[int, float]) -> list[Exchange]:
    found = ((ident, store.exchange(ident)) for ident in shares)
    return [Exchange(ident, share=shares[ident], **row) for ident, row in found if row is not None]
