"""How a request asks a local model not to think first, whatever its chat template's switch is called.

Qwen3 and Qwen3.8 read ``enable_thinking``; Qwen3.8 and Muse Glimmer 1.5 read ``reasoning_effort`` (Muse has no
other switch: without one it thinks at "xhigh"). A template ignores the switch it does not have, so both are sent.
Only the values every such template accepts are used: Qwen3.8 refuses "high", Muse refuses anything unlisted.
These fields reach a local llama-server only; API providers never get them (unknown fields can be rejected).
"""
from __future__ import annotations

EFFORTS = ("low", "medium", "xhigh")
NO_THINKING = {"enable_thinking": False, "reasoning_effort": "low"}


def no_thinking() -> dict:
    """Request fields for "answer at once" (a fresh copy, so a caller may add to it)."""
    return {"chat_template_kwargs": dict(NO_THINKING)}
