"""L5: Tests for Laya Decision Model Evaluation framework."""

import pytest
from src.arnold.browser.laya_eval import LayaEvaluationRunner, EvalExample, EvalReport
from src.arnold.browser.laya_adapter import LayaDecisionAdapter, LayaDecision
from src.arnold.browser._types import PageObservation, InteractiveCandidate

class MockLayaAgent:
    """Simulates Laya decisions for evaluation framework testing."""
    def __init__(self, outcomes):
        self.outcomes = outcomes # map of goal -> (choice, confidence)
        self.call_count = 0

    def predict(self, state, questions):
        # Extract goal from state string
        goal_line = [line for line in state.split("\n") if line.startswith("GOAL: ")][0]
        goal = goal_line.replace("GOAL: ", "")
        
        choice, confidence = self.outcomes.get(goal, ("ABSTAIN", 0.0))
        self.call_count += 1
        
        return {
            "answers": {
                "selected_action": {
                    "choice": choice,
                    "probabilities": {choice: confidence},
                    "answer_confidence": confidence,
                }
            }
        }

def test_eval_runner_full_metrics():
    adapter = LayaDecisionAdapter("dummy_checkpoint", confidence_threshold=0.5)
    runner = LayaEvaluationRunner(adapter)
    
    # Define test examples
    obs = PageObservation("s1", "snap1", "url", "title", "text", [
        InteractiveCandidate("c1", "button", "Submit", True, True, "#sub"),
        InteractiveCandidate("c2", "button", "Cancel", True, True, "#can"),
    ])
    
    examples = [
        EvalExample("e1", "Submit form", obs, "c1", "valid"), # Should be correct
        EvalExample("e2", "Cancel operation", obs, "c2", "valid"), # Should be incorrect (mock will say c1)
        EvalExample("e3", "Search", obs, None, "missing"), # Should abstain (correct)
    ]
    
    # Mock outcomes
    outcomes = {
        "Submit form": ("c1", 0.9),
        "Cancel operation": ("c1", 0.8), # WRONG selection
        "Search": ("ABSTAIN", 0.1), # Low confidence -> abstain
    }
    agent = MockLayaAgent(outcomes)
    
    report = runner.run_evaluation(agent, examples)
    
    assert report.total == 3
    assert report.correct == 1 # e1
    assert report.abstentions == 1 # e3
    assert report.failed == 1 # e2
    assert "valid" in report.category_failures
    assert report.category_failures["valid"] == 1
    assert report.latency_avg_ms >= 0

def test_eval_dataset_split():
    adapter = LayaDecisionAdapter("dummy_checkpoint")
    runner = LayaEvaluationRunner(adapter)
    
    examples = [EvalExample(str(i), "g", None, None, "c") for i in range(10)]
    runner.load_dataset(examples, split_ratio=0.3)
    
    assert len(runner.adjustment_set) == 3
    assert len(runner.held_out_set) == 7
