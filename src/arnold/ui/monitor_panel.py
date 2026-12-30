"""The hardware panel: what the computer does right now and which part of it is Arnold's, on every page.

A slim tab at the right edge opens it (Ctrl+M too). From the top: how busy the computer is and how warm, the memory of
the graphics card and of the computer split into Arnold's parts, one or two sentences that say what the numbers mean,
the two knobs, the parts one by one, the processor's cores and the running model's layers.

It lies over the page as frosted glass, or it is docked (the button beside Close): then it is a piece of the window and
the pages get the room beside it. Its left edge is dragged to any width; what is in it follows the width it has.

It looks at the hardware only while it is open (``core/monitor.py`` samples once a second in a worker thread) and draws
at most 30 frames a second: a monitor must not be what slows the computer down.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QFrame, QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from ..core import advice, monitor
from ..models.registry import display_name
from . import icons, motion, theme
from .animated import Anim, driver, reduced_motion
from .chrome import IconButton
from .dial import KnobPair
from .kit import FrostedDrawer
from .meters import (CPU_INK, GPU_INK, Cores, Graph, Layers, MemoryBar, PartsTable, Ring, Said, Shared, Tile, gb,
                     percent)
from .replies import Replies
from .widgets import button, clear_layout, label

FRAME_S = 1 / 30
WATCHER = "panel"


def figures(shot: monitor.Snapshot, parts: list[monitor.Part]) -> dict:
    """The panel's numbers from one look: sizes per part and kind, what other programs hold, and the table's rows."""
    names = {p.key: p.label for p in parts} | {"rest": "Other programs"}
    vram, ram = {p.key: p.vram_mb for p in parts if p.vram_mb > 0}, {p.key: p.ram_mb for p in parts if p.ram_mb > 0}
    used = shot.gpu.used_mb if shot.gpu else 0.0
    for sizes, whole in ((vram, used), (ram, shot.ram_used_mb)):
        mine = sum(sizes.values())
        if mine > whole > 0:                        # shared pages are counted in every process that maps them
            for key in sizes:
                sizes[key] *= whole / mine
        elif whole - mine > 0:
            sizes["rest"] = whole - mine
    rows = [(p.key, p.label, (gb(vram.get(p.key, 0.0)) if shot.gpu else "–", gb(ram.get(p.key, 0.0)), percent(p.cpu),
                              percent(p.gpu))) for p in parts]
    busy = max(0.0, (shot.cpu or 0.0) - sum(p.cpu for p in parts))
    rows.append(("rest", names["rest"], (gb(vram.get("rest", 0.0)), gb(ram.get("rest", 0.0)), percent(busy), "–")))
    return {"names": names, "vram": vram, "ram": ram, "vram_used": used, "vram_total": shot.gpu.total_mb if shot.gpu else 0.0,
            "ram_used": shot.ram_used_mb, "ram_total": shot.ram_total_mb, "rows": rows}


class EdgeTab(QAbstractButton):
    """The tab at the right edge of every page: slim at rest, wider under the pointer, attached to the open panel."""

    SLIM, WIDE, TALL = 16, 26, 88

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setFixedSize(self.WIDE, self.TALL)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setToolTip("Performance and hardware (Ctrl+M)")
        self.setAccessibleName("Performance and hardware")
        self.anim = Anim(self)
        self.anim.track("hover", 0.0)
        self.toggled.connect(lambda _on: self.update())

    def enterEvent(self, e) -> None:  # noqa: N802
        self.anim.go("hover", 1.0, 180, motion.RELEASE)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: N802
        self.anim.go("hover", 0.0, 260, motion.RELEASE)
        super().leaveEvent(e)

    def hitButton(self, pos) -> bool:  # noqa: N802
        return pos.x() >= self.WIDE - self.SLIM - 4 or self.anim.value("hover") > 0.5

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        hover = max(self.anim.value("hover"), 1.0 if self.hasFocus() else 0.0)
        wide = self.SLIM + (self.WIDE - self.SLIM) * hover
        left, w, h, r = self.WIDE - wide + 0.5, wide + 12, self.TALL - 1.0, 9.0
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(left, 0.5, w, h), r, r)
        fill = QColor("#16202A")
        fill.setAlphaF(0.78 + 0.14 * hover)
        p.fillPath(shape, fill)
        edge = QColor(theme.FOCUS if self.hasFocus() else "#FFFFFF")
        edge.setAlphaF(0.75 if self.hasFocus() else 0.13 + 0.12 * hover)
        p.setPen(QPen(edge, 1))
        p.drawPath(shape)
        ink = QColor(theme.FOCUS if self.isChecked() else theme.TEXT_2)
        ink.setAlphaF(0.72 + 0.28 * hover)
        c = QPointF(left + wide / 2, self.TALL / 2)
        side = 12 + 4 * hover
        icons.paint(p, "pulse", QRectF(c.x() - side / 2, c.y() - side / 2, side, side), ink, 1.5)


class _Rule(QFrame):
    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(1)
        self.setStyleSheet("background: rgba(255, 255, 255, 0.07); border: none;")


def heading(text: str) -> QWidget:
    lab = label(text, wrap=False)
    lab.setStyleSheet(f"color: {theme.TEXT}; font-size: 14px; font-weight: 600;")
    return lab


class Grip(QWidget):
    """The panel's left edge: drag it to make the panel wider or slimmer, double-click for the usual width."""

    WIDE = 9

    def __init__(self, panel: "MonitorPanel") -> None:
        super().__init__(panel)
        self.panel = panel
        self._from: Optional[tuple[float, int]] = None
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.setToolTip("Drag to resize, double-click for the usual width")
        self.anim = Anim(self)
        self.anim.track("hover", 0.0)

    def enterEvent(self, _e) -> None:  # noqa: N802
        self.anim.go("hover", 1.0, 160, motion.RELEASE)

    def leaveEvent(self, _e) -> None:  # noqa: N802
        if self._from is None:
            self.anim.go("hover", 0.0, 240, motion.RELEASE)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self._from = (e.globalPosition().x(), self.panel.width())
        e.accept()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self._from is not None:
            self.panel.set_width(round(self._from[1] + self._from[0] - e.globalPosition().x()), save=False)
        e.accept()

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if self._from is not None:
            self._from = None
            self.panel.set_width(self.panel.drawer_w)
            if not self.underMouse():
                self.leaveEvent(None)
        e.accept()

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802
        self.panel.set_width(MonitorPanel.WIDTH)
        e.accept()

    def paintEvent(self, _e) -> None:  # noqa: N802
        lit = self.anim.value("hover")
        if lit > 0.01:
            c = QColor(theme.FOCUS)
            c.setAlphaF(0.55 * lit)
            QPainter(self).fillRect(QRectF(1, 18, 2, self.height() - 36), c)


