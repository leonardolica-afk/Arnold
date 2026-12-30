"""The visual desk: where the chat, the models and the studio meet.

* **Who writes a visual.** ``equip`` gives a composer job its hands (``router.Hands``): the model that answers, the
  small model when it is loaded, and the API profile the user named for demanding visuals. That profile gets nothing
  when the question, the answer or the view on screen holds something from the vault or from what Arnold remembers
  about the user, and it never sees the user's name. It is an explicit choice in Settings; nothing here reaches an API
  because a local model is missing.
* **What is made while nobody waits.** After a reply the desk asks ``ideas`` for one or two richer visuals and gives
  them to the ``Studio``; a visual the user asked for "in the background", or one a new message interrupted, goes
  there too. The studio pauses the moment a turn begins and goes on when the chat, the voice and the browser are quiet.
* **Where it goes.** A finished visual joins the reply it belongs to, in whichever conversation that is. One the user
  asked for opens when its reply is still the latest; one Arnold thought of only waits under its reply (``new``).
"""
from __future__ import annotations

import logging
import re
from typing import Optional

from PySide6.QtCore import QObject, Signal

from ..llm.endpoints import EndpointUnavailable, of_profile, resolve
from . import ideas, planner, records, router, sets
from .composer import Job
from .spec import VisualError, checked_proposal
from .studio import WORKING, Piece, Studio

log = logging.getLogger(__name__)

SLOW_TOK_S = 4.0                          # a model slower than this prepares one visual per reply, not two
_READY = re.compile(r"\b(ready|done|finished|still|yet|progress|status|how long|how far|where(?:'s| is)|background|preparing|making|"
                    r"pront[oa]|acab\w+|termin\w+|ainda|j[aá]|andamento|cad[eê]|onde est[aá]|segundo plano|preparando|fazendo)\b", re.I)
_VISUAL = re.compile(r"\b(visuals?|diagrams?|charts?|lessons?|animations?|pictures?|drawings?|graphs?|simulations?|that one|it|"
                     r"visua(?:l|is)|diagramas?|gr[aá]ficos?|li[cç][aã]o|li[cç][oõ]es|anima[cç](?:[aã]o|[oõ]es)|desenhos?|isso|ele|ela)\b", re.I)


def kind_words(type_id: str) -> str:
    """"lesson", "mind map", "3D scene": a catalogue type in the middle of a sentence."""
    return {"space": "3D scene", "model": "3D model", "motion": "animation", "math": "worked derivation", "dynamics": "simulation",
            "sheet": "table of figures", "lab": "simulation", "": "visual"}.get(type_id, type_id.replace("_", " "))


def shown_types(message: Optional[dict]) -> set[str]:
    """The catalogue types a reply shows already, views of its sets included."""
    found: set[str] = set()
    for record in records.of(message):
        for view in sets.views(record["spec"]):
            found |= {t for t in (planner.type_of(view), view.get("kind"), view.get("scene"), view.get("sim")) if isinstance(t, str)}
    return found


