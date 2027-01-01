"""The rule for a new version: it is finished when its whole entry stands in this record.

An entry has release notes, a summary, an explanation in depth, the changes in detail, pictures of its own for the visual engine, and
a place in the story. ``missing(version)`` names what is not there yet. Two things ask it: ``tests/test_reports.py`` for every
version since the first report, and ``scripts/check_version_entry.py``, which holds back a commit of Claude Code until the newest
version has all of it (``.claude/settings.json``).
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from ..core import about
from ..visual.spec import checked_proposal
from . import ahead, entries, reports, sections
from .reports import Report
from .titles import TITLES

ROOT = Path(__file__).resolve().parents[3]
SHORT = (120, 520)                            # letters of a summary: two to four sentences
DEEP = 400                                    # letters of an explanation in depth, at least
PICTURES = 3


def told_in_story(ver: str) -> bool:
    """Whether the chapter a version belongs to speaks of it by its number."""
    chapter = entries.by_id().get(entries.chapter_of(ver))
    return chapter is not None and re.search(rf"(?<![\d.]){re.escape(ver)}(?!\d)", chapter.deep) is not None


def _pictures(report: Report) -> list[str]:
    try:
        made = [make() for make in report.draw]
        if any(checked_proposal(s) != s for s in made):
            return ["a picture the visual engine would have to correct"]
    except Exception as exc:                      # noqa: BLE001 - whatever is wrong with a picture, its version is not finished
        return [f"a picture that cannot be drawn ({exc})"]
    out = []
    if len(made) < PICTURES or len({s["kind"] for s in made}) < 2:
        out.append(f"pictures of its own: at least {PICTURES}, of two kinds or more")
    if not made or made[0]["kind"] != "system" or not made[0].get("modes") or any(len(m["steps"]) < 3 for m in made[0]["modes"]):
        out.append("the first picture: how it works, a system with a walk of three steps or more")
    return out


def missing(ver: str, report: Optional[Report] = None) -> list[str]:
    """What the entry of a version still lacks, in words; empty when it is complete."""
    out = []
    notes = next((n for v, _d, n in about.CHANGELOG if v == ver), [])
    if not notes:
        out.append("release notes (CHANGELOG in core/about.py)")
    if not TITLES.get(ver):
        out.append("a name (record/titles.py)")
    if len(sections.OF.get(ver, "")) != len(notes):
        out.append("a section for each note (record/sections.py)")
    if not told_in_story(ver):
        out.append(f"its place in the story: the chapter it belongs to must speak of {ver} (record/story.py)")
    if ver == about.VERSION and ahead.SOON_FOR != ver:
        out.append("what is worked on next: look at SOON in record/ahead.py again and set SOON_FOR to this version (both models tell it)")
    r = report or reports.every().get(ver)
    if r is None:
        return out + [f"its report (record/reports/v{ver.replace('.', '_')}.py): summary, in depth, pictures"]
    if not SHORT[0] <= len(r.short) <= SHORT[1] or "\n" in r.short:
        out.append(f"a summary of {SHORT[0]} to {SHORT[1]} letters in one paragraph (short)")
    if len(r.deep) < DEEP:
        out.append(f"an explanation in depth of at least {DEEP} letters (deep)")
    out += [f"what it says under \"{name}\"" for name in ("before", "why", "cost", "checked") if not getattr(r, name).strip()]
    if not r.files or not all((ROOT / f).exists() for f in r.files):
        out.append("the files to open first, all of them real (files)")
    return out + _pictures(r)
