"""Settings: every option lives in the one ConfigStore; secrets go to the OS credential store.

Sections: General · Reasoning (local runtime + API profiles) · Decision model ·
Browser · Downloads & storage · Identity & privacy · Diagnostics.
"""
from __future__ import annotations

import json
import platform
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QUrl, Qt, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog,
                               QGraphicsDropShadowEffect, QGroupBox,
                               QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QProgressBar, QSlider, QSpinBox, QStackedWidget, QVBoxLayout, QWidget)

from ..core import net
from ..core.logsetup import redact
from ..core.paths import data_dir, logs_dir, playwright_chromium, runtimes_dir, venv_python
from ..core.qtlife import retire
from ..llm.endpoints import DEFAULT_API_CONTEXT, GOOGLE_CONTEXT, PROVIDERS, chat_models, models_endpoint, validate_api_base_url
from ..models.registry import default_hf_cache, display_name
from ..models.runtime import resolve_server
from ..visual import sources
from .forms import Group, SwitchRow
from .skeleton import Skeleton
from .widgets import Choice, OneLine, Pill, ScrollColumn, as_text, button, flow, label, row

SECTIONS = ["General", "Performance", "Voice & appearance", "Reasoning", "Web search", "Decision model", "Browser",
            "Downloads & storage", "Identity & privacy", "Diagnostics"]


def _group(title: str) -> tuple[Group, Group]:
    """A titled group, and the thing rows are added to (itself)."""
    box = Group(title)
    return box, box


