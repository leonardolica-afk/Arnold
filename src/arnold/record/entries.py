"""All entries of the record together: the hand-written ones and one for each version of the changelog."""
from __future__ import annotations

import hashlib
from functools import lru_cache

from ..core import about
from . import anatomy, reports, sections
from .model import KINDS, Entry
from .titles import TITLES


def _version_entry(ver: str, date: str, notes: list[str], chapter: str) -> Entry:
    plain = "\n".join(f"{name}:\n" + "\n".join(f"- {n}" for n in group) for name, group in sections.grouped(ver, notes))
    here = [e.id for e in _written() if e.version == ver and e.kind in ("decision", "part")]
    r = reports.every().get(ver)                              # since 0.68: a summary, how, why, how it was checked, and its own pictures first
    more = {} if r is None else {"short": r.short, "deep": f"{r.deep}\nHow it was checked: {r.checked}", "before": r.before, "why": r.why, "cost": r.cost, "files": r.files}
    see = dict.fromkeys(([chapter] if chapter else []) + (list(r.see) if r else []) + here[:5])
    return Entry(f"version.{ver}", "version", f"{ver}: {TITLES.get(ver) or anatomy._name(notes[0])}", plain, date=date, version=ver, words=f"version {ver} v{ver} versão {ver} {' '.join(sections.names(ver))} {r.words if r else ''}".strip(),
                 see=tuple(see), draw=(*(r.draw if r else ()), lambda: anatomy.version(ver, date, notes), lambda: anatomy.at(ver)), **more)


@lru_cache(maxsize=1)
def _written() -> tuple[Entry, ...]:
    from . import ahead, decisions, parts, story
    return story.SCOPE + story.CHAPTERS + decisions.DECISIONS + parts.PARTS + ahead.NEXT + ahead.IDEAS + decisions.LEFT


def chapter_of(ver: str) -> str:
    """The chapter a version belongs to: the last one that had begun when it came out."""
    from .story import CHAPTERS
    begun = [c for c in CHAPTERS if c.version and anatomy.key(c.version) <= anatomy.key(ver)]
    return begun[-1].id if begun else ""


@lru_cache(maxsize=1)
def every() -> tuple[Entry, ...]:
    versions = tuple(_version_entry(v, d, list(n), chapter_of(v)) for v, d, n in about.CHANGELOG)
    return _written() + versions


@lru_cache(maxsize=1)
def by_id() -> dict[str, Entry]:
    return {e.id: e for e in every()}


def of_kind(kind: str) -> list[Entry]:
    return [e for e in every() if e.kind == kind]


def counts() -> dict[str, int]:
    """How many entries of each kind there are."""
    return {kind: len(of_kind(kind)) for kind in KINDS}


@lru_cache(maxsize=1)
def fingerprint() -> str:
    """Changes when any entry does: the database is then built again."""
    h = hashlib.sha256(b"record-1")
    for e in every():
        h.update(repr([getattr(e, f) for f in ("id", "kind", "title", "plain", "short", "deep", "date", "until", "version", "before", "why", "cost", "ask", "words", "see", "files")]).encode("utf-8"))
        h.update(str(len(e.draw)).encode())
    return h.hexdigest()


assert set(KINDS) >= {"scope", "chapter", "decision", "part", "version", "retired", "next", "idea"}
