"""What is said about Arnold itself: which entries of the record a question is about, how deep the answer goes, what each
of the two minds is given, and which diagrams appear. No model is asked here.

``subject`` finds out whether a message is about Arnold, also when it only continues such a talk ("and in more detail?").
``for_core`` and ``for_cortex`` write the part of the prompt; ``views`` picks the diagrams; ``tour`` is the introduction for
somebody who has never heard of Arnold, written by hand so that it works with any model and with none.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Iterable, Sequence

from ..core import about
from ..visual.spec import VisualError
from . import anatomy, entries, sections
from .library import Library, terms
from .model import KINDS, Entry

log = logging.getLogger(__name__)

SIMPLE, NORMAL, DEEP = "simple", "normal", "deep"
CORE_ROOM, CORTEX_ROOM = 5500, 1100                      # characters of the prompt

_SIMPLE = re.compile(
    r"\b(?:simpl(?:e|er|y)|plain (?:english|words|language)|layman|beginner|five[- ]year|like i'?m (?:five|5|ten|10)|(?:a|my|your) (?:child|kid|grand\w+|mother|mom|father|dad|neighbou?r)|"
    r"(?:not|isn'?t|aren'?t) (?:an? |very |so )?(?:devs?|developers?|programmers?|engineers?|technical|experts?)|n[aã]o (?:[eé]|s[aã]o|sou|seja\w*) (?:um |uma )?(?:devs?|desenvolvedor\w*|programador\w*|t[eé]cnic\w+)|"
    r"never (?:heard|seen|used|met)|unaware|(?:a|total|complete) stranger|non[- ]technical|no jargon|dumb it down|"
    r"simples|de forma f[aá]cil|leig[oa]|crian[cç]a|av[oóô]|m[aã]e|sem jarg[aã]o|nunca (?:ouviu|viu|usou))\b", re.I)
_DEEP = re.compile(
    r"\b(?:technical\w*|in(?:[- ]| more | great | full )?(?:depth|detail)|more detail\w*|details|deep(?:er|ly)?|under the hood|implementation|source code|which files?|engineer\w*|internals?|exactly how|how exactly|"
    r"t[eé]cnic[oa]\w*|em detalhes?|mais detalhes?|a fundo|profund\w+|por baixo dos panos|c[oó]digo[- ]fonte)\b", re.I)
_DISCUSS = re.compile(
    r"\b(?:what would you (?:change|improve|do differently)|(?:would|could|should) you (?:improve|change)|propos\w*|suggest\w*|your opinion|do you think|weak(?:ness\w*|est| spots?| points?)|criticis\w*|critici[sz]e|discuss\w*|debate|"
    r"flaws?|let'?s talk about your|ask me (?:a|some|any)?\s*questions?|what(?:'s| is) wrong with|trade-?offs?|"
    r"o que voc[eê] (?:mudaria|melhoraria|acha)|proponha|proposta|sugest\w+|sugira|fraquezas?|pontos? fracos?|discut\w+|sua opini[aã]o|me (?:pergunte|fa[cç]a perguntas))\b", re.I)
_CHANGES = re.compile(r"\b(?:updates?|changes?|changed|changelog|versions?|releases?|what'?s new|new in|latest|newest|recent\w*|improve(?:d|ments?)|upgrades?|fix(?:es|ed)|atualiza\w*|mudan[cç]as|mudou|vers[aãoõ]\w*|novidades?|melhori\w+)\b", re.I)
_STORY = re.compile(r"\b(?:history|story|timeline|milestones?|evol\w+|journey|how did you (?:start|begin|come)|came to be|biograph\w*|development|progress|so far|since the beginning|hist[oó]ria|linha do tempo|trajet[oó]ria|desenvolvimento|evolu\w+)\b", re.I)
_ORIGIN = re.compile(r"\b(?:first (?:version|idea|sketch|day)|origin\w*|(?:how|when|where) (?:did|were) you (?:start|begin|born|made|created)|before 0\.0?1|beginning|in the past|primeira vers[aã]o|origem|come[cç]o|quando voc[eê] (?:nasceu|foi criad\w+))\b", re.I)
_BUILT = re.compile(r"\b(?:architecture|how (?:do|are|were) you (?:work|built|made|structured|put together)|how you (?:work|are built|function)|your (?:parts|components|structure|insides?|anatomy)|inside you|arquitetura|como voc[eê] (?:funciona|[eé] feit\w+)|"
                    r"(?:suas|tuas) partes|por dentro)\b", re.I)
_NEXT = re.compile(r"\b(?:road ?map|next (?:stages?|steps?|phase|version)|what(?:'s| is| comes) next|future|plans?|planned|coming|not (?:yet )?(?:done|built)|pr[oó]xim\w+|futuro|planos?|roteiro)\b", re.I)
_LEFT = re.compile(r"\b(?:deprecat\w*|retired?|abandon\w*|(?:stop|stopped|gave up) using|no longer|used to|thrown? away|left behind|removed|obsolete|replaced|dead ends?|failed (?:ideas?|attempts?)|aposentad\w+|abandonad\w+|deixou de|descartad\w+|substitu[ií]d\w+)\b", re.I)
_WHY = re.compile(r"\b(?:why (?:did|do|are|were|is|was|have|don'?t|can'?t|not)|decisions?|decided?|reasons?|reasoning behind|chose|choices?|instead of|por ?qu[eê]|decis[aãoõ]\w*|decidiu|escolh\w+|raz[aãoõ]\w*)\b", re.I)
_SIZE = re.compile(r"\b(?:how (?:big|large) are you|lines of code|how many (?:lines|tests|versions|files)|in numbers|statistics about you|linhas de c[oó]digo|quantos testes|em n[uú]meros)\b", re.I)
_WHO = re.compile(r"\b(?:who|what) (?:exactly )?(?:are you|is arnold)\b|\b(?:about|explain|describe|introduce|present) (?:yourself|arnold)\b|\b(?:quem|o que) (?:[eé] voc[eê]|voc[eê] [eé])\b|\bapresente-se\b|\bsobre voc[eê]\b|\bse apresente\b", re.I)
_VERSION = re.compile(r"(?<![\d.])v?0\.(\d{1,3})(?![\d.%])", re.I)
_BEFORE = re.compile(r"\b0\.0\.1\b|\bpre-?history\b|\bbefore (?:the )?first version\b", re.I)

# a message that only goes on about the thing before: short, and with no subject of its own that is not Arnold's
_GO_ON = re.compile(
    r"^\W*(?:(?:and|but|so|ok(?:ay)?|cool|nice|great|wow|yes|sure|please|e|mas|legal|sim)\W+){0,3}(?:"
    r"why\b|how (?:so|come|does (?:it|that|this))|what about\b|and (?:the|your)\b|tell me more|(?:some )?more\b|go on|continue|explain (?:it|that|this|more|again|further)|(?:in|with) (?:more )?(?:simple|simpler|plain|technical|detail|depth)|"
    r"(?:in )?(?:more |greater )?(?:detail|depth)|simpler|shorter|(?:can|could) you (?:explain|show|draw) (?:it|that|this|more)|show (?:me )?(?:it|that|this|more)|draw (?:it|that|this)|what does (?:it|that) mean|really\b|an example|"
    r"por ?qu[eê]\b|como assim|e (?:o|a|os|as|sua|seu)\b|conta mais|mais\b|continue|explica\w* (?:isso|melhor|mais|de novo)|mostr\w+ (?:isso|mais)|mais (?:simples|t[eé]cnico|detalhes))", re.I)

_INTRO = re.compile(
    r"\b(?:introduce|present) yourself\b|\btour of yourself\b|\b(?:explain|describe) (?:yourself|what you are|who you are)\s+(?:to|for|as if)\b|\btell (?:my|a|this|our)\b[^.?!]{0,40}\b(?:who|what) you are\b|"
    r"\bapresente-se\b|\bse apresente\b|\bexplique (?:quem|o que) (?:voc[eê] [eé]|[eé] voc[eê])\s+(?:para|a|como se)\b", re.I)


# a question put to Arnold that names none of the usual words: it is about Arnold when the record knows every word of it
# ("why do you use two models?"), and about the world when it does not ("why do you use yeast in bread?")
_ASKED_OF = re.compile(r"\b(?:how|why|when|since when)\s+(?:do|does|did|don'?t|can'?t|are|were|is|have|has)\s+(?:you|arnold)\b(?!\s+(?:know|think|feel|say|mean)\b)|"
                       r"\b(?:do|did|are|have) you (?:still |ever |really )?(?:use|using|used|have|run|running|store|storing|keep|send|sending)\b|\b(?:por ?qu[eê]|como|quando)\s+voc[eê]\b", re.I)


# parts with a name of their own, asked about without a "you" ("where does Laya fit?")
_PART_NAMED = re.compile(r"\b(?:laya|brainstem reflex|entorhinal cortex|(?:the|your|o|seu) (?:decision model|search model|modelo de (?:decisão|busca))|(?:the|your) (?:small|big) mind|(?:the |your )?two[- ]minds?(?: thing)?|(?:a|sua) mente (?:pequena|grande))\b", re.I)
_PART_ASKED = re.compile(r"^\W*(?:(?:and|so|ok(?:ay)?|but|no|well|e|mas|n[aã]o)\W+)?(?:i(?:'m| am) (?:talking|asking) about|i (?:mean|meant)|(?:estou )?(?:falando|perguntando) d[eo]|where|what|how|why|who|when|explain|describe|tell me|show me|onde|o que|como|por ?qu[eê]|quem|quando|explique|fale|mostre|qual)\b", re.I)
# to whom it shall be told says nothing of what is asked: "... explain it to someone who is not a developer" made the decision model a stranger's (2026-12-31)
_TO_WHOM = re.compile(r"(?:\b(?:please|\w*member to|don'?t forget to|can you|could you|and|but|por favor|lembre-se de)\s+)*(?:\b(?:reply|answer|respond|explain|describe|tell|say|expli(?:que|ca)|responda|conte)\b\s*)?"
                      r"(?:\b(?:it|this|that|me|isso)\b\s*)*\b(?:to|for|para|pra)\s+(?:someone|somebody|anyone|people|a (?:person|friend)|algu[eé]m|pessoas|quem)\b[^.?!\n]*", re.I)
_IN_YOU = re.compile(r"\b(?:which|what) (?:part|piece|module|model)s? (?:of|in|inside) (?:you|arnold)\b|\b(?:qual|que) (?:parte|modelo) (?:de|em) voc[eê]\b", re.I)
_IN_HERE = re.compile(r"^\W*how (?:does|do) (.{3,40}?) works? (?:in |around )?here\W*$|^\W*how (.{3,40}?) works? (?:in |around )?here\W*$", re.I)
_PART_TALK = frozenset("fit fits role job purpose part does used use uses run runs entra papel serve usa exactly system architecture arquitetura".split())


@lru_cache(maxsize=1)
def _known_words() -> tuple[frozenset, ...]:
    """The words that lead to each part, decision, thing left behind and thing ahead."""
    return tuple(frozenset(w[:6] for w in terms_all(e.title + " " + e.words)) for e in entries.every() if e.kind in ("part", "decision", "retired", "next", "idea"))


def terms_all(text: str) -> list[str]:
    return [w for w in re.findall(r"[^\W_]+(?:\.\d+)?", text.lower()) if len(w) > 2]


def _own_question(text: str) -> bool:
    if len(text.split()) > 16 or not _ASKED_OF.search(text.replace("\u2019", "'")):
        return False
    asked = [w[:6] for w in terms(_ASKED_OF.sub(" ", text)) if w not in ("use", "using", "used", "two", "run", "store", "keep")]
    return bool(asked) and any(all(w in known for w in asked) for known in _known_words())


def _names_a_part(text: str) -> bool:
    """Is it a question about one of its parts by name, and about nothing beside it ("Laya and her dog")?"""
    text = _TO_WHOM.sub(" ", text)
    here = _IN_HERE.search(text)
    if here:
        asked = terms(here[1] or here[2])
        return bool(asked) and any(all(w[:6] in known for w in asked) for known in _known_words())
    if _IN_YOU.search(text):
        return True
    if not (_PART_ASKED.search(text) and _PART_NAMED.search(text)):
        return False
    rest = [w for w in terms(_PART_NAMED.sub(" ", _PART_ASKED.sub(" ", text))) if w not in _PART_TALK]
    return not rest or any(all(w[:6] in known for w in rest) for known in _known_words())


def of_arnold(text: str) -> bool:
    """Is the message, by itself, about Arnold?"""
    from . import news

    return bool(about.about_me(text) or _INTRO.search(text or "") or _own_question(text or "") or _names_a_part(text or "") or news.asked(text))


def subject(text: str, earlier: Sequence[str] = ()) -> str:
    """What the message is about when it is about Arnold: the message itself, with the earlier one it continues ("" when it
    is about something else). ``earlier``: the user's messages before it, the newest last."""
    text = (text or "").strip()
    if of_arnold(text):
        return text
    if len(text.split()) > 12 or not (_GO_ON.search(text) or about.FOLLOW_UP.search(text)):
        return ""
    for past in list(earlier)[::-1][:4]:
        if of_arnold(past):
            return f"{past.strip()}\n{text}"
        if len(past.split()) > 12 or not (_GO_ON.search(past) or about.FOLLOW_UP.search(past)):
            return ""
    return ""


