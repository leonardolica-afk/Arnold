"""Arnold's long-term memory: an append-only event log plus derived memories (``.Brain/arnold.db``).

Layers
  events     what happened, in order: messages you sent, replies Arnold gave (and with which
             model), browser tasks. Append-only: an event is never edited. It can only be
             *forgotten* (deleted) when you delete the conversation it belongs to.
  memories   short statements derived from events (episodic / semantic / procedural), each
             linked to the events it came from (provenance), with a status
             (proposed → accepted / rejected, or superseded by a newer version) and a
             sensitivity label. Nothing becomes an accepted memory without review.

Both layers are full-text indexed (SQLite FTS5). The database lives next to the identity file
(``.Brain/arnold.brain``) so the ``.Brain`` folder holds identity *and* memory, independent of
any model. Standard library only (``sqlite3``), WAL journal, schema versioned with
``PRAGMA user_version``.

Privacy: this store never decides what is sent to a model; the caller (recall, Step 2) applies
the same gate as the private profile.
"""
from __future__ import annotations

import datetime as _dt
import json
import logging
import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

from . import clock
from .paths import data_dir

log = logging.getLogger(__name__)

SCHEMA_VERSION = 1
MEMORY_KINDS = ("episodic", "semantic", "procedural")
MEMORY_STATUSES = ("proposed", "accepted", "rejected", "superseded")
SENSITIVITIES = ("private", "shareable")
FINAL_TASK_STATES = ("succeeded", "failed", "cancelled", "rejected")

# The brain's size (0.42, the owner: "max size of 10GB for now, it stores sort of everything that is crucial,
# and dynamically deletes non used or non important information"): the whole .Brain folder, the database's
# pages in use counted. Past PRUNE_AT of the cap it forgets, least needed first, down to PRUNE_TO.
BRAIN_MAX_BYTES = 10 * 1024 ** 3
PRUNE_AT = 0.98
PRUNE_TO = 0.90
RECENT_DAYS = 1                 # nothing from the last day is forgotten
PASS_SECONDS = 0.25             # one pass at most this long (it goes on at the next append)
VACUUM_UP_TO = 64 * 1024 ** 2   # a brain this small is compacted after a pass (exact, and quick)
# A deleted row's share of the file: its text and payload, about half as much again in the full-text index and
# a little for the row and its index entries (measured, 0.42: 13 MB of events used 1.59x their text). A pass
# stops when the rows it removed add up to what it had to free: the pages in use lag behind scattered deletes
# (0.32x of the estimate until pages empty), so going by the measure would forget three times too much.
_ROW_BYTES = "(length(CAST(e.text AS BLOB)) + length(CAST(e.payload AS BLOB))) * 1.5 + 100"

