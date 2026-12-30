"""The visuals of a reply, as cards under it.

One card per visual: a miniature drawn from its own data (``visual_sketch``), its title, what kind of visual it is
and whether it is the one on screen. A board shows the miniature of each of its views; a click on one opens the board
on that view. A visual still being drawn, or being prepared in the background, has a card too, so nothing appears out
of nowhere; one that was made in the background carries a small light until it is opened. The cards know nothing of the stage: they say what was asked for (``opened``) and are told what is on
screen (``set_on_screen``).
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QImageReader, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QMenu, QSizePolicy, QToolTip, QVBoxLayout, QWidget

from ..visual import images
from . import icons, motion, theme, visual_sketch
from .animated import Anim, driver, reduced_motion
from .chrome import _mixc
from .picture import Picture
from .widgets import OneLine, as_text

PAD = 8                       # inside the card, and between it and its miniature
THUMB = QSize(78, 50)
RADIUS, INNER = theme.R_CARD, theme.R_MARK      # the card's corners, and those of what sits inside it
GAP = 6
STRIP = 46                    # height of a board's row of views


class _Miniature:
    """A miniature as a pixmap: painted once per size and screen, not on every frame."""

    def __init__(self, spec: dict) -> None:
        self.spec = spec
        self._key: Optional[tuple] = None
        self._pixmap = QPixmap()

    def draw(self, p: QPainter, r: QRectF, ratio: float) -> None:
        key = (round(r.width()), round(r.height()), ratio)
        if key != self._key:
            self._key = key
            self._pixmap = QPixmap(QSize(round(key[0] * ratio), round(key[1] * ratio)))
            self._pixmap.setDevicePixelRatio(ratio)
            self._pixmap.fill(Qt.GlobalColor.transparent)
            q = QPainter(self._pixmap)
            inset = 8.0 if key[1] > 40 else 6.0
            visual_sketch.paint(q, QRectF(0, 0, key[0], key[1]).adjusted(inset, inset, -inset, -inset), self.spec)
            q.end()
        p.drawPixmap(r.topLeft(), self._pixmap)


def _surface(p: QPainter, r: QRectF, radius: float, fill: "str | QColor", edge: str, tint: float = 0.0) -> None:
    p.setBrush(QColor(fill))
    p.setPen(QPen(QColor(edge), 1.0))
    p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
    if tint > 0:
        c = QColor(theme.FOCUS)
        c.setAlphaF(0.06 * tint)
        p.setBrush(c)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(r, radius, radius)


class VisualCard(QWidget):
    """A visual that is there: click, Enter or Space opens it. No model is asked."""

    opened = Signal(int)                  # the board view clicked, -1 for the visual as a whole
    keep = Signal()                       # it is wanted in a note

    def __init__(self, title: str, spec: dict, lang: str = "", made: Optional[dict] = None, new: bool = False) -> None:
        super().__init__()
        self.title, self.made, self.new = title, made or {}, bool(new)
        self.kind = visual_sketch.name(spec, lang)
        self.lang = lang or spec.get("lang", "")
        self.panels = [q for q in spec.get("panels", []) if isinstance(q, dict)] if spec.get("kind") == "board" else []
        self._thumbs = [_Miniature(q) for q in (self.panels or [spec])]
        self.on_screen = False
        self.panel = -1                   # the board view on screen, when it shows one at a time
        self._hot = -1
        self._anim = Anim(self)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(THUMB.height() + 2 * PAD if not self.panels else 44 + STRIP + PAD)
        self._describe()

    def _describe(self) -> None:
        pt = self.lang == "pt"
        state = ("na tela" if pt else "on screen") if self.on_screen else ""
        fresh = ("novo" if pt else "new") if self.new and not self.on_screen else ""
        away = str(self.made.get("model", "")).removeprefix("API · ") if self.made.get("remote") else ""      # what left this computer is said
        self.meta = " · ".join(b for b in (self.kind, (f"{len(self.panels)} vistas" if pt else f"{len(self.panels)} views") if self.panels else "",
                                           fresh, state, away) if b)
        self.setAccessibleName(f"{self.title}. {self.meta}")
        self.setToolTip(as_text(written_by(self.made, pt)))

    def set_new(self, new: bool) -> None:
        if bool(new) != self.new:
            self.new = bool(new)
            self._describe()
            self.update()

    def set_on_screen(self, on: bool, panel: int = -1) -> None:
        panel = panel if on else -1
        if (on, panel) == (self.on_screen, self.panel):
            return
        self.on_screen, self.panel = on, panel
        self._describe()
        self._anim.go("on", 1.0 if on else 0.0, 260, motion.RELEASE)
        self.update()

    # -- where things are ---------------------------------------------------------------------------------
    def _strip(self) -> list[QRectF]:
        n = len(self.panels)
        w = (self.width() - 2 * PAD - GAP * (n - 1)) / max(1, n)
        return [QRectF(PAD + i * (w + GAP), 44, w, STRIP) for i in range(n)]

    def _panel_at(self, pos: QPointF) -> int:
        return next((i for i, r in enumerate(self._strip()) if r.contains(pos)), -1) if self.panels else -1

    # -- painting -----------------------------------------------------------------------------------------
    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        hover, on = self._anim.value("hover"), self._anim.value("on", float(self.on_screen))
        whole = QRectF(self.rect())
        lit = self.hasFocus() or self.on_screen
        _surface(p, whole, RADIUS, _mixc(theme.CARD, theme.INPUT, hover), theme.SELECTED_EDGE if lit else theme.HAIRLINE, max(on, hover * 0.5))
        ratio = self.devicePixelRatioF()
        if self.panels:
            text_left, top = PAD + 3.0, 7.0
            for i, r in enumerate(self._strip()):
                live = i == self.panel and self.on_screen
                _surface(p, r, INNER, theme.CANVAS, theme.FOCUS if live else "#3a4652" if i == self._hot else theme.HAIRLINE_SOFT)
                self._thumbs[i].draw(p, r, ratio)
        else:
            r = QRectF(PAD, PAD, THUMB.width(), THUMB.height())
            _surface(p, r, INNER, theme.CANVAS, theme.HAIRLINE_SOFT)
            self._thumbs[0].draw(p, r, ratio)
            text_left, top = PAD + THUMB.width() + 12.0, self.height() / 2 - 18
        room = self.width() - text_left - 40
        font = theme.ui_font(14, QFont.Weight.Medium)
        p.setFont(font)
        p.setPen(QColor(theme.TEXT))
        p.drawText(QRectF(text_left, top - 1, room, 21), int(Qt.AlignmentFlag.AlignVCenter),
                   QFontMetricsF(font).elidedText(self.title, Qt.TextElideMode.ElideRight, room))
        small = theme.ui_font(12)
        p.setFont(small)
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRectF(text_left, top + 17, room, 19), int(Qt.AlignmentFlag.AlignVCenter),
                   QFontMetricsF(small).elidedText(self.meta, Qt.TextElideMode.ElideRight, room))
        if self.new and not self.on_screen:             # made in the background and not looked at yet
            at = QPointF(PAD + THUMB.width() - 1.0, PAD + 1.0) if not self.panels else QPointF(self.width() - 44.0, 22.0)
            for size, color in ((5.5, theme.CARD), (3.5, theme.FOCUS)):
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(color))
                p.drawEllipse(at, size, size)
        spot = QPointF(self.width() - 22.0, 22.0 if self.panels else self.height() / 2)
        if on > 0:                                      # a small light: this one is on the stage
            c = QColor(theme.CONNECTED)
            for size, alpha in ((7.0, 0.16), (3.2, 1.0)):
                c.setAlphaF(alpha * on)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(c)
                p.drawEllipse(spot, size, size)
        if on < 1:
            c = _mixc(theme.MUTED, theme.TEXT, hover)
            c.setAlphaF(1.0 - on)
            icons.paint(p, "open", QRectF(spot.x() - 8 + hover, spot.y() - 8 - hover, 16, 16), c)
        p.end()

    # -- interaction --------------------------------------------------------------------------------------
    def enterEvent(self, event) -> None:  # noqa: N802
        super().enterEvent(event)
        self._anim.go("hover", 1.0, 120, motion.RELEASE)

    def leaveEvent(self, event) -> None:  # noqa: N802
        super().leaveEvent(event)
        self._hot = -1
        self._anim.go("hover", 0.0, 180, motion.RELEASE)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        super().mouseMoveEvent(event)
        hot = self._panel_at(event.position())
        if hot != self._hot:
            self._hot = hot
            if hot >= 0:
                QToolTip.showText(event.globalPosition().toPoint(), as_text(str(self.panels[hot].get("title", ""))), self)
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and QRectF(self.rect()).contains(event.position()):
            self.opened.emit(self._panel_at(event.position()))

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        menu = QMenu(self)
        menu.addAction("Show on the stage", lambda: self.opened.emit(-1))
        menu.addAction("Keep in a note\u2026", self.keep.emit)
        menu.exec(event.globalPos())
        menu.deleteLater()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.opened.emit(-1)
            return
        super().keyPressEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        self.update()


def written_by(made: dict, pt: bool = False) -> str:
    """"Written by Qwen3.8 27B in 14 s (a diagram or chart)"; nothing for a visual that needed no model."""
    model = str((made or {}).get("model", "")).removeprefix("Local · ").removeprefix("API · ")
    if not model:
        return ""
    seconds, why = made.get("seconds"), str(made.get("why", ""))
    took = (f" em {seconds:.0f} s" if pt else f" in {seconds:.0f} s") if isinstance(seconds, (int, float)) and seconds >= 1 else ""
    why = why.split("~")[-1 if pt else 0]
    return f"{'Escrito por' if pt else 'Written by'} {model}{took}" + (f" ({why})" if why else "")


class PictureCard(QWidget):
    """Photographs and other pictures of a reply, as they are: one large, several side by side at one height, with their words."""

    opened = Signal(int)
    keep = Signal()

    def __init__(self, title: str, spec: dict, lang: str = "", made: Optional[dict] = None, new: bool = False) -> None:
        super().__init__()
        self.title, self.spec, self.made, self.new, self.on_screen, self.panels = title, spec, made or {}, bool(new), False, []
        self.kind = visual_sketch.name(spec, lang)
        self.meta = " \u00b7 ".join(dict.fromkeys(x for x in (spec["images"][0].get("credit") or spec.get("source", ""),) if x))
        self.setAccessibleName(f"{title}. {self.kind}")
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(6)
        box.addLayout(row)
        self.pictures: list[Picture] = []
        for one in spec["images"]:
            raw = images.raw_of(one["ref"]) or b""
            size = _measure(raw)
            pic = Picture(lambda r=raw: QImage.fromData(r), size, one.get("caption", ""), tall=ALONE if len(spec["images"]) == 1 else BESIDE)
            pic.opened.connect(lambda: self.opened.emit(-1))
            pic.menu.connect(lambda menu: menu.addAction("Keep in a note\u2026", self.keep.emit))
            row.addWidget(pic, max(1, round(100 * size.width() / max(1, size.height()))) if size.isValid() else 100, Qt.AlignmentFlag.AlignTop)
            self.pictures.append(pic)
        said = " \u00b7 ".join(dict.fromkeys(str(i.get("caption") or "") for i in spec["images"])) or title
        for words, name in ((said, "muted"), (self.meta, "faint")):
            if words:
                box.addWidget(OneLine(words, name, Qt.TextElideMode.ElideRight))

    def set_new(self, new: bool) -> None:
        self.new = bool(new)

    def set_on_screen(self, on: bool, panel: int = -1) -> None:
        self.on_screen = on


ALONE, BESIDE = 340, 200                  # how tall a picture may be under a reply: alone, beside others


def _measure(raw: bytes) -> QSize:
    data = QByteArray(raw)
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    return QImageReader(buffer).size()


class PendingCard(QWidget):
    """A visual on its way. The light passing over it moves only while the card can be seen. One that is prepared in the
    background can be sent away again (``dismissable``)."""

    dismissed = Signal()

    def __init__(self, title: str, meta: str) -> None:
        super().__init__()
        self.title, self.meta, self.dismissable = title, meta, False
        self._over = False
        self.setMouseTracking(True)
        self._token: Optional[int] = None
        self._phase = 0.0
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(THUMB.height() + 2 * PAD)
        self.setAccessibleName(f"{title}. {meta}")

    def text(self) -> str:
        return f"{self.title} {self.meta}"

    def say(self, title: str, meta: str) -> None:
        if (title, meta) != (self.title, self.meta):
            self.title, self.meta = title, meta
            self.setAccessibleName(f"{title}. {meta}")
            self.update()

    def _cross(self) -> QRectF:
        return QRectF(self.width() - 34.0, self.height() / 2 - 12, 24, 24)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        super().mouseMoveEvent(event)
        over = self.dismissable and self._cross().contains(event.position())
        if over != self._over:
            self._over = over
            self.setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)
            self.setToolTip("Do not prepare this one" if over else "")
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        super().leaveEvent(event)
        self._over = False
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.dismissable and self._cross().contains(event.position()):
            self.dismissed.emit()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._token is None and not reduced_motion():
            self._token = driver().register(self._tick)
            driver().wake()

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        self.rest()

    def rest(self) -> None:
        if self._token is not None:
            driver().unregister(self._token)
            self._token = None

    def _tick(self, now: float) -> bool:
        try:
            if not self.isVisible():
                self.rest()
                return False
            phase = (now % 1.8) / 1.8
            if abs(phase - self._phase) > 0.012 or phase < self._phase:      # ~45 steps a second are enough here
                self._phase = phase
                if not self.visibleRegion().isEmpty():
                    self.update()
        except RuntimeError:                            # deleted mid-flight
            if self._token is not None:
                driver().unregister(self._token)
            return False
        return True

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        _surface(p, QRectF(self.rect()), RADIUS, theme.CARD, theme.HAIRLINE_SOFT)
        r = QRectF(PAD, PAD, THUMB.width(), THUMB.height())
        _surface(p, r, INNER, theme.CANVAS, theme.HAIRLINE_SOFT)
        path = QPainterPath()
        path.addRoundedRect(r.adjusted(1, 1, -1, -1), INNER - 1, INNER - 1)
        p.fillPath(path, self._light(r))
        left = r.right() + 12.0
        room = self.width() - left - (40 if self.dismissable else PAD)
        if self.dismissable:
            c = self._cross()
            icons.paint(p, "close", QRectF(c.x() + 6, c.y() + 6, 12, 12), QColor(theme.TEXT if self._over else theme.MUTED))
        for size, dy, color, words in ((14, -18, theme.TEXT_2, self.title), (12, 0, theme.MUTED, self.meta)):
            font = theme.ui_font(size)
            p.setFont(font)
            p.setPen(QColor(color))
            p.drawText(QRectF(left, self.height() / 2 + dy - 1, room, 20), int(Qt.AlignmentFlag.AlignVCenter),
                       QFontMetricsF(font).elidedText(words, Qt.TextElideMode.ElideRight, room))
        p.end()

    def _light(self, r: QRectF) -> QLinearGradient:
        x = r.left() - r.width() + 3 * r.width() * (0.5 if reduced_motion() else self._phase)
        g = QLinearGradient(x - r.width() * 0.6, r.top(), x + r.width() * 0.6, r.bottom())
        for at, alpha in ((0.0, 0), (0.5, 46), (1.0, 0)):
            c = QColor(theme.FOCUS)
            c.setAlpha(alpha)
            g.setColorAt(at, c)
        return g


class VisualStrip(QWidget):
    """The cards of one reply."""

    opened = Signal(str, int)             # visual id, board view (-1: as a whole)
    dismissed = Signal()                  # the visual that is being prepared is not wanted
    keep = Signal(str)                    # visual id: it is wanted in a note

    def __init__(self) -> None:
        super().__init__()
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 6, 0, 2)
        self.box.setSpacing(8)
        self.cards: dict[str, VisualCard] = {}
        self.pending: Optional[PendingCard] = None
        self._shown: tuple = ()
        self._here: tuple[str, int] = ("", -1)
        self.hide()

    def set_visuals(self, records: list[dict], lang: str = "") -> None:
        """``records``: ``{id, rev, spec}`` in the order they are shown. Cards that did not change stay as they are."""
        key = tuple((r["id"], r.get("rev"), id(r["spec"])) for r in records)
        if key != self._shown:
            before = {k[0]: k for k in self._shown}
            self._shown = key
            for vid in [v for v in self.cards if (v not in [k[0] for k in key]) or before.get(v) != next(k for k in key if k[0] == v)]:
                card = self.cards.pop(vid)
                self.box.removeWidget(card)
                card.deleteLater()
            for i, r in enumerate(records):
                if r["id"] in self.cards:
                    continue
                spec = r["spec"]
                card = (PictureCard if spec.get("kind") == "image" and spec.get("images") else VisualCard)(str(spec.get("title") or visual_sketch.name(spec, lang)), spec, lang, r.get("made"), r.get("new", False))
                card.opened.connect(lambda panel, vid=r["id"]: self.opened.emit(vid, panel))
                card.keep.connect(lambda vid=r["id"]: self.keep.emit(vid))
                self.cards[r["id"]] = card
                self.box.insertWidget(i, card)
            self.set_on_screen(*self._here)
        for r in records:
            self.cards[r["id"]].set_new(r.get("new", False))
        self._settle()

    def set_pending(self, title: str = "", meta: str = "", dismissable: bool = False) -> None:
        """The card of a visual on its way; without a title there is none."""
        if title and self.pending is None:
            self.pending = PendingCard(title, meta)
            self.pending.dismissed.connect(self.dismissed)
            self.box.addWidget(self.pending)
        elif title:
            self.pending.say(title, meta)
        elif self.pending is not None:
            self.pending.rest()
            self.pending.hide()
            self.box.removeWidget(self.pending)
            self.pending.deleteLater()
            self.pending = None
        if self.pending is not None and self.pending.dismissable != dismissable:
            self.pending.dismissable = dismissable
            self.pending.update()
        self._settle()

    def set_on_screen(self, visual_id: str, panel: int = -1) -> None:
        self._here = (visual_id, panel)
        for vid, card in self.cards.items():
            card.set_on_screen(bool(visual_id) and vid == visual_id, panel)

    def _settle(self) -> None:
        self.setVisible(bool(self.cards) or self.pending is not None)
