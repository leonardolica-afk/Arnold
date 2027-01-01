"""What the model is told about the clock (0.43).

Every prompt says today's date; the minute only when the message asks for it ("what time is it?"), so the
other turns keep the same prompt (a local runtime reuses what it already read). Before, only the greeting
carried the clock, and Arnold guessed the date.

Since 0.86 also how long it has been: a pause inside a conversation, the time since the last one when it is asked for, and the day a
remembered fact was told where that changes its meaning ("my exam is tomorrow", said nine days ago). Since 0.102 it reads the other way
round: which days "last week" and "on Monday" were.
"""
from __future__ import annotations

import datetime as _dt
import re
import unicodedata
from dataclasses import dataclass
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


# -- how long it has been (0.86) -----------------------------------------------------------------------------------------------
GAP_S = 3 * 3600.0                                          # a pause worth telling the model about
OLD_DAYS = 60                                               # from here on a fact says when it was told
_ASKS_GAP = re.compile(
    r"\bhow long (?:has it been|is it|ago)\b[^.?!]{0,40}\b(?:we|you and i|i)\b[^.?!]{0,20}\b(?:talk\w*|sp[eo]\w*k\w*|chat\w*|wr[io]t\w*|saw|here)\b|"
    r"\bhow long since (?:we|i|our)\b|\bhow long (?:has it been|have i been (?:away|gone))\s*\??$|"
    r"\bwhen (?:did (?:we|i) last|was (?:our|the) last (?:talk|chat|conversation|time we)|was the last time (?:we|i))\b|"
    r"\bquanto tempo (?:faz|tem|passou|h[a\u00e1])\b[^.?!]{0,40}\b(?:falamos|conversamos|conversa|falei|gente)\b|"
    r"\bquando (?:foi (?:a )?(?:nossa )?[u\u00fa]ltima (?:vez|conversa)|(?:a gente|n[o\u00f3]s) (?:falou|conversou|falamos|conversamos))\b", re.I)
_BOUND = re.compile(
    r"\b(today|tonight|tomorrow|yesterday|last night|currently|right now|at the moment|soon|(?:next|this|last) (?:week(?:end)?|month|year|spring|summer|autumn|fall|winter|"
    r"monday|tuesday|wednesday|thursday|friday|saturday|sunday)|in (?:\d+|a|an|one|two|three|four|five|six|a few) (?:days?|weeks?|months?)|"
    r"hoje|amanh[a\u00e3]|ontem|atualmente|em breve|(?:semana|m[e\u00ea]s|ano) que vem|pr[o\u00f3]xim[oa] (?:semana|m[e\u00ea]s|ano)|(?:este|esse) (?:m[e\u00ea]s|ano)|"
    r"(?:esta|essa) semana|daqui a \w+ (?:dias?|semanas?|meses))(?!\w)", re.I)


def parsed(stamp: str) -> Optional[_dt.datetime]:
    """A stored moment in local time, or None for something that is none."""
    try:
        found = _dt.datetime.fromisoformat(str(stamp))
    except ValueError:
        return None
    return (found if found.tzinfo else found.replace(tzinfo=_dt.timezone.utc)).astimezone(local_now().tzinfo)


def ago(seconds: float) -> str:
    """"a moment", "4 minutes", "5 hours", "9 days", "6 weeks", "3 months"."""
    minutes = max(0.0, seconds) / 60
    for size, unit, least in ((60 * 24 * 365, "year", 1.5), (60 * 24 * 30.4, "month", 2.0), (60 * 24 * 7, "week", 3.0), (60 * 24, "day", 2.0), (60, "hour", 1.0), (1, "minute", 1.0)):
        if minutes / size >= least:
            n = round(minutes / size)
            return f"{n} {unit}{'s' * (n != 1)}"
    return "a moment"


