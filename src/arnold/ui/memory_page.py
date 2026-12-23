"""Memory page: what Arnold has on record (read-only views of ``.Brain/arnold.db``).

Two lists: reviewed memories (accepted / proposed, with accept and reject for proposals) and
the append-only event log, both searchable with the store's full-text index. Nothing is
written here except a memory's review status, which the user sets explicitly.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from .widgets import button, label, page_header


class MemoryPage(QWidget):
    def __init__(self, services) -> None:
        super().__init__()
        self.setObjectName("page")
        self.s = services
        self.store = services.memory
        outer = QVBoxLayout(self)
        outer.setContentsMargins(32, 24, 32, 20)
        outer.setSpacing(10)
        outer.addWidget(page_header("Memory", "Everything Arnold remembers lives in .Brain/arnold.db on this computer. "
                                    "Memories are kept only after you accept them."))
        self.q = QLineEdit()
        self.q.setPlaceholderText("Search memories and past conversations…")
        self.q.setClearButtonEnabled(True)
        self.q.textChanged.connect(lambda _t: self._debounce.start())
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(220)
        self._debounce.timeout.connect(self.refresh)
        outer.addWidget(self.q)
        self.summary = label("", "faint")
        outer.addWidget(self.summary)

        cols = QHBoxLayout()
        cols.setSpacing(16)
        left = QVBoxLayout()
        left.addWidget(label("Memories", "section"))
        self.memories = QListWidget()
        self.memories.setWordWrap(True)
        left.addWidget(self.memories, 1)
        self.btn_accept = button("Accept", "primary", lambda: self._set_status("accepted"))
        self.btn_reject = button("Reject", None, lambda: self._set_status("rejected"))
        left.addLayout(_row(self.btn_accept, self.btn_reject))
        right = QVBoxLayout()
        right.addWidget(label("Event log", "section"))
        self.events = QListWidget()
        self.events.setWordWrap(True)
        right.addWidget(self.events, 1)
        cols.addLayout(left, 1)
        cols.addLayout(right, 1)
        outer.addLayout(cols, 1)
        self.memories.currentItemChanged.connect(lambda *_: self._update_buttons())
        self._update_buttons()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.refresh()

    def refresh(self) -> None:
        query = self.q.text().strip()
        try:
            statuses = ("proposed", "accepted")
            mems = self.store.search_memories(query, statuses) if query else self.store.memories(statuses, 300)
            events = self.store.search_events(query, 100) if query else list(reversed(self.store.events(limit=200)))
            stats = self.store.stats()
        except Exception as exc:  # noqa: BLE001 - a broken store is reported, not hidden
            self.summary.setText(f"The memory store could not be read: {exc}")
            return
        self.memories.clear()
        for m in mems:
            item = QListWidgetItem(f"{m['text']}\n{m['kind']} · {m['status']} · {m['updated'][:16].replace('T', ' ')}")
            item.setData(Qt.ItemDataRole.UserRole, m["id"])
            item.setData(Qt.ItemDataRole.UserRole + 1, m["status"])
            self.memories.addItem(item)
        if not mems:
            empty = QListWidgetItem("No memories yet." if not query else "No memory matches.")
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.memories.addItem(empty)
        self.events.clear()
        for e in events:
            text = (e.get("text") or "").strip().replace("\n", " ")
            self.events.addItem(f"{e['ts'][:16].replace('T', ' ')} · {e['kind']}\n{text[:220]}")
        self.summary.setText(f"{stats['events']} events · {stats['accepted_memories']} accepted memories"
                             + (f" · since {stats['first_event'][:10]}" if stats.get("first_event") else ""))
        self._update_buttons()

    def _update_buttons(self) -> None:
        item = self.memories.currentItem()
        proposed = item is not None and item.data(Qt.ItemDataRole.UserRole + 1) == "proposed"
        self.btn_accept.setEnabled(proposed)
        self.btn_reject.setEnabled(item is not None and item.data(Qt.ItemDataRole.UserRole) is not None)

    def _set_status(self, status: str) -> None:
        item = self.memories.currentItem()
        if item is None or item.data(Qt.ItemDataRole.UserRole) is None:
            return
        self.store.set_memory_status(int(item.data(Qt.ItemDataRole.UserRole)), status)
        self.refresh()


def _row(*widgets) -> QHBoxLayout:
    box = QHBoxLayout()
    box.setSpacing(8)
    for w in widgets:
        box.addWidget(w)
    box.addStretch(1)
    return box
