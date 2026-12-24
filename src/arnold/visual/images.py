"""Pictures in the visual engine: photos from Wikimedia Commons and images Arnold generates.

* **From the web** (web search on, ``visual.web_images``): "show me a picture of the Eiffel Tower",
  "what does a pangolin look like?" looks the subject up with Wikipedia's public API (``pageimages``)
  and fetches the page's lead image as a thumbnail from Wikimedia's own image hosts only.
* **Generated** (``visual.image_runtime`` + ``visual.image_model``): "generate an image of a red
  fox in the snow" runs stable-diffusion.cpp's ``sd`` executable the user chose, on this computer,
  with the prompt as one argument (never a shell), and shows the PNG it writes.

Every image is decoded and re-encoded by Qt before anything shows it (a malformed file never
reaches the page, metadata is dropped, at most 1600 px on a side), stored once by its SHA-256 under
``<data dir>/visual-images`` and referenced by that digest from an ``image`` visual spec: the spec
stays small, data-only and URL-free, and the page receives the pixels as a ``data:`` URI through
the host bridge (its Content-Security-Policy allows ``img-src data:`` and nothing on the network).
"""
from __future__ import annotations

import base64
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
THUMB = 960
IMAGE_HOSTS = ("upload.wikimedia.org", "thumb.wikimedia.org")  # Wikipedia moved thumbnails to thumb.
GENERATE_TIMEOUT_S = 900
_REF = re.compile(r"^[0-9a-f]{16}$")

# "show me a picture of …", "what does … look like?", "mostre uma foto de …"
_PICTURE = re.compile(
    r"\b(?:show|find|get|give|display|see)\b[^.?!]{0,20}\b(?:a |an |some |the )?(?:picture|photo|photograph|image|"
    r"pic|illustration)s?\s+(?:of|from|showing)\s+(.{2,120}?)\s*[.?!]*$|"
    r"\bwhat (?:does|do|did) (.{2,80}?) look like\b|"
    r"\b(?:mostre|mostra|me mostre|veja|busque)\b[^.?!]{0,20}\b(?:uma |a |umas )?(?:foto|imagem|figura)s?\s+"
    r"(?:de|do|da|dos|das)\s+(.{2,120}?)\s*[.?!]*$|\bcomo [eé] (?:o |a |um |uma )?(.{2,80}?)\s*\?",
    re.I)
# "generate an image of …", "draw me a picture of …", "gere uma imagem de …"
_GENERATE = re.compile(
    r"\b(?:generate|create|make|render|paint|draw|imagine)\b[^.?!]{0,12}\b(?:me )?(?:an? |the )?(?:new )?"
    r"(?:ai )?(?:image|picture|illustration|artwork|painting|photo)s?\s+(?:of|showing|with)\s+(.{2,300}?)\s*[.!]*$|"
    r"\b(?:gere|gerar|crie|criar|fa[cç]a|desenhe|pinte)\b[^.?!]{0,12}\b(?:uma |um )?(?:imagem|figura|ilustra[cç][aã]o|"
    r"pintura|foto)\s+(?:de|do|da|com)\s+(.{2,300}?)\s*[.!]*$", re.I)


def wants_picture(text: str) -> Optional[str]:
    m = _PICTURE.search((text or "").strip())
    if not m:
        return None
    subject = next((g for g in m.groups() if g), "").strip(" \"'“”")
    return subject or None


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
        while run and run[0] in _LEADING:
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


def put(raw: bytes) -> Optional[dict]:
    """Store an image (normalised); {"ref", "mime", "width", "height"} or None."""
    done = normalize(raw)
    if done is None:
        return None
    data, mime, w, h = done
    ref = hashlib.sha256(data).hexdigest()[:16]
    ext = ".png" if mime == "image/png" else ".jpg"
    path = store_dir() / f"{ref}{ext}"
    if not path.is_file():
        tmp = path.with_suffix(ext + ".partial")
        tmp.write_bytes(data)
        os.replace(tmp, path)
    return {"ref": ref, "mime": mime, "width": w, "height": h}


def data_uri(ref: str) -> Optional[str]:
    if not _REF.match(ref or ""):
        return None
    for ext, mime in ((".jpg", "image/jpeg"), (".png", "image/png")):
        path = store_dir() / f"{ref}{ext}"
        if path.is_file():
            return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")
    return None


def payload_for(spec: dict) -> dict:
    """{ref: data URI} for every picture an ``image`` spec names (missing ones are left out)."""
    if not isinstance(spec, dict) or spec.get("kind") != "image":
        return {}
    out = {}
    for item in spec.get("images", []):
        uri = data_uri(item.get("ref", ""))
        if uri:
            out[item["ref"]] = uri
    return out


def image_spec(title: str, summary: str, images: list[dict], source: str) -> dict:
    def clean(text: str, n: int) -> str:
        text = re.sub(r"[<>\x00-\x1f\x7f]", "", " ".join(str(text or "").split()))
        text = re.sub(r"\b[a-z][a-z0-9+.-]{1,15}://\S*", "", text, flags=re.I)
        return text[:n].strip() or "Image"
    return {"version": 2, "kind": "image", "title": clean(title, 72), "summary": clean(summary, 210),
            "source": clean(source, 96),
            "images": [{"ref": i["ref"], "caption": clean(i.get("caption", ""), 120),
                        "credit": clean(i.get("credit", ""), 96)} for i in images[:4]]}


# -- from the web -------------------------------------------------------------------------------------
Opener = websearch.Opener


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
            status, ctype, raw = open_url(urllib.request.Request(thumb, headers=headers), websearch.TIMEOUT_S)
        except Exception:  # noqa: BLE001
            continue
        if status != 200 or not str(ctype).lower().startswith("image/") or len(raw) > MAX_FETCH:
            continue
        title = str(page.get("title", ""))
        desc, _n = websearch.sanitize(str(page.get("description", "") or ""))
        out.append({"bytes": raw, "caption": f"{title}: {desc}" if desc else title,
                    "credit": f"Wikimedia Commons, from the Wikipedia article \u201c{title}\u201d"})
        if len(out) >= limit:
            break
    return out, "" if out else f"Wikipedia has no picture for \u201c{subject}\u201d."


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
