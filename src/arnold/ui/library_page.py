"""Library: everything Arnold can draw, as cards with a miniature of a real example.

The cards are the model pages' deck with another face (``model_deck``). A click puts the example on the stage, where
it is as alive as any answer's visual; "Ask for one" writes the start of the question into the chat.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QButtonGroup, QLineEdit, QPushButton, QVBoxLayout, QWidget

from ..visual import library
from . import icons, theme, visual_sketch
from .model_deck import Card, ModelDeck, _font, _say
from .widgets import flow, label, page_header

ASK = "Ask for one"


class ItemCard:
    __slots__ = ("view", "ident", "title", "whole", "item", "start", "since")

    def __init__(self, view: dict) -> None:
        self.view, self.item = view, view["item"]
        self.ident = self.item.id
        self.title = self.whole = self.item.name
        self.start, self.since = None, 0.0


class Shelf(ModelDeck):
    asked = Signal(str)
    CARD, LEAST, HIGH = ItemCard, 206.0, 196.0

    def __init__(self) -> None:
        super().__init__("grid")
        self.canvas.setAccessibleName("Everything Arnold can draw")
        self._pictures: dict[tuple, QPixmap] = {}

    def tip(self, c: Card) -> str:
        return f"{c.item.name}\n{c.item.use}"

    @staticmethod
    def _ask_box(r: QRectF) -> QRectF:
        return QRectF(r.right() - 98, r.bottom() - 32, 90, 26)

    def released(self, e) -> None:
        i = self.hit(e.position())
        if i >= 0 and self._press is not None and self.cards[i].item.ask and self._ask_box(self.rect_of(i)).contains(e.position()):
            self._press = None
            self.asked.emit(self.cards[i].item.ask)
            return
        super().released(e)

    def picture(self, c: ItemCard, w: int, h: int) -> QPixmap:
        """The miniature, drawn once for each size; while cards glide, the last size is used."""
        dpr = self.devicePixelRatioF()
        key = (c.ident, w, h, dpr)
        pic = self._pictures.get(key)
        if pic is None:
            pic = QPixmap(round(w * dpr), round(h * dpr))
            pic.setDevicePixelRatio(dpr)
            pic.fill(Qt.GlobalColor.transparent)
            p = QPainter(pic)
            visual_sketch.paint(p, QRectF(4, 4, w - 8, h - 8), library.spec(c.ident))
            p.end()
            if len(self._pictures) > 600:
                self._pictures.clear()
            self._pictures[key] = pic
        return pic

    def _card(self, p: QPainter, c: ItemCard, r: QRectF, hover: float, front: bool, ink=None) -> None:
        self._plate(p, r, hover, front)
        frame = QRectF(r.x() + 12, r.y() + 12, r.width() - 24, 96)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.CANVAS))
        p.drawRoundedRect(frame, theme.R_CONTROL, theme.R_CONTROL)
        wide = min(210, int(frame.width() // 20 * 20) - 8)                                 # few sizes, so few pictures are drawn anew
        pic = self.picture(c, wide, 84)
        p.drawPixmap(QPointF(frame.center().x() - wide / 2, frame.y() + 6), pic)
        x, w = r.x() + 14, r.width() - 28
        _say(p, x, r.y() + 118, w, c.item.name, 14, theme.TEXT, 500)
        lines = self._lines(c.item.use, int(w))
        for k, line in enumerate(lines):
            _say(p, x, r.y() + 139 + k * 15, w, line, 11, theme.MUTED)
        if c.item.ask and hover > 0:
            p.setOpacity(p.opacity() * hover)
            box = self._ask_box(r)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.RAISED))
            p.drawRoundedRect(box, theme.R_CONTROL, theme.R_CONTROL)
            _say(p, box.x() + 12, box.y() + 5, box.width() - 14, ASK, 12, theme.FOCUS)

    @staticmethod
    def _lines(text: str, w: int) -> list[str]:
        fm, out, line = _font(11, 400)[1], [], ""
        for word in text.split():
            if line and fm.horizontalAdvance(f"{line} {word}") > w:
                out.append(line)
                line = word
                if len(out) == 2:
                    break
            else:
                line = f"{line} {word}".strip()
        if len(out) == 2:
            return [out[0], out[1] + " " + line + "…"]
        return out + [line]


class LibraryPage(QWidget):
    opened = Signal(str)                    # an example to put on the stage
    asked = Signal(str)                     # the start of a question

    def __init__(self) -> None:
        super().__init__()
        self.shelf = ""
        self._filled = False
        box = QVBoxLayout(self)
        box.setContentsMargins(*theme.PAGE)
        box.setSpacing(12)
        box.addWidget(page_header("Library", "Everything Arnold can draw. Click a card to try its example on the stage, or ask for one about your own subject."))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search: ranking, flows, probability, gravity…")
        self.search.addAction(icons.icon("search", theme.MUTED, 16), QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(lambda _t: self.render())
        box.addWidget(self.search)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.chips: dict[str, QPushButton] = {}
        for key, words in [("", "All")] + [(k, n) for k, (n, _t) in library.SHELVES.items()]:
            b = QPushButton(words)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(f"QPushButton {{ background: transparent; border: 1px solid {theme.HAIRLINE}; border-radius: 12px; padding: 4px 12px; color: {theme.TEXT_2}; font-size: 12px; }} "
                            f"QPushButton:hover {{ border-color: {theme.SELECTED_EDGE}; color: {theme.TEXT}; }} "
                            f"QPushButton:checked {{ background: {theme.RAISED}; border-color: {theme.SELECTED_EDGE}; color: {theme.TEXT}; }}")
            b.clicked.connect(lambda _c=False, k=key: self.show_shelf(k))
            self.group.addButton(b)
            self.chips[key] = b
        self.chips[""].setChecked(True)
        shelves = QWidget()
        shelves.setLayout(flow(*self.chips.values()))
        box.addWidget(shelves)
        self.count = label("", "faint", wrap=False)
        box.addWidget(self.count)
        self.deck = Shelf()
        self.deck.clicked.connect(lambda model: self.opened.emit(model["id"]))
        self.deck.asked.connect(self.asked.emit)
        box.addWidget(self.deck, 1)

    def show_shelf(self, key: str) -> None:
        self.shelf = key
        self.chips[key].setChecked(True)
        self.deck.verticalScrollBar().setValue(0)
        self.render()

    def render(self) -> None:
        found = library.find(self.search.text(), self.shelf)
        self.count.setText(f"{len(found)} kinds of visual" if len(found) != 1 else "1 kind of visual")
        self.deck.say("Nothing here by that name. Try what it should show: ranking, change, share, flow…")
        self.deck.set_views([{"item": i, "model": {"id": i.id}} for i in found], animate=self.isVisible())

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._filled:                # nothing is read or drawn before the page is opened
            self._filled = True
            self.render()
        self.deck.enter()
