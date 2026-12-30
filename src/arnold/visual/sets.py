"""The set: what one reply shows, as one visual with one to four views (pure, no Qt, no model).

A reply seldom needs a single picture: a simulation goes with the formulas it runs on, a chart with its figures. All
of a reply's views stand on one stage, which moves from view to view while Arnold speaks and shows them side by side
otherwise. A set grows: a view that is ready later joins it, and what the user is looking at stays where it is.

Here is only the bookkeeping: which views there are, putting one in, taking the place of one.
"""
from __future__ import annotations

from typing import Iterable, Optional

from .spec import PANEL_KINDS, VisualError, checked_proposal

MOST = 4


def views(spec: Optional[dict]) -> list[dict]:
    """The views of a visual: a board's panels, or the visual itself."""
    if not isinstance(spec, dict):
        return []
    return list(spec.get("panels") or []) if spec.get("kind") == "board" else [spec]


def labs_in(spec: Optional[dict]) -> list[str]:
    """The live simulations a visual shows, in their order."""
    return [v["lab"] for v in views(spec) if v.get("kind") == "lab" and isinstance(v.get("lab"), str)]


def may_join(spec: Optional[dict]) -> bool:
    """Can this visual be one view among others? (a lesson and photographs keep the stage to themselves)"""
    return isinstance(spec, dict) and spec.get("kind") in PANEL_KINDS


def combine(specs: Iterable[dict]) -> dict:
    """These visuals as one, named after the first; one alone stays itself. Raises :class:`VisualError`."""
    found = [v for s in specs for v in views(s)][:MOST]
    if not found:
        raise VisualError("A set needs at least one visual.")
    if len(found) == 1:
        return checked_proposal(found[0])
    return checked_proposal({"version": 2, "kind": "board", "title": found[0]["title"], "summary": found[0]["summary"], "panels": found})


def same_view(a: dict, b: dict) -> bool:
    """Would the user see the same thing twice? (the same simulation, or the same kind of visual with the same title)"""
    if a.get("kind") == "lab" or b.get("kind") == "lab":
        return a.get("kind") == b.get("kind") and a.get("lab") == b.get("lab")
    return a.get("kind") == b.get("kind") and a.get("title") == b.get("title")


def join(spec: dict, more: Iterable[dict]) -> Optional[dict]:
    """``spec`` with further views after its own; None when none of them can join (it is full, or it is one that keeps
    the stage to itself). A view it has already is left out."""
    have = views(spec)
    if not have or not all(may_join(v) for v in have):
        return None
    out = list(have)
    for view in (v for s in more for v in views(s)):
        if len(out) >= MOST:
            break
        if may_join(view) and not any(same_view(view, v) for v in out):
            out.append(view)
    if len(out) == len(have):
        return None
    try:
        grown = combine(out)
    except VisualError:
        return None
    if spec.get("kind") == "board":                  # a set keeps the name it has
        grown = checked_proposal({**grown, "title": spec["title"], "summary": spec["summary"]})
    return grown


def put(spec: dict, index: int, view: dict) -> dict:
    """The set with one of its views replaced (an edit of what is in front). Raises :class:`VisualError`."""
    if spec.get("kind") != "board":
        return checked_proposal(view)
    panels = list(spec["panels"])
    if not 0 <= index < len(panels):
        raise VisualError("There is no such view.")
    first = index == 0 and spec.get("title") == panels[0].get("title")
    panels[index] = view
    named = {"title": view["title"], "summary": view["summary"]} if first else {}
    return checked_proposal({**spec, **named, "panels": panels})
