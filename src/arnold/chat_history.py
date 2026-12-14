from __future__ import annotations
from typing import Any
import copy

class ChatHistory:
    """Manages the in-memory conversation history."""

    def __init__(self) -> None:
        self._history: list[dict[str, Any]] = []

    def add_turn(self, user_message: str, assistant_message: str) -> None:
        """Adds a completed user-assistant turn to the history."""
        self._history.append({"role": "user", "content": user_message})
        self._history.append({"role": "assistant", "content": assistant_message})

    def get_messages(self) -> list[dict[str, Any]]:
        """Returns a deep copy of the current message history."""
        return copy.deepcopy(self._history)

    def clear(self) -> None:
        """Clears the entire conversation history."""
        self._history.clear()

    def __len__(self) -> int:
        return len(self._history)

    def __repr__(self) -> str:
        return f"ChatHistory(turns={len(self._history) // 2})"
