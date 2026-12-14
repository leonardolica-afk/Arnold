"""L4: Tests for Laya Decision Adapter protocol and validation."""

import pytest
from src.arnold.browser.laya_runtime import LayaRuntime
from src.arnold.browser.laya_adapter import LayaDecisionAdapter, LayaDecision
from src.arnold.browser._types import PageObservation, InteractiveCandidate

class MockLayaAgent:
    def __init__(self, choice="c1", confidence=0.9):
        self.choice = choice
        self.confidence = confidence

    def predict(self, state, questions):
        return {
            "answers": {
                "selected_action": {
                    "choice": self.choice,
                    "probabilities": {self.choice: self.confidence},
                    "answer_confidence": self.confidence,
                }
            }
        }

def test_adapter_empty_candidates():
    runtime = LayaRuntime("dummy_checkpoint")
    adapter = LayaDecisionAdapter(runtime)
    
    obs = PageObservation(
        session_id="s1",
        snapshot_id="snap1",
        url="http://example.com",
        title="Example",
        text_content="hello",
        candidates=[]
    )
    
    decision = adapter.decide_next_action("Click login", obs)
    assert decision.is_abstain is True
    assert decision.checkpoint_id == "dummy_checkpoint"
    assert decision.latency_ms >= 0

def test_adapter_over_budget_candidates():
    runtime = LayaRuntime("dummy_checkpoint")
    adapter = LayaDecisionAdapter(runtime)
    
    candidates = [
        InteractiveCandidate(
            candidate_id=f"c{i}",
            role="button",
            label=f"Button {i}",
            enabled=True,
            visible=True,
            locator=f"#btn{i}"
        )
        for i in range(60)
    ]
    
    obs = PageObservation(
        session_id="s1",
        snapshot_id="snap1",
        url="http://example.com",
        title="Example",
        text_content="hello",
        candidates=candidates
    )
    
    decision = adapter.decide_next_action("Click button", obs, max_candidates=50)
    assert decision.is_valid is False
    assert "exceeds budget" in decision.error_message

def test_adapter_valid_selection():
    adapter = LayaDecisionAdapter("convaiinnovations/laya-typed-decisions")
    candidates = [
        InteractiveCandidate("c1", "button", "Submit", True, True, "#sub"),
        InteractiveCandidate("c2", "input", "Name", True, True, "#name"),
    ]
    obs = PageObservation("s1", "snap1", "http://example.com", "Form", "fill name", candidates)
    
    mock_agent = MockLayaAgent(choice="c1", confidence=0.85)
    decision = adapter.predict_decision("Submit form", obs, laya_agent=mock_agent)
    
    assert decision.is_valid is True
    assert decision.is_abstain is False
    assert decision.candidate_id == "c1"
    assert decision.scores["c1"] == 0.85

def test_adapter_invalid_candidate_membership_rejection():
    adapter = LayaDecisionAdapter("convaiinnovations/laya-typed-decisions")
    candidates = [
        InteractiveCandidate("c1", "button", "Submit", True, True, "#sub"),
    ]
    obs = PageObservation("s1", "snap1", "http://example.com", "Form", "fill name", candidates)
    
    # Agent picks c999 which is not in candidate set
    mock_agent = MockLayaAgent(choice="c999", confidence=0.9)
    decision = adapter.predict_decision("Submit form", obs, laya_agent=mock_agent)
    
    assert decision.is_valid is False
    assert "invalid candidate" in decision.error_message.lower()

def test_adapter_experimental_threshold_abstain():
    adapter = LayaDecisionAdapter("convaiinnovations/laya-typed-decisions", confidence_threshold=0.8)
    candidates = [
        InteractiveCandidate("c1", "button", "Submit", True, True, "#sub"),
    ]
    obs = PageObservation("s1", "snap1", "http://example.com", "Form", "fill name", candidates)
    
    # Confidence is 0.5 < threshold 0.8 -> Abstain
    mock_agent = MockLayaAgent(choice="c1", confidence=0.5)
    decision = adapter.predict_decision("Submit form", obs, laya_agent=mock_agent)
    
    assert decision.is_valid is True
    assert decision.is_abstain is True
    assert "low" in decision.thought.lower()
