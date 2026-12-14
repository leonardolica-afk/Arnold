"""Main window: navigation (Chat · Models · Browser · Settings) and a status bar.

Pages are created once and kept alive; switching pages never stops a stream,
a download or a browser task. Closing the window shuts every owned child
process down through :meth:`Services.shutdown`.
"""
from __future__ import annotations

from PySide6.QtCore import QByteArray, QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QPushButton, QStackedWidget,
                               QStatusBar, QVBoxLayout, QWidget)

from ..models.registry import display_name
from .browser_page import BrowserPage
from .chat_page import ChatPage
from .models_page import ModelsPage
from .settings_page import SettingsPage

PAGES = ["chat", "models", "browser", "settings"]
TITLES = {"chat": "Chat", "models": "Models", "browser": "Browser", "settings": "Settings"}


class MainWindow(QMainWindow):
    def __init__(self, services) -> None:
        super().__init__()
        self.s = services
        self.setWindowTitle("Arnold")
        self.setMinimumSize(980, 640)
        self._closing = False

        root = QWidget()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        nav = QWidget()
        nav.setObjectName("nav")
        nav.setFixedWidth(170)
        nav_box = QVBoxLayout(nav)
        nav_box.setContentsMargins(6, 14, 6, 10)
        nav_box.setSpacing(2)
        brand = QLabel(services.brain.name)
        brand.setObjectName("brand")
        nav_box.addWidget(brand)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[str, QPushButton] = {}
        for name in PAGES:
            b = QPushButton(TITLES[name])
            b.setObjectName("navButton")
            b.setCheckable(True)
            b.clicked.connect(lambda _c=False, n=name: self.show_page(n))
            self.group.addButton(b)
            self.buttons[name] = b
            nav_box.addWidget(b)
        nav_box.addStretch(1)
        layout.addWidget(nav)

        self.stack = QStackedWidget()
        self.chat = ChatPage(services)
        self.models = ModelsPage(services)
        self.browser = BrowserPage(services)
        self.settings = SettingsPage(services)
        self.pages = {"chat": self.chat, "models": self.models, "browser": self.browser, "settings": self.settings}
        for name in PAGES:
            self.stack.addWidget(self.pages[name])
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)

        status = QStatusBar()
        self.status_reasoning = QLabel()
        self.status_decision = QLabel()
        self.status_browser = QLabel()
        self.status_download = QLabel()
        for w in (self.status_reasoning, self.status_decision, self.status_browser):
            status.addWidget(w)
        status.addPermanentWidget(self.status_download)
        self.setStatusBar(status)

        self.chat.open_browser.connect(self._open_task)
        self.chat.open_models.connect(lambda: self.show_page("models"))
        self.models.use_in_chat.connect(lambda: self.show_page("chat"))
        for signal in (services.runtime.state_changed, services.decision.state_changed,
                       services.browser.session_changed):
            signal.connect(lambda _s: self._refresh_status())
        services.downloads.job_changed.connect(lambda _j: self._refresh_status())
        services.config.subscribe(lambda key: self._refresh_status() if key.startswith("reasoning.") else None)
        self._refresh_status()

        geometry = services.config.get("general.geometry", "")
        if services.config.get("general.remember_window") and geometry:
            self.restoreGeometry(QByteArray.fromBase64(geometry.encode()))
        else:
            self.resize(1280, 820)
        start = services.config.get("general.startup_page", "chat")
        self.show_page(start if start in PAGES else "chat")

    def show_page(self, name: str) -> None:
        self.stack.setCurrentWidget(self.pages[name])
        self.buttons[name].setChecked(True)

    def _open_task(self, task_id: str) -> None:
        self.browser.show_task(task_id)
        self.show_page("browser")

    def _refresh_status(self) -> None:
        s = self.s
        mode = s.config.get("reasoning.mode", "disabled")
        if mode == "local":
            rt = s.runtime
            name = display_name(rt.model) if rt.model else "no model"
            text = f"Reasoning: local · {name} · {rt.state}"
        elif mode == "api":
            profile = s.config.active_api_profile()
            text = f"Reasoning: API · {profile['name'] if profile else 'no profile'}"
        else:
            text = "Reasoning: disabled"
        self.status_reasoning.setText(text)
        self.status_decision.setText(f"Decision model: {s.decision.state.replace('_', ' ')}")
        self.status_browser.setText(f"Browser: {s.browser.session_state}")
        active = [j for j in s.downloads.jobs() if j.active]
        if active:
            j = active[0]
            pct = f"{j.fraction * 100:.0f}%" if j.fraction is not None else ""
            self.status_download.setText(f"Downloading {j.filename} {pct}")
        else:
            self.status_download.setText("")

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt API
        if self.s.config.get("general.remember_window"):
            self.s.config.set("general.geometry", bytes(self.saveGeometry().toBase64()).decode())
        if not self._closing:
            self._closing = True
            self.s.shutdown()
        event.accept()
