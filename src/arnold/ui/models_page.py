"""Model Library: My models (list + details drawer), Discover (Hugging Face), Downloaded (library +
runtime), Downloads.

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
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QHeaderView,
                               QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QProgressBar,
                               QPushButton, QSizePolicy, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget,
                               QVBoxLayout, QWidget)

from ..models import compat
from ..models.downloads import ACTIVE_STATES, CANCELLED, COMPLETED, FAILED, QUEUED, RUNNING, VERIFYING
from ..models.hub import format_count, format_params, format_size, recommend_file
from ..models.registry import display_name
from ..models.runtime import describe_placement
from .model_drawer import ModelDrawer
from .model_library import LibraryView
from .widgets import Card, Pill, ScrollColumn, button, clear_layout, format_duration, label, page_header, row

SORTS = [("Most downloads", "downloads"), ("Most likes", "likes"), ("Recently updated", "lastModified"),
         ("Trending", "trendingScore")]
SIZES = [("Any size", None, None), ("Up to 4B", 0, 4.5e9), ("4B – 9B", 4.5e9, 9.5e9), ("9B – 15B", 9.5e9, 15.5e9),
         ("15B – 35B", 15.5e9, 35.5e9), ("Over 35B", 35.5e9, None)]
SUGGESTIONS = ["qwen3 instruct", "llama 3.2 instruct", "gemma 3", "mistral instruct", "phi 4", "abliterated"]
LEVEL_STATE = {"ok": "ok", "warn": "warn", "bad": "bad", "unknown": "idle"}


def _wrap_list(widget: QListWidget) -> None:
    """Rows wrap to the list's width instead of widening it (which starved the details pane)."""
    widget.setWordWrap(True)
    widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    widget.setResizeMode(QListWidget.ResizeMode.Adjust)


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


def cell_button(widget: QWidget) -> QWidget:
    """A table cell holding a button at its natural size, centred with room around it (a bare
    cell widget is stretched to the whole row: tall rows made huge buttons)."""
    holder = QWidget()
    lay = QHBoxLayout(holder)
    lay.setContentsMargins(10, 6, 12, 6)
    lay.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)
    widget.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    return holder


