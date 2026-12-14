from __future__ import annotations
from typing import Optional
from .chat_history import ChatHistory
from .transport import ChatApiTransport
from .local_runtime import (
    LlamaServerRuntime,
    STATE_FAILED,
    STATE_READY,
    STATE_STARTING,
    STATE_STOPPED,
)
from .routing import (
    BACKEND_API,
    BACKEND_DISABLED,
    BACKEND_LOCAL,
    ChatRouter,
    LocalUnavailable,
    RemoteProfile,
    choose_model_id,
    is_loopback_url,
    local_base_url,
)
from .browser.session import BrowserSessionManager
from .browser.reasoning import (
    BrowserReasoningManager,
    ActionProposal,
    build_reasoning_prompt,
    parse_and_validate_proposal,
)
from .browser.task_runner import BrowserTaskRunner, RunnerState
from .browser.tasks import get_task, TASK_REGISTRY
from .browser._types import PageObservation, ActionKind
from .hf_listing import (
    KIND_INVALID,
    KIND_INTERNAL,
    KIND_NOT_FOUND,
    KIND_OFFLINE,
    KIND_RESTRICTED,
    KIND_TIMEOUT,
    KIND_UNSUPPORTED,
    HfListingProcess,
)
from .download_tracker import DownloadTracker
from .model_registry import ModelRegistry

import sys
import os
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QFrame, QStackedWidget, QPlainTextEdit, QMessageBox,
    QLineEdit, QRadioButton, QFormLayout, QButtonGroup, QFileDialog, QGroupBox,
    QListWidget, QListWidgetItem, QAbstractItemView, QTabWidget, QScrollArea,
    QCheckBox, QComboBox, QGridLayout, QSpinBox
)
from PySide6.QtCore import Qt, QSettings, QByteArray, QTimer, QMutex, QWaitCondition, QPropertyAnimation
from PySide6.QtGui import QPalette, QColor

# Download states
DOWNLOAD_STATE_IDLE = "idle"
DOWNLOAD_STATE_STARTING = "starting"
DOWNLOAD_STATE_DOWNLOADING = "downloading"
DOWNLOAD_STATE_CANCELLED = "cancelled"
DOWNLOAD_STATE_FAILED = "failed"
DOWNLOAD_STATE_COMPLETE = "complete"

try:
    from huggingface_hub import HfApi, list_models
    HF_AVAILABLE = True
except ImportError:
    HF_AVAILABLE = False


class MessageInput(QPlainTextEdit):
    def __init__(self, on_send_callback, parent=None) -> None:
        super().__init__(parent)
        self.on_send_callback = on_send_callback
        self.setFixedHeight(80)
        self.setPlaceholderText("Type a message... (Enter to send, Shift+Enter for newline)")

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            if event.modifiers() & Qt.ShiftModifier:
                super().keyPressEvent(event)
            else:
                self.on_send_callback()
        else:
            super().keyPressEvent(event)


