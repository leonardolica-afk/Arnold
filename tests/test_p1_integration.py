"""P1: Final integration verification tests.

Combines workflows:
- Hybrid browser execution & runtime failure fallback.
- Application state cleanup.
"""

import pytest
from src.arnold.browser.hybrid_controller import HybridController
from src.arnold.browser.laya_adapter import LayaDecisionAdapter, LayaDecision
from src.arnold.browser.laya_runtime import LayaRuntime, LayaState
from src.arnold.browser._types import PageObservation, InteractiveCandidate
from unittest.mock import MagicMock

def test_integration_hybrid_runtime_failure_fallback():
    """Verify decision runtime failure safely falls back to reasoning or stops."""
    # 1. Setup Laya runtime in FAILED state
    runtime = LayaRuntime("dummy_checkpoint")
    runtime.state = LayaState.FAILED

    # 2. Setup adapter
    adapter = LayaDecisionAdapter(runtime)

    # 3. Setup hybrid controller with reasoning enabled
    reasoning_manager = MagicMock()
    controller = HybridController(
        laya_adapter=adapter,
        reasoning_manager=reasoning_manager,
        enabled_laya=True,
        enabled_reasoning=True
    )

    # 4. Observation with candidates
    obs = PageObservation(
        session_id="s1", snapshot_id="snap1", url="http://example.com",
        title="Example", text_content="hello",
        candidates=[InteractiveCandidate("c1", "button", "Click Me", True, True, "#btn")]
    )

    # 5. When Laya agent is missing/fails, it should escalate or report safely
    # In our hybrid controller, if Laya predicts and fails or abstains, it escalates to Reasoning.
    # Let's test Laya prediction exception handling:
    failing_agent = MagicMock()
    failing_agent.predict.side_effect = Exception("Runtime crash")

    action, source, explanation = controller.get_action_proposal("Click button", obs, laya_agent=failing_agent)
    
    # Since Laya failed, it falls back to reasoning if enabled
    assert source == "ReasoningNeeded"

def test_integration_orphan_process_cleanup():
    """Verify Laya runtime process is terminated on stop."""
    runtime = LayaRuntime("dummy_checkpoint")
    runtime.state = LayaState.AVAILABLE
    mock_process = MagicMock()
    runtime._process = mock_process

    runtime.stop()
    mock_process.terminate.assert_called_once()
    assert runtime.state == LayaState.STOPPED