def depth(text: str) -> str:
    """How deep the answer should go. The newest line of a talk decides ("... \\n simpler, please")."""
    for line in (text or "").splitlines()[::-1]:
        if _SIMPLE.search(line):
            return SIMPLE
        if _DEEP.search(line):
            return DEEP
    return SIMPLE if _INTRO.search(text or "") else NORMAL


@dataclass
class Found:
    entries: list[Entry] = field(default_factory=list)
    discuss: bool = False                                 # an exchange about the design: take a side, ask something
    versions: list[str] = field(default_factory=list)     # named in the question
    whole: str = ""                                       # "story", "built", "next": a picture of the whole goes with it


def _versions_in(text: str) -> list[str]:
    known = {v for v, _d, _n in about.CHANGELOG}
    out = []
    for m in _VERSION.finditer(text or ""):
        ver = f"0.{int(m.group(1)):02d}" if len(m.group(1)) >= 2 or m.group(1).startswith("0") else f"0.{m.group(1)}0"
        if ver in known and ver not in out:
            out.append(ver)
    return out


def find(text: str, library: Library, most: int = 4) -> Found:
    """The entries a question about Arnold is about, the most fitting first."""
    text = text or ""
    known = entries.by_id()
    out = Found(discuss=bool(_DISCUSS.search(text)), versions=_versions_in(text))
    chosen: list[Entry] = []

    def take(*ids: str) -> None:
        chosen.extend(known[i] for i in ids if i in known and known[i] not in chosen)

    for ver in out.versions[:2]:
        take(f"version.{ver}")
    hits = library.search(text, limit=16)
    changes, named = bool(_CHANGES.search(text)), terms(_without_cues(text))
    low = f" {re.sub(r'[^\w.]+', ' ', text.lower())} "
    by_name = [e for e in entries.every() if len(e.title) > 5 and f" {re.sub(r'[^\w.]+', ' ', e.title.lower()).strip()} " in low]
    take(*(e.id for e in sorted(by_name, key=lambda e: -len(e.title))))       # called by its own name
    for ids in (ids for cue, ids in _NAMED if cue.search(text)):
        take(*ids)
    if _BEFORE.search(text) or _ORIGIN.search(text):
        out.whole = "story"
        take("chapter.sketch", "chapter.audit")
    if _SIZE.search(text):
        take("scope.numbers")
    if _NEXT.search(text) and not out.versions:
        out.whole = out.whole or "next"
        if not named:
            take("next.phase-one", "next.recall", "next.time")
    if out.discuss and not named:
        take("idea.calibrate", "idea.divide-chat", "part.chat")
    if _WHO.search(text) or _INTRO.search(text):
        take("scope.what")
    if _BUILT.search(text) and not named:
        out.whole = out.whole or "built"
        take("scope.what", "part.chat", "decision.four-things", "decision.owned-processes")
    if _STORY.search(text) and not named and not out.versions:
        out.whole = "story"
        take(*(e.id for e in entries.of_kind("chapter")[::-1][:3]))
    if changes and not named and not out.versions:
        take(f"version.{about.VERSION}", entries.chapter_of(about.VERSION))
    favour = {"decision": 1.35 if _WHY.search(text) else 1.0, "retired": 1.5 if _LEFT.search(text) else 0.8, "version": 1.0 if changes or out.versions else 0.5,
              "next": 1.4 if _NEXT.search(text) else 0.7, "idea": 1.7 if out.discuss else 0.55, "chapter": 1.0 if _STORY.search(text) or changes else 0.8, "part": 1.15}
    ranked = sorted(((score * favour.get(e.kind, 1.0), e) for e, score in hits), key=lambda x: -x[0])
    if ranked and named:
        own = {e.id: _called(e, named) for _s, e in ranked}           # its own name beats a word in passing
        ranked = sorted(((score * (1 + own[e.id]), e) for score, e in ranked), key=lambda x: -x[0])
        best = ranked[0][0]
        take(*(e.id for score, e in ranked if score >= 0.45 * best))
    if _LEFT.search(text) and not chosen:
        take(*(e.id for e in entries.of_kind("retired")[:4]))
    if _WHY.search(text) and not chosen:
        take("decision.four-things", "decision.data-not-code", "decision.first-take")
    if not chosen:
        take("scope.what", "part.chat")
    out.entries = chosen[:most]
    return out


