"""Kept pictures, copied to the screen pixel for pixel.

On a screen at 125, 150 or 200 % Qt sends an image that carries its ``devicePixelRatio`` through its scaling code, even
when not a single pixel changes its size. Measured for 2700 x 1491 pixels at 150 %: 2.0 ms for a copy, and 0.2 to 0.6 ms
here. A picture that is painted again in every frame (the ground of the map, the light around the eye, the glass of a
panel) is therefore kept without a ratio, and ``blit`` is told the ratio it was made for."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QImage, QPainter, QPixmap


def plain(image):
    """``image`` without its ratio, ready for ``blit``."""
    image.setDevicePixelRatio(1.0)
    return image


def blit(p: QPainter, at: QPointF, image: "QImage | QPixmap", ratio: float) -> None:
    """``image`` with its corner at ``at``, on whole pixels. Under a painter that zooms or turns, or on a target of another
    ratio than the one it was made for, it is scaled as usual."""
    t = p.deviceTransform()
    same = abs(t.m11() - ratio) < 1e-6 and abs(t.m22() - ratio) < 1e-6 and not t.m12() and not t.m21()
    draw = p.drawPixmap if isinstance(image, QPixmap) else p.drawImage
    if not same:
        draw(QRectF(at.x(), at.y(), image.width() / ratio, image.height() / ratio), image, QRectF(image.rect()))
        return
    x, y = t.dx() + at.x() * ratio, t.dy() + at.y() * ratio
    p.save()
    p.translate(at.x() + (round(x) - x) / ratio, at.y() + (round(y) - y) / ratio)
    p.scale(1.0 / ratio, 1.0 / ratio)
    draw(QPointF(0.0, 0.0), image)
    p.restore()
