"""Model Library: My models, Discover (Hugging Face), Downloaded (library + runtime), Downloads, and
two full pages over them: Recommended for this PC (by category) and More info (one model).

Everything shown comes from real sources: hub search results, repository
metadata pinned to a commit, the on-disk library, and the download manager.
If Hugging Face cannot be reached the page says so; it never substitutes
sample data. Browsing and downloading never change the chat backend.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QPlainTextEdit, QProgressBar, QSizePolicy, QSplitter, QStackedWidget,
                               QTabWidget, QVBoxLayout, QWidget)

from ..models import compat, fit
from ..models.downloads import ACTIVE_STATES, CANCELLED, COMPLETED, FAILED, QUEUED, RUNNING, VERIFYING
from ..models.hub import format_params, format_size, recommend_file  # noqa: F401 - recommend_file re-exported
from ..models.registry import display_name
from ..models.runtime import describe_placement
from . import icons, theme
from .forms import Group
from .kit import DISCOVER_GROUPS, FilterChips, FilterPopover, RecBanner, matches
from .model_deck import Card, ModelDeck, ViewSwitch
from .model_detail import ModelDetailPage, hw_line, model_view
from .lists import two_lines
from .model_library import LibraryView, count_text, filter_button
from .model_showcase import RecommendedPage
from .skeleton import Skeleton
from .widgets import (Card, Choice, OneLine, Pill, ScrollColumn, as_text, button, flow, format_duration, label, page_header, row)

SORTS = [("Sort: Most downloads", "downloads"), ("Sort: Most likes", "likes"),
         ("Sort: Recently updated", "lastModified"), ("Sort: Trending", "trendingScore")]
LEVEL_STATE = {"ok": "ok", "warn": "warn", "bad": "bad", "unknown": "idle"}


def _split_two_to_three(split: QSplitter) -> None:
    split.setChildrenCollapsible(False)
    split.setHandleWidth(20)
    split.setObjectName("gapSplit")          # a real gap between the list and the details (no glued scrollbar)
    split.setStretchFactor(0, 2)
    split.setStretchFactor(1, 3)
    split.setSizes([400, 600])  # initial proportion; sizes are rescaled to the real width


def _open_folder(path: str) -> None:
    folder = str(Path(path).parent)
    if sys.platform == "win32":
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    else:  # pragma: no cover
        subprocess.Popen(["xdg-open", folder])


def split_query(text: str) -> tuple[str, str]:
    """"bartowski/qwen3" searches publisher bartowski for "qwen3"; anything else is a plain search."""
    text = " ".join((text or "").split())
    if "/" in text and " " not in text.split("/", 1)[0]:
        author, rest = text.split("/", 1)
        return rest.strip(), author.strip()
    return text, ""


PLACEHOLDERS = {"gguf": "Search Hugging Face GGUF models (e.g. qwen3 instruct, llama 3.2, mistral)…",
                "voice": "Search voice models (e.g. faster-whisper, kokoro)…",
                "decision": "Search System 1 decision models for the Brainstem…"}


def search_kind(filters: dict) -> str:
    """What Discover asks the Hub for: Voice Engine or System 1 models when only that type is picked
    (they are not GGUF files), GGUF otherwise."""
    cats = set(filters.get("cat", ()))
    if cats and cats <= {"voice"}:
        return "voice"
    if cats and cats <= {"decision"}:
        return "decision"
    return "gguf"


class ModelsPage(QWidget):
    use_in_chat = Signal()

    def __init__(self, services) -> None:
        super().__init__()
        self.setObjectName("page")
        self.s = services
        self._results: list[dict] = []
        self._search_seq = 0
        self._searched_once = False
        self._awaited = False              # a search has no answer yet
        self._job_widgets: dict[str, dict] = {}
        self.filters: dict[str, set] = {"cat": set(), "tier": set(), "state": set(), "opt": {"chat"}}
        self._kind = "gguf"                # what the last search asked the Hub for (gguf, voice, decision)
        self._back_to = 0

        outer = QVBoxLayout(self)
        outer.setContentsMargins(*theme.PAGE)
        outer.setSpacing(0)
        self.stack = QStackedWidget()
        outer.addWidget(self.stack, 1)
        main = QWidget()
        box = QVBoxLayout(main)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)
        box.addWidget(page_header("Models", "Local models for reasoning, vision, and generation: discover them on "
                                            "Hugging Face and download them to run with llama.cpp."))
        self.hw_label = label("Detecting hardware…", "faint")
        box.addWidget(self.hw_label)
        self.tabs = QTabWidget()
        box.addWidget(self.tabs, 1)
        self.library_view = LibraryView(services)
        self.tabs.addTab(self.library_view, "My models")
        self.discover_page = self._build_discover()
        self.tabs.addTab(self.discover_page, "Discover")
        self.tabs.addTab(self._build_downloaded(), "Downloaded")
        self.tabs.addTab(self._build_downloads(), "Downloads")
        self.tabs.currentChanged.connect(self._on_tab)
        self.stack.addWidget(main)
        self.main = main
        self.showcase_page = RecommendedPage(services)
        self.stack.addWidget(self.showcase_page)
        self.detail = ModelDetailPage(services)
        self.stack.addWidget(self.detail)

        s = self.s
        s.hub.search_finished.connect(self._on_search)
        s.hub.busy_changed.connect(self._on_hub_busy)
        s.registry.changed.connect(self._refresh_library)
        s.registry.changed.connect(lambda: self._render_results(animate=False))
        s.downloads.job_added.connect(self._refresh_jobs)
        s.downloads.job_changed.connect(self._on_job_changed)
        s.runtime.state_changed.connect(lambda _s: self._refresh_runtime())
        s.runtime.log_line.connect(self._on_runtime_log)
        s.hardware_changed.connect(self._on_hardware)
        s.library_scan_finished.connect(self._on_scan_done)
        self._refresh_library()
        self._refresh_jobs()
        self._refresh_runtime()
        self.library_view.open_model.connect(lambda m: self.open_details(m, "Back to My models"))
        self.library_view.open_showcase.connect(self.open_showcase)
        self.showcase_page.back.connect(self.close_page)
        self.showcase_page.open_model.connect(lambda m: self.open_details(m, "Back to Recommended"))
        self.showcase_page.use_in_chat.connect(self.use_in_chat.emit)
        self.showcase_page.find.connect(self.find)
        self.detail.back.connect(self.close_page)
        self.detail.use_in_chat.connect(self.use_in_chat.emit)
        self.detail.find_on_hub.connect(self._search_from_detail)

    # -- the pages over the tabs -------------------------------------------------------------------
    def open_details(self, model: dict, back_text: str = "Back to Models") -> None:
        """More info of a library entry, a Hub result or a pick (a click anywhere on its tile)."""
        if self.stack.currentWidget() is not self.detail:
            self._back_to = self.stack.currentIndex()
        self.stack.setCurrentWidget(self.detail)
        self.detail.show_model(model, back_text)

    def open_showcase(self) -> None:
        self._back_to = 0
        self.showcase_page.btn_back.setText("←  Back to " + self.tabs.tabText(self.tabs.currentIndex()))
        self.stack.setCurrentWidget(self.showcase_page)

    def close_page(self) -> None:
        if self.stack.currentWidget() is self.detail and self._back_to == self.stack.indexOf(self.showcase_page):
            self.stack.setCurrentWidget(self.showcase_page)
            self._back_to = 0
            return
        self.stack.setCurrentWidget(self.main)

    def open_model(self, key: str) -> bool:
        """Overview's "More info →": the More info page of a library model."""
        entry = self.s.registry.get(key)
        if entry is None:
            return False
        self.tabs.setCurrentWidget(self.library_view)
        self.stack.setCurrentWidget(self.main)
        self.open_details(entry, "Back to My models")
        return True

    def show_tab(self, name: str) -> None:
        self.stack.setCurrentWidget(self.main)
        for i in range(self.tabs.count()):
            if self.tabs.tabText(i) == name:
                self.tabs.setCurrentIndex(i)

    def _search_from_detail(self, query: str) -> None:
        self.stack.setCurrentWidget(self.main)
        self.tabs.setCurrentWidget(self.discover_page)
        self.q.setText(query)
        self.search()

    # ======================================================================
    # Discover
    # ======================================================================
    def _build_discover(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 20, 0, 0)
        box.setSpacing(12)
        self.banner = RecBanner()
        self.banner.clicked.connect(self.open_showcase)
        box.addWidget(self.banner)
        self.q = QLineEdit()
        self.q.setPlaceholderText(PLACEHOLDERS["gguf"])
        self.q.setToolTip("Empty = the most popular. \"publisher/words\" searches one publisher.")
        self.q.addAction(icons.icon("search", theme.MUTED, 16), QLineEdit.ActionPosition.LeadingPosition)
        self.q.returnPressed.connect(self.search)
        box.addWidget(self.q)
        line = QHBoxLayout()
        line.setSpacing(8)
        self.chips = FilterChips()
        self.chips.removed.connect(self._remove_filter)
        self.chips.reset.connect(lambda: self.set_filters({}))
        self.chips.hide()
        line.addWidget(self.chips, 1)
        line.addStretch(0)
        self.btn_filter = filter_button()
        self.popover = FilterPopover(self, DISCOVER_GROUPS)
        self.popover.applied.connect(self.set_filters)
        self.btn_filter.clicked.connect(lambda: self.popover.open_at(self.btn_filter, self.filters))
        line.addWidget(self.btn_filter)
        self.sort = Choice()
        for text, value in SORTS:
            self.sort.addItem(text, value)
        self.sort.currentIndexChanged.connect(lambda _i: self.search() if self._searched_once else None)
        line.addWidget(self.sort)
        self.btn_search = button("Search", "primary", self.search)
        line.addWidget(self.btn_search)
        box.addLayout(line)
        self.search_status = label("", "muted")
        box.addWidget(self.search_status)
        self.results = ModelDeck(str(self.s.config.get("ui.models_view", "grid")))
        self.results.clicked.connect(lambda m: self.open_details(m, "Back to Discover"))
        self.switch = ViewSwitch(self.s.config, self.results)
        line.insertWidget(line.count() - 1, self.switch)
        self.waiting = ScrollColumn(spacing=8)               # placeholders where the results will be
        self.waiting.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.waiting.body.setStyleSheet("background: transparent;")
        self.found = QStackedWidget()
        self.found.addWidget(self.results)
        self.found.addWidget(self.waiting)
        box.addWidget(self.found, 1)
        return page

    @property
    def tiles(self) -> list[Card]:
        return self.results.cards

    def _wait(self, waiting: bool) -> None:
        """Placeholders while a search is under way, the cards afterwards."""
        self.waiting.clear()
        self._awaited = waiting
        if waiting:
            self.results.set_views([], animate=False)
            self.waiting.add(Skeleton("tiles", 7) if self.results.mode == "list" else Skeleton("cards", 12))
        self.found.setCurrentWidget(self.waiting if waiting else self.results)

    def set_filters(self, filters: dict) -> None:
        self.filters = {g: set(filters.get(g, set())) for g, _ in DISCOVER_GROUPS}
        shown = self.filters
        if search_kind(self.filters) != "gguf":        # Voice Engine / System 1: "Chat models only" does not apply
            shown = dict(self.filters, opt=self.filters["opt"] - {"chat"})   # (kept for the next chat search)
        self.btn_filter.setText(count_text(shown))
        self.chips.set_filters(shown)
        self.q.setPlaceholderText(PLACEHOLDERS[search_kind(self.filters)])
        if self._searched_once and search_kind(self.filters) != self._kind:
            self.search()                  # Voice Engine and System 1 models are not GGUF: ask the Hub again
        else:
            self._render_results(animate=False)

    def find(self, query: str, categories: set) -> None:
        """Open Discover with a model type picked and a search run (the "Find voice models" buttons)."""
        self.stack.setCurrentWidget(self.main)
        self.tabs.setCurrentWidget(self.discover_page)
        self.q.setText(query)
        self._searched_once = True
        self.set_filters(dict(self.filters, cat=set(categories), **({} if categories else {"opt": set()})))      # (a search model is no chat model)
        if search_kind(self.filters) == self._kind:
            self.search()

    def _remove_filter(self, group: str, value: str) -> None:
        f = {g: set(v) for g, v in self.filters.items()}
        f[group].discard(value)
        self.set_filters(f)

    def search(self) -> None:
        self._searched_once = True
        query, author = split_query(self.q.text())
        self._kind = search_kind(self.filters)
        self._search_seq = self.s.hub.search(query, author, self.sort.currentData(), limit=50, kind=self._kind)
        what = {"voice": "Voice Engine models", "decision": "System 1 decision models"}.get(self._kind, "GGUF models")
        self.search_status.setProperty("role", "muted")
        self.search_status.style().polish(self.search_status)
        self.search_status.setText(f"Searching Hugging Face for {what}…")
        self._wait(True)

    def _on_hub_busy(self, kind: str, busy: bool) -> None:
        if kind == "search":
            self.btn_search.setEnabled(True)

    def _on_search(self, seq: int, payload: dict) -> None:
        if seq != self._search_seq:
            return
        self._wait(False)
        if not payload.get("ok"):
            self._results = []
            self.search_status.setText(f"Search failed: {payload.get('message') or payload.get('error')} "
                                       "— nothing is shown instead of real results.")
            self.search_status.setProperty("role", "error")
            self.search_status.style().polish(self.search_status)
            return
        self.search_status.setProperty("role", "muted")
        self.search_status.style().polish(self.search_status)
        self._results = payload.get("results", [])
        self._render_results()

    def _visible_results(self) -> list[dict]:
        """Hub results as model views, filtered. "Chat models only" (a filter, on by default) leaves out
        the models that cannot chat, unless their type was picked on purpose."""
        out = []
        for r in self._results:
            v = model_view(self.s, r)
            level, _ = compat.assess(r.get("architecture", ""), r.get("has_chat_template") if r.get(
                "architecture") else None, r.get("pipeline_tag", ""))
            v["chat"] = level != "bad" and v["cat"] in fit.CHAT_CATEGORIES
            if matches(dict(v, installed=v["on_disk"]), self.filters):
                out.append(v)
        return out

    def _render_results(self, animate: bool = True) -> None:
        if self._awaited:                      # a search is under way: its own results come next
            return
        views = self._visible_results()
        self.results.set_views(views, animate=animate and self.isVisible())
        hidden = len(self._results) - len(views)
        why = "by filters (\u201cChat models only\u201d is one)" if "chat" in self.filters.get("opt", ()) else "by filters"
        text = f"{len(views)} models found" + (f" ({hidden} hidden {why})" if hidden else "")
        if not self._results:
            what = {"voice": "Voice Engine", "decision": "System 1"}.get(self._kind, "GGUF")
            text = f"No {what} models matched. Try a broader search." if self._searched_once else ""
        self.search_status.setText(text)


    # ======================================================================
    # Downloaded (library + runtime)
    # ======================================================================
    def _build_downloaded(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 20, 0, 0)
        box.setSpacing(16)
        self.rt_pill = Pill("", "idle")
        self.rt_text = label("", "muted")
        self.btn_unload = button("Unload model", None, self.s.unload_local_model)
        box.addLayout(row(label("Local runtime", "heading", wrap=False), self.rt_pill, self.rt_text, None,
                          self.btn_unload))
        split = QSplitter(Qt.Orientation.Horizontal)
        left = QWidget()
        lbox = QVBoxLayout(left)
        lbox.setContentsMargins(0, 0, 0, 0)
        self.library = QListWidget()
        self.library.currentItemChanged.connect(lambda *_: self._render_library_details())
        two_lines(self.library)          # rows wrap instead of widening the list (which starved the details)
        lbox.addWidget(self.library, 1)
        lbox.addLayout(flow(button("Rescan Hugging Face cache", None, self._rescan),
                            button("Add GGUF file…", None, self._add_file)))
        left.setMinimumWidth(300)
        split.addWidget(left)
        self.lib_details = ScrollColumn(spacing=12, margins=12)
        self.lib_details.setMinimumWidth(320)
        split.addWidget(self.lib_details)
        _split_two_to_three(split)
        box.addWidget(split, 1)
        self.rt_log = QPlainTextEdit()
        self.rt_log.setReadOnly(True)
        self.rt_log.setMaximumBlockCount(300)
        self.rt_log.setPlaceholderText("llama-server output appears here while a model loads or runs.")
        self.rt_log.setMaximumHeight(130)
        self.rt_log.hide()
        self.rt_log_toggle = QCheckBox("Show the runtime log")
        self.rt_log_toggle.toggled.connect(self.rt_log.setVisible)
        box.addWidget(self.rt_log_toggle)
        box.addWidget(self.rt_log)
        return page

    def _refresh_library(self) -> None:
        current = self.library.currentItem().data(Qt.ItemDataRole.UserRole) if self.library.currentItem() else None
        self.library.blockSignals(True)
        self.library.clear()
        loaded = self.s.runtime.model_key
        for e in self.s.registry.entries():
            state = ""
            if e["key"] == loaded and self.s.runtime.state in ("starting", "loading", "ready"):
                state = "  [loaded]" if self.s.runtime.state == "ready" else "  [loading…]"
            if e.get("missing"):
                state = "  [file missing]"
            line2 = " · ".join(x for x in [e.get("quant") or "", format_size(e.get("size")),
                                           format_params(e.get("parameters")) + " params" if e.get("parameters") else "",
                                           e.get("architecture") or "", e.get("repo_id") or "local file"] if x)
            item = QListWidgetItem(f"{display_name(e)}{state}\n{line2}")
            item.setData(Qt.ItemDataRole.UserRole, e["key"])
            self.library.addItem(item)
            if e["key"] == current:
                self.library.setCurrentItem(item)
        if self.library.currentItem() is None and self.library.count():
            self.library.setCurrentRow(0)
        self.library.blockSignals(False)
        self._render_library_details()

    def _render_library_details(self) -> None:
        self.lib_details.clear()
        item = self.library.currentItem()
        if item is None:
            self.lib_details.add(label("No local models yet. Download one from Discover, or rescan the Hugging Face "
                                       "cache if you downloaded models before.", "muted"))
            return
        e = self.s.registry.get(item.data(Qt.ItemDataRole.UserRole))
        if e is None:
            return
        rt = self.s.runtime
        self.lib_details.add(label(display_name(e), "subtitle", selectable=True))
        level, why = compat.assess(e.get("architecture") or "", e.get("has_chat_template"))
        self.lib_details.add(Pill({"ok": "Compatible", "warn": "Check notes", "bad": "Not a chat model"}.get(level, "?"),
                                  LEVEL_STATE.get(level, "idle")))
        self.lib_details.add(label(why, "muted"))
        ctx = int(self.s.config.get("reasoning.local.ctx_size", 8192))
        kv = compat.kv_cache_bytes(e.get("n_layers"), ctx, e.get("n_kv_heads"), e.get("head_dim_k"), e.get("head_dim_v"))
        hw = self.s.hardware
        gpu = hw.best_gpu if hw else None
        fit = compat.estimate_fit(e.get("size"), ctx, gpu.vram_free_mb if gpu else None,
                                  hw.ram_free_mb if hw else None, kv)
        card = Group()
        facts = [
            ("File", e.get("path", "")),
            ("Repository", f"{e.get('repo_id') or 'local file'}" + (f" @ {e['revision'][:12]}" if e.get("revision") else "")),
            ("Quantization", e.get("quant") or "?"),
            ("Download size", format_size(e.get("size"))),
            ("Parameters", f"{e['parameters']:,}" if e.get("parameters") else "?"),
            ("Layers / KV heads", f"{e.get('n_layers') or '?'} / {e.get('n_kv_heads') or '?'}"),
            ("Trained context", f"{e['context_length']:,} tokens" if e.get("context_length") else "?"),
            ("KV cache at your context", f"{kv / 2**20:,.0f} MiB at {ctx:,} tokens" if kv else "unknown"),
            ("Memory estimate", fit["text"]),
            ("Chat template", "present" if e.get("has_chat_template") else "missing"),
            ("Integrity", "SHA-256 verified at download" if e.get("verified") else
             ("found in Hugging Face cache (not re-verified)" if e.get("source") == "hf-cache" else "not verified")),
            ("Licence", e.get("license") or "see the model card"),
        ]
        for name, value in facts:
            card.add(name, OneLine(str(value), None) if name in ("File", "Repository") else label(str(value), selectable=True))
        self.lib_details.add(card)
        is_this = rt.model_key == e["key"]
        actions = flow()
        if is_this and rt.state in ("starting", "loading"):
            b = button("Loading…", None)
            b.setEnabled(False)
            actions.addWidget(b)
        elif is_this and rt.state == "ready":
            actions.addWidget(button("Use in chat", "primary", self.use_in_chat.emit))
            actions.addWidget(button("Unload", None, self.s.unload_local_model))
        else:
            load = button("Load", "primary", lambda k=e["key"]: self._load(k, False))
            load.setEnabled(not e.get("missing"))
            actions.addWidget(load)
            use = button("Load and use in chat", "accent", lambda k=e["key"]: self._load(k, True))
            use.setEnabled(not e.get("missing"))
            actions.addWidget(use)
        actions.addWidget(button("Show file", None, lambda p=e["path"]: _open_folder(p)))
        actions.addWidget(button("Remove from library", None, lambda k=e["key"]: self._remove(k, False)))
        actions.addWidget(button("Delete file", "danger", lambda k=e["key"]: self._remove(k, True)))
        holder = QWidget()
        holder.setLayout(actions)
        self.lib_details.add(holder)
        if is_this and rt.state == "failed":
            self.lib_details.add(label(f"Last load failed: {rt.error}", "error"))

    def _load(self, key: str, then_chat: bool) -> None:
        ok, message = self.s.load_local_model(key)
        if not ok:
            QMessageBox.warning(self, "Load model", as_text(message))
            return
        if then_chat:
            self.use_in_chat.emit()

    def _remove(self, key: str, delete_file: bool) -> None:
        e = self.s.registry.get(key)
        if e is None:
            return
        if self.s.runtime.model_key == key and self.s.runtime.state in ("starting", "loading", "ready"):
            QMessageBox.information(self, "Model in use", "Unload the model first.")
            return
        if delete_file:
            text = (f"Delete {e['path']} from disk ({format_size(e.get('size'))})?\n\nOnly this file is removed; "
                    "other files in the Hugging Face cache are not touched.")
            if QMessageBox.question(self, "Delete model file", as_text(text)) != QMessageBox.StandardButton.Yes:
                return
            try:
                Path(e["path"]).unlink(missing_ok=True)
            except OSError as exc:
                QMessageBox.warning(self, "Delete model file", as_text(f"Could not delete the file: {exc}"))
                return
        self.s.registry.remove(key)
        if self.s.config.get("reasoning.local.model_key") == key:
            self.s.config.set("reasoning.local.model_key", "")

    def _rescan(self) -> None:
        self.s.rescan_library()
        self.rt_text.setText("Scanning the Hugging Face cache…")

    def _on_scan_done(self, added: int) -> None:
        self._refresh_runtime()
        if added:
            self.rt_text.setText(f"Found {added} model file(s) in the Hugging Face cache.")

    def _add_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Add a GGUF model file", str(Path.home()), "GGUF models (*.gguf)")
        if not path:
            return
        try:
            self.s.registry.add(path=path, source="local-file")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Add model", as_text(f"This file cannot be used: {exc}"))

    def _refresh_runtime(self) -> None:
        rt = self.s.runtime
        name = display_name(rt.model) if rt.model else ""
        states = {"stopped": ("Not loaded", "idle"), "starting": ("Starting", "busy"), "loading": ("Loading", "busy"),
                  "ready": ("Ready", "ok"), "stopping": ("Unloading", "busy"), "failed": ("Failed", "bad")}
        text, state = states.get(rt.state, (rt.state, "idle"))
        self.rt_pill.set(text, state)
        if rt.state == "ready":
            extra = f"{name} · context {rt.n_ctx} · loaded in {rt.load_seconds}s"
            placement = describe_placement(rt.load_info)
            if placement:
                extra += f" · {placement}"
            self.rt_text.setText(extra)
        elif rt.state == "failed":
            self.rt_text.setText(rt.error)
        elif rt.state in ("starting", "loading"):
            self.rt_text.setText(f"Loading {name}…")
        else:
            self.rt_text.setText("No model loaded.")
        self.btn_unload.setEnabled(rt.state in ("starting", "loading", "ready"))
        self._refresh_library()

    def _on_runtime_log(self, line: str) -> None:
        self.rt_log.appendPlainText(line)

    # ======================================================================
    # Downloads
    # ======================================================================
    def _build_downloads(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 20, 0, 0)
        box.setSpacing(16)
        self.jobs_hint = label("No downloads yet. Pick a file in Discover.", "muted")
        box.addWidget(self.jobs_hint)
        self.jobs_col = ScrollColumn(spacing=12)
        box.addWidget(self.jobs_col, 1)
        box.addWidget(label("One download runs at a time; others wait in the queue. Cancel removes only the partial "
                            "file of that download. A retry starts the transfer again.", "faint"))
        return page

    def _refresh_jobs(self, *_args) -> None:
        self.jobs_col.clear()
        self._job_widgets.clear()
        jobs = list(reversed(self.s.downloads.jobs()))
        self.jobs_hint.setVisible(not jobs)
        for job in jobs:
            card = Card()
            title = label(f"{job.filename.rsplit('/', 1)[-1]}", "heading", selectable=True)
            sub = label(f"{job.repo_id} @ {job.revision[:12]}", "faint")
            bar = QProgressBar()
            bar.setRange(0, 1000)
            status = label("", "muted")
            btns = QHBoxLayout()
            cancel = button("Cancel", "danger", lambda j=job.id: self.s.downloads.cancel(j))
            retry = button("Retry", "primary", lambda j=job.id: self.s.downloads.retry(j))
            remove = button("Remove from list", None, lambda j=job.id: self.s.downloads.remove(j))
            for b in (cancel, retry, remove):
                btns.addWidget(b)
            btns.addStretch(1)
            card.box.addWidget(title)
            card.box.addWidget(sub)
            card.box.addWidget(bar)
            card.box.addWidget(status)
            card.box.addLayout(btns)
            self.jobs_col.add(card)
            self._job_widgets[job.id] = {"bar": bar, "status": status, "cancel": cancel, "retry": retry,
                                         "remove": remove}
            self._update_job(job.id)

    def _on_job_changed(self, job_id: str) -> None:
        if job_id not in self._job_widgets or self.s.downloads.job(job_id) is None:
            self._refresh_jobs()
        else:
            self._update_job(job_id)

    def _update_job(self, job_id: str) -> None:
        job = self.s.downloads.job(job_id)
        w = self._job_widgets.get(job_id)
        if job is None or w is None:
            return
        frac = job.fraction
        if job.state in (RUNNING, VERIFYING) and frac is None:
            w["bar"].setRange(0, 0)
        else:
            w["bar"].setRange(0, 1000)
            w["bar"].setValue(int((frac or (1.0 if job.state == COMPLETED else 0.0)) * 1000))
        total = format_size(job.expected_size) if job.expected_size else "unknown size"
        if job.state == RUNNING:
            text = (f"Downloading {format_size(job.downloaded)} of {total} · {format_size(job.rate)}/s · "
                    f"{format_duration(job.eta_seconds)} left" if job.rate else f"Downloading… {format_size(job.downloaded)} of {total}")
        elif job.state == VERIFYING:
            text = f"Verifying SHA-256… {format_size(job.checked)} of {total}"
        elif job.state == QUEUED:
            text = "Queued"
        elif job.state == COMPLETED:
            text = f"Completed · {total} · verified and added to your library"
        elif job.state == CANCELLED:
            text = "Cancelled · the partial file was removed"
        elif job.state == FAILED:
            text = f"Failed ({job.error_kind}): {job.error}"
        else:
            text = job.state
        w["status"].setText(text)
        w["cancel"].setVisible(job.state in ACTIVE_STATES)
        w["retry"].setVisible(job.state in (FAILED, CANCELLED))
        w["remove"].setVisible(job.state not in ACTIVE_STATES)

    # ======================================================================
    def _on_hardware(self) -> None:
        hw = self.s.hardware
        if hw is not None:
            self.hw_label.setText(hw_line(hw))
            gpu = hw.best_gpu
            self.banner.sub.setText(f"Hardware-optimized models based on your {gpu.vram_total_mb / 1024:.0f} GB VRAM "
                                    f"& {hw.ram_total_mb / 1024:.0f} GB RAM" if gpu else
                                    f"Models that run from your {hw.ram_total_mb / 1024:.0f} GB of RAM")
        self._render_library_details()

    def _on_tab(self, index: int) -> None:
        if self.tabs.widget(index) is self.discover_page and not self._searched_once:
            self.search()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().showEvent(event)
        if self.tabs.currentWidget() is self.discover_page and not self._searched_once:
            QTimer.singleShot(0, self.search)
