"""Pictures in the notes: files of the vault, named in the note that shows them (``![[Eiffel Tower.jpg]]``), with where they are from
in a line under them. So every other Markdown program shows them too, and a picture never loses its source.

A picture is made anew before it is kept (``visual.images.redraw``): only its pixels arrive in the vault, not the place where a photo
was taken, nor anything a broken file could bring along. One that is there already is used again. Nothing is loaded from the web here,
and an address in a note is never followed.
"""
from __future__ import annotations

import datetime as _dt
import json
import re
from dataclasses import dataclass
from typing import Optional

from ..core import learn

from .files import PICTURES, Files, VaultError

FOLDER = "Pictures"
_HOMES = ("pictures", "images", "attachments", "assets", "media", "imagens", "anexos")
_ENDS = re.compile(r"\.(?:" + "|".join(p[1:] for p in PICTURES) + r")$", re.I)
_LINE = re.compile(r"^\s*(?:!\[\[([^\[\]\n|#]+)(?:\|([^\[\]\n]*))?\]\]|!\[([^\]\n]*)\]\(<?([^)\n>]+?)>?\))\s*$")
_CAPTION = re.compile(r"^\s*([*_])(?!\1)(.+?)\1\s*$")
_ASKED = learn._stems("picture photo photograph image illustration pic diagram drawing screenshot show find see give foto imagem figura desenho mostre mostra veja "
                      "note vault knowledge my nota minha")


@dataclass(frozen=True)
class Picture:
    path: str                                   # in the vault
    caption: str
    note: str                                   # the note that shows it


def is_picture(target: str) -> bool:
    return bool(_ENDS.search(target.strip()))


def tidy(name: str, most: int = 60) -> str:
    """Words that can be a file's name."""
    name = _ENDS.sub("", re.sub(r'[<>:"/|?*\\\x00-\x1f\[\]#^]', " ", str(name or "")))
    name = " ".join(name.split()).strip(" .")
    return (name if len(name) <= most else name[:most].rsplit(" ", 1)[0]).strip(" .") or f"Picture {_dt.datetime.now():%Y-%m-%d %H%M}"


def home(files: Files, note: str = "") -> str:
    """The folder pictures go to: the one Obsidian is told to use, else one that is there already, else ``Pictures``."""
    beside = note.rpartition("/")[0]
    try:
        told = str(json.loads((files.root / ".obsidian" / "app.json").read_text(encoding="utf-8")).get("attachmentFolderPath") or "")
        if told in ("/", "./"):
            return "" if told == "/" else beside
        if told:
            folder = f"{beside}/{told[2:]}".strip("/") if told.startswith("./") else told.strip("/")
            files.full(folder)
            return folder
    except (OSError, ValueError, AttributeError, VaultError):
        pass
    try:
        there = {p.name.lower(): p.name for p in files.root.iterdir() if p.is_dir()}
    except OSError:
        there = {}
    return next((there[x] for x in _HOMES if x in there), FOLDER)


def keep(files: Files, data: bytes, mime: str, name: str, note: str = "") -> str:
    """The picture in the vault. Returns its path. The same picture under the same name is not kept twice."""
    folder, end = home(files, note), ".png" if mime == "image/png" else ".jpg"
    base = tidy(name)
    for n in range(1, 1000):
        rel = f"{folder}/{base}{f' {n}' if n > 1 else ''}{end}".lstrip("/")
        if files.add_picture(rel, data):
            return rel
    raise VaultError("There are too many pictures with this name.")


def words(rel: str, caption: str = "", credit: str = "", width: int = 0) -> str:
    """What stands in the note for it."""
    said = " ".join(" ".join(x.split()).rstrip(".") + "." for x in (caption, credit) if x and x.strip()).replace("*", "")
    return f"![[{rel.rsplit('/', 1)[-1]}{f'|{width}' if width else ''}]]" + (f"\n*{said}*" if said else "")


def append(text: str, picture: str) -> str:
    """``text`` with a picture at its end."""
    return text.rstrip("\n") + ("\n\n" if text.strip() else "") + picture + "\n"


def of_line(line: str) -> Optional[tuple[str, str, int]]:
    """(target, words, width) when a line is a picture of the vault and nothing else."""
    m = _LINE.match(line)
    if not m:
        return None
    target, said = (m.group(1), m.group(2)) if m.group(1) else (m.group(4).replace("%20", " "), m.group(3))
    target, said = target.strip(), (said or "").strip()
    if not is_picture(target) or re.match(r"[a-z][a-z0-9+.-]*:|//", target, re.I):
        return None
    size = re.fullmatch(r"(\d{2,4})(?:x\d{1,4})?", said.rpartition("|")[2])
    return target, "" if size else said, min(2000, int(size.group(1))) if size else 0


def where(files: Files, target: str, note: str = "") -> str:
    """The path of a picture a note names: beside the note, from the vault's top, or by its name anywhere, as Obsidian finds it."""
    target = target.replace("\\", "/")
    for rel in (f"{note.rpartition('/')[0]}/{target}".lstrip("/"), target.lstrip("/"), f"{home(files, note)}/{target}".lstrip("/")):
        parts: list[str] = []
        for part in rel.split("/"):                                       # "../Pictures/x.png", as other programs write it
            if part == "..":
                if not parts:
                    break
                parts.pop()
            elif part not in ("", "."):
                parts.append(part)
        else:
            if files.picture("/".join(parts)) is not None:
                return "/".join(parts)
    name = target.rsplit("/", 1)[-1]
    if not name or re.search(r"[*?\[\]]", name):
        return ""
    for p in files.root.rglob(name):
        rel = p.relative_to(files.root).as_posix()
        if files.picture(rel) is not None:
            return rel
    return ""


def in_text(text: str) -> list[tuple[str, str]]:
    """(target, caption) of the pictures of a note, in order."""
    out, lines = [], text.split("\n")
    for n, line in enumerate(lines):
        got = of_line(line)
        if got:
            under = _CAPTION.match(lines[n + 1]) if n + 1 < len(lines) else None
            out.append((got[0], under.group(2).strip() if under else got[1]))
    return out


def find(index, subject: str, most: int = 4) -> list[Picture]:
    """The pictures of the vault that are of ``subject``: every word of it must stand in the picture's name or caption, or in the
    name of its note. The nearest first."""
    asked = learn._stems(subject) - _ASKED
    if index is None or not asked:
        return []
    out: list[tuple[float, Picture]] = []
    with index.lock:
        notes = list(index.notes.items())
    for path, note in notes:
        if not any(k.embed and is_picture(k.target) for k in note.links):
            continue
        by_note = learn._stems(note.name)
        for target, caption in in_text(index.text(path)):
            own = learn._stems(f"{_ENDS.sub('', target.rsplit('/', 1)[-1])} {caption}")
            if not asked <= own | by_note:
                continue
            rel = where(index.files, target, path)
            if rel and all(p.path != rel for _s, p in out):
                out.append((len(asked & own) + 1.0 / (1 + len(own)), Picture(rel, caption or _ENDS.sub("", rel.rsplit("/", 1)[-1]), path)))
    return [p for _s, p in sorted(out, key=lambda x: -x[0])[:most]]


__all__ = ["FOLDER", "Picture", "append", "find", "home", "in_text", "is_picture", "keep", "of_line", "tidy", "where", "words"]
