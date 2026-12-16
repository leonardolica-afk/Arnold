"""VisualController: the one place that connects visual answers to chat, stage and voice.

* Opens a message's validated visual on the stage (when it arrives for an explicit request, from
  the chat's "Show visual" chip, or an older ```diagram block), re-validating stored data and
  never re-querying a model; closes it when the conversation changes.
* Keeps a small context record of the visual on screen: its owner (conversation, message,
  visual id and revision, host revision), the last explicit selection and the latest slider
  values. Page events are accepted only for the current host revision and verified against
  that spec (``VisualHost``); clicks update the page's own readout and this record, nothing else.
* ``submit(text, via)`` is the single way user turns are sent (typed and spoken). When a visual
  is on screen and the message refers to it ("what happens at this step?", "as bars", "speed
  1.15"), a fresh snapshot is queried first (bounded wait; discarded on timeout or owner
  change) and passed to ``ChatSession.send`` as the visual context.
* Highlights: the item a follow-up asked about is focused as its answer starts; while a reply
  about the visual is spoken, items are focused as the voice reaches the words that name them
  (``SpeechDirector.heard_until``: real playback, no invented timing). Without speech only the
  explicit focus is shown; keyboard ‹ › on the page always works.
"""
from __future__ import annotations

import logging
import re
from typing import Optional

from PySide6.QtCore import QObject, QTimer

from ..visual import intent
from ..visual.spec import VisualError, checked_proposal, from_legacy_diagram
from ..visual.spec import _items as spec_items
from . import mdlite

# Short follow-ups that change the visual on screen: another chart type, globe/map, a parameter.
VISUAL_EDIT = re.compile(
    r"\b(?:as|into|to|em|como|num|numa)\s+(?:a\s+|an\s+|um\s+|uma\s+)?(?:pie|donut|doughnut|bars?|line|area|"
    r"treemap|funnel|radar|scatter|heat ?map|stacked|grouped|horizontal|polar|waterfall|pareto|pizza|rosca|barras|"
    r"linha|[aá]rea|funil)\b|\b(?:flat|2d|3d) (?:map|view|globe)\b|\bmapa plano\b|\bglobo\b|"
    r"\b(?:set|change|make|increase|decrease|mude|aumente|diminua|coloque)\b.{0,30}\b(?:wavelength|separation|"
    r"slits?|length|gravity|damping|angle|speed|frequency|phase|harmonics|mass|stiffness|amplitude|comprimento|"
    r"gravidade|[aâ]ngulo|velocidade|frequ[eê]ncia|fase|harm[oô]nicos|massa|rigidez)\b", re.I)

log = logging.getLogger(__name__)
SNAPSHOT_TIMEOUT_MS = 400