class ModelsPage(QWidget):
    use_in_chat = Signal()

    def __init__(self, services) -> None:
        super().__init__()
        self.setObjectName("page")
        self.s = services
        self._results: list[dict] = []
        self._details: Optional[dict] = None
        self._search_seq = 0
        self._repo_seq = 0
        self._searched_once = False
        self._job_widgets: dict[str, dict] = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(32, 24, 32, 20)
        outer.setSpacing(12)
        outer.addWidget(page_header("Models", "Local models for reasoning, vision, and generation: find them on "
                                              "Hugging Face, download them, and run them with llama.cpp."))
        self.hw_label = label("Detecting hardware…", "faint")
        outer.addWidget(self.hw_label)
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)
        self.library_view = LibraryView(services)
        self.tabs.addTab(self.library_view, "My models")
        self.discover_page = self._build_discover()
        self.tabs.addTab(self.discover_page, "Discover")
        self.tabs.addTab(self._build_downloaded(), "Downloaded")
        self.tabs.addTab(self._build_downloads(), "Downloads")
        self.tabs.currentChanged.connect(self._on_tab)

        s = self.s
        s.hub.search_finished.connect(self._on_search)
        s.hub.repo_finished.connect(self._on_repo)
        s.hub.busy_changed.connect(self._on_hub_busy)
        s.registry.changed.connect(self._refresh_library)
        s.downloads.job_added.connect(self._refresh_jobs)
        s.downloads.job_changed.connect(self._on_job_changed)
        s.downloads.job_completed.connect(lambda *_: self._refresh_details_files())
        s.runtime.state_changed.connect(lambda _s: self._refresh_runtime())
        s.runtime.log_line.connect(self._on_runtime_log)
        s.hardware_changed.connect(self._on_hardware)
        s.library_scan_finished.connect(self._on_scan_done)
        self._refresh_library()
        self._refresh_jobs()
        self._refresh_runtime()
        self.drawer = ModelDrawer(self, services)
        self.library_view.open_model.connect(self.drawer.open_model)
        self.drawer.open_repo.connect(self._repo_from_drawer)
        self.drawer.find_on_hub.connect(self._search_from_drawer)
        self.drawer.use_in_chat.connect(self.use_in_chat.emit)

    # -- the details drawer -------------------------------------------------------------------------------
    def open_model(self, key: str) -> bool:
        """Overview's "More info →": show the drawer of a library model."""
        entry = self.s.registry.get(key)
        if entry is None:
            return False
        self.tabs.setCurrentWidget(self.library_view)
        self.drawer.open_model(entry)
        return True

    def show_tab(self, name: str) -> None:
        for i in range(self.tabs.count()):
            if self.tabs.tabText(i) == name:
                self.tabs.setCurrentIndex(i)

    def _repo_from_drawer(self, repo_id: str) -> None:
        self.drawer.close_drawer()
        self._searched_once = True
        self.tabs.setCurrentWidget(self.discover_page)
        self._open_repo(repo_id)

    def _search_from_drawer(self, query: str) -> None:
        self.drawer.close_drawer()
        self.tabs.setCurrentWidget(self.discover_page)
        self.q.setText(query)
        self.search()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "drawer"):
            self.drawer.relayout()

    # ======================================================================
    # Discover
    # ======================================================================
    def _build_discover(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(4, 20, 4, 4)
        box.setSpacing(16)
        self.q = QLineEdit()
        self.q.setPlaceholderText("Search GGUF models, e.g. \"qwen3 4b instruct\" (empty = most popular)")
        self.q.returnPressed.connect(self.search)
        self.author = QLineEdit()
        self.author.setPlaceholderText("Publisher (optional)")
        self.author.setMaximumWidth(150)
        self.q.setMinimumWidth(200)
        self.author.returnPressed.connect(self.search)
        self.sort = QComboBox()
        for text, value in SORTS:
            self.sort.addItem(text, value)
        self.size = QComboBox()
        for text, lo, hi in SIZES:
            self.size.addItem(text, (lo, hi))
        self.size.currentIndexChanged.connect(lambda _i: self._render_results())
        self.only_chat = QCheckBox("Chat-capable only")
        self.only_chat.setChecked(True)
        self.only_chat.toggled.connect(lambda _c: self._render_results())
        self.btn_search = button("Search", "primary", self.search)
        box.addWidget(self._build_recommended())
        box.addLayout(row(self.q, self.author, self.sort, self.size, self.only_chat, self.btn_search))
        chips = QHBoxLayout()
        chips.setSpacing(6)
        chips.addWidget(label("Try:", "faint", wrap=False))
        for text in SUGGESTIONS:
            chip = button(text, "link", lambda t=text: (self.q.setText(t), self.search()))
            chips.addWidget(chip)
        chips.addStretch(1)
        box.addLayout(chips)
        self.search_status = label("", "muted")
        box.addWidget(self.search_status)

        split = QSplitter(Qt.Orientation.Horizontal)
        self.results = QListWidget()
        self.results.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.results.currentItemChanged.connect(self._on_result_selected)
        self.results.setMinimumWidth(320)
        _wrap_list(self.results)
        split.addWidget(self.results)
        self.details = ScrollColumn(spacing=12, margins=12)
        self.details.setMinimumWidth(320)
        split.addWidget(self.details)
        _split_two_to_three(split)
        box.addWidget(split, 1)
        self._show_details_placeholder("Select a model to see its files, licence and compatibility.")
        return page

    def _build_recommended(self) -> QWidget:
        card = Card(margins=20, spacing=12)
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(label("Recommended for this PC", "section", wrap=False))
        self.rec_status = label("", "faint", wrap=False)
        head.addWidget(self.rec_status, 1)
        self.btn_recheck = button("Check again", "link", lambda: self.s.recommender.check(manual=True),
                                  "Ask Hugging Face again (popular and trending GGUF chat models)")
        head.addWidget(self.btn_recheck)
        card.box.addLayout(head)
        self.rec_row = QHBoxLayout()
        self.rec_row.setSpacing(16)
        card.box.addLayout(self.rec_row)
        self.s.recommender.changed.connect(self._render_recommended)
        self._render_recommended()
        return card

    def _render_recommended(self) -> None:
        rec = self.s.recommender
        clear_layout(self.rec_row)
        items = rec.items
        if rec.busy:
            self.rec_status.setText("Checking Hugging Face…")
        elif rec.error:
            self.rec_status.setText(rec.error + (f" Last result: {rec.checked[:10]}." if items else ""))
        elif rec.checked:
            self.rec_status.setText(f"From Hugging Face, {rec.checked[:10]} · re-checked when the hardware "
                                    "changes or weekly")
        else:
            self.rec_status.setText("Not checked yet: needs the hardware probe and an internet connection.")
        self.btn_recheck.setEnabled(not rec.busy)
        for item in items[:3]:
            tile = QPushButton()
            tile.setObjectName("recTile")
            tile.setCursor(Qt.CursorShape.PointingHandCursor)
            tile.setToolTip(f"{item['id']}\n{item.get('file', '')}\nClick to see its files")
            tile.setMinimumHeight(64)
            tile.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            lay = QVBoxLayout(tile)
            lay.setContentsMargins(12, 8, 12, 8)
            lay.setSpacing(2)
            name = label(item["id"].split("/")[-1], None, wrap=False)
            name.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            why = label(f"{item.get('quant', '')} · {item.get('why', '')}", "faint", wrap=True)
            why.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            lay.addWidget(name)
            lay.addWidget(why)
            tile.clicked.connect(lambda _c=False, rid=item["id"]: self._open_repo(rid))
            self.rec_row.addWidget(tile, 1)
        if not items:
            self.rec_row.addWidget(label("No recommendation yet.", "muted"))

    def _open_repo(self, repo_id: str) -> None:
        self._repo_seq = self.s.hub.repo(repo_id)
        self._show_details_placeholder(f"Loading {repo_id}…")

    def search(self) -> None:
        self._searched_once = True
        self._search_seq = self.s.hub.search(self.q.text().strip(), self.author.text().strip(),
                                             self.sort.currentData(), limit=50)
        self.search_status.setText("Searching Hugging Face…")

    def _on_hub_busy(self, kind: str, busy: bool) -> None:
        if kind == "search":
            self.btn_search.setEnabled(True)

    def _on_search(self, seq: int, payload: dict) -> None:
        if seq != self._search_seq:
            return
        if not payload.get("ok"):
            self._results = []
            self.results.clear()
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
        lo, hi = self.size.currentData()
        items = []
        for r in self._results:
            params = r.get("params")
            if lo is not None or hi is not None:
                if not params:
                    continue
                if lo is not None and params < lo:
                    continue
                if hi is not None and params >= hi:
                    continue
            if self.only_chat.isChecked():
                level, _ = compat.assess(r.get("architecture", ""), r.get("has_chat_template") if r.get(
                    "architecture") else None, r.get("pipeline_tag", ""))
                if level == "bad":
                    continue
            items.append(r)
        return items

    def _render_results(self) -> None:
        self.results.clear()
        items = self._visible_results()
        for r in items:
            level, _why = compat.assess(r.get("architecture", ""), r.get("has_chat_template") if r.get(
                "architecture") else None, r.get("pipeline_tag", ""))
            mark = {"ok": "✓", "warn": "!", "bad": "✕"}.get(level, "?")
            line2 = " · ".join(x for x in [
                format_params(r.get("params")) + " params" if r.get("params") else "",
                r.get("architecture", ""), r.get("license", ""),
                f"↓ {format_count(r.get('downloads'))}", f"♥ {format_count(r.get('likes'))}",
                r.get("last_modified", "")] if x)
            item = QListWidgetItem(f"{mark}  {r['id']}\n     {line2}")
            item.setData(Qt.ItemDataRole.UserRole, r["id"])
            item.setToolTip(_why)
            self.results.addItem(item)
        hidden = len(self._results) - len(items)
        text = f"{len(items)} models" + (f" ({hidden} hidden by filters)" if hidden else "")
        if not self._results:
            text = "No GGUF models matched. Try a broader search."
        self.search_status.setText(text)

    def _on_result_selected(self, current: Optional[QListWidgetItem], _prev=None) -> None:
        if current is None:
            return
        repo_id = current.data(Qt.ItemDataRole.UserRole)
        self._repo_seq = self.s.hub.repo(repo_id)
        self._show_details_placeholder(f"Loading {repo_id}…")

    def _show_details_placeholder(self, text: str) -> None:
        self.details.clear()
        self.details.add(label(text, "muted"))

    def _on_repo(self, seq: int, payload: dict) -> None:
        if seq != self._repo_seq:
            return
        if not payload.get("ok"):
            self._details = None
            self._show_details_placeholder(f"Could not load the repository: {payload.get('message') or payload.get('error')}")
            return
        self._details = payload
        self._render_details()

    def _render_details(self) -> None:
        d = self._details
        if not d:
            return
        self.details.clear()
        title = label(d["id"], "subtitle", selectable=True)
        self.details.add(title)
        level, why = compat.assess(d.get("architecture", ""), d.get("has_chat_template") if d.get("architecture") else None,
                                   d.get("pipeline_tag", ""))
        pill = Pill({"ok": "Compatible", "warn": "Check notes", "bad": "Not usable for chat"}.get(level, "Unknown"),
                    LEVEL_STATE.get(level, "idle"))
        self.details.add(pill)
        self.details.add(label(why, "muted"))
        facts = [
            ("Parameters", format_params(d.get("params")) if d.get("params") else "not published"),
            ("Architecture", d.get("architecture") or "not published"),
            ("Trained context", f"{d['context_length']:,} tokens" if d.get("context_length") else "not published"),
            ("Licence", d.get("license") or "not stated — check the model card before use"),
            ("Base model", ", ".join(d.get("base_models") or []) or "-"),
            ("Pinned revision", (d.get("revision") or "")[:12]),
            ("Downloads / likes", f"{format_count(d.get('downloads'))} / {format_count(d.get('likes'))}"),
        ]
        if d.get("gated"):
            facts.append(("Access", "gated — requires a Hugging Face account; Arnold only downloads public files"))
        card = Card()
        for name, value in facts:
            card.box.addLayout(row(label(f"{name}:", "muted", wrap=False), label(value, selectable=True), None))
        self.details.add(card)
        self.details.add(label("Files (single-file GGUF). Download size ≠ parameter count ≠ memory use; the memory "
                               "column estimates what loading needs at your context size.", "faint"))
        self.files_table = QTableWidget(0, 5)
        self.files_table.setHorizontalHeaderLabels(["Quantization", "Download size", "Est. memory", "File", ""])
        self.files_table.verticalHeader().setVisible(False)
        self.files_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.files_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        header = self.files_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.details.add(self.files_table)
        self._refresh_details_files()
        skipped = d.get("skipped") or {}
        notes = []
        if skipped.get("split_parts"):
            notes.append(f"{skipped['split_parts']} split-model parts are not supported yet")
        if skipped.get("auxiliary"):
            notes.append(f"{skipped['auxiliary']} auxiliary files (vision projectors, imatrix) hidden")
        if notes:
            self.details.add(label("; ".join(notes) + ".", "faint"))
        self.details.add(label(d.get("disclaimer", ""), "faint"))

    def _refresh_details_files(self) -> None:
        d = self._details
        table = getattr(self, "files_table", None)
        if not d or table is None:
            return
        try:
            table.rowCount()
        except RuntimeError:  # deleted with the previous details view
            return
        files = d.get("files") or []
        hw = self.s.hardware
        gpu = hw.best_gpu if hw else None
        ctx = int(self.s.config.get("reasoning.local.ctx_size", 8192))
        best = recommend_file(files, (gpu.vram_total_mb * 2**20 * 0.8) if gpu else None)
        table.setRowCount(len(files))
        for i, f in enumerate(files):
            quant = f.get("quant") or "?"
            if best is not None and f["path"] == best["path"]:
                quant += "  (suggested)"
            table.setItem(i, 0, QTableWidgetItem(quant))
            table.setItem(i, 1, QTableWidgetItem(f.get("size_text", "?")))
            fit = compat.estimate_fit(f.get("size"), ctx, gpu.vram_free_mb if gpu else None,
                                      hw.ram_free_mb if hw else None)
            fit_item = QTableWidgetItem(fit["text"])
            fit_item.setToolTip("Estimate: weights + KV cache for the configured context + buffers.")
            table.setItem(i, 2, fit_item)
            table.setItem(i, 3, QTableWidgetItem(f["path"]))
            table.setCellWidget(i, 4, cell_button(self._file_action(d, f)))
        table.resizeRowsToContents()
        table.setMinimumHeight(min(420, 34 + 32 * max(1, len(files))))

    def _file_action(self, d: dict, f: dict) -> QWidget:
        rev = d.get("revision", "")
        existing = self.s.registry.find(d["id"], rev, f["path"])
        job = self.s.downloads.active_job_for(d["id"], rev, f["path"])
        if existing and not existing.get("missing"):
            return button("In library", None, lambda: self.tabs.setCurrentIndex(1))
        if job is not None:
            return button("Downloading…", None, lambda: self.tabs.setCurrentIndex(2))
        if d.get("gated"):
            b = button("Gated", None)
            b.setEnabled(False)
            return b
        return button("Download", "primary", lambda: self._download(d, f))

    def _download(self, d: dict, f: dict) -> None:
        job_id, message = self.s.downloads.request(d["id"], d.get("revision", ""), f["path"], f.get("size"),
                                                   f.get("sha256") or "", d.get("license", ""))
        if job_id is None:
            QMessageBox.information(self, "Download", message)
        self._refresh_details_files()

    # ======================================================================
    # Downloaded (library + runtime)
    # ======================================================================
    def _build_downloaded(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(4, 20, 4, 4)
        box.setSpacing(16)
        self.rt_pill = Pill("", "idle")
        self.rt_text = label("", "muted")
        self.btn_unload = button("Unload model", None, self.s.unload_local_model)
        box.addLayout(row(label("Local runtime:", "subtitle", wrap=False), self.rt_pill, self.rt_text, None,
                          self.btn_unload))
        split = QSplitter(Qt.Orientation.Horizontal)
        left = QWidget()
        lbox = QVBoxLayout(left)
        lbox.setContentsMargins(0, 0, 0, 0)
        self.library = QListWidget()
        self.library.currentItemChanged.connect(lambda *_: self._render_library_details())
        _wrap_list(self.library)
        lbox.addWidget(self.library, 1)
        lbox.addLayout(row(button("Rescan Hugging Face cache", None, self._rescan),
                           button("Add GGUF file…", None, self._add_file), None))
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
        box.addWidget(label("Runtime log", "faint"))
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
            item = QListWidgetItem(f"{display_name(e)}{state}\n     {line2}")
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
        card = Card()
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
            card.box.addLayout(row(label(f"{name}:", "muted", wrap=False), label(str(value), selectable=True), None))
        self.lib_details.add(card)
        is_this = rt.model_key == e["key"]
        actions = QHBoxLayout()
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
        actions.addStretch(1)
        actions.addWidget(button("Show file", "link", lambda p=e["path"]: _open_folder(p)))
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
            QMessageBox.warning(self, "Load model", message)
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
            if QMessageBox.question(self, "Delete model file", text) != QMessageBox.StandardButton.Yes:
                return
            try:
                Path(e["path"]).unlink(missing_ok=True)
            except OSError as exc:
                QMessageBox.warning(self, "Delete model file", f"Could not delete the file: {exc}")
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
            QMessageBox.warning(self, "Add model", f"This file cannot be used: {exc}")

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
        box.setContentsMargins(4, 20, 4, 4)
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
            title = label(f"{job.filename.rsplit('/', 1)[-1]}", "subtitle", selectable=True)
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
        if self._details:
            QTimer.singleShot(0, self._refresh_details_files)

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
            self.hw_label.setText("This computer: " + hw.summary())
        if self._details:
            self._refresh_details_files()
        self._render_library_details()

    def _on_tab(self, index: int) -> None:
        if self.tabs.widget(index) is self.discover_page and not self._searched_once:
            self.search()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().showEvent(event)
        if self.tabs.currentWidget() is self.discover_page and not self._searched_once:
            QTimer.singleShot(0, self.search)
