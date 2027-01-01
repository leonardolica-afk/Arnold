"""Pictures in the visual engine: photos from Wikimedia Commons and images Arnold generates.

* **From the web** (web search on, ``visual.web_images``): "show me a picture of the Eiffel Tower",
  "what does a pangolin look like?": ``photos`` reads whom or what is meant, ``finder`` gets the lead picture of
  that one article from Wikimedia's own image hosts only. ``wikimedia`` here is the open search of the picture
  chooser, where the owner picks.
* **Generated** (``visual.image_runtime`` + ``visual.image_model``): "generate an image of a red
  fox in the snow" runs stable-diffusion.cpp's ``sd`` executable the user chose, on this computer,
  with the prompt as one argument (never a shell), and shows the PNG it writes.
* **In a diagram** (``illustrate``): the nodes of a graph and the events of a timeline get the lead image of
  the Wikipedia article of their own name: one request for all names, then a search for the few it did not
  know; a picture whose article does not share a name with the label is left out rather than guessed.

Every image is decoded and re-encoded by Qt before anything shows it (a malformed file never
reaches the page, metadata is dropped, at most 1600 px on a side), stored once by its SHA-256 under
``<data dir>/visual-images`` and referenced by that digest from an ``image`` visual spec: the spec
stays small, data-only and URL-free, and the page receives the pixels as a ``data:`` URI through
the host bridge (its Content-Security-Policy allows ``img-src data:`` and nothing on the network).
"""
from __future__ import annotations

import base64
import functools
import hashlib
import json
import logging
import os
import re
import subprocess
import tempfile
import time
import urllib.parse
from difflib import SequenceMatcher
import urllib.request
from pathlib import Path
from typing import Callable, Optional

from ..core import websearch
from ..core.paths import data_dir

log = logging.getLogger(__name__)

MAX_SIDE = 1600
MAX_FETCH = 4_000_000
MAX_OWN = 60_000_000                  # a picture file of the owner's own
THUMB = 960
IMAGE_HOSTS = ("upload.wikimedia.org", "thumb.wikimedia.org")  # Wikipedia moved thumbnails to thumb.
GENERATE_TIMEOUT_S = 900
_REF = re.compile(r"[0-9a-f]{16}")

# "generate an image of …", "draw me a picture of …", "gere uma imagem de …"
_GENERATE = re.compile(
    r"\b(?:generate|create|make|render|paint|draw|imagine)\b[^.?!]{0,12}\b(?:me )?(?:an? |the )?(?:new )?"
    r"(?:ai )?(?:image|picture|illustration|artwork|painting|photo)s?\s+(?:of|showing|with)\s+(.{2,300}?)\s*[.!]*$|"
    r"\b(?:gere|gerar|crie|criar|fa[cç]a|desenhe|pinte)\b[^.?!]{0,12}\b(?:uma |um )?(?:imagem|figura|ilustra[cç][aã]o|"
    r"pintura|foto)\s+(?:de|do|da|com)\s+(.{2,300}?)\s*[.!]*$", re.I)


def wants_picture(text: str) -> Optional[str]:
    """The subject of a request for a photograph, when the message names one (``photos.read`` also knows the conversation)."""
    from .photos import read

    wish = read(text)
    return wish.subject if wish is not None and wish.kind == "look" else None


# "show me who was the president of the USSR in 1960" (typed "show me a ho was ..."): a person, never a chart
# (who is / was only: "show me who won the world cup" is teams and years; "who I am" is the memory view)
_WHO = re.compile(r"\b(?:show|find|mostre|mostra)\b(?:\s+me)?(?:\s+a)?\s+(?:(?:who|ho)(?:'s|\s+(?:is|was))|"
                  r"quem\s+(?:[e\u00e9]|foi|era))\b(?!\s+(?:i|you|eu|voc[e\u00ea])\b)", re.I)


def wants_person(text: str) -> bool:
    return bool(_WHO.search(text or ""))


