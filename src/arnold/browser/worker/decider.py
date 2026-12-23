"""System 1 client: asks the Laya decision server for the next operation.

The server returns Laya's own outputs unchanged (chosen operation, the
softmax probabilities over the offered operations/targets and the model's
``confidence`` field). Arnold does not reinterpret them as calibrated
confidence: it only uses ``min_probability`` as an *experimental routing
threshold* and abstains (escalates to System 2) when the decision is below
it, cannot be expressed as a typed action, or is DONE/BLOCKED.
"""
from __future__ import annotations

import time
from typing import Optional

from .pages import to_laya_page
from .rules import quoted_terms


def laya_history(history: list[dict]) -> list[dict]:
    out = []
    for h in history[-10:]:
        action = h.get("action", {})
        out.append({"action": h.get("summary") or action.get("type", ""),
                    "kind": {"type": "fill", "select": "select", "scroll_down": "scroll"}.get(action.get("type"), "click"),
                    "text": action.get("text"), "page_changed": bool(h.get("page_changed"))})
    return out


class Decider:
    def __init__(self, endpoint: dict) -> None:
        self.url = endpoint["url"].rstrip("/")
        self.token = endpoint.get("token", "")
        self.min_probability = float(endpoint.get("min_probability", 0.6))
        self.calls = 0
        self.latencies_ms: list[float] = []
        self.abstentions = 0
        self._client = None

    async def _http(self):
        if self._client is None:
            import httpx

            self._client = httpx.AsyncClient(timeout=10.0, trust_env=False)
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def decide(self, goal: str, obs: dict, history: list[dict], mode: Optional[str] = None) -> dict:
        client = await self._http()
        body = {"page": to_laya_page(obs, mode), "goal": goal, "history": laya_history(history),
                "observation_id": obs.get("signature", "")}
        t0 = time.perf_counter()
        response = await client.post(f"{self.url}/v1/decide", json=body,
                                     headers={"Authorization": f"Bearer {self.token}"})
        rtt = (time.perf_counter() - t0) * 1000
        if response.status_code != 200:
            raise RuntimeError(f"Decision server HTTP {response.status_code}: {response.text[:200]}")
        result = response.json()
        result["rtt_ms"] = round(rtt, 1)
        self.calls += 1
        self.latencies_ms.append(round(rtt, 1))
        return result

    def to_action(self, decision: dict, obs: dict, goal: str, history: list[dict]) -> tuple[Optional[dict], str]:
        """Map a Laya decision to a typed action, or abstain with a reason."""
        op = decision.get("operation")
        p_op = float(decision.get("operation_probability") or 0.0)
        p_target = decision.get("target_probability")
        if op in ("DONE", "BLOCKED"):
            return None, f"System 1 says {op} (p={p_op:.2f}); needs verification"
        if p_op < self.min_probability:
            return None, f"System 1 operation {op} below threshold (p={p_op:.2f} < {self.min_probability:.2f})"
        if p_target is not None and float(p_target) < self.min_probability:
            return None, f"System 1 target below threshold (p={float(p_target):.2f})"
        action = decision.get("action") or {}
        if op == "SCROLL_DOWN":
            if "scroll_max" in obs and int(obs.get("scroll_y") or 0) >= int(obs.get("scroll_max") or 0):
                return None, "System 1 wants to scroll, but the page is already at the bottom"
            return {"type": "scroll_down"}, f"System 1: scroll down (p={p_op:.2f})"
        if op == "WAIT":
            waits = sum(1 for h in history[-3:] if h.get("action", {}).get("type") == "wait")
            if waits:
                return None, "System 1 keeps waiting; escalating"
            return {"type": "wait"}, f"System 1: wait (p={p_op:.2f})"
        node = action.get("node")
        if not isinstance(node, int) or node not in {c["id"] for c in obs.get("candidates", [])}:
            return None, "System 1 chose an element that is not on the current page"
        if op == "CLICK":
            return {"type": "click", "element": node}, f"System 1: click (p={p_op:.2f}, target p={p_target})"
        if op == "SELECT":
            return ({"type": "select", "element": node, "text": action.get("value", "")},
                    f"System 1: select (p={p_op:.2f})")
        if op == "TYPE_TEXT":
            typed = {(h.get("action") or {}).get("text") for h in history if h.get("ok")}
            for term in quoted_terms(goal):
                if term not in typed:
                    return ({"type": "type", "element": node, "text": term, "term": term},
                            f"System 1: type (p={p_op:.2f}); text taken from the quoted goal")
            return {"type": "type", "element": node, "text": None}, "System 1: type; text must come from System 2"
        return None, f"System 1 operation {op} is not supported"
