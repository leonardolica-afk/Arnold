"""Arnold's own notes: what its memory holds, readable in the Library, in the folder ``Arnold`` of the vault.

The memory (``core/memory.py``) stays the truth: it knows who said what in which chat, and what was so before. These notes are its readable
side, one line a fact with its day, made by code and never by a model. Both follow each other. What Arnold learns, corrects or forgets is in
the notes a moment later. A line the owner changes changes the memory; one they take out is forgotten; one they add is learned. Each line ends
in a block mark (``^m12``, which Obsidian hides): that is how a line is known again when its words are others.

A few things must never happen, whatever a file synchroniser or a second computer does:
  forgetting because a file is gone     a note that was deleted as a whole is written again
  forgetting for another brain          the notes name the brain they belong to; lines of another one are learned, never counted as taken out
  losing the owner's words              text that is no line of Arnold's stays where it is, and a line just being typed waits until it is quiet
"""
from __future__ import annotations

import datetime as _dt
import json
import logging
import os
import re
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional

from PySide6.QtCore import QObject, QTimer, Signal

from ..core import learn, slots
from ..core.memory import holds_now
from . import gate
from .files import Conflict, VaultError
from .note import set_front, split_front

log = logging.getLogger(__name__)

FOLDER, FRONT = "Arnold", "What Arnold knows"
SOON_MS, SETTLE_MS = 700, 12_000                         # after the memory changed; after somebody else wrote into a note
LINES, NEAR = "What I know", "Belongs to"
OPEN_DAYS = 60                                           # what was left open longer ago is no news any more
FAVORITES, TASTES, PEOPLE, WORK, WAYS, OPEN, OTHER = "favorites", "tastes", "people", "work", "ways", "open", "other"
NAMES = {FAVORITES: "Favorites", TASTES: "Hobbies and tastes", PEOPLE: "People and home", WORK: "Work and projects", WAYS: "How things should be done", OPEN: "Still open", OTHER: "Other things"}
YOURS = {FAVORITES: "My favorites", TASTES: "My hobbies and tastes", PEOPLE: "My people and home", WORK: "My work and projects", WAYS: "How I like things done", OTHER: "More about me"}      # a new note it offers to make for the owner
ABOUT = {
    FAVORITES: "One favorite a line.", TASTES: "What you like, do for fun, and would rather not.", PEOPLE: "You, those around you, and where you live.", WORK: "What you work on.",
    WAYS: "How you want me to do things. I follow these in every conversation.", OPEN: "What you still wanted to do or find out. Take a line out when it is settled.", OTHER: "What fits nowhere else."}
RULES = "I keep this note. Change a line and I know it so; take one out and I forget it; add one and I learn it."


def path_of(subject: str) -> str:
    return f"{FOLDER}/{NAMES[subject]}.md"


FRONT_PATH = f"{FOLDER}/{FRONT}.md"
PATHS = {path_of(s): s for s in NAMES}

_U = r"^(?:the user|o usu[a\u00e1]rio|a usu[a\u00e1]ria)"
_WANTS = re.compile(rf"{_U} (?:\w+ )?(?:wants|prefers|expects|asks|decided|quer|prefere)\b.*\b(?:arnold(?!['\u2019]s)|repl(?:y|ies)|answers?|language|conversations?|respostas?|idioma)\b", re.I)
_OF_ARNOLD = re.compile(r"\b(?:arnold['\u2019]s (?!repl|answer)|d[oe] arnold\b|(?:core|engine|simulations?|library|visuals?|app|mem[o\u00f3]ria|memory)\b)", re.I)      # how it is built, not how it is to talk
_PEOPLE = re.compile(rf"{_U}(?:'s|\u2019s) (?!hobb)|{_U} (?:lives?|moved|has (?:an? |two |three |\w+ )?(?:\w+ )?(?:sons?|daughters?|kids?|child|children|dogs?|cats?|brothers?|sisters?|wife|husband|partner)|is (?:allergic|married|from|\d+)|"
                     r"wants to be called|mora|tem (?:\w+ )?(?:filh|irm|cachorr|gat)|quer ser chamado|tem alergia)\b|^o nome do usu", re.I)
