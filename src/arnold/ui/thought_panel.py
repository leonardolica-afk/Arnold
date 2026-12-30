"""How Arnold got to a reply: its chain of thought in words and code, and the same thing as a living map.

``ThoughtPanel`` follows ``core.mind.MindWatcher``. Above, the steps of a turn in the order they happened: what was remembered,
the small model's first take, the search and its pages, the thoughts as they are written (code as code), the drawing. Below,
``MindView``: the map of the same turn, which can be hidden, made taller, or given the whole room beside the text.

``SideHost`` is the left half of Home: this panel beside the stage, or over it where there is no room for both. Nothing is
computed while the panel is closed; the trace is there when it opens.
"""
from __future__ import annotations

from html import escape
from typing import Optional

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..core.mind import Mind, Trace, host
from . import icons, motion, theme
from .animated import Anim, driver, reduced_motion
from .at_work import clock
from .blocks import BlockView
from .chrome import IconButton
from .mind_view import AMBER, BLUE, CYAN, GREEN, LOOK, ROSE, SILVER, VIOLET, MindView
from .motion import SpringTrack
from .tuning import T
from .widgets import ScrollColumn, label

LOOK_MS = 80                    # how often new text is shown while a thought is written
MIN_W, STAGE_LEFT = 320, 300    # the panel's least width, and what the stage must keep beside it
MAP_MIN, TEXT_MIN = 150, 150
WIDE_AT = 860                   # from this width on, text and map stand side by side


def _open(url: str) -> None:
    if url.startswith(("https://", "http://")):
        QDesktopServices.openUrl(QUrl(url))


class _Passage(QWidget):
    """One step: a dot on the line that joins the steps, a title, and what belongs to it."""

    GUTTER = 34

    def __init__(self, event: int, icon: str, color: str, title: str, when: float) -> None:
        super().__init__()
        self.event_index, self.icon, self.color = event, icon, color
        self.first = self.last = False
        self.anim = Anim(self)
        self.anim.track("lit", 0.0)
        box = QVBoxLayout(self)
        box.setContentsMargins(self.GUTTER, 0, 0, 18)
        box.setSpacing(5)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(8)
        self.title = QLabel(title)
        self.title.setWordWrap(True)
        self.title.setStyleSheet(f"color: {theme.TEXT}; font-size: 14px; font-weight: 500;")
        self.when = QLabel(clock(when))
        self.when.setStyleSheet(f"color: {theme.FAINT}; font-size: 12px;")
        head.addWidget(self.title, 1)
        head.addWidget(self.when, 0, Qt.AlignmentFlag.AlignTop)
        box.addLayout(head)
        self.box = box
        self.text: Optional[QLabel] = None
        self.blocks: Optional[BlockView] = None

    def say(self, text: str, rich: bool = False) -> None:
        if self.text is None:
            self.text = label("", wrap=True, selectable=True, rich=rich)
            self.text.setStyleSheet(f"color: {theme.TEXT_2}; font-size: 13px; background: transparent;")
            if rich:
                self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.LinksAccessibleByMouse
                                                  | Qt.TextInteractionFlag.LinksAccessibleByKeyboard)
                self.text.linkActivated.connect(_open)
            self.box.addWidget(self.text)
        if self.text.text() != text:
            self.text.setText(text)

    def write(self, text: str, writing: bool = False) -> None:
        if self.blocks is None:
            self.blocks = BlockView(theme.TEXT_2, 13, 12)
            self.box.addWidget(self.blocks)
        self.blocks.set_text(text, writing)

    def flash(self) -> None:
        self.anim.go("lit", 1.0, 1)
        QTimer.singleShot(650, self, lambda: self.anim.go("lit", 0.0, 700))

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        lit = self.anim.value("lit")
        if lit > 0.01:
            c = QColor(theme.FOCUS)
            c.setAlphaF(0.09 * lit)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(self.GUTTER - 8, -4, 0, -10), 8, 8)
        x, y, r = 11.0, 10.0, 10.0
        p.setPen(QPen(QColor(theme.HAIRLINE), 1.2))
        if not self.first:
            p.drawLine(QPointF(x, 0), QPointF(x, y - r - 2))
        if not self.last:
            p.drawLine(QPointF(x, y + r + 3), QPointF(x, self.height()))
        c = QColor(self.color)
        fill = QColor(c)
        fill.setAlphaF(0.12 + 0.2 * lit)
        edge = QColor(c)
        edge.setAlphaF(0.55)
        p.setPen(QPen(edge, 1))
        p.setBrush(fill)
        p.drawEllipse(QPointF(x, y), r, r)
        icons.paint(p, self.icon, QRectF(x - 6, y - 6, 12, 12), c, 1.2)


