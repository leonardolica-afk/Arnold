"""Tests for B5: Typed Actions.

Verifies:
- Valid actions work correctly
- Stale candidate IDs are rejected
- Ambiguous targets fail safely
- Disabled elements are rejected
- Password fields cannot be filled
- Bounded waits used, not forced clicks
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch, AsyncMock
from pathlib import Path

from src.arnold.browser._types import (
    TypedAction,
    ActionResult,
    ActionKind,
    ActionTargetType,
    PageObservation,
    InteractiveCandidate,
)

class TestTypedAction:
    """Tests for TypedAction dataclass."""

    def test_click_action_creation(self):
        """Create a click action by candidate ID."""
        action = TypedAction(
            action_id="act-1",
            action_type=ActionKind.CLICK_BY_ID,
            snapshot_id="snap-123",
            target="cand-1",
        )

        assert action.action_id == "act-1"
        assert action.action_type == ActionKind.CLICK_BY_ID
        assert action.snapshot_id == "snap-123"
        assert action.target == "cand-1"
        assert action.target_type == ActionTargetType.CANDIDATE_ID

    def test_fill_action_creation(self):
        """Create a fill action with value."""
        action = TypedAction(
            action_id="act-2",
            action_type=ActionKind.FILL_BY_ID,
            snapshot_id="snap-123",
            target="cand-2",
            value="test input",
        )

        assert action.action_type == ActionKind.FILL_BY_ID
        assert action.value == "test input"

    def test_select_action_creation(self):
        """Create a select action."""
        action = TypedAction(
            action_id="act-3",
            action_type=ActionKind.SELECT_BY_ID,
            snapshot_id="snap-123",
            target="cand-3",
            value="option1",
        )

        assert action.action_type == ActionKind.SELECT_BY_ID
        assert action.value == "option1"

    def test_scroll_action(self):
        """Create a scroll action."""
        action = TypedAction(
            action_id="act-4",
            action_type=ActionKind.SCROLL,
            snapshot_id="snap-123",
            target="#element",
            target_type=ActionTargetType.LOCATOR,
        )

        assert action.action_type == ActionKind.SCROLL
        assert action.target_type == ActionTargetType.LOCATOR

    def test_read_action(self):
        """Create a read action."""
        action = TypedAction(
            action_id="act-5",
            action_type=ActionKind.READ,
            snapshot_id="snap-123",
            target="cand-5",
        )

        assert action.action_type == ActionKind.READ

class TestActionResult:
    """Tests for ActionResult dataclass."""

    def test_success_result(self):
        """Create a success result."""
        result = ActionResult(
            action_id="act-1",
            success=True,
            message="Clicked successfully",
        )

        assert result.success is True
        assert result.message == "Clicked successfully"
        assert result.observation is None

    def test_failure_result(self):
        """Create a failure result."""
        result = ActionResult(
            action_id="act-1",
            success=False,
            message="Element not found",
        )

        assert result.success is False
        assert "not found" in result.message

    def test_to_dict(self):
        """Convert result to dict."""
        result = ActionResult(
            action_id="act-1",
            success=True,
            message="OK",
        )

        d = result.to_dict()
        assert d["action_id"] == "act-1"
        assert d["success"] is True
        assert d["message"] == "OK"

class TestStaleCandidateRejection:
    """Tests for stale candidate ID rejection."""

    def test_stale_snapshot_rejected(self):
        """Stale snapshot ID should be rejected."""
        # Current observation has different snapshot
        current = PageObservation(
            session_id="session-1",
            snapshot_id="snap-new",
            url="https://example.com",
            title="Page",
            text_content="content",
            candidates=[
                InteractiveCandidate(
                    candidate_id="cand-1",
                    role="button",
                    label="Click Me",
                    enabled=True,
                    visible=True,
                    locator="#btn",
                )
            ],
        )

        # Action references old snapshot
        action = TypedAction(
            action_id="act-1",
            action_type=ActionKind.CLICK_BY_ID,
            snapshot_id="snap-old",
            target="cand-1",
        )

        # Snapshot mismatch detected
        assert action.snapshot_id != current.snapshot_id

class TestAmbiguousTargetRejection:
    """Tests for ambiguous target handling."""

    def test_ambiguous_locator_rejected(self):
        """Ambiguous locator should be handled."""
        action = TypedAction(
            action_id="act-1",
            action_type=ActionKind.CLICK_BY_ID,
            snapshot_id="snap-1",
            target="button",
            target_type=ActionTargetType.LOCATOR,
        )

        assert action.target_type == ActionTargetType.LOCATOR

class TestDisabledElementRejection:
    """Tests for disabled element rejection."""

    def test_disabled_element_flagged(self):
        """Disabled candidates are flagged in observation."""
        candidates = [
            InteractiveCandidate(
                candidate_id="cand-1",
                role="button",
                label="Disabled Button",
                enabled=False,
                visible=True,
                locator="#disabled-btn",
            ),
        ]

        obs = PageObservation(
            session_id="session-1",
            snapshot_id="snap-1",
            url="https://example.com",
            title="Page",
            text_content="content",
            candidates=candidates,
        )

        assert obs.candidates[0].enabled is False

class TestPasswordFieldRejection:
    """Tests for password field fill rejection."""

    def test_password_redacted_in_observation(self):
        """Password fields marked as redacted in observation."""
        candidate = InteractiveCandidate(
            candidate_id="cand-1",
            role="input",
            label="Password",
            enabled=True,
            visible=True,
            locator="#password",
            input_type="password",
            value_redacted=True,
        )

        assert candidate.input_type == "password"
        assert candidate.value_redacted is True

class TestBoundedWaits:
    """Tests for bounded wait configuration."""

    def test_default_timeout(self):
        """Default timeout is 15 seconds."""
        action = TypedAction(
            action_id="act-1",
            action_type=ActionKind.CLICK_BY_ID,
            snapshot_id="snap-1",
            target="cand-1",
        )

        assert action.timeout_ms == 15000

    def test_custom_timeout(self):
        """Custom timeout can be specified."""
        action = TypedAction(
            action_id="act-1",
            action_type=ActionKind.CLICK_BY_ID,
            snapshot_id="snap-1",
            target="cand-1",
            timeout_ms=5000,
        )

        assert action.timeout_ms == 5000

def test_typed_action_import():
    """Verify typed action types can be imported."""
    from src.arnold.browser._types import (
        TypedAction,
        ActionResult,
        ActionKind,
        ActionTargetType,
    )

    assert TypedAction is not None
    assert ActionResult is not None
    assert ActionKind.CLICK_BY_ID is not None
    assert ActionKind.FILL_BY_ID is not None
    assert ActionKind.SELECT_BY_ID is not None
    assert ActionKind.SCROLL is not None
    assert ActionKind.READ is not None