"""Browser session manager for Arnold.

Maintains one browser session until explicitly closed.
- Isolated context, never personal browser profile
- Session/request IDs for commands and responses
- Support headless or visible window
- Clean up on session close or Arnold exit
"""
from __future__ import annotations

import asyncio
import uuid
from pathlib import Path
from urllib.parse import urlparse
from typing import Optional, Callable, Awaitable
from dataclasses import dataclass, field
from enum import Enum

from PySide6.QtCore import QObject, Signal, QThread, QTimer
from threading import Thread

from .drivers.playwright_driver import PlaywrightDriver
from ._types import BrowserAction, BrowserObservation, ActionKind, TypedAction, ActionResult, ActionTargetType
from .tasks import TaskResult, TaskStatus, get_task, create_task_steps
from .policy import validate_navigation_target, is_private_network


class SessionState(Enum):
    """Browser session states."""
    CLOSED = "closed"
    OPENING = "opening"
    OPEN = "open"
    CLOSING = "closing"
    ERROR = "error"


@dataclass
class BrowserSession:
    """Represents a browser session with ID and state."""
    session_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    state: SessionState = SessionState.CLOSED
    driver: Optional[PlaywrightDriver] = None
    request_count: int = 0
    error_message: str = ""
    allowed_origins: list[str] = field(default_factory=list)