_WORK = re.compile(rf"{_U} (?:\w+ )?(?:works?|worked|trabalha|is (?:an? )?(?:\w+ )?(?:building|developing|working|writing|making|studying|learning|teaching|designing|preparing|creating|planning|designer|developer|engineer|teacher|student|artist|\w+ist)|"
                   r"wants (?=.*\b(?:arnold|simulations?|engine|app)\b)|runs?|owns?|founded|studies|estuda|desenvolve|cria|est[a\u00e1] (?:fazendo|criando|desenvolvendo|construindo|estudando)|decided|plans?)\b|\b(?:project|projeto|client|cliente|company|empresa|career|carreira|portfolio)\b", re.I)
_TASTES = re.compile(rf"{_U} (?:\w+ )?(?:likes?|loves?|enjoys?|dislikes?|hates?|does not like|prefers?|plays?|collects?|is interested in|se interessa|gosta|adora|ama|prefere|n[a\u00e3]o gosta|toca|joga|coleciona)\b|hobb|passatempo", re.I)


@dataclass(frozen=True)
class Known:
    """One thing that stands in a line."""
    mark: str                                            # "m12": a memory, "t4": something left open
    text: str                                            # as the memory holds it
    subject: str
    day: str = ""
    told: bool = True                                    # said outright, not concluded

    @property
    def words(self) -> str:
        return shown(self.text)

    @property
    def line(self) -> str:
        how = f"{'told' if self.told else 'from what you said'}{f', {self.day}' if self.day else ''}"
        return f"- {self.words} *({how})* ^{self.mark}"


def subject(kind: str, text: str) -> str:
    """The note a fact belongs to."""
    place = slots.slot(text)
    if kind == "procedural" or _WANTS.search(text) and not _OF_ARNOLD.search(text):
        return WAYS
    if place is not None and place.kind == "favorite":
        return FAVORITES
    for pattern, where in ((_PEOPLE, PEOPLE), (_TASTES, TASTES), (_WORK, WORK)):
        if pattern.search(text):
            return where
    return OTHER


def _up(text: str) -> str:
    return text[:1].upper() + text[1:]


def shown(text: str) -> str:
    """A fact as its line says it: "The user's favorite fruit is quinces." as "Favorite fruit: quinces"."""
    text = " ".join(holds_now(text).split())
    m = re.match(r"(?i)the user(?:'s|\u2019s) ([^:]{2,48}?) (?:is|are) (.+?)\.?$", text)
    if m is not None and not re.match(r"(?i)called ", m[2]):
        return f"{_up(m[1])}: {m[2]}"
    m = re.match(r"(?i)(?:the user(?:'s|\u2019s) ([^:]{2,48}): (.+?)|[oa] (.{2,40}?) d[oa] usu[a\u00e1]ri[oa] (?:[e\u00e9]|s[a\u00e3]o) (.+?))\.?$", text)
    if m is not None:
        return f"{_up(m[1] or m[3])}: {m[2] or m[4]}"
    m = re.match(rf"{_U} ", text, re.I)
    return _up(text[m.end():]) if m is not None else text


def meant(words: str, before: str = "", kind: str = "semantic") -> str:
    """A line the owner wrote or changed as a fact again. ``before``: what it was, for the language and the form."""
    words = " ".join(words.split()).strip()
    if kind == "procedural":
        return words if words.endswith((".", "!")) else words + "."
    if re.match(rf"{_U}\b", words, re.I):
        return words if words.endswith((".", "!")) else words + "."
    pair, was = re.match(r"([^:.]{2,48}): (.+)$", words), re.match(r"([^:.]{2,48}): (.+)$", shown(before)) if before else None
    if pair is not None and was is not None and pair[1].lower() == was[1].lower() and was[2] in holds_now(before):
        head, _, tail = holds_now(before).rpartition(was[2])
        return f"{head}{pair[2].rstrip('.')}{tail}"      # only the answer is another: the sentence stays
    low = lambda t: t if re.match(r"[A-Z\u00c0-\u00dc]{2}|I\b", t) else t[:1].lower() + t[1:]  # noqa: E731
    if pair is not None:
        said = f"The user's {low(pair[1])} {'are' if re.search(r'[^s]s$', pair[1]) else 'is'} {pair[2]}"
    elif re.match(r"(?i)o usu|a usu", before):
        said = f"O usu\u00e1rio {low(words)}"
    elif re.match(r"(?i)(?:\w+ly )?(?:is|has|was|does|can|goes|\w+(?<!s)s)\b", words) or re.match(rf"{_U} ", before, re.I):
        said = f"The user {low(words)}"
    else:
        said = words
    return said if said.endswith((".", "!")) else said + "."