def day_of(moment: _dt.datetime, now: Optional[_dt.datetime] = None) -> str:
    """"Sunday 20 December", with the year when it is another one."""
    year = "" if moment.year == (now or local_now()).year else f" {moment.year}"
    return f"{DAYS[moment.weekday()]} {moment.day} {_MONTHS[moment.month - 1]}{year}"


def asks_the_gap(text: str) -> bool:
    """"How long has it been since we talked?", "when did we last speak?"."""
    return bool(_ASKS_GAP.search(text or ""))


def pause(messages: list[dict], now: Optional[_dt.datetime] = None) -> str:
    """For the model, when the user comes back to a conversation after hours or days: how long it was, so that "tomorrow" said then
    is not taken for tomorrow now. "" when they never left. ``messages``: those before the new one."""
    now = now or local_now()
    last = _last(messages)
    if last is None or (now - last).total_seconds() < GAP_S:
        return ""
    return (f"(Time: {ago((now - last).total_seconds())} have passed since the user's last message here, on {day_of(last, now)} at {last:%H:%M}. What was \"today\" or "
            f"\"tomorrow\" in it is counted from that day. Speak of the pause only if it matters.)")


def gap_answer(messages: list[dict], before: str, now: Optional[_dt.datetime] = None) -> str:
    """The facts for a question about how long it has been. ``before``: when the newest other conversation ended."""
    now = now or local_now()
    last, other = _last(messages), parsed(before) if before else None
    lines = []
    if last is not None:
        lines.append(f"the user's message before this one, in this same conversation, came {ago((now - last).total_seconds())} ago ({day_of(last, now)}, {last:%H:%M})")
    if other is not None:
        lines.append(f"the conversation before this one ended {ago((now - other).total_seconds())} ago ({day_of(other, now)}, {other:%H:%M})")
    if not lines:
        return "(Time: this is the first conversation there is a record of.)"
    return f"(Time, from the records on this computer: {'; '.join(lines)}. Answer from this. Between talks you were not running and noticed nothing.)"


def _last(messages: list[dict]) -> Optional[_dt.datetime]:
    """When the user last wrote here (Arnold greets by itself, which is no sign of the user)."""
    return next((parsed(m.get("ts", "")) for m in reversed(messages) if m.get("role") == "user"), None)


# A model answered "Thursday" for "quarta", the fourth day of a Portuguese week that begins on Sunday (scripts/memory_months.py, 2026-12-31).
_SEMANA = {"seg": "Monday", "ter": "Tuesday", "qua": "Wednesday", "qui": "Thursday", "sex": "Friday", "s\u00e1b": "Saturday", "sab": "Saturday", "dom": "Sunday"}
_WEEK = dict(zip(("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"), ("segunda-feira", "ter\u00e7a-feira", "quarta-feira", "quinta-feira", "sexta-feira", "s\u00e1bado", "domingo")))
_DIA = re.compile(r"\b(?:(?:segunda|ter[c\u00e7]a|quarta|quinta|sexta)s?-feiras?|(?<=\bna )(?:segunda|ter[c\u00e7]a|quarta|quinta|sexta)|(?:(?<=\bas )|(?<=\b\u00e0s )|(?<=\bnas )|(?<=\btoda ))(?:segunda|ter[c\u00e7]a|quarta|quinta|sexta)s?|s[a\u00e1]bados?|domingos?)\b"
                  r"(?! (?:vez|op[c\u00e7]|parte|fase|guerra|edi[c\u00e7]|posi[c\u00e7]|sinfonia|tentativa|fila|p[a\u00e1]gina|aula|casa|rua|s[e\u00e9]rie))", re.I)
_DAY = re.compile(r"\b(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)s?\b")


def week_in(text: str, portuguese: bool) -> str:
    """What was told, with the days of the week also in the language the answer will have."""
    if portuguese:
        return _DAY.sub(lambda m: f"{m[0]} [{_WEEK[m[1]]}]", text)
    return _DIA.sub(lambda m: f"{m[0]} [{_SEMANA[m[0][:3].lower()]}]", text)