_PARTICLES = {"da", "de", "do", "dos", "das", "di", "van", "von", "der", "den", "del", "la", "le", "bin", "ibn", "al"}
_LEADING = {"The", "A", "An", "In", "On", "At", "As", "It", "He", "She", "They", "This", "That", "His", "Her", "Its",
            "During", "From", "By", "After", "Before", "Since", "Yes", "No", "Well", "So", "Em", "Na", "O", "Os", "Ele",
            "Ela", "Durante", "Desde", "Sim", "N\u00e3o", "Strictly", "Technically", "Officially"}
_INSTITUTION = {"Union", "States", "Republic", "Kingdom", "Party", "Committee", "Council", "Soviet", "Empire",
                "Federation", "Secretary", "Premier", "President", "Minister", "Chairman", "General", "Presidium",
                "Supreme", "Central", "Communist", "Uni\u00e3o", "Rep\u00fablica", "Partido"}


_SHORTENED = re.compile(r"(?:that|it|he|she|here|there|this|who|what|let|they|these|those|we|you|i)['\u2019](?:s|re|m|d|ll|ve)$", re.I)


def person_in(answer: str) -> str:
    """The first full name (two or more capitalised words) in the reply's first sentence: whom a "show me who
    ..." question is about ("Nikita Khrushchev held the top power in the USSR in 1960" -> "Nikita Khrushchev")."""
    first = re.split(r"(?<=[.!?])\s+", (answer or "").strip(), maxsplit=1)[0]
    runs, run = [], []
    for token in re.findall(r"[^\W\d_][\w'\u2019-]*|[^\w\s]", first) + ["."]:
        if token[:1].isupper() or (run and token in _PARTICLES):
            run.append(token)
            continue
        while run and run[-1] in _PARTICLES:
            run.pop()
        if run:
            runs.append(run)
        run = []
    for run in runs:
        while run and (run[0] in _LEADING or _SHORTENED.match(run[0])):       # "That's Mary Shelley" named nobody called That's
            run = run[1:]
        if len(run) >= 2 and not any(w in _INSTITUTION for w in run):
            return " ".join(run)
    return ""


def respell(subject: str, answer: str) -> str:
    """The subject with each word spelled as the reply spelled the closest name ("nikita krushev" and a reply
    about "Nikita Khrushchev" -> "Nikita Khrushchev"); "" when no word needs a new spelling."""
    names: dict[str, str] = {}
    for word in re.findall(r"[^\W\d_][\w'\u2019-]*", answer or ""):
        if word[:1].isupper():
            names.setdefault(word.lower(), word)
    out, changed = [], False
    for word in (subject or "").split():
        low = word.lower()
        if low in names:
            out.append(names[low])
            continue
        best = max(names, key=lambda n: SequenceMatcher(None, low, n).ratio(), default="")
        if len(low) >= 4 and best and SequenceMatcher(None, low, best).ratio() >= 0.75:
            out.append(names[best])
            changed = True
        else:
            out.append(word)
    return " ".join(out) if changed else ""


def wants_generation(text: str) -> Optional[str]:
    m = _GENERATE.search((text or "").strip())
    if not m:
        return None
    subject = next((g for g in m.groups() if g), "").strip(" \"'“”")
    return subject or None


# -- configuration ---------------------------------------------------------------------------------
def generator_ready(cfg) -> bool:
    exe, model = str(cfg.get("visual.image_runtime", "") or ""), str(cfg.get("visual.image_model", "") or "")
    return bool(exe and model and Path(exe).is_file() and Path(model).is_file())


def generator_label(cfg) -> str:
    exe, model = str(cfg.get("visual.image_runtime", "") or ""), str(cfg.get("visual.image_model", "") or "")
    if generator_ready(cfg):
        return f"Ready: {Path(model).name}"
    if exe and not Path(exe).is_file():
        return "The image generator program was not found"
    if model and not Path(model).is_file():
        return "The image model file was not found"
    return "Not set up"


