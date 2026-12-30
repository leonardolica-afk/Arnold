"""Where the memory goes, in the colours of Arnold's parts: the "Resource Profile" of the Core inspector and of a model's page.

The same measured numbers, bars and table as the hardware panel (``monitor_panel.figures``, ``meters.py``), small enough for a
card. For a model that is not running, its estimated need takes the place of the running one's share (``Planned``): everything
else stays measured, and the row of the estimate carries a "≈".

It looks at the hardware only while it is shown, and nothing ticks once the bars have arrived.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass
from typing import Optional

from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..core import monitor
from .animated import driver
from .meters import PART_COLORS, MemoryBar, PartsTable, Shared, gb
from .monitor_panel import FRAME_S, figures
from .widgets import label

_ORDER = {key: i for i, key in enumerate(PART_COLORS)}
_names = itertools.count(1)


@dataclass(frozen=True)
class Planned:
    """What a model that is not running would take, as estimated by ``models/fit.py``."""
    key: str                                        # the part it would be: "core", "voice", ...
    name: str
    vram_mb: float
    ram_mb: float


def with_planned(f: dict, plan: Planned, reserve: float = 0.0) -> tuple[dict, float]:
    """``figures`` as they would be with ``plan`` in place of what its part holds now, and how many MB of it would not
    fit on the graphics card beside everything else (they go to ordinary memory)."""
    out = {**f, "names": {**f["names"], plan.key: plan.name}, "vram": dict(f["vram"]), "ram": dict(f["ram"])}
    others = f["vram_used"] - f["vram"].get(plan.key, 0.0)
    over = max(0.0, plan.vram_mb - max(0.0, f["vram_total"] - reserve - others)) if f["vram_total"] else 0.0
    for kind, size in (("vram", plan.vram_mb - over), ("ram", plan.ram_mb + over)):
        out[kind + "_used"] = f[kind + "_used"] - f[kind].get(plan.key, 0.0) + size
        out[kind][plan.key] = size
    said = tuple(f"≈{gb(out[kind][plan.key])}" if out[kind][plan.key] >= 0.5 else "–" for kind in ("vram", "ram"))
    rows = [r for r in f["rows"] if r[0] != plan.key] + [(plan.key, plan.name, (*said, "–", "–"))]
    out["rows"] = sorted(rows, key=lambda r: _ORDER.get(r[0], len(_ORDER)))
    return out, over


class ResourceProfile(QWidget):
    def __init__(self, services, planned: Optional[Planned] = None, animate: bool = True,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.s, self.planned = services, planned
        self._who = f"profile-{next(_names)}"
        self._token: Optional[int] = None
        self._last = 0.0
        self.shared = Shared(self)
        self.vram = MemoryBar("Graphics memory", self.shared)
        self.ram = MemoryBar("Memory", self.shared)
        self.table = PartsTable(self.shared, columns=PartsTable.COLUMNS[:2])
        self.note = label("", "faint")
        self.note.hide()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(12)
        for w in (self.vram, self.ram, self.table, self.note):
            box.addWidget(w)
        services.monitor.sampled.connect(self.feed)
        if services.monitor.last is not None:       # known already: not empty until the next look
            self.feed(services.monitor.last)
            if not animate:
                for bar in (self.vram, self.ram):
                    bar.flow.settle()

    def feed(self, shot: monitor.Snapshot) -> None:
        f = figures(shot, monitor.parts(shot, self.s.process_owners(), window="Arnold's window"))
        reserve = self.s.governor.level.reserve_mb
        if self.planned is not None:
            f, over = with_planned(f, self.planned, reserve)
            self.note.setText("Estimated for this model (≈), measured for everything else."
                              + (f" {gb(over)} would not fit on the graphics card beside what runs now, and would work "
                                 "from ordinary memory, slowly." if over >= 100 else ""))
            self.note.show()
        self.vram.feed(f["vram"], f["names"], f["vram_used"], f["vram_total"], reserve)
        self.ram.feed(f["ram"], f["names"], f["ram_used"], f["ram_total"])
        self.table.feed([(key, name, values[:2]) for key, name, values in f["rows"]])
        for bar in (self.vram, self.ram):
            bar.update()
        self._kick()

    # -- seen, moving ------------------------------------------------------------------------------------------
    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        self.s.monitor.watch(self._who, True)
        self._kick()

    def hideEvent(self, e) -> None:  # noqa: N802
        super().hideEvent(e)
        self.s.monitor.watch(self._who, False)
        self._rest()

    def _kick(self) -> None:
        if self._token is None and self.isVisible():
            self._token = driver().register(self._tick)
            driver().wake()

    def _rest(self) -> None:
        if self._token is not None:
            driver().unregister(self._token)
            self._token = None

    def _tick(self, now: float) -> bool:
        if now - self._last >= FRAME_S - 0.002:
            self._last = now
            for bar in (self.vram, self.ram):
                bar.advance(now)
        if any(bar.flow.moving(now) for bar in (self.vram, self.ram)):
            return True
        for bar in (self.vram, self.ram):           # the last picture shows where they stopped
            bar.update()
        self._rest()
        return False


__all__ = ["Planned", "ResourceProfile", "with_planned"]
