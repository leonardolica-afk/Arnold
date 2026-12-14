"""L5: Laya Decision Model Evaluation.

Framework for evaluating Laya's performance on recorded observations.

Provides:
- Evaluation dataset structures (adjustment vs. held-out).
- Evaluation runner to record selections, correctness, abstentions, and latency.
- Reporting of reliability per category.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional, Any, Dict, List
from ._types import PageObservation
from .laya_adapter import LayaDecisionAdapter, LayaDecision

@dataclass
class EvalExample:
    """A single evaluation case."""
    id: str
    goal: str
    obs: PageObservation
    expected_candidate_id: Optional[str]
    category: str # "valid", "ambiguous", "missing", "noise", "abstention"

@dataclass
class EvalReport:
    """Summary of evaluation results."""
    total: int
    correct: int
    abstentions: int
    failed: int
    latency_avg_ms: float
    category_failures: Dict[str, int] = field(default_factory=dict)

class LayaEvaluationRunner:
    """Runs evaluation on recorded browser observations."""

    def __init__(self, adapter: LayaDecisionAdapter) -> None:
        self.adapter = adapter
        self.adjustment_set: List[EvalExample] = []
        self.held_out_set: List[EvalExample] = []

    def load_dataset(self, examples: List[EvalExample], split_ratio: float = 0.33) -> None:
        """Splits examples into adjustment and held-out sets."""
        split_idx = int(len(examples) * split_ratio)
        self.adjustment_set = examples[:split_idx]
        self.held_out_set = examples[split_idx:]

    def run_evaluation(self, laya_agent: Any, examples: List[EvalExample]) -> EvalReport:
        """Runs inference on a set of examples and returns a report."""
        correct = 0
        abstentions = 0
        failed = 0
        latencies = []
        category_failures: Dict[str, int] = {}

        for ex in examples:
            result = self.adapter.predict_decision(ex.goal, ex.obs, laya_agent)
            latencies.append(result.latency_ms)

            # Analyze result
            is_correct = result.candidate_id == ex.expected_candidate_id
            
            if result.is_abstain:
                abstentions += 1
                if ex.expected_candidate_id is not None:
                    # Should not have abstained if there was a valid target
                    failed += 1
                    category_failures[ex.category] = category_failures.get(ex.category, 0) + 1
            elif is_correct:
                correct += 1
            else:
                failed += 1
                category_failures[ex.category] = category_failures.get(ex.category, 0) + 1

        return EvalReport(
            total=len(examples),
            correct=correct,
            abstentions=abstentions,
            failed=failed,
            latency_avg_ms=sum(latencies) / len(latencies) if latencies else 0.0,
            category_failures=category_failures
        )
