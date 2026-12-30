"""A picture between words: in a note, under a reply, among the ones the web offers. It keeps its shape, is never drawn larger than it
is, is read off the window's thread, and a click asks for it on the stage (``opened``)."""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QImageReader, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QMenu, QSizePolicy, QWidget

from ..core.background import run_in_background
from . import icons, motion, theme
from .animated import Anim

SIDE = 1600                                               # read at most so large; more is not seen between words
TALL = 460


def read(path: Path, side: int = SIDE) -> QImage:
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid() and max(size.width(), size.height()) > side:
        reader.setScaledSize(size.scaled(QSize(side, side), Qt.AspectRatioMode.KeepAspectRatio))
    return reader.read()


def size_of(path: Path) -> QSize:
    """How large it is, upright, without reading all of it."""
    reader = QImageReader(str(path))
    size = reader.size()
    return size.transposed() if reader.transformation().value & 4 else size           # (4: turned by a quarter)


class Picture(QWidget):
    opened = Signal()
    menu = Signal(object)                                 # a QMenu about to open: the owner of the picture adds what can be done with it

    def __init__(self, load: Callable[[], QImage], size: QSize, words: str = "", wide: int = 0, tall: int = TALL, tip: str = "Show it on the stage") -> None:
        super().__init__()
        self.natural, self.wide, self.tall, self.words = size if size.isValid() and not size.isEmpty() else QSize(320, 200), wide, tall, words
        self.image: Optional[QImage] = None
        self.failed = False
        self._fit: tuple = ()
        self._pixmap = QPixmap()
        self.anim = Anim(self)
        self.anim.track("in")
        self.anim.track("hover")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(f"Picture: {words}" if words else "Picture")
        self.setToolTip(tip)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        run_in_background(load, self._take, lambda _e: self._take(QImage()))

    @classmethod
    def of_file(cls, path: Path, words: str = "", wide: int = 0, tall: int = TALL, tip: str = "Show it on the stage") -> "Picture":
        return cls(lambda: read(path), size_of(path), words, wide, tall, tip)

    def _take(self, image: QImage) -> None:
        try:
            self.failed = image.isNull()
            self.image = None if self.failed else image
            self._fit = ()
            if self.isVisible():
                self.anim.go("in", 1.0, 220, motion.RELEASE)
            else:
                self.anim.track("in").set(1.0)
            self.update()
        except RuntimeError:                               # the note was closed meanwhile
            pass

    # -- its size --------------------------------------------------------------------------------------------------------
    def shown(self, width: int) -> QSize:
        """What it measures in a column of this width."""
        w, h = self.natural.width(), self.natural.height()
        k = min(1.0 if not self.wide else 4.0, max(1, width) / w, self.tall / h, self.wide / w if self.wide else 9.0)
        return QSize(max(1, round(w * k)), max(1, round(h * k)))

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self.shown(width).height()

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.shown(self.width() if self.width() > 40 else 480)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(40, self.shown(max(40, self.width())).height())

    def place(self) -> QRectF:
        s = self.shown(self.width())
        return QRectF(0, 0, s.width(), s.height())

    # -- the picture ------------------------------------------------------------------------------------------------------
    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        r, t = self.place(), self.anim.value("in")
        path = QPainterPath()
        path.addRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), theme.R_MARK, theme.R_MARK)
        if t < 1.0 or self.image is None:
            p.fillPath(path, QColor(theme.PANEL))
        if self.image is not None:
            key = (r.size(), self.devicePixelRatioF())
            if key != self._fit:
                self._fit = key
                want = (r.size() * key[1]).toSize()
                self._pixmap = QPixmap.fromImage(self.image.scaled(want, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation))
                self._pixmap.setDevicePixelRatio(key[1])
            p.save()
            p.setClipPath(path)
            p.setOpacity(t)
            p.drawPixmap(0, 0, self._pixmap)
            p.restore()
        elif self.failed:
            p.setPen(QColor(theme.MUTED))
            p.setFont(theme.ui_font(theme.SMALL))
            p.drawText(r.adjusted(8, 4, -8, -4), int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), "This picture cannot be read.")
        hover = max(self.anim.value("hover"), float(self.hasFocus()))
        edge = QColor(theme.FOCUS if hover else theme.HAIRLINE)
        edge.setAlphaF(0.35 + 0.55 * hover)
        p.setPen(QPen(edge, 1.0 + 0.4 * hover))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        if hover and r.width() > 90 and self.image is not None and self.toolTip():      # a sign that there is more to it
            spot = QRectF(r.right() - 34, r.top() + 8, 26, 26)
            p.setOpacity(hover * 0.92)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.CANVAS))
            p.drawRoundedRect(spot, 7, 7)
            icons.paint(p, "open", spot.adjusted(6, 6, -6, -6), QColor(theme.TEXT))
        p.end()

    # -- the hand ---------------------------------------------------------------------------------------------------------
    def enterEvent(self, e) -> None:  # noqa: N802
        super().enterEvent(e)
        self.anim.go("hover", 1.0, 140, motion.RELEASE)

    def leaveEvent(self, e) -> None:  # noqa: N802
        super().leaveEvent(e)
        self.anim.go("hover", 0.0, 200, motion.RELEASE)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        e.accept()

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton and self.place().contains(e.position()) and not self.failed:
            self.opened.emit()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and not self.failed:
            self.opened.emit()
        else:
            super().keyPressEvent(e)

    def focusInEvent(self, e) -> None:  # noqa: N802
        super().focusInEvent(e)
        self.update()

    def focusOutEvent(self, e) -> None:  # noqa: N802
        super().focusOutEvent(e)
        self.update()

    def contextMenuEvent(self, e) -> None:  # noqa: N802
        if self.image is None:
            return
        menu = QMenu(self)
        menu.addAction("Show on the stage", self.opened.emit)
        menu.addAction("Copy the picture", lambda: QGuiApplication.clipboard().setImage(self.image))
        self.menu.emit(menu)
        menu.exec(e.globalPos())
        menu.deleteLater()