# -- a note as rows ----------------------------------------------------------------------------------------------------
_ROW = re.compile(r"^(?P<bullet>\s*[-*+]\s+)(?P<words>.*?)(?:\s+\^(?P<mark>[mt]\d+))?\s*$")
_HEAD = re.compile(r"^#{1,6}\s+(.+?)\s*$")


@dataclass
class Rows:
    marked: dict[str, str] = field(default_factory=dict)             # mark -> its words, without the day
    new: list[tuple[int, str]] = field(default_factory=list)         # (row, words) of lines the owner added


def _only_link(words: str) -> bool:
    return re.fullmatch(r"(?:\[\[[^\]]*\]\]|\[[^\]]*\]\([^)]*\))\W*", words) is not None


def read(text: str) -> Rows:
    """Arnold's lines in a note, wherever they stand, and what was added under its heading."""
    out, here = Rows(), False
    for n, row in enumerate(text.split("\n")):
        head = _HEAD.match(row)
        if head is not None:
            here = head[1] == LINES
            continue
        m = _ROW.match(row)
        if m is None:
            continue
        words = gate.plain(m["words"])
        if m["mark"]:
            out.marked[m["mark"]] = words
        elif here and len(words) >= 3 and not _only_link(words):
            out.new.append((n, words))
    return out


def skeleton(name: str) -> str:
    about = next((ABOUT[s] for s, n in NAMES.items() if n == name), "")
    return f"---\ntype: memory\nauthor: arnold\nkeeper: arnold\ntags: [arnold, memory]\n---\n\n# {name}\n\n{about} {RULES}\n\n## {LINES}\n"


def written(text: str, wanted: list[Known], base: dict[str, str]) -> str:
    """The note with these lines. ``base``: what each line said when Arnold last wrote it. A row with other words is being changed by the owner,
    and a row that is missing was taken out by them: neither is touched here (``OwnNotes.take_in`` hears them first)."""
    by_mark, rows, out, have = {k.mark: k for k in wanted}, text.rstrip("\n").split("\n"), [], set()
    for row in rows:
        m = _ROW.match(row)
        mark = m["mark"] if m is not None else None
        if not mark:
            out.append(row)
            continue
        have.add(mark)
        words, known = gate.plain(m["words"]), by_mark.get(mark)
        if mark in base and words != base[mark]:
            out.append(row)
        elif known is None:
            if mark not in base:
                out.append(row)
        else:
            out.append(row if words == known.words else m["bullet"] + known.line.removeprefix("- "))
    fresh = [k.line for k in wanted if k.mark not in have and k.mark not in base]
    if fresh:
        at = next((i for i, r in enumerate(out) if (h := _HEAD.match(r)) and h[1] == LINES), None)
        if at is None:
            out += ["", f"## {LINES}"]
            at = len(out) - 1
        end = next((i for i in range(at + 1, len(out)) if _HEAD.match(out[i])), len(out))
        while end > at + 1 and not out[end - 1].strip():
            end -= 1
        out[end:end] = fresh
    return "\n".join(out) + "\n"


def with_part(text: str, heading: str, lines: list[str]) -> str:
    """The note with a part of links that Arnold keeps, at its end; none when there are none."""
    rows = text.rstrip("\n").split("\n")
    at = next((i for i, r in enumerate(rows) if (h := _HEAD.match(r)) and h[1] == heading), None)
    if at is not None:
        end = next((i for i in range(at + 1, len(rows)) if _HEAD.match(rows[i])), len(rows))
        rest = [r for r in rows[at + 1:end] if r.strip() and not re.match(r"\s*[-*+]\s+\[\[", r)]      # (what the owner wrote between them)
        rows[at:end] = ([rows[at], *lines, *rest, ""] if lines or rest else [])
        return "\n".join(rows).rstrip("\n") + "\n"
    return "\n".join(rows) + (f"\n\n## {heading}\n" + "\n".join(lines) if lines else "") + "\n"