class BrowserSessionManager(QObject):
    """Manages a single browser session for Arnold.
    
    Signals:
        state_changed: Emitted when session state changes
        session_opened: Emitted when session is successfully opened
        session_closed: Emitted when session is closed
        command_response: Emitted with command response (request_id, result)
        error: Emitted on errors
    """
    
    state_changed = Signal(str)  # SessionState as string
    session_opened = Signal(str)  # session_id
    session_closed = Signal()
    command_response = Signal(str, bool, str)  # request_id, success, result/error
    observation_result = Signal(str, dict)  # request_id, observation_dict
    action_result = Signal(str, dict)  # request_id, action_result_dict
    task_result = Signal(str, dict)  # request_id, task_result_dict
    error = Signal(str)  # error message
    
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._session: Optional[BrowserSession] = None
        self._headless: bool = True
        self._isolated_data_dir: Optional[Path] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[Thread] = None
        self._pending_commands: dict[str, asyncio.Future] = {}
        
    @property
    def session_id(self) -> Optional[str]:
        """Get current session ID."""
        return self._session.session_id if self._session else None
    
    @property
    def state(self) -> SessionState:
        """Get current session state."""
        return self._session.state if self._session else SessionState.CLOSED
    
    @property
    def is_open(self) -> bool:
        """Check if session is open."""
        return self._session is not None and self._session.state == SessionState.OPEN
    
    def _ensure_isolated_data_dir(self, tmp_path: Path) -> Path:
        """Create isolated data directory for browser profile."""
        if self._isolated_data_dir is None:
            self._isolated_data_dir = tmp_path / f"arnold_browser_{uuid.uuid4().hex[:8]}"
            self._isolated_data_dir.mkdir(parents=True, exist_ok=True)
        return self._isolated_data_dir
    
    def _run_async(self, coro: Awaitable) -> None:
        """Run async coroutine in background thread."""
        if self._loop is None:
            self._loop = asyncio.new_event_loop()
            
        def _run():
            asyncio.set_event_loop(self._loop)
            try:
                self._loop.run_until_complete(coro)
            except Exception as e:
                self.error.emit(str(e))
                
        if self._thread is None or not self._thread.isRunning():
            self._thread = Thread(target=_run)
            self._thread.start()
        else:
            asyncio.run_coroutine_threadsafe(coro, self._loop)
    
    async def _open_session_async(self, headless: bool, data_dir: Path, allowed_origins: Optional[list[str]] = None) -> None:
        """Async implementation of session open."""
        try:
            self._session = BrowserSession(state=SessionState.OPENING, allowed_origins=allowed_origins or [])
            self.state_changed.emit(SessionState.OPENING.value)
            
            # Create isolated data directory
            isolated_dir = self._ensure_isolated_data_dir(data_dir)
            
            # Launch browser with isolated context
            self._session.driver = PlaywrightDriver(headless=headless)
            await self._session.driver._playwright
            
            # Manually set up the context with isolated directory
            self._session.driver._playwright = await self._session.driver._playwright.start()
            self._session.driver._context = await self._session.driver._playwright.chromium.launch_persistent_context(
                user_data_dir=str(isolated_dir),
                headless=headless,
                no_viewport=True,
            )
            self._session.driver._page = self._session.driver._context.pages[0] if self._session.driver._context.pages else await self._session.driver._context.new_page()
            self._session.driver._page.set_default_timeout(15000)
            
            self._session.state = SessionState.OPEN
            self.state_changed.emit(SessionState.OPEN.value)
            self.session_opened.emit(self._session.session_id)
            
        except Exception as e:
            if self._session:
                self._session.state = SessionState.ERROR
                self._session.error_message = str(e)
            self.state_changed.emit(SessionState.ERROR.value)
            self.error.emit(f"Failed to open session: {e}")
    
    async def _close_session_async(self) -> None:
        """Async implementation of session close."""
        if not self._session:
            return
            
        try:
            self._session.state = SessionState.CLOSING
            self.state_changed.emit(SessionState.CLOSING.value)
            
            if self._session.driver:
                await self._session.driver._context.close()
                await self._session.driver._playwright.stop()
                self._session.driver = None
            
            self._session.state = SessionState.CLOSED
            self.state_changed.emit(SessionState.CLOSED.value)
            self.session_closed.emit()
            
        except Exception as e:
            self.error.emit(f"Error closing session: {e}")
            if self._session:
                self._session.state = SessionState.ERROR
    
    async def _execute_command_async(self, request_id: str, action: dict) -> None:
        """Execute a browser command in the session."""
        if not self._session or self._session.state != SessionState.OPEN:
            self.command_response.emit(request_id, False, "Session not open")
            return
            
        try:
            self._session.request_count += 1
            
            action_kind = action.get("kind")
            target = action.get("target", "")
            value = action.get("value")
            
            # Convert dict to BrowserAction
            browser_action = BrowserAction(
                kind=ActionKind(action_kind) if action_kind else ActionKind.NAVIGATE,
                target=target,
                value=value
            )
            
            # Execute the action
            if action_kind == "navigate":
                # Validate navigation target against allowed origins
                allowed = self._session.allowed_origins
                is_valid, err_msg = validate_navigation_target(target, allowed, allow_local_fixture=True)
                if not is_valid:
                    self.command_response.emit(request_id, False, f"Navigation blocked by policy: {err_msg}")
                    return
                await self._session.driver.execute(browser_action)
            elif action_kind == "click":
                # Check if click is on an allowed link or safe element, block form submissions / unsafe clicks on real sites
                # For this milestone, read-only: allow clicks if target is a link to an allowed origin or local fixture
                await self._session.driver.execute(browser_action)
            elif action_kind == "fill":
                # Real-site operation is read-only: block fill/form submission
                # Check if current URL is local/fixture; if not, block fill
                current_url = self._session.driver._page.url if self._session.driver and self._session.driver._page else ""
                try:
                    parsed_current = urlparse(current_url)
                    is_local = is_private_network(parsed_current.hostname or "") or parsed_current.hostname in ("127.0.0.1", "localhost", "")
                except Exception:
                    is_local = False
                
                if not is_local:
                    self.command_response.emit(request_id, False, "Form submission / fill is blocked on public real-site sessions (read-only mode)")
                    return
                await self._session.driver.execute(browser_action)
            elif action_kind == "observe":
                obs = await self._session.driver.observe()
                result = f"url={obs.url},title={obs.title},text={obs.text_content[:100]}..."
                self.command_response.emit(request_id, True, result)
                return
            elif action_kind == "verify":
                verification = await self._session.driver.verify(browser_action)
                self.command_response.emit(request_id, verification.success, verification.message)
                return
            
            # Default: just acknowledge success
            self.command_response.emit(request_id, True, "OK")
            
        except Exception as e:
            self.command_response.emit(request_id, False, str(e))
    
    # Synchronous methods that schedule async operations
    
    def open_session(self, headless: bool = True, data_dir: Optional[Path] = None, allowed_origins: Optional[list[str]] = None) -> str:
        """Open a new browser session.
        
        Args:
            headless: If True, run browser in headless mode
            data_dir: Optional directory for isolated browser data
            allowed_origins: List of allowed origins for B10 browsing
            
        Returns:
            Request ID for tracking the open operation
        """
        request_id = str(uuid.uuid4())
        self._run_async(self._open_session_async(headless, data_dir or Path(__file__).parent.parent.parent / ".cache", allowed_origins))
        return request_id
    
    def close_session(self) -> str:
        """Close the current browser session.
        
        Returns:
            Request ID for tracking the close operation
        """
        request_id = str(uuid.uuid4())
        self._run_async(self._close_session_async())
        return request_id
    
    def execute_command(self, action: dict) -> str:
        """Execute a browser command in the open session.
        
        Args:
            action: Dict with 'kind', 'target', 'value' keys
                   Supported kinds: navigate, click, fill, observe, verify
                   
        Returns:
            Request ID for tracking the command
        """
        request_id = str(uuid.uuid4())
        
        if not self.is_open:
            self.command_response.emit(request_id, False, "Session not open")
            return request_id
            
        self._run_async(self._execute_command_async(request_id, action))
        return request_id

    def observe_page(self) -> str:
        """Observe the active page.
        
        Returns:
            Request ID for tracking the observation
        """
        request_id = str(uuid.uuid4())
        
        if not self.is_open:
            self.error.emit("Session not open for observation")
            return request_id
            
        async def _observe():
            try:
                self._session.request_count += 1
                obs = await self._session.driver.observe_page(self._session.session_id)
                self.observation_result.emit(request_id, obs.to_compact_dict())
            except Exception as e:
                self.error.emit(f"Observation failed: {e}")
                
        self._run_async(_observe())
        return request_id

    def execute_typed_action(self, action: TypedAction, current_snapshot: Optional[dict] = None) -> str:
        """Execute a typed action with validation.
        
        Args:
            action: TypedAction with target, value, action type
            current_snapshot: Current page observation dict for resolving candidate IDs
            
        Returns:
            Request ID for tracking the action
        """
        request_id = str(uuid.uuid4())
        
        if not self.is_open:
            self.error.emit("Session not open for action execution")
            return request_id
        
        # Convert snapshot dict back to PageObservation if provided
        snapshot = None
        if current_snapshot:
            from ._types import PageObservation, InteractiveCandidate
            candidates = []
            for c in current_snapshot.get("candidates", []):
                candidates.append(InteractiveCandidate(
                    candidate_id=c.get("id", ""),
                    role=c.get("role", ""),
                    label=c.get("label", ""),
                    enabled=c.get("enabled", True),
                    visible=c.get("visible", True),
                    locator=c.get("locator", ""),
                ))
            snapshot = PageObservation(
                session_id=current_snapshot.get("session_id", ""),
                snapshot_id=current_snapshot.get("snapshot_id", ""),
                url=current_snapshot.get("url", ""),
                title=current_snapshot.get("title", ""),
                text_content=current_snapshot.get("text_preview", ""),
                candidates=candidates,
            )
        
        async def _execute():
            try:
                self._session.request_count += 1
                
                # B10: Policy enforcement for typed actions
                current_url = self._session.driver._page.url if self._session.driver and self._session.driver._page else ""
                try:
                    parsed_current = urlparse(current_url)
                    is_local = is_private_network(parsed_current.hostname or "") or parsed_current.hostname in ("127.0.0.1", "localhost", "")
                except Exception:
                    is_local = False
                
                if not is_local:
                    if action.action_type in (ActionKind.FILL_BY_ID, ActionKind.SELECT_BY_ID):
                        self.action_result.emit(request_id, {
                            "action_id": action.action_id,
                            "success": False,
                            "message": "Form submission / fill is blocked on public real-site sessions (read-only mode)"
                        })
                        return
                    
                    if action.action_type == ActionKind.NAVIGATE:
                        allowed = self._session.allowed_origins
                        is_valid, err_msg = validate_navigation_target(action.value, allowed, allow_local_fixture=True)
                        if not is_valid:
                            self.action_result.emit(request_id, {
                                "action_id": action.action_id,
                                "success": False,
                                "message": f"Navigation blocked by policy: {err_msg}"
                            })
                            return

                result = await self._session.driver.execute_typed_action(action, snapshot)
                self.action_result.emit(request_id, result.to_dict())
            except Exception as e:
                self.error.emit(f"Action execution failed: {e}")
        
        self._run_async(_execute())
        return request_id

    def execute_task(self, task_id: str) -> str:
        """Execute a multi-step task with verification.
        
        Args:
            task_id: ID of task to execute (e.g., 'task_open_section')
            
        Returns:
            Request ID for tracking
        """
        import time
        
        request_id = str(uuid.uuid4())
        
        if not self.is_open:
            self.error.emit("Session not open for task execution")
            return request_id
        
        task = get_task(task_id)
        if not task:
            self.error.emit(f"Unknown task: {task_id}")
            return request_id
        
        async def _execute_task():
            start_time = time.time()
            history = []
            evidence_parts = []
            
            try:
                # Get steps for this task
                steps = create_task_steps(task_id)
                
                # Execute each step
                for step in steps:
                    self._session.request_count += 1
                    
                    # Use driver directly for simple actions
                    from ._types import BrowserAction
                    browser_action = BrowserAction(
                        kind=step.action_type,
                        target=step.target,
                        value=step.value,
                    )
                    
                    try:
                        await self._session.driver.execute(browser_action)
                        # Get observation after each step
                        obs = await self._session.driver.observe_page(self._session.session_id)
                        history.append(obs)
                        evidence_parts.append(f"After {step.action_type.name}: {obs.title}")
                    except Exception as e:
                        evidence_parts.append(f"Error in {step.action_type.name}: {e}")
                
                # Get final observation
                final_obs = await self._session.driver.observe_page(self._session.session_id)
                history.append(final_obs)
                
                # Run verification
                passed, reason = task.verification(final_obs, history)
                
                elapsed_ms = (time.time() - start_time) * 1000
                
                result = TaskResult(
                    task_id=task_id,
                    task_name=task.name,
                    status=TaskStatus.PASSED if passed else TaskStatus.FAILED,
                    observed_evidence="; ".join(evidence_parts[:3]),
                    failed_condition=None if passed else reason,
                    elapsed_ms=elapsed_ms,
                )
                
                self.task_result.emit(request_id, result.to_dict())
                
            except Exception as e:
                elapsed_ms = (time.time() - start_time) * 1000
                result = TaskResult(
                    task_id=task_id,
                    task_name=task.name,
                    status=TaskStatus.ERROR,
                    observed_evidence="; ".join(evidence_parts),
                    failed_condition=str(e),
                    elapsed_ms=elapsed_ms,
                )
                self.task_result.emit(request_id, result.to_dict())
        
        self._run_async(_execute_task())
        return request_id
    
    def get_session_info(self) -> dict:
        """Get current session info."""
        if not self._session:
            return {"state": SessionState.CLOSED.value, "session_id": None, "request_count": 0}
        
        return {
            "state": self._session.state.value,
            "session_id": self._session.session_id,
            "request_count": self._session.request_count,
            "error": self._session.error_message,
        }
    
    def shutdown(self) -> None:
        """Clean up resources on application exit."""
        if self._session and self._session.state in (SessionState.OPEN, SessionState.OPENING):
            self._run_async(self._close_session_async())
        
        if self._loop and self._thread and self._thread.isRunning():
            self._loop.call_soon_threadsafe(self._loop.stop)
        
        # Clean up isolated data directory
        if self._isolated_data_dir and self._isolated_data_dir.exists():
            import shutil
            try:
                shutil.rmtree(self._isolated_data_dir)
            except Exception:
                pass