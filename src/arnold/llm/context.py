"""Context-window budgeting for chat history.

Token counts are *estimated* (about 3.2 characters per token, deliberately
pessimistic for English and Portuguese) and a safety margin is kept, so the
request fits the model's window without needing a tokenizer round trip. The
newest complete exchanges are kept; the system prompt and the new message
always are.
"""
from __future__ import annotations

from typing import Optional

CHARS_PER_TOKEN = 3.2
PER_MESSAGE_OVERHEAD = 6
SAFETY_MARGIN = 128


def estimate_tokens(text: str) -> int:
    return int(len(text or "") / CHARS_PER_TOKEN) + PER_MESSAGE_OVERHEAD


class ContextTooSmall(ValueError):
    pass


def fit_messages(system: Optional[str], history: list[dict], user_text: str, context_tokens: int,
                 reserve_output: int) -> tuple[list[dict], int]:
    """Return ``(messages, dropped_messages)`` that fit the context window."""
    budget = context_tokens - reserve_output - SAFETY_MARGIN
    fixed = estimate_tokens(user_text) + (estimate_tokens(system) if system else 0)
    if fixed > budget:
        raise ContextTooSmall(
            f"The message is too long for this model's context window ({context_tokens} tokens, "
            f"{reserve_output} reserved for the answer). Shorten it or increase the context size.")
    remaining = budget - fixed
    kept: list[dict] = []
    # walk complete user/assistant pairs from newest to oldest
    pairs = [history[i:i + 2] for i in range(0, len(history) - 1, 2)]
    dropped = len(history) - 2 * len(pairs)
    for idx in range(len(pairs) - 1, -1, -1):
        pair = pairs[idx]
        cost = sum(estimate_tokens(m["content"]) for m in pair)
        if cost > remaining:
            dropped += 2 * (idx + 1)
            break
        kept[:0] = pair
        remaining -= cost
    messages = ([{"role": "system", "content": system}] if system else []) + kept
    messages.append({"role": "user", "content": user_text})
    return messages, dropped