# -- the store ---------------------------------------------------------------------------------------
def store_dir() -> Path:
    folder = data_dir() / "visual-images"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def normalize(raw: bytes) -> Optional[tuple[bytes, str, int, int]]:
    """Decode and re-encode with Qt: (bytes, mime, width, height), or None when it is not an image."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
    from PySide6.QtGui import QImage

    if not raw or len(raw) > MAX_FETCH * 4:
        return None
    img = QImage.fromData(QByteArray(raw))
    if img.isNull() or img.width() < 8 or img.height() < 8:
        return None
    if max(img.width(), img.height()) > MAX_SIDE:
        img = img.scaled(MAX_SIDE, MAX_SIDE, Qt.AspectRatioMode.KeepAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    alpha = img.hasAlphaChannel()
    buf = QByteArray()
    dev = QBuffer(buf)
    dev.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(dev, "PNG" if alpha else "JPEG", -1 if alpha else 88)
    dev.close()
    data = bytes(buf.data())
    return (data, "image/png" if alpha else "image/jpeg", img.width(), img.height()) if data else None


def redraw(raw, side: int = 2560) -> Optional[tuple[bytes, str, int, int]]:
    """A picture for the owner's notes, made anew from its pixels: (bytes, mime, width, height), or None when it is none. ``raw``: a
    file's bytes, or a ``QImage`` (the clipboard). A photo stands upright and loses what its camera wrote into it, the place among it.
    Letters stay sharp: a screenshot remains a PNG as long as that is not too large."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize, Qt
    from PySide6.QtGui import QImage, QImageReader

    plain = isinstance(raw, QImage)
    if plain:
        img, sharp = raw, True
    else:
        if not raw or len(raw) > MAX_OWN:
            return None
        inside = QBuffer()
        inside.setData(QByteArray(raw))
        inside.open(QIODevice.OpenModeFlag.ReadOnly)
        reader = QImageReader(inside)
        reader.setAutoTransform(True)
        size = reader.size()
        sharp = bytes(reader.format()).lower() in (b"png", b"bmp", b"gif")
        if size.isValid() and max(size.width(), size.height()) > side and not sharp:
            reader.setScaledSize(size.scaled(QSize(side, side), Qt.AspectRatioMode.KeepAspectRatio))
        img = reader.read()
    if img.isNull() or img.width() < 8 or img.height() < 8:
        return None
    if max(img.width(), img.height()) > side:
        img = img.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    alpha = img.hasAlphaChannel()
    img = img.convertToFormat(QImage.Format.Format_ARGB32 if alpha else QImage.Format.Format_RGB32)
    for key in img.textKeys():
        img.setText(key, "")

    def write(form: str, quality: int) -> bytes:
        buf = QByteArray()
        dev = QBuffer(buf)
        dev.open(QIODevice.OpenModeFlag.WriteOnly)
        img.save(dev, form, quality)
        dev.close()
        return bytes(buf.data())

    data, mime = (write("PNG", -1), "image/png") if sharp or alpha else (write("JPEG", 90), "image/jpeg")
    if mime == "image/png" and not alpha and len(data) > MAX_FETCH:
        data, mime = write("JPEG", 92), "image/jpeg"
    return (data, mime, img.width(), img.height()) if data else None


def put(raw: bytes) -> Optional[dict]:
    """Store an image (normalised); {"ref", "mime", "width", "height"} or None."""
    done = normalize(raw)
    if done is None:
        return None
    data, mime, w, h = done
    ref = hashlib.sha256(data).hexdigest()[:16]
    ext = ".png" if mime == "image/png" else ".jpg"
    path = store_dir() / f"{ref}{ext}"
    if _stored(ref)[1] is None:                              # new, or damaged since
        tmp = path.with_suffix(ext + ".partial")
        tmp.write_bytes(data)
        os.replace(tmp, path)
    return {"ref": ref, "mime": mime, "width": w, "height": h}


def _stored(ref) -> tuple[str, Optional[bytes]]:
    """(mime, bytes) of a stored picture. A reference is the beginning of the picture's own SHA-256: a file that was damaged or exchanged
    no longer bears it, and counts as missing."""
    if not isinstance(ref, str) or not _REF.fullmatch(ref):
        return "", None
    for ext, mime in ((".jpg", "image/jpeg"), (".png", "image/png")):
        path = store_dir() / f"{ref}{ext}"
        try:
            data = path.read_bytes() if path.is_file() else None
        except OSError:
            data = None
        if data is not None and hashlib.sha256(data).hexdigest().startswith(ref):
            return mime, data
        if data is not None:
            log.warning("a stored picture is not what it was; it is left out")
    return "", None