def front_page(counts: dict[str, int], home: str, more: Iterable[str] = ()) -> str:
    """The first page: every note of Arnold's, and the way to the owner's own."""
    what = "\n".join(f"- [[{path_of(s)[:-3]}|{NAMES[s]}]]: {n} {'line' if n == 1 else 'lines'}" for s, n in counts.items() if n)
    other = "\n".join(f"- [[{p[:-3]}|{p.rsplit('/', 1)[-1][:-3]}]]" for p in more)
    return ("---\ntype: memory\nauthor: arnold\nkeeper: arnold\ntags: [arnold, memory]\n---\n\n" + f"# {FRONT}\n\n"
            "What I learned from our conversations, sorted by subject. I write only in this folder by myself. Your own notes stay yours: I ask before I change one, or make a new one for you.\n\n"
            f"## My notes\n{what or 'Nothing yet. Tell me something about you.'}\n" + (f"\n## Also from me\n{other}\n" if other else "") + (f"\n## Your notes\n- {home}\n" if home else ""))


def link(index, path: str) -> str:
    """A link Obsidian follows too: by name where the name is enough."""
    name = path.rsplit("/", 1)[-1].removesuffix(".md")
    return f"[[{name}]]" if index.resolve(name) == path else f"[[{path.removesuffix('.md')}|{name}]]"