def dated(fact: str, told: str, now: Optional[_dt.datetime] = None) -> str:
    """A remembered fact with the day it was told, where that changes what it means: it says "tomorrow", or it is old."""
    now, then = now or local_now(), parsed(told)
    if then is None or then.date() >= now.date():
        return fact
    word = _BOUND.search(fact)
    if word:
        return f"{fact} (told on {then.day} {_MONTHS[then.month - 1]} {then.year}: \"{word.group(1)}\" counts from that day)"
    if (now - then).days >= OLD_DAYS:
        return f"{fact} (told in {_MONTHS[then.month - 1]} {then.year})"
    return fact


# -- which days were meant (0.102) ---------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Span:
    start: _dt.datetime
    end: _dt.datetime                                       # the first moment after it
    words: str                                              # as they stood in the message


_COUNT = {w: n for n, words in enumerate(("a an one um uma", "two dois duas", "three tres", "four quatro", "five cinco", "six seis"), 1) for w in words.split()}
_N = rf"(\d{{1,3}}|{'|'.join(_COUNT)})"
_UNIT = {"d": "day", "s": "week", "w": "week", "m": "month"}
_WEEKDAY = {w: n for n, words in enumerate(("monday segunda", "tuesday terca", "wednesday quarta", "thursday quinta", "friday sexta", "saturday sabado", "sunday domingo")) for w in words.split()}
_MONTH = {w: n for n, words in enumerate(("january janeiro", "february fevereiro", "march marco", "april abril", "may maio", "june junho", "july julho", "august agosto",
                                          "september setembro", "october outubro", "november novembro", "december dezembro"), 1) for w in words.split()}
_M, _D = "|".join(_MONTH), "|".join(w for w in _WEEKDAY if w.endswith("day"))
_ORD = r"(\d{1,2})(?:st|nd|rd|th|o)?"
_NOT_PART = r"(?! (?:of|before|do|da|de) )"                  # "the last week of the course"
_SPANS = [(kind, re.compile(rf"\b(?:{pattern})(?!\w)")) for kind, pattern in (
    ("night", r"last night|yesterday (?:evening|night)|ontem (?:a|de) noite"),
    ("before", r"the day before yesterday|anteontem|antes de ontem"),
    ("yesterday", r"yesterday|ontem"),
    ("today", r"(?:earlier )?today|this (?:morning|afternoon|evening)|hoje"),
    ("ago", rf"{_N} (days?|weeks?|months?|dias?|semanas?|mes(?:es)?) (?:ago|atras)|(?:ha|faz) {_N} (dias?|semanas?|mes(?:es)?)"),
    ("weekend", r"last weekend|(?:o |no )?(?:fim de semana|final de semana) passado|(?:o |no )?ultimo (?:fim|final) de semana"),
    ("week", rf"last week{_NOT_PART}|semana passada"),
    ("this week", r"this week|(?:n?esta|n?essa) semana"),
    ("lately", r"lately|recently|(?:in |over )?the last few days|ultimamente|recentemente|(?:n?os )ultimos dias|(?:n?esses|n?estes) dias"),
    ("month", rf"last month{_NOT_PART}|mes passado"),
    ("this month", r"this month|(?:n?este|n?esse) mes"),
    ("date", rf"(?:on )?(?:the )?{_ORD} (?:of )?({_M})(?:,? (\d{{4}}))?|(?:n?o )?(?:dia )?{_ORD} de ({_M})(?: de (\d{{4}}))?"),
    ("date us", rf"(?:on )?({_M}) {_ORD}(?:,? (\d{{4}}))?"),
    ("the month", rf"(?:in|last|back in|em) ({_M})(?:,? (?:de )?(\d{{4}}))?"),
    ("the day", r"on the (\d{1,2})(?:st|nd|rd|th)|(?:no )?dia (\d{1,2})"),
    ("weekday", rf"(?:on|last|this past) ({_D})|n[ao] (?:ultim[ao] )?(sabado|domingo|(?:segunda|terca|quarta|quinta|sexta)(?=-feira|\W*$| passada| a gente| nos| eu| voce))"),
)]


