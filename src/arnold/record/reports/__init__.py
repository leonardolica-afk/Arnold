"""The report of each version since 0.68: one file per version (``v0_70.py``) with one ``REPORT``.

The changelog (``core/about.py``) says what changed in plain words. A report adds what somebody needs to explain it later: a summary, how it
works, what there was before, why, what it cost, how it was checked, and its own diagrams. ``entries.py`` puts both into the
version's entry of the record, so the Updates page, ``record.db`` and both minds have it without anything else to do.
Written with the skill ``.claude/skills/version-report``; ``tests/test_reports.py`` fails while a version has none, and ``record/complete.py``
is the rule for what belongs in it. 0.68 and 0.69 were written afterwards, in 0.90, from the checkpoints and commits of their day.
"""
from __future__ import annotations

import importlib
import pkgutil
from dataclasses import dataclass
from functools import lru_cache
from typing import Callable

FIRST = "0.68"


@dataclass(frozen=True)
class Report:
    version: str
    short: str                                # what changed and what it means for the reader, in two to four sentences
    deep: str                                 # how it works now, with names, numbers and limits
    before: str
    why: str
    cost: str                                 # what it cost, what it still costs, what is not known
    checked: str                              # the evidence: tests, measurements, pictures; and what nobody has seen yet
    files: tuple[str, ...]
    draw: tuple[Callable[[], dict], ...]      # the first is a ``draw.system`` with a walk through it
    see: tuple[str, ...] = ()                 # entries of the record this belongs to
    words: str = ""                           # more words that lead here (English and Portuguese)


@lru_cache(maxsize=1)
def every() -> dict[str, Report]:
    """{version: report}, from the files of this folder."""
    found = [importlib.import_module(f"{__name__}.{m.name}").REPORT for m in pkgutil.iter_modules(__path__) if m.name.startswith("v")]
    return {r.version: r for r in found}
