"""One slip of the finger, for whoever reads what somebody typed."""
from __future__ import annotations


def one_off(typed: str, word: str) -> bool:
    """One letter too many, one missing, a wrong one, or two that changed places."""
    if len(typed) == len(word):
        wrong = [i for i, (a, b) in enumerate(zip(typed, word)) if a != b]
        return len(wrong) == 1 or len(wrong) == 2 and wrong[1] == wrong[0] + 1 and typed[wrong[0]:wrong[1] + 1] == word[wrong[1]] + word[wrong[0]]
    long, short = (typed, word) if len(typed) > len(word) else (word, typed)
    return len(long) == len(short) + 1 and any(long[:i] + long[i + 1:] == short for i in range(len(long)))


__all__ = ["one_off"]
