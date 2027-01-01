"""The vault's folder: the only place where its files are read and written.

A path is always relative to the vault and can never leave it (no "..", no drive, no link that leads outside, nothing hidden).
A write replaces the file in one step, refuses when the file is not the one that was read (``Conflict``), and keeps the version
it replaces in Arnold's data folder. Deleting moves to ``.trash`` inside the vault, as Obsidian does.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator, Optional

from ..core.config import patient

TRASH = ".trash"
PICTURES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")
MAX_NOTE = 4 * 1024 * 1024
KEEP = 30                                               # earlier versions kept of each note
_BAD = re.compile(r'[<>:"|?*\\\x00-\x1f]')
_RESERVED = re.compile(r"^(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$)", re.I)


class VaultError(Exception):
    """Said to the user as it is."""


class Conflict(VaultError):
    def __init__(self, current: "Text") -> None:
        super().__init__("The note was changed somewhere else since it was opened.")
        self.current = current


@dataclass(frozen=True)
class Text:
    text: str                                           # with "\n" only
    digest: str = ""
    crlf: bool = False
    encoding: str = "utf-8"

    def raw(self, text: str) -> bytes:
        """``text`` as this file writes its lines and letters."""
        text = text.replace("\r\n", "\n")
        return (text.replace("\n", "\r\n") if self.crlf else text).encode(self.encoding)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()[:24]


def decode(raw: bytes) -> Text:
    encoding = "utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8"
    try:
        text = raw.decode(encoding)
    except UnicodeDecodeError:
        encoding = "latin-1"                            # every byte survives a save
        text = raw.decode(encoding)
    return Text(text.replace("\r\n", "\n"), digest(raw), b"\r\n" in raw, encoding)


def clean(rel: str) -> str:
    """A path inside the vault as it is kept everywhere: "folder/Note.md". Raises for anything that could leave it."""
    rel = str(rel).replace("\\", "/").strip()
    parts = rel.split("/")
    if not rel or rel.startswith("/") or any(p in ("", ".", "..") or p.startswith(".") or p != p.strip() or p.endswith(".") or _BAD.search(p) or _RESERVED.match(p) for p in parts):
        raise VaultError("This name cannot be used for a file in the vault.")
    return rel


def _patient(do: Callable):
    try:
        return patient(do)
    except PermissionError:
        raise VaultError("Another program is holding this file. Nothing was changed; try again in a moment.") from None


class Files:
    def __init__(self, root: Path, history: Optional[Path] = None) -> None:
        self.root = Path(root).resolve()
        self.history_dir = Path(history) if history else None
        self.lock = threading.RLock()

    # -- paths --------------------------------------------------------------------------------------------------
    def full(self, rel: str) -> Path:
        path = self.root / clean(rel)
        if not path.resolve().is_relative_to(self.root):
            raise VaultError("This path leads out of the vault.")
        return path

    def note_path(self, rel: str) -> Path:
        path = self.full(rel)
        if path.suffix.lower() != ".md":
            raise VaultError("Only Markdown notes can be opened here.")
        return path

    def exists(self, rel: str) -> bool:
        try:
            return self.full(rel).exists()
        except VaultError:
            return False

    def walk(self) -> Iterator[tuple[str, Optional[os.stat_result]]]:
        """Every note as (path, its size and time), and every folder as (path, None). Hidden ones are left out."""
        stack = [""]
        while stack:
            folder = stack.pop()
            with os.scandir(self.root / folder) as found:
                for e in found:
                    rel = f"{folder}/{e.name}" if folder else e.name
                    if e.name.startswith(".") or e.is_symlink() or e.is_junction():
                        continue
                    if e.is_dir():
                        yield rel, None
                        stack.append(rel)
                    elif e.name.lower().endswith(".md"):
                        try:
                            yield rel, e.stat()
                        except FileNotFoundError:
                            pass

    # -- reading and writing ------------------------------------------------------------------------------------
    def read(self, rel: str) -> Text:
        path = self.note_path(rel)
        try:
            if path.stat().st_size > MAX_NOTE:
                raise VaultError("This note is larger than 4 MB; open it in another editor.")
            return decode(_patient(path.read_bytes))
        except FileNotFoundError:
            raise VaultError("This note does not exist any more.") from None

    def write(self, rel: str, text: str, expect: Optional[str], keep: bool = True) -> Text:
        """Write a note. ``expect``: the digest of the version it is based on; None: the note must not exist yet. ``keep``: the version before."""
        path = self.note_path(rel)
        with self.lock:
            old = self.read(rel) if path.exists() else None
            if old is None and expect:
                raise Conflict(Text("", ""))                      # deleted meanwhile: the caller decides
            if old is not None and old.digest != expect:
                raise Conflict(old)
            shape = old or Text("")
            try:
                raw = shape.raw(text)
            except UnicodeEncodeError:
                raw, shape = text.encode("utf-8"), Text("")
            if old is not None:
                if digest(raw) == old.digest:
                    return old
                if keep:
                    self._keep(rel, path)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f".{path.stem[:40]}.{os.getpid()}-{threading.get_ident()}.tmp")
            try:
                with open(tmp, "wb") as f:
                    f.write(raw)
                    f.flush()
                    os.fsync(f.fileno())
                _patient(lambda: os.replace(tmp, path))
            finally:
                tmp.unlink(missing_ok=True)
            return Text(text.replace("\r\n", "\n"), digest(raw), shape.crlf, shape.encoding)

    def make_folder(self, rel: str) -> None:
        path = self.full(rel)
        if path.exists():
            raise VaultError("There is already something with this name.")
        path.mkdir(parents=True)

    def move(self, rel: str, to: str) -> None:
        """Rename or move a note or a folder; never onto something that exists."""
        a, b = self.full(rel), self.full(to)
        if not a.exists():
            raise VaultError("This does not exist any more.")
        same = os.path.normcase(a) == os.path.normcase(b)          # only the size of letters changes
        if b.exists() and not same:
            raise VaultError("There is already something with this name.")
        if a.is_dir() and b.is_relative_to(a) and a != b:
            raise VaultError("A folder cannot be moved into itself.")
        with self.lock:
            b.parent.mkdir(parents=True, exist_ok=True)
            _patient(lambda: os.rename(a, b))

    def trash(self, rel: str) -> str:
        """Move to the vault's ``.trash``. Returns the name it has there."""
        path = self.full(rel)
        if not path.exists():
            raise VaultError("This does not exist any more.")
        with self.lock:
            folder = self.root / TRASH
            folder.mkdir(exist_ok=True)
            to, n = folder / path.name, 1
            while to.exists():
                n += 1
                to = folder / f"{path.stem} {n}{path.suffix}"
            _patient(lambda: shutil.move(str(path), str(to)))
        return to.name

    def picture(self, rel: str) -> Optional[Path]:
        """A picture file inside the vault that may be shown, or None."""
        try:
            path = self.full(rel)
        except VaultError:
            return None
        return path if path.suffix.lower() in PICTURES and path.is_file() and path.stat().st_size < 40 * 1024 * 1024 else None

    def add_picture(self, rel: str, data: bytes) -> bool:
        """A new picture file. True when it is there with these bytes, False when another one has the name: nothing is ever replaced."""
        path = self.full(rel)
        if path.suffix.lower() not in PICTURES:
            raise VaultError("Only pictures can be kept here.")
        with self.lock:
            if path.exists():
                return path.is_file() and path.stat().st_size == len(data) and digest(path.read_bytes()) == digest(data)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f".{path.stem[:40]}.{os.getpid()}-{threading.get_ident()}.tmp")
            try:
                tmp.write_bytes(data)
                _patient(lambda: os.rename(tmp, path))
            except OSError as exc:
                raise VaultError(f"The picture could not be kept in the vault ({type(exc).__name__}).") from None
            finally:
                tmp.unlink(missing_ok=True)
        return True

    # -- earlier versions ---------------------------------------------------------------------------------------
    def _shelf(self, rel: str) -> Optional[Path]:
        return self.history_dir / hashlib.sha256(clean(rel).lower().encode()).hexdigest()[:20] if self.history_dir else None

    def _keep(self, rel: str, path: Path) -> None:
        shelf = self._shelf(rel)
        if shelf is None:
            return
        shelf.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, shelf / f"{time.time_ns()}.md")
        for old in sorted(shelf.glob("*.md"))[:-KEEP]:
            old.unlink(missing_ok=True)

    def forget_versions(self, rel: str) -> None:
        """What is forgotten stands in no earlier version either."""
        for _when, file in self.versions(rel):
            file.unlink(missing_ok=True)

    def follow(self, rel: str, to: str) -> None:
        """The earlier versions of a note go with its new name."""
        a, b = self._shelf(rel), self._shelf(to)
        if a is not None and a != b and a.is_dir() and not b.exists():
            a.rename(b)

    def versions(self, rel: str) -> list[tuple[float, Path]]:
        """(when it was replaced, file) of the earlier versions, newest first."""
        shelf = self._shelf(rel)
        return [(int(p.stem) / 1e9, p) for p in sorted(shelf.glob("*.md"), reverse=True)] if shelf is not None and shelf.is_dir() else []