class _Switch(QAbstractButton):
    """2D | 3D: two words in one pill, the light slides to the one that is on."""

    def __init__(self, left: str, right: str, tip: str) -> None:
        super().__init__()
        self.words = (left, right)
        self.setCheckable(True)
        self.setFixedSize(76, 28)
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.anim = Anim(self)
        self.anim.track("at", 0.0)
        self.toggled.connect(lambda on: self.anim.go("at", 1.0 if on else 0.0, 220, motion.RELEASE))

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor(theme.FOCUS if self.hasFocus() else theme.HAIRLINE), 1))
        p.setBrush(QColor(12, 17, 23, 215))
        p.drawRoundedRect(r, theme.R_CONTROL, theme.R_CONTROL)
        half = r.width() / 2
        p.setPen(QPen(QColor(theme.SELECTED_EDGE), 1))
        p.setBrush(QColor(theme.SELECTED))
        p.drawRoundedRect(QRectF(r.x() + 2 + self.anim.value("at") * (half - 1), r.y() + 2, half - 3, r.height() - 4), theme.R_MARK, theme.R_MARK)
        p.setFont(theme.ui_font(12, theme.QFont.Weight.DemiBold))
        for i, word in enumerate(self.words):
            p.setPen(QColor(theme.TEXT if (i == 1) == self.isChecked() else theme.MUTED))
            p.drawText(QRectF(r.x() + i * half, r.y(), half, r.height()), Qt.AlignmentFlag.AlignCenter, word)


class _Grip(QWidget):
    """A line that can be dragged: up and down between text and map, sideways at the panel's edge."""

    dragged = Signal(float)         # the pointer's place in the parent
    released = Signal()

    def __init__(self, parent: QWidget, sideways: bool, name: str) -> None:
        super().__init__(parent)
        self.sideways = sideways
        self.setCursor(Qt.CursorShape.SplitHCursor if sideways else Qt.CursorShape.SplitVCursor)
        self.setAccessibleName(name)
        self.setToolTip("Drag to resize")
        self.anim = Anim(self)
        self.anim.track("hover")
        self._held = False

    def _at(self, e) -> float:
        p = self.mapToParent(e.position().toPoint())
        return float(p.x() if self.sideways else p.y())

    def enterEvent(self, e) -> None:  # noqa: N802
        self.anim.go("hover", 1.0, T.motion.hover_ms, motion.RELEASE)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: N802
        if not self._held:
            self.anim.go("hover", 0.0, T.motion.hover_ms, motion.RELEASE)
        super().leaveEvent(e)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        self._held = e.button() == Qt.MouseButton.LeftButton
        e.accept()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self._held:
            self.dragged.emit(self._at(e))

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if self._held:
            self._held = False
            self.released.emit()
            if not self.underMouse():
                self.anim.go("hover", 0.0, T.motion.hover_ms, motion.RELEASE)
        e.accept()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        hover = self.anim.value("hover")
        line, lit = QColor(theme.HAIRLINE), QColor(theme.FOCUS)
        k = 0.7 * hover
        c = QColor.fromRgbF(*(a + (b - a) * k for a, b in zip((line.redF(), line.greenF(), line.blueF()), (lit.redF(), lit.greenF(), lit.blueF()))))
        if self.sideways:
            p.fillRect(QRectF(self.width() / 2 - 0.5, 0, 1, self.height()), c)
        else:
            p.fillRect(QRectF(0, self.height() / 2 - 0.5, self.width(), 1), c)
            c.setAlphaF(0.4 + 0.6 * hover)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(self.width() / 2 - 16, self.height() / 2 - 1.5, 32, 3), 1.5, 1.5)