class VisualController(QObject):
    def __init__(self, services, stage, chat_page, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.s = services
        self.chat = services.chat
        self.stage = stage
        self.page = chat_page
        self.director = getattr(services, "speech", None)
        self.context: Optional[dict] = None          # the visual on screen + selection + live values
        self._host = None
        self._waiting: Optional[dict] = None         # a submit waiting for its snapshot
        self._cues: list = []                         # [(offset, item id)] for the reply being spoken
        self._cue_message = ""
        self._cue_owner: Optional[tuple] = None
        self._cue_timer = QTimer(self)
        self._cue_timer.setInterval(60)
        self._cue_timer.timeout.connect(self._advance_cues)
        self.chat.visual_ready.connect(self._on_visual_ready)
        self.chat.conversation_changed.connect(self._on_conversation_changed)
        self.chat.message_added.connect(self._on_message_added)
        stage.graphic_shown.connect(self._on_shown)
        stage.graphic_closed.connect(self._on_closed)
        if self.director is not None:
            self.director.submit = self.submit
            self.director.speech_started.connect(lambda *_: self._start_cues())

    # -- opening ------------------------------------------------------------------------------
    def owner_of(self, message: dict) -> Optional[tuple[dict, dict]]:
        record = message.get("visual")
        if isinstance(record, dict):
            try:
                spec = checked_proposal(record.get("spec"))
            except VisualError as exc:
                log.warning("stored visual of %s rejected: %s", message.get("id"), exc)
                return None
            return spec, {"conversation_id": self.chat.conversation.id, "message_id": message["id"],
                          "visual_id": record.get("id"), "rev": record.get("rev")}
        found = mdlite.extract_diagrams(message.get("content", "")) if message.get("role") == "assistant" else []
        if found:
            try:
                spec = from_legacy_diagram(found[-1])
            except VisualError:
                return None
            return spec, {"conversation_id": self.chat.conversation.id, "message_id": message["id"],
                          "visual_id": "legacy", "rev": 1}
        return None

    def open_message(self, message_id: str) -> bool:
        message = self.chat.conversation.find(message_id)
        found = self.owner_of(message) if message is not None else None
        if found is None:
            return False
        spec, owner = found
        return self.stage.show_visual(spec, owner)

    def offer_reply(self, message: dict) -> bool:
        """A finished reply with an older ```diagram block (models that still write one): an
        automatic offer, so never with visuals off and never over what is on screen; the chip
        keeps it available."""
        if self.chat.visual_mode == "off" or message.get("status", "ok") != "ok":
            return False
        if isinstance(message.get("visual"), dict) or self.stage.graphic_visible or self.stage.preparing:
            return False
        return self.open_message(message["id"])

    def _on_visual_ready(self, conversation_id: str, message_id: str, open_now: bool) -> None:
        if conversation_id != self.chat.conversation.id:
            return
        auto = not open_now
        if auto and (self.stage.graphic_visible or self.stage.preparing):
            return                                    # never cover the user's current visual; the chip offers it
        self.open_message(message_id)

    def _on_conversation_changed(self) -> None:
        if self.stage.graphic_visible or self.stage.preparing:
            owner = self.stage.owner or {}
            if owner.get("conversation_id") != self.chat.conversation.id:
                self.stage.close_graphic()
        self._stop_cues()

    # -- what the page reports ----------------------------------------------------------------
    def _bind_host(self) -> None:
        host = self.stage.host
        if host is None or host is self._host:
            return
        self._host = host
        host.selected.connect(self._on_selected)
        host.changed.connect(self._on_changed)
        host.snapshot_ready.connect(self._on_snapshot)

    def _on_shown(self, owner: dict) -> None:
        self._bind_host()
        spec = owner["spec"]
        self.context = {k: owner.get(k) for k in ("conversation_id", "message_id", "visual_id", "rev",
                                                  "host_revision")}
        self.context.update(spec=spec, selected=None, speed=spec.get("speed"), gravity=spec.get("gravity"))

    def _on_closed(self) -> None:
        self.context = None
        self._stop_cues()

    def _current(self, revision: int) -> bool:
        return self.context is not None and self.context.get("host_revision") == revision

    def _on_selected(self, revision: int, item: str) -> None:
        if self._current(revision):
            self.context["selected"] = item           # the page already shows its readout; no model call

    def _on_changed(self, revision: int, values: dict) -> None:
        if self._current(revision):
            self.context.update(speed=values["speed"], gravity=values["gravity"])

    # -- sending ------------------------------------------------------------------------------
    def refers_to_visual(self, text: str) -> bool:
        it = intent.read(text)
        return bool(it.deictic or it.style or it.speed is not None or it.gravity is not None or it.keep
                    or it.graph_edit or VISUAL_EDIT.search(text or ""))

    def submit(self, text: str, via: str = "") -> bool:
        text = (text or "").strip()
        if not text or self.chat.busy or self._waiting is not None:
            return False
        ctx = self.context
        if (ctx is None or not self.stage.graphic_visible or ctx.get("conversation_id") != self.chat.conversation.id
                or not self.refers_to_visual(text)):
            return self.chat.send(text, via=via)
        req = self.stage.host.request_snapshot(SNAPSHOT_TIMEOUT_MS) if self.stage.host is not None else 0
        if not req:
            return self.chat.send(text, via=via, visual=self._payload(selected=None, live=False))
        timer = QTimer(self)
        timer.setSingleShot(True)
        self._waiting = {"req": req, "text": text, "via": via, "timer": timer,
                         "owner": ctx.get("host_revision")}
        timer.timeout.connect(lambda r=req: self._snapshot_timeout(r))
        timer.start(SNAPSHOT_TIMEOUT_MS + 50)
        return True

    def _payload(self, selected: Optional[str], live: bool, speed=None, gravity=None) -> dict:
        ctx = self.context or {}
        return {"conversation_id": ctx.get("conversation_id"), "message_id": ctx.get("message_id"),
                "visual_id": ctx.get("visual_id"), "rev": ctx.get("rev"), "selected": selected,
                "speed": speed if live else None, "gravity": gravity if live else None}

    def _on_snapshot(self, req: int, snap: dict) -> None:
        w = self._waiting
        if w is None or w["req"] != req:
            return
        self._waiting = None
        w["timer"].stop()
        if self.context is None or snap.get("revision") != w["owner"] or self.context.get("host_revision") != w["owner"]:
            self.chat.send(w["text"], via=w["via"])   # the visual changed meanwhile: no stale context
            return
        self.context["selected"] = snap.get("selected")
        if snap.get("speed") is not None:
            self.context.update(speed=snap["speed"], gravity=snap["gravity"])
        self.chat.send(w["text"], via=w["via"], visual=self._payload(
            snap.get("selected"), True, snap.get("speed"), snap.get("gravity")))

    def _snapshot_timeout(self, req: int) -> None:
        w = self._waiting
        if w is None or w["req"] != req:
            return
        self._waiting = None
        log.info("visual snapshot timed out; sending without the selection")
        self.chat.send(w["text"], via=w["via"], visual=self._payload(selected=None, live=False))

    # -- highlights -----------------------------------------------------------------------------
    def _on_message_added(self, message: dict) -> None:
        if message.get("role") != "assistant":
            return
        focus = message.get("visual_focus")
        if isinstance(focus, dict) and self.context is not None and \
                focus.get("message_id") == self.context.get("message_id") and focus.get("rev") == self.context.get("rev"):
            if self.stage.host is not None:
                self.stage.host.focus_item(focus.get("item", ""))
        self._prepare_cues(message)

    def _labels(self, spec: dict) -> list[tuple[str, str]]:
        """(words to listen for, item id) for voice cues: when Arnold says an item's name, it lights up."""
        kind = spec.get("kind")
        if kind == "orbit":
            return [("satellite", "satellite"), ("satélite", "satellite"), ("planet", "planet"),
                    ("central body", "planet"), ("gravity", "planet"), ("gravidade", "planet"),
                    ("orbit path", "path"), ("trajetória", "path")]
        out = []
        for item_id, label, _ in spec_items(spec):
            label = label.split(" · ")[-1].strip() if kind in ("timeline", "board") else label.strip()
            if len(label) >= 2 and not label.isdigit():
                out.append((label, item_id))
        return out

    def _prepare_cues(self, message: dict) -> None:
        """Arm cues for a reply that talks about the visual on screen (or that brings its own)."""
        self._cue_message = message["id"]
        self._cues = []
        self._cue_owner = None

    def _start_cues(self) -> None:
        if self._cue_message and self.director is not None:
            self._cue_timer.start()

    def _stop_cues(self) -> None:
        self._cue_timer.stop()
        self._cues = []
        self._cue_message = ""

    def _advance_cues(self) -> None:
        d = self.director
        if d is None or d.utterance is None or d.utterance.finished or d.utterance.message_id != self._cue_message:
            self._cue_timer.stop()
            return
        if self.context is None or self.stage.host is None:
            return
        owner = (self.context.get("message_id"), self.context.get("rev"))
        message = self.chat.conversation.find(self._cue_message)
        if message is None:
            return
        if owner != self._cue_owner:                  # (re)build for the visual now on screen
            self._cue_owner = owner
            content = message.get("content", "")
            cues = []
            for label, item in self._labels(self.context["spec"]):
                m = re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", content, re.I)
                if m:
                    cues.append((m.start(), item))
            self._cues = sorted(cues)
        heard = d.heard_until(self._cue_message)
        if heard is None:
            return
        fired = None
        while self._cues and self._cues[0][0] <= heard:
            fired = self._cues.pop(0)[1]
        if fired is not None:
            self.stage.host.focus_item(fired)
