"""A turn of the chat about Arnold itself: what it shows, and what each mind is told (``chat.py`` asks here)."""
from __future__ import annotations

from typing import Iterable, Optional, Sequence

from ..core import about
from ..visual import fit, planner, sets
from ..visual.spec import VisualError
from . import speak
from .library import Library

SMALL_CONTEXT = 6000                                      # tokens: below, the record takes less of the prompt
SLOW = 6.0                                                # tokens a second: a model this slow also reads slowly


def plan(before: planner.Plan, text: str, subject: str, library: Library, mode: str, most: int = 3, portuguese: bool = False,
         has_model: bool = True, shown: Iterable[str] = ()) -> planner.Plan:
    """The plan of a turn about Arnold (``subject``: from ``speak.subject``), with its own diagrams in it. ``before``: what
    the planner made of the message; a change to the visual on screen, or a question about it, stays as it is.
    ``shown``: titles of visuals this conversation has already, which do not come again unasked."""
    if before.says or before.edit_of or before.revise or before.focus or before.action in ("edit", "reject", "reopen"):
        return before
    drawing = mode != "off"
    if speak.wants_tour(text) and drawing:
        spec, says, beats = speak.tour(portuguese)
        return planner.Plan("show", spec["kind"], spec, explicit=True, says=says, beats=beats)
    if before.action == "show" and not before.own:
        return before                                     # something else was asked for by name
    wanted = before.explicit or before.own or before.action == "pass"
    named = before.action == "pass" and bool(fit.named_type(text))       # "as a mind map": the model draws that form
    views: list[dict] = []
    if drawing and not named and (wanted or mode == "auto"):
        views = speak.views(subject, library, most, () if wanted else shown)
    if before.own and before.spec is not None:            # "show me your milestones": that one first
        main, extras = before.spec, [v for v in views if not _same_topic(before.spec, v)]
    elif views:
        main, extras = views[0], views[1:]
    else:
        main, extras = None, []
    if not has_model:
        says = speak.answer(subject, library, portuguese)
        try:
            spec = sets.combine([main, *extras[:most - 1]]) if main is not None else None
        except VisualError:
            spec = main
        return planner.Plan("show" if spec else "none", spec["kind"] if spec else None, spec, explicit=True, says=says, own=True)
    if main is None:
        return before
    return planner.Plan("show", main["kind"], main, explicit=before.explicit, extras=extras[:max(0, most - 1)], own=True,
                        note=before.note if before.own else planner.note(planner.SHOWN_NOTE.format(what=planner.what_is(main), desc=planner.describe(main)[:400]),
                                                                         "It was drawn from your own development record. \"You\" in it is the person you talk to, never you."))


def _same_topic(a: dict, b: dict) -> bool:
    """Two timelines of the story, two maps of the parts: one of them is enough."""
    kinds = {a.get("kind"), b.get("kind")}
    return a.get("title") == b.get("title") or kinds == {"timeline"} or (kinds <= {"graph", "system"} and "is built" in str(a.get("title")) and "is built" in str(b.get("title")))


def for_core(subject: str, library: Library, lived: Sequence[tuple[str, str]] = (), context_tokens: int = 8192, speed: Optional[float] = None) -> str:
    """What the reasoning model is told: the entries the question is about, and the short facts of the version it runs as."""
    tight = context_tokens < SMALL_CONTEXT or (speed is not None and speed < SLOW)
    room, facts = (1500, 900) if tight else (speak.CORE_ROOM, 3000)
    return f"{speak.for_core(subject, library, room)}\n\n{about.details(subject, lived=lived, budget=facts)}"
