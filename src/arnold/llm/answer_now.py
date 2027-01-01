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
from typing import Optional

_FAMILIES = re.compile(r"(?i)muse[-_. ]?glimmer")         # Muse Spark has a template of its own: not tried
LINE = "\n"                                               # the opening the chat uses: it puts no word in the model's mouth
# Without a thought before it this model copied its last reply word for word, twice in a row (scripts/memory_trial.py, 2026-12-30). llama.cpp's
# DRY sampler makes a run of words that stands in the prompt already less likely the longer it gets; up to ten tokens stay free: names, titles.
# 8192: as far back as the instructions reach. This server refuses -1, "the whole context" elsewhere, and then every message was thought about.
OWN_WORDS = {"dry_multiplier": 0.8, "dry_base": 1.75, "dry_allowed_length": 10, "dry_penalty_last_n": 8192}
_BLANK_LINES = re.compile(r"\A(?:[^\S\n]*\n)+")           # whole empty lines only: the indentation of a first line stays


# Now and then (2 of 57) it wrote its thought into the reply it had been given to go on with: "We need to answer: ... Keep short."
_ALOUD = re.compile(r"(?i)\A\W*(?:(?:we|i) (?:need|should|must|have) (?:to )?(?:respond|answer|reply|say|output|produce|write|give|be|not|check|decide|determine|figure)\b|(?:we|i) need (?:short|natural|a (?:short|brief|natural))\b"
                    r"|(?:the )?user (?:is |just |now )?(?:ask|say|want|said|told|tell|mention|share|write|wrote|greet|request)\w*\b|need (?:to )?(?:respond|answer|reply|short|say)\b|we have (?:the )?(?:memor(?:y|ies)|facts?|info\w*|context|records?|notes?)\b\W{0,2}(?:user|that (?:the )?user|the user|:)|(?:okay|ok|so|hmm),? (?:the user|we need|user)\b)")
_AFTER = re.compile(r"(?i)\A\W*(?:we (?:need|should|must|have) (?:to )?(?:respond|answer|reply|keep it|be (?:short|brief|plain))|(?:the )?user (?:is |just )?(?:ask|want|said|told|mention)\w*\b.{0,120}\b(?:answer|respond|reply|so (?:we|i))|need (?:to )?(?:respond|answer|reply))\b")
_INSIDE = re.compile(r"(?:(?<=[.!?:] )|(?<=\n))(?:We n|N|I n)eed (?:to )?(?:answer|respond|reply) (?:plainly|briefly|shortly|naturally|directly|concisely|with|in (?:one|a|the user|English|Portuguese))\b"
                     r"|(?:(?<=[.!?:] )|(?<=\n))We need (?:to )?(?:answer|respond|reply)\s*(?:[.?!:]|$)|\b[Pp]robably (?:the )?user\b")
_MAY_BE = re.compile(r"(?i)\A\W*(?:we|i|the|user|need|ok|okay|so|hmm)\b")
_EARLIER = re.compile(r"<earlier\b.*?</earlier>|<<(?P<web>WEB-\w+)>>\n.*?<<END (?P=web)>>", re.S)      # (the second: ``websearch.prompt_block``)
RECITES = 32                                              # letters in a row out of its instructions are no answer
SURE_AFTER = 24                                           # letters: "We need to respond." is known by then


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


def aloud(text: str) -> Optional[bool]:
    """Is what a begun reply starts with the model's own thinking? None: too few letters to tell, so nothing is shown yet. Only a
    reply that begins like one of those thoughts waits, for about six tokens."""
    if _ALOUD.match(text or ""):
        return True
    return None if len(text.strip()) < SURE_AFTER and (len(text.strip()) < 5 or _MAY_BE.match(text)) else False


def told(messages: list[dict], asked: str) -> str:
    """What the model was told besides the message itself: its instructions, the facts, what was looked up."""
    parts = [str(m.get("content") or "") for m in messages if m.get("role") == "system"]
    last = next((str(m.get("content") or "") for m in reversed(messages) if m.get("role") == "user"), "")
    last = _EARLIER.sub(" ", last)                       # (what was said in an earlier conversation, or stands on a web page, may be said again: it was looked up for that)
    return " ".join(" ".join([*parts, last.replace(asked, " ") if asked else last]).split())


def recites(text: str, told_it: str) -> Optional[bool]:
    """Does a begun reply read out what the model was told ("Dry, deadpan humor when it fits ...", for a question about a chisel)?
    None while all of it so far stands there word for word but is too short to tell."""
    said = " ".join((text or "").split())
    return False if said not in told_it else True if len(said) >= RECITES else None


def echoes(text: str, asked: str, more: bool = False) -> Optional[bool]:
    """Does a reply begin by saying the message back, on a line of its own? Then nothing follows, or the model's thinking does ("Mats is coming on
    Sunday. / Probably just greeting. Respond naturally."): this model repeats the message before it thinks. A greeting may be the same words.
    ``more``: it is still being written, so None while all of it so far is the beginning of the message."""
    first, line_ended, _rest = (text or "").strip().partition("\n")
    said, theirs = (re.findall(r"\w+", t.casefold()) for t in (first, asked or ""))
    if len(theirs) < 4 or not said:
        return False
    if said == theirs:
        return True
    begins = said[:-1] == theirs[:len(said) - 1] and len(said) <= len(theirs) and theirs[len(said) - 1].startswith(said[-1])
    return None if more and begins and not line_ended else False


def thinks_inside(text: str) -> bool:
    """Is one paragraph both answer and thought ("... in May. But no specific day. Need answer plainly.")? Then none of it is a reply."""
    return _INSIDE.search(text or "") is not None


def without_afterthought(text: str) -> str:
    """The reply without a thought about how to reply in its last paragraph ("We need respond plainly.")."""
    head, gap, last = (text or "").rstrip().rpartition("\n\n")
    return head.rstrip() if gap and head.strip() and "```" not in last and _AFTER.match(last) else text


def joined(opening: str, text: str) -> str:
    """The whole reply as it is shown. A streamed answer holds only what came after the opening, one that was not streamed holds the
    opening too, so it is put in front only where it is missing. An opening of nothing but white space was there for the model:
    the reply does not begin with an empty line because of it."""
    text = text or ""
    whole = text if opening and text.startswith(opening) else (opening or "") + text
    return whole if (opening or "").strip() else _BLANK_LINES.sub("", whole)
