"""What is new in Arnold, read from its own record and said at once, without a model.

"Show me the updates" used to reach the big model with two headlines cut in half, so it said that it had no details; "since our last
session" was taken for a question about old talks. Here the message is recognized (``asked``), the versions since the last talk are counted
(``MemoryStore.version_before``), and the words and pictures of the Updates page answer (``reply``): one line for each version, the one that
matters most in full. Any of them can be picked and is told the same way. What is asked after that goes to the big model with the entry.
"""
from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass, field
from typing import Optional

from ..core import about, clock
from ..core.spelling import one_off
from ..visual import sets
from ..visual.data import looks_portuguese
from ..visual.spec import VisualError
from . import entries, sections, speak
from .model import Entry

MOST = 8                                                  # versions named in one answer


def _plain(text: str) -> str:
    return clock.bare(text).replace("'", "")


# A message asks for the news when it has a word for them and no word of any other matter: "the updates on the election", "what changed in
# my note" have one. (Patterns of whole sentences had found 15 of 46 ways to ask.)
_NEWS = re.compile(r"\b(?:updates|upgrades|changelog|release notes|what'?s new|what is new|what has been new|anything new|new (?:features?|versions?|abilities)|(?:latest|newest|recent|last) (?:\w+ )?(?:versions|releases)|"
                   r"novidades|atualiza[c\u00e7][o\u00f5]es|(?:h\u00e1|tem) de novo|(?:novas|[u\u00fa]ltimas) (?:vers[o\u00f5]es|fun[c\u00e7][o\u00f5]es))\b", re.I)
_MAYBE = re.compile(r"\b(?:changed|changes|improvements?|improved|updated|upgraded|versions|releases|different|new|news|did \w+ change|mudou|mudan[c\u00e7]as|melhorias|melhorou|atualizad[oa]|vers[o\u00f5]es)\b", re.I)     # also of a file or the world
_ITS = re.compile(r"\b(?:you|your|yourself|arnold'?s?|voc\u00ea|suas?|seus?)\b|\b(?:since|desde)\b.*\b(?:we|our|session|last time|talk\w*|spoke|chat\w*|nossa|conversa\w*|sess\u00e3o|[u\u00fa]ltima vez|version|0\.\d{1,3})\b", re.I)
# one of them: "show me the update". The word is a verb as well ("can you update my notes?") and stands for a friend's news, so it needs its article, and nothing of the owner's beside it
_ONE = re.compile(r"\b(?:the|this|that|your|an?|any|a|o|esta|essa|sua|uma|alguma)(?: (?:new|nova|whole|arnold))? (?:update|upgrade|release|atualiza[c\u00e7][a\u00e3]o)\b|^\W*(?:new|arnold) update\W*$", re.I)
_THANKS = re.compile(r"\b(?:thanks|obrigad[oa]|ok|okay|i|we|eu)\b(?! (?:would|want|like|quero|queria))", re.I)
_NEWEST = re.compile(r"\b(?:latest|newest|last|most recent|[u\u00fa]ltima|mais (?:nova|recente)) (?:update|version|release|upgrade|atualiza[c\u00e7][a\u00e3]o|vers[a\u00e3]o)\b", re.I)
_ABLE_NOW = re.compile(r"\bwhat(?: can)? (?:you|arnold)(?: can)? (?:now )?do\b.{0,24}\bthat (?:you|it) (?:could(?: not|n'?t)|were(?: not|n'?t) able to)\b|\bo que voc\u00ea (?:j\u00e1 )?(?:faz|consegue|sabe)\b.{0,20}\bque n\u00e3o (?:fazia|conseguia|sabia)\b", re.I)
_TIME = r"since|last|previous|yesterday|today|lately|recently|now|week|weeks|month|day|days|few|session|time|talk|talked|spoke|spoken|chat|chatted|conversation|met|visit|before|desde|ultima|ultimo|ontem|hoje|agora|semana|mes|dia|dias|sessao|conversa|vez|antes|passada"
PLAIN = frozenset(_plain(re.sub(r"[|\s]+", " ", _TIME + """ show tell explain list give describe see know read summarize summarise present walk go through over look at hear want would like love
    can could will please hi hello hey ok okay so well and then also but yes thanks me us to i we our my about all of the a an your yours you yourself arnold arnolds those these that this any every everything there their
    what whats which who is are was were did do does have has had been get got getting receive received come came make made bring brought they he she it its in with on by from for up
    new newest latest recent most important updates update updated upgrades upgrade upgraded versions version releases release notes changelog change changes changed improvements improvement improved features feature abilities different news anything
    detail details depth full more great greater short briefly visually pictures diagrams visuals again everything exactly
    mostre mostra mostrar conte conta contar explique explica explicar liste diga fale falar descreva resuma quais qual quero ver pode poderia por favor oi ola e entao me nos sobre as os o a um uma suas seus sua seu voce todas todos essas esses estas
    que sao foram foi houve ha de do da dos das no na nos nas em com para pra mim tem algo alguma coisa veio vieram mudou mudaram mudancas melhorias melhorou novo nova novos novas novidades atualizacao atualizacoes atualizado versao versoes funcoes ultimas ultimos recentes recente mais detalhes imagens tudo""")).split())
