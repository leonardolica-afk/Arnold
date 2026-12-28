"""The one switch of the interface, painted the same wherever something is on or off."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter

from . import theme

SWITCH = QSize(36, 20)


def paint_switch(p: QPainter, r: QRectF, on: float, enabled: bool = True, hover: float = 0.0) -> None:
    """The one switch of the interface: ``on`` runs from 0 to 1."""
    off, lit = QColor("#2A323B"), QColor(theme.SWITCH_ON)
    k = max(0.0, min(1.0, on))
    track = QColor.fromRgbF(*(a + (b - a) * k for a, b in zip(off.getRgbF()[:3], lit.getRgbF()[:3])))
    if hover:
        track = track.lighter(int(100 + 12 * hover))
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setOpacity(1.0 if enabled else 0.4)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(track)
    p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
    d = r.height() - 6
    x = r.x() + 3 + (r.width() - 6 - d) * k
    p.setBrush(QColor("#FFFFFF") if k > 0.5 else QColor("#C3CCD5"))
    p.drawEllipse(QRectF(x, r.y() + 3, d, d))
    p.restore()
