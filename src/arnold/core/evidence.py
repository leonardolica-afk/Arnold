"""The evidence of how each local reply came about, kept for the one who mends Arnold: ``<data>/evidence/<conversation>.jsonl``.

``core/mind.py`` holds the last turns while Arnold runs, and a thought that was cut short is thrown away with its request. What
went wrong yesterday could therefore only be guessed. Here every finished thing becomes one line of JSON:

``request``   what a model was sent (messages, settings) and what came back: its text, its whole thought, also a thought that was
              given up, how it ended and how long it took. Messages that the request before already had are named, not repeated.
``decided``   which rule took the message, and for a drawing the words that chose it
``visual``    every version of a visual, whole: its spec draws it again
``turn``      the question, the reply, the turn's events with their times, the settings of that moment and Arnold's own log lines

No page shows it, no model is given it, nothing sends it: ``scripts/read_evidence.py`` reads it. It follows the rules of the chat.
Nothing of a chat off the record or of an online model is written; deleting a chat, or taking it off the record, deletes its file;
once the password vault stood in a conversation's prompt, words are left out of that conversation and only times remain.
Keys are masked as in the log. ``evidence.keep`` switches it off, over ``evidence.max_mb`` the oldest files go.
"""
from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path
from typing import Any, Optional

from PySide6.QtCore import QObject

from . import about, paths, vault
from .logsetup import redact
from .memory import now

log = logging.getLogger(__name__)

WITHHELD = "withheld: the password vault was open to this conversation"
VAULT = vault.vault_prompt([""]).split(".")[0]           # how that part of the prompt begins
LINES = 200                                              # log lines kept of one turn
TIDY_EVERY = 20                                          # turns
SETTINGS = {"effort": "reasoning.effort", "think_limit_s": "reasoning.think_limit_s", "max_tokens": "reasoning.max_tokens", "level": "performance.level", "visuals": "visual.mode",
            "small_answers": "cortex.answers", "small_openers": "cortex.openers"}