_MINE = re.compile(r"\b(?:i|we) (?:have|had|did|made|got|updated|changed|upgraded|improved)\b|\bmy (?:updates?|changes?|versions?)\b|\b(?:so|all|very|looks?) new\b", re.I)


@dataclass(frozen=True)
class Asked:
    """``version``: this one only; "" for what is new."""
    version: str = ""


@dataclass
class Told:
    words: str
    spec: Optional[dict]
    main: str = ""                                        # the version told in full
    picks: dict = field(default_factory=dict)             # the others, to be told with a click (``chat._say_at_once``)


def words_of(text: str) -> list[str]:
    """The words of a message, without accents, in small letters, and without the numbers of versions."""
    return re.findall(r"[^\W\d_]+", _plain(speak._VERSION.sub(" ", text)))


def respelled(text: str, known: frozenset) -> str:
    """The message with a slip of the fingers put right ("lastest updats"): a word nobody knows that is one letter away from one that is known here."""
    def right(m: re.Match) -> str:
        w = _plain(m[0])
        if len(w) < 6 or w in known:
            return m[0]
        near = [k for k in known if k[0] == w[0] and abs(len(k) - len(w)) <= 1 and one_off(w, k)]
        return max(near, key=lambda k: (k == "updates", len(k))) if near else m[0]
    return re.sub(r"(?<!['\w])[^\W\d_]+(?!['\w])", right, text)


def asked(text: str) -> Optional[Asked]:
    """Does the message want what is new in Arnold, or what one version brought? A question about one matter ("your latest changes to
    the eye"), or why something was done, is for the big model."""
    text = " ".join((text or "").replace("\u2019", "'").split())
    if not text or len(text) > 160:
        return None
    text = respelled(text, PLAIN)
    if _ABLE_NOW.search(text):
        return Asked()
    numbers = speak._VERSION.findall(text)
    words = words_of(text)
    if any(w not in PLAIN and w != "v" for w in words) or re.search(r"\d", speak._VERSION.sub(" ", text)) or _MINE.search(text):
        return None
    after = re.search(r"\b(?:since|from|after|desde)\b[^.?!]{0,16}?0\.\d", text, re.I)
    if numbers and not after:
        known = speak._versions_in(text)
        sure = len(words) > 1 or words in (["version"], ["versao"], ["v"]) or len(numbers[0]) == 3         # ("0.99?" may be any number)
        return Asked(known[0]) if len(numbers) == len(known) == 1 and sure else None
    if _NEWEST.search(text):
        return Asked(about.VERSION)
    if _NEWS.search(text) and not (re.search(r"\b(?:today|hoje)\b", text, re.I) and not _ITS.search(text)):
        return Asked()
    if _ONE.search(text) and not _THANKS.search(text) and not re.search(r"\b(?:my|our|notes|meus?|minhas?|news)\b", text, re.I):
        return Asked()
    return Asked() if _MAYBE.search(text) and _ITS.search(text) else None


