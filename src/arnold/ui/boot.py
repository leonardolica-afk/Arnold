"""The first thing on screen: the outline of Arnold's window while the real one is being built.

Reading the settings, starting the services and building nine pages takes a second or two in which nothing
could be seen. This window appears first, in the place and size the real one will have, and shows where things
will be: header, rail with its icons, the page. ``step()`` is called between the parts of the start-up; each one
moves a thin line under the header on, so it stands for work that was really done. When the real window
is there the outline fades out over it.

It holds no text, reads only the saved place of the window, and takes no part in anything else.
"""
from __future__ import annotations

import logging
from typing import Optional

from PySide6.QtCore import QByteArray, QEventLoop, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QApplication, QWidget

from . import icons, motion, skeleton, theme
from .animated import Anim, reduced_motion
from .tuning import T

log = logging.getLogger(__name__)
FADE_MS = 220
RAIL = ("overview", "home", "memory", "book", "models", "gallery", "browser", "lock", "settings")      # the icons of main_window.NAV
STEPS = 16                                  # about as many as the start-up has; the line never says "done" by itself


class BootWindow(QWidget):
    def __init__(self, page: str = "home", chat: bool = False, names: bool = True) -> None:
        super().__init__(None, Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)      # its end is not Arnold's end
        self.page, self.chat, self.names = page, chat, names
        self.done = 0
        self.anim = Anim(self, on_frame=self._fade)
        self.anim.track("gone", 0.0)
        self._leaving = False

    @classmethod
    def open(cls, config: dict) -> Optional["BootWindow"]:
        """Show it where the real window will be; None when that cannot be done (Arnold then starts without)."""
        try:
            general = config.get("general") or {}
            page = {"chat": "home"}.get(general.get("startup_page", "chat"), general.get("startup_page"))
            boot = cls(page or "home", chat=general.get("startup_page", "chat") == "chat", names=bool((config.get("ui") or {}).get("rail_labels", True)))
            saved = general.get("geometry") if general.get("remember_window", True) else ""
            if not (saved and boot.restoreGeometry(QByteArray.fromBase64(str(saved).encode()))):
                boot.resize(1280, 820)
                screen = QApplication.primaryScreen()
                if screen is not None:
                    area = screen.availableGeometry()
                    boot.move(area.center() - boot.rect().center())
            boot.show()
            QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
            return boot
        except Exception:  # noqa: BLE001 - an outline is never worth a failed start
            log.warning("no start-up outline", exc_info=True)
            return None

    def step(self) -> None:
        """One more part of the start-up is done."""
        self.done += 1
        self.repaint()                      # at once, and nothing else: no event reaches a half-built window

    def leave(self) -> None:
        """The real window is there: fade out over it."""
        if self._leaving:
            return
        self._leaving = True
        self.done = STEPS
        if reduced_motion() or not self.isVisible():
            self.close()
            self.deleteLater()
            return
        self.raise_()
        self.anim.go("gone", 1.0, FADE_MS, motion.LIGHT)
        QTimer.singleShot(FADE_MS + 600, self.close)          # should no frame come (a minimised window)

    def _fade(self, _now: float) -> None:
        if not self._leaving:
            return
        gone = self.anim.value("gone")
        self.setWindowOpacity(1.0 - gone)
        if gone >= 0.999:
            self.close()

    def rail(self) -> int:
        """The rail's width, as the real window will have it."""
        return T.layout.rail_w if self.names and self.height() >= T.layout.rail_compact_below else T.layout.rail_compact_w

    # -- the outline -------------------------------------------------------------------------------------------
    def blocks(self) -> tuple[list[skeleton.Block], list[skeleton.Block]]:
        """Frames and blocks of the page's part, in window coordinates."""
        w, h = self.width(), self.height()
        top, rail = T.layout.header_h, self.rail()
        frames: list[skeleton.Block] = []
        out: list[skeleton.Block] = [(62, top / 2 - 7, 62, 14, 4), (150, top / 2 - 5, 96, 10, 4)]
        right = w - 24
        for _ in range(3):
            right -= 34
            out.append((right, top / 2 - 9, 18, 18, 5))
        out.append((right - 150, top / 2 - 5, 104, 10, 4))
        x, y = rail + theme.PAGE[0], top + theme.PAGE[1]
        if self.page == "home":
            if self.chat and w - rail > T.layout.compact_below:
                side = max(300, (w - rail) * T.layout.chat_fraction)
                left = w - side + 20
                frames.append((w - side, top, side + 20, h - top + 20, 0))
                out += [(left, top + 24, 56, 14, 4), (left, top + 58, side - 40, 32, theme.R_CONTROL),
                        (left + side * 0.36, top + 128, side * 0.64 - 40, 34, theme.R_CARD), (left, top + 192, side * 0.72, 10, 4),
                        (left, top + 214, side * 0.62, 10, 4), (left, top + 236, side * 0.34, 10, 4),
                        (left, h - 62, side - 40, 44, theme.R_CARD)]
            return frames, out
        out += [(x, y, 150, 22, 5), (x, y + 34, 420, 10, 4)]
        if self.page == "models":
            f, b, _ = skeleton.tiles(w - x - theme.PAGE[2], max(1, int((h - y - 190) // 86)))
            frames += [(a + x, c + y + 170, *rest) for a, c, *rest in f]
            out += [(a + x, c + y + 170, *rest) for a, c, *rest in b] + [(x, y + 76, 320, 12, 4), (x, y + 116, w - x - theme.PAGE[2], 34, 8)]
        return frames, out

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        top, rail = T.layout.header_h, self.rail()
        p.fillRect(self.rect(), QColor(theme.CANVAS))
        frames, blocks = self.blocks()
        chat = frames and self.page == "home"
        middle = QPointF(rail + (w - rail - (w - frames[0][0] if chat else 0)) / 2, top + (h - top) / 2)
        if self.page == "home":                             # where the eye will be
            r = min(w - rail, h - top) * 0.13
            glow = QRadialGradient(middle, r * 3.4)
            glow.setColorAt(0.0, QColor(theme.SOFT_CENTER))
            glow.setColorAt(1.0, QColor(theme.CANVAS))
            p.fillRect(QRectF(rail, top, w - rail, h - top), glow)
            p.setPen(QPen(skeleton.LIT, 1.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(middle, r, r)
            p.drawEllipse(middle, r * 0.54, r * 0.54)
        p.fillRect(QRectF(0, 0, w, top), QColor(theme.HEADER))
        p.fillRect(QRectF(0, top, rail, h - top), QColor(theme.RAIL))
        if chat:
            p.fillRect(QRectF(frames[0][0], top, w, h), QColor(theme.CHAT))
            frames = []
        p.setPen(QColor(theme.HAIRLINE_SOFT))
        p.drawLine(0, top - 1, w, top - 1)
        p.drawLine(rail - 1, top, rail - 1, h)
        p.setPen(QPen(skeleton.LIT, 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(36, top / 2), 13, 13)
        for i, name in enumerate(RAIL):
            named = rail == T.layout.rail_w
            icons.paint(p, name, QRectF((rail - 1) / 2 - 11, top + (17 + i * 62 if named else 21 + i * 48), 22, 22), skeleton.LIT, 1.4)
            if not named:
                continue
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(skeleton.BASE)
            p.drawRoundedRect(QRectF((rail - 1) / 2 - 17, top + 49 + i * 62, 34, 7), 3, 3)
        skeleton.paint(p, frames, blocks, w, None)
        share = min(0.96, 1.0 - 0.80 ** self.done) if self.done < STEPS else 1.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.FOCUS))
        p.drawRect(QRectF(0, top - 2, w * share, 2))
