"""Models → More info: the analytics page of one model, and the model tile used by every list.

A tile is clickable as a whole (it opens More info); its own buttons (Download, Load) act on their
own. The page shows only real or labelled figures: memory from the shared fit engine
(``models.fit``); speed measured on real replies or Arnold's quick check, otherwise a bandwidth
*estimate* that says so; Smartness only after the user ran the quick check (``models.bench``); the
quantization table from the repository's real file list, each file with its own verdict. The
abliterated switch swaps the core model for its installed counterpart; when none is installed it
points to the Hub instead of pretending.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter
from PySide6.QtWidgets import (QAbstractButton, QFrame, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QProgressBar,
                               QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from ..models import fit
from ..models.hub import format_count, format_params, format_size, recommend_file
from ..models.registry import display_name
from ..models.tested import tested_for
from . import icons, theme
from .brands import BrandBadge
from .kit import CategoryBadge, Gauge, MeterBar, TierPill, card, section_title, stagger_in
from .skeleton import Skeleton
from .switches import SWITCH, paint_switch
from .widgets import Pill, ScrollColumn, button, label

BLUE = theme.GLOW
STATUS_SUFFIX = {"recommended": "Fits in GPU VRAM", "full": "100% GPU", "ram": "System RAM spillover",
                 "slow": "Heavy spillover", "beyond": "", "unknown": ""}


class Switch(QAbstractButton):
    """A small on/off switch (checkable)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(SWITCH)

    def sizeHint(self) -> QSize:  # noqa: N802
        return SWITCH

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_switch(p, QRectF(self.rect()), 1.0 if self.isChecked() else 0.0, self.isEnabled())


def hw_line(hw) -> str:
    """"AMD Ryzen 9 5900X • 95.9 GB RAM • NVIDIA GeForce RTX 4070 Ti (12.0 GB VRAM)"."""
    if hw is None:
        return "Detecting hardware…"
    parts = [hw.cpu_name, f"{hw.ram_total_mb / 1024:.1f} GB RAM"]
    gpu = hw.best_gpu
    parts.append(f"{gpu.name} ({gpu.vram_total_mb / 1024:.1f} GB VRAM)" if gpu else "no CUDA GPU")
    return " • ".join(parts)


def _installed_entry(services, model: dict) -> Optional[dict]:
    """The library entry of a model: itself, or a downloaded file of the same Hub repository."""
    if model.get("key"):
        return services.registry.get(model["key"])
    rid = model.get("id") or model.get("repo_id")
    if not rid:
        return None
    return next((e for e in services.registry.entries() if e.get("repo_id") == rid and not e.get("missing")), None)


def model_view(services, model: dict) -> dict:
    """Everything a tile and the More info page show about a library entry, a Hub search result or a
    Hub pick. A search result has no file yet: its memory is estimated at Q4_K_M (and says so)."""
    hw = services.hardware
    ctx = int(services.config.get("reasoning.local.ctx_size", 8192) or 8192)
    entry = _installed_entry(services, model) if model.get("key") else None
    installed = entry is not None
    rec_ids = {i.get("id") for i in services.recommender.items} | \
        {i.get("id") for i in getattr(getattr(services, "showcase", None), "items", [])}
    rid = model.get("repo_id") or model.get("id")
    recommended = rid in rec_ids
    sizing = model
    estimated_at = ""
    if not (model.get("size") or model.get("file_size")) and (model.get("params") or model.get("parameters")):
        sizing = dict(model, quant=model.get("quant") or "Q4_K_M")
        estimated_at = sizing["quant"]
    verdict = fit.model_compatibility(sizing, hw, ctx, recommended=recommended)
    cat = model.get("category") or fit.category(model)
    key = model.get("key", "")
    bench = fit.measured(services.config.get("models.bench", []), key) if key else None
    seen = fit.measured(services.config.get("models.speed", []), key) if key else None
    if bench and bench.get("tok_s"):
        speed, speed_how = bench["tok_s"], "Measured by Arnold's quick check"
    elif seen and seen.get("tok_s"):
        speed, speed_how = seen["tok_s"], "Measured on your last reply"
    elif cat in ("image", "voice", "decision"):
        speed, speed_how = None, f"Not estimated for {fit.CATEGORIES[cat][0]} models"
    else:
        speed = fit.estimate_speed(sizing, hw, ctx)
        speed_how = "Estimated from GPU memory bandwidth" if speed else "Not measured yet"
    prompt = (bench or {}).get("prompt_tok_s") or (seen or {}).get("prompt_tok_s")
    rt = services.runtime
    active = installed and rt.model_key == key and rt.state in ("starting", "loading", "ready")
    name = display_name(model) if installed else str(model.get("id", "model")).split("/")[-1]
    params = model.get("parameters") or model.get("params")
    return {"name": name, "model": model, "installed": installed, "verdict": verdict, "cat": cat,
            "cat_label": fit.CATEGORIES[cat][0], "cat_color": fit.CATEGORIES[cat][1], "speed": speed,
            "speed_how": speed_how, "prompt": prompt, "bench": bench, "active": active,
            "ready": active and rt.state == "ready", "quant": model.get("quant") or "",
            "size": model.get("size") or model.get("file_size"), "key": key, "params": params,
            "estimated_at": estimated_at, "repo_id": rid if "/" in str(rid or "") else "",
            "pair": fit.abliterated_pair(model, services.registry.entries()) if installed else None,
            "abliterated": fit.is_abliterated(model), "downloads": model.get("downloads"),
            "on_disk": installed or _installed_entry(services, model) is not None,
            "tested": tested_for(model.get("filename") or "") if installed else None}


