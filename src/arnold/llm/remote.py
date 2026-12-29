"""What an API model needs that a local one does not: room for its thinking, the word for how much it may think, and patience
when the provider says "later" (pure).

Up to 0.84 an API got the reply's token limit (1,024) and nothing else. Models that think first can spend all of it on thoughts, so an
answer came cut off or empty; the thinking knob did nothing; and a minute's limit ended the turn like a wrong key did.

* **Room.** A model that thinks gets tokens for it on top of the reply's own. It is a ceiling, not an order: what is not used costs nothing.
* **How much to think** is said in ``reasoning_effort``, and only to providers whose documentation names it. One that refuses the field all the
  same (HTTP 400) is asked again without it, once. Google's Gemini 3 and 4 cannot be told not to think: "at once" is "low" there.
* **Patience.** ``trouble`` reads the provider's own words: how long to wait, and whether it is the day's quota, for which waiting is no use.
  ``patience`` says how long Arnold waits before it asks again. It never goes to another model: that is the user's to decide.
"""
from __future__ import annotations

import json
import re
from typing import Optional
from urllib.parse import urlsplit

from .thinking import NONE, easy

GOOGLE = "generativelanguage.googleapis.com"
OPENAI = "api.openai.com"
ROOM = {NONE: 2048, "low": 2048, "medium": 8192, "high": 24576, "": 24576}      # Google's own budgets for these words, at least 2,048
_THINKERS = re.compile(r"(?i)\bgemini-(?!1\.|2\.0)|(?:^|/)o\d\b|\bgpt-(?:[5-9]|\d\d)|reason|think|deepseek-r|\bqwq\b|\bqwen-?3|\bmagistral|\bgrok-[3-9]|\bgpt-oss|\bmuse\b")
_OFF = re.compile(r"(?i)\bgemini-2\.5-flash")             # the only ones of Google's that can be told not to think
_OPENAI_LEVELS = re.compile(r"(?i)^(?:o\d|gpt-(?:[5-9]|\d\d))")
WAITS_S = (4.0, 10.0)                                      # when the provider does not say how long
LONGEST_S = 45.0                                           # longer than this is not waited for
BUSY = (500, 502, 503, 504, 529)


def _host(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def thinks(model: str) -> bool:
    """Is it a model that thinks before it answers, by its name?"""
    return bool(_THINKERS.search(model or ""))


def level(url: str, model: str, effort: str, text: str = "") -> str:
    """The word this provider knows for the thinking knob's position ("" = say nothing). An easy message gets a light thought."""
    host = _host(url)
    if not (host == GOOGLE and thinks(model) or host == OPENAI and _OPENAI_LEVELS.search(model or "")):
        return ""
    if effort == NONE:
        return "none" if host == GOOGLE and _OFF.search(model) else "low"
    if effort == "xhigh":
        return "high"                                      # not every model takes "xhigh"
    if effort in ("low", "medium"):
        return "low" if easy(text) else effort
    return ""


def fields(url: str, model: str, effort: str, text: str = "", context: int = 0) -> tuple[dict, int]:
    """(the request's fields about thinking, the tokens to add to the reply's own) for an API model."""
    said = level(url, model, effort, text)
    if not thinks(model):
        return {}, 0
    room = ROOM.get(said or ("high" if effort == "xhigh" else effort), ROOM[""])
    if context:
        room = min(room, context // 2)
    return ({"reasoning_effort": said} if said else {}), room


# -- when it does not answer ---------------------------------------------------------------------------------------------------
_SECONDS = re.compile(r"(?i)(?:retry|again) (?:in|after) (?:about )?([\d.]+) ?(ms|s|m)?")
_DAILY = re.compile(r"(?i)per_?\s?day|perday|daily|\brpd\b")
_EMPTY = re.compile(r"(?i)insufficient_quota|billing|credit|prepay")


def error_of(body: bytes) -> dict:
    """The error object of a reply, also when the provider wraps it in a list, as Google does."""
    try:
        found = json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        return {}
    if isinstance(found, list):
        found = next((x for x in found if isinstance(x, dict)), {})
    err = found.get("error") if isinstance(found, dict) else None
    return err if isinstance(err, dict) else {"message": err} if isinstance(err, str) else {}


def trouble(status: int, body: bytes, retry_after: str = "") -> dict:
    """What a refusal says about time: ``wait_s`` (None when it does not say) and ``quota``: "day", "money" or ""."""
    err = error_of(body)
    text = json.dumps(err, ensure_ascii=False) if err else body.decode("utf-8", "replace")[:4000]
    wait: Optional[float] = None
    try:
        wait = float(retry_after) if retry_after else None
    except ValueError:
        pass
    details = err.get("details")
    for d in details if isinstance(details, list) else []:
        m = re.fullmatch(r"([\d.]+)s", str(d.get("retryDelay", ""))) if isinstance(d, dict) else None
        if m and wait is None:
            wait = float(m.group(1))
    m = _SECONDS.search(str(err.get("message") or ""))
    if m and wait is None:
        wait = float(m.group(1).rstrip(".") or 0) * {"ms": 0.001, "m": 60.0}.get((m.group(2) or "s").lower(), 1.0)
    quota = ("day" if _DAILY.search(text) else "money" if _EMPTY.search(text) else "") if status == 429 else ""
    return {"wait_s": wait, "quota": quota}


def patience(result: dict, tries: int) -> Optional[float]:
    """How many seconds to wait before the same question is asked again, or None: it is no use, or has been tried enough."""
    if result.get("ok") or result.get("cancelled") or result.get("text") or tries >= len(WAITS_S):
        return None
    if result.get("status") != 429 and result.get("status") not in BUSY or result.get("quota"):
        return None
    wait = result.get("wait_s")
    wait = WAITS_S[tries] if wait is None else float(wait) + 0.5
    return wait if wait <= LONGEST_S else None


def explained(result: dict, host_url: str = "") -> str:
    """What a used-up limit means, for the user."""
    said = str(result.get("error") or "")
    if result.get("kind") != "rate_limit":
        return said
    if result.get("quota") == "day":
        when = " Google's starts again at midnight Pacific time." if _host(host_url) == GOOGLE else ""
        head = f"Today's quota of this API is used up.{when} Until then: another model id of the profile, another profile, or a local model."
    elif result.get("quota") == "money":
        head = "The provider says that there is no credit left, or that billing is not set up."
    else:
        wait = result.get("wait_s")
        head = "The provider allows no more requests right now" + (f"; it asks for {round(float(wait))} s of patience." if wait else ". Try again in a minute.")
    return f"{head}\n\n{said}"
