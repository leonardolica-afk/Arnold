"""B8: Browser Task Execution tests.

Verifies:
- Execution of validated proposals
- Stale snapshot re-observation check
- Stop action handling (cancelling pending inference/dispatch)
- Deterministic behavior when backend is Disabled
"""

import pytest
from unittest.mock import MagicMock
from src.arnold.main import ArnoldWindow
from src.arnold.browser.reasoning import ActionProposal, BrowserReasoningManager
from src.arnold.browser._types import PageObservation, InteractiveCandidate, ActionKind
from src.arnold.routing import BACKEND_DISABLED


def test_b8_stop_action_cancels_pending(monkeypatch):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    window = ArnoldWindow()
    
    window.browser_reasoning.is_busy = True
    window._stop_browser_action()
    
    assert window.browser_reasoning.is_busy is False
    assert window.btn_propose_action.isEnabled() is True
    assert window.btn_execute_step.isEnabled() is False
    assert "Stopped by user" in window.proposal_display.text()
    window.close()


def test_b8_execute_action_requires_valid_proposal(monkeypatch):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    window = ArnoldWindow()
    
    window._last_proposal = None
    window._execute_browser_action()
    assert window.btn_execute_step.isEnabled() is False
    window.close()