_SCHEMA_V1 = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE events (
    id              INTEGER PRIMARY KEY,
    ts              TEXT NOT NULL,
    kind            TEXT NOT NULL,
    source          TEXT NOT NULL,
    conversation_id TEXT NOT NULL DEFAULT '',
    ref             TEXT NOT NULL DEFAULT '',
    text            TEXT NOT NULL DEFAULT '',
    payload         TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX events_ts ON events(ts);
CREATE INDEX events_conversation ON events(conversation_id, ts);
CREATE UNIQUE INDEX events_ref ON events(kind, ref) WHERE ref <> '';
CREATE TRIGGER events_append_only BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;

CREATE VIRTUAL TABLE events_fts USING fts5(text, content='events', content_rowid='id',
                                          tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER events_fts_insert AFTER INSERT ON events
BEGIN INSERT INTO events_fts(rowid, text) VALUES (new.id, new.text); END;
CREATE TRIGGER events_fts_delete AFTER DELETE ON events
BEGIN INSERT INTO events_fts(events_fts, rowid, text) VALUES ('delete', old.id, old.text); END;

CREATE TABLE memories (
    id          INTEGER PRIMARY KEY,
    created     TEXT NOT NULL,
    updated     TEXT NOT NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('episodic', 'semantic', 'procedural')),
    text        TEXT NOT NULL CHECK (length(trim(text)) > 0),
    status      TEXT NOT NULL CHECK (status IN ('proposed', 'accepted', 'rejected', 'superseded')),
    sensitivity TEXT NOT NULL DEFAULT 'private' CHECK (sensitivity IN ('private', 'shareable')),
    origin      TEXT NOT NULL DEFAULT 'user',
    supersedes  INTEGER REFERENCES memories(id) ON DELETE SET NULL
);
CREATE INDEX memories_status ON memories(status);

CREATE TABLE memory_sources (
    memory_id INTEGER NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    event_id  INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    PRIMARY KEY (memory_id, event_id)
);
CREATE INDEX memory_sources_event ON memory_sources(event_id);

CREATE VIRTUAL TABLE memories_fts USING fts5(text, content='memories', content_rowid='id',
                                            tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER memories_fts_insert AFTER INSERT ON memories
BEGIN INSERT INTO memories_fts(rowid, text) VALUES (new.id, new.text); END;
CREATE TRIGGER memories_fts_delete AFTER DELETE ON memories
BEGIN INSERT INTO memories_fts(memories_fts, rowid, text) VALUES ('delete', old.id, old.text); END;
CREATE TRIGGER memories_fts_update AFTER UPDATE OF text ON memories
BEGIN
    INSERT INTO memories_fts(memories_fts, rowid, text) VALUES ('delete', old.id, old.text);
    INSERT INTO memories_fts(rowid, text) VALUES (new.id, new.text);
END;
"""

# 0.42: how often and how lately each event and memory was used (given to the model, found on the Memory page),
# outside the append-only events; a row goes with what it counts. Added to any brain that lacks them, without a
# new schema version: an older Arnold ignores them and still opens the brain (it refuses a newer schema).
_USE_TABLES = """
CREATE TABLE IF NOT EXISTS event_use (
    event_id  INTEGER PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,
    uses      INTEGER NOT NULL DEFAULT 0,
    last_used TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS memory_use (
    memory_id INTEGER PRIMARY KEY REFERENCES memories(id) ON DELETE CASCADE,
    uses      INTEGER NOT NULL DEFAULT 0,
    last_used TEXT NOT NULL
);
"""

# 0.105: what a text means, as numbers of the search model (past/meaning.py). ``mark``: a fingerprint of the text they were made of. They go
# with what they belong to, whichever way it goes. ``ref``: the event of the question (said, asked, replied), the memory, or a note's passage.
_MEANING = """
CREATE TABLE IF NOT EXISTS meaning (kind TEXT NOT NULL, ref TEXT NOT NULL, mark TEXT NOT NULL, v BLOB NOT NULL, PRIMARY KEY (kind, ref)) WITHOUT ROWID;
CREATE TRIGGER IF NOT EXISTS meaning_of_event AFTER DELETE ON events
BEGIN DELETE FROM meaning WHERE kind IN ('said', 'asked', 'replied') AND ref = CAST(old.id AS TEXT); END;
CREATE TRIGGER IF NOT EXISTS meaning_of_memory AFTER DELETE ON memories
BEGIN DELETE FROM meaning WHERE kind = 'fact' AND ref = CAST(old.id AS TEXT); END;
"""

# 0.110: a fact carries the one it replaced (``with_before``). When that one is deleted, its words go from there as well, whichever way it goes.
_BEFORES = """
CREATE TRIGGER IF NOT EXISTS before_of_memory BEFORE DELETE ON memories
BEGIN UPDATE memories SET text = substr(text, 1, max(instr(text, ' (Before: '), instr(text, ' (Antes: ')) - 1)
WHERE supersedes = old.id AND (instr(text, ' (Before: ') > 1 OR instr(text, ' (Antes: ') > 1); END;
"""

# 0.106: what was made of a finished chat while nobody was there (past/keeper.py): how far it was read, a card of it, and what was left open.
# ``ts`` of a thread: when it was said. Both go with the chat they came from.
_CARDS = """
CREATE TABLE IF NOT EXISTS cards (conversation_id TEXT PRIMARY KEY, up_to INTEGER NOT NULL, summary TEXT NOT NULL DEFAULT '', decisions TEXT NOT NULL DEFAULT '[]') WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS threads (id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE, conversation_id TEXT NOT NULL, ts TEXT NOT NULL,
    text TEXT NOT NULL, closed INTEGER NOT NULL DEFAULT 0, named INTEGER NOT NULL DEFAULT 0);
CREATE TRIGGER IF NOT EXISTS card_of_chat AFTER DELETE ON events WHEN NOT EXISTS (SELECT 1 FROM events WHERE conversation_id = old.conversation_id)
BEGIN DELETE FROM cards WHERE conversation_id = old.conversation_id; END;
"""

# 0.107: Arnold's own few lines about a day of talk, and what it was told not to bring up by itself again. ``opinions``: [[what it held, the event it
# was said after]]. A day with an empty text was erased, or had nothing worth a line: it is not written again.
_DIARY = """
CREATE TABLE IF NOT EXISTS diary (day TEXT PRIMARY KEY, text TEXT NOT NULL DEFAULT '', opinions TEXT NOT NULL DEFAULT '[]') WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS left_out (event_id INTEGER PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE);
"""

# The events that may be forgotten, least needed first. Never: what an accepted or proposed memory came from,
# Arnold's own records (self.*), the last day. First what holds nothing (a failed reply, a task's start once
# its end repeats the goal); then the oldest month first (deleting by age empties whole pages), and in it the
# kind that matters least (a task's start, then results, replies, what the user said), the least used, the
# oldest.
_LEAST_NEEDED = f"""
SELECT e.id, {_ROW_BYTES}
FROM events e LEFT JOIN event_use u ON u.event_id = e.id
WHERE e.kind NOT LIKE 'self.%' AND e.ts < :recent
  AND NOT EXISTS (SELECT 1 FROM memory_sources ms JOIN memories m ON m.id = ms.memory_id
                  WHERE ms.event_id = e.id AND m.status IN ('accepted', 'proposed'))
ORDER BY
  CASE WHEN e.kind = 'chat.assistant' AND e.text = '' THEN 0
       WHEN e.kind = 'task.created' AND e.ref <> ''
            AND EXISTS (SELECT 1 FROM events f WHERE f.kind = 'task.finished' AND f.ref = e.ref) THEN 0
       ELSE 1 END,
  CAST(MAX(julianday(:now) - julianday(COALESCE(u.last_used, e.ts)), 0) / 30 AS INTEGER) DESC,
  (CASE WHEN e.kind IN ('task.created', 'chat.task') THEN 0.5
        WHEN e.kind = 'chat.assistant' THEN 1.5
        WHEN e.kind = 'chat.user' THEN 2.0
        ELSE 1.0 END) * (1 + MIN(COALESCE(u.uses, 0), 9)),
  COALESCE(u.last_used, e.ts), e.id
LIMIT :batch
"""


def human_bytes(n: int) -> str:
    """316 KB, 5.0 MB, 1.5 GB, 10 GB."""
    for unit, size in (("GB", 1024 ** 3), ("MB", 1024 ** 2), ("KB", 1024)):
        if n >= size:
            value = n / size
            whole = unit == "KB" or value >= 10 or (unit == "GB" and value == int(value))
            return f"{value:.0f} {unit}" if whole else f"{value:.1f} {unit}"
    return f"{int(n)} B"


def now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def fts_query(text: str) -> str:
    """Turn free text into a safe FTS5 query: any word may match (ranked by BM25).

    User text can contain FTS syntax (quotes, ``*``, ``-``, ``NEAR``…); every word is quoted, so
    nothing the user types is interpreted as an operator."""
    words = [w for w in re.findall(r"\w+", (text or "").lower()) if len(w) > 1]
    return " OR ".join(f'"{w}"' for w in dict.fromkeys(words))


def message_event(message: dict) -> Optional[tuple[str, str, dict]]:
    """``(kind, text, payload)`` for a chat message in a final state, or ``None`` if it is not an event.

    Shared by live recording and the import of existing conversations, so both produce the same log."""
    role, status = message.get("role"), message.get("status", "ok")
    content = message.get("content") or ""
    if role == "user":
        if status in ("pending",):
            return None
        return "chat.user", content, {"status": status}
    if role == "assistant":
        if status == "browser_result":
            return "chat.browser_result", content, {"task_id": message.get("task_id", "")}
        if status in ("ok", "stopped"):
            return "chat.assistant", content, {"status": status, "backend": message.get("backend", ""),
                                               "endpoint_kind": message.get("endpoint_kind", ""),
                                               "by": message.get("by", "")}
        if status == "error":
            return "chat.assistant", "", {"status": status, "error_kind": message.get("error_kind", ""),
                                          "backend": message.get("backend", "")}
        return None    # still streaming
    if role == "task":
        return "chat.task", content, {"task_id": message.get("task_id", ""), "plan": message.get("plan", "")}
    return None        # notices are UI hints, not events


_MEMORY_COLUMNS = ("m.*, COALESCE(u.uses, 0) AS uses, u.last_used AS last_used FROM memories m "
                   "LEFT JOIN memory_use u ON u.memory_id = m.id")


_BEFORE = re.compile(r" \((?:Before|Antes): .*\)$", re.S)


def holds_now(text: str) -> str:
    """A fact without what was so before it (``with_before``)."""
    return _BEFORE.sub("", text)


def with_before(fact: str, old: str) -> str:
    """A fact with the one it replaces: "drives line 12 now" lost that it is a tram, which only the old one had said."""
    return f"{holds_now(fact)} ({'Antes' if re.match(r'(?i)[oa] usu', fact) else 'Before'}: {holds_now(old)})"


class MemoryStore:
    def __init__(self, path: Optional[Path] = None, max_bytes: int = BRAIN_MAX_BYTES) -> None:
        self.path = path or (data_dir() / ".Brain" / "arnold.db")
        self._max_bytes = int(max_bytes)       # 0: no cap
        self.meaning_changes = 0               # whoever keeps the meanings in memory reads them again when this moves
        self.on_change: Callable[[], None] = lambda: None      # a fact, a rule or something left open came, changed or went (knowledge/own.py)
        self._after_pass: Optional[int] = None   # the size a finished pass left (the next one waits for growth)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(self.path))
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA synchronous=NORMAL")
        self._migrate()
        self.fit()

    # -- schema ---------------------------------------------------------------------------
    def _migrate(self) -> None:
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise RuntimeError(f"{self.path.name} was written by a newer Arnold (schema {version}).")
        if version < 1:
            # one transaction: either the whole schema exists afterwards or none of it
            self._db.executescript("BEGIN;" + _SCHEMA_V1 + "PRAGMA user_version = 1; COMMIT;")
        self._db.executescript("BEGIN;" + _USE_TABLES + _MEANING + _BEFORES + _CARDS + _DIARY + "COMMIT;")
        # later versions: `if version < 2: ...`

    @property
    def schema_version(self) -> int:
        return int(self._db.execute("PRAGMA user_version").fetchone()[0])

    def close(self) -> None:
        try:
            self._db.close()
        except sqlite3.Error:
            pass

    def _meta(self, key: str) -> Optional[str]:
        row = self._db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def _set_meta(self, key: str, value: str) -> None:
        with self._db:
            self._db.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (key, value))

    def brain_id(self) -> str:
        """A name for this one memory: its numbers mean nothing in another (``knowledge/own.py``)."""
        mark = self._meta("brain.id")
        if not mark:
            mark = os.urandom(4).hex()
            self._set_meta("brain.id", f"b{mark}")
        return self._meta("brain.id")

    # -- events ---------------------------------------------------------------------------
    def append_event(self, kind: str, text: str = "", *, source: str = "chat", conversation_id: str = "",
                     ref: str = "", payload: Optional[dict] = None, ts: Optional[str] = None) -> Optional[int]:
        """Append one event. With a ``ref`` the same (kind, ref) is recorded once (``None`` if it exists)."""
        with self._db:
            cur = self._db.execute(
                "INSERT OR IGNORE INTO events(ts, kind, source, conversation_id, ref, text, payload) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (ts or now(), kind, source, conversation_id or "", ref or "", text or "",
                 json.dumps(payload or {}, ensure_ascii=False)))
        added = cur.lastrowid if cur.rowcount else None
        if added:
            self.fit()
        return added

    def record_message(self, message: dict, conversation_id: str, source: str = "chat") -> Optional[int]:
        shaped = message_event(message)
        if shaped is None:
            return None
        kind, text, payload = shaped
        return self.append_event(kind, text, source=source, conversation_id=conversation_id,
                                 ref=message.get("id", ""), payload=payload, ts=message.get("ts"))

    def record_task(self, task: dict, source: str = "browser") -> list[int]:
        """Record a task's creation and, once it is final, its outcome (each only once)."""
        ids = []
        created = self.append_event("task.created", task.get("goal", ""), source=task.get("origin") or source,
                                    conversation_id=task.get("conversation_id", ""), ref=task["id"],
                                    payload={"start_url": task.get("start_url", "")}, ts=task.get("created"))
        if created:
            ids.append(created)
        if task.get("status") in FINAL_TASK_STATES:
            outcome = task.get("result") or task.get("error") or ""
            finished = self.append_event(
                "task.finished", f"{task.get('goal', '')}\n{outcome}".strip(), source=task.get("origin") or source,
                conversation_id=task.get("conversation_id", ""), ref=task["id"], ts=task.get("updated"),
                payload={"status": task["status"], "router": task.get("router", ""),
                         "steps": (task.get("metrics") or {}).get("steps")})
            if finished:
                ids.append(finished)
        return ids

    # -- Arnold's own versions -------------------------------------------------------------------
    def note_version(self, version: str) -> bool:
        """Remember the first start as ``version`` (a ``self.version`` event naming the version before it), so
        Arnold knows when it was updated and what it ran as before. True when the version is new here."""
        before = self.versions(1)
        previous = before[0][0] if before else ""
        if previous == version:
            return False
        return self.append_event("self.version", f"Arnold {version}", source="self", ref=version,
                                 payload={"previous": previous}) is not None

    def versions(self, limit: int = 20) -> list[tuple[str, str]]:
        """``(version, first started)`` for the versions Arnold has run as, newest first."""
        rows = self._db.execute("SELECT ref, ts FROM events WHERE kind = 'self.version' ORDER BY id DESC LIMIT ?",
                                (int(limit),)).fetchall()
        return [(r[0], r[1]) for r in rows]

    def version_before(self, moment: str) -> Optional[tuple[str, str]]:
        """The version Arnold ran as when the user last said something before ``moment``, and when that was."""
        said = self._db.execute("SELECT MAX(ts) FROM events WHERE kind = 'chat.user' AND ts < ?", (moment,)).fetchone()[0]
        ran = self._db.execute("SELECT ref FROM events WHERE kind = 'self.version' AND ts <= ? ORDER BY ts DESC, id DESC LIMIT 1", (said,)).fetchone() if said else None
        return (ran[0], said) if ran else None

    @staticmethod
    def _event(row: sqlite3.Row) -> dict:
        event = dict(row)
        event["payload"] = json.loads(event.get("payload") or "{}")
        return event

    def events(self, *, conversation_id: Optional[str] = None, kinds: Iterable[str] = (), since: str = "",
               limit: int = 500) -> list[dict]:
        """Events oldest first (the most recent ``limit`` of them)."""
        where, args = [], []
        if conversation_id is not None:
            where.append("conversation_id = ?")
            args.append(conversation_id)
        kinds = list(kinds)
        if kinds:
            where.append(f"kind IN ({','.join('?' * len(kinds))})")
            args += kinds
        if since:
            where.append("ts >= ?")
            args.append(since)
        sql = "SELECT * FROM events" + (f" WHERE {' AND '.join(where)}" if where else "")
        rows = self._db.execute(f"SELECT * FROM ({sql} ORDER BY ts DESC, id DESC LIMIT ?) ORDER BY ts, id",
                                (*args, int(limit))).fetchall()
        return [self._event(r) for r in rows]

    def search_events(self, query: str, limit: int = 20) -> list[dict]:
        match = fts_query(query)
        if not match:
            return []
        rows = self._db.execute(
            "SELECT events.*, bm25(events_fts) AS score FROM events_fts JOIN events ON events.id = events_fts.rowid "
            "WHERE events_fts MATCH ? ORDER BY score LIMIT ?", (match, int(limit))).fetchall()
        found = [self._event(r) for r in rows]
        self.mark_used(events=[e["id"] for e in found])          # looked up: worth keeping
        return found

    # -- looking back (past/) ---------------------------------------------------------------
    def spoken_words(self, beginning: str) -> list[str]:
        """The words of the log that begin so, as the index keeps them: small letters without accents."""
        self._db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS temp.spoken USING fts5vocab(main, events_fts, row)")
        return [r[0] for r in self._db.execute("SELECT term FROM temp.spoken WHERE term >= ? AND term < ?", (beginning, beginning + "\uffff"))]

    def places(self, words: Iterable[str], since: str = "", until: str = "", without: str = "") -> set[tuple[int, str]]:
        """``(event of the question, conversation)`` of every exchange in which one of the words was said, by either side."""
        match = " OR ".join(f'"{w}"' for w in words if w.isalnum())
        if not match:
            return set()
        rows = self._db.execute(
            "SELECT (SELECT MAX(u.id) FROM events u WHERE u.conversation_id = e.conversation_id AND u.kind = 'chat.user' AND u.id <= e.id), "
            "e.conversation_id FROM events_fts JOIN events e ON e.id = events_fts.rowid WHERE events_fts MATCH ? "
            "AND e.kind IN ('chat.user', 'chat.assistant') AND e.conversation_id <> ? AND e.ts >= ? AND e.ts < ?",
            (match, without, since, until or "9999"))
        return {(r[0], r[1]) for r in rows if r[0]}

    def exchange(self, event_id: int) -> Optional[dict]:
        """A question and the reply that stood in the end: ``conversation_id``, ``ref`` (the message), ``ts``, ``asked``, ``replied``,
        ``following`` (the event of the next question in that chat, 0 at its end)."""
        row = self._db.execute("SELECT id, conversation_id, ref, ts, text FROM events WHERE id = ? AND kind = 'chat.user'", (event_id,)).fetchone()
        if row is None:
            return None
        after = self._db.execute("SELECT MIN(id) FROM events WHERE conversation_id = ? AND kind = 'chat.user' AND id > ?", (row["conversation_id"], event_id)).fetchone()[0]
        reply = self._db.execute("SELECT text FROM events WHERE conversation_id = ? AND kind = 'chat.assistant' AND id > ? AND id < ? ORDER BY id DESC LIMIT 1",
                                 (row["conversation_id"], event_id, after or 2 ** 62)).fetchone()
        return {"conversation_id": row["conversation_id"], "ref": row["ref"], "ts": row["ts"], "asked": row["text"],
                "replied": reply["text"] if reply else "", "following": after or 0}

    def talked(self, since: str = "", until: str = "", without: str = "", most: int = 6) -> list[list[int]]:
        """The chats of a time, the newest first: for each the events of its questions in that time, in order."""
        chats: dict[str, list[int]] = {}
        for r in self._db.execute("SELECT id, conversation_id FROM events WHERE kind = 'chat.user' AND conversation_id <> '' AND conversation_id <> ? "
                                  "AND ts >= ? AND ts < ? ORDER BY ts DESC, id DESC", (without, since, until or "9999")):
            chats.setdefault(r["conversation_id"], []).append(r["id"])
        return [ids[::-1] for ids in list(chats.values())[:most]]

    def said_since(self, event_id: int, most: int = 300) -> list[tuple[int, str, int, str]]:
        """``(event, kind, event of its question, text)`` of what was said after an event, in order."""
        return [tuple(r) for r in self._db.execute(
            "SELECT e.id, e.kind, CASE WHEN e.kind = 'chat.user' THEN e.id ELSE (SELECT MAX(u.id) FROM events u WHERE u.conversation_id = e.conversation_id "
            "AND u.kind = 'chat.user' AND u.id < e.id) END, e.text FROM events e WHERE e.id > ? AND e.kind IN ('chat.user', 'chat.assistant') AND e.conversation_id <> '' "
            "ORDER BY e.id LIMIT ?", (int(event_id), int(most)))]

    # -- what a text means (past/meaning.py) --------------------------------------------------------
    def meanings(self) -> list[tuple[str, str, bytes]]:
        return [tuple(r) for r in self._db.execute("SELECT kind, ref, v FROM meaning")]

    def meaning_marks(self, kinds: Iterable[str]) -> dict[tuple[str, str], str]:
        kinds = list(kinds)
        return {(r[0], r[1]): r[2] for r in self._db.execute(f"SELECT kind, ref, mark FROM meaning WHERE kind IN ({','.join('?' * len(kinds))})", kinds)}

    def meaning_counts(self) -> dict[str, int]:
        return {r[0]: r[1] for r in self._db.execute("SELECT kind, COUNT(*) FROM meaning GROUP BY kind")}

    def keep_meanings(self, rows: Iterable[tuple[str, str, str, bytes]]) -> None:
        with self._db:
            # (a chat may have been deleted while its texts were being read: nothing of it may come back)
            self._db.executemany("INSERT OR REPLACE INTO meaning(kind, ref, mark, v) SELECT ?1, ?2, ?3, ?4 WHERE ?1 = 'note' OR ?1 = 'fact' AND EXISTS (SELECT 1 FROM memories WHERE id = CAST(?2 AS INTEGER)) "
                                 "OR EXISTS (SELECT 1 FROM events WHERE id = CAST(?2 AS INTEGER) AND ?1 <> 'fact')", rows)
        self.meaning_changes += 1

    def drop_meanings(self, keys: Iterable[tuple[str, str]]) -> None:
        with self._db:
            self._db.executemany("DELETE FROM meaning WHERE kind = ? AND ref = ?", keys)
        self.meaning_changes += 1

    def meanings_by(self, model: str) -> None:
        """The numbers of one model say nothing to another: with a new one everything is read again."""
        if self._meta("meaning.model") != model:
            with self._db:
                self._db.execute("DELETE FROM meaning")
            self._set_meta("meaning.model", model)
            self.meaning_changes += 1

    # -- finished chats (past/keeper.py) --------------------------------------------------------------
    def unread_chats(self, most: int = 6) -> list[tuple[str, int]]:
        """``(conversation, its last event)`` of the chats in which something was said since they were read, the oldest first: what was said later has
        the last word."""
        return [(r[0], r[1]) for r in self._db.execute(
            "SELECT e.conversation_id, MAX(e.id) AS last FROM events e LEFT JOIN cards c ON c.conversation_id = e.conversation_id WHERE e.kind = 'chat.user' AND e.conversation_id <> '' "
            "GROUP BY e.conversation_id HAVING last > COALESCE(MAX(c.up_to), 0) ORDER BY last LIMIT ?", (int(most),))]

    def chat_lines(self, conversation_id: str) -> list[tuple[int, str, str]]:
        """``(event, kind, text)`` of what was said in a chat, in order."""
        return [tuple(r) for r in self._db.execute("SELECT id, kind, text FROM events WHERE conversation_id = ? AND kind IN ('chat.user', 'chat.assistant') AND text <> '' ORDER BY id", (conversation_id,))]

    def keep_card(self, conversation_id: str, up_to: int, summary: str = "", decisions: Iterable[str] = ()) -> None:
        with self._db:
            self._db.execute("INSERT OR REPLACE INTO cards(conversation_id, up_to, summary, decisions) SELECT ?1, ?2, ?3, ?4 WHERE EXISTS (SELECT 1 FROM events WHERE conversation_id = ?1)",
                             (conversation_id, int(up_to), summary, json.dumps(list(decisions), ensure_ascii=False)))

    def card(self, conversation_id: str) -> Optional[dict]:
        row = self._db.execute("SELECT up_to, summary, decisions FROM cards WHERE conversation_id = ?", (conversation_id,)).fetchone()
        return {"up_to": row["up_to"], "summary": row["summary"], "decisions": json.loads(row["decisions"])} if row else None

    def add_thread(self, text: str, event_id: int) -> None:
        """Something the owner still wanted to do or find out, and where it was said."""
        with self._db:
            self._db.execute("INSERT INTO threads(event_id, conversation_id, ts, text) SELECT id, conversation_id, ts, ? FROM events WHERE id = ?", (text.strip(), int(event_id)))
        self.on_change()

    def threads(self, since: str = "", closed: bool = False) -> list[dict]:
        """What is still open, the newest first (``closed``: also what is not)."""
        return [dict(r) for r in self._db.execute("SELECT * FROM threads WHERE ts >= ? AND closed <= ? ORDER BY ts DESC, id DESC", (since, int(closed)))]

    def since(self) -> dict[int, str]:
        """``{event: what holds now}`` for what was said and was true then: its fact was replaced by a newer one."""
        rows = {r["id"]: r for r in self._db.execute("SELECT id, supersedes, status, text FROM memories")}
        newer = {r["supersedes"]: r for r in rows.values() if r["supersedes"] is not None and r["status"] in ("accepted", "superseded")}
        out = {}
        for ident, event in self._db.execute("SELECT s.memory_id, s.event_id FROM memory_sources s JOIN memories m ON m.id = s.memory_id WHERE m.status = 'superseded'").fetchall():
            now_, seen = newer.get(ident), set()
            while now_ is not None and now_["status"] == "superseded" and now_["id"] not in seen:
                seen.add(now_["id"])
                now_ = newer.get(now_["id"])
            if now_ is not None and now_["status"] == "accepted":
                out[int(event)] = holds_now(str(now_["text"]))
        return out

    def close_thread(self, thread_id: int) -> None:
        with self._db:
            self._db.execute("UPDATE threads SET closed = 1 WHERE id = ?", (int(thread_id),))
        self.on_change()

    def thread_named(self, thread_id: int) -> None:
        """It was brought up by itself: once is enough."""
        with self._db:
            self._db.execute("UPDATE threads SET named = 1 WHERE id = ?", (int(thread_id),))

    # -- the diary, and what is not brought up again --------------------------------------------------
    def keep_page(self, day: str, text: str, opinions: Iterable[tuple[str, int]], events: Iterable[int]) -> bool:
        """A day of the diary (``day``: 2026-12-30, on this computer's clock). Not when one of the ``events`` it was made of is gone meanwhile."""
        events = list(events)
        with self._db:
            here = self._db.execute(f"SELECT COUNT(*) FROM events WHERE id IN ({','.join('?' * len(events))})", events).fetchone()[0]
            if here != len(events):
                return False
            self._db.execute("INSERT OR REPLACE INTO diary(day, text, opinions) VALUES (?, ?, ?)", (day, text, json.dumps([list(o) for o in opinions], ensure_ascii=False)))
        return True

    def diary_days(self) -> set[str]:
        """The days that are dealt with, also the erased ones."""
        return {r[0] for r in self._db.execute("SELECT day FROM diary")}

    def diary(self, since: str = "", until: str = "") -> list[dict]:
        """The pages from one day to another, both included; the newest first."""
        return [{"day": r["day"], "text": r["text"], "opinions": [(str(t), int(e)) for t, e in json.loads(r["opinions"])]}
                for r in self._db.execute("SELECT * FROM diary WHERE text <> '' AND day >= ? AND day <= ? ORDER BY day DESC", (since, until or "9999"))]

    def erase_page(self, day: str) -> None:
        with self._db:
            self._db.execute("UPDATE diary SET text = '', opinions = '[]' WHERE day = ?", (day,))

    def leave_out(self, ref: str) -> None:
        """What was said in this message is not brought up by itself any more. Asked for, it is still found."""
        with self._db:
            self._db.execute("INSERT OR IGNORE INTO left_out(event_id) SELECT id FROM events WHERE kind = 'chat.user' AND ref = ? AND ref <> ''", (ref,))

    def left_out(self) -> set[int]:
        return {r[0] for r in self._db.execute("SELECT event_id FROM left_out")}

    def exchanges(self) -> int:
        return int(self._db.execute("SELECT COUNT(*) FROM events WHERE kind = 'chat.user'").fetchone()[0])

    # -- memories ---------------------------------------------------------------------------
    def add_memory(self, text: str, kind: str = "semantic", *, sources: Iterable[int] = (),
                   status: str = "proposed", sensitivity: str = "private", origin: str = "user",
                   supersedes: Optional[int] = None) -> int:
        if kind not in MEMORY_KINDS or status not in MEMORY_STATUSES or sensitivity not in SENSITIVITIES:
            raise ValueError("invalid kind, status or sensitivity")
        stamp = now()
        with self._db:
            cur = self._db.execute(
                "INSERT INTO memories(created, updated, kind, text, status, sensitivity, origin, supersedes) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (stamp, stamp, kind, text.strip(), status, sensitivity, origin, supersedes))
            memory_id = int(cur.lastrowid)
            self._db.executemany("INSERT OR IGNORE INTO memory_sources(memory_id, event_id) VALUES (?, ?)",
                                 [(memory_id, int(e)) for e in sources])
            if supersedes is not None and status == "accepted":      # (a proposed one replaces nothing until the owner says yes)
                self._db.execute("UPDATE memories SET status = 'superseded', updated = ? WHERE id = ?",
                                 (stamp, supersedes))
        self.on_change()
        return memory_id

    def add_sources(self, memory_id: int, sources: Iterable[int]) -> None:
        """Link more events to a memory (the same rule given again in another conversation)."""
        with self._db:
            self._db.executemany("INSERT OR IGNORE INTO memory_sources(memory_id, event_id) VALUES (?, ?)",
                                 [(int(memory_id), int(e)) for e in sources])

    def set_memory_status(self, memory_id: int, status: str) -> None:
        if status not in MEMORY_STATUSES:
            raise ValueError(f"invalid status {status!r}")
        with self._db:
            before = self._db.execute("SELECT status, supersedes, origin FROM memories WHERE id = ?", (memory_id,)).fetchone()
            self._db.execute("UPDATE memories SET status = ?, updated = ? WHERE id = ?", (status, now(), memory_id))
            if before is not None and before["supersedes"] is not None and before["origin"] == "concluded":
                if status == "accepted":           # the owner's yes to a change
                    self._db.execute("UPDATE memories SET status = 'superseded', updated = ? WHERE id = ?", (now(), before["supersedes"]))
                elif status == "rejected" and before["status"] == "accepted":      # undone: what it had replaced holds again
                    self._db.execute("UPDATE memories SET status = 'accepted', updated = ? WHERE id = ? AND status = 'superseded'", (now(), before["supersedes"]))
        self.on_change()

    def edit_memory(self, memory_id: int, text: str) -> None:
        with self._db:
            self._db.execute("UPDATE memories SET text = ?, updated = ? WHERE id = ?", (text.strip(), now(), memory_id))
        self.on_change()

    def memory(self, memory_id: int) -> Optional[dict]:
        row = self._db.execute(f"SELECT {_MEMORY_COLUMNS} WHERE m.id = ?", (memory_id,)).fetchone()
        if row is None:
            return None
        result = dict(row)
        result["sources"] = [r[0] for r in self._db.execute(
            "SELECT event_id FROM memory_sources WHERE memory_id = ? ORDER BY event_id", (memory_id,))]
        return result

    def memories(self, statuses: Iterable[str] = ("accepted",), limit: int = 500) -> list[dict]:
        statuses = list(statuses)
        rows = self._db.execute(
            f"SELECT {_MEMORY_COLUMNS} WHERE m.status IN ({','.join('?' * len(statuses))}) "
            "ORDER BY m.updated DESC, m.id DESC LIMIT ?", (*statuses, int(limit))).fetchall()
        return [dict(r) for r in rows]

    def search_memories(self, query: str, statuses: Iterable[str] = ("accepted",), limit: int = 20) -> list[dict]:
        match = fts_query(query)
        statuses = list(statuses)
        if not match or not statuses:
            return []
        rows = self._db.execute(
            "SELECT memories.*, COALESCE(u.uses, 0) AS uses, u.last_used AS last_used, bm25(memories_fts) AS score "
            "FROM memories_fts JOIN memories ON memories.id = memories_fts.rowid "
            "LEFT JOIN memory_use u ON u.memory_id = memories.id "
            f"WHERE memories_fts MATCH ? AND memories.status IN ({','.join('?' * len(statuses))}) "
            "ORDER BY score LIMIT ?", (match, *statuses, int(limit))).fetchall()
        return [dict(r) for r in rows]

    # -- use ---------------------------------------------------------------------------------------
    def mark_used(self, memories: Iterable[int] = (), events: Iterable[int] = ()) -> None:
        """Count one more use of these memories and events (given to the model, found by the user)."""
        stamp = now()
        for table, key, source, ids in (("memory_use", "memory_id", "memories", memories),
                                        ("event_use", "event_id", "events", events)):
            ids = [int(i) for i in ids]
            if ids:
                with self._db:
                    self._db.executemany(
                        f"INSERT INTO {table}({key}, uses, last_used) SELECT id, 1, ? FROM {source} WHERE id = ? "
                        f"ON CONFLICT({key}) DO UPDATE SET uses = uses + 1, last_used = excluded.last_used",
                        [(stamp, i) for i in dict.fromkeys(ids)])

    # -- the brain's size ------------------------------------------------------------------------
    @property
    def max_bytes(self) -> int:
        return self._max_bytes

    @max_bytes.setter
    def max_bytes(self, value: int) -> None:
        self._max_bytes = int(value)
        self._after_pass = None                    # a new cap: the next check may forget at once

    def _db_bytes(self) -> int:
        size, pages, free = (self._db.execute(f"PRAGMA {p}").fetchone()[0]
                             for p in ("page_size", "page_count", "freelist_count"))
        return int(size) * (int(pages) - int(free))

    def _identity_bytes(self) -> int:
        """The brain's other files beside this database: the identity (``*.brain``). A file the user puts in the
        folder (a backup, a zip) is not the brain and never makes Arnold forget."""
        total = 0
        try:
            for entry in os.scandir(self.path.parent):
                if entry.name.endswith(".brain") and entry.is_file():
                    total += entry.stat().st_size
        except OSError:
            pass
        return total

    def brain_bytes(self) -> int:
        """The brain's size: the database's pages in use and the identity file beside it."""
        return self._db_bytes() + self._identity_bytes()

    def fit(self) -> dict:
        """Forget what is least needed if the brain is past ``PRUNE_AT`` of its cap. Cheap when it is not (two
        pragmas): called after every append and at start. A finished pass waits for 1% of the cap of new
        growth before the next one, unless the brain reaches the cap itself. Never raises."""
        if self._max_bytes <= 0:
            return {}
        try:
            size = self.brain_bytes()
            if size <= self._max_bytes * PRUNE_AT:
                return {}
            if (self._after_pass is not None and size < self._after_pass + self._max_bytes * 0.01
                    and size < self._max_bytes):
                return {}
            return self.forget_to_fit()
        except sqlite3.Error:
            log.exception("memory: could not forget to fit")
            return {}

    def forget_to_fit(self, time_budget: float = PASS_SECONDS) -> dict:
        """One pass of forgetting: every memory the user forgot or replaced first, then the least needed events
        (``_LEAST_NEEDED``), until what was removed adds up to what is over ``PRUNE_TO`` of the cap. Returns
        ``{"events", "memories", "before", "after"}``, or ``{}`` when the brain is under ``PRUNE_AT``."""
        if self._max_bytes <= 0:
            return {}
        before = self.brain_bytes()
        if before <= self._max_bytes * PRUNE_AT:
            return {}
        need = before - self._max_bytes * PRUNE_TO
        started, freed, forgot = time.monotonic(), 0.0, {"events": 0, "memories": 0}
        recent = (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(days=RECENT_DAYS)).replace(
            microsecond=0).isoformat()
        finished = False
        # what the user already forgot or replaced holds nothing: all of it goes, first
        gone = self._db.execute("SELECT COUNT(*), COALESCE(SUM(length(CAST(text AS BLOB)) * 1.5 + 100), 0) FROM "
                                "memories WHERE status IN ('rejected', 'superseded')").fetchone()
        if gone[0]:
            with self._db:
                self._db.execute("DELETE FROM memories WHERE status IN ('rejected', 'superseded')")
            forgot["memories"], freed = int(gone[0]), float(gone[1])
        while freed < need and time.monotonic() - started < time_budget:
            rows = self._db.execute(_LEAST_NEEDED, {"now": now(), "recent": recent, "batch": 500}).fetchall()
            if not rows:
                finished = True                    # nothing left that may be forgotten
                break
            take = []
            for row_id, nbytes in rows:
                take.append(int(row_id))
                freed += float(nbytes or 0)
                if freed >= need:
                    break
            with self._db:
                self._db.execute(f"DELETE FROM events WHERE id IN ({','.join('?' * len(take))})", take)
            forgot["events"] += len(take)
        finished = finished or freed >= need
        if forgot["events"] or forgot["memories"]:
            self._reclaim()
        after = self.brain_bytes()
        if finished:
            self._after_pass = after               # done (or nothing more to forget): wait for new growth
        if forgot["events"] or forgot["memories"]:
            self._set_meta("tidy.last", json.dumps({"ts": now(), **forgot, "before": before, "after": after}))
            log.info("memory: forgot %d events and %d memories to stay under %s (%s -> %s)", forgot["events"],
                     forgot["memories"], human_bytes(self._max_bytes), human_bytes(before), human_bytes(after))
        return {**forgot, "before": before, "after": after}

    def _reclaim(self) -> None:
        """Give the forgotten rows' room back: the full-text indexes drop their deleted entries (a bounded merge;
        all of them in a small brain), and a small brain is compacted."""
        small = self._db_bytes() <= VACUUM_UP_TO
        with self._db:
            for fts in ("events_fts", "memories_fts"):
                if small:
                    self._db.execute(f"INSERT INTO {fts}({fts}) VALUES ('optimize')")
                else:
                    self._db.execute(f"INSERT INTO {fts}({fts}, rank) VALUES ('merge', 500)")
        if small:
            self._db.execute("VACUUM")

    def last_tidy(self) -> Optional[dict]:
        """The last pass that forgot something: ``{"ts", "events", "memories", "before", "after"}``."""
        try:
            value = json.loads(self._meta("tidy.last") or "null")
        except ValueError:
            return None
        return value if isinstance(value, dict) else None

    # -- forgetting ---------------------------------------------------------------------------
    def forget_conversation(self, conversation_id: str) -> tuple[int, int]:
        """Delete a conversation's events and the memories that came *only* from them.

        Returns ``(events_removed, memories_removed)``. Memories that also have other sources keep
        those sources and stay."""
        if not conversation_id:
            return 0, 0
        with self._db:
            orphaned = [r[0] for r in self._db.execute(
                "SELECT ms.memory_id FROM memory_sources ms JOIN events e ON e.id = ms.event_id "
                "GROUP BY ms.memory_id "
                "HAVING SUM(e.conversation_id = ?) = COUNT(*)", (conversation_id,))]
            if orphaned:
                marks = ",".join("?" * len(orphaned))      # what a conclusion from this chat had replaced holds again
                self._db.execute("UPDATE memories SET status = 'accepted' WHERE status = 'superseded' AND id IN (SELECT supersedes FROM memories "
                                 f"WHERE id IN ({marks}) AND origin = 'concluded' AND status = 'accepted')", orphaned)
                self._db.execute(f"DELETE FROM memories WHERE id IN ({','.join('?' * len(orphaned))})", orphaned)
            # the pages of the diary that tell of it; the keeper writes those days again from what is left of them
            days = {moment.date().isoformat() for r in self._db.execute("SELECT DISTINCT ts FROM events WHERE conversation_id = ?", (conversation_id,)) if (moment := clock.parsed(r[0]))}
            self._db.executemany("DELETE FROM diary WHERE day = ? AND text <> ''", [(d,) for d in days])
            cur = self._db.execute("DELETE FROM events WHERE conversation_id = ?", (conversation_id,))
        self.on_change()
        return cur.rowcount, len(orphaned)

    # -- one-time import --------------------------------------------------------------------
    def import_existing(self, conversations, tasks) -> dict:
        """Copy conversations and tasks recorded before the memory store existed (once)."""
        if self._meta("import.v1"):
            return {"conversations": 0, "events": 0, "skipped": True}
        imported_conversations = imported_events = 0
        private = set()
        for item in conversations.list():
            conv = conversations.load(item["id"])
            if conv is None:
                continue
            if conv.private:                       # off the record: not a word of it, nor of its browser tasks
                private.add(conv.id)
                continue
            imported_conversations += 1
            for message in conv.messages:
                if self.record_message(message, conv.id, source="import"):
                    imported_events += 1
        for task in reversed(tasks.recent(10_000)):
            if task.get("conversation_id") in private:
                continue
            imported_events += len(self.record_task(task, source="import"))
        self._set_meta("import.v1", now())
        log.info("memory: imported %d conversations, %d events", imported_conversations, imported_events)
        return {"conversations": imported_conversations, "events": imported_events, "skipped": False}

    def stats(self) -> dict:
        one = lambda sql: self._db.execute(sql).fetchone()[0]  # noqa: E731
        return {"events": one("SELECT COUNT(*) FROM events"),
                "memories": one("SELECT COUNT(*) FROM memories"),
                "accepted_memories": one("SELECT COUNT(*) FROM memories WHERE status = 'accepted'"),
                "first_event": one("SELECT MIN(ts) FROM events"), "last_event": one("SELECT MAX(ts) FROM events"),
                "schema": self.schema_version, "path": str(self.path),
                "bytes": self.brain_bytes(), "max_bytes": self._max_bytes}
