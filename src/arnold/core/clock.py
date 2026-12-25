"""What the model is told about the clock (0.43).

Every prompt says today's date; the minute only when the message asks for it ("what time is it?"), so the
other turns keep the same prompt (a local runtime reuses what it already read). Before, only the greeting
carried the clock, and Arnold guessed the date. Time since the last talk and the age of memories (roadmap
step 3) are not here yet.
"""
from __future__ import annotations

import datetime as _dt
import re
from typing import Optional

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December")

# "what time is it?", "what's today's date?", "what year is it?", "que horas são?", "que dia é hoje?"; not "the
# best time to visit" or "how much time do I need"
_ASKS = re.compile(
    r"\bwhat(?:'s| is)? (?:the )?(?:time|date|day)\b(?! (?:zone|difference|of|to|for)\b)|\bwhat day is\b|"
    r"\btoday'?s date\b|\bdate today\b|\bwhat year is it\b|\bhow late is it\b|\bwhat day of the week\b|"
    r"\bque dia da semana\b|"
    r"\bque (?:horas|dia|data)\b|\bqual (?:[eé] )?a data\b|\bdata de hoje\b|\bem que ano\b", re.I)


def local_now() -> _dt.datetime:
    return _dt.datetime.now().astimezone()


def asks_the_time(text: str) -> bool:
    """Does the message ask for the time or the date?"""
    return bool(_ASKS.search(text or ""))


def _zone(now: _dt.datetime) -> str:
    offset = now.utcoffset() or _dt.timedelta(0)
    minutes = int(offset.total_seconds() // 60)
    sign = "-" if minutes < 0 else "+"
    return f"UTC{sign}{abs(minutes) // 60:02d}:{abs(minutes) % 60:02d}"


def now_line(asked: str = "", now: Optional[_dt.datetime] = None) -> str:
    """"Today is Friday 25 December 2026 (local time zone UTC-03:00)."; with the minute when asked."""
    now = now or local_now()
    day = f"{DAYS[now.weekday()]} {now.day} {_MONTHS[now.month - 1]} {now.year}"
    if asks_the_time(asked):
        return f"It is {day}, {now:%H:%M} local time ({_zone(now)}). You know the time only from this line."
    return f"Today is {day} (local time zone {_zone(now)})."