def raw_of(ref: str) -> Optional[bytes]:
    """A stored picture as it lies there."""
    return _stored(ref)[1]


def data_uri(ref: str) -> Optional[str]:
    mime, data = _stored(ref)
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii") if data is not None else None


def whole(spec: Optional[dict]) -> bool:
    """Are all the pictures a visual names there to be shown?"""
    refs = refs_in(spec)
    return bool(refs) and all(raw_of(r) is not None for r in refs)


def _small(ref: str, side: int) -> Optional[str]:
    """The same picture at most ``side`` px wide and high, for a card in a diagram. What is remembered of it counts only while the
    picture itself is there and whole, and a miss is not remembered: it may come back."""
    return _made_small(ref, side) if raw_of(ref) is not None else None


@functools.lru_cache(maxsize=64)
def _made_small(ref: str, side: int) -> Optional[str]:
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
    from PySide6.QtGui import QImage

    img = QImage.fromData(QByteArray(raw_of(ref) or b""))
    if img.isNull():
        return None
    if max(img.width(), img.height()) <= side:
        return data_uri(ref)
    img = img.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    alpha, buf = img.hasAlphaChannel(), QByteArray()
    dev = QBuffer(buf)
    dev.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(dev, "PNG" if alpha else "JPEG", -1 if alpha else 86)
    dev.close()
    return f"data:image/{'png' if alpha else 'jpeg'};base64," + base64.b64encode(bytes(buf.data())).decode("ascii")


CARD_SIDE = 640                       # twice the widest card of a timeline


def refs_in(spec: dict) -> list[str]:
    """The stored pictures a visual names, in order: an ``image`` spec's own, the ones on the nodes of a graph
    and on the events of a timeline, and those of every panel of a board."""
    if not isinstance(spec, dict):
        return []
    if spec.get("kind") == "board":
        return list(dict.fromkeys(r for p in spec.get("panels", []) for r in refs_in(p)))
    holders = {"image": spec.get("images"), "graph": spec.get("nodes"), "timeline": spec.get("events")}.get(spec.get("kind"))
    found = [x.get("ref") if spec["kind"] == "image" else (x.get("image") or {}).get("ref")
             for x in holders or [] if isinstance(x, dict)]
    return list(dict.fromkeys(r for r in found if isinstance(r, str)))


def payload_for(spec: dict) -> dict:
    """{ref: data URI} for every picture a visual names (missing ones are left out): full size for an
    ``image`` visual, small for the cards of a diagram."""
    if isinstance(spec, dict) and spec.get("kind") == "board":
        out: dict = {}
        for panel in spec.get("panels", []):
            out.update(payload_for(panel))
        return out
    full = isinstance(spec, dict) and spec.get("kind") == "image"
    pairs = ((r, data_uri(r) if full else _small(r, CARD_SIDE)) for r in refs_in(spec))
    return {ref: uri for ref, uri in pairs if uri}


def _clean(text: str, n: int) -> str:
    text = re.sub(r"[<>\x00-\x1f\x7f]", "", " ".join(str(text or "").split()))
    text = re.sub(r"\b[a-z][a-z0-9+.-]{1,15}://\S*", "", text, flags=re.I)
    return text[:n].strip() or "Image"


def image_spec(title: str, summary: str, images: list[dict], source: str) -> dict:
    return {"version": 2, "kind": "image", "title": _clean(title, 72), "summary": _clean(summary, 210),
            "source": _clean(source, 96),
            "images": [{"ref": i["ref"], "caption": _clean(i.get("caption", ""), 120),
                        "credit": _clean(i.get("credit", ""), 96)} for i in images[:4]]}


# -- from the web -------------------------------------------------------------------------------------
Opener = websearch.Opener


