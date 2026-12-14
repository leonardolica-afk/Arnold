"""L6: Tests for Hybrid Browser Task Controller."""

import pytest
from src.arnold.browser.hybrid_controller import HybridController
from src.arnold.browser.laya_adapter import LayaDecisionAdapter, LayaDecision
from src.arnold.browser._types import PageObservation, InteractiveCandidate
from unittest.mock import MagicMock

def test_hybrid_both_disabled():
    controller = HybridController(
        laya_adapter=MagicMock(),
        reasoning_manager=MagicMock(),
        enabled_laya=False,
        enabled_reasoning=False
    )
    obs = PageObservation("s1", "snap1", "url", "title", "text", [])
    action, source, _ = controller.get_action_proposal("goal", obs)
    assert source == "Stopped"
    assert action is None

def test_hybrid_decision_disabled_reasoning_enabled():
    controller = HybridController(
        laya_adapter=MagicMock(),
        reasoning_manager=MagicMock(),
        enabled_laya=False,
        enabled_reasoning=True
    )
    obs = PageObservation("s1", "snap1", "url", "title", "text", [])
    action, source, _ = controller.get_action_proposal("goal", obs)
    assert source == "ReasoningNeeded"
    assert action is None

def test_hybrid_local_success():
    laya_adapter = MagicMock()
    laya_adapter.predict_decision.return_value = LayaDecision(
        candidate_id="c1", is_abstain=False, is_valid=True, thought="Good"
    )
    controller = HybridController(
        laya_adapter=laya_adapter,
        reasoning_manager=MagicMock(),
        enabled_laya=True,
        enabled_reasoning=False
    )
    obs = PageObservation("s1", "snap1", "url", "title", "text", [InteractiveCandidate("c1", "b", "l", True, True, "l")])
    action, source, thought = controller.get_action_proposal("goal", obs, laya_agent=MagicMock())
    assert source == "LocalLaya"
    assert action is not None
    assert action.target == "c1"
    assert thought == "Good"

def test_hybrid_abstention_escalates_to_reasoning():
    laya_adapter = MagicMock()
    # Laya abstains
    laya_adapter.predict_decision.return_value = LayaDecision(
        is_abstain=True, thought="Uncertain"
    )
    controller = HybridController(
        laya_adapter=laya_adapter,
        reasoning_manager=MagicMock(),
        enabled_laya=True,
        enabled_reasoning=True
    )
    obs = PageObservation("s1", "snap1", "url", "title", "text", [InteractiveCandidate("c1", "b", "l", True, True, "l")])
    action, source, _ = controller.get_action_proposal("goal", obs, laya_agent=MagicMock())
    assert source == "ReasoningNeeded"
    assert action is None

def test_hybrid_abstention_no_reasoning_stops():
    laya_adapter = MagicMock()
    laya_adapter.predict_decision.return_value = LayaDecision(
        is_abstain=True, thought="Uncertain"
    )
    controller = HybridController(
        laya_adapter=laya_adapter,
        reasoning_manager=MagicMock(),
        enabled_laya=True,
        enabled_reasoning=False
    )
    obs = PageObservation("s1", "snap1", "url", "title", "text", [InteractiveCandidate("c1", "b", "l", True, True, "l")])
    action, source, reason = controller.get_action_proposal("goal", obs, laya_agent=MagicMock())
    assert source == "System"
    assert "Reasoning disabled" in reason
    assert action is None

def test_hybrid_local_failure_escalates():
    laya_adapter = MagicMock()
    laya_adapter.predict_decision.return_value = LayaDecision(
        is_valid=False, error_message="Invalid selection"
    )
    controller = HybridController(
        laya_adapter=laya_adapter,
        reasoning_manager=MagicMock(),
        enabled_laya=True,
        enabled_reasoning=True
    )
    obs = PageObservation("s1", "snap1", "url", "title", "text", [InteractiveCandidate("c1", "b", "l", True, True, "l")])
    action, source, _ = controller.get_action_proposal("goal", obs, laya_agent=MagicMock())
    assert source == "ReasoningNeeded"

def test_hybrid_deterministic_workflow():
    controller = HybridController(
        laya_adapter=MagicMock(),
        reasoning_manager=MagicMock()
    )
    obs = PageObservation("s1", "snap1", "url", "title", "text", [])
    
    # Task: task_open_section
    action, source, explanation = controller.get_action_proposal(
        "Open section", obs, task_id="task_open_section", step_index=0
    )
    assert source == "Deterministic"
    assert action is not None
    assert action.target == ".section-toggle"
    assert "Executing predefined step" in explanation
