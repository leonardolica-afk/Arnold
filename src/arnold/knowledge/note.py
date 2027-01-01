"""One Markdown note, read as data: front matter, headings, sections, links, tags, and how much its words can be trusted."""
from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass, field
from typing import Optional

import yaml

_FRONT = re.compile(r"\A---[ \t]*\r?\n(.*?)(?:\r?\n)?^(?:---|\.\.\.)[ \t]*(?:\r?\n|\Z)", re.S | re.M)
_FENCE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})")
_HEAD = re.compile(r"^[ ]{0,3}(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
_WIKI = re.compile(r"(!?)\[\[([^\[\]\n|#]*)(?:#([^\[\]\n|]*))?(?:\|([^\[\]\n]*))?\]\]")
_MDLINK = re.compile(r"(!?)\[([^\]\n]*)\]\(<?([^)\s>]+)>?(?:[ ]+\"[^\"\n]*\")?\)")
_TAG = re.compile(r"(?<![\w/#&])#([^\W\d_][\w/-]*)")
_CODE = re.compile(r"(`+)(?!`).+?(?<!`)\1(?!`)")
_TODO = re.compile(r"^\s*[-*+] \[ \]\s+(.+)$")

CONFIRMED, PREFERENCE, INFERRED, DATED, MIXED, UNKNOWN = "confirmed", "preference", "inferred", "dated", "mixed", "unknown"
SURE = {CONFIRMED: "Confirmed", PREFERENCE: "Recurring preference", INFERRED: "Inferred", DATED: "Dated, check first", MIXED: "Mixed", UNKNOWN: "Not labelled"}
KEEPS = {DATED: 60, MIXED: 180, INFERRED: 180}          # days until such a note should be looked at again; the others: a year


@dataclass(frozen=True)
class Link:
    target: str                     # as written: "Note", "folder/Note", "picture.png"
    heading: str = ""
    label: str = ""
    embed: bool = False
    start: int = 0                  # where it stands in the file's text
    end: int = 0
    wiki: bool = True


@dataclass(frozen=True)
class Section:
    heading: str                    # "" before the first heading
    level: int
    line: int                       # of its heading, counted from 0 in the whole file
    text: str


@dataclass(frozen=True)
class Note:
    path: str                       # inside the vault, with "/": "Projects/Arnold.md"
    title: str
    front: dict = field(default_factory=dict)
    tags: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    links: tuple[Link, ...] = ()
    sections: tuple[Section, ...] = ()
    todos: tuple[str, ...] = ()
    words: int = 0
    front_error: str = ""

    @property
    def name(self) -> str:
        return self.path.rsplit("/", 1)[-1].removesuffix(".md")

    @property
    def folder(self) -> str:
        return self.path.rsplit("/", 1)[0] if "/" in self.path else ""

    @property
    def confidence(self) -> str:
        return confidence(self.front.get("confidence"))

    @property
    def by_arnold(self) -> bool:
        """Did Arnold write it (``scribe``, or the note for what it found no better place for)?"""
        return str(self.front.get("author") or "").strip().lower() == "arnold" or str(self.front.get("type") or "") == "inbox"

    @property
    def kept(self) -> bool:
        """Is it one of Arnold's own, which follow its memory (``knowledge/own.py``)?"""
        return str(self.front.get("keeper") or "").strip().lower() == "arnold"

    @property
    def updated(self) -> str:
        return str(self.front.get("updated") or self.front.get("created") or "")[:10]

    def stale(self, today: Optional[_dt.date] = None) -> bool:
        """Should somebody look at it again before it is relied on?"""
        today = today or _dt.date.today()
        review, told = _day(self.front.get("review")), _day(self.updated)
        if review is not None:
            return today >= review
        return told is not None and (today - told).days > KEEPS.get(self.confidence, 365)


def _day(value) -> Optional[_dt.date]:
    try:
        return _dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def confidence(said) -> str:
    """The vault's own words for how sure a note is ("recurring-patterns-and-inference") as one of six."""
    s = str(said or "").lower()
    guess = "infer" in s or "synthes" in s or "hypothes" in s
    dated, often = "dated" in s or "snapshot" in s, "recurring" in s
    sure = "confirmed" in s or "user-defined" in s or "explicit" in s
    if "mixed" in s or guess and (often or sure or dated):
        return MIXED
    return INFERRED if guess else DATED if dated else CONFIRMED if sure else PREFERENCE if often else UNKNOWN


def split_front(text: str) -> tuple[dict, int, str]:
    """(front matter, where the words begin, what was wrong with it). Broken front matter is reported, never repaired."""
    m = _FRONT.match(text)
    if not m:
        return {}, 0, ""
    try:
        data = yaml.safe_load(m.group(1))
    except (yaml.YAMLError, ValueError, RecursionError) as exc:
        return {}, m.end(), str(exc).splitlines()[0][:120]
    if not isinstance(data, dict):
        return {}, m.end(), "" if data is None else "not a list of properties"
    return {str(k): v.isoformat() if isinstance(v, (_dt.date, _dt.datetime)) else v for k, v in data.items()}, m.end(), ""


def _strings(value) -> list[str]:
    items = re.split(r"[,\s]+", value) if isinstance(value, str) else value if isinstance(value, list) else []
    return [str(x).strip().lstrip("#") for x in items if x is not None and str(x).strip()]


def parse(path: str, text: str) -> Note:
    front, begin, error = split_front(text)
    tags, links, sections, todos = _strings(front.get("tags") or front.get("tag")), [], [], []
    title, heading, level, line_of, body, fence = "", "", 0, text.count("\n", 0, begin), [], ""
    at, first_line = begin, line_of
    for n, raw in enumerate(text[begin:].split("\n")):
        line, here = raw.rstrip("\r"), at
        at += len(raw) + 1
        mark = _FENCE.match(line)
        if mark and (not fence or line.strip().startswith(fence) and not line.strip().strip(fence[0])):
            fence = "" if fence else mark.group(1)
            body.append(line)
            continue
        if fence:
            body.append(line)
            continue
        bare = _CODE.sub(lambda m: " " * len(m.group(0)), line)
        for m in _WIKI.finditer(bare):
            if m.group(2).strip() or m.group(3):
                links.append(Link(m.group(2).strip(), (m.group(3) or "").strip(), (m.group(4) or "").strip(), bool(m.group(1)), here + m.start(), here + m.end()))
        for m in _MDLINK.finditer(bare):
            if not re.match(r"[a-z][a-z0-9+.-]*:|#", m.group(3), re.I):
                target, _, head = m.group(3).replace("%20", " ").partition("#")
                links.append(Link(target, head, m.group(2), bool(m.group(1)), here + m.start(), here + m.end(), False))
        head = _HEAD.match(line)
        if head:
            sections.append(Section(heading, level, line_of, "\n".join(body).strip()))
            heading, level, line_of, body = head.group(2).strip(), len(head.group(1)), first_line + n, []
            title = title or (heading if level == 1 else "")
            continue
        tags += _TAG.findall(_WIKI.sub(" ", _MDLINK.sub(" ", bare)))
        todo = _TODO.match(line)
        if todo:
            todos.append(todo.group(1).strip())
        body.append(line)
    sections.append(Section(heading, level, line_of, "\n".join(body).strip()))
    kept = tuple(s for s in sections if s.text or s.heading)
    return Note(path, str(front.get("title") or title or path.rsplit("/", 1)[-1].removesuffix(".md")), front, tuple(dict.fromkeys(t.lower() for t in tags)),
                tuple(_strings_whole(front.get("aliases") or front.get("alias"))), tuple(links), kept, tuple(todos), len(re.findall(r"\w+", text[begin:])), error)


def _strings_whole(value) -> list[str]:
    return [value.strip()] if isinstance(value, str) and value.strip() else [str(x).strip() for x in value if x] if isinstance(value, list) else []


def set_front(text: str, key: str, value: str) -> str:
    """``text`` with one simple property set; every other letter stays as it was. Without front matter it gets one."""
    m, nl = _FRONT.match(text), "\r\n" if "\r\n" in text else "\n"
    if not m:
        return f"---{nl}{key}: {value}{nl}---{nl}{nl}{text}"
    a, b = m.span(1)
    line = re.compile(rf"^{re.escape(key)}[ \t]*:[^\r\n]*", re.M)
    inside = m.group(1)
    inside = line.sub(lambda _m: f"{key}: {value}", inside, count=1) if line.search(inside) else inside + nl + f"{key}: {value}"
    return text[:a] + inside + text[b:]
