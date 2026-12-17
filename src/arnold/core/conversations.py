"""Persisted chat conversations (``<data>/conversations/<id>.json``).

A conversation is an ordered list of messages. Only messages whose
``status`` is ``ok`` (or a browser result) are sent back to a model as
context; failed or stopped turns stay visible to the user but are never
silently replayed, and user/assistant alternation is preserved so strict chat
templates do not reject the history.
"""
from __future__ import annotations

import datetime as _dt
import uuid
from pathlib import Path
from typing import Any, Optional

from ..visual import claims
from .config import atomic_write_json, read_json
from .paths import data_dir


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


class Conversation:
    def __init__(self, data: Optional[dict] = None) -> None:
        data = data or {}
        self.id: str = data.get("id") or uuid.uuid4().hex[:16]
        self.title: str = data.get("title") or "New conversation"
        self.created: str = data.get("created") or _now()
        self.updated: str = data.get("updated") or self.created
        self.messages: list[dict[str, Any]] = [m for m in data.get("messages", []) if isinstance(m, dict)]
        self.project: str = str(data.get("project") or "")       # core/projects.py id, "" = none

    def add(self, role: str, content: str, **meta: Any) -> dict:
        message = {"id": uuid.uuid4().hex[:12], "role": role, "content": content, "ts": _now(), **meta}
        self.messages.append(message)
        self.updated = message["ts"]
        if role == "user" and self.title == "New conversation":
            self.title = (content.strip().splitlines() or ["New conversation"])[0][:60]
        return message

    def find(self, message_id: str) -> Optional[dict]:
        return next((m for m in self.messages if m.get("id") == message_id), None)

    def context_messages(self) -> list[dict[str, str]]:
        """Completed exchanges only, strictly alternating user/assistant."""
        result: list[dict[str, str]] = []
        pending_user: Optional[dict] = None
        goals: dict[str, str] = {}
        for message in self.messages:
            status = message.get("status", "ok")
            role = message.get("role")
            if role == "user":
                pending_user = message if status == "ok" else None
            elif role == "task":
                goals[message.get("task_id", "")] = message.get("content", "")
            elif role == "assistant" and status == "browser_result":
                # A finished browser task becomes an exchange the model can refer back to.
                goal = goals.get(message.get("task_id", ""), "")
                result.append({"role": "user", "content": f"[Browser task I authorized] {goal}".strip()})
                result.append({"role": "assistant", "content": message["content"]})
            elif role == "assistant" and status == "ok" and pending_user is not None:
                result.append({"role": "user", "content": pending_user["content"]})
                # an imaginary "[Screen shows …]" is not replayed, so the model does not copy it again
                result.append({"role": "assistant", "content": claims.strip(message["content"])})
                pending_user = None
            elif role == "assistant":
                pending_user = None
        return result

    def to_dict(self) -> dict:
        return {"id": self.id, "title": self.title, "created": self.created,
                "updated": self.updated, "project": self.project, "messages": self.messages}


class ConversationStore:
    def __init__(self, root: Optional[Path] = None) -> None:
        self.root = root or (data_dir() / "conversations")
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, conv_id: str) -> Path:
        safe = "".join(ch for ch in conv_id if ch.isalnum())
        return self.root / f"{safe}.json"

    def save(self, conversation: Conversation) -> None:
        atomic_write_json(self._path(conversation.id), conversation.to_dict())

    def load(self, conv_id: str) -> Optional[Conversation]:
        data = read_json(self._path(conv_id))
        return Conversation(data) if isinstance(data, dict) else None

    def list(self) -> list[dict]:
        items = []
        for path in self.root.glob("*.json"):
            data = read_json(path)
            if isinstance(data, dict) and data.get("id"):
                items.append({"id": data["id"], "title": data.get("title", ""),
                              "updated": data.get("updated", ""), "project": str(data.get("project") or ""),
                              "messages": len(data.get("messages", []))})
        return sorted(items, key=lambda item: item["updated"], reverse=True)

    def set_project(self, conv_id: str, project_id: str) -> bool:
        conv = self.load(conv_id)
        if conv is None:
            return False
        conv.project = project_id
        self.save(conv)
        return True

    def delete(self, conv_id: str) -> None:
        try:
            self._path(conv_id).unlink()
        except FileNotFoundError:
            pass
