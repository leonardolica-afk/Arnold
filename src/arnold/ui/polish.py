"""Application-wide finish: fading pill scrollbars, no value changes on the mouse wheel, and the
small vector glyphs (chevrons, checkmark) the stylesheet points to.

* ``ArnoldStyle`` (a QProxyStyle over Fusion) paints every scrollbar as a rounded pill without
  arrow buttons. Its opacity comes from the bar's ``arnoldFade`` property (0.5 idle, 1.0 while
  hovered, pressed or scrolling), eased by ``Finish``.
* ``Finish`` (an application event filter) runs those fades and keeps the wheel from changing
  settings: a wheel over a combo box, spin box or slider scrolls the page instead.
* ``glyph_dir()`` writes the SVG glyphs once per process and returns their folder.
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QEvent, QObject, QRect, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QAbstractScrollArea, QAbstractSlider, QAbstractSpinBox, QApplication, QComboBox,
                               QProxyStyle, QScrollBar, QStyle, QStyleOptionSlider, QWidget)

IDLE_OPACITY = 0.5
FADE_MS = 180
LINGER_MS = 900                   # after scrolling stops, the bar stays bright this long
HANDLE = "#6E7B88"
HANDLE_ACTIVE = "#8E9BA8"

CHEVRON_DOWN = ('<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
                '<path d="M3 4.6 L6 7.6 L9 4.6" fill="none" stroke="{c}" stroke-width="1.5" '
                'stroke-linecap="round" stroke-linejoin="round"/></svg>')
CHEVRON_UP = ('<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
              '<path d="M3 7.4 L6 4.4 L9 7.4" fill="none" stroke="{c}" stroke-width="1.5" '
              'stroke-linecap="round" stroke-linejoin="round"/></svg>')
CHECK = ('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">'
         '<path d="M4 8.3 L6.8 11 L12 5.4" fill="none" stroke="{c}" stroke-width="1.9" '
         'stroke-linecap="round" stroke-linejoin="round"/></svg>')

_glyphs: Optional[Path] = None


def glyph_dir(text: str = "#AFB9C3", faint: str = "#646E78", ink: str = "#06080B") -> Path:
    """The folder of the stylesheet's SVG glyphs (forward slashes are used in the stylesheet)."""
    global _glyphs
    if _glyphs is not None and (_glyphs / "check.svg").is_file():
        return _glyphs
    folder = Path(tempfile.gettempdir()) / "arnold-ui-glyphs-v1"
    folder.mkdir(parents=True, exist_ok=True)
    files = {"down.svg": CHEVRON_DOWN.format(c=text), "up.svg": CHEVRON_UP.format(c=text),
             "down-off.svg": CHEVRON_DOWN.format(c=faint), "up-off.svg": CHEVRON_UP.format(c=faint),
             "check.svg": CHECK.format(c=ink)}
    for name, svg in files.items():
        path = folder / name
        if not path.is_file() or path.read_text(encoding="utf-8") != svg:
            path.write_text(svg, encoding="utf-8")
    _glyphs = folder
    return folder


def glyph_url(name: str) -> str:
    return (glyph_dir() / name).as_posix()


# -- scrollbars -----------------------------------------------------------------------------------
def fade_of(widget: Optional[QWidget]) -> float:
    value = widget.property("arnoldFade") if widget is not None else None
    return float(value) if isinstance(value, (int, float)) else IDLE_OPACITY


class ArnoldStyle(QProxyStyle):
    def __init__(self) -> None:
        super().__init__("Fusion")

    def pixelMetric(self, metric, option=None, widget=None):  # noqa: N802 - Qt API
        if metric == QStyle.PixelMetric.PM_ScrollBarExtent:
            return 10
        if metric == QStyle.PixelMetric.PM_ScrollBarSliderMin:
            return 32
        return super().pixelMetric(metric, option, widget)

    def subControlRect(self, cc, option, sc, widget=None):  # noqa: N802 - Qt API
        if cc != QStyle.ComplexControl.CC_ScrollBar or not isinstance(option, QStyleOptionSlider):
            return super().subControlRect(cc, option, sc, widget)
        r = option.rect
        horizontal = option.orientation == Qt.Orientation.Horizontal
        SC = QStyle.SubControl
        if sc in (SC.SC_ScrollBarAddLine, SC.SC_ScrollBarSubLine):
            return QRect()
        if sc == SC.SC_ScrollBarGroove:
            return QRect(r)
        length = r.width() if horizontal else r.height()
        span = option.maximum - option.minimum
        handle = length if span <= 0 else max(32, int(length * option.pageStep / max(1, span + option.pageStep)))
        handle = min(handle, length)
        pos = 0 if span <= 0 else QStyle.sliderPositionFromValue(option.minimum, option.maximum,
                                                                  option.sliderPosition, length - handle,
                                                                  option.upsideDown)
        if sc == SC.SC_ScrollBarSlider:
            start, size = pos, handle
        elif sc == SC.SC_ScrollBarSubPage:
            start, size = 0, pos
        elif sc == SC.SC_ScrollBarAddPage:
            start, size = pos + handle, length - pos - handle
        else:
            return super().subControlRect(cc, option, sc, widget)
        if horizontal:
            return QRect(r.x() + start, r.y(), size, r.height())
        return QRect(r.x(), r.y() + start, r.width(), size)

    def drawComplexControl(self, cc, option, painter, widget=None):  # noqa: N802 - Qt API
        if cc != QStyle.ComplexControl.CC_ScrollBar or not isinstance(option, QStyleOptionSlider):
            return super().drawComplexControl(cc, option, painter, widget)
        if option.maximum <= option.minimum:
            return                                  # nothing to scroll: no bar
        handle = self.subControlRect(cc, option, QStyle.SubControl.SC_ScrollBarSlider, widget)
        horizontal = option.orientation == Qt.Orientation.Horizontal
        inset = QRectF(handle).adjusted(2.5, 1.5, -2.5, -1.5) if not horizontal else \
            QRectF(handle).adjusted(1.5, 2.5, -1.5, -2.5)
        fade = fade_of(widget)
        color = QColor(HANDLE_ACTIVE if fade > 0.75 else HANDLE)
        color.setAlphaF(max(0.0, min(1.0, fade)))
        radius = min(inset.width(), inset.height()) / 2.0
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(inset, radius, radius)
        painter.restore()


