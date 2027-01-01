"""The photograph of one named person or thing: the lead picture of its own Wikipedia article, or nothing.

A search always finds something: for a word such as "his" it finds articles that have nothing to do with anybody. So a page counts only when its
title says what was asked for. In this order, and no further than needed:

1. the article of that name (Wikipedia knows many other spellings and leads them to the right one);
2. the nearest titles, spelling mistakes forgiven;
3. the full-text search.

What comes from 2 and 3 has to share its words with the subject (``fits``). Nothing fits: the title that reads most like the subject is
shown and called a guess (``likeness``); when none does, nothing is shown, and the nearest names are given back so that Arnold can ask.
"""
from __future__ import annotations

import json
import logging
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher
from typing import Callable, Optional

from ..core import websearch
from . import images, photos

log = logging.getLogger(__name__)

# pages about a subject that are not the subject
_BESIDE = re.compile(r"\b(?:lists? of|bibliography|discography|filmography|in popular culture|death of|early life of|family of|timeline of|history of|outline of|awards?|"
                     r"disambiguation|lista de|bibliografia|discografia|filmografia|morte de|desambigua\w+|pr[e\u00ea]mio)\b", re.I)


_AROUND = re.compile(r"\s+(?:in|at|on|near|with|by|during|from|as|under|over|next to|em|n[oa]s?|com|perto d[eoa]|durante|ao|[a\u00e0])\s+", re.I)


@dataclass
class Found:
    """``state``: "shown" (``raw`` is there), "bare" (an article without a free picture), "none", "error"."""
    state: str
    subject: str = ""
    title: str = ""
    about: str = ""                 # the article's short description
    raw: bytes = b""
    near: list = field(default_factory=list)
    respelled: bool = False
    error: str = ""
    source: str = "Wikipedia"       # who has the picture; another than Wikipedia knows it by its title ``named`` only (sources.py)
    named: str = ""
    credit: str = ""
    lacks: tuple = ()               # words asked for that its title does not have
    asked: list = field(default_factory=list)        # the other places that were asked
    first: str = ""                 # what Wikipedia had: "none", "bare", "error"
    guess: bool = False             # no title says what was asked for, and this one comes nearest: shown, and called a guess
    step: str = ""                  # which of the three ways found it

    def record(self) -> dict:
        """What is kept with the reply: a later question about the picture is answered from it."""
        out = {"subject": self.subject, "state": self.state, "titles": [self.named or self.title] if self.state == "shown" else []}
        if self.named:
            out["source"] = self.source
        if self.guess:
            out["guess"] = True
        if self.near and self.state != "shown":
            out["near"] = self.near[:3]                      # "yes" takes the first of them
        if self.error:
            out["error"] = self.error
        return out


class Busy(Exception):
    pass


def _apart(x: str, y: str) -> int:
    """How many letters have to be put in, taken out or changed to get from one word to the other."""
    row = list(range(len(y) + 1))
    for i, c in enumerate(x, 1):
        last, row[0] = row[0], i
        for j, d in enumerate(y, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (c != d))
    return row[-1]


def _same(x: str, y: str) -> bool:
    """One word, spelling mistakes forgiven: a letter in a short one, up to three in a long one ("krushev", "khrushchev"). By the
    share of equal letters alone "Marie" passed for "Maurice"."""
    if x == y or min(len(x), len(y)) > 3 and x.rstrip("s") == y.rstrip("s"):
        return True
    short = min(len(x), len(y))
    if short < 2 or x[0] != y[0]:
        return False
    return _apart(x, y) <= (0 if short < 3 and len(x) == len(y) else 1 if short < 6 else 2 if short < 7 else 3) and SequenceMatcher(None, x, y).ratio() >= 0.75


def _words(text: str) -> list[str]:
    from .labs import fold

    return sorted(images._names(fold(text)))


def fits(subject: str, title: str) -> Optional[int]:
    """How many words of the title were not asked for; None when the title is of something else. Every word asked for has to stand in
    the title ("curie", "Marie Curie"). Only where or when may be missing, and then the title says nothing more ("the Colosseum in
    Rome", "Colosseum"): with half the words an article on a surname passed for a person of that name."""
    if photos.points(subject) or photos.of_somebody(subject):       # "his" stands in the title "His-tag", "his wife" is not "Wife"
        return None
    b = _words(re.sub(r"\s*\(.*?\)$", "", title or ""))
    for part, spare in ((subject, len(b)), (_AROUND.split(subject, maxsplit=1)[0], 0)):
        a = _words(part)
        extra = [y for y in b if not any(_same(x, y) for x in a)]
        if a and b and len(extra) <= spare and all(any(_same(x, y) for y in b) for x in a):
            return len(extra)
    return None


def likeness(subject: str, title: str) -> float:
    """How alike two names read, letter by letter (0 to 1): "marei curie" and "Marie Curie" 0.9, two strangers under 0.7."""
    from .labs import fold

    return SequenceMatcher(None, fold(subject), fold(re.sub(r"\s*\(.*?\)$", "", title or ""))).ratio()


