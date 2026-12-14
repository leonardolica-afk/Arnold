"""B6: Multi-step fixture tasks tests.

Tests for task definitions, verification rules, and task execution.
"""

import pytest
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch

# Need to ensure a QApplication exists for QObject tests
from PySide6.QtWidgets import QApplication
import sys

# Create a global app instance for tests if it doesn't exist
if not QApplication.instance():
    app = QApplication(sys.argv)

from src.arnold.browser.tasks import (
    TaskDefinition,
    TaskResult,
    TaskStatus,
    get_task,
    get_all_tasks,
    create_task_steps,
    verify_open_section,
    verify_search_results,
    verify_select_option,
    TASK_REGISTRY,
)
from src.arnold.browser._types import (
    PageObservation,
    InteractiveCandidate as Candidate,
    ActionKind,
    ActionTargetType,
)


class TestTaskRegistry:
    """Test that task registry is properly populated."""

    def test_task_registry_has_three_tasks(self):
        """Registry should have exactly three tasks."""
        assert len(TASK_REGISTRY) == 3

    def test_task_open_section_exists(self):
        """Open Section task should exist."""
        task = get_task("task_open_section")
        assert task is not None
        assert task.name == "Open Section"
        assert "heading" in task.description.lower()

    def test_task_search_verify_exists(self):
        """Search & Verify task should exist."""
        task = get_task("task_search_verify")
        assert task is not None
        assert task.name == "Search & Verify"
        assert "search" in task.description.lower()

    def test_task_select_verify_exists(self):
        """Select & Verify task should exist."""
        task = get_task("task_select_verify")
        assert task is not None
        assert task.name == "Select & Verify"
        assert "select" in task.description.lower()

    def test_get_all_tasks_returns_list(self):
        """get_all_tasks should return a list."""
        tasks = get_all_tasks()
        assert isinstance(tasks, list)
        assert len(tasks) == 3


class TestVerificationRules:
    """Test code-owned verification rules."""

    def test_verify_open_section_passes_with_heading_in_text(self):
        """Verification passes when heading is in text content."""
        obs = PageObservation(
            session_id="test",
            snapshot_id="test",
            url="http://test",
            title="Test Section",
            text_content="Welcome to the Test Section Heading",
            candidates=[],
        )
        passed, reason = verify_open_section(obs, [])
        assert passed is True
        assert "heading" in reason.lower()

    def test_verify_open_section_passes_with_heading_candidate(self):
        """Verification passes when heading role candidate exists."""
        obs = PageObservation(
            session_id="test",
            snapshot_id="test",
            url="http://test",
            title="Test",
            text_content="Some content",
            candidates=[
                Candidate(
                    candidate_id="h1",
                    role="heading",
                    label="Section Title",
                    enabled=True,
                    visible=True,
                    locator="h1"
                )
            ],
        )
        passed, reason = verify_open_section(obs, [])
        assert passed is True

    def test_verify_open_section_fails_without_heading(self):
        """Verification fails when no heading found."""
        obs = PageObservation(
            session_id="test",
            snapshot_id="test",
            url="http://test",
            title="Test",
            text_content="Just some random content", # Removed word 'heading'
            candidates=[],
        )
        passed, reason = verify_open_section(obs, [])
        assert passed is False
        assert "not visible" in reason.lower()

    def test_verify_search_results_passes_with_result_text(self):
        """Verification passes when result text is present."""
        obs = PageObservation(
            session_id="test",
            snapshot_id="test",
            url="http://test",
            title="Search Results",
            text_content="Found 5 results for your query",
            candidates=[
                Candidate(candidate_id="r1", role="link", label="Result 1", enabled=True, visible=True, locator=".r1"),
                Candidate(candidate_id="r2", role="link", label="Result 2", enabled=True, visible=True, locator=".r2"),
            ],
        )
        passed, reason = verify_search_results(obs, [])
        assert passed is True

    def test_verify_search_results_passes_with_query_in_url(self):
        """Verification passes when query param in URL."""
        obs = PageObservation(
            session_id="test",
            snapshot_id="test",
            url="http://test/search?q=test",
            title="Results",
            text_content="No results text",
            candidates=[],
        )
        passed, reason = verify_search_results(obs, [])
        assert passed is True

    def test_verify_search_results_fails_without_results(self):
        """Verification fails when no results."""
        obs = PageObservation(
            session_id="test",
            snapshot_id="test",
            url="http://test",
            title="Home",
            text_content="Welcome to the home page",
            candidates=[],
        )
        passed, reason = verify_search_results(obs, [])
        assert passed is False

    def test_verify_select_option_passes_with_option2_text(self):
        """Verification passes when option 2 is in text."""
        obs = PageObservation(
            session_id="test",
            snapshot_id="test",
            url="http://test",
            title="Selection",
            text_content="You selected option 2",
            candidates=[],
        )
        passed, reason = verify_select_option(obs, [])
        assert passed is True

    def test_verify_select_option_passes_with_selected_candidate(self):
        """Verification passes when selected option found."""
        obs = PageObservation(
            session_id="test",
            snapshot_id="test",
            url="http://test",
            title="Form",
            text_content="Form content",
            candidates=[
                Candidate(
                    candidate_id="sel1",
                    role="combobox",
                    label="Select: option2",
                    enabled=True,
                    visible=True,
                    locator="#select"
                )
            ],
        )
        passed, reason = verify_select_option(obs, [])
        assert passed is True

    def test_verify_select_option_fails_without_selection(self):
        """Verification fails when no selection visible."""
        obs = PageObservation(
            session_id="test",
            snapshot_id="test",
            url="http://test",
            title="Form",
            text_content="Please choose something", # Removed word 'selected' if it was there
            candidates=[],
        )
        passed, reason = verify_select_option(obs, [])
        assert passed is False


