"""The hardware panel's section about Arnold's own replies: the last score, the scores before it, what holds him back,
and the tests. The figures come from ``core/selfwatch.py``; nothing is measured here."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QToolTip, QVBoxLayout, QWidget

from ..core.governor import LEVELS
from ..core.performance import Sample
from . import theme
from .meters import Said
from .widgets import as_text, button, clear_layout, flow, label

HERE = ("room", "slower", "thinking", "overrun", "hot", "memory")       # the other two are said beside the memory bars
GOOD, FAIR, POOR = "#5FD39A", theme.WARN, theme.ERROR_TEXT


def tint(score: int) -> str:
    return GOOD if score >= 60 else FAIR if score >= 35 else POOR


def number(x: Optional[float]) -> str:
    return "" if x is None else f"{x:.0f}" if x >= 10 else f"{x:.1f}"


class Scores(QWidget):
    """The last scores as small bars, the newest at the right; a test has a line under it."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[Sample] = []
        self.setFixedHeight(44)
        self.setMinimumWidth(80)
        self.setMouseTracking(True)

    def feed(self, rows: list[Sample]) -> None:
        self.rows = rows
        self.setAccessibleName("Scores of the last replies: " + (", ".join(str(s.score) for s in rows[-12:]) or "none"))
        self.update()

    def _shown(self) -> list[Sample]:
        return self.rows[-max(1, self.width() // 9):]

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        rows = self._shown()
        for i, s in enumerate(rows):
            x, h = self.width() - (len(rows) - i) * 9, 3 + 33 * (s.score or 0) / 100
            c = QColor(tint(s.score or 0))
            c.setAlphaF(1.0 if i == len(rows) - 1 else 0.55)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(x, 37 - h, 6, h), 2, 2)
            if s.source == "test":
                p.setBrush(QColor(theme.FOCUS))
                p.drawRect(QRectF(x, 41, 6, 2))

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        from datetime import datetime

        rows = self._shown()
        i = len(rows) - 1 - int((self.width() - 1 - e.position().x()) // 9)
        if 0 <= i < len(rows):
            s = rows[i]
            said = [datetime.fromtimestamp(s.at).strftime("%d %b, %H:%M") + (" (test)" if s.source == "test" else ""), s.name, f"{s.score} of 100", f"{number(s.tok_s)} tokens a second" if s.tok_s else "",
                    f"first word after {number(s.first_word_s)} s" if s.first_word_s is not None else "", f"{s.layers_on} of {s.layers} layers on the card" if s.layers else ""]
            QToolTip.showText(e.globalPosition().toPoint(), as_text("\n".join(x for x in said if x)), self)


class Replies(QWidget):
    asked = Signal(str)                     # "reload" | "test" | "levels" | "stop" | "history"

    def __init__(self, services) -> None:
        super().__init__()
        self.s = services
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(16)
        self.mark = label("", None, wrap=False, rich=True)
        top.addWidget(self.mark, 0, Qt.AlignmentFlag.AlignBottom)
        self.bars = Scores()
        top.addWidget(self.bars, 1)
        box.addLayout(top)
        self.line = label("", "muted")
        box.addWidget(self.line)
        self.words = QVBoxLayout()
        self.words.setSpacing(8)
        box.addLayout(self.words)
        self.state = label("", "faint")
        self.state.hide()
        box.addWidget(self.state)
        self.btn_test = button("Test now", "quiet", lambda: self.asked.emit("stop" if self.s.selftest.running else "test"), "Three small requests, always the same: about a minute")
        self.btn_levels = button("Compare dial levels", "quiet", lambda: self.asked.emit("levels"), "Loads the model at four positions of the dial and tests each. Takes some minutes; the dial goes back afterwards")
        self.btn_history = button("Show history", "quiet", lambda: self.asked.emit("history"), "The speed and score of the last replies on the stage")
        row = QWidget()
        row.setLayout(flow(self.btn_test, self.btn_levels, self.btn_history))
        box.addWidget(row)
        for signal in (services.selfwatch.changed, services.runtime.stopped):
            signal.connect(self.refresh)
        services.selftest.progress.connect(self._going)
        services.selftest.finished.connect(self._over)
        self.refresh()

    def say(self, text: str) -> None:
        self.state.setText(text)
        self.state.setVisible(bool(text))

    def refresh(self) -> None:
        rows = [s for s in self.s.selfwatch.log.samples[-200:] if s.score is not None]
        self.bars.feed(rows)
        self.bars.setVisible(bool(rows))
        self.mark.setVisible(bool(rows))
        self.btn_history.setEnabled(sum(1 for s in rows if s.tok_s) >= 2)
        if rows:
            s = rows[-1]
            self.mark.setText(f"<span style='font-size:30px; color:{tint(s.score)}'>{s.score}</span><span style='font-size:12px; color:{theme.MUTED}'> of 100</span>")
            said = [f"{number(s.tok_s)} tokens a second" + (f" of about {number(s.target)} possible" if s.target else "") if s.tok_s else "", f"first word after {number(s.first_word_s)} s" if s.first_word_s is not None else "",
                    f"{number(s.ahead_s)} s of reading done ahead" if (s.ahead_s or 0) >= 0.5 else ""]
            self.line.setText(("Last test: " if s.source == "test" else "Last reply: ") + ", ".join(x for x in said if x) + ".")
        else:
            self.line.setText("Every reply of a local model is measured from now on.")
        clear_layout(self.words)
        for issue in self.s.selfwatch.issues:
            if issue.id not in HERE:
                continue
            holder = QWidget()
            line = QHBoxLayout(holder)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(10)
            line.addWidget(Said(issue.level), 0, Qt.AlignmentFlag.AlignTop)
            text = QVBoxLayout()
            text.setSpacing(2)
            text.addWidget(label(issue.said(), "muted"))
            if issue.action:
                take = button(issue.action_text, "link", lambda what=issue.action: self.asked.emit(what))
                take.setStyleSheet("padding: 2px 0;")
                text.addWidget(take, 0, Qt.AlignmentFlag.AlignLeft)
            line.addLayout(text, 1)
            self.words.addWidget(holder)

    # -- the tests ----------------------------------------------------------------------------------------------------
    def _going(self, what: str) -> None:
        self.say(what[:1].upper() + what[1:] + "…")
        self.btn_test.setText("Stop the test")
        self.btn_levels.setEnabled(False)

    def _over(self, result: dict) -> None:
        self.btn_test.setText("Test now")
        self.btn_levels.setEnabled(True)
        rows = result["rows"]
        if len(rows) > 1:
            names = {x.id: x.name for x in LEVELS}
            best = max(rows, key=lambda s: s.tok_s or 0)
            self.say("; ".join(f"{names.get(s.level, s.level)} {number(s.tok_s)}" for s in rows) + f" tokens a second. Fastest: {names.get(best.level, best.level)}." + (f" {result['error']}" if result["error"] else ""))
        elif rows:
            s = rows[0]
            self.say(f"Writes {number(s.tok_s)} and reads {number(s.prompt_tok_s) or '?'} tokens a second; begins after {number(s.first_token_s) or '?'} s.")
        else:
            self.say(result["error"])
        self.refresh()