def bare(text: str) -> str:
    """Small letters without accents, each in its old place."""
    return "".join((unicodedata.normalize("NFD", c)[0].lower() or c)[0] for c in text)


def _month(year: int, month: int, zone) -> tuple[_dt.datetime, _dt.datetime]:
    after = (year + 1, 1) if month == 12 else (year, month + 1)
    return _dt.datetime(year, month, 1, tzinfo=zone), _dt.datetime(*after, 1, tzinfo=zone)


def span(text: str, now: Optional[_dt.datetime] = None) -> Optional[Span]:
    """The days in the past that a message names ("last week", "on Monday", "em novembro"), or None. A month or weekday without a
    year is the latest one that has begun."""
    text = str(text or "")[:4000]
    now, plain = now or local_now(), bare(text)
    for kind, pattern in _SPANS:
        for m in pattern.finditer(plain):
            try:
                found = _days(kind, [g for g in m.groups() if g is not None], now)
            except (ValueError, OverflowError):                  # 31 February, or more days than there are
                continue
            if found is not None and found[0] <= now:
                return Span(found[0], min(found[1], _midnight(now) + _dt.timedelta(days=1)), text[m.start():m.end()])
    return None


def _midnight(moment: _dt.datetime) -> _dt.datetime:
    return moment.replace(hour=0, minute=0, second=0, microsecond=0)


def _days(kind: str, said: list[str], now: _dt.datetime) -> Optional[tuple[_dt.datetime, _dt.datetime]]:
    """(from, to) of one way to name a day; to is the first moment after it."""
    one, today = _dt.timedelta(days=1), _midnight(now)
    monday, zone = today - one * today.weekday(), now.tzinfo
    fixed = {"night": (today - one * 0.25, today + one * 5 / 24), "before": (today - 2 * one, today - one), "yesterday": (today - one, today), "today": (today, today + one),
             "weekend": (monday - 2 * one, monday), "week": (monday - 7 * one, monday), "this week": (monday, today + one), "lately": (today - 14 * one, today + one), "this month": (today.replace(day=1), today + one)}
    if kind in fixed:
        return fixed[kind]
    if kind == "month":
        return _month(*((now.year - 1, 12) if now.month == 1 else (now.year, now.month - 1)), zone)
    if kind == "ago":
        n, unit = int(_COUNT.get(said[0], said[0])), "day" if said[1].startswith("d") else "month" if said[1].startswith("m") else "week"
        if n < 1:
            return None
        if unit == "day":
            return today - (n + (n > 2)) * one, today - (n - 1 - (n > 2)) * one     # "three days ago" is rarely counted
        if unit == "week":
            return monday - 7 * n * one, monday - 7 * (n - 1) * one
        months = now.year * 12 + now.month - 1 - n
        return _month(months // 12, months % 12 + 1, zone)
    if kind == "weekday":
        back = (today.weekday() - _WEEKDAY[said[0]] - 1) % 7 + 1               # never today: that is called today
        return today - back * one, today - (back - 1) * one
    if kind == "the month":
        month = _MONTH[said[0]]
        return _month(int(said[1]) if len(said) > 1 else now.year - (month > now.month), month, zone)
    if kind == "the day":
        months = now.year * 12 + now.month - 1
        for back in range(3):                                                   # not every month has a 31st
            year, month = divmod(months - back, 12)
            if int(said[0]) <= (_month(year, month + 1, zone)[1] - one).day:
                start = _dt.datetime(year, month + 1, int(said[0]), tzinfo=zone)
                if start <= now:
                    return start, start + one
        return None
    number, month = (said[1], said[0]) if kind == "date us" else (said[0], said[1])
    start = _dt.datetime(int(said[2]) if len(said) > 2 else now.year, _MONTH[month], int(number), tzinfo=zone)
    if len(said) < 3 and start > now:
        start = start.replace(year=now.year - 1)
    return start, start + one
