"""Where a photograph comes from when Wikipedia has none, or does not answer: Wikimedia Commons, Openverse, and any website when the
owner allows it (``visual.picture_sources``).

Wikipedia's picture is the best there is, because an article says what it shows. Here only the title of a picture speaks for it. So every
word that was asked for has to stand in the title, spelling counts, and a grave, a street or a signature of that name is not the person.
What is found carries its author and its licence, and the reply says where it is from.

Each place is asked once. One that wants a pause (429) gets a quarter of an hour. A file is taken from the place's own host only; for
"any website" from a public https address and from nowhere inside this house."""
from __future__ import annotations

import json
import logging
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, replace
from html.parser import HTMLParser
from typing import Callable, Optional

from ..core import websearch
from . import images, photos

log = logging.getLogger(__name__)

OPEN, WIKIMEDIA, ANY = "open", "wikimedia", "any"
CHOICES = ((OPEN, "Free collections"), (WIKIMEDIA, "Wikipedia and Commons only"), (ANY, "Any website"))
COMMONS, OPENVERSE, SITES = "Wikimedia Commons", "Openverse", "other websites"
PLACES = {OPEN: (COMMONS, OPENVERSE), WIKIMEDIA: (COMMONS,), ANY: (COMMONS, OPENVERSE, SITES)}
COMMONS_API, OPENVERSE_API = "https://commons.wikimedia.org/w/api.php", "https://api.openverse.org/v1/images/"
OPENVERSE_HOSTS = ("api.openverse.org",)          # its own small copies: the sites the pictures lie on are never asked
LIMIT_S = 25.0                                    # for all places together
PAUSE_S = 15 * 60
BUSY_S = 1.5
PAGES, TRIES, SMALLEST = 4, 3, 200                # websites opened, files tried at one place, pixels

# of the name, and not the one who bears it
_NOT_IT = re.compile(r"\b(?:grave|tomb|tombstone|street|stra(?:ss|\u00df)e|rua|avenue|square|plaque|placa|signature|autograph|assinatura|stamp|selo|coin|banknote|map|mapa|logo|icon|diagram|chart|flag|coat of arms|"
                     r"book|cover|poster|house|birthplace|museum|school|institute|university|hospital|station|metro|statue|est\u00e1tua|bust|monument|memorial|doodle|costume|cosplay|toy|drawing|cartoon|letter|document|screenshot)s?\b", re.I)
# shops: their pictures carry a watermark and may not be used
_SHOPS = re.compile(r"(?:^|\.)(?:istockphoto|shutterstock|alamy|dreamstime|gettyimages|depositphotos|123rf|bigstockphoto|stock\.adobe|freepik|vecteezy|pinterest|ebay|amazon|aliexpress|etsy|redbubble)\.", re.I)
_MAGIC = (b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"GIF8")
_BEFORE_IT = re.compile(r"\s(?:in|on|at|with|under|near|by|of|from|during|behind|beside|over|em|n[oa]s?|com|sob|perto|d[eoa]s?|durante)\s", re.I)      # "an old barn in winter": the barn
_pause: dict[str, float] = {}


@dataclass
class Photo:
    raw: bytes
    name: str                                     # the title it has there
    credit: str
    source: str
    lacks: tuple = ()                             # the words asked for that its title does not have


def forget() -> None:
    _pause.clear()


def reach_of(value) -> str:
    return value if value in PLACES else OPEN


def _plain(text, n: int) -> str:
    """A stranger's words as words: no marks, no addresses, and nothing that is addressed to a model."""
    clean, removed = websearch.sanitize(" ".join(websearch._strip_tags(str(text or "")).split()))
    if removed:
        return ""
    clean = re.sub(r"\b(?:https?|javascript|data|file):\S*", " ", clean, flags=re.I)
    return " ".join(re.sub(r"[\[\]()*_`#|<>\\{}!\u201c\u201d\"]", " ", clean).split())[:n].strip()


def _words(text: str) -> set[str]:
    from .labs import fold

    return {w.rstrip("s") or w for w in images._names(fold(text))}


def _spare(subject: str, title: str) -> Optional[int]:
    """How many words the title has beside the ones asked for; None when it is not of that."""
    a, b = _words(subject), _words(title)
    if not a or not a <= b or _NOT_IT.search(title) and not _NOT_IT.search(subject):
        return None
    return sum(not w.isdigit() for w in b - a)


def _lacks(subject: str, title: str) -> Optional[tuple]:
    """The words a title lacks that comes near: it names the thing itself, one word more of what it is ("red barn": a barn owl in winter is
    no barn), and at least half of all. None when it does not, and for every name: Ada Maria Ruiz is not nearly Ada Maria Lovelace."""
    if any(w[:1].isupper() for w in subject.split()) or _NOT_IT.search(title) and not _NOT_IT.search(subject):
        return None
    words, has = [w for w in subject.split() if _words(w)], _words(title)
    itself = [w for w in _BEFORE_IT.split(subject, maxsplit=1)[0].split() if _words(w)]
    gone = tuple(w for w in words if not _words(w) <= has)
    kept = len(words) - len(gone)
    near = itself and itself[-1] not in gone and (len(itself) == 1 or any(w not in gone for w in itself[:-1]))
    return gone if near and kept >= 2 and kept * 2 >= len(words) else None


