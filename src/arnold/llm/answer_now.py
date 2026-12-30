"""How a model that has no switch for thinking is made to answer at once: Arnold writes the first letters of the reply itself.

Muse Glimmer 1.5 always thinks. Its template knows a reasoning strength and nothing else, and llama.cpp b12977 names no end mark of
its thoughts (``common/parsers/muse-glimmer.cpp``), so the thinking budget and the order to stop have no effect on it either:
``llm/thinking.py`` can only ask for less. The same file has another way. When the list of messages ends with one of the
assistant that already holds some text, the server writes an empty thought, opens the answer and lets the model go on from that
text. An empty text does not do it: the server then drops the message and does not even open a reply.

Nothing else may be sent for it: the server sees the trailing message by itself, and ``continue_final_message`` together with its own
``add_generation_prompt`` (on unless it is switched off) is refused. ``thinking.no_thinking()`` may stay in the request.

Since 0.88 the chat does this where the model shall not think at all (``ChatSession._begins``): asked again after a thought that did not
end, a greeting, "At once" in Settings. Since 0.89 also for a short question that needs no care (``thinking.at_once``). The trial with the
real model (``scripts/answer_now_trial.py``, 2026-12-30, six questions) showed why, and where it ends: with a line break the first word
came after 0.13 s instead of 3.3, and the five easy answers were as good; the one puzzle was answered wrong (28 and 14 for 24 and 18), after
17 s of thought right. Begun with "Well," it answered more thinly ("I am no authority on botany, but"). Pure: no Qt, no network.
"""
from __future__ import annotations

import re

_FAMILIES = re.compile(r"(?i)muse[-_. ]?glimmer")         # Muse Spark has a template of its own: not tried
LINE = "\n"                                               # the opening the chat uses: it puts no word in the model's mouth
_BLANK_LINES = re.compile(r"\A(?:[^\S\n]*\n)+")           # whole empty lines only: the indentation of a first line stays


def applies(model_name: str) -> bool:
    """Is this way meant for the model? By its file name, as the library keeps it (a folder in front of it does not count)."""
    return bool(_FAMILIES.search(str(model_name or "").replace("\\", "/").rsplit("/", 1)[-1]))


def begin(messages: list[dict], opening: str) -> list[dict]:
    """The messages with the reply already begun. A new list: the caller may ask the same question again without it."""
    if not opening:
        raise ValueError("An empty opening changes nothing: the server starts an empty thought only before some text.")
    if messages and messages[-1].get("role") == "assistant":
        raise ValueError("The messages already end with one of the assistant; the server refuses two.")
    return [*(dict(m) for m in messages), {"role": "assistant", "content": opening}]


def joined(opening: str, text: str) -> str:
    """The whole reply as it is shown. A streamed answer holds only what came after the opening, one that was not streamed holds the
    opening too, so it is put in front only where it is missing. An opening of nothing but white space was there for the model:
    the reply does not begin with an empty line because of it."""
    text = text or ""
    whole = text if opening and text.startswith(opening) else (opening or "") + text
    return whole if (opening or "").strip() else _BLANK_LINES.sub("", whole)
