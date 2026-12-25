"""Data files that answered a chart's subject before (``<data>/data_sources.json``).

A chart of real figures needs the data file behind its subject, and the live search does not always list it:
in nine real runs of the same request (0.25) one found no file and the model drew estimates. The addresses of
the files that were read as tables are kept per subject and read first when the same subject is asked again
(``websearch.search(known=...)``). Only addresses are kept, never figures: the file is read again each time, so
its numbers are the source's own. A remembered file that no longer reads is forgotten.
"""
from __future__ import annotations

import datetime as _dt
from pathlib import Path
from typing import Iterable, Optional

from . import websearch as W
from .config import atomic_write_json, read_json
from .paths import data_dir

MAX_SUBJECTS = 100
MAX_SOURCES = W.MAX_KNOWN


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def _source(url: object) -> Optional[str]:
    url = str(url or "").split("#")[0].strip()
    return url if len(url) <= 600 and W.data_url(url) else None


class DataSources:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path
        self._items: Optional[list[dict]] = None        # read on first use

    def _load(self) -> list[dict]:
        if self._items is None:
            self.path = self.path or (data_dir() / "data_sources.json")
            data = read_json(self.path)
            items = data.get("subjects", []) if isinstance(data, dict) else []
            self._items = []
            for e in items if isinstance(items, list) else []:
                if not isinstance(e, dict) or not isinstance(e.get("subject"), str) or not e["subject"].strip():
                    continue
                sources = [s for s in map(_source, e.get("sources") or [] if isinstance(e.get("sources"), list)
                                          else []) if s]
                if sources:
                    self._items.append({"subject": e["subject"][:W.MAX_QUERY], "sources": sources[:MAX_SOURCES],
                                        "used": str(e.get("used") or "")})
        return self._items

    def _save(self) -> None:
        atomic_write_json(self.path, {"version": 1, "subjects": self._items})

    def recall(self, query: str) -> list[str]:
        """The data files that answered this subject before, best first; [] for a subject never answered."""
        entry = next((e for e in reversed(self._load()) if W.same_subject(e["subject"], query)), None)
        return list(entry["sources"]) if entry else []

    def learn(self, query: str, results: Iterable, tried: Iterable[str] = ()) -> None:
        """Keep the data files read as tables for ``query`` (the ones covering more of it first); forget the
        remembered ones in ``tried`` that were read first and gave nothing."""
        query = " ".join(str(query or "").split())[:W.MAX_QUERY]
        answered = [r for r in results if getattr(r, "data", False) and getattr(r, "text", "") and _source(r.url)]
        answered.sort(key=lambda r: -W.relevance(W._file_name(r.url), query))       # stable: search order next
        new = list(dict.fromkeys(_source(r.url) for r in answered))
        failed = {_source(u) for u in tried} - set(new)
        items = self._load()
        entry = next((e for e in reversed(items) if W.same_subject(e["subject"], query)), None)
        if entry is None and not new:
            return
        if entry is not None:
            items.remove(entry)
            sources = new + [s for s in entry["sources"] if s not in new and s not in failed]
        else:
            sources = new
        if sources:
            items.append({"subject": query, "sources": sources[:MAX_SOURCES], "used": _now()})
        del items[:-MAX_SUBJECTS]
        self._save()
