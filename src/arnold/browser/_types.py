from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional


class ActionKind(Enum):
    NAVIGATE = auto()
    FILL = auto()
    CLICK = auto()
    ASSERT_TEXT = auto()
    # B5: Typed actions
    CLICK_BY_ID = auto()
    FILL_BY_ID = auto()
    SELECT_BY_ID = auto()
    SCROLL = auto()
    READ = auto()


class ExecutionStatus(Enum):
    SUCCESS = auto()
    FAILURE = auto()
    ESCALATED = auto()


@dataclass
class BrowserAction:
    kind: ActionKind
    target: str
    value: str = ""


@dataclass
class BrowserObservation:
    url: str
    title: str
    text_content: str
    timestamp: float


@dataclass
class VerificationResult:
    success: bool
    message: str


@dataclass
class ExecutionResult:
    status: ExecutionStatus
    attempts: int
    error_message: str = ""


# B4: Page Observation Types

@dataclass
class InteractiveCandidate:
    """An interactive element candidate for automation."""
    candidate_id: str
    role: str  # button, link, input, checkbox, etc.
    label: str  # visible text or aria-label
    enabled: bool
    visible: bool
    locator: str  # CSS selector or xpath for this candidate
    href: Optional[str] = None  # for links
    input_type: Optional[str] = None  # for inputs: text, password, email, etc.
    value_redacted: bool = False  # true if value was redacted (password)


@dataclass
class PageObservation:
    """Bounded observation of the active page.
    
    Contains session/snapshot IDs, URL, title, text, and interactive candidates.
    Candidate IDs are valid only for this snapshot.
    """
    session_id: str
    snapshot_id: str
    url: str
    title: str
    text_content: str  # Treat as untrusted data
    candidates: list[InteractiveCandidate] = field(default_factory=list)
    unsupported_elements: list[str] = field(default_factory=list)  # frames, controls not supported
    timestamp: float = 0.0
    
    def to_compact_dict(self) -> dict:
        """Convert to compact dict for UI display."""
        return {
            "session_id": self.session_id[:8] + "...",
            "snapshot_id": self.snapshot_id[:8] + "...",
            "url": self.url[:50] + "..." if len(self.url) > 50 else self.url,
            "title": self.title[:30] + "..." if len(self.title) > 30 else self.title,
            "text_preview": self.text_content[:200] + "..." if len(self.text_content) > 200 else self.text_content,
            "candidates": [
                {
                    "id": c.candidate_id,
                    "role": c.role,
                    "label": c.label[:30] + "..." if len(c.label) > 30 else c.label,
                    "enabled": c.enabled,
                    "visible": c.visible,
                }
                for c in self.candidates
            ],
            "unsupported_count": len(self.unsupported_elements),
        }


# B5: Typed Actions for Local Fixture

class ActionTargetType(Enum):
    """Target types for typed actions."""
    CANDIDATE_ID = "candidate_id"
    LOCATOR = "locator"


@dataclass
class TypedAction:
    """A typed action referencing a candidate ID from a snapshot.
    
    Actions reference candidate IDs from a specific snapshot - IDs are only
    valid for that snapshot. Before execution, revalidates target and preconditions.
    """
    action_id: str
    action_type: ActionKind
    snapshot_id: str
    target_type: ActionTargetType = ActionTargetType.CANDIDATE_ID
    target: str = ""
    value: str = ""
    timeout_ms: int = 15000


@dataclass
class ActionResult:
    """Result of executing a typed action."""
    action_id: str
    success: bool
    message: str
    observation: Optional[PageObservation] = None
    
    def to_dict(self) -> dict:
        return {
            "action_id": self.action_id,
            "success": self.success,
            "message": self.message,
            "snapshot_id": self.observation.snapshot_id if self.observation else None,
        }