# questions whose words are too common, or too much their own, for a search
_NAMED = (
    (re.compile(r"\b(?:laya|brainstem reflex|decision model|modelo de decis[a\u00e3]o)\b", re.I), ("part.reflex", "decision.two-speeds")),
    (re.compile(r"\b(?:entorhinal|search model|modelo de busca|(?:finds?|found|search\w*|ach\w+|encontr\w+|busc\w+) (?:\w+ ){0,3}(?:by (?:its |their )?meaning|pelo (?:sentido|significado)))\b", re.I), ("version.0.114", "part.memory")),
    (re.compile(r"\blet me (?:think|see)\b|\bfillers?\b|\bcountdown\b|\b(?:stop(?:ped)?|quit) saying\b|\bfirst (?:take|guess|reaction)\b|\benrola\w+\b", re.I), ("retired.fillers", "decision.first-take")),
    (re.compile(r"\b(?:two|2|dois|duas|small|second|other|several|more than one) (?:\w+ )?(?:models?|minds?|modelos?|mentes?)\b|\bbicameral\b", re.I), ("decision.second-mind", "part.cortex", "chapter.minds")),
    (re.compile(r"\b(?:run|write|execute|rodar|executar) (?:code|programs?|scripts?|c[oó]digo)\b", re.I), ("decision.data-not-code",)),
    (re.compile(r"\b(?:my|meus?|minhas?) (?:data|privacy|information|conversations?|secrets?|files|dados|informa\w+|conversas?|segredos?|arquivos)\b|\bprivacy\b|\bprivacidade\b", re.I), ("scope.privacy", "part.vault", "decision.local-first")),
    (re.compile(r"\b(?:our|old|past|previous|earlier|nossas|antigas) (?:\w+ )?(?:conversations?|chats?|talks?|conversas?)\b", re.I), ("next.recall", "part.memory")),
)


