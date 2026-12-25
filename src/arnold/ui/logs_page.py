"""Logs page: the tail of Arnold's own log file (already redacted when written)."""
from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QPlainTextEdit, QVBoxLayout, QWidget

from ..core.paths import logs_dir
from .widgets import button, label, page_header, row

TAIL_BYTES = 200_000


def read_tail(path, limit: int = TAIL_BYTES) -> str:
    try:
        with open(path, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - limit))
            data = fh.read()
    except FileNotFoundError:
        return "No log yet: Arnold writes one here as it runs."
    except OSError as exc:
        return f"The log could not be read: {exc.strerror or exc}"
    text = data.decode("utf-8", errors="replace")
    if size > limit:
        text = text.split("\n", 1)[-1]          # drop the partial first line
    return text


class LogsPage(QWidget):
    def __init__(self, services) -> None:
        super().__init__()
        self.setObjectName("page")
        self.s = services
        outer = QVBoxLayout(self)
        outer.setContentsMargins(32, 24, 32, 20)
        outer.setSpacing(10)
        self.path = logs_dir() / "arnold.log"
        outer.addWidget(page_header("Logs", "Arnold's own log (secrets are redacted before anything is written)."))
        self.where = label(str(self.path), "faint", selectable=True, wrap=False)   # wrapped, it broke at each backslash
        self.btn_refresh = button("Refresh", None, self.refresh)
        self.follow = True
        outer.addLayout(row(self.where, None, self.btn_refresh))
        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        self.view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        mono = QFont("Cascadia Mono")
        mono.setFamilies(["Cascadia Mono", "Consolas", "Courier New"])        # as the chat's code blocks
        mono.setStyleHint(QFont.StyleHint.Monospace)
        mono.setPixelSize(12)
        self.view.setFont(mono)
        outer.addWidget(self.view, 1)
        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self.refresh)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.refresh()
        self._timer.start()

    def hideEvent(self, event) -> None:  # noqa: N802
        self._timer.stop()
        super().hideEvent(event)

    def refresh(self) -> None:
        bar = self.view.verticalScrollBar()
        at_end = bar.value() >= bar.maximum() - 4
        text = read_tail(self.path)
        if text != self.view.toPlainText():
            self.view.setPlainText(text)
            if at_end:
                bar.setValue(bar.maximum())