# -- the filter -------------------------------------------------------------------------------------
class Finish(QObject):
    """Scrollbar fades and the wheel guard (one instance per application)."""

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._anims: dict[int, QVariantAnimation] = {}
        self._linger: dict[int, QTimer] = {}

    # fades
    def _hook(self, bar: QScrollBar) -> None:
        if bar.property("arnoldFadeHooked"):
            return
        bar.setProperty("arnoldFadeHooked", True)
        bar.setProperty("arnoldFade", IDLE_OPACITY)
        bar.valueChanged.connect(lambda _v, b=bar: self._scrolled(b))
        bar.destroyed.connect(lambda _o=None, key=id(bar): self._forget(key))

    def _forget(self, key: int) -> None:
        anim = self._anims.pop(key, None)
        if anim is not None:
            anim.stop()
        timer = self._linger.pop(key, None)
        if timer is not None:
            timer.stop()

    def fade(self, bar: QScrollBar, target: float) -> None:
        key = id(bar)
        anim = self._anims.get(key)
        if anim is None:
            anim = QVariantAnimation(self)
            anim.setDuration(FADE_MS)
            anim.valueChanged.connect(lambda v, b=bar: (b.setProperty("arnoldFade", float(v)), b.update()))
            self._anims[key] = anim
        anim.stop()
        anim.setStartValue(fade_of(bar))
        anim.setEndValue(float(target))
        anim.start()

    def _settle(self, bar: QScrollBar) -> None:
        if not (bar.underMouse() or bar.isSliderDown()):
            self.fade(bar, IDLE_OPACITY)

    def _scrolled(self, bar: QScrollBar) -> None:
        if fade_of(bar) < 0.99:
            self.fade(bar, 1.0)
        timer = self._linger.get(id(bar))
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(lambda b=bar: self._settle(b))
            self._linger[id(bar)] = timer
        timer.start(LINGER_MS)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt API
        kind = event.type()
        if kind not in _WATCHED:
            # Every event of every object passes here. Never look at the object for the rest: while a
            # window is deleted its half-destroyed children send ChildRemoved and the like, and asking one
            # what it is (isinstance) aborted the process.
            return False
        if isinstance(obj, QScrollBar):
            if kind in (QEvent.Type.Polish, QEvent.Type.Show):
                self._hook(obj)
            elif kind == QEvent.Type.Enter:
                self._hook(obj)
                self.fade(obj, 1.0)
            elif kind == QEvent.Type.Leave and not obj.isSliderDown():
                self.fade(obj, IDLE_OPACITY)
            elif kind == QEvent.Type.MouseButtonRelease:
                QTimer.singleShot(0, lambda b=obj: self._settle(b))
            return False
        if kind == QEvent.Type.Wheel and _wheel_guarded(obj):
            scroller = _scroll_area_of(obj)
            if scroller is not None:
                bar = scroller.verticalScrollBar()
                QApplication.sendEvent(bar if bar.isVisible() else scroller.viewport(), event.clone())
            return True                             # the value never changes on the wheel
        return False


_WATCHED = frozenset({QEvent.Type.Polish, QEvent.Type.Show, QEvent.Type.Enter, QEvent.Type.Leave,
                      QEvent.Type.MouseButtonRelease, QEvent.Type.Wheel})


def _wheel_guarded(obj) -> bool:
    if not isinstance(obj, QWidget):
        return False
    for w in (obj, obj.parentWidget()):
        if isinstance(w, (QAbstractSpinBox, QComboBox)):
            return True
        if isinstance(w, QAbstractSlider) and not isinstance(w, QScrollBar):
            return True
    return False


def _scroll_area_of(widget: QWidget) -> Optional[QAbstractScrollArea]:
    w = widget.parentWidget()
    while w is not None:
        if isinstance(w, QAbstractScrollArea) and not isinstance(w, QComboBox):
            return w
        w = w.parentWidget()
    return None


_finish: Optional[Finish] = None


def install(app: QApplication) -> Finish:
    """Idempotent: one style and one filter per application."""
    global _finish
    if not isinstance(app.style(), ArnoldStyle):
        app.setStyle(ArnoldStyle())
    if _finish is None:
        _finish = Finish(app)
        app.installEventFilter(_finish)
    return _finish
