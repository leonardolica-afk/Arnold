"""The library of installed local models (``<data>/models.json``).

An entry is created only for a file that exists, starts with the GGUF magic
and whose header could be parsed; a download is registered only after the
helper verified its size (and SHA-256 when the hub publishes one). Each
entry is pinned: repository, *commit* revision and file name, plus the
absolute path inside the Hugging Face cache.

Writes are atomic. Missing files are flagged, never silently dropped.
"""
from __future__ import annotations

import datetime as _dt
import logging
import os
from pathlib import Path
from typing import Any, Optional

from PySide6.QtCore import QObject, Signal

from ..core.config import atomic_write_json, read_json
from ..core.paths import data_dir
from . import gguf
from .hub import is_auxiliary_gguf, is_split_part, parse_quant

log = logging.getLogger(__name__)

GGUF_FIELDS = ("architecture", "name", "size_label", "file_type", "parameters", "context_length", "n_layers",
               "n_heads", "n_kv_heads", "head_dim_k", "head_dim_v", "has_chat_template")


def make_key(repo_id: str, revision: str, filename: str, path: str = "") -> str:
    if repo_id and revision and filename:
        return f"{repo_id}@{revision}:{filename}"
    return f"file:{os.path.normcase(os.path.abspath(path))}"


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def default_hf_cache() -> Path:
    try:
        from huggingface_hub import constants

        return Path(constants.HF_HUB_CACHE)
    except Exception:  # pragma: no cover - huggingface_hub is a hard dependency
        home = os.environ.get("HF_HOME") or str(Path.home() / ".cache" / "huggingface")
        return Path(os.environ.get("HF_HUB_CACHE") or Path(home) / "hub")


def display_name(entry: dict) -> str:
    filename = entry.get("filename") or Path(entry.get("path", "")).name
    stem = filename[:-5] if filename.lower().endswith(".gguf") else filename
    return stem or entry.get("name") or "model"


class ModelRegistry(QObject):
    changed = Signal()

    def __init__(self, path: Optional[Path] = None, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.path = path or (data_dir() / "models.json")
        raw = read_json(self.path)
        items = raw.get("models") if isinstance(raw, dict) else None
        self._entries: dict[str, dict] = {}
        for item in items if isinstance(items, list) else []:
            if isinstance(item, dict) and all(item.get(k) and isinstance(item[k], str) for k in ("key", "path")):
                self._entries[item["key"]] = item
        self.refresh_presence(save=False)

    # -- persistence ----------------------------------------------------------
    def save(self) -> None:
        atomic_write_json(self.path, {"schema": 1, "models": list(self._entries.values())})

    def refresh_presence(self, save: bool = True) -> None:
        changed = False
        for entry in self._entries.values():
            missing = not Path(entry["path"]).is_file()
            if entry.get("missing", False) != missing:
                entry["missing"] = missing
                changed = True
        if changed and save:
            self.save()
            self.changed.emit()

    # -- queries -------------------------------------------------------------
    def entries(self) -> list[dict]:
        return sorted((dict(e) for e in self._entries.values()), key=lambda e: e.get("added", ""), reverse=True)

    def get(self, key: str) -> Optional[dict]:
        entry = self._entries.get(key)
        return dict(entry) if entry else None

    def find(self, repo_id: str, revision: str, filename: str) -> Optional[dict]:
        return self.get(make_key(repo_id, revision, filename))

    def by_path(self, path: str) -> Optional[dict]:
        target = os.path.normcase(os.path.abspath(path))
        for entry in self._entries.values():
            if os.path.normcase(os.path.abspath(entry["path"])) == target:
                return dict(entry)
        return None

    # -- mutation ------------------------------------------------------------
    def add(self, *, path: str, repo_id: str = "", revision: str = "", filename: str = "",
            size: Optional[int] = None, sha256: str = "", verified: bool = False, source: str = "download",
            summary: Optional[dict] = None, license: str = "") -> dict:
        p = Path(path)
        if not p.is_file():
            raise FileNotFoundError(path)
        if summary is None:
            summary = gguf.summarize(p)  # raises GGUFError for non-GGUF files
        existing = self.by_path(path)
        key = make_key(repo_id, revision, filename, path)
        if existing and existing["key"] != key:
            self._entries.pop(existing["key"], None)
        entry = {
            "key": key, "repo_id": repo_id, "revision": revision, "filename": filename or p.name,
            "path": str(p), "size": size if size is not None else p.stat().st_size, "sha256": sha256,
            "verified": bool(verified), "source": source, "license": license,
            "quant": (summary.get("file_type") or parse_quant(filename or p.name)),
            "added": (existing or {}).get("added") or _now(), "missing": False,
        }
        entry.update({field: summary.get(field) for field in GGUF_FIELDS})
        self._entries[key] = entry
        self.save()
        self.changed.emit()
        return dict(entry)

    def remove(self, key: str) -> Optional[dict]:
        entry = self._entries.pop(key, None)
        if entry is not None:
            self.save()
            self.changed.emit()
        return entry


def scan_hf_cache(cache_dir: Optional[Path] = None) -> list[dict]:
    """Complete single-file GGUF models already in the Hugging Face cache.

    Blocking (walks the cache and reads headers): run in the background.
    Partial downloads live as ``*.incomplete`` blobs and are never returned.
    """
    root = Path(cache_dir) if cache_dir else default_hf_cache()
    found: list[dict] = []
    if not root.is_dir():
        return found
    for repo_dir in root.glob("models--*"):
        parts = repo_dir.name.split("--")
        if len(parts) < 3:
            continue
        repo_id = f"{parts[1]}/{'--'.join(parts[2:])}"
        snapshots = repo_dir / "snapshots"
        if not snapshots.is_dir():
            continue
        for revision_dir in snapshots.iterdir():
            if not revision_dir.is_dir():
                continue
            for file in revision_dir.rglob("*.gguf"):
                rel = file.relative_to(revision_dir).as_posix()
                if is_split_part(rel) or is_auxiliary_gguf(rel):
                    continue
                try:
                    if not file.is_file() or file.stat().st_size < 1024 * 1024:
                        continue
                    summary = gguf.summarize(file)
                except (OSError, gguf.GGUFError) as exc:
                    log.info("skipping %s: %s", file, exc)
                    continue
                found.append({"path": str(file), "repo_id": repo_id, "revision": revision_dir.name,
                              "filename": rel, "size": file.stat().st_size, "summary": summary})
    return found