class TestTaskSteps:
    """Test task step creation."""

    def test_create_task_steps_open_section(self):
        """Open Section task should have correct steps."""
        steps = create_task_steps("task_open_section")
        assert len(steps) == 2
        assert steps[0].action_type == ActionKind.CLICK
        assert steps[1].action_type == ActionKind.READ

    def test_create_task_steps_search_verify(self):
        """Search & Verify task should have correct steps."""
        steps = create_task_steps("task_search_verify")
        assert len(steps) == 2
        assert steps[0].action_type == ActionKind.FILL
        assert steps[1].action_type == ActionKind.CLICK

    def test_create_task_steps_select_verify(self):
        """Select & Verify task should have correct steps."""
        steps = create_task_steps("task_select_verify")
        assert len(steps) == 2
        assert steps[0].action_type == ActionKind.CLICK
        assert steps[1].action_type == ActionKind.FILL


class TestTaskResult:
    """Test TaskResult data class."""

    def test_task_result_to_dict(self):
        """TaskResult should serialize correctly."""
        result = TaskResult(
            task_id="task_test",
            task_name="Test Task",
            status=TaskStatus.PASSED,
            observed_evidence="Found heading element",
            failed_condition=None,
            elapsed_ms=123.45,
        )
        d = result.to_dict()
        assert d["task_id"] == "task_test"
        assert d["status"] == "passed"
        assert d["elapsed_ms"] == 123.45
        assert d["failed_condition"] is None

    def test_task_result_failed_to_dict(self):
        """Failed TaskResult should include failed_condition."""
        result = TaskResult(
            task_id="task_test",
            task_name="Test Task",
            status=TaskStatus.FAILED,
            observed_evidence="No heading found",
            failed_condition="Section heading not visible",
            elapsed_ms=50.0,
        )
        d = result.to_dict()
        assert d["status"] == "failed"
        assert d["failed_condition"] == "Section heading not visible"


class TestTaskExecution:
    """Test task execution with BACKEND_DISABLED."""

    @pytest.mark.asyncio
    async def test_execute_task_returns_result_dict(self):
        """execute_task should emit result dict."""
        from src.arnold.browser.session import BrowserSessionManager, BrowserSession, SessionState
        
        # Instantiate normally since it's a QObject
        manager = BrowserSessionManager()
        
        # Mock the driver
        mock_driver = MagicMock()
        mock_driver.execute = AsyncMock()
        mock_driver.observe_page = AsyncMock(return_value=PageObservation(
            session_id="test",
            snapshot_id="test",
            url="http://test",
            title="Test",
            text_content="Test Section Heading",
            candidates=[],
        ))
        
        # Setup session
        manager._session = BrowserSession(state=SessionState.OPEN)
        manager._session.driver = mock_driver
        manager._session.session_id = "test_session"
        
        # Mock task_result signal emit
        manager.task_result = MagicMock()
        
        # Mock _run_async to execute the coroutine immediately
        async def mock_run_async(coro):
            await coro
            
        with patch.object(manager, '_run_async', side_effect=lambda coro: asyncio.create_task(coro)):
            # Execute
            request_id = manager.execute_task("task_open_section")
            
            # Since it's async in a task, we might need to wait a bit or use a more direct approach
            # Actually, let's just wait for the tasks to finish
            await asyncio.sleep(0.1)
            
            # Should have called task_result signal
            assert manager.task_result.emit.called
            
            # Get the emitted result
            call_args = manager.task_result.emit.call_args
            result = call_args[0][1]
            
            assert "status" in result
            assert "observed_evidence" in result
            assert "elapsed_ms" in result


class TestBrokenFixtures:
    """Test that broken expected outcomes fail verification."""

    def test_broken_open_section_fails_verification(self):
        """Task with wrong expected heading should fail."""
        # Page has "Intro" but we expect "Heading"
        obs = PageObservation(
            session_id="test",
            snapshot_id="test",
            url="http://test",
            title="Test",
            text_content="Welcome to Intro", # No 'heading' or 'section'
            candidates=[],
        )
        passed, reason = verify_open_section(obs, [])
        assert passed is False

    def test_broken_search_results_fails_verification(self):
        """Task with no results should fail."""
        obs = PageObservation(
            session_id="test",
            snapshot_id="test",
            url="http://test",
            title="Empty",
            text_content="Nothing here", # No 'result'
            candidates=[],
        )
        passed, reason = verify_search_results(obs, [])
        assert passed is False

    def test_broken_select_option_fails_verification(self):
        """Task with wrong selection should fail."""
        obs = PageObservation(
            session_id="test",
            snapshot_id="test",
            url="http://test",
            title="Form",
            text_content="You chose something else", # No 'option 2' or 'option2'
            candidates=[],
        )
        passed, reason = verify_select_option(obs, [])
        assert passed is False