_NTH = {w: n for n, words in enumerate(("first 1st primeir[oa]", "second 2nd segund[oa]", "third 3rd terceir[oa]", "fourth 4th quart[oa]", "fifth 5th quint[oa]", "sixth 6th sext[oa]", "seventh 7th s[e\u00e9]tim[oa]"), 1) for w in words.split()}
_NTH[r"last|[u\u00fa]ltim[oa]"] = 0
_POINTS = re.compile(r"^\W*(?:(?:ok(?:ay)?|yes|sure|cool|and|now|please|sim|e|agora)\W+)*(?:(?:can|could) you |voc[e\u00ea] pode )?(?:me )?(?:(?:tell|explain|show|describe|read|what about|how about|more|fal[ea]|cont[ea]|expli(?:que|ca)|mostr[ea]|mais)\b ?)?"
                     r"(?:(?:me|more|about|on|to|mais|sobre|d[ao]) )*(?:the |[oa] )?(" + "|".join(_NTH) + r")(?: (?:one|update|version|change|vers[a\u00e3]o|novidade|mudan[c\u00e7]a))?"
                     r"(?: (?:in (?:more |full |great )?(?:detail|depth)|more|deeper|please|em (?:mais )?detalhes?|por favor))*\W*$", re.I)


def pointed(text: str, picks: Optional[dict]) -> str:
    """The version that "tell me more about the second one" means, right after a list of what is new: counted as it was read ("" for none)."""
    hit = _POINTS.search(" ".join((text or "").split())) if (picks or {}).get("first") else None
    if hit is None:
        return ""
    told = [picks["first"], *(p.get("label", "") for p in picks.get("items") or [])]
    nth = next(n for w, n in _NTH.items() if re.fullmatch(w, hit[1], re.I))
    return told[nth - 1] if nth <= len(told) else ""


def pick(version: str, portuguese: bool) -> str:
    """What a click on a version says in the chat."""
    return f"Explique a vers\u00e3o {version}" if portuguese else f"Explain version {version}"


def weightiest(versions: list[str]) -> str:
    """The version to tell in full: the one with the most that is new and no mere repair or tool; among equals the newest (they come newest first)."""
    return max(versions, key=lambda v: sum(letter not in "FD" for letter in sections.OF.get(v, "")[:4]), default="")


def entry(version: str) -> Entry:
    return entries.by_id()[f"version.{version}"]


def _line(e: Entry, whole: bool) -> str:
    said = e.short or e.plain.split("\n- ", 1)[-1].split("\n")[0]
    first = re.split(r"(?<=[.!?])\s", said, maxsplit=1)[0]
    return f"- **{e.title}**" + ("\n  " if whole else " ") + (said if whole else first)


def stage(views: list[dict]) -> Optional[dict]:
    try:
        return sets.combine(views) if views else None
    except VisualError:
        return views[0]


def day(stamp: str, pt: bool) -> str:
    when = clock.parsed(stamp)
    if when is None:
        return ""
    when = _dt.date.fromisoformat(stamp) if len(stamp) == 10 else when.astimezone()      # (a day alone is that day, wherever one is)
    return f"{when.day} de {_MONTHS[when.month - 1]}" if pt else f"{when.day} {when:%B}"


_MONTHS = "janeiro fevereiro mar\u00e7o abril maio junho julho agosto setembro outubro novembro dezembro".split()


def _one(version: str, deep: bool, pt: bool) -> Told:
    e = entry(version)
    label = ("Antes", "Por qu\u00ea", "Como funciona", "O que custa", "O que mudou") if pt else ("Before", "Why", "How it works", "What it costs", "What changed")
    parts = [f"**{e.title}** ({e.date})" + ("\nDo meu registro, em ingl\u00eas:" if pt else ""), e.short or e.plain]
    if e.before:
        parts.append(f"**{label[0]}:** {e.before}")
    if e.why:
        parts.append(f"**{label[1]}:** {e.why}")
    if deep:
        parts += [f"**{label[2]}:** {e.deep}"] if e.deep else []
        parts += [f"**{label[3]}:** {e.cost}"] if e.cost else []
        parts += [f"**{label[4]}**\n\n{e.plain}"] if e.short else []
    elif e.short:
        parts.append("Diga \u201cem detalhes\u201d para ver como funciona e cada mudan\u00e7a." if pt else "Say \u201cin detail\u201d for how it works and every single change.")
    return Told("\n\n".join(parts), stage([make() for make in e.draw[:sets.MOST if deep else 3]]), version)


