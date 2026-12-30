"""Models → Recommended for this PC: the Hub's best GGUF picks per category for this hardware.

Category tabs (All Picks, Conversational, Image Generation, Multi-Modal, Coder, Agentic) over a grid
of spotlight cards: emblem, repository, parameters and file, the magenta "Recommended for this PC"
pill, category, estimated speed, Strengths (from the model card's tags), Pros and Cons (facts about
this computer, ``models.showcase``). A click on a card is "More info"; its button downloads the
suggested file, loads it when it is already here, or (image models, which Arnold cannot run yet)
opens the model card. Nothing is shown that the Hub did not return.
"""
from __future__ import annotations

import html
from typing import Optional

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from ..models import fit, showcase
from ..models.hub import format_params, format_size
from . import palette, theme
from .brands import BrandBadge
from .kit import CategoryBadge, Segmented, TierPill, stagger_in
from .model_detail import hw_line, model_view
from .skeleton import Skeleton
from .widgets import ScrollColumn, as_text, button, label, text_label

TABS = [("all", "All Picks", "star", theme.FOCUS)] + [
    (k, text, CategoryBadge.ICONS[k], color) for k, (text, color) in fit.CATEGORIES.items()]
HEADINGS = {"conversational": "Conversational & Reasoning", "image": "Image Generation", "multimodal": "Multi-Modal",
            "coder": "Coder", "agentic": "Agentic", "voice": "Voice Engine (hearing and speech)",
            "decision": "System 1 (Brainstem decisions)"}


class SpotlightCard(QFrame):
    clicked = Signal(dict)

    def __init__(self, services, item: dict, on_action) -> None:
        super().__init__()
        self.item = item
        self.setObjectName("spotlight")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        v = model_view(services, item)
        kind = v["cat_color"]                          # the colour of its kind, a breath of it from the corner of its sign
        self.setStyleSheet(f"QFrame#spotlight {{ background: qradialgradient(cx:0, cy:0, radius:1.1, fx:0, fy:0, stop:0 {palette.tint(kind, 0.17)}, "
                           f"stop:0.5 {palette.tint(kind, 0.07)}, stop:1 {palette.tint(kind, 0.018)}); border: 1px solid {palette.tint(kind, 0.2, theme.HAIRLINE_SOFT)}; "
                           f"border-radius: {theme.R_CARD}px; }} QFrame#spotlight:hover {{ border-color: {palette.tint(kind, 0.36, theme.SELECTED_EDGE)}; }}")
        hw = services.hardware
        gpu = hw.best_gpu.name.replace("NVIDIA GeForce ", "") if hw is not None and hw.best_gpu else ""
        pros, cons = showcase.pros_cons(item, v["verdict"], v["speed"], gpu)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)
        head = text_label(HEADINGS.get(v["cat"], v["cat_label"]))
        head.setStyleSheet(f"color: {theme.TEXT}; font-size: 15px; font-weight: 600;")
        lay.addWidget(head)
        top = QHBoxLayout()
        top.setSpacing(16)
        top.addWidget(BrandBadge(item, v["cat"], v["cat_color"], 64), 0, Qt.AlignmentFlag.AlignTop)
        names = QVBoxLayout()
        names.setSpacing(4)
        name = text_label(item["id"])
        name.setWordWrap(True)
        name.setStyleSheet(f"color: {theme.TEXT}; font-size: 17px;")
        names.addWidget(name)
        sub = [f"{format_params(item['params'])} parameters" if item.get("params") else "",
               f"GGUF {item.get('quant')}" if item.get("quant") else "",
               format_size(item.get("file_size")) if item.get("file_size") else ""]
        names.addWidget(label(" • ".join(s for s in sub if s), "faint"))
        top.addLayout(names, 1)
        lay.addLayout(top)
        pills = QHBoxLayout()
        pills.setSpacing(8)
        verdict = v["verdict"]
        rec = TierPill("Recommended for this PC" if verdict["tier"] in ("recommended", "full") else verdict["label"],
                       fit.TIERS["recommended"][1] if verdict["tier"] in ("recommended", "full") else verdict["color"])
        rec.setToolTip(verdict["why"])
        pills.addWidget(rec)
        pills.addWidget(CategoryBadge(v["cat"], v["cat_label"], v["cat_color"]))
        speed = text_label(showcase.speed_text(item, v["speed"]) + (" (est.)" if v["speed"] else ""))
        speed.setStyleSheet(f"color: {theme.TEXT_2}; font-size: 12px;")
        speed.setToolTip(v["speed_how"])
        pills.addWidget(speed)
        pills.addStretch(1)
        lay.addLayout(pills)
        strengths = showcase.strengths(item)
        box = text_label(f"<b style='color:{theme.TEXT}'>Strengths:</b> " +
                     (html.escape(", ".join(strengths).capitalize()) if strengths else "the model card lists no tags to go on") +
                     f"<br><span style='color:{theme.FAINT}; font-size:11px'>from the model card's tags</span>")
        box.setWordWrap(True)
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setStyleSheet(f"background: {theme.RAISED}; border: 1px solid {theme.HAIRLINE_SOFT}; border-radius: {theme.R_CONTROL}px; "
                          f"padding: 10px 12px; color: {theme.TEXT_2}; font-size: 13px;")
        lay.addWidget(box)
        cols = QHBoxLayout()
        cols.setSpacing(18)
        for title, rows, mark, color in (("Pros", pros, "✓", theme.GOOD), ("Cons", cons, "✕", theme.BAD)):
            col = QVBoxLayout()
            col.setSpacing(6)
            t = text_label(title)
            t.setStyleSheet(f"color: {theme.MUTED}; font-size: {theme.SMALL}px;")
            col.addWidget(t)
            for r in rows or ["—"]:
                line = text_label(f"<span style='color:{color}'>{mark}</span>&nbsp; {html.escape(r)}" if r != "—" else "—")
                line.setWordWrap(True)
                line.setTextFormat(Qt.TextFormat.RichText)
                line.setStyleSheet(f"color: {theme.TEXT_2}; font-size: 13px;")
                col.addWidget(line)
            col.addStretch(1)
            cols.addLayout(col, 1)
        lay.addLayout(cols)
        lay.addStretch(1)
        foot = QHBoxLayout()
        more = button("More info  →", None, lambda: self.clicked.emit(item))
        foot.addWidget(more)
        foot.addStretch(1)
        if v["cat"] == "image":
            act = button("Open model card  ↗", None,
                         lambda: QDesktopServices.openUrl(QUrl(f"https://huggingface.co/{item['id']}")))
            act.setToolTip("Arnold can't run image models yet")
        elif v["on_disk"]:
            act = button("Load Model", "primary", lambda: on_action(item, "load"))
        else:
            act = button(f"↓  Download ({format_size(item.get('file_size'))})", "primary",
                         lambda: on_action(item, "download"))
        foot.addWidget(act)
        lay.addLayout(foot)
        for w in self.findChildren(QLabel):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit(self.item)
        super().mouseReleaseEvent(e)


