"""L6: Hybrid Browser Task Controller.

Orchestrates action proposals using:
1. Deterministic workflow (Rule-based).
2. Local Laya decision model (LayaAdapter).
3. Remote reasoning backend (ReasoningManager/ChatRouter).
"""

from __future__ import annotations

import time
from typing import Optional, Any, Tuple
from ._types import PageObservation, ActionKind, TypedAction
from .laya_adapter import LayaDecisionAdapter, LayaDecision
from .reasoning import BrowserReasoningManager, ActionProposal
from .tasks import get_task, TaskStatus

class HybridController:
    """Hybrid controller routing browser tasks with fallbacks."""

    def __init__(
        self,
        laya_adapter: LayaDecisionAdapter,
        reasoning_manager: BrowserReasoningManager,
        enabled_laya: bool = True,
        enabled_reasoning: bool = True
    ) -> None:
        self.laya = laya_adapter
        self.reasoning = reasoning_manager
        self.enabled_laya = enabled_laya
        self.enabled_reasoning = enabled_reasoning

    def get_action_proposal(
        self,
        goal: str,
        observation: PageObservation,
        laya_agent: Any = None,
        task_id: Optional[str] = None,
        step_index: int = 0
    ) -> Tuple[Optional[TypedAction], str, str]:
        """
        Orchestrate action selection.
        Returns: (TypedAction, source_name, explanation)
        """
        
        # 1. Deterministic / Workflow check
        if task_id:
            from .tasks import create_task_steps
            steps = create_task_steps(task_id)
            if step_index < len(steps):
                return steps[step_index], "Deterministic", f"Executing predefined step {step_index} for {task_id}."

        # 2. Local Laya Decision (Bounded, Private)
        if self.enabled_laya:
            if not laya_agent:
                return None, "System", "Laya agent not provided for local decision."
                
            decision = self.laya.predict_decision(goal, observation, laya_agent=laya_agent)
            
            if not decision.is_abstain and decision.is_valid:
                action = self._map_laya_to_action(decision)
                return action, "LocalLaya", decision.thought
            
            # If Laya abstained due to uncertainty, escalate
            if decision.is_abstain:
                if not self.enabled_reasoning:
                    return None, "System", f"Laya abstained: {decision.thought}. Reasoning disabled."
                # Fall through to reasoning
            elif not decision.is_valid:
                # Local model failed validation, escalate
                if not self.enabled_reasoning:
                    return None, "System", f"Laya error: {decision.error_message}. Reasoning disabled."

        # 3. Reasoning Backend (Unbounded, potentially Remote)
        if self.enabled_reasoning:
            # Note: In real Arnold UI, reasoning is async. 
            # This controller provides the decision point.
            return None, "ReasoningNeeded", "Escalating to reasoning backend for uncertainty/complex state."

        return None, "Stopped", "No permitted action or fallback available."

    def _map_laya_to_action(self, decision: LayaDecision) -> TypedAction:
        """Map LayaDecision ID to a CLICK action (default for choice-based interaction)."""
        return TypedAction(
            action_id="act_" + str(time.time()),
            action_type=ActionKind.CLICK_BY_ID,
            snapshot_id="snap_current",
            target=decision.candidate_id or "",
        )
