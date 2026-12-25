"""The models tested with Arnold: real runs of the model checks (scripts/model_check.py, models/checks.py) and of
the Conversational Cortex (scripts/cortex_window.py), on this project's PC (RTX 4070 Ti 12 GB, Ryzen 9 5900X,
96 GB RAM). A tested model's tile in Models says "Tested with Arnold", with the result.

Found by file name: the quantization is part of what was tested (Muse Glimmer's Q4_K ran at 4 tok/s with a
partial offload on 12 GB, so only its IQ2_XS is here)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Tested:
    match: str                          # a fragment of the GGUF file name, lower case
    name: str
    role: str                           # "reasoning" (the CORE) | "cortex" (the Conversational Cortex)
    version: str                        # Arnold's version at the run
    checks: tuple[int, int] = (0, 0)    # model checks passed, of (reasoning models)
    result: str = ""                    # one line, for the tile's tooltip


TESTED = (
    Tested("qwen3-4b-instruct-2507-q4_k_m", "Qwen3 4B Instruct 2507 (Q4_K_M)", "reasoning", "0.35", (20, 21),
           "Model checks 20/21 (missed: an emoji against a rule it had learned). First word 0.03 s, 125 tok/s "
           "on the GPU. Quick, but it riffs after the answer."),
    Tested("underdog-saluki-swift-1.5-iq2", "Qwen3.8 27B Underdog Saluki (IQ2)", "reasoning", "0.35", (21, 21),
           "Model checks 21/21 at medium effort. First word 2.0 s (median), 38 tok/s, all 65 layers on a 12 GB GPU."),
    Tested("muse-glimmer-1.5-30b-gsq-rco-iq2_xs", "Muse Glimmer 1.5 30B (IQ2_XS)", "reasoning", "0.35", (21, 21),
           "Model checks 21/21 at medium effort. First word 8.4 s (median: it always thinks), 37 tok/s, all 53 "
           "layers on a 12 GB GPU."),
    Tested("qwen2.5-1.5b-instruct", "Qwen2.5 1.5B Instruct", "cortex", "0.35", (0, 0),
           "The Conversational Cortex on the CPU: small talk in 0.6-0.8 s, an opener in about 0.6 s; 22 of 24 "
           "openers and 15 of 18 progress lines passed the guard."),
)


def tested_for(filename: str) -> Optional[Tested]:
    """The roster entry of a model file, or None (not tested with Arnold)."""
    name = (filename or "").lower()
    if not name:
        return None
    return next((t for t in TESTED if t.match in name), None)