def fetch(request: urllib.request.Request, timeout: float) -> tuple[int, str, bytes]:
    """One photograph, whole, from Wikimedia's own image hosts."""
    return websearch.open_whole(request, timeout, MAX_FETCH, IMAGE_HOSTS)


def _for_pictures(open_url: Opener) -> Opener:
    return fetch if open_url is websearch._default_open else open_url


def _image_url_ok(url: str) -> bool:
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    return parts.scheme == "https" and (parts.hostname or "") in IMAGE_HOSTS


def wikimedia(subject: str, lang: str = "en", limit: int = 3, open_url: Opener = websearch._default_open,
              resolve: Callable = websearch.socket.getaddrinfo, pause: float = 1.5) -> tuple[list[dict], str]:
    """Lead images of the Wikipedia pages that match ``subject``: ([{"bytes", "caption", "credit"}], error)."""
    subject = " ".join(str(subject or "").split())[:160]
    if not subject:
        return [], "Nothing to look for."
    api = websearch.wiki_api(lang)
    url = api + "?" + urllib.parse.urlencode({
        "action": "query", "generator": "search", "gsrsearch": subject, "gsrlimit": max(1, min(6, limit + 2)),
        "prop": "pageimages|description", "piprop": "thumbnail|name", "pithumbsize": THUMB, "format": "json",
        "formatversion": 2})
    headers = {"User-Agent": websearch.USER_AGENT}
    for attempt in range(2):
        try:
            status, _ctype, body = open_url(urllib.request.Request(url, headers=headers), websearch.TIMEOUT_S)
            data = json.loads(body.decode("utf-8", errors="replace")) if status == 200 else {}
        except Exception as exc:  # noqa: BLE001
            return [], f"Wikipedia could not be reached: {websearch._reason(exc)}"
        error = str(((data.get("error") or {}) if isinstance(data, dict) else {}).get("code", ""))
        if "busy" not in error and status not in (429, 503):
            break
        # "cirrussearch-too-busy-error" (seen live, 2026-12-24) was reported as "no picture"
        if attempt == 0:
            time.sleep(pause)
            continue
        return [], "Wikipedia's search is busy right now; ask again in a moment."
    pages = (data.get("query") or {}).get("pages", []) if isinstance(data, dict) else []
    pages = sorted([p for p in pages if isinstance(p, dict)], key=lambda p: p.get("index", 99))
    out = []
    for page in pages:
        thumb = (page.get("thumbnail") or {}).get("source", "")
        if not _image_url_ok(thumb) or not websearch.public_url(thumb, resolve):
            continue
        try:
            status, ctype, raw = _for_pictures(open_url)(urllib.request.Request(thumb, headers=headers), websearch.TIMEOUT_S)
        except Exception:  # noqa: BLE001
            continue
        if status != 200 or not str(ctype).lower().startswith("image/") or len(raw) > MAX_FETCH:
            continue
        title = str(page.get("title", ""))
        desc, _n = websearch.sanitize(str(page.get("description", "") or ""))
        out.append({"bytes": raw, "title": title, "caption": f"{title}: {desc}" if desc else title,
                    "credit": f"Wikimedia Commons, from the Wikipedia article \u201c{title}\u201d"})
        if len(out) >= limit:
            break
    return out, "" if out else f"Wikipedia has no picture for \u201c{subject}\u201d."


# "a timeline of the space race with pictures", "um diagrama da cadeia alimentar com fotos"
_WITH_PICTURES = re.compile(
    r"\b(?:with|using|and|add(?:ing)?|put(?:ting)?|include|including|plus)\b[^.?!]{0,24}\b(?:pictures?|photos?|photographs?|images?|pics?|"
    r"thumbnails?|portraits?)\b(?!\s+(?:size|quality|compression|format))|\billustrated\b|"
    r"\b(?:com|e|usando|adicion[ea]|coloque|inclu[ai])\b[^.?!]{0,24}\b(?:fotos?|imagens|imagem|retratos?)\b|\bilustrad[ao]s?\b", re.I)


