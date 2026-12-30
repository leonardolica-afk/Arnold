"""How a request asks a local model not to think first, whatever its chat template's switch is called.

Qwen3 and Qwen3.8 read ``enable_thinking``; Qwen3.8 and Muse Glimmer 1.5 read ``reasoning_effort`` (Muse has no
other switch: without one it thinks at "xhigh"). A template ignores the switch it does not have, so both are sent.
``strength`` picks the value by the question.
Only the values every such template accepts are used: Qwen3.8 refuses "high", Muse refuses anything unlisted.
These fields reach a local llama-server only; API providers never get them (unknown fields can be rejected).

``budget`` says how long a model may think at all. Up to 0.60 there was only the token limit of the whole reply: a model
at 1.9 tokens a second thought for ten minutes and was stopped by hand.
"""
from __future__ import annotations

import re
from typing import Optional

EFFORTS = ("low", "medium", "xhigh")
NONE = "none"                                               # Arnold's own word: the big model answers without thinking first
NO_THINKING = {"enable_thinking": False, "reasoning_effort": "low"}


BUDGETS = {"low": 256, "medium": 1024, "xhigh": 3072}      # tokens of thinking; no effort chosen counts as the most
LEAST = 96                                                  # less is no thinking at all
_HARD = re.compile(r"(?i)```|\b(?:prove|proof|derive|step by step|debug|refactor|implement|optimi[sz]e|algorithm|architecture|in detail|in depth|"
                   r"trade-?offs?|solve|integral|equation|compare|plan (?:a|my|the|out)|review|analy[sz]e|"
                   r"prove|deriv[ea]|passo a passo|depur|otimiz|em detalhes?|compare|analis[ea]|planeje|resolva)\b|\d\s*[-+*/^=]\s*\d")


def easy(text: str) -> bool:
    """A short message that asks for no careful work."""
    return 0 < len((text or "").split()) <= 12 and not _HARD.search(text or "")


_CARE = re.compile(r"(?i)\b(?:how (?:many|much|old)|percent|quant[oa]s?|quão|por cento|sure|certeza|wrong|errad[oa]s?|mistake|incorrect|again|de novo|"
                   r"novamente|check|verify|confira|confirme|verifi(?:que|car)|should (?:i|we)|devo|devemos|better|best|melhor(?:es)?|worth|"
                   r"vale a pena|decide|decid[ao]|code|código|function|função|script|regex|sql|python|think|pense|carefully|puzzle|riddle|charada|"
                   r"enigma|logic|lógica)\b|\d.*?\D\d")


def at_once(text: str) -> bool:
    """Is this answered well without any thought? Narrower than ``easy``: nothing to count, to check again, to weigh up or to
    program. In the trial of 2026-12-30 (``scripts/answer_now_trial.py``) five easy questions of five were answered as well as
    after a thought, and the one puzzle was answered wrong. When in doubt it thinks."""
    return easy(text) and not _CARE.search(text)


def allowed_s(text: str, limit_s: float) -> float:
    """How long it may think about this message: the user's limit, a third of it for an easy one (0: no limit)."""
    return limit_s / 3 if easy(text) else limit_s


def strength(effort: str, text: str, runs_on: bool = False) -> str:
    """The effort to ask the template for. Muse Glimmer knows no other brake: measured on 2026-12-29 it went past its token
    budget and past the order to stop, and thought about 57 s before a two-word message was answered; asked with "low" it
    thought 3 and 15 s. So an easy message is asked with "low", and so is every one without careful work for a model that
    is known to run on. "xhigh" and the model's own default ("") are the user's own wish and stay."""
    if effort not in EFFORTS:
        return ""
    if effort == "xhigh":
        return effort
    return "low" if easy(text) or runs_on and not _HARD.search(text or "") else effort


def budget(effort: str, text: str, tok_s: Optional[float] = None, limit_s: float = 0) -> int:
    """How many tokens a local model may think about this message: by the effort the user chose, half of it for a short and
    easy question, and never more than it can write in ``limit_s`` seconds at the speed it was measured at. An easy question
    gets a third of that time: at ten tokens a second half the tokens were still the whole 45 seconds of silence."""
    most = BUDGETS.get(effort, BUDGETS["xhigh"])
    if easy(text):
        most //= 2
        limit_s = allowed_s(text, limit_s)
    if tok_s and limit_s:
        most = min(most, int(tok_s * limit_s))
    return max(LEAST, most)


def no_thinking() -> dict:
    """Request fields for "answer at once" (a fresh copy, so a caller may add to it)."""
    return {"chat_template_kwargs": dict(NO_THINKING)}
