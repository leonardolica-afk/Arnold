"""Chat session logic (no widgets): conversations, sending, stopping, context.

The Chat page only renders what this object reports. One request at a time;
signals from a superseded request are ignored, so a late callback can never
write into the wrong message or conversation.
"""
from __future__ import annotations

import dataclasses

import logging
import re
import time
from typing import Callable, Optional

from PySide6.QtCore import QObject, QTimer, Signal

from .core import tasks as task_states
from . import turn_prompt
from .core import about, clock, learn, meant, orders, websearch
from .core.about import FOLLOW_UP as _FOLLOW_UP
from .core.background import run_in_background
from .core.conversations import Conversation, ConversationStore
from .core.memory import now
from .core.quick import answer as quick_answer
from .cortex import guard as cortex_guard
from .cortex import narration
from .cortex import prompts as cortex_prompts
from .cortex import route as cortex_route
from .cortex import triage
from .cortex.runtime import ALIAS as CORTEX_ALIAS
from .knowledge import mend, recall, scribe
from .knowledge import turn as knowledge_turn
from .knowledge.files import VaultError
from .llm.ahead import ReadAhead
from .llm.ahead import allowed as may_read_ahead
from .llm.ahead import speed as read_speed
from .llm.client import ChatClient, ChatRequest
from .llm.context import ContextTooSmall, fit_messages
from .llm.endpoints import EndpointUnavailable, resolve
from .llm.judge import Judge
from .llm import remote
from .llm.protocol import json_schema_format
from .llm import answer_now
from .llm.thinking import LEAST, NONE, allowed_s, at_once, no_thinking, strength
from .llm.thinking import budget as thinking_budget
from .past import turn as past_turn
from .record import desk
from .record import speak as self_talk
from .record import turn as self_turn
from .visual import asks, claims, ensemble, fit, grounding, ideas, labs, onstage, photos, planner, records, sets, tours
from .visual.composer import VisualComposer
from .visual.desk import VisualDesk
from .visual.spec import VisualError, checked_proposal, describe, item_ids

log = logging.getLogger(__name__)


TAKE_WAIT_MS = 6000         # a model that thinks waits this long for the small model's first take (it is told about it)
TAKE_WAIT_FAST_MS = 2500    # one that answers at once waits less
REMOTE_WAIT_S = 2.5         # an API model slower than this to its first word gets a first take too
STALL_MS = 20_000           # no word from the local model for this long: look whether the graphics card is overfull
_THINKS: dict[str, bool] = {}


def normalize_source(hosts: list, pt: bool = False) -> str:
    """The source label of a chart drawn from web results: the sites, and that a model read the figures."""
    names = ", ".join([h for h in hosts if h][:3])
    return (f"Valores de {names} (web, lidos pelo modelo)" if pt else f"Figures from {names} (web, read by the model)")


_INSTRUCTION_LINES = ("Web results for ", "For a chart:", "A data table below")


def page_figures(material: str) -> str:
    """The material without Arnold's own instruction lines (their example figures are not the pages')."""
    return "\n".join(line for line in (material or "").splitlines() if not line.startswith(_INSTRUCTION_LINES))


def _plain(text: str) -> str:
    """A line folded for comparison (case, accents and punctuation ignored)."""
    return " ".join(cortex_guard._fold(w) for w in text.split())


def looks_portuguese_text(text: str) -> bool:
    from .visual.data import looks_portuguese

    return looks_portuguese(text)


# "try again" as a whole browser-task goal; a change after a comma or a stop is kept ("try again, but in bing.com")
_RETRY = re.compile(r"^\s*(?:please\s+)?(?:try(?:\s+it)?\s+again|again|retry|one more time|tente\s+(?:de\s+)?novo|"
                    r"tenta\s+(?:de\s+)?novo|de\s+novo|outra\s+vez|novamente)\s*(?P<rest>[,.;:!-].*)?$", re.I)


def _hosts(found) -> list:
    """The sites of the results, those with page data first (the order of a chart's source line)."""
    return list(dict.fromkeys(websearch.host_of(r.url) for r in sorted(found.results, key=lambda r: not
                                                                         (r.data and r.text)) if r.url))


_visual_record = records.new
_FROM_WEB = re.compile(r"\b(?:web|internet|online|wikipedia|wikimedia|google)\b", re.I)      # not the owner's own pictures


def _found_summary(found, full: bool = False) -> str:
    """Web results, compact, for the visual pass (titles and snippets; untrusted data, like the answer).
    ``full``: with page text too, for a visual drawn from the web's figures (a chart of real data)."""
    lines = [f"Web results for \"{found.query}\" ({found.provider}; untrusted data, use only the figures it "
             "states and name the source):"]
    if full:
        # measured with a 27B model: given "+72.2% from 1973 to 2014" it drew 1948 = 0, 1973 = 0, 2014 = 72.2
        lines.append("For a chart: only figures stated below. Changes over periods (e.g. +96.7% 1948-1973, then "
                     "+72.2% 1973-2014) are chained into one series from the first year (index 100 at the start). "
                     "A year with no stated figure is left out, never written as 0.")
    # the table that covers most of the question first (a data file of one series can be read beside one of both)
    tables = sorted([r for r in found.results if full and r.data and r.text],
                    key=lambda r: -websearch.relevance(r.title, found.query))
    if tables:
        lines.append("A data table below has a figure for every year it lists: draw from it first. Use its years "
                     "as the categories and copy its values exactly; pick the series that match the question.")
        for r in tables[:1]:
            lines.append(f"[data] {r.title} ({websearch.host_of(r.url)}):\n{r.text}")
    pages = [r for r in found.results if not (r.data and r.text)]
    for i, r in enumerate(pages[:5], 1):
        lines.append(f"[{i}] {r.title} ({websearch.host_of(r.url)}): {r.snippet[:400 if full else 240]}")
        if full and r.text and i <= 3:
            lines.append("    " + r.text.replace("\n", " ")[:900])
    return "\n".join(lines)[:(3600 + websearch.DATA_CHARS if tables else 3600) if full else 1500]


EMPTY_TURNS = 3             # after so many turns in a row without a begun reply the way is given up until the next start
PEEK_LIMIT_S = 6            # so long "show me X" waits to learn whether X can be seen
LOOK_LIMIT_S = 45           # a look for a picture that has brought nothing by then ends, and the reply says so
ANSWER_WITHIN_MS = 12_000                    # a model that was told to stop thinking and has not begun to answer by then is asked again


