"""Projects: named folders that group conversations (``<data>/projects.json``).

A project has a name and optional instructions the user writes for it ("answer in Portuguese",
"this is about my thesis"); they are added to the system prompt of that project's conversations.
A conversation belongs to at most one project (``Conversation.project``). Deleting a project never
deletes its conversations: they move back to "no project".
"""
from __future__ import annotations

import datetime as _dt
import uuid
from pathlib import Path
from typing import Optional

from .config import atomic_write_json, read_json
from .paths import data_dir

MAX_NAME = 60
MAX_INSTRUCTIONS = 4000


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def _clean_name(name: str) -> str:
    name = " ".join(str(name or "").split())[:MAX_NAME]
    if not name:
        raise ValueError("A project needs a name.")
    return name


class ProjectStore:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path or (data_dir() / "projects.json")
        data = read_json(self.path)
        items = data.get("projects") if isinstance(data, dict) else None
        self._items: list[dict] = [dict(p, instructions=p["instructions"] if isinstance(p.get("instructions"), str) else "") for p in (items if isinstance(items, list) else [])
                                   if isinstance(p, dict) and all(p.get(k) and isinstance(p[k], str) for k in ("id", "name"))]      # (a damaged entry is left out)

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(self.path, {"version": 1, "projects": self._items})

    def list(self) -> list[dict]:
        return sorted((dict(p) for p in self._items), key=lambda p: p["name"].lower())

    def get(self, project_id: str) -> Optional[dict]:
        return next((dict(p) for p in self._items if p["id"] == project_id), None) if project_id else None

    def create(self, name: str, instructions: str = "") -> dict:
        name = _clean_name(name)
        if any(p["name"].lower() == name.lower() for p in self._items):
            raise ValueError(f'A project called "{name}" already exists.')
        project = {"id": uuid.uuid4().hex[:12], "name": name, "instructions": str(instructions)[:MAX_INSTRUCTIONS],
                   "created": _now()}
        self._items.append(project)
        self._save()
        return dict(project)

    def update(self, project_id: str, name: Optional[str] = None, instructions: Optional[str] = None) -> dict:
        project = next((p for p in self._items if p["id"] == project_id), None)
        if project is None:
            raise ValueError("That project no longer exists.")
        if name is not None:
            name = _clean_name(name)
            if any(p is not project and p["name"].lower() == name.lower() for p in self._items):
                raise ValueError(f'A project called "{name}" already exists.')
            project["name"] = name
        if instructions is not None:
            project["instructions"] = str(instructions)[:MAX_INSTRUCTIONS]
        self._save()
        return dict(project)

    def delete(self, project_id: str) -> bool:
        before = len(self._items)
        self._items = [p for p in self._items if p["id"] != project_id]
        if len(self._items) != before:
            self._save()
            return True
        return False


def project_prompt(project: Optional[dict]) -> str:
    """The system-prompt section for a conversation's project ("" when none)."""
    if not project:
        return ""
    text = f"This conversation is part of the user's project \"{project['name']}\"."
    instructions = (project.get("instructions") or "").strip()
    if instructions:
        text += f" The user's instructions for this project:\n{instructions}"
    return text