def _photograph(kind: str, raw: bytes) -> bool:
    return str(kind).lower().startswith("image/") and len(raw) <= images.MAX_FETCH and (raw.startswith(_MAGIC) or raw[:4] == b"RIFF" and raw[8:12] == b"WEBP")


class _Look:
    """One look: what is asked for, and how the web is reached."""

    def __init__(self, subject: str, avoid: tuple, open_url, fetch, resolve, until: float) -> None:
        self.subject, self.wrong, self.until = subject, {a.casefold() for a in avoid}, until
        self.nearly: list[tuple] = []                # (words its title lacks, less for every word it does have, words in all, how to get it)
        self.open, self.fetch, self.resolve = open_url or websearch._default_open, fetch, resolve or socket.getaddrinfo

    def late(self) -> bool:
        return time.monotonic() > self.until

    def json(self, url: str, params: dict) -> dict:
        request = urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers={"User-Agent": websearch.USER_AGENT})
        for left in (1, 0):
            status, _kind, body = self.open(request, websearch.TIMEOUT_S)
            data = json.loads(body.decode("utf-8", errors="replace")) if status == 200 else {}
            data = data if isinstance(data, dict) else {}
            if status == 200 and "busy" not in str((data.get("error") or {}).get("code", "")):
                return data
            if left and status == 200:                   # Commons' search is often full for a second
                time.sleep(BUSY_S)
                continue
            raise urllib.error.HTTPError(url, 503 if status == 200 else status, "busy", {}, None)
        return {}

    def file(self, url: str, hosts: Optional[tuple]) -> bytes:
        """The photograph at ``url``, or nothing. ``hosts``: where it may lie; None = at any public https address."""
        parts = urllib.parse.urlsplit(url)
        if parts.scheme != "https" or parts.username or hosts is not None and websearch.host_name(url) not in hosts or not websearch.public_url(url, self.resolve):
            return b""
        request = urllib.request.Request(url, headers={"User-Agent": websearch.USER_AGENT})
        try:
            status, kind, raw = self.fetch(request, websearch.TIMEOUT_S, hosts) if self.fetch else websearch.open_whole(request, websearch.TIMEOUT_S, images.MAX_FETCH, hosts)
        except Exception as exc:  # noqa: BLE001
            log.info("a picture could not be loaded: %s", websearch._reason(exc))
            return b""
        return raw if status == 200 and _photograph(kind, raw) else b""

    def best(self, found: list[tuple[str, Callable]]) -> Optional[Photo]:
        """The first that loads of those whose title fits; the title that says least beside it first. ``found``: (title, how to get it)."""
        fitting = [(_spare(self.subject, name), k, get) for k, (name, get) in enumerate(found) if name and name.casefold() not in self.wrong]
        for _n, _k, get in sorted((x for x in fitting if x[0] is not None), key=lambda x: x[:2])[:TRIES]:
            if self.late():
                return None
            photo = get()
            if photo is not None:
                return photo
        for (spare, _k, get), (name, _g) in zip(fitting, [f for f in found if f[0] and f[0].casefold() not in self.wrong]):
            lacks = _lacks(self.subject, name) if spare is None else None
            if lacks:
                said = name.casefold().split()
                self.nearly.append((lacks, -sum(w.casefold() in said for w in self.subject.split()), len(_words(name)), get))
        return None

    def nearest(self) -> Optional[Photo]:
        """When no title anywhere has every word: the one that lacks least, and which words those are."""
        for lacks, _said, _n, get in sorted(self.nearly, key=lambda x: (len(x[0]), *x[1:3]))[:TRIES]:
            photo = None if self.late() else get()
            if photo is not None:
                return replace(photo, lacks=lacks)
        return None


def _commons(look: _Look) -> Optional[Photo]:
    got = look.json(COMMONS_API, {"action": "query", "format": "json", "formatversion": 2, "generator": "search", "gsrnamespace": 6, "gsrlimit": 20,
                                  "gsrsearch": "filetype:bitmap " + look.subject, "prop": "imageinfo", "iiprop": "url|extmetadata|size", "iiurlwidth": images.THUMB,
                                  "iiextmetadatafilter": "Artist|LicenseShortName"})
    found = []
    for page in sorted((p for p in (got.get("query") or {}).get("pages") or [] if isinstance(p, dict)), key=lambda p: p.get("index", 99)):
        info = next(iter(page.get("imageinfo") or []), {})
        if int(info.get("thumbwidth") or 0) < SMALLEST:
            continue
        name = _plain(re.sub(r"^\w+:|\.\w{3,4}$", "", str(page.get("title", ""))), 80)
        said = {k: _plain((v or {}).get("value"), 40) for k, v in (info.get("extmetadata") or {}).items() if isinstance(v, dict)}
        credit = ", ".join(filter(None, (said.get("Artist"), said.get("LicenseShortName"), COMMONS)))

        def get(url=str(info.get("thumburl", "")), name=name, credit=credit) -> Optional[Photo]:
            raw = look.file(url, images.IMAGE_HOSTS)
            return Photo(raw, name, credit, COMMONS) if raw else None
        found.append((name, get))
    return look.best(found)


