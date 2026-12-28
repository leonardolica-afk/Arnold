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
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, Signal

from ..core.background import run_in_background
from ..core.paths import data_dir, data_dir_is_default
from . import note as N
from .files import Files, Text, VaultError, clean
from .index import Changes, Hit, Index
from .watch import Watcher

log = logging.getLogger(__name__)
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
    _found = Signal(object)

    def __init__(self, config, parent: Optional[QObject] = None, data: Optional[Path] = None) -> None:
        super().__init__(parent)
        self.config, self.data = config, Path(data) if data else data_dir() / "knowledge"
        self.files: Optional[Files] = None
        self.index: Optional[Index] = None
        self.error = ""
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

    def write(self, rel: str, text: str, expect: Optional[str]) -> Text:
        """Save a note (raises ``Conflict`` when somebody else changed it since ``expect``)."""
        done = self._open_files().write(rel, text, expect)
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

    # -- what Arnold itself wrote, for the owner to check --------------------------------------------------------------
    def log_write(self, entry: dict) -> None:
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
