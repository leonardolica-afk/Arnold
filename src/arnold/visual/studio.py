"""The studio: visuals made in the background while nobody is waiting for the model.

A long visual (a lesson, an animation) and the richer companions of an answer (``ideas``) are written here, one at a
time, only while the chat is quiet. A new message comes first: the piece in progress is stopped at once and starts
again when the turn is over. A finished piece goes onto the reply it belongs to, wherever the user is by then, and is
announced (``ready``); nothing opens by itself.

The studio knows neither the chat nor the window. It is given four things to work with: ``equip`` (fills in who may write
a piece and returns the endpoint to start with, None while nobody can), ``quiet`` (may it work now?), ``attach`` (puts a
finished visual on its reply) and a chat client. The desk (``desk``) is what gives them. Pieces the user asked for go before the ones Arnold thought of, and are never dropped in silence.
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional

from PySide6.QtCore import QObject, QTimer, Signal

from .composer import Job, VisualComposer

log = logging.getLogger(__name__)

WAITING, WORKING, READY, FAILED = "waiting", "working", "ready", "failed"
QUIET_MS = 1200                 # how long the chat has to be quiet before a piece begins
AGAIN_MS = 4000                 # something waits but may not run yet (a model is loading): look again ...
LOOKS = 15                      # ... this many times; after that it waits to be told (``nudge``)
MOST_WAITING = 8                # pieces Arnold thought of; older ones go first when there are more
TRIES = 3                       # a piece that is interrupted this often starts again only when asked for
KEPT = 24                       # finished pieces the list remembers


@dataclass
class Piece:
    conversation_id: str
    message_id: str
    type_id: str
    question: str
    answer: str = ""
    focus: str = ""
    pt: bool = False
    asked: bool = False                   # the user asked for it (else Arnold thought of it)
    pictures: bool = False                # photographs are to be added once it is there
    panels: Optional[list] = None         # several views at once: [(type, focus)]; None = the one type ("" = the model chooses)
    local: bool = True                    # its reply was written on this computer: so is the visual
    private: bool = False                 # it holds something that no other API may see either
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    state: str = WAITING
    title: str = ""
    visual_id: str = ""
    error: str = ""
    tries: int = 0
    written: int = 0                      # steps, events, rows... so far
    last: str = ""                        # the name of the last one
    since: float = 0.0
    seconds: float = 0.0
    made: dict = field(default_factory=dict)

    @property
    def open(self) -> bool:
        return self.state in (WAITING, WORKING)


class Studio(QObject):
    changed = Signal(str)                 # a message id whose pieces changed ("" = several)
    ready = Signal(str)                   # piece id: finished and on its reply
    failed = Signal(str)                  # piece id: given up (only pieces the user asked for are worth telling)

    def __init__(self, client, equip: Callable[[Piece, Job], object], quiet: Callable[[Piece], bool],
                 attach: Callable[[Piece, list], str], parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._equip, self._quiet, self._attach = equip, quiet, attach
        self.pieces: list[Piece] = []
        self._looks = 0                                  # how often it has looked in vain since the last nudge
        self.enabled = True
        self.composer = VisualComposer(client, self)
        self.composer.what = "studio"
        self.composer.done.connect(self._on_done)
        self.composer.failed.connect(self._on_failed)
        self.composer.skipped.connect(lambda token: self._on_failed(token, "It adds nothing here."))
        self.composer.written.connect(self._on_written)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._begin)

    # -- the list ----------------------------------------------------------------------------------------------------
    def piece(self, piece_id: str) -> Optional[Piece]:
        return next((p for p in self.pieces if p.id == piece_id), None)

    @property
    def working(self) -> Optional[Piece]:
        return next((p for p in self.pieces if p.state == WORKING), None)

    def waiting(self) -> list[Piece]:
        """What is still to do, in the order it will be done."""
        return sorted((p for p in self.pieces if p.state == WAITING), key=lambda p: not p.asked)

    def of_message(self, message_id: str) -> Optional[Piece]:
        """The piece a reply shows as on its way: the one being written, else the next one waiting."""
        mine = [p for p in self.pieces if p.message_id == message_id and p.open]
        return next((p for p in mine if p.state == WORKING), None) or min(mine, key=lambda p: not p.asked, default=None)

    def add(self, pieces: Iterable[Piece]) -> int:
        """Take on more work; False for a form that is already on its way for the same reply."""
        added = 0
        for p in pieces:
            if not self.enabled and not p.asked:
                continue
            if any(q.message_id == p.message_id and q.type_id == p.type_id and q.open for q in self.pieces):
                continue
            self.pieces.append(p)
            added += 1
            self.changed.emit(p.message_id)
        thought = [p for p in self.pieces if p.state == WAITING and not p.asked]
        for p in thought[:max(0, len(thought) - MOST_WAITING)]:
            self._forget(p)
        if added:
            self.nudge()
        return added

    def _forget(self, p: Piece) -> None:
        if p in self.pieces:
            self.pieces.remove(p)
            self.changed.emit(p.message_id)

    def cancel(self, piece_id: str) -> None:
        """The user does not want this one."""
        p = self.piece(piece_id)
        if p is None:
            return
        if p.state == WORKING:
            self.composer.cancel()
        self._forget(p)
        self.nudge()

    def drop(self, conversation_id: str = "", asked: bool = True) -> None:
        """Let go of what is not finished: of a deleted conversation, or everything (``asked=False``: only what Arnold
        thought of)."""
        for p in [p for p in self.pieces if p.open and (not conversation_id or p.conversation_id == conversation_id) and (asked or not p.asked)]:
            if p.state == WORKING:
                self.composer.cancel()
            self._forget(p)

    def set_enabled(self, on: bool) -> None:
        self.enabled = bool(on)
        if not self.enabled:
            self.drop(asked=False)

    # -- when to work ------------------------------------------------------------------------------------------------
    def pause(self) -> None:
        """Somebody needs the model now: stop at once, and take the piece up again later."""
        self._timer.stop()
        p = self.working
        if p is None:
            return
        self.composer.cancel()
        p.state, p.written, p.last = WAITING, 0, ""
        log.info("studio: %s put aside for the chat (try %d)", p.type_id, p.tries)
        if p.tries >= TRIES and not p.asked:
            self._forget(p)
        else:
            self.changed.emit(p.message_id)

    def nudge(self) -> None:
        """Something changed (a turn ended, a model is ready): begin after a quiet moment, if there is work."""
        self._looks = 0
        if self.working is None and self.waiting():
            self._timer.start(QUIET_MS)

    def _begin(self) -> None:
        queue = self.waiting()
        if self.working is not None or not queue:
            return
        p = job = endpoint = None
        for p in queue:                                  # the first that may be written now (each may have its own reasons)
            if self._quiet(p):
                panels = [tuple(q) for q in p.panels] if p.panels else [(p.type_id, p.focus)] if p.type_id else None
                job = Job(p.question, p.answer, p.pt, panels=panels, force=True, settled=not p.asked)
                endpoint = self._equip(p, job)
                if endpoint is not None:
                    break
        if endpoint is None:                             # not yet: the chat, a model that is loading, a browser task
            self._looks += 1
            if self._looks < LOOKS:
                self._timer.start(AGAIN_MS)
            return
        p.state, p.since, p.tries = WORKING, time.monotonic(), p.tries + 1
        log.info("studio: writing a %s", p.type_id or "visual")
        self.changed.emit(p.message_id)
        self.composer.run(p.id, endpoint, job)

    # -- what comes back ---------------------------------------------------------------------------------------------
    def _on_written(self, token: str, count: int, last: str) -> None:
        p = self.piece(token)
        if p is not None and p.state == WORKING:
            p.written, p.last = count, last
            self.changed.emit(p.message_id)

    def _on_done(self, token: str, spec: dict) -> None:
        p = self.piece(token)
        if p is None or p.state != WORKING:
            return
        p.seconds, p.made = round(time.monotonic() - p.since, 1), self.composer.made(spec)
        p.title = str(spec.get("title", ""))
        try:
            p.visual_id = self._attach(p, [(s, self.composer.made(s)) for s in (spec, *self.composer.rest)]) or ""
        except Exception:  # noqa: BLE001 - one bad piece must not stop the others
            log.exception("studio: a finished visual could not be put on its reply")
            p.visual_id = ""
        if not p.visual_id:                              # its reply is gone, or full
            self._forget(p)
        else:
            p.state = READY
            self._trim()
            self.changed.emit(p.message_id)
            self.ready.emit(p.id)
        self.nudge()

    def _on_failed(self, token: str, reason: str) -> None:
        p = self.piece(token)
        if p is None or p.state != WORKING:
            return
        log.info("studio: no %s after all (%s)", p.type_id, reason)
        p.state, p.error = FAILED, reason
        self.changed.emit(p.message_id)
        if p.asked:
            self.failed.emit(p.id)
        else:
            self._forget(p)                              # nobody asked, so nobody needs to hear that it did not work
        self.nudge()

    def _trim(self) -> None:
        done = [p for p in self.pieces if not p.open]
        for p in done[:max(0, len(done) - KEPT)]:
            self.pieces.remove(p)