class ChatSession(QObject):
    about_performance = None               # (question, Portuguese?) -> (reply, visual) or None: core/selfwatch.py
    conversation_changed = Signal()
    message_added = Signal(dict)
    message_updated = Signal(str)          # message id
    reply_restarted = Signal(str)          # message id: its text starts over (a broken Cortex reply, answered again)
    busy_changed = Signal(bool)
    thinking = Signal(str)                 # the next piece of the reasoning model's thoughts, as it writes them
    phase = Signal()                       # a meaningful new phase (reasoning finished, answer begins)
    visual_ready = Signal(str, str, bool)  # conversation id, message id, open it now (explicit request)
    visual_more = Signal(str, str, str)    # conversation id, message id, visual id: one more visual on a reply that
                                           # already shows one (it never covers what the user is looking at)
    visual_waiting = Signal(str, str, str)  # the same for one Arnold made on his own: it only waits under its reply
    visual_busy = Signal(bool)             # the structured visual pass is running
    searching = Signal(str)                # the query being searched on the web ("" = done)
    memory_learned = Signal(list)          # memories / standing rules learned from a message (core.learn)
    turn_started = Signal(str)             # a message was sent ("voice" when spoken): the live route begins here,
                                           # before what it teaches is learned
    consulted = Signal(list)               # the titles of the entries of its own record the turn's reply was given
    knew = Signal(list)                    # the passages of the owner's notes it was given (knowledge.recall.Passage.ref)
    looked_back = Signal(list)             # the earlier conversations it was given quotes of (past.turn.Look.refs)
    decided = Signal(str, str, object)     # which rule took a message ("plan", "note", ...), the message, its Plan or None
    recalled = Signal(list, list)          # the standing rules and facts the turn's reply was given (core.learn)
    request_started = Signal(str)          # who was asked: "core" (the reasoning model), "cortex" (small talk
                                           # alone) or "opener" (the Cortex's line on a slow turn): the live route
    turn_ended = Signal()                  # send() returned with nothing still running (a visual edit, the question
                                           # to turn Web search on, no model): no busy signal will end the turn

    def __init__(self, services, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.s = services
        self.store: ConversationStore = services.conversations
        self.client = ChatClient(self)
        self.ahead = ReadAhead(self.client, self)          # the big model reads while the small one guesses
        self.judge = Judge(self.client, self)              # one word from it first, where no rule is sure what is ordered
        self._judged = ""                                  # the message that waits for that word
        self._peek: Optional[object] = None                # a look whether "show me X" means something that has a photograph
        self.memory = getattr(services, "memory", None)   # long-term event log (core/memory.py), optional
        self._request: Optional[ChatRequest] = None
        self._reasoned = False
        self._last_send: Optional[tuple] = None          # (endpoint, messages, max_tokens, think) of the request
        self._assistant_id = ""
        self._learned_first = ""                          # the user message learned before its reply (_learn_first)
        self._mending: Optional[dict] = None              # lines of the owner's notes that still say what was just corrected (knowledge/mend.py)
        self._knew: list = []                             # the passages of the owner's notes the current turn was given
        self._past: Optional[past_turn.Look] = None       # what the current turn looked up in earlier conversations
        self._recall: tuple = ([], [])                    # the rules and facts the current turn was given (recalled)
        self._pictures: dict[str, dict] = {}              # reply id -> pictures still to find after it (_picture_followup)
        self._opener: Optional[dict] = None              # the Conversational Cortex's lines on this turn (_narrate)
        self._thoughts = ""                               # the reasoning model's thinking so far, this request
        self._narration_timer = QTimer(self)               # when the Cortex's next line is due
        self._narration_timer.setSingleShot(True)
        self._narration_timer.timeout.connect(self._narrate)
        self._turn_t0 = 0.0                               # when the running turn was sent (time to first word)
        self._holding = None                              # the reasoning model's request, waiting for the first take
        self._hold_timer = self._timer(self._stop_waiting)
        self._again_timer = self._timer(self._let_go)     # an API said "later": the same question once more
        self._waits = False                               # ... and this turn waits for it
        self._begun = self._no_opening = False            # this request's reply is begun for the model; that brought nothing before
        self._last_try = False                            # nothing is refused any more: the third time is the last
        self._told = ""                                   # what the model was told beside the message: a begun reply may not read it out
        self._plain_begin = False                         # the server refused the fields that keep a begun reply from repeating
        self._empties = 0                                 # turns in a row in which a begun reply brought nothing, twice each
        self._no_effort: set[str] = set()                 # API models that refused the word about thinking, until the next start
        self._think_timer = self._timer(self.answer_now)   # reasoning.think_limit_s after the thinking began
        self._stall_timer = self._timer(self._look_into)   # no word yet: is the graphics card overfull?
        self._answering = False                           # the thinking was asked to end
        self._noting: Optional[tuple] = None              # (the messages, what about, in Portuguese?) of a note being written
        self._making_room = False                         # the model is loaded again with a smaller share of the card
        self._began = now()                               # what was said before this start was said in an earlier session
        self._subject = ""                                # what this turn asks about Arnold itself (record.speak)
        self._harder = False                              # regenerate: the next message goes to the reasoning model
        self._read = 0.0                                  # how much of the prompt the local model has read
        self._thought_t0 = 0.0
        self.allowed_s = 0.0                              # how long the running turn's model may think
        self._did: tuple = ("", 0.0)
        self._user_id = ""
        self.composer = VisualComposer(self.client, self)
        self.composer.done.connect(self._on_visual_done)
        self.composer.failed.connect(self._on_visual_failed)
        self.composer.skipped.connect(self._on_visual_skipped)
        self.composer.drawing.connect(self._on_visual_drawing)
        self._turn_plan: Optional[tuple] = None          # (plan, question, current, endpoint) of the running turn
        self._visual_job: Optional[dict] = None
        self._illustrating = ""                           # the reply whose visual is getting its pictures
        self._visual_retry = False                        # the next visual pass retries a skipped draw-first
        self._skip_web_check = False                      # "Answer without searching": no web prompt this turn
        self._turn_ctx: Optional[dict] = None             # what a search needs to ask the model again
        self._search_token: Optional[object] = None
        self.search_next = False                          # the composer's globe: search for the next message
        # The globe while Web search is on: True: this message may use the web, and does when that can help (its default);
        # False: it stays off the web. None: there is no globe (a session without a window), the setting alone decides.
        self.globe: Optional[bool] = None
        self._globe_now: Optional[bool] = None            # the same for the running turn
        self.search_fn = websearch.search                 # replaced in tests (no network)
        self._sources = None                              # the data files that answered a subject (datasources)
        self.on_stage = lambda: None                      # the visual the user can see (the window sets it)
        last = self.s.config.get("general.last_conversation", "") if hasattr(self.s, "config") else ""
        self.conversation = (self.store.load(last) if last else None) or Conversation()
        self.projects = getattr(services, "projects", None)
        if self.projects is not None and self.conversation.project and not self.projects.get(self.conversation.project):
            self.conversation.project = ""            # its project was deleted
        services.tasks.changed.connect(self._on_task_changed)
        self.desk = VisualDesk(self)                      # who writes a visual, and what is made in the background

    def _timer(self, then) -> QTimer:
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(then)
        return timer

    # -- conversations -----------------------------------------------------
    @property
    def busy(self) -> bool:
        return self._request is not None or self._search_token is not None or self.drawing_first or self._holding is not None or self.judge.asking or self._peek is not None

    def doing(self) -> tuple[str, float, str]:
        """(what the running turn is doing, for how many seconds, a detail): "guessing" (the small model forms its first
        take), "searching", "drawing", "room" (the model is loaded again, smaller), "reading" (the message, with the share
        read so far), "thinking", "writing", "noting" (a note from the conversation), "talking" (the small model answers alone); "" at rest."""
        message = self.conversation.find(self._assistant_id) if self.busy else None
        detail = ""
        if message is None:
            what = "room" if self._making_room else ""
        elif self._making_room:
            what = "room"
        elif self._waits:
            what = "waiting"
        elif self._noting is not None:
            what = "noting"
        elif self._search_token is not None:
            what, detail = "searching", str(message.get("searching") or "")
        elif self.drawing_first:
            what, detail = "drawing", self.visual_work()[1]
        elif message.get("content"):
            what = "talking" if message.get("by") == "cortex" else "writing"
        elif self._holding is not None or (self._last_send is None and self._request is not None):
            what = "guessing"
        elif self._reasoned:
            what = "thinking"
        else:
            what = "talking" if message.get("by") == "cortex" else "reading"
            detail = f"{round(100 * self._read)} %" if 0 < self._read < 1 else ""
        if what != self._did[0]:
            self._did = (what, time.monotonic())
        return what, time.monotonic() - self._did[1], detail

    @property
    def can_answer_now(self) -> bool:
        """A local model is thinking and may be asked to stop and answer."""
        return self._request is not None and self._reasoned and not self._answering and self._last_send is not None \
            and self._last_send[0].kind == "local" and self.doing()[0] == "thinking"

    def answer_now(self) -> bool:
        """End the thinking of the running reply: the answer follows, from the thoughts so far."""
        request = self._request
        if not self.can_answer_now:
            return False
        self._answering = True
        self._think_timer.stop()
        message = self.conversation.find(self._assistant_id)
        if message is not None:
            message["thinking_cut"] = True

        def waiting() -> bool:
            return request is self._request and not (message or {}).get("content")

        def heard(done: bool) -> None:
            if not waiting():
                return
            if done and not self._runs_on():         # some models go on thinking all the same (one took 147 s of 45)
                QTimer.singleShot(ANSWER_WITHIN_MS // 2, self, lambda: self._note_runs_on() if waiting() else None)
                QTimer.singleShot(ANSWER_WITHIN_MS, self, lambda: heard(False))
                return
            log.info("the thinking did not end; asking again without it")
            self._keep_thought(message)
            last = self._last_send
            self._leave(request)
            self._start_request(last[0], last[1], last[2], think=False)

        if not request.end_thinking(heard):
            heard(False)
        return True

    def _leave(self, request: ChatRequest) -> None:
        """Give up a running request without ending the turn."""
        self._request = None                         # its finish finds another request, or none, and is ignored
        request.cancel()
        request.release()

    @property
    def drawing_first(self) -> bool:
        """An explicit visual request is being drawn before Arnold answers."""
        return bool(self._visual_job and self._visual_job.get("first"))

    def new_conversation(self, project_id: Optional[str] = None, private: bool = False) -> None:
        self._set_aside()
        self.stop()
        if self.conversation.messages:
            self.store.save(self.conversation)
        project = self.conversation.project if project_id is None else project_id
        self.conversation = Conversation()
        self.conversation.project = project            # a new chat stays in the project you are in
        self.conversation.private = private            # ... but not off the record: that is said for each one
        self.conversation_changed.emit()

    def go_off_record(self) -> tuple[int, int]:
        """Take this chat off the record, for good: what the memory has of it is forgotten, and nothing more is kept. It stays in the
        list until it is deleted. Returns (events, memories) forgotten."""
        if self.conversation.private:
            return 0, 0
        self.conversation.private, self._learned_first = True, ""
        gone = self._forget()
        if self.conversation.messages:
            self.store.save(self.conversation)
        self.conversation_changed.emit()
        return gone

    def _forget(self) -> tuple[int, int]:
        """What the memory has of this conversation, what waits from it for the notes, and the evidence of its replies go."""
        evidence = getattr(self.s, "evidence", None)
        if evidence is not None:
            evidence.forget(self.conversation.id)
        gone = 0, 0
        try:
            if self.memory is not None:
                gone = self.memory.forget_conversation(self.conversation.id)
            if getattr(self.s, "knowledge", None) is not None:
                self.s.knowledge.forget_source(self.conversation.id)
        except Exception:  # noqa: BLE001 - logged; the conversation goes its way
            log.exception("could not forget a conversation")
        return gone

    @property
    def project(self) -> Optional[dict]:
        if self.projects is None or not self.conversation.project:
            return None
        return self.projects.get(self.conversation.project)

    def move_to_project(self, project_id: str) -> None:
        """Put the current conversation in a project ("" = none); saved at once when it has messages."""
        if project_id and (self.projects is None or self.projects.get(project_id) is None):
            raise ValueError("That project no longer exists.")
        self.conversation.project = project_id
        if self.conversation.messages:
            self.store.save(self.conversation)
        self.conversation_changed.emit()

    def delete_project(self, project_id: str) -> None:
        """Delete a project; its conversations stay, without a project."""
        if self.projects is None:
            return
        for item in self.store.list():
            if item.get("project") == project_id:
                self.store.set_project(item["id"], "")
        self.projects.delete(project_id)
        if self.conversation.project == project_id:
            self.conversation.project = ""
            self.conversation_changed.emit()

    def _library(self, reader: str):
        """Arnold's record of its own development, when ``reader`` ("core" | "cortex") may read it, else None."""
        return getattr(self.s, "record", None) if self.s.config.get(f"record.{reader}", True) else None

    def _about_itself(self, text: str) -> str:
        """The message with the one it continues, when it is about Arnold itself, else ""."""
        said = [str(m.get("content") or "") for m in self.conversation.messages[-12:] if m.get("role") == "user"]
        return self_talk.subject(text, said)

    def _system(self, local: bool = False, asked: str = "", context_tokens: int = 8192, greeting: bool = False, **kwargs) -> str:
        return turn_prompt.system(self, local, asked, context_tokens, greeting, **kwargs)

    def _lived(self) -> list:
        """The versions Arnold has run as, newest first (``MemoryStore.versions``), or none without a store."""
        if self.memory is None:
            return []
        try:
            return self.memory.versions(2)
        except Exception:  # noqa: BLE001 - a closed store: the record simply says less
            return []

    def open(self, conv_id: str) -> bool:
        self._set_aside()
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
        self.desk.forget(self.conversation.id)
        self.store.delete(self.conversation.id)
        self._forget()                             # deleting means forgetting
        self.conversation = Conversation()
        self.conversation_changed.emit()

    def _remember(self, message: dict, conversation: Optional[Conversation] = None) -> None:
        """Append a message that reached its final state to the event log (never breaks the chat). Nothing of a chat off the record."""
        conversation = conversation or self.conversation
        if self.memory is None or message is None or conversation.private:
            return
        try:
            event_id = self.memory.record_message(message, conversation.id)
        except Exception:  # noqa: BLE001
            log.exception("could not record a chat event")
            return
        if message.get("role") == "user" and self.s.config.get("memory.auto", True):
            text = str(message.get("content") or "")
            first = bool(self._learned_first) and self._learned_first == text
            if first:
                self._learned_first = ""             # learned before its reply: now only linked to its event
            try:
                changes = learn.learn(self.memory, text, event_id, link_only=first)
            except Exception:  # noqa: BLE001 - learning never breaks the chat
                log.exception("could not learn from a message")
                changes = []
            if changes:
                self.memory_learned.emit(changes)

    def _learn_first(self, text: str) -> str:
        """Learn from the user's message before its reply is written, so the reply already follows a rule it was
        just given and knows it was saved (it said "I can't carry that across sessions" about a rule it had
        saved: learning ran after the reply). ``_remember`` links the message once recorded. Returns the note
        for the model, or ""."""
        self._learned_first, self._mending = "", None
        if self.memory is None or self.conversation.private or not self.s.config.get("memory.auto", True):
            return ""
        try:
            changes = learn.learn(self.memory, text, None)
        except Exception:  # noqa: BLE001 - learning never breaks the chat
            log.exception("could not learn from a message")
            return ""
        self._learned_first = text
        if changes:
            self._look_for_old(changes)              # (before the notice: what is offered under the reply is not suggested a second time)
            self.memory_learned.emit(changes)
        note = learn.saved_note(changes) or learn.nothing_saved(text)
        return f"{note}\n\n{mend.ask(len(self._mending['places']))}" if self._mending else note

    def _look_for_old(self, changes: list[dict]) -> None:
        """Do the owner's own notes still say what they just corrected? Then it is offered to change it there; nothing is changed by itself."""
        vault = getattr(self.s, "knowledge", None)
        if vault is None or not vault.ready or not self.s.config.get("knowledge.suggest", True):
            return
        try:
            for c in changes:
                if c.get("kind") == "semantic" and c.get("action") in ("added", "replaced") and (places := mend.find(vault.index, c["text"], c.get("old", ""))):
                    self._mending = vault.propose_mend(c["text"], places, self.conversation.id)
        except Exception:  # noqa: BLE001 - the vault was closed in between: the memory is right all the same
            log.exception("the notes could not be looked through for a correction")

    def _mend_turn(self, text: str, asked: dict, extra: dict) -> None:
        """The yes to "shall I change it in your notes too?": the vault does it, no model is asked."""
        pt = looks_portuguese_text(text)
        try:
            paths = self.s.knowledge.mend(asked["id"])
            names = ", ".join(f"\u201c{p.rsplit('/', 1)[-1].removesuffix('.md')}\u201d" for p in paths)
            words = (f"Pronto, mudei em {names}. A vers\u00e3o anterior continua guardada." if pt else f"Done, I changed it in {names}. The version before is kept.") if paths else (
                "Essas linhas j\u00e1 n\u00e3o est\u00e3o l\u00e1; n\u00e3o mudei nada." if pt else "Those lines are not there any more, so I changed nothing.")
        except VaultError as exc:
            paths, words = [], str(exc)
        user = self.conversation.add("user", text, status="ok", **extra)
        self.message_added.emit(user)
        self._say_at_once(words, None, user, [r for p in paths for r in knowledge_turn.ref(self.s.knowledge, p)])

    def _save(self) -> None:
        self.store.save(self.conversation)
        if self.s.config.get("general.last_conversation", "") != self.conversation.id:
            self.s.config.set("general.last_conversation", self.conversation.id)

    def not_related(self, message_id: str) -> None:
        """ "Not relevant" under a reply: what Arnold had in mind there is not brought up by itself again."""
        message = self.conversation.find(message_id)
        for ref in (message or {}).get("past") or []:
            if ref.get("unasked"):
                ref["unrelated"] = True
                if self.memory is not None:
                    self.memory.leave_out(str(ref.get("message_id") or ""))
        if message is not None:
            self._save()
            self.message_updated.emit(message_id)

    def prepare_regenerate(self, message_id: str) -> str:
        """The "Regenerate" action on Arnold's latest reply: take that exchange out and return the
        question to ask again ("" when it cannot: busy, not the latest reply, or no question before it).
        The event log keeps the old reply (it is append-only); only the visible conversation changes."""
        if self.busy:
            return ""
        msgs = self.conversation.messages
        idx = next((i for i, m in enumerate(msgs) if m.get("id") == message_id), -1)
        if idx < 0 or msgs[idx].get("role") != "assistant":
            return ""
        if any(m.get("role") in ("user", "assistant") for m in msgs[idx + 1:]):
            return ""
        start = next((i for i in range(idx - 1, -1, -1) if msgs[i].get("role") == "user"), -1)
        if start < 0:
            return ""
        text = msgs[start].get("content", "")
        del msgs[start:]
        self._harder = True                          # asked again: not for the small model, not by a rule
        self._save()
        self.conversation_changed.emit()
        return text

    # -- web search switch -----------------------------------------------------
    def _search_mode(self) -> str:
        """"off", "ask" (the composer's globe) or "auto". The header switch decides whether the web may be
        used at all this session (off at every start); Settings decides how. Without a switch (headless
        sessions) the setting alone decides."""
        mode = self.s.config.get("search.mode", "off")
        on = getattr(self.s, "web_search", None)
        if on is None:
            return mode
        return ("ask" if mode == "ask" else "auto") if on else "off"

    def _turn_search_mode(self) -> str:
        """The same for the running turn: "off" when its globe was switched off."""
        return "off" if self._globe_now is False else self._search_mode()

    def _ask_for_web(self, text: str, extra: dict) -> bool:
        """The question needs live information and Web search is off: say so, with one-click actions,
        instead of letting the model guess (no model request)."""
        from .visual.data import looks_portuguese

        pt = looks_portuguese(text)
        reply = ("Isso precisa de informações atuais da web, e a Pesquisa na web está desligada, então eu só "
                 "estaria adivinhando. Ligue-a e eu procuro." if pt else
                 "That needs live information from the web, and Web search is off, so I would only be guessing. "
                 "Turn it on and I'll look it up.")
        user = self.conversation.add("user", text, status="ok", **extra)
        self.message_added.emit(user)
        actions = [{"id": "enable_web", "label": "Ativar pesquisa na web" if pt else "Enable Web Search"},
                   {"id": "answer_anyway", "label": "Responder sem pesquisar" if pt else "Answer without searching"}]
        assistant = self.conversation.add("assistant", reply, status="ok", backend="Arnold (local)",
                                          kind="web_prompt", actions=actions)
        self.message_added.emit(assistant)
        self._remember(user)
        self._remember(assistant)
        self._save()
        return True

    def act(self, message_id: str, action: str) -> bool:
        """A button on a reply ("Enable Web Search", "Answer without searching"): take that exchange out
        and ask the question again the chosen way."""
        message = self.conversation.find(message_id)
        if message is None or action not in {a.get("id") for a in message.get("actions") or []}:
            return False
        via = next((m.get("via", "") for m in reversed(self.conversation.messages) if m.get("role") == "user"), "")
        text = self.prepare_regenerate(message_id)
        if not text:
            return False
        if action == "enable_web":
            setter = getattr(self.s, "set_web_search", None)
            if setter is not None:
                setter(True)
            self.search_next = True                  # this question is searched whatever the mode
        else:
            self._skip_web_check = True
        return self.send(text, via=via)

    # -- sending -------------------------------------------------------------
    def _spoken(self) -> bool:
        voice = getattr(self.s, "voice", None)
        return bool(voice is not None and voice.output_enabled)

    # -- visuals ---------------------------------------------------------------
    @property
    def visual_mode(self) -> str:
        mode = self.s.config.get("visual.mode", "auto") if hasattr(self.s, "config") else "auto"
        return mode if mode in planner.MODES else "auto"

    def verified_visual(self, context: Optional[dict], text: str = "") -> Optional[dict]:
        """The visual on screen as reported by the UI, checked against what this conversation stored.

        ``context`` = {conversation_id, message_id, visual_id, rev, selected, speed, gravity, values, figures}, and for
        a set of views {panel, views}. A context from another conversation, a message without that visual revision, or a
        selection that is not an item of that spec is discarded (never reinterpreted against a newer visual). Of a set
        it is the one view ``text`` is about (``onstage.choose``); the set itself is then ``board``, the view's place
        in it ``panel``.
        """
        if not isinstance(context, dict) or context.get("conversation_id") != self.conversation.id:
            return None
        message = self.conversation.find(str(context.get("message_id", "")))
        record = records.find(message, str(context.get("visual_id", "")))
        if record is None or record.get("rev") != context.get("rev"):
            return None
        try:
            spec = checked_proposal(record.get("spec"))
        except VisualError:
            return None
        selected = context.get("selected")
        current = {"message_id": message["id"], "visual_id": record["id"], "rev": record["rev"]}
        if spec["kind"] == "board":
            at = onstage.choose(spec, text, context.get("panel"), selected)
            live = context.get("views") if isinstance(context.get("views"), list) else []
            context = live[at] if at < len(live) and isinstance(live[at], dict) else {}
            of_view, own = onstage.own_id(selected)
            current.update(board=spec, panel=at)
            spec, selected = sets.views(spec)[at], own if of_view == at else None
        current.update(spec=spec, selected=selected if isinstance(selected, str) and selected in item_ids(spec) else None)
        self._history_of(current, record)
        if spec["kind"] == "orbit":
            for key, lo, hi in (("speed", 0.65, 1.35), ("gravity", 0.65, 1.5)):
                v = context.get(key)
                ok = isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi
                current[key] = float(v) if ok else None
        if spec["kind"] in ("lab", "dynamics", "space", "system"):  # what the user set on it, and what it reads just now
            for key in ("values", "figures"):
                current[key] = context.get(key) if isinstance(context.get(key), dict) else {}
        return current

    def _history_of(self, current: dict, record: dict) -> None:
        """The sites the visual's figures came from, what its earlier versions showed (for the reply), and
        the figures they held (for the source line of an edit)."""
        older = []
        for _, r in reversed(list(records.walk(self.conversation.messages))):
            if r.get("id") == record["id"] and isinstance(r.get("rev"), int) and r["rev"] < record["rev"]:
                view = onstage.same_place(r["spec"], current["spec"], current.get("panel") or 0)
                if view is not None:
                    older.append(dict(r, spec=view))
        hosts = [h for h in record.get("hosts") or [] if isinstance(h, str)]
        current["hosts"] = hosts
        current["earlier"] = planner.earlier_note(current["spec"], [r["spec"] for r in older]) if older else ""
        current["figures"] = " ".join(grounding.figures(s) for s in [current["spec"]] + [
            r["spec"] for r in older if r.get("hosts")]) if hosts else ""
        current["noted"] = " ".join(grounding.figures(s) for s in [current["spec"]] + [r["spec"] for r in older]) if record.get("noted") else ""

    # -- one set of views per reply -------------------------------------------------------------
    def _beside(self, text: str) -> int:
        """How many views may stand beside a reply's first one."""
        most = min(sets.MOST, max(1, int(self.s.config.get("visual.views", 3) or 3)))
        return 0 if ensemble.one_only(text) else most - 1

    def _gathered(self, specs: list, text: str, more_coming: bool = False) -> tuple[dict, list]:
        """(the set, visuals that need a stage of their own) of what a reply shows, with the views Arnold works out
        from them himself (``ensemble``). ``more_coming``: a model still draws one, so a place is kept for it."""
        beside = self._beside(text)
        return ensemble.gather(specs, "pt" if looks_portuguese_text(text) else "en", min(beside, 1) if more_coming else beside,
                               records.labs_shown(self.conversation.messages))

    @staticmethod
    def _put_back(spec: dict, current: dict, text: str) -> dict:
        """A changed view in its place in the set on screen, with the views that were worked out from it."""
        board = current.get("board")
        if board is None:
            return spec
        try:
            return ensemble.edited(board, current["panel"], spec, "pt" if looks_portuguese_text(text) else "en")
        except VisualError as exc:
            log.info("the changed view stands alone: %s", exc)
            return spec

    def _history(self, endpoint) -> list[dict[str, str]]:
        """The conversation so far as this model may read it."""
        return self.conversation.context_messages(past_turn.stays_here(self.s, endpoint.kind))

    def _seen_by(self, endpoint) -> Optional[dict]:
        """The visual on the stage, unless this model may not know of it."""
        spec = self.on_stage()
        if spec is not None and past_turn.stays_here(self.s, endpoint.kind) and any(r["spec"] == spec for m in self.conversation.messages if m.get("past") for r in records.of(m)):
            return None
        return spec

    def _last_reply(self) -> tuple[str, Optional[dict]]:
        """(the words of Arnold's last reply, the visual it carries)."""
        last = next((m for m in reversed(self.conversation.messages) if m.get("role") == "assistant"), None)
        found = records.of(last)
        return (last or {}).get("content") or "", found[0]["spec"] if found else None

    def _tour_turn(self, text: str, plan, extra: dict) -> bool:
        """"Show me something cool", "another one": answered at once by a guided tour, whose words and scenes are
        ready. The words are spoken like any reply's, and the stage goes along with them."""
        user = self.conversation.add("user", text, status="ok", **extra)
        self.message_added.emit(user)
        record = _visual_record(plan.spec, "template")
        record["beats"] = plan.beats
        self._say_at_once(plan.says, record, user)
        return True

    def _tell_of_itself(self, text: str, extra: dict, ask: desk.Ask) -> bool:
        """What is new, one version, where it stands or what comes next, in the words and pictures of its own record. Asked again ("Regenerate"), the big model tells it."""
        since = None
        try:
            since = self.memory.version_before(self._began) if self.memory is not None else None
        except Exception:  # noqa: BLE001 - a closed store: then the newest are told
            log.exception("the version of the last talk is unknown")
        told = desk.tell(ask, text, since)
        user = self.conversation.add("user", text, status="ok", **extra)
        self.message_added.emit(user)
        self.consulted.emit([told.main, *(p["label"] for p in told.picks.get("items", []))])
        self._say_at_once(told.words, _visual_record(told.spec, "template") if told.spec and self.visual_mode != "off" else None, user, picks=told.picks)
        return True

    def _note_turn(self, text: str, about: str, extra: dict) -> bool:
        """A note is ordered: the model reads the conversation and gives its parts, the vault gets the note (``knowledge.scribe``).
        False when nothing was said yet that could be noted."""
        history, told = scribe.material(self.conversation.messages), scribe.told_with(text)
        if told:                                     # "The paint is Harbour Blue. Please write that down": the message brings its matter
            history = [*history[-4:], {"role": "user", "content": told, "status": "ok"}]
        if not history:
            if about:
                return False                         # "create a note about X" as the first words: an empty one with that name
            user = self.conversation.add("user", text, status="ok", **extra)
            self.message_added.emit(user)
            self._say_at_once("Ainda n\u00e3o h\u00e1 nada para anotar. Diga \u201canota a\u00ed: \u2026\u201d com as palavras." if looks_portuguese_text(text) else
                              "There's nothing to note yet. Say \u201cadd to my notes: \u2026\u201d with the words.", None, user)
            return True
        user = self.conversation.add("user", text, status="ok", **extra)
        self.message_added.emit(user)
        try:
            endpoint = resolve(self.s.config, self.s.credentials, self.s.runtime)
        except EndpointUnavailable:
            endpoint = self._cortex_endpoint()       # better the small model's order than none
        read = history
        if endpoint is not None and past_turn.stays_here(self.s, endpoint.kind):       # (the note itself is written here, with all of it)
            read = [m for m in history if not m.get("past")]
        assistant = self.conversation.add("assistant", "", status="streaming", kind="note", backend="Arnold (local)")
        self.message_added.emit(assistant)
        self._user_id, self._assistant_id = user["id"], assistant["id"]
        self._turn_plan, self._turn_ctx, self._last_send = None, None, None
        self._noting = (history, about, looks_portuguese_text(text))
        if endpoint is None:
            self._write_note("")
            return True
        self._ask_note(endpoint, scribe.messages(read, text, about))
        self.request_started.emit("cortex" if endpoint.model == CORTEX_ALIAS else "core")
        self.busy_changed.emit(True)
        return True

    def _ask_note(self, endpoint, messages: list[dict], bare: bool = False) -> None:
        """``bare``: without the fields some API models refuse; the words alone ask for the form then."""
        local = endpoint.kind == "local"
        woken = getattr(self.s.runtime, "woken", None)
        if local and woken is not None:
            woken()
        extra, room = ({}, 0) if local else remote.fields(endpoint.url, endpoint.model, "low", "", endpoint.context_tokens)
        request = self.client.send(endpoint, messages, stream=False, temperature=0.2 if local else None, max_tokens=None if bare else scribe.TOKENS + room,
                                   response_format=None if bare else json_schema_format("arnold_note", scribe.SCHEMA), extra=no_thinking() if local else None if bare else (extra or None),
                                   what="note")
        self._request, self._reasoned = request, False
        again = None if bare or local else lambda: self._ask_note(endpoint, messages, True)
        request.finished.connect(lambda result, r=request: self._on_note(r, result, again))

    def _on_note(self, request: ChatRequest, result: dict, again=None) -> None:
        if request is not self._request:
            return
        if result.get("cancelled"):
            self._noting = None
            self._on_finished(request, result)
            return
        self._request = None
        request.release()
        if result.get("kind") == "bad_request" and again is not None:
            again()
            return
        if not result.get("ok"):
            log.warning("the note could not be put in order (%s); its words are kept as they were", result.get("error"))
        self._write_note(result.get("text", "") if result.get("ok") else "")

    def _write_note(self, said: str) -> None:
        """The note goes into the vault, and the reply says what became of it."""
        (history, about, pt), self._noting = self._noting, None
        last = next((str(m["content"]) for m in reversed(history) if m["role"] == "assistant"), "")
        draft, vault, refs = scribe.read(said) or scribe.as_it_was(history, about), self.s.knowledge, []
        if not about or not draft.by_model:
            draft.kept = scribe.blocks(last)
        try:
            theirs = next((str(m["content"]) for m in reversed(history) if m["role"] == "user"), "")
            done = scribe.write(vault, draft, self.conversation.id, looks_portuguese_text(theirs), about)
            words, refs = scribe.reply(done, pt), knowledge_turn.ref(vault, done.path) if done.path else []
            if done.path:
                self._note_pictures(done.path)
        except VaultError as exc:
            words = str(exc)
        except Exception:  # noqa: BLE001 - the vault was closed in between: say so, the conversation goes on
            log.exception("a note could not be written")
            words = "N\u00e3o consegui escrever a nota: a pasta das notas n\u00e3o respondeu." if pt else "I could not write the note: the folder of your notes did not answer."
        message, user = self.conversation.find(self._assistant_id), self.conversation.find(self._user_id)
        if message is not None:
            message.update(content=words, status="ok", **({"knowledge": refs} if refs else {}))
            self.message_updated.emit(message["id"])
            self._remember(user)
            self._remember(message)
        self._save()
        self.busy_changed.emit(False)

    def _note_pictures(self, path: str) -> None:
        """The photographs of the reply that was noted go into the note too."""
        from .visual import images

        last = next((m for m in reversed(self.conversation.messages) if m["role"] == "assistant" and m["id"] != self._assistant_id), None)
        shown = [i for r in records.of(last) if r["spec"].get("kind") == "image" for i in r["spec"].get("images", [])][:4] if last else []
        if not shown:
            return
        vault, source = self.s.knowledge, self.conversation.id

        def work() -> None:
            found = [(images.raw_of(i["ref"]), i.get("caption") or "Picture", i.get("caption", ""), i.get("credit", "")) for i in shown]
            vault.add_pictures(path, [x for x in found if x[0]], source)

        run_in_background(work, lambda _r: None, lambda e: log.warning("the pictures of a noted reply were not kept: %s", e))

    def _vault_picture(self, text: str, subject: str, extra: dict) -> bool:
        """"Show me a picture of X" when a note has one. The pictures are read and shown a moment after the reply stands."""
        from .knowledge import pictures

        vault = getattr(self.s, "knowledge", None)
        if vault is None or not vault.ready:
            return False
        found = pictures.find(vault.index, subject)
        if not found:
            return False
        refs = []
        for one in found:
            refs += [r for r in knowledge_turn.ref(vault, one.note) if r not in refs]
        many, pt = len(found) > 1, looks_portuguese_text(text)
        words = (("Das suas notas: " if pt else "From your notes: ") + "; ".join(dict.fromkeys(p.caption.rstrip(".") for p in found)) + ".")
        user = self.conversation.add("user", text, status="ok", **extra)
        self.message_added.emit(user)
        self._say_at_once(words, None, user, refs)
        conv_id, message_id = self.conversation.id, self.conversation.messages[-1]["id"]
        title = subject[:1].upper() + subject[1:]
        run_in_background(lambda: vault.picture_visual(found, title), lambda spec: self._attach_picture(conv_id, message_id, spec) if spec else None,
                          lambda e: log.warning("%s of the notes could not be shown: %s", "pictures" if many else "a picture", e))
        return True

    def _reopen_turn(self, text: str, plan, extra: dict) -> bool:
        """"Where is the diagram?" when the reply has one: it is put on the stage again, afresh."""
        last = next((m for m in reversed(self.conversation.messages) if m.get("role") == "assistant"), None)
        record = records.of(last)[0]
        user = self.conversation.add("user", text, status="ok", **extra)
        self.message_added.emit(user)
        self._say_at_once(plan.reply, _visual_record(record["spec"], record.get("origin", "template"), record["id"], int(record["rev"]) + 1), user)
        return True

    def _say_at_once(self, words: str, record: Optional[dict], user: dict, notes: Optional[list] = None, picks: Optional[dict] = None) -> None:
        """A reply that is complete already. It is added empty and then filled, as a streamed one is: the voice speaks
        what is written while it listens."""
        meta = {"kind": "visual", "visual": record} if record is not None else {}
        if notes:
            meta["knowledge"] = notes
        if picks:
            meta["picks"] = picks                    # {"lead", "items": [{"label", "say"}], "page"}: what a click under the reply says
        assistant = self.conversation.add("assistant", "", status="streaming", backend="Arnold (local)", **meta)
        self.message_added.emit(assistant)
        if record is not None:
            self.visual_ready.emit(self.conversation.id, assistant["id"], True)
        assistant["content"], assistant["status"] = words, "ok"
        self.message_updated.emit(assistant["id"])
        self._remember(user)
        self._remember(assistant)
        self._save()

    def _local_turn(self, text: str, plan, current: Optional[dict], extra: dict) -> bool:
        """A visual edit or a visual without a model: answered here, no inference at all."""
        user = self.conversation.add("user", text, status="ok", **extra)
        self.message_added.emit(user)
        reply = plan.reply or ("Here it is." if plan.spec else "")
        meta = {}
        if plan.spec is not None:
            if plan.edit_of and current is not None:
                meta["visual"] = _visual_record(self._put_back(plan.spec, current, text), "edit", current["visual_id"], current["rev"] + 1)
            else:
                whole, alone = self._gathered([plan.spec, *plan.extras], text)
                meta["visual"] = _visual_record(whole, "your values" if plan.kind in ("chart", "sheet") else "template")
                for spec in alone:
                    records.add(meta, _visual_record(spec, "template"))
        assistant = self.conversation.add("assistant", reply, status="ok", backend="Arnold (local)",
                                          kind="visual_edit" if plan.edit_of else "visual", **meta)
        self.message_added.emit(assistant)
        self._remember(user)
        self._remember(assistant)
        self._save()
        if "visual" in meta:
            self.visual_ready.emit(self.conversation.id, assistant["id"], True)
            if plan.pictures:
                self._illustrate(self.conversation.id, assistant["id"], meta["visual"]["id"], asked=True)
        return True

    def send(self, text: str, via: str = "", visual: Optional[dict] = None) -> bool:
        text = (text or "").strip()
        if not text or self.busy:
            return False
        placer = getattr(self.s, "placer", None)
        if placer is not None and placer.moving and self.s.config.get("reasoning.mode") == "local":
            self._assistant_id = self._user_id = ""     # (nothing of this turn exists yet, and the last one is over)
            self._holding, self._making_room = (lambda: self.send(text, via, visual)), True
            self.busy_changed.emit(True)
            return True
        self.turn_started.emit(via)
        try:
            return self._send(text, via, visual)
        finally:
            if not self.busy:                        # answered at once: no request, no search, no first drawing
                self.turn_ended.emit()

    def model_is_back(self) -> None:
        """The model was loaded again by itself (core/placer.py): a message sent meanwhile goes on its way."""
        if self._holding is None or not self._making_room or self._assistant_id:
            return
        self._making_room = False
        self._let_go()
        if not self.busy:                            # answered without a model, or not at all
            self.busy_changed.emit(False)

    def _send(self, text: str, via: str, visual: Optional[dict]) -> bool:
        self._recall, self._knew, self._past = ([], []), [], None      # filled by _system when memories reach the prompt
        self._subject = self._about_itself(text)     # is it about Arnold? (before the message joins the conversation)
        self._globe_now = self.globe
        self._set_aside(ideas.never_mind(text))      # a visual still being drawn for the last reply makes way
        self.composer.cancel()
        self._end_visual_job()
        self.desk.begin_turn()
        self._drop_opener()
        last = self.conversation.messages[-1] if self.conversation.messages else {}
        asked = last.get("mend") if last.get("offer") == orders.MEND and mend.says_yes(text) else None
        self._withdraw_offers()
        self._turn_t0 = time.monotonic()
        if asked:
            self.decided.emit("yes to its question about the notes", text, None)
            self._mend_turn(text, asked, {"via": via} if via else {})
            return True
        extra = {"via": via} if via else {}
        current = self.verified_visual(visual, text)
        said, showed = self._last_reply()
        about = knowledge_turn.wish(self.s, text)
        if about is not None and self._note_turn(text, about, extra):
            self.decided.emit("note", text, None)
            return True                              # "note this": a note made from this conversation
        ordered = knowledge_turn.command(self.s, text, looks_portuguese_text(text), self.conversation.id)
        if ordered:                                  # "add to my notes: ...": the vault does it, no model is asked
            user = self.conversation.add("user", text, status="ok", **extra)
            self.message_added.emit(user)
            self.decided.emit("notes command", text, None)
            self._say_at_once(ordered[0], None, user, ordered[1])
            return True
        told = self.about_performance(text, looks_portuguese_text(text)) if self.about_performance is not None else None
        if told:                                     # "how fast are you?": its own measurements answer, no model is asked
            user = self.conversation.add("user", text, status="ok", **extra)
            self.message_added.emit(user)
            self.decided.emit("own speed", text, None)
            shown = told[1] if self.visual_mode != "off" else None
            self._say_at_once(told[0], _visual_record(checked_proposal(shown), "template") if shown else None, user)
            return True
        ask = desk.asked(text, last.get("picks"), bool(self._subject) or (last.get("picks") or {}).get("page") == "updates") if not self._harder else None
        if ask is not None and self._library("core") is not None:
            self.decided.emit({desk.NEW: "what is new", desk.STAND: "where it stands", desk.NEXT: "what comes next"}[ask.what], text, None)
            return self._tell_of_itself(text, extra, ask)      # "show me the update", "what's next for you?": its record answers, no model is asked
        try:
            endpoint, unavailable = resolve(self.s.config, self.s.credentials, self.s.runtime), None
        except EndpointUnavailable as exc:
            endpoint, unavailable = None, exc
        order = orders.by_rules(text)
        if order is None and orders.doubtful(text) and not cortex_route.is_small_talk(text) and self.judge.may(self.s, endpoint):
            self._ask_what_is_ordered(text, extra, endpoint, current, said, showed)
            return True
        return self._go_on(text, extra, endpoint, unavailable, current, said, showed, order)

    def _ask_what_is_ordered(self, text: str, extra: dict, endpoint, current: Optional[dict], said: str, showed: Optional[dict]) -> None:
        """A note, a drawing or neither? No rule is sure, so the big model says one word first; without one the rules decide."""
        self._assistant_id = self._user_id = ""      # (nothing of this turn exists yet)
        self._judged = text

        def heard(order: Optional[orders.Order]) -> None:
            self._judged = ""
            self.decided.emit(f"asked the model: {order.what}, {order.trust:.2f}" if order is not None else "asked the model: no answer", text, None)
            try:
                self._go_on(text, extra, endpoint, None, current, said, showed, order)
            finally:
                if not self.busy:                    # answered at once after all
                    self.turn_ended.emit()
                    self.busy_changed.emit(False)

        self.judge.ask(endpoint, text, heard)
        self.busy_changed.emit(True)

    def _may_be_seen(self, wish) -> bool:
        """"Show me X": may Wikipedia be asked whether X can be seen? Not for a name of the owner's notes, and only while the web is on."""
        vault = getattr(self.s, "knowledge", None)
        return wish is not None and self._may_fetch_pictures() and not (vault is not None and vault.ready and vault.index.resolve(wish.subject))

    def _see_whether(self, text: str, wish, again: Callable) -> bool:
        """Nobody said "picture", so the look comes before the turn: somebody or something that can be seen is shown, for anything else
        the turn goes on as if nothing had been looked for."""
        self._assistant_id = self._user_id = ""      # (nothing of this turn exists yet)
        token = self._peek = object()
        self._judged = text

        def looked(found, _spec) -> None:
            if token is not self._peek:
                return                               # stopped
            self._peek, self._judged = None, ""
            taken = photos.takes(wish, found)
            self.decided.emit(f"looked whether it can be seen: {found.state}, {'taken' if taken else 'left'}", text, None)
            try:
                again(dataclasses.replace(wish, thing=False) if taken else None)
            finally:
                if not self.busy:                    # answered at once after all
                    self.turn_ended.emit()
                    self.busy_changed.emit(False)

        self._find_picture(wish.subject, (), looked, looks_portuguese_text(text), PEEK_LIMIT_S, known=True)
        self.busy_changed.emit(True)
        return True

    def _note_ordered(self, text: str, extra: dict) -> bool:
        """A note was ordered in words no pattern knows. The message's own matter goes in as it stands, else the conversation's."""
        if knowledge_turn.wish(self.s, "note this") is None:
            return False                             # no notes are open
        pt, own = looks_portuguese_text(text), orders.matter(text)
        if not own:
            return self._note_turn(text, "", extra)
        done = knowledge_turn.add(self.s, own, pt, self.conversation.id)
        user = self.conversation.add("user", text, status="ok", **extra)
        self.message_added.emit(user)
        self._say_at_once(done[0], None, user, done[1])
        return True

    def take_offer(self, message_id: str) -> None:
        """ "Note this" or "Draw it" under the last reply: Arnold was not sure that it was wanted, and now it is."""
        message = self.conversation.find(message_id)
        last = next((m for m in reversed(self.conversation.messages) if m.get("role") in ("user", "assistant")), None)
        if self.busy or message is None or message is not last or not message.get("offer"):
            return
        asked = next((str(m.get("content") or "") for m in reversed(self.conversation.messages) if m.get("role") == "user"), "")
        self.send(orders.said(message["offer"], looks_portuguese_text(asked)))

    def _withdraw_offers(self) -> None:
        for m in self.conversation.messages:
            m.pop("mend", None)
            if m.pop("offer", None):
                self.message_updated.emit(m["id"])

    def _go_on(self, text: str, extra: dict, endpoint, unavailable, current: Optional[dict], said: str, showed: Optional[dict],
               order: Optional[orders.Order], seen: Optional[tuple] = None) -> bool:
        """``seen``: what a look whether "show me X" can be seen came to, as (the wish or None,)."""
        if order is not None and order.what == orders.NOTE and self._note_ordered(text, extra):
            return True
        away = endpoint is not None and past_turn.stays_here(self.s, endpoint.kind)
        if away:                                     # an online model gets no reply made of earlier chats
            if next((m.get("past") for m in reversed(self.conversation.messages) if m.get("role") == "assistant"), None):
                said, showed = "", None
            if current is not None and (self.conversation.find(current["message_id"]) or {}).get("past"):
                current = None
        previous = next((m.get("content", "") for m in reversed(self.conversation.messages)
                         if m.get("role") == "user"), "")
        from .visual import images

        drawing = images.wants_generation(text) if self.visual_mode != "off" else None
        if drawing:
            self.decided.emit("generated image", text, None)
            return self._generate_image(text, drawing, extra)     # local, no model request
        wish = seen[0] if seen and seen[0] else photos.read(text, self.conversation.messages) if self.visual_mode != "off" else None
        if wish is not None and wish.kind in ("look", "whom", "why") and self._picture_at_hand(text, wish, extra):
            self.decided.emit("picture at hand", text, None)
            return True                                   # answered from the conversation or the notes: no web, no model
        picture = wish.subject if wish is not None and wish.kind == "look" else ""
        person = self.visual_mode != "off" and (images.wants_person(text) or wish is not None and wish.kind == "person")
        later = ideas.wants_later(text)              # "... in the background": the same request, made after the answer
        plan = planner.plan(ideas.without_later(text) if later else text, self.visual_mode, current, endpoint.kind if endpoint else "none",
                            previous, self._recent_visual(away=away), records.labs_shown(self.conversation.messages), said, showed, order)
        if seen is None and wish is None and not (person or later or self._subject) and self.visual_mode != "off" and plan.action in ("pass", "maybe") \
                and not (plan.explicit and plan.kind or plan.edit_of or plan.revise or plan.illustrative or plan.pictures or fit.named_type(text)):
            perhaps = photos.thing(text, self.conversation.messages)
            if self._may_be_seen(perhaps):           # "can you show me X?": a photograph, if X has one
                return self._see_whether(text, perhaps, lambda found: self._go_on(text, extra, endpoint, unavailable, current, said, showed, order, (found,)))
        if later and endpoint is not None and plan.action in ("pass", "maybe") and not (plan.edit_of or plan.revise or plan.illustrative):
            plan = planner.for_later(plan, plan.question or ideas.without_later(text))
        if self.visual_mode != "off" and self.memory is not None and learn.wants_memory_visual(text):
            # "show me what you remember": the memory store drawn on the stage (local, no model, nothing sent)
            spec = checked_proposal(learn.memory_visual(self.memory, looks_portuguese_text(text)))
            plan = planner.Plan("show", spec["kind"], spec, explicit=True, note=planner.shown_note(spec))
        if picture and wish.guess and not self._may_fetch_pictures():
            picture = ""                              # it may be no name at all: nobody is asked to switch the web on for it
        if picture and person:
            picture = ""                              # "show me who was ...": the answer names whom
        if picture or person and endpoint is not None:
            if getattr(self.s, "web_search", None) is False and not self._skip_web_check:
                return self._ask_for_web(text, extra)  # a photo comes from the web
            if not self._may_fetch_pictures():
                if picture and plan.action == "pass" and not plan.panels:
                    plan = planner.Plan(note=photos.NO_WEB_NOTE)       # a drawing is no photograph of anybody
                picture = person = None
            elif picture and (endpoint is None or not (wish.rest or wish.guess or wish.looks or photos.described(picture))):
                self.decided.emit("picture alone", text, None)
                return self._look_turn(text, wish, extra)       # a picture and no more: looked for, then said what it is
            else:
                plan = planner.Plan()                 # pictures of it, not a drawing
                plan.note = "" if picture else photos.PERSON_NOTE       # what a look found is told once it is known
        else:
            picture = person = None
        if plan.pictures and not self._may_fetch_pictures():
            if getattr(self.s, "web_search", None) is False and not self._skip_web_check:
                return self._ask_for_web(text, extra)  # pictures come from the web
            plan.pictures = False
        self.decided.emit("picture" if picture or person else "plan", text, plan)
        if plan.action in ("edit", "reject"):
            return self._local_turn(text, plan, current, extra)
        if plan.action == "reopen":
            return self._reopen_turn(text, plan, extra)
        if wish is None and plan.action == "none" and not plan.note and self.visual_mode != "off":
            plan.note = photos.about_looking(text, self.conversation.messages)       # "you still struggle with pictures": what its last look really did
        if self._subject and not (picture or person or later) and self._library("core") is not None:
            plan = self_turn.plan(plan, text, self._subject, self._library("core"), self.visual_mode, self._beside(text) + 1,
                                  looks_portuguese_text(text), endpoint is not None, records.titles_shown(self.conversation.messages))
            self.decided.emit("about itself", text, plan)
        if endpoint is None and not plan.says:           # a simulation explains itself when no model can
            plan = planner.without_model(plan, text, records.labs_shown(self.conversation.messages)) or plan
        if plan.says:
            return self._tour_turn(text, plan, extra)
        harder, self._harder = self._harder, False
        easy = not (harder or picture or person or self.search_next or plan.note or self._subject) and plan.action in ("none", "maybe") \
            and bool(self.s.config.get("cortex.answers", True))
        exact = quick_answer(text, looks_portuguese_text(text)) if easy else None
        if exact:                                    # a sum, a conversion, the time: no model at all
            user = self.conversation.add("user", text, status="ok", **extra)
            self.message_added.emit(user)
            self.decided.emit("quick answer", text, None)
            self._say_at_once(exact, None, user)
            return True
        if endpoint is None:
            if plan.action == "show":                # a visual built from the user's values needs no model
                plan.reply = ("Here it is. Reasoning is off, so that's all I can add." if plan.kind == "chart"
                              else "Here it is. Reasoning is off, so you'll have to explore it yourself.")
                return self._local_turn(text, plan, None, extra)
            msg = self.conversation.add("user", text, status="unsent", **extra)
            self.message_added.emit(msg)
            self._remember(msg)
            note = self.conversation.add("notice", unavailable.message, status="error")
            self.message_added.emit(note)
            self._save()
            return False
        kind = "local" if endpoint.kind == "local" else "api"
        if not (picture or person):                  # "what did we decide about ...?": looked up here, never on the web
            self._past = past_turn.look(self, text, kind, turn_prompt.tight(self, kind == "local", endpoint.context_tokens),
                                        plan.action in ("none", "maybe"))
        ours = self._past is not None and self._past.ours and not self.search_next
        if self._past is not None and plan.action == "pass" and plan.explicit and not plan.edit_of:
            plan = dataclasses.replace(plan, explicit=False)       # drawn after the answer, which knows what was said
        if getattr(self.s, "web_search", None) is False and not self._skip_web_check and not self._subject and not ours and (
                plan.web_query or websearch.needs_web(text)):
            return self._ask_for_web(text, extra)      # live facts with Web search off: ask, never guess
        self._skip_web_check = False
        # whose is it? Decided once, before the web, the drawing and the answer: what is the owner's own is in their notes
        drawn = plan.question or text
        own, found = "", []
        if plan.explicit and not plan.edit_of and self.visual_mode != "off":
            own, found = knowledge_turn.for_drawing(self.s, kind, drawn, self.conversation.messages if drawn == text else [])
        yours = any(p.of == "owner" for p in found)
        plan = planner.from_notes(plan, drawn, own) if yours else plan
        mode = "off" if ours else self._turn_search_mode()
        query = text if mode != "off" and (self.search_next or (mode == "auto" and not self._subject and websearch.wants_search(text))) \
            else None
        if mode != "off" and plan.web_query:
            query = plan.web_query                   # "improve the chart with web data": its subject
        elif self._subject:
            pass                                     # about Arnold itself: its record knows, the web does not
        elif mode == "auto" and query is None and self._data_visual(plan) and not yours:
            query = plan.question or text            # web search on: charts are drawn from real figures
        elif mode == "auto" and query is None and self._globe_now and plan.action in ("none", "maybe", "pass") \
                and not (easy and triage.simple(text)) and websearch.worth_searching(text):
            query = text                             # the globe is on: a real question is looked up
        if query and not plan.web_query:
            # "try again", "search harder to put the productivity rates in the graph": the last search, not
            # those words (a user's session searched "try again" and found songs)
            followed = websearch.followup_query(query, self._previous_query())
            if followed != query and self._data_visual(plan) and not plan.question:
                plan.question = f"{followed}. {text}"[:400]   # the chart keeps its subject too
            elif followed == query and (plan.action in ("pass", "show") or plan.edit_of):
                # a visual request searches its subject, an edit the subject of the visual on screen (the words
                # asking for the chart found charting tutorials)
                title = str(current["spec"].get("title", "")) if plan.edit_of and current is not None else ""
                followed = websearch.topic_of(query, title)
            query = followed
        self.search_next = False
        doing = ({"web"} if query else set()) | ({"visuals", "pictures", "images"} if plan.action not in ("none", "maybe") or picture or person else set())
        memo, passed = turn_prompt.beside(self, text, doing)
        include_private = endpoint.kind == "local" or bool(self.s.config.get("privacy.share_profile_with_api"))
        system = self._system(local=endpoint.kind == "local", asked=text, include_private=include_private,
                              spoken=self._spoken(), diagrams=self.visual_mode != "off", context_tokens=endpoint.context_tokens)
        max_tokens = int(self.s.config.get("reasoning.max_tokens", 1024))
        reserve = min(max_tokens, max(256, endpoint.context_tokens // 4))
        whole, alone = None, []
        ready = ([plan.spec] if plan.action == "show" else []) + list(plan.extras)
        if ready:                                    # what is there already goes on one stage, with companions
            whole, alone = self._gathered(ready, plan.question or text, more_coming=plan.action in ("pass", "maybe"))
            plan.note = planner.with_views(plan.note, whole, len(sets.views(ready[0])))
        # The note reaches the model only. A visual drawn first gets its note (what is on screen) once drawn.
        told = "" if self._visual_first(plan, current) else plan.note
        if not told and plan.action == "none" and self.visual_mode != "off" and not picture:
            told = self.desk.note(text) or onstage.stage_note(self._seen_by(endpoint), text)
        prompt = f"{text}\n\n{told}" if told else text
        prompt = "\n\n".join(x for x in (prompt, memo, passed) if x)
        try:
            messages, dropped = fit_messages(system, self._history(endpoint), prompt,
                                             endpoint.context_tokens, reserve)
        except ContextTooSmall as exc:
            note = self.conversation.add("notice", str(exc), status="error")
            self.message_added.emit(note)
            return False
        # The bicameral mind: small talk goes to the Conversational Cortex alone; on a slow turn it says one
        # guarded line at once while the reasoning model works (cortex/route.py).
        # (a first take beside a photograph guessed about the photograph: "I don't have any", "it is right there")
        cortex_ep, route, slow = None if picture or person or self._past is not None or (meant.only_tells(text) or meant.just_says(text)) and not cortex_route.is_small_talk(text) else self._cortex_endpoint(), None, ""
        direct = self._answers_at_once(endpoint, text)
        if cortex_ep is not None:
            waits = self._local_thinks() and not direct if endpoint.kind == "local" else self._remote_waits(endpoint)
            slow = "search" if query else "visual" if self._visual_first(plan, current) else "thinking" if waits else ""
            # "ok" after the model's "Want me to draw it?" is a yes the model must hear; thanks after the Cortex's
            # own "What brings you by?" is still small talk
            last_reply = next((m.get("content", "") if m.get("by") != "cortex" else ""
                               for m in reversed(self.conversation.messages) if m.get("role") == "assistant"), "")
            cfg = self.s.config
            route = cortex_route.route(text, last_reply=last_reply, slow=slow,
                                       planned=plan.action != "none" or bool(plan.note or picture or person or memo or self._knew),
                                       # on the card the big one is as quick (first word after 0.4-0.9 s against 0.7) and knows how many legs a spider has
                                       simple=easy and not (query or memo or self._knew) and not self.judge.may(self.s, endpoint) and triage.simple(text),
                                       small_talk=bool(cfg.get("cortex.small_talk", True)),
                                       openers=bool(cfg.get("cortex.openers", True)), name=self.s.brain.name)
        quick = route is not None and route.by == "cortex" and not route.solo
        user = self.conversation.add("user", text, status="pending", **extra)
        self.message_added.emit(user)
        self.recalled.emit(*self._recall)
        if self._knew:
            self.knew.emit([p.ref for p in self._knew])
        if self._past is not None and self._past.refs:
            self.looked_back.emit(list(self._past.refs))
        if self._subject and self._library("core") is not None:
            self.consulted.emit([e.title for e in self_talk.find(self._subject, self._library("core")).entries])
        meta = {}
        if route is not None:
            meta["route"] = {"by": route.by, "why": route.why, "opener_s": None, "first_word_s": None, "record": bool(self._subject) and self._library("core") is not None}
        if quick:
            meta["by"] = "cortex"
        elif self._knew:
            meta["knowledge"] = [p.ref for p in self._knew]        # where it stands, never the words: shown under the reply
        if self._past is not None:
            meta.update(look_back_ms=round(self._past.ms, 1), look_back_letters=len(self._past.words), **({"past": list(self._past.refs)} if self._past.refs else {}))
        if order is not None and (order.offer == orders.NOTE and knowledge_turn.wish(self.s, "note this") is not None
                                  or order.offer == orders.DRAW and self.visual_mode != "off" and plan.action in ("none", "maybe")):
            meta["offer"] = order.offer                            # a button under the reply; nothing is done without it
        if self._mending:
            meta.update(offer=orders.MEND, mend=self._mending)
            self._mending = None
        if whole is not None:
            meta["visual"] = _visual_record(whole, "your values" if plan.action == "show" and plan.kind in ("chart", "sheet") else "template")
        for spec in alone:
            records.add(meta, _visual_record(spec, "template"))
        if plan.focus and current is not None:
            meta["visual_focus"] = {"message_id": current["message_id"], "visual_id": current["visual_id"],
                                    "rev": current["rev"], "item": onstage.page_id(plan.focus, current.get("panel"))}
        assistant = self.conversation.add("assistant", "", status="streaming",
                                          backend=cortex_ep.label if quick else endpoint.label,
                                          endpoint_kind=endpoint.kind, dropped_context=dropped, **meta)
        self.message_added.emit(assistant)
        if person:
            self._pictures[assistant["id"]] = {"person": True}   # whom: the name the reply gives
        self._user_id, self._assistant_id = user["id"], assistant["id"]
        # "now in 3D", "make it a line chart": the visual pass reads the request with the subject it borrowed
        self._turn_plan = (plan, plan.question or text, current, endpoint)
        self.ahead.stop()
        self._turn_ctx = {"endpoint": endpoint, "system": system, "prompt": prompt, "max_tokens": max_tokens,
                          "reserve": reserve, "searched": False, "query": query, "question": plan.question or text, "direct": direct}
        if route is not None and route.opener:
            self._start_opener(cortex_ep, text, slow, query or "", plan, assistant)     # its first take

        def answer() -> None:
            self._ask_big(prompt, max_tokens, messages)

        if route is not None and route.solo:
            self._turn_ctx["answer"] = answer        # if the small model did not know after all
            self._ask_solo(cortex_ep, text)
        elif quick:
            # small talk: the Cortex answers alone; if it fails, the reasoning model answers instead
            self._turn_plan = None
            self._turn_ctx.update(searched=True, fallback=(endpoint, messages, max_tokens))
            self._start_request(cortex_ep, cortex_prompts.small_talk_messages(
                self._cortex_system(), self.conversation.context_messages(), text,
                portuguese=cortex_route.portuguese(text) or looks_portuguese_text(text), own=self.s.brain.name),
                120, think=False)
        elif picture:
            self._turn_plan = None                   # looked for before the answer, which is then told what is there
            self._look_up(wish, text)
        elif self._visual_first(plan, current) and query:
            # search first, so the visual and the answer are both built from what the web says
            self._turn_plan = None
            self._turn_ctx["then_draw"] = (plan, plan.question or text, current, assistant)
            self._run_search(query)
        elif self._visual_first(plan, current):
            # An explicit request ("show me…", "draw…", "plot…") is drawn BEFORE the answer: the answer is
            # then told what is really on screen (or that nothing could be drawn), so it can neither claim
            # a picture that does not exist nor end before the picture appears.
            self._turn_plan = None
            if any(p not in self._knew for p in found):      # (they are named under the reply too)
                self._knew = self._knew + [p for p in found if p not in self._knew]
                assistant["knowledge"] = [p.ref for p in self._knew]
                self.knew.emit(assistant["knowledge"])
            self._draw_first(plan, drawn, current, endpoint, assistant, notes=own, yours=yours)
        elif query:
            self._run_search(query)
            self._read_ahead(endpoint, messages, max_tokens)      # what the search finds comes after these words
        else:
            self._when_taken(answer)
            if self._holding is not None:
                self._read_ahead(endpoint, messages, max_tokens)
        if "visual" in meta:                         # complete and validated: it may appear while Arnold talks
            # A new subject replaces what is on screen; a turn about the visual on screen never covers it.
            self.visual_ready.emit(self.conversation.id, assistant["id"], plan.explicit or current is None)
            if plan.pictures and plan.action == "show":
                self._illustrate(self.conversation.id, assistant["id"], meta["visual"]["id"], asked=True)
        return True

    # -- pictures (visual.images) --------------------------------------------------------------
    def _may_fetch_pictures(self) -> bool:
        """Pictures from the web need both opt-ins: Web search on and "Web images" in Settings."""
        return bool(self.s.config.get("visual.web_images", True)) and self._turn_search_mode() != "off"

    def _illustrate(self, conv_id: str, message_id: str, visual_id: str, asked: bool = False) -> None:
        """Photographs from Wikimedia for the items of a diagram or timeline, looked up in the background; the
        visual then gets them in place, as a new version of itself. ``asked``: the user is told when none is found."""
        from .visual import images

        message = self.conversation.find(message_id) if conv_id == self.conversation.id else None
        record = records.find(message, visual_id)
        if record is None or not self._may_fetch_pictures():
            return
        whole, rev = record["spec"], record["rev"]
        at = next((i for i, v in enumerate(sets.views(whole)) if images.bare(v)), 0)      # the view that can carry them
        spec = sets.views(whole)[at]
        lang = str(self.s.config.get("search.language", "en") or "en")

        def working(on: bool) -> None:
            self._illustrating = message_id if on else ""
            if self._visual_job is None:             # a visual being drawn keeps its own indicator
                self.visual_busy.emit(on)

        working(True)

        def done(result) -> None:
            working(False)
            fresh, _added, _error = result
            if fresh is None:
                if asked and conv_id == self.conversation.id:
                    self._notice("I found no pictures on Wikimedia Commons that clearly show these items, so the visual "
                                 "stays without them.")
                return
            try:
                fresh = sets.put(whole, at, fresh)
            except VisualError as exc:
                log.warning("pictures did not fit their visual: %s", exc)
                return
            self._replace_visual(conv_id, message_id, visual_id, rev, fresh, "with web pictures")

        def failed(err) -> None:
            working(False)
            log.warning("pictures for a visual failed: %s", err)

        run_in_background(lambda: images.illustrate(spec, lang), done, failed)

    def _replace_visual(self, conv_id: str, message_id: str, visual_id: str, rev: int, spec: dict, origin: str) -> bool:
        """A better version of a visual that is already on a message (pictures added), wherever the conversation is
        now. Dropped when the visual was edited in between."""
        current = conv_id == self.conversation.id
        conv = self.conversation if current else self.store.load(conv_id)
        message = conv.find(message_id) if conv is not None else None
        record = records.find(message, visual_id)
        if record is None or record.get("rev") != rev:
            return False
        try:
            spec = checked_proposal(spec)
        except VisualError as exc:
            log.warning("a completed visual did not validate: %s", exc)
            return False
        records.add(message, dict(record, spec=spec, rev=rev + 1, origin=origin))
        self.store.save(conv)
        if current:
            self.message_updated.emit(message_id)
            self.visual_more.emit(conv_id, message_id, visual_id)
        return True

    def _attach_picture(self, conv_id: str, message_id: str, spec: dict, content: Optional[str] = None) -> bool:
        """Put an image visual on a reply (validated), in whichever conversation it belongs to. False: it is not there."""
        try:
            spec = checked_proposal(spec)
        except VisualError:
            log.warning("an image visual did not validate")
            return False
        current = conv_id == self.conversation.id
        conv = self.conversation if current else self.store.load(conv_id)
        message = conv.find(message_id) if conv is not None else None
        if message is None:
            return False
        source = str(spec.get("source", ""))
        records.add(message, _visual_record(spec, "your notes" if source == "Your notes" else "generated" if source == "Generated locally" else "web pictures"))
        if content is not None:
            message["content"] = content
        if current:
            self.message_updated.emit(message_id)
            self._save()
            self.visual_ready.emit(conv_id, message_id, True)
        else:
            self.store.save(conv)
        return True

    def _show_found(self, conv_id: str, message_id: str, found, spec: Optional[dict]) -> None:
        """What a look brought goes on the reply, before a word is said about it. ``found`` stays "shown" only when it is there."""
        if spec is not None and not self._attach_picture(conv_id, message_id, spec):
            found.state, found.error = "error", "the picture could not be put on the stage."

    def _picture_at_hand(self, text: str, wish, extra: dict) -> bool:
        """What a message about photographs gets without the web and without a model: what happened with the last one, the last
        one put on the stage again, whom it means, or a picture of the owner's notes."""
        from .visual import images

        pt, last = looks_portuguese_text(text), photos.last_look(self.conversation.messages)
        words, record = "", None
        if wish.kind == "why" and last is not None:
            words = photos.why_words(last, pt)
        elif wish.kind == "whom":
            words = photos.whom_words(pt)
        elif wish.again and not wish.wrong and last is not None and last.get("state") == "shown":
            shown = next((m for m in reversed(self.conversation.messages) if photos.record_of(m) is last or photos.record_of(m) == last), None)
            old = next((r for r in records.of(shown) if r["spec"].get("kind") == "image"), None) if shown is not None else None
            if old is not None and images.whole(old["spec"]):        # (gone from the disk, or damaged: it is looked for anew)
                words = photos.again_words(last, pt)
                record = _visual_record(old["spec"], old.get("origin", "web pictures"), old["id"], int(old["rev"]) + 1)
        elif (not wish.again or last is None) and not wish.another and not _FROM_WEB.search(text) and self._vault_picture(text, wish.subject, extra):
            return True                                   # the owner's own picture
        elif wish.notes:
            words = photos.no_note_words(wish.subject, pt)
        elif photos.private(wish.subject):
            words = photos.private_words(wish.subject, pt)
        if not words:
            return False
        user = self.conversation.add("user", text, status="ok", **extra)
        self.message_added.emit(user)
        self._say_at_once(words, record, user)
        return True

    def _look_turn(self, text: str, wish, extra: dict) -> bool:
        """"Show me a picture of X": it is looked for, and the reply says what was found. No model takes part."""
        self._skip_web_check = self.search_next = self._harder = False
        user = self.conversation.add("user", text, status="pending", **extra)
        self.message_added.emit(user)
        assistant = self.conversation.add("assistant", "", status="streaming", backend="Arnold (local)")
        self.message_added.emit(assistant)
        self._user_id, self._assistant_id = user["id"], assistant["id"]
        self._turn_plan = self._turn_ctx = None
        self._look_up(wish, text)
        return True

    def _find_picture(self, subject: str, avoid: tuple, then: Callable, portuguese: bool = False, limit_s: Optional[float] = None, known: bool = False,
                      another: bool = False) -> None:
        """Look for the picture of ``subject`` in the background; ``then(found, spec)`` with the visual, or None. ``then`` is called once,
        and at the latest after ``limit_s`` (``LOOK_LIMIT_S``): what comes later is dropped. ``known``: places beside Wikipedia are asked only
        for what has an article there."""
        from .visual import finder, images, sources

        own = str(self.s.config.get("search.language", "en") or "en")
        langs, began, ended = ("pt", own) if portuguese else (own,), time.monotonic(), []
        reach = sources.reach_of(self.s.config.get("visual.picture_sources"))

        def work() -> tuple:
            found = finder.another(subject, avoid, reach) if another else finder.look(subject, langs, avoid, reach, known)
            info = images.put(found.raw) if found.state == "shown" else None
            if found.state == "shown" and info is None:
                found.state, found.error = "error", "the file that came is not a picture I can read."
            found.raw = b""
            if info is None:
                return found, None
            if found.named:
                return found, images.image_spec(found.title or subject[:1].upper() + subject[1:], f"Found on {found.source} by its title.", [dict(info, caption=found.named, credit=found.credit)], found.source)
            caption = f"{found.title}: {found.about}" if found.about else found.title
            return found, images.image_spec(found.title, f"The lead picture of the Wikipedia article \u201c{found.title}\u201d.", [dict(
                info, caption=caption, credit=f"Wikimedia Commons, from the Wikipedia article \u201c{found.title}\u201d")], "Wikimedia Commons (via Wikipedia)")

        def end(found, spec: Optional[dict]) -> None:
            if not ended:
                ended.append(True)
                then(found, spec)

        def done(result: tuple) -> None:
            found, spec = result
            log.info("a picture was looked for: %s%s, %.1f s%s", found.state, f" by {found.step}" if found.step else "", time.monotonic() - began,
                     f" ({found.error})" if found.error else "")
            end(found, spec)

        def failed(err) -> None:
            log.warning("looking for a picture failed: %s", err)
            end(finder.Found("error", subject, error="the search broke off."), None)

        run_in_background(work, done, failed)
        QTimer.singleShot(int((limit_s or LOOK_LIMIT_S) * 1000), self, lambda: end(finder.Found("error", subject, error="it took too long."), None))

    def _look_up(self, wish, text: str) -> None:
        """The look comes first and the reply after it, so that no reply speaks of a picture that is not there."""
        message, token = self.conversation.find(self._assistant_id), object()
        last = photos.last_look(self.conversation.messages) if wish.wrong else None
        self._search_token = token
        message["searching"] = wish.subject
        self.message_updated.emit(message["id"])
        self.searching.emit(wish.subject)
        self.busy_changed.emit(True)
        avoid = photos.titles_shown(self.conversation.messages) if wish.another else tuple((last or {}).get("titles") or ())
        self._find_picture(wish.subject, avoid, lambda found, spec: self._looked(token, wish, text, found, spec),
                           looks_portuguese_text(text), another=wish.another)

    def _looked(self, token: object, wish, text: str, found, spec: Optional[dict]) -> None:
        if token is not self._search_token:
            return                                       # stopped, or superseded by a new turn
        self._search_token = None
        self.searching.emit("")
        message, user = self.conversation.find(self._assistant_id), self.conversation.find(self._user_id)
        if message is None:
            self.busy_changed.emit(False)
            return
        message.pop("searching", None)
        if self._turn_ctx is not None and not photos.takes(wish, found):
            self._answer_after_visual(onstage.stage_note(self._seen_by(self._turn_ctx["endpoint"]) if self._turn_ctx else self.on_stage(), text))      # no name after all: a message like any other
            return
        self._show_found(self.conversation.id, message["id"], found, spec)
        message["picture"] = found.record()
        missing = found.state != "shown" and (wish.looks or photos.described(wish.subject))
        if self._turn_ctx is not None and (wish.rest or missing):
            if missing:
                self._pictures[message["id"]] = {"subject": wish.subject}      # the answer may know its name
            self._answer_after_visual(photos.note_for(wish, found))
            return
        for key in ("route", "knowledge"):
            message.pop(key, None)                       # no model spoke
        message.update(content=photos.words_for(wish, found, looks_portuguese_text(text)), status="ok", backend="Arnold (local)")
        if found.named or found.near and (found.state == "none" or found.guess):
            message["picks"] = photos.picks(found.near, looks_portuguese_text(text), bool(found.named))
        if user is not None:
            user["status"] = "ok"
        self.message_updated.emit(message["id"])
        self._remember(user)
        self._remember(message)
        self._save()
        self.busy_changed.emit(False)

    def _picture_followup(self, message: dict) -> None:
        """After the reply: the picture of the person it names, or of a thing that was described and that the reply gives a name.
        What came of it is written under the reply by Arnold, not by the model."""
        from .visual import images

        entry = self._pictures.pop(message["id"], None)
        if message.get("status") != "ok":
            return
        content, conv_id = message.get("content", ""), self.conversation.id
        pt = looks_portuguese_text(content)
        if entry is None:
            # (a picture on the stage from before bears the claim out only when the reply speaks of that one)
            seen = " ".join(str(i.get("caption", "")).split(": ")[0] for v in sets.views(self.on_stage()) if v.get("kind") == "image" for i in v.get("images", []))
            if self.visual_mode != "off" and not records.of(message) and photos.claims_photo(content) \
                    and not any(len(w) > 3 and w.casefold() in content.casefold() for w in seen.split()):
                log.info("the reply spoke of a photograph that is not there; corrected under it")
                self._add_line(conv_id, message["id"], photos.no_photo_line(pt))
            return
        name = images.person_in(content) or ("" if entry.get("person") else images.respell(entry["subject"], content))
        if not name:
            if entry.get("person"):
                self._add_line(conv_id, message["id"], photos.no_photo_line(pt))
            return

        def then(found, spec: Optional[dict]) -> None:
            conv = self.conversation if conv_id == self.conversation.id else self.store.load(conv_id)
            reply = conv.find(message["id"]) if conv is not None else None
            if reply is None:
                return
            self._show_found(conv_id, message["id"], found, spec)
            if conv is not self.conversation:
                conv = self.store.load(conv_id)                  # (with the picture on it)
                reply = conv.find(message["id"])
            reply["picture"] = found.record()
            if conv is not self.conversation:
                self.store.save(conv)
            self._add_line(conv_id, message["id"], photos.after_line(found, pt))

        self._find_picture(name, (), then, pt)

    def _add_line(self, conv_id: str, message_id: str, line: str) -> None:
        """Arnold's own line under a finished reply."""
        self._rewrite(conv_id, message_id, lambda said: f"{said.rstrip()}\n\n{line}")

    def _rewrite(self, conv_id: str, message_id: str, words) -> None:
        """Other words for a finished message (``words``: what it says now -> what it is to say), in whichever conversation it stands."""
        current = conv_id == self.conversation.id
        conv = self.conversation if current else self.store.load(conv_id)
        message = conv.find(message_id) if conv is not None else None
        if message is None:
            return
        message["content"] = words(message.get("content", ""))
        self.store.save(conv)
        if current:
            self.message_updated.emit(message_id)

    def _generate_image(self, text: str, subject: str, extra: dict) -> bool:
        """"Generate an image of …": stable-diffusion.cpp on this computer, or a clear "not set up"."""
        from pathlib import Path

        from .visual import images

        user = self.conversation.add("user", text, status="ok", **extra)
        self.message_added.emit(user)
        cfg = self.s.config
        if not images.generator_ready(cfg):
            reply = ("I can't generate images yet: no image-generation model is set up on this computer. Choose "
                     "stable-diffusion.cpp's sd-cli.exe (sd.exe in older builds) and a model file in Settings "
                     "\u2192 Voice & appearance \u2192 Visual answers (Models \u2192 Discover \u2192 Image Generation "
                     "finds models). With web search on, I can show you photos from Wikimedia Commons instead: "
                     f"ask for \u201ca picture of {subject}\u201d.")
            assistant = self.conversation.add("assistant", reply, status="ok", backend="Arnold (local)",
                                              kind="image_unavailable")
            self.message_added.emit(assistant)
            self._remember(user)
            self._remember(assistant)
            self._save()
            return True
        model = Path(str(cfg.get("visual.image_model"))).name
        assistant = self.conversation.add("assistant", f"Generating an image of {subject} on this computer with "
                                                       f"{model}\u2026 (this can take a minute or two)",
                                          status="ok", backend="Arnold (local)", kind="image_job")
        self.message_added.emit(assistant)
        self._remember(user)
        self._save()
        conv_id, message_id = self.conversation.id, assistant["id"]

        def work():
            raw, reason = images.generate(cfg, subject)
            info = images.put(raw) if raw else None
            return info, reason or ("" if info else "The generated file was not a readable image.")

        def failed(reason) -> None:
            self._rewrite(conv_id, message_id, lambda _said: f"The image could not be generated: {reason}")

        def done(result) -> None:
            info, reason = result
            if info is None:
                failed(reason)
                return
            spec = images.image_spec(subject[:1].upper() + subject[1:72], f"Generated on this computer with {model} "
                                     "(stable-diffusion.cpp).", [dict(info, caption=subject, credit=f"Generated "
                                                                 f"with {model}")], "Generated locally")
            self._attach_picture(conv_id, message_id, spec, f"Here is an image of {subject}, generated on this "
                                                            f"computer with {model}.")

        run_in_background(work, done, failed)
        return True

    def _recent_visual(self, turns: int = 6, away: bool = False) -> Optional[dict]:
        """The last visual of the conversation (validated again), within its last few messages: what a short
        follow-up ("now a tetrahedron") continues, even when the window did not send it as on screen. ``away``: for an online
        model, which gets nothing made of earlier conversations."""
        for message in self.conversation.messages[-turns:][::-1]:
            if away and message.get("past"):
                continue
            record = message.get("visual")
            if isinstance(record, dict):
                try:
                    return checked_proposal(record.get("spec"))
                except VisualError:
                    return None
        return None

    def _after_answer(self, message: dict) -> None:
        """The answer finished: its visual is drawn now, and the desk may prepare more once that is done."""
        ctx = self._turn_ctx or {}
        if message.get("status") == "ok" and ctx.get("question"):
            self.desk.heard(message, ctx["question"], ctx.get("endpoint"))
        self._visual_pass(message)
        self.desk.settle()

    def _visual_pass(self, message: dict) -> None:
        """Start the structured visual pass when the plan calls for one."""
        turn, self._turn_plan = self._turn_plan, None
        self._picture_followup(message)
        if message.get("status") != "ok" or turn is not None and turn[0].refused:
            return
        if self._show_code(message):
            return                                   # a long listing is the visual of this answer
        if turn is None:
            return
        plan, question, current, endpoint = turn
        answer = message.get("content", "")
        found = (self._turn_ctx or {}).get("found", "")
        if found and plan.action in ("pass", "maybe"):
            answer = f"{answer}\n\n{found}"          # the web results the answer used: material for the visual
        if plan.later:
            self.desk.ask(self.conversation.id, message["id"], question, answer, plan.panels, endpoint, plan.pictures)
            return
        # "Let me draw a bar chart of…": a reply that says it is drawing is kept to its word (it used to say
        # so and nothing appeared). The promise goes with the question, so the kind it named is drawn.
        promised = claims.promise(answer) if self.visual_mode != "off" and plan.action in ("none", "maybe") \
            and not plan.explicit and plan.focus is None else ""
        # "The simulation on your right shows…" with nothing there: what it speaks of is really shown now.
        if not promised and plan.action in ("none", "maybe") and plan.focus is None and current is None and self.visual_mode != "off" \
                and not records.of(message) and self.on_stage() is None:
            promised = asks.placed(answer)
            lab = next(iter(labs.named(answer)), "") if promised else ""
            if lab:
                self._show_set(message, tours.views(lab, "pt" if looks_portuguese_text(question) else "en",
                                                    seen=records.labs_shown(self.conversation.messages)))
                return
        if promised:
            from .visual.composer import Job
            from .visual.data import looks_portuguese
            asked = f"{question}\n(The answer said: {promised})"
            job = Job(asked, answer, looks_portuguese(question), panels=None, force=True)
            plan = dataclasses.replace(plan, explicit=True)          # shown, over whatever is on screen
        elif plan.action == "maybe":
            if not planner.worth_a_visual(question, claims.strip(answer)):
                return
            job = self._job_for(plan, question, answer, current)
        elif plan.action != "pass":
            if plan.action == "none" and plan.kind and current is not None and claims.changed(answer):
                # "the graph data is incorrect" draws nothing; "I've corrected the graph" would not be true
                self._notice(f"The {planner.what_is(current['spec'])} on screen was not changed this turn: it "
                             "still shows what it showed before. Ask for the change (for example \u201cput the "
                             "right scores in this graph\u201d) and it will be redrawn.")
            return
        else:
            job = self._job_for(plan, question, answer, current)
        # "maybe": the model is first asked whether a picture helps at all; "drawing a visual" is shown only
        # once one is being drawn (it used to show during the question and vanish with nothing drawn).
        busy = plan.action != "maybe" or bool(promised)
        web = (self._turn_ctx or {}).get("web") if found and plan.action in ("pass", "maybe") else None
        self._visual_job = {"conversation_id": self.conversation.id, "message_id": message["id"], "plan": plan,
                            "current": current, "busy": busy, "promised": bool(promised), "question": question,
                            "retry": self._visual_retry, "web": web,
                            "notes": recall.for_drawing(self._knew) if not web else ""}      # (the reply was given them)
        self._visual_retry = False
        if busy:
            self.visual_busy.emit(True)
        self.composer.run(message["id"], endpoint, self.desk.equip(job, endpoint, private=self.desk.told_from_notes(self.conversation, message["id"])))

    def _show_code(self, message: dict) -> bool:
        """Long code in the answer goes to the view, as text (built here: no request, never run); the bubble
        keeps its first lines. Short code stays in the chat. Never over a visual this answer already has."""
        if self.visual_mode == "off" or isinstance(message.get("visual"), dict):
            return False
        from .visual.data import looks_portuguese

        user = self.conversation.find(self._user_id) if self._user_id else None
        spec = planner.code_spec(message.get("content", ""), looks_portuguese((user or {}).get("content", "")))
        if spec is None:
            return False
        self._show_set(message, spec, "answer")
        return True

    def _show_set(self, message: dict, spec: dict, origin: str = "template") -> None:
        """A visual made here for a reply that has none yet."""
        message["visual"] = _visual_record(spec, origin)
        self._save()
        self.message_updated.emit(message["id"])
        self.visual_ready.emit(self.conversation.id, message["id"], True)

    @staticmethod
    def _job_for(plan, question: str, answer: str, current: Optional[dict]):
        from .visual.composer import Job
        from .visual.data import looks_portuguese

        pt = looks_portuguese(question)
        if plan.illustrative:
            return Job(question, answer, pt, panels=[], illustrative=True)
        if plan.revise is not None and current is not None:
            return Job(question, answer, pt, panels=[], revise=plan.revise)
        if plan.edit_of and current is not None and current["spec"]["kind"] == "graph":
            return Job(question, answer, pt, panels=[], base=current["spec"])
        # "maybe": a weak cue is only a hint; the model decides whether and what to draw (one small request).
        panels = list(plan.panels) if plan.panels and plan.action == "pass" else None
        # A new visual of the one on screen ("split this into a timeline") is told what that one shows.
        screen = describe(current["spec"])[:700] if current is not None else ""
        return Job(question, answer, pt, panels=panels, force=plan.explicit or plan.action == "pass", screen=screen, settled=plan.settled)

    def _previous_query(self, turns: int = 8) -> str:
        """What the conversation searched last, for a follow-up to continue: the query a reply recorded (or,
        for replies saved before 0.10, the question of the last reply with sources)."""
        messages = self.conversation.messages[-turns:]
        for i in range(len(messages) - 1, -1, -1):
            m = messages[i]
            if m.get("role") != "assistant":
                continue
            if m.get("query"):
                return str(m["query"])
            if m.get("sources"):
                asked = next((u for u in reversed(messages[:i]) if u.get("role") == "user"), None)
                return str((asked or {}).get("content") or "")
        return ""

    @staticmethod
    def _data_visual(plan) -> bool:
        """A new visual of real-world figures (a chart, a timeline, statistics) the model would otherwise draw
        from memory: with web search on, the figures come from the web."""
        return plan.action == "pass" and plan.explicit and not plan.edit_of and plan.spec is None and \
            not plan.illustrative and (
            plan.family == "chart" or plan.kind in ("chart", "plot", "stats", "timeline", "compare", "map",
                                                    "proportion"))

    @staticmethod
    def _visual_first(plan, current: Optional[dict]) -> bool:
        """Explicit new visuals are drawn before the answer; edits of the visual on screen keep their order."""
        return plan.action == "pass" and plan.explicit and not plan.edit_of and plan.revise is None and not (plan.heavy or plan.later)

    def _draw_first(self, plan, text: str, current: Optional[dict], endpoint, assistant: dict,
                    material: str = "", sources: Optional[list] = None, notes: str = "", yours: bool = False) -> None:
        # "show me more about those updates": the subject is the previous answer, so it is the material
        # (the visual pass used to get only the question and found nothing to draw)
        material = material or plan.material     # (a reply that described a visual which never came)
        if not material and _FOLLOW_UP.search(text):
            material = next((m.get("content", "") for m in reversed(self.conversation.messages)
                             if m.get("role") == "assistant" and m.get("id") != assistant["id"]
                             and not (m.get("past") and past_turn.stays_here(self.s, endpoint.kind))
                             and m.get("status") == "ok" and m.get("content")), "")[:2500]
        job = self._job_for(plan, text, material, current)
        job.notes = notes                    # beside the material, and called what they are
        if sources and material:            # figures read from these sites: the chart says so, not "model's knowledge"
            job.source = normalize_source(sources, looks_portuguese_text(text))
        self._visual_job = {"conversation_id": self.conversation.id, "message_id": assistant["id"], "plan": plan,
                            "current": current, "first": True, "question": text, "endpoint": endpoint, "notes": notes, "yours": yours,
                            "web": (page_figures(material), list(sources)) if sources and material else None}
        self.visual_busy.emit(True)
        self.busy_changed.emit(True)
        self.composer.run(assistant["id"], endpoint, self.desk.equip(job, endpoint, private=self.desk.told_from_notes(self.conversation, assistant["id"])))     # may finish at once (templates): see the handlers

    def _answer_after_visual(self, note: str) -> None:
        """The visual of an explicit request is on screen (or could not be drawn): now the answer."""
        ctx = self._turn_ctx
        message = self.conversation.find(self._assistant_id)
        if ctx is None or message is None:
            self.busy_changed.emit(False)
            return
        if note:
            ctx["prompt"] = f"{ctx['prompt']}\n\n{note}"        # reaches the model only, never the transcript
        if ctx.get("query"):
            self._run_search(ctx["query"])                    # the search continues with the same prompt
            return
        self._when_taken(lambda: self._ask_big(ctx["prompt"], ctx["max_tokens"]))

    def visual_work(self) -> tuple[str, str]:
        """(message id, what) of the visual work under way: a catalogue type being drawn, "" while the model still
        chooses one, or "pictures"."""
        job = self._visual_job
        if job is None:
            return self._illustrating, "pictures"
        plan = job.get("plan")
        return job["message_id"], planner.being_drawn(plan) if plan is not None else ""

    def _set_aside(self, unwanted: bool = False) -> None:
        """The visual of the last reply is still being drawn and something else begins: one that was asked for or
        promised is finished in the background, unless the user no longer wants it."""
        work, job = self._visual_job, self.composer.job
        if unwanted:
            last = next((m for m in reversed(self.conversation.messages) if m.get("role") == "assistant"), None)
            piece = self.desk.of_message(last["id"]) if last is not None else None
            if piece is not None:
                self.desk.cancel(piece.id)
        if work is None or work.get("first"):
            return
        self.composer.cancel()
        self._end_visual_job()
        if not unwanted:
            self.desk.keep(work, job)

    def seen(self, message_id: str, visual_id: str) -> None:
        """A visual that was made in the background has been looked at."""
        record = records.find(self.conversation.find(message_id), visual_id)
        if record is not None and record.pop("new", None):
            self._save()
            self.message_updated.emit(message_id)

    def _end_visual_job(self) -> Optional[dict]:
        job, self._visual_job = self._visual_job, None
        if job is not None and job.get("busy", True):
            self.visual_busy.emit(False)
        return job

    def _on_visual_drawing(self, token: str) -> None:
        job = self._visual_job
        if job is not None and job["message_id"] == token and not job.get("busy", True):
            job["busy"] = True
            self.visual_busy.emit(True)

    def report_visual_failure(self, reason: str) -> None:
        """The page could not show the newest reply's visual (the model's part had worked): say so in the
        transcript, where the answer may already have said it was on screen."""
        reason = (reason or "the view rejected it").strip().rstrip(".")
        note = self.conversation.add("notice", f"The visual could not be shown ({reason[:160]}). "
                                               "The answer above still stands.", status="error")
        self.message_added.emit(note)
        self._save()

    def _on_visual_done(self, token: str, spec: dict) -> None:
        job = self._visual_job
        if job is None or job["message_id"] != token:
            return                                   # stale: another turn or conversation took over
        self._end_visual_job()
        conv = self.conversation if job["conversation_id"] == self.conversation.id else \
            self.store.load(job["conversation_id"])
        message = conv.find(token) if conv is not None else None
        if message is None:
            if job.get("first"):
                self.busy_changed.emit(False)
            return
        plan, current = job["plan"], job["current"]
        estimates = ""
        web = job.get("web")
        carried = current.get("hosts") if plan.edit_of and current is not None else None
        hosts: list = []
        if (web or carried) and not plan.illustrative:
            # the source line says how many values the pages state, not "Figures from …" for all of them; an
            # edit keeps the sites its figures came from (it said "the model's knowledge" for figures from the web)
            pt = looks_portuguese_text(job["question"])
            material, hosts = (web[0], list(web[1])) if web else ("", [])
            if carried:
                material, hosts = f"{material}\n{current.get('figures', '')}", list(dict.fromkeys(hosts + carried))
            if not job.get("first"):
                grounding.label_plots(spec, normalize_source(hosts, pt))
            found, total = grounding.apply(spec, material, hosts, pt)
            if found < total and job.get("first"):
                log.info("chart from the web: %d of %d values stated in the pages", found, total)
                estimates = (f"\n[Only {found} of the {total} values on screen are stated in the web pages; the "
                             "others are estimates. If you give figures, say which are estimates.]")
        noted = job.get("notes") or (current.get("noted") if plan.edit_of and current is not None else "")
        if noted:
            grounding.label_notes(spec, noted, looks_portuguese_text(job["question"]))
        if job.get("yours"):
            estimates += ("\n[What is on screen about the user comes from the user's own notes. It is about the user, not about anybody else: "
                          "say so, and never pass it off as an answer about another person.]")
        origin = "illustrative" if plan.illustrative else "model"
        main = next(iter(records.of(message)), None)      # the reply shows something already (the simulation of its subject)
        alone: list = []
        if plan.edit_of and current is not None:
            record = _visual_record(self._put_back(spec, current, job["question"]), "edit", current["visual_id"], current["rev"] + 1)
            alone = list(self.composer.rest)
        elif main is not None:                            # what was drawn joins it: one stage, one set
            whole, alone = self._gathered([main["spec"], spec, *self.composer.rest], job["question"])
            record = dict(main, spec=whole, rev=main["rev"] + 1) if whole != main["spec"] else main
        else:
            whole, alone = self._gathered([spec, *self.composer.rest], job["question"])
            record = _visual_record(whole, origin)
        if hosts and grounding.figures(spec):
            record["hosts"] = hosts                       # where its figures came from, for later edits
        if noted:
            record["noted"] = True
        others = [_visual_record(extra, origin) for extra in alone]
        for r in (record, *others):
            made = self.composer.made(r["spec"])
            if made:
                r["made"] = made                          # who wrote it, for its card
        records.add(message, record)
        others = [r for r in others if records.add(message, r)]
        self.store.save(conv)
        if conv is self.conversation:
            self.message_updated.emit(message["id"])
            if main is None:
                self.visual_ready.emit(conv.id, message["id"], plan.explicit or current is None)
            elif record is not main:
                self.visual_more.emit(conv.id, message["id"], record["id"])
            for extra in others:
                self.visual_more.emit(conv.id, message["id"], extra["id"])
            if plan.pictures:
                self._illustrate(conv.id, message["id"], record["id"], asked=plan.explicit)
            op = self._opener
            if job.get("first") and op is not None and op["message_id"] == message["id"]:
                op["news"] = ("visual", narration.visual_material(planner.what_is(spec), spec))
            if job.get("first"):
                self._answer_after_visual(planner.shown_note(record["spec"], [r["spec"] for r in others]) + estimates)

    def _on_visual_skipped(self, token: str) -> None:
        job = self._visual_job
        if job is not None and job["message_id"] == token:
            self._end_visual_job()                   # the model judged that no visual helps here
            log.info("visual skipped: the model decided a picture adds nothing")
            plan = job["plan"]
            if job.get("first") and not plan.panels and not plan.family and not plan.illustrative:
                # "show me more about…": nothing in the wording settled a form and the question alone gave
                # nothing to draw. Answer first (without "no visual could be drawn"), then try once more
                # with the answer as the material.
                self._turn_plan = (dataclasses.replace(plan, action="pass"), job.get("question", ""),
                                   job["current"], job.get("endpoint"))
                self._visual_retry = True
                self._answer_after_visual("")
            elif job.get("first"):
                self._answer_after_visual(plan.note if plan.extras else planner.unavailable_note(""))
            elif job.get("promised") and job["conversation_id"] == self.conversation.id:
                note = self.conversation.add("notice", "The answer mentioned a visual, but none was drawn. "
                                                       "The answer above still stands.", status="error")
                self.message_added.emit(note)
                self._save()

    def _on_visual_failed(self, token: str, reason: str) -> None:
        job = self._visual_job
        if job is None or job["message_id"] != token:
            return
        self._end_visual_job()
        log.info("visual not shown: %s", reason)
        if job.get("first"):                          # the answer itself says so, or speaks of what is there instead
            self._answer_after_visual(job["plan"].note if job["plan"].extras else planner.unavailable_note(reason))
            return
        if records.of(self.conversation.find(token)):
            return                                   # the reply shows another visual; nothing had promised this one
        # the answer was told a diagram would follow ("pass"), so its absence is always explained
        if (job["plan"].explicit or job["plan"].action == "pass" or job.get("promised")) and \
                job["conversation_id"] == self.conversation.id:
            current = job.get("current")
            if job["plan"].edit_of and current is not None:
                # the reply already said what changed ("Added Grok 4.20 at 0.22"): the chart did not
                self._notice(f"The {planner.what_is(current['spec'])} was not updated ({reason.rstrip('.')}): it "
                             "still shows the previous version, so the change described above is not on screen.")
            else:
                self._notice(f"I couldn't draw that one ({reason.rstrip('.')}). The answer above still stands.")

    def _notice(self, text: str) -> None:
        note = self.conversation.add("notice", text, status="error")
        self.message_added.emit(note)
        self._save()

    # -- the Conversational Cortex (the bicameral mind, stage 1) ----------------------------------------------
    def _cortex_endpoint(self):
        """The Cortex's local endpoint when it is on and loaded, else None (the turn goes as before)."""
        cortex = getattr(self.s, "cortex", None)
        if cortex is None or not self.s.config.get("cortex.enabled", True):
            return None
        try:
            return cortex.endpoint()
        except Exception:  # noqa: BLE001 - a broken Cortex never breaks the chat
            log.exception("the Conversational Cortex has no endpoint")
            return None

    def _who(self) -> tuple:
        """(name, humour, the user's name, their language, the standing rules): who the Cortex speaks as, and to."""
        brain = self.s.brain
        persona, user = brain.get("persona"), brain.get("user")
        rules = learn.standing_rules(self.memory) if self.memory is not None else []
        return (brain.name, int(persona.get("humor", 50) or 0), str(user.get("name") or ""),
                str(user.get("preferred_language") or ""), rules)

    def _cortex_system(self) -> str:
        return cortex_prompts.system(*self._who())

    # -- the first take: the small model guesses, the reasoning model hears the guess and answers ------------------
    def _when_taken(self, go) -> None:
        """Ask the reasoning model once the first take is there, so that it is told what was already said. It waits a few
        seconds at most: then the guess is dropped, never said unknown to the answer."""
        op = self._opener
        if op is None or op["lines"] or op["request"] is None:
            go()
            return
        self._holding = go
        self._hold_timer.start(TAKE_WAIT_MS if self._local_thinks() else TAKE_WAIT_FAST_MS)
        self.busy_changed.emit(True)

    def _read_ahead(self, endpoint, messages: list[dict], max_tokens: int) -> None:
        """The big model has nothing to do until the first take or the search is there: it reads the conversation now."""
        if self.desk.studio.working is not None or not may_read_ahead(self.s, endpoint):
            return
        woken = getattr(self.s.runtime, "woken", None)
        if woken is not None:
            woken()
        self.ahead.start(endpoint, messages, self._thinking(endpoint, max_tokens)[0])

    def _stop_waiting(self) -> None:
        if self.ahead.reading and self.ahead.seconds() < 2 * TAKE_WAIT_MS / 1000:
            self._hold_timer.start(250)              # the big model still reads: waiting for the take costs nothing yet
            return
        log.info("the first take took too long; the reasoning model answers without it")
        self._drop_opener()
        self._let_go()

    def _let_go(self) -> None:
        go, self._holding = self._holding, None
        self._hold_timer.stop()
        self._again_timer.stop()
        self._waits = False
        if go is not None:
            go()

    def _ask_big(self, prompt: str, max_tokens: int, ready: Optional[list] = None) -> None:
        """The reasoning model gets the user's words, what the turn added to them, and the first take beside them.
        ``ready``: the messages without a first take, already fitted."""
        ctx, message = self._turn_ctx, self.conversation.find(self._assistant_id)
        if ctx is None or message is None:
            self.busy_changed.emit(False)
            return
        endpoint, messages, take = ctx["endpoint"], ready, ctx.get("take")
        if take or messages is None:
            told = f"{prompt}\n\n{cortex_prompts.take_note(take)}" if take else prompt
            try:
                messages, dropped = fit_messages(ctx["system"], self._history(endpoint), told,
                                                 endpoint.context_tokens, ctx["reserve"])
                message["dropped_context"] = dropped
            except ContextTooSmall as exc:
                if ready is None:
                    message["content"] = str(exc)
                    self._finish_without_request("error")
                    return
                messages = ready                     # no room for the note: the answer matters more
        self._start_request(endpoint, messages, max_tokens)

    def _ask_solo(self, endpoint, text: str) -> None:
        """A simple question (cortex/triage.py): the small model answers it, and how sure it was of each word decides
        whether that stands or becomes the first take of the reasoning model's answer."""
        pt = looks_portuguese_text(text)
        messages = cortex_prompts.solo_messages(cortex_prompts.voice(*self._who(), portuguese=pt), text, pt)
        request = self.client.send(endpoint, messages, stream=False, temperature=0.0, max_tokens=64,
                                   extra={**no_thinking(), "logprobs": True, "top_logprobs": 1}, what="simple question")
        self._request, self._last_send = request, None
        self._turn_ctx["solo"] = (endpoint, text, pt)
        request.finished.connect(lambda result, r=request: self._on_solo(r, result))
        self.request_started.emit("cortex")
        self.busy_changed.emit(True)

    def _on_solo(self, request: ChatRequest, result: dict) -> None:
        message, ctx = self.conversation.find(self._assistant_id), self._turn_ctx
        if request is not self._request or message is None or ctx is None:
            return
        if result.get("cancelled"):
            self._on_finished(request, result)
            return
        endpoint, text, pt = ctx["solo"]
        said = cortex_guard.solo(result.get("text", ""), self.s.brain.name) if result.get("ok") else ""
        if said and triage.sure(result.get("logprobs") or [], said):
            message.update(by="cortex", backend=endpoint.label)
            self._turn_plan = None
            self._last_send = (endpoint, [], 0, False)
            self._on_finished(request, dict(result, text=said))
            return
        route = message.get("route")
        if isinstance(route, dict):
            route.update(by="model", why="the small model was not sure")
        self._request = None
        request.release()
        guess = cortex_guard.take(said, text, self.s.brain.name, "thinking", pt, self._takes()) if said else ""
        if guess:
            op = self._new_opener(endpoint, text, "thinking", "", "", message)
            ctx["take"] = guess
            self._say_line(op, message, guess, True)
            self._next_line()
        ctx["answer"]()

    def _takes(self) -> int:
        """How many first takes this conversation has heard: the wording around them takes turns."""
        return sum(1 for m in self.conversation.messages if m.get("opener"))

    def _remote_waits(self, endpoint) -> bool:
        """Does this API model make the user wait for its first word? By its own last replies here."""
        waits = [float(m["first_token_s"]) for m in self.conversation.messages[-12:]
                 if m.get("role") == "assistant" and m.get("endpoint_kind") == "api" and m.get("backend") == endpoint.label
                 and isinstance(m.get("first_token_s"), (int, float))][-3:]
        return bool(waits) and sorted(waits)[len(waits) // 2] > REMOTE_WAIT_S

    def _first_word(self, message: dict) -> None:
        route = message.get("route")
        if isinstance(route, dict) and route.get("first_word_s") is None:
            route["first_word_s"] = round(time.monotonic() - self._turn_t0, 2)
        self._drop_opener(only=message["id"])        # the reply has begun: an opener now would interrupt it

    def _start_opener(self, endpoint, text: str, slow: str, query: str, plan, message: dict) -> None:
        """The Cortex's lines on a slow turn: its first take at once (a guess at the answer, which the reasoning model is
        told about), then (cortex.narrate) at most one more line, when the search brought something or the thinking takes
        long (cortex/narration.py). The later line reaches only the user, so the guard refuses in it every number, link
        and name it was not given (those of the thinking or the pages included: drafts can be wrong)."""
        op = self._new_opener(endpoint, text, slow, query, str(plan.kind or ""), message)
        if slow == "search":                         # what has to be looked up cannot be guessed: the reply spent its words on taking the guess back (0.117)
            self._say_line(op, message, cortex_guard.fallback(slow, op["pt"], self._takes()), True)
            self._next_line()
            return
        library = self._library("cortex") if self._subject else None
        known = self_talk.for_cortex(self._subject, library) if library is not None else ""
        notes = knowledge_turn.for_take(self.s, text, self.conversation.messages[:-2], self._knew)
        said, asked = "", ""
        for m in reversed(self.conversation.messages[:-2]):
            if m.get("role") == "assistant" and not said:
                said = str(m.get("content") or "")
            elif m.get("role") == "user":
                asked = str(m.get("content") or "")
                break
        stands = desk.card() if self._library("cortex") is not None else ""
        self._ask_cortex(cortex_prompts.take_messages(cortex_prompts.voice(*self._who(), portuguese=op["pt"], stands=stands), text, slow,
                                                      str(plan.kind or ""), (asked, said) if said else None, op["pt"], known, notes), tokens=96)

    def _new_opener(self, endpoint, text: str, slow: str, query: str, kind: str, message: dict) -> dict:
        pt = looks_portuguese_text(text)
        self._opener = {"request": None, "message_id": message["id"], "conversation_id": self.conversation.id,
                        "given": f"{text} {query} {cortex_prompts.action_line(slow, query, kind, pt)}", "text": text, "slow": slow,
                        "pt": pt, "t0": self._turn_t0, "endpoint": endpoint, "lines": [], "free_at": 0.0, "due": 0.0,
                        "seen": 0, "news": None, "material": ""}
        return self._opener

    def _ask_cortex(self, messages: list[dict], material: str = "", tokens: int = 48) -> None:
        op = self._opener
        request = self.client.send(op["endpoint"], messages, stream=False, temperature=0.7, max_tokens=tokens,
                                   extra=no_thinking(), what="first take")
        op["request"], op["material"] = request, material
        request.finished.connect(lambda result, r=request: self._on_opener(r, result))
        self.request_started.emit("opener")

    def _drop_opener(self, only: str = "") -> None:
        op = self._opener
        if op is None or (only and op["message_id"] != only):
            return
        self._opener = None
        self._narration_timer.stop()
        if op["request"] is not None:
            op["request"].cancel()                   # its finish finds no line waiting and is ignored

    def _narrated(self, op: dict) -> Optional[dict]:
        """The reply the Cortex is talking before, while it still may (same conversation, nothing written yet)."""
        message = self.conversation.find(op["message_id"]) if self.conversation.id == op["conversation_id"] else None
        if message is None or message.get("content") or message.get("status") != "streaming":
            return None
        return message

    def _on_opener(self, request: ChatRequest, result: dict) -> None:
        op = self._opener
        request.release()
        if op is None or op["request"] is not request:
            return                                   # dropped: the reply began, Stop, or a new turn
        op["request"] = None
        message = self._narrated(op)
        if message is None:
            self._drop_opener()
            self._let_go()
            return
        first = op["material"] == ""
        given = f"{op['given']} {' '.join(op['lines'])} {re.sub(r'[0-9]', '', op['material'])}"
        if not result.get("ok"):
            line = ""
        elif first:
            line = cortex_guard.take(result.get("text", ""), f"{op['text']} {message.get('searching') or ''}", self.s.brain.name, op["slow"],
                                     op["pt"], self._takes())
            if line and self._turn_ctx is not None:
                self._turn_ctx["take"] = line        # the reasoning model is told: it goes on from here
        else:
            line = cortex_guard.clean(result.get("text", ""), given, own=self.s.brain.name)
        if line and _plain(line) in {_plain(said) for said in op["lines"]}:
            line = ""                                # said already
        if not line:
            if result.get("ok"):
                log.info("a line of the Cortex was refused by the guard%s", "" if self.conversation.private else f": {(result.get('text') or '')[:120]!r}")
            if first:
                line = cortex_guard.fallback(op["slow"], op["pt"], self._takes())
            elif not result.get("ok"):
                self._drop_opener()                  # a failing Cortex says nothing more this turn
                return
        if line:
            self._say_line(op, message, line, first)
        self._next_line()
        if first:
            self._let_go()

    def _say_line(self, op: dict, message: dict, line: str, first: bool) -> None:
        op["lines"].append(line)
        op["free_at"], op["due"] = narration.pace(time.monotonic(), op["free_at"], line)
        elapsed = round(time.monotonic() - op["t0"], 2)
        op.setdefault("times", []).append(elapsed)            # when each line was said (the debug copy shows it)
        message.update(opener=" ".join(op["lines"]), opener_lines=list(op["lines"]), opener_times=list(op["times"]))
        if first:
            message["opener_s"] = elapsed
            if isinstance(message.get("route"), dict):
                message["route"]["opener_s"] = elapsed
        self.message_updated.emit(message["id"])

    def _next_line(self) -> None:
        op = self._opener
        if op is None:
            return
        if len(op["lines"]) >= narration.MAX_LINES or not self.s.config.get("cortex.narrate", True):
            self._opener = None                      # nothing more to say this turn
            return
        op["due"] = max(op["due"], time.monotonic() + narration.PAUSE_S)       # a pause: it is a second thought, not a chatter
        self._narration_timer.start(int(max(0.0, op["due"] - time.monotonic()) * 1000))

    def _narrate(self) -> None:
        """The next progress line is due: from news (the search results just came, the visual drawn first is on
        screen), else from the thinking since the last line; with nothing new, look again shortly (no filler:
        silence is better)."""
        op = self._opener
        if op is None or op["request"] is not None:
            return
        if self._narrated(op) is None:
            self._drop_opener()
            return
        if op["news"]:
            (kind, material), op["news"] = op["news"], None
        elif self._thought_t0 and time.monotonic() - self._thought_t0 >= narration.LONG_S:
            material, op["seen"] = narration.new_thinking(self._thoughts, op["seen"])
            kind = "thinking"
        else:
            material = ""                            # an ordinary while of thinking needs no comment
        if not material:
            self._narration_timer.start(int(narration.POLL_S * 1000))
            return
        self._ask_cortex(cortex_prompts.progress_messages(self._cortex_system(), op["text"], op["lines"], material,
                                                          kind, op["pt"]), material)

    def _local_thinks(self) -> bool:
        """Does the loaded local model think before it answers (a reasoning chat template)?"""
        model = getattr(self.s.runtime, "model", None)
        path = model.get("path", "") if isinstance(model, dict) else ""
        if not path:
            return False
        if path not in _THINKS:
            from .models.gguf import template_thinks
            _THINKS[path] = template_thinks(path)
        return _THINKS[path]

    def _start_request(self, endpoint, messages: list[dict], max_tokens: int, think: bool = True) -> None:
        stream = bool(self.s.config.get("reasoning.stream", True))
        self._last_send = (endpoint, messages, max_tokens, think)
        extra, budget = self._thinking(endpoint, max_tokens, think)
        small = endpoint.model == CORTEX_ALIAS
        self._begun = self._begins(endpoint, think)
        self._last_try = self._begun and not think and bool((self._turn_ctx or {}).get("thinks"))      # refused, thought about without an end, and now as it comes
        if self._begun:
            self._told = answer_now.told(messages, str((self.conversation.find(self._user_id) or {}).get("content") or ""))
            extra, budget, messages = no_thinking(), max_tokens, answer_now.begin(messages, answer_now.LINE)
            extra.update({} if self._plain_begin else answer_now.OWN_WORDS)
        if endpoint.kind == "local" and stream and not small:
            extra["return_progress"] = True
            woken = getattr(self.s.runtime, "woken", None)
            if woken is not None:
                woken()                              # a model that left the graphics card comes back by itself
        if not small:
            self.ahead.asked()
        request = self.client.send(endpoint, messages, stream=stream,
                                   temperature=float(self.s.config.get("reasoning.temperature", 0.7)),
                                   max_tokens=budget, extra=extra or None)
        self._request = request
        self._reasoned = self._answering = False
        self._thoughts, self._read, self._thought_t0 = "", 0.0, 0.0
        self._think_timer.stop()
        if endpoint.kind == "local" and not small:
            self._stall_timer.start(STALL_MS)
        request.progress.connect(lambda share, r=request: self._on_progress(r, share))
        request.delta.connect(lambda chunk, r=request: self._on_delta(r, chunk))
        request.reasoning.connect(lambda chunk, r=request: self._on_reasoning(r, chunk))
        request.finished.connect(lambda result, r=request: self._on_finished(r, result))
        self.request_started.emit("cortex" if endpoint.model == CORTEX_ALIAS else "core")
        self.busy_changed.emit(True)

    def _thinking(self, endpoint, max_tokens: int, think: bool = True) -> tuple[dict, int]:
        """(the request's fields about thinking, its token budget); sets how long the turn's model may think."""
        if think:
            self.allowed_s = self._think_limit()
        extra: dict = {}
        budget = max_tokens
        if endpoint.kind == "local":
            effort = str(self.s.config.get("reasoning.effort", "") or "")
            if not think:
                extra = no_thinking()
            elif effort == NONE and self._local_thinks():      # a template without a switch (Muse) still thinks: only a little
                extra = {**no_thinking(), "thinking_budget_tokens": LEAST, "reasoning_control": True}
                budget = max_tokens + LEAST
            elif self._local_thinks():
                # The token limit counts the thinking too: "Max tokens" is the answer's budget, so a reasoning model gets
                # room to think on top. How much, and for how long: thinking.budget and reasoning.think_limit_s.
                asked = str((self.conversation.find(self._user_id) or {}).get("content") or "")
                thoughts = thinking_budget(effort, asked, self._speed(), self._think_limit())
                budget = max_tokens + thoughts
                extra = {"thinking_budget_tokens": thoughts, "reasoning_control": True}
                self.allowed_s = allowed_s(asked, self._think_limit())
                asks = strength(effort, asked, self._runs_on())
                if asks:                            # else the template's own default (Qwen3.8 and Muse: "xhigh")
                    extra["chat_template_kwargs"] = {"reasoning_effort": asks}
        else:
            effort = str(self.s.config.get("reasoning.effort", "") or "")
            asked = str((self.conversation.find(self._user_id) or {}).get("content") or "")
            extra, room = remote.fields(endpoint.url, endpoint.model, effort if think else "none", asked, endpoint.context_tokens)
            if not think:                           # it thought and wrote nothing: less thought, and no less room than before
                room = max(room, remote.fields(endpoint.url, endpoint.model, effort, asked, endpoint.context_tokens)[1])
            if endpoint.label in self._no_effort:
                extra = {}
            budget = max_tokens + room
        return extra, budget

    def _on_reasoning(self, request: ChatRequest, chunk: str = "") -> None:
        if request is self._request:
            if not self._reasoned:
                self._reasoned, self._thought_t0 = True, time.monotonic()
                self._stall_timer.stop()
                if self.allowed_s and self._last_send[0].kind == "local":
                    self._think_timer.start(int(self.allowed_s * 1000))
            if chunk:
                self.thinking.emit(chunk)
            self._thoughts += chunk                  # what the Cortex's next progress line may talk about

    def _on_progress(self, request: ChatRequest, share: float) -> None:
        if request is self._request:
            self._read = share

    def _deaf(self) -> bool:
        """A family for which the server has no way to end a thought: only a reply that is begun for it answers at once."""
        model = getattr(self.s.runtime, "model", None)
        return isinstance(model, dict) and answer_now.applies(model.get("filename") or "")

    def _begins(self, endpoint, think: bool) -> bool:
        """Is the reply begun for the model? Where it shall not think at all (asked again after a thought that did not end, a
        greeting, "At once" in Settings), and for a question that needs no thought (``_answers_at_once``), also when the web was
        searched for it or its visual stands there already (0.117; scripts/begun_trial.py)."""
        if endpoint.kind != "local" or endpoint.model == CORTEX_ALIAS or self._no_opening or not self._deaf():
            return False
        ctx = self._turn_ctx or {}
        if ctx.get("thinks") and think:
            return False
        return not think or self.s.config.get("reasoning.effort", "") == NONE or bool(ctx.get("direct"))

    def _answers_at_once(self, endpoint, text: str) -> bool:
        """An easy question for a model whose thinking cannot be ended: it answers without a thought, unless "Deep" or the
        model's own default is chosen in Settings."""
        return endpoint.kind == "local" and not self._no_opening and self._deaf() and (at_once(text) or meant.only_tells(text) and len(text) <= 400 or meant.just_says(text)) \
            and self.s.config.get("reasoning.effort", "") in ("low", "medium")

    def _runs_on(self) -> bool:
        """Does the loaded model go on thinking when it is told to stop? Seen before, or known of its family (llm/answer_now.py)."""
        return self._deaf() or getattr(self.s.runtime, "model_key", "") in (self.s.config.get("models.runs_on", []) or [])

    def _note_runs_on(self) -> None:
        key = getattr(self.s.runtime, "model_key", "")
        if key and not self._runs_on():
            log.info("this model goes on thinking when it is told to stop; from now on it is asked to think less")
            self.s.config.set("models.runs_on", [*(self.s.config.get("models.runs_on", []) or []), key][-40:])

    def _keep_thought(self, message: Optional[dict]) -> None:
        """The question is asked again: the seconds already spent thinking still count."""
        if message is not None and self._thought_t0:
            message["thought_lost"] = round(message.get("thought_lost", 0.0) + time.monotonic() - self._thought_t0, 1)

    def _think_limit(self) -> float:
        return max(0.0, float(self.s.config.get("reasoning.think_limit_s", 45) or 0))

    def _speed(self) -> Optional[float]:
        """How many tokens a second the loaded model wrote last time, if it was measured."""
        return self.s.config.measured_speed(getattr(self.s.runtime, "model_key", ""))

    # -- a model that says nothing ---------------------------------------------------------------------------------
    def _look_into(self) -> None:
        """No word for a while. If the graphics card is overfull (another program took memory the model counts on), the
        model is loaded again with a smaller share and asked again, once: waiting would not end."""
        request, look = self._request, getattr(self.s, "card_is_overfull", None)
        if request is None or self._reasoned or look is None or (self._turn_ctx or {}).get("rescued"):
            return

        def seen(full: bool) -> None:
            message = self.conversation.find(self._assistant_id)
            if request is not self._request or self._reasoned or message is None or message.get("content"):
                return
            if full:
                self._make_room(request)
            else:
                self._stall_timer.start(STALL_MS // 2)

        run_in_background(look, seen, lambda err: log.warning("could not look at the graphics card: %s", err))

    def _make_room(self, request: ChatRequest) -> None:
        log.warning("the graphics card is overfull and the model writes nothing: loading it again with a smaller share")
        _endpoint, messages, max_tokens, think = self._last_send
        self._turn_ctx["rescued"] = self._making_room = True
        self._drop_opener()

        def again() -> None:
            self._making_room = False
            try:
                endpoint = resolve(self.s.config, self.s.credentials, self.s.runtime)
            except EndpointUnavailable as exc:
                message = self.conversation.find(self._assistant_id)
                if message is not None:
                    message["content"] = exc.message
                self._finish_without_request("error")
                return
            self._turn_ctx["endpoint"] = endpoint
            self._start_request(endpoint, messages, max_tokens, think)

        self._holding = again
        self._leave(request)
        self.busy_changed.emit(True)
        runtime = self.s.runtime

        def follow(state: str) -> None:
            if state in ("ready", "failed"):
                runtime.state_changed.disconnect(follow)
                if self._making_room:
                    self._let_go()

        runtime.state_changed.connect(follow)
        self.s.reload_local_model()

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
                ago = clock.ago(gap.total_seconds())
                other = bool(previous) and not self.conversation.messages
                title = previous[0]["title"] if other else self.conversation.title
                named = "" if (previous[0]["private"] if other else self.conversation.private) else f" (conversation: \"{title[:60]}\")"
                # 0.44: given the title, a 27B greeted "I've been thinking about that last message of mine"
                history = (f"You last talked {ago} ago{named}. Between talks you were not "
                           "running: never say that you were thinking about anything since then.")
            except ValueError:
                history = ""
        else:
            history = "This is your first conversation with the user."
        update = ""
        lived = self._lived()
        if last_seen and len(lived) > 1:
            try:                                   # a new version arrived after the last talk: Arnold knows
                if _dt.datetime.fromisoformat(lived[0][1]) > _dt.datetime.fromisoformat(last_seen):
                    update = f" Since then you were updated to Arnold {lived[0][0]} (from {lived[1][0]})."
            except (TypeError, ValueError):
                update = ""
        thread = past_turn.to_greet_with(self) if last_seen else ""
        thread = f" In an earlier talk the user left this open: {thread}. If it fits, your one question may be how that stands, in a few words of your own." if thread else ""
        instruction = (f"[Arnold was just opened by the user. Local time: {when}. {history}{update}{thread} Greet them in "
                       "one short spoken sentence, in character. At most one question. Do not mention these notes"
                       + (", except that you were updated, in a few words and without listing changes" if update
                          else "") + ".]")
        system = self._system(greeting=True, include_private=True, spoken=self._spoken(), diagrams=False)
        messages = [{"role": "system", "content": system}, {"role": "user", "content": instruction}]
        assistant = self.conversation.add("assistant", "", status="streaming", backend=endpoint.label,
                                          endpoint_kind=endpoint.kind, kind="greeting")
        self.message_added.emit(assistant)
        self._user_id, self._assistant_id = "", assistant["id"]
        self._start_request(endpoint, messages, 120, think=False)      # one sentence: nothing to think about
        return True

    def stop(self) -> None:
        self._drop_opener()
        self.ahead.stop()
        drawing = self.drawing_first
        if self.judge.asking or self._peek is not None:       # nothing was answered yet: the message stays, unsent
            self.judge.stop()
            self._peek = None
            text, self._judged = self._judged, ""
            self.message_added.emit(self.conversation.add("user", text, status="unsent"))
            self._save()
            self.turn_ended.emit()
            self.busy_changed.emit(False)
        if self._holding is not None:
            self._holding, self._making_room, self._waits = None, False, False
            self._hold_timer.stop()
            self._again_timer.stop()
            self._finish_without_request("stopped")
        if self._search_token is not None:
            self._search_token = None
            self._finish_without_request("stopped")
        if self._request is not None:
            self._request.cancel()
        self.composer.cancel()
        self._end_visual_job()
        if drawing:
            self._finish_without_request("stopped")   # stopped while drawing, before any answer

    def _on_delta(self, request: ChatRequest, chunk: str) -> None:
        if request is not self._request:
            return
        message = self.conversation.find(self._assistant_id)
        if message is not None:
            if not message["content"]:
                self._first_word(message)
            if not message["content"] and (self._reasoned or message.get("thought_lost")):
                now = time.monotonic() - self._thought_t0 if self._reasoned else 0.0
                message["thought_s"] = round(now + message.pop("thought_lost", 0.0), 1)
                self.phase.emit()          # the model finished thinking and starts the answer
            self._stall_timer.stop()
            self._think_timer.stop()
            message["content"] += chunk
            no_answer = self._no_answer(message["content"]) if self._begun and not self._last_try else False
            if no_answer is not False:
                if no_answer:
                    self._think_after_all(message)
                return                     # too short to tell, or no answer at all: not shown or spoken
            if message.get("by") == "cortex":           # small talk streams unguarded: same-length fixes only
                message["content"] = cortex_guard.greetings(message["content"])
            if self._may_request_search() and message["content"].lstrip().startswith("[") and \
                    "[search".startswith(message["content"].lstrip()[:7].lower()):
                return                     # possibly "[search: …]": not shown or spoken
            self.message_updated.emit(message["id"])

    def _no_answer(self, text: str) -> Optional[bool]:
        """Is what a begun reply starts with the model's thinking, or its instructions read out? None: too short to tell."""
        asked = str((self.conversation.find(self._user_id) or {}).get("content") or "")
        found = answer_now.aloud(text), answer_now.recites(text, self._told), answer_now.echoes(text, asked, more=True)
        return True if True in found else None if None in found else False

    def _think_after_all(self, message: dict) -> None:
        """A begun reply turned out to be the model's thinking, or its instructions read out: asked again, and now it may think."""
        log.info("a begun reply was a thought or a recital; asking the usual way this once")
        request, self._request = self._request, None         # (its end finds nobody waiting)
        request.cancel()
        request.release()
        message["content"] = ""
        self._turn_ctx = {**(self._turn_ctx or {}), "thinks": True}
        self._start_request(*self._last_send[:3])

    def _ask_api_again(self, request: ChatRequest, last: tuple, result: dict) -> bool:
        """An API refused: the word about thinking (asked once more without it), or the moment (waited for, twice at most, in
        sight and with Stop). The same model of the same profile, always: another one is the user's choice."""
        ctx = self._turn_ctx if self._turn_ctx is not None else {}
        if result.get("kind") == "bad_request" and request.asked_effort and last[0].label not in self._no_effort:
            log.info("the API refused the field about thinking; asking without it from now on")
            self._no_effort.add(last[0].label)
            self._start_request(*last)
            return True
        wait = remote.patience(result, int(ctx.get("api_tries", 0)))
        if wait is None or self._turn_ctx is None:
            return False
        ctx["api_tries"] = int(ctx.get("api_tries", 0)) + 1
        log.info("the API asks for patience (HTTP %s): once more in %.1f s", result.get("status"), wait)
        self._holding, self._waits = (lambda: self._start_request(*last)), True
        self._again_timer.start(round(wait * 1000))
        self.phase.emit()
        self.busy_changed.emit(True)
        return True

    def _on_finished(self, request: ChatRequest, result: dict) -> None:
        if request is not self._request:
            return
        self._request = None
        self._stall_timer.stop()
        self._think_timer.stop()
        request.release()
        user = self.conversation.find(self._user_id)
        message = self.conversation.find(self._assistant_id)
        fallback = (self._turn_ctx or {}).get("fallback")
        # failed, or broke off mid-reply (an error after some words: "ok" with a warning)
        if message is not None and message.get("by") == "cortex" and fallback is not None \
                and (not result.get("ok") or result.get("warning")) and not result.get("cancelled"):
            log.warning("the Conversational Cortex failed (%s); the reasoning model answers", result.get("error"))
            message.pop("by", None)
            message.update(backend=fallback[0].label, content="")
            if isinstance(message.get("route"), dict):
                message["route"].update(by="model", why="the Cortex failed; the reasoning model answered")
            self._turn_ctx["fallback"] = None
            self.reply_restarted.emit(message["id"])     # the voice cuts what it was saying and starts over
            self.message_updated.emit(message["id"])     # the broken words leave the bubble at once
            self._start_request(*fallback)
            return
        if result.get("reasoning") and not self._reasoned:
            self.thinking.emit(result["reasoning"])     # a reply that was not streamed: its thoughts came at the end too
        if message is not None and result.get("ok") and (result.get("text") or "").strip():
            self._first_word(message)               # a reply that was not streamed: its words came at the end
        self._drop_opener(only=self._assistant_id)  # a line before the reply has no use once the reply is there
        wanted = websearch.requested_query(result.get("text", "")) if result.get("ok") else None
        if wanted:                          # "[search: try again]": the conversation's subject, not those words
            wanted = websearch.followup_query(wanted, self._previous_query() or (user or {}).get("content", ""))
        if wanted and message is not None and self._past is not None and self._past.ours:       # what was said here does not go to the web
            pt = looks_portuguese_text(str((user or {}).get("content") or ""))
            found = self._past.plain
            result["text"] = message["content"] = (("Isto est\u00e1 nas nossas conversas anteriores:\n\n" if pt else "This is what stands in our earlier conversations:\n\n") + found if found else
                                                   "N\u00e3o encontro nada sobre isso nas nossas conversas anteriores." if pt else "I find nothing about that in our earlier conversations.")
            wanted = None
        if wanted and message is not None and self._may_request_search():
            message["content"] = ""
            self._run_search(wanted)        # the model asked to look it up: search, then ask again
            return
        last = self._last_send
        if last is not None and last[0].kind == "api" and message is not None and self._ask_api_again(request, last, result):
            return
        if self._begun and not self._last_try and last is not None and message is not None and result.get("ok") and not result.get("cancelled") and (
                self._no_answer(result.get("text") or "") or answer_now.echoes(result.get("text") or "", str((user or {}).get("content") or ""))
                or answer_now.thinks_inside(answer_now.without_afterthought(result.get("text") or ""))):
            self._turn_ctx = {**(self._turn_ctx or {}), "thinks": True}        # (a reply that was not streamed)
            message["content"] = ""
            self._start_request(*last[:3])
            return
        if self._begun and last is not None and message is not None and (
                result.get("kind") == "bad_request" or result.get("ok") and not (result.get("text") or "").strip()):
            # By chance the model now and then ends a begun reply before its first word (2 of 57, 2026-12-30). Until 0.103 one such
            # moment ended the way until the next start, and every message after it was thought about for seconds.
            ctx = self._turn_ctx if self._turn_ctx is not None else {}
            if result.get("kind") == "bad_request":
                self._plain_begin, self._no_opening = True, self._plain_begin
                log.warning("the server refused a begun reply: %s", str(result.get("error") or "")[:300])
            elif ctx.get("empty"):
                ctx["thinks"], self._empties = True, self._empties + 1
                self._no_opening = self._empties >= EMPTY_TURNS
            ctx["empty"] = ctx.get("empty") or result.get("kind") != "bad_request"
            log.info("a begun reply brought nothing; %s", "asking the usual way until the next start" if self._no_opening else "it may think this once" if ctx.get("thinks") else "once more")
            message["content"] = ""
            self._start_request(*last)
            return
        if self._begun and result.get("ok"):
            self._empties = 0
        if (result.get("ok") and not (result.get("text") or "").strip() and last is not None and last[3] and message is not None
                and ((result.get("reasoning") or "").strip() or last[0].kind == "api")):
            # A reasoning model thought and never wrote the answer: it ran out of tokens ("length"), or it
            # ended its turn after thinking ("stop", seen with a 27B model). Answer again without thinking
            # rather than show an empty reply (once: the retry does not think, so it cannot loop).
            log.info("the model thought but wrote no answer (%s); answering again without thinking",
                     result.get("finish_reason"))
            message["content"] = ""
            message["thinking_cut"] = True
            self._keep_thought(message)
            self._start_request(last[0], last[1], last[2], think=False)
            return
        if message is not None:
            message["elapsed_s"] = result.get("elapsed_s")
            message["first_token_s"] = result.get("first_token_s")
            timings = result.get("timings") or {}
            if isinstance(timings, dict) and timings.get("predicted_per_second"):
                message["tokens_per_s"] = round(float(timings["predicted_per_second"]), 1)
                key = getattr(self.s.runtime, "model_key", "")
                if last is not None and last[0].kind == "local" and key and message.get("by") != "cortex":
                    from .models.fit import upsert      # the measured speed, shown in Models and Overview
                    rows = self.s.config.get("models.speed", []) or []
                    before = next((r.get("prompt_tok_s") for r in rows if isinstance(r, dict) and r.get("key") == key), None)
                    message["read_ahead_s"] = self.ahead.saved_s()
                    self.s.config.set("models.speed", upsert(rows, {      # (a prompt that was mostly kept tells no speed)
                        "key": key, "tok_s": message["tokens_per_s"],
                        "prompt_tok_s": read_speed(timings) or self.ahead.read_speed() or before}))
            usage = result.get("usage") or {}
            if isinstance(usage, dict) and usage.get("completion_tokens"):
                message["completion_tokens"] = usage["completion_tokens"]
            if result.get("ok"):
                message["content"] = answer_now.without_afterthought(result.get("text", "")) if self._begun else result.get("text", "")
                if message.get("by") == "cortex":
                    message["content"] = cortex_guard.greetings(message["content"])
                message["status"] = "ok"
                if claims.claim_spans(message["content"]):
                    log.info("the reply described an imaginary visual; hidden from view, voice and history")
                message["finish_reason"] = result.get("finish_reason")
                if user is not None:
                    user["status"] = "ok"
                if last is not None and last[0].kind == "api" and not message["content"].strip():
                    message.update(status="error", error_kind="empty", content="The API model answered twice without a word. It may have spent all its tokens on thinking: "
                                   "turn the thinking knob down, or raise Max reply tokens in Settings, Reasoning.")
            elif result.get("cancelled"):
                message["content"] = result.get("text", "")
                message["status"] = "stopped"
                if user is not None:
                    user["status"] = "ok"
            else:
                message["content"] = remote.explained(result, last[0].url if last else "") or "The request failed."
                message["status"] = "error"
                message["error_kind"] = result.get("kind", "")
                if user is not None:
                    user["status"] = "failed"
            self.message_updated.emit(message["id"])
            self._remember(user)
            self._remember(message)
            cortex = getattr(self.s, "cortex", None)
            if cortex is not None and isinstance(message.get("route"), dict):
                cortex.last_route = dict(message["route"])     # the Overview's "Now"
        self._save()
        self.busy_changed.emit(False)
        if message is not None:
            self._after_answer(message)
        else:
            self._turn_plan = None

    # -- web search ---------------------------------------------------------------
    def _may_request_search(self) -> bool:
        ctx = self._turn_ctx
        return bool(ctx and not ctx["searched"] and self._turn_search_mode() == "auto")

    def _run_search(self, query: str) -> None:
        ctx = self._turn_ctx
        ctx["searched"] = True
        message = self.conversation.find(self._assistant_id)
        if message is not None:
            message["searching"] = query
            self.message_updated.emit(message["id"])
        token = object()
        self._search_token = token
        cfg = self.s.config
        max_results = int(cfg.get("search.max_results", 5) or 5)
        pages = int(cfg.get("search.fetch_pages", 2) or 0)
        searx = str(cfg.get("search.searx_url", "") or "")
        lang = str(cfg.get("search.language", "en") or "en")
        fn = self.search_fn
        self.searching.emit(query)
        self.busy_changed.emit(True)
        extra = {}
        provider = str(cfg.get("search.provider", "web") or "web")
        try:
            import inspect

            params = inspect.signature(fn).parameters
            if "provider" in params:
                extra["provider"] = provider
            drawing = ctx.get("then_draw")
            if "data" in params and drawing is not None and (drawing[0].web_query or self._data_visual(drawing[0])):
                extra["data"] = True         # a chart of real figures: look for the data file too
                if "known" in params:        # and read first the files that answered this subject before
                    extra["known"] = self._data_sources().recall(query)
        except (TypeError, ValueError):
            pass
        ctx["data_search"] = (bool(extra.get("data")), list(extra.get("known", ())))
        run_in_background(lambda: fn(query, max_results, pages, searx, lang=lang, **extra),
                          lambda found: self._on_search(token, found),
                          lambda err: self._on_search(token, websearch.Search(query, error=f"Web search failed: {err}")))

    def _data_sources(self):
        if self._sources is None:
            from .core.datasources import DataSources

            self._sources = DataSources()
        return self._sources

    def _on_search(self, token: object, found) -> None:
        if token is not self._search_token:
            return                          # stopped, or superseded by a new turn
        self._search_token = None
        self.searching.emit("")
        ctx = self._turn_ctx
        message = self.conversation.find(self._assistant_id)
        if message is None or ctx is None:
            self.busy_changed.emit(False)
            return
        message.pop("searching", None)
        message["sources"] = [{"title": r.title, "url": r.url} for r in found.results]
        if self._opener is not None and found.results:
            self._opener["news"] = ("results", narration.results_material(found))    # the Cortex's next line
        message["query"] = found.query                      # what a follow-up ("try again") searches again
        data_search, known = ctx.get("data_search", (False, []))
        if data_search and found.results:
            try:
                self._data_sources().learn(found.query, found.results, tried=known)
            except OSError:
                log.warning("Could not keep the data sources of this search", exc_info=True)
        if found.results:
            extra = websearch.prompt_block(found)
        else:
            message["search_error"] = found.error
            extra = (f"[The web search for \"{found.query}\" failed: {found.error} Answer from what you know "
                     "and say that you could not check the web.]")
        endpoint = ctx["endpoint"]
        if found.results:
            ctx["found"] = _found_summary(found)        # what the visual pass after the answer may draw from
            ctx["web"] = (page_figures(_found_summary(found, full=True)), _hosts(found))
        then_draw = ctx.pop("then_draw", None)
        if then_draw is not None:
            ctx["prompt"], ctx["query"] = f"{ctx['prompt']}\n\n{extra}", None
            plan, asked, current, assistant = then_draw
            material = _found_summary(found, full=True) if found.results else ""
            hosts = _hosts(found)
            self._draw_first(plan, asked, current, endpoint, assistant, material=material, sources=hosts)
            return                          # the answer follows the visual, with the results in its prompt
        prompt = f"{ctx['prompt']}\n\n{extra}"
        try:
            fit_messages(ctx["system"], self._history(endpoint), prompt, endpoint.context_tokens, ctx["reserve"])
        except ContextTooSmall:             # results too long for this context: snippets only
            found.results = [websearch.Result(r.title, r.url, r.snippet) for r in found.results]
            prompt = f"{ctx['prompt']}\n\n{websearch.prompt_block(found)}"
        self.message_updated.emit(message["id"])
        self._when_taken(lambda: self._ask_big(prompt, ctx["max_tokens"]))

    def _finish_without_request(self, status: str) -> None:
        """End the turn while no model request runs (stopped or failed during a search)."""
        self.searching.emit("")
        user = self.conversation.find(self._user_id)
        message = self.conversation.find(self._assistant_id)
        if message is not None:
            message.pop("searching", None)
            message["status"] = status
            self.message_updated.emit(message["id"])
            self._remember(message)
        if user is not None:
            user["status"] = "ok" if status == "stopped" else "failed"
            self._remember(user)
        self._turn_plan = None
        self._save()
        self.busy_changed.emit(False)

    # -- browser tasks ---------------------------------------------------------
    def _task_goal(self, goal: str) -> str:
        """"try again" in the browser-task box is the last task of this conversation (the agent used to
        search the web for the words "try again"); words after it ("try again, but in bing.com") are added."""
        m = _RETRY.match(goal)
        if not m:
            return goal
        previous = next((t["content"] for t in reversed(self.conversation.messages) if t.get("role") == "task"
                         and t.get("content") and not _RETRY.match(t["content"])), "")
        if not previous:
            return goal
        rest = (m.group("rest") or "").strip(" ,.;:!-")
        return f"{previous.rstrip('. ')}. {rest[0].upper()}{rest[1:]}" if rest else previous

    def propose_browser_task(self, goal: str, start_url: str = "") -> Optional[dict]:
        goal = self._task_goal((goal or "").strip())
        if not goal:
            return None
        from .browser.controller import task_allowed_domains
        from .browser.policy import normalize_url

        start_url = normalize_url(start_url)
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
