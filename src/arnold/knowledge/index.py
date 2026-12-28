"""Search, links and backlinks of the vault. Derived from the files, kept in ``index.db`` in Arnold's data folder.

``sync`` compares the folder with what is known (time and size first, contents only where those differ) and reads just the notes
that changed; it reports what was added, changed, removed and renamed (a file that is gone and one that is new with the same
contents). ``touch`` does the same for one note Arnold wrote itself, at once, so the watcher finds nothing left to say about it.
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

from . import note as N
from .files import Files, VaultError, digest

log = logging.getLogger(__name__)
VERSION = "2"                                           # another reading of the notes: the index is built again
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, mtime INTEGER NOT NULL, size INTEGER NOT NULL, digest TEXT NOT NULL, text TEXT NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS sections USING fts5(path UNINDEXED, n UNINDEXED, title, heading, tags, props, text, tokenize="porter unicode61 remove_diacritics 2");
"""
WEIGHTS = "0, 0, 8.0, 5.0, 5.0, 1.5, 1.0"


@dataclass
class Changes:
    added: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    renamed: list[tuple[str, str]] = field(default_factory=list)
    folders: bool = False                               # a folder came or went

    def __bool__(self) -> bool:
        return bool(self.added or self.changed or self.removed or self.renamed or self.folders)


@dataclass(frozen=True)
class Hit:
    path: str
    title: str
    heading: str
    excerpt: str
    score: float
    n: int = 0                                          # which section of the note


@dataclass(frozen=True)
class Query:
    words: tuple[str, ...] = ()
    phrases: tuple[str, ...] = ()
    without: tuple[str, ...] = ()
    where: tuple[tuple[str, str], ...] = ()             # ("tag", "career"), ("folder", ...), ("title", ...), any property

    def __bool__(self) -> bool:
        return bool(self.words or self.phrases or self.where or self.without)


def query(text: str) -> Query:
    """``motion "after effects" tag:career folder:Projects confidence:mixed -draft``"""
    words, phrases, without, where = [], [], [], []
    for m in re.finditer(r'(-?)(?:([\w-]+):)?(?:"([^"]*)"|(\S+))', text or ""):
        minus, key, phrase, word = m.groups()
        value = (phrase if phrase is not None else word).strip().lower()
        if not value:
            continue
        if key:
            where.append((key.lower(), value.lstrip("#")))
        elif minus:
            without.append(value)
        elif phrase is not None:
            phrases.append(value)
        elif value.startswith("#") and len(value) > 1:
            where.append(("tag", value[1:]))
        else:
            words += re.findall(r"\w+", value)
    return Query(tuple(words), tuple(phrases), tuple(without), tuple(where))