def reply(text: str, since: Optional[tuple[str, str]] = None, now: Optional[_dt.datetime] = None, version: str = "") -> Told:
    """The answer to a message that ``asked`` knows. ``since``: the version of the last talk and when that was (``MemoryStore.version_before``)."""
    wanted, pt, deep = asked(text) or Asked(), looks_portuguese(text), speak.depth(text) == speak.DEEP
    if version or wanted.version:
        return _one(version or wanted.version, deep, pt)
    log = [(v, d) for v, d, _n in about.CHANGELOG]
    named, days = re.search(r"(?:since|desde a)(?: version| vers\u00e3o| v)? ?0\.(\d{1,3})\b", text, re.I), clock.span(text, now)
    if named:
        edge = (0, int(named[1]))
        new, head = [v for v, _d in log if about._version_key(v) > edge], f"Depois da 0.{named[1]}" if pt else f"Since 0.{named[1]}"
    elif days is not None and not re.search(r"\b(?:session|talk\w*|spoke|chat\w*|conversa\w*|sess\u00e3o)\b", text, re.I):
        first = days.start.date().isoformat()
        new, head = [v for v, d in log if d >= first], f"Desde {day(days.start.isoformat(), pt)}" if pt else f"Since {day(days.start.isoformat(), pt)}"
    elif since is not None:
        new, then = [v for v, _d in log if about._version_key(v) > about._version_key(since[0])], day(since[1], pt)
        head = f"Desde a nossa \u00faltima conversa ({then}, eu era a {since[0]})" if pt else f"Since we last spoke ({then}, when I was {since[0]})"
    else:
        new, head = [v for v, d in log if d == log[0][1]], "No \u00faltimo dia de trabalho em mim" if pt else "On the last day I was worked on"
    fresh = bool(new)
    if new:
        count = len(new)
        said = (f"{head}, cheg{'aram' if count > 1 else 'ou'} {count} {'vers\u00f5es' if count > 1 else 'vers\u00e3o'}." if pt else f"{head}, {count} version{'s' if count > 1 else ''} arrived.")
    else:
        new = [v for v, _d in log[:4]]
        said = f"Nada de novo desde a nossa \u00faltima conversa: ainda sou a {log[0][0]}, de {day(log[0][1], pt)}." if pt else f"Nothing new since we last spoke: I am still at {log[0][0]}, from {day(log[0][1], pt)}."
    if pt:
        said += " Leio do meu registro, que est\u00e1 em ingl\u00eas."
    shown = new[:MOST]
    # "the update", or nothing newer: the one that runs now is meant; of several that are new, the one with the most in it
    main = weightiest(shown) if fresh and not (_ONE.search(text) and not _NEWS.search(text)) else shown[0]
    e, others = entry(main), [v for v in shown if v != main]
    parts = [said, f"**{e.title}**\n\n{e.short or e.plain}"]
    if deep and e.before:
        parts.append(f"**{'Antes' if pt else 'Before'}:** {e.before}")
    if others:
        parts.append((("Tamb\u00e9m novas:" if pt else "Also new:") if fresh else ("Antes dela:" if pt else "Before it:")) + "\n\n" + "\n".join(_line(entry(v), deep) for v in others))
    if len(new) > MOST:
        parts.append(f"E mais {len(new) - MOST} antiga{'s' if len(new) > MOST + 1 else ''}, na p\u00e1gina Arnold Updates." if pt else f"And {len(new) - MOST} older one{'s' if len(new) > MOST + 1 else ''}, on the Arnold Updates page.")
    first_views = [entry(v).draw[0]() for v in [main, *others][:sets.MOST]]
    return Told("\n\n".join(parts), stage(first_views), main, {"lead": "Conte mais sobre" if pt else "Tell me more about", "page": "updates", "first": main,
                                                                     "items": [{"label": v, "say": pick(v, pt)} for v in others]} if others else {})