class ThoughtPanel(QWidget):
    closed = Signal()
    wide_changed = Signal(bool)
    show_visual = Signal(str, str)              # message id, visual id
    show_reply = Signal(str)                    # message id: the chat goes there

    def __init__(self, watcher, config=None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAccessibleName("Chain of thought")
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)        # what it covers is not drawn behind it
        self.watcher, self.config = watcher, config
        self.trace: Optional[Trace] = None
        self.mind: Optional[Mind] = None
        self.follow_new = True                  # a new turn takes the panel over
        self.wide = False
        self._read = 0                          # events of the trace that have a passage
        self._passages: dict[int, _Passage] = {}
        self._runs: dict[int, set[int]] = {}    # the first event of a text -> the events that go on with it
        self._following = True                  # the text stays at its end while it grows
        self._get = (lambda key, default: config.get(key, default)) if config is not None else (lambda _key, default: default)

        self.title = QLabel("Chain of thought")
        self.title.setStyleSheet(f"color: {theme.TEXT}; font-size: 15px; font-weight: 600;")
        self.state = QLabel("")
        self.state.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px;")
        names = QVBoxLayout()
        names.setSpacing(1)
        names.addWidget(self.title)
        names.addWidget(self.state)
        self.older = IconButton("back", "The thought before this one", size=QSize(30, 30))
        self.newer = IconButton("arrow", "The next thought", size=QSize(30, 30))
        self.btn_map = IconButton("mind", "Show or hide the map", size=QSize(32, 32))
        self.btn_map.setCheckable(True)
        self.btn_wide = IconButton("wide", "Text and map side by side", size=QSize(32, 32))
        self.btn_wide.setCheckable(True)
        self.btn_close = IconButton("close", "Close (Ctrl+T)", size=QSize(32, 32))
        self.head = QWidget(self)
        top = QHBoxLayout(self.head)
        top.setContentsMargins(20, 12, 10, 8)
        top.setSpacing(2)
        top.addLayout(names, 1)
        for b in (self.older, self.newer, self.btn_map, self.btn_wide, self.btn_close):
            top.addWidget(b)
        self.older.clicked.connect(lambda: self._step(-1))
        self.newer.clicked.connect(lambda: self._step(1))
        self.btn_close.clicked.connect(self.closed)
        self.btn_map.setChecked(bool(self._get("ui.thoughts_map", True)))
        self.btn_map.toggled.connect(self._on_map)
        self.btn_wide.toggled.connect(self.set_wide)

        self.scroll = ScrollColumn(self, spacing=0)
        self.scroll.box.setContentsMargins(20, 6, 16, 12)
        self.scroll.verticalScrollBar().valueChanged.connect(self._on_scrolled)
        self.scroll.verticalScrollBar().rangeChanged.connect(lambda *_: self._to_end())
        self.empty = label("Ask something: the steps to the reply appear here as they happen. The model's thoughts, the memories and pages "
                           "it used, the first take of the small model, and code as code.", wrap=True)
        self.empty.setStyleSheet(f"color: {theme.MUTED}; font-size: 13px;")
        self.scroll.add(self.empty)

        self.map = QWidget(self)
        self.view = MindView(self.map, deep=bool(self._get("ui.thoughts_3d", False)))
        self.switch = _Switch("2D", "3D", "Flat, or with depth")
        self.switch.setParent(self.map)
        self.switch.setChecked(self.view.deep)
        self.switch.anim.go("at", 1.0 if self.view.deep else 0.0, 0)
        self.switch.toggled.connect(self._on_deep)
        self.btn_fit = IconButton("fit", "Show everything (double click)", size=QSize(28, 28), parent=self.map)
        self.btn_fit.clicked.connect(self.view.fit)
        self.legend = QLabel("", self.map)
        self.legend.setStyleSheet(f"color: {theme.FAINT}; font-size: 11px; background: transparent;")
        self.legend.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.view.behind, self.view.pad = theme.CHAT, (16, 10 + self.switch.height() + 6, 16, 30)     # no bubble under the switch
        self.view.picked.connect(self.go_to)
        self.view.opened.connect(_open)
        self.map.installEventFilter(self)
        self.share = min(0.8, max(0.2, float(self._get("ui.thoughts_map_share", 0.46))))
        self.grip = _Grip(self, False, "Height of the map")
        self.grip.dragged.connect(self._drag_map)
        self.grip.released.connect(lambda: self._store("ui.thoughts_map_share", round(self.share, 3)))
        self.map.setVisible(self.btn_map.isChecked())
        self.grip.setVisible(self.btn_map.isChecked())

        self._timer = QTimer(self)                  # new text is shown a few times a second, not with every word
        self._timer.setSingleShot(True)
        self._timer.setInterval(LOOK_MS)
        self._timer.timeout.connect(self.refresh)
        self._second = QTimer(self)                 # the clock in the head
        self._second.setInterval(1000)
        self._second.timeout.connect(self._say_state)
        watcher.began.connect(self._on_began)
        watcher.grew.connect(self._on_grew)
        self._say_state()

    # -- which thought ----------------------------------------------------------------------------------------------------
    def _traces(self) -> list[Trace]:
        kept = list(self.watcher.traces.values())
        now = self.watcher.now
        return kept if now is None or now in kept else [*kept, now]

    def show_trace(self, trace: Optional[Trace]) -> None:
        self.trace = trace
        self.follow_new = trace is None or trace is self.watcher.now
        self.scroll.clear()
        self._passages.clear()
        self._runs.clear()
        self._read, self._following = 0, True
        self.mind = Mind(trace) if trace is not None else None
        if self.isVisible():
            self._show_now()

    def _show_now(self) -> None:
        if self.trace is None and self._traces():
            self.trace = self._traces()[-1]
            self.mind = Mind(self.trace)
        if self.trace is None:
            if self.scroll.box.count() == 1:
                self.scroll.add(self.empty)
                self.empty.show()
            self.view.show_mind(None)
        else:
            self.view.show_mind(self.mind, live=not self.trace.done)
            self.refresh()
        self._say_state()

    def show_message(self, message_id: str) -> bool:
        trace = self.watcher.of(message_id)
        if trace is not None:
            self.show_trace(trace)
        return trace is not None

    def _step(self, by: int) -> None:
        all_ = self._traces()
        if self.trace in all_:
            at = all_.index(self.trace) + by
            if 0 <= at < len(all_):
                self.show_trace(all_[at])

    def _on_began(self, trace: Trace) -> None:
        if self.follow_new or self.trace is None:
            self.show_trace(trace)
        else:
            self._say_state()

    def _on_grew(self, trace: Trace) -> None:
        if trace is self.trace and self.isVisible() and not self._timer.isActive():
            self._timer.start()

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        self._show_now()

    def hideEvent(self, e) -> None:  # noqa: N802
        super().hideEvent(e)
        self._timer.stop()
        self._second.stop()

    # -- the text ------------------------------------------------------------------------------------------------------------
    def refresh(self) -> None:
        """What is new in the trace: in words here, as bubbles on the map."""
        if self.trace is None:
            return
        if self.map.isVisible():
            self.view.look()
        events = self.trace.events
        for i in range(max(0, self._read - 1), len(events)):
            self._passage(i, events[i])
        self._read = len(events)
        self._tell_runs()
        shown = [w for w in self._passages.values()]
        for w in shown:
            first, last = w is shown[0], w is shown[-1]
            if (w.first, w.last) != (first, last):
                w.first, w.last = first, last
                w.update()
        self._say_state()

    def _run(self, i: int) -> int:
        """The first event of the text that event ``i`` goes on with: speech or a drawing in between does not cut it in two."""
        events, first = self.trace.events, i
        for k in range(i - 1, -1, -1):
            if events[k].kind == events[i].kind:
                first = k
            elif events[k].kind not in ("speak", "draw", "visual", "learned"):
                break
        return first

    def _tell_runs(self) -> None:
        events = self.trace.events
        for first in list(self._runs):
            parts = [e for k, e in enumerate(events) if k in self._runs[first]]
            text = "".join(e.data["text"] for e in parts)
            w = self._passages[first]
            if events[first].kind == "think":
                w.write(text, not self.trace.done and first == max(self._runs))
                w.when.setText(clock(parts[-1].data["until"] - parts[0].at) or clock(parts[0].at))
            else:
                words = len(text.split())
                w.say(f"{words} word{'s' * (words != 1)}, in the chat.")

    def _new(self, i: int, icon: str, color: str, title: str, at: float) -> _Passage:
        w = _Passage(i, icon, color, title, at)
        self._passages[i] = w
        self.scroll.add(w)
        return w

    def _passage(self, i: int, event) -> None:
        kind, d = event.kind, event.data
        if i in self._passages:
            return
        if kind in ("think", "said"):
            first = self._run(i)
            if first == i:
                self._new(i, *(("idea", CYAN, "Thinks") if kind == "think" else ("answer", GREEN, "Writes the answer")), event.at)
            self._runs.setdefault(first, set()).add(i)
            return
        if kind == "ask":
            w = self._new(i, *LOOK["question"][:2], "You asked", 0)
            w.say(d["text"][:600] + ("…" if len(d["text"]) > 600 else ""))
        elif kind == "recall":
            w = self._new(i, "memory", VIOLET, "Remembered", event.at)
            w.say("\n".join([*(f"Your rule: {x}" for x in d["rules"]), *d["facts"]]))
        elif kind == "read":
            w = self._new(i, "journal", VIOLET, "Read in my own record", event.at)
            w.say("\n".join(d["titles"]))
        elif kind == "notes":
            w = self._new(i, "book", VIOLET, "Read in your notes", event.at)
            w.say("\n".join(d["names"]))
        elif kind == "call":
            big = d["who"] == "core"
            self._new(i, "brain", SILVER, f"{d.get('name') or ('The big model' if big else 'The small model')} "
                      + ("answers" if big or d.get("alone") else "has a first guess"), event.at)
        elif kind == "take":
            before = [w for k, w in self._passages.items() if self.trace.events[k].kind == "take"]
            w = before[-1] if before else self._new(i, "spark", SILVER, "First take", event.at)
            w.say(d["text"])
        elif kind == "search":
            self._new(i, "globe", BLUE, "Searches the web", event.at).say(d["query"])
        elif kind == "found":
            w = self._new(i, "page", BLUE, f"Found {len(d['sources'])} page{'s' * (len(d['sources']) != 1)}" if d["sources"] else "Nothing found", event.at)
            rows = [f'<a href="{escape(str(s.get("url", "")), quote=True)}" style="color:{theme.FOCUS}; text-decoration:none">'
                    f'{escape(str(s.get("title", ""))[:90] or host(str(s.get("url", ""))))}</a> <span style="color:{theme.FAINT}">{escape(host(str(s.get("url", ""))))}</span>'
                    for s in d["sources"] if str(s.get("url", "")).startswith(("http://", "https://"))]
            w.say("<br>".join(rows) if rows else escape(d.get("error") or "The answer goes on without the web."), rich=True)
        elif kind == "visual":
            w = self._new(i, "image", ROSE, "Drew a visual", event.at)
            w.say(f'<a href="visual" style="color:{theme.FOCUS}; text-decoration:none">{escape(d["title"] or "Show it")}</a>', rich=True)
            w.text.linkActivated.disconnect()
            w.text.linkActivated.connect(lambda _u, v=d["id"]: self.show_visual.emit(self.trace.message_id, v))
        elif kind == "learned":
            self._new(i, "memory", VIOLET, "Will remember", event.at).say("\n".join(d["lines"]))
        elif kind == "again":
            self._new(i, "fork", AMBER, "Starts the answer again", event.at)
        elif kind == "end":
            stopped = d.get("status") not in ("ok", "done", "", None)
            w = self._new(i, "stop" if stopped else "check", theme.MUTED if stopped else GREEN,
                          "Stopped" if stopped else f"Done{' in ' + clock(event.at) if clock(event.at) else ''}", 0)
            if not any(e.kind == "think" for e in self.trace.events) and any(e.kind == "said" for e in self.trace.events):
                w.say("No thoughts were written down for this reply, so the map shows the points of the answer itself.")

    def _say_state(self) -> None:
        t, all_ = self.trace, self._traces()
        at = all_.index(t) if t in all_ else -1
        self.older.setEnabled(at > 0)
        self.newer.setEnabled(0 <= at < len(all_) - 1)
        self.older.setVisible(len(all_) > 1)
        self.newer.setVisible(len(all_) > 1)
        if t is None or not t.events:
            text = "Nothing asked yet" if t is None else "Begins"
        elif t.done:
            ask = str(t.events[0].data.get("text", "")).split("\n")[0]
            text = f"\u201c{ask[:60]}{'…' if len(ask) > 60 else ''}\u201d"
        else:
            text = f"At work \u00b7 {clock(t.age)}" if clock(t.age) else "At work"
        fm = self.state.fontMetrics()
        self.state.setText(fm.elidedText(text, Qt.TextElideMode.ElideRight, max(80, self.state.width() or 200)))
        running = t is not None and not t.done and self.isVisible()
        if running != self._second.isActive():
            self._second.start() if running else self._second.stop()
        self._say_legend()

    def _on_scrolled(self, value: int) -> None:
        self._following = value >= self.scroll.verticalScrollBar().maximum() - T.layout.follow_tail_px

    def _to_end(self) -> None:
        if self._following and self.trace is not None and not self.trace.done:
            self.scroll.scroll_to_bottom()

    def go_to(self, event: int) -> None:
        """The passage an event of the trace is told in."""
        near = [k for k in self._passages if k <= event]
        if near:
            w = self._passages[max(near)]
            self._following = False
            self.scroll.ensureWidgetVisible(w, 0, 40)
            w.flash()

    # -- the map -----------------------------------------------------------------------------------------------------------------
    def _on_map(self, on: bool) -> None:
        self._store("ui.thoughts_map", on)
        if not on and self.btn_wide.isChecked():
            self.btn_wide.setChecked(False)
        self.map.setVisible(on)
        self.grip.setVisible(on and not self._beside)
        self._lay_out()
        if on:
            self.mind = Mind(self.trace) if self.trace is not None else None
            self.view.show_mind(self.mind, live=self.trace is not None and not self.trace.done)

    def _on_deep(self, on: bool) -> None:
        self.view.set_deep(on)
        self._store("ui.thoughts_3d", on)

    def _say_legend(self) -> None:
        n = len(self.view.bodies)
        self.legend.setText("Drag to turn \u00b7 right button moves \u00b7 wheel zooms" if self.view.deep and n else
                            "Drag to move \u00b7 wheel zooms \u00b7 click a bubble for its step" if n else "")
        self.legend.adjustSize()

    def _store(self, key: str, value) -> None:
        if self.config is not None:
            self.config.set(key, value)

    def set_wide(self, on: bool) -> None:
        if on != self.wide:
            self.wide = on
            if on and not self.btn_map.isChecked():
                self.btn_map.setChecked(True)
            self.btn_wide.setChecked(on)
            self.wide_changed.emit(on)
            self._lay_out()

    # -- layout -------------------------------------------------------------------------------------------------------------------
    @property
    def _beside(self) -> bool:
        return self.width() >= WIDE_AT

    def _drag_map(self, y: float) -> None:
        room = max(1, self.height() - self.head.height())
        self.share = min(0.8, max(0.2, 1 - (y - self.head.height()) / room))
        self._lay_out()

    def _lay_out(self) -> None:
        w, h, top = self.width(), self.height(), self.head.sizeHint().height()
        self.head.setGeometry(0, 0, w, top)
        room = max(0, h - top)
        if not self.btn_map.isChecked():
            self.scroll.setGeometry(0, top, w, room)
        elif self._beside:
            text = min(460, max(340, round(w * 0.34)))
            self.scroll.setGeometry(0, top, text, room)
            self.map.setGeometry(text, top, w - text - 12, room - 12)
            self.grip.hide()
        else:
            tall = max(MAP_MIN, min(round(room * self.share), room - TEXT_MIN)) if room > MAP_MIN + TEXT_MIN else room // 2
            self.scroll.setGeometry(0, top, w, room - tall)
            self.map.setGeometry(12, h - tall + 4, w - 24, tall - 16)
            self.grip.setGeometry(0, h - tall - 6, w, 12)
            self.grip.show()
            self.grip.raise_()

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._lay_out()
        self._say_state()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self.map and event.type() == QEvent.Type.Resize:
            w, h = self.map.width(), self.map.height()
            self.view.setGeometry(0, 0, w, h)
            self.switch.move(w - self.switch.width() - 10, 10)
            self.btn_fit.move(w - self.switch.width() - 10 - 34, 10)
            self.legend.move(12, h - 22)
            self.legend.setVisible(w >= 360 and h >= 210)
            for x in (self.switch, self.btn_fit, self.legend):
                x.raise_()
        return super().eventFilter(obj, event)

    def paintEvent(self, _e) -> None:  # noqa: N802
        QPainter(self).fillRect(self.rect(), QColor(theme.CHAT))