def _misspelled(subject: str, title: str) -> bool:
    """Every word was meant and one was written differently ("Franz Kafca"): the reply says how it was read."""
    a, b = _words(subject), _words(re.sub(r"\s*\(.*?\)$", "", title))
    other = [x for x in a if x not in b and x.rstrip("s") not in {y.rstrip("s") for y in b}]
    return bool(other) and all(any(_same(x, y) for y in b) for x in other)


def _ask(lang: str, params: dict, open_url: Callable, pause: float) -> dict:
    url = websearch.wiki_api(lang) + "?" + urllib.parse.urlencode(dict(
        params, action="query", format="json", formatversion=2, prop="pageimages|description|pageprops", ppprop="disambiguation",
        piprop="thumbnail", pithumbsize=images.THUMB, pilimit=10))
    for attempt in range(2):
        status, body = 0, b""
        try:
            status, _type, body = open_url(urllib.request.Request(url, headers={"User-Agent": websearch.USER_AGENT}), websearch.TIMEOUT_S)
        except Exception as exc:                            # "too many requests" is a pause, not the end; so is a dropped connection
            busy = isinstance(exc, urllib.error.HTTPError) and exc.code in (429, 503)
            if not busy and (attempt or not websearch.passing(exc)):
                raise
            status = 429
        data = json.loads(body.decode("utf-8", errors="replace")) if status == 200 else {}
        code = str((data.get("error") or {}).get("code", "")) if isinstance(data, dict) else ""
        if status not in (429, 503) and "busy" not in code:
            return data.get("query") or {} if isinstance(data, dict) else {}
        if attempt == 0:
            time.sleep(pause)
    raise Busy()


def _pages(got: dict) -> list[dict]:
    return sorted((p for p in got.get("pages") or [] if isinstance(p, dict) and p.get("title") and not p.get("missing") and not p.get("invalid")),
                  key=lambda p: p.get("index", 99))


def _mixed(page: dict) -> bool:
    return "disambiguation" in (page.get("pageprops") or {})


ALIKE = 0.8                     # from here on a name is near enough to be a guess
_kept: dict[tuple, tuple[float, Found]] = {}      # what the web gave: the same wish gets the same picture, and needs no network for it
KEPT_S, KEPT = 900.0, 16


def forget() -> None:
    _kept.clear()


def find(subject: str, lang: str = "en", avoid: tuple = (), open_url: Optional[Callable] = None, resolve: Optional[Callable] = None, pause: float = 1.5) -> Found:
    """The picture of ``subject``. ``avoid``: titles that were shown and were wrong."""
    key = (" ".join(str(subject or "").split()).casefold(), lang)
    if open_url is not None or avoid:
        _kept.pop(key, None)
        return _find(subject, lang, avoid, open_url, resolve, pause)
    at, found = _kept.get(key, (0.0, None))
    if found is None or time.monotonic() - at > KEPT_S:
        found = _find(subject, lang, avoid, None, resolve, pause)
        if found.state == "shown":
            _kept[key] = (time.monotonic(), found)
            while len(_kept) > KEPT:
                _kept.pop(next(iter(_kept)))
    return replace(found, near=list(found.near))


