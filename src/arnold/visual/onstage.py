"""What stands on the stage, seen from the chat (pure, no Qt, no model).

A reply's visuals are one set of views (``sets``). A message about "it" means one of them: the view with the item the
user selected, else the one in front, unless only another one can do what is asked ("sort the table" with the chart
in front). ``choose`` settles which; ``page_id`` and ``own_id`` translate the names of its items between the view and
the set, where the page calls them ``p<view>.<item>``.

``stage_note`` is the truth about the stage for an answer that draws nothing: small models spoke of pictures that were
not there.
"""
from __future__ import annotations

import re
from typing import Any, Optional

from . import asks, fit, planner, sets

_IN_VIEW = re.compile(r"^p(\d{1,2})\.(.+)$")


def page_id(item: str, view: Optional[int]) -> str:
    """A view's item as the page names it (``view`` None: the visual has one view)."""
    return item if view is None or not item else f"p{view}.{item}"


def own_id(item: Any) -> tuple[Optional[int], str]:
    """(view, item) of a name the page reported for a set; (None, "") when it is no such name."""
    m = _IN_VIEW.match(item) if isinstance(item, str) else None
    return (int(m[1]), m[2]) if m else (None, "")


def choose(spec: dict, text: str, front: Any = 0, selected: Any = None) -> int:
    """The view a message is about."""
    found = sets.views(spec)
    at = own_id(selected)[0]
    if at is not None and at < len(found):
        return at
    front = front if isinstance(front, int) and not isinstance(front, bool) and 0 <= front < len(found) else 0
    order = [front, *(i for i in range(len(found)) if i != front)]
    if len(found) > 1 and (text or "").strip():
        for test in (planner.changes_directly, _named, planner.changes):
            hit = next((i for i in order if test(text, found[i])), None)
            if hit is not None:
                return hit
    return front


def _named(text: str, view: dict) -> bool:
    """Does the message call this view by what it is ("what does the table say?")?"""
    named = fit.named_type(text)
    return named is not None and named in (planner.type_of(view), view.get("kind"))


def same_place(older: dict, view: dict, at: int) -> Optional[dict]:
    """The view an earlier version of the set had where ``view`` stands now (None: it had no such view)."""
    found = sets.views(older)
    if at < len(found) and found[at].get("kind") == view.get("kind"):
        return found[at]
    return next((v for v in found if v.get("kind") == view.get("kind")), None)


STILL = ("The stage beside the chat still shows {views}, from an earlier reply. Nothing new is drawn for this message: do not say or "
         "suggest that it is, and speak of the stage only if the user does. Do not mention this note.")
NOTHING = ("Nothing is on the stage, and nothing is drawn for this message: never say that a picture, a diagram or a simulation is "
           "there, or that one is coming. If the user wants one, ask what it should show. Do not mention this note.")


def stage_note(spec: Optional[dict], text: str) -> str:
    """For an answer that comes without a visual: what is really on the stage. "" when the message has nothing to do
    with visuals and the stage is empty."""
    found = sets.views(spec)
    if found:
        return planner.note(STILL.format(views=" and ".join(f"a {planner.what_is(v)} (\u201c{v.get('title', '')}\u201d)" for v in found[:sets.MOST])))
    return planner.note(NOTHING) if asks.about_visuals(text) else ""
