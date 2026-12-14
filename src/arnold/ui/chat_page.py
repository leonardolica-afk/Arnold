"""Chat page: one conversation with the selected reasoning backend.

Shows which backend answers (local model / API profile / disabled), streams
replies with a Stop button, keeps conversation history, and hosts browser
task proposals that the user authorizes here and watches on the Browser page.
Errors are shown as errors; nothing here ever fabricates a reply.
"""
from __future__ import annotations

import datetime as _dt
from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QMenu, QMessageBox, QPlainTextEdit, QSizePolicy,
                               QVBoxLayout, QWidget)

from ..core import tasks as T
from ..models.registry import display_name
from ..models.runtime import describe_placement
from . import theme
from .widgets import Pill, ScrollColumn, button, clear_layout, label, row

SENDER_NAMES = {"user": "You", "notice": "Arnold · notice", "task": "Browser task"}


class Composer(QPlainTextEdit):
    submit = Signal()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt API
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (
                event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.submit.emit()
            return
        super().keyPressEvent(event)


class MessageBubble(QFrame):
    authorize = Signal(str)
    reject = Signal(str)
    watch = Signal(str)

    def __init__(self, message: dict, assistant_name: str) -> None:
        super().__init__()
        self.message_id = message["id"]
        self.setProperty("role", "bubble")
        self.setProperty("sender", message.get("role", "assistant"))
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 8, 12, 10)
        box.setSpacing(4)
        self.header = label("", "faint", wrap=False)
        self.body = label("", selectable=True)
        self.body.setTextFormat(Qt.TextFormat.MarkdownText)
        self.body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse |
                                          Qt.TextInteractionFlag.LinksAccessibleByMouse)
        self.body.setOpenExternalLinks(False)
        self.body.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        self.footer = label("", "faint")
        box.addWidget(self.header)
        box.addWidget(self.body)
        box.addWidget(self.footer)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(6)
        box.addLayout(self.actions)
        self._assistant_name = assistant_name
        self._buttons: list = []
        self.update_from(message)

    def update_from(self, message: dict) -> None:
        role = message.get("role", "assistant")
        status = message.get("status", "ok")
        name = SENDER_NAMES.get(role, self._assistant_name)
        when = message.get("ts", "")[11:16]
        backend = message.get("backend", "")
        self.header.setText(f"{name}  ·  {when}" + (f"  ·  {backend}" if backend and role == "assistant" else ""))
        content = message.get("content", "")
        if role == "assistant" and status == "streaming" and not content:
            content = "…"
        if role == "task":
            content = f"**Goal:** {content}" + (f"\n\n{message['plan']}" if message.get("plan") else "")
        self.body.setText(content)
        footer = []
        if role == "assistant":
            if status == "streaming":
                footer.append("generating…")
            elif status == "stopped":
                footer.append("stopped by you (partial answer, not used as context)")
            elif status == "error":
                footer.append(f"request failed ({message.get('error_kind') or 'error'})")
            if message.get("first_token_s") is not None and status != "error":
                footer.append(f"first token {message['first_token_s']:.2f}s")
            if message.get("elapsed_s") is not None and status != "error":
                footer.append(f"total {message['elapsed_s']:.1f}s")
            if message.get("tokens_per_s"):
                footer.append(f"{message['tokens_per_s']} tok/s")
            if message.get("finish_reason") == "length":
                footer.append("cut off at the max-token limit")
            if message.get("dropped_context"):
                footer.append(f"{message['dropped_context']} older messages left out to fit the context window")
        elif role == "user" and status in ("unsent", "failed"):
            footer.append("not answered")
        elif role == "task":
            footer.append(f"status: {status}")
        self.footer.setText("  ·  ".join(footer))
        self.footer.setVisible(bool(footer))
        clear_layout(self.actions)  # buttons and the trailing stretch (they used to pile up on every update)
        self._buttons = []
        if role == "task":
            task_id = message.get("task_id", "")
            if status == T.PROPOSED:
                self._add_button("Authorize and run", "accent", lambda: self.authorize.emit(task_id))
                self._add_button("Reject", None, lambda: self.reject.emit(task_id))
            if status in (T.AUTHORIZED, T.RUNNING, T.SUCCEEDED, T.FAILED, T.CANCELLED):
                self._add_button("Watch in Browser", "link", lambda: self.watch.emit(task_id))
            self.actions.addStretch(1)

    def _add_button(self, text: str, variant: Optional[str], callback) -> None:
        b = button(text, variant, callback)
        self._buttons.append(b)
        self.actions.addWidget(b)