class MonitorPanel(FrostedDrawer):
    placed = Signal()                               # it moved: the tab stays at its edge, a page beside it gets the rest
    asked = Signal(str)                             # advice was taken: "reload" or "load:<key>"

    WIDTH, LEAST, MOST = 404, 372, 720
    BESIDE = 560                                    # a docked panel leaves a page at least this much, or it floats
    docked = False
    s = None                                        # (the base class hides the panel before it has its services)

    def __init__(self, host: QWidget, services) -> None:
        super().__init__(host, width=self._fair(services.config.get("ui.monitor_width", 0)), backdrop=False, bottom=16)
        self.s = services
        self.docked = bool(services.config.get("ui.monitor_docked", False))
        self.grip = Grip(self)
        self.btn_dock = IconButton("dock", "Dock", size=QSize(30, 30))
        self.btn_dock.setCheckable(True)
        self.btn_dock.setChecked(self.docked)
        self.btn_dock.toggled.connect(self.set_docked)
        head = self.layout().itemAt(0).layout()
        head.insertWidget(head.count() - 1, self.btn_dock, 0, Qt.AlignmentFlag.AlignTop)
        self._dock_said()
        self.shared = Shared(self)
        self._token: Optional[int] = None
        self._last = 0.0
        self._said: Optional[tuple] = None
        self.set_title(self._title("Performance"))
        self.body.box.setSpacing(18)
        self.body.box.setContentsMargins(0, 0, 12, 8)

        self.load = Graph([("Graphics card", GPU_INK, lambda s: s.gpu.load if s.gpu else None),
                           ("Processor", CPU_INK, lambda s: s.cpu)])
        self.body.add(self.load)
        gpu = lambda field: lambda s: getattr(s.gpu, field) if s.gpu else None      # noqa: E731
        self.tiles = [
            Tile("Graphics card temperature", gpu("temp_c"), "°C", low=25, high=lambda _s: 90.0),
            Tile("Processor temperature", lambda s: s.cpu_temp_c, "°C", low=25, high=lambda _s: 95.0),
            Tile("Graphics card power", gpu("power_w"), "W", low=0, high=lambda s: (s.gpu and s.gpu.power_limit_w) or 300.0,
                 limit=lambda s: f"of {s.gpu.power_limit_w:.0f}" if s.gpu and s.gpu.power_limit_w else ""),
            Tile("Graphics card clock", gpu("clock_mhz"), "MHz", low=0,
                 high=lambda s: (s.gpu and s.gpu.clock_max_mhz) or 3000.0)]
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(24)
        self.grid.setVerticalSpacing(14)
        self.body.add(self.grid)
        self._tiled = 0
        self.body.add(_Rule())

        self.vram = MemoryBar("Graphics memory", self.shared)
        self.ram = MemoryBar("Memory", self.shared)
        self.body.add(self.vram)
        self.body.add(self.ram)
        self.ring = Ring(self.shared)
        around = QHBoxLayout()
        around.setSpacing(18)
        around.addWidget(self.ring)
        side = QVBoxLayout()
        side.setSpacing(6)
        side.addStretch(1)
        self.kind = "vram"
        self.picks: dict[str, QAbstractButton] = {}
        for key, text in (("vram", "Graphics memory"), ("ram", "Memory")):
            b = button(text, "choice", lambda k=key: self.show_kind(k))
            b.setCheckable(True)
            b.setStyleSheet("QPushButton { background: transparent; border: none; border-radius: 6px; padding: 5px 10px; "
                            f"text-align: left; color: {theme.MUTED}; }} QPushButton:hover {{ color: {theme.TEXT}; }} "
                            f"QPushButton:checked {{ background: rgba(255, 255, 255, 0.07); color: {theme.TEXT}; }}")
            b.setMinimumWidth(60)                   # (a narrow panel cuts a word sooner than the page)
            self.picks[key] = b
            side.addWidget(b)
        self.mine = label("", "faint")
        self.mine.setContentsMargins(10, 4, 0, 0)
        side.addWidget(self.mine)
        side.addStretch(1)
        around.addLayout(side, 1)
        self.body.add(around)
        self.table = PartsTable(self.shared)
        self.body.add(self.table)
        self.words = QVBoxLayout()
        self.words.setSpacing(10)
        self.body.add(self.words)
        self.body.add(_Rule())

        self.replies = Replies(services)                # how his own last replies went, and the tests
        self.replies.asked.connect(self.asked.emit)
        self.body.add(heading("Arnold's replies"))
        self.body.add(self.replies)
        self.body.add(_Rule())

        self.dial = KnobPair(services.governor, services.effort, lambda: self.asked.emit("reload"))
        self.body.add(self.dial)
        self.body.add(_Rule())

        self.cores_title = heading("Processor cores")
        self.cores = Cores()
        self.cores_note = label("", "faint")
        for w in (self.cores_title, self.cores, self.cores_note):
            self.body.add(w)
        self.model_rule = _Rule()
        self.model_name = heading("")
        self.layers = Layers()
        self.model_note = label("", "faint")
        for w in (self.model_rule, self.model_name, self.layers, self.model_note):
            self.body.add(w)
        self.foot = label("", "faint")
        self.body.add(self.foot)
        self.meters = [self.vram, self.ram, self.ring, self.table, self.load, *self.tiles, self.cores, self.layers]

        services.monitor.sampled.connect(self.feed)
        services.governor.changed.connect(self._words_again)
        services.runtime.state_changed.connect(lambda _s: self._words_again())
        services.runtime.sleep_changed.connect(lambda _on: self._words_again())
        self.body.width_changed.connect(lambda _w: self._reflow())
        self._reflow()
        self.show_kind("vram")
        self._model()

    # -- its width and its place -----------------------------------------------------------------------------
    @classmethod
    def _fair(cls, width) -> int:
        return max(cls.LEAST, min(cls.MOST, int(width or cls.WIDTH)))

    def set_width(self, width: int, save: bool = True) -> None:
        self.drawer_w = self._fair(min(width, max(self.LEAST, self.host.width() - 120)))
        self.relayout()
        if save:
            self.s.config.set("ui.monitor_width", self.drawer_w)

    def _reflow(self) -> None:
        """What is in the panel follows its width: nothing in it may ask for more than there is."""
        columns = 4 if self.body.viewport().width() >= 680 else 2
        if columns != self._tiled:
            self._tiled = columns
            for i, tile in enumerate(self.tiles):
                self.grid.addWidget(tile, i // columns, i % columns)
            for i in range(4):
                self.grid.setColumnStretch(i, 1 if i < columns else 0)

    @property
    def beside(self) -> bool:
        """Docked, and there is room for a page next to it."""
        return self.docked and self.host.width() - self.drawer_w >= self.BESIDE

    def room(self) -> int:
        """How much of the page's width it takes right now (0: it lies over the page)."""
        return max(0, self.host.width() - self.x()) if self.beside and self.isVisible() else 0

    def set_docked(self, on: bool) -> None:
        if on != self.docked:
            self.docked = on
            self.s.config.set("ui.monitor_docked", on)
        self.btn_dock.setChecked(on)
        self._dock_said()
        self.relayout()
        self.update()
        self.placed.emit()

    def _dock_said(self) -> None:
        said = "Let it float over the page" if self.docked else "Dock it: the pages move over and stay visible"
        self.btn_dock.setToolTip(said)
        self.btn_dock.setAccessibleName(said)

    @staticmethod
    def _title(text: str) -> QWidget:
        lab = label(text, wrap=False)
        lab.setStyleSheet(f"color: {theme.TEXT}; font-size: {theme.HEADING}px; font-weight: 600;")
        return lab

    # -- open, closed, seen --------------------------------------------------------------------------------
    def toggle(self) -> None:
        if self.is_open:
            self.close_drawer()
        else:
            self.body.verticalScrollBar().setValue(0)
            self.open_drawer()

    def _place(self, t: float) -> None:
        if self.beside:
            w, there = self.drawer_w, self.host.width()
            self.setGeometry(round(there - w * t), 0, w, self.host.height())
        else:
            super()._place(t)
        if self.s is not None:
            self.placed.emit()

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        if self.s is not None:
            self.grip.setGeometry(0, 0, Grip.WIDE, self.height())
            self.grip.raise_()

    def paintEvent(self, e) -> None:  # noqa: N802
        if not self.beside:
            return super().paintEvent(e)
        p = QPainter(self)                              # a piece of the window, like the rail: nothing shows through
        p.fillRect(self.rect(), QColor(theme.PANEL))
        p.fillRect(0, 0, 1, self.height(), QColor(theme.HAIRLINE_SOFT))

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        self.s.monitor.watch(WATCHER, True)
        self.kick()

    def hideEvent(self, e) -> None:  # noqa: N802
        super().hideEvent(e)
        if self.s is not None:
            self.s.monitor.watch(WATCHER, False)
            self.placed.emit()                      # a page beside it gets its room back

    def kick(self) -> None:
        """Start the panel's clock (it stops by itself while nobody can see it)."""
        if self.isVisible() and self._token is None and not reduced_motion():
            self.s.monitor.watch(WATCHER, True)
            self._token = driver().register(self._tick)
            driver().wake()

    def _tick(self, now: float) -> bool:
        if not self.isVisible() or self.window().isMinimized():
            driver().unregister(self._token)
            self._token = None
            self.s.monitor.watch(WATCHER, False)
            return False
        if now - self._last >= FRAME_S - 0.002:
            self._last = now
            for meter in self.meters:
                meter.advance(now)
        return True

    # -- numbers -------------------------------------------------------------------------------------------
    def show_kind(self, kind: str) -> None:
        self.kind = kind
        for key, b in self.picks.items():
            b.setChecked(key == kind)
        if self.s.monitor.last is not None:
            self._ring(self._figures(self.s.monitor.last))

    def _figures(self, shot: monitor.Snapshot) -> dict:
        self._parts = monitor.parts(shot, self.s.process_owners(), window="Arnold's window")
        return figures(shot, self._parts)

    def _ring(self, f: dict) -> None:
        sizes, used, total = f[self.kind], f[self.kind + "_used"], f[self.kind + "_total"]
        self.ring.feed(sizes, f["names"], used, total)
        mine = sum(v for k, v in sizes.items() if k != "rest")
        self.mine.setText(f"Arnold {gb(mine)}\nOther programs {gb(sizes.get('rest', 0.0))}\nFree {gb(total - used)}"
                          if total else "Not reported by this computer")

    def feed(self, shot: monitor.Snapshot) -> None:
        if not self.isVisible():
            return
        f = self._figures(shot)
        level = self.s.governor.level
        self.vram.feed(f["vram"], f["names"], f["vram_used"], f["vram_total"], level.reserve_mb)
        self.ram.feed(f["ram"], f["names"], f["ram_used"], f["ram_total"])
        self._ring(f)
        self.table.feed(f["rows"])
        history = list(self.s.monitor.history)
        self.load.feed(history)
        for tile in self.tiles:
            tile.feed(history)
        n = len(shot.cores)
        allowed = max(2, round(n * self.s.governor.now.cores)) if self.s.governor.busy and n else 0
        self.cores.feed(shot.cores, min(n, allowed))
        self.cores_note.setText(f"The line marks the {allowed} of {n} a model may use." if allowed else
                                "No model is running." if n else "Not reported by this computer.")
        self._model()
        self._advice(shot)
        name = shot.gpu.name if shot.gpu else "no NVIDIA graphics card"
        self.foot.setText(f"{name}. Looked at once a second while this panel is open; one look takes {shot.cost_ms:.0f} ms.")

    def _model(self) -> None:
        rt = self.s.runtime
        there = bool(rt.model) and rt.state in ("starting", "loading", "ready")
        for w in (self.model_rule, self.model_name, self.layers, self.model_note):
            w.setVisible(there)
        if not there:
            return
        self.model_name.setText(display_name(rt.model))
        on, total = advice.layers(rt.load_info)
        self.layers.setVisible(bool(total))
        self.layers.feed(0 if rt.asleep else on, total)
        speed = self.s.config.measured_speed(rt.model_key)
        said = ["loading…" if rt.state != "ready" else "asleep: it left the memory" if rt.asleep else
                f"{on} of {total} layers on the graphics card" if total else "",
                f"reads {rt.n_ctx:,} tokens at once".replace(",", "\u202f") if rt.n_ctx else "",
                f"wrote {speed:.0f} tokens a second in its last reply" if speed and speed >= 1 else ""]
        self.model_note.setText(", ".join(x for x in said if x).capitalize())

    def _words_again(self) -> None:
        if self.isVisible():
            self._model()
            if self.s.monitor.last is not None:
                self._figures(self.s.monitor.last)
                self._advice(self.s.monitor.last)

    def _advice(self, shot: monitor.Snapshot) -> None:
        rt = self.s.runtime
        model = rt.model if rt.model and rt.state == "ready" else None
        said = tuple(advice.advise(shot, self._parts, self.s.governor.level, model, rt.load_info, self.s.registry.entries(),
                                   rt.n_ctx or 8192, rt.asleep))
        if said == self._said:
            return
        self._said = said
        clear_layout(self.words)
        for a in said:
            line = QHBoxLayout()
            line.setSpacing(10)
            line.addWidget(Said(a.level), 0, Qt.AlignmentFlag.AlignTop)
            text = QVBoxLayout()
            text.setSpacing(2)
            text.addWidget(label(a.text, "muted" if a.level in ("warn", "bad") else "faint"))
            if a.action:
                take = button(a.action_text, "link", lambda what=a.action: self.asked.emit(what))
                take.setStyleSheet("padding: 2px 0;")
                text.addWidget(take, 0, Qt.AlignmentFlag.AlignLeft)
            line.addLayout(text, 1)
            self.words.addLayout(line)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.WIDTH, 700)