def _licence(one: dict) -> str:
    kind, version = str(one.get("license") or "").lower(), _plain(one.get("license_version"), 6)
    return "public domain" if kind == "pdm" else "CC0" if kind == "cc0" else f"CC {_plain(kind, 12).upper()} {version}".strip() if kind else ""


def _openverse(look: _Look) -> Optional[Photo]:
    got = look.json(OPENVERSE_API, {"q": look.subject, "page_size": 20, "mature": "false"})
    found = []
    for one in got.get("results") or []:
        if not isinstance(one, dict) or 0 < int(one.get("width") or 0) < SMALLEST:
            continue
        name = _plain(one.get("title"), 80)
        credit = ", ".join(filter(None, (_plain(one.get("creator"), 40), _licence(one), _plain(one.get("source"), 20), f"via {OPENVERSE}")))

        def get(url=str(one.get("thumbnail") or ""), name=name, credit=credit) -> Optional[Photo]:
            raw = look.file(url, OPENVERSE_HOSTS)
            return Photo(raw, name, credit, OPENVERSE) if raw else None
        found.append((name, get))
    return look.best(found)


class _Head(HTMLParser):
    """The title of a page and the picture it gives to others who link to it."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title, self.image, self._in = "", "", False

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        self._in = tag == "title" and not self.title
        if tag == "meta" and not self.image and (a.get("property") or a.get("name", "")).lower() in ("og:image", "og:image:secure_url", "twitter:image", "twitter:image:src"):
            self.image = a.get("content", "").strip()

    def handle_endtag(self, tag):
        self._in = False

    def handle_data(self, data):
        if self._in:
            self.title += data


def _sites(look: _Look) -> Optional[Photo]:
    results, status = websearch._web_results(look.subject, "en", look.open, careful=True)
    if status == 202:
        raise urllib.error.HTTPError(websearch.WEB_SEARCH_URL, 429, "busy", {}, None)
    found = []
    for one in [r for r in results if not _SHOPS.search(websearch.host_name(r.url)) and _spare(look.subject, _plain(r.title, 200)) is not None][:PAGES]:
        said = _plain(one.title, 200)

        def get(url=one.url, said=said) -> Optional[Photo]:
            parts = urllib.parse.urlsplit(url)
            if parts.scheme != "https" or parts.username or not websearch.public_url(url, look.resolve):
                return None
            try:
                status, kind, body = look.open(urllib.request.Request(url, headers={"User-Agent": websearch.USER_AGENT}), websearch.TIMEOUT_S)
                head = _Head()
                head.feed(body.decode("utf-8", errors="replace") if status == 200 and "html" in str(kind) else "")
                picture = urllib.parse.urljoin(url, head.image)
            except Exception as exc:  # noqa: BLE001
                log.info("a page could not be read for its picture: %s", websearch._reason(exc))
                return None
            name = _plain(head.title, 80) if head.title.strip() else said[:80]
            if not head.image or _spare(look.subject, name) is None or name.casefold() in look.wrong:
                return None
            raw, host = look.file(picture, None), websearch.host_name(url).removeprefix("www.")
            return Photo(raw, name, f"From {host}; its licence is not known", host) if raw else None
        found.append((said, get))
    return look.best(found)


_ASK = {COMMONS: _commons, OPENVERSE: _openverse, SITES: _sites}


def find(subject: str, reach: str = OPEN, avoid: tuple = (), open_url: Optional[Callable] = None, fetch: Optional[Callable] = None, resolve: Optional[Callable] = None,
         until: Optional[float] = None) -> tuple[Optional[Photo], list[str]]:
    """(the photograph or None, the places that were asked). Blocking: worker thread."""
    subject = " ".join(re.sub(r"[^\w\s'\u2019.-]|(?<!\w)-", " ", re.sub(r"^(?:the|an?|some|os?|as?|uma?|uns|umas)\s+(?=\S)", "", " ".join(str(subject or "").split()), flags=re.I)).split())[:120]
    if not images._names(subject) or photos.points(subject) or photos.of_somebody(subject) or photos.private(subject):
        return None, []
    look, asked = _Look(subject, avoid, open_url, fetch, resolve, until or time.monotonic() + LIMIT_S), []
    for place in PLACES[reach_of(reach)]:
        if look.late():
            break
        asked.append(place)
        if time.monotonic() < _pause.get(place, 0.0):
            continue
        try:
            photo = _ASK[place](look)
        except Exception as exc:  # noqa: BLE001 - the next place is asked
            if isinstance(exc, urllib.error.HTTPError) and exc.code == 429:
                _pause[place] = time.monotonic() + PAUSE_S
            log.info("%s was asked for a picture and failed: %s", place, websearch._reason(exc))
            continue
        if photo is not None:
            return photo, asked
    return look.nearest(), asked


__all__ = ["ANY", "CHOICES", "OPEN", "Photo", "WIKIMEDIA", "find", "forget", "reach_of"]