def _find(subject: str, lang: str, avoid: tuple, open_url: Optional[Callable], resolve: Optional[Callable], pause: float) -> Found:
    fetch = open_url or images.fetch
    open_url, resolve = open_url or websearch._default_open, resolve or websearch.socket.getaddrinfo
    subject = " ".join(str(subject or "").replace("|", " ").split())[:120]
    if not images._names(subject) or photos.points(subject) or photos.of_somebody(subject):
        return Found("none", subject)
    plain = re.sub(r"^(?:the|an?|some|os?|as?|uma?|uns|umas)\s+(?=\S)", "", subject, flags=re.I)
    wrong = {t.casefold() for t in avoid}
    near: list[str] = []
    chosen, step, seen = None, "", []
    try:
        names = list(dict.fromkeys(n for n in (plain, plain.title() if plain.islower() else plain, subject, _AROUND.split(plain, maxsplit=1)[0])))
        got = _ask(lang, {"titles": "|".join(names), "redirects": 1}, open_url, pause)
        mixed = False
        steps = {x.get("from"): x.get("to") for kind in ("normalized", "redirects") for x in got.get(kind) or [] if isinstance(x, dict)}
        by_title = {p["title"]: p for p in _pages(got)}
        for name in names:                                    # the plain name first
            title = name
            for _ in range(3):
                title = steps.get(title, title)
            page = by_title.get(title) or by_title.get(title[:1].upper() + title[1:])
            if page is None or page["title"].casefold() in wrong or mixed:
                continue
            if _mixed(page):
                mixed = True
                continue
            chosen, step = page, "title"
            break
        for kind in ("spelling", "search"):
            if chosen is not None or (mixed and kind == "spelling"):
                continue
            params = {"generator": "prefixsearch", "gpssearch": plain, "gpsprofile": "fuzzy", "gpslimit": 5} if kind == "spelling" else {
                "generator": "search", "gsrsearch": plain, "gsrlimit": 6}
            pages = [p for p in _pages(_ask(lang, params, open_url, pause)) if not _mixed(p) and p["title"].casefold() not in wrong]
            seen += pages
            fitting = [(p, fits(plain, p["title"])) for p in pages if not _BESIDE.search(p["title"]) or _BESIDE.search(plain)]
            good = [(p, n) for p, n in fitting if n is not None]
            if good:
                chosen = next((p for p, n in good if n == 0), good[0][0]) if not mixed else next((p for p, _n in good if p.get("thumbnail")), good[0][0])
                name = re.sub(r"\s*\(.*?\)$", "", chosen["title"])
                if kind == "spelling" and name != chosen["title"]:      # "Hitchcock (film)": now the name is known, and that several bear it
                    chosen, mixed, plain = None, True, name
                    continue
                step = step or kind
                if mixed:                                     # several bear the name: the others are offered
                    near = [p["title"] for p, _n in good if p is not chosen]
            elif not near:                                    # close, not close enough: a question, never a picture
                near = [p["title"] for p, _n in fitting if any(_same(x, y) for x in _words(plain) for y in _words(p["title"]))][:3]
    except Busy:
        return Found("error", subject, error="Wikipedia is busy right now; ask again in a moment.")
    except Exception as exc:  # noqa: BLE001
        return Found("error", subject, error=f"Wikipedia could not be reached ({websearch._reason(exc)}).")
    guess = chosen is None
    if guess:                                                 # the owner's choice: the best one, and said to be a guess
        alike = {p["title"]: p for p in seen if p.get("thumbnail") and not _BESIDE.search(p["title"]) and likeness(plain, p["title"]) >= ALIKE}
        chosen = max(alike.values(), key=lambda p: likeness(plain, p["title"]), default=None)
        if chosen is None:
            return Found("none", subject, near=near)
        near, step = [t for t in dict.fromkeys([*alike, *near]) if t != chosen["title"]][:3], "likeness"
    title = str(chosen["title"])
    about = websearch.sanitize(str(chosen.get("description") or ""))[0].strip()
    respelled = _misspelled(re.sub(r"^(?:the|an?|some|os?|as?|uma?|uns|umas)\s+(?=\S)", "", subject, flags=re.I), title)
    out = Found("bare", subject, title, about, near=near, respelled=respelled and not guess, guess=guess, step=step)
    thumb = (chosen.get("thumbnail") or {}).get("source", "")
    if not images._image_url_ok(thumb) or not websearch.public_url(thumb, resolve):
        return out
    for attempt in range(2):
        try:
            status, kind, raw = fetch(urllib.request.Request(thumb, headers={"User-Agent": websearch.USER_AGENT}), websearch.TIMEOUT_S)
            break
        except Exception as exc:  # noqa: BLE001
            if attempt == 0 and websearch.passing(exc):
                time.sleep(pause)
                continue
            out.state, out.error = "error", f"the picture could not be loaded ({websearch._reason(exc)})."
            return out
    if status == 200 and str(kind).lower().startswith("image/") and len(raw) <= images.MAX_FETCH:
        out.state, out.raw = "shown", raw
    return out


def look(subject: str, langs: tuple = ("en",), avoid: tuple = (), reach: str = "", known: bool = False) -> Found:
    """Wikipedia first. It has no picture, or does not answer: the places of ``reach`` (``sources.OPEN``, ...; "" = none) are asked, by the
    name the article has if there is one. ``known``: only for what has an article."""
    from . import sources

    found = _wikipedia(subject, langs, avoid)
    if found.state == "shown" or not reach or known and found.state != "bare":
        return found
    photo, asked = sources.find(re.sub(r"\s*\(.*?\)$", "", found.title) or subject, reach, avoid)
    if photo is None:
        return replace(found, asked=asked)
    return replace(found, state="shown", first=found.state, error="", raw=photo.raw, named=photo.name, credit=photo.credit, lacks=photo.lacks, source=photo.source, asked=asked, step=f"{found.step or 'title'} at {photo.source}")


def another(subject: str, avoid: tuple, reach: str) -> Found:
    """One more picture of the same, after one was shown: Wikipedia has only the one, so the other places are asked at once."""
    from . import sources

    photo, asked = sources.find(re.sub(r"\s*\(.*?\)$", "", subject), reach, avoid)
    if photo is None:
        return Found("none", subject, asked=asked, first="more")
    return Found("shown", subject, subject, raw=photo.raw, named=photo.name, credit=photo.credit, lacks=photo.lacks, source=photo.source, asked=asked, first="more", step=f"another at {photo.source}")


def _wikipedia(subject: str, langs: tuple, avoid: tuple) -> Found:
    """``find`` in the Wikipedia of the words asked in, then in the one of the settings ("Cristo Redentor" is an article of the
    Portuguese one only)."""
    first = None
    for lang in dict.fromkeys(langs):
        found = find(subject, lang, avoid)
        if found.state in ("shown", "error"):
            return found if found.state == "shown" or first is None else first
        first = first or found
    return first or Found("none", subject)


__all__ = ["Found", "find", "fits", "look"]