class VisualDesk(QObject):
    changed = Signal(str)                      # a message id whose background work changed ("" = several)
    finished = Signal(str, str, str, str, bool)   # conversation, message, visual, title, the user had asked for it
    gave_up = Signal(str, str, str)            # conversation, message, reason: one the user had asked for

    def __init__(self, chat, parent: Optional[QObject] = None) -> None:
        super().__init__(parent or chat)
        self.chat, self.s = chat, chat.s
        self._heard: Optional[tuple] = None    # (conversation, message, question, answered here?) of the last reply
        self.studio = Studio(chat.client, self._equip_piece, self.quiet, self._attach, self)
        self.studio.enabled = self._cfg("visual.studio", True)
        self.studio.changed.connect(self.changed)
        self.studio.ready.connect(self._on_ready)
        self.studio.failed.connect(self._on_failed)
        chat.busy_changed.connect(lambda busy: self.begin_turn() if busy else self.settle())
        chat.turn_ended.connect(self.settle)
        chat.visual_busy.connect(lambda busy: None if busy else self.settle())
        chat.composer.skipped.connect(lambda _t: self.settle())      # (a reply that needed no visual says nothing else)
        subscribe = getattr(self.s.config, "subscribe", None)
        if subscribe is not None:
            subscribe(self._on_config)
        for name in ("ready", "stopped"):
            signal = getattr(getattr(self.s, "runtime", None), name, None)
            if hasattr(signal, "connect"):
                signal.connect(self.settle if name == "ready" else lambda *_: self.studio.pause())

    def _cfg(self, key: str, default):
        value = self.s.config.get(key, default)
        return default if value is None else value

    def _on_config(self, key: str) -> None:
        if key in ("visual.studio", "visual.mode"):
            self.studio.set_enabled(bool(self._cfg("visual.studio", True)) and self.chat.visual_mode != "off")

    # -- who writes -------------------------------------------------------------------------------------------------
    def equip(self, job: Job, endpoint, asked: bool = True, private: bool = False) -> Job:
        """Give a job its hands. ``asked``: the user waits for it, or asked for it (else the API profile for demanding
        visuals is used only when the user allowed it for background work). ``private``: known to stay here."""
        small = self.chat._cortex_endpoint() if self._cfg("visual.small_model", True) else None
        if small is not None and small.url == endpoint.url:
            small = None
        private = private or bool(job.notes) and not self._shares_notes()
        frontier = self._frontier(endpoint, job.question, job.answer or "", job.screen or "") \
            if not private and (asked or self._cfg("visual.studio_api", False)) else None
        job.hands = router.Hands(endpoint, small, frontier)
        if frontier is not None and frontier.is_remote:      # (the answering model needs the name no more than the API does)
            names = [str((self.s.brain.get("user") or {}).get("name") or "")]
            job.question, job.answer = router.without_names(job.question, names), router.without_names(job.answer or "", names)
            job.screen, job.notes = router.without_names(job.screen or "", names), router.without_names(job.notes, names)
        return job

    def _shares_notes(self) -> bool:
        """May an online model be given what stands in the owner's notes? The same two switches as for a reply (``knowledge.turn``)."""
        return bool(self._cfg("privacy.share_profile_with_api", False)) and bool(self._cfg("knowledge.share_with_api", False))

    def told_from_notes(self, conv, message_id: str) -> bool:
        """Does a visual of this reply hold what an online model must not see? The reply was given the owner's notes, or the one
        before it was, which it may go on with; or it was made of earlier conversations. (Until 0.98 only the vault and the memories
        were kept back.)"""
        kept = [key for key, shared in (("knowledge", self._shares_notes()), ("past", bool(self._cfg("memory.past_api", False)))) if not shared]
        if not kept or conv is None:
            return False
        replies = [m for m in conv.messages if m.get("role") == "assistant"]
        at = next((i for i, m in enumerate(replies) if m.get("id") == message_id), len(replies) - 1)
        return any(m.get(key) for key in kept for m in replies[max(0, at - 1):at + 1])

    def frontier_profile(self) -> Optional[dict]:
        """The API profile named for demanding visuals, None when there is none."""
        wanted = str(self._cfg("visual.frontier_profile", ""))
        return self.s.config.api_profile(wanted) if wanted else None

    def _frontier(self, endpoint, *texts: str):
        profile = self.frontier_profile()
        if profile is None or profile.get("id") == getattr(endpoint, "profile_id", ""):
            return None
        try:
            found = of_profile(profile, self.s.credentials)
        except EndpointUnavailable as exc:
            log.info("the profile for demanding visuals cannot be used: %s", exc.message)
            return None
        if found.is_remote and self._private(*texts):
            log.info("this visual is written on this computer: its text holds something private")
            return None
        return found

    def _secrets(self) -> Optional[list[str]]:
        """What must not reach an API with a visual: the open vault's values, and what Arnold remembers about the user
        (unless Settings shares the profile and the memories with APIs)."""
        out: list[str] = []
        vault = getattr(self.s, "vault", None)
        try:
            if vault is not None and vault.unlocked:
                out += [line.partition(": ")[2] or line for line in vault.profile_lines()]
            if not self._cfg("privacy.share_profile_with_api", False):
                out += [str(n) for n in (self.s.brain.get("user") or {}).get("notes") or []]
                memory = getattr(self.s, "memory", None)
                if memory is not None:
                    out += [str(m["text"]) for m in memory.memories(("accepted",), 300)]
        except Exception:  # noqa: BLE001 - what cannot be checked is not sent
            log.exception("could not read what must stay private")
            return None
        return out

    def _private(self, *texts: str) -> bool:
        secrets = self._secrets()
        return secrets is None or router.private(" \n".join(t for t in texts if t), secrets)

    # -- a turn begins and ends ---------------------------------------------------------------------------------------
    def begin_turn(self) -> None:
        self.studio.pause()

    def heard(self, message: dict, question: str, endpoint) -> None:
        """A reply is complete. Its visuals may still be on their way: ``settle`` looks at it once they are there."""
        self._heard = (self.chat.conversation.id, message["id"], question, not getattr(endpoint, "is_remote", False))

    def settle(self) -> None:
        """The chat may be quiet now: think of something to prepare for the last reply, and let the studio go on."""
        if self.chat.busy or self.chat.composer.busy:
            return
        heard, self._heard = self._heard, None
        if heard is not None:
            self._offer(*heard)
        self.studio.nudge()

    def _offer(self, conversation_id: str, message_id: str, question: str, here: bool) -> None:
        """One or two richer visuals of what was just explained, if the subject deserves them."""
        if not self.studio.enabled or self.chat.visual_mode != "auto" or conversation_id != self.chat.conversation.id:
            return
        if not here and not self._cfg("visual.studio_api", False):
            return                                         # an API bills every request: only when the user allowed it
        governor = getattr(self.s, "governor", None)
        if governor is not None and governor.level.id == "background":
            return                                         # the computer comes first: only what was asked for
        message = self.chat.conversation.find(message_id)
        if message is None or message.get("status") != "ok" or message.get("by") == "cortex":
            return
        shown = shown_types(message)
        answer = str(message.get("content") or "")
        slow = isinstance(message.get("tokens_per_s"), (int, float)) and message["tokens_per_s"] < SLOW_TOK_S
        limit = ideas.MOST - (1 if slow else 0) - (1 if shown & {"lab", "lesson", "motion", "space", "dynamics"} else 0)
        from .data import looks_portuguese

        for idea in ideas.ideas(question, answer, shown, limit):
            self.studio.add([Piece(conversation_id, message_id, idea.type_id, question, answer, idea.focus, looks_portuguese(question),
                                   local=here, private=self._private(question, answer) or self.told_from_notes(self.chat.conversation, message_id))])

    # -- work the user asked for ---------------------------------------------------------------------------------------
    def ask(self, conversation_id: str, message_id: str, question: str, answer: str, panels: Optional[list], endpoint,
            pictures: bool = False) -> bool:
        """Prepare this for a reply in the background. ``panels``: [(type, focus)], None = the model chooses the form."""
        from .data import looks_portuguese

        panels = [tuple(p) for p in panels or ()]
        type_id, focus = panels[0] if panels else ("", "")
        return bool(self.studio.add([Piece(
            conversation_id, message_id, type_id, question, answer, str(focus), looks_portuguese(question), asked=True, pictures=pictures,
            panels=panels if len(panels) > 1 else None, local=not getattr(endpoint, "is_remote", False),
            private=self._private(question, answer) or self.told_from_notes(self._conversation(conversation_id), message_id))]))

    def _conversation(self, conversation_id: str):
        chat = self.chat
        return chat.conversation if conversation_id == chat.conversation.id else chat.store.load(conversation_id)

    def keep(self, work: Optional[dict], job: Optional[Job]) -> bool:
        """A visual being drawn after its reply is in the way of a new message: it is finished in the background
        instead of being lost. Only new visuals the reply promised or the user asked for."""
        plan = (work or {}).get("plan")
        if job is None or plan is None or work.get("first") or job.revise or job.base or job.illustrative \
                or not (plan.action == "pass" or work.get("promised")):
            return False
        return self.ask(work["conversation_id"], work["message_id"], job.question, job.answer or "", job.panels,
                        job.hands.big if job.hands is not None else None, bool(plan.pictures))

    def of_message(self, message_id: str) -> Optional[Piece]:
        return self.studio.of_message(message_id)

    def cancel(self, piece_id: str) -> None:
        self.studio.cancel(piece_id)

    def forget(self, conversation_id: str) -> None:
        """A conversation was deleted."""
        if self._heard is not None and self._heard[0] == conversation_id:
            self._heard = None
        self.studio.drop(conversation_id)

    def note(self, text: str) -> str:
        """For the model, when the user asks after something that is being prepared."""
        mine = [p for p in self.studio.pieces if p.open and p.conversation_id == self.chat.conversation.id]
        if not mine or not (_READY.search(text or "") and _VISUAL.search(text or "")):
            return ""
        parts = []
        for p in mine[:3]:
            state = (f"being written now, {p.written} parts so far" if p.written else "being written now") if p.state == WORKING \
                else "waiting until the model is free"
            parts.append(f"a {kind_words(p.type_id)} about \"{p.question[:80]}\" ({state})")
        return planner.note("In the background Arnold is preparing: " + "; ".join(parts) + ". Each appears as a card under its reply when "
                            "it is ready. If the user asks about it, say so in a sentence; do not describe what it will show.")

    # -- what the studio needs -----------------------------------------------------------------------------------------
    def quiet(self, piece: Optional[Piece] = None) -> bool:
        """May the studio use a model now?"""
        s, asked = self.s, piece is not None and piece.asked
        if self.chat.busy or self.chat.composer.busy or self.chat._illustrating:
            return False
        if getattr(getattr(s, "browser", None), "running_task", "") or getattr(getattr(s, "bench", None), "running", False):
            return False
        if asked:
            return True
        utterance = getattr(getattr(s, "speech", None), "utterance", None)
        if utterance is not None and not utterance.finished:
            return False                                   # the voice and what it moves on the screen come first
        return not getattr(getattr(s, "governor", None), "covered", False)      # a game or a film fills the screen

    def _equip_piece(self, piece: Piece, job: Job):
        """The endpoint that writes a piece, with the job's hands filled in; None while nobody can."""
        try:
            endpoint = resolve(self.s.config, self.s.credentials, self.s.runtime)
        except EndpointUnavailable:
            return None
        if endpoint.is_remote and (piece.local or not (piece.asked or self._cfg("visual.studio_api", False))):
            return None                                    # what was said to a local model is not sent to an API later
        self.equip(job, endpoint, piece.asked, piece.private)
        return endpoint

    def _attach(self, piece: Piece, visuals: list) -> str:
        """Put a finished visual (``[(spec, who made it)]``, more than one when some need a stage of their own) on its reply,
        wherever that conversation is now. Returns its id ("" = no place)."""
        chat = self.chat
        current = piece.conversation_id == chat.conversation.id
        conv = chat.conversation if current else chat.store.load(piece.conversation_id)
        message = conv.find(piece.message_id) if conv is not None else None
        if message is None:
            return ""
        first = not records.of(message)
        added = []
        for spec, made in visuals:
            try:
                record = records.new(checked_proposal(spec), "model")
            except VisualError as exc:
                log.warning("a prepared visual did not validate: %s", exc)
                continue
            record.update(new=True, **({"made": made} if made else {}))
            if records.add(message, record):
                added.append(record["id"])
        if not added:
            return ""
        chat.store.save(conv)
        if current:
            chat.message_updated.emit(piece.message_id)
            latest = next((m["id"] for m in reversed(conv.messages) if m.get("role") == "assistant"), "") == piece.message_id
            opens = piece.asked and latest and not chat.busy       # the user is still at this reply, and asked for it
            if opens and first:
                chat.visual_ready.emit(conv.id, piece.message_id, False)
            for visual_id in added[1:] if opens and first else added:
                (chat.visual_more if opens else chat.visual_waiting).emit(conv.id, piece.message_id, visual_id)
            if piece.pictures:
                chat._illustrate(conv.id, piece.message_id, added[0], asked=True)
        return added[0]

    def _on_ready(self, piece_id: str) -> None:
        p = self.studio.piece(piece_id)
        if p is not None:
            self.finished.emit(p.conversation_id, p.message_id, p.visual_id, p.title, p.asked)

    def _on_failed(self, piece_id: str) -> None:
        p = self.studio.piece(piece_id)
        if p is not None:
            self.gave_up.emit(p.conversation_id, p.message_id, p.error)
