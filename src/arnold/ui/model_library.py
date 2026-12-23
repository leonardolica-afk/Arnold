"""Models → My models: a calm, scannable list of the installed models and this PC's Hub picks.

Search, the Filter popover (model type, hardware compatibility, availability) and removable chips
narrow the list; each tile shows the family emblem, name, category, compatibility verdict
(``models.fit``) and one line of facts, and a click anywhere on it opens More info. The
"Recommended for this PC" banner opens the category showcase.
"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

from ..models import fit
from . import icons, theme
from .kit import FilterChips, FilterPopover, RecBanner, matches, stagger_in
from .model_detail import ModelTile, model_view
from .widgets import ScrollColumn, label


def filter_button() -> QPushButton:
    b = QPushButton("  Filter")
    b.setIcon(icons.icon("filter", theme.TEXT_2, 16))
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def count_text(filters: dict) -> str:
    n = sum(len(v) for v in filters.values())
    return f"  Filter ({n})" if n else "  Filter"


class LibraryView(QWidget):
    open_model = Signal(dict)
    open_showcase = Signal()

    def __init__(self, services) -> None:
        super().__init__()
        self.s = services
        self.filters: dict[str, set] = {"cat": set(), "tier": set(), "state": set()}
        box = QVBoxLayout(self)
        box.setContentsMargins(4, 20, 4, 4)
        box.setSpacing(16)
        self.banner = RecBanner()
        self.banner.clicked.connect(self.open_showcase.emit)
        box.addWidget(self.banner)
        top = QHBoxLayout()
        top.setSpacing(12)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search my models…")
        self.search.addAction(icons.icon("search", theme.MUTED, 16), QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(lambda _t: self.render(animate=False))
        top.addWidget(self.search, 1)
        self.btn_filter = filter_button()
        self.popover = FilterPopover(self)
        self.popover.applied.connect(self.set_filters)
        self.btn_filter.clicked.connect(lambda: self.popover.open_at(self.btn_filter, self.filters))
        top.addWidget(self.btn_filter)
        box.addLayout(top)
        self.chips = FilterChips()
        self.chips.removed.connect(self._remove_filter)
        self.chips.reset.connect(lambda: self.set_filters({"cat": set(), "tier": set(), "state": set()}))
        self.chips.hide()
        box.addWidget(self.chips)
        self.count = label("", "faint", wrap=False)
        box.addWidget(self.count)
        self.list = ScrollColumn(spacing=12)
        self.list.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.list.body.setStyleSheet("background: transparent;")
        box.addWidget(self.list, 1)
        self.rows: list[ModelTile] = []
        s = services
        s.registry.changed.connect(self.render)
        s.recommender.changed.connect(self.render)
        s.runtime.state_changed.connect(lambda _s: self.render(animate=False))
        s.hardware_changed.connect(self.render)
        self.render()

    # -- filters ------------------------------------------------------------------------------------
    def set_filters(self, filters: dict) -> None:
        self.filters = {g: set(filters.get(g, set())) for g in ("cat", "tier", "state")}
        self.btn_filter.setText(count_text(self.filters))
        self.chips.set_filters(self.filters)
        self.render(animate=False)

    def _remove_filter(self, group: str, value: str) -> None:
        f = {g: set(v) for g, v in self.filters.items()}
        f[group].discard(value)
        self.set_filters(f)

    # -- rows ---------------------------------------------------------------------------------------
    def views(self) -> list[dict]:
        installed = [model_view(self.s, e) for e in self.s.registry.entries()]
        have = {v["model"].get("repo_id") for v in installed}
        picks = [model_view(self.s, i) for i in self.s.recommender.items[:3] if i.get("id") not in have]
        out = installed + picks
        order = {t: i for i, t in enumerate(fit.TIER_ORDER)}
        out.sort(key=lambda v: (not v["active"], not v["installed"], order.get(v["verdict"]["tier"], 9),
                                v["name"].lower()))
        return out

    def visible(self) -> list[dict]:
        q = self.search.text().strip().lower()
        out = []
        for v in self.views():
            if q and q not in v["name"].lower() and q not in str(v["model"].get("repo_id") or
                                                                  v["model"].get("id") or "").lower():
                continue
            if matches(v, self.filters):
                out.append(v)
        return out

    def render(self, animate: bool = True) -> None:
        hw = self.s.hardware
        if hw is None:
            self.banner.sub.setText("Detecting hardware…")
        else:
            gpu = hw.best_gpu
            self.banner.sub.setText(f"Hardware-optimized picks for your {gpu.vram_total_mb / 1024:.0f} GB VRAM & "
                                    f"{hw.ram_total_mb / 1024:.0f} GB RAM, by category" if gpu else
                                    f"Picks that run from your {hw.ram_total_mb / 1024:.0f} GB of RAM, by category")
        self.list.clear()
        self.rows = []
        views = self.visible()
        for v in views:
            row = ModelTile(v)
            row.clicked.connect(self.open_model.emit)
            self.list.add(row)
            self.rows.append(row)
        installed = sum(1 for v in views if v["installed"])
        self.count.setText(f"{installed} installed" + (f" • {len(views) - installed} suggested" if
                                                       len(views) > installed else ""))
        if not views:
            any_models = bool(self.s.registry.entries() or self.s.recommender.items)
            self.list.add(label("Nothing matches the search or filters." if any_models else
                                "No local models yet. Find one in Discover, or rescan the Hugging Face cache in "
                                "Downloaded.", "muted"))
        if animate and self.isVisible():
            stagger_in(list(self.rows))

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        stagger_in(list(self.rows))

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(800, 600)