# -- the tile --------------------------------------------------------------------------------------
def fits_shown(view: dict) -> bool:
    """The hardware-fit pill, except for Voice Engine and System 1 models with nothing to judge (they are not
    GGUF files with a size; the real window showed "Size unknown" beside a stated 74.6 MiB download)."""
    return not (view.get("cat") in ("voice", "decision") and view.get("verdict", {}).get("tier") == "unknown")


class ModelTile(QFrame):
    """One model in a list: emblem, name, category and verdict pills, one line of facts and
    "More info →". A click anywhere on the tile is "More info"; ``extra`` buttons act on their own."""

    clicked = Signal(dict)

    def __init__(self, view: dict, extra: Optional[list] = None, selected: bool = False) -> None:
        super().__init__()
        self.view = view
        self.setObjectName("modelTile")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        edge = theme.GLOW if selected else theme.HAIRLINE_SOFT
        self.setStyleSheet(f"QFrame#modelTile {{ background: {theme.PANEL}; border: 1px solid {edge}; "
                           f"border-radius: {theme.R_CARD}px; }} QFrame#modelTile:hover {{ border-color: {theme.SELECTED_EDGE}; "
                           f"background: #121820; }}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 12, 12)
        lay.setSpacing(14)
        lay.addWidget(BrandBadge(view["model"], view["cat"], view["cat_color"], 44))
        col = QVBoxLayout()
        col.setSpacing(4)
        name = QLabel(view["model"].get("id") if not view["installed"] and view["model"].get("id") else view["name"])
        name.setStyleSheet(f"color: {theme.TEXT}; font-size: 15px; font-weight: 500; background: transparent;")
        name.setToolTip(name.text())
        name.setWordWrap(True)
        col.addWidget(name)
        pills = QHBoxLayout()
        pills.setSpacing(14)
        pills.addWidget(CategoryBadge(view["cat"], view["cat_label"], view["cat_color"]))
        verdict = view["verdict"]
        pill = TierPill(verdict["label"], verdict["color"])
        pill.setToolTip(verdict["why"] + (f" (estimated at {view['estimated_at']})" if view["estimated_at"] else ""))
        if not fits_shown(view):                 # (never setVisible(True) before it is in a window: it opens its own)
            pill.hide()
        pills.addWidget(pill)
        if view["active"]:
            pills.addWidget(label("Active • Core" if view["ready"] else "Loading…", None, wrap=False))
        tested = view.get("tested")
        if tested is not None:              # real model checks through Arnold's own core (models/tested.py)
            badge = Pill("Tested with Arnold", "ok")
            badge.setToolTip(f"Arnold {tested.version}: {tested.result}")
            pills.addWidget(badge)
        pills.addStretch(1)
        col.addLayout(pills)
        facts = [f"{format_params(view['params'])} params" if view["params"] else "",
                 view["quant"] or (f"≈{view['estimated_at']}" if view["estimated_at"] else ""),
                 format_size(view["size"]) if view["size"] else "",
                 f"{format_count(view['downloads'])} downloads" if view["downloads"] else "",
                 "on this PC" if view["on_disk"] and not view["installed"] else ""]
        line = " • ".join(f for f in facts if f)
        if line:
            col.addWidget(label(line, "faint", wrap=False))
        lay.addLayout(col, 1)
        for b in extra or []:
            lay.addWidget(b, 0, Qt.AlignmentFlag.AlignVCenter)
        self.btn_more = button("More info  →", "quiet", lambda: self.clicked.emit(view["model"]))
        lay.addWidget(self.btn_more, 0, Qt.AlignmentFlag.AlignVCenter)
        for w in self.findChildren(QLabel):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        # buttons inside the tile take their own clicks; anywhere else on the tile is "More info"
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit(self.view["model"])
        super().mouseReleaseEvent(e)


# -- the page --------------------------------------------------------------------------------------
class ModelDetailPage(QWidget):
    """``show_model(model, back_text)``: a library entry, a Hub search result or a Hub pick."""

    back = Signal()
    use_in_chat = Signal()
    find_on_hub = Signal(str)

    def __init__(self, services) -> None:
        super().__init__()
        self.s = services
        self.model: Optional[dict] = None
        self.details: Optional[dict] = None          # the repository (files) from the Hub
        self._repo_seq = 0
        self._repo_error = ""
        self.bench_button: Optional[QPushButton] = None
        self._stale = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(18)
        crumbs = QHBoxLayout()
        crumbs.setSpacing(10)
        self.btn_back = QPushButton("←  Back to Models")
        self.btn_back.setProperty("variant", "link")
        self.btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_back.clicked.connect(self.back.emit)
        self.crumb_repo = QLabel("")
        self.crumb_repo.setStyleSheet(f"color: {theme.CONNECTED}; font-size: 15px;")
        self.crumb_tail = QLabel("More info")
        self.crumb_tail.setStyleSheet(f"color: {theme.TEXT}; font-size: 15px;")
        self.sep1, self.sep2 = QLabel("/"), QLabel("/")
        for w in (self.sep1, self.sep2):
            w.setStyleSheet(f"color: {theme.FAINT}; font-size: 15px;")
        for w in (self.btn_back, self.sep1, self.crumb_repo, self.sep2, self.crumb_tail):
            crumbs.addWidget(w)
        crumbs.addStretch(1)
        outer.addLayout(crumbs)
        self.body = ScrollColumn(spacing=20, margins=0)
        self.body.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.body.body.setStyleSheet("background: transparent;")
        outer.addWidget(self.body, 1)
        self._grid_cards: list[QWidget] = []
        self._grid: Optional[QGridLayout] = None
        s = services
        s.hub.repo_finished.connect(self._on_repo)
        s.bench.progress.connect(self._bench_progress)
        s.bench.finished.connect(self._bench_done)
        s.runtime.state_changed.connect(lambda _s: self.refresh())
        s.registry.changed.connect(self.refresh)
        s.downloads.job_added.connect(lambda *_: self.refresh())
        s.downloads.job_completed.connect(lambda *_: self.refresh())
        s.hardware_changed.connect(self.refresh)
        inst = getattr(s, "voice_installer", None)
        if inst is not None:
            inst.progress.connect(self._voice_progress)
            inst.finished.connect(self._voice_finished)
        dec = getattr(s, "decision", None)
        if dec is not None:
            dec.state_changed.connect(lambda _s: self.refresh() if self.view_cat() == "decision" else None)
        voice = getattr(s, "voice", None)
        if voice is not None:              # "In use" with the engine's live state, not the one at the click
            voice.state_changed.connect(lambda _s: self.refresh() if self.view_cat() == "voice" else None)
        s.config.subscribe(lambda key: self.refresh() if key in ("models.bench", "models.speed") else None)

    def view_cat(self) -> str:
        return (getattr(self, "view", None) or {}).get("cat", "")

    def _voice_progress(self, repo: str, fraction: float) -> None:
        bar = getattr(self, "_voice_bar", None)
        if bar is not None and self.view_cat() == "voice":
            try:
                bar.setValue(int(fraction * 1000))
            except RuntimeError:                  # the card was rebuilt
                self._voice_bar = None

    def _voice_finished(self, repo: str, ok: bool, message: str) -> None:
        self._voice_bar = None
        if self.view_cat() == "voice":
            self.refresh()
            if not ok and self.isVisible():
                QMessageBox.warning(self, "Voice Engine", message)

    # -- opening ---------------------------------------------------------------------------------
    def show_model(self, model: dict, back_text: str = "Back to Models") -> None:
        self.model = dict(model)
        self.details = None
        self._repo_error = ""
        self.btn_back.setText(f"←  {back_text}")
        view = model_view(self.s, self.model)
        rid = view["repo_id"]
        self.crumb_repo.setText(rid or view["name"])
        self._repo_seq = self.s.hub.repo(rid) if rid else 0
        self.refresh(animate=True)

    def _on_repo(self, seq: int, payload: dict) -> None:
        if seq != self._repo_seq or self.model is None:
            return
        if payload.get("ok"):
            self.details = payload
            for k in ("params", "architecture", "context_length", "license", "downloads", "likes", "last_modified",
                      "pipeline_tag", "tags", "has_chat_template"):
                if payload.get(k) not in (None, "", []) and not self.model.get(k):
                    self.model[k] = payload[k]
        else:
            self._repo_error = payload.get("message") or payload.get("error") or "The repository could not be loaded."
        self.refresh()

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        if self._stale:
            self.refresh()

    # -- building ----------------------------------------------------------------------------------
    def refresh(self, animate: bool = False) -> None:
        if self.model is None:
            return
        if not (self.isVisible() or animate):
            self._stale = True                       # rebuilt when shown (a check may finish meanwhile)
            return
        self._stale = False
        if self.model.get("key"):
            fresh = self.s.registry.get(self.model["key"])
            if fresh is not None:
                merged = dict(fresh)
                for k, v in self.model.items():
                    merged.setdefault(k, v)
                self.model = merged
        v = model_view(self.s, self.model)
        self.view = v
        self.body.clear()
        self.body.add(self._header(v))
        if v["cat"] in ("voice", "decision"):        # not GGUF: no variants, no llama.cpp verdicts
            self.body.add(self._engine(v))
            if animate:
                stagger_in([self.body.box.itemAt(i).widget() for i in range(self.body.box.count())
                            if self.body.box.itemAt(i).widget() is not None][:3])
            return
        self._grid_cards = [self._performance(v, animate), self._smartness(v, animate), self._hardware(v, animate)]
        holder = QWidget()
        self._grid = QGridLayout(holder)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(20)
        self._grid.setVerticalSpacing(20)
        self.body.add(holder)
        self._place_grid()
        self.body.add(self._abliterated(v))
        self.body.add(self._variants(v))
        self.body.add(self._actions(v))
        if animate:
            stagger_in([self.body.box.itemAt(i).widget() for i in range(self.body.box.count())
                        if self.body.box.itemAt(i).widget() is not None][:6])

    def _place_grid(self) -> None:
        if self._grid is None:
            return
        for w in self._grid_cards:
            self._grid.removeWidget(w)
        perf, smart, hw = self._grid_cards
        if self.width() >= 1180:
            self._grid.addWidget(perf, 0, 0)
            self._grid.addWidget(smart, 0, 1)
            self._grid.addWidget(hw, 0, 2)
            self._grid.setColumnStretch(2, 2)
        else:
            self._grid.addWidget(perf, 0, 0)
            self._grid.addWidget(smart, 0, 1)
            self._grid.addWidget(hw, 1, 0, 1, 2)
            self._grid.setColumnStretch(2, 0)

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._place_grid()

    def _header(self, v: dict) -> QWidget:
        box = card(24, 10, horizontal=True)
        lay = box.layout()
        lay.setSpacing(20)
        lay.addWidget(BrandBadge(v["model"], v["cat"], v["cat_color"], 68), 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(8)
        title = QLabel(v["name"])
        title.setWordWrap(True)
        title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        title.setStyleSheet(f"color: {theme.TEXT}; font-size: {theme.TITLE}px; font-weight: 600; letter-spacing: -0.3px;")
        col.addWidget(title)
        pills = QHBoxLayout()
        pills.setSpacing(10)
        if v["params"]:
            pills.addWidget(label(f"{format_params(v['params'])} parameters", "muted", wrap=False))
        pills.addWidget(CategoryBadge(v["cat"], v["cat_label"], v["cat_color"]))
        verdict = v["verdict"]
        tier = TierPill(verdict["label"] if verdict["tier"] != "recommended" else "Recommended for this PC",
                        verdict["color"])
        tier.setToolTip(verdict["why"])
        if not fits_shown(v):
            tier.hide()
        pills.addWidget(tier)
        if v["active"]:
            pills.addWidget(label("Active • Core" if v["ready"] else "Loading…", None, wrap=False))
        pills.addStretch(1)
        col.addLayout(pills)
        m = v["model"]
        facts = [m.get("architecture") or "", f"{m['context_length'] // 1024}K trained context"
                 if isinstance(m.get("context_length"), int) and m["context_length"] >= 1024 else "",
                 f"licence {m['license']}" if m.get("license") else "",
                 f"{format_count(m.get('downloads'))} downloads" if m.get("downloads") else "",
                 f"updated {str(m.get('last_modified'))[:10]}" if m.get("last_modified") else "",
                 v["quant"] and f"{v['quant']} • {format_size(v['size'])}" if v["installed"] and v["size"] else ""]
        line = " • ".join(f for f in facts if f)
        if line:
            col.addWidget(label(line, "faint"))
        lay.addLayout(col, 1)
        if v["repo_id"]:
            hub = button("Hugging Face  ↗", "link",
                         lambda r=v["repo_id"]: QDesktopServices.openUrl(QUrl(f"https://huggingface.co/{r}")))
            hub.setToolTip("Open the model card in your browser")
            lay.addWidget(hub, 0, Qt.AlignmentFlag.AlignTop)
        return box

    def _performance(self, v: dict, animate: bool) -> QWidget:
        box = card(22, 8)
        box.setMinimumWidth(230)
        box.layout().addWidget(label("Performance", "section", wrap=False))
        g = Gauge(size=150)
        g.set(v["speed"], 80.0, "tok/s", v["verdict"]["color"] if v["speed"] else theme.FOCUS)
        if not animate:
            g.anim.track("grow").set(1.0)
        box.layout().addWidget(g, 0, Qt.AlignmentFlag.AlignHCenter)
        how = label(v["speed_how"], "faint")          # full width: a centred wrapped label gets clipped
        how.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        box.layout().addWidget(how)
        gpu = (v["verdict"].get("gpu") or "").replace("NVIDIA GeForce ", "")
        if v["speed"] and gpu:
            box.layout().addWidget(label(f"on {gpu}", "faint", wrap=False), 0, Qt.AlignmentFlag.AlignHCenter)
        if v["prompt"]:
            box.layout().addWidget(label(f"Prompt processing {v['prompt']:.0f} tok/s", "faint", wrap=False),
                                   0, Qt.AlignmentFlag.AlignHCenter)
        box.layout().addStretch(1)
        return box

    def _smartness(self, v: dict, animate: bool) -> QWidget:
        box = card(22, 8)
        box.setMinimumWidth(230)
        box.layout().addWidget(label("Smartness & reasoning", "section", wrap=False))
        b = v["bench"]
        g = Gauge(size=150)
        g.set(b["score"] if b else None, 100.0, "/ 100", theme.FOCUS)
        if not animate:
            g.anim.track("grow").set(1.0)
        box.layout().addWidget(g, 0, Qt.AlignmentFlag.AlignHCenter)
        if b:
            box.layout().addWidget(label(f"Logic {b.get('logic', 0)} • Math {b.get('math', 0)} • Code "
                                         f"{b.get('coding', 0)}", "muted", wrap=False), 0, Qt.AlignmentFlag.AlignHCenter)
            box.layout().addWidget(label(f"Arnold's quick check, {b.get('date', '')}: {b.get('right')}/{b.get('total')} "
                                         "right. A sanity check, not a leaderboard.", "faint"))
        else:
            text = ("Not checked yet. Press Benchmark model below: twelve short questions (math, coding, logic) "
                    "answered on this PC." if v["ready"] else
                    "Not checked yet: load this model, then press Benchmark model (twelve questions on this PC)."
                    if v["installed"] else "Measured after you download and load it (Benchmark model).")
            box.layout().addWidget(label(text, "faint"))
        box.layout().addStretch(1)
        return box

    def _hardware(self, v: dict, animate: bool) -> QWidget:
        verdict = v["verdict"]
        box = card(22, 12)
        box.setMinimumWidth(320)
        box.layout().addWidget(label("Hardware allocation & bottlenecks", "section", wrap=False))
        host = QLabel(f"Detected system: {hw_line(self.s.hardware)}")
        host.setWordWrap(True)
        host.setStyleSheet(f"background: {theme.RAISED}; border: 1px solid {theme.HAIRLINE_SOFT}; border-radius: {theme.R_CONTROL}px; "
                           f"padding: 10px 12px; color: {theme.TEXT_2}; font-size: 12px;")
        box.layout().addWidget(host)
        if verdict["need_gb"] is None:
            box.layout().addWidget(label("The size is unknown, so the memory needed cannot be estimated.", "muted"))
            return box
        total = verdict["vram_total_gb"]
        vram = MeterBar(f"{verdict['vram_gb']:.1f} GB / {total:.1f} GB VRAM" + (
            f" ({verdict['vram_gb'] / total * 100:.0f}% full)" if total else ""))
        color = verdict["color"] if verdict["tier"] in ("recommended", "full") else BLUE
        vram.set(verdict["vram_gb"] / total if total else 0, "", color, animate)
        box.layout().addWidget(vram)
        share = verdict["gpu_share"]
        box.layout().addWidget(label("100% GPU resident • optimal speed" if share >= 0.999 else
                                     f"{share * 100:.0f}% on the GPU" if share > 0 else "Runs from system RAM (CPU)",
                                     "muted", wrap=False))
        ram_total = verdict["ram_total_gb"] or 1
        spill = MeterBar(f"{verdict['ram_gb']:.1f} GB / {verdict['ram_total_gb']:.1f} GB system RAM" +
                         (" (no spillover)" if verdict["ram_gb"] <= 0 else " (offloaded)"))
        spill.set(verdict["ram_gb"] / ram_total, "", theme.WARN if verdict["ram_gb"] > 0 else theme.FAINT, animate)
        box.layout().addWidget(spill)
        how = f"≈{verdict['need_gb']:.1f} GB needed at your context size (weights + KV cache + buffers)"
        if v["estimated_at"]:
            how += f", estimated at {v['estimated_at']}"
        box.layout().addWidget(label(how, "faint"))
        return box

    def _abliterated(self, v: dict) -> QWidget:
        box = card(22, 10)
        top = QHBoxLayout()
        top.setSpacing(12)
        texts = QVBoxLayout()
        texts.setSpacing(4)
        pair = v["pair"]
        twin = v["model"].get("abliterated_id")
        if pair is not None:
            head, text = "Abliterated alternative available", (
                f"{'Standard' if v['abliterated'] else 'Abliterated (refusal-free)'} variant installed: "
                f"{display_name(pair)}. Switching reloads the core model.")
        elif v["abliterated"]:
            head, text = "Abliterated variant", ("This model is the abliterated (refusal-free) variant. The standard "
                                                 "model of the same family is not installed.")
        elif twin:
            head, text = "Abliterated alternative on the Hub", f"Uncensored / refusal-free variant: {twin}."
        else:
            head, text = "Abliterated alternative", ("No abliterated variant of this model is installed. Abliterated "
                                                     "models have the refusal behaviour removed from the weights; "
                                                     "they are separate downloads.")
        texts.addWidget(section_title(head))
        texts.addWidget(label(text, "faint"))
        top.addLayout(texts, 1)
        switch = Switch()
        switch.setChecked(v["abliterated"])
        switch.setEnabled(pair is not None)
        switch.setToolTip("Loads the other variant" if pair is not None else "Install the other variant first")
        switch.toggled.connect(lambda _on, p=pair: self._swap(p))
        top.addWidget(switch, 0, Qt.AlignmentFlag.AlignVCenter)
        box.layout().addLayout(top)
        if pair is None and not v["abliterated"]:
            if twin:
                box.layout().addWidget(button(f"See {twin.split('/')[-1]} →", "link",
                                              lambda t=twin: self.show_model({"id": t}, self.btn_back.text()[3:])),
                                       0, Qt.AlignmentFlag.AlignLeft)
            else:
                fam = fit.family_of(v["model"])
                box.layout().addWidget(button(f"Find “{fam} abliterated” on Hugging Face →", "link",
                                              lambda f=fam: self.find_on_hub.emit(f"{f} abliterated")),
                                       0, Qt.AlignmentFlag.AlignLeft)
        return box

    def _variants(self, v: dict) -> QWidget:
        box = card(22, 0)
        box.layout().addWidget(section_title("Quantization & file variants"))
        box.layout().addSpacing(12)
        if not v["repo_id"]:
            box.layout().addWidget(label("A local file without a Hugging Face repository: no other variants to "
                                         "compare.", "faint"))
            return box
        if self.details is None:
            box.layout().addWidget(label(self._repo_error or "Loading the repository's files from Hugging Face…",
                                         "error" if self._repo_error else "faint"))
            if not self._repo_error:
                box.layout().addSpacing(6)
                box.layout().addWidget(Skeleton("table", 6))          # where the files will be
            return box
        files = self.details.get("files") or []
        if not files:
            box.layout().addWidget(label("No single-file GGUF in this repository.", "faint"))
            return box
        hw = self.s.hardware
        ctx = int(self.s.config.get("reasoning.local.ctx_size", 8192) or 8192)
        best = recommend_file(files, None if hw is None else
                              int(max(0, (hw.best_gpu.vram_total_mb if hw.best_gpu else hw.ram_total_mb * 0.5)
                                      * 0.95 - 512) * 2**20 / 1.06))
        head = QHBoxLayout()
        for text, stretch in (("GGUF variant", 3), ("Size", 1), ("Status", 3), ("Speed", 1), ("", 2)):
            h = QLabel(text)
            h.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px;")
            head.addWidget(h, stretch)
        header = QWidget()
        header.setLayout(head)
        header.setStyleSheet(f"background: {theme.RAISED}; border-radius: 8px;")
        head.setContentsMargins(14, 8, 14, 8)
        box.layout().addWidget(header)
        files = sorted(files, key=lambda f: f.get("size") or 0)
        for f in files:
            box.layout().addWidget(self._variant_row(v, f, best is not None and f["path"] == best["path"], hw, ctx))
        notes = []
        skipped = self.details.get("skipped") or {}
        if skipped.get("split_parts"):
            notes.append(f"{skipped['split_parts']} split-model parts are not supported yet")
        if skipped.get("auxiliary"):
            notes.append(f"{skipped['auxiliary']} auxiliary files (vision projectors, imatrix) not listed")
        notes.append("speeds are estimates from GPU memory bandwidth")
        box.layout().addSpacing(8)
        text = "; ".join(notes)
        box.layout().addWidget(label(text[:1].upper() + text[1:] + ".", "faint"))
        return box

    def _variant_row(self, v: dict, f: dict, best: bool, hw, ctx: int) -> QWidget:
        item = {"size": f.get("size"), "quant": f.get("quant") or ""}
        verdict = fit.model_compatibility(item, hw, ctx, recommended=best)
        speed = None if v["cat"] == "image" else fit.estimate_speed(item, hw, ctx)
        row = QFrame()
        row.setObjectName("variantRow")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(14, 10, 14, 10)
        name = QLabel(f"{f.get('quant') or '?'}" + ("  (recommended)" if best else ""))
        name.setStyleSheet(f"color: {theme.TEXT}; font-size: 13px;")
        name.setToolTip(f["path"])
        cube = QLabel()
        cube.setPixmap(icons.icon("cube", verdict["color"], 16).pixmap(16, 16))
        left = QHBoxLayout()
        left.setSpacing(8)
        left.addWidget(cube)
        left.addWidget(name, 1)
        lay.addLayout(left, 3)
        lay.addWidget(label(format_size(f["size"]) if f.get("size") else f.get("size_text") or "?", "muted",
                            wrap=False), 1)
        suffix = STATUS_SUFFIX.get(verdict["tier"], "")
        status = TierPill(verdict["label"] + (f" • {suffix}" if suffix else ""), verdict["color"])
        status.setToolTip(verdict["why"])
        holder = QHBoxLayout()
        holder.addWidget(status)
        holder.addStretch(1)
        lay.addLayout(holder, 3)
        lay.addWidget(label("—" if speed is None else f"{speed:.0f} tok/s" if speed >= 1 else "< 1 tok/s", "muted",
                            wrap=False), 1)
        lay.addWidget(self._file_action(f, verdict), 2, Qt.AlignmentFlag.AlignRight)
        row.setStyleSheet(f"QFrame#variantRow {{ border: none; border-bottom: 1px solid {theme.HAIRLINE_SOFT}; }}")
        return row

    def _file_action(self, f: dict, verdict: dict) -> QWidget:
        d = self.details or {}
        rid, rev = d.get("id") or d.get("repo_id") or "", d.get("revision", "")
        existing = self.s.registry.find(rid, rev, f["path"]) if rid else None
        job = self.s.downloads.active_job_for(rid, rev, f["path"]) if rid else None
        if existing and not existing.get("missing"):
            b = button("In library", None, lambda e=existing: self.show_model(e, self.btn_back.text()[3:]))
        elif job is not None:
            b = button("Downloading…", None)
            b.setEnabled(False)
        elif d.get("gated"):
            b = button("Gated", None)
            b.setEnabled(False)
        elif verdict["tier"] == "beyond":
            b = button("Unavailable", None)
            b.setEnabled(False)
            b.setToolTip("Beyond this PC's memory")
        elif self.view["cat"] == "image":
            b = button("Download", None)
            b.setEnabled(False)
            b.setToolTip("Arnold can't run image models yet")
        else:
            b = button("↓  Download", "primary" if verdict["tier"] in ("recommended", "full") else None,
                       lambda: self._download(f))
        b.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        return b

    def _actions(self, v: dict) -> QWidget:
        row = QHBoxLayout()
        row.setSpacing(12)
        self.bench_button = None
        entry = _installed_entry(self.s, v["model"]) if not v["installed"] else None
        if v["installed"]:
            if v["ready"]:
                row.addWidget(button("Use in chat", "primary", self.use_in_chat.emit))
            elif v["active"]:
                busy = button("Loading…", None)
                busy.setEnabled(False)
                row.addWidget(busy)
            else:
                row.addWidget(button("Select as Core Model", "primary", lambda k=v["key"]: self._load(k)))
            self.bench_button = button("Stop check" if self.s.bench.running else "Benchmark model", None, self._bench)
            self.bench_button.setEnabled(v["ready"] or self.s.bench.running)
            self.bench_button.setToolTip("Twelve short questions on the loaded model: Smartness and measured speed"
                                         if v["ready"] else "Load the model first")
            row.addWidget(self.bench_button)
        elif entry is not None:
            row.addWidget(button("Open the downloaded file →", "primary",
                                 lambda e=entry: self.show_model(e, self.btn_back.text()[3:])))
        elif v["cat"] == "image":
            row.addWidget(label("Arnold can't run image models yet: open the model card to read more.", "faint"))
        row.addStretch(1)
        holder = QWidget()
        holder.setLayout(row)
        return holder

    def _engine(self, v: dict) -> QWidget:
        """Voice Engine and System 1 models: what Arnold would use the repository for, and the button."""
        frame = card(24, 10)
        lay = frame.layout()
        voice = v["cat"] == "voice"
        lay.addWidget(label("Voice Engine" if voice else "System 1 (Brainstem)", "subtitle"))
        rid = v["repo_id"]
        d = self.details or {}
        if voice:
            from ..voice.install import REPO_KEYS, ROLE_WORDS

            inst = getattr(self.s, "voice_installer", None)
            layout = d.get("voice") if d else None
            if not d:
                lay.addWidget(label(self._repo_error or "Reading the repository's files from Hugging Face…", "muted"))
                if not self._repo_error:
                    lay.addWidget(Skeleton("lines", 4))
            elif not layout:
                lay.addWidget(label("This repository is not in a format Arnold's Voice Engine reads: hearing needs a "
                                    "faster-whisper (CTranslate2) model, speech a Kokoro ONNX model.", "muted"))
            else:
                role = layout["role"]
                in_use = self.s.config.get(REPO_KEYS[role], "") == rid
                lay.addWidget(label(f"Arnold would use this for its {ROLE_WORDS[role]}. Download: "
                                    f"{format_size(layout.get('size'))}, pinned to commit "
                                    f"{str(d.get('revision', ''))[:10]}, every large file checked against the "
                                    "SHA-256 the Hub publishes. It runs on the CPU, so the GPU stays free for "
                                    "the Core Model.", "muted"))
                line = QHBoxLayout()
                line.setSpacing(12)
                if inst is not None and inst.busy and inst.repo == rid:
                    bar = QProgressBar()
                    bar.setRange(0, 1000)
                    bar.setValue(int(inst.fraction * 1000))
                    bar.setTextVisible(False)
                    bar.setFixedHeight(8)
                    self._voice_bar = bar
                    line.addWidget(label("Downloading…", "muted", wrap=False))
                    line.addWidget(bar, 1)
                    line.addWidget(button("Cancel", None, inst.cancel))
                elif in_use:
                    line.addWidget(Pill("In use", "ok"))
                    vs = getattr(self.s, "voice", None)
                    line.addWidget(label(vs.describe() if vs is not None else "",
                                         "faint", wrap=False))
                else:
                    text = "Use for hearing" if role == "stt" else "Use as Arnold's voice"
                    b = button(text, "primary", lambda r=rid, rev=d.get("revision", ""), lo=layout:
                               self._install_voice(r, rev, lo))
                    b.setEnabled(inst is not None and not inst.busy)
                    line.addWidget(b)
                line.addStretch(1)
                lay.addLayout(line)
        else:
            dec = self.s.decision
            if rid != dec.repo:
                lay.addWidget(label(f"Arnold's Brainstem runs the Laya decision model it was built for ({dec.repo}). "
                                    "Other decision checkpoints use different inputs, so this one is not supported.",
                                    "muted"))
            else:
                words = {"not_installed": "The decision runtime is not installed (scripts/setup_runtimes.py).",
                         "not_downloaded": "Not downloaded yet.", "downloading": "Downloading…",
                         "stopped": "Downloaded; stopped.", "starting": "Starting…", "ready": "Running."}
                lay.addWidget(label("System 1 picks routine browser steps in tens of milliseconds, so the Core Model "
                                    "only reasons about the hard ones. " + words.get(dec.state, dec.state or ""),
                                    "muted"))
                line = QHBoxLayout()
                if dec.state == "not_downloaded":
                    line.addWidget(button("Download", "primary", lambda: self._decision(dec.download)))
                elif dec.state == "stopped":
                    line.addWidget(button("Start System 1", "primary", lambda: self._decision(dec.start)))
                elif dec.state == "ready":
                    line.addWidget(Pill("In use", "ok"))
                    line.addWidget(button("Stop", None, dec.stop))
                line.addStretch(1)
                lay.addLayout(line)
        return frame

    def _install_voice(self, repo: str, revision: str, layout: dict) -> None:
        ok, message = self.s.voice_installer.install(repo, revision, layout)
        if not ok:
            QMessageBox.information(self, "Voice Engine", message)
        self.refresh()

    def _decision(self, action) -> None:
        result = action()
        if isinstance(result, tuple) and not result[0]:
            QMessageBox.information(self, "System 1", result[1])
        self.refresh()

    # -- actions ----------------------------------------------------------------------------------
    def _download(self, f: dict) -> None:
        d = self.details or {}
        job_id, message = self.s.downloads.request(d.get("id") or d.get("repo_id"), d.get("revision", ""), f["path"],
                                                   f.get("size"), f.get("sha256") or "", d.get("license", ""))
        if job_id is None:
            QMessageBox.information(self, "Download", message)
        self.refresh()

    def _load(self, key: str) -> None:
        ok, message = self.s.load_local_model(key)
        if not ok:
            QMessageBox.warning(self, "Load model", message)

    def _swap(self, pair: Optional[dict]) -> None:
        if pair is not None:
            self._load(pair["key"])
            self.model = dict(pair)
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


__all__ = ["ModelDetailPage", "ModelTile", "Switch", "hw_line", "model_view"]
