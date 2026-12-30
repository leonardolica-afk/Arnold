"""Shared task records: the bridge between Chat and Browser.

A browser task is created from Chat (or directly on the Browser page), must
be *authorized* by the user before it runs, is executed by the browser
worker, and its outcome is written back here and into the originating
conversation. Both pages observe the same store, so they are two views of one
piece of work rather than two separate transcripts.

Only operational context travels with a task: the goal, an optional short
context the user saw and approved, and the execution trace. Private profile
data is never attached.
"""
from __future__ import annotations

import datetime as _dt
import uuid
from pathlib import Path
from typing import Any, Optional

from PySide6.QtCore import QObject, Signal

from .config import atomic_write_json, read_json
from .paths import data_dir

PROPOSED = "proposed"
AUTHORIZED = "authorized"
RUNNING = "running"
SUCCEEDED = "succeeded"
FAILED = "failed"
CANCELLED = "cancelled"
REJECTED = "rejected"
FINAL_STATES = (SUCCEEDED, FAILED, CANCELLED, REJECTED)
MAX_TASKS = 200


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


class TaskStore(QObject):
    changed = Signal(str)  # task id

    def __init__(self, path: Optional[Path] = None, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.path = path or (data_dir() / "tasks.json")
        raw = read_json(self.path)
        self._tasks: list[dict[str, Any]] = [t for t in (raw if isinstance(raw, list) else [])
                                             if isinstance(t, dict) and t.get("id") and isinstance(t["id"], str) and isinstance(t.get("goal", ""), str)]
        # A task cannot still be running after a restart: mark it honestly.
        dirty = False
        for task in self._tasks:
            if task.get("status") in (RUNNING, AUTHORIZED):
                task["status"] = FAILED
                task["error"] = "Arnold was closed while this task was running."
                dirty = True
        if dirty:
            self._save()

    def _save(self) -> None:
        self._tasks = self._tasks[-MAX_TASKS:]
        atomic_write_json(self.path, self._tasks)

    def create(self, goal: str, origin: str, conversation_id: str = "", context: str = "",
               start_url: str = "") -> dict:
        task = {
            "id": uuid.uuid4().hex[:12], "goal": goal.strip(), "origin": origin,
            "conversation_id": conversation_id, "context": context.strip(), "start_url": start_url.strip(),
            "status": PROPOSED, "created": _now(), "updated": _now(),
            "result": "", "error": "", "steps": [], "metrics": {},
        }
        self._tasks.append(task)
        self._save()
        self.changed.emit(task["id"])
        return dict(task)

    def get(self, task_id: str) -> Optional[dict]:
        task = next((t for t in self._tasks if t["id"] == task_id), None)
        return dict(task) if task else None

    def update(self, task_id: str, **fields: Any) -> Optional[dict]:
        task = next((t for t in self._tasks if t["id"] == task_id), None)
        if task is None:
            return None
        if task.get("status") in FINAL_STATES and fields.get("status") not in (None, task["status"]):
            return dict(task)  # a finished task never changes state again
        task.update(fields)
        task["updated"] = _now()
        self._save()
        self.changed.emit(task_id)
        return dict(task)

    def append_step(self, task_id: str, step: dict) -> None:
        task = next((t for t in self._tasks if t["id"] == task_id), None)
        if task is None:
            return
        task.setdefault("steps", []).append(step)
        task["steps"] = task["steps"][-100:]
        task["updated"] = _now()
        self._save()
        self.changed.emit(task_id)

    def recent(self, limit: int = 30) -> list[dict]:
        return [dict(t) for t in reversed(self._tasks[-limit:])]