def _open_folder(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


class SettingsPage(QWidget):
    navigate = Signal(dict)          # a notice-style target (main window: open_target)

    def __init__(self, services) -> None:
        super().__init__()
        self.setObjectName("page")
        self.s = services
        self.cfg = services.config
        self._nam = QNetworkAccessManager(self)
        self._watchers: dict[str, list] = {}   # config key -> reload callbacks of bound widgets
        self._anchors: dict[str, tuple[str, QGroupBox]] = {}   # setting id -> (section, its group): deep links
        self._attention: Optional[QGroupBox] = None
        self.cfg.subscribe(self._on_config_changed)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(20, 28, 32, 0)
        outer.setSpacing(28)
        self.nav = QListWidget()
        self.nav.setObjectName("sectionNav")
        self.nav.setFixedWidth(196)
        for name in SECTIONS:
            self.nav.addItem(QListWidgetItem(name))
        self.stack = QStackedWidget()
        left = QVBoxLayout()
        left.setSpacing(8)
        caption = label("Settings", "title", wrap=False)      # as large as the name of any other page: it is this page's
        caption.setContentsMargins(12, 0, 0, 6)
        left.addWidget(caption)
        left.addWidget(self.nav, 1)
        outer.addLayout(left)
        outer.addWidget(self.stack, 1)
        for build in (self._general, self._performance, self._voice, self._reasoning, self._search, self._decision, self._browser,
                      self._storage, self._identity, self._diagnostics):
            page = ScrollColumn(spacing=12)
            page.body.setMaximumWidth(860)   # a name and its control stay close on a wide window
            build(page)
            page.box.insertSpacing(page.box.count() - 1, 28)
            self.stack.addWidget(page)
        self.nav.currentRowChanged.connect(self._on_section)
        self.nav.setCurrentRow(0)

    def show_section(self, name: str) -> None:
        if name in SECTIONS:
            self.nav.setCurrentRow(SECTIONS.index(name))

    def highlight(self, setting: str = "", section: str = "") -> bool:
        """A deep link from a notice: open the section and outline the setting's card in amber with
        "Needs adjustment" until the user scrolls on or 10 s pass."""
        target = self._anchors.get(setting)
        if target is None and not section:
            return False
        section = target[0] if target else section
        self.show_section(section)
        self._clear_attention()
        if target is None:
            return True
        box = target[1]
        box.setProperty("attention", "true")
        box.setProperty("plainTitle", box.title())
        box.setTitle(f"{box.title()}  ·  Needs adjustment")
        box.style().unpolish(box)
        box.style().polish(box)
        glow = QGraphicsDropShadowEffect(box)          # the glowing ring around the setting to fix
        glow.setColor(QColor(251, 191, 36, 150))
        glow.setBlurRadius(30)
        glow.setOffset(0, 0)
        box.setGraphicsEffect(glow)
        self._attention = box
        page = self.stack.currentWidget()
        if isinstance(page, ScrollColumn):
            page.ensureWidgetVisible(box, 0, 24)
        from PySide6.QtCore import QTimer
        QTimer.singleShot(10000, box, lambda b=box: self._clear_attention(b))
        return True

    def _clear_attention(self, only: Optional[QGroupBox] = None) -> None:
        box = self._attention
        if box is None or (only is not None and only is not box):
            return
        self._attention = None
        try:
            box.setGraphicsEffect(None)
            box.setProperty("attention", "false")
            box.setTitle(box.property("plainTitle") or box.title())
            box.style().unpolish(box)
            box.style().polish(box)
        except RuntimeError:
            pass

    def _on_section(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        if 0 <= index < len(SECTIONS) and SECTIONS[index] == "Diagnostics":
            self._refresh_diagnostics()  # always show the current state, not the state at start-up

    # -- helpers ------------------------------------------------------------------------
    # Bound widgets write their key and also follow it: a change made elsewhere (Chat, the
    # Browser page, Start on this page) is shown here instead of a stale value.
    def _on_config_changed(self, key: str) -> None:
        for reload in self._watchers.get(key, []):
            reload()

    def _bind(self, widget, key: str, load) -> None:
        def reload() -> None:
            widget.blockSignals(True)
            try:
                load()
            finally:
                widget.blockSignals(False)

        reload()
        self._watchers.setdefault(key, []).append(reload)

    def _bind_check(self, box: QCheckBox, key: str) -> QCheckBox:
        self._bind(box, key, lambda: box.setChecked(bool(self.cfg.get(key))))
        box.toggled.connect(lambda v: self.cfg.set(key, bool(v)))
        return box

    def _bind_spin(self, spin, key: str):
        self._bind(spin, key, lambda: spin.setValue(self.cfg.get(key)))
        spin.valueChanged.connect(lambda v: self.cfg.set(key, v))
        return spin

    def _bind_combo(self, combo: QComboBox, key: str, items: list[tuple[str, str]]) -> QComboBox:
        for value, text in items:
            combo.addItem(text, value)
        self._bind(combo, key, lambda: combo.setCurrentIndex(max(0, combo.findData(self.cfg.get(key)))))
        combo.currentIndexChanged.connect(lambda _i: self.cfg.set(key, combo.currentData()))
        return combo

    # -- General ---------------------------------------------------------------------------
    def _general(self, page: ScrollColumn) -> None:
        page.add(label("General", "title"))
        box, form = _group("Start-up and window")
        start = self._bind_combo(Choice(), "general.startup_page",
                                 [("chat", "Home (Arnold)"), ("overview", "Overview"), ("models", "Models"),
                                  ("browser", "Browser")])
        form.addRow("Open on start", start)
        form.addRow("", self._bind_check(SwitchRow("Remember window size and position"), "general.remember_window"))
        form.addRow("", self._bind_check(SwitchRow("Load the last local model at start-up"),
                                         "general.autoload_model"))
        form.addRow("", self._bind_check(SwitchRow("Arnold says hello when it opens"), "general.greet_on_start"))
        gap = QSpinBox()
        gap.setRange(1, 24 * 60)
        gap.setSuffix(" min")
        form.addRow("New conversation after", self._bind_spin(gap, "general.new_chat_after_min"))
        page.add(box)
        box, form = _group("Where Arnold keeps its data")
        form.addRow("Data folder", row(OneLine(str(data_dir())),
                                       button("Open", None, lambda: _open_folder(data_dir()))))
        cap = QSpinBox()
        cap.setRange(1, 1000)
        cap.setSuffix(" GB")
        form.addRow("", self._bind_check(SwitchRow("Go over finished chats while I am away: what they were about, what stayed open, facts about me, a diary"), "memory.keeper"))
        form.addRow("Brain size limit", self._bind_spin(cap, "memory.brain_max_gb"))
        form.addRow("", label("The .Brain folder keeps up to this much. Near the limit Arnold forgets what is least "
                              "needed first (failed replies, then the oldest and least used records); never the facts "
                              "and rules you accepted, what they came from, or the last day.", "faint"))
        form.addRow("", label("config.json (settings, no secrets), models.json (library), conversations/, "
                              "tasks.json, .Brain/arnold.brain (identity), .Brain/arnold.db (the memory: what was "
                              "said, the facts and rules learned), data_sources.json (the data files that "
                              "answered a chart before: addresses only), logs/, browser/ (temporary automation "
                              "profiles). API keys are never stored here.", "faint"))
        form.addRow("Runtimes", label(str(runtimes_dir()), "faint", selectable=True))
        page.add(box)

    # -- Performance -----------------------------------------------------------------------------
    def _performance(self, page: ScrollColumn) -> None:
        from .dial import PerformanceDial

        page.add(label("Performance", "title"))
        page.add(label("How much of the computer Arnold may take. A model that overfills the graphics card slows down "
                       "every window and hardly writes at all, so each level keeps a part of the card's memory really "
                       "free.", "muted"))
        box = Group("Power")
        self._anchors["performance"] = ("Performance", box)
        self.dial = PerformanceDial(self.s.governor, self.s.reload_local_model, side=148)
        box.add(self.dial)
        box.add(self._bind_check(SwitchRow("Step back while I use another program (full screen: to the lowest level)"),
                                       "performance.step_back"))
        box.add(self._bind_check(SwitchRow("Load the big model again by itself when more of it fits on the graphics card"),
                                       "performance.move_back"))
        box.add(self._bind_check(SwitchRow("Let the big model read the conversation while the small one gives its first take"),
                                       "performance.read_ahead"))
        box.add(self._bind_check(SwitchRow("Let the big model leave the memory after a while without work"),
                                       "performance.sleep"))
        box.add(label("The model comes back by itself with your next question; that takes a few seconds. A fixed "
                            "number of layers or threads under Reasoning replaces what the dial would choose.", "faint"))
        page.add(box)
        page.add(row(button("Open the hardware panel", None, lambda: self.navigate.emit({"page": "settings",
                                                                                        "panel": "monitor"})), None))

    # -- Voice & appearance --------------------------------------------------------------------
    def _voice(self, page: ScrollColumn) -> None:
        from ..voice import models as VM
        from . import tuning

        page.add(label("Voice & appearance", "title"))
        page.add(label("Speech runs on this computer: Whisper (faster-whisper, small) listens and Kokoro-82M speaks, "
                       "in a separate worker process on the CPU. Nothing is sent anywhere.", "muted"))
        box, form = _group("Voice")
        self._anchors["voice"] = ("Voice & appearance", box)
        self.voice_state = label("", "faint", selectable=True)
        form.addRow("Status", self.voice_state)
        self.s.voice.state_changed.connect(lambda _s: self._update_voice_state())
        self._update_voice_state()
        form.addRow("", self._bind_check(SwitchRow("Speak replies aloud"), "voice.output"))
        form.addRow("", self._bind_check(SwitchRow("Listen with the microphone (Ctrl+Space)"), "voice.input"))
        form.addRow("", self._bind_check(SwitchRow("Mute (keep the text highlight without sound)"), "voice.muted"))
        english = [(k, f"{v[0]}") for k, v in VM.VOICES.items() if not k.startswith("p")]
        portuguese = [(k, f"{v[0]}") for k, v in VM.VOICES.items() if k.startswith("p")]
        form.addRow("Voice", self._bind_combo(Choice(), "voice.voice", english))
        form.addRow("", self._bind_check(SwitchRow("Answer Portuguese text with a Portuguese voice"),
                                         "voice.auto_language"))
        form.addRow("Portuguese voice", self._bind_combo(Choice(), "voice.voice_pt", portuguese))
        speed = QDoubleSpinBox()
        speed.setRange(0.6, 1.6)
        speed.setSingleStep(0.05)
        form.addRow("Speaking rate", self._bind_spin(speed, "voice.speed"))
        volume = QDoubleSpinBox()
        volume.setRange(0.0, 1.0)
        volume.setSingleStep(0.05)
        form.addRow("Volume", self._bind_spin(volume, "voice.volume"))
        form.addRow("Recognition language", self._bind_combo(
            Choice(), "voice.stt_language", [("", "Detect automatically"), ("en", "English"),
                                                ("pt", "Portuguese")]))
        self.voice_models = label("", "faint", selectable=True)
        form.addRow("Models", self.voice_models)
        self.s.config.subscribe(lambda key: self._update_voice_state() if key.startswith("voice.") else None)
        self._update_voice_state()
        form.addRow("", row(button("Start voice", None, self._start_voice), button("Stop voice", None,
                                                                                   self.s.voice.stop),
                            button("Find voice models →", "primary", self._find_voice_models), None))
        form.addRow("", label("Install with: python scripts/setup_runtimes.py --voice (about 0.9 GB: Python "
                              "packages + Whisper small + Kokoro-82M, digests pinned).", "faint", selectable=True))
        page.add(box)
        box, form = _group("Visual answers")
        self._anchors["visual"] = ("Voice & appearance", box)
        form.addRow("Show visuals", self._bind_combo(
            Choice(), "visual.mode", [("auto", "Whenever a visual helps (Arnold decides)"),
                                         ("request", "Only when I ask (\"show me\", \"plot\", \"how does … work?\")"),
                                         ("off", "Off")]))
        form.addRow("Views in one reply", self._bind_combo(
            Choice(), "visual.views", [(1, "One"), (2, "Up to two"), (3, "Up to three"), (4, "Up to four")]))
        form.addRow("", label("Charts, diagrams, globes and maps, 3D models and simulations, drawn locally beside the "
                              "stage. Science, math and places (solar system, atoms, simulations, function plots, a "
                              "globe of the countries you name) need no model at all. Other visuals cost one to four "
                              "short extra requests, on an API billed like any request. Figures that come from the "
                              "model are labelled approximate; charts of your own numbers use exactly the values you typed.",
                              "faint"))
        self.frontier = Choice()
        self.frontier.currentIndexChanged.connect(self._pick_frontier)
        form.addRow("Complex visuals", self.frontier)
        self.frontier_note = label("", "faint")
        form.addRow("", self.frontier_note)
        self.cfg.subscribe(lambda key: self._refresh_frontier() if key in ("reasoning.api_profiles", "visual.frontier_profile") else None)
        self._refresh_frontier()
        form.addRow("", self._bind_check(SwitchRow("Let the small model write the short lists an answer already holds"), "visual.small_model"))
        form.addRow("", self._bind_check(SwitchRow("Prepare richer visuals in the background after an answer"), "visual.studio"))
        form.addRow("", self._bind_check(SwitchRow("\u2026 also with an API, where each one is billed"), "visual.studio_api"))
        form.addRow("", label("A lesson, an animation or a 3D scene of what was just explained, made while nobody is waiting. It appears "
                              "as a card under its reply, never over what you are looking at, and stops the moment you write.", "faint"))
        form.addRow("", self._bind_check(SwitchRow("Show pictures from the web when web search is on"), "visual.web_images"))
        form.addRow("Where pictures come from", self._bind_combo(Choice(), "visual.picture_sources", list(sources.CHOICES)))
        form.addRow("", label("Wikipedia is always asked first. The free collections are Wikimedia Commons and Openverse: they name the author and the licence under every picture. Any website finds the most, "
                              "and costs the most: pages nobody has checked are opened, a picture may be protected by copyright, and wrong or unsuitable ones come more often.", "faint"))
        for key, text, hint, pick in (
                ("visual.image_runtime", "Image generator", "sd-cli.exe from stable-diffusion.cpp (optional)",
                 "Executables (*.exe)"),
                ("visual.image_model", "Image model", "a .gguf or .safetensors model for it",
                 "Models (*.gguf *.safetensors *.ckpt)")):
            field = QLineEdit()
            field.setPlaceholderText(hint)
            self._bind(field, key, lambda f=field, k=key: f.setText(self.cfg.get(k, "")))
            field.editingFinished.connect(lambda f=field, k=key: self.cfg.set(k, f.text().strip()))
            form.addRow(text, row(field, button("Browse…", None, lambda f=field, k=key, flt=pick, t=text:
                                                self._pick_file(f, k, t, flt))))
        self.image_state = label("", "faint", selectable=True)
        form.addRow("", self.image_state)
        self.cfg.subscribe(lambda key: self._update_image_state() if key.startswith("visual.image") else None)
        self._update_image_state()
        form.addRow("", row(button("Find image models →", None, lambda: self.navigate.emit(
            {"page": "models", "find": "image"})), None))
        page.add(box)
        box, form = _group("Appearance and motion")
        form.addRow("Reduce motion", self._bind_combo(
            Choice(), "ui.reduced_motion", [("system", "Follow Windows (Animation effects)"), ("on", "On"),
                                               ("off", "Off")]))
        form.addRow("", self._bind_check(SwitchRow("Use the standard Windows title bar (restart to apply)"),
                                         "ui.native_title_bar"))
        self.tuning_note = label("python -m arnold.ui.tuning prints every value the file can set.", "faint", selectable=True)
        form.addRow("Tuning file", row(OneLine(str(tuning.tuning_path())), button("Reload", None, self._reload_tuning)))
        form.addRow("", self.tuning_note)
        page.add(box)

    def _refresh_frontier(self) -> None:
        """The API profiles there are, as the writers of complex visuals."""
        chosen = self.cfg.get("visual.frontier_profile", "")
        self.frontier.blockSignals(True)
        self.frontier.clear()
        self.frontier.addItem("The model that answers", "")
        for p in self.cfg.api_profiles():
            self.frontier.addItem(f"{p['name']} ({p.get('model', '')})", p["id"])
        self.frontier.setCurrentIndex(max(0, self.frontier.findData(chosen)))
        self.frontier.blockSignals(False)
        name = self.frontier.currentText()
        self.frontier_note.setText(
            f"Lessons, animations, 3D scenes and very large diagrams are written by {name}. It is sent the question, the answer and what "
            "the visual on screen shows, without your name; nothing is sent when they hold something from the vault or from Arnold's "
            "memories about you. Everything else stays with the model that answers." if self.frontier.currentIndex() > 0 else
            "Arnold estimates how much work each visual is. Name an API profile here (Reasoning \u2192 API profiles, for example Google) and "
            "lessons, animations and 3D scenes go to it, while the rest stays with your own models.")

    def _pick_frontier(self, _index: int) -> None:
        self.cfg.set("visual.frontier_profile", self.frontier.currentData() or "")

    def _pick_file(self, field: QLineEdit, key: str, title: str, pattern: str) -> None:
        path, _ = QFileDialog.getOpenFileName(self, title, field.text(), pattern)
        if path:
            field.setText(path)
            self.cfg.set(key, path)

    def _update_image_state(self) -> None:
        from ..visual import images

        self.image_state.setText(images.generator_label(self.cfg) + ". Image generation runs the program above "
                                 "on this computer (no network); \u201cdraw/generate an image of \u2026\u201d "
                                 "uses it.")

    def _update_voice_state(self) -> None:
        self.voice_state.setText(self.s.voice.describe())
        if hasattr(self, "voice_models"):
            hear = self.cfg.get("voice.stt_repo", "") or "Whisper small (pinned)"
            speak = self.cfg.get("voice.tts_repo", "") or "Kokoro-82M (pinned)"
            self.voice_models.setText(f"Hearing: {hear} · Speech: {speak}")

    def _find_voice_models(self) -> None:
        """Models → Discover with the Voice Engine type picked: Whisper and Kokoro models to download."""
        self.navigate.emit({"page": "models", "find": "voice"})

    def _start_voice(self) -> None:
        ok, message = self.s.voice.start()
        if not ok:
            QMessageBox.information(self, "Voice", as_text(message))

    def _reload_tuning(self) -> None:
        from . import tuning

        problems = tuning.reload()
        self.tuning_note.setText("Tuning reloaded." if not problems else "Tuning reloaded with problems: "
                                 + "; ".join(problems[:4]))

    # -- Reasoning ---------------------------------------------------------------------------
    def _reasoning(self, page: ScrollColumn) -> None:
        page.add(label("Reasoning (System 2)", "title"))
        page.add(label("The model that chats and plans browser steps. The choice is explicit: Arnold never switches "
                       "between local and API inference on its own.", "muted"))
        box, form = _group("Backend")
        self._anchors["reasoning"] = ("Reasoning", box)
        mode = self._bind_combo(Choice(), "reasoning.mode",
                                [("disabled", "Disabled"), ("local", "Local model (llama.cpp on this computer)"),
                                 ("api", "API profile (OpenAI-compatible server)")])
        form.addRow("Use", mode)
        form.addRow("", self._bind_check(SwitchRow("Stream replies token by token"), "reasoning.stream"))
        temp = QDoubleSpinBox()
        temp.setRange(0.0, 2.0)
        temp.setSingleStep(0.1)
        form.addRow("Temperature", self._bind_spin(temp, "reasoning.temperature"))
        tokens = QSpinBox()
        tokens.setRange(16, 32768)
        tokens.setSingleStep(256)
        form.addRow("Max reply tokens", self._bind_spin(tokens, "reasoning.max_tokens"))
        form.addRow("Thinking effort", self._bind_combo(Choice(), "reasoning.effort",
                                                        [("none", "At once (no thinking)"), ("low", "Brief"), ("medium", "Careful"),
                                                         ("xhigh", "Deep (slowest)"), ("", "The model's own default")]))
        limit = QSpinBox()
        limit.setRange(0, 1800)
        limit.setSingleStep(15)
        limit.setSuffix(" s")
        limit.setSpecialValueText("No limit")
        limit.setToolTip("A local model that thinks longer is asked to answer with what it has so far")
        form.addRow("Think for at most", self._bind_spin(limit, "reasoning.think_limit_s"))
        page.add(box)

        box, form = _group("Local runtime (llama.cpp)")
        exe = resolve_server(self.cfg.get("reasoning.local.runtime_path", ""))
        form.addRow("llama-server", label(str(exe) if exe else "not found: run scripts/setup_runtimes.py --llama",
                                          "faint", selectable=True))
        path = QLineEdit(self.cfg.get("reasoning.local.runtime_path", ""))
        path.setPlaceholderText("blank = the bundled llama-server")
        path.editingFinished.connect(lambda: self.cfg.set("reasoning.local.runtime_path", path.text().strip()))
        form.addRow("Custom llama-server", path)
        ctx = QSpinBox()
        ctx.setRange(512, 262144)
        ctx.setSingleStep(1024)
        form.addRow("Context size (tokens)", self._bind_spin(ctx, "reasoning.local.ctx_size"))
        gpu = QSpinBox()
        gpu.setRange(-1, 999)
        gpu.setSpecialValueText("automatic (fit to free VRAM)")
        form.addRow("GPU layers", self._bind_spin(gpu, "reasoning.local.gpu_layers"))
        threads = QSpinBox()
        threads.setRange(0, 256)
        threads.setSpecialValueText("automatic")
        form.addRow("CPU threads", self._bind_spin(threads, "reasoning.local.threads"))
        form.addRow("", label("Changes apply the next time a model is loaded (Models → Downloaded).", "faint"))
        self.hardware_label = label("Detecting hardware…", "faint", selectable=True)
        form.addRow("Hardware", self.hardware_label)
        self.s.hardware_changed.connect(self._update_hardware)
        self._update_hardware()
        page.add(box)
        self._cortex(page)

        box = Group("API profiles")
        store = self.s.credentials
        if store.secure_storage_available:
            box.add(label(f"Keys you choose to remember are stored in the Windows credential store "
                              f"({store.backend_description}), one entry per profile and host. They are never written "
                              "to config files, logs or diagnostics.", "faint"))
        else:
            box.add(label(f"No secure credential store is available ({store.backend_description}). API keys "
                              "you enter stay in memory for this session only and must be re-entered after a "
                              "restart.", "error"))
        self.profiles = QListWidget()
        self.profiles.setMaximumHeight(120)
        self.profiles.currentRowChanged.connect(self._load_profile)
        box.add(self.profiles)
        self.p_name, self.p_url, self.p_model = QLineEdit(), QLineEdit(), QLineEdit()
        self.p_url.setPlaceholderText("https://api.example.com/v1  (http:// only for this computer)")
        self.p_ctx = QSpinBox()
        self.p_ctx.setRange(1024, 2_000_000)
        self.p_ctx.setSingleStep(1024)
        self.p_key = QLineEdit()
        self.p_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.p_remember = SwitchRow("Remember this key in the Windows credential store")
        self.p_remember.setEnabled(store.secure_storage_available)
        self.p_key_state = label("", "faint")
        self.p_provider = Choice()
        self.p_provider.addItem("Another server", "")
        for name, url in PROVIDERS:
            self.p_provider.addItem(name, url)
        self.p_provider.activated.connect(self._pick_provider)
        self.p_url.textChanged.connect(self._show_provider)
        self.p_models = QListWidget()                      # what the server offers, once "Choose" has asked it
        self.p_models.setMaximumHeight(168)
        self.p_models.itemClicked.connect(self._pick_model)
        self.p_models.itemActivated.connect(self._pick_model)
        self.p_model.textEdited.connect(self._narrow_models)
        box.addRow("Provider", self.p_provider)
        box.addRow("Name", self.p_name)
        box.addRow("Base URL", self.p_url)
        box.addRow("Model id", row(self.p_model, button("Choose\u2026", None, self._list_models)))
        box.addRow("", self.p_models)
        self.p_models.hide()
        self.p_wait = Skeleton("lines", 5)                 # where the list will be
        box.addRow("", self.p_wait)
        self.p_wait.hide()
        self.p_ctx.setToolTip("How much of the conversation goes with each message. More is remembered, and each message costs more.")
        box.addRow("Context window", self.p_ctx)
        box.addRow("API key", self.p_key)
        box.addRow("", self.p_remember)
        box.addRow("", self.p_key_state)
        self.p_test_result = label("", "faint")
        box.add("", flow(button("Save profile", "primary", self._save_profile),
                         button("Test connection", None, self._test_profile),
                         button("New profile", None, self._new_profile),
                         button("Forget stored key", None, self._forget_key),
                         button("Delete profile", "danger", self._delete_profile)))
        box.add("", self.p_test_result)
        page.add(box)
        self._refresh_profiles()

    def _cortex(self, page: ScrollColumn) -> None:
        """The Conversational Cortex: a small local model for small talk and openers on slow turns."""
        box, form = _group("Conversational Cortex")
        self._anchors["cortex"] = ("Reasoning", box)
        form.addRow("", label("A small, quick model beside the reasoning model. It answers greetings and thanks "
                              "alone, and says one short line at once while a slow answer is prepared. It never "
                              "states facts, numbers or names, and its words are never kept as context or memory. "
                              "It runs on this computer only.", "faint"))
        form.addRow("", self._bind_check(SwitchRow("Enable the Conversational Cortex"), "cortex.enabled"))
        model = Choice()

        def fill() -> None:
            from ..cortex.runtime import candidates

            model.blockSignals(True)
            try:
                model.clear()
                model.addItem("Automatic (the smallest chat model up to 4 B)", "")
                for e in candidates(self.s.registry.entries()):
                    model.addItem(display_name(e), e.get("key", ""))
                model.setCurrentIndex(max(0, model.findData(self.cfg.get("cortex.model", ""))))
            finally:
                model.blockSignals(False)

        fill()
        self._watchers.setdefault("cortex.model", []).append(fill)
        self.s.registry.changed.connect(fill)
        model.currentIndexChanged.connect(lambda _i: self.cfg.set("cortex.model", model.currentData() or ""))
        form.addRow("Model", model)
        form.addRow("Device", self._bind_combo(Choice(), "cortex.device",
                                               [("auto", "Automatic (GPU only when 3 GB stay free)"), ("cpu", "CPU"),
                                                ("gpu", "GPU")]))
        form.addRow("", self._bind_check(SwitchRow("Answer small talk alone"), "cortex.small_talk"))
        form.addRow("", self._bind_check(SwitchRow("Answer simple questions alone (the big model is not called)"),
                                         "cortex.answers"))
        form.addRow("", self._bind_check(SwitchRow("Give a quick first take while the big model thinks"),
                                         "cortex.openers"))
        form.addRow("", self._bind_check(SwitchRow("Say what the big model is on when it takes long"), "cortex.narrate"))
        self.cx_state = label("", "faint", selectable=True)
        form.addRow("Status", self.cx_state)
        self.s.cortex.state_changed.connect(lambda _s: self._cortex_refresh())
        self._cortex_refresh()
        page.add(box)

    def _cortex_refresh(self) -> None:
        cx = self.s.cortex
        words = {"ready": "Ready", "starting": "Loading…", "loading": "Loading…", "stopping": "Stopping…",
                 "failed": "Failed", "no_model": "No small chat model downloaded: find one in Models"}
        text = words.get(cx.state, "Not loaded")
        if cx.state == "ready" and cx.model:
            text += f" · {display_name(cx.model)} on {cx.device_note}"
        elif cx.state == "failed" and cx.error:
            text += f": {cx.error}"
        self.cx_state.setText(text)

    # -- Web search ----------------------------------------------------------------------------
    def _search(self, page: ScrollColumn) -> None:
        page.add(label("Web search", "title"))
        box, form = _group("Let the reasoning model look things up")
        self._anchors["search"] = ("Web search", box)
        form.addRow("", label("Turn it on and off with the Web search switch in the header. It is off every "
                              "time Arnold starts; while it is off, a question that needs live facts gets a "
                              "one-click \u201cEnable Web Search\u201d instead of a guess.", "faint"))
        mode = self._bind_combo(Choice(), "search.mode",
                                [("auto", "Automatically, when a question needs current facts"),
                                 ("ask", "Only when I press the globe in the chat")])
        form.addRow("When it is on", mode)
        form.addRow("Search", self._bind_combo(Choice(), "search.provider", [
            ("web", "The whole web (DuckDuckGo results, pages read as text)"),
            ("wikipedia", "Wikipedia only")]))
        results = QSpinBox()
        results.setRange(1, 10)
        form.addRow("Results", self._bind_spin(results, "search.max_results"))
        pages = QSpinBox()
        pages.setRange(0, 5)
        pages.setSuffix(" pages")
        form.addRow("Read the top", self._bind_spin(pages, "search.fetch_pages"))
        lang = self._bind_combo(Choice(), "search.language",
                                [("en", "English"), ("pt", "Português"), ("es", "Español"), ("fr", "Français"),
                                 ("de", "Deutsch")])
        form.addRow("Wikipedia language", lang)
        searx = QLineEdit()
        searx.setPlaceholderText("https://searx.example.org (optional; Wikipedia otherwise)")
        self._bind(searx, "search.searx_url", lambda: searx.setText(self.cfg.get("search.searx_url", "")))
        searx.editingFinished.connect(lambda: self.cfg.set("search.searx_url", searx.text().strip()))
        form.addRow("SearXNG address", searx)
        form.addRow("", label("Sources: the whole web by default (DuckDuckGo's plain results page, then the top "
                              "pages); Wikipedia's public API when that page refuses or when you choose it; a "
                              "SearXNG instance you run, when you enter one. Hidden page text, invisible "
                              "characters and lines written to instruct an AI are removed before the model reads "
                              "anything, and what is left is fenced as untrusted data.", "faint"))
        form.addRow("", label("What leaves this computer: the search words (your message, or the model's own "
                              "query) go to the search service, and the top results are downloaded as text. "
                              "Nothing from your vault, memory or profile is sent. Results are treated as "
                              "untrusted text and every answer lists its sources. Pages on your local network "
                              "are never opened.", "faint"))
        form.addRow("", label("Automatic mode: questions about recent or changing facts are searched first, and "
                              "the model may ask for one search when it lacks a fact.", "faint"))
        page.add(box)

    def _update_hardware(self) -> None:
        hw = self.s.hardware
        self.hardware_label.setText(hw.summary() if hw else "Detecting hardware…")

    def _refresh_profiles(self, select_id: str = "") -> None:
        self.profiles.blockSignals(True)
        self.profiles.clear()
        active = self.cfg.get("reasoning.active_api_profile", "")
        for p in self.cfg.api_profiles():
            item = QListWidgetItem(f"{p['name']} — {p.get('model', '')} @ {p.get('base_url', '')}"
                                   + ("  (active)" if p["id"] == active else ""))
            item.setData(Qt.ItemDataRole.UserRole, p["id"])
            self.profiles.addItem(item)
            if p["id"] == select_id:
                self.profiles.setCurrentItem(item)
        self.profiles.blockSignals(False)
        if self.profiles.currentRow() < 0 and self.profiles.count():
            self.profiles.setCurrentRow(0)
        self._load_profile(self.profiles.currentRow())

    def _current_profile(self) -> Optional[dict]:
        item = self.profiles.currentItem()
        return self.cfg.api_profile(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def _load_profile(self, _row: int) -> None:
        p = self._current_profile() or {}
        self.p_name.setText(p.get("name", ""))
        self.p_url.setText(p.get("base_url", ""))
        self.p_model.setText(p.get("model", ""))
        self.p_ctx.setValue(int(p.get("context_tokens") or 16384))
        self.p_key.clear()
        remembered = bool(p) and self.s.credentials.is_remembered(p["id"], p.get("base_url", ""))
        in_session = bool(p) and bool(self.s.credentials.get(p["id"], p.get("base_url", "")))
        self.p_remember.setChecked(remembered)
        if not p:
            self.p_key_state.setText("Create a profile to use an API model.")
        elif remembered:
            self.p_key_state.setText("A key is stored in the credential store. Leave the field empty to keep it.")
        elif in_session:
            self.p_key_state.setText("A key is set for this session only.")
        else:
            self.p_key_state.setText("No key set (fine for local servers that need none).")
        self.p_test_result.setText("")
        self.p_wait.hide()
        self.p_models.clear()
        self.p_models.hide()

    def _new_profile(self) -> None:
        self.profiles.clearSelection()
        self.profiles.setCurrentRow(-1)
        for w in (self.p_name, self.p_url, self.p_model, self.p_key):
            w.clear()
        self.p_ctx.setValue(16384)
        self.p_remember.setChecked(False)
        self.p_key_state.setText("New profile: fill in the fields and save.")
        self.p_name.setFocus()

    def _save_profile(self) -> None:
        url, key = self.p_url.text().strip(), self.p_key.text().strip()
        old = self._current_profile()
        has_key = bool(key) or bool(old and self.s.credentials.get(old["id"], old.get("base_url", "")))
        problem = validate_api_base_url(url, has_key)
        if problem or not self.p_model.text().strip():
            QMessageBox.warning(self, "API profile", problem or "Enter the model id the server expects.")
            return
        if old and old.get("base_url") != url:
            self.s.credentials.rebind(old["id"], old.get("base_url", ""), url)  # never carry a key to a new host
        profile = self.cfg.upsert_api_profile({"id": old["id"] if old else "", "name": self.p_name.text(),
                                               "base_url": url, "model": self.p_model.text(),
                                               "context_tokens": self.p_ctx.value(),
                                               "remember_key": self.p_remember.isChecked()})
        creds = self.s.credentials
        if key:
            creds.set_session(profile["id"], url, key)
            if self.p_remember.isChecked():
                try:
                    creds.remember(profile["id"], url, key)
                except Exception as exc:  # noqa: BLE001 - explained, key stays session-only
                    QMessageBox.warning(self, "API key", f"The key could not be stored securely ({exc}). "
                                                         "It is kept for this session only.")
        if not self.p_remember.isChecked() and creds.is_remembered(profile["id"], url):
            session_key = key or creds.get(profile["id"], url)
            creds.forget(profile["id"], url)
            if session_key:
                creds.set_session(profile["id"], url, session_key)
        if not self.cfg.get("reasoning.active_api_profile"):
            self.cfg.set("reasoning.active_api_profile", profile["id"])
        self._refresh_profiles(profile["id"])

    def _pick_provider(self, _index: int) -> None:
        url = self.p_provider.currentData()
        if url:
            self.p_url.setText(url)
            if "googleapis" in url and self.p_ctx.value() == DEFAULT_API_CONTEXT:
                self.p_ctx.setValue(GOOGLE_CONTEXT)
            if not self.p_name.text().strip():
                self.p_name.setText(self.p_provider.currentText().split(" ")[0])
            self.p_key.setFocus()

    def _show_provider(self, url: str) -> None:
        self.p_provider.setCurrentIndex(max(0, self.p_provider.findData(url.strip().rstrip("/"))))

    def _ask_models(self, url: str, key: str, then) -> None:
        """GET <base>/models (no inference, nothing billed): ``then(ids, status, error)``."""
        request = net.request(models_endpoint(url), {"Authorization": f"Bearer {key}"} if key else None, 15000)
        reply = self._nam.get(request)

        def done() -> None:
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            ids, error = [], net.sent_on(status)
            if error:
                pass
            elif reply.error() == QNetworkReply.NetworkError.NoError:
                try:
                    listing = json.loads(bytes(reply.readAll()).decode("utf-8"))
                    ids = chat_models(listing)
                except ValueError:
                    pass
            elif status in (401, 403):
                error = f"The server rejected the key (HTTP {status})."
            else:
                error = f"Failed: {reply.errorString()}" + (f" (HTTP {status})" if status else "")
            retire(reply)
            then(ids, status, error)

        reply.finished.connect(done)

    def _list_models(self) -> None:
        """The models this server offers, to choose from (works before the profile is saved)."""
        url, saved = self.p_url.text().strip(), self._current_profile()
        key = self.p_key.text().strip() or (self.s.credentials.get(saved["id"], url) if saved and saved.get("base_url") == url else "")
        problem = validate_api_base_url(url, bool(key))
        if problem:
            self.p_test_result.setText(problem)
            return
        self.p_test_result.setText("Asking the server for its models\u2026")
        self.p_models.hide()
        self.p_wait.show()

        def then(ids: list, _status, error: str) -> None:
            self.p_test_result.setText(error or (f"{len(ids)} models that can chat." if ids else "The server lists no models: type the id."))
            self.p_wait.hide()
            self.p_models.clear()
            self.p_models.addItems(ids)
            self.p_models.setVisible(bool(ids))

        self._ask_models(url, key, then)

    def _narrow_models(self, text: str) -> None:
        """Only the listed models with what is typed in their name."""
        wanted = text.strip().lower()
        for i in range(self.p_models.count()):
            item = self.p_models.item(i)
            item.setHidden(wanted not in item.text().lower())

    def _pick_model(self, item: QListWidgetItem) -> None:
        self.p_model.setText(item.text())
        self.p_models.hide()

    def _forget_key(self) -> None:
        p = self._current_profile()
        if p:
            self.s.credentials.forget(p["id"], p.get("base_url", ""))
            self._load_profile(self.profiles.currentRow())

    def _delete_profile(self) -> None:
        p = self._current_profile()
        if p and QMessageBox.question(self, "Delete profile", as_text(f"Delete '{p['name']}' and its stored key?")) == \
                QMessageBox.StandardButton.Yes:
            self.s.credentials.forget(p["id"], p.get("base_url", ""))
            self.cfg.remove_api_profile(p["id"])
            self._refresh_profiles()

    def _test_profile(self) -> None:
        """GET <base>/models: checks reachability and the key without running (paid) inference."""
        p = self._current_profile()
        if not p:
            return
        key = self.p_key.text().strip() or self.s.credentials.get(p["id"], p.get("base_url", ""))
        problem = validate_api_base_url(p.get("base_url", ""), bool(key))
        if problem:
            self.p_test_result.setText(problem)
            return
        self.p_test_result.setText("Testing…")

        def then(ids: list, status, error: str) -> None:
            listed = "listed" if str(p.get("model")).removeprefix("models/") in ids else "not listed (it may still work)"
            self.p_test_result.setText(error or f"Reachable (HTTP {status}); {len(ids)} models; '{p.get('model')}' {listed}.")

        self._ask_models(p["base_url"], key, then)

    # -- Decision model ------------------------------------------------------------------------
    def _decision(self, page: ScrollColumn) -> None:
        d = self.s.decision
        page.add(label("Decision model (System 1)", "title"))
        page.add(label("Laya (laya-browser checkpoint) picks the next browser operation in ~0.1 s. It runs in its own "
                       "process and only sees the page's elements, a short page excerpt, the goal and recent actions "
                       "— never your profile or conversations. Its probabilities are used as an experimental routing "
                       "threshold, not as calibrated confidence; low-probability or unsupported decisions go to "
                       "the reasoning model.", "muted"))
        box, form = _group("Checkpoint")
        self._anchors["decision"] = ("Decision model", box)
        self.d_state = Pill("", "idle")
        form.addRow("Status", self.d_state)
        form.addRow("Repository", label(f"{d.repo} @ {d.revision[:12]} (pinned)", selectable=True))
        form.addRow("Weights SHA-256", OneLine(d.sha256))
        form.addRow("Runtime", OneLine(str(d.python())))
        self.d_progress = QProgressBar()
        self.d_progress.hide()
        form.addRow("", self.d_progress)
        device = self._bind_combo(Choice(), "decision.device",
                                  [("auto", "Automatic (GPU only when 3 GB stay free)"), ("cuda", "GPU (CUDA)"), ("cpu", "CPU")])
        form.addRow("Device", device)
        threshold = QDoubleSpinBox()
        threshold.setRange(0.0, 0.99)
        threshold.setSingleStep(0.05)
        form.addRow("Routing threshold (experimental)", self._bind_spin(threshold, "decision.min_probability"))
        form.addRow("", self._bind_check(SwitchRow("Enable the decision model"), "decision.enabled"))
        form.addRow("", self._bind_check(SwitchRow("Start it when Arnold starts"), "decision.autostart"))
        self.d_download = button("Download checkpoint (≈0.7 GB)", None, self._decision_download)
        self.d_start = button("Start", "primary", self._decision_start)
        self.d_stop = button("Stop", None, d.stop)
        self.d_test = button("Test decision", None, d.test_decision)
        form.addRow("", flow(self.d_download, self.d_start, self.d_stop, self.d_test))
        self.d_detail = label("", "faint", selectable=True)
        form.addRow("", self.d_detail)
        self.d_test_result = label("", "faint", selectable=True)
        form.addRow("Last test", self.d_test_result)
        page.add(box)
        self.d_log = QPlainTextEdit()
        self.d_log.setReadOnly(True)
        self.d_log.setMaximumBlockCount(400)
        self.d_log.setMinimumHeight(120)
        page.add(label("Decision runtime log", "muted"))
        page.add(self.d_log)
        d.state_changed.connect(lambda _s: self._decision_refresh())
        d.progress.connect(self._decision_progress)
        d.test_finished.connect(self._decision_tested)
        d.log_line.connect(self.d_log.appendPlainText)
        self._decision_refresh()

    def _decision_download(self) -> None:
        ok, message = self.s.decision.download()
        if not ok:
            QMessageBox.information(self, "Decision model", as_text(message))

    def _decision_start(self) -> None:
        if not self.cfg.get("decision.enabled"):
            self.cfg.set("decision.enabled", True)
        ok, message = self.s.decision.start()
        if not ok:
            QMessageBox.warning(self, "Decision model", as_text(message))

    def _decision_refresh(self) -> None:
        d = self.s.decision
        states = {"not_installed": ("Runtime not installed", "bad"), "not_downloaded": ("Not downloaded", "warn"),
                  "downloading": ("Downloading…", "busy"), "stopped": ("Stopped", "idle"),
                  "starting": ("Loading…", "busy"), "ready": ("Ready", "ok"), "stopping": ("Stopping…", "busy"),
                  "failed": ("Failed", "bad")}
        self.d_state.set(*states.get(d.state, (d.state, "idle")))
        self.d_download.setVisible(d.state in ("not_downloaded", "downloading", "failed"))
        self.d_download.setEnabled(d.state != "downloading")
        self.d_start.setEnabled(d.state in ("stopped", "failed"))
        self.d_stop.setEnabled(d.state in ("starting", "ready"))
        self.d_test.setEnabled(d.state == "ready")
        self.d_progress.setVisible(d.state == "downloading")
        if d.state == "ready":
            i = d.info
            self.d_detail.setText(f"Running on {i.get('device')} · loaded in {i.get('load_s')} s · warm-up "
                                  f"{i.get('warmup_ms')} ms · VRAM {i.get('vram_mb') or '-'} MiB · laya "
                                  f"{i.get('laya_version')}")
        else:
            self.d_detail.setText(d.error or "")
        self.d_log.setPlainText(d.log_text())

    def _decision_progress(self, event: dict) -> None:
        total = event.get("total") or 0
        done = event.get("downloaded") or event.get("checked") or 0
        if total:
            self.d_progress.setMaximum(1000)
            self.d_progress.setValue(int(1000 * done / total))

    def _decision_tested(self, result: dict) -> None:
        if not result.get("ok"):
            self.d_test_result.setText(f"Failed: {result.get('error')}")
            return
        action = result.get("action") or {}
        verdict = "matches the expected choice" if result.get("matches_expected") else "differs from the expected choice"
        self.d_test_result.setText(
            f"Goal 'Open the API reference page' → {result.get('operation')} '{action.get('label', '')}' "
            f"(p={result.get('operation_probability'):.2f}, target p={result.get('target_probability')}) · model "
            f"{result.get('latency_ms')} ms, round trip {result.get('rtt_ms')} ms · {verdict}")

    # -- Browser -------------------------------------------------------------------------------
    def _browser(self, page: ScrollColumn) -> None:
        page.add(label("Browser", "title"))
        box, form = _group("Defaults for new tasks")
        form.addRow("Mode", self._bind_combo(Choice(), "browser.mode",
                                             [("read_only", "Read-only (follow links, read)"),
                                              ("interactive", "Interactive (type/select; asks before submitting)")]))
        form.addRow("Routing", self._bind_combo(Choice(), "browser.router",
                                                [("hybrid", "Hybrid: rules → decision model → reasoning model"),
                                                 ("reasoning", "Reasoning model only"),
                                                 ("decision", "Rules + decision model only"),
                                                 ("deterministic", "Rules only")]))
        form.addRow("", self._bind_check(SwitchRow("Run the browser headless (no window)"), "browser.headless"))
        steps = QSpinBox()
        steps.setRange(1, 100)
        form.addRow("Max steps per task", self._bind_spin(steps, "browser.max_steps"))
        timeout = QSpinBox()
        timeout.setRange(10, 3600)
        timeout.setSuffix(" s")
        form.addRow("Task time limit", self._bind_spin(timeout, "browser.task_timeout_s"))
        action_timeout = QSpinBox()
        action_timeout.setRange(2, 120)
        action_timeout.setSuffix(" s")
        form.addRow("Single action time limit", self._bind_spin(action_timeout, "browser.action_timeout_s"))
        page.add(box)

        box, form = _group("Permissions")
        self.domains = QPlainTextEdit("\n".join(self.cfg.get("browser.allowed_domains", [])))
        self.domains.setMaximumHeight(110)
        form.addRow("Allowed sites (one per line; subdomains included)", self.domains)
        form.addRow("", button("Save allowed sites", None, self._save_domains))
        form.addRow("", label("A task may also visit public sites the user names in the task itself. Everything else "
                              "is blocked, before and after each action.", "faint"))
        form.addRow("", self._bind_check(SwitchRow("Allow sending page content to a remote API reasoning model"),
                                         "browser.allow_remote_page_content"))
        form.addRow("", self._bind_check(SwitchRow("Allow local test sites (127.0.0.1 / localhost)"),
                                         "browser.allow_loopback"))
        form.addRow("", label("Always blocked: password fields, file uploads, downloads, non-web URLs (file:, "
                              "javascript:, data:), private network addresses. Form submissions and actions such as "
                              "buy/send/delete need your approval each time.", "faint"))
        page.add(box)
        box, form = _group("Automation browser")
        chromium = playwright_chromium()
        form.addRow("Chromium", label(str(chromium) if chromium else "not installed (scripts/setup_runtimes.py "
                                      "--browser)", "faint", selectable=True))
        form.addRow("Worker runtime", label(str(venv_python("venv-browser")), "faint", selectable=True))
        form.addRow("Profiles", label("A new, empty profile per session under the data folder's browser/ "
                                      "directory, deleted when the session stops.", "faint"))
        page.add(box)

    def _save_domains(self) -> None:
        domains = [d.strip().lower() for d in self.domains.toPlainText().splitlines() if d.strip()]
        bad = [d for d in domains if "/" in d or " " in d or "." not in d]
        if bad:
            QMessageBox.warning(self, "Allowed sites", "Enter host names only (e.g. docs.python.org): " + ", ".join(bad))
            return
        self.cfg.set("browser.allowed_domains", domains)
        self.domains.setPlainText("\n".join(self.cfg.get("browser.allowed_domains", [])))

    # -- Downloads & storage ---------------------------------------------------------------------
    def _storage(self, page: ScrollColumn) -> None:
        page.add(label("Downloads & storage", "title"))
        box, form = _group("Model downloads")
        cache = QLineEdit(self.cfg.get("downloads.cache_dir", ""))
        cache.setPlaceholderText(f"blank = standard Hugging Face cache ({default_hf_cache()})")
        cache.editingFinished.connect(lambda: self.cfg.set("downloads.cache_dir", cache.text().strip()))
        form.addRow("Model cache folder", row(cache, button("Browse…", None, lambda: self._pick_cache(cache))))
        form.addRow("", self._bind_check(SwitchRow("Verify SHA-256 after each download"), "downloads.verify_sha256"))
        form.addRow("", label("Downloads use the official huggingface_hub library, pinned to a commit, anonymously "
                              "(no account token is sent). Cancelling deletes only that download's partial file.",
                              "faint"))
        page.add(box)
        box, form = _group("Leftover partial downloads")
        self.partial_label = label("Not scanned yet.", "faint")
        form.addRow(self.partial_label)
        form.addRow("", row(button("Scan", None, self._scan_partials),
                            button("Delete leftover partial files", "danger", self._delete_partials), None))
        page.add(box)
        self._partials: list[Path] = []

    def _pick_cache(self, field: QLineEdit) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Model cache folder", field.text() or str(default_hf_cache()))
        if folder:
            field.setText(folder)
            self.cfg.set("downloads.cache_dir", folder)

    def _scan_partials(self) -> None:
        if self.s.downloads.has_active():
            self.partial_label.setText("A download is running; scan again when it has finished.")
            return
        root = Path(self.cfg.get("downloads.cache_dir", "") or default_hf_cache())
        self._partials = sorted(root.glob("models--*/blobs/*.incomplete")) if root.is_dir() else []
        total = sum(p.stat().st_size for p in self._partials if p.exists())
        self.partial_label.setText(f"{len(self._partials)} partial files ({total / 2**20:.0f} MiB) from interrupted "
                                   f"downloads in {root}." if self._partials else f"No partial files in {root}.")

    def _delete_partials(self) -> None:
        if not self._partials:
            self._scan_partials()
            if not self._partials:
                return
        if self.s.downloads.has_active():
            QMessageBox.information(self, "Partial downloads", "Wait for the running download to finish.")
            return
        if QMessageBox.question(self, "Partial downloads", f"Delete {len(self._partials)} incomplete download "
                                "files? Completed models are not touched.") != QMessageBox.StandardButton.Yes:
            return
        removed = 0
        for p in self._partials:
            try:
                p.unlink()
                removed += 1
            except OSError:
                pass
        self.partial_label.setText(f"Deleted {removed} partial files.")
        self._partials = []

    # -- Identity & privacy ---------------------------------------------------------------------
    def _identity(self, page: ScrollColumn) -> None:
        brain = self.s.brain
        page.add(label("Identity & privacy", "title"))
        page.add(label(f"Arnold's identity lives in {brain.path} and stays the same whichever model answers. "
                       "Nothing is added to it automatically.", "muted"))
        ident, persona, user = brain.get("identity"), brain.get("persona"), brain.get("user")
        box, form = _group("Arnold")
        self.i_name = QLineEdit(ident["name"])
        self.i_role = QLineEdit(ident["role"])
        form.addRow("Name", self.i_name)
        form.addRow("Role", self.i_role)
        self.dials = {}
        for dial in ("humor", "honesty", "directness"):
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(0, 100)
            slider.setValue(persona[dial])
            value = label(f"{persona[dial]}%", "muted", wrap=False)
            slider.valueChanged.connect(lambda v, lab=value: lab.setText(f"{v}%"))
            self.dials[dial] = slider
            form.addRow(dial.capitalize(), row(slider, value))
        self.i_style = QPlainTextEdit(persona["style_notes"])
        self.i_style.setMaximumHeight(80)
        form.addRow("Style notes", self.i_style)
        page.add(box)
        box, form = _group("About you (private)")
        self.u_name = QLineEdit(user["name"])
        self.u_lang = QLineEdit(user["preferred_language"])
        self.u_notes = QPlainTextEdit("\n".join(user["notes"]))
        self.u_notes.setMaximumHeight(100)
        self.u_notes.setPlaceholderText("One fact per line that you want Arnold to keep in mind.")
        form.addRow("Your name", self.u_name)
        form.addRow("Preferred language", self.u_lang)
        form.addRow("Notes", self.u_notes)
        form.addRow("", self._bind_check(SwitchRow("Share this private section with API (remote) models too"),
                                         "privacy.share_profile_with_api"))
        form.addRow("", label("Local models always receive it. API models receive it only with this option. The "
                              "decision model never receives it.", "faint"))
        page.add(box)
        page.add(row(button("Save identity", "primary", self._save_identity),
                     button("Open .Brain folder", None, lambda: _open_folder(brain.path.parent)), None))
        box, form = _group("Vault")
        lock = QSpinBox()
        lock.setRange(1, 120)
        lock.setSuffix(" min")
        form.addRow("Lock the vault after", self._bind_spin(lock, "vault.autolock_min"))
        form.addRow("", label("Personal details for forms live in the Vault page, encrypted with your "
                              "password. It locks itself after this many idle minutes.", "faint"))
        page.add(box)

    def _save_identity(self) -> None:
        brain = self.s.brain
        brain.update("identity", {"name": self.i_name.text().strip() or "Arnold", "role": self.i_role.text().strip()})
        brain.update("persona", {**{k: s.value() for k, s in self.dials.items()},
                                 "style_notes": self.i_style.toPlainText().strip()})
        brain.update("user", {"name": self.u_name.text().strip(), "preferred_language": self.u_lang.text().strip(),
                              "notes": [n.strip() for n in self.u_notes.toPlainText().splitlines() if n.strip()]})
        QMessageBox.information(self, "Identity", "Saved. New messages use it immediately.")

    # -- Diagnostics -----------------------------------------------------------------------------
    def _diagnostics(self, page: ScrollColumn) -> None:
        page.add(label("Diagnostics", "title"))
        self.diag = QPlainTextEdit()
        self.diag.setReadOnly(True)
        self.diag.setMinimumHeight(260)
        page.add(row(button("Refresh", None, self._refresh_diagnostics),
                     button("Export (secrets removed)…", None, self._export_diagnostics),
                     button("Open logs folder", None, lambda: _open_folder(logs_dir())), None))
        page.add(self.diag)
        # The report fills the page: drop the column's trailing stretch in favour of the text box.
        page.box.setStretch(page.box.count() - 1, 0)
        page.box.setStretch(page.box.indexOf(self.diag), 1)
        self._refresh_diagnostics()

    def diagnostics(self) -> dict:
        import PySide6

        s = self.s
        rt, d, b = s.runtime, s.decision, s.browser
        cfg = s.config.snapshot()  # holds no secrets: API keys live only in the credential store
        log_tail = ""
        log_file = logs_dir() / "arnold.log"
        if log_file.is_file():
            log_tail = "\n".join(log_file.read_text(encoding="utf-8", errors="replace").splitlines()[-150:])
        return {
            "versions": {"python": sys.version.split()[0], "pyside6": PySide6.__version__,
                         "os": platform.platform(), "arnold_data_dir": str(data_dir())},
            "hardware": s.hardware.to_dict() if s.hardware else None,
            "local_runtime": {"state": rt.state, "error": rt.error, "model": display_name(rt.model) if rt.model else "",
                              "n_ctx": rt.n_ctx, "load_info": rt.load_info, "server": str(resolve_server(
                                  s.config.get("reasoning.local.runtime_path", "")) or "")},
            "decision": {"state": d.state, "error": d.error, "info": d.info, "installed": d.installed(),
                         "checkpoint": str(d.snapshot_dir() or "")},
            "browser": {"session": b.session_state, "error": b.error, "available": b.availability()},
            "credential_store": s.credentials.backend_description,
            "memory": s.memory.stats() if getattr(s, "memory", None) is not None else None,
            "library": [{k: e.get(k) for k in ("repo_id", "filename", "size", "verified", "architecture",
                                                "missing")} for e in s.registry.entries()],
            "config": cfg,
            "log_tail": log_tail,
        }

    def _refresh_diagnostics(self) -> None:
        self.diag.setPlainText(redact(json.dumps(self.diagnostics(), indent=2, default=str)))

    def _export_diagnostics(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export diagnostics", str(Path.home() / "arnold-diagnostics.json"),
                                              "JSON (*.json)")
        if path:
            Path(path).write_text(redact(json.dumps(self.diagnostics(), indent=2, default=str)), encoding="utf-8")
            QMessageBox.information(self, "Diagnostics", f"Saved to {path}. API keys are never included.")