class SideHost(QWidget):
    """The thought panel beside the stage. ``w`` is what the panel shows of itself: one spring, as in ``SplitHost``."""

    opened = Signal(bool)
    placed = Signal()                           # the edge moved: the tab stays at it

    def __init__(self, stage: QWidget, panel: ThoughtPanel, config=None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.stage, self.panel, self.config = stage, panel, config
        stage.setParent(self)
        self.shade = QWidget(self)              # what the panel is seen through while it slides
        self.shade.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)  # (the panel fills it)
        panel.setParent(self.shade)
        self.shade.hide()
        self.grip = _Grip(self, True, "Width of the chain of thought")
        self.grip.hide()
        self.grip.dragged.connect(self._drag)
        self.grip.released.connect(self._dropped)
        panel.closed.connect(lambda: self.set_open(False))
        panel.wide_changed.connect(lambda _on: self._retarget())
        self.is_open = False
        self.user_width = int(config.get("ui.thoughts_width", 0) or 0) if config is not None else 0
        self.spring = SpringTrack(0.0, T.motion.drawer_settle_s, eps=0.5, veps=4.0)
        self._token: Optional[int] = None
        self._dragging = False

    # -- widths -------------------------------------------------------------------------------------------------------------------
    @property
    def covers(self) -> bool:
        """No room for both: the panel lies over the stage."""
        return self.panel.wide or self.width() < MIN_W + STAGE_LEFT

    def open_width(self) -> int:
        if self.covers:
            return self.width()
        want = self.user_width or round(min(480, self.width() * 0.42))
        return max(MIN_W, min(want, self.width() - STAGE_LEFT))

    def set_open(self, on: bool, animated: bool = True) -> None:
        if on == self.is_open:
            return
        self.is_open = on
        self._retarget(animated)
        self.opened.emit(on)

    def toggle(self) -> None:
        self.set_open(not self.is_open)

    def _retarget(self, animated: bool = True) -> None:
        target, now = float(self.open_width()) if self.is_open else 0.0, motion.clock()
        if not animated or reduced_motion() or not self.isVisible():
            self.spring.jump(target, now)
            self._apply()
            return
        self.spring.set_target(now, target)
        self._apply()
        if self._token is None:
            self._token = driver().register(self._tick)
        driver().wake()

    def _tick(self, now: float) -> bool:
        if not self._dragging:
            self.spring.advance(now)
        self._apply()
        busy = not self.spring.at_rest and not self._dragging
        if not busy and self._token is not None:
            driver().unregister(self._token)
            self._token = None
        return busy

    def _drag(self, x: float) -> None:
        self._dragging = True
        self.spring.jump(max(float(MIN_W), min(x, float(self.width() - STAGE_LEFT))), motion.clock())
        self._apply()

    def _dropped(self) -> None:
        self._dragging = False
        self.user_width = round(self.spring.x)
        if self.config is not None:
            self.config.set("ui.thoughts_width", self.user_width)
        self._apply()

    # -- layout -------------------------------------------------------------------------------------------------------------------
    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        if not self._dragging:
            self.spring.jump(float(self.open_width()) if self.is_open else 0.0, motion.clock())
        self._apply()

    def _apply(self) -> None:
        w, h, shown = self.width(), self.height(), round(self.spring.x)
        if self._dragging:                      # under the hand the panel is as wide as its edge says
            full = max(shown, MIN_W)
        else:                                   # while it slides it keeps the width it is going to have, or had
            full = max(shown, self.open_width()) if self.is_open else max(shown, self.panel.width() if self.panel.width() <= w else w)
        self.shade.setGeometry(QRect(0, 0, shown, h))
        self.panel.setGeometry(shown - full, 0, full, h)
        if (shown > 0) != self.shade.isVisibleTo(self):
            self.shade.setVisible(shown > 0)
        # beside it the stage keeps what is left; under it the stage keeps its size (the eye does not reflow)
        self.stage.setGeometry(QRect(0, 0, w, h) if self.covers else QRect(shown, 0, w - shown, h))
        self.shade.raise_()
        side = shown > 0 and not self.covers
        self.grip.setGeometry(shown - 5, 0, 10, h)
        self.grip.setVisible(side)
        if side:
            self.grip.raise_()
        self.placed.emit()

    def paintEvent(self, _e) -> None:  # noqa: N802
        QPainter(self).fillRect(self.rect(), QColor(theme.CANVAS))


