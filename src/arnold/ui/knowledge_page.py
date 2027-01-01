"""Knowledge: the owner's vault of Markdown notes, to browse, write, search and see as a map (``knowledge/``).

The folder on the left (files, what is recent, what is pinned, tags; what a search finds takes their place), the open note in
the middle, the map of all notes on the right with what is joined with the note under it. The map can take the whole room
(Ctrl+G), be put away, made wider and given other colours (``map_look.py``); on a narrow page it stands under the files. List and
map are one thing: a note has the same sign in both, and the pointer over a row shows where the note stands. Everything follows
the folder: a note changed in Obsidian or by Arnold itself is seen here a moment later.
"""
from __future__ import annotations

import datetime as _dt
import re
from typing import Optional
from urllib.parse import unquote, urlsplit

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QFontMetricsF, QGuiApplication, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QBoxLayout, QFileDialog, QHBoxLayout, QLineEdit, QMenu, QMessageBox, QStackedWidget, QStyle, QStyledItemDelegate, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from ..core.background import run_in_background
from ..knowledge import pictures as P
from ..knowledge.files import VaultError
from . import icons, motion, palette, theme
from .animated import Anim
from .chrome import IconButton, _mixc
from .kit import stagger_in
from .knowledge_graph import GraphView, mark
from .knowledge_review import ReviewView
from .map_look import MapLook
from .memory_page import OPEN
from .note_editor import MEMORY, NoteView
from .picture_search import PictureSearch
from .thought_panel import _Grip
from .updates_page import _Tabs
from .widgets import ScrollColumn, as_text, button, label

SIDE_W, NOTE_W = 252, 400                                   # the files; what a note keeps at least while the map is beside it
WIDE = 1020                                                 # from this page width on the map stands beside the note, below under the files
MAP_LEAST, INFO_FROM = 240, 430                             # the map's narrowest; from this height on there is room for both under each other
MAP_TALL, MAP_SHARE, MAP_LOW = 200, (0.25, 0.9), (0.25, 0.75)  # its lowest; how much of the height it may take beside the note, and under the files
PATH, KIND, SUB = Qt.ItemDataRole.UserRole, Qt.ItemDataRole.UserRole + 1, Qt.ItemDataRole.UserRole + 2
FOLDER, NOTE, TAG, HIT, EMPTY = "folder", "note", "tag", "hit", "empty"


class _Rows(QStyledItemDelegate):
    """Folders with their icon and strong words, notes plain, hits with the words that were found under them."""

    def __init__(self, tree: QTreeWidget) -> None:
        super().__init__(tree)
        self.tree = tree

    def sizeHint(self, _o, index) -> QSize:  # noqa: N802
        return QSize(80, 58 if index.data(KIND) == HIT else 30)

    def paint(self, p: QPainter, option, index) -> None:
        kind, r = index.data(KIND), QRectF(option.rect).adjusted(0, 1, -2, -1)
        chosen, over = bool(option.state & QStyle.StateFlag.State_Selected), bool(option.state & QStyle.StateFlag.State_MouseOver)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if (chosen or over) and kind != EMPTY:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.SELECTED if chosen else "#131A21"))
            p.drawRoundedRect(r, theme.R_MARK, theme.R_MARK)
        x = r.left() + 6
        if kind == FOLDER:
            icons.paint(p, "folder", QRectF(x, r.center().y() - 8, 16, 16), QColor(theme.FOCUS if option.state & QStyle.StateFlag.State_Open else theme.MUTED), 1.4)
            x += 22
        elif kind == NOTE:
            sign = self.tree.page.map.sign_of(index.data(PATH))                    # the note's own sign on the map
            ground = theme.SELECTED if chosen else "#131A21" if over else theme.CANVAS
            mark(p, QPointF(x + 7, r.center().y()), 4.6 if sign and sign[1] else 3.6, sign[0] if sign else theme.FAINT, bool(sign and sign[1]), ground=ground)
            x += 20
        side = str(index.data(SUB) or "") if kind != HIT else ""
        small = QFontMetricsF(theme.ui_font(12))
        room = r.right() - 8 - x
        if side:
            w = small.horizontalAdvance(side)
            p.setFont(theme.ui_font(12))
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(r.right() - 8 - w, r.top(), w + 1, r.height()), int(Qt.AlignmentFlag.AlignVCenter), side)
            room -= w + 8
        font = theme.ui_font(14 if kind != EMPTY else 13, QFont.Weight.Medium if kind in (FOLDER, HIT) else QFont.Weight.Normal)
        p.setFont(font)
        p.setPen(QColor(theme.MUTED if kind == EMPTY else theme.TEXT if chosen or kind in (FOLDER, HIT) else theme.TEXT_2))
        top = QRectF(x, r.top() + 5, room, 18) if kind == HIT else QRectF(x, r.top(), room, r.height())
        p.drawText(top, int(Qt.AlignmentFlag.AlignVCenter), QFontMetricsF(font).elidedText(index.data(Qt.ItemDataRole.DisplayRole) or "", Qt.TextElideMode.ElideRight, room))
        if kind == HIT:
            self._excerpt(p, QRectF(x, r.top() + 23, room, 32), index.data(SUB) or "")
        p.restore()

    @staticmethod
    def _excerpt(p: QPainter, r: QRectF, words: str) -> None:
        """Two lines, the words that were looked for in bright letters."""
        plain, strong = theme.ui_font(12), theme.ui_font(12, QFont.Weight.DemiBold)
        x, y, on = r.left(), r.top(), False
        for piece in words.replace("\x02", "\n\x02").replace("\x03", "\n\x03").split("\n"):
            if piece[:1] in ("\x02", "\x03"):
                on, piece = piece[0] == "\x02", piece[1:]
            font = strong if on else plain
            fm = QFontMetricsF(font)
            p.setFont(font)
            p.setPen(QColor(theme.FOCUS if on else theme.MUTED))
            for word in piece.replace(" ", " \n").split("\n"):
                w = fm.horizontalAdvance(word)
                if x + fm.horizontalAdvance(word.rstrip()) > r.right() and x > r.left():
                    x, y = r.left(), y + 16
                    if y > r.top() + 17:
                        return
                p.drawText(QPointF(x, y + 12), word)
                x += w

    def setEditorData(self, editor, index) -> None:  # noqa: N802
        editor.setText(index.data(Qt.ItemDataRole.DisplayRole))
        QTimer.singleShot(0, editor.selectAll)

    def updateEditorGeometry(self, editor, option, _index) -> None:  # noqa: N802
        editor.setGeometry(option.rect.adjusted(20, 0, -2, 0))


