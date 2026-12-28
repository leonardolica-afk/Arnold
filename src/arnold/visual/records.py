"""The visuals of a chat message (pure).

A reply may carry several: the first stays under ``message["visual"]`` (what every older conversation has), further
ones are a list under ``message["visuals"]``. Each is a record ``{id, rev, spec, origin}``: ``id`` names the visual,
``rev`` counts its versions (an edit is a new version, usually on a later message), ``origin`` says where it came from.
Everything that reads or adds a message's visuals goes through here, so no part of Arnold has to know the layout.
"""
from __future__ import annotations

import uuid
from typing import Iterator, Optional

from . import sets

MAX_PER_MESSAGE = 6


def new(spec: dict, origin: str, visual_id: str = "", rev: int = 1) -> dict:
    return {"id": visual_id or uuid.uuid4().hex[:10], "rev": rev, "spec": spec, "origin": origin}


def of(message: Optional[dict]) -> list[dict]:
    """Every visual of a message, the main one first."""
    if not isinstance(message, dict):
        return []
    more = message.get("visuals")
    found = [message.get("visual"), *(more if isinstance(more, list) else [])]
    return [r for r in found if isinstance(r, dict) and isinstance(r.get("spec"), dict)]


def find(message: Optional[dict], visual_id: str) -> Optional[dict]:
    return next((r for r in of(message) if r.get("id") == visual_id), None)


def add(message: dict, record: dict) -> bool:
    """Put a visual on a message: in place of its own earlier version, as the main visual when there is none yet,
    otherwise after the others. False when the message is full."""
    if not isinstance(message.get("visual"), dict) or message["visual"].get("id") == record["id"]:
        message["visual"] = record
        return True
    more = message.setdefault("visuals", [])
    for i, old in enumerate(more):
        if isinstance(old, dict) and old.get("id") == record["id"]:
            more[i] = record
            return True
    if len(more) + 1 >= MAX_PER_MESSAGE:
        return False
    more.append(record)
    return True


def walk(messages: list) -> Iterator[tuple[dict, dict]]:
    """(message, record) of every visual of a conversation, in the order they appeared."""
    for message in messages:
        for record in of(message):
            yield message, record


def titles_shown(messages: list) -> set[str]:
    """The titles of every view a conversation has."""
    return {str(v.get("title") or "") for _, record in walk(messages) for v in sets.views(record["spec"])}


def labs_shown(messages: list) -> tuple[str, ...]:
    """The labs a conversation has opened, oldest first (each once, at its latest showing)."""
    seen: list[str] = []
    for _, record in walk(messages):
        for lab in reversed(sets.labs_in(record["spec"])):      # (a set's first view is what it was opened for: the latest)
            if lab in seen:
                seen.remove(lab)
            seen.append(lab)
    return tuple(seen)
