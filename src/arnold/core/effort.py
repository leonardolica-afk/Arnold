"""How long the big model may think before it answers: the second knob, beside the performance dial.

Four positions over one setting (``reasoning.effort``), which Settings shows as well. What a position is worth in tokens stands in
``llm/thinking.py``; it counts from the next question on, nothing has to be loaded again. A small model that never thinks is not
touched by it; an API model is told in its provider's own word where that is known (``llm/remote.py``, since 0.85).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from PySide6.QtCore import QObject, Signal

from ..llm.thinking import BUDGETS, NONE

KEY = "reasoning.effort"


@dataclass(frozen=True)
class Effort:
    id: str
    name: str
    note: str


LEVELS = (
    Effort(NONE, "At once", "Answers without thinking first. The quickest; harder questions suffer."),
    Effort("low", "Brief", "A short thought before the answer."),
    Effort("medium", "Careful", "Enough thought for most questions."),
    Effort("xhigh", "Deep", "Takes its time: for problems, plans and code."),
)
_INDEX = {x.id: i for i, x in enumerate(LEVELS)}


def facts(level: Effort, tok_s: Optional[float] = None, limit_s: float = 0) -> list[str]:
    """What a position means, in tokens and, where the model's speed was measured, in seconds."""
    most = BUDGETS.get(level.id, 0)
    if not most:
        return ["no thinking first"]
    out = [f"thinks up to {most:,} tokens".replace(",", "\u202f")]
    if tok_s and tok_s >= 1:
        seconds = most / tok_s
        if limit_s:
            seconds = min(seconds, limit_s)
        out.append(f"at most about {max(1, round(seconds))} s with this model")
    return out


class ThinkingEffort(QObject):
    """The knob's side of the setting: a position, and word when it moves (here, in Settings or by a loaded preset)."""

    changed = Signal()

    def __init__(self, config, speed: Callable[[], Optional[float]] = lambda: None, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.config, self._speed = config, speed
        config.subscribe(self._heard)

    @property
    def index(self) -> int:
        """No effort chosen is the model's own default, and both tested models default to the most."""
        return _INDEX.get(str(self.config.get(KEY, "") or ""), len(LEVELS) - 1)

    @property
    def level(self) -> Effort:
        return LEVELS[self.index]

    def set_index(self, index: int) -> None:
        index = max(0, min(len(LEVELS) - 1, int(index)))
        if index != self.index:
            self.config.set(KEY, LEVELS[index].id)

    def facts(self) -> list[str]:
        return facts(self.level, self._speed(), float(self.config.get("reasoning.think_limit_s", 45) or 0))

    def _heard(self, key: str) -> None:
        if key == KEY:
            self.changed.emit()