class _Tree(QTreeWidget):
    """Rows that can be dragged onto a folder; the page moves the file, the folder then shows it."""

    def __init__(self, page: "KnowledgePage") -> None:
        super().__init__()
        self.page = page
        self.setHeaderHidden(True)
        self.setIndentation(14)
        self.setItemDelegate(_Rows(self))
        self.setMouseTracking(True)
        self.setExpandsOnDoubleClick(False)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setAccessibleName("Notes and folders")
        self.setStyleSheet("QTreeWidget { selection-background-color: transparent; } QTreeWidget::item:selected { background: transparent; }")
        self.itemEntered.connect(lambda i, _c: page.map.point(i.data(0, PATH) if i.data(0, KIND) in (NOTE, HIT) else ""))

    def drawBranches(self, p, r, index) -> None:  # noqa: N802
        if self.model().hasChildren(index):                                        # (a chosen note paints its own row, without a step at its left)
            super().drawBranches(p, r, index)

    def leaveEvent(self, e) -> None:  # noqa: N802
        self.page.map.point("")
        super().leaveEvent(e)

    def dropEvent(self, e) -> None:  # noqa: N802
        source, onto = self.currentItem(), self.itemAt(e.position().toPoint())
        e.setDropAction(Qt.DropAction.IgnoreAction)                                # the tree follows the folder, not the hand
        e.accept()
        if source is None or source.data(0, KIND) not in (NOTE, FOLDER) or self.page.shelf.current != "files":
            return
        to = "" if onto is None else onto.data(0, PATH) if onto.data(0, KIND) == FOLDER else onto.data(0, PATH).rpartition("/")[0]
        path = source.data(0, PATH)
        QTimer.singleShot(0, lambda: self.page.move_to(path, to))


class _Go(QAbstractButton):
    """One line that leads somewhere, with the sign the note has on the map."""

    def __init__(self, words: str, do, tip: str = "", path: str = "", inset: int = 0) -> None:
        super().__init__()
        self.words, self.path, self.inset, self.sign = words, path, inset, None
        self.setFixedHeight(27)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(words)
        self.setToolTip(as_text(tip or words))
        self.clicked.connect(lambda _c=False: do())
        self.anim = Anim(self)
        self.anim.track("hover")

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(120, 27)

    def enterEvent(self, e) -> None:  # noqa: N802
        self.anim.go("hover", 1.0, 110, motion.RELEASE)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: N802
        self.anim.go("hover", 0.0, 180, motion.RELEASE)
        super().leaveEvent(e)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        hover = max(self.anim.value("hover"), 1.0 if self.hasFocus() else 0.0)
        ground = _mixc(theme.CANVAS, theme.RAISED, hover)
        if hover > 0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(ground)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0, 0.5, -2, -0.5), theme.R_MARK, theme.R_MARK)
        x = 8.0 + self.inset
        if self.path:
            color, own = self.sign or (theme.FAINT, False)
            mark(p, QPointF(x + 5, self.height() / 2), 4.4 if own else 3.4, color, own, ground=ground.name())
            x += 18
        font = theme.ui_font(13)
        p.setFont(font)
        p.setPen(_mixc(theme.TEXT_2, theme.TEXT, hover))
        room = self.width() - x - 8
        p.drawText(QRectF(x + 2 * hover, 0, room, self.height()), int(Qt.AlignmentFlag.AlignVCenter), QFontMetricsF(font).elidedText(self.words, Qt.TextElideMode.ElideRight, room))


class _Side(QWidget):
    """The column beside the note: as wide as the owner made it, narrower before the window has to grow."""

    wide = 330

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.wide + 25, 400)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(200, 120)


class _Tall(QWidget):
    """Holds the map: as high as the owner made it while there is room, and no reason for the window to stay that high."""

    tall = 0

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(super().sizeHint().width(), self.tall) if self.tall else super().sizeHint()


