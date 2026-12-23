"""The actionable toast: a warning or error that says where to fix it ("Fix in Settings →").

It appears at the top centre of the page area for a notice that carries a target
(``core.notices.TARGETS``), stays for ``SHOW_S`` seconds (longer while the pointer is on it), and
its action opens the target with the setting highlighted. The bell keeps the notice either way.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from . import icons, theme
from .animated import Anim
from .chrome import IconButton
from .kit import EASE_OUT

SHOW_S = 9
LEVEL_COLORS = {"warning": "#FBBF24", "error": "#F87171"}


class _WarnIcon(QWidget):
    def __init__(self, color: str) -> None:
        super().__init__()
        self.color = color
        self.setFixedSize(22, 22)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        icons.paint(p, "warn", QRectF(0, 0, 22, 22), QColor(self.color), 1.6)


class ActionToast(QWidget):
    act = Signal(dict)

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.target: Optional[dict] = None
        self.notice_id = ""
        self.color = LEVEL_COLORS["warning"]
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 10, 10, 10)
        lay.setSpacing(14)
        self.icon = _WarnIcon(self.color)
        lay.addWidget(self.icon)
        self.text = QLabel("")
        self.text.setStyleSheet(f"color: {theme.TEXT}; font-size: 14px;")
        lay.addWidget(self.text, 1)
        self.button = QPushButton("")
        self.button.setProperty("variant", "link")
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.clicked.connect(self._go)
        lay.addWidget(self.button)
        self.btn_close = IconButton("close", "Dismiss", size=QSize(28, 28))
        self.btn_close.clicked.connect(self.dismiss)
        lay.addWidget(self.btn_close)
        self.anim = Anim(self, on_frame=self._frame)
        self.anim.track("show", 0.0)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._timeout)
        self.hide()

    def show_notice(self, notice) -> None:
        self.target, self.notice_id = dict(notice.target or {}), notice.id
        self.color = LEVEL_COLORS.get(notice.level, LEVEL_COLORS["warning"])
        self.icon.color = self.color
        self.icon.update()
        full = f"{notice.title}: {notice.detail}" if notice.detail and notice.detail != notice.title else notice.title
        self.text.setText(full if len(full) <= 96 else full[:95] + "…")
        self.text.setToolTip(notice.detail)
        self.button.setText(f"{self.target.get('action') or 'Open'} →")
        self.adjustSize()
        self.place()
        self.show()
        self.raise_()
        self.anim.go("show", 1.0, 320, EASE_OUT)
        self.timer.start(SHOW_S * 1000)

    def place(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        w = min(max(self.sizeHint().width(), 420), 760, parent.width() - 48)
        t = self.anim.value("show")
        self.setGeometry((parent.width() - w) // 2, int(12 + 10 * (t - 1)), w, 48)

    def _frame(self, _now: float) -> None:
        self.place()
        if self.anim.value("show") <= 0.001 and not self.timer.isActive():
            self.hide()

    def _timeout(self) -> None:
        if self.underMouse():
            self.timer.start(3000)
            return
        self.dismiss()

    def dismiss(self) -> None:
        self.timer.stop()
        self.anim.go("show", 0.0, 220, EASE_OUT)

    def _go(self) -> None:
        target = self.target
        self.dismiss()
        if target:
            self.act.emit(target)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(max(0.0, min(1.0, self.anim.value("show"))))
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        edge = QColor(self.color)
        edge.setAlphaF(0.55)
        p.setPen(QPen(edge, 1))
        p.setBrush(QColor(17, 22, 32, 245))
        p.drawRoundedRect(r, 14, 14)
