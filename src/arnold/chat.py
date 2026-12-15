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
    phase = Signal()                       # a meaningful new phase (reasoning finished, answer begins)

    def __init__(self, services, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.s = services
        self.store: ConversationStore = services.conversations
        self.client = ChatClient(self)
        self.memory = getattr(services, "memory", None)   # long-term event log (core/memory.py), optional
        self._request: Optional[ChatRequest] = None
        self._reasoned = False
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
    def _spoken(self) -> bool:
        voice = getattr(self.s, "voice", None)
        return bool(voice is not None and voice.output_enabled)

    def send(self, text: str, via: str = "") -> bool:
        text = (text or "").strip()
        if not text or self.busy:
            return False
        extra = {"via": via} if via else {}
        try:
            endpoint = resolve(self.s.config, self.s.credentials, self.s.runtime)
        except EndpointUnavailable as exc:
            msg = self.conversation.add("user", text, status="unsent", **extra)
            self.message_added.emit(msg)
            self._remember(msg)
            note = self.conversation.add("notice", exc.message, status="error")
            self.message_added.emit(note)
            self._save()
            return False
        include_private = endpoint.kind == "local" or bool(self.s.config.get("privacy.share_profile_with_api"))
        system = self.s.brain.system_prompt(include_private=include_private, spoken=self._spoken())
        max_tokens = int(self.s.config.get("reasoning.max_tokens", 1024))
        reserve = min(max_tokens, max(256, endpoint.context_tokens // 4))
        try:
            messages, dropped = fit_messages(system, self.conversation.context_messages(), text,
                                             endpoint.context_tokens, reserve)
        except ContextTooSmall as exc:
            note = self.conversation.add("notice", str(exc), status="error")
            self.message_added.emit(note)
            return False
        user = self.conversation.add("user", text, status="pending", **extra)
        self.message_added.emit(user)
        assistant = self.conversation.add("assistant", "", status="streaming", backend=endpoint.label,
                                          endpoint_kind=endpoint.kind, dropped_context=dropped)
        self.message_added.emit(assistant)
        self._user_id, self._assistant_id = user["id"], assistant["id"]
        self._start_request(endpoint, messages, max_tokens)
        return True

    def _start_request(self, endpoint, messages: list[dict], max_tokens: int) -> None:
        stream = bool(self.s.config.get("reasoning.stream", True))
        request = self.client.send(endpoint, messages, stream=stream,
                                   temperature=float(self.s.config.get("reasoning.temperature", 0.7)),
                                   max_tokens=max_tokens)
        self._request = request
        self._reasoned = False
        request.delta.connect(lambda chunk, r=request: self._on_delta(r, chunk))
        request.reasoning.connect(lambda _chunk, r=request: self._on_reasoning(r))
        request.finished.connect(lambda result, r=request: self._on_finished(r, result))
        self.busy_changed.emit(True)

    def _on_reasoning(self, request: ChatRequest) -> None:
        if request is self._request:
            self._reasoned = True

    # -- greeting ----------------------------------------------------------------
    def greet(self, now_text: str = "") -> bool:
        """Arnold says hello when it opens.

        A local model writes the greeting (it knows the time and when you last talked). For an
        API backend no paid request is made automatically: a short fixed line is used, and so it
        is when no model can answer; those messages are marked ``backend: "Arnold (scripted)"``.
        The greeting is never sent back to a model as context.
        """
        if self.busy:
            return False
        import datetime as _dt

        cfg = self.s.config
        previous = [c for c in self.store.list() if c["id"] != self.conversation.id]
        last_seen = self.conversation.updated if self.conversation.messages else (previous[0]["updated"]
                                                                                   if previous else "")
        if self.conversation.messages:
            try:
                age = _dt.datetime.now(_dt.timezone.utc) - _dt.datetime.fromisoformat(self.conversation.updated)
            except ValueError:
                age = _dt.timedelta(days=1)
            if age.total_seconds() > 60 * int(cfg.get("general.new_chat_after_min", 30)):
                self.new_conversation()
        try:
            endpoint = resolve(cfg, self.s.credentials, self.s.runtime)
        except EndpointUnavailable:
            endpoint = None
        if endpoint is None or endpoint.kind != "local":
            mode = cfg.get("reasoning.mode", "disabled")
            if endpoint is not None:
                text = "Online. I'm running on your API profile today. Talk to me when you're ready."
            elif mode == "local" and getattr(self.s.runtime, "state", "") == "failed":
                text = "Online, but the model didn't load. Check Models and I'll try again."
            else:
                text = "Online. No model loaded yet, so I'm all ears and no brain. Pick one in Models."
            msg = self.conversation.add("assistant", "", status="streaming", backend="Arnold (scripted)",
                                        kind="greeting")
            self.message_added.emit(msg)
            msg["content"], msg["status"] = text, "ok"
            self.message_updated.emit(msg["id"])
            self._remember(msg)
            self._save()
            return True
        local = _dt.datetime.now().astimezone()
        part = ("night" if local.hour < 5 else "morning" if local.hour < 12 else
                "afternoon" if local.hour < 18 else "evening")
        when = now_text or local.strftime(f"%A %d %B %Y, %H:%M ({part})")
        if last_seen:
            try:
                gap = _dt.datetime.now(_dt.timezone.utc) - _dt.datetime.fromisoformat(last_seen)
                hours = gap.total_seconds() / 3600
                ago = (f"{int(gap.total_seconds() // 60)} minutes" if hours < 1 else
                       f"{hours:.0f} hours" if hours < 48 else f"{hours / 24:.0f} days")
                title = previous[0]["title"] if previous and not self.conversation.messages else self.conversation.title
                history = f"You last talked {ago} ago (conversation: \"{title[:60]}\")."
            except ValueError:
                history = ""
        else:
            history = "This is your first conversation with the user."
        instruction = (f"[Arnold was just opened by the user. Local time: {when}. {history} Greet them in one "
                       "short spoken sentence, in character. At most one question. Do not mention these "
                       "notes.]")
        system = self.s.brain.system_prompt(include_private=True, spoken=self._spoken(), diagrams=False)
        messages = [{"role": "system", "content": system}, {"role": "user", "content": instruction}]
        assistant = self.conversation.add("assistant", "", status="streaming", backend=endpoint.label,
                                          endpoint_kind=endpoint.kind, kind="greeting")
        self.message_added.emit(assistant)
        self._user_id, self._assistant_id = "", assistant["id"]
        self._start_request(endpoint, messages, 120)
        return True

    def stop(self) -> None:
        if self._request is not None:
            self._request.cancel()

    def _on_delta(self, request: ChatRequest, chunk: str) -> None:
        if request is not self._request:
            return
        message = self.conversation.find(self._assistant_id)
        if message is not None:
            if self._reasoned and not message["content"]:
                self.phase.emit()          # the model finished thinking and starts the answer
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