class KnowledgePage(QWidget):
    navigate = Signal(dict)
    on_stage = Signal(dict)                                                       # a picture of a note, as a visual

    def __init__(self, services) -> None:
        super().__init__()
        self.setObjectName("page")
        self.s, self.k = services, services.knowledge
        self._open_folders: set[str] = set()
        self.big = False                                                           # the map has the whole room
        self._shown_note = ""
        self._facts: list[tuple[int, str]] = []
        self._building = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(*theme.PAGE)
        outer.setSpacing(12)
        head = self._top = QHBoxLayout()
        head.setSpacing(16)
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(label("Knowledge", "title", wrap=False))
        self.about = label("", "muted")
        words.addWidget(self.about)
        head.addLayout(words, 1)
        self.view = _Tabs([("note", "Notes"), ("review", "Review")])
        self.view.changed.connect(lambda _v: (self.enlarge(False), self._show_view()))
        head.addWidget(self.view, 0, Qt.AlignmentFlag.AlignTop)
        self.map_button = IconButton("dock", "The map beside the note")
        self.map_button.setCheckable(True)
        self.map_button.clicked.connect(lambda: self.show_map(self.map_button.isChecked()))
        head.addWidget(self.map_button, 0, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(head)

        self.whole = QStackedWidget()
        outer.addWidget(self.whole, 1)
        self.whole.addWidget(self._make_empty())
        work = QWidget()
        cols = QHBoxLayout(work)
        cols.setContentsMargins(0, 0, 0, 0)
        cols.setSpacing(theme.GAP_L)
        self.whole.addWidget(work)

        self.map = GraphView(self.k)
        side = QVBoxLayout()
        side.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(4)
        self.q = QLineEdit()
        self.q.setPlaceholderText("Search")
        self.q.setClearButtonEnabled(True)
        self.q.setToolTip("Words, \u201cexact words\u201d, -without, tag:name, folder:name, title:word, confidence:confirmed, is:stale, is:open, is:alone   (Ctrl+P)")
        self.q.setAccessibleName("Search the notes")
        self.q.textChanged.connect(lambda _t: self._wait.start())
        self.q.returnPressed.connect(self._open_first)
        top.addWidget(self.q, 1)
        self.add = IconButton("plus", "New note or folder")
        self.add.clicked.connect(self._add_menu)
        top.addWidget(self.add)
        side.addLayout(top)
        self.shelf = _Tabs([("files", "Files"), ("recent", "Recent"), ("pinned", "Pinned"), ("tags", "Tags")], 13)
        self.shelf.changed.connect(lambda _s: self._list())
        side.addWidget(self.shelf)
        self.tree = _Tree(self)
        self.tree.itemClicked.connect(self._on_click)
        self.tree.itemActivated.connect(self._on_click)
        self.tree.itemExpanded.connect(lambda i: self._open_folders.add(i.data(0, PATH)))
        self.tree.itemCollapsed.connect(lambda i: self._open_folders.discard(i.data(0, PATH)))
        self.tree.customContextMenuRequested.connect(self._row_menu)
        self.tree.itemChanged.connect(self._renamed)
        side.addWidget(self.tree, 1)
        holder = QWidget()
        holder.setFixedWidth(SIDE_W)
        side.setContentsMargins(0, 0, 0, 0)
        holder.setLayout(side)
        self._files_side, self._under_files = holder, side
        cols.addWidget(holder)

        self.middle = QStackedWidget()
        self.note = NoteView(self.k)
        self.note.follow.connect(self.follow)
        self.note.tag.connect(lambda t: self.q.setText(f"tag:{t}"))
        self.note.menu.connect(self._note_menu)
        self.note.changed.connect(self._on_note)
        self.note.picture.connect(self._show_picture)
        self.note.web = self.search_picture
        self.note.use_voice(getattr(services, "speech", None))
        blank = QWidget()
        inner = QVBoxLayout(blank)
        inner.addStretch(1)
        self.hint = label("Choose a note on the left, or make a new one with Ctrl+N.", "muted")
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        inner.addWidget(self.hint)
        inner.addStretch(1)
        self.review = ReviewView(self.k)
        self.review.opened.connect(self.open_note)
        for w in (blank, self.note, self.review):
            self.middle.addWidget(w)
        cols.addWidget(self.middle, 1)
        cols.addWidget(self._make_right())

        self._wait = QTimer(self, interval=130, singleShot=True)
        self._wait.timeout.connect(self._list)
        self._later = QTimer(self, interval=60, singleShot=True)           # many news in a row are drawn once
        self._later.timeout.connect(self.refresh)
        self.k.changed.connect(self._on_changed)
        self.k.opened.connect(self._on_opened)
        self._keys = {}
        for keys, do in (("Ctrl+N", lambda: self.new_note()), ("Ctrl+P", self.q.setFocus), ("Ctrl+G", lambda: self.enlarge(not self.big)),
                         ("Escape", lambda: self.enlarge(False))):
            self._keys[keys] = QShortcut(QKeySequence(keys), self, activated=do)
            self._keys[keys].setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._keys["Escape"].setEnabled(False)                                     # only while the map is large
        self._fresh = True
        self.s.config.subscribe(self._on_config)
        self._place()

    def _make_right(self) -> QWidget:
        """The map with its own small head, and under it what is joined with the open note."""
        self.map.look = self._look()
        self.map.memory = self._learned
        self.map.opened.connect(self._from_map)
        self.map.learned.connect(lambda n: self.navigate.emit({"page": "memory", "memory": n}))
        self.map.slots_changed.connect(self._keep_slots)
        self.map.shown.connect(self._signs)
        self.map_box = _Tall()
        inner = QVBoxLayout(self.map_box)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(4)
        head = QHBoxLayout()
        head.setSpacing(0)
        self.map_words = label("Map", "section", wrap=False)
        self.map_words.setContentsMargins(8, 0, 0, 0)
        head.addWidget(self.map_words, 1)
        self.look_button = IconButton("drop", "Colours and what the map shows", size=QSize(30, 28))
        self.look_button.clicked.connect(self._open_look)
        self.big_button = IconButton("maximize", "Give the map the whole room   (Ctrl+G)", size=QSize(30, 28))
        self.big_button.clicked.connect(lambda: self.enlarge(not self.big))
        head.addWidget(self.look_button)
        head.addWidget(self.big_button)
        inner.addLayout(head)
        inner.addWidget(self.map, 1)
        self.info = ScrollColumn(spacing=4)
        self.right = _Side()
        self.grip = _Grip(self.right, True, "Width of the map")
        self.grip.setFixedWidth(9)
        self.grip.dragged.connect(lambda x: self._widen(self.right.width() - x - self.right.layout().contentsMargins().left(), False))
        self.grip.released.connect(lambda: self._widen(self.right.wide, True))
        row = QHBoxLayout(self.right)
        row.setContentsMargins(8, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(self.grip)
        self._beside = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        self._beside.setSpacing(4)
        self.sill = _Grip(self.right, False, "Height of the map")                          # between the map and what is joined with the note
        self.sill.dragged.connect(lambda y: self._heighten(y - self._beside.geometry().top(), self._beside.geometry().height()))
        self.sill.released.connect(lambda: self.s.config.set("knowledge.look.map_share", round(self._share, 3)))
        self._beside.addWidget(self.map_box)
        self._beside.addWidget(self.sill)
        self._beside.addWidget(self.info, 1)
        row.addLayout(self._beside, 1)
        self.low_sill = _Grip(self._files_side, False, "Height of the map")                # ... and in a narrow window between the files and the map
        self.low_sill.dragged.connect(lambda y: self._heighten(self._files_side.height() - y, self._files_side.height()))
        self.low_sill.released.connect(lambda: self.s.config.set("knowledge.look.map_low", round(self._low, 3)))
        for sill in (self.sill, self.low_sill):
            sill.setFixedHeight(9)
        self._under_files.addWidget(self.low_sill)
        self._share, self._low = (float(self.s.config.get(f"knowledge.look.{k}", v)) for k, v in (("map_share", 0.6), ("map_low", 0.5)))
        self.right.wide = int(self.s.config.get("knowledge.look.map_width", 330))
        return self.right

    # -- the map -----------------------------------------------------------------------------------------------------------
    def _look(self) -> dict:
        return dict(self.s.config.get("knowledge.look", {}) or {})

    def _on_config(self, key: str) -> None:
        if key.startswith("knowledge.look"):
            try:
                self.map.set_look(self._look())
                self._signs()
                self._place()
            except RuntimeError:                                                   # the page is gone; its subscription outlives it
                pass

    def _learned(self) -> list[tuple[int, str]]:
        """What Arnold keeps about its owner without a note of it; standing rules are not about anybody."""
        store = getattr(self.s, "memory", None)
        try:
            self._facts = [(m["id"], m["text"]) for m in store.memories(("accepted",), 200) if m["kind"] != "procedural"] if store is not None else []
        except Exception:  # noqa: BLE001 - the map without them, rather than no map
            self._facts = []
        return self._facts

    def _keep_slots(self, slots: list) -> None:
        self.s.config.set("knowledge.look.slots", slots)
        if self._menu() is not None:
            self._menu().set_slots(slots)

    def _menu(self) -> Optional[MapLook]:
        return next(iter(self.findChildren(MapLook)), None)

    def _open_look(self) -> None:
        menu = MapLook(self._look(), self.map.graph.groups, self)
        menu.changed.connect(self._restyle)
        menu.open_at(self.look_button)

    def _restyle(self, look: dict, done: bool) -> None:
        look = {**self._look(), **look}
        self.map.set_look(look)
        self._signs()
        if done:
            self.s.config.set("knowledge.look", {**look, "slots": self.map.look["slots"]})

    def _signs(self) -> None:
        """The colours of the map in the list and beside the names of what is joined."""
        self.tree.viewport().update()
        for w in self.info.body.findChildren(_Go):
            w.sign = self.map.sign_of(w.path)
            w.update()

    def show_map(self, on: bool) -> None:
        self.s.config.set("knowledge.look.map", on)
        if not on:
            self.enlarge(False)
        self._place()

    def enlarge(self, on: bool) -> None:
        """The map takes the note's place, or gives it back; its dots glide from where they stood."""
        if on == self.big or self.k.index is None:
            return

        def middle() -> QPointF:
            return QPointF(self.map.mapTo(self, self.map.rect().center()))

        shown, before, view, held = self.map.isVisible(), middle(), self.map.view, self.map.hasFocus()
        self.big = on
        if on and not self.s.config.get("knowledge.look.map", True):
            self.s.config.set("knowledge.look.map", True)
        self._place()
        for part in (self, self.whole.currentWidget(), self.right, self.map_box):
            part.layout().activate()
        if shown and self.map.isVisible():
            self.map.regrow(view, before - middle())
        if on:
            self.map.setFocus()
        elif held:
            self.tree.setFocus()

    def _widen(self, width: float, done: bool) -> None:
        self.right.wide = int(min(self._most(), max(MAP_LEAST, width)))
        self.right.updateGeometry()
        if done:
            self.s.config.set("knowledge.look.map_width", self.right.wide)

    def _heighten(self, height: float, of: int) -> None:
        """The hand on the line under the map (over it in a narrow window): the map gets so much of the height."""
        share = height / max(1, of)
        if self.map_box.parentWidget() is self.right:
            self._share = min(MAP_SHARE[1], max(MAP_SHARE[0], share))
        else:
            self._low = min(MAP_LOW[1], max(MAP_LOW[0], share))
        self._place()

    def _room(self) -> int:
        """The height under the page's head."""
        return self.height() - theme.PAGE[1] - theme.PAGE[3] - self._top.sizeHint().height() - self.layout().spacing()

    def _most(self) -> int:
        return max(MAP_LEAST, self.width() - theme.PAGE[0] - theme.PAGE[2] - SIDE_W - 2 * theme.GAP_L - NOTE_W - 25)

    def _make_empty(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.addStretch(1)
        box.addWidget(label("A folder of notes Arnold can know", "subtitle"))
        self.why = label("", "muted")
        box.addWidget(self.why)
        line = QHBoxLayout()
        line.addWidget(button("Choose a folder\u2026", "primary", self.choose_folder))
        line.addStretch(1)
        box.addLayout(line)
        box.addStretch(2)
        return page

    # -- what there is -------------------------------------------------------------------------------------------------
    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        known = self._facts
        if self._fresh:
            self.refresh()
        elif self._learned() != known:                                              # something was learned or forgotten meanwhile
            self.map.refresh()

    def _on_opened(self) -> None:
        self.note.close_note()
        self._open_folders.clear()
        self.map.reset()
        self._on_changed(None)

    def _on_changed(self, what) -> None:
        """News of the vault, whoever made them: the open note first, the lists and the map once things are quiet."""
        if what is not None and self.note.path:
            path = self.note.path
            to = dict(what.renamed).get(path)
            if to:
                self.note.moved(to)
            elif path in what.removed:
                self.note.vanished()
            if self.note.path in what.changed or self.note.path in what.added:
                self.note.look()
        self._later.start()

    def refresh(self) -> None:
        if not self.isVisible():
            self._fresh = True
            return
        self._fresh = False
        index = self.k.index
        self.whole.setCurrentIndex(1 if index is not None else 0)
        if index is None:
            self.about.setText("Your own Markdown notes, as a part of Arnold")
            self.why.setText(f"{self.k.error} Choose it again, or another one." if self.k.error else "Any folder with Markdown files, for example an Obsidian vault. The files stay "
                             "where they are and stay yours: Arnold reads and writes them in place, on this computer.")
            return
        notes = index.notes
        joined = sum(len(index.outgoing(p)[0]) for p in list(notes))
        self.about.setText(f"{len(notes)} note{'s' * (len(notes) != 1)}, {joined} link{'s' * (joined != 1)}, in the folder {index.files.root.name}")
        self._list()
        self.map.refresh()
        if self.view.current == "review":
            self.review.refresh()
        self._show_info()

    def _list(self) -> None:
        index = self.k.index
        if index is None or self.tree.state() == QAbstractItemView.State.EditingState:
            return
        text, self._building = self.q.text().strip(), True
        bar = self.tree.verticalScrollBar()
        at = bar.value()
        self.tree.clear()
        self.tree.setRootIsDecorated(not text and self.shelf.current == "files" and bool(index.folders))
        self.shelf.setVisible(not text)
        if text:
            hits = self.k.search(text, 60)
            for h in hits:
                where = h.heading + ": " * bool(h.excerpt) if h.heading and h.heading != h.title else ""
                item = self._row(self.tree, HIT, h.path, h.title, where + h.excerpt)
                item.setData(0, SUB + 1, h.heading)
            if not hits:
                self._row(self.tree, EMPTY, "", "Nothing matches.")
            self.map.set_found({h.path for h in self.k.search(text, 100000)})
        else:
            self.map.set_found(None)
            {"files": self._files, "recent": self._recent, "pinned": self._pinned, "tags": self._tags}[self.shelf.current]()
        self._mark()
        bar.setValue(at)
        self._building = False

    def _row(self, parent, kind: str, path: str, words: str, side: str = "") -> QTreeWidgetItem:
        item = QTreeWidgetItem(parent, [words])
        item.setData(0, KIND, kind)
        item.setData(0, PATH, path)
        item.setData(0, SUB, side)
        flags = Qt.ItemFlag.ItemIsEnabled
        if kind != EMPTY:
            flags |= Qt.ItemFlag.ItemIsSelectable
        if kind in (FOLDER, NOTE):
            flags |= Qt.ItemFlag.ItemIsEditable | Qt.ItemFlag.ItemIsDragEnabled | Qt.ItemFlag.ItemIsDropEnabled
        item.setFlags(flags)
        return item

    def _files(self) -> None:
        index = self.k.index
        made: dict[str, object] = {"": self.tree}
        for f in sorted(index.folders, key=str.lower):
            up, _, name = f.rpartition("/")
            made[f] = self._row(made.get(up, self.tree), FOLDER, f, name)
        for p, n in sorted(index.notes.items(), key=lambda x: x[1].name.lower()):
            self._row(made.get(n.folder, self.tree), NOTE, p, n.name)
        for f, item in made.items():
            if f:
                item.setExpanded(f in self._open_folders)
        if len(made) == 1 and not index.notes:
            self._row(self.tree, EMPTY, "", "No notes yet." if index.loaded else "Reading the folder\u2026")

    def _recent(self) -> None:
        stamps, today = self.k.index.stamps, _dt.date.today()
        for p in sorted(stamps, key=lambda x: -stamps[x][0])[:60]:
            day = _dt.datetime.fromtimestamp(stamps[p][0] / 1e9)
            when = day.strftime("%H:%M") if day.date() == today else day.strftime("%b %d")
            self._row(self.tree, NOTE, p, p.rpartition("/")[2].removesuffix(".md"), when)

    @property
    def pins(self) -> list[str]:
        return list(self.s.config.get("knowledge.pinned", []) or [])

    def _pinned(self) -> None:
        there = [p for p in self.pins if p in self.k.index.notes]
        for p in there:
            self._row(self.tree, NOTE, p, self.k.index.notes[p].name)
        if not there:
            self._row(self.tree, EMPTY, "", "Right-click a note to pin it.")

    def _tags(self) -> None:
        for t, n in sorted(self.k.index.tags().items(), key=lambda x: (-x[1], x[0])):
            self._row(self.tree, TAG, t, f"#{t}", str(n))
        if not self.tree.topLevelItemCount():
            self._row(self.tree, EMPTY, "", "No tags yet.")

    def _rows(self):
        stack = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
        while stack:
            item = stack.pop()
            yield item
            stack += [item.child(i) for i in range(item.childCount())]

    def _mark(self) -> None:
        """The open note is the chosen row."""
        self.tree.blockSignals(True)
        here = next((i for i in self._rows() if i.data(0, KIND) in (NOTE, HIT) and i.data(0, PATH) == self.note.path), None) if self.note.path else None
        self.tree.setCurrentItem(here)
        self.tree.blockSignals(False)

    # -- going somewhere -----------------------------------------------------------------------------------------------
    def _on_click(self, item, _column: int = 0) -> None:
        kind, path = item.data(0, KIND), item.data(0, PATH)
        if kind == FOLDER:
            item.setExpanded(not item.isExpanded())
        elif kind == TAG:
            self.q.setText(f"tag:{path}")
        elif kind in (NOTE, HIT):
            self.open_note(path, item.data(0, SUB + 1) or "")

    def _open_first(self) -> None:
        self._wait.stop()
        self._list()
        item = self.tree.topLevelItem(0)
        if item is not None and item.data(0, KIND) == HIT:
            self._on_click(item)

    def open_note(self, path: str, heading: str = "") -> bool:
        if self.k.index is None or not self.note.open(path, heading):
            self._mark()
            return False
        self.view.select("note", tell=False)
        self.enlarge(False)
        self._show_view()
        up = path.rpartition("/")[0]
        while up:                                           # its folders open with it
            self._open_folders.add(up)
            up = up.rpartition("/")[0]
        for i in self._rows():
            if i.data(0, KIND) == FOLDER and i.data(0, PATH) in self._open_folders:
                i.setExpanded(True)
        self._mark()
        return True

    def follow(self, target: str) -> None:
        """A link in a note: to another note, to one that is not there yet, to what Arnold remembers, or to the web."""
        if target.startswith(MEMORY):
            mark = re.fullmatch(MEMORY + r"([mt])(\d{1,12})", target)
            if mark is None:                               # written by hand, and no memory: nothing to go to
                return
            self.navigate.emit({"page": "memory", "memory": int(mark[2]) if mark[1] == "m" else f"{OPEN}{mark[2]}"})
            return
        if urlsplit(target).scheme.lower() in ("http", "https", "mailto"):
            QDesktopServices.openUrl(QUrl(target))
            return
        name, _, heading = unquote(target).partition("#")
        if "://" in name or name.lower().startswith(("file:", "javascript:", "data:")) or self.k.index is None:
            return                                          # nothing else is ever opened from a note
        path = self.k.index.resolve(name, self.note.path) if name else self.note.path
        if path:
            self.open_note(path, heading)
        else:
            self.offer(name)

    def offer(self, name: str) -> None:
        if QMessageBox.question(self, "New note", as_text(f"There is no note called \u201c{name}\u201d yet. Make it?")) == QMessageBox.StandardButton.Yes:
            folder, _, last = name.rpartition("/")
            self._try(lambda: self.open_note(self.k.create(last, folder or self.note.path.rpartition("/")[0])))

    def _from_map(self, path: str, name: str) -> None:
        self.open_note(path) if path else self.offer(name)

    def _show_view(self) -> None:
        where = self.view.current
        self.middle.setCurrentIndex(2 if where == "review" else 1 if self.note.path else 0)
        if where == "review":
            self.review.refresh()
        self.map.choose(self.note.path)
        self._place()

    def _on_note(self) -> None:
        self._show_view()
        self._mark()
        self._show_info()

    # -- pictures ---------------------------------------------------------------------------------------------------------
    def search_picture(self, words: str) -> PictureSearch:
        look = PictureSearch(self.s, words, self)
        look.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        look.picked.connect(lambda raw, name, caption, credit: self.note.add_pictures([(raw, name, caption, credit)]))
        look.open()
        return look

    def _show_picture(self, rel: str, words: str) -> None:
        """A picture of the open note, large, on the stage."""
        said = words or next((c for t, c in P.in_text(self.note.text.toPlainText()) if t.rsplit("/", 1)[-1] == rel.rsplit("/", 1)[-1]), "")
        self.show_picture(rel, said, self.note.path)

    def show_picture(self, rel: str, words: str = "", note: str = "") -> None:
        name = P.tidy(rel.rsplit("/", 1)[-1])
        run_in_background(lambda: self.k.picture_visual([P.Picture(rel, words or name, note)], name), lambda spec: self.on_stage.emit(spec) if spec else None)

    # -- changing the folder ------------------------------------------------------------------------------------------
    def _try(self, do) -> bool:
        try:
            do()
            return True
        except VaultError as exc:
            QMessageBox.warning(self, "Knowledge", as_text(str(exc)))
            return False

    def _free(self, folder: str, name: str, end: str = "") -> str:
        n, out, at = 1, name, f"{folder}/" if folder else ""
        while self.k.files.exists(f"{at}{out}{end}") or f"{at}{out}" in self.k.index.folders:
            n += 1
            out = f"{name} {n}"
        return out

    def _here(self) -> str:
        """Where something new goes: into the chosen folder, or beside the chosen note."""
        item = self.tree.currentItem()
        if item is not None and item.data(0, KIND) == FOLDER:
            return item.data(0, PATH)
        return self.note.path.rpartition("/")[0]

    def new_note(self, folder: Optional[str] = None) -> None:
        if self.k.index is None:
            return
        folder = self._here() if folder is None else folder

        def make() -> None:
            path = self.k.create(self._free(folder, "Untitled", ".md"), folder)
            if self.open_note(path):
                if self.note.modes.current == "read":
                    self.note.modes.select("edit")
                self._name(path)

        self._try(make)

    def new_folder(self, up: Optional[str] = None) -> None:
        up = self._here() if up is None else up
        path = f"{up}/" * bool(up) + self._free(up, "New folder")
        if self._try(lambda: self.k.make_folder(path)):
            self._open_folders.add(up)
            self._name(path)

    def _name(self, path: str) -> None:
        """Show it among the files, with its name ready to be typed."""
        self.q.clear()
        self.shelf.select("files", tell=False)
        self._wait.stop()
        self._later.stop()
        self._list()
        item = next((i for i in self._rows() if i.data(0, PATH) == path and i.data(0, KIND) in (NOTE, FOLDER)), None)
        if item is not None:
            self.tree.setCurrentItem(item)
            self.tree.scrollToItem(item)
            self.tree.setFocus()
            self.tree.editItem(item)

    def _renamed(self, item, _column: int) -> None:
        if self._building or item.data(0, KIND) not in (NOTE, FOLDER):
            return
        path, name = item.data(0, PATH), item.text(0).strip()
        end = ".md" if item.data(0, KIND) == NOTE else ""
        up = path.rpartition("/")[0]
        to = f"{up}/" * bool(up) + name.replace("/", "-") + end
        if name and to != path:
            QTimer.singleShot(0, lambda: self._rename(path, to))
        self._later.start()

    def _rename(self, path: str, to: str) -> None:
        if self.note.path and not self.note.flush():
            self._later.start()
            return
        self._try(lambda: self.k.rename(path, to))
        self._open_folders = {to + f[len(path):] if f == path or f.startswith(path + "/") else f for f in self._open_folders}
        pins = [to + p[len(path):] if p == path or p.startswith(path + "/") else p for p in self.pins]
        if pins != self.pins:
            self.s.config.set("knowledge.pinned", pins)
        self._later.start()

    def move_to(self, path: str, folder: str) -> None:
        to = f"{folder}/" * bool(folder) + path.rpartition("/")[2]
        if to != path:
            self._open_folders.add(folder)
            self._rename(path, to)

    def delete(self, path: str) -> None:
        inside = [p for p in self.k.index.notes if p.startswith(path + "/")]
        back = self.k.index.backlinks(path)
        name = path.rpartition("/")[2].removesuffix(".md")
        words = f"Move \u201c{name}\u201d to the vault's trash?"
        if inside:
            words += f" It holds {len(inside)} note{'s' * (len(inside) != 1)}."
        elif back:
            words += f" {len(back)} other note{'s link' if len(back) != 1 else ' links'} to it."
        if QMessageBox.question(self, "Delete", as_text(words + "\n\nIt stays in the folder .trash and can be put back from there.")) != QMessageBox.StandardButton.Yes:
            return
        if (path == self.note.path or self.note.path in inside) and not self.note.flush():
            return
        self._try(lambda: self.k.delete(path))

    def pin(self, path: str) -> None:
        self.s.config.set("knowledge.pinned", [p for p in self.pins if p != path] if path in self.pins else self.pins + [path])
        self._later.start()

    def choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Folder with your notes", str(self.k.folder or ""))
        if folder and self.note.flush():
            self.k.choose(folder)

    # -- menus ----------------------------------------------------------------------------------------------------------
    def _add_menu(self) -> None:
        menu = QMenu(self)
        menu.addAction("New note\tCtrl+N", lambda: self.new_note())
        menu.addAction("New folder", lambda: self.new_folder())
        menu.addSeparator()
        menu.addAction("Use another folder\u2026", self.choose_folder)
        self._run(menu, self.add.mapToGlobal(self.add.rect().bottomLeft()))

    @staticmethod
    def _run(menu: QMenu, at) -> None:
        menu.exec(at)
        menu.deleteLater()

    def _row_menu(self, pos) -> None:
        item, menu = self.tree.itemAt(pos), QMenu(self)
        kind, path = (item.data(0, KIND), item.data(0, PATH)) if item is not None else (None, "")
        if kind in (NOTE, HIT):
            menu.addAction("Open", lambda: self.open_note(path))
            self._note_actions(menu, path)
        elif kind == FOLDER or kind is None:
            menu.addAction("New note here", lambda: self.new_note(path))
            menu.addAction("New folder here", lambda: self.new_folder(path))
            if path:
                menu.addSeparator()
                menu.addAction("Rename", lambda: self._name(path))
                self._move_menu(menu, path)
                menu.addAction("Move to trash", lambda: self.delete(path))
        else:
            menu.deleteLater()
            return
        self._run(menu, self.tree.viewport().mapToGlobal(pos))

    def _note_menu(self, menu: QMenu) -> None:
        self._note_actions(menu, self.note.path)

    def _note_actions(self, menu: QMenu, path: str) -> None:
        menu.addAction("Unpin" if path in self.pins else "Pin", lambda: self.pin(path))
        menu.addAction("Copy link", lambda: QGuiApplication.clipboard().setText(f"[[{path.rpartition('/')[2].removesuffix('.md')}]]"))
        menu.addSeparator()
        menu.addAction("Rename", lambda: self._name(path))
        self._move_menu(menu, path)
        menu.addAction("Move to trash", lambda: self.delete(path))

    def _move_menu(self, menu: QMenu, path: str) -> None:
        sub, here = menu.addMenu("Move to"), path.rpartition("/")[0]
        for f in ["", *sorted(self.k.index.folders, key=str.lower)]:
            if f != here and f != path and not f.startswith(path + "/"):
                sub.addAction(f.replace("/", " \u203a ") or "Top level", lambda to=f: self.move_to(path, to))
        sub.setEnabled(not sub.isEmpty())

    # -- what is joined with the note ---------------------------------------------------------------------------------------
    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._place()

    def _place(self) -> None:
        """Where the map stands: beside the note, under the files where the page is narrow, or in the note's place."""
        on, wide = bool(self.s.config.get("knowledge.look.map", True)), self.width() >= WIDE
        beside, across = wide or self.big, wide and self.big
        on_note = self.view.current == "note" and bool(self.note.path)
        home = self.right if beside else self._files_side
        if self.map_box.parentWidget() is not home:
            if beside:
                self._beside.insertWidget(0, self.map_box)
            else:
                self._under_files.addWidget(self.map_box)
        for held, name in ((self.sill, "map_share"), (self.low_sill, "map_low")):
            if not held._held:
                setattr(self, "_share" if held is self.sill else "_low", float(self.s.config.get(f"knowledge.look.{name}", 0.6 if held is self.sill else 0.5)))
        self._beside.setDirection(QBoxLayout.Direction.LeftToRight if across else QBoxLayout.Direction.TopToBottom)
        self._beside.setSpacing(theme.GAP_L if across else 4)
        self.info.setMaximumWidth(260 if across else 16777215)
        self.right.wide = min(int(self.s.config.get("knowledge.look.map_width", 330)), self._most()) if not self.grip._held else self.right.wide
        self.right.updateGeometry()
        self.middle.setVisible(not self.big)
        self.map_box.setVisible(on)
        joined = on and wide and on_note and (across or self.height() >= INFO_FROM)
        self.info.setVisible(joined)
        self.sill.setVisible(joined and not across)
        self.low_sill.setVisible(on and not beside)
        room, tall = self._room(), 0
        if joined and not across:
            tall = max(MAP_TALL, min(round(self._share * room), room - 90))
        elif not beside:
            tall = max(MAP_TALL, min(round(self._low * room), room - 190))
        self.map_box.tall = tall
        self.map_box.setMinimumHeight(min(tall, MAP_TALL))
        self.map_box.setMaximumHeight(tall or 16777215)
        self.map_box.updateGeometry()
        self.right.setVisible(on and beside)
        self.grip.setVisible(not self.big)
        self.map_button.setChecked(on)
        self.big_button.set_icon("restore" if self.big else "maximize")
        self.big_button.setToolTip("Back beside the note   (Ctrl+G)" if self.big else "Give the map the whole room   (Ctrl+G)")
        self._keys["Escape"].setEnabled(self.big)

    def _go(self, words: str, do, tip: str = "", path: str = "", inset: int = 0) -> QWidget:
        go = _Go(words, do, tip, path, inset)
        go.sign = self.map.sign_of(path)
        return go

    def _show_info(self) -> None:
        self.info.clear()
        index, path = self.k.index, self.note.path
        note = index.notes.get(path) if index is not None else None
        if note is None:
            self._shown_note = ""
            return
        come: list[QWidget] = []

        def part(title: str, rows: list[QWidget], none: str = "") -> None:
            if rows or none:
                head = label(f"{title}  {len(rows)}" if rows and title != "This note" else title, "section")
                head.setContentsMargins(8, 10, 0, 2)
                self.info.add(head)
                for w in rows:
                    self.info.add(w)
                come.extend([head, *rows])
                if not rows:
                    w = label(none, "faint")
                    w.setContentsMargins(8, 0, 0, 0)
                    self.info.add(w)

        def goes(p: str) -> QWidget:
            line = next((ln.strip() for ln in index.text(path if p in there else p).split("\n") if (index.notes[p].name if p in there else note.name) in ln), "")
            return self._go(index.notes[p].name, lambda: self.open_note(p), line[:300], p)

        there, gone = index.outgoing(path)
        part("Linked from", [goes(p) for p in index.backlinks(path)], "No note links here yet.")
        part("Links to", [goes(p) for p in there], "No links to other notes.")
        part("Not written yet", [self._go(name, lambda n=name: self.offer(n), "No note has this name: click to make it") for name in gone])
        part("Related", [self._go(index.notes[p].name, lambda q=p: self.open_note(q), "Shares tags or neighbours", p) for p in index.related(path)])
        part("Headings", [self._go(s.heading, lambda h=s.heading: self.note.go(h), inset=10 * (s.level - 1)) for s in note.sections if s.heading])
        part("Tags", [self._go(f"#{t}", lambda x=t: self.q.setText(f"tag:{x}")) for t in note.tags])
        changed = _dt.datetime.fromtimestamp(index.stamps[path][0] / 1e9)
        facts = [f"{note.words} words", f"Saved {changed:%Y-%m-%d %H:%M}"] + [f"{str(k).capitalize()}: {v}" for k, v in note.front.items() if k not in ("tags", "aliases") and not isinstance(v, (dict, list))]
        rows = []
        for f in facts:
            w = label(f, "faint")
            w.setContentsMargins(8, 0, 0, 0)
            rows.append(w)
        part("This note", rows)
        if path != self._shown_note:                                                   # another note: it comes in, once
            self._shown_note = path
            if self.isVisible():
                stagger_in([self.note], 0, 240, 6)
                stagger_in(come[:16], 16, 240, 6)
