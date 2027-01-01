"""The knowledge vault for the rest of Arnold: opened once, kept in step with its folder, told to everybody through signals.

The watcher's thread compares the folder and reads what changed; the window only hears the result. What Arnold or its editor
writes goes through here, is known at once, and is told the same way (``changed``), so there is one path for all news.
"""
from __future__ import annotations

import datetime as _dt
import json
import logging
import os
import re
import threading
import uuid
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, Signal

from ..core import learn
from ..core.background import run_in_background
from ..core.paths import data_dir, data_dir_is_default
from . import gate, own, pictures
from . import note as N
from .files import Conflict, Files, Text, VaultError, clean
from .index import Changes, Hit, Index
from .watch import Watcher

log = logging.getLogger(__name__)
YOURS = {f"{name}.md" for name in own.YOURS.values()}
SUPPLIED = "Arnold_Personal_Knowledge_Vault"            # beside the program: used until another folder is chosen


def default_folder() -> Optional[Path]:
    """The supplied vault. Never for another data folder (tests, trials): those must not touch the real one."""
    folder = Path(__file__).resolve().parents[3] / SUPPLIED
    return folder if data_dir_is_default() and folder.is_dir() else None


class Saving:
    """A write under way in the background. ``result``: the new Text, or the VaultError that stopped it."""

    def __init__(self) -> None:
        self.done, self.result = threading.Event(), None


