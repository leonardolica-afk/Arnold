"""Models as cards, four ways: a grid, a carousel, one large with the others under it (hero), and a list.

All cards are painted by one surface. Fifty cards as fifty widgets with six labels each had to be laid out again on every step of a
window being resized; here a new width is arithmetic (``grid``, ``rows``, ``fan``, ``hero`` below) and only what is in sight is
painted. A card has one rectangle it is going to and one it comes from: when the columns change, the filters change or another view
is chosen, everything glides there from wherever it is on the screen. A width that keeps the columns is followed at once.
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Optional

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QHBoxLayout, QScrollArea, QSizePolicy, QToolTip, QWidget

from ..models.hub import format_count, format_params, format_size
from ..models.names import quant_of, short_name
from . import icons, motion, theme
from .animated import Anim, reduced_motion
from .brands import SILVER, paint_mark
from .chrome import IconButton, _mixc
from .kit import EASE_OUT, CategoryBadge
from .model_detail import fits_shown
from .widgets import as_text

VIEWS = (("grid", "grid", "Cards"), ("carousel", "deck", "Carousel"), ("hero", "hero", "One large"), ("list", "rows", "List"))
GAP, LEAST, HIGH, ROW = 14.0, 236.0, 168.0, 62.0
GLIDE_MS, COME_S = 340, 0.32
BAR = 12.0                                              # room beside the scrollbar, always kept: a bar that appears must not change the columns
KEY = "ui.models_view"


# -- where the cards go (pure) ------------------------------------------------------------------------------------------
def columns(width: float, least: float = LEAST) -> int:
    return max(1, int((width + GAP) // (least + GAP)))


def grid(width: float, n: int, least: float = LEAST, high: float = HIGH) -> tuple[list[QRectF], float]:
    cols = columns(width, least)
    w = (width - GAP * (cols - 1)) / cols
    lines = -(-n // cols)
    return [QRectF((i % cols) * (w + GAP), (i // cols) * (high + GAP), w, high) for i in range(n)], max(0.0, lines * (high + GAP) - GAP)


def rows(width: float, n: int) -> tuple[list[QRectF], float]:
    return [QRectF(0, i * (ROW + 8), width, ROW) for i in range(n)], max(0.0, n * (ROW + 8) - 8)


def fan(width: float, height: float, n: int, at: float) -> list[tuple[QRectF, float]]:
    """The carousel: (rectangle, how clear its words are) of every card while card ``at`` is in front."""
    h = max(152.0, min(400.0, height - 42))
    w = max(200.0, min(330.0, width * 0.72))
    out = []
    for i in range(n):
        d = i - at
        far = abs(d)
        scale = 1.0 - 0.13 * min(far, 3.0)
        x = width / 2 + math.copysign(w * (0.98 * min(far, 1.0) + 0.60 * max(0.0, far - 1.0)), d)
        out.append((QRectF(x - w * scale / 2, 4 + h * (1 - scale) / 2, w * scale, h * scale), max(0.0, 1.0 - 0.42 * far)))
    return out


def hero(width: float, height: float, n: int) -> tuple[QRectF, list[QRectF], float]:
    """(the large card, the small ones under it, the whole height)."""
    main = QRectF(0, 0, width, max(176.0, min(330.0, height * 0.58)))
    cols = max(1, int((width + 10) // 200))
    w = (width - 10 * (cols - 1)) / cols
    top = main.height() + GAP
    small = [QRectF((i % cols) * (w + 10), top + (i // cols) * 62, w, 52) for i in range(n)]
    return main, small, top + -(-n // cols) * 62


# -- letters --------------------------------------------------------------------------------------------------------------
@lru_cache(maxsize=32)
def _font(size: int, weight: int) -> tuple[QFont, QFontMetricsF]:
    f = theme.ui_font(size, QFont.Weight(weight))
    return f, QFontMetricsF(f)


@lru_cache(maxsize=4096)
def _cut(text: str, size: int, weight: int, room: int, middle: bool) -> str:
    return _font(size, weight)[1].elidedText(text, Qt.TextElideMode.ElideMiddle if middle else Qt.TextElideMode.ElideRight, room)


def _say(p: QPainter, x: float, y: float, w: float, text: str, size: int, color, weight: int = 400, middle: bool = False) -> float:
    """One line, cut to its room; returns how wide it came out."""
    if w < 12 or not text:
        return 0.0
    font, fm = _font(size, weight)
    shown = _cut(text, size, weight, int(w), middle)
    p.setFont(font)
    p.setPen(QColor(color))
    p.drawText(QPointF(x, y + fm.ascent()), shown)
    return fm.horizontalAdvance(shown)


class Card:
    """What is written on a card, worked out once."""

    __slots__ = ("view", "ident", "title", "quant", "whole", "facts", "state", "fits", "start", "since")

    def __init__(self, view: dict) -> None:
        self.view = view
        m = view["model"]
        self.ident = view["key"] or str(m.get("id") or m.get("repo_id") or view["name"])
        self.whole = str(m.get("id") if not view["installed"] and m.get("id") else view["name"])
        self.title = short_name(self.whole)
        self.quant = quant_of(m) if view["installed"] else view["quant"] or (f"≈{view['estimated_at']}" if view["estimated_at"] else "")
        self.fits = fits_shown(view)
        speed = view.get("speed")
        self.facts = [("Parameters", format_params(view["params"]) if view["params"] else ""), ("Size", format_size(view["size"]) if view["size"] else ""),
                      ("Speed", f"{'' if (view.get('speed_how') or '').startswith('Measured') else '≈ '}{speed:.0f} tok/s" if speed else ""),
                      ("Downloads", format_count(view["downloads"]) if view["downloads"] else "")]
        self.state = ("In use" if view["ready"] else "Loading…") if view["active"] else "Tested with Arnold" if view.get("tested") else "On this PC" if view["on_disk"] and not view["installed"] else ""
        self.start: Optional[QRectF] = None             # where it glides from; None: it comes in here
        self.since = 0.0

    def line(self) -> str:
        return "  ·  ".join(v + (" downloads" if k == "Downloads" else "") for k, v in self.facts if v and k != "Speed")


class _Canvas(QWidget):
    """The surface; ``ModelDeck`` scrolls it."""

    def __init__(self, deck: "ModelDeck") -> None:
        super().__init__()
        self.deck = deck
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Models")

    def event(self, e) -> bool:
        if e.type() == QEvent.Type.ToolTip:
            i = self.deck.hit(QPointF(e.pos()))
            if i >= 0:
                c = self.deck.cards[i]
                QToolTip.showText(e.globalPos(), as_text(self.deck.tip(c)), self)
            return True
        return super().event(e)

    def paintEvent(self, e) -> None:  # noqa: N802
        self.deck.paint(QPainter(self), QRectF(e.rect()))

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        self.deck.moved(e)

    def leaveEvent(self, _e) -> None:  # noqa: N802
        self.deck.point(-1)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        self.deck.pressed(e)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        self.deck.released(e)

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if not self.deck.key(e.key()):
            super().keyPressEvent(e)

    def wheelEvent(self, e) -> None:  # noqa: N802
        if not self.deck.wheel(e):
            e.ignore()

    def focusOutEvent(self, e) -> None:  # noqa: N802
        self.deck.keyed = False
        super().focusOutEvent(e)
        self.update()


class ModelDeck(QScrollArea):
    clicked = Signal(dict)                              # a card was opened (the model it shows)
    CARD, LEAST, HIGH = Card, LEAST, HIGH               # another kind of card brings its own (``library_page``)

    def __init__(self, mode: str = "grid") -> None:
        super().__init__()
        self.cards: list[Card] = []
        self.mode = mode if mode in [v[0] for v in VIEWS] else "grid"
        self.at = 0                                     # the card in front (carousel, hero, keyboard)
        self.hot, self.keyed, self.message = -1, False, ""
        self._cols, self._press, self._turn = 0, None, 0.0
        self._w = 1.0                                   # the width the cards are laid out for
        self._pull = 0.0                                # carousel: where a drag began
        self.canvas = _Canvas(self)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.canvas.setStyleSheet("background: transparent;")
        self.setWidget(self.canvas)
        self.anim = Anim(self.canvas)
        self.anim.track("go", 1.0)
        self.anim.track("hover", 0.0)
        self.anim.track("change", 1.0)
        self.anim.spring("at", 0.0, 0.42, eps=0.002, veps=0.02)

    # -- what is shown -------------------------------------------------------------------------------------------------
    def set_views(self, views: list[dict], animate: bool = True) -> None:
        """New contents. A card that stays glides to its new place, a new one comes in."""
        now = motion.clock()
        old = {c.ident: (c, r) for c, r in zip(self.cards, self.placed())}
        same = [str(c.ident) for c in self.cards] == [self.CARD(v).ident for v in views]
        front = self.cards[self.at].ident if self.at < len(self.cards) else ""
        self.cards = [self.CARD(v) for v in views]
        came = False
        for i, c in enumerate(self.cards):
            if c.ident in old:
                was, r = old[c.ident]
                c.start, c.since = (was.start if same else r), was.since
            else:
                c.since = now + min(i, 11) * 0.03 if animate else 0.0
                came = came or animate
        self.at = next((i for i, c in enumerate(self.cards) if c.ident == front), 0)
        self.anim.springs["at"].jump(float(self.at), now)
        self.hot = -1
        self._fit()
        if old and not same and self.isVisible():
            self._glide()
        if came:
            self._come()
        self.canvas.setAccessibleDescription("; ".join(c.title for c in self.cards[:40]))
        self.canvas.update()

    def enter(self) -> None:
        """The cards come in one after the other (the page was opened)."""
        now = motion.clock()
        for i, c in enumerate(self.cards):
            c.since = now + min(i, 11) * 0.03
        self._come()

    def _come(self) -> None:
        """Keeps the frames coming until the last card is in."""
        if reduced_motion():
            for c in self.cards:
                c.since = 0.0
            return
        self.anim.track("come").set(0.0)
        self.anim.go("come", 1.0, (11 * 0.03 + COME_S) * 1000 + 40, motion.LIGHT)

    def tip(self, c: Card) -> str:
        return c.whole + "\n" + c.view["verdict"]["why"]

    def count(self) -> int:
        return len(self.cards)

    def say(self, text: str) -> None:
        self.message = text
        self.canvas.update()

    def set_mode(self, mode: str) -> None:
        if mode == self.mode or mode not in [v[0] for v in VIEWS]:
            return
        self._hold()
        top = self.verticalScrollBar().value()
        self.mode = mode
        self._fit()
        self.verticalScrollBar().setValue(0)
        for c in self.cards:                            # from where they were on the screen, not on the surface
            c.start.translate(0, -top)
        self._glide()

    # -- places ----------------------------------------------------------------------------------------------------------
    def _targets(self) -> list[QRectF]:
        w, h, n = self._w, float(self.viewport().height()), len(self.cards)
        if self.mode == "carousel":
            return [r for r, _a in fan(w, h, n, self.anim.springs["at"].x)]
        if self.mode == "hero":
            return hero(w, h, n)[1]
        return grid(w, n, self.LEAST, self.HIGH)[0] if self.mode == "grid" else rows(w, n)[0]

    def placed(self) -> list[QRectF]:
        """Where every card is on this frame."""
        t, out = self.anim.value("go"), []
        for c, r in zip(self.cards, self._targets()):
            s = c.start
            out.append(r if s is None or t >= 1.0 else QRectF(s.x() + (r.x() - s.x()) * t, s.y() + (r.y() - s.y()) * t,
                                                               s.width() + (r.width() - s.width()) * t, s.height() + (r.height() - s.height()) * t))
        return out

    def _hold(self) -> None:
        for c, r in zip(self.cards, self.placed()):
            c.start = r

    def _glide(self) -> None:
        """From every card's ``start`` to its place."""
        self.anim.track("go").set(1.0 if reduced_motion() else 0.0)
        self.anim.go("go", 1.0, GLIDE_MS, motion.RELEASE)

    def _across(self, w: float) -> int:
        return columns(w, self.LEAST) if self.mode == "grid" else max(1, int((w + 10) // 200)) if self.mode == "hero" else 0

    def _fit(self) -> None:
        """The surface is as tall as its cards."""
        self._w = w = max(1.0, self.width() - (0.0 if self.mode == "carousel" else BAR))
        h, n = float(self.viewport().height()), len(self.cards)
        tall = {"carousel": lambda: 0.0, "hero": lambda: hero(w, h, n)[2] if n else 0.0, "grid": lambda: grid(w, n, self.LEAST, self.HIGH)[1], "list": lambda: rows(w, n)[1]}[self.mode]()
        if self.canvas.minimumHeight() != int(tall + 4):
            self.canvas.setMinimumHeight(int(tall + 4))
        self._cols = self._across(w)

    def resizeEvent(self, e) -> None:  # noqa: N802
        glide = self._cols and self.isVisible() and self._across(self.width() - BAR) != self._cols
        if glide:
            self._hold()
        super().resizeEvent(e)
        self._fit()
        if glide:
            self._glide()

    def rect_of(self, i: int) -> QRectF:
        return self.placed()[i]

    # -- pointing and choosing ---------------------------------------------------------------------------------------------
    def _order(self) -> list[int]:
        """From the back to the front."""
        n = len(self.cards)
        if self.mode != "carousel":
            return list(range(n))
        at = self.anim.springs["at"].x
        return sorted((i for i in range(n) if abs(i - at) < 3.0), key=lambda i: -abs(i - at))

    def hit(self, pos: QPointF) -> int:
        """The card under a point; in the hero view the large one is ``at`` as well."""
        if self.mode == "hero" and self.cards and self._main().contains(pos):
            return self.at
        placed = self.placed()
        return next((i for i in reversed(self._order()) if placed[i].contains(pos)), -1)

    def _main(self) -> QRectF:
        return hero(self._w, float(self.viewport().height()), len(self.cards))[0]

    def point(self, i: int) -> None:
        if i == self.hot:
            return
        self.hot = i
        self.anim.track("hover").set(0.0)
        self.anim.go("hover", 1.0, 140, motion.RELEASE)
        self.canvas.setCursor(Qt.CursorShape.PointingHandCursor if i >= 0 else Qt.CursorShape.ArrowCursor)
        self.canvas.update()

    def moved(self, e) -> None:
        if self._press is not None and self.mode == "carousel":
            dx = e.position().x() - self._press.x()
            if abs(dx) > 6:
                self._pull = dx
                w = max(200.0, min(330.0, self._w * 0.72)) * 0.98
                self.anim.springs["at"].jump(max(-0.4, min(len(self.cards) - 0.6, self.at - dx / w)), motion.clock())
                self.canvas.update()
            return
        self.point(self.hit(e.position()))

    def pressed(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            self._press, self._pull, self.keyed = e.position(), 0.0, False

    def released(self, e) -> None:
        if self._press is None or e.button() != Qt.MouseButton.LeftButton:
            return
        self._press, pulled = None, self._pull
        if abs(pulled) > 6:                              # the carousel was pulled, not clicked: the nearest card comes to rest
            self.show_card(round(self.anim.springs["at"].x))
            return
        i = self.hit(e.position())
        if i < 0:
            return
        large = self.mode == "hero" and self._main().contains(e.position())
        if self.mode in ("carousel", "hero") and i != self.at and not large:
            self.show_card(i)                            # first it comes to the front, then it opens
        else:
            self.clicked.emit(self.cards[i].view["model"])

    def show_card(self, i: int) -> None:
        if not self.cards:
            return
        i = max(0, min(len(self.cards) - 1, i))
        if i != self.at and self.mode == "hero":
            self.anim.track("change").set(0.0)
            self.anim.go("change", 1.0, 260, motion.RELEASE)
        self.at = i
        spring = self.anim.springs["at"]
        if reduced_motion() or self.mode != "carousel":
            spring.jump(float(i), motion.clock())
        else:
            spring.set_target(motion.clock(), float(i))
        self.anim.kick()
        self.canvas.update()
        if self.mode != "carousel":
            r = self._targets()[i]
            self.ensureVisible(round(r.center().x()), round(r.center().y()), 0, round(r.height() / 2) + 8)

    def key(self, key: int) -> bool:
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(key, 0)
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Down) and self.mode != "carousel":
            step = (self._cols or 1) * (1 if key == Qt.Key.Key_Down else -1)
        if step and self.cards:
            self.keyed = True
            if 0 <= self.at + step < len(self.cards):
                self.show_card(self.at + step)
            return True
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and self.cards:
            self.clicked.emit(self.cards[self.at].view["model"])
            return True
        return False

    def wheel(self, e) -> bool:
        if self.mode != "carousel" or not self.cards:
            return False
        d = e.angleDelta()
        self._turn += (d.y() or -d.x()) / 120.0
        if abs(self._turn) >= 1.0:
            self.show_card(self.at - int(self._turn))
            self._turn -= int(self._turn)
        e.accept()
        return True

    # -- painting ------------------------------------------------------------------------------------------------------------
    def paint(self, p: QPainter, seen: QRectF) -> None:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.cards:
            _say(p, 2, 6, self.canvas.width() - 4, self.message, 14, theme.TEXT_2)
            return
        now, placed, hover = motion.clock(), self.placed(), self.anim.value("hover")
        w = self._w
        shown = [a for _r, a in fan(w, float(self.viewport().height()), len(self.cards), self.anim.springs["at"].x)] if self.mode == "carousel" else None
        for i in self._order():
            c, r = self.cards[i], placed[i]
            came = 1.0 if c.since <= 0 else EASE_OUT(max(0.0, min(1.0, (now - c.since) / COME_S)))
            if came < 1.0:
                r = r.translated(0, 10 * (1.0 - came))
            if not r.adjusted(-2, -2, 2, 2).intersects(seen):
                continue
            front = i == self.at and (self.mode in ("carousel", "hero") or self.keyed)
            p.setOpacity(came * (min(1.0, shown[i] * 4) if shown else 1.0))
            self._card(p, c, r, hover if i == self.hot else 0.0, front, came * shown[i] if shown else None)
        if self.mode == "hero":
            c, came = self.cards[self.at], self.anim.value("change")
            p.setOpacity(0.25 + 0.75 * came)
            self._large(p, c, self._main(), hover if self.hot == self.at else 0.0, 8 * (1.0 - came))
        p.setOpacity(1.0)
        if self.mode == "carousel":
            self._dots(p, w)

    def _dots(self, p: QPainter, w: float) -> None:
        at, n = self.anim.springs["at"].x, len(self.cards)
        y = fan(w, float(self.viewport().height()), 1, 0)[0][0].bottom() + 24
        if n > 24:
            _say(p, w / 2 - 24, y - 8, 80, f"{self.at + 1} of {n}", 12, theme.MUTED)
            return
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(n):
            near = max(0.0, 1.0 - abs(i - at))
            p.setBrush(_mixc(theme.HAIRLINE, theme.FOCUS, near))
            p.drawRoundedRect(QRectF(w / 2 - n * 7 + i * 14 + 4 - 4 * near, y - 3, 6 + 8 * near, 6), 3, 3)

    @staticmethod
    def _plate(p: QPainter, r: QRectF, hover: float, lit: bool, radius: float = theme.R_CARD, tint: str = "") -> None:
        """The ground of a card. ``tint``: the colour of the model's kind, a breath of it from the corner where its sign stands."""
        ground, edge = _mixc(theme.PANEL, "#141B23", hover), _mixc(theme.SELECTED_EDGE if lit else theme.HAIRLINE_SOFT, theme.GLOW if lit else theme.SELECTED_EDGE, hover if not lit else 0.55)
        if tint:
            reach = min(r.width(), 460.0)                       # a long row is not washed over from end to end
            wash = QRadialGradient(r.topLeft(), max(reach, r.height()) * 1.05)
            for stop, much in ((0.0, 0.17 + 0.05 * hover), (0.5, 0.07 + 0.03 * hover), (1.0, 0.018)):
                wash.setColorAt(stop, _mixc(ground, tint, much))
            p.setBrush(wash)
            edge = _mixc(edge, tint, 0.16 if lit else 0.2 + 0.16 * hover)
        else:
            p.setBrush(ground)
        p.setPen(QPen(edge, 1))
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)

    def _badge(self, p: QPainter, c: Card, box: QRectF) -> None:
        shine, kind = QLinearGradient(box.topLeft(), box.bottomRight()), QColor(c.view["cat_color"])
        for stop, alpha in ((0.0, 46), (1.0, 14)):
            kind.setAlpha(alpha)
            shine.setColorAt(stop, kind)
        kind.setAlpha(52)
        p.setPen(QPen(kind, 1))
        p.setBrush(shine)
        p.drawRoundedRect(box, box.width() * 0.26, box.width() * 0.26)
        side = round(box.width() * 0.56)
        inner = QRectF(box.center().x() - side / 2, box.center().y() - side / 2, side, side)
        if not paint_mark(p, c.view["model"], inner, SILVER, self.devicePixelRatioF()):
            icons.paint(p, CategoryBadge.ICONS.get(c.view["cat"], "chat"), inner, QColor(c.view["cat_color"]), 1.4)

    @staticmethod
    def _verdict(p: QPainter, c: Card, x: float, y: float, w: float) -> float:
        if not c.fits:
            return 0.0
        v = c.view["verdict"]
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(v["color"]))
        p.drawEllipse(QPointF(x + 3, y + 8), 3, 3)
        return 12 + _say(p, x + 12, y, w - 12, v["label"], 12, theme.TEXT_2)

    @staticmethod
    def _kind(p: QPainter, c: Card, x: float, y: float, w: float) -> float:
        icons.paint(p, CategoryBadge.ICONS.get(c.view["cat"], "chat"), QRectF(x, y + 1, 14, 14), QColor(c.view["cat_color"]), 1.3)
        return 20 + _say(p, x + 20, y, w - 20, c.view["cat_label"], 12, theme.TEXT_2)

    @staticmethod
    def _name(p: QPainter, c: Card, x: float, y: float, w: float, size: int) -> None:
        """The short name and, beside it, how the file is packed."""
        small = _font(11, 400)[1].horizontalAdvance(c.quant) + 9 if c.quant else 0.0
        used = _say(p, x, y, max(20.0, w - small), c.title, size, theme.TEXT, 500)
        _say(p, x + used + 9, y + (size - 11) * 1.12, small + 4, c.quant, 11, theme.MUTED)

    def _card(self, p: QPainter, c: Card, r: QRectF, hover: float, front: bool, ink: Optional[float] = None) -> None:
        """One card at whatever size it has on this frame: a slim one is a line, a tall one a full card. In the carousel the plate
        stays solid (nothing shines through from behind) and only the words fade (``ink``)."""
        self._plate(p, r, hover, front or c.view["active"], tint=c.view["cat_color"])
        if ink is not None:
            p.setOpacity(ink)
        x, y, w, h = r.x(), r.y(), r.width(), r.height()
        if h >= 230:
            self._tall(p, c, r)
            return
        if h < 120:                                                                        # list and hero strip
            side = h - 22
            self._badge(p, c, QRectF(x + 11, y + 11, side, side))
            left, room = x + side + 24, w - side - 36
            wide = w > 560
            text = room * 0.46 if wide else room
            self._name(p, c, left, y + h / 2 - 19, text, 14)
            _say(p, left, y + h / 2 + 2, text, c.whole if h > 56 else c.view["cat_label"], 12, theme.MUTED, middle=True)
            if wide:
                at = left + room * 0.50
                self._verdict(p, c, at, y + h / 2 - 18, room * 0.26)
                self._kind(p, c, at, y + h / 2 + 2, room * 0.26)
                _say(p, left + room * 0.77, y + h / 2 - 18, room * 0.23, c.line(), 12, theme.TEXT_2)
                _say(p, left + room * 0.77, y + h / 2 + 2, room * 0.23, c.state, 12, theme.GLOW if c.view["active"] else theme.MUTED)
            return
        self._badge(p, c, QRectF(x + 16, y + 16, 44, 44))
        left, room = x + 74, w - 88
        self._name(p, c, left, y + 18, room, 15)
        _say(p, left, y + 41, room, c.whole, 12, theme.MUTED, middle=True)
        used = self._kind(p, c, x + 17, y + 80, w - 32)
        if h < 164:                                                                        # low: the verdict beside the kind
            self._verdict(p, c, x + 17 + used + 16, y + 80, w - 48 - used)
        elif c.state:
            _say(p, x + 17 + used + 14, y + 80, w - 46 - used, c.state, 12, theme.GLOW if c.view["active"] else theme.MUTED, 500)
        if h >= 164:
            self._verdict(p, c, x + 17, y + 104, w - 32)
        p.fillRect(QRectF(x + 16, y + h - 38, w - 32, 1), QColor(theme.HAIRLINE_SOFT))
        _say(p, x + 17, y + h - 27, w - 32, c.line(), 12, theme.MUTED)

    def _facts(self, p: QPainter, c: Card, x: float, y: float, w: float, across: int) -> None:
        cell = w / across
        for k, (name, value) in enumerate((n, v) for n, v in c.facts if v):
            fx, fy = x + (k % across) * cell, y + (k // across) * 42
            _say(p, fx, fy, cell - 10, name, 11, theme.MUTED)
            _say(p, fx, fy + 15, cell - 10, value, 14, theme.TEXT, 500)

    def _why(self, p: QPainter, c: Card, box: QRectF) -> None:
        p.setFont(_font(12, 400)[0])
        p.setPen(QColor(theme.MUTED))
        p.save()
        p.setClipRect(box, Qt.ClipOperation.IntersectClip)
        p.drawText(box, int(Qt.TextFlag.TextWordWrap), c.view["verdict"]["why"])
        p.restore()

    def _tall(self, p: QPainter, c: Card, r: QRectF) -> None:
        """The carousel's card."""
        x, y, w, h = r.x() + 22, r.y(), r.width() - 44, r.height()
        self._badge(p, c, QRectF(x, y + 22, 64, 64))
        if c.state:
            _say(p, x + 78, y + 46, w - 78, c.state, 12, theme.GLOW if c.view["active"] else theme.MUTED, 500)
        self._name(p, c, x, y + 102, w, 19)
        _say(p, x, y + 129, w, c.whole, 12, theme.MUTED, middle=True)
        used = self._kind(p, c, x, y + 156, w)
        if w - used > 90:
            self._verdict(p, c, x + used + 16, y + 156, w - used - 16)
        if h > 280:
            self._facts(p, c, x, y + 188, w, 2)
        if h > 350:
            self._why(p, c, QRectF(x, y + 280, w, h - 280 - 18))

    def _large(self, p: QPainter, c: Card, r: QRectF, hover: float, drop: float) -> None:
        """The hero's card."""
        self._plate(p, r, hover, c.view["active"], theme.R_SHEET, c.view["cat_color"])
        low = r.height() < 232                          # a low window: without the sentence about the fit
        side = min(132.0, r.height() - 60, r.width() * 0.22)
        self._badge(p, c, QRectF(r.x() + 30, r.y() + 30, side, side))
        x, w, y = r.x() + 30 + side + 30, r.width() - side - 90, r.y() + 28 + drop
        self._name(p, c, x, y, w, 26)
        _say(p, x, y + 38, w, c.whole, 13, theme.MUTED, middle=True)
        used = self._kind(p, c, x, y + 68, w)
        used += 18 + self._verdict(p, c, x + used + 18, y + 68, w - used - 18)
        _say(p, x + used + 18, y + 68, w - used - 18, c.state, 12, theme.GLOW if c.view["active"] else theme.MUTED, 500)
        if not low:
            self._why(p, c, QRectF(x, y + 94, w, 36))
        self._facts(p, c, x, y + (100 if low else 142), w, 4 if w > 380 else 2)
        if r.height() > 250:
            _say(p, r.x() + 30, r.bottom() - 34, 200, "Click for more info", 12, theme.FOCUS if hover > 0.5 else theme.FAINT)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(800, 600)


class ViewSwitch(QWidget):
    """The four views as small buttons; every list of models follows the same choice."""

    def __init__(self, config, *decks: ModelDeck) -> None:
        super().__init__()
        box = QHBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(2)
        self.config, self.decks, self.buttons = config, decks, {}
        for mode, sign, text in VIEWS:
            b = IconButton(sign, text, size=QSize(34, 34))
            b.setCheckable(True)
            b.clicked.connect(lambda _c=False, m=mode: self.config.set(KEY, m))
            self.buttons[mode] = b
            box.addWidget(b)
        config.subscribe(lambda key: self.follow() if key == KEY else None)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.follow()

    def follow(self) -> None:
        mode = str(self.config.get(KEY, "grid"))
        for m, b in self.buttons.items():
            b.setChecked(m == mode)
        for deck in self.decks:
            deck.set_mode(mode)
