"""B9: Multi-step task runner with loop prevention, deadlines, and state management.

Features:
- States: Idle, Running, Stopping, Completed, Blocked, Failed
- Limits: Max 10 actions, finite task deadline
- Single active browser task
- Pipeline per step: Observe -> Propose/Determine -> Validate -> Execute -> Verify
- Stop cancels pending requests and prevents next action
- Prevents infinite loops / repeated no-progress state (e.g. repeated failing clicks)
- Uses supported task verification rules from B6
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Callable, Any

from ._types import PageObservation, ActionKind, TypedAction, ActionResult
from .tasks import TaskDefinition, get_task, TaskStatus, TaskResult
from .reasoning import ActionProposal, parse_and_validate_proposal, build_reasoning_prompt


class RunnerState(Enum):
    IDLE = "idle"
    RUNNING = "running"
    STOPPING = "stopping"
    COMPLETED = "completed"
    BLOCKED = "blocked"
    FAILED = "failed"


@dataclass
class TaskStepRecord:
    step_number: int
    action_type: str
    target_candidate_id: Optional[str]
    value: Optional[str]
    thought: str
    verification_passed: bool
    evidence: str
    elapsed_ms: float


@dataclass
class BrowserTaskExecutionResult:
    task_id: str
    task_name: str
    state: RunnerState
    steps: list[TaskStepRecord] = field(default_factory=list)
    final_evidence: str = ""
    error_message: Optional[str] = None
    elapsed_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "task_name": self.task_name,
            "state": self.state.value,
            "steps": [
                {
                    "step_number": s.step_number,
                    "action_type": s.action_type,
                    "target_candidate_id": s.target_candidate_id,
                    "value": s.value,
                    "thought": s.thought,
                    "verification_passed": s.verification_passed,
                    "evidence": s.evidence,
                    "elapsed_ms": s.elapsed_ms,
                }
                for s in self.steps
            ],
            "final_evidence": self.final_evidence,
            "error_message": self.error_message,
            "elapsed_ms": self.elapsed_ms,
        }


class BrowserTaskRunner:
    """Manages multi-step autonomous task execution with limits, safety checks, and verification."""

    def __init__(
        self,
        max_actions: int = 10,
        deadline_seconds: float = 30.0,
        allowed_origins: Optional[list[str]] = None,
    ) -> None:
        self.max_actions = max_actions
        self.deadline_seconds = deadline_seconds
        self.allowed_origins = allowed_origins or []
        self.state = RunnerState.IDLE
        self._stop_requested = False
        self._task_deadline: Optional[float] = None
        self._action_history: list[tuple[str, Optional[str], Optional[str]]] = []  # (action_type, candidate_id, value)

    def start_task(self) -> None:
        self.state = RunnerState.RUNNING
        self._stop_requested = False
        self._action_history.clear()
        self._task_deadline = time.time() + self.deadline_seconds

    def is_deadline_reached(self) -> bool:
        if self._task_deadline is None:
            return False
        return time.time() >= self._task_deadline

    def reset(self) -> None:
        self.state = RunnerState.IDLE
        self._stop_requested = False
        self._action_history.clear()

    def request_stop(self) -> None:
        if self.state == RunnerState.RUNNING:
            self.state = RunnerState.STOPPING
            self._stop_requested = True

    def evaluate_progress(self, action_type: str, candidate_id: Optional[str], value: Optional[str]) -> bool:
        """Check for repeated no-progress state (e.g. repeating exact same action)."""
        current_action = (action_type, candidate_id, value)
        # If the exact same action was taken in the last step, check for loop/no-progress
        if self._action_history and self._action_history[-1] == current_action:
            return False  # No progress / loop detected
        return True

    def translate_proposal_to_typed_action(self, proposal: ActionProposal) -> Optional[TypedAction]:
        """Convert an ActionProposal into a TypedAction."""
        if not proposal.is_valid or proposal.is_abstain:
            return None

        kind = proposal.action_kind
        if kind == ActionKind.CLICK:
            return TypedAction(
                action_id="act_" + str(time.time()),
                action_type=ActionKind.CLICK_BY_ID,
                snapshot_id="snap_current",
                target=proposal.candidate_id or "",
            )
        elif kind == ActionKind.FILL:
            return TypedAction(
                action_id="act_" + str(time.time()),
                action_type=ActionKind.FILL_BY_ID,
                snapshot_id="snap_current",
                target=proposal.candidate_id or "",
                value=proposal.value or "",
            )
        elif kind == ActionKind.READ:
            return TypedAction(
                action_id="act_" + str(time.time()),
                action_type=ActionKind.READ,
                snapshot_id="snap_current",
                target=proposal.candidate_id or "",
            )
        elif kind == ActionKind.NAVIGATE:
            return TypedAction(
                action_id="act_" + str(time.time()),
                action_type=ActionKind.NAVIGATE,
                snapshot_id="snap_current",
                value=proposal.value or "",
            )
        return None
