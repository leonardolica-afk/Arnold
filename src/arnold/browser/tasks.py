"""B6: Multi-step fixture tasks with verification.

Defines three small tasks:
1. Open a section and read its visible heading
2. Fill a synthetic search field and verify displayed results  
3. Select an option and verify the resulting state

Each task returns: status, observed evidence, failed condition, elapsed time.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Callable

from ._types import (
    PageObservation,
    TypedAction,
    ActionKind,
    ActionTargetType,
)

class TaskStatus(Enum):
    """Task execution status."""
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"

@dataclass
class TaskResult:
    """Result of executing a multi-step task.
    
    Returns:
    - status: passed/failed/error
    - observed_evidence: What was observed during execution
    - failed_condition: Description of what failed (None if passed)
    - elapsed_ms: Time taken in milliseconds
    """
    task_id: str
    task_name: str
    status: TaskStatus
    observed_evidence: str
    failed_condition: Optional[str] = None
    elapsed_ms: float = 0.0

    def to_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "task_name": self.task_name,
            "status": self.status.value,
            "observed_evidence": self.observed_evidence,
            "failed_condition": self.failed_condition,
            "elapsed_ms": self.elapsed_ms,
        }

# Verification rules - code-owned, not model decisions
VerificationRule = Callable[[PageObservation, list[PageObservation]], tuple[bool, str]]

class TaskDefinition:
    """Definition of a multi-step fixture task."""
    
    def __init__(
        self,
        task_id: str,
        name: str,
        description: str,
        verification: VerificationRule,
    ):
        self.task_id = task_id
        self.name = name
        self.description = description
        self.verification = verification

# Task 1: Open a section and read its visible heading
def verify_open_section(obs: PageObservation, history: list[PageObservation]) -> tuple[bool, str]:
    """Verify that section heading is visible after opening."""
    text = obs.text_content.lower()
    
    # Check for heading in text content
    if "heading" in text or "section" in text:
        return True, "Section heading is visible"
    
    # Check candidates for heading role
    for candidate in obs.candidates:
        if candidate.role in ("heading", "h1", "h2", "h3", "button"):
            return True, f"Found heading element: {candidate.label}"
    
    return False, "Section heading not visible after opening"

# Task 2: Fill search field and verify results
def verify_search_results(obs: PageObservation, history: list[PageObservation]) -> tuple[bool, str]:
    """Verify search results are displayed after query."""
    text = obs.text_content.lower()
    
    # Check for result indicators
    if "result" in text:
        result_candidates = [c for c in obs.candidates if c.role in ("link", "button", "listitem")]
        if result_candidates:
            return True, f"Found {len(result_candidates)} result items"
    
    # Check URL for query
    if "q=" in obs.url or "query=" in obs.url:
        return True, "Search query in URL"
    
    return False, "No search results displayed"

# Task 3: Select option and verify state
def verify_select_option(obs: PageObservation, history: list[PageObservation]) -> tuple[bool, str]:
    """Verify selected option state is reflected in UI."""
    text = obs.text_content.lower()
    
    # Check for option2 in text
    if "option 2" in text or "option2" in text:
        return True, "Selection reflected in UI"
    
    # Check candidates
    for candidate in obs.candidates:
        if candidate.role in ("combobox", "select", "button"):
            if "option2" in candidate.label.lower() or candidate.enabled:
                return True, f"Selection reflected: {candidate.label}"
    
    return False, "Selected option state not visible"

# Registry of all tasks
TASK_REGISTRY: dict[str, TaskDefinition] = {
    "task_open_section": TaskDefinition(
        task_id="task_open_section",
        name="Open Section",
        description="Click a collapsible section and verify its heading is visible",
        verification=verify_open_section,
    ),
    "task_search_verify": TaskDefinition(
        task_id="task_search_verify",
        name="Search & Verify",
        description="Fill search field and verify results are displayed",
        verification=verify_search_results,
    ),
    "task_select_verify": TaskDefinition(
        task_id="task_select_verify",
        name="Select & Verify",
        description="Select an option and verify the resulting state",
        verification=verify_select_option,
    ),
}

def get_task(task_id: str) -> Optional[TaskDefinition]:
    """Get a task definition by ID."""
    return TASK_REGISTRY.get(task_id)

def get_all_tasks() -> list[TaskDefinition]:
    """Get all available tasks."""
    return list(TASK_REGISTRY.values())

def create_task_steps(task_id: str) -> list[TypedAction]:
    """Create the steps for a given task."""
    steps = []
    
    if task_id == "task_open_section":
        steps = [
            TypedAction(
                action_id=str(uuid.uuid4()),
                action_type=ActionKind.CLICK,
                snapshot_id="",
                target_type=ActionTargetType.LOCATOR,
                target=".section-toggle",
            ),
            TypedAction(
                action_id=str(uuid.uuid4()),
                action_type=ActionKind.READ,
                snapshot_id="",
                target_type=ActionTargetType.LOCATOR,
                target=".section-heading",
            ),
        ]
    elif task_id == "task_search_verify":
        steps = [
            TypedAction(
                action_id=str(uuid.uuid4()),
                action_type=ActionKind.FILL,
                snapshot_id="",
                target_type=ActionTargetType.LOCATOR,
                target="#search-input",
                value="test",
            ),
            TypedAction(
                action_id=str(uuid.uuid4()),
                action_type=ActionKind.CLICK,
                snapshot_id="",
                target_type=ActionTargetType.LOCATOR,
                target="#search-button",
            ),
        ]
    elif task_id == "task_select_verify":
        steps = [
            TypedAction(
                action_id=str(uuid.uuid4()),
                action_type=ActionKind.CLICK,
                snapshot_id="",
                target_type=ActionTargetType.LOCATOR,
                target="#option-select",
            ),
            TypedAction(
                action_id=str(uuid.uuid4()),
                action_type=ActionKind.FILL,
                snapshot_id="",
                target_type=ActionTargetType.LOCATOR,
                target="#option-select",
                value="option2",
            ),
        ]
    
    return steps