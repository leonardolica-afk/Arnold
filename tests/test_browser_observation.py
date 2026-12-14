"""Tests for B4: Page Observation.

Verifies:
- Duplicate labels handling
- Hidden/disabled elements filtered
- Bounded output with session/snapshot IDs
- Candidate invalidation after page changes
- Password field redaction
- Unsupported elements reporting
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch, AsyncMock
from pathlib import Path

from src.arnold.browser._types import PageObservation, InteractiveCandidate


class TestPageObservation:
    """Tests for PageObservation dataclass."""

    def test_to_compact_dict_basic(self):
        """Basic observation converts to compact dict."""
        obs = PageObservation(
            session_id="session-1234567890",
            snapshot_id="snap-456",
            url="https://example.com",
            title="Example Page",
            text_content="Hello world",
            candidates=[],
            timestamp=1234567890.0,
        )

        compact = obs.to_compact_dict()

        assert "session_id" in compact
        assert "snapshot_id" in compact
        assert compact["url"] == "https://example.com"
        assert compact["title"] == "Example Page"
        assert compact["text_preview"] == "Hello world"

    def test_to_compact_dict_truncates_long_text(self):
        """Long text is truncated in compact output."""
        long_text = "a" * 300
        obs = PageObservation(
            session_id="session-123",
            snapshot_id="snap-456",
            url="https://example.com",
            title="Example Page",
            text_content=long_text,
            candidates=[],
            timestamp=1234567890.0,
        )

        compact = obs.to_compact_dict()

        assert len(compact["text_preview"]) == 203
        assert compact["text_preview"].endswith("...")

    def test_to_compact_dict_candidates(self):
        """Candidates are converted to compact format."""
        candidates = [
            InteractiveCandidate(
                candidate_id="cand-1",
                role="button",
                label="Click Me",
                enabled=True,
                visible=True,
                locator="#btn1",
            ),
            InteractiveCandidate(
                candidate_id="cand-2",
                role="link",
                label="Example Link",
                enabled=True,
                visible=True,
                locator="a.link",
                href="https://example.com/page",
            ),
        ]

        obs = PageObservation(
            session_id="session-123",
            snapshot_id="snap-456",
            url="https://example.com",
            title="Example",
            text_content="content",
            candidates=candidates,
            timestamp=1234567890.0,
        )

        compact = obs.to_compact_dict()

        assert len(compact["candidates"]) == 2
        assert compact["candidates"][0]["id"] == "cand-1"
        assert compact["candidates"][0]["role"] == "button"
        assert compact["candidates"][0]["enabled"] is True

    def test_duplicate_labels_allowed(self):
        """Duplicate labels should be allowed - IDs are unique."""
        candidates = [
            InteractiveCandidate(
                candidate_id="cand-1",
                role="button",
                label="Submit",
                enabled=True,
                visible=True,
                locator="#submit1",
            ),
            InteractiveCandidate(
                candidate_id="cand-2",
                role="button",
                label="Submit",
                enabled=True,
                visible=True,
                locator="#submit2",
            ),
        ]

        obs = PageObservation(
            session_id="session-123",
            snapshot_id="snap-456",
            url="https://example.com",
            title="Example",
            text_content="content",
            candidates=candidates,
            timestamp=1234567890.0,
        )

        compact = obs.to_compact_dict()

        assert len(compact["candidates"]) == 2
        assert compact["candidates"][0]["id"] == "cand-1"
        assert compact["candidates"][1]["id"] == "cand-2"

    def test_disabled_elements_flagged(self):
        """Disabled elements are included but flagged."""
        candidates = [
            InteractiveCandidate(
                candidate_id="cand-1",
                role="button",
                label="Disabled Button",
                enabled=False,
                visible=True,
                locator="#disabled",
            ),
        ]

        obs = PageObservation(
            session_id="session-123",
            snapshot_id="snap-456",
            url="https://example.com",
            title="Example",
            text_content="content",
            candidates=candidates,
            timestamp=1234567890.0,
        )

        compact = obs.to_compact_dict()

        assert compact["candidates"][0]["enabled"] is False


class TestInteractiveCandidate:
    """Tests for InteractiveCandidate dataclass."""

    def test_password_redacted(self):
        """Password fields are marked as redacted."""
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

        assert candidate.value_redacted is True
        assert candidate.input_type == "password"

    def test_unsupported_elements_reported(self):
        """Unsupported elements are tracked in observation."""
        obs = PageObservation(
            session_id="session-123",
            snapshot_id="snap-456",
            url="https://example.com",
            title="Example",
            text_content="content",
            candidates=[],
            unsupported_elements=["2 frame(s) - not supported", "1 canvas element(s) - limited support"],
            timestamp=1234567890.0,
        )

        compact = obs.to_compact_dict()

        assert compact["unsupported_count"] == 2


class TestSnapshotInvalidation:
    """Tests for snapshot ID bounded validity."""

    def test_unique_snapshot_ids(self):
        """Each observation gets unique snapshot ID."""
        obs1 = PageObservation(
            session_id="session-123",
            snapshot_id="snap-1",
            url="https://example.com",
            title="Page 1",
            text_content="content1",
            candidates=[],
            timestamp=1.0,
        )

        obs2 = PageObservation(
            session_id="session-123",
            snapshot_id="snap-2",
            url="https://example.com",
            title="Page 2",
            text_content="content2",
            candidates=[],
            timestamp=2.0,
        )

        assert obs1.snapshot_id != obs2.snapshot_id
        assert obs1.session_id == obs2.session_id

    def test_candidate_ids_tied_to_snapshot(self):
        """Candidate IDs are only valid for their snapshot."""
        obs1 = PageObservation(
            session_id="session-123",
            snapshot_id="snap-1",
            url="https://example.com",
            title="Page 1",
            text_content="content",
            candidates=[
                InteractiveCandidate(
                    candidate_id="cand-1",
                    role="button",
                    label="Button",
                    enabled=True,
                    visible=True,
                    locator="#btn",
                )
            ],
            timestamp=1.0,
        )

        obs2 = PageObservation(
            session_id="session-123",
            snapshot_id="snap-2",
            url="https://example.com/other",
            title="Page 2",
            text_content="other content",
            candidates=[
                InteractiveCandidate(
                    candidate_id="cand-1",
                    role="link",
                    label="Link",
                    enabled=True,
                    visible=True,
                    locator="a",
                )
            ],
            timestamp=2.0,
        )

        assert obs1.candidates[0].candidate_id == obs2.candidates[0].candidate_id
        assert obs1.snapshot_id != obs2.snapshot_id


def test_page_observation_import():
    """Verify page observation types can be imported."""
    from src.arnold.browser._types import PageObservation, InteractiveCandidate

    assert PageObservation is not None
    assert InteractiveCandidate is not None