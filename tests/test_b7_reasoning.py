"""B7: Browser Task Reasoning tests.

Verifies:
- Prompt construction with goal and observation
- JSON extraction and schema validation
- Rejection of unknown candidates and unsupported actions
- Isolation from chat history
"""

import pytest
import json
from src.arnold.browser.reasoning import (
    ActionProposal,
    build_reasoning_prompt,
    parse_and_validate_proposal,
)
from src.arnold.browser._types import (
    PageObservation,
    InteractiveCandidate,
    ActionKind,
)


@pytest.fixture
def mock_obs():
    return PageObservation(
        session_id="s1",
        snapshot_id="snap1",
        url="http://example.com",
        title="Example Page",
        text_content="Welcome to example page. Click button to proceed.",
        candidates=[
            InteractiveCandidate(
                candidate_id="e1",
                role="button",
                label="Proceed",
                enabled=True,
                visible=True,
                locator="#proceed-btn",
            )
        ],
    )


class TestReasoningPrompt:
    def test_build_prompt_includes_goal_and_obs(self, mock_obs):
        goal = "Click the proceed button"
        messages = build_reasoning_prompt(goal, mock_obs)
        
        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert messages[1]["role"] == "user"
        
        user_content = messages[1]["content"]
        assert goal in user_content
        assert mock_obs.title in user_content
        assert "e1" in user_content
        assert "Proceed" in user_content


class TestProposalValidation:
    def test_parse_valid_json_click(self, mock_obs):
        raw = '{"thought": "Clicking button", "action": "click", "candidate_id": "e1"}'
        proposal = parse_and_validate_proposal(raw, mock_obs)
        
        assert proposal.is_valid is True
        assert proposal.action_kind == ActionKind.CLICK
        assert proposal.candidate_id == "e1"
        assert proposal.is_abstain is False

    def test_parse_valid_json_abstain(self, mock_obs):
        raw = '{"thought": "Goal reached", "action": "ABSTAIN", "candidate_id": null}'
        proposal = parse_and_validate_proposal(raw, mock_obs)
        
        assert proposal.is_valid is True
        assert proposal.is_abstain is True

    def test_reject_unknown_candidate(self, mock_obs):
        raw = '{"thought": "Clicking invalid", "action": "click", "candidate_id": "e99"}'
        proposal = parse_and_validate_proposal(raw, mock_obs)
        
        assert proposal.is_valid is False
        assert "Unknown candidate_id" in proposal.validation_error

    def test_reject_unsupported_action(self, mock_obs):
        raw = '{"thought": "Doing bad thing", "action": "EXECUTE_SHELL", "candidate_id": "e1"}'
        proposal = parse_and_validate_proposal(raw, mock_obs)
        
        assert proposal.is_valid is False
        assert "Unsupported action kind" in proposal.validation_error

    def test_reject_malformed_json(self, mock_obs):
        raw = 'not json at all'
        proposal = parse_and_validate_proposal(raw, mock_obs)
        
        assert proposal.is_valid is False
        assert "Malformed JSON" in proposal.validation_error
