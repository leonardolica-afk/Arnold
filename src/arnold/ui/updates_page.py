"""Updates: Arnold's record of its own development, to browse (``record/``).

Shelves on top (every version, the story, the decisions, the parts, what comes next, proposals, what was left behind),
the entries of a shelf on the left, the open entry on the right: in plain words or in depth, with what there was before,
why it changed and what it cost, its pictures (one click puts them on the stage) and where to read on. A version has three
views, a summary, in depth and all its changes, and its pictures stand right under them: the page opens on the newest one. "Ask Arnold" takes
the entry to the chat. The two switches decide which of the two minds may read the record; the Overview shows the same.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QModelIndex, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget

from ..core import about
from ..record import entries, sections
from ..record.model import KINDS, Entry
from . import motion, theme, visual_sketch
from .animated import Anim
from .chrome import _mixc
from .kit import stagger_in
from .logs_page import LogsPage
from .model_detail import Switch
from .visual_cards import _Miniature, _surface
from .widgets import Choice, ScrollColumn, button, label, text_label

SHELVES = ("version", "chapter", "decision", "part", "next", "idea", "retired")
LOGS = "logs"                                 # the last tab: not a shelf of the record, the log of the program
LIST_W = 316
READ_W = 760                                  # a line of text stays readable on a wide screen
PICTURE_W, PICTURE_H = 226, 150
_ID, _META = Qt.ItemDataRole.UserRole, Qt.ItemDataRole.UserRole + 1


def views_of(e: Entry) -> list[tuple[str, str]]:
    """The ways an entry can be read, the first one first; with only one there is nothing to choose."""
    if e.short:
        return [("short", "Summary"), ("deep", "In depth"), ("plain", "All changes")]
    return [("plain", "In plain words"), ("deep", "In depth")] if e.deep else [("plain", "")]


def meta_of(e: Entry) -> str:
    """"0.33 · 2026-12-24", "2026-12-14 to 2026-12-16"."""
    when = f"{e.date} to {e.until}" if e.until and e.until != e.date else e.date
    ver = e.version if e.version not in ("", "0", "0.0") and e.kind != "version" else ""
    return " \u00b7 ".join(x for x in (ver, when) if x)


class _Rows(QStyledItemDelegate):
    """An entry in the list: its title, and when."""

    def sizeHint(self, _option, _index: QModelIndex) -> QSize:  # noqa: N802
        return QSize(100, 54)

    def paint(self, p: QPainter, option, index: QModelIndex) -> None:
        r = QRectF(option.rect).adjusted(2, 1, -2, -1)
        chosen, over = bool(option.state & QStyle.StateFlag.State_Selected), bool(option.state & QStyle.StateFlag.State_MouseOver)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        if chosen or over:
            p.setBrush(QColor(theme.SELECTED if chosen else "#121820"))
            p.drawRoundedRect(r, theme.R_CONTROL, theme.R_CONTROL)
        ident = index.data(_ID)
        room = r.width() - 26
        for size, top, color, words in ((14, 8, theme.TEXT if chosen or ident else theme.MUTED, index.data(Qt.ItemDataRole.DisplayRole) or ""),
                                        (12, 28, theme.MUTED, index.data(_META) or "")):
            font = theme.ui_font(size)
            p.setFont(font)
            p.setPen(QColor(color))
            p.drawText(QRectF(r.left() + 13, r.top() + top, room, 18), int(Qt.AlignmentFlag.AlignVCenter),
                       QFontMetricsF(font).elidedText(words, Qt.TextElideMode.ElideRight, room))
        p.restore()


class _Tabs(QWidget):
    """Words in a row, one of them current, with a line under it that glides to the next."""

    changed = Signal(str)

    def __init__(self, items: list[tuple[str, str]], size: int = 14) -> None:
        super().__init__()
        self.items, self.current, self._over = items, items[0][0], ""
        self._font = theme.ui_font(size, QFont.Weight.Medium)
        self._spots: dict[str, QRectF] = {}
        x, fm = 0.0, QFontMetricsF(self._font)
        for key, text in items:
            w = fm.horizontalAdvance(text)
            self._spots[key] = QRectF(x, 0, w, 34)
            x += w + 24
        self.setFixedHeight(34)
        self.setMinimumWidth(round(x - 24) + 2)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.anim = Anim(self)
        self.anim.track("x", self._spots[self.current].left())
        self.anim.track("w", self._spots[self.current].width())

    def select(self, key: str, tell: bool = True) -> None:
        if key not in self._spots:
            return
        fresh, self.current = key != self.current, key
        if self.isVisible():
            self.anim.go("x", self._spots[key].left(), 260, motion.RELEASE)
            self.anim.go("w", self._spots[key].width(), 260, motion.RELEASE)
        else:
            self.anim.track("x").set(self._spots[key].left())
            self.anim.track("w").set(self._spots[key].width())
        self.setAccessibleName(dict(self.items)[key])
        self.update()
        if fresh and tell:
            self.changed.emit(key)

    def _at(self, x: float) -> str:
        return next((k for k, r in self._spots.items() if r.left() - 12 <= x < r.right() + 12), "")

    def mousePressEvent(self, e) -> None:  # noqa: N802
        self.select(self._at(e.position().x()))

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        over = self._at(e.position().x())
        if over != self._over:
            self._over = over
            self.update()

    def leaveEvent(self, _e) -> None:  # noqa: N802
        self._over = ""
        self.update()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        step = {Qt.Key.Key_Right: 1, Qt.Key.Key_Left: -1}.get(e.key())
        if step is None:
            super().keyPressEvent(e)
            return
        keys = [k for k, _t in self.items]
        self.select(keys[(keys.index(self.current) + step) % len(keys)])

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(self._font)
        for key, text in self.items:
            p.setPen(QColor(theme.TEXT if key == self.current else theme.TEXT_2 if key == self._over else theme.MUTED))
            p.drawText(self._spots[key], int(Qt.AlignmentFlag.AlignVCenter), text)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.FOCUS))
        p.drawRoundedRect(QRectF(self.anim.value("x"), 31, self.anim.value("w"), 2), 1, 1)
        if self.hasFocus():
            p.setBrush(QColor(155, 223, 255, 18))
            p.drawRoundedRect(self._spots[self.current].adjusted(-6, 4, 6, -6), 6, 6)
        p.end()


class Picture(QWidget):
    """One picture of an entry, painted from its own data; a click puts it on the stage."""

    opened = Signal(dict)

    def __init__(self, spec: dict) -> None:
        super().__init__()
        self.spec, self._mini = spec, _Miniature(spec)
        self.anim = Anim(self)
        self.setFixedHeight(PICTURE_H)
        self.setMinimumWidth(160)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(f"{spec['title']}. {visual_sketch.name(spec)}")
        self.setToolTip(str(spec.get("summary") or spec["title"]))

    def enterEvent(self, _e) -> None:  # noqa: N802
        self.anim.go("hover", 1.0, 160)

    def leaveEvent(self, _e) -> None:  # noqa: N802
        self.anim.go("hover", 0.0, 220)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if self.rect().contains(e.position().toPoint()):
            self.opened.emit(self.spec)

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.opened.emit(self.spec)
        else:
            super().keyPressEvent(e)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        hover, whole = self.anim.value("hover"), QRectF(self.rect())
        _surface(p, whole, 14, _mixc(theme.CARD, theme.INPUT, hover), theme.SELECTED_EDGE if self.hasFocus() else theme.HAIRLINE, hover * 0.5)
        view = whole.adjusted(8, 8, -8, -48)
        clip = QPainterPath()
        clip.addRoundedRect(view, 6, 6)
        p.fillPath(clip, QColor(theme.CANVAS))
        self._mini.draw(p, view, self.devicePixelRatioF())
        for size, top, color, words in ((13, -42, theme.TEXT, self.spec["title"]), (12, -23, theme.MUTED, visual_sketch.name(self.spec))):
            font = theme.ui_font(size)
            p.setFont(font)
            p.setPen(QColor(color))
            room = whole.width() - 24
            p.drawText(QRectF(12, whole.bottom() + top, room, 18), int(Qt.AlignmentFlag.AlignVCenter), QFontMetricsF(font).elidedText(words, Qt.TextElideMode.ElideRight, room))
        p.end()


class UpdatesPage(QWidget):
    show_visual = Signal(dict, str)               # a validated spec, the entry it belongs to
    asked = Signal(str)                           # a question about an entry, for the chat

    def __init__(self, services) -> None:
        super().__init__()
        self.setObjectName("page")
        self.s, self.entry, self._view, self._trail = services, None, "short", []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(*theme.PAGE)
        outer.setSpacing(12)
        head = QHBoxLayout()
        head.setSpacing(24)
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(label("Arnold Updates", "title", wrap=False))
        n = entries.counts()
        words.addWidget(label(f"Everything Arnold knows about its own development, now {about.VERSION} {about.STAGE}: {n['version']} versions, {n['decision']} decisions and "
                              f"{n['part']} parts, each with its pictures. Ask about any of it in the chat.", "muted"))
        head.addLayout(words, 1)
        self.q = QLineEdit()
        self.q.setPlaceholderText("Search the record\u2026")
        self.q.setClearButtonEnabled(True)
        self.q.setFixedWidth(260)
        self.q.textChanged.connect(lambda _t: self._wait.start())
        head.addWidget(self.q, 0, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(head)
        self._wait = QTimer(self)
        self._wait.setSingleShot(True)
        self._wait.setInterval(180)
        self._wait.timeout.connect(self.refresh)
        self.tabs = _Tabs([(k, {"next": "Next"}.get(k, KINDS[k][1])) for k in SHELVES] + [(LOGS, "Logs")])
        self.tabs.changed.connect(self._on_shelf)
        outer.addWidget(self.tabs)

        self.record = QWidget()                            # everything but the log
        cols = QHBoxLayout(self.record)
        cols.setContentsMargins(0, 0, 0, 0)
        cols.setSpacing(24)
        side = QVBoxLayout()
        side.setSpacing(12)
        self.list = QListWidget()
        self.list.setItemDelegate(_Rows(self.list))
        self.list.setMouseTracking(True)
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setFixedWidth(LIST_W)
        self.list.currentItemChanged.connect(self._on_row)
        self.section = Choice()                            # the versions of one section only
        self.section.setFixedWidth(LIST_W)
        self.section.setAccessibleName("Section of the changes")
        self.section.addItem("Changes in every section", "")
        for ident, name, _what in sections.SECTIONS.values():
            self.section.addItem(f"{name}  \u00b7  {len({v for v, _d, _n in sections.notes_of(ident)})} versions", ident)
        self.section.currentIndexChanged.connect(lambda _i: self.refresh())
        self.section.hide()
        side.addWidget(self.section)
        side.addWidget(self.list, 1)
        self.switches: dict[str, Switch] = {}
        for key, text, tip in (("record.core", "The big model reads it", "Questions about Arnold are answered from these entries"),
                               ("record.cortex", "The small model reads it", "Its first take on a question about Arnold starts from a short form of them")):
            line = QHBoxLayout()
            line.setContentsMargins(4, 0, 4, 0)
            line.addWidget(label(text, "muted", wrap=False), 1)
            sw = Switch()
            sw.setToolTip(tip)
            sw.setAccessibleName(text)
            sw.toggled.connect(lambda on, k=key: services.config.set(k, bool(on)))
            line.addWidget(sw)
            self.switches[key] = sw
            side.addLayout(line)
        cols.addLayout(side)
        self.read = ScrollColumn(spacing=16)
        self.read.body.setMaximumWidth(READ_W)             # the whole column: its height is then that of the text at this width
        self.read.width_changed.connect(lambda _w: self._place_pictures())
        cols.addWidget(self.read, 1)
        outer.addWidget(self.record, 1)
        self.logs = LogsPage(services)
        self.logs.hide()
        outer.addWidget(self.logs, 1)
        self._pictures: list[Picture] = []
        self._grid: Optional[QGridLayout] = None
        self._follow_switches()
        services.config.subscribe(lambda key: self._follow_switches() if key.startswith("record.") else None)

    # -- the list ---------------------------------------------------------------------------------------------------
    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        if self.entry is None:                             # built when it is first looked at
            self.refresh()

    def _follow_switches(self) -> None:
        try:
            for key, sw in self.switches.items():
                sw.blockSignals(True)
                sw.setChecked(bool(self.s.config.get(key, True)))
                sw.blockSignals(False)
        except RuntimeError:                               # the page is gone; its subscription outlives it
            pass

    def _on_shelf(self, _key: str) -> None:
        if self.q.text():
            self.q.blockSignals(True)
            self.q.clear()
            self.q.blockSignals(False)
        self.refresh()

    def _found(self) -> list[Entry]:
        text = self.q.text().strip()
        if not text:
            shelf = entries.of_kind(self.tabs.current)
            only = self.section.currentData() if self.tabs.current == "version" else ""
            if only:
                shelf = [e for e in shelf if sections.IDS[only] in sections.OF.get(e.version, "")]
            return shelf[::-1] if self.tabs.current == "chapter" else shelf      # the newest chapter first, like the versions
        library = getattr(self.s, "record", None)
        return [e for e, _s in library.search(text, limit=40)] if library is not None else []

    def refresh(self) -> None:
        log = self.tabs.current == LOGS and not self.q.text().strip()          # a search looks through the record from here too
        self.record.setVisible(not log)
        self.logs.setVisible(log)
        if log:
            return
        self.section.setVisible(self.tabs.current == "version" and not self.q.text().strip())
        found = self._found()
        self.list.blockSignals(True)
        self.list.clear()
        for e in found:
            item = QListWidgetItem(e.title)
            item.setData(_ID, e.id)
            item.setData(_META, " \u00b7 ".join(x for x in (KINDS[e.kind][0] if self.q.text().strip() or not meta_of(e) else "", meta_of(e)) if x))
            self.list.addItem(item)
        if not found:
            item = QListWidgetItem("Nothing in the record matches.")
            item.setData(_META, "Try another word, in English or Portuguese")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(item)
        self.list.blockSignals(False)
        if found:
            stay = self.entry is not None and not self.q.text().strip()        # a search opens what it found first
            here = next((i for i, e in enumerate(found) if stay and e.id == self.entry.id), 0)
            self.list.setCurrentRow(here)

    def _on_row(self, item, _before=None) -> None:
        ident = item.data(_ID) if item is not None else None
        if ident:
            self.show_entry(ident, from_list=True)

    # -- the open entry ----------------------------------------------------------------------------------------------
    def open_logs(self) -> None:
        self.tabs.select(LOGS, tell=False)
        self._on_shelf(LOGS)

    def open_entry(self, ident: str) -> bool:
        """Show an entry from somewhere else: its shelf opens with it."""
        e = entries.by_id().get(ident)
        if e is None:
            return False
        self.q.blockSignals(True)
        self.q.clear()
        self.q.blockSignals(False)
        if e.kind in SHELVES:
            self.tabs.select(e.kind, tell=False)
        self.section.blockSignals(True)
        self.section.setCurrentIndex(0)
        self.section.blockSignals(False)
        self.entry = e
        self.refresh()
        self.show_entry(ident, from_list=True)
        return True

    def show_entry(self, ident: str, from_list: bool = False) -> None:
        e = entries.by_id()[ident]
        if not from_list and self.entry is not None and self.entry.id != ident:
            self._trail.append(self.entry.id)
        elif from_list:
            self._trail.clear()
        self.entry = e
        self._build(e)

    def _back(self) -> None:
        if self._trail:
            ident = self._trail.pop()
            self.entry = entries.by_id()[ident]
            self._build(self.entry)

    def _set_view(self, key: str) -> None:
        """The same entry in other words: only the text changes, everything else stays where it is."""
        self._view = key
        self._show_words()

    def _show_words(self) -> None:
        """The words of the chosen view. Every change of a version is told by ``self.told`` instead, section by section."""
        e, view = self.entry, self._shown_view()
        self.text.setText(getattr(e, view))
        listed = self.told is not None and view == "plain"
        if self.told is not None:
            self.told.setVisible(listed)
        self.text.setVisible(not listed)
        if self.where is not None:
            self.where.setVisible(view == "deep" or not e.deep)

    def _shown_view(self) -> str:
        """The view that was chosen last, where this entry has it."""
        keys = [k for k, _n in views_of(self.entry)]
        return self._view if self._view in keys else keys[0]

    def _build(self, e: Entry) -> None:
        self.read.clear()
        made: list[QWidget] = []

        def add(w: QWidget) -> None:
            self.read.add(w)
            made.append(w)

        top = QWidget()
        box = QVBoxLayout(top)
        box.setContentsMargins(0, 2, 0, 0)
        box.setSpacing(4)
        box.addWidget(label(" \u00b7 ".join(x for x in (KINDS[e.kind][0], meta_of(e)) if x), "faint"))
        title = label(e.title)
        title.setStyleSheet(f"color: {theme.TEXT}; font-size: {theme.TITLE}px; font-weight: 600; letter-spacing: -0.3px;")
        box.addWidget(title)
        add(top)
        self.views = None
        if len(views_of(e)) > 1:
            line = QWidget()
            row = QHBoxLayout(line)
            row.setContentsMargins(0, 0, 0, 0)
            self.views = _Tabs(views_of(e), 13)
            self.views.select(self._shown_view(), tell=False)
            self.views.changed.connect(self._set_view)
            row.addWidget(self.views)
            row.addStretch(1)
            add(line)
        self.text = label("", selectable=True)
        self.text.setStyleSheet(f"color: {theme.TEXT}; font-size: 15px;")
        add(self.text)
        self.told = None
        if e.kind == "version":
            notes = next(n for v, _d, n in about.CHANGELOG if v == e.version)
            self.told = self._sections(sections.grouped(e.version, notes))
            add(self.told)
        rows = [(n, v) for n, v in (("Before", e.before), ("Why", e.why), ("What it cost", e.cost), ("Still open", e.ask)) if v]
        facts = self._facts(rows) if rows else None
        if facts is not None and e.kind != "version":
            add(facts)
        pictures = e.visuals
        if pictures:
            holder = QWidget()
            self._grid = QGridLayout(holder)
            self._grid.setContentsMargins(0, 4, 0, 0)
            self._grid.setSpacing(12)
            self._pictures = []
            for spec in pictures:
                pic = Picture(spec)
                pic.opened.connect(lambda s, ident=e.id: self.show_visual.emit(s, ident))
                self._pictures.append(pic)
            add(holder)
            self._place_pictures()
        else:
            self._grid, self._pictures = None, []
        if facts is not None and e.kind == "version":           # what a version did is seen before it is explained
            add(facts)
        self.where = self._facts([("Where", "\n".join(e.files))], mono=True) if e.files else None
        if self.where is not None:
            add(self.where)
        self._show_words()
        known = entries.by_id()
        see = [known[i] for i in e.see if i in known]
        if see:
            more = QWidget()
            col = QVBoxLayout(more)
            col.setContentsMargins(0, 4, 0, 0)
            col.setSpacing(6)
            col.addWidget(label("Read on", "section"))
            for other in see:
                b = button(f"{other.title}   \u2192", "link", lambda i=other.id: self.show_entry(i), f"{KINDS[other.kind][0]}")
                b.setStyleSheet(f"QPushButton {{ background: transparent; border: none; padding: 2px 0; text-align: left; color: {theme.FOCUS}; font-size: 14px; }}"
                                f"QPushButton:hover {{ color: {theme.TEXT}; }}")
                col.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
            add(more)
        foot = QWidget()
        bar = QHBoxLayout(foot)
        bar.setContentsMargins(0, 4, 0, 16)
        bar.setSpacing(8)
        bar.addWidget(button("Ask Arnold about this", "primary", lambda: self.asked.emit(self.question())))
        self.play = None
        if e.kind == "version" and e.short:                    # its first picture is always how it works, step by step
            self.play = button("Show me how it works", None, lambda s=pictures[0], i=e.id: self.show_visual.emit(s, i), "The first picture, on the stage, with its walk")
            bar.addWidget(self.play)
        if self._trail:
            bar.addWidget(button("Back", None, self._back))
        bar.addStretch(1)
        add(foot)
        self.read.verticalScrollBar().setValue(0)
        if self.isVisible():
            stagger_in([w for w in made[:8] if not w.isHidden()])

    @staticmethod
    def _sections(groups: list[tuple[str, list[str]]]) -> QWidget:
        """The changes of a version under the name of their section."""
        holder = QWidget()
        col = QVBoxLayout(holder)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)
        for i, (name, notes) in enumerate(groups):
            head = label(name, "section", wrap=False)
            head.setContentsMargins(0, 10 if i else 0, 0, 0)
            col.addWidget(head)
            for note in notes:
                words = label(note, selectable=True)
                words.setStyleSheet(f"color: {theme.TEXT}; font-size: 15px;")
                col.addWidget(words)
        return holder

    @staticmethod
    def _facts(rows: list[tuple[str, str]], mono: bool = False) -> QWidget:
        """Names on the left, what they say on the right, a hairline between them."""
        holder = QWidget()
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)
        for i, (name, value) in enumerate(rows):
            line = text_label()
            line.setFixedHeight(1)
            line.setStyleSheet(f"background: {theme.HAIRLINE_SOFT};")
            grid.addWidget(line, 2 * i, 0, 1, 2)
            left = label(name, "faint", wrap=False)
            left.setFixedWidth(92)
            grid.addWidget(left, 2 * i + 1, 0, Qt.AlignmentFlag.AlignTop)
            right = label(value, "muted", selectable=True)
            if mono:
                right.setStyleSheet(f"color: {theme.TEXT_2}; font-family: {theme.MONO_CSS}; font-size: 12px;")
            grid.addWidget(right, 2 * i + 1, 1)
        return holder

    def _place_pictures(self) -> None:
        """As many side by side as fit, all of one width."""
        if self._grid is None or not self._pictures:
            return
        room = min(READ_W, self.read.viewport().width())
        across = max(1, min(3, (room + 12) // (PICTURE_W + 12), len(self._pictures)))
        if self._grid.property("across") == across and self._grid.count():
            return
        self._grid.setProperty("across", across)
        while self._grid.count():
            self._grid.takeAt(0)
        for i in range(3):
            self._grid.setColumnStretch(i, 1 if i < max(2, across) else 0)
        for i, pic in enumerate(self._pictures):
            self._grid.addWidget(pic, i // across, i % across)

    def question(self) -> str:
        """The open entry as a question Arnold recognises as being about itself."""
        e = self.entry
        if e.kind == "version":
            return f"Tell me about your version {e.version}: what changed, and why?"
        lead = {"decision": "Tell me about this decision of yours", "part": "Tell me how this part of yours works", "chapter": "Tell me this chapter of your history", "next": "Tell me about this next step of yours",
                "idea": "Let's discuss this proposal of yours", "retired": "Why did you stop using this"}.get(e.kind, "Tell me about yourself")
        return f"{lead}: {e.title}"
