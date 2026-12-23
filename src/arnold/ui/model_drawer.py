"""The "More info →" drawer of a model (Models list, Recommended picks, Overview's CORE).

Every figure is real or labelled: memory from the shared fit engine (``models.fit``); speed measured
from real replies or Arnold's quick check, otherwise a bandwidth *estimate* that says so; Smartness
only after the user ran the quick check (``models.bench``) on this model. The abliterated switch
swaps the core model for its installed abliterated counterpart (same family); when none is
installed it offers a Hub search instead of pretending.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLabel, QMessageBox, QVBoxLayout, QWidget

from ..models import fit
from ..models.hub import format_size
from ..models.registry import display_name
from . import theme
from .kit import CategoryBadge, Drawer, Gauge, MeterBar, TierPill, card, section_title
from .widgets import button, label


class Switch(QAbstractButton):
    """A small on/off switch (checkable)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(42, 24)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(42, 24)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self.isChecked()
        enabled = self.isEnabled()
        track = QColor("#38BDF8" if on else theme.RAISED)
        if not enabled:
            track.setAlphaF(0.45)
        p.setPen(QColor(theme.HAIRLINE))
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0.5, 0.5, 41, 23), 11.5, 11.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.TEXT if enabled else theme.FAINT))
        x = 29.5 if on else 12.5
        p.drawEllipse(QRectF(x - 8, 4, 16, 16))


def model_view(services, model: dict) -> dict:
    """Everything the drawer and the rows show about a library entry or a Hub recommendation."""
    hw = services.hardware
    ctx = int(services.config.get("reasoning.local.ctx_size", 8192) or 8192)
    installed = bool(model.get("key")) and services.registry.get(model["key"]) is not None
    rec_ids = {i.get("id") for i in services.recommender.items}
    recommended = (model.get("repo_id") or model.get("id")) in rec_ids
    verdict = fit.model_compatibility(model, hw, ctx, recommended=recommended)
    cat = fit.category(model)
    key = model.get("key", "")
    bench = fit.measured(services.config.get("models.bench", []), key) if key else None
    seen = fit.measured(services.config.get("models.speed", []), key) if key else None
    if bench and bench.get("tok_s"):
        speed, speed_how = bench["tok_s"], "Measured by Arnold's quick check"
    elif seen and seen.get("tok_s"):
        speed, speed_how = seen["tok_s"], "Measured on your last reply"
    else:
        speed = fit.estimate_speed(model, hw, ctx)
        speed_how = "Estimated from GPU memory bandwidth" if speed else "Not measured yet"
    prompt = (bench or {}).get("prompt_tok_s") or (seen or {}).get("prompt_tok_s")
    rt = services.runtime
    active = installed and rt.model_key == key and rt.state in ("starting", "loading", "ready")
    name = display_name(model) if installed else str(model.get("id", "model")).split("/")[-1]
    return {"name": name, "model": model, "installed": installed, "verdict": verdict, "cat": cat,
            "cat_label": fit.CATEGORIES[cat][0], "cat_color": fit.CATEGORIES[cat][1], "speed": speed,
            "speed_how": speed_how, "prompt": prompt, "bench": bench, "active": active,
            "ready": active and rt.state == "ready", "quant": model.get("quant") or "",
            "size": model.get("size") or model.get("file_size"), "key": key,
            "pair": fit.abliterated_pair(model, services.registry.entries()) if installed else None,
            "abliterated": fit.is_abliterated(model)}


