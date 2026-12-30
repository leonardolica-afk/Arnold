"""One entry of the record."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

KINDS = {                                     # kind -> (name of one, name of the shelf)
    "scope": ("What Arnold is", "What Arnold is"),
    "chapter": ("Chapter", "Story"),
    "decision": ("Decision", "Decisions"),
    "part": ("Part", "Parts"),
    "version": ("Version", "Versions"),
    "retired": ("Retired", "Left behind"),
    "next": ("What comes next", "What comes next"),
    "idea": ("Proposal", "Proposals"),
}


@dataclass(frozen=True)
class Entry:
    id: str                                   # "decision.data-not-code"
    kind: str
    title: str
    plain: str                                # for somebody who has never seen Arnold; first person
    short: str = ""                           # a version in two to four sentences; its ``plain`` holds every change
    deep: str = ""                            # how it works, with names, numbers and limits
    date: str = ""                            # 2026-12-24, or "2026-10" when only the month is known
    until: str = ""                           # a chapter's last day; the day a thing was left behind
    version: str = ""                         # the version it arrived with
    before: str = ""                          # what there was, or what was believed, before
    why: str = ""
    cost: str = ""                            # what it cost, what it still costs
    ask: str = ""                             # a question for the owner that this leaves open
    words: str = ""                           # more words that lead here (English and Portuguese)
    see: tuple[str, ...] = ()
    files: tuple[str, ...] = ()
    draw: tuple[Callable[[], dict], ...] = field(default=(), compare=False)   # its visuals, built when needed

    @property
    def visuals(self) -> list[dict]:
        return [make() for make in self.draw]
