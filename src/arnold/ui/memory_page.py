"""Memory page: what Arnold has on record (read-only views of ``.Brain/arnold.db``).

Three lists (and in place of the third Arnold's diary, day by day): the standing rules Arnold follows ("never …", "always …": its skills), the memories
it keeps about you (both learned as you talk, ``core.learn``, or proposed for review), and the
append-only event log, all searchable with the store's full-text index. "Forget" rejects a
memory or rule (it stops reaching the model at once); "Learn as we talk" turns learning off.
"""
from __future__ import annotations

import datetime as dt

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout,
                               QWidget)

from ..core import clock
from ..core.memory import human_bytes
from ..past import meaning, search
from ..past.keeper import ORIGIN
from . import theme
from .forms import Group, SwitchRow
from .lists import nothing_to_scroll, two_lines
from .widgets import button, label, page_header


OPEN = "open:"                                 # in the list of memories: something the owner left open, not a memory


def _count(n: int, one: str, many: str = "") -> str:
    """"1 event", "3 events", "0 memories"."""
    return f"{n} {one if n == 1 else (many or one + 's')}"


class MemoryPage(QWidget):
    navigate = Signal(dict)                    # to the chat where a memory was told

    def __init__(self, services) -> None:
        super().__init__()
        self.setObjectName("page")
        self.s = services
        self.store = services.memory
        outer = QVBoxLayout(self)
        outer.setContentsMargins(*theme.PAGE)
        outer.setSpacing(10)
        outer.addWidget(page_header("Memory", "What Arnold knows from your talks, kept on this computer. Forget anything here, at any time."))
        habits, earlier = Group(), Group()               # beside each other: under each other they take the lists' room in a low window
        self.auto = SwitchRow("Learn facts and rules as we talk")
        self.auto.toggled.connect(lambda on: services.config.set("memory.auto", bool(on)))
        habits.add(self.auto)
        self.recall = SwitchRow("Use them in replies")
        self.recall.setToolTip("An API model gets them only if you share your profile with it (Settings, Identity & privacy).")
        self.recall.toggled.connect(lambda on: services.config.set("memory.recall", bool(on)))
        habits.add(self.recall)
        self.past = SwitchRow("Look up earlier talks when I ask")
        self.past.toggled.connect(lambda on: services.config.set("memory.past", bool(on)))
        earlier.add(self.past)
        self.unasked = SwitchRow("Bring one up when it fits")
        self.unasked.setToolTip("Without being asked, once in a chat, and only with a local model. \u201cNot relevant\u201d under the reply stops it for that one.")
        self.unasked.toggled.connect(lambda on: services.config.set("memory.unasked", bool(on)))
        earlier.add(self.unasked)
        self.past_api = SwitchRow("For API models too (goes online)")
        self.past_api.setToolTip("What is found when you ask is then sent to the API model: it leaves this computer.")
        self.past_api.toggled.connect(lambda on: services.config.set("memory.past_api", bool(on)))
        earlier.add(self.past_api)
        switches = QHBoxLayout()
        switches.setSpacing(theme.GAP_L)
        for group in (habits, earlier):
            switches.addWidget(group, 1)
        outer.addLayout(switches)
        outer.addSpacing(8)
        self._follow_switches()
        services.config.subscribe(lambda key: self._follow_switches() if key.startswith("memory.") else None)
        self.q = QLineEdit()
        self.q.setPlaceholderText("Search memories and past conversations…")
        self.q.setClearButtonEnabled(True)
        self.q.textChanged.connect(lambda _t: self._debounce.start())
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(220)
        self._debounce.timeout.connect(self.refresh)
        self.btn_get = button("", None, self._get_model)       # beside the search: a row of its own takes the lists' room in a low window
        search = QHBoxLayout()
        search.setSpacing(8)
        search.addWidget(self.q, 1)
        search.addWidget(self.btn_get)
        outer.addLayout(search)
        self.summary = label("", "faint")
        outer.addWidget(self.summary)
        finder = getattr(services, "meaning", None)
        if finder is not None:
            finder.changed.connect(self._follow_finder)
            services.downloads.job_changed.connect(lambda _id: self._follow_finder())
        self._follow_finder()

        cols = QHBoxLayout()
        cols.setSpacing(theme.GAP_L)
        left = QVBoxLayout()
        left.setSpacing(theme.GAP_S)
        left.addWidget(label("Skills and standing rules", "section"))
        self.rules = two_lines(QListWidget())
        left.addWidget(self.rules, 2)
        left.addWidget(label("Memories", "section"))
        self.memories = two_lines(QListWidget())
        left.addWidget(self.memories, 3)
        self.btn_accept = button("Accept", "primary", lambda: self._set_status("accepted"))
        self.btn_reject = button("Forget", None, lambda: self._set_status("rejected"))
        self.btn_chat = button("Open the chat", None, self._open_chat, "Where you said this")
        left.addLayout(_row(self.btn_accept, self.btn_reject, self.btn_chat))
        self.said = label("", "faint")           # the owner's own words behind the chosen memory
        self.said.hide()
        left.addWidget(self.said)
        self._from: tuple[str, str] = ("", "")   # that chat, and the message in it
        right = QVBoxLayout()
        right.setSpacing(theme.GAP_S)
        self.heading = label("Event log", "section")
        self.btn_diary = button("Diary", "quiet", self._turn_page, "Arnold's own few lines about the days you talked")
        self.btn_diary.setStyleSheet("padding: 0 4px; min-height: 0")          # as high as the heading: the two lists begin on one line
        top = QHBoxLayout()
        top.addWidget(self.heading, 1)
        top.addWidget(self.btn_diary)
        right.addLayout(top)
        self.events, self.diary = two_lines(QListWidget()), two_lines(QListWidget())
        self.btn_erase = button("Forget this day", None, self._erase_page)
        for w in (self.events, self.diary):
            right.addWidget(w, 1)
        right.addLayout(_row(self.btn_erase))
        for w in (self.diary, self.btn_erase):
            w.hide()
        self.diary.currentItemChanged.connect(lambda cur, _p: self.btn_erase.setEnabled(cur is not None and cur.data(Qt.ItemDataRole.UserRole) is not None))
        cols.addLayout(left, 1)
        cols.addLayout(right, 1)
        outer.addLayout(cols, 1)
        self.memories.currentItemChanged.connect(lambda cur, _p: self._pick(self.memories, cur))
        self.rules.currentItemChanged.connect(lambda cur, _p: self._pick(self.rules, cur))
        self._picked = self.memories
        chat = getattr(services, "chat", None)
        if chat is not None and hasattr(chat, "memory_learned"):
            chat.memory_learned.connect(lambda _c: self.refresh() if self.isVisible() else None)
        self._update_buttons()

    def _follow_switches(self) -> None:
        """The switches follow the config: the Overview's Hippocampus link sets the first two, and without the second nothing is
        looked up either."""
        try:
            for box, key in ((self.auto, "memory.auto"), (self.recall, "memory.recall"), (self.past, "memory.past"), (self.unasked, "memory.unasked"), (self.past_api, "memory.past_api")):
                box.blockSignals(True)
                box.setChecked(bool(self.s.config.get(key, key != "memory.past_api")))
                box.blockSignals(False)
            self.past.setEnabled(self.recall.isChecked())
            self.unasked.setEnabled(self.recall.isChecked() and self.past.isChecked())
            self.past_api.setEnabled(self.recall.isChecked() and self.past.isChecked())
        except RuntimeError:                     # the page is gone; its subscription outlives it
            pass

    def _follow_finder(self) -> None:
        """The search by meaning needs a small model. Without it this page offers it; nothing is fetched by itself."""
        finder = getattr(self.s, "meaning", None)
        try:
            job = self.s.downloads.active_job_for(meaning.REPO, meaning.REVISION, meaning.FILE) if finder is not None else None
            self.btn_get.setVisible(finder is not None and finder.wanted() and finder.model() is None)
            self.btn_get.setEnabled(job is None)
            share = job.fraction if job is not None else None
            self.btn_get.setText(f"Search model: {share:.0%}" if share is not None else "Search model: waiting" if job is not None else f"Get the search model ({meaning.SIZE // 10 ** 6} MB)")
            self.btn_get.setToolTip("Finds what you said when you ask in other words, or in another language. It runs on the processor of this computer and sends nothing.")
        except RuntimeError:                     # the page is gone; its subscription outlives it
            pass

    def _get_model(self) -> None:
        self.s.meaning.fetch()
        self._follow_finder()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.refresh()

    def reveal(self, number: int | str) -> bool:
        """Show one memory, chosen and in view (a click on it on the map of the notes, or on its line in a note); "open:4": something left open."""
        self.q.clear()
        self.refresh()
        for widget in (self.memories, self.rules):
            for i in range(widget.count()):
                if widget.item(i).data(Qt.ItemDataRole.UserRole) == number:
                    widget.setCurrentRow(i)
                    widget.scrollToItem(widget.item(i))
                    widget.setFocus()
                    return True
        return False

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
        rules = [m for m in mems if m["kind"] == "procedural"]
        facts = [m for m in mems if m["kind"] != "procedural"]
        opened = [t for t in search.still_open(self.store, most=20) if not query or query.lower() in t["text"].lower()]
        for widget, items, none in ((self.rules, rules, "No rules yet: say \u201cnever \u2026\u201d or "
                                     "\u201calways \u2026\u201d."),
                                    (self.memories, facts, "No memories yet: say \u201cremember "
                                     "that \u2026\u201d.")):
            widget.clear()
            for t in opened if widget is self.memories else ():
                item = QListWidgetItem(f"{t['text']}\nleft open by you · {t['ts'][:10]} · Forget closes it")
                item.setData(Qt.ItemDataRole.UserRole, f"{OPEN}{t['id']}")
                widget.addItem(item)
            for m in items:
                how = {"auto": "learned", ORIGIN: "concluded from what you said"}.get(m.get("origin"), m["kind"])
                used = f" · used {m['uses']}\u00d7" if m.get("uses") else ""
                item = QListWidgetItem(f"{m['text']}\n{how} · {m['status']} · "
                                       f"{m['updated'][:16].replace('T', ' ')}{used}")
                item.setData(Qt.ItemDataRole.UserRole, m["id"])
                item.setData(Qt.ItemDataRole.UserRole + 1, m["status"])
                if m.get("origin") == ORIGIN:                 # the words it was made of
                    said = [e["asked"] for e in map(self.store.exchange, (self.store.memory(m["id"]) or {}).get("sources", [])[:3]) if e]
                    item.setToolTip("You said: " + "\n".join(" ".join(s.split())[:300] for s in said))
                widget.addItem(item)
            if not widget.count():
                empty = QListWidgetItem(none if not query else "Nothing matches.")
                empty.setFlags(Qt.ItemFlag.NoItemFlags)
                widget.addItem(empty)
            nothing_to_scroll(widget, not items and not (opened and widget is self.memories))
        self.events.clear()
        for e in events:
            text = (e.get("text") or "").strip().replace("\n", " ")
            when = f"{e['ts'][:16].replace('T', ' ')} · {e['kind'].replace('_', ' ')}"
            self.events.addItem(f"{text[:220]}\n{when}" if text else when)
        if not events:
            empty = QListWidgetItem("Nothing matches." if query else "Nothing logged yet: what you say, Arnold's "
                                    "replies and browser tasks appear here as they happen.")
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.events.addItem(empty)
        nothing_to_scroll(self.events, not events)
        self._fill_diary(query.lower())
        text = (f"{_count(len(rules), 'rule')} · {_count(len(facts), 'memory', 'memories')} · "
                f"{_count(stats['events'], 'event')}"
                + (f" · since {stats['first_event'][:10]}" if stats.get("first_event") else ""))
        if stats.get("max_bytes"):
            text += f" · {human_bytes(stats['bytes'])} of {human_bytes(stats['max_bytes'])}"
        tidy = self.store.last_tidy() if hasattr(self.store, "last_tidy") else None
        if tidy and tidy.get("events"):
            text += (f" · forgot {tidy['events']} old records on {str(tidy.get('ts', ''))[:10]} to stay under "
                     f"the limit")
        self.summary.setText(text)
        self._update_buttons()

    def _fill_diary(self, query: str) -> None:
        self.diary.clear()
        pages = [p for p in self.store.diary() if not query or query in " ".join([p["text"], *(t for t, _e in p["opinions"])]).lower()]
        for p in pages:
            item = QListWidgetItem(f"{p['text']}\n" + " \u00b7 ".join([clock.day_of(dt.datetime.fromisoformat(p["day"])), *(t for t, _e in p["opinions"])]))
            item.setData(Qt.ItemDataRole.UserRole, p["day"])
            self.diary.addItem(item)
        if not pages:
            empty = QListWidgetItem("Nothing matches." if query else "No page yet. Arnold writes one about a day of talk when the day is over and you are away.")
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.diary.addItem(empty)
        nothing_to_scroll(self.diary, not pages)
        self.btn_erase.setEnabled(False)

    def _turn_page(self) -> None:
        diary = self.diary.isHidden()
        self.heading.setText("Diary" if diary else "Event log")
        self.btn_diary.setText("Event log" if diary else "Diary")
        self.events.setVisible(not diary)
        self.diary.setVisible(diary)
        self.btn_erase.setVisible(diary)

    def _erase_page(self) -> None:
        item = self.diary.currentItem()
        if item is not None and item.data(Qt.ItemDataRole.UserRole):
            self.store.erase_page(str(item.data(Qt.ItemDataRole.UserRole)))
            self.refresh()

    def _pick(self, widget: QListWidget, current) -> None:
        if current is not None:
            self._picked = widget
            other = self.rules if widget is self.memories else self.memories
            other.blockSignals(True)
            other.setCurrentItem(None)
            other.blockSignals(False)
        self._update_buttons()

    def _update_buttons(self) -> None:
        item = getattr(self, "_picked", self.memories).currentItem()
        proposed = item is not None and item.data(Qt.ItemDataRole.UserRole + 1) == "proposed"
        self.btn_accept.setEnabled(proposed)
        ident = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        self.btn_reject.setEnabled(ident is not None)
        where = self._told(ident) if ident is not None else None
        self._from = (where["conversation_id"], where["ref"]) if where else ("", "")
        self.btn_chat.setEnabled(bool(self._from[0]))
        said = " ".join(where["asked"].split()) if where else ""
        self.said.setText(f"You said on {clock.day_of(dt.datetime.fromisoformat(where['ts']).astimezone())}: \u201c{said[:180]}{'\u2026' if len(said) > 180 else ''}\u201d" if said else "")
        self.said.setVisible(bool(said))

    def _told(self, ident) -> dict | None:
        """The latest exchange a memory, or something left open, comes from."""
        try:
            if str(ident).startswith(OPEN):
                events = [t["event_id"] for t in self.store.threads() if t["id"] == int(str(ident)[len(OPEN):])]
            else:
                events = (self.store.memory(int(ident)) or {}).get("sources", [])
            return next((e for e in map(self.store.exchange, reversed(events)) if e and e["conversation_id"]), None)
        except Exception:  # noqa: BLE001 - a closed store: then nothing is known about it
            return None

    def _open_chat(self) -> None:
        if self._from[0]:
            self.navigate.emit({"page": "home", "chat": self._from})

    def _set_status(self, status: str) -> None:
        item = getattr(self, "_picked", self.memories).currentItem()
        if item is None or item.data(Qt.ItemDataRole.UserRole) is None:
            return
        ident = item.data(Qt.ItemDataRole.UserRole)
        if str(ident).startswith(OPEN):
            self.store.close_thread(int(str(ident)[len(OPEN):]))
        else:
            self.store.set_memory_status(int(ident), status)
        self.refresh()


def _row(*widgets) -> QHBoxLayout:
    box = QHBoxLayout()
    box.setSpacing(8)
    for w in widgets:
        box.addWidget(w)
    box.addStretch(1)
    return box