# -- keeping both in step ----------------------------------------------------------------------------------------------
class OwnNotes(QObject):
    """Everything here runs in the window's thread: the memory's database belongs to it, and the notes are few and small."""

    took = Signal(int, int, int)                         # lines the owner added, changed, took out

    def __init__(self, config, memory, knowledge, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.config, self.memory, self.k = config, memory, knowledge
        self._near: dict[str, str] = {}                  # fact -> the owner's note it belongs to
        self._notes_then = -1
        self._busy = False
        self._soon, self._settle = QTimer(self), QTimer(self)
        for timer, ms, do in ((self._soon, SOON_MS, self.write_out), (self._settle, SETTLE_MS, self.sync)):
            timer.setSingleShot(True)
            timer.setInterval(ms)
            timer.timeout.connect(do)
        memory.on_change = self._memory_changed
        knowledge.changed.connect(self._notes_changed)

    def stop(self) -> None:
        """Arnold closes: what was learned a second ago is still written."""
        if self._soon.isActive():
            self.write_out()
        self._soon.stop()
        self._settle.stop()

    @property
    def on(self) -> bool:
        index = self.k.index
        return bool(self.config.get("knowledge.own", True)) and index is not None and index.loaded

    def _memory_changed(self) -> None:
        if not self._busy:
            self._soon.start()

    def _notes_changed(self, what) -> None:
        if self._busy or not self.on:
            return
        mine = [p for p in [*what.added, *what.changed, *what.removed, *(x for pair in what.renamed for x in pair)] if p.startswith(FOLDER + "/")]
        if mine or what.folders:                         # (a vault that was just opened says so by its folders)
            self._settle.start()

    # -- what was last written ----------------------------------------------------------------------------------------------
    def _state(self) -> tuple[dict[str, str], dict[str, str]]:
        """(what each line said when it was last written, the note it stands in); empty for another vault."""
        try:
            data = json.loads((self.k.data / "own.json").read_text(encoding="utf-8"))
            if data["root"] == str(self.k.files.root):
                return dict(data["lines"]), dict(data["where"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
        return {}, {}

    def _keep(self, lines: dict[str, str], where: dict[str, str]) -> None:
        self.k.data.mkdir(parents=True, exist_ok=True)
        tmp = self.k.data / "own.tmp"
        tmp.write_text(json.dumps({"root": str(self.k.files.root), "lines": lines, "where": {m: p for m, p in where.items() if m in lines}}, ensure_ascii=False, indent=0), encoding="utf-8")
        os.replace(tmp, self.k.data / "own.json")

    # -- both ways ------------------------------------------------------------------------------------------------------------
    def sync(self) -> None:
        """What the owner did to the notes first, then what the memory has."""
        if self.on:
            self._guarded(self.take_in)
            self.write_out()

    def write_out(self) -> None:
        if self.on:
            self._guarded(self._write)

    def _guarded(self, do: Callable[[], None]) -> None:
        if self._busy:
            return
        self._busy = True
        try:
            do()
        except Conflict:
            self._settle.start()                         # somebody writes there at this moment
        except VaultError as exc:
            log.info("Arnold's notes wait: %s", exc)
            self._settle.start()
        except Exception:  # noqa: BLE001 - a closed vault or memory: the notes are made again at the next start
            log.exception("Arnold's notes could not be kept")
        finally:
            self._busy = False

    def known(self) -> list[Known]:
        out = []
        for m in self.memory.memories(("accepted",), 2000):
            if m["kind"] != "episodic":
                day = learn._told_on(self.memory, m)[:10]
                out.append(Known(f"m{m['id']}", m["text"], subject(m["kind"], holds_now(m["text"])), day, m["origin"] != "concluded"))
        since = (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(days=OPEN_DAYS)).isoformat(timespec="seconds")
        out += [Known(f"t{t['id']}", t["text"], OPEN, str(t["ts"])[:10], False) for t in self.memory.threads(since) if not gate._PASSING.search(t["text"])]
        return sorted(out, key=lambda k: (k.day, int(k.mark[1:])))

    def _here(self) -> dict[str, object]:
        """Arnold's notes that are there and whole, by path. One whose front was lost is not read: half a file says nothing about what was taken out."""
        out = {}
        for path in PATHS:
            if self.k.files.exists(path):
                text = self.k.read(path)
                if str(split_front(text.text)[0].get("keeper") or "").lower() == "arnold":
                    out[path] = text
        return out

    def _ours(self, text: str) -> bool:
        """After a new start with an empty memory, or beside a second computer, the numbers in a note mean something else."""
        brain = self.memory.brain_id()
        return str(split_front(text)[0].get("brain") or brain) == brain

    def take_in(self) -> None:
        here, (base, where), known = self._here(), self._state(), {k.mark: k for k in self.known()}
        found = {path: read(text.text) for path, text in here.items()}
        ours = {path for path, text in here.items() if self._ours(text.text)}
        everywhere = {mark for path in ours for mark in found[path].marked}
        added = changed = gone = 0
        for mark in [m for m in base if m in known and m not in everywhere and where.get(m) in ours]:
            self._forget(mark)
            del base[mark]
            gone += 1
        for path in sorted(ours):
            for mark, words in found[path].marked.items():
                if words and mark in base and mark in known and words not in (base[mark], known[mark].words):
                    changed += self._change(known[mark], words, PATHS[path])
                    base[mark] = words
        for path in sorted(found):
            if PATHS[path] == OPEN or path in ours and not found[path].new:
                continue
            text, n = self._learn_lines(here[path].text, PATHS[path], path in ours)
            added += n
            if text != here[path].text:
                self.k.write(path, text, here[path].digest, False)
                base.update({m: w for m, w in read(text).marked.items() if m not in base})
                where.update({m: path for m in read(text).marked})
        self._keep(base, where)
        if added or changed or gone:
            log.info("the owner changed Arnold's notes: %d added, %d changed, %d taken out", added, changed, gone)
            self.took.emit(added, changed, gone)

    def _forget(self, mark: str) -> None:
        if mark[0] == "t":
            self.memory.close_thread(int(mark[1:]))
        else:
            self.memory.set_memory_status(int(mark[1:]), "rejected")

    def _change(self, k: Known, words: str, where: str) -> bool:
        if k.mark[0] == "t" or gate.sensitive(words) == gate.REFUSED:
            return False                                 # (a password is not learned from a note either)
        self.memory.edit_memory(int(k.mark[1:]), meant(words, k.text, "procedural" if where == WAYS else "semantic"))
        return True

    def _learn_lines(self, text: str, where: str, own: bool) -> tuple[str, int]:
        """Lines without a number become memories and get one. ``own``: False when the note belongs to another brain: none of its numbers counts."""
        rows, n, kind = text.split("\n"), 0, "procedural" if where == WAYS else "semantic"
        fresh = dict(read(text).new)
        if not own:
            for i, row in enumerate(rows):
                m = _ROW.match(row)
                if m is not None and m["mark"]:
                    rows[i], fresh[i] = re.sub(r"\s+\^[mt]\d+\s*$", "", row), gate.plain(m["words"])
        for i, words in sorted(fresh.items()):
            statement = meant(words, kind=kind)
            if gate.sensitive(statement) == gate.REFUSED:
                continue                                 # (a password is not learned from a note either)
            ident, new = learn.keep(self.memory, statement, kind)
            n += new
            rows[i] = _ROW.match(rows[i])["bullet"] + Known(f"m{ident}", statement, where, _dt.date.today().isoformat()).line.removeprefix("- ")
        text = "\n".join(rows)
        return (text if own else set_front(text, "brain", self.memory.brain_id())), n

    # -- from the memory into the notes ------------------------------------------------------------------------------------------
    def _write(self) -> None:
        index, here, (base, _where), known = self.k.index, self._here(), self._state(), self.known()
        found = {path: read(t.text).marked for path, t in here.items()}
        stands = {mark: path for path, marked in found.items() for mark in marked}
        by_path: dict[str, list[Known]] = {path: [] for path in PATHS}
        for k in known:
            path = stands.get(k.mark) or path_of(k.subject)            # (where the owner moved it, there it stays)
            if path not in here:
                base.pop(k.mark, None)                                 # its note is gone: it is written again
            by_path[path].append(k)
        lines, where, forgot = {}, {}, []
        for path, mine in by_path.items():
            old = here.get(path)
            if old is None and (not mine or self.k.files.exists(path)) or old is not None and not self._ours(old.text):
                continue                                               # (not whole, or another brain's: heard first, in ``sync``)
            text = written(old.text if old is not None else skeleton(NAMES[PATHS[path]]), mine, base)
            text = with_part(text, NEAR, [f"- {x}" for x in self._neighbours(mine)] if PATHS[path] != OPEN else [])
            left = read(text).marked
            if set(found.get(path, ())) - set(left):
                forgot.append(path)
            self._save(path, text, old)
            for k in mine:                                             # what the owner changed or took out, and was not heard yet, still waits
                lines[k.mark] = left[k.mark] if left.get(k.mark) == k.words else base.get(k.mark, k.words)
            lines.update({m: base[m] for m in left if m not in lines and m in base})
            where.update({m: path for m in (*left, *(k.mark for k in mine))})
        for path in forgot:                                            # what is forgotten does not stay in the earlier versions
            self.k.files.forget_versions(path)
        self._keep(lines, where)
        counts = {s: sum(where.get(m) == path_of(s) for m in lines) for s in NAMES}
        there = self.k.read(FRONT_PATH) if self.k.files.exists(FRONT_PATH) else None
        if any(counts.values()) or there is not None:
            more, home = sorted(p for p, n in list(index.notes.items()) if n.by_arnold and not n.kept)[:40], hub(index)
            self._save(FRONT_PATH, front_page(counts, link(index, home) if home else "", more), there)

    def _save(self, path: str, text: str, old) -> None:
        for key, value in (("brain", self.memory.brain_id()), ("confidence", "mixed" if "*(from what you said" in text else "confirmed")):
            if str(split_front(text)[0].get(key) or "") != value:
                text = set_front(text, key, value)
        day = str(split_front(old.text)[0].get("updated") or "") if old is not None else ""
        if old is not None and day and set_front(text, "updated", day) == old.text:
            return
        self.k.write(path, set_front(text, "updated", _dt.date.today().isoformat()), old.digest if old is not None else None, False)

    def _neighbours(self, mine: list[Known]) -> list[str]:
        """Links to the owner's notes that these lines are about, the most frequent first."""
        index = self.k.index
        if len(index.notes) != self._notes_then:
            self._near.clear()
            self._notes_then = len(index.notes)
        count: dict[str, int] = {}
        for k in mine:
            if k.text not in self._near:
                there = gate.place(index, holds_now(k.text))
                self._near[k.text] = there if there in index.notes and not index.notes[there].by_arnold else ""
            there = self._near[k.text]
            if there and there in index.notes:
                count[there] = count.get(there, 0) + 1
        return [link(index, p) for p in sorted(count, key=lambda p: (-count[p], p))[:6]]


def hub(index) -> str:
    """The owner's index note: one that says it is one, else the note with most links, if it leads to a good part of the vault; "" when there is none."""
    with index.lock:
        notes = {p: n for p, n in index.notes.items() if not n.by_arnold}
        out = {p: len([t for t in index.outgoing(p)[0] if t in notes]) for p in notes}
        best = max(notes, key=lambda p: (str(notes[p].front.get("type", "")).lower() in ("index", "moc", "map"), out[p], p), default="")
        return best if best and out[best] >= max(3, len(notes) // 3) else ""