def wants_illustrated(text: str) -> bool:
    """A diagram or timeline that should carry pictures ("... with photos of each")."""
    return bool(_WITH_PICTURES.search(text or ""))


_SMALL_WORDS = set("the a an of in on to for with and or its at by from is are was o a os as um uma de do da dos das no na nos nas em para com e ou "
                   "first last new old big small start end step phase launch lands landing begins ends war battle world".split())


def _names(text: str) -> set[str]:
    return {w for w in re.findall(r"[^\W_]{2,}", str(text or "").casefold()) if w not in _SMALL_WORDS}


def belongs(label: str, title: str) -> bool:
    """Whether the article ``title`` is about what ``label`` names: they share a word that carries meaning
    ("Gagarin in orbit" and "Yuri Gagarin"), or one is a plain form of the other ("Wolves", "Wolf")."""
    a, b = _names(label), _names(re.sub(r"\s*\(.*?\)$", "", title or ""))
    if a & b:
        return True
    return any(len(x) > 3 and len(y) > 3 and SequenceMatcher(None, x, y).ratio() >= 0.8 for x in a for y in b)


def lookup(names: list[str], lang: str = "en", open_url: Opener = websearch._default_open,
           resolve: Callable = websearch.socket.getaddrinfo, searches: int = 4) -> tuple[dict, str]:
    """({name: {"bytes", "credit", "title"}}, error): the lead image of each name's own article."""
    names = list(dict.fromkeys(" ".join(str(n or "").split())[:80] for n in names))[:20]
    names = [n for n in names if n and "|" not in n]
    if not names:
        return {}, "Nothing to look for."
    api, headers = websearch.wiki_api(lang), {"User-Agent": websearch.USER_AGENT}

    def ask(params: dict) -> dict:
        url = api + "?" + urllib.parse.urlencode(dict(params, action="query", format="json", formatversion=2, piprop="thumbnail",
                                                      pithumbsize=CARD_SIDE, ppprop="disambiguation"))
        status, _ctype, body = open_url(urllib.request.Request(url, headers=headers), websearch.TIMEOUT_S)
        data = json.loads(body.decode("utf-8", errors="replace")) if status == 200 else {}
        return data.get("query") or {} if isinstance(data, dict) else {}

    def usable(page: dict) -> bool:
        return isinstance(page, dict) and bool((page.get("thumbnail") or {}).get("source")) and "disambiguation" not in (page.get("pageprops") or {})

    pages: dict[str, dict] = {}
    try:
        got = ask({"titles": "|".join(names), "redirects": 1, "prop": "pageimages|pageprops", "pilimit": 50})
        step = {}
        for kind in ("normalized", "redirects"):
            step.update({x.get("from"): x.get("to") for x in got.get(kind) or [] if isinstance(x, dict)})
        by_title = {p.get("title"): p for p in got.get("pages") or [] if isinstance(p, dict)}
        for name in names:
            title = name
            for _ in range(3):
                title = step.get(title, title)
            page = by_title.get(title) or by_title.get(name[:1].upper() + name[1:])
            if page and usable(page):
                pages[name] = page
        for name in [n for n in names if n not in pages][:max(0, searches)]:
            found = ask({"generator": "search", "gsrsearch": name, "gsrlimit": 3, "prop": "pageimages|pageprops"})
            hits = sorted((p for p in found.get("pages") or [] if usable(p)), key=lambda p: p.get("index", 99))
            page = next((p for p in hits if belongs(name, p.get("title", ""))), None)
            if page:
                pages[name] = page
    except Exception as exc:  # noqa: BLE001
        if not pages:
            return {}, f"Wikipedia could not be reached: {websearch._reason(exc)}"
    out, seen = {}, set()
    for name, page in pages.items():
        thumb = page["thumbnail"]["source"]
        if thumb in seen or not _image_url_ok(thumb) or not websearch.public_url(thumb, resolve):
            continue                                       # the same picture on two cards says nothing
        seen.add(thumb)
        try:
            status, ctype, raw = _for_pictures(open_url)(urllib.request.Request(thumb, headers=headers), websearch.TIMEOUT_S)
        except Exception:  # noqa: BLE001
            continue
        if status == 200 and str(ctype).lower().startswith("image/") and len(raw) <= MAX_FETCH:
            title = str(page.get("title", ""))
            out[name] = {"bytes": raw, "title": title, "credit": f"Wikimedia Commons, article \u201c{title}\u201d"}
    return out, "" if out else "Wikipedia has no pictures for these."


