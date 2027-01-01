"""The desk of Arnold Updates: one way in for whoever asks about Arnold, and one card that says where it stands.

    a message ──> at_once()   what is new, one version, where I stand, what comes next: told from the record, no model is asked
              └─> speak.py    anything deeper: the entries it is about go to the big model (``for_core``) and the small one (``for_cortex``)
    card()    ──> the small model, in front of everything it says before the big one (``cortex/prompts.voice``)

Nothing here is written by hand a second time. The newest versions come from ``core/about.CHANGELOG`` and their reports, the steps so far
from ``story.AGES``, the next ones from ``ahead.SOON`` and ``ahead.STAGES``. ``complete.missing`` holds back a new version until
``ahead.SOON`` was looked at again, so what both models say about the next steps is never older than the version they run as.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

from ..core import about
from ..visual.data import looks_portuguese
from . import ahead, entries, news, speak, story

NEW, STAND, NEXT = "new", "stand", "next"
CARD_ROOM = 1000                                          # letters: some 250 tokens, read once and kept by the small model's server


@dataclass(frozen=True)
class Ask:
    """What is asked of the desk. ``version``: that one only."""
    what: str
    version: str = ""


# "where do you stand?", "what's next for you?". As with what is new: a word for it, a sign that Arnold is meant, and no word of another matter.
_NEXT = re.compile(r"\b(?:road ?map|roteiro|(?:what'?s|what is|what comes|coming) next|next (?:\w+ )?(?:steps?|stages?|phases?|updates?|versions?|releases?|features?|goals?|things?)|(?:plans|planned|planning|going to (?:get|learn|become|do))\b.{0,24}\b(?:next|you|future)|"
                   r"(?:pr[o\u00f3]xim[oa]s?) (?:passos?|etapas?|fases?|vers[a\u00e3o\u00f5]\w*|atualiza\w+|novidades?)|o que vem (?:a seguir|depois|por a[i\u00ed])|o que (?:est[a\u00e1] )?planejad[oa])\b", re.I)
_STAND = re.compile(r"\b(?:where (?:do|are) you (?:stand|now|at|in)|(?:what|which|current|your) (?:\w+ )?(?:stage|phase|status|state)|how far (?:along|have you (?:come|got))|status (?:report|update|of)|how (?:is|'?s|goes|are)\b.{0,24}\b(?:development|progress|coming along)|"
                    r"(?:main|major|past|biggest|most important) (?:\w+ )?(?:steps|stages|milestones|iterations|versions|changes)|(?:em|a) que (?:fase|etapa|est[a\u00e1]gio|p[e\u00e9])|(?:qual|como) (?:[e\u00e9]|anda|vai|est[a\u00e1])\b.{0,20}\b(?:est[a\u00e1]gio|fase|status|desenvolvimento)|"
                    r"principais (?:etapas|marcos|vers[o\u00f5]es|mudan[c\u00e7]as))\b", re.I)
_MINE = re.compile(r"\b(?:you|your|yours|yourself|arnold'?s?|voc[e\u00ea]|seus?|suas?)\b|\broad ?map\b|\bnext (?:\w+ )?(?:update|version|release)s?\b|\bpr[o\u00f3]xim[oa]s? (?:vers|atualiza)", re.I)
_PLAIN = news.PLAIN | frozenset("""next roadmap road map stage stages phase phases status state stand standing step steps progress development developing far along come comes coming goes going plan plans planned planning future goals goal things thing
    main major past biggest iteration iterations milestone milestones report right moment currently current when will become learn happens when's how's whats where how when after then work working built so
    proximo proximos proxima proximas passo passos etapa etapas fase fases estagio status esta estao roteiro vem seguir depois planejado planejada anda vai desenvolvimento marcos principais onde quando como futuro atual atualmente pe por ai""".split())


def asked(text: str, picks: Optional[dict] = None, goes_on: bool = False) -> Optional[Ask]:
    """Is this answered from the record at once? ``picks``: the list of versions under the last reply, that "the second one" points into.
    ``goes_on``: the talk is about Arnold already, so "and what's next?" is as well. A why, an opinion, one part: those are for the models."""
    told = news.pointed(text, picks)
    if told:
        return Ask(NEW, told)
    hit = news.asked(text)
    if hit is not None:
        return Ask(NEW, hit.version)
    text = " ".join((text or "").replace("\u2019", "'").split())
    if not text or len(text) > 140:
        return None
    text = news.respelled(text, _PLAIN)
    if not (_MINE.search(text) or goes_on) or any(w not in _PLAIN for w in news.words_of(text)) or re.search(r"\d|\b(?:my|our|meus?|minhas?)\b", text, re.I):
        return None
    rest = _NEXT.sub(" ", text)
    return Ask(STAND) if _STAND.search(rest) else Ask(NEXT) if rest != text else None            # (where it stands says what comes next, too)


def tell(ask: Ask, text: str, since: Optional[tuple[str, str]] = None) -> news.Told:
    return news.reply(text, since, version=ask.version) if ask.what == NEW else _standing(ask.what == NEXT, looks_portuguese(text), speak.depth(text) == speak.DEEP)


def _first(text: str) -> str:
    return re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0]


def _newest(n: int) -> list:
    return [news.entry(v) for v, _d, _n in about.CHANGELOG[:n]]


def steps() -> list[tuple[str, str]]:
    """The way so far, oldest first: (name, its versions)."""
    known = {c.id: c for c in story.CHAPTERS}
    out = []
    for name, ids in story.AGES:
        first, last = story.shelf(known[ids[0]]), story.shelf(known[ids[-1]])
        out.append((name, first if len(ids) == 1 or not first.startswith("0.") else f"{first.split()[0]} to {last.split()[-1]}"))
    return out


def _standing(ahead_only: bool, pt: bool, deep: bool) -> news.Told:
    """Where it stands, or only what comes next, in the record's words and pictures."""
    now, before, parts = _newest(1)[0], _newest(4)[1:], []
    stages = [f"- **{name}** ({stage}): {what}" for stage, name, what in ahead.STAGES]
    soon = "\n".join(f"- **{name}:** {what}" for name, what in ahead.SOON)
    if pt:
        parts.append("Leio do meu registro, que est\u00e1 em ingl\u00eas.")
    if not ahead_only:
        parts.append((f"Sou a vers\u00e3o **{about.VERSION}** ({about.STAGE}), de {news.day(about.RELEASED, pt)}." if pt else f"I am at **{about.VERSION}**, {about.STAGE}, since {news.day(about.RELEASED, pt)}.") + f" {now.title.split(': ', 1)[-1]}: {now.short if deep else _first(now.short or now.plain)}")
        parts.append(("Pouco antes:" if pt else "Just before that:") + "\n\n" + "\n".join(f"- **{e.title}** {_first(e.short or e.plain)}" for e in before))
        way = steps()
        parts.append(("O caminho at\u00e9 aqui: " if pt else "The way here: ") + "; ".join(f"{name} ({span})" if deep else name for name, span in way) + ".")
    parts.append(("**O que vem agora**" if pt else "**What comes next**") + f"\n\n{soon}")
    parts.append(("Depois, as etapas at\u00e9 a 1.0:" if pt else "After that, the stages up to 1.0:") + "\n\n" + "\n".join(stages) if ahead_only or deep else
                 ("Depois v\u00eam as etapas at\u00e9 a 1.0. Diga \u201cquais s\u00e3o os pr\u00f3ximos passos?\u201d para v\u00ea-las." if pt else "Then come the stages up to 1.0. Ask \u201cwhat's next for you?\u201d for all of them."))
    makers = [ahead.plan] if ahead_only else [story.timeline, ahead.plan, now.draw[0]]
    picks = {"lead": "Conte mais sobre" if pt else "Tell me more about", "page": "updates", "first": now.version, "items": [{"label": e.version, "say": news.pick(e.version, pt)} for e in before]}
    return news.Told("\n\n".join(parts), news.stage([make() for make in makers]), now.version, {} if ahead_only else picks)


@lru_cache(maxsize=1)
def card() -> str:
    """Where Arnold stands, for a model that has little room: who it is now, the newest versions, the way so far, and what comes next."""
    now, before = _newest(1)[0], _newest(4)[1:]
    done = [label for _d, label, _x, state in about.MILESTONES if state == "done"]
    what = lambda e: speak.cut(_first(e.short or e.plain), 120).rstrip(".")  # noqa: E731 - what it does: a small model made a story of the names of the versions
    lines = [f"You are a program, version {about.VERSION}, {about.STAGE}, since {news.day(about.RELEASED, False)} {about.RELEASED[:4]}.",
             f"The newest update, {about.VERSION}: {_first(now.short or now.plain)}",
             "Updates before it: " + "; ".join(f"{e.version}: {what(e)}" for e in before) + ".",
             "Big steps so far: " + "; ".join(done[-7:]) + ".",
             "Worked on next: " + "; ".join(n for n, _w in ahead.SOON) + ". Later: " + "; ".join(n for _s, n, _w in ahead.STAGES[1:]) + "."]
    return speak.cut("\n".join(lines), CARD_ROOM)
