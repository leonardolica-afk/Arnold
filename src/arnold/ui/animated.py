"""Glue between widgets and the motion system.

``driver()`` is the application's single FrameDriver. ``Anim`` gives a widget a set of
named, interruptible tracks; it registers with the driver only while something moves and
calls ``widget.update()`` on each delivered frame, then unregisters (nothing ticks at rest).
"""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtWidgets import QApplication

from . import motion
from .motion import FrameDriver, GestureTrack, SpringTrack

_driver: Optional[FrameDriver] = None
_reduced = {"value": False}


def driver() -> FrameDriver:
    global _driver
    if _driver is None:
        _driver = FrameDriver(QApplication.instance())
        screen = QApplication.primaryScreen() if QApplication.instance() else None
        if screen is not None:
            _driver.set_refresh_rate(screen.refreshRate())
    return _driver


def reduced_motion() -> bool:
    return _reduced["value"]


def set_reduced_motion(value: bool) -> None:
    _reduced["value"] = bool(value)


def system_prefers_reduced_motion() -> bool:
    """Windows 'Animation effects' off (SPI_GETCLIENTAREAANIMATION) means reduce motion."""
    import sys

    if sys.platform != "win32":
        return False
    try:
        import ctypes

        value = ctypes.c_int(1)
        if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(value), 0):
            return not bool(value.value)
    except Exception:  # noqa: BLE001
        pass
    return False


def ms(value: float) -> float:
    """A duration in seconds, shortened under reduced motion."""
    return min(value, 90.0) / 1000.0 if reduced_motion() else value / 1000.0


class Anim:
    def __init__(self, widget, on_frame: Optional[Callable[[float], None]] = None) -> None:
        self.widget = widget
        self.on_frame = on_frame
        self.tracks: dict[str, GestureTrack] = {}
        self.springs: dict[str, SpringTrack] = {}
        self._token: Optional[int] = None

    def track(self, name: str, value: float = 0.0) -> GestureTrack:
        if name not in self.tracks:
            self.tracks[name] = GestureTrack(value)
        return self.tracks[name]

    def spring(self, name: str, value: float = 0.0, settle_s: float = 0.32, eps: float = 0.25,
               veps: float = 2.0) -> SpringTrack:
        if name not in self.springs:
            self.springs[name] = SpringTrack(value, settle_s, eps, veps)
        return self.springs[name]

    def value(self, name: str, default: float = 0.0) -> float:
        now = motion.clock()
        if name in self.tracks:
            return self.tracks[name].value(now)
        if name in self.springs:
            return self.springs[name].x
        return default

    def go(self, name: str, target: float, duration_ms: float, curve=motion.LIGHT) -> None:
        now = motion.clock()
        self.track(name).go(now, target, ms(duration_ms), curve)
        self.kick()

    def kick(self) -> None:
        if self._token is None:
            self._token = driver().register(self._tick)
        driver().wake()

    def _tick(self, now: float) -> bool:
        busy = any(t.active(now) for t in self.tracks.values())
        for s in self.springs.values():
            s.advance(now)
            busy = busy or not s.at_rest
        try:
            if self.on_frame is not None:
                self.on_frame(now)
            self.widget.update()
        except RuntimeError:       # the widget was deleted: stop ticking for it
            busy = False
        if not busy:
            for t in self.tracks.values():
                t.settle(now)
            driver().unregister(self._token)
            self._token = None
        return busy

    def stop(self) -> None:
        if self._token is not None:
            driver().unregister(self._token)
            self._token = None