def _called(e: Entry, named: Sequence[str]) -> float:
    """How much of an entry's name the question says (0 to 1.5)."""
    title = [w[:5] for w in terms(e.title)]
    hit = sum(w[:5] in title for w in named)
    return 1.5 * hit / max(len(title), len(named)) if title and hit else 0.0


_CUES = (_SIMPLE, _DEEP, _DISCUSS, _CHANGES, _STORY, _ORIGIN, _BUILT, _NEXT, _LEFT, _WHY, _SIZE, _WHO, _VERSION, _BEFORE, _INTRO)
_PLAIN_WORDS = frozenset("""ever yet today now last first time times day days week year years old good best better big biggest main important interesting favourite favorite everything anything something nothing someone somebody
people person user owner developer computer model models ai assistant program app software thing idea ideas part parts own whole entire past future number numbers list full complete call called compare compared difference different
between mean means example examples since new technology technologies tool tools tecnologia tecnologias much person last work works working use used using melhor maior principal tudo nada algo alguém pessoa pessoas programa modelo modelos parte partes lista completo diferença entre exemplo""".split())


def _without_cues(text: str) -> str:
    """The question without the words that only say how it is asked; what is left names a subject, or nothing does."""
    for cue in _CUES:
        text = cue.sub(" ", text)
    return " ".join(w for w in text.split() if re.sub(r"\W", "", w).lower() not in _PLAIN_WORDS)