class RecommendedPage(QWidget):
    back = Signal()
    open_model = Signal(dict)
    use_in_chat = Signal()
    find = Signal(str, set)            # Models → Discover with a query and model types picked

    def __init__(self, services) -> None:
        super().__init__()
        self.s = services
        self.cards: list[SpotlightCard] = []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(16)
        self.btn_back = QPushButton("←  Back to Discover")
        self.btn_back.setProperty("variant", "link")
        self.btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_back.clicked.connect(self.back.emit)
        outer.addWidget(self.btn_back, 0, Qt.AlignmentFlag.AlignLeft)
        title = text_label("Recommended for this PC")
        title.setStyleSheet(f"color: {theme.TEXT}; font-size: {theme.TITLE}px; font-weight: 600; letter-spacing: -0.3px;")
        outer.addWidget(title)
        self.sub = label("", "muted")
        outer.addWidget(self.sub)
        status = QHBoxLayout()
        self.status = label("", "faint")
        status.addWidget(self.status, 1)
        self.btn_check = button("Check again", "link", self.s.showcase.check)
        status.addWidget(self.btn_check)
        outer.addLayout(status)
        self.tabs = Segmented(TABS)
        self.tabs.changed.connect(lambda _k: self.render())
        outer.addWidget(self.tabs)
        self.scroll = ScrollColumn(spacing=20, margins=0)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.scroll.body.setStyleSheet("background: transparent;")
        outer.addWidget(self.scroll, 1)
        services.showcase.changed.connect(self.render)
        services.hardware_changed.connect(self.render)
        services.registry.changed.connect(self.render)

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        if (not self.s.showcase.items or self.s.showcase.stale()) and not self.s.showcase.busy:
            self.s.showcase.check()           # opened by the user: ask the Hub (never in the background)
        self.render(animate=True)

    def render(self, animate: bool = False) -> None:
        sc = self.s.showcase
        self.sub.setText(f"Hardware-optimized spotlight • Tailored for: {hw_line(self.s.hardware)}")
        if sc.busy:
            self.status.setText("Asking Hugging Face for the best picks for this PC…")
        elif sc.error:
            self.status.setText(sc.error + (f" Showing the picks from {sc.checked[:10]}." if sc.items else ""))
        elif sc.checked:
            self.status.setText(f"From Hugging Face, {sc.checked[:10]}: popular and trending GGUF models in each "
                                "category whose file fits this computer. Speeds are estimates.")
        else:
            self.status.setText("Not checked yet: needs the hardware probe and an internet connection.")
        self.btn_check.setEnabled(not sc.busy)
        self.scroll.clear()
        self.cards = []
        cat = self.tabs.current
        if cat in ("voice", "decision"):
            self.scroll.add(self._engine_tab(cat))     # not GGUF: what is in use, and where to find more
            return
        items = [i for i in showcase.pick_order(sc.items) if cat == "all" or i.get("category") == cat]
        holder = QWidget()
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(20)
        cols = 2 if self.width() >= 900 else 1
        for n, item in enumerate(items):
            c = SpotlightCard(self.s, item, self._act)
            c.clicked.connect(self.open_model.emit)
            grid.addWidget(c, n // cols, n % cols)
            self.cards.append(c)
        if items:
            self.scroll.add(holder)
        else:
            holder.deleteLater()
            if sc.busy:
                self.scroll.add(Skeleton("spotlights", 4))       # where the picks will be
                return
            text = ("No pick in this category fits this computer yet." if sc.items else
                    "No picks yet. They need an internet connection (Check again).")
            self.scroll.add(label(text, "muted"))
        if animate and self.isVisible():
            stagger_in(list(self.cards))

    def _engine_tab(self, cat: str) -> QWidget:
        from .kit import card, section_title

        box = card(24, 10)
        lay = box.layout()
        cfg = self.s.config
        if cat == "voice":
            lay.addWidget(section_title("Voice Engine (hearing and speech)"))
            lay.addWidget(label("Voice models run on the CPU in system RAM, so they fit any PC and leave the GPU to "
                                "the Core Model. Hearing uses faster-whisper (CTranslate2) models, speech Kokoro "
                                "ONNX models; smaller Whisper models answer faster, larger ones hear better.",
                                "muted"))
            voice = getattr(self.s, "voice", None)
            lay.addWidget(label(f"In use: hearing {cfg.get('voice.stt_repo', '') or 'Whisper small (pinned)'}, "
                                f"speech {cfg.get('voice.tts_repo', '') or 'Kokoro-82M (pinned)'}."
                                + (f" {voice.describe()}." if voice is not None else ""), "faint"))
            lay.addWidget(button("Browse Voice Engine models →", "primary", lambda: self.find.emit("", {"voice"})),
                          0, Qt.AlignmentFlag.AlignLeft)
        else:
            dec = self.s.decision
            lay.addWidget(section_title("System 1 (Brainstem decisions)"))
            lay.addWidget(label("A small decision model picks routine browser steps in tens of milliseconds, so the "
                                "Core Model only reasons about the hard ones. Arnold runs the Laya model it was "
                                "built for; with less than 3 GB of free GPU memory it runs on the CPU.", "muted"))
            lay.addWidget(label(f"In use: {dec.repo} ({(dec.state or 'stopped').replace('_', ' ')}).", "faint"))
            lay.addWidget(button("Open in Discover →", "primary", lambda: self.find.emit("", {"decision"})),
                          0, Qt.AlignmentFlag.AlignLeft)
        return box

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        if e.oldSize().width() > 0 and (e.oldSize().width() >= 900) != (e.size().width() >= 900):
            self.render()

    def _act(self, item: dict, action: str) -> None:
        if action == "load":
            entry = next((e for e in self.s.registry.entries() if e.get("repo_id") == item["id"]
                          and not e.get("missing")), None)
            if entry is None:
                return
            ok, message = self.s.load_local_model(entry["key"])
            if not ok:
                QMessageBox.warning(self, "Load model", as_text(message))
            else:
                self.use_in_chat.emit()
            return
        job_id, message = self.s.downloads.request(item["id"], item.get("revision", ""), item["file"],
                                                   item.get("file_size"), "", item.get("license", ""))
        if job_id is None:
            QMessageBox.information(self, "Download", as_text(message))
        else:
            QMessageBox.information(self, "Download", f"{item['file']} is downloading (Models → Downloads). "
                                                      "It joins My models when it is verified.")


__all__ = ["RecommendedPage", "SpotlightCard", "Optional"]