class ChatPage(QWidget):
    open_browser = Signal(str)   # task id
    open_models = Signal()

    def __init__(self, services) -> None:
        super().__init__()
        self.setObjectName("page")
        self.s = services
        self.session = services.chat
        self._bubbles: dict[str, MessageBubble] = {}
        self._dirty: set[str] = set()
        self._render_timer = QTimer(self)
        self._render_timer.setInterval(60)
        self._render_timer.timeout.connect(self._flush)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 16, 20, 14)
        outer.setSpacing(10)

        # header: title, backend selector and status
        self.selector = QComboBox()
        self.selector.setMinimumWidth(260)
        self.selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.selector.activated.connect(self._on_selector)
        self.status = Pill("", "idle")
        self.btn_load = button("Load", "primary", self._load_selected,
                               "Load the selected local model (it is not loaded automatically at start-up)")
        self.btn_load.hide()
        self.btn_new = button("New chat", None, self._new_chat)
        self.btn_history = button("History", None, self._show_history)
        self.title = label("Chat", "title", wrap=False)
        outer.addLayout(row(self.title, None, label("Answering with:", "muted", wrap=False), self.selector,
                            self.status, self.btn_load, self.btn_history, self.btn_new))
        self.status_detail = label("", "faint")
        outer.addWidget(self.status_detail)

        self.transcript = ScrollColumn(spacing=10)
        outer.addWidget(self.transcript, 1)
        self.empty_hint = label("", "muted")
        self.empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # composer
        self.input = Composer()
        self.input.setPlaceholderText("Message Arnold…  (Enter to send, Shift+Enter for a new line)")
        self.input.setTabChangesFocus(True)
        self.input.setMinimumHeight(64)
        self.input.setMaximumHeight(160)
        self.input.submit.connect(self._send)
        self.btn_send = button("Send", "primary", self._send)
        self.btn_stop = button("Stop", "danger", self.session.stop)
        self.btn_stop.hide()
        self.btn_browse = button("Run as browser task", None, self._propose_task,
                                 "Turn this message into a browser task. You will be asked to authorize it.")
        side = QVBoxLayout()
        side.setSpacing(6)
        side.addWidget(self.btn_send)
        side.addWidget(self.btn_stop)
        side.addWidget(self.btn_browse)
        side.addStretch(1)
        comp = QHBoxLayout()
        comp.setSpacing(8)
        comp.addWidget(self.input, 1)
        comp.addLayout(side)
        outer.addLayout(comp)

        self.session.conversation_changed.connect(self._rebuild)
        self.session.message_added.connect(self._add_message)
        self.session.message_updated.connect(self._mark_dirty)
        self.session.busy_changed.connect(self._on_busy)
        self.s.runtime.state_changed.connect(lambda _s: self.refresh_backend())
        self.s.registry.changed.connect(self.refresh_backend)
        self.s.config.subscribe(self._on_config)
        self.refresh_backend()
        self._rebuild()

    # -- backend selector ---------------------------------------------------------
    def _on_config(self, key: str) -> None:
        if key.startswith("reasoning.") or key.startswith("identity"):
            self.refresh_backend()

    def refresh_backend(self) -> None:
        cfg = self.s.config
        mode = cfg.get("reasoning.mode", "disabled")
        current_key = cfg.get("reasoning.local.model_key", "")
        active_profile = cfg.get("reasoning.active_api_profile", "")
        self.selector.blockSignals(True)
        self.selector.clear()
        self.selector.addItem("Disabled (no model)", ("disabled", ""))
        selected = 0
        for entry in self.s.registry.entries():
            if entry.get("missing"):
                continue
            self.selector.addItem(f"Local · {display_name(entry)}", ("local", entry["key"]))
            if mode == "local" and entry["key"] == current_key:
                selected = self.selector.count() - 1
        for profile in cfg.api_profiles():
            self.selector.addItem(f"API · {profile['name']} ({profile.get('model') or '?'})", ("api", profile["id"]))
            if mode == "api" and profile["id"] == active_profile:
                selected = self.selector.count() - 1
        self.selector.setCurrentIndex(selected)
        self.selector.blockSignals(False)
        self._update_status()

    def _load_selected(self) -> None:
        ok, message = self.s.load_local_model(self.s.config.get("reasoning.local.model_key", ""))
        if not ok:
            QMessageBox.warning(self, "Local model", message)
        self.refresh_backend()

    def _update_status(self) -> None:
        mode = self.s.config.get("reasoning.mode", "disabled")
        rt = self.s.runtime
        self.btn_load.setVisible(mode == "local" and rt.state not in ("starting", "loading", "ready", "stopping"))
        if mode == "disabled":
            self.status.set("Disabled", "idle")
            self.status_detail.setText("Reasoning is off. Choose a local model or an API profile to chat.")
        elif mode == "local":
            entry = self.s.registry.get(self.s.config.get("reasoning.local.model_key", ""))
            name = display_name(rt.model) if rt.model else (display_name(entry) if entry else "no model")
            state = rt.state
            if state == "ready":
                self.status.set("Local · ready", "ok")
                info = f"{name} on this computer · context {rt.n_ctx or '?'} tokens · loaded in {rt.load_seconds}s"
                placement = describe_placement(rt.load_info)
                if placement:
                    info += f" · {placement}"
                self.status_detail.setText(info + " · nothing leaves this machine")
            elif state in ("starting", "loading"):
                self.status.set("Local · loading", "busy")
                self.status_detail.setText(f"Loading {name}…")
            elif state == "failed":
                self.status.set("Local · failed", "bad")
                self.status_detail.setText(f"{rt.error}  (Models → Downloaded to retry)")
            else:
                self.status.set("Local · not loaded", "warn")
                self.status_detail.setText(f"{name} is not loaded. Press Load (models are never loaded "
                                           "automatically at start-up).")
        else:
            profile = self.s.config.active_api_profile()
            if profile:
                remembered = self.s.credentials.get(profile["id"], profile.get("base_url", ""))
                self.status.set("API · remote" if "localhost" not in profile.get("base_url", "") and
                                "127.0.0.1" not in profile.get("base_url", "") else "API · local server", "ok")
                share = "shared" if self.s.config.get("privacy.share_profile_with_api") else "not shared"
                self.status_detail.setText(
                    f"{profile['name']} · {profile.get('base_url')} · model {profile.get('model')} · "
                    f"key {'available' if remembered else 'missing'} · your private profile is {share}")
            else:
                self.status.set("API · no profile", "bad")
                self.status_detail.setText("Add an API profile in Settings → Reasoning.")

    def _on_selector(self, index: int) -> None:
        kind, ident = self.selector.itemData(index)
        cfg = self.s.config
        if kind == "disabled":
            cfg.set("reasoning.mode", "disabled")
        elif kind == "local":
            ok, message = self.s.load_local_model(ident)
            if not ok:
                QMessageBox.warning(self, "Local model", message)
        elif kind == "api":
            cfg.set("reasoning.active_api_profile", ident)
            cfg.set("reasoning.mode", "api")
        self.refresh_backend()

    # -- transcript -----------------------------------------------------------------
    def _rebuild(self) -> None:
        self.transcript.clear()
        self._bubbles.clear()
        conv = self.session.conversation
        if not conv.messages:
            hint = label(f"Start a conversation with {self.s.brain.name}. Your chats are stored on this computer "
                         "and can be reopened from History.", "muted")
            hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.transcript.add(hint)
        for message in conv.messages:
            self._add_message(message, scroll=False)
        QTimer.singleShot(0, self.transcript.scroll_to_bottom)

    def _add_message(self, message: dict, scroll: bool = True) -> None:
        if not self._bubbles:
            self.transcript.clear()
        bubble = MessageBubble(message, self.s.brain.name)
        bubble.authorize.connect(self._authorize_task)
        bubble.reject.connect(self._reject_task)
        bubble.watch.connect(self.open_browser.emit)
        self._bubbles[message["id"]] = bubble
        self.transcript.add(bubble)
        if scroll:
            QTimer.singleShot(0, self.transcript.scroll_to_bottom)

    def _mark_dirty(self, message_id: str) -> None:
        self._dirty.add(message_id)
        if not self._render_timer.isActive():
            self._render_timer.start()

    def _flush(self) -> None:
        bar = self.transcript.verticalScrollBar()
        at_bottom = bar.value() >= bar.maximum() - 40
        for message_id in list(self._dirty):
            bubble = self._bubbles.get(message_id)
            message = self.session.conversation.find(message_id)
            if bubble is not None and message is not None:
                bubble.update_from(message)
        self._dirty.clear()
        self._render_timer.stop()
        if at_bottom:
            QTimer.singleShot(0, self.transcript.scroll_to_bottom)

    # -- actions --------------------------------------------------------------------------
    def _send(self) -> None:
        if self.session.busy:
            return
        text = self.input.toPlainText().strip()
        if not text:
            return
        self.input.clear()
        self.session.send(text)

    def _on_busy(self, busy: bool) -> None:
        self.btn_send.setVisible(not busy)
        self.btn_stop.setVisible(busy)
        self.btn_browse.setEnabled(not busy)
        self.selector.setEnabled(not busy)
        if not busy:
            self._flush()

    def _new_chat(self) -> None:
        self.session.new_conversation()
        self.input.setFocus()

    def _show_history(self) -> None:
        menu = QMenu(self)
        items = self.s.conversations.list()[:25]
        if not items:
            menu.addAction("No saved conversations").setEnabled(False)
        for item in items:
            when = item["updated"][:16].replace("T", " ")
            action = menu.addAction(f"{item['title'][:50]}  —  {when}")
            action.triggered.connect(lambda _c=False, cid=item["id"]: self.session.open(cid))
        menu.addSeparator()
        menu.addAction("Delete this conversation").triggered.connect(self._delete_current)
        menu.exec(self.btn_history.mapToGlobal(self.btn_history.rect().bottomLeft()))

    def _delete_current(self) -> None:
        if QMessageBox.question(self, "Delete conversation",
                                "Delete the current conversation from this computer?") == QMessageBox.StandardButton.Yes:
            self.session.delete_current()

    def _propose_task(self) -> None:
        text = self.input.toPlainText().strip()
        if not text:
            QMessageBox.information(self, "Browser task", "Type the goal of the browser task first, e.g. "
                                    "\"Find the latest Python release on python.org\".")
            return
        self.input.clear()
        self.session.propose_browser_task(text)

    def _authorize_task(self, task_id: str) -> None:
        ok, message = self.s.browser.authorize(task_id)
        if not ok:
            QMessageBox.warning(self, "Browser task", message)
            return
        self.open_browser.emit(task_id)

    def _reject_task(self, task_id: str) -> None:
        self.s.tasks.update(task_id, status=T.REJECTED, error="Rejected by the user.")