class ThoughtTab(QAbstractButton):
    """The tab at the left edge of Home: opens the chain of thought, and shows a light while there is one to follow."""

    SLIM, WIDE, TALL = 16, 26, 88

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setFixedSize(self.WIDE, self.TALL)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setToolTip("Chain of thought (Ctrl+T)")
        self.setAccessibleName("Chain of thought")
        self.live = False
        self.anim = Anim(self)
        self.anim.track("hover", 0.0)
        self.toggled.connect(lambda _on: self.update())

    def set_live(self, on: bool) -> None:
        if on != self.live:
            self.live = on
            self.update()

    def enterEvent(self, e) -> None:  # noqa: N802
        self.anim.go("hover", 1.0, 180, motion.RELEASE)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: N802
        self.anim.go("hover", 0.0, 260, motion.RELEASE)
        super().leaveEvent(e)

    def hitButton(self, pos) -> bool:  # noqa: N802
        return pos.x() <= self.SLIM + 4 or self.anim.value("hover") > 0.5

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        hover = max(self.anim.value("hover"), 1.0 if self.hasFocus() else 0.0)
        wide = self.SLIM + (self.WIDE - self.SLIM) * hover
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(-12.5, 0.5, wide + 12, self.TALL - 1.0), theme.R_CONTROL, theme.R_CONTROL)
        fill = QColor("#16202A")
        fill.setAlphaF(0.78 + 0.14 * hover)
        p.fillPath(shape, fill)
        edge = QColor(theme.FOCUS if self.hasFocus() else "#FFFFFF")
        edge.setAlphaF(0.75 if self.hasFocus() else 0.13 + 0.12 * hover)
        p.setPen(QPen(edge, 1))
        p.drawPath(shape)
        ink = QColor(theme.FOCUS if self.isChecked() or self.live else theme.TEXT_2)
        ink.setAlphaF(0.72 + 0.28 * hover)
        side, cx = 12 + 4 * hover, wide / 2 - 0.5
        icons.paint(p, "mind", QRectF(cx - side / 2, self.TALL / 2 - side / 2, side, side), ink, 1.4)
        if self.live:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.CONNECTED))
            p.drawEllipse(QPointF(cx, self.TALL / 2 - 20), 2.4, 2.4)
