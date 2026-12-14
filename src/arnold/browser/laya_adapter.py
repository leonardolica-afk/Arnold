"""L4: Laya Decision Adapter.

Provides a clean interface between Arnold's browser observations and the Laya 
decision model. Handles input mapping, candidate validation, and result translation.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional, Any, Dict, List

from ._types import PageObservation, ActionKind, InteractiveCandidate

@dataclass
class LayaDecision:
    """The result of a Laya decision."""
    candidate_id: Optional[str] = None
    is_abstain: bool = False
    scores: Dict[str, float] = field(default_factory=dict)
    checkpoint_id: str = ""
    latency_ms: float = 0.0
    thought: str = ""
    is_valid: bool = True
    error_message: Optional[str] = None

class LayaDecisionAdapter:
    """Adapts Arnold's browser state to Laya's decision format."""

    def __init__(self, checkpoint_id: str = "convaiinnovations/laya-typed-decisions", confidence_threshold: float = 0.5) -> None:
        if hasattr(checkpoint_id, "checkpoint_path"):
            self.checkpoint_id = checkpoint_id.checkpoint_path
        else:
            self.checkpoint_id = str(checkpoint_id)
        self.confidence_threshold = confidence_threshold  # Experimental

    def build_laya_input(self, goal: str, observation: PageObservation) -> tuple[str, Dict[str, Any]]:
        """Construct Laya state string and questions."""
        state_str = (
            f"GOAL: {goal}\n"
            f"URL: {observation.url}\n"
            f"TITLE: {observation.title}\n"
            f"CONTENT: {observation.text_content[:1000]}"
        )

        criteria = {
            c.candidate_id: f"{c.role}: {c.label}" 
            for c in observation.candidates
        }
        
        questions = {
            "selected_action": {
                "type": "choice",
                "instructions": f"Which element should be used next to achieve: {goal}?",
                "criteria": criteria
            }
        }
        return state_str, questions

    def predict_decision(
        self, 
        goal: str, 
        observation: PageObservation,
        laya_agent: Any = None,
        max_candidates: int = 50
    ) -> LayaDecision:
        """
        Map observation and goal to Laya's input format and return a typed decision.
        """
        start_time = time.time()
        
        # 1. Validation: Stale or empty candidates
        if not observation.candidates:
            return LayaDecision(
                is_abstain=True, 
                thought="No candidates available", 
                checkpoint_id=self.checkpoint_id,
                latency_ms=(time.time() - start_time) * 1000
            )

        # 2. Budget check: Do not silently truncate away relevant candidates
        if len(observation.candidates) > max_candidates:
            return LayaDecision(
                is_valid=False,
                error_message=f"Candidate count ({len(observation.candidates)}) exceeds budget ({max_candidates})",
                checkpoint_id=self.checkpoint_id,
                latency_ms=(time.time() - start_time) * 1000
            )

        # 3. Build input
        state, questions = self.build_laya_input(goal, observation)

        if laya_agent is None:
            # Synthetic / fallback when no agent is passed
            return LayaDecision(
                is_abstain=True,
                thought="No laya_agent provided",
                checkpoint_id=self.checkpoint_id,
                latency_ms=(time.time() - start_time) * 1000
            )

        try:
            # 4. Inference
            out = laya_agent.predict(state, questions)
            
            ans = out.get("answers", {}).get("selected_action", {})
            selected_id = ans.get("choice")
            probs = ans.get("probabilities", {})
            confidence = ans.get("answer_confidence", 0.0)

            latency = (time.time() - start_time) * 1000
            
            # 5. Result Validation: Membership check
            valid_ids = {c.candidate_id for c in observation.candidates}
            if selected_id == "ABSTAIN":
                return LayaDecision(
                    is_abstain=True,
                    checkpoint_id=self.checkpoint_id,
                    latency_ms=latency,
                    scores=probs,
                    thought="Laya explicitly abstained"
                )
            
            if selected_id not in valid_ids:
                return LayaDecision(
                    is_valid=False,
                    error_message=f"Laya selected invalid candidate: {selected_id}",
                    checkpoint_id=self.checkpoint_id,
                    latency_ms=latency
                )
            
            # 6. Experimental Threshold
            if confidence < self.confidence_threshold:
                return LayaDecision(
                    is_abstain=True,
                    thought=f"Confidence too low: {confidence:.2f} < {self.confidence_threshold}",
                    checkpoint_id=self.checkpoint_id,
                    latency_ms=latency,
                    scores=probs
                )

            return LayaDecision(
                candidate_id=selected_id,
                scores=probs,
                checkpoint_id=self.checkpoint_id,
                latency_ms=latency,
                thought="Selected via Laya forward pass"
            )

        except Exception as e:
            return LayaDecision(
                is_valid=False,
                error_message=str(e),
                checkpoint_id=self.checkpoint_id,
                latency_ms=(time.time() - start_time) * 1000
            )

    def decide_next_action(
        self,
        goal: str,
        observation: PageObservation,
        laya_agent: Any = None,
        max_candidates: int = 50
    ) -> LayaDecision:
        """Alias for predict_decision."""
        return self.predict_decision(goal, observation, laya_agent=laya_agent, max_candidates=max_candidates)