def bare(spec: dict) -> list[str]:
    """The labels in a graph or timeline that could carry a picture and have none yet."""
    holders = {"graph": spec.get("nodes"), "timeline": spec.get("events")}.get(spec.get("kind")) or []
    return [x["label"] for x in holders if isinstance(x, dict) and not x.get("image") and x.get("shape") not in ("decision", "note")]


def illustrate(spec: dict, lang: str = "en", find: Callable = None, store: Callable = None) -> tuple[Optional[dict], int, str]:
    """(the visual with pictures on its nodes or events, how many were added, why none). Blocking: worker thread."""
    labels = bare(spec) if isinstance(spec, dict) else []
    if not labels:
        return None, 0, "Only a diagram or a timeline can carry pictures."
    found, error = (find or lookup)(labels, lang)
    key, added, cards = "nodes" if spec["kind"] == "graph" else "events", 0, []
    for card in spec[key]:
        hit = found.get(" ".join(str(card.get("label", "")).split())[:80]) if not card.get("image") else None
        info = (store or put)(hit["bytes"]) if hit else None
        if info:
            card = dict(card, image={"ref": info["ref"], "credit": _clean(hit["credit"], 96)})
            added += 1
        cards.append(card)
    return (dict(spec, version=2, **{key: cards}), added, "") if added else (None, 0, error or "No pictures were found.")


# -- generated ---------------------------------------------------------------------------------------
# distilled few-step models (SD-Turbo, SDXL-Lightning, LCM, Hyper-SD, FLUX schnell): sd-cli's defaults (20 steps,
# guidance 7) are for full models and overcook these; their cards ask 1-4 steps without guidance (1.0)
FEW_STEP_MARKS = ("turbo", "lightning", "lcm", "hyper", "schnell")


def sampling_for(model: str) -> tuple[int, float]:
    """(steps, guidance scale) for a model file, from its name."""
    name = Path(str(model or "")).name.lower()
    return (4, 1.0) if any(mark in name for mark in FEW_STEP_MARKS) else (20, 7.0)


def generate(cfg, prompt: str, steps: Optional[int] = None, size: int = 512,
             run=subprocess.run) -> tuple[Optional[bytes], str]:
    """Run stable-diffusion.cpp: (PNG bytes, "") or (None, reason). Blocking: call from a worker thread."""
    if not generator_ready(cfg):
        return None, "Image generation is not set up (Settings \u2192 Voice & appearance \u2192 Visual answers)."
    prompt = " ".join(str(prompt or "").split())[:600]
    if not prompt:
        return None, "Nothing to draw."
    exe, model = str(cfg.get("visual.image_runtime")), str(cfg.get("visual.image_model"))
    with tempfile.TemporaryDirectory(prefix="arnold-sd-") as tmp:
        out = Path(tmp) / "out.png"
        default_steps, guidance = sampling_for(model)
        args = [exe, "-m", model, "-p", prompt, "-o", str(out), "--steps", str(int(steps or default_steps)),
                "--cfg-scale", str(guidance), "-W", str(int(size)), "-H", str(int(size))]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            done = run(args, capture_output=True, timeout=GENERATE_TIMEOUT_S, creationflags=flags, cwd=tmp)
        except subprocess.TimeoutExpired:
            return None, "The image generator took too long and was stopped."
        except OSError as exc:
            return None, f"The image generator could not start: {exc}"
        if not out.is_file():
            tail = (done.stderr or b"")[-300:].decode("utf-8", errors="replace").strip()
            return None, "The image generator wrote no image" + (f": {tail}" if tail else ".")
        return out.read_bytes(), ""