class ModelDrawer(Drawer):
    """``open_model(model)`` fills and slides the drawer in. Signals ask the page to act."""

    open_repo = Signal(str)            # a Hub repository (download files)
    find_on_hub = Signal(str)          # a Discover search
    use_in_chat = Signal()

    def __init__(self, host: QWidget, services) -> None:
        super().__init__(host, width=440)
        self.s = services
        self.model: Optional[dict] = None
        self.speed_gauge: Optional[Gauge] = None
        services.bench.progress.connect(self._bench_progress)
        services.bench.finished.connect(self._bench_done)
        services.runtime.state_changed.connect(lambda _s: self.refresh())
        services.config.subscribe(lambda key: self.refresh() if key in ("models.bench", "models.speed") else None)

    def open_model(self, model: dict) -> None:
        self.model = dict(model)
        self.refresh(animate=True)
        self.open_drawer()

    def refresh(self, animate: bool = False) -> None:
        if self.model is None or not (self.is_open or animate):
            return
        if self.model.get("key"):
            fresh = self.s.registry.get(self.model["key"])
            if fresh is not None:
                self.model = fresh
        v = model_view(self.s, self.model)
        self.view = v
        tag = QLabel(f"{v['cat_label'].upper()} • {'LOCAL' if v['installed'] else 'ON HUGGING FACE'}")
        tag.setStyleSheet(f"color: {v['cat_color']}; font-size: 11px; letter-spacing: 1px; "
                          f"border: 1px solid {theme.HAIRLINE}; border-radius: 6px; padding: 3px 8px;")
        tag.setSizePolicy(tag.sizePolicy().horizontalPolicy(), tag.sizePolicy().verticalPolicy())
        title = QLabel(v["name"])
        title.setWordWrap(True)
        title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        title.setStyleSheet(f"color: {theme.TEXT}; font-size: 20px; font-weight: 500;")
        sub = label(" · ".join(x for x in [v["quant"], format_size(v["size"]) if v["size"] else ""] if x), "faint")
        pills = QWidget()
        pl = QHBoxLayout(pills)
        pl.setContentsMargins(0, 4, 0, 0)
        pl.setSpacing(10)
        verdict = v["verdict"]
        pl.addWidget(TierPill(verdict["label"], verdict["color"]))
        if v["active"]:
            state = "Active • Core" if v["ready"] else "Loading…"
            pl.addWidget(label(state, None, wrap=False))
        pl.addStretch(1)
        holder = QWidget()
        hl = QHBoxLayout(holder)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.addWidget(tag)
        hl.addStretch(1)
        self.set_title(holder, title, sub, pills)
        self.body.clear()
        self._metrics(v, animate)
        self._resources(v, animate)
        if v["installed"]:
            self._abliterated(v)
        self.body.add(label(verdict["why"], "faint"))
        self._actions(v)

    # -- sections --------------------------------------------------------------------------------------
    def _metrics(self, v: dict, animate: bool) -> None:
        self.body.add(section_title("Performance Metrics"))
        row = QVBoxLayout()
        row.setSpacing(16)
        speed = card(20, 6)
        speed.layout().addWidget(label("Speed", "section", wrap=False))
        inner = QHBoxLayout()
        inner.setSpacing(12)
        text = QVBoxLayout()
        text.setSpacing(4)
        big = QLabel(f"{v['speed']:.0f} tok/s" if v["speed"] else "—")
        big.setStyleSheet(f"color: {theme.TEXT}; font-size: 22px; font-weight: 500;")
        text.addWidget(big)
        text.addWidget(label(v["speed_how"], "faint"))
        if v["prompt"]:
            text.addWidget(label(f"Prompt processing: {v['prompt']:.0f} tok/s", "faint"))
        inner.addLayout(text, 1)
        self.speed_gauge = Gauge()
        self.speed_gauge.set(v["speed"], 80.0, "tok/s", v["verdict"]["color"] if v["speed"] else theme.FOCUS)
        if not animate:
            self.speed_gauge.anim.track("grow").set(1.0)
        inner.addWidget(self.speed_gauge, 0, Qt.AlignmentFlag.AlignTop)
        speed.layout().addLayout(inner)
        row.addWidget(speed)
        smart = card(20, 8)
        smart.layout().addWidget(label("Smartness", "section", wrap=False))
        b = v["bench"]
        if b:
            score = MeterBar(f"Reasoning & accuracy ({b.get('right')}/{b.get('total')} right)")
            score.set(b["score"] / 100, f"{b['score']}/100", theme.FOCUS, animate)
            smart.layout().addWidget(score)
            subs = QHBoxLayout()
            subs.setSpacing(8)
            for area in ("math", "coding", "logic"):
                chip = QLabel(f"{area.title()}  <b style='color:{theme.TEXT}'>{b.get(area, 0)}%</b>")
                chip.setStyleSheet(f"background: {theme.RAISED}; border-radius: 8px; padding: 4px 8px; "
                                   f"color: {theme.MUTED}; font-size: 12px;")
                subs.addWidget(chip)
            subs.addStretch(1)
            smart.layout().addLayout(subs)
            smart.layout().addWidget(label(f"Arnold's quick check, {b.get('date', '')}: 12 questions with one "
                                           "right answer each. A sanity check, not a leaderboard.", "faint"))
        else:
            self.bench_note = label("Not checked yet. Load this model and press Benchmark model: twelve short "
                                    "questions (math, coding, logic) answered on this PC.", "faint")
            smart.layout().addWidget(self.bench_note)
        row.addWidget(smart)
        holder = QWidget()
        holder.setLayout(row)
        self.body.add(holder)

    def _resources(self, v: dict, animate: bool) -> None:
        verdict = v["verdict"]
        self.body.add(section_title("Hardware Bottleneck & Resource Impact"))
        box = card(20, 12)
        hw = self.s.hardware
        gpu = hw.best_gpu if hw else None
        where = f"Resource profile on {gpu.name.replace('NVIDIA GeForce ', '')} " \
                f"({gpu.vram_total_mb / 1024:.0f} GB VRAM)" if gpu else \
            ("No GPU detected: the model runs on the CPU" if hw else "Hardware not detected yet")
        box.layout().addWidget(label(where, "faint"))
        if verdict["need_gb"] is None:
            box.layout().addWidget(label("The file size is unknown, so the memory needed cannot be estimated.",
                                         "muted"))
        else:
            total = verdict["vram_total_gb"]
            vram = MeterBar("VRAM allocation")
            pct = f" ({verdict['vram_gb'] / total * 100:.0f}%)" if total else ""
            vram.set(verdict["vram_gb"] / total if total else 0, f"{verdict['vram_gb']:.1f} GB / {total:.0f} GB{pct}",
                     "#38BDF8", animate)
            box.layout().addWidget(vram)
            spill = MeterBar("System RAM (offloaded)")
            ram_total = verdict["ram_total_gb"] or 1
            spill.set(verdict["ram_gb"] / ram_total, f"{verdict['ram_gb']:.1f} GB",
                      "#FBBF24" if verdict["ram_gb"] > 0 else theme.FAINT, animate)
            box.layout().addWidget(spill)
            share = verdict["gpu_share"]
            checks = [("100% GPU resident (no spill into system RAM)" if share >= 0.999 else
                       f"{share * 100:.0f}% on the GPU, the rest from system RAM" if share > 0 else
                       "Runs from system RAM (CPU)"),
                      f"≈{verdict['need_gb']:.1f} GB needed at your context size (weights + KV cache + buffers)"]
            for c in checks:
                box.layout().addWidget(label(("✓  " if share >= 0.999 else "•  ") + c, "muted"))
        self.body.add(box)

    def _abliterated(self, v: dict) -> None:
        box = card(20, 10)
        top = QHBoxLayout()
        top.setSpacing(12)
        texts = QVBoxLayout()
        texts.setSpacing(4)
        texts.addWidget(section_title("Abliterated Alternative"))
        pair = v["pair"]
        if pair is not None:
            texts.addWidget(label(f"{'Standard' if v['abliterated'] else 'Abliterated'} variant installed: "
                                  f"{display_name(pair)}. Switching reloads the core model.", "faint"))
        elif v["abliterated"]:
            texts.addWidget(label("This model is the abliterated (refusal-free) variant. The standard model of "
                                  "the same family is not installed.", "faint"))
        else:
            texts.addWidget(label("No abliterated variant of this model is installed. Abliterated models have "
                                  "the refusal behaviour removed from the weights; they are separate downloads.",
                                  "faint"))
        top.addLayout(texts, 1)
        switch = Switch()
        switch.setChecked(v["abliterated"])
        switch.setEnabled(pair is not None)
        switch.setToolTip("Enable Abliterated Mode (refusal-free): loads the other variant")
        switch.toggled.connect(lambda _on, p=pair: self._swap(p))
        side = QVBoxLayout()
        side.addWidget(switch, 0, Qt.AlignmentFlag.AlignRight)
        side.addWidget(label("Abliterated mode", "faint", wrap=False), 0, Qt.AlignmentFlag.AlignRight)
        top.addLayout(side)
        box.layout().addLayout(top)
        if pair is None and not v["abliterated"]:
            fam = fit.family_of(v["model"])
            box.layout().addWidget(button(f"Find “{fam} abliterated” on Hugging Face →", "link",
                                          lambda f=fam: self.find_on_hub.emit(f"{f} abliterated")),
                                   0, Qt.AlignmentFlag.AlignLeft)
        self.body.add(box)

    def _actions(self, v: dict) -> None:
        while self.footer.count():
            item = self.footer.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self.bench_button = None
        if not v["installed"]:
            rid = v["model"].get("id") or v["model"].get("repo_id", "")
            self.footer.addWidget(button("See files to download →", "primary", lambda r=rid: self.open_repo.emit(r)))
            self.footer.addStretch(1)
            return
        if v["ready"]:
            self.footer.addWidget(button("Use in chat", "primary", self.use_in_chat.emit))
        elif v["active"]:
            busy = button("Loading…", None)
            busy.setEnabled(False)
            self.footer.addWidget(busy)
        else:
            self.footer.addWidget(button("Select as Core Model", "primary", lambda k=v["key"]: self._load(k)))
        self.footer.addStretch(1)
        self.bench_button = button("Stop check" if self.s.bench.running else "Benchmark model", None, self._bench)
        self.bench_button.setEnabled(v["ready"] or self.s.bench.running)
        self.bench_button.setToolTip("Twelve short questions on the loaded model: Smartness and measured speed"
                                     if v["ready"] else "Load the model first")
        self.footer.addWidget(self.bench_button)

    # -- actions ----------------------------------------------------------------------------------------
    def _load(self, key: str) -> None:
        ok, message = self.s.load_local_model(key)
        if not ok:
            QMessageBox.warning(self, "Load model", message)

    def _swap(self, pair: Optional[dict]) -> None:
        if pair is not None:
            self._load(pair["key"])
            self.model = pair
            self.refresh()

    def _bench(self) -> None:
        if self.s.bench.running:
            self.s.bench.stop()
            return
        ok, message = self.s.bench.start()
        if not ok:
            QMessageBox.information(self, "Benchmark model", message)
        elif self.bench_button is not None:
            self.bench_button.setText("Stop check")

    def _bench_progress(self, done: int, total: int) -> None:
        if self.bench_button is not None and self.s.bench.running:
            try:
                self.bench_button.setText(f"Checking {done}/{total}… (stop)")
            except RuntimeError:
                pass

    def _bench_done(self, record: dict) -> None:
        if not record.get("ok") and self.isVisible():
            QMessageBox.information(self, "Benchmark model", record.get("error", "The quick check did not finish."))
        self.refresh()


__all__ = ["ModelDrawer", "Switch", "model_view", "QFont"]