# -- what a model is told --------------------------------------------------------------------------------------------------
_HOW = {
    SIMPLE: "The listener knows nothing about you and perhaps little about computers. Say what a thing does before you say what it is called, use one everyday comparison, no jargon and no version numbers, and keep it short.",
    NORMAL: "Start in plain words, add one or two concrete details, and offer to go deeper if they like.",
    DEEP: "The listener wants it in technical depth: name the modules, numbers and limits given here, and how the parts work together.",
}
_ARGUE = ("This is a talk about your own design with the person who builds you. Take a side, name the strongest argument against it, propose at most one thing, and do not flatter.")


def _entry_text(e: Entry, how: str, room: int) -> str:
    kind = KINDS[e.kind][0]
    when = ", ".join(x for x in (e.version if e.version not in ("", "0", "0.0") else "", e.date) if x)
    head = f"## {kind}: {e.title}" + (f" ({when})" if when else "")
    body = [e.short, e.deep or e.plain] if how == DEEP else [e.short, e.plain]
    if how == NORMAL and e.deep:
        body.append("In detail: " + _cut(e.deep.replace("\n", " "), 320))
    if how != SIMPLE:
        body += [f"Before: {e.before}" if e.before else "", f"Why: {e.why}" if e.why else "", f"Cost: {e.cost}" if e.cost else ""]
    if how == DEEP and e.files:
        body.append("Files: " + ", ".join(e.files))
    text = "\n".join(x for x in body if x)
    if len(text) > room:
        text = _cut(text, room)
    return f"{head}\n{text}"


