"""B9: Multi-step task runner tests."""

import pytest
import time
from src.arnold.browser.task_runner import BrowserTaskRunner, RunnerState
from src.arnold.browser._types import PageObservation, ActionKind, TypedAction
from src.arnold.browser.reasoning import ActionProposal

class TestTaskRunner:
    def test_initial_state(self):
        runner = BrowserTaskRunner()
        assert runner.state == RunnerState.IDLE

    def test_stop_cancels_running(self):
        runner = BrowserTaskRunner()
        runner.state = RunnerState.RUNNING
        runner.request_stop()
        assert runner.state == RunnerState.STOPPING
        assert runner._stop_requested is True

    def test_loop_detection(self):
        runner = BrowserTaskRunner()
        # Step 1
        runner._action_history.append(("click", "btn1", None))
        # Step 2: Same action
        assert runner.evaluate_progress("click", "btn1", None) is False
        # Step 3: Different action
        assert runner.evaluate_progress("click", "btn2", None) is True

    def test_translation_to_typed_action(self):
        runner = BrowserTaskRunner()
        proposal = ActionProposal(
            thought="test",
            action_kind=ActionKind.CLICK,
            candidate_id="e1",
            is_valid=True
        )
        typed_action = runner.translate_proposal_to_typed_action(proposal)
        assert typed_action is not None
        assert typed_action.action_type == ActionKind.CLICK_BY_ID
        assert typed_action.target == "e1"

    def test_abstain_returns_none(self):
        runner = BrowserTaskRunner()
        proposal = ActionProposal(thought="test", is_abstain=True, is_valid=True)
        assert runner.translate_proposal_to_typed_action(proposal) is None

    def test_task_deadline_reached(self):
        runner = BrowserTaskRunner()
        runner._task_deadline = time.time() - 10
        assert runner.is_deadline_reached() is True
