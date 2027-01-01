"""Procedural stroke icons (crisp at any DPI, recoloured freely, no asset files).

Every icon is drawn in a 24 x 24 design box with a ~1.5 px stroke, matching the slim
stroke style of the reference rail. ``paint(painter, name, rect, color)`` draws one;
``icon(name, color, size)`` wraps it in a QIcon for standard buttons.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def _path_home(p: QPainterPath) -> None:
    p.moveTo(4, 11)
    p.lineTo(12, 4)
    p.lineTo(20, 11)
    p.moveTo(6.5, 9.5)
    p.lineTo(6.5, 20)
    p.lineTo(17.5, 20)
    p.lineTo(17.5, 9.5)
    p.moveTo(10, 20)
    p.lineTo(10, 14.5)
    p.lineTo(14, 14.5)
    p.lineTo(14, 20)


def _path_memory(p: QPainterPath) -> None:
    p.addEllipse(QRectF(5, 3.5, 14, 5))
    for y in (6, 11.5, 17):
        if y > 6:
            p.moveTo(5, y)
            p.arcTo(QRectF(5, y - 2.5, 14, 5), 180, 180)
    p.moveTo(5, 6)
    p.lineTo(5, 17)
    p.moveTo(19, 6)
    p.lineTo(19, 17)


def _path_models(p: QPainterPath) -> None:
    p.moveTo(12, 3.5)
    p.lineTo(19.5, 7.5)
    p.lineTo(19.5, 16.5)
    p.lineTo(12, 20.5)
    p.lineTo(4.5, 16.5)
    p.lineTo(4.5, 7.5)
    p.closeSubpath()
    p.moveTo(4.5, 7.5)
    p.lineTo(12, 11.5)
    p.lineTo(19.5, 7.5)
    p.moveTo(12, 11.5)
    p.lineTo(12, 20.5)


def _path_browser(p: QPainterPath) -> None:
    p.addRoundedRect(QRectF(3.5, 5, 17, 14), 2, 2)
    p.moveTo(3.5, 9)
    p.lineTo(20.5, 9)
    for x in (6, 8, 10):
        p.addEllipse(QPointF(x, 7), 0.35, 0.35)


def _path_settings(p: QPainterPath) -> None:
    for y, x in ((7.5, 9), (16.5, 15)):
        p.moveTo(4, y)
        p.lineTo(x - 2.2, y)
        p.addEllipse(QPointF(x, y), 2.2, 2.2)
        p.moveTo(x + 2.2, y)
        p.lineTo(20, y)


def _path_logs(p: QPainterPath) -> None:
    p.moveTo(14, 3.5)
    p.lineTo(6, 3.5)
    p.lineTo(6, 20.5)
    p.lineTo(18, 20.5)
    p.lineTo(18, 7.5)
    p.closeSubpath()
    p.moveTo(14, 3.5)
    p.lineTo(14, 7.5)
    p.lineTo(18, 7.5)
    for y in (11.5, 14.5, 17.5):
        p.moveTo(9, y)
        p.lineTo(15, y)


def _path_pulse(p: QPainterPath) -> None:
    p.moveTo(3, 13)
    p.lineTo(8, 13)
    p.lineTo(10.5, 7)
    p.lineTo(13.5, 18)
    p.lineTo(16, 13)
    p.lineTo(21, 13)


def _path_mic(p: QPainterPath) -> None:
    p.addRoundedRect(QRectF(9, 3.5, 6, 11), 3, 3)
    p.moveTo(6, 11.5)
    p.arcTo(QRectF(6, 5.5, 12, 12), 180, 180)
    p.moveTo(12, 17.5)
    p.lineTo(12, 20.5)


def _path_stop(p: QPainterPath) -> None:
    p.addRoundedRect(QRectF(7, 7, 10, 10), 1.6, 1.6)


def _path_chat(p: QPainterPath) -> None:
    p.moveTo(7, 4.5)
    p.lineTo(17, 4.5)
    p.quadTo(20, 4.5, 20, 7.5)
    p.lineTo(20, 13.5)
    p.quadTo(20, 16.5, 17, 16.5)
    p.lineTo(11, 16.5)
    p.lineTo(7, 19.8)
    p.lineTo(7, 16.5)
    p.quadTo(4, 16.5, 4, 13.5)
    p.lineTo(4, 7.5)
    p.quadTo(4, 4.5, 7, 4.5)


def _path_close(p: QPainterPath) -> None:
    p.moveTo(6.5, 6.5)
    p.lineTo(17.5, 17.5)
    p.moveTo(17.5, 6.5)
    p.lineTo(6.5, 17.5)


def _path_drop(p: QPainterPath) -> None:                # a drop of colour
    p.moveTo(12, 4)
    p.cubicTo(15.6, 8.4, 17.8, 11.2, 17.8, 14.2)
    p.cubicTo(17.8, 17.6, 15.2, 20, 12, 20)
    p.cubicTo(8.8, 20, 6.2, 17.6, 6.2, 14.2)
    p.cubicTo(6.2, 11.2, 8.4, 8.4, 12, 4)
    p.moveTo(9.2, 14.4)
    p.cubicTo(9.4, 16, 10.4, 17, 12, 17.2)


def _path_minimize(p: QPainterPath) -> None:
    p.moveTo(6, 12)
    p.lineTo(18, 12)


def _path_maximize(p: QPainterPath) -> None:
    p.addRect(QRectF(6.5, 6.5, 11, 11))


def _path_restore(p: QPainterPath) -> None:
    p.addRect(QRectF(6, 8.5, 9.5, 9.5))
    p.moveTo(8.5, 8.5)
    p.lineTo(8.5, 6)
    p.lineTo(18, 6)
    p.lineTo(18, 15.5)
    p.lineTo(15.5, 15.5)


def _path_send(p: QPainterPath) -> None:
    p.moveTo(4.5, 12)
    p.lineTo(19.5, 12)
    p.moveTo(13.5, 6)
    p.lineTo(19.5, 12)
    p.lineTo(13.5, 18)


def _path_plus(p: QPainterPath) -> None:
    p.moveTo(12, 5.5)
    p.lineTo(12, 18.5)
    p.moveTo(5.5, 12)
    p.lineTo(18.5, 12)


def _path_history(p: QPainterPath) -> None:
    p.addEllipse(QPointF(12, 12), 8, 8)
    p.moveTo(12, 7.5)
    p.lineTo(12, 12)
    p.lineTo(15, 14)


def _path_back(p: QPainterPath) -> None:
    p.moveTo(14.5, 6)
    p.lineTo(8.5, 12)
    p.lineTo(14.5, 18)


def _path_fold(p: QPainterPath) -> None:                # "make this narrower": an arrowhead, wide and quiet
    p.moveTo(16, 4)
    p.lineTo(8, 12)
    p.lineTo(16, 20)


def _path_unfold(p: QPainterPath) -> None:
    p.moveTo(8, 4)
    p.lineTo(16, 12)
    p.lineTo(8, 20)


def _path_fit(p: QPainterPath) -> None:
    for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        cx, cy = 12 + 7 * sx, 12 + 7 * sy
        p.moveTo(cx, cy - 4 * sy)
        p.lineTo(cx, cy)
        p.lineTo(cx - 4 * sx, cy)


def _path_speaker(p: QPainterPath) -> None:
    p.moveTo(4.5, 9.5)
    p.lineTo(8, 9.5)
    p.lineTo(12.5, 5.5)
    p.lineTo(12.5, 18.5)
    p.lineTo(8, 14.5)
    p.lineTo(4.5, 14.5)
    p.closeSubpath()
    p.moveTo(15.5, 9)
    p.quadTo(17.5, 12, 15.5, 15)
    p.moveTo(17.8, 6.8)
    p.quadTo(21.5, 12, 17.8, 17.2)


def _path_muted(p: QPainterPath) -> None:
    p.moveTo(4.5, 9.5)
    p.lineTo(8, 9.5)
    p.lineTo(12.5, 5.5)
    p.lineTo(12.5, 18.5)
    p.lineTo(8, 14.5)
    p.lineTo(4.5, 14.5)
    p.closeSubpath()
    p.moveTo(15.5, 9.5)
    p.lineTo(20.5, 14.5)
    p.moveTo(20.5, 9.5)
    p.lineTo(15.5, 14.5)


def _path_copy(p: QPainterPath) -> None:
    p.addRoundedRect(QRectF(8.5, 8.5, 11, 11), 2.5, 2.5)
    p.moveTo(15.5, 5.5)
    p.lineTo(15.5, 5.0)
    p.quadTo(15.5, 4.5, 15, 4.5)
    p.lineTo(6.5, 4.5)
    p.quadTo(4.5, 4.5, 4.5, 6.5)
    p.lineTo(4.5, 15)
    p.quadTo(4.5, 15.5, 5.0, 15.5)
    p.lineTo(5.5, 15.5)


def _path_replay(p: QPainterPath) -> None:
    p.arcMoveTo(QRectF(5, 5, 14, 14), 110)
    p.arcTo(QRectF(5, 5, 14, 14), 110, 290)
    p.moveTo(7.2, 4.2)
    p.lineTo(8.4, 7.6)
    p.lineTo(11.8, 6.6)


def _path_check(p: QPainterPath) -> None:
    p.moveTo(5.5, 12.5)
    p.lineTo(10, 17)
    p.lineTo(18.5, 7.5)


def _path_bell(p: QPainterPath) -> None:
    p.moveTo(6, 16.5)
    p.lineTo(6, 11)
    p.cubicTo(6, 7.4, 8.7, 5, 12, 5)
    p.cubicTo(15.3, 5, 18, 7.4, 18, 11)
    p.lineTo(18, 16.5)
    p.lineTo(19.5, 18)
    p.lineTo(4.5, 18)
    p.closeSubpath()
    p.moveTo(10.2, 20.2)
    p.quadTo(12, 21.6, 13.8, 20.2)
    p.moveTo(12, 3.4)
    p.lineTo(12, 5)


def _path_lock(p: QPainterPath) -> None:
    p.addRoundedRect(QRectF(5.5, 10.5, 13, 9.5), 2.5, 2.5)
    p.moveTo(8.5, 10.5)
    p.lineTo(8.5, 7.5)
    p.cubicTo(8.5, 5.5, 10, 4, 12, 4)
    p.cubicTo(14, 4, 15.5, 5.5, 15.5, 7.5)
    p.lineTo(15.5, 10.5)
    p.moveTo(12, 14)
    p.lineTo(12, 16.5)


def _path_folder(p: QPainterPath) -> None:
    p.moveTo(4, 7.5)
    p.quadTo(4, 5.5, 6, 5.5)
    p.lineTo(9.5, 5.5)
    p.lineTo(11.5, 7.5)
    p.lineTo(18, 7.5)
    p.quadTo(20, 7.5, 20, 9.5)
    p.lineTo(20, 16.5)
    p.quadTo(20, 18.5, 18, 18.5)
    p.lineTo(6, 18.5)
    p.quadTo(4, 18.5, 4, 16.5)
    p.closeSubpath()


def _path_globe(p: QPainterPath) -> None:
    p.addEllipse(QRectF(4, 4, 16, 16))
    p.addEllipse(QRectF(8.5, 4, 7, 16))
    p.moveTo(4.5, 12)
    p.lineTo(19.5, 12)


def _path_overview(p: QPainterPath) -> None:
    for x, y in ((4.5, 4.5), (13.5, 4.5), (4.5, 13.5), (13.5, 13.5)):
        p.addRoundedRect(QRectF(x, y, 6, 6), 1.6, 1.6)


def _path_regen(p: QPainterPath) -> None:
    p.arcMoveTo(QRectF(5, 5, 14, 14), 30)
    p.arcTo(QRectF(5, 5, 14, 14), 30, 150)
    p.moveTo(5.2, 8.0)
    p.lineTo(5.6, 12.4)
    p.lineTo(9.6, 11.0)
    p.arcMoveTo(QRectF(5, 5, 14, 14), 210)
    p.arcTo(QRectF(5, 5, 14, 14), 210, 150)
    p.moveTo(18.8, 16.0)
    p.lineTo(18.4, 11.6)
    p.lineTo(14.4, 13.0)


def _path_debug(p: QPainterPath) -> None:
    p.addRoundedRect(QRectF(8, 8, 8, 11), 4, 4)
    p.moveTo(12, 8)
    p.lineTo(12, 19)
    p.moveTo(9.5, 8.2)
    p.lineTo(8, 5.5)
    p.moveTo(14.5, 8.2)
    p.lineTo(16, 5.5)
    for y in (11, 14.5):
        p.moveTo(8, y)
        p.lineTo(4.5, y - 0.5)
        p.moveTo(16, y)
        p.lineTo(19.5, y - 0.5)
    p.moveTo(8.6, 17.5)
    p.lineTo(5.5, 19.5)
    p.moveTo(15.4, 17.5)
    p.lineTo(18.5, 19.5)


def _path_filter(p: QPainterPath) -> None:
    p.moveTo(4.5, 5.5)
    p.lineTo(19.5, 5.5)
    p.lineTo(13.8, 12.5)
    p.lineTo(13.8, 18.5)
    p.lineTo(10.2, 16.8)
    p.lineTo(10.2, 12.5)
    p.closeSubpath()


def _path_search(p: QPainterPath) -> None:
    p.addEllipse(QRectF(4.5, 4.5, 11, 11))
    p.moveTo(13.8, 13.8)
    p.lineTo(19.5, 19.5)


def _path_warn(p: QPainterPath) -> None:
    p.moveTo(12, 4)
    p.lineTo(20.5, 19)
    p.lineTo(3.5, 19)
    p.closeSubpath()
    p.moveTo(12, 9.5)
    p.lineTo(12, 13.8)
    p.moveTo(12, 16.4)
    p.lineTo(12, 16.6)


def _path_grip(p: QPainterPath) -> None:
    for x in (9.5, 14.5):
        for y in (6.5, 12, 17.5):
            p.addEllipse(QPointF(x, y), 0.9, 0.9)


def _path_wave(p: QPainterPath) -> None:
    for x, h in ((5, 3), (8, 8), (11, 14), (14, 9), (17, 12), (20, 4)):
        p.moveTo(x, 12 - h / 2)
        p.lineTo(x, 12 + h / 2)


def _path_image(p: QPainterPath) -> None:
    p.addRoundedRect(QRectF(4, 5, 16, 14), 2.5, 2.5)
    p.addEllipse(QRectF(8, 8, 3, 3))
    p.moveTo(4.5, 17)
    p.lineTo(10, 12.5)
    p.lineTo(13.5, 15.5)
    p.lineTo(16, 13.5)
    p.lineTo(19.5, 16.5)


def _path_code(p: QPainterPath) -> None:
    p.moveTo(9, 7)
    p.lineTo(4, 12)
    p.lineTo(9, 17)
    p.moveTo(15, 7)
    p.lineTo(20, 12)
    p.lineTo(15, 17)


def _path_chip(p: QPainterPath) -> None:
    p.addRoundedRect(QRectF(7, 7, 10, 10), 2, 2)
    p.addRoundedRect(QRectF(10, 10, 4, 4), 0.8, 0.8)
    for t in (9.5, 12, 14.5):
        p.moveTo(t, 7)
        p.lineTo(t, 4.5)
        p.moveTo(t, 17)
        p.lineTo(t, 19.5)
        p.moveTo(7, t)
        p.lineTo(4.5, t)
        p.moveTo(17, t)
        p.lineTo(19.5, t)


def _path_cube(p: QPainterPath) -> None:
    p.moveTo(12, 3.8)
    p.lineTo(19.5, 8)
    p.lineTo(19.5, 16)
    p.lineTo(12, 20.2)
    p.lineTo(4.5, 16)
    p.lineTo(4.5, 8)
    p.closeSubpath()
    p.moveTo(4.5, 8)
    p.lineTo(12, 12.2)
    p.lineTo(19.5, 8)
    p.moveTo(12, 12.2)
    p.lineTo(12, 20.2)


def _path_arrow(p: QPainterPath) -> None:
    p.moveTo(5, 12)
    p.lineTo(19, 12)
    p.moveTo(14, 7)
    p.lineTo(19, 12)
    p.lineTo(14, 17)


def _path_open(p: QPainterPath) -> None:
    p.moveTo(6.5, 17.5)
    p.lineTo(17.5, 6.5)
    p.moveTo(9, 6.5)
    p.lineTo(17.5, 6.5)
    p.lineTo(17.5, 15)


def _path_reset(p: QPainterPath) -> None:
    p.arcMoveTo(QRectF(5, 5, 14, 14), 120)
    p.arcTo(QRectF(5, 5, 14, 14), 120, 300)
    p.moveTo(6.2, 3.8)
    p.lineTo(7.4, 8.0)
    p.lineTo(11.4, 7.0)


def _path_cursor(p: QPainterPath) -> None:
    p.moveTo(6, 4)
    p.lineTo(18, 13)
    p.lineTo(12.5, 13.6)
    p.lineTo(15.5, 19.5)
    p.lineTo(13, 20.5)
    p.lineTo(10.2, 14.6)
    p.lineTo(6, 18.5)
    p.closeSubpath()


def _path_star(p: QPainterPath) -> None:
    p.moveTo(12.0, 4.2)
    p.lineTo(14.12, 9.49)
    p.lineTo(19.8, 9.87)
    p.lineTo(15.42, 13.51)
    p.lineTo(16.82, 19.03)
    p.lineTo(12.0, 16.0)
    p.lineTo(7.18, 19.03)
    p.lineTo(8.58, 13.51)
    p.lineTo(4.2, 9.87)
    p.lineTo(9.88, 9.49)
    p.closeSubpath()

def _path_journal(p: QPainterPath) -> None:
    """A journal: two open pages, lines on one of them."""
    p.moveTo(12, 6.5)
    p.quadTo(8.5, 4.2, 4, 5)
    p.lineTo(4, 18)
    p.quadTo(8.5, 17.2, 12, 19.5)
    p.quadTo(15.5, 17.2, 20, 18)
    p.lineTo(20, 5)
    p.quadTo(15.5, 4.2, 12, 6.5)
    p.lineTo(12, 19.5)
    for y in (9.2, 12.4):
        p.moveTo(14.8, y)
        p.quadTo(16, y - 0.4, 17.3, y - 0.5)


def _path_brain(p: QPainterPath) -> None:
    """Two halves with a fold in each: who thinks."""
    for s in (-1, 1):
        p.moveTo(12, 5.2)
        p.cubicTo(12 + s * 1.2, 2.6, 12 + s * 5.4, 2.9, 12 + s * 5.4, 6.4)
        p.cubicTo(12 + s * 8.6, 7.2, 12 + s * 9.2, 11.2, 12 + s * 7.0, 12.9)
        p.cubicTo(12 + s * 8.2, 16.0, 12 + s * 6.0, 18.4, 12 + s * 3.9, 18.2)
        p.cubicTo(12 + s * 3.2, 20.8, 12 + s * 0.6, 20.8, 12, 18.8)
        p.moveTo(12 + s * 5.4, 6.4)
        p.cubicTo(12 + s * 5.2, 8.0, 12 + s * 4.4, 8.6, 12 + s * 3.2, 8.8)
        p.moveTo(12 + s * 7.0, 12.9)
        p.cubicTo(12 + s * 5.6, 13.6, 12 + s * 4.2, 13.2, 12 + s * 3.4, 12.2)
    p.moveTo(12, 5.2)
    p.lineTo(12, 18.8)


def _path_spark(p: QPainterPath) -> None:
    """A four-pointed star: the quick first take."""
    p.moveTo(12, 3.5)
    p.cubicTo(12.7, 9.2, 14.8, 11.3, 20.5, 12)
    p.cubicTo(14.8, 12.7, 12.7, 14.8, 12, 20.5)
    p.cubicTo(11.3, 14.8, 9.2, 12.7, 3.5, 12)
    p.cubicTo(9.2, 11.3, 11.3, 9.2, 12, 3.5)


def _path_idea(p: QPainterPath) -> None:
    """A light bulb."""
    p.moveTo(9.2, 17)
    p.cubicTo(9.2, 14.6, 6, 13.4, 6, 9.4)
    p.cubicTo(6, 6, 8.7, 3.4, 12, 3.4)
    p.cubicTo(15.3, 3.4, 18, 6, 18, 9.4)
    p.cubicTo(18, 13.4, 14.8, 14.6, 14.8, 17)
    p.closeSubpath()
    p.moveTo(10.2, 20.3)
    p.lineTo(13.8, 20.3)


def _path_goal(p: QPainterPath) -> None:
    p.addEllipse(QRectF(3.5, 3.5, 17, 17))
    p.addEllipse(QRectF(8, 8, 8, 8))
    p.addEllipse(QRectF(11.6, 11.6, 0.8, 0.8))


def _path_sum(p: QPainterPath) -> None:
    """Sigma."""
    p.moveTo(17.5, 7.5)
    p.lineTo(17.5, 5)
    p.lineTo(6.5, 5)
    p.lineTo(12.6, 12)
    p.lineTo(6.5, 19)
    p.lineTo(17.5, 19)
    p.lineTo(17.5, 16.5)


def _path_fork(p: QPainterPath) -> None:
    """A way that parts: another approach."""
    p.moveTo(12, 20.5)
    p.lineTo(12, 14)
    p.cubicTo(12, 10, 6.5, 10.5, 6.5, 5)
    p.moveTo(12, 14)
    p.cubicTo(12, 10, 17.5, 10.5, 17.5, 5)
    p.moveTo(3.8, 7.6)
    p.lineTo(6.5, 4.6)
    p.lineTo(9.2, 7.6)
    p.moveTo(14.8, 7.6)
    p.lineTo(17.5, 4.6)
    p.lineTo(20.2, 7.6)


def _path_doubt(p: QPainterPath) -> None:
    """A question mark."""
    p.moveTo(7.6, 8.4)
    p.cubicTo(7.8, 5.4, 9.8, 3.9, 12.2, 3.9)
    p.cubicTo(14.8, 3.9, 16.7, 5.6, 16.7, 8.1)
    p.cubicTo(16.7, 11.6, 12, 11.6, 12, 15.2)
    p.addEllipse(QRectF(11.5, 19.1, 1.0, 1.0))


def _path_answer(p: QPainterPath) -> None:
    """A speech bubble with lines of text."""
    p.moveTo(6, 4.5)
    p.lineTo(18, 4.5)
    p.quadTo(20.5, 4.5, 20.5, 7)
    p.lineTo(20.5, 14)
    p.quadTo(20.5, 16.5, 18, 16.5)
    p.lineTo(12, 16.5)
    p.lineTo(7.5, 20.3)
    p.lineTo(7.5, 16.5)
    p.lineTo(6, 16.5)
    p.quadTo(3.5, 16.5, 3.5, 14)
    p.lineTo(3.5, 7)
    p.quadTo(3.5, 4.5, 6, 4.5)
    p.moveTo(7.8, 8.8)
    p.lineTo(16.2, 8.8)
    p.moveTo(7.8, 12.3)
    p.lineTo(13.2, 12.3)


def _path_page(p: QPainterPath) -> None:
    p.moveTo(6, 3.5)
    p.lineTo(14, 3.5)
    p.lineTo(18.5, 8)
    p.lineTo(18.5, 20.5)
    p.lineTo(6, 20.5)
    p.closeSubpath()
    p.moveTo(14, 3.5)
    p.lineTo(14, 8)
    p.lineTo(18.5, 8)
    for y, x in ((12.2, 15), (15.8, 13)):
        p.moveTo(9.2, y)
        p.lineTo(x, y)


def _path_mind(p: QPainterPath) -> None:
    """Four bubbles joined: the map of a thought."""
    p.addEllipse(QRectF(9, 9, 6, 6))
    p.addEllipse(QRectF(3, 4, 4, 4))
    p.addEllipse(QRectF(17, 3.4, 4, 4))
    p.addEllipse(QRectF(16.4, 17, 4, 4))
    for x0, y0, x1, y1 in ((6.6, 7.3, 9.6, 10.1), (17.4, 6.9, 14.3, 10), (14.2, 14.1, 17, 17.5)):
        p.moveTo(x0, y0)
        p.lineTo(x1, y1)


def _path_vault(p: QPainterPath) -> None:
    """A book of notes, open."""
    p.moveTo(12, 6.6)
    p.cubicTo(9.8, 4.9, 6.6, 4.6, 3.5, 5.2)
    p.lineTo(3.5, 18.2)
    p.cubicTo(6.6, 17.6, 9.8, 17.9, 12, 19.6)
    p.cubicTo(14.2, 17.9, 17.4, 17.6, 20.5, 18.2)
    p.lineTo(20.5, 5.2)
    p.cubicTo(17.4, 4.6, 14.2, 4.9, 12, 6.6)
    p.lineTo(12, 19.6)


def _path_more(p: QPainterPath) -> None:
    for x in (5, 12, 19):
        p.addEllipse(QRectF(x - 1, 11, 2, 2))


def _path_wide(p: QPainterPath) -> None:
    """Two arrows apart: more room."""
    p.moveTo(14, 4.5)
    p.lineTo(19.5, 4.5)
    p.lineTo(19.5, 10)
    p.moveTo(19.5, 4.5)
    p.lineTo(13.4, 10.6)
    p.moveTo(10, 19.5)
    p.lineTo(4.5, 19.5)
    p.lineTo(4.5, 14)
    p.moveTo(4.5, 19.5)
    p.lineTo(10.6, 13.4)


def _path_dock(p: QPainterPath) -> None:                # a page with a panel set into its right side
    p.addRoundedRect(QRectF(3.5, 5, 17, 14), 2, 2)
    p.moveTo(14, 5)
    p.lineTo(14, 19)
    p.moveTo(6.5, 12)
    p.lineTo(11, 12)
    p.moveTo(9, 10)
    p.lineTo(11, 12)
    p.lineTo(9, 14)


def _path_grid(p: QPainterPath) -> None:
    for x in (4, 13.5):
        for y in (4, 13.5):
            p.addRoundedRect(QRectF(x, y, 6.5, 6.5), 1.5, 1.5)


def _path_rows(p: QPainterPath) -> None:
    for y in (4.5, 13.5):
        p.addRoundedRect(QRectF(4, y, 16, 6), 1.5, 1.5)


def _path_deck(p: QPainterPath) -> None:                # one card in front, its neighbours beside it
    p.addRoundedRect(QRectF(7.5, 5, 9, 14), 1.5, 1.5)
    p.moveTo(4, 7.5)
    p.lineTo(4, 16.5)
    p.moveTo(20, 7.5)
    p.lineTo(20, 16.5)


def _path_hero(p: QPainterPath) -> None:                # one large, a row of small ones under it
    p.addRoundedRect(QRectF(4, 4, 16, 10), 1.5, 1.5)
    for x in (4, 10, 16):
        p.addRoundedRect(QRectF(x, 17, 4, 3), 0.8, 0.8)


def _path_gallery(p: QPainterPath) -> None:             # pictures of data: bars in a frame
    p.addRoundedRect(QRectF(3.5, 4.5, 17, 15), 2, 2)
    for x, y in ((8, 12), (12, 8.5), (16, 10.5)):
        p.moveTo(x, 16)
        p.lineTo(x, y)


_PATHS = {"journal": _path_journal, "drop": _path_drop, "bell": _path_bell, "lock": _path_lock, "folder": _path_folder, "globe": _path_globe,
          "copy": _path_copy, "replay": _path_replay, "check": _path_check, "home": _path_home, "memory": _path_memory, "models": _path_models, "browser": _path_browser,
          "settings": _path_settings, "logs": _path_logs, "pulse": _path_pulse, "mic": _path_mic,
          "stop": _path_stop, "chat": _path_chat, "close": _path_close, "minimize": _path_minimize,
          "maximize": _path_maximize, "restore": _path_restore, "send": _path_send, "plus": _path_plus,
          "history": _path_history, "back": _path_back, "fit": _path_fit, "fold": _path_fold, "unfold": _path_unfold, "speaker": _path_speaker,
          "muted": _path_muted, "overview": _path_overview, "regen": _path_regen, "debug": _path_debug,
          "filter": _path_filter, "search": _path_search, "warn": _path_warn, "grip": _path_grip,
          "wave": _path_wave, "image": _path_image, "code": _path_code, "chip": _path_chip, "cube": _path_cube,
          "arrow": _path_arrow, "open": _path_open, "reset": _path_reset, "cursor": _path_cursor, "star": _path_star,
          "brain": _path_brain, "spark": _path_spark, "idea": _path_idea, "goal": _path_goal, "sum": _path_sum, "fork": _path_fork,
          "doubt": _path_doubt, "answer": _path_answer, "page": _path_page, "mind": _path_mind, "wide": _path_wide,
          "book": _path_vault, "more": _path_more, "dock": _path_dock, "grid": _path_grid, "rows": _path_rows, "deck": _path_deck,
          "hero": _path_hero, "gallery": _path_gallery}


def paint(painter: QPainter, name: str, rect: QRectF, color: QColor, stroke: float = 1.5,
          fill: bool = False) -> None:
    build = _PATHS.get(name)
    if build is None:
        return
    path = QPainterPath()
    build(path)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = min(rect.width(), rect.height()) / 24.0
    painter.translate(rect.center().x() - 12 * s, rect.center().y() - 12 * s)
    painter.scale(s, s)
    pen = QPen(color)
    pen.setWidthF(stroke / s if s > 0 else stroke)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(color if fill else Qt.BrushStyle.NoBrush)
    painter.drawPath(path)
    painter.restore()


def paint_mark(painter: QPainter, rect: QRectF, color: QColor) -> None:
    """Arnold's mark: an open 'A' with a cut-out heart."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    w, h = rect.width(), rect.height()
    x0, y0 = rect.x(), rect.y()
    outer = QPainterPath()
    outer.moveTo(x0 + 0.50 * w, y0 + 0.06 * h)
    outer.lineTo(x0 + 0.98 * w, y0 + 0.92 * h)
    outer.lineTo(x0 + 0.02 * w, y0 + 0.92 * h)
    outer.closeSubpath()
    inner = QPainterPath()
    inner.moveTo(x0 + 0.50 * w, y0 + 0.40 * h)
    inner.lineTo(x0 + 0.735 * w, y0 + 0.80 * h)
    inner.lineTo(x0 + 0.265 * w, y0 + 0.80 * h)
    inner.closeSubpath()
    notch = QPainterPath()
    notch.moveTo(x0 + 0.50 * w, y0 + 0.60 * h)
    notch.lineTo(x0 + 0.62 * w, y0 + 0.92 * h)
    notch.lineTo(x0 + 0.38 * w, y0 + 0.92 * h)
    notch.closeSubpath()
    shape = outer.subtracted(inner).subtracted(notch)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawPath(shape)
    painter.restore()


def icon(name: str, color: str | QColor, size: int = 20, stroke: float = 1.5) -> QIcon:
    result = QIcon()
    for dpr in (1.0, 1.5, 2.0):
        pm = QPixmap(int(math.ceil(size * dpr)), int(math.ceil(size * dpr)))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pm)
        paint(painter, name, QRectF(0, 0, size, size), QColor(color), stroke)
        painter.end()
        result.addPixmap(pm)
    return result