class Index:
    def __init__(self, files: Files, path: Optional[Path] = None) -> None:
        self.files, self.path = files, Path(path) if path else None
        self.lock, self._syncing = threading.RLock(), threading.Lock()
        self.notes: dict[str, N.Note] = {}
        self.stamps: dict[str, tuple[int, int, str]] = {}             # path -> (time, size, digest)
        self.folders: set[str] = set()
        self._names: Optional[dict[str, list[str]]] = None
        self._back: Optional[dict[str, list[tuple[str, N.Link]]]] = None
        self._out: dict[str, tuple[list[str], list[str]]] = {}
        self.loaded = False
        self._db = self._open()

    # -- the database -------------------------------------------------------------------------------------------
    def _open(self) -> sqlite3.Connection:
        for attempt in range(2):
            try:
                if self.path is None:
                    break
                self.path.parent.mkdir(parents=True, exist_ok=True)
                return self._ready(sqlite3.connect(str(self.path), timeout=1.0, check_same_thread=False))
            except (sqlite3.Error, OSError) as exc:
                log.warning("the knowledge index is built again: %s", exc)
                try:
                    self.path.unlink(missing_ok=True)
                except OSError:
                    break
        return self._ready(sqlite3.connect(":memory:", check_same_thread=False))

    def _ready(self, db: sqlite3.Connection) -> sqlite3.Connection:
        try:
            db.executescript(SCHEMA)
            root = f"{VERSION}|{self.files.root}"
            row = db.execute("SELECT value FROM meta WHERE key='root'").fetchone()
            if row is None or row[0] != root:                       # another vault, or read by older rules
                with db:
                    db.execute("DELETE FROM files")
                    db.execute("DELETE FROM sections")
                    db.execute("INSERT OR REPLACE INTO meta VALUES('root', ?)", (root,))
            return db
        except sqlite3.Error:
            db.close()
            raise

    def load(self) -> None:
        """What was known when Arnold closed. Called by the first ``sync``, off the window's thread: many notes take a moment."""
        with self.lock:
            if self.loaded:
                return
            rows = self._db.execute("SELECT path, mtime, size, digest, text FROM files").fetchall()
        notes = {path: N.parse(path, text) for path, _m, _s, _d, text in rows}
        with self.lock:
            self.stamps = {path: (mtime, size, dig) for path, mtime, size, dig, _t in rows} | self.stamps
            self.notes = notes | self.notes                            # (what was touched meanwhile is newer)
            for path in self.notes:
                parts = path.split("/")[:-1]
                self.folders |= {"/".join(parts[:i + 1]) for i in range(len(parts))}
            self._names = self._back = None
            self._out.clear()
            self.loaded = True

    def text(self, rel: str) -> str:
        with self.lock:
            row = self._db.execute("SELECT text FROM files WHERE path=?", (rel,)).fetchone()
        return row[0] if row else ""

    def close(self) -> None:
        with self._syncing, self.lock:
            self._db.close()

    # -- keeping up with the folder -------------------------------------------------------------------------------
    def sync(self) -> Changes:
        with self._syncing:
            self.load()
            with self.lock:
                known = dict(self.stamps)                             # before the look: what Arnold makes during it is not "gone"
            seen, folders = {}, set()
            for rel, st in self.files.walk():
                if st is None:
                    folders.add(rel)
                else:
                    seen[rel] = (st.st_mtime_ns, st.st_size)
            out = Changes(folders=folders != self.folders)
            fresh = []
            for rel, stamp in seen.items():
                old = known.get(rel)
                if old is not None and old[:2] == stamp:
                    continue
                try:
                    text = self.files.read(rel)
                except VaultError as exc:                            # held or gone: the next look finds it
                    log.info("a note could not be read yet: %s", exc)
                    continue
                if old is None or old[2] != text.digest:
                    fresh.append((rel, stamp, text, old is None))
                else:
                    with self.lock:
                        if rel in self.stamps:
                            self._stamp(rel, stamp, text.digest)
            with self.lock:
                gone = {rel for rel in known if rel not in seen and rel in self.stamps}
                by_digest: dict[str, list[str]] = {}
                for rel in sorted(gone):
                    by_digest.setdefault(self.stamps[rel][2], []).append(rel)
                for rel, stamp, text, new in fresh:
                    now = self.stamps.get(rel)
                    if now is not None and now[2] == text.digest:      # Arnold wrote it meanwhile and knows it
                        continue
                    twin = by_digest.get(text.digest) if new else None
                    if twin:
                        out.renamed.append((twin.pop(0), rel))
                    else:
                        (out.added if new else out.changed).append(rel)
                    self._put(rel, stamp, text.digest, text.text)
                for rel in gone:
                    self._drop(rel)
                out.removed = sorted(gone - {a for a, _b in out.renamed})
                self.folders = folders
                self._db.commit()
            return out

    def touch(self, rel: str) -> None:
        """Read one note again now (Arnold just wrote, moved or deleted it)."""
        try:
            st = self.files.note_path(rel).stat()
            text = self.files.read(rel)
        except (VaultError, OSError):
            with self.lock:
                self._drop(rel)
                self._db.commit()
            return
        with self.lock:
            self._put(rel, (st.st_mtime_ns, st.st_size), text.digest, text.text)
            self._db.commit()

    def _stamp(self, rel: str, stamp: tuple[int, int], dig: str) -> None:
        self.stamps[rel] = (*stamp, dig)
        self._db.execute("UPDATE files SET mtime=?, size=?, digest=? WHERE path=?", (*stamp, dig, rel))

    def _put(self, rel: str, stamp: tuple[int, int], dig: str, text: str) -> None:
        note = N.parse(rel, text)
        self.notes[rel], self.stamps[rel] = note, (*stamp, dig)
        self._names = self._back = None
        self._out.clear()
        self._db.execute("INSERT OR REPLACE INTO files VALUES(?,?,?,?,?)", (rel, *stamp, dig, text))
        self._db.execute("DELETE FROM sections WHERE path=?", (rel,))
        props = " ".join(f"{k} {json.dumps(v, ensure_ascii=False, default=str)}" for k, v in note.front.items() if k != "tags")
        self._db.executemany("INSERT INTO sections VALUES(?,?,?,?,?,?,?)",
                             [(rel, n, f"{note.name} {' '.join(note.aliases)}", s.heading, " ".join(note.tags), props if n == 0 else "", s.text)
                              for n, s in enumerate(note.sections or (N.Section("", 0, 0, ""),))])

    def _drop(self, rel: str) -> None:
        self.notes.pop(rel, None)
        self.stamps.pop(rel, None)
        self._names = self._back = None
        self._out.clear()
        self._db.execute("DELETE FROM files WHERE path=?", (rel,))
        self._db.execute("DELETE FROM sections WHERE path=?", (rel,))

    # -- links --------------------------------------------------------------------------------------------------
    def resolve(self, target: str, source: str = "") -> str:
        """The note a link means, as Obsidian finds it: by its path, its name or an alias; "" when there is none."""
        with self.lock:
            if self._names is None:
                names: dict[str, list[str]] = {}
                for path, note in sorted(self.notes.items(), key=lambda x: (x[0].count("/"), len(x[0]), x[0])):
                    for key in dict.fromkeys((path.removesuffix(".md").lower(), note.name.lower(), *(a.lower() for a in note.aliases))):
                        names.setdefault(key, []).append(path)
                self._names = names
            key = target.strip().replace("\\", "/").removesuffix(".md").lower()
            if not key:
                return source
            folder = source.rsplit("/", 1)[0] if "/" in source else ""
            while key.startswith("../"):
                key, folder = key[3:], folder.rsplit("/", 1)[0] if "/" in folder else ""
            near = f"{folder}/{key.removeprefix('./')}".lower().lstrip("/")
            found = self._names.get(near) or self._names.get(key.removeprefix("./").lstrip("/"), [])
            return next((p for p in found if p.rpartition("/")[0] == folder), found[0]) if found else ""

    def _links_back(self) -> dict[str, list[tuple[str, N.Link]]]:
        if self._back is None:
            back: dict[str, list[tuple[str, N.Link]]] = {}
            for path, note in self.notes.items():
                for link in note.links:
                    to = self.resolve(link.target, path)
                    if to and to != path:
                        back.setdefault(to, []).append((path, link))
            self._back = back
        return self._back

    def backlinks(self, rel: str) -> list[str]:
        with self.lock:
            return list(dict.fromkeys(p for p, _l in self._links_back().get(rel, ())))

    def links_to(self, rel: str) -> list[tuple[str, N.Link]]:
        with self.lock:
            return list(self._links_back().get(rel, ()))

    def outgoing(self, rel: str) -> tuple[list[str], list[str]]:
        """(the notes it links to, the names it links to that no note has)."""
        with self.lock:
            if rel in self._out:
                return self._out[rel]
            note = self.notes.get(rel)
            there, missing = {}, {}
            for link in note.links if note else ():
                to = self.resolve(link.target, rel)
                if to and to != rel:
                    there[to] = None
                elif not to and "." not in link.target.rsplit("/", 1)[-1][-5:]:             # (not a picture or a document)
                    missing[link.target] = None
            self._out[rel] = list(there), list(missing)
            return self._out[rel]

    def related(self, rel: str, most: int = 6) -> list[str]:
        """Notes that share tags or neighbours with this one and are not linked with it."""
        with self.lock:
            note = self.notes.get(rel)
            if note is None:
                return []
            out = set(self.outgoing(rel)[0]) | set(self.backlinks(rel))
            tags, score = set(note.tags), Counter()
            hubs = {p for p in self.notes if len(self.outgoing(p)[0]) > max(8, len(self.notes) // 2)}
            for p, other in self.notes.items():
                if p == rel or p in out:
                    continue
                around = (set(self.outgoing(p)[0]) | set(self.backlinks(p))) - hubs
                score[p] = 2 * len(tags & set(other.tags)) + len(around & (out - hubs))
            return [p for p, s in score.most_common(most) if s > 0]

    def tags(self) -> Counter:
        with self.lock:
            return Counter(t for n in self.notes.values() for t in n.tags)

    # -- search --------------------------------------------------------------------------------------------------
    def _allowed(self, note: N.Note, q: Query) -> bool:
        for key, value in q.where:
            if key == "tag":
                ok = any(t == value or t.startswith(value + "/") for t in note.tags)
            elif key in ("folder", "path"):
                ok = value in (note.folder if key == "folder" else note.path).lower()
            elif key == "title":
                ok = value in f"{note.name} {note.title}".lower()
            elif key == "is":
                ok = {"stale": note.stale(), "open": bool(note.todos), "alone": not self.outgoing(note.path)[0] and not self.backlinks(note.path)}.get(value, False)
            else:
                ok = value in json.dumps(note.front.get(key, ""), ensure_ascii=False, default=str).lower()
            if not ok:
                return False
        return True

    def search(self, text: str, limit: int = 40, whole_notes: bool = True, any_word: bool = False) -> list[Hit]:
        """Best first. ``whole_notes``: one hit per note (its best place), else one per section."""
        q = query(text)
        if not q:
            return []
        terms = [f'"{w}"' + ("*" if len(w) > 2 else "") for w in q.words] + [f'"{p}"' for p in (re.sub(r'["\W]+', " ", p).strip() for p in q.phrases) if p]
        with self.lock:
            if terms:
                rows = self._match(terms, " OR " if any_word else " AND ", 400)
                if not any_word and len(terms) > 1:                   # the words may stand in different sections of a note
                    per = [{r[0] for r in self._match([t], "", 2000)} for t in terms]
                    both = set.intersection(*per)
                    have = {r[0] for r in rows}
                    rows += [r for r in self._match(terms, " OR ", 800) if r[0] in both and r[0] not in have]
            else:
                rows = [(p, 0, n.sections[0].heading if n.sections else "", (n.sections[0].text if n.sections else "")[:160], 0.0) for p, n in sorted(self.notes.items())]
            out, seen = [], set()
            for path, n, heading, excerpt, score in rows:
                note = self.notes.get(path)
                if note is None or whole_notes and path in seen or not self._allowed(note, q):
                    continue
                if q.phrases or q.without:
                    words = " ".join([note.name, *(f"{s.heading} {s.text}" for s in note.sections)]).lower()
                    if any(p not in words for p in q.phrases) or any(w in words for w in q.without):
                        continue
                seen.add(path)
                out.append(Hit(path, note.name, heading, " ".join(excerpt.split()), score, int(n)))
                if len(out) >= limit:
                    break
            return out

    def stems(self, stems: Iterable[str]) -> dict[str, set[tuple[str, int]]]:
        """Where each word stem stands: (note, number of its section)."""
        out: dict[str, set[tuple[str, int]]] = {}
        with self.lock:
            for s in stems:
                word = re.sub(r"\W+", "", s)
                try:
                    rows = self._db.execute("SELECT path, n FROM sections WHERE sections MATCH ? LIMIT 3000", (f'"{word}"*',)).fetchall() if len(word) > 2 else []
                except sqlite3.Error:
                    rows = []
                found = {(p, int(n)) for p, n in rows if p in self.notes}
                if found:
                    out[s] = found
        return out

    def _match(self, terms: Iterable[str], join: str, limit: int) -> list[tuple]:
        try:
            return self._db.execute(f"SELECT path, n, heading, snippet(sections, 6, '\x02', '\x03', '…', 18), -bm25(sections, {WEIGHTS}) AS score "
                                    "FROM sections WHERE sections MATCH ? ORDER BY score DESC LIMIT ?", (join.join(terms), limit)).fetchall()
        except sqlite3.Error as exc:
            log.warning("the knowledge index could not be searched: %s", exc)
            return []


__all__ = ["Changes", "Hit", "Index", "Query", "digest", "query"]
