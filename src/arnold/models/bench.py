"""Arnold's quick check: twelve short questions with one checkable answer each (math, coding, logic).

It measures the *loaded local model* on this PC, when the user asks for it (the "Benchmark model"
button): the share of right answers per area becomes the Smartness score, and llama-server's own
timings give the generation and prompt-processing speed. It is a quick sanity check, not a
leaderboard, and the drawer says so. It never runs against an API model (that would cost money)
and it never runs on its own.
"""
from __future__ import annotations

import datetime as _dt
import re
from typing import Optional

from PySide6.QtCore import QObject, Signal

from ..llm.thinking import no_thinking

QUESTIONS: list[tuple[str, str, str]] = [         # (area, question, answer pattern on the reply)
    ("math", "What is 17 * 23?", r"\b391\b"),
    ("math", "A shirt costs 40 dollars and is discounted by 15 percent. What is the new price in dollars?",
     r"\b34(\.0+)?\b"),
    ("math", "What is the next number in the sequence 2, 6, 12, 20, 30?", r"\b42\b"),
    ("math", "Solve for x: 3x + 7 = 31.", r"\b8\b"),
    ("coding", "What does this Python code print?\nprint(sum(range(5)))", r"\b10\b"),
    ("coding", "What does this Python code print?\nprint(len('hello brave new world'.split()))", r"\b4\b"),
    ("coding", "What does this Python code print?\nx = [1, 2, 3]\ny = x\ny.append(4)\nprint(len(x))", r"\b4\b"),
    ("coding", "What does this Python code print?\nprint(7 // 2, 7 % 2)", r"\b3\s*,?\s*1\b"),
    ("logic", "All bloops are razzies and all razzies are lazzies. Are all bloops lazzies? Answer yes or no.",
     r"\byes\b"),
    ("logic", "Tom is taller than Ann. Ann is taller than Bob. Who is the shortest?", r"\bbob\b"),
    ("logic", "A bat and a ball cost 1.10 dollars in total. The bat costs 1.00 dollar more than the ball. "
              "How many cents does the ball cost?", r"\b5\b|\b0?\.05\b"),
    ("logic", "How many months of the year have at least 28 days?", r"\b12\b|\btwelve\b"),
]
AREAS = ("math", "coding", "logic")
INSTRUCTION = "Answer with only the final answer, no explanation."


def final_answer(text: str) -> str:
    """The last non-empty line, without reasoning tags (a thinking model may still think aloud)."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S | re.I)
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def is_right(pattern: str, reply: str) -> bool:
    return bool(re.search(pattern, final_answer(reply), re.I))


def score(results: list[tuple[str, bool]]) -> dict:
    """Per-area percentages and the overall Smartness score (0-100)."""
    out: dict = {}
    for area in AREAS:
        marks = [ok for a, ok in results if a == area]
        out[area] = round(100 * sum(marks) / len(marks)) if marks else 0
    out["score"] = round(sum(out[a] for a in AREAS) / len(AREAS))
    return out


class QuickBench(QObject):
    """Runs the questions one after another on the local endpoint; ``finished`` carries the record
    (``ok`` False with ``error`` when it could not run or was stopped)."""

    progress = Signal(int, int)          # done, total
    finished = Signal(dict)

    def __init__(self, services, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.s = services
        self.running = False
        self._request = None
        self._i = 0
        self._results: list[tuple[str, bool]] = []
        self._speeds: list[float] = []
        self._prompt: list[float] = []
        self._key = ""
        self._endpoint = None
        self._client = None

    def start(self) -> tuple[bool, str]:
        from ..llm.endpoints import EndpointUnavailable, resolve

        if self.running:
            return False, "The quick check is already running."
        rt = self.s.runtime
        if not rt.is_ready() or not rt.model_key:
            return False, "Load the model first: the quick check measures the model that is running."
        if getattr(self.s.chat, "busy", False):
            return False, "Arnold is answering: try again when the reply is finished."
        try:
            endpoint = resolve(self.s.config, self.s.credentials, rt)
        except EndpointUnavailable as exc:
            return False, exc.message
        if endpoint.kind != "local":
            return False, "Reasoning is set to an API model; the quick check only runs on local models."
        from ..llm.client import ChatClient

        self._client = self._client or ChatClient(self)
        self._endpoint, self._key = endpoint, rt.model_key
        self._i, self._results, self._speeds, self._prompt = 0, [], [], []
        self.running = True
        self._next()
        return True, ""

    def stop(self) -> None:
        if self._request is not None:
            self._request.cancel()

    def _next(self) -> None:
        if self._i >= len(QUESTIONS):
            self._finish()
            return
        self.progress.emit(self._i, len(QUESTIONS))
        _area, question, _pattern = QUESTIONS[self._i]
        messages = [{"role": "system", "content": INSTRUCTION}, {"role": "user", "content": question}]
        self._request = self._client.send(self._endpoint, messages, stream=False, temperature=0.0, max_tokens=64,
                                          extra=no_thinking())
        self._request.finished.connect(self._on_answer)

    def _on_answer(self, result: dict) -> None:
        self._request = None
        if not result.get("ok"):
            self.running = False
            self.finished.emit({"ok": False, "key": self._key,
                                "error": "Stopped." if result.get("cancelled") else
                                (result.get("error") or "The model did not answer.")})
            return
        area, _question, pattern = QUESTIONS[self._i]
        self._results.append((area, is_right(pattern, result.get("text", ""))))
        timings = result.get("timings") or {}
        if isinstance(timings, dict):
            if timings.get("predicted_per_second"):
                self._speeds.append(float(timings["predicted_per_second"]))
            if timings.get("prompt_per_second"):
                self._prompt.append(float(timings["prompt_per_second"]))
        self._i += 1
        self._next()

    def _finish(self) -> None:
        self.running = False
        self.progress.emit(len(QUESTIONS), len(QUESTIONS))
        record = {"key": self._key, **score(self._results),
                  "right": sum(ok for _a, ok in self._results), "total": len(QUESTIONS),
                  "tok_s": round(sum(self._speeds) / len(self._speeds), 1) if self._speeds else None,
                  "prompt_tok_s": round(sum(self._prompt) / len(self._prompt), 1) if self._prompt else None,
                  "date": _dt.date.today().isoformat()}
        from .fit import upsert

        self.s.config.set("models.bench", upsert(self.s.config.get("models.bench", []), record))
        self.finished.emit({"ok": True, **record})
