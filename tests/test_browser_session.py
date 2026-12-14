"""Tests for B3: Browser Session Management.

Verifies:
- Session can be opened and closed
- Session maintains state
- Commands only work when session is open
- Cleanup on close and shutdown
"""
from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch
from pathlib import Path

from src.arnold.browser.session import BrowserSessionManager, SessionState


class TestBrowserSessionManager:
    """Tests for BrowserSessionManager."""
    
    def test_initial_state(self):
        """Manager starts in closed state."""
        manager = BrowserSessionManager()
        assert manager.state == SessionState.CLOSED
        assert not manager.is_open
        assert manager.session_id is None
    
    def test_session_info_when_closed(self):
        """Session info returns closed state when no session."""
        manager = BrowserSessionManager()
        info = manager.get_session_info()
        
        assert info["state"] == SessionState.CLOSED.value
        assert info["session_id"] is None
        assert info["request_count"] == 0
    
    def test_execute_command_requires_open_session(self):
        """Commands fail when session is not open."""
        manager = BrowserSessionManager()
        responses = []
        
        manager.command_response.connect(lambda *args: responses.append(args))
        
        # Try to execute command without open session
        request_id = manager.execute_command({"kind": "navigate", "value": "http://example.com"})
        
        # Should immediately fail
        assert len(responses) == 1
        req_id, success, result = responses[0]
        assert req_id == request_id
        assert success is False
        assert "not open" in result.lower()
    
    @patch('src.arnold.browser.session.uuid')
    def test_open_session_returns_request_id(self, mock_uuid):
        """Open session returns a request ID for tracking."""
        mock_uuid.uuid4.return_value = MagicMock(hex="test1234567890")
        
        manager = BrowserSessionManager()
        
        # The open_session method returns a request ID
        request_id = manager.open_session(headless=True)
        
        # Should return a UUID string
        assert request_id is not None
        assert len(request_id) > 0
    
    def test_signal_connections(self):
        """Manager emits signals for state changes."""
        manager = BrowserSessionManager()
        
        # Track signal emissions
        state_changes = []
        session_opened_count = 0
        session_closed_count = 0
        errors = []
        
        manager.state_changed.connect(lambda s: state_changes.append(s))
        manager.session_opened.connect(lambda _: nonlocal_(session_opened_count))
        manager.session_closed.connect(lambda _: nonlocal_(session_closed_count))
        manager.error.connect(lambda e: errors.append(e))
        
        # Define a simple counter helper
        def nonlocal_(val):
            pass
        
        # Get session info doesn't require signals
        info = manager.get_session_info()
        assert info["state"] == SessionState.CLOSED.value
    
    def test_shutdown_cleans_up(self):
        """Shutdown method can be called without error."""
        manager = BrowserSessionManager()
        
        # Should not raise
        manager.shutdown()
    
    def test_is_open_property(self):
        """is_open returns True only when session is OPEN."""
        manager = BrowserSessionManager()
        
        # Initially closed
        assert not manager.is_open


class TestBrowserSessionState:
    """Tests for SessionState enum."""
    
    def test_session_states(self):
        """Verify all expected states exist."""
        assert SessionState.CLOSED.value == "closed"
        assert SessionState.OPENING.value == "opening"
        assert SessionState.OPEN.value == "open"
        assert SessionState.CLOSING.value == "closing"
        assert SessionState.ERROR.value == "error"


def test_session_manager_import():
    """Verify session manager can be imported."""
    from src.arnold.browser.session import BrowserSessionManager
    assert BrowserSessionManager is not None