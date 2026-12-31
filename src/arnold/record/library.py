"""The database of the record: ``record.db`` in the data folder, SQLite with full-text search.

It holds a copy of the entries (``entries.py``) and nothing about the user, except which of its own questions Arnold has
already asked. It is built again whenever the entries change, in one transaction; when the file cannot be used (a full
disk, another Arnold holding it) the same database is kept in memory, so the record is never missing.
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
import time
from pathlib import Path
from typing import Iterable, Optional

from . import entries
from .model import Entry

log = logging.getLogger(__name__)
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS asked(id TEXT PRIMARY KEY, at REAL NOT NULL, times INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS entries(id TEXT PRIMARY KEY, seq INTEGER NOT NULL, kind TEXT NOT NULL, title TEXT NOT NULL, date TEXT, until TEXT, version TEXT, plain TEXT NOT NULL,
  deep TEXT, before TEXT, why TEXT, cost TEXT, ask TEXT, words TEXT, files TEXT, see TEXT, visuals INTEGER NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS entries_fts USING fts5(id UNINDEXED, title, words, plain, deep, reasons, tokenize="porter unicode61 remove_diacritics 2");
"""
WEIGHTS = "0, 9.0, 7.0, 3.0, 1.2, 1.5"                    # id, title, words, plain, deep, reasons
# words that say nothing about the subject of a question about Arnold
STOP = frozenset("""a an the and or but if so of in on at to for from with without by as is are was were be been being am do does did done have has had having can could should would will shall may might must not no
i me my mine we us our you your yours yourself he she it its they them their this that these those there here what which who whom whose when where why how than then too very just about into over under again more most some any
all each other such only own same both few now also please tell show explain describe give let make made get got want need know say said talk think thing things way work works working arnold really ever still much many
draw diagram visual picture chart stage screen detail details depth simple simply technical technically words version versions question answer
o os um uma uns umas e ou mas se de do da dos das em no na nos nas por para com sem como que qual quais quem quando onde é são foi era ser estar está você vocês seu sua seus suas me meu minha eu ele ela isso isto esse essa este
esta mais muito já não sim fale conte mostre explique desenhe diga sobre arnold faz fez feito funciona funcionam""".split())


def terms(text: str) -> list[str]:
    """The words of a question that name its subject."""
    out = []
    for w in re.findall(r"[^\W_]+(?:\.\d+)?", (text or "").lower()):
        if (len(w) > 2 or w.isdigit()) and w not in STOP and w not in out:
            out.append(w)
    return out[:16]


class Library:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path is not None else None
        self._db: Optional[sqlite3.Connection] = None
        self.in_memory = False

    # -- opening and building ---------------------------------------------------------------------------------------
    def _open(self) -> sqlite3.Connection:
        if self._db is not None:
            return self._db
        try:
            if self.path is None:
                raise OSError("no file wanted")
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._db = self._ready(sqlite3.connect(str(self.path), timeout=1.0))
        except (sqlite3.Error, OSError) as exc:
            if self.path is not None:
                log.warning("the development record is kept in memory: %s", exc)
            self.in_memory = True
            self._db = self._ready(sqlite3.connect(":memory:"))
        return self._db

    def _ready(self, db: sqlite3.Connection) -> sqlite3.Connection:
        try:
            db.row_factory = sqlite3.Row
            db.executescript(SCHEMA)
            row = db.execute("SELECT value FROM meta WHERE key='fingerprint'").fetchone()
            if row is None or row["value"] != entries.fingerprint():
                self._build(db)
            return db
        except sqlite3.Error:
            db.close()
            raise

    @staticmethod
    def _build(db: sqlite3.Connection) -> None:
        with db:
            db.execute("DELETE FROM entries")
            db.execute("DELETE FROM entries_fts")
            for seq, e in enumerate(entries.every()):
                db.execute("INSERT INTO entries VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           (e.id, seq, e.kind, e.title, e.date, e.until, e.version, e.plain, e.deep, e.before, e.why, e.cost, e.ask, e.words, json.dumps(e.files), json.dumps(e.see), len(e.draw)))
                db.execute("INSERT INTO entries_fts VALUES(?,?,?,?,?,?)", (e.id, e.title, e.words, e.plain, e.deep, " ".join((e.before, e.why, e.cost, e.ask))))
            db.execute("INSERT OR REPLACE INTO meta VALUES('fingerprint', ?)", (entries.fingerprint(),))

    def close(self) -> None:
        if self._db is not None:
            self._db.close()
            self._db = None

    # -- reading ----------------------------------------------------------------------------------------------------
    def search(self, text: str, kinds: Iterable[str] = (), limit: int = 8) -> list[tuple[Entry, float]]:
        """The entries that fit the words, best first, with how well they fit (larger is better)."""
        found = terms(text)
        if not found:
            return []
        match = " OR ".join(f'"{w}"' + ("*" if len(w) > 3 and not w[0].isdigit() else "") for w in found)
        wanted = tuple(kinds)
        where = f" AND e.kind IN ({','.join('?' * len(wanted))})" if wanted else ""
        known, asked = entries.by_id(), text.strip().casefold()
        named = next((e.id for e in known.values() if e.title.casefold() == asked), "")     # an entry called exactly that comes first, whatever else fits
        try:
            rows = self._open().execute(
                f"SELECT e.id AS id, -bm25(entries_fts, {WEIGHTS}) AS score FROM entries_fts JOIN entries e ON e.id = entries_fts.id "
                f"WHERE entries_fts MATCH ?{where} ORDER BY e.id = ? DESC, score DESC, e.seq LIMIT ?", (match, *wanted, named, int(limit))).fetchall()
        except sqlite3.Error as exc:
            log.warning("the development record could not be searched: %s", exc)
            return []
        return [(known[r["id"]], float(r["score"])) for r in rows if r["id"] in known]

    def shelf(self, kind: str) -> list[Entry]:
        return entries.of_kind(kind)

    def entry(self, ident: str) -> Optional[Entry]:
        return entries.by_id().get(ident)

    # -- Arnold's own questions ---------------------------------------------------------------------------------------
    def next_question(self, among: Iterable[Entry]) -> str:
        """One of the entries' open questions, the one asked least and longest ago; it counts as asked now."""
        found = [e for e in among if e.ask]
        if not found:
            return ""
        try:
            db = self._open()
            seen = {r["id"]: (r["times"], r["at"]) for r in db.execute("SELECT id, times, at FROM asked")}
            pick = min(found, key=lambda e: seen.get(e.id, (0, 0.0)))
            with db:
                db.execute("INSERT INTO asked VALUES(?,?,1) ON CONFLICT(id) DO UPDATE SET at=excluded.at, times=times+1", (pick.id, time.time()))
        except sqlite3.Error as exc:
            log.warning("could not note a question as asked: %s", exc)
            pick = found[0]
        return pick.ask