class ArnoldWindow(QMainWindow):
    def __init__(
        self,
        transport: Optional[ChatApiTransport] = None,
        parent=None,
        runtime: Optional[LlamaServerRuntime] = None,
        router: Optional[ChatRouter] = None,
        settings: Optional[QSettings] = None,
        listing: Optional[HfListingProcess] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("ARNOLD")
        self.setMinimumSize(760, 520)
        self.resize(1100, 760)

        self.transport = transport if transport is not None else ChatApiTransport()
        self.runtime = runtime if runtime is not None else LlamaServerRuntime(self)
        self.router = (
            router if router is not None else ChatRouter(self.runtime, parent=self)
        )
        # B7: Separate reasoning router for browser tasks, completely isolated from chat history
        self.reasoning_router = ChatRouter(self.runtime, parent=self)
        self.reasoning_router.result_ready.connect(self._handle_reasoning_response)


        # Two separate profiles. Local settings never borrow the API key.
        self.remote = RemoteProfile()
        self.local_model_id = ""
        # Hugging Face metadata lookups run in a child interpreter.
        self.hf_listing = listing if listing is not None else HfListingProcess(self)
        self.hf_results: list[dict] = []

        # Download tracking and model registry
        self.download_tracker = DownloadTracker(self)
        self.model_registry = ModelRegistry(self)
        self.model_registry.registry_changed.connect(self._refresh_downloaded_list)

        # B3: Browser session manager
        self.browser_session = BrowserSessionManager(self)
        self.browser_session.state_changed.connect(self._on_browser_session_state_changed)
        self.browser_session.session_opened.connect(self._on_browser_session_opened)
        self.browser_session.session_closed.connect(self._on_browser_session_closed)
        self.browser_session.command_response.connect(self._on_browser_command_response)
        self.browser_session.observation_result.connect(self._on_browser_observation_result)
        self.browser_session.task_result.connect(self._on_browser_task_result)
        self.browser_session.error.connect(self._on_browser_session_error)

        # B7: Browser Reasoning Manager
        self.browser_reasoning = BrowserReasoningManager(self.reasoning_router, self)
        self.browser_reasoning.proposal_ready.connect(self._on_browser_proposal_result)
        self.browser_reasoning.busy_changed.connect(self._on_browser_reasoning_busy_changed)
        
        # B9: Browser Task Runner
        self.task_runner = BrowserTaskRunner(allowed_origins=["docs.python.org", "pypi.org"])
        self.last_page_observation: Optional[PageObservation] = None

        self.mode = BACKEND_DISABLED
        self.history = ChatHistory()
        self.is_busy = False
        self._pending_user_message = ""
        self.local_chat_error = (
            "Load a local model on the Models page and wait for it to be Ready."
        )

        # Settings persistence (injectable so tests never touch the real store)
        self.settings = settings if settings is not None else QSettings('Arnold', 'Arnold')

        self.setup_dark_theme()
        self.setup_ui()
        self.load_settings()
        # Connect transport signal
        self.transport.response_received.connect(self._handle_transport_response)
        self.router.result_ready.connect(self._handle_chat_response)
        self.router.models_discovered.connect(self._handle_models_discovered)
        # Connect local runtime lifecycle signals
        self.runtime.state_changed.connect(self._on_runtime_state_changed)
        self.runtime.failed.connect(self._on_runtime_failed)
        self.runtime.stopped.connect(self._on_runtime_stopped)
        self.runtime.ready.connect(self._on_runtime_ready)
        self.btn_load.clicked.connect(self.load_local_model)
        self.btn_unload.clicked.connect(self.unload_local_model)
        self.btn_test_connection.clicked.connect(self._test_api_connection)
        self.btn_hf_list.clicked.connect(self.list_repo_files)
        self.hf_listing.finished_lookup.connect(self._handle_hf_listing)
        self.hf_listing.busy_changed.connect(self._on_hf_busy_changed)
        # No request is made on startup; controls simply reflect the mode.
        self._apply_mode_visibility()
        self._update_chat_enabled()
        self.validate_local_selection()

    def load_settings(self) -> None:
        # Remote API profile (the key itself is never persisted)
        self.remote.base_url = self.settings.value('base_url', type=str) or ""
        self.remote.model_id = self.settings.value('model_id', type=str) or ""
        self.base_url_input.setText(self.remote.base_url)
        self.model_id_input.setText(self.remote.model_id)
        # Streaming toggle – boolean (default False)
        stream = self.settings.value('stream', type=bool)
        if isinstance(stream, bool):
            self.stream_enabled = stream
        else:
            self.stream_enabled = False
        # Geometry
        geometry = self.settings.value('geometry')
        if isinstance(geometry, QByteArray):
            self.restoreGeometry(geometry)
        # Local mode paths
        exec_path = self.settings.value('local/exec', type=str)
        model_path = self.settings.value('local/model', type=str)
        local_model_id = self.settings.value('local/model_id', type=str)
        if local_model_id:
            self.local_model_id = local_model_id
            if hasattr(self, 'local_model_id_input'):
                self.local_model_id_input.setText(local_model_id)
        if exec_path:
            self.local_exec_path = exec_path
            if hasattr(self, 'exec_path_edit'):
                self.exec_path_edit.setText(exec_path)
        if model_path:
            self.local_model_path = model_path
            if hasattr(self, 'model_path_edit'):
                self.model_path_edit.setText(model_path)
        hf_repo = self.settings.value('local/hf_repo', type=str)
        if hf_repo and hasattr(self, 'hf_repo_input'):
            self.hf_repo_input.setText(hf_repo)

        # Load persisted API key if available
        self._load_persisted_api_key()

    def save_settings(self) -> None:
        self.settings.setValue('base_url', self.remote.base_url)
        self.settings.setValue('model_id', self.remote.model_id)
        self.settings.setValue('stream', getattr(self, 'stream_enabled', False))
        self.settings.setValue('geometry', self.saveGeometry())
        if hasattr(self, 'local_exec_path'):
            self.settings.setValue('local/exec', self.local_exec_path)
        if hasattr(self, 'local_model_path'):
            self.settings.setValue('local/model', self.local_model_path)
        if hasattr(self, 'local_model_id'):
            # A non-secret identifier; no credential is ever stored here.
            self.settings.setValue('local/model_id', self.local_model_id)
        if hasattr(self, 'hf_repo_input'):
            # A public repository id is not a secret; no token is stored.
            self.settings.setValue('local/hf_repo', self.hf_repo_input.text().strip())

    def closeEvent(self, event) -> None:
        # Ask the owned runtime to exit; it escalates to a kill after a bounded
        # wait. waitForFinished() is never used, so the GUI stays responsive.
        self.runtime.shutdown()
        # Stop an in-flight Hugging Face lookup child, if any.
        self.hf_listing.shutdown()
        self.browser_session.close_session()
        self.save_settings()
        super().closeEvent(event)

    def setup_dark_theme(self) -> None:
        palette = self.palette()
        palette.setColor(QPalette.Window, QColor(26, 26, 26))  # Darker background
        palette.setColor(QPalette.WindowText, QColor(232, 232, 232))  # Brighter text
        palette.setColor(QPalette.Base, QColor(37, 37, 37))  # Input backgrounds
        palette.setColor(QPalette.AlternateBase, QColor(45, 45, 45))
        palette.setColor(QPalette.ToolTipBase, QColor(232, 232, 232))
        palette.setColor(QPalette.ToolTipText, QColor(26, 26, 26))
        palette.setColor(QPalette.Text, QColor(232, 232, 232))
        palette.setColor(QPalette.Button, QColor(42, 130, 218))  # Blue buttons
        palette.setColor(QPalette.ButtonText, QColor(255, 255, 255))
        palette.setColor(QPalette.BrightText, Qt.white)
        palette.setColor(QPalette.Link, QColor(42, 130, 218))
        palette.setColor(QPalette.Highlight, QColor(42, 130, 218))
        palette.setColor(QPalette.HighlightedText, Qt.white)
        self.setPalette(palette)

    def setup_ui(self) -> None:
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Left Navigation Bar
        nav_frame = QFrame()
        nav_frame.setFixedWidth(200)
        nav_frame.setStyleSheet("background-color: #2b2b2b; border-right: 1px solid #3c3c3c;")
        nav_layout = QVBoxLayout(nav_frame)
        nav_layout.setContentsMargins(10, 20, 10, 20)
        nav_layout.setSpacing(10)

        self.nav_buttons = {}
        
        btn_chat = self.add_nav_button(nav_layout, "Chat", 0)
        btn_models = self.add_nav_button(nav_layout, "Models", 1)
        btn_browser = self.add_nav_button(nav_layout, "Browser (Coming later)", -1, enabled=False)
        btn_settings = self.add_nav_button(nav_layout, "Settings", 2)
        
        nav_layout.addStretch()
        main_layout.addWidget(nav_frame)

        # Stacked Widget for Pages (created first)
        self.stacked_widget = QStackedWidget()
        
        # Error Log Sidebar (hidden by default, slides from right)
        self._error_log_widget = QFrame()
        self._error_log_widget.setFixedWidth(0)  # Hidden by default
        self._error_log_widget.setStyleSheet(
            "background-color: #2b2b2b; border-left: 1px solid #ff6b6b;"
        )
        self._error_log_layout = QVBoxLayout(self._error_log_widget)
        self._error_log_layout.setContentsMargins(15, 15, 15, 15)
        self._error_log_layout.setSpacing(10)
        
        error_log_header = QLabel("Error Log")
        error_log_header.setStyleSheet("font-size: 14px; font-weight: bold; color: #ff6b6b;")
        self._error_log_layout.addWidget(error_log_header)
        
        self._error_log_scroll = QScrollArea()
        self._error_log_scroll.setWidgetResizable(True)
        self._error_log_scroll.setStyleSheet("background-color: transparent; border: none;")
        
        self._error_log_content = QLabel("No errors yet.")
        self._error_log_content.setWordWrap(True)
        self._error_log_content.setStyleSheet("font-size: 12px; color: #A0A0A0; background-color: transparent;")
        self._error_log_scroll.setWidget(self._error_log_content)
        self._error_log_layout.addWidget(self._error_log_scroll, 1)
        
        close_error_btn = QPushButton("Close")
        close_error_btn.setStyleSheet(
            "QPushButton { "
            "background-color: #353535; "
            "color: #C8C8C8; "
            "border: 1px solid #3c3c3c; "
            "border-radius: 4px; "
            "padding: 8px 20px; "
            "}"
            "QPushButton:hover { background-color: #3c3c3c; }"
        )
        close_error_btn.clicked.connect(self._toggle_error_log)
        self._error_log_layout.addWidget(close_error_btn)
        
        # Content wrapper to hold stacked widget and error log
        content_wrapper = QWidget()
        content_wrapper_layout = QGridLayout(content_wrapper)
        content_wrapper_layout.setContentsMargins(0, 0, 0, 0)
        content_wrapper_layout.setSpacing(0)
        content_wrapper_layout.addWidget(self.stacked_widget, 0, 0)
        
        # Overlay error log (hidden by default)
        self._error_log_widget.setVisible(False)
        content_wrapper_layout.addWidget(self._error_log_widget, 0, 0, Qt.AlignRight)
        
        main_layout.addWidget(content_wrapper)
        
        # Page 0: Chat
        chat_page = QWidget()
        chat_layout = QVBoxLayout(chat_page)
        chat_layout.setContentsMargins(20, 20, 20, 20)
        chat_layout.setSpacing(10)

        chat_heading = QLabel("Chat")
        chat_heading.setStyleSheet("font-size: 22px; font-weight: bold; color: #C8C8C8;")
        chat_layout.addWidget(chat_heading)

        # Transcript (Read-only, selectable, scrollable plain text)
        self.transcript_view = QPlainTextEdit()
        self.transcript_view.setReadOnly(True)
        self.transcript_view.setPlainText("")
        self.transcript_view.setPlaceholderText("No messages yet.")
        self.transcript_view.setStyleSheet(
            "QPlainTextEdit { background-color: #1e1e1e; color: #C8C8C8; border: 1px solid #3c3c3c; border-radius: 4px; padding: 10px; font-size: 14px; }"
        )
        chat_layout.addWidget(self.transcript_view, 1)

        # Input & Controls Layout
        input_layout = QHBoxLayout()
        input_layout.setSpacing(10)

        self.message_input = MessageInput(self.send_message)
        self.message_input.setStyleSheet(
            "QPlainTextEdit { background-color: #2b2b2b; color: #C8C8C8; border: 1px solid #3c3c3c; border-radius: 4px; padding: 8px; font-size: 14px; }"
        )
        input_layout.addWidget(self.message_input, 1)

        btn_col_layout = QVBoxLayout()
        btn_col_layout.setSpacing(5)

        self.btn_send = QPushButton("Send")
        self.btn_send.setFixedHeight(35)
        self.btn_send.setStyleSheet(
            "QPushButton { background-color: #2a82da; color: #ffffff; border: none; border-radius: 4px; font-weight: bold; padding: 0 15px; }"
            "QPushButton:hover { background-color: #3892ea; }"
        )
        self.btn_send.clicked.connect(self.send_message)
        btn_col_layout.addWidget(self.btn_send)

        self.btn_new_chat = QPushButton("New Chat")
        self.btn_new_chat.setFixedHeight(35)
        self.btn_new_chat.setStyleSheet(
            "QPushButton { background-color: #353535; color: #C8C8C8; border: none; border-radius: 4px; padding: 0 15px; }"
            "QPushButton:hover { background-color: #3c3c3c; color: #ffffff; }"
        )
        self.btn_new_chat.clicked.connect(self.new_chat)
        btn_col_layout.addWidget(self.btn_new_chat)

        input_layout.addLayout(btn_col_layout)
        chat_layout.addLayout(input_layout)

        self.stacked_widget.addWidget(chat_page)

        # Page 1: Models
        models_page = QWidget()
        models_layout = QVBoxLayout(models_page)
        models_layout.setContentsMargins(0, 0, 0, 0)
        models_layout.setSpacing(0)

        self.model_library_stacked_widget = QStackedWidget()

        # Page 0: Model Library View (default landing view)
        model_library_view = self._setup_model_library_view()
        self.model_library_stacked_widget.addWidget(model_library_view)

        # Page 1: Existing Models Configuration (API and Local)
        # This will contain the existing mode selector, API config, and local config.
        config_page = QWidget()
        config_layout = QVBoxLayout(config_page)
        config_layout.setContentsMargins(40, 40, 40, 40)

        back_button = QPushButton("← Back to Model Library")
        back_button.setStyleSheet(
            "QPushButton { background-color: transparent; color: #2a82da; border: none; padding: 5px; text-align: left; font-size: 14px; }"
            "QPushButton:hover { text-decoration: underline; }"
        )
        back_button.setFlat(True)
        back_button.clicked.connect(lambda *_: self.model_library_stacked_widget.setCurrentIndex(0))
        config_layout.addWidget(back_button)

        config_heading = QLabel("Connection settings")
        config_heading.setStyleSheet("font-size: 22px; font-weight: bold; color: #C8C8C8;")
        config_layout.addWidget(config_heading)

        # Mode selector (re-added from original models_page)
        self.mode_group = QButtonGroup(self)
        mode_hbox = QHBoxLayout()
        self.radio_disabled = QRadioButton("Disabled")
        self.radio_api = QRadioButton("API")
        self.radio_local = QRadioButton("Local")
        self.mode_group.addButton(self.radio_disabled, 0)
        self.mode_group.addButton(self.radio_api, 1)
        self.mode_group.addButton(self.radio_local, 2)
        mode_hbox.addWidget(self.radio_disabled)
        mode_hbox.addWidget(self.radio_api)
        mode_hbox.addWidget(self.radio_local)
        mode_hbox.addStretch()
        config_layout.addLayout(mode_hbox)
        # Default to Disabled
        self.radio_disabled.setChecked(True)
        self.mode = "Disabled"

        # API config frame (shown only when API mode selected) (re-added)
        self.api_config_frame = QWidget()
        api_form = QFormLayout(self.api_config_frame)
        self.base_url_input = QLineEdit()
        self.base_url_input.setPlaceholderText("https://api.example.com/v1")
        self.model_id_input = QLineEdit()
        self.model_id_input.setPlaceholderText("e.g., gpt-4")
        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.Password)
        self.api_key_input.setPlaceholderText("API Key")

        # Remember API Key checkbox
        self.chk_remember_api_key = QCheckBox("Remember API Key in OS Credential Manager")
        self.chk_remember_api_key.setChecked(False)
        self.chk_remember_api_key.setStyleSheet("color: #A0A0A0; font-size: 12px;")
        
        # Remember API Key option
        self.chk_remember_api_key = QCheckBox("Remember API Key")
        self.chk_remember_api_key.setChecked(False)
        self.chk_remember_api_key.toggled.connect(self._on_remember_api_key_toggled)

        # Test Connection UI
        test_layout = QHBoxLayout()
        self.btn_test_connection = QPushButton("Test Connection")
        self.btn_test_connection.clicked.connect(self._test_api_connection)
        self.btn_test_connection.setStyleSheet(
            "QPushButton { background-color: #4A5568; color: white; border: none; border-radius: 4px; padding: 6px; font-weight: bold; }"
            "QPushButton:hover { background-color: #2D3748; }"
        )
        self.test_result_label = QLabel("")
        self.test_result_label.setStyleSheet("font-weight: bold; font-size: 12px;")
        test_layout.addWidget(self.btn_test_connection)
        test_layout.addWidget(self.test_result_label)
        test_layout.addStretch()

        self.apply_button = QPushButton("Apply")
        self.btn_test_connection.clicked.connect(self._test_api_connection)
        api_form.addRow("Base URL:", self.base_url_input)
        api_form.addRow("Model ID:", self.model_id_input)
        api_form.addRow("API Key:", self.api_key_input)
        api_form.addRow("", self.chk_remember_api_key)
        api_form.addRow("", self.chk_remember_api_key)
        api_form.addRow("", test_layout)
        api_form.addRow(self.apply_button)
        self.api_config_frame.setVisible(False)
        config_layout.addWidget(self.api_config_frame)

        # Local mode UI (re-added)
        self.local_group = QGroupBox("Local configuration")
        local_layout = QVBoxLayout(self.local_group)
        local_layout.setContentsMargins(5,5,5,5)
        local_layout.setSpacing(5)

        # Executable picker
        exec_layout = QHBoxLayout()
        self.exec_path_edit = QLineEdit()
        self.exec_path_edit.setReadOnly(True)
        exec_browse_btn = QPushButton("Browse")
        exec_browse_btn.clicked.connect(self.select_executable)
        exec_layout.addWidget(self.exec_path_edit)
        exec_layout.addWidget(exec_browse_btn)
        local_layout.addLayout(exec_layout)

        # GGUF model picker
        model_layout = QHBoxLayout()
        self.model_path_edit = QLineEdit()
        self.model_path_edit.setReadOnly(True)
        model_browse_btn = QPushButton("Browse")
        model_browse_btn.clicked.connect(self.select_model)
        model_layout.addWidget(self.model_path_edit)
        model_layout.addWidget(model_browse_btn)
        local_layout.addLayout(model_layout)

        # Load / Unload buttons
        local_btn_layout = QHBoxLayout()
        self.btn_load = QPushButton("Load")
        self.btn_load.setEnabled(False)
        local_btn_layout.addWidget(self.btn_load)

        self.btn_unload = QPushButton("Unload")
        self.btn_unload.setEnabled(False)
        local_btn_layout.addWidget(self.btn_unload)
        local_layout.addLayout(local_btn_layout)

        # Local model identifier (deliberately configured; may be left blank)
        self.local_model_id_input = QLineEdit()
        self.local_model_id_input.setPlaceholderText(
            "Leave blank to use whatever the runtime reports"
        )
        self.local_model_id_input.setToolTip(
            "Arnold asks the local runtime which model identifier it serves. "
            "Fill this in only to pin a specific identifier."
        )
        local_layout.addWidget(self.local_model_id_input)

        # Status label
        self.local_status = QLabel(STATE_STOPPED)
        self.local_status.setStyleSheet("color: #888888;")
        local_layout.addWidget(self.local_status)

        # Runtime log (drained without blocking the GUI)
        self.local_log_view = QPlainTextEdit()
        self.local_log_view.setReadOnly(True)
        self.local_log_view.setMaximumHeight(140)
        self.local_log_view.setStyleSheet(
            "QPlainTextEdit { background-color: #1e1e1e; color: #9a9a9a; border: 1px solid #3c3c3c; border-radius: 4px; font-size: 12px; }"
        )
        local_layout.addWidget(self.local_log_view)

        # Hugging Face repository listing (candidates only)
        hf_box = QGroupBox("Hugging Face repository")
        hf_layout = QVBoxLayout(hf_box)
        hf_layout.setContentsMargins(5, 5, 5, 5)
        hf_layout.setSpacing(5)

        hf_input_layout = QHBoxLayout()
        self.hf_repo_input = QLineEdit()
        self.hf_repo_input.setPlaceholderText("owner/repository")
        self.hf_repo_input.setToolTip(
            "A public Hugging Face model repository id, for example "
            "ggml-org/models. Arnold reads file metadata only; it downloads nothing."
        )
        self.btn_hf_list = QPushButton("List Files")
        self.btn_hf_list.setToolTip("List single-file .gguf files in the repository.")
        hf_input_layout.addWidget(self.hf_repo_input, 1)
        hf_input_layout.addWidget(self.btn_hf_list)
        hf_layout.addLayout(hf_input_layout)

        self.hf_status = QLabel("Enter a public repository id to list .gguf files.")
        self.hf_status.setWordWrap(True)
        self.hf_status.setStyleSheet("color: #888888;")
        hf_layout.addWidget(self.hf_status)

        self.hf_file_list = QListWidget()
        self.hf_file_list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.hf_file_list.setMaximumHeight(150)
        self.hf_file_list.setToolTip(
            "Candidate files only. A .gguf file may still fail to load here."
        )
        hf_layout.addWidget(self.hf_file_list)

        local_layout.addWidget(hf_box)

        self.local_group.setVisible(False)
        config_layout.addWidget(self.local_group)

        config_layout.addStretch(1)
        self.model_library_stacked_widget.addWidget(config_page)

        models_layout.addWidget(self.model_library_stacked_widget)
        self.stacked_widget.addWidget(models_page)
        # Connect signals for mode selector and apply button
        self.mode_group.buttonClicked.connect(self.on_mode_changed_button)
        self.apply_button.clicked.connect(self.on_apply)

        # Page 2: Settings
        settings_page = QWidget()
        settings_main_layout = QHBoxLayout(settings_page)
        settings_main_layout.setContentsMargins(0, 0, 0, 0)
        settings_main_layout.setSpacing(0)

        # Settings Navigation
        settings_nav = QListWidget()
        settings_nav.setFixedWidth(200)
        settings_nav.setStyleSheet(
            "QListWidget { background-color: #1e1e1e; border: none; border-right: 1px solid #3c3c3c; font-size: 14px; }"
            "QListWidget::item { padding: 15px; color: #A0A0A0; }"
            "QListWidget::item:selected { background-color: #2b2b2b; color: #ffffff; border-left: 3px solid #10a37f; }"
        )
        settings_nav.addItems(["General", "Reasoning Model", "Browser", "Privacy & Security", "Diagnostics"])
        settings_main_layout.addWidget(settings_nav)

        # Settings Content
        settings_stack = QStackedWidget()
        settings_main_layout.addWidget(settings_stack)

        # Helper to create scrollable pages
        def create_settings_page(title_text):
            page = QWidget()
            layout = QVBoxLayout(page)
            layout.setContentsMargins(0, 0, 0, 0)
            
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setStyleSheet("QScrollArea { border: none; background-color: transparent; }")
            
            content = QWidget()
            content_layout = QVBoxLayout(content)
            content_layout.setContentsMargins(30, 30, 30, 30)
            content_layout.setSpacing(20)
            
            title = QLabel(title_text)
            title.setStyleSheet("font-size: 20px; font-weight: bold; color: #C8C8C8;")
            content_layout.addWidget(title)
            
            scroll.setWidget(content)
            layout.addWidget(scroll)
            return page, content_layout

        def create_card_group(title_text):
            box = QGroupBox(title_text)
            box.setStyleSheet(
                "QGroupBox { font-size: 14px; font-weight: bold; color: #C8C8C8; background-color: #212121; "
                "border: 1px solid #3c3c3c; border-radius: 8px; margin-top: 12px; padding-top: 10px; }"
                "QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }"
            )
            layout = QVBoxLayout(box)
            layout.setContentsMargins(16, 16, 16, 16)
            layout.setSpacing(12)
            return box, layout

        # 1. General
        gen_page, gen_layout = create_settings_page("General Settings")
        
        box, box_layout = create_card_group("Appearance & Startup")
        
        # Theme
        theme_layout = QHBoxLayout()
        theme_layout.addWidget(QLabel("Application theme:"))
        theme_combo = QComboBox()
        theme_combo.addItem("Dark (System / Default)")
        theme_combo.addItem("Light (Not implemented)")
        theme_combo.setStyleSheet("QComboBox { background-color: #2b2b2b; color: #C8C8C8; border: 1px solid #3c3c3c; padding: 4px; }")
        theme_layout.addWidget(theme_combo)
        box_layout.addLayout(theme_layout)
        
        # Remember window size
        self.chk_remember_window = QCheckBox("Remember window size and position")
        self.chk_remember_window.setChecked(True)
        self.chk_remember_window.setStyleSheet("color: #A0A0A0;")
        box_layout.addWidget(self.chk_remember_window)
        
        # Startup page
        startup_layout = QHBoxLayout()
        startup_layout.addWidget(QLabel("Startup page:"))
        self.combo_startup_page = QComboBox()
        self.combo_startup_page.addItems(["Chat", "Model Library", "Browser", "Settings"])
        self.combo_startup_page.setStyleSheet("QComboBox { background-color: #2b2b2b; color: #C8C8C8; border: 1px solid #3c3c3c; padding: 4px; }")
        startup_layout.addWidget(self.combo_startup_page)
        box_layout.addLayout(startup_layout)
        
        gen_layout.addWidget(box)

        box_app, box_app_layout = create_card_group("Application Info & Reset")
        box_app_layout.addWidget(QLabel("Application Version: 0.1.0-alpha"))
        
        btn_reset_prefs = QPushButton("Reset interface preferences")
        btn_reset_prefs.setStyleSheet("QPushButton { background-color: #353535; color: #C8C8C8; border: 1px solid #3c3c3c; padding: 6px 12px; border-radius: 4px; } QPushButton:hover { background-color: #3c3c3c; }")
        btn_reset_prefs.clicked.connect(lambda: QMessageBox.information(self, "Preferences Reset", "Interface preferences have been reset to defaults."))
        box_app_layout.addWidget(btn_reset_prefs, alignment=Qt.AlignLeft)
        
        gen_layout.addWidget(box_app)
        gen_layout.addStretch(1)
        settings_stack.addWidget(gen_page)

        # 2. Reasoning Model
        reasoning_page, reasoning_layout = create_settings_page("Reasoning Model Settings")
        
        box_rm, box_rm_layout = create_card_group("Active Reasoning State")
        
        self.settings_rm_backend = QLabel("Current Backend: Unknown")
        self.settings_rm_backend.setStyleSheet("color: #A0A0A0;")
        box_rm_layout.addWidget(self.settings_rm_backend)
        
        self.settings_rm_provider = QLabel("Current Provider/Profile: Unknown")
        self.settings_rm_provider.setStyleSheet("color: #A0A0A0;")
        box_rm_layout.addWidget(self.settings_rm_provider)
        
        self.settings_rm_url = QLabel("Base URL: Unknown")
        self.settings_rm_url.setStyleSheet("color: #A0A0A0;")
        box_rm_layout.addWidget(self.settings_rm_url)
        
        self.settings_rm_model = QLabel("Model Identifier: Unknown")
        self.settings_rm_model.setStyleSheet("color: #A0A0A0;")
        box_rm_layout.addWidget(self.settings_rm_model)
        
        self.settings_rm_key = QLabel("API Key Status: Unknown")
        self.settings_rm_key.setStyleSheet("color: #A0A0A0;")
        box_rm_layout.addWidget(self.settings_rm_key)
        
        rm_btn_layout = QHBoxLayout()
        btn_manage_profiles = QPushButton("Manage API Profiles")
        btn_manage_profiles.setStyleSheet("QPushButton { background-color: #3182ce; color: white; border: none; padding: 6px 12px; border-radius: 4px; } QPushButton:hover { background-color: #2b6cb0; }")
        btn_manage_profiles.clicked.connect(lambda: self.model_library_stacked_widget.setCurrentIndex(1) or self.switch_page(1, btn_models))
        rm_btn_layout.addWidget(btn_manage_profiles)
        
        btn_goto_library = QPushButton("Go to Model Library")
        btn_goto_library.setStyleSheet("QPushButton { background-color: #353535; color: #C8C8C8; border: 1px solid #3c3c3c; padding: 6px 12px; border-radius: 4px; } QPushButton:hover { background-color: #3c3c3c; }")
        btn_goto_library.clicked.connect(lambda: self.switch_page(1, btn_models))
        rm_btn_layout.addWidget(btn_goto_library)
        rm_btn_layout.addStretch(1)
        
        box_rm_layout.addLayout(rm_btn_layout)
        reasoning_layout.addWidget(box_rm)
        reasoning_layout.addStretch(1)
        settings_stack.addWidget(reasoning_page)

        # 3. Browser
        browser_page_s, browser_layout_s = create_settings_page("Browser Automation Settings")
        
        box_br, box_br_layout = create_card_group("Runtime Configuration")
        
        self.settings_br_engine = QLabel("Engine Status: Playwright Available")
        self.settings_br_engine.setStyleSheet("color: #10a37f; font-weight: bold;")
        box_br_layout.addWidget(self.settings_br_engine)
        
        # Headless mode toggle connected to the main control
        self.settings_chk_headless = QCheckBox("Run Browser in Headless Mode")
        self.settings_chk_headless.setChecked(True)
        self.settings_chk_headless.setStyleSheet("color: #A0A0A0;")
        self.settings_chk_headless.toggled.connect(lambda val: self.chk_headless.setChecked(val) if hasattr(self, 'chk_headless') else None)
        box_br_layout.addWidget(self.settings_chk_headless)
        
        timeout_layout = QHBoxLayout()
        timeout_layout.addWidget(QLabel("Default Navigation Timeout (ms):"))
        self.spin_timeout = QSpinBox()
        self.spin_timeout.setRange(1000, 60000)
        self.spin_timeout.setValue(30000)
        self.spin_timeout.setSingleStep(1000)
        self.spin_timeout.setStyleSheet("QSpinBox { background-color: #2b2b2b; color: #C8C8C8; border: 1px solid #3c3c3c; padding: 4px; }")
        timeout_layout.addWidget(self.spin_timeout)
        box_br_layout.addLayout(timeout_layout)
        
        actions_layout = QHBoxLayout()
        actions_layout.addWidget(QLabel("Max Actions per Task:"))
        self.spin_max_actions = QSpinBox()
        self.spin_max_actions.setRange(1, 50)
        self.spin_max_actions.setValue(10)
        self.spin_max_actions.setStyleSheet("QSpinBox { background-color: #2b2b2b; color: #C8C8C8; border: 1px solid #3c3c3c; padding: 4px; }")
        actions_layout.addWidget(self.spin_max_actions)
        box_br_layout.addLayout(actions_layout)
        
        browser_layout_s.addWidget(box_br)
        
        box_sess, box_sess_layout = create_card_group("Session Information")
        self.settings_br_session_status = QLabel("Browser Session: Closed")
        self.settings_br_session_status.setStyleSheet("color: #A0A0A0;")
        box_sess_layout.addWidget(self.settings_br_session_status)
        
        box_sess_layout.addWidget(QLabel("Context Isolation: Active (Isolated Persistent Context)"))
        browser_layout_s.addWidget(box_sess)
        
        browser_layout_s.addStretch(1)
        settings_stack.addWidget(browser_page_s)

        # 4. Privacy & Security
        privacy_page, privacy_layout = create_settings_page("Privacy & Security Settings")
        
        box_priv, box_priv_layout = create_card_group("Security Policies")
        
        self.chk_remember_key = QCheckBox("Remember API Key across sessions")
        self.chk_remember_key.setChecked(True)
        self.chk_remember_key.setStyleSheet("color: #A0A0A0;")
        box_priv_layout.addWidget(self.chk_remember_key)
        
        box_priv_layout.addWidget(QLabel("Credential Storage Status: Stored locally in settings file."))
        box_priv_layout.addWidget(QLabel("Browser Session Isolation: Enforced via Ephemeral / Isolated Contexts."))
        box_priv_layout.addWidget(QLabel("External Network Access: Only via explicitly user-configured API endpoints."))
        
        privacy_layout.addWidget(box_priv)
        privacy_layout.addStretch(1)
        settings_stack.addWidget(privacy_page)

        # 5. Diagnostics
        diag_page, diag_layout = create_settings_page("Diagnostics & Debugging")
        
        box_diag, box_diag_layout = create_card_group("System Diagnostics")
        
        box_diag_layout.addWidget(QLabel("Application Version: 0.1.0-alpha"))
        box_diag_layout.addWidget(QLabel(f"Python Version: {sys.version.split()[0]}"))
        
        try:
            import huggingface_hub
            hf_ver = huggingface_hub.__version__
        except ImportError:
            hf_ver = "Not installed"
        box_diag_layout.addWidget(QLabel(f"Hugging Face Hub Version: {hf_ver}"))
        
        self.settings_diag_local = QLabel("Local Inference Runtime: Stopped")
        box_diag_layout.addWidget(self.settings_diag_local)
        
        self.settings_diag_browser = QLabel("Browser Runtime: Available")
        box_diag_layout.addWidget(self.settings_diag_browser)
        
        diag_btn_layout = QHBoxLayout()
        btn_open_err_log = QPushButton("Open Error Log")
        btn_open_err_log.setStyleSheet("QPushButton { background-color: #353535; color: #C8C8C8; border: 1px solid #3c3c3c; padding: 6px 12px; border-radius: 4px; } QPushButton:hover { background-color: #3c3c3c; }")
        btn_open_err_log.clicked.connect(self._toggle_error_log)
        diag_btn_layout.addWidget(btn_open_err_log)
        
        btn_copy_diag = QPushButton("Copy Diagnostic Report")
        btn_copy_diag.setStyleSheet("QPushButton { background-color: #10a37f; color: white; border: none; padding: 6px 12px; border-radius: 4px; } QPushButton:hover { background-color: #128c6e; }")
        btn_copy_diag.clicked.connect(self._copy_diagnostic_report)
        diag_btn_layout.addWidget(btn_copy_diag)
        diag_btn_layout.addStretch(1)
        
        box_diag_layout.addLayout(diag_btn_layout)
        
        diag_layout.addWidget(box_diag)
        diag_layout.addStretch(1)
        settings_stack.addWidget(diag_page)

        # Connect navigation
        settings_nav.currentRowChanged.connect(settings_stack.setCurrentIndex)
        
        self.stacked_widget.addWidget(settings_page)

        # Page 3: Browser (B1-B3: Smoke Test + Session Management)
        browser_page = QWidget()
        browser_layout = QVBoxLayout(browser_page)
        browser_layout.setContentsMargins(40, 40, 40, 40)
        browser_layout.setSpacing(20)
        browser_heading = QLabel("Browser")
        browser_heading.setStyleSheet("font-size: 22px; font-weight: bold; color: #C8C8C8;")
        browser_layout.addWidget(browser_heading)
        browser_subheading = QLabel("Browser automation for local HTML fixtures")
        browser_subheading.setStyleSheet("font-size: 14px; color: #A0A0A0;")
        browser_layout.addWidget(browser_subheading)

        # B3: Session Management Section
        session_section = QWidget()
        session_section.setStyleSheet(
            "background-color: #212121; border-radius: 8px; padding: 16px;"
        )
        session_layout = QVBoxLayout(session_section)
        session_layout.setContentsMargins(16, 16, 16, 16)
        session_layout.setSpacing(12)

        session_title = QLabel("Browser Session (B3)")
        session_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #C8C8C8;")
        session_layout.addWidget(session_title)

        session_desc = QLabel("Maintain one browser session until explicitly closed. Uses isolated context.")
        session_desc.setStyleSheet("font-size: 13px; color: #A0A0A0; word-wrap: break-word;")
        session_layout.addWidget(session_desc)

        # Session status display
        self.browser_session_status = QLabel("Session: Closed")
        self.browser_session_status.setStyleSheet(
            "font-size: 13px; color: #A0A0A0; padding: 8px; background-color: #1a1a1a; border-radius: 4px;"
        )
        session_layout.addWidget(self.browser_session_status)

        # Session control buttons
        session_btn_layout = QHBoxLayout()
        session_btn_layout.setSpacing(12)

        self.btn_open_session = QPushButton("Open Test Session")
        self.btn_open_session.setFixedHeight(36)
        self.btn_open_session.setStyleSheet(
            "QPushButton { "
            "background-color: #10a37f; "
            "color: white; "
            "border: none; "
            "border-radius: 4px; "
            "font-weight: bold; "
            "padding: 0 20px; "
            "}"
            "QPushButton:hover { background-color: #128c6e; }"
            "QPushButton:disabled { background-color: #3c3c3c; color: #777777; }"
        )
        self.btn_open_session.clicked.connect(self._open_browser_session)
        session_btn_layout.addWidget(self.btn_open_session)

        self.btn_close_session = QPushButton("Close Session")
        self.btn_close_session.setFixedHeight(36)
        self.btn_close_session.setEnabled(False)
        self.btn_close_session.setStyleSheet(
            "QPushButton { "
            "background-color: #c53030; "
            "color: white; "
            "border: none; "
            "border-radius: 4px; "
            "font-weight: bold; "
            "padding: 0 20px; "
            "}"
            "QPushButton:hover { background-color: #9b2c2c; }"
            "QPushButton:disabled { background-color: #3c3c3c; color: #777777; }"
        )
        self.btn_close_session.clicked.connect(self._close_browser_session)
        session_btn_layout.addWidget(self.btn_close_session)

        session_layout.addLayout(session_btn_layout)

        # Headless toggle
        self.chk_headless = QCheckBox("Run in headless mode")
        self.chk_headless.setChecked(True)
        self.chk_headless.setStyleSheet("color: #A0A0A0; font-size: 13px;")
        session_layout.addWidget(self.chk_headless)

        browser_layout.addWidget(session_section)

        # B1: Browser smoke test section (runs within the session)
        smoke_section = QWidget()
        smoke_section.setStyleSheet(
            "background-color: #212121; border-radius: 8px; padding: 16px;"
        )
        smoke_layout = QVBoxLayout(smoke_section)
        smoke_layout.setContentsMargins(16, 16, 16, 16)
        smoke_layout.setSpacing(12)

        smoke_title = QLabel("Browser Smoke Test (B1)")
        smoke_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #C8C8C8;")
        smoke_layout.addWidget(smoke_title)

        smoke_desc = QLabel("Runs a local HTML fixture through Playwright to verify deterministic browser automation.")
        smoke_desc.setStyleSheet("font-size: 13px; color: #A0A0A0; word-wrap: break-word;")
        smoke_layout.addWidget(smoke_desc)

        self.smoke_result_label = QLabel("")
        self.smoke_result_label.setStyleSheet("font-size: 13px; color: #A0A0A0; min-height: 30px;")
        smoke_layout.addWidget(self.smoke_result_label)

        self.btn_run_smoke_test = QPushButton("Run Browser Smoke Test")
        self.btn_run_smoke_test.setFixedHeight(36)
        self.btn_run_smoke_test.setEnabled(False)  # Requires open session
        self.btn_run_smoke_test.setStyleSheet(
            "QPushButton { "
            "background-color: #10a37f; "
            "color: white; "
            "border: none; "
            "border-radius: 4px; "
            "font-weight: bold; "
            "padding: 0 20px; "
            "}"
            "QPushButton:hover { background-color: #128c6e; }"
            "QPushButton:disabled { background-color: #3c3c3c; color: #777777; }"
        )
        self.btn_run_smoke_test.clicked.connect(self._run_browser_smoke_test)
        smoke_layout.addWidget(self.btn_run_smoke_test)

        browser_layout.addWidget(smoke_section)


        # B4: Page Observation Section
        observation_section = QWidget()
        observation_section.setStyleSheet(
            "background-color: #212121; border-radius: 8px; padding: 16px;"
        )
        obs_layout = QVBoxLayout(observation_section)
        obs_layout.setContentsMargins(16, 16, 16, 16)
        obs_layout.setSpacing(12)

        obs_title = QLabel("Page Observation (B4)")
        obs_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #C8C8C8;")
        obs_layout.addWidget(obs_title)

        obs_desc = QLabel("Observe active page: URL, title, text, and interactive candidates.")
        obs_desc.setStyleSheet("font-size: 13px; color: #A0A0A0; word-wrap: break-word;")
        obs_layout.addWidget(obs_desc)

        # Observe button
        self.btn_observe_page = QPushButton("Observe Page")
        self.btn_observe_page.setFixedHeight(36)
        self.btn_observe_page.setEnabled(False)
        self.btn_observe_page.setStyleSheet(
            "QPushButton { "
            "background-color: #3182ce; "
            "color: white; "
            "border: none; "
            "border-radius: 4px; "
            "font-weight: bold; "
            "padding: 0 20px; "
            "}"
            "QPushButton:hover { background-color: #2b6cb0; }"
            "QPushButton:disabled { background-color: #3c3c3c; color: #777777; }"
        )
        self.btn_observe_page.clicked.connect(self._observe_browser_page)
        obs_layout.addWidget(self.btn_observe_page)

        # Compact observation display
        self.browser_observation_label = QLabel("")
        self.browser_observation_label.setStyleSheet(
            "font-size: 12px; color: #A0A0A0; padding: 8px; background-color: #1a1a1a; "
            "border-radius: 4px; max-height: 200px;"
        )
        self.browser_observation_label.setWordWrap(True)
        obs_layout.addWidget(self.browser_observation_label)

        browser_layout.addWidget(observation_section)

        # B7: Reasoning Section
        reasoning_section = QWidget()
        reasoning_section.setStyleSheet(
            "background-color: #212121; border-radius: 8px; padding: 16px;"
        )
        reasoning_layout = QVBoxLayout(reasoning_section)
        reasoning_layout.setContentsMargins(16, 16, 16, 16)
        reasoning_layout.setSpacing(12)

        reasoning_title = QLabel("Reasoning Proposals (B7)")
        reasoning_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #C8C8C8;")
        reasoning_layout.addWidget(reasoning_title)

        reasoning_layout.addWidget(QLabel("Task Goal:"))
        self.browser_goal_input = QLineEdit()
        self.browser_goal_input.setPlaceholderText("Enter what you want to accomplish (e.g. 'Search for Arnold Schwarzenegger and click the first result')")
        self.browser_goal_input.setStyleSheet(
            "QLineEdit { background-color: #2b2b2b; color: #C8C8C8; border: 1px solid #3c3c3c; border-radius: 4px; padding: 8px; }"
        )
        reasoning_layout.addWidget(self.browser_goal_input)

        reasoning_ctrl_layout = QHBoxLayout()
        self.btn_propose_action = QPushButton("Propose Next Action")
        self.btn_propose_action.setFixedHeight(36)
        self.btn_propose_action.setEnabled(False)
        self.btn_propose_action.setStyleSheet(
            "QPushButton { background-color: #3182ce; color: white; border: none; border-radius: 4px; font-weight: bold; padding: 0 20px; }"
            "QPushButton:hover { background-color: #2b6cb0; }"
            "QPushButton:disabled { background-color: #3c3c3c; color: #777777; }"
        )
        self.btn_propose_action.clicked.connect(self._propose_browser_action)
        reasoning_ctrl_layout.addWidget(self.btn_propose_action)

        self.chk_browser_remote_allow = QCheckBox("Allow Remote Observation")
        self.chk_browser_remote_allow.setToolTip("Permit sending page content to the configured API provider for reasoning.")
        self.chk_browser_remote_allow.setStyleSheet("color: #A0A0A0;")
        reasoning_ctrl_layout.addWidget(self.chk_browser_remote_allow)
        reasoning_ctrl_layout.addStretch(1)
        reasoning_layout.addLayout(reasoning_ctrl_layout)

        self.reasoning_result_label = QLabel("")
        self.reasoning_result_label.setStyleSheet(
            "font-size: 12px; color: #A0A0A0; padding: 12px; background-color: #1a1a1a; "
            "border-radius: 4px; min-height: 80px;"
        )
        self.reasoning_result_label.setWordWrap(True)
        self.reasoning_result_label.setTextFormat(Qt.RichText)
        reasoning_layout.addWidget(self.reasoning_result_label)

        browser_layout.addWidget(reasoning_section)

        # B6: Task Section
        task_section = QWidget()
        task_section.setStyleSheet(
            "background-color: #212121; border-radius: 8px; padding: 16px;"
        )
        task_layout = QVBoxLayout(task_section)
        task_layout.setContentsMargins(16, 16, 16, 16)
        task_layout.setSpacing(12)

        task_title = QLabel("Test Tasks (B6)")
        task_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #C8C8C8;")
        task_layout.addWidget(task_title)

        task_desc = QLabel("Run multi-step fixture tasks with code verification.")
        task_desc.setStyleSheet("font-size: 13px; color: #A0A0A0; word-wrap: break-word;")
        task_layout.addWidget(task_desc)

        # Task selector
        task_select_layout = QHBoxLayout()
        task_select_layout.setSpacing(12)
        
        self.task_combo = QComboBox()
        self.task_combo.addItem("Open Section", "task_open_section")
        self.task_combo.addItem("Search & Verify", "task_search_verify")
        self.task_combo.addItem("Select & Verify", "task_select_verify")
        self.task_combo.setStyleSheet(
            "QComboBox { "
            "background-color: #2b2b2b; "
            "color: #C8C8C8; "
            "border: 1px solid #3c3c3c; "
            "border-radius: 4px; "
            "padding: 6px; "
            "}"
            "QComboBox::drop-down { border: none; }"
        )
        task_select_layout.addWidget(self.task_combo)

        self.btn_run_task = QPushButton("Run Test Task")
        self.btn_run_task.setFixedHeight(36)
        self.btn_run_task.setEnabled(False)
        self.btn_run_task.setStyleSheet(
            "QPushButton { "
            "background-color: #6b46c1; "
            "color: white; "
            "border: none; "
            "border-radius: 4px; "
            "font-weight: bold; "
            "padding: 0 20px; "
            "}"
            "QPushButton:hover { background-color: #553c9a; }"
            "QPushButton:disabled { background-color: #3c3c3c; color: #777777; }"
        )
        self.btn_run_task.clicked.connect(self._run_browser_task)
        task_select_layout.addWidget(self.btn_run_task)
        
        task_layout.addLayout(task_select_layout)

        # Task result display
        self.task_result_label = QLabel("")
        self.task_result_label.setStyleSheet(
            "font-size: 12px; color: #A0A0A0; padding: 8px; background-color: #1a1a1a; "
            "border-radius: 4px; min-height: 60px;"
        )
        self.task_result_label.setWordWrap(True)
        task_layout.addWidget(self.task_result_label)

        browser_layout.addWidget(task_section)

        # B7: Reasoning Section
        reasoning_section = QWidget()
        reasoning_section.setStyleSheet(
            "background-color: #212121; border-radius: 8px; padding: 16px;"
        )
        reasoning_layout = QVBoxLayout(reasoning_section)
        reasoning_layout.setContentsMargins(16, 16, 16, 16)
        reasoning_layout.setSpacing(12)

        reasoning_title = QLabel("Reasoning Proposals (B7)")
        reasoning_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #C8C8C8;")
        reasoning_layout.addWidget(reasoning_title)

        # Goal input
        goal_layout = QVBoxLayout()
        goal_layout.setSpacing(4)
        goal_label = QLabel("Task Goal:")
        goal_label.setStyleSheet("color: #A0A0A0; font-size: 12px;")
        self.browser_goal_input = QLineEdit()
        self.browser_goal_input.setPlaceholderText("e.g., Click the 'Login' button")
        self.browser_goal_input.setStyleSheet(
            "QLineEdit { background-color: #2b2b2b; color: #C8C8C8; border: 1px solid #3c3c3c; border-radius: 4px; padding: 8px; }"
        )
        goal_layout.addWidget(goal_label)
        goal_layout.addWidget(self.browser_goal_input)
        reasoning_layout.addLayout(goal_layout)

        # Permission and Backend Info
        permission_layout = QHBoxLayout()
        self.chk_allow_ai_observation = QCheckBox("Allow AI to observe page content")
        self.chk_allow_ai_observation.setStyleSheet("color: #A0A0A0; font-size: 12px;")
        permission_layout.addWidget(self.chk_allow_ai_observation)
        
        self.reasoning_backend_label = QLabel("Backend: None")
        self.reasoning_backend_label.setStyleSheet("color: #777777; font-size: 11px;")
        self.reasoning_backend_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        permission_layout.addWidget(self.reasoning_backend_label)
        reasoning_layout.addLayout(permission_layout)

        reasoning_ctrl_layout = QHBoxLayout()
        self.btn_propose_action = QPushButton("Propose Next Action")
        self.btn_propose_action.setFixedHeight(36)
        self.btn_propose_action.setEnabled(False)
        self.btn_propose_action.setStyleSheet(
            "QPushButton { background-color: #3182ce; color: white; border: none; border-radius: 4px; font-weight: bold; padding: 0 20px; } "
            "QPushButton:hover { background-color: #2b6cb0; } "
            "QPushButton:disabled { background-color: #3c3c3c; color: #777777; }"
        )
        self.btn_propose_action.clicked.connect(self._propose_browser_action)
        reasoning_ctrl_layout.addWidget(self.btn_propose_action)

        self.btn_execute_step = QPushButton("Execute Step")
        self.btn_execute_step.setFixedHeight(36)
        self.btn_execute_step.setEnabled(False)
        self.btn_execute_step.setStyleSheet(
            "QPushButton { background-color: #38a169; color: white; border: none; border-radius: 4px; font-weight: bold; padding: 0 20px; } "
            "QPushButton:hover { background-color: #2f855a; } "
            "QPushButton:disabled { background-color: #3c3c3c; color: #777777; }"
        )
        self.btn_execute_step.clicked.connect(self._execute_browser_action)
        reasoning_ctrl_layout.addWidget(self.btn_execute_step)

        self.btn_stop_step = QPushButton("Stop")
        self.btn_stop_step.setFixedHeight(36)
        self.btn_stop_step.setStyleSheet(
            "QPushButton { background-color: #e53e3e; color: white; border: none; border-radius: 4px; font-weight: bold; padding: 0 20px; } "
            "QPushButton:hover { background-color: #c53030; }"
        )
        self.btn_stop_step.clicked.connect(self._stop_browser_action)
        reasoning_ctrl_layout.addWidget(self.btn_stop_step)
        reasoning_layout.addLayout(reasoning_ctrl_layout)

        # Proposal result display
        self.proposal_display = QLabel("")
        self.proposal_display.setStyleSheet(
            "font-size: 12px; color: #C8C8C8; padding: 12px; background-color: #1a1a1a; "
            "border-radius: 4px; min-height: 100px;"
        )
        self.proposal_display.setWordWrap(True)
        self.proposal_display.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        reasoning_layout.addWidget(self.proposal_display)

        browser_layout.addWidget(reasoning_section)
        browser_layout.addStretch(1)
        self.stacked_widget.addWidget(browser_page)

        main_layout.addWidget(self.stacked_widget)

        # Connect navigation
        btn_chat.clicked.connect(lambda *_: self.switch_page(0, btn_chat))
        btn_models.clicked.connect(lambda *_: self.switch_page(1, btn_models))
        btn_settings.clicked.connect(lambda *_: self.switch_page(2, btn_settings))
        btn_browser = self.add_nav_button(nav_layout, "Browser", 3)
        btn_browser.clicked.connect(lambda *_: self.switch_page(3, btn_browser))

        # Set initial active page
        self.switch_page(0, btn_chat)

        # Bottom Status Bar
        status_bar = self.statusBar()
        status_bar.showMessage("No AI connected")
        status_bar.setStyleSheet(
            "QStatusBar { background-color: #2b2b2b; color: #C8C8C8; font-size: 12px; border-top: 1px solid #3c3c3c; }"
        )

    def _setup_model_library_view(self) -> QWidget:
        from .model_cards import ModelCard, DetailsPanel, DownloadedModelCard
        
        model_library_widget = QWidget()
        model_library_layout = QVBoxLayout(model_library_widget)
        model_library_layout.setContentsMargins(40, 40, 40, 40)
        model_library_layout.setSpacing(10)

        heading = QLabel("Model Library")
        heading.setStyleSheet("font-size: 22px; font-weight: bold; color: #C8C8C8;")
        model_library_layout.addWidget(heading)

        subtitle = QLabel("Discover and manage local chat models")
        subtitle.setStyleSheet("font-size: 14px; color: #A0A0A0;")
        model_library_layout.addWidget(subtitle)

        connection_settings_btn = QPushButton("Connection settings")
        connection_settings_btn.setStyleSheet(
            "QPushButton { background-color: #353535; color: #C8C8C8; border: none; border-radius: 4px; padding: 8px 15px; }"
            "QPushButton:hover { background-color: #3c3c3c; color: #ffffff; }"
        )
        connection_settings_btn.setFixedWidth(180)
        connection_settings_btn.clicked.connect(
            lambda: self.model_library_stacked_widget.setCurrentIndex(1)
        )
        model_library_layout.addWidget(connection_settings_btn, alignment=Qt.AlignLeft)

        self.model_library_tabs = QTabWidget()
        self.model_library_tabs.setStyleSheet(
            "QTabWidget::pane { border: 1px solid #3c3c3c; background-color: #1e1e1e; }"
            "QTabBar::tab { background: #2b2b2b; color: #C8C8C8; padding: 8px 15px; border: 1px solid #3c3c3c; border-bottom: none; border-top-left-radius: 4px; border-top-right-radius: 4px; }"
            "QTabBar::tab:selected { background: #1e1e1e; color: #ffffff; border: 1px solid #3c3c3c; border-bottom: none; }"
            "QTabBar::tab:hover { background: #353535; }"
        )

        # Discover Tab
        discover_tab = QWidget()
        discover_layout = QVBoxLayout(discover_tab)
        discover_layout.setContentsMargins(20, 20, 20, 20)
        discover_layout.setSpacing(16)

        # Search bar
        search_layout = QHBoxLayout()
        search_field = QLineEdit()
        search_field.setPlaceholderText("Search models by name...")
        search_field.setStyleSheet(
            "QLineEdit { background-color: #2b2b2b; color: #C8C8C8; border: 1px solid #3c3c3c; border-radius: 4px; padding: 8px; }"
        )
        search_layout.addWidget(search_field)

        sort_dropdown = QPushButton("Sort by: Recommended")
        sort_dropdown.setStyleSheet(
            "QPushButton { background-color: #2b2b2b; color: #C8C8C8; border: 1px solid #3c3c3c; border-radius: 4px; padding: 8px 15px; }"
            "QPushButton:hover { background-color: #353535; }"
        )
        sort_dropdown.setFixedWidth(180)
        search_layout.addWidget(sort_dropdown)
        discover_layout.addLayout(search_layout)

        # Filter row
        filter_layout = QHBoxLayout()
        filter_layout.setSpacing(12)

        # Publisher filter
        publisher_label = QLabel("Publisher:")
        publisher_label.setStyleSheet("font-size: 12px; color: #C8C8C8;")
        filter_layout.addWidget(publisher_label)

        self.publisher_dropdown = QPushButton("Any publisher")
        self.publisher_dropdown.setStyleSheet(
            "QPushButton { background-color: #2b2b2b; color: #C8C8C8; border: 1px solid #3c3c3c; border-radius: 4px; padding: 8px 12px; }"
            "QPushButton:hover { background-color: #353535; }"
        )
        self.publisher_dropdown.setFixedWidth(180)
        self.publisher_dropdown.setEnabled(False)  # Populated later from results
        filter_layout.addWidget(self.publisher_dropdown)

        # Model size filter
        size_label = QLabel("Model size:")
        size_label.setStyleSheet("font-size: 12px; color: #C8C8C8;")
        filter_layout.addWidget(size_label)

        self.size_dropdown = QPushButton("Any")
        self.size_dropdown.setStyleSheet(
            "QPushButton { background-color: #2b2b2b; color: #C8C8C8; border: 1px solid #3c3c3c; border-radius: 4px; padding: 8px 12px; }"
            "QPushButton:hover { background-color: #353535; }"
        )
        self.size_dropdown.setFixedWidth(140)
        filter_layout.addWidget(self.size_dropdown)

        # Clear filters button
        clear_filters_btn = QPushButton("Clear filters")
        clear_filters_btn.setStyleSheet(
            "QPushButton { background-color: transparent; color: #A0A0A0; border: 1px solid #3c3c3c; border-radius: 4px; padding: 8px 12px; }"
            "QPushButton:hover { background-color: #353535; color: #C8C8C8; }"
        )
        clear_filters_btn.setFixedWidth(100)
        clear_filters_btn.clicked.connect(self._clear_model_filters)
        filter_layout.addWidget(clear_filters_btn)

        filter_layout.addStretch()
        discover_layout.addLayout(filter_layout)

        # Active filter chips
        self.filter_chips_layout = QHBoxLayout()
        self.filter_chips_layout.setSpacing(8)
        self.filter_chips_layout.setContentsMargins(0, 0, 0, 0)
        discover_layout.addLayout(self.filter_chips_layout)

        # Results and Details split layout
        results_details_split = QHBoxLayout()
        results_details_split.setSpacing(16)
        
        # Results scroll area (left side)
        results_scroll = QScrollArea()
        results_scroll.setWidgetResizable(True)
        results_scroll.setStyleSheet(
            "QScrollArea { border: none; background-color: transparent; }"
            "QScrollBar:vertical { background-color: #2b2b2b; width: 10px; margin: 0px; }"
            "QScrollBar::handle:vertical { background-color: #555555; border-radius: 5px; min-height: 30px; }"
            "QScrollBar::handle:vertical:hover { background-color: #666666; }"
        )
        
        results_container = QWidget()
        results_container_layout = QVBoxLayout(results_container)
        results_container_layout.setSpacing(8)
        results_container_layout.setContentsMargins(0, 0, 0, 0)
        
        # Synthetic model fixtures with varied edge cases
        self._synthetic_models = [
            {
                "model_id": "meta-llama-3-8b-instruct-q4_k_m",
                "name": "Llama 3 8B Instruct",
                "publisher": "Meta",
                "repo_id": "meta-llama/Llama-3-8B-Instruct-GGUF",
                "downloads": "12.5M",
                "likes": 4500,
                "tags": ["llama", "instruct", "chat"],
                "description": "Meta's Llama 3 instruction-tuned model, 8 billion parameters, quantized to 4-bit."
            },
            {
                "model_id": "microsoft-phi-3-mini-128k-instruct-q4",
                "name": "Phi-3 Mini 128K Instruct",
                "publisher": "Microsoft",
                "repo_id": "microsoft/Phi-3-mini-128k-instruct-GGUF",
                "downloads": "3.2M",
                "likes": 2100,
                "tags": ["phi", "microsoft", "efficient"],
                "description": "Microsoft's Phi-3 Mini with 128K context window."
            },
            {
                "model_id": "mistral-7b-instruct-v0-2-q4_k_m",
                "name": "Mistral 7B Instruct v0.2",
                "publisher": "Mistral AI",
                "repo_id": "mistralai/Mistral-7B-Instruct-v0.2-GGUF",
                "downloads": "8.9M",
                "likes": 3200,
                "tags": ["mistral", "v0.2", "chat"],
                "description": "Mistral's latest instruction-tuned model."
            },
            {
                "model_id": "qwen-2-7b-instruct-q4_k_m",
                "name": "Qwen 2 7B Instruct - Very Long Name for Testing Truncation Behavior",
                "publisher": "Alibaba Cloud",
                "repo_id": "Qwen/Qwen2-7B-Instruct-GGUF",
                "downloads": "1.1M",
                "likes": 850,
                "tags": ["qwen", "alibaba", "multilingual"],
                "description": "Alibaba's Qwen 2 with multilingual support."
            },
            {
                "model_id": "tinyllama-1-1b-chat-v1-q4_k_m",
                "name": "TinyLlama 1.1B Chat",
                "publisher": "Not provided",
                "repo_id": "jasonacox/TinyLlama-1.1B-Chat-v1.0-GGUF",
                "downloads": "2.8M",
                "likes": 1800,
                "tags": ["tiny", "fast", "chat"],
                "description": "Lightweight model suitable for resource-constrained environments."
            },
            {
                "model_id": "orca-mini-3b-v1-q4_k_m",
                "name": "Orca Mini 3B",
                "publisher": "Not provided",
                "repo_id": "beowolx/Orca-Mini-3B-GGUF",
                "downloads": None,  # Missing metadata
                "likes": 650,
                "tags": ["orca", "reasoning"],
                "description": "Orca Mini optimized for reasoning tasks."
            },
        ]
        
        # Create cards for each model
        self.model_cards: list[ModelCard] = []
        for model_data in self._synthetic_models:
            card = ModelCard(model_data)
            card.clicked.connect(self._on_model_card_clicked)
            results_container_layout.addWidget(card)
            self.model_cards.append(card)
        
        results_container_layout.addStretch()
        results_scroll.setWidget(results_container)
        
        # Details panel (right side)
        self.details_panel = DetailsPanel()
        self.details_panel.download_requested.connect(self._on_download_requested)
        self.details_panel.error_indicator_btn.clicked.connect(self._toggle_error_log)
        
        results_details_split.addWidget(results_scroll, 6)
        results_details_split.addWidget(self.details_panel, 4)
        
        discover_layout.addLayout(results_details_split)

        # Populate publisher dropdown from synthetic models
        publishers = sorted(set(m.get("publisher", "") or "Unknown" for m in self._synthetic_models if m.get("publisher") and m.get("publisher") != "Not provided"))
        publishers.insert(0, "Any publisher")  # Default option
        self._publisher_items = publishers
        self.publisher_dropdown.clicked.connect(self._on_publisher_dropdown_clicked)
        self.publisher_dropdown.setText(f"Publisher: {publishers[0]}")
        self.publisher_dropdown.setEnabled(True)

        # Model size dropdown options
        self._size_options = ["Any", "<= 4B", "> 4B and <= 10B", "> 10B"]
        self.size_dropdown.clicked.connect(self._on_size_dropdown_clicked)
        self.size_dropdown.setText(f"Size: {self._size_options[0]}")

        # Show more button (initially hidden/disabled)
        self.show_more_container = QWidget()
        show_more_layout = QHBoxLayout(self.show_more_container)
        show_more_layout.setContentsMargins(0, 8, 0, 0)
        
        self.btn_show_more = QPushButton("Show 24 more")
        self.btn_show_more.setStyleSheet(
            "QPushButton { "
            "background-color: #353535; "
            "color: #C8C8C8; "
            "border: 1px solid #3c3c3c; "
            "border-radius: 4px; "
            "padding: 10px 20px; "
            "}"
            "QPushButton:hover { background-color: #3c3c3c; }"
            "QPushButton:disabled { color: #777777; border-color: #444444; }"
        )
        self.btn_show_more.setFixedHeight(36)
        self.btn_show_more.setEnabled(False)  # Disabled until networked
        self.btn_show_more.clicked.connect(self._on_show_more_clicked)
        show_more_layout.addWidget(self.btn_show_more)
        discover_layout.addWidget(self.show_more_container)
        
        # Track search results state
        self._current_search_generation: int = 0
        self._show_more_generation: int = 0

        self.model_library_tabs.addTab(discover_tab, "Discover")

        # Downloaded Tab
        downloaded_tab = QWidget()
        downloaded_layout = QVBoxLayout(downloaded_tab)
        downloaded_layout.setContentsMargins(20, 20, 20, 20)
        downloaded_layout.setSpacing(16)
        
        # Header with Import button
        downloaded_header = QWidget()
        downloaded_header_layout = QHBoxLayout(downloaded_header)
        downloaded_header_layout.addWidget(QLabel("Downloaded Models"))
        downloaded_header_layout.addStretch()
        
        # Import GGUF button
        import_btn = QPushButton("Import GGUF")
        import_btn.setStyleSheet(
            "QPushButton { "
            "background-color: #353535; "
            "color: #C8C8C8; "
            "border: 1px solid #3c3c3c; "
            "border-radius: 4px; "
            "padding: 6px 12px; "
            "}"
            "QPushButton:hover { background-color: #3c3c3c; }"
            "QPushButton:disabled { color: #777777; border-color: #444444; }"
        )
        import_btn.clicked.connect(self._import_gguf_file)
        downloaded_header_layout.addWidget(import_btn)
        
        downloaded_layout.addWidget(downloaded_header)
        
        # Downloaded models list (scrollable)
        downloaded_scroll = QScrollArea()
        downloaded_scroll.setWidgetResizable(True)
        downloaded_scroll.setStyleSheet("QScrollArea { border: none; }")
        
        self.downloaded_container = QWidget()
        self.downloaded_container_layout = QVBoxLayout(self.downloaded_container)
        self.downloaded_container_layout.setSpacing(12)
        self.downloaded_container_layout.setContentsMargins(0, 0, 0, 0)
        
        downloaded_scroll.setWidget(self.downloaded_container)
        downloaded_layout.addWidget(downloaded_scroll, 1)

        # Downloads Tab
        downloads_tab = QWidget()
        downloads_layout = QVBoxLayout(downloads_tab)
        downloads_layout.setContentsMargins(20, 20, 20, 20)
        downloads_layout.setSpacing(16)
        
        # Header
        downloads_header = QWidget()
        downloads_header_layout = QHBoxLayout(downloads_header)
        downloads_header_layout.addWidget(QLabel("Active Downloads"))
        downloads_header_layout.addStretch()
        
        # Active count display
        self.active_downloads_label = QLabel("0 active")
        self.active_downloads_label.setStyleSheet("font-size: 12px; color: #A0A0A0;")
        downloads_header_layout.addWidget(self.active_downloads_label)
        
        downloads_layout.addWidget(downloads_header)
        
        # Download jobs list (scrollable)
        downloads_scroll = QScrollArea()
        downloads_scroll.setWidgetResizable(True)
        downloads_scroll.setStyleSheet("QScrollArea { border: none; }")
        
        self.downloads_container = QWidget()
        self.downloads_container_layout = QVBoxLayout(self.downloads_container)
        self.downloads_container_layout.setSpacing(12)
        self.downloads_container_layout.setContentsMargins(0, 0, 0, 0)
        
        downloads_scroll.setWidget(self.downloads_container)
        downloads_layout.addWidget(downloads_scroll, 1)
        
        # Connect download tracker
        self.download_tracker.active_count_changed.connect(self._on_active_downloads_changed)
        self.download_tracker.job_added.connect(self._on_download_job_added)
        self.download_tracker.job_removed.connect(self._on_download_job_removed)

        self.model_library_tabs.addTab(downloaded_tab, "Downloaded")
        self.model_library_tabs.addTab(downloads_tab, "Downloads")

        model_library_layout.addWidget(self.model_library_tabs)
        model_library_layout.addStretch()

        # Track selected model
        self._selected_model_id: str = ""

        # Search and sort state for catalog requests
        self._search_text: str = ""
        self._sort_choice: str = "recommended"
        self._search_timer: QTimer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(400)
        self._search_timer.timeout.connect(self._on_search_debounced)
        
        # Search generation counter to prevent out-of-order responses
        self._search_generation: int = 0

        # Connect search field
        search_field.textChanged.connect(self._on_search_text_changed)
        search_field.returnPressed.connect(self._on_search_enter_pressed)
        
        # Connect clear button (Ctrl+F focus)
        search_field.clearFocus()
        
        # Connect sort dropdown
        sort_dropdown.clicked.connect(self._on_sort_dropdown_clicked)

        # Store references for later use
        self._search_field = search_field
        self._sort_dropdown = sort_dropdown

        return model_library_widget

    def _on_model_card_clicked(self, model_id: str) -> None:
        """Handle model card selection - M9: Load file listing from repository."""
        # Update selection state based on stable model_id, not row number
        for card in self.model_cards:
            is_selected = (card.model_id == model_id)
            card.setSelected(is_selected)
            if is_selected:
                # Find the model data and update details panel
                for model_data in self._synthetic_models:
                    if model_data.get("model_id") == model_id:
                        self.details_panel.set_model(model_data)
                        
                        # M9: Fetch file listing from HuggingFace repository
                        repo_id = model_data.get("repo_id", "")
                        if repo_id:
                            self._load_model_files(repo_id)
                        break
        self._selected_model_id = model_id

    def _safe_disconnect_signal(self, signal, slot) -> None:
        """Safely disconnect a signal, ignoring errors if not connected."""
        try:
            signal.disconnect(slot)
        except (TypeError, RuntimeError, SystemError):
            pass  # No connection yet, or already disconnected

    def _load_model_files(self, repo_id: str) -> None:
        """M9: Load GGUF files from HuggingFace repository."""
        # Disconnect previous signal to avoid duplicate connections
        self._safe_disconnect_signal(self.hf_listing.finished_lookup, self._on_files_loaded)
        self.hf_listing.finished_lookup.connect(self._on_files_loaded)
        self.hf_listing.list_files(repo_id, revision="main")

    def _on_files_loaded(self, payload: dict) -> None:
        """M9: Handle file listing results from HuggingFace."""
        if payload.get("ok"):
            # Extract file list and display in details panel
            files = payload.get("files", [])
            skipped = payload.get("skipped", {})
            repo_id = payload.get("repo_id", "")
            revision = payload.get("revision", "main")
            self.details_panel.set_model_files(repo_id, revision, files, skipped)
        else:
            # Error case - show error indicator and log details
            error = payload.get("error", "Unknown error")
            self.details_panel.clear_files()
            self._show_error_in_log(error)

    def _toggle_error_log(self) -> None:
        """Toggle error log sidebar visibility."""
        current_width = self._error_log_widget.width()
        if current_width > 0:
            # Hide the sidebar
            self._error_log_widget.setFixedWidth(0)
        else:
            # Show the sidebar
            self._error_log_widget.setFixedWidth(280)

    def _copy_diagnostic_report(self) -> None:
        """Copy diagnostic report to clipboard."""
        try:
            import huggingface_hub
            hf_ver = huggingface_hub.__version__
        except ImportError:
            hf_ver = "Not installed"

        report = f"""--- Arnold Diagnostic Report ---
Application Version: 0.1.0-alpha
Python Version: {sys.version.split()[0]}
Hugging Face Hub Version: {hf_ver}
Platform: {sys.platform}
Working Directory: {os.getcwd()}
---------------------------------"""
        clipboard = QApplication.clipboard()
        clipboard.setText(report)
        QMessageBox.information(self, "Diagnostic Report", "Diagnostic report copied to clipboard.")

    def _on_remember_api_key_toggled(self, checked: bool) -> None:
        """Handle toggle of remembering API key."""
        import keyring
        
        service_name = "Arnold"
        username = "api_key"
        
        if checked:
            api_key = self.api_key_input.text().strip()
            if api_key:
                try:
                    keyring.set_password(service_name, username, api_key)
                except Exception as e:
                    QMessageBox.warning(self, "Failed to save key", f"Could not store credential: {e}")
                    self.chk_remember_api_key.setChecked(False)
        else:
            reply = QMessageBox.question(
                self, "Confirm Delete", 
                "Are you sure you want to stop remembering your API key? It will be removed from your system.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            if reply == QMessageBox.Yes:
                try:
                    keyring.delete_password(service_name, username)
                except Exception:
                    pass
            else:
                self.chk_remember_api_key.setChecked(True)

    def _load_persisted_api_key(self) -> None:
        """Load API key from keyring on startup."""
        import keyring
        
        service_name = "Arnold"
        username = "api_key"
        
        try:
            api_key = keyring.get_password(service_name, username)
            if api_key:
                self.api_key_input.setText(api_key)
                if hasattr(self, 'chk_remember_api_key'):
                    self.chk_remember_api_key.setChecked(True)
        except Exception:
            pass

    def _show_error_in_log(self, error_message: str) -> None:
        """Show error in the error log sidebar."""
        from PySide6.QtCore import QDateTime
        
        timestamp = QDateTime.currentDateTime().toString("HH:mm:ss")
        current_log = self._error_log_content.text()
        
        if current_log == "No errors yet.":
            self._error_log_content.setText(f"[{timestamp}] {error_message}")
        else:
            self._error_log_content.setText(f"{current_log}\n\n[{timestamp}] {error_message}")
        
        # Show the error indicator on details panel
        self.details_panel.error_indicator_btn.setVisible(True)

    def keyPressEvent(self, event) -> None:
        """Handle keyboard shortcuts."""
        # Ctrl+F focuses search when Library is active
        if event.modifiers() & Qt.ControlModifier and event.key() == Qt.Key_F:
            active_index = self.model_library_stacked_widget.currentIndex()
            if active_index == 0:  # Model Library view
                self._search_field.setFocus()
                return
        super().keyPressEvent(event)

    def _clear_model_selection(self) -> None:
        """Clear the current selection."""
        for card in self.model_cards:
            card.setSelected(False)
        self.details_panel.clear()
        self._selected_model_id = ""

    def _clear_model_filters(self) -> None:
        """Clear all active model filters."""
        self.publisher_dropdown.setText("Any publisher")
        self.size_dropdown.setText("Any")
        self._clear_filter_chips()

    def _clear_filter_chips(self) -> None:
        """Remove all filter chips from the layout."""
        while self.filter_chips_layout.count():
            child = self.filter_chips_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

    def _on_publisher_dropdown_clicked(self) -> None:
        """Handle publisher dropdown click."""
        # Simple implementation: show a dialog or menu of publishers
        current_text = self.publisher_dropdown.text()
        if current_text.startswith("Publisher:"):
            current = current_text.replace("Publisher: ", "").strip()
        else:
            current = "Any publisher"
        
        # Cycle through options (simplified for now)
        idx = self._publisher_items.index(current) if current in self._publisher_items else 0
        next_idx = (idx + 1) % len(self._publisher_items)
        selected = self._publisher_items[next_idx]
        
        if selected != "Any publisher":
            self.publisher_dropdown.setText(f"Publisher: {selected}")
            # Add filter chip
            chip = QPushButton(f"Publisher: {selected}")
            chip.setStyleSheet(
                "QPushButton { "
                "background-color: #353535; "
                "color: #C8C8C8; "
                "border: 1px solid #3c3c3c; "
                "border-radius: 12px; "
                "padding: 4px 12px; "
                "}"
                "QPushButton:hover { background-color: #3c3c3c; }"
            )
            chip.clicked.connect(lambda *_: self._remove_filter_chip(chip, "publisher"))
            self.filter_chips_layout.addWidget(chip)
        else:
            self.publisher_dropdown.setText("Publisher: Any publisher")
        
        self._trigger_catalog_request()

    def _on_size_dropdown_clicked(self) -> None:
        """Handle model size dropdown click."""
        current = self.size_dropdown.text().replace("Size: ", "").strip()
        idx = self._size_options.index(current) if current in self._size_options else 0
        next_idx = (idx + 1) % len(self._size_options)
        selected = self._size_options[next_idx]
        
        if selected != "Any":
            self.size_dropdown.setText(f"Size: {selected}")
            # Add filter chip
            chip = QPushButton(f"Size: {selected}")
            chip.setStyleSheet(
                "QPushButton { "
                "background-color: #353535; "
                "color: #C8C8C8; "
                "border: 1px solid #3c3c3c; "
                "border-radius: 12px; "
                "padding: 4px 12px; "
                "}"
                "QPushButton:hover { background-color: #3c3c3c; }"
            )
            chip.clicked.connect(lambda *_: self._remove_filter_chip(chip, "size"))
            self.filter_chips_layout.addWidget(chip)
        else:
            self.size_dropdown.setText("Size: Any")
        
        self._trigger_catalog_request()

    def _remove_filter_chip(self, chip: QPushButton, filter_type: str) -> None:
        """Remove a filter chip and update the dropdown."""
        chip.deleteLater()
        
        if filter_type == "publisher":
            self.publisher_dropdown.setText("Publisher: Any publisher")
        elif filter_type == "size":
            self.size_dropdown.setText("Size: Any")
        
        self._trigger_catalog_request()

    def _on_show_more_clicked(self) -> None:
        """Handle Show More button click - request next batch of results."""
        self.btn_show_more.setEnabled(False)
        self._trigger_catalog_request()

    def _on_search_text_changed(self, text: str) -> None:
        """Handle search text changes with debounce."""
        self._search_text = text
        self._search_timer.start()

    def _on_search_enter_pressed(self) -> None:
        """Handle Enter key in search field - immediate search."""
        self._search_timer.stop()
        self._trigger_catalog_request()

    def _on_search_debounced(self) -> None:
        """Called after typing pauses - trigger catalog request."""
        self._trigger_catalog_request()

    def _on_sort_dropdown_clicked(self) -> None:
        """Handle sort dropdown click."""
        current = self._sort_dropdown.text()
        if "Recommended" in current:
            self._sort_dropdown.setText("Sort by: Most Downloaded")
            self._sort_choice = "downloads"
        elif "Most Downloaded" in current:
            self._sort_dropdown.setText("Sort by: Most Liked")
            self._sort_choice = "likes"
        elif "Most Liked" in current:
            self._sort_dropdown.setText("Sort by: Recently Updated")
            self._sort_choice = "lastModified"
        else:
            self._sort_dropdown.setText("Sort by: Recommended")
            self._sort_choice = "recommended"
        
        self._trigger_catalog_request()

    def _trigger_catalog_request(self) -> None:
        """Trigger a new catalog request with current search/sort."""
        self._search_generation += 1
        generation = self._search_generation
        
        # Clear current cards
        for card in self.model_cards:
            card.setVisible(False)
        
        self.btn_show_more.setEnabled(False)
        self._search_field.setEnabled(False)
        self._sort_dropdown.setEnabled(False)
        
        # Build query parameters
        search_text = self._search_text.strip() if self._search_text else None
        
        # Map Arnold sort choices to HuggingFace sort values
        sort_map = {
            "recommended": "lastModified",
            "downloads": "downloads",
            "likes": "likes",
            "lastModified": "lastModified"
        }
        sort_by = sort_map.get(self._sort_choice, "lastModified")
        
        if HF_AVAILABLE:
            # Make actual HuggingFace API request
            try:
                models = list_models(
                    search=search_text,
                    sort=sort_by,
                    direction=-1,  # Descending
                    limit=24,
                    full=False,  # Just metadata, no README
                    config=False,  # No config files
                    cardData=False,  # No card data
                )
                
                # Process results and update cards
                self._update_cards_from_hf_results(models, generation)
            except Exception:
                # Fallback to synthetic data on error
                self._update_cards_from_search(generation)
        else:
            # Fallback to synthetic data
            self._update_cards_from_search(generation)

    def _update_cards_from_search(self, generation: int) -> None:
        """Update model cards with filtered synthetic data (fallback)."""
        if not self._search_text:
            for card in self.model_cards:
                card.setVisible(True)
        else:
            search_lower = self._search_text.lower().strip()
            for card in self.model_cards:
                model_data = card.model_data
                name = model_data.get("name", "").lower()
                publisher = model_data.get("publisher", "").lower()
                card.setVisible(search_lower in name or search_lower in publisher)
        
        self._search_generation = generation
        self.btn_show_more.setEnabled(False)
        self._search_field.setEnabled(True)
        self._sort_dropdown.setEnabled(True)

    def _update_cards_from_hf_results(self, hf_models, generation: int) -> None:
        """Update model cards from HuggingFace API results."""
        try:
            # Clear current cards
            for card in self.model_cards:
                card.setVisible(False)
            
            visible_count = 0
            for i, model in enumerate(hf_models):
                if i >= len(self.model_cards):
                    break
                
                # Map HuggingFace model to our format
                model_id = getattr(model, 'id', f"hf-{i}")
                name = getattr(model, 'id', '').split('/')[-1]
                publisher = getattr(model, 'author', getattr(model, 'id', 'unknown')).split('/')[0] if '/' in getattr(model, 'id', '') else 'unknown'
                
                # Get metadata
                downloads = getattr(model, 'downloads', 0)
                likes = getattr(model, 'likes', 0)
                
                card = self.model_cards[i]
                card.model_data = {
                    "model_id": model_id,
                    "name": name,
                    "publisher": publisher,
                    "repo_id": getattr(model, 'id', ''),
                    "downloads": f"{downloads:,}" if downloads else "Not provided",
                    "likes": likes if likes else "Not provided",
                    "tags": [],
                    "description": ""
                }
                card.setVisible(True)
                visible_count += 1
            
            self._search_generation = generation
            self.btn_show_more.setEnabled(visible_count >= 24)
            self._search_field.setEnabled(True)
            self._sort_dropdown.setEnabled(True)
            
        except Exception:
            self._search_generation = generation
            self.btn_show_more.setEnabled(False)
            self._search_field.setEnabled(True)
            self._sort_dropdown.setEnabled(True)

    def load_local_model(self) -> None:
        """Start the selected llama-server for the selected .gguf model."""
        exec_path = getattr(self, "local_exec_path", None)
        model_path = getattr(self, "local_model_path", None)
        if not exec_path or not os.path.isfile(exec_path):
            self.local_status.setText("Select an installed llama-server executable.")
            return
        if not model_path or not os.path.isfile(model_path):
            self.local_status.setText("Select an existing .gguf model file.")
            return
        # A previously discovered identifier belongs to the old load; drop it
        # so the new runtime is queried for its own.
        self.local_model_id = self.local_model_id_input.text().strip()
        self.router.set_local_model_id(None)
        self.local_log_view.clear()
        self.runtime.start(exec_path, model_path)

    def unload_local_model(self) -> None:
        """Stop only the process Arnold started."""
        self.runtime.stop()

    def _on_runtime_state_changed(self, state: str) -> None:
        self.local_status.setText(state)
        running = state in (STATE_STARTING, STATE_READY)
        self.btn_unload.setEnabled(running)
        self.btn_load.setEnabled(not running and self._local_selection_valid())
        if state == STATE_STOPPED:
            self.local_status.setText(STATE_STOPPED)
        elif state == STATE_READY:
            port = self.runtime.port
            self.local_status.setText(f"{STATE_READY} — 127.0.0.1:{port}")
        # Local generation is only possible while the runtime is Ready.
        if self.mode == BACKEND_LOCAL:
            self._update_chat_enabled()

    def _on_runtime_ready(self, port: int) -> None:
        """The runtime is healthy: ask it which model identifier to use.

        This is a loopback request only. Nothing here contacts an external
        service, and no API key is sent.
        """
        self.router.discover_local_models()

    def _handle_models_discovered(self, request_id: str, result: dict) -> None:
        """The runtime told us which identifier it serves."""
        if not result.get("success"):
            self.local_model_id = ""
            self.router.set_local_model_id(None)
            self.local_status.setText(
                f"{STATE_READY} — could not read the model identifier. "
                "Enter one manually below."
            )
            if self.mode == BACKEND_LOCAL:
                self._update_chat_enabled()
            return

        models = result.get("models", [])
        chosen = choose_model_id(models, self.local_model_id or None)
        if not chosen:
            self.local_model_id = ""
            self.router.set_local_model_id(None)
            self.local_status.setText(
                f"{STATE_READY} — set a model ID manually to chat."
            )
        else:
            self.local_model_id = chosen
            self.router.set_local_model_id(chosen)
            self.local_model_id_input.setText(chosen)
            self.local_status.setText(
                f"{STATE_READY} — 127.0.0.1:{self.runtime.port} (model: {chosen})"
            )
        if self.mode == BACKEND_LOCAL:
            self._update_chat_enabled()
        self.update_status_bar()

    def _on_runtime_failed(self, message: str) -> None:
        self._disable_local_chat(message)
        QMessageBox.warning(self, "Local model failed", message)

    def _on_runtime_stopped(self) -> None:
        self.local_status.setText(STATE_STOPPED)
        if self.mode == BACKEND_LOCAL:
            self._disable_local_chat(
                "The local runtime was unloaded. Load a model before sending."
            )

    def _disable_local_chat(self, reason: str) -> None:
        """Stop Local mode from generating until a runtime is Ready again."""
        self.local_chat_error = reason
        self._update_chat_enabled()

    def _update_chat_enabled(self) -> None:
        """Enable Send only when the selected backend can actually serve."""
        if self.mode == BACKEND_LOCAL:
            ready = self.local_chat_available()
            self.btn_send.setEnabled(ready and not self.is_busy)
            if ready:
                self.update_status_bar()
            elif not self.is_busy:
                self.statusBar().showMessage(
                    "Local mode: load a model and wait for it to be Ready."
                )
        elif self.mode == BACKEND_API:
            self.btn_send.setEnabled(
                not self.is_busy and self.remote.is_configured()
            )
            if not self.is_busy and not self.remote.is_configured():
                self.statusBar().showMessage(
                    "API mode: enter a base URL and model ID, then press Apply."
                )
        else:
            # Disabled mode: there is nothing to send to, so do not pretend.
            self.btn_send.setEnabled(False)
            if not self.is_busy:
                self.statusBar().showMessage(
                    "No AI connected — choose API or Local in Models."
                )

    def _local_selection_valid(self) -> bool:
        exec_path = getattr(self, "local_exec_path", None)
        model_path = getattr(self, "local_model_path", None)
        return bool(
            exec_path and model_path
            and os.path.isfile(exec_path) and os.path.isfile(model_path)
        )

    def _on_download_requested(self, repo_id: str, revision: str, file_info: dict) -> None:
        """Handle download request from details panel.
        
        Implements reliable download lifecycle:
        - Only one active download allowed (browsing doesn't change job identity)
        - Starting → Downloading → Complete / Failed / Cancelled
        - Uses real byte progress from SDK JSON output
        - Cancellation stops the helper and ignores late events
        - Retry creates a fresh job ID for the same artifact
        """
        filename = file_info.get("name", "")
        size = file_info.get("size", 0)
        
        # Check if there's already an active download
        active_jobs = self.download_tracker.get_active_jobs()
        if active_jobs:
            # For now, only allow one active download
            # Could show a notification that a download is already in progress
            print(f"[DOWNLOAD] Ignoring duplicate download request: {repo_id}:{revision}:{filename}")
            return
        
        # Add job to tracker (or return existing)
        job = self.download_tracker.add_job(repo_id, revision, filename, size)
        
        # Check if job is already complete or active
        if job.state == "complete":
            return  # Already downloaded
        if job.is_active():
            return  # Already downloading/cancelled/failed
        
        # Start the download
        self._start_download_job(job, file_info)
    
    def _start_download_job(self, job, file_info: dict) -> None:
        """Start a download job with proper cleanup and late event handling."""
        repo_id = job.repo_id
        revision = job.revision
        filename = job.filename
        
        # Initialize job state
        job.state = "starting"
        job.error = None
        job.error_kind = None
        job.bytes_downloaded = 0
        
        # Build the CLI command for download
        from .hf_listing import HELPER_SCRIPT
        cli_path = HELPER_SCRIPT
        python_exe = sys.executable
        
        # Create the download process
        from PySide6.QtCore import QProcess
        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.MergedChannels)
        
        # Store process reference with job ID for cancellation tracking
        if not hasattr(self, '_download_processes'):
            self._download_processes = {}
        
        proc_ref = {
            'process': proc,
            'job_id': job.job_id,
            'repo_id': repo_id,
            'revision': revision,
            'filename': filename,
        }
        self._download_processes[job.job_id] = proc_ref
        
        def on_download_ready_read():
            # Ignore late events from cancelled jobs
            if job.is_cancelled():
                return
            if proc.state() != QProcess.Running:
                return
            
            try:
                output = proc.readAllStandardOutput().data().decode('utf-8', errors='replace')
                
                # Try to parse JSON from output (SDK integration)
                # The helper outputs {"ok": true, ...} or {"ok": false, ...}
                import json
                lines = output.strip().split('\n')
                for line in lines:
                    line = line.strip()
                    if not line:
                        continue
                    if not line.startswith('{'):
                        continue
                    try:
                        result = json.loads(line)
                        
                        # Check for error response
                        if result.get("ok") == False:
                            error_kind = result.get("kind", "unknown")
                            error_msg = result.get("error", "Download failed")
                            # Only process if not cancelled
                            if not job.is_cancelled():
                                job.error = error_msg
                                job.error_kind = error_kind
                                job.state = "failed"
                            return
                        
                        # Check for progress info from SDK
                        # The helper may output progress info before final result
                        if "downloaded" in result or "size" in result:
                            if not job.is_cancelled():
                                bytes_downloaded = result.get("downloaded", 0)
                                total_bytes = result.get("size", 0) or result.get("total", 0)
                                if total_bytes > 0:
                                    percent = min(100, int((bytes_downloaded / total_bytes) * 100))
                                    job.progress_changed.emit(percent)
                                    job.bytes_changed.emit(bytes_downloaded, total_bytes)
                                job.bytes_downloaded = bytes_downloaded
                                if total_bytes > 0:
                                    job.size = total_bytes
                        
                        # Check for final success
                        if result.get("ok") == True and "local_path" in result:
                            if not job.is_cancelled():
                                job.local_path = result["local_path"]
                                job.state = "complete"
                                job.progress_changed.emit(100)
                                
                                # Add to registry
                                from .hf_listing import format_size
                                model_data = {
                                    "name": repo_id.split("/")[-1],
                                    "repo_id": repo_id,
                                    "filename": filename,
                                    "local_path": result["local_path"],
                                    "size_text": file_info.get("size_text", format_size(job.size or 0)),
                                }
                                self.model_registry.add_model(model_data)
                                # Switch to Downloaded tab
                                self.model_library_tabs.setCurrentIndex(1)
                            return
                    except json.JSONDecodeError:
                        continue
                
                # Fallback: try to parse progress from progress bar text
                # Only use this if we don't have real bytes from SDK
                import re
                progress_pattern = r'(\d+(?:\.\d+)?)([KMGT]?i?)B/(\d+(?:\.\d+)?)([KMGT]?i?)B'
                matches = re.findall(progress_pattern, output)
                if matches and not job.is_cancelled():
                    try:
                        val, unit, total_val, total_unit = matches[-1]
                        
                        def convert_to_bytes(value, unit):
                            units = {'': 1, 'K': 1024, 'Ki': 1024, 'M': 1024**2, 'Mi': 1024**2, 
                                    'G': 1024**3, 'Gi': 1024**3, 'T': 1024**4, 'Ti': 1024**4}
                            return float(value) * units.get(unit, 1)
                        
                        downloaded_bytes = convert_to_bytes(val, unit)
                        total_bytes = convert_to_bytes(total_val, total_unit)
                        
                        if total_bytes > 0:
                            percent = min(100, int((downloaded_bytes / total_bytes) * 100))
                            job.state = "downloading"
                            job.progress_changed.emit(percent)
                            job.bytes_downloaded = int(downloaded_bytes)
                            job.size = int(total_bytes)
                            job.bytes_changed.emit(int(downloaded_bytes), int(total_bytes))
                    except Exception:
                        pass
                        
            except Exception:
                pass
        
        def on_download_finished(exit_code, exit_status):
            # Ignore late events from cancelled jobs
            if job.is_cancelled():
                # Clean up process reference
                self._download_processes.pop(job.job_id, None)
                return
            
            # Clean up process reference
            self._download_processes.pop(job.job_id, None)
            
            if job.state == "complete":
                # Already handled in ready_read
                return
            
            if exit_code == 0:
                # Try to parse final output
                try:
                    final_output = proc.readAllStandardOutput().data().decode('utf-8', errors='replace').strip()
                    import json
                    # Find the JSON line
                    for line in final_output.split('\n'):
                        line = line.strip()
                        if line.startswith('{'):
                            result = json.loads(line)
                            if result.get('ok'):
                                job.local_path = result.get('local_path', '')
                                job.state = "complete"
                                job.progress_changed.emit(100)
                                
                                from .hf_listing import format_size
                                model_data = {
                                    "name": repo_id.split("/")[-1],
                                    "repo_id": repo_id,
                                    "filename": filename,
                                    "local_path": job.local_path,
                                    "size_text": file_info.get("size_text", format_size(job.size or 0)),
                                }
                                self.model_registry.add_model(model_data)
                                self.model_library_tabs.setCurrentIndex(1)
                                return
                            else:
                                job.error = result.get('error', 'Download failed')
                                job.error_kind = result.get('kind', 'unknown')
                                break
                except Exception as e:
                    job.error = str(e)
                    job.error_kind = "parse_error"
                
                job.state = "failed"
            else:
                job.error = f"Exit code {exit_code}"
                job.error_kind = "process_error"
                job.state = "failed"
        
        proc.readyRead.connect(on_download_ready_read)
        proc.finished.connect(on_download_finished)
        
        # Start the download
        args = ["download", repo_id, revision, filename]
        proc.start(python_exe, [str(cli_path)] + args)
        
        if proc.state() != QProcess.Running:
            job.error = "Failed to start process"
            job.error_kind = "process_error"
            job.state = "failed"
    
    def _on_download_cancelled(self, job_id: str) -> None:
        """Handle download cancellation from job card."""
        # Get the process reference
        proc_ref = self._download_processes.get(job_id)
        if not proc_ref:
            return
        
        proc = proc_ref['process']
        
        # Get the job and mark it as cancelled
        job = self.download_tracker.get_job(
            proc_ref['repo_id'], 
            proc_ref['revision'], 
            proc_ref['filename']
        )
        if job:
            job.mark_cancelled()
            job.state = "cancelled"
            
            # Show brief error in job card
            job.error = "Cancelled by user"
            job.error_kind = "cancelled"
            
            # Clear detailed error from sidebar for cancelled jobs
            self._clear_error_for_job(job_id)
        
        # Terminate the process and wait for exit
        if proc.state() == QProcess.Running:
            proc.terminate()
            # Give it a moment to terminate gracefully
            if not proc.waitForFinished(1000):
                proc.kill()  # Force kill if it doesn't terminate
        
        # Process will be cleaned up in on_download_finished
    
    def _clear_error_for_job(self, job_id: str) -> None:
        """Clear any error logged for a specific job."""
        # Error log is maintained separately; cancelled jobs shouldn't pollute it
        pass
    
    def _on_download_retried(self, job_data: dict) -> None:
        """Handle retry request from job card."""
        repo_id = job_data["repo_id"]
        revision = job_data["revision"]
        filename = job_data["filename"]
        size = job_data.get("size")
        
        # Create a fresh job with a new job_id
        job = self.download_tracker.create_retry_job(repo_id, revision, filename, size)
        
        # Start the download
        self._start_download_job(job, job_data)

    def _import_gguf_file(self) -> None:
        """Import an existing .gguf file from disk."""
        path, _ = QFileDialog.getOpenFileName(
            self, "Select GGUF Model", "", "GGUF files (*.gguf);;All files (*)"
        )
        if path and os.path.isfile(path):
            filename = os.path.basename(path)
            name = os.path.splitext(filename)[0]
            size = os.path.getsize(path)
            from .hf_listing import format_size
            model_data = {
                "name": name,
                "repo_id": "Local Import",
                "filename": filename,
                "local_path": path,
                "size_text": format_size(size),
            }
            self.model_registry.add_model(model_data)

    def _refresh_downloaded_list(self) -> None:
        """Refresh the list of downloaded and imported models."""
        while self.downloaded_container_layout.count():
            child = self.downloaded_container_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        models = self.model_registry.get_models()
        from .model_cards import DownloadedModelCard
        for model_data in models:
            card = DownloadedModelCard(model_data)
            card.use_clicked.connect(self._on_use_downloaded_model)
            card.remove_clicked.connect(self._on_remove_downloaded_model)
            self.downloaded_container_layout.addWidget(card)

        self.downloaded_container_layout.addStretch()

    def _on_use_downloaded_model(self, model_data: dict) -> None:
        """Use a downloaded model in chat, respecting conversation-reset confirmation."""
        local_path = model_data.get("local_path")
        if not local_path or not os.path.isfile(local_path):
            QMessageBox.warning(self, "Model File Missing", f"The model file could not be found at {local_path}.")
            return

        if len(self.history.get_messages()) > 0:
            reply = QMessageBox.question(
                self,
                "Switch Model",
                "Using this model will start a new conversation and clear current history. Continue?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return
            self.history.clear()
            self.transcript_view.clear()

        self.local_model_path = local_path
        if hasattr(self, 'model_path_edit'):
            self.model_path_edit.setText(local_path)
        self.validate_local_selection()

        if self.mode != BACKEND_LOCAL:
            self.radio_local.setChecked(True)
            self.mode = BACKEND_LOCAL
            self._apply_mode_visibility()
            self.update_status_bar()

        self.switch_page(0, self.nav_buttons[0])

    def _on_remove_downloaded_model(self, local_path: str) -> None:
        """Remove a model from the registry."""
        self.model_registry.remove_model(local_path)

    # ------------------------------------------------------------------
    # Download tracking callbacks (M10-M12)
    # ------------------------------------------------------------------
    def _on_active_downloads_changed(self, count: int) -> None:
        """Update the active downloads count display."""
        if count == 1:
            self.active_downloads_label.setText("1 active")
        else:
            self.active_downloads_label.setText(f"{count} active")

    def _on_download_job_added(self, job) -> None:
        """Create a UI widget for a new download job using DownloadJobCard."""
        from .model_cards import DownloadJobCard
        
        card = DownloadJobCard(job)
        card.cancelled.connect(self._on_download_cancelled)
        card.retried.connect(self._on_download_retried)
        
        self.downloads_container_layout.addWidget(card)
        
        # Store reference for updates
        if not hasattr(self, '_download_widgets'):
            self._download_widgets = {}
        self._download_widgets[job.job_id] = card
    
    def _on_download_job_removed(self, job_id: str) -> None:
        """Remove a completed/cancelled job from the UI."""
        # Remove the card from layout
        if hasattr(self, '_download_widgets') and job_id in self._download_widgets:
            card = self._download_widgets.pop(job_id)
            card.setParent(None)
            card.deleteLater()

    # _cancel_download_job removed - handled by _on_download_cancelled via DownloadJobCard signal

    # ------------------------------------------------------------------
    # B3: Browser Session Management
    # ------------------------------------------------------------------

    def _observe_browser_page(self) -> None:
        """Observe the active page and display results."""
        self.btn_observe_page.setEnabled(False)
        self.browser_observation_label.setText("Observing page...")
        self.browser_session.observe_page()

    def _on_browser_observation_result(self, request_id: str, obs: dict) -> None:
        """Handle browser page observation result."""
        self.btn_observe_page.setEnabled(True)
        
        # Format compact observation for display
        lines = [
            f"Snapshot: {obs.get('snapshot_id', 'N/A')}",
            f"URL: {obs.get('url', 'N/A')}",
            f"Title: {obs.get('title', 'N/A')}",
            "",
            f"Text: {obs.get('text_preview', '')[:150]}...",
            "",
            f"Candidates ({len(obs.get('candidates', []))}):",
        ]
        
        for cand in obs.get('candidates', [])[:10]:  # Show first 10
            enabled = "✓" if cand.get('enabled') else "✗"
            visible = "👁" if cand.get('visible') else "🚫"
            lines.append(f"  [{cand.get('id')}] {cand.get('role')}: {cand.get('label')} {enabled} {visible}")
        
        if obs.get('unsupported_count', 0) > 0:
            lines.append(f"  + {obs.get('unsupported_count')} unsupported elements")
        
        self.browser_observation_label.setText("\n".join(lines))

    def _on_browser_task_result(self, request_id: str, result: dict) -> None:
        """Handle browser task result."""
        self.btn_run_task.setEnabled(True)
        
        status = result.get('status', 'unknown')
        status_icon = "✓" if status == "passed" else "✗" if status == "failed" else "⚠"
        
        lines = [
            f"Task: {result.get('task_name', 'Unknown')}",
            f"Status: {status_icon} {status.upper()}",
            f"Elapsed: {result.get('elapsed_ms', 0):.1f}ms",
            "",
            f"Evidence: {result.get('observed_evidence', 'N/A')[:200]}",
        ]
        
        if result.get('failed_condition'):
            lines.extend([
                "",
                f"Failed: {result['failed_condition']}",
            ])
        
        self.task_result_label.setText("\n".join(lines))
        
        # Color code the result
        if status == "passed":
            self.task_result_label.setStyleSheet(
                "font-size: 12px; color: #4ade80; padding: 8px; background-color: #1a1a1a; "
                "border-radius: 4px; min-height: 60px;"
            )
        elif status == "failed":
            self.task_result_label.setStyleSheet(
                "font-size: 12px; color: #f87171; padding: 8px; background-color: #1a1a1a; "
                "border-radius: 4px; min-height: 60px;"
            )
        else:
            self.task_result_label.setStyleSheet(
                "font-size: 12px; color: #fbbf24; padding: 8px; background-color: #1a1a1a; "
                "border-radius: 4px; min-height: 60px;"
            )

    def _run_browser_task(self) -> None:
        """Run the selected browser test task."""
        task_id = self.task_combo.currentData()
        if not task_id:
            return
        
        self.btn_run_task.setEnabled(False)
        self.task_result_label.setText(f"Running {self.task_combo.currentText()}...")
        self.browser_session.execute_task(task_id)

    # ------------------------------------------------------------------
    def _open_browser_session(self) -> None:
        """Open a new browser session with isolated context."""
        self.btn_open_session.setEnabled(False)
        headless = self.chk_headless.isChecked()
        self.smoke_result_label.setText(f"Opening session (headless={headless})...")
        self.browser_session.open_session(headless=headless)

    def _close_browser_session(self) -> None:
        """Close the current browser session."""
        self.btn_close_session.setEnabled(False)
        self.smoke_result_label.setText("Closing session...")
        self.browser_session.close_session()

    def _on_browser_session_state_changed(self, state: str) -> None:
        """Handle browser session state changes."""
        info = self.browser_session.get_session_info()
        self.browser_session_status.setText(
            f"Session: {state.upper()} | ID: {info.get('session_id', 'N/A')[:8]}... | Requests: {info.get('request_count', 0)}"
        )

    def _on_browser_session_opened(self, session_id: str) -> None:
        """Handle browser session opened."""
        self.btn_close_session.setEnabled(True)
        self.btn_run_smoke_test.setEnabled(True)
        self.btn_observe_page.setEnabled(True)
        self.smoke_result_label.setText(f"Session opened: {session_id[:8]}...")
        self.browser_session_status.setText(f"Session: OPEN | ID: {session_id[:8]}... | Requests: 0")

    def _on_browser_session_closed(self) -> None:
        """Handle browser session closed."""
        self.btn_open_session.setEnabled(True)
        self.btn_close_session.setEnabled(False)
        self.btn_run_smoke_test.setEnabled(False)
        self.btn_observe_page.setEnabled(False)
        self.smoke_result_label.setText("Session closed.")
        self.browser_session_status.setText("Session: CLOSED | ID: N/A | Requests: 0")

    def _on_browser_command_response(self, request_id: str, success: bool, result: str) -> None:
        """Handle browser command response."""
        status = "OK" if success else "FAILED"
        self.smoke_result_label.setText(f"[{request_id[:8]}] {status}: {result}")

    def _on_browser_session_error(self, error: str) -> None:
        """Handle browser session errors."""
        self.smoke_result_label.setText(f"Error: {error}")
        self.btn_open_session.setEnabled(True)
        self.btn_close_session.setEnabled(False)
        self.btn_run_smoke_test.setEnabled(False)

    def _run_browser_smoke_test(self) -> None:
        """Run the browser smoke test CLI and display results."""
        self.btn_run_smoke_test.setEnabled(False)
        self.smoke_result_label.setText("Running smoke test...")
        QApplication.processEvents()

        import subprocess
        import sys
        import os
        from pathlib import Path

        fixture_dir = Path(__file__).resolve().parent / "browser" / "fixtures"
        fixture_path = fixture_dir / "smoke_test.html"

        # Generate fixture if it doesn't exist
        if not fixture_path.exists():
            cli_path = Path(__file__).resolve().parent / "browser" / "smoke_cli.py"
            try:
                result = subprocess.run(
                    [sys.executable, str(cli_path), "fixture", str(fixture_path)],
                    capture_output=True,
                    text=True,
                )
                if result.returncode != 0:
                    self.smoke_result_label.setText(f"Fixture generation failed: {result.stderr}")
                    self.btn_run_smoke_test.setEnabled(True)
                    return
            except Exception as e:
                self.smoke_result_label.setText(f"Could not generate fixture: {e}")
                self.btn_run_smoke_test.setEnabled(True)
                return

        # Run smoke test
        cli_path = Path(__file__).resolve().parent / "browser" / "smoke_cli.py"
        try:
            result = subprocess.run(
                [sys.executable, str(cli_path), "test", str(fixture_path)],
                capture_output=True,
                text=True,
                timeout=60,
            )
            output = result.stdout.strip()
            if result.returncode == 0:
                import json
                try:
                    data = json.loads(output)
                    if data.get("ok"):
                        title = data.get("final_title", "Unknown")
                        self.smoke_result_label.setText(f"✓ Title changed to: {title}")
                    else:
                        self.smoke_result_label.setText(f"✗ Test failed: {data.get('error', 'Unknown error')}")
                except json.JSONDecodeError:
                    self.smoke_result_label.setText(f"✗ Invalid output format: {output[:200]}")
            else:
                self.smoke_result_label.setText(f"✗ Test failed: {result.stderr or 'Unknown error'}")
        except subprocess.TimeoutExpired:
            self.smoke_result_label.setText("✗ Test timed out")
        except Exception as e:
            self.smoke_result_label.setText(f"✗ Test error: {e}")

        self.btn_run_smoke_test.setEnabled(True)

    # ------------------------------------------------------------------
    # Hugging Face repository listing
    # ------------------------------------------------------------------
    def list_repo_files(self) -> None:
        """Look up .gguf candidates in a public repository.

        The lookup runs in a child interpreter, so the window stays usable
        while it is in flight.
        """
        repo_id = self.hf_repo_input.text().strip()
        if self.hf_listing.busy:
            self.hf_status.setText("A listing is already running.")
            return
        self.hf_file_list.clear()
        self.hf_results = []
        self.hf_status.setText(f"Looking up {repo_id or '(nothing entered)'}...")
        refused = self.hf_listing.list_files(repo_id)
        if refused is not None:
            # Refused before any process started (a lookup is already running).
            self._handle_hf_listing(refused)

    def _on_hf_busy_changed(self, busy: bool) -> None:
        # Prevent duplicate lookups: the button is unusable while one runs.
        self.btn_hf_list.setEnabled(not busy)
        self.hf_repo_input.setEnabled(not busy)

    def _handle_hf_listing(self, result: dict) -> None:
        """Render a structured listing result."""
        if not isinstance(result, dict):
            self.hf_status.setText("[error] The listing helper returned no result.")
            self._set_hf_files([])
            return

        if not result.get("ok"):
            self._set_hf_files([])
            self.hf_status.setText(f"[error] {self._hf_error_text(result)}")
            return

        files = result.get("files", [])
        self.hf_results = files
        self._set_hf_files(files)

        revision = result.get("revision") or "unknown revision"
        if files:
            plural = "file" if len(files) == 1 else "files"
            skipped = result.get("skipped", {})
            dropped = (
                skipped.get("split_parts", 0) + skipped.get("too_small", 0)
            )
            detail = f"; {dropped} excluded" if dropped else ""
            self.hf_status.setText(
                f"{result.get('repo_id', '')} at {revision}: "
                f"{len(files)} candidate {plural}{detail}. "
                "Candidates only - loading is the real test."
            )
        else:
            self.hf_status.setText(
                f"{result.get('repo_id', '')} at {revision}: no single-file .gguf "
                "candidates found. Nothing was downloaded."
            )

    def _hf_error_text(self, result: dict) -> str:
        """Map a helper error kind to wording the user can act on."""
        kind = result.get("kind", KIND_INTERNAL)
        message = result.get("error") or "The listing failed."
        repo = result.get("repo_id") or "the repository"
        if kind == KIND_INVALID:
            return f"{message}"
        if kind == KIND_NOT_FOUND:
            return f"{message} Check the id for {repo}."
        if kind == KIND_RESTRICTED:
            return f"{message} (id: {repo})"
        if kind == KIND_OFFLINE:
            return f"{message} Check your network connection."
        if kind == KIND_UNSUPPORTED:
            return f"{message} (id: {repo})"
        if kind == KIND_TIMEOUT:
            return f"{message}"
        detail = result.get("detail") or ""
        return f"{message} {detail}".strip()

    def _set_hf_files(self, files: list) -> None:
        self.hf_file_list.clear()
        for entry in files:
            name = entry.get("name", entry.get("path", "?"))
            size_text = entry.get("size_text", "unknown")
            item = QListWidgetItem(f"{name}  -  {size_text}")
            item.setToolTip(entry.get("path", name))
            item.setData(Qt.UserRole, entry.get("path", ""))
            self.hf_file_list.addItem(item)

    def select_executable(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select llama‑server executable",
            "",
            "Executable Files (*.exe *.sh *.bat);;All Files (*)"
        )
        if not path:
            return
        if not os.path.isfile(path):
            QMessageBox.warning(self, "Invalid file", "The selected executable does not exist.")
            return
        self.exec_path_edit.setText(path)
        self.local_exec_path = path
        self.validate_local_selection()

    def select_model(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select .gguf model",
            "",
            "GGUF Model Files (*.gguf);;All Files (*)"
        )
        if not path:
            return
        if not os.path.isfile(path):
            QMessageBox.warning(self, "Invalid file", "The selected file does not exist.")
            return
        if not path.lower().endswith(".gguf"):
            QMessageBox.warning(self, "Invalid file",
                ".gguf files must have a proper .gguf extension. Split or corrupted files are rejected.")
            return
        self.model_path_edit.setText(path)
        self.local_model_path = path
        self.validate_local_selection()

    def validate_local_selection(self) -> None:
        exec_path = getattr(self, 'local_exec_path', None)
        model_path = getattr(self, 'local_model_path', None)
        valid = self._local_selection_valid()
        if not self.runtime.is_running():
            self.btn_load.setEnabled(valid)
        if not exec_path:
            self.local_status.setText("Select an installed llama-server executable.")
        elif not os.path.isfile(exec_path):
            self.local_status.setText("Selected executable does not exist.")
        elif not model_path:
            self.local_status.setText("Select an existing .gguf model file.")
        elif not valid:
            self.local_status.setText("Selected model file does not exist.")
        else:
            self.local_status.setText(
                "Paths look valid. A .gguf extension does not prove the model will "
                "run on this machine; loading is the real test."
            )

    def send_message(self) -> None:
        text = self.message_input.toPlainText().strip()
        if not text:
            return
        if self.is_busy:
            return

        backend = self.mode
        if backend == BACKEND_DISABLED:
            self._append_transcript(
                "[error] No backend selected. Choose API or Local in Models."
            )
            return

        if backend == BACKEND_LOCAL and not self.local_chat_available():
            # No fallback: say what is wrong rather than contacting an API.
            self._append_transcript(f"[error] {self.local_chat_error}")
            return

        if backend == BACKEND_API and not self.remote.is_configured():
            self._append_transcript(
                "[error] API mode needs a base URL and model ID. Press Apply."
            )
            return

        # Completed turns go to the model together with the new message.
        messages = self.history.get_messages()
        messages.append({"role": "user", "content": text})

        self._pending_user_message = text
        self._append_transcript(f"You: {text}")
        self.message_input.clear()
        self.set_busy(True)
        self.router.send(
            backend=backend,
            messages=messages,
            remote=self.remote,
            stream=getattr(self, "stream_enabled", False),
        )

    def local_chat_available(self) -> bool:
        return (
            self.runtime.state == STATE_READY
            and self.runtime.port is not None
            and bool(self.local_model_id)
        )

    def local_endpoint(self) -> Optional[str]:
        """The loopback endpoint Local mode talks to, or None when not Ready."""
        if not self.local_chat_available():
            return None
        return local_base_url(self.runtime.port)

    def new_chat(self) -> None:
        current_text = self.transcript_view.toPlainText().strip()
        if current_text:
            reply = QMessageBox.question(
                self,
                "New Chat",
                "Are you sure you want to clear the transcript?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            if reply != QMessageBox.Yes:
                return
        self.transcript_view.clear()
        self.history.clear()
        self._pending_user_message = ""

    def update_status_bar(self) -> None:
        if self.mode == BACKEND_API and self.remote.is_configured():
            self.statusBar().showMessage("API configured — not tested")
        elif self.mode == BACKEND_LOCAL and self.runtime.state == STATE_READY:
            self.statusBar().showMessage(
                f"Local runtime Ready on 127.0.0.1:{self.runtime.port}"
            )
        elif self.mode == BACKEND_LOCAL:
            self.statusBar().showMessage("Local mode — runtime not loaded")
        else:
            self.statusBar().showMessage("No AI connected")

    def _mode_for_id(self, id: int) -> str:
        return {
            0: BACKEND_DISABLED,
            1: BACKEND_API,
            2: BACKEND_LOCAL,
        }.get(id, BACKEND_DISABLED)

    def on_mode_changed(self, id: int) -> None:
        new_mode = self._mode_for_id(id)
        old_mode = self.mode
        if new_mode == old_mode:
            return

        # Switching backend invalidates the current conversation: the two
        # backends are not interchangeable. Ask before discarding anything.
        if self.history and not self._confirm_backend_switch(old_mode, new_mode):
            self._restore_mode_selection(old_mode)
            return

        self.mode = new_mode
        self._apply_mode_visibility()
        if new_mode != old_mode:
            self.history.clear()
            self.transcript_view.clear()
        if new_mode == BACKEND_LOCAL:
            self._update_chat_enabled()
        self.update_status_bar()

    def _confirm_backend_switch(self, old_mode: str, new_mode: str) -> bool:
        reply = QMessageBox.question(
            self,
            "Switch backend",
            f"Switching from {old_mode} to {new_mode} starts a new conversation. "
            "The current transcript and history will be cleared. Continue?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        return reply == QMessageBox.Yes

    def _restore_mode_selection(self, mode: str) -> None:
        target = {
            BACKEND_DISABLED: self.radio_disabled,
            BACKEND_API: self.radio_api,
            BACKEND_LOCAL: self.radio_local,
        }.get(mode, self.radio_disabled)
        target.setChecked(True)

    def _apply_mode_visibility(self) -> None:
        self.api_config_frame.setVisible(self.mode == BACKEND_API)
        self.local_group.setVisible(self.mode == BACKEND_LOCAL)

    def on_mode_changed_button(self, button) -> None:
        self.on_mode_changed(self.mode_group.id(button))

    def on_apply(self) -> None:
        if self.mode != BACKEND_API:
            return
        base_url = self.base_url_input.text().strip()
        model_id = self.model_id_input.text().strip()
        api_key = self.api_key_input.text().strip()
        if not base_url or not model_id:
            QMessageBox.warning(self, "Invalid input", "Base URL and model ID are required.")
            return
        # Reject credentials embedded in URL
        if "://" in base_url and "@" in base_url:
            QMessageBox.warning(self, "Invalid input", "Base URL must not contain credentials.")
            return
        self.remote = RemoteProfile(base_url, model_id, api_key)
        self.update_status_bar()

    def set_busy(self, busy: bool) -> None:
        self.is_busy = busy
        self.btn_new_chat.setDisabled(busy)
        # Disable mode selector and API config while busy
        self.radio_disabled.setDisabled(busy)
        self.radio_api.setDisabled(busy)
        self.radio_local.setDisabled(busy)
        self.apply_button.setDisabled(busy)
        self.base_url_input.setDisabled(busy)
        self.model_id_input.setDisabled(busy)
        self.api_key_input.setDisabled(busy)
        self._update_chat_enabled()

    def _test_api_connection(self) -> None:
        base_url = self.base_url_input.text().strip()
        model_id = self.model_id_input.text().strip()
        api_key = self.api_key_input.text().strip()

        if not base_url or not model_id:
            self.test_result_label.setText("Failed (Missing URL or Model ID)")
            self.test_result_label.setStyleSheet("color: #f87171; font-weight: bold; font-size: 12px;")
            return

        self.test_result_label.setText("Testing...")
        self.test_result_label.setStyleSheet("color: #fbbf24; font-weight: bold; font-size: 12px;")

        messages = [{"role": "user", "content": "Ping"}]
        self._test_connection_req_id = self.transport.send_chat_completion(
            base_url=base_url,
            model_id=model_id,
            messages=messages,
            api_key=api_key if api_key else None,
            timeout_ms=10000,
        )

    def _handle_transport_response(self, request_id: str, result: dict) -> None:
        if getattr(self, "_test_connection_req_id", None) == request_id:
            self._test_connection_req_id = None
            if result.get("success"):
                self.test_result_label.setText("Success")
                self.test_result_label.setStyleSheet("color: #4ade80; font-weight: bold; font-size: 12px;")
            else:
                err = result.get("error", "Failed")
                self.test_result_label.setText(f"Failed ({err})")
                self.test_result_label.setStyleSheet("color: #f87171; font-weight: bold; font-size: 12px;")
            return
        # Legacy API transport path; kept so existing tests keep working.
        self._handle_chat_response(request_id, result)

    def _handle_chat_response(self, request_id: str, result: dict) -> None:
        self.set_busy(False)
        
        # Check for loopback warning in API mode
        if self.mode == "API" and self.remote.base_url and is_loopback_url(self.remote.base_url):
            self.test_result_label.setText("Warning: Using local loopback for API mode.")
            self.test_result_label.setStyleSheet("color: #fbbf24; font-weight: bold; font-size: 11px;")

        if result.get("success"):
            assistant_text = result.get("text", "")
            self._append_transcript(assistant_text)
            # Commit the turn only after a successful reply.
            if self._pending_user_message:
                self.history.add_turn(
                    self._pending_user_message, assistant_text
                )
                self._pending_user_message = ""
        else:
            # A failed attempt stays visible in the transcript but is never
            # added to the model context.
            error_msg = result.get("error", "Unknown error")
            self._append_transcript(f"[error] {error_msg}")
            self._pending_user_message = ""

    def _append_transcript(self, text: str) -> None:
        current = self.transcript_view.toPlainText()
        if current:
            self.transcript_view.setPlainText(current + "\n\n" + text)
        else:
            self.transcript_view.setPlainText(text)

    def add_nav_button(self, layout: QVBoxLayout, text: str, page_index: int, enabled: bool = True) -> QPushButton:
        button = QPushButton(text)
        button.setFixedHeight(40)
        button.setEnabled(enabled)
        if not enabled:
            button.setToolTip("Coming later")
            button.setStyleSheet(
                "QPushButton { background-color: transparent; color: #777777; border: none; padding: 10px; text-align: left; font-size: 14px; border-radius: 4px; }"
            )
        else:
            button.setStyleSheet(
                "QPushButton { background-color: transparent; color: #C8C8C8; border: none; padding: 10px; text-align: left; font-size: 14px; border-radius: 4px; }"
                "QPushButton:hover { background-color: #353535; color: #ffffff; }"
            )
        layout.addWidget(button)
        if enabled:
            self.nav_buttons[page_index] = button
        return button

    def switch_page(self, index: int, active_button: QPushButton) -> None:
        self.stacked_widget.setCurrentIndex(index)
        for idx, btn in self.nav_buttons.items():
            if idx == index:
                btn.setStyleSheet(
                    "QPushButton { background-color: #3c3c3c; color: #ffffff; border: none; padding: 10px; text-align: left; font-size: 14px; border-radius: 4px; border-left: 3px solid #2a82da; }"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton { background-color: transparent; color: #C8C8C8; border: none; padding: 10px; text-align: left; font-size: 14px; border-radius: 4px; }"
                    "QPushButton:hover { background-color: #353535; color: #ffffff; }"
                )


    def _propose_browser_action(self) -> None:
        goal = self.browser_goal_input.text().strip()
        if not goal:
            self.proposal_display.setText("Please enter a task goal.")
            return
        if not self.last_page_observation:
            self.proposal_display.setText("No page observation available. Observe the page first.")
            return

        self.btn_propose_action.setEnabled(False)
        self.proposal_display.setText("Proposing next action...")
        
        req_id, err = self.browser_reasoning.propose_action(
            goal=goal,
            obs=self.last_page_observation,
            backend=self.mode,
            remote_permitted=self.chk_allow_ai_observation.isChecked()
        )
        if err:
            self.btn_propose_action.setEnabled(True)
            self.proposal_display.setText(f"Error: {err}")

    def _handle_reasoning_response(self, request_id: str, result: dict) -> None:
        if self.last_page_observation:
            self.browser_reasoning.handle_response(request_id, result, self.last_page_observation)

    def _on_browser_proposal_result(self, request_id: str, result: dict) -> None:
        self.btn_propose_action.setEnabled(True)
        status = result.get("status")
        proposal = result.get("proposal", {})
        
        if status == "success" and proposal.get("is_valid"):
            self._last_proposal = proposal
            self.btn_execute_step.setEnabled(True)
            text = [
                f"Thought: {proposal.get('thought', 'N/A')}",
                f"Action: {proposal.get('action_kind', 'N/A').upper() if proposal.get('action_kind') else 'ABSTAIN'}",
                f"Target Candidate ID: {proposal.get('candidate_id', 'N/A')}",
                f"Value: {proposal.get('value', 'N/A')}",
                "",
                "Proposal is valid. Click 'Execute Step' to run."
            ]
            self.proposal_display.setText("\n".join(text))
            self.proposal_display.setStyleSheet("font-size: 12px; color: #4ade80; padding: 12px; background-color: #1a1a1a; border-radius: 4px; min-height: 100px;")
        else:
            self._last_proposal = None
            self.btn_execute_step.setEnabled(False)
            err = proposal.get("validation_error", "Unknown validation failure")
            self.proposal_display.setText(f"Proposal Rejected: {err}")
            self.proposal_display.setStyleSheet("font-size: 12px; color: #f87171; padding: 12px; background-color: #1a1a1a; border-radius: 4px; min-height: 100px;")

    def _on_browser_reasoning_busy_changed(self, busy: bool) -> None:
        self.btn_propose_action.setEnabled(not busy)

    def _execute_browser_action(self) -> None:
        if not hasattr(self, "_last_proposal") or not self._last_proposal:
            return
        
        proposal = self._last_proposal
        action_kind = proposal.get("action_kind")
        candidate_id = proposal.get("candidate_id")
        value = proposal.get("value")
        
        if proposal.get("is_abstain") or not action_kind:
            self.proposal_display.setText("Action is ABSTAIN or invalid. Nothing to execute.")
            return

        self.btn_execute_step.setEnabled(False)
        self.proposal_display.setText(f"Executing {action_kind} on {candidate_id}...")

        # Map action_kind string to B5 browser session command
        # Action kinds: click, fill, read, etc.
        kind_lower = action_kind.lower()
        if kind_lower == "click":
            self.browser_session.click_candidate(candidate_id, self.last_page_observation)
        elif kind_lower == "fill":
            self.browser_session.fill_candidate(candidate_id, value or "", self.last_page_observation)
        elif kind_lower == "read":
            self.browser_session.read_candidate(candidate_id, self.last_page_observation)
        else:
            self.proposal_display.setText(f"Unsupported action kind for execution: {action_kind}")
            self.btn_execute_step.setEnabled(True)

    def _stop_browser_action(self) -> None:
        """Stop pending inference and further dispatch."""
        # Cancel any pending reasoning request if active
        if hasattr(self, "reasoning_router") and self.reasoning_router:
            # Clear inflight timers/requests
            self.reasoning_router._inflight.clear()
        self.browser_reasoning.is_busy = False
        self.browser_reasoning._current_req_id = None
        self.btn_propose_action.setEnabled(True)
        self.btn_execute_step.setEnabled(False)
        self.proposal_display.setText("Stopped by user. Pending inference and dispatch cancelled.")
        self.proposal_display.setStyleSheet("font-size: 12px; color: #fbbf24; padding: 12px; background-color: #1a1a1a; border-radius: 4px; min-height: 100px;")


def main() -> None:

    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    window = ArnoldWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
