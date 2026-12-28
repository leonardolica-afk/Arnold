"""Tells the governor whether somebody is looking at Arnold or working with another program.

Windows says when Arnold's windows lose and get the focus. Only while another program is in front, and only while a
model runs, one cheap question every few seconds asks whether that program fills the screen (a game, a film): then the
models take the lowest level until Arnold is back.
"""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtGui import QGuiApplication

from ..core import limits

LOOK_MS = 4000


class Presence(QObject):
    def __init__(self, governor, covered: Callable[[], bool] = limits.full_screen_program,
                 parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.governor, self._covered = governor, covered
        self._timer = QTimer(self)
        self._timer.setInterval(LOOK_MS)
        self._timer.timeout.connect(self.look)
        app = QGuiApplication.instance()
        if app is not None:
            app.applicationStateChanged.connect(self.follow)

    def follow(self, state) -> None:
        if state == Qt.ApplicationState.ApplicationActive:
            self._timer.stop()
            self.governor.set_away(False)
        else:
            self._timer.start()
            self.look()

    def look(self) -> None:
        self.governor.set_away(True, bool(self.governor.busy and self._covered()))