class Knowledge(QObject):
    changed = Signal(object)                            # Changes, whoever made them
    opened = Signal()                                   # another folder, or none
    proposals_changed = Signal()
    _found = Signal(object)

    def __init__(self, config, parent: Optional[QObject] = None, data: Optional[Path] = None) -> None:
        super().__init__(parent)
        self.config, self.data = config, Path(data) if data else data_dir() / "knowledge"
        self.files: Optional[Files] = None
        self.index: Optional[Index] = None
        self.error = ""
        self._waiting: Optional[dict] = None
        self._watcher: Optional[Watcher] = None
        self._log_lock, self._fresh = threading.Lock(), False
        self._found.connect(self.changed)               # from the watcher's thread into the window's

    # -- the folder -----------------------------------------------------------------------------------------------
    @property
    def ready(self) -> bool:
        return self.index is not None

    @property
    def folder(self) -> Optional[Path]:
        chosen = str(self.config.get("knowledge.path", "") or "")
        return Path(chosen) if chosen else default_folder()

    def start(self) -> bool:
        """Open the folder and watch it. The first comparison runs in the watcher's thread; the last known state shows at once."""
        self.stop()
        folder, self.error = self.folder, ""
        if folder is None or not folder.is_dir():
            self.error = "" if folder is None else "The chosen folder cannot be found."
            self.opened.emit()
            return False
        try:
            self.files = Files(folder, self.data / "history")
            self.index = Index(self.files, self.data / "index.db")
        except OSError as exc:
            log.warning("the knowledge folder could not be opened: %s", type(exc).__name__)
            self.files = self.index = None
            self.error = "The chosen folder could not be opened."
            self.opened.emit()
            return False
        self._fresh = True
        self._watcher = Watcher(folder, self._compare)
        self._watcher.start()
        self.opened.emit()
        return True

    def choose(self, folder: str) -> bool:
        self.config.set("knowledge.path", str(folder))
        return self.start()

    def stop(self) -> None:
        watcher, index = self._watcher, self.index
        self._watcher = self.files = self.index = None
        if watcher is not None:
            watcher.stop()
        if index is not None:
            index.close()

    def _compare(self) -> None:
        index = self.index
        if index is None:
            return
        if self._fresh:                                  # the last known state first, then what is new
            index.load()
            self._fresh = False
            self._tell(Changes(folders=True))
        found = index.sync()
        for a, b in found.renamed:
            index.files.follow(a, b)
        if found:
            self._tell(found)

    def _tell(self, found: Changes) -> None:
        try:
            self._found.emit(found)
        except RuntimeError:                             # Arnold is closing
            pass

    # -- reading --------------------------------------------------------------------------------------------------
    def note(self, rel: str) -> Optional[N.Note]:
        return self.index.notes.get(rel) if self.index is not None else None

    def read(self, rel: str) -> Text:
        return self._open_files().read(rel)

    def search(self, text: str, limit: int = 40) -> list[Hit]:
        return self.index.search(text, limit) if self.index is not None else []

    def _open_files(self) -> Files:
        if self.files is None:
            raise VaultError("No knowledge folder is open.")
        return self.files

    # -- writing --------------------------------------------------------------------------------------------------
    def _told(self, **what) -> None:
        self.changed.emit(Changes(**what))

    def write(self, rel: str, text: str, expect: Optional[str], keep: bool = True) -> Text:
        """Save a note (raises ``Conflict`` when somebody else changed it since ``expect``). ``keep``: the version before stays among the earlier ones."""
        done = self._open_files().write(rel, text, expect, keep)
        self.index.touch(rel)
        self._told(**{"added" if expect is None else "changed": [rel]})
        return done

    def write_later(self, rel: str, text: str, expect: str, then) -> Saving:
        """The same off the window's thread; ``then(saving)`` in it. ``saving.done.wait()`` for who cannot wait for that."""
        files, index, job = self._open_files(), self.index, Saving()

        def work() -> None:
            try:
                job.result = files.write(rel, text, expect)
                index.touch(rel)
            except VaultError as exc:
                job.result = exc
            except Exception as exc:  # noqa: BLE001 - the words are still in the editor: it says so
                log.exception("a note could not be saved")
                job.result = job.result or VaultError(f"The note could not be saved ({type(exc).__name__}).")
            job.done.set()

        def finish(_r) -> None:
            then(job)
            if isinstance(job.result, Text):
                self._told(changed=[rel])

        run_in_background(work, finish)
        return job

    def create(self, name: str, folder: str = "", text: Optional[str] = None) -> str:
        """A new note. Returns its path."""
        name = re.sub(r"\.md$", "", name.strip(), flags=re.I)
        rel = clean(f"{folder}/{name}.md" if folder else f"{name}.md")
        if self._open_files().exists(rel):
            raise VaultError("There is already a note with this name.")
        today = _dt.date.today().isoformat()
        self.write(rel, text if text is not None else f"---\ncreated: {today}\nupdated: {today}\ntags: []\n---\n\n# {rel.rsplit('/', 1)[-1][:-3]}\n\n", None)
        return rel

    def keep_picture(self, raw, name: str, note: str = "", caption: str = "", credit: str = "") -> str:
        """A picture (a file's bytes, or a ``QImage``) into the vault, made anew. Returns the words that show it in a note."""
        from ..visual.images import redraw

        done = redraw(raw)
        if done is None:
            raise VaultError("This is not a picture I can read.")
        rel = pictures.keep(self._open_files(), done[0], done[1], name, note)
        return pictures.words(rel, caption, credit)

    def add_pictures(self, path: str, found: list[tuple], source: str = "") -> int:
        """Pictures at the end of a note: (raw, name, caption, credit) each. Asked again of the note as it is when somebody changed
        it in between. Returns how many."""
        new = [self.keep_picture(raw, name, path, caption, credit) for raw, name, caption, credit in found]
        self.add_words(path, new)
        self.log_write({"note": path, "line": "; ".join(n for _r, n, _c, _k in found), "how": "picture", "source": source})
        return len(new)

    def picture_visual(self, found: list, title: str) -> Optional[dict]:
        """Pictures of the vault (``pictures.Picture``) as a visual for a reply and the stage. Not for the window's thread."""
        from ..visual import images
        from ..visual.spec import checked_proposal

        out = []
        for one in found[:4]:
            try:
                done = images.redraw(self.files.full(one.path).read_bytes(), images.MAX_SIDE)
            except (OSError, VaultError):
                continue
            info = images.put(done[0]) if done else None
            if info:
                name = one.note.rsplit("/", 1)[-1].removesuffix(".md")
                out.append(dict(info, caption=one.caption, credit=f"From your note {name}" if name else "From your notes"))
        return checked_proposal(images.image_spec(title, f"From your notes: {title}.", out, "Your notes")) if out else None

    def add_words(self, path: str, new: list[str]) -> None:
        """What shows a picture, at the end of a note."""
        for _try in range(4):
            old = self.read(path)
            text = old.text
            for one in new:
                text = pictures.append(text, one)
            try:
                self.write(path, text, old.digest)
                return
            except Conflict:
                continue
        raise VaultError("The note is being changed by another program. The picture is in the vault, but not in the note yet.")

    def make_folder(self, rel: str) -> None:
        self._open_files().make_folder(rel)
        self.index.folders.add(clean(rel))
        self._told(folders=True)

    def rename(self, rel: str, to: str) -> int:
        """Rename or move a note or a folder; links in other notes that named it by its old name follow. Returns how many
        notes were changed for that."""
        files, index = self._open_files(), self.index
        rel, to = clean(rel), clean(to)
        whole = files.full(rel).is_dir()
        moved = {p: to + p[len(rel):] for p in index.notes if p.startswith(rel + "/")} if whole else {rel: to}
        pointing: dict[str, list[tuple[N.Link, str]]] = {}
        for old, new in moved.items():
            for source, link in index.links_to(old):
                pointing.setdefault(source, []).append((link, old))
        files.move(rel, to)
        for old, new in moved.items():
            files.follow(old, new)
            index.touch(old)
            index.touch(new)
        if whole:
            index.folders = {to + f[len(rel):] if f == rel or f.startswith(rel + "/") else f for f in index.folders}
        edited = []
        for source, links in pointing.items():
            here = moved.get(source, source)
            stale = [(link, moved[old]) for link, old in links if index.resolve(link.target, here) != moved[old]]
            if stale and self._relink(here, stale):
                edited.append(here)
        self._told(renamed=list(moved.items()), changed=edited, folders=whole)
        return len(edited)

    def _relink(self, source: str, links: list[tuple[N.Link, str]]) -> bool:
        try:
            old = self.files.read(source)
            text = old.text
            for link, to in sorted(links, key=lambda x: -x[0].start):
                was = text[link.start:link.end]
                name = to.removesuffix(".md")
                new = name if "/" in link.target or self.index.resolve(name.rsplit("/", 1)[-1], source) != to else name.rsplit("/", 1)[-1]
                if not link.wiki:
                    new = os.path.relpath(to, source.rpartition("/")[0] or ".").replace("\\", "/").replace(" ", "%20")
                    target = link.target.replace(" ", "%20")
                    text = text[:link.start] + (was.replace(target, new, 1) if target in was else was.replace(link.target, new, 1)) + text[link.end:]
                else:
                    text = text[:link.start] + was.replace(link.target, new, 1) + text[link.end:]
            self.files.write(source, text, old.digest)
            self.index.touch(source)
            return True
        except VaultError as exc:
            log.warning("links in a note could not follow a rename: %s", exc)
            return False

    def delete(self, rel: str) -> str:
        """To the vault's trash. Returns the name it has there."""
        files, rel = self._open_files(), clean(rel)
        inside = [p for p in self.index.notes if p == rel or p.startswith(rel + "/")]
        whole = files.full(rel).is_dir()
        name = files.trash(rel)
        for p in inside:
            self.index.touch(p)
        self.index.folders = {f for f in self.index.folders if f != rel and not f.startswith(rel + "/")}
        self._told(removed=inside, folders=whole)
        return name

    # -- what Arnold would add -----------------------------------------------------------------------------------------
    def note_down(self, text: str, path: str, how: str, source: str = "", replace: str = "") -> str:
        """Write one statement into a note, under Arnold's heading, or in place of the line ``replace``. Asked again of the file as it
        is when somebody changed it in between. Returns the note."""
        line = gate.line_for(text, how)
        for _try in range(4):
            try:
                if self._open_files().exists(path):
                    old = self.read(path)
                    new = (gate.replace_line(old.text, replace, line) if replace else "") or gate.add_line(old.text, line)
                    self.write(path, new, old.digest)
                else:
                    path = gate.INBOX
                    if self._open_files().exists(path):
                        continue
                    self.write(path, gate.add_line(gate.inbox(), line), None)
                self.log_write({"note": path, "line": line, "how": how, "source": source, **({"instead_of": replace} if replace else {})})
                return path
            except Conflict:
                continue
        raise VaultError("The note is being changed by another program. Nothing was written; try again in a moment.")

    def _kept(self) -> dict:
        if self._waiting is None:
            try:
                self._waiting = json.loads((self.data / "proposals.json").read_text(encoding="utf-8"))
                assert isinstance(self._waiting["open"], list) and isinstance(self._waiting["no"], list)
            except (OSError, ValueError, KeyError, TypeError, AssertionError):
                self._waiting = {"open": [], "no": []}
        return self._waiting

    def _keep(self) -> None:
        self.data.mkdir(parents=True, exist_ok=True)
        tmp = self.data / "proposals.tmp"
        tmp.write_text(json.dumps(self._waiting, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.data / "proposals.json")
        self.proposals_changed.emit()

    def proposals(self) -> list[dict]:
        """What waits for the owner's word, newest first. It is not in the vault, and no mind is given it."""
        return list(reversed(self._kept()["open"]))

    def propose(self, found: "gate.Judgement", how: str, source: str = "") -> bool:
        kept, key = self._kept(), " ".join(sorted(learn._stems(found.text))) or found.text.lower()
        if key in kept["no"] or any(p["key"] == key for p in kept["open"]):
            return False                                 # said no once, or waiting already
        kept["open"].append({"id": uuid.uuid4().hex[:12], "key": key, "text": found.text, "note": found.path, "how": how, "verdict": found.verdict, "why": found.why,
                             "similar": [list(x) for x in found.similar], "source": source, "when": _dt.datetime.now().isoformat(timespec="minutes")})
        del kept["open"][:-200]
        self._keep()
        return True

    def propose_mend(self, statement: str, places: list, source: str = "") -> dict:
        """The owner said something new, and these lines of their notes still say the old (``mend.Place``). It waits like any suggestion; one yes changes all
        of them. Returns what the reply carries for its button."""
        kept, key = self._kept(), " ".join(sorted(learn._stems(statement))) or statement.lower()
        kept["open"] = [p for p in kept["open"] if p["key"] != key]
        rows = [[p.path, p.line, p.new] for p in places]
        entry = {"id": uuid.uuid4().hex[:12], "key": key, "text": statement, "note": rows[0][0], "how": gate.TOLD, "verdict": gate.MEND, "why": "", "similar": [r[:2] for r in rows], "places": rows,
                 "source": source, "when": _dt.datetime.now().isoformat(timespec="minutes")}
        kept["open"].append(entry)
        self._keep()
        return {"id": entry["id"], "places": rows}

    def mend(self, ident: str) -> list[str]:
        """The owner's yes to ``propose_mend``. Returns the notes that were changed; a line that is not there any more is left out, and what could not be
        written waits on."""
        kept = self._kept()
        p = next((x for x in kept["open"] if x["id"] == ident and x["verdict"] == gate.MEND), None)
        if p is None:
            raise VaultError("This suggestion is not there any more.")
        done, left = [], []
        for path, line, new in p["places"]:
            try:
                if self._mend_line(path, line, new):
                    done.append(path)
                    self.log_write({"note": path, "line": new, "how": gate.TOLD, "source": p["source"], "instead_of": line})
            except VaultError as exc:
                log.warning("a line in a note could not be corrected: %s", exc)
                left.append([path, line, new])
        if left:
            p.update(places=left, similar=[r[:2] for r in left], note=left[0][0])
        else:
            kept["open"].remove(p)
        self._keep()
        if not done and left:
            raise VaultError("The notes are held by another program. Nothing was changed; it waits under Knowledge, Review.")
        return list(dict.fromkeys(done))

    def _mend_line(self, path: str, line: str, new: str) -> bool:
        for _try in range(4):
            if not self._open_files().exists(path):
                return False
            old = self.read(path)
            text = gate.replace_line(old.text, line, new)
            if not text:
                return False
            try:
                self.write(path, text, old.digest)
                return True
            except Conflict:
                continue
        raise VaultError("The note is being changed by another program.")

    def consider(self, statements: list[str], how: str, source: str = "") -> int:
        """Statements from a conversation: those that are new, private or against the notes are proposed. Returns how many."""
        if self.index is None or not self.config.get("knowledge.suggest", True):
            return 0
        return self._offer([gate.judge(self.index, s, how) for s in statements], how, source)

    def _offer(self, judged: list, how: str, source: str) -> int:
        n = 0
        for j in judged:
            if j.verdict not in (gate.NEW, gate.SENSITIVE, gate.AGAINST):
                continue
            if j.verdict == gate.NEW and j.path == gate.INBOX and self.config.get("knowledge.own", True):
                if how != gate.INFERRED:
                    continue                             # it stands in Arnold's own notes; the owner is not asked about every word
                j.path = f"{own.YOURS[own.subject('semantic', j.text)]}.md"      # it came up again and again: a note of theirs, if they want one
            n += self.propose(j, how, source)
        return n

    def consider_later(self, statements: list[str], how: str, source: str, then) -> None:
        """The same with the reading off the window's thread; ``then(how many)`` when something was proposed."""
        index = self.index
        if index is None or not statements or not self.config.get("knowledge.suggest", True):
            return

        def done(judged: list) -> None:
            n = self._offer(judged, how, source) if self.index is index else 0
            if n:
                then(n)

        run_in_background(lambda: [gate.judge(index, s, how) for s in statements], done)

    def accept(self, ident: str, path: str = "", instead: bool = False) -> str:
        """The owner's yes. ``instead``: in place of the line it contradicts. Returns the note it went to."""
        kept = self._kept()
        p = next((x for x in kept["open"] if x["id"] == ident), None)
        if p is None:
            raise VaultError("This suggestion is not there any more.")
        if p["verdict"] == gate.MEND:
            return (self.mend(ident) or [p["note"]])[0]
        where, old = (p["similar"][0] if p["similar"] else ("", ""))
        to = where if instead else path or p["note"]
        if to in YOURS and not self._open_files().exists(to):
            self.create(to)                              # the yes to a new note
        done = self.note_down(p["text"], to, p["how"], p["source"], old if instead else "")
        kept["open"].remove(p)
        self._keep()
        return done

    def forget_source(self, conversation_id: str) -> int:
        """Drop what waits from one conversation, without a trace: it was deleted or taken off the record. Returns how many."""
        kept = self._kept()
        stay = [p for p in kept["open"] if not conversation_id or p.get("source") != conversation_id]
        gone = len(kept["open"]) - len(stay)
        if gone:
            kept["open"] = stay
            self._keep()
        return gone

    def dismiss(self, ident: str) -> None:
        kept = self._kept()
        p = next((x for x in kept["open"] if x["id"] == ident), None)
        if p is not None:
            kept["open"].remove(p)
            kept["no"] = (kept["no"] + [p["key"]])[-1000:]
            self._keep()

    def own_lines(self) -> dict[str, str]:
        """In which of Arnold's own notes each fact stands (``own.py``): {"m12": "Arnold/Favorites.md"}."""
        try:
            data = json.loads((self.data / "own.json").read_text(encoding="utf-8"))
            return dict(data["where"]) if self.files is not None and data["root"] == str(self.files.root) else {}
        except (OSError, ValueError, KeyError, TypeError):
            return {}

    # -- what Arnold itself wrote, for the owner to check --------------------------------------------------------------
    def log_write(self, entry: dict) -> None:
        entry = {"when": _dt.datetime.now().isoformat(timespec="seconds"), **entry}
        with self._log_lock:
            self.data.mkdir(parents=True, exist_ok=True)
            with open(self.data / "written.jsonl", "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def written(self, limit: int = 100) -> list[dict]:
        """What Arnold wrote into the vault, newest first."""
        try:
            lines = (self.data / "written.jsonl").read_text(encoding="utf-8").splitlines()[-limit:]
        except OSError:
            return []
        out = []
        for line in reversed(lines):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
        return out
