"""Models → My models: a calm, scannable list of the installed models and this PC's Hub picks.

Each row shows only what is needed to scan: category icon, name, category badge, compatibility
pill (``models.fit``) and "More info →" (the details drawer). Search and the Filter menu narrow it
by name, category, compatibility tier and installed state. "Recommended for this PC" is a slim
card that expands in place to explain the bottleneck and offer the picks.
"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QVBoxLayout, QWidget

from ..models import fit
from ..models.recommend import Q4_BITS, budget_mb
from . import icons, theme
from .kit import CategoryBadge, CategoryIcon, TierPill, stagger_in
from .model_drawer import model_view
from .widgets import ScrollColumn, button, label


class ModelRow(QFrame):
    more = Signal(dict)

    def __init__(self, view: dict) -> None:
        super().__init__()
        self.view = view
        self.setObjectName("modelRow")
        self.setStyleSheet(f"QFrame#modelRow {{ background: {theme.CHAT}; border: 1px solid {theme.HAIRLINE}; "
                           f"border-radius: 14px; }} QFrame#modelRow:hover {{ border-color: {theme.SELECTED_EDGE}; }}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(20, 14, 16, 14)
        lay.setSpacing(16)
        lay.addWidget(CategoryIcon(view["cat"], view["cat_color"]))
        names = QVBoxLayout()
        names.setSpacing(2)
        name = QLabel(view["name"])
        name.setStyleSheet(f"color: {theme.TEXT}; font-size: 15px;")
        name.setToolTip(view["name"])
        names.addWidget(name)
        sub = []
        if view["active"]:
            sub.append("Active • Core" if view["ready"] else "Loading…")
        if not view["installed"]:
            sub.append("Recommended download")
        if view["quant"]:
            sub.append(view["quant"])
        if sub:
            names.addWidget(label(" · ".join(sub), "faint", wrap=False))
        lay.addLayout(names, 1)
        lay.addWidget(CategoryBadge(view["cat"], view["cat_label"], view["cat_color"]))
        verdict = view["verdict"]
        self.pill = TierPill(verdict["label"], verdict["color"])
        self.pill.setToolTip(verdict["why"])
        lay.addWidget(self.pill)
        self.btn_more = button("More info →", None, lambda: self.more.emit(view["model"]))
        lay.addWidget(self.btn_more)


class LibraryView(QWidget):
    open_model = Signal(dict)

    def __init__(self, services) -> None:
        super().__init__()
        self.s = services
        self.filters: dict[str, set] = {"cat": set(), "tier": set(), "state": set()}
        box = QVBoxLayout(self)
        box.setContentsMargins(4, 20, 4, 4)
        box.setSpacing(16)
        top = QHBoxLayout()
        top.setSpacing(16)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search models…")
        self.search.addAction(icons.icon("search", theme.MUTED, 16), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setMaximumWidth(360)
        self.search.textChanged.connect(lambda _t: self.render(animate=False))
        top.addWidget(self.search, 1)
        self.btn_filter = QPushButton("  Filter")
        self.btn_filter.setIcon(icons.icon("filter", theme.TEXT_2, 16))
        self.btn_filter.setCursor(Qt.CursorShape.PointingHandCursor)
        self.menu = QMenu(self)
        self._build_menu()
        self.btn_filter.setMenu(self.menu)
        top.addWidget(self.btn_filter)
        top.addStretch(1)
        box.addLayout(top)
        box.addWidget(self._build_recommended())
        self.list = ScrollColumn(spacing=12)
        self.list.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.list.body.setStyleSheet("background: transparent;")
        box.addWidget(self.list, 1)
        self.rows: list[ModelRow] = []
        s = services
        s.registry.changed.connect(self.render)
        s.recommender.changed.connect(self.render)
        s.runtime.state_changed.connect(lambda _s: self.render(animate=False))
        s.hardware_changed.connect(self.render)
        self.render()

    # -- filter menu ----------------------------------------------------------------------------------
    def _build_menu(self) -> None:
        def add(group: str, value: str, text: str, color: str = "") -> None:
            action = QAction(text, self.menu)
            action.setCheckable(True)
            if color:
                icon_name = CategoryBadge.ICONS.get(value) if group == "cat" else "check"
                action.setIcon(icons.icon(icon_name or "check", color, 16))
            action.toggled.connect(lambda on, g=group, v=value: self._toggle(g, v, on))
            self.menu.addAction(action)

        self.menu.addSection("Category")
        for key, (text, color) in fit.CATEGORIES.items():
            add("cat", key, text, color)
        self.menu.addSection("Compatibility")
        for key in fit.TIER_ORDER[:-1]:
            add("tier", key, fit.TIERS[key][0], fit.TIERS[key][1])
        self.menu.addSection("Status")
        add("state", "installed", "Installed")
        add("state", "available", "Not installed (recommended)")

    def _toggle(self, group: str, value: str, on: bool) -> None:
        (self.filters[group].add if on else self.filters[group].discard)(value)
        n = sum(len(v) for v in self.filters.values())
        self.btn_filter.setText(f"  Filter ({n})" if n else "  Filter")
        self.render(animate=False)

    # -- recommended card --------------------------------------------------------------------------------
    def _build_recommended(self) -> QWidget:
        self.rec = QFrame()
        self.rec.setObjectName("recCard")
        self.rec.setStyleSheet(f"QFrame#recCard {{ background: #111620; border: 1px solid {theme.HAIRLINE}; "
                               f"border-radius: 14px; }}")
        lay = QVBoxLayout(self.rec)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(12)
        head = QHBoxLayout()
        head.setSpacing(16)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        title = QLabel("Recommended for this PC")
        title.setStyleSheet(f"color: {theme.TEXT}; font-size: 15px;")
        texts.addWidget(title)
        self.hw_line = label("", "faint", wrap=False)
        texts.addWidget(self.hw_line)
        head.addLayout(texts, 1)
        self.btn_rec_more = button("More info →", "link", self._toggle_rec)
        head.addWidget(self.btn_rec_more)
        lay.addLayout(head)
        self.rec_body = QWidget()
        self.rec_box = QVBoxLayout(self.rec_body)
        self.rec_box.setContentsMargins(0, 4, 0, 0)
        self.rec_box.setSpacing(10)
        self.rec_body.hide()
        lay.addWidget(self.rec_body)
        return self.rec

    def _toggle_rec(self) -> None:
        on = not self.rec_body.isVisible()
        self.rec_body.setVisible(on)
        self.btn_rec_more.setText("← Less info" if on else "More info →")
        if on:
            self._fill_rec()
            stagger_in([self.rec_box.itemAt(i).widget() for i in range(self.rec_box.count())
                        if self.rec_box.itemAt(i).widget() is not None])

    def _fill_rec(self) -> None:
        while self.rec_box.count():
            item = self.rec_box.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        hw = self.s.hardware
        if hw is None:
            self.rec_box.addWidget(label("The hardware has not been detected yet.", "muted"))
            return
        gpu = hw.best_gpu
        limit, place = budget_mb(gpu.vram_total_mb if gpu else 0, hw.ram_total_mb)
        params_b = max(0.0, (limit - 512) / 1.06 * 2**20 * 8 / Q4_BITS / 1e9)
        if place == "gpu":
            text = (f"Bottleneck: GPU memory. Up to ≈{limit / 1024:.1f} GB fits fully on the "
                    f"{gpu.name.replace('NVIDIA GeForce ', '')}, about {params_b:.0f}B parameters at Q4_K_M with an "
                    "8k context. Larger models spill into system RAM and slow down sharply.")
        else:
            text = (f"Bottleneck: no CUDA GPU, so models run on the CPU from system RAM. Up to ≈{limit / 1024:.1f} GB "
                    f"(about {params_b:.0f}B parameters at Q4_K_M) leaves room for Windows.")
        self.rec_box.addWidget(label(text, "muted"))
        self.rec_box.addWidget(label("Quantization target: Q4_K_M for the best balance; Q5_K_M or Q6_K when the "
                                     "model is well inside the limit; IQ2/IQ3 only to squeeze a bigger model in.",
                                     "faint"))
        rec = self.s.recommender
        status = ("Checking Hugging Face…" if rec.busy else rec.error or
                  (f"Picks from Hugging Face, checked {rec.checked[:10]}." if rec.checked else
                   "No picks yet: they need an internet connection."))
        line = QHBoxLayout()
        line.addWidget(label(status, "faint"), 1)
        again = button("Check again", "link", lambda: self.s.recommender.check(manual=True))
        again.setEnabled(not rec.busy)
        line.addWidget(again)
        holder = QWidget()
        holder.setLayout(line)
        self.rec_box.addWidget(holder)
        for item in rec.items[:3]:
            view = model_view(self.s, item)
            row = ModelRow(view)
            row.more.connect(self.open_model.emit)
            self.rec_box.addWidget(row)

    # -- rows --------------------------------------------------------------------------------------------
    def views(self) -> list[dict]:
        installed = [model_view(self.s, e) for e in self.s.registry.entries()]
        have = {v["model"].get("repo_id") for v in installed}
        picks = [model_view(self.s, i) for i in self.s.recommender.items[:3] if i.get("id") not in have]
        out = installed + picks
        order = {t: i for i, t in enumerate(fit.TIER_ORDER)}
        out.sort(key=lambda v: (not v["active"], order.get(v["verdict"]["tier"], 9), v["name"].lower()))
        return out

    def visible(self) -> list[dict]:
        q = self.search.text().strip().lower()
        f = self.filters
        out = []
        for v in self.views():
            if q and q not in v["name"].lower() and q not in str(v["model"].get("repo_id") or
                                                                  v["model"].get("id") or "").lower():
                continue
            if f["cat"] and v["cat"] not in f["cat"]:
                continue
            if f["tier"] and v["verdict"]["tier"] not in f["tier"]:
                continue
            if f["state"] and ("installed" if v["installed"] else "available") not in f["state"]:
                continue
            out.append(v)
        return out

    def render(self, animate: bool = True) -> None:
        hw = self.s.hardware
        if hw is None:
            self.hw_line.setText("Detecting hardware…")
        else:
            gpu = hw.best_gpu
            parts = ([gpu.name.replace("NVIDIA GeForce ", ""), f"{gpu.vram_total_mb / 1024:.0f}GB VRAM"] if gpu
                     else ["No CUDA GPU"]) + [f"{hw.ram_total_mb / 1024:.0f}GB RAM"]
            self.hw_line.setText(" • ".join(parts))
        if self.rec_body.isVisible():
            self._fill_rec()
        self.list.clear()
        self.rows = []
        views = self.visible()
        for v in views:
            row = ModelRow(v)
            row.more.connect(self.open_model.emit)
            self.list.add(row)
            self.rows.append(row)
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