def _cut(text: str, room: int) -> str:
    """Whole sentences, as many as fit."""
    cut = text[:room]
    end = max(cut.rfind(". "), cut.rfind(".\n"), cut.rfind("\n- "))
    return (cut[:end + 1] if end > room // 3 else cut.rsplit(" ", 1)[0] + "\u2026").rstrip()


def for_core(text: str, library: Library, room: int = CORE_ROOM) -> str:
    """The part of the prompt for the big mind. ``text``: what ``subject`` returned."""
    how, found = depth(text), find(text, library)
    lines = ["From Arnold Updates, your own record of your development. It is yours: speak from it as \"I\", in your own words, and say you have no note of it when something is not there. " + _HOW[how]
             + (" " + _ARGUE if found.discuss else "")]
    left = room - len(lines[0]) - 200
    section = sections.asked(text.splitlines()[-1] if text else "")
    if section:                                           # "your latest UI improvements": those of the section, over the versions
        lines.append(sections.told(section, left * 2 // 3))
        left -= len(lines[-1]) + 2
    for n, e in enumerate(found.entries):
        share = left // max(1, len(found.entries) - n)
        if share < 220:
            break
        piece = _entry_text(e, how, share - 80)
        lines.append(piece)
        left -= len(piece) + 2
    more = [entries.by_id()[i].title for e in found.entries[:2] for i in e.see if i in entries.by_id() and entries.by_id()[i] not in found.entries]
    if more:
        lines.append("Also in your record, if they ask: " + "; ".join(dict.fromkeys(more[:5])) + ".")
    if found.discuss:
        ideas = [e for e in found.entries if e.ask] or [e for e in entries.of_kind("idea") + entries.of_kind("decision") if e.ask]
        question = library.next_question(ideas)
        if question:
            lines.append(f"A question you would like answered yourself; end with it if it fits: {question}")
    return "\n\n".join(lines)


def for_cortex(text: str, library: Library, room: int = CORTEX_ROOM) -> str:
    """One or two entries in plain words for the small mind, which keeps them only for this turn."""
    found = find(text, library, 2)
    out, left = [], room
    for e in found.entries:
        piece = _cut((e.short or e.plain).replace("\n", " "), min(left, 620))
        if len(piece) > left or left < 160:
            break
        out.append(f"{e.title}: {piece}")
        left -= len(out[-1])
    return "\n".join(out)


# -- the diagrams ----------------------------------------------------------------------------------------------------------
def views(text: str, library: Library, most: int = 3, shown: Iterable[str] = ()) -> list[dict]:
    """The visuals that go with a question about Arnold, best first; made here, never by a model. ``shown``: titles that
    are left out, because the conversation has them already."""
    from . import ahead, story

    found = find(text, library)
    makers = []
    section = sections.asked(text.splitlines()[-1] if text else "")
    if section and sections.timeline(section) is not None:
        makers += [lambda: sections.timeline(section), sections.chart]
    if len(found.versions) >= 2:                          # two versions compared: Arnold then and Arnold later
        makers += [lambda v=v: anatomy.at(v) for v in sorted(found.versions[:2], key=anatomy.key)]
    if found.whole == "story":
        makers.append(story.timeline)
    elif found.whole == "built":
        makers.append(ahead.now)
    for n in range(2):                                    # the first visual of each entry, then the second ones
        makers += [e.draw[n] for e in found.entries if len(e.draw) > n and not (len(found.versions) >= 2 and e.kind == "version")]
    out: list[dict] = []
    shown = set(shown)
    for make in makers:
        if len(out) >= most:
            break
        try:
            spec = make()
        except (VisualError, KeyError, ValueError) as exc:     # a diagram that does not fit is left out, never the answer
            log.warning("a diagram of the record could not be made: %s", exc)
            continue
        if spec["title"] not in shown and all(spec["title"] != v["title"] for v in out):
            out.append(spec)
    return out


# -- the introduction ------------------------------------------------------------------------------------------------------
_TOUR = {
    "en": ((0, "Hello. I'm Arnold. I live on this computer, not on a server somewhere, and I can talk, listen and draw. "),
           (0, "When you ask me something, a small, quick mind gives you its first guess, and a big, careful one works out the real answer and puts the guess right where it was wrong. "),
           (1, "What you tell me stays on this machine. The internet comes into it only if you switch on web search, or pick an online model yourself. "),
           (2, "I can explain things, turn them into experiments you can touch, remember what you ask me to remember, and do small jobs on websites while you watch. "),
           (2, "I keep what you tell me and look things up in our earlier conversations. I can't act on my own, and I am sometimes wrong. When I guess, I try to say so. "),
           (3, "I'm also rather young. The first sketch is from October 2026. Since then I have been rebuilt, given a voice, taught to draw, and taught some manners. "),
           (3, "Pick anything you see here and ask me about it, as simply or as technically as you like.")),
    "pt": ((0, "Olá. Eu sou o Arnold. Eu moro neste computador, não em um servidor por aí, e sei conversar, ouvir e desenhar. "),
           (0, "Quando você me pergunta algo, uma mente pequena e rápida dá o primeiro palpite, e uma grande e cuidadosa trabalha na resposta de verdade e corrige o palpite onde ele errou. "),
           (1, "O que você me conta fica nesta máquina. A internet só entra na história se você ligar a pesquisa na web ou escolher um modelo online. "),
           (2, "Eu explico coisas, transformo ideias em experimentos que você pode tocar, lembro do que você me pede para lembrar e faço pequenas tarefas em sites enquanto você assiste. "),
           (2, "Eu guardo o que você me conta e procuro nas nossas conversas antigas. Não ajo sozinho, e às vezes erro. Quando estou chutando, procuro avisar. "),
           (3, "Também sou bem novo. O primeiro rascunho é de outubro de 2026. De lá para cá fui reconstruído, ganhei voz, aprendi a desenhar e aprendi bons modos. "),
           (3, "Escolha qualquer coisa que você vê aqui e me pergunte, do jeito mais simples ou mais técnico que quiser.")),
}


def wants_tour(text: str) -> bool:
    """"Introduce yourself", "explain yourself to somebody who has never heard of you"."""
    return bool(_INTRO.search(text or ""))


def tour(portuguese: bool = False) -> tuple[dict, str, list[dict]]:
    """(the set of views, the words, the beats): Arnold introduces itself to somebody who knows nothing of it."""
    from ..visual import sets
    from . import story

    panels = [*story.SCOPE[0].visuals, about.visual_spec("what can you do and what can't you do, your abilities"), story.timeline()]
    said, beats, at = "", [], -1
    for panel, words in _TOUR["pt" if portuguese else "en"]:
        if panel != at:
            beats.append({"at": len(said), "panel": panel})
            at = panel
        said += words
    return sets.combine(panels), said.strip(), beats


def answer(text: str, library: Library, portuguese: bool = False) -> str:
    """An answer without any model: the entry that fits best, in its own words."""
    how, found = depth(text), find(text, library, 2)
    lead = {True: "Nenhum modelo está carregado, então leio direto do meu registro (em inglês).\n\n", False: ""}[portuguese]
    out = []
    for e in found.entries[:1 if how != DEEP else 2]:
        body = e.deep or e.plain if how == DEEP else e.plain
        body = f"{e.short}\n\n{body}" if e.short else body
        out.append(f"**{e.title}**\n\n{body}" + (f"\n\n{e.why}" if e.why and how != SIMPLE else ""))
    return lead + "\n\n".join(out)
