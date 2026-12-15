"""Chat session logic (no widgets): conversations, sending, stopping, context.

The Chat page only renders what this object reports. One request at a time;
signals from a superseded request are ignored, so a late callback can never
write into the wrong message or conversation.
"""
from __future__ import annotations

import logging
from typing import Optional

from PySide6.QtCore import QObject, Signal

from .core import tasks as task_states
from .core.conversations import Conversation, ConversationStore
from .llm.client import ChatClient, ChatRequest
from .llm.context import ContextTooSmall, fit_messages
from .llm.endpoints import EndpointUnavailable, resolve

log = logging.getLogger(__name__)


class ChatSession(QObject):
    conversation_changed = Signal()
    message_added = Signal(dict)
    message_updated = Signal(str)          # message id
    busy_changed = Signal(bool)
    notice = Signal(str)

    def __init__(self, services, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.s = services
        self.store: ConversationStore = services.conversations
        self.client = ChatClient(self)
        self.memory = getattr(services, "memory", None)   # long-term event log (core/memory.py), optional
        self._request: Optional[ChatRequest] = None
        self._assistant_id = ""
        self._user_id = ""
        last = self.s.config.get("general.last_conversation", "") if hasattr(self.s, "config") else ""
        self.conversation = (self.store.load(last) if last else None) or Conversation()
        services.tasks.changed.connect(self._on_task_changed)

    # -- conversations -----------------------------------------------------
    @property
    def busy(self) -> bool:
        return self._request is not None

    def new_conversation(self) -> None:
        self.stop()
        if self.conversation.messages:
            self.store.save(self.conversation)
        self.conversation = Conversation()
        self.conversation_changed.emit()

    def open(self, conv_id: str) -> bool:
        conv = self.store.load(conv_id)
        if conv is None:
            return False
        self.stop()
        self.conversation = conv
        self.s.config.set("general.last_conversation", conv.id)
        self.conversation_changed.emit()
        return True

    def delete_current(self) -> None:
        self.stop()
        self.store.delete(self.conversation.id)
        if self.memory is not None:
            try:
                self.memory.forget_conversation(self.conversation.id)   # deleting means forgetting
            except Exception:  # noqa: BLE001 - logged; the conversation file is gone either way
                log.exception("could not forget the conversation's events")
        self.conversation = Conversation()
        self.conversation_changed.emit()

    def _remember(self, message: dict, conversation: Optional[Conversation] = None) -> None:
        """Append a message that reached its final state to the event log (never breaks the chat)."""
        if self.memory is None or message is None:
            return
        try:
            self.memory.record_message(message, (conversation or self.conversation).id)
        except Exception:  # noqa: BLE001
            log.exception("could not record a chat event")

    def _save(self) -> None:
        self.store.save(self.conversation)
        if self.s.config.get("general.last_conversation", "") != self.conversation.id:
            self.s.config.set("general.last_conversation", self.conversation.id)

    # -- sending -------------------------------------------------------------
    def send(self, text: str) -> bool:
        text = (text or "").strip()
        if not text or self.busy:
            return False
        try:
            endpoint = resolve(self.s.config, self.s.credentials, self.s.runtime)
        except EndpointUnavailable as exc:
            msg = self.conversation.add("user", text, status="unsent")
            self.message_added.emit(msg)
            self._remember(msg)
            note = self.conversation.add("notice", exc.message, status="error")
            self.message_added.emit(note)
            self._save()
            return False
        include_private = endpoint.kind == "local" or bool(self.s.config.get("privacy.share_profile_with_api"))
        system = self.s.brain.system_prompt(include_private=include_private)
        max_tokens = int(self.s.config.get("reasoning.max_tokens", 1024))
        reserve = min(max_tokens, max(256, endpoint.context_tokens // 4))
        try:
            messages, dropped = fit_messages(system, self.conversation.context_messages(), text,
                                             endpoint.context_tokens, reserve)
        except ContextTooSmall as exc:
            note = self.conversation.add("notice", str(exc), status="error")
            self.message_added.emit(note)
            return False
        user = self.conversation.add("user", text, status="pending")
        self.message_added.emit(user)
        assistant = self.conversation.add("assistant", "", status="streaming", backend=endpoint.label,
                                          endpoint_kind=endpoint.kind, dropped_context=dropped)
        self.message_added.emit(assistant)
        self._user_id, self._assistant_id = user["id"], assistant["id"]
        stream = bool(self.s.config.get("reasoning.stream", True))
        request = self.client.send(endpoint, messages, stream=stream,
                                   temperature=float(self.s.config.get("reasoning.temperature", 0.7)),
                                   max_tokens=max_tokens)
        self._request = request
        request.delta.connect(lambda chunk, r=request: self._on_delta(r, chunk))
        request.finished.connect(lambda result, r=request: self._on_finished(r, result))
        self.busy_changed.emit(True)
        return True

    def stop(self) -> None:
        if self._request is not None:
            self._request.cancel()

    def _on_delta(self, request: ChatRequest, chunk: str) -> None:
        if request is not self._request:
            return
        message = self.conversation.find(self._assistant_id)
        if message is not None:
            message["content"] += chunk
            self.message_updated.emit(message["id"])

    def _on_finished(self, request: ChatRequest, result: dict) -> None:
        if request is not self._request:
            return
        self._request = None
        request.deleteLater()
        user = self.conversation.find(self._user_id)
        message = self.conversation.find(self._assistant_id)
        if message is not None:
            message["elapsed_s"] = result.get("elapsed_s")
            message["first_token_s"] = result.get("first_token_s")
            timings = result.get("timings") or {}
            if isinstance(timings, dict) and timings.get("predicted_per_second"):
                message["tokens_per_s"] = round(float(timings["predicted_per_second"]), 1)
            usage = result.get("usage") or {}
            if isinstance(usage, dict) and usage.get("completion_tokens"):
                message["completion_tokens"] = usage["completion_tokens"]
            if result.get("ok"):
                message["content"] = result.get("text", "")
                message["status"] = "ok"
                message["finish_reason"] = result.get("finish_reason")
                if user is not None:
                    user["status"] = "ok"
            elif result.get("cancelled"):
                message["content"] = result.get("text", "")
                message["status"] = "stopped"
                if user is not None:
                    user["status"] = "ok"
            else:
                message["content"] = result.get("error", "The request failed.")
                message["status"] = "error"
                message["error_kind"] = result.get("kind", "")
                if user is not None:
                    user["status"] = "failed"
            self.message_updated.emit(message["id"])
            self._remember(user)
            self._remember(message)
        self._save()
        self.busy_changed.emit(False)

    # -- browser tasks ---------------------------------------------------------
    def propose_browser_task(self, goal: str, start_url: str = "") -> Optional[dict]:
        goal = (goal or "").strip()
        if not goal:
            return None
        from .browser.controller import task_allowed_domains

        task = self.s.tasks.create(goal, origin="chat", conversation_id=self.conversation.id,
                                   start_url=start_url)
        cfg = self.s.config
        sites = task_allowed_domains(goal, start_url, cfg.get("browser.allowed_domains", []))
        mode = "read-only" if cfg.get("browser.mode") == "read_only" else "interactive (asks before submitting)"
        plan = (f"Mode: {mode} · routing: {cfg.get('browser.router')} · sites: {', '.join(sites) or 'none'}"
                + (" + local test sites" if cfg.get("browser.allow_loopback") else ""))
        msg = self.conversation.add("task", goal, status="proposed", task_id=task["id"], plan=plan)
        self.message_added.emit(msg)
        self._remember(msg)
        self._save()
        return task

    def _on_task_changed(self, task_id: str) -> None:
        task = self.s.tasks.get(task_id)
        if not task or task.get("origin") != "chat":
            return
        conv = self.conversation if task.get("conversation_id") == self.conversation.id else \
            self.store.load(task.get("conversation_id", ""))
        if conv is None:
            return
        card = next((m for m in conv.messages if m.get("role") == "task" and m.get("task_id") == task_id), None)
        if card is not None and card.get("status") != task["status"]:
            card["status"] = task["status"]
            if conv is self.conversation:
                self.message_updated.emit(card["id"])
        if task["status"] in task_states.FINAL_STATES and task["status"] != task_states.REJECTED:
            already = any(m.get("role") == "assistant" and m.get("task_id") == task_id for m in conv.messages)
            if not already:
                if task["status"] == task_states.SUCCEEDED:
                    text = f"Browser task finished: {task.get('result') or '(no answer text)'}"
                else:
                    text = f"Browser task {task['status']}: {task.get('error') or 'no details'}"
                msg = conv.add("assistant", text, status="browser_result", task_id=task_id,
                               backend="Browser")
                self._remember(msg, conv)
                if conv is self.conversation:
                    self.message_added.emit(msg)
        self.store.save(conv)