def cleaned(value: Any) -> Any:
    """The same value, with keys masked and embedded pictures left out."""
    if isinstance(value, str):
        return f"<{value[:30]}..., {len(value)} letters>" if value.startswith("data:") and len(value) > 2000 else redact(value)
    if isinstance(value, dict):
        return {str(k): cleaned(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [cleaned(v) for v in value]
    return value if value is None or isinstance(value, (bool, int, float)) else redact(str(value))


def why(text: str, plan) -> dict:
    """What the planner made of a message, and the words that made it so."""
    from ..visual import intent, labs, sets

    asked = intent.EXPLICIT.search(text)
    lab = next((v["lab"] for v in (sets.views(plan.spec) if plan.spec else []) if v.get("kind") == "lab"), "")
    return {"action": plan.action, "form": plan.kind, "explicit": plan.explicit, "asked_by": asked[0] if asked else "", "types": plan.types, "panels": plan.panels,
            "question": plan.question, "tour": bool(plan.says), **({"lab": lab, "lab_words": labs.heard(lab, text)} if lab else {})}


class _Lines(logging.Handler):
    """Arnold's log lines while a turn runs."""

    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        self.lines: Optional[list[str]] = None

    def emit(self, record: logging.LogRecord) -> None:
        lines = self.lines
        if lines is not None and len(lines) < LINES:
            try:
                lines.append(self.format(record))
            except Exception:  # noqa: BLE001 - a line that cannot be written is no reason to disturb who wrote it
                self.handleError(record)


class Evidence(QObject):
    def __init__(self, services, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.s, self.chat = services, services.chat
        self.root: Path = paths.data_dir() / "evidence"
        self._turn = self._chat_id = ""                  # of the running turn
        self._began: dict[str, str] = {}                 # turn -> when it began
        self._last: dict[str, tuple[str, list]] = {}     # conversation -> (its last request, the messages of it)
        self._closed: dict[str, bool] = {}               # conversation -> the vault was open to it
        self._seen: set = set()                          # versions of visuals that are written
        self._turns = 0
        self._failed = False
        self._lines = _Lines()
        logging.getLogger("arnold").addHandler(self._lines)
        chat = self.chat
        chat.client.sent.connect(self._on_sent)
        chat.decided.connect(self._on_decided)
        for shown in (chat.visual_ready, chat.visual_more, chat.visual_waiting):
            shown.connect(lambda conversation, message, _x: self._visuals(conversation, message))
        services.mind.began.connect(self._on_began)
        services.mind.grew.connect(self._on_grew)
        self.tidy()

    def close(self) -> None:
        logging.getLogger("arnold").removeHandler(self._lines)
        self._lines.close()

    def path(self, conversation: str) -> Path:
        return self.root / ("".join(c for c in conversation if c.isalnum()) + ".jsonl")

    def forget(self, conversation: str) -> None:
        """The chat was deleted or taken off the record."""
        self._last.pop(conversation, None)
        self.path(conversation).unlink(missing_ok=True)

    def tidy(self) -> None:
        """Over the limit the files that were not written to for longest go."""
        try:
            files = sorted(((p.stat().st_mtime, p.stat().st_size, p) for p in self.root.glob("*.jsonl")), key=lambda f: f[0])
            over = sum(size for _t, size, _p in files) - float(self.s.config.get("evidence.max_mb", 300)) * 1e6
            for _t, size, path in files:
                if over <= 0:
                    break
                path.unlink(missing_ok=True)
                over -= size
        except OSError as exc:
            log.warning("could not tidy the evidence: %s", exc)

    # -- may it be written, and with its words? ----------------------------------------------------------------------
    def _here(self) -> bool:
        return bool(self.s.config.get("evidence.keep", True)) and self.s.config.get("reasoning.mode") != "api"

    def _conversation(self, ident: str):
        """The conversation, unless it is gone or off the record."""
        conv = self.chat.conversation if ident == self.chat.conversation.id else self.s.conversations.load(ident)
        return conv if conv is not None and not conv.private else None

    def _is_closed(self, ident: str) -> bool:
        if ident not in self._closed:                    # (an earlier run of Arnold may have seen the vault)
            path = self.path(ident)
            try:
                self._closed[ident] = path.is_file() and WITHHELD.encode() in path.read_bytes()
            except OSError:
                self._closed[ident] = True
        return self._closed[ident]

    def _write(self, ident: str, kind: str, row: dict) -> None:
        """One line. Never breaks a reply: a disk that refuses is told once in the log."""
        try:
            if not ident or self._conversation(ident) is None:
                return
            line = json.dumps({**cleaned(row), "kind": kind, "at": now()}, ensure_ascii=False, separators=(",", ":"))
            path = self.path(ident)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("ab+") as f:
                if f.tell():
                    f.seek(-1, 2)
                    if f.read(1) != b"\n":               # the last line was cut off by a crash: it stays alone
                        f.write(b"\n")
                f.write(line.encode("utf-8", "replace") + b"\n")
            self._failed = False
        except Exception as exc:  # noqa: BLE001 - evidence is never worth a reply
            if not self._failed:
                log.warning("could not keep the evidence: %s", exc)
            self._failed = True

    # -- requests ----------------------------------------------------------------------------------------------------
    def _on_sent(self, request, payload: dict) -> None:
        if request.endpoint.kind != "local" or not self._here():
            return
        ident = self._whose(request.what)
        messages = payload.get("messages") or []
        if any(VAULT in str(m.get("content") or "") for m in messages):
            self._closed[ident] = True
        row = {"id": uuid.uuid4().hex[:8], "turn": self._turn if ident == self._chat_id else "", "for": request.what,
               "who": "small" if request.endpoint.model == "arnold-cortex" else "big", "model": request.endpoint.label, "sent": now(),
               "asked": {k: v for k, v in payload.items() if k not in ("messages", "model")}}
        if request.what == "read ahead":
            row["messages"] = {"letters": sum(len(str(m.get("content") or "")) for m in messages)}
        else:
            row["messages"] = self._new_of(ident, row["id"], messages)
        request.finished.connect(lambda result, r=row, i=ident: self._on_finished(i, r, result))

    def _whose(self, what: str) -> str:
        """The conversation a request belongs to: a visual may be made for one that is no longer open."""
        if what == "keeper":                             # (not the open one: deleting a chat takes this with it)
            return self.s.keeper.chat_id
        if what == "studio":
            piece = self.chat.desk.studio.working
            return piece.conversation_id if piece is not None else ""
        job = getattr(self.chat, "_visual_job", None) if what == "visual" else None
        return str((job or {}).get("conversation_id") or self.chat.conversation.id)

    def _new_of(self, ident: str, request: str, messages: list) -> Any:
        """The messages, without those the last request of this conversation began with as well."""
        before, had = self._last.get(ident, ("", []))
        same = 0
        while same < min(len(had), len(messages)) and had[same] == messages[same]:
            same += 1
        self._last[ident] = (request, list(messages))
        return {"as": before, "first": same, "and": messages[same:]} if same else messages

    def _on_finished(self, ident: str, row: dict, result: dict) -> None:
        ended = "cancelled" if result.get("cancelled") else result.get("kind") if not result.get("ok") else result.get("finish_reason") or "stop"
        text, thought = str(result.get("text") or ""), str(result.get("reasoning") or "")
        if self._is_closed(ident):
            row, text, thought = {**row, "messages": WITHHELD}, "", ""
            row["asked"].pop("response_format", None)
        self._write(ident, "request", {**row, "text": text, "thought": thought, "letters": [len(str(result.get("text") or "")), len(str(result.get("reasoning") or ""))],
                                       "ended": ended, "error": result.get("error") or "", "first_s": result.get("first_token_s"), "took_s": result.get("elapsed_s"),
                                       "timings": result.get("timings")})

    # -- decisions, visuals, turns -----------------------------------------------------------------------------------
    def _on_decided(self, by: str, text: str, plan) -> None:
        ident = self.chat.conversation.id
        if self._here():
            self._write(ident, "decided", {"turn": self._turn, "by": by, **(why(text, plan) if plan is not None and not self._is_closed(ident) else {})})

    def _visuals(self, ident: str, message_id: str) -> None:
        from ..visual import records

        conv = self._conversation(ident) if self._here() else None
        message = conv.find(message_id) if conv is not None else None
        if message is None or message.get("endpoint_kind") == "api":
            return
        for record in records.of(message):
            version = (ident, record["id"], json.dumps(record["spec"], sort_keys=True, default=str))
            key = hash(version)
            if key not in self._seen:
                self._seen.add(key)
                shown = {k: record.get(k) for k in ("id", "rev", "origin")} if self._is_closed(ident) else record
                self._write(ident, "visual", {"turn": self._turn if ident == self._chat_id else "", "message": message_id, "record": shown})

    def _on_began(self, _trace) -> None:
        self._turn, self._chat_id = uuid.uuid4().hex[:8], self.chat.conversation.id
        self._began = {self._turn: now()}
        self._lines.lines = []

    def _on_grew(self, trace) -> None:
        began = self._began.pop(self._turn, "") if trace.done and trace is self.s.mind.now else ""
        if not began:
            return                                       # it goes on, or it is written already
        lines, self._lines.lines = self._lines.lines or [], None
        conv = self._conversation(self._chat_id) if self._here() else None
        reply = (conv.find(trace.message_id) if conv is not None and trace.message_id else None) or {}
        if conv is None or reply.get("endpoint_kind") == "api":
            return
        closed = self._is_closed(self._chat_id)
        if trace.message_id:
            self._visuals(self._chat_id, trace.message_id)
        kept = {k: v for k, v in reply.items() if k not in ("visual", "visuals") and not (closed and k not in ("id", "status", "metrics", "route", "backend"))}
        events = [[round(e.at, 2), e.kind, {"letters": len(e.data["text"])} if e.kind in ("think", "said") else {} if closed else e.data] for e in trace.events]
        self._write(self._chat_id, "turn", {"turn": self._turn, "began": began, "version": about.VERSION, "asked": WITHHELD if closed else trace.text("ask"), "reply": kept,
                                            "settings": {**{k: self.s.config.get(v) for k, v in SETTINGS.items()}, "model": self._loaded()}, "events": events, "log": lines})
        self._turns += 1
        if self._turns % TIDY_EVERY == 0:
            self.tidy()

    def _loaded(self) -> dict:
        """The big model as it is loaded now."""
        runtime = self.s.runtime
        return {"file": (getattr(runtime, "model", None) or {}).get("filename", ""), "layers": (getattr(runtime, "load_info", None) or {}).get("gpu_layers", ""),
                "context": getattr(runtime, "n_ctx", 0)}
