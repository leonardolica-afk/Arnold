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
* The visuals move with the words: a set of views opens one view at a time for the reply being
  spoken, and each part of the reply brings its view to the front and sets its simulation (the
  beats: written with a guided tour, else read from the answer as it grows, ``visual.tours``),
  until the user turns a page or switches to all views. Without a voice a guided tour goes on at a
  calm reading pace, once; anything else shows all its views side by side.
* History: the page's ‹ n / N › moves between the visuals of this conversation's replies, every one of
  them when a reply carries several. A visual that joins a reply later (``visual_more``) never covers what
  the user is looking at: the counter grows and its card in the chat shows it is there.
"""
from __future__ import annotations

import logging
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

from ..visual import intent, labs, planner, records, sets, story, tours
from ..visual.spec import VisualError, checked_proposal, from_legacy_diagram
from ..visual.spec import _items as spec_items
from . import mdlite, motion

log = logging.getLogger(__name__)
SNAPSHOT_TIMEOUT_MS = 400


class VisualController(QObject):
    screen_changed = Signal(str, str, int)            # message id, visual id, board view; empty: nothing is shown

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
        self._story: Optional[dict] = None            # the part of the reply the stage is at (_start_story)
        self._fresh = ""                              # the reply whose visual has just arrived: its tour may be told
        self._hands_off: Optional[tuple] = None       # (message, visual) whose pages the user has taken
        self._story_timer = QTimer(self)
        self._story_timer.setInterval(120)
        self._story_timer.timeout.connect(self._advance_story)
        self._opening = ""                            # the message whose visual was last asked of the stage
        self._panel = -1                              # the board panel asked for with it (-1: as the board opens)
        self.chat.visual_ready.connect(self._on_visual_ready)
        self.chat.visual_more.connect(self._on_visual_more)
        self.chat.visual_waiting.connect(self._on_visual_waiting)
        self.chat.visual_busy.connect(self._on_drawing)
        self.chat.conversation_changed.connect(self._on_conversation_changed)
        self.chat.message_added.connect(self._on_message_added)
        stage.graphic_shown.connect(self._on_shown)
        stage.graphic_closed.connect(self._on_closed)
        stage.graphic_failed.connect(self._on_failed)
        self.chat.on_stage = self.visible_spec
        if hasattr(chat_page, "set_on_screen"):
            self.screen_changed.connect(chat_page.set_on_screen)
        if self.director is not None:
            self.director.submit = self.submit
            self.director.speech_started.connect(lambda *_: self._on_speech_started())

    # -- opening ------------------------------------------------------------------------------
    def owner_of(self, message: dict, visual_id: str = "") -> Optional[tuple[dict, dict]]:
        found = records.of(message)
        record = next((r for r in found if r.get("id") == visual_id), found[0] if found else message.get("visual"))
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

    def open_message(self, message_id: str, visual_id: str = "", panel: int = -1) -> bool:
        """Show a reply's visual on the stage (its main one, or the one named); ``panel``: a board opens on it."""
        message = self.chat.conversation.find(message_id)
        found = self.owner_of(message, visual_id) if message is not None else None
        if found is None:
            return False
        spec, owner = found
        self._opening = message_id
        self.chat.seen(message_id, owner["visual_id"])
        board = spec.get("kind") == "board"
        self._panel = panel if board and 0 <= panel < len(spec.get("panels", [])) else -1
        if self._panel >= 0 and self.context is not None and self.stage.graphic_visible and \
                all(self.context.get(k) == owner[k] for k in ("message_id", "visual_id", "rev")):
            return self._show_panel()                 # it is there already: only turn to the panel
        return self.stage.show_visual(spec, owner, story=board and (self._panel >= 0 or self._is_told(owner)))

    def _show_panel(self) -> bool:
        panel, self._panel = self._panel, -1
        self._stop_story()
        shown = self.stage.host is not None and self.stage.host.show_panel(panel)
        if shown:
            self._say_screen(panel)
        return shown

    def _say_screen(self, panel: int = -1) -> None:
        """Tell the transcript which visual is on the stage (its card is lit)."""
        c = self.context or {}
        self.screen_changed.emit(c.get("message_id") or "", c.get("visual_id") or "", panel)

    def on_screen(self) -> tuple[str, str]:
        """(message id, visual id) of the visual on the stage, or two empty strings."""
        c = self.context if self.stage.graphic_visible else None
        return (c.get("message_id") or "", c.get("visual_id") or "") if c else ("", "")

    def visible_spec(self) -> Optional[dict]:
        """The visual the user can see just now (its spec), for the chat's note to the model."""
        return self.context.get("spec") if self.context is not None and self.stage.graphic_visible else None

    def _beats_of(self, owner: dict) -> list:
        """The beats written with a reply's visual (a guided tour has them), as far as they fit it."""
        message = self.chat.conversation.find(owner.get("message_id") or "")
        record = records.find(message, owner.get("visual_id") or "")
        if record is None or not record.get("beats"):
            return []
        return tours.checked_beats(record["beats"], record["spec"])

    def _is_told(self, owner: dict) -> bool:
        """Do the words lead the stage through this visual now? (its reply is being spoken, or it is a tour that has
        just arrived and is read)"""
        if self._hands_off == (owner.get("message_id"), owner.get("visual_id")):
            return False
        return self._being_spoken(owner.get("message_id") or "") or (self._fresh == owner.get("message_id") and bool(self._beats_of(owner)))

    def _being_spoken(self, message_id: str) -> bool:
        d = self.director
        u = getattr(d, "utterance", None) if d is not None else None
        return u is not None and not u.finished and u.message_id == message_id

    def offer_reply(self, message: dict) -> bool:
        """A finished reply with an older ```diagram block (models that still write one): an
        automatic offer, so never with visuals off and never over what is on screen; the chip
        keeps it available."""
        if self.chat.visual_mode == "off" or message.get("status", "ok") != "ok":
            return False
        if records.of(message) or self.stage.graphic_visible or self.stage.preparing:
            return False
        return self.open_message(message["id"])

    def _on_visual_more(self, conversation_id: str, message_id: str, visual_id: str) -> None:
        """One more visual on a reply, or a completed version of one it has (pictures added)."""
        if conversation_id != self.chat.conversation.id:
            return
        if self.on_screen() == (message_id, visual_id):
            self.open_message(message_id, visual_id)  # the same visual, complete now
        elif not (self.stage.graphic_visible or self.stage.preparing) and self._is_latest(message_id):
            self.open_message(message_id, visual_id)
        else:
            self._show_history()                      # one more to page to; what is on screen stays

    def _on_visual_waiting(self, conversation_id: str, _message_id: str, _visual_id: str) -> None:
        """Arnold made one more on his own: nothing on the stage moves for it."""
        if conversation_id == self.chat.conversation.id and self.stage.graphic_visible:
            self._show_history()

    def _on_visual_ready(self, conversation_id: str, message_id: str, open_now: bool) -> None:
        if conversation_id != self.chat.conversation.id:
            return
        auto = not open_now
        if auto and (self.stage.graphic_visible or self.stage.preparing) and not self._is_latest(message_id):
            self._show_history()                      # one more visual to page back to
            return                                    # a late visual of an older turn never covers the current one
        self._fresh, self._hands_off = message_id, None
        self.open_message(message_id)

    def _on_drawing(self, busy: bool) -> None:
        """A new visual asked for explicitly is being drawn: the one on screen is not it, so it goes (it
        stays one click away in the transcript). Left there, the old picture read as the answer to the new
        request ("it said it would draw it in 3D and showed the same flowchart")."""
        if busy and self.chat.drawing_first and (self.stage.graphic_visible or self.stage.preparing):
            self.stage.close_graphic()

    def _on_failed(self, reason: str) -> None:
        """The stage could not show the visual asked of it and kept the previous one. For the newest
        reply that is wrong: the previous visual goes and the transcript says why (only the header said
        "Visual not shown" before). An older visual reopened from the transcript keeps what is on screen."""
        wanted, self._opening = self._opening, ""
        owner = self.stage.owner or {}
        if not wanted or owner.get("message_id") == wanted or not self._is_latest(wanted):
            return
        if self.stage.graphic_visible:
            self.stage.close_graphic()
        self.chat.report_visual_failure(reason)

    def _is_latest(self, message_id: str) -> bool:
        """The newest assistant reply of the conversation: its visual always replaces what is on screen."""
        for message in reversed(self.chat.conversation.messages):
            if message.get("role") == "assistant":
                return message.get("id") == message_id
        return False

    def _on_conversation_changed(self) -> None:
        if self.stage.graphic_visible or self.stage.preparing:
            owner = self.stage.owner or {}
            if owner.get("conversation_id") != self.chat.conversation.id:
                self.stage.close_graphic()
        self._stop_cues()
        self._stop_story()

    # -- what the page reports ----------------------------------------------------------------
    def _bind_host(self) -> None:
        host = self.stage.host
        if host is None or host is self._host:
            return
        self._host = host
        host.selected.connect(self._on_selected)
        host.changed.connect(self._on_changed)
        host.snapshot_ready.connect(self._on_snapshot)
        host.panel_turned.connect(self._on_panel_turned)
        host.history_requested.connect(self._on_history)

    def _on_shown(self, owner: dict) -> None:
        self._bind_host()
        self._opening = ""
        spec = owner["spec"]
        self.context = {k: owner.get(k) for k in ("conversation_id", "message_id", "visual_id", "rev",
                                                  "host_revision")}
        self.context.update(spec=spec, selected=None, speed=spec.get("speed"), gravity=spec.get("gravity"))
        self._stop_story()
        self._say_screen()
        if self._panel >= 0:
            self._show_panel()
        elif spec.get("kind") in ("board", "lab") and self._is_told(owner):
            self._start_story()
        self._show_history()

    def _on_closed(self) -> None:
        self.context = None
        self._stop_cues()
        self._stop_story()
        self._say_screen()

    def _current(self, revision: int) -> bool:
        return self.context is not None and self.context.get("host_revision") == revision

    def _on_selected(self, revision: int, item: str) -> None:
        if self._current(revision):
            self.context["selected"] = item           # the page already shows its readout; no model call

    def _on_changed(self, revision: int, values: dict) -> None:
        if self._current(revision):
            self.context.update(speed=values["speed"], gravity=values["gravity"])

    # -- the words lead the stage ------------------------------------------------------------------
    def _start_story(self) -> None:
        """Follow the words of the reply whose visual is on the stage, from wherever they are now."""
        c = self.context or {}
        message = self.chat.conversation.find(c.get("message_id") or "")
        if message is None:
            return
        spoken = self._being_spoken(message["id"])
        self._story = {"message_id": message["id"], "host_revision": c.get("host_revision"), "beats": self._beats_of(c),
                       "read": None, "current": 0, "key": self._opening_key(c["spec"]), "heard": 0,
                       "since": None if spoken else motion.clock()}       # when reading began (no voice)
        self._story["own"] = bool(self._story["beats"])  # written with the visual, not read from the answer
        self._fresh = ""
        self._story_timer.start()
        self._advance_story()                         # the voice may already be past the first part

    @staticmethod
    def _opening_key(spec: dict) -> tuple:
        """The beat a visual opens on, so that its first part moves nothing."""
        first = sets.views(spec)[0]
        return VisualController._key({"panel": 0, "preset": first.get("preset"), "params": first.get("params")}, spec)

    @staticmethod
    def _key(beat: dict, spec: dict) -> tuple:
        """What a beat puts on the stage: the view, and how its simulation is set (its opening, when not said)."""
        view = sets.views(spec)[beat["panel"]]
        params = beat.get("params") or {}
        preset = beat.get("preset") or ("" if params else None)
        if preset is None and not params:
            return beat["panel"], None, ()
        return beat["panel"], preset or view.get("preset") or "", tuple(sorted((k, str(v)) for k, v in params.items()))

    def _stop_story(self) -> None:
        self._story_timer.stop()
        self._story = None

    def _on_speech_started(self) -> None:
        self._start_cues()
        c = self.context
        if self._story is None and c is not None and c.get("spec", {}).get("kind") in ("board", "lab") and \
                self.stage.graphic_visible and self._being_spoken(c.get("message_id") or ""):
            self._hands_off = None                    # "Repeat": told again, from the start
            self._start_story()

    def _heard(self, st: dict) -> Optional[float]:
        """How far into the reply the user is: what the voice has said, or what a reader has read by now."""
        if st["since"] is not None:
            return (motion.clock() - st["since"]) * tours.READING_CPS
        heard = self.director.heard_until(st["message_id"])
        if heard is not None:
            st["heard"] = max(st["heard"], heard)
        return heard

    def _advance_story(self) -> None:
        st, c = self._story, self.context
        if st is None or c is None or c.get("host_revision") != st["host_revision"]:
            self._stop_story()
            return
        message = self.chat.conversation.find(st["message_id"])
        if message is None:
            self._stop_story()
            return
        if st["since"] is None and not self._being_spoken(st["message_id"]):
            if st["own"] and not st["heard"] and message.get("status") == "ok":
                st["since"] = motion.clock()          # the voice never got a word out: the tour is read instead
            else:
                self._stop_story()                    # speech over: the last view stays, the pager remains
                return
        heard = self._heard(st)
        if heard is None:
            return
        words, final = message.get("content", ""), message.get("status") != "streaming"
        if not st["own"] and (len(words), final) != st["read"]:
            st["beats"], st["read"] = tours.follow(words, c["spec"], final), (len(words), final)
        at = tours.beat_at(st["beats"], heard)
        if at >= 0:
            beat = st["beats"][at]
            key = self._key(beat, c["spec"])
            if key != st["key"] and self.stage.host is not None and \
                    self.stage.host.play_beat(beat["panel"], {k: beat[k] for k in ("preset", "params") if k in beat}):
                turned, st["key"], st["current"] = beat["panel"] != st["current"], key, beat["panel"]
                if turned:
                    self._say_screen(beat["panel"])
        if st["since"] is not None and final and heard > len(words):
            self._stop_story()                        # read to the end

    def _on_panel_turned(self, revision: int, index: int) -> None:
        if self._current(revision):
            self._hands_off = (self.context.get("message_id"), self.context.get("visual_id"))
        if self._story is not None and self._story["host_revision"] == revision:
            self._stop_story()                        # the user took the pages: the words no longer turn them
        if self._current(revision):
            self._say_screen()                        # which views they see now is theirs: only the card stays lit

    # -- history: the visuals of this conversation ------------------------------------------------
    def _visuals(self) -> list[tuple[str, str]]:
        """(message id, visual id) of every visual of the conversation's replies, in order."""
        out = []
        for m in self.chat.conversation.messages:
            if m.get("role") != "assistant":
                continue
            found = records.of(m)
            if found:
                out += [(m["id"], str(r.get("id") or "")) for r in found]
            elif "```diagram" in (m.get("content") or ""):
                out.append((m["id"], "legacy"))
        return out

    def _place(self) -> tuple[int, list]:
        """Where the visual on screen stands among them (-1: nowhere)."""
        all_ = self._visuals()
        c = self.context or {}
        here = (c.get("message_id"), c.get("visual_id"))
        return (all_.index(here) if here in all_ else -1), all_

    def _show_history(self) -> None:
        host = self.stage.host
        if host is None or self.context is None:
            return
        at, all_ = self._place()
        host.set_history(*((at, len(all_)) if at >= 0 else (0, 0)))

    def _on_history(self, step: int) -> None:
        if self.context is None:
            return
        at, all_ = self._place()
        if at >= 0 and 0 <= at + step < len(all_):
            self.open_message(*all_[at + step])

    # -- sending ------------------------------------------------------------------------------
    def refers_to_visual(self, text: str) -> bool:
        spec = (self.context or {}).get("spec") or {}
        found = sets.views(spec)
        return any(self._refers_to(text, view) for view in found) or (
            spec.get("kind") == "board" and intent.about_visual(text, "board", [spec.get("title", "")]))

    def _refers_to(self, text: str, spec: dict) -> bool:
        labels = [label for _, label, _ in self._safe_items(spec)]
        kind = spec.get("kind", "")
        if kind == "sim" and intent.VISUAL_EDIT.search(text or ""):
            return True
        if kind == "lab" and (labs.changes(spec, text or "") or (len((text or "").split()) <= 9 and any(labs.settings_for(spec["lab"], text or "")))):
            return True                               # "set the friction to 0.3", "now on the moon"
        if kind in ("dynamics", "space", "system", "calendar", "sheet", "math", "motion", "lesson", "logic") and planner.own_edit(text or "", spec):
            return True
        return intent.about_visual(text, kind, labels)

    @staticmethod
    def _safe_items(spec: dict) -> list:
        try:
            return spec_items(spec) if spec else []
        except (KeyError, TypeError, ValueError):
            return []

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
            return self.chat.send(text, via=via, visual=self._payload())
        timer = QTimer(self)
        timer.setSingleShot(True)
        self._waiting = {"req": req, "text": text, "via": via, "timer": timer,
                         "owner": ctx.get("host_revision")}
        timer.timeout.connect(lambda r=req: self._snapshot_timeout(r))
        timer.start(SNAPSHOT_TIMEOUT_MS + 50)
        return True

    def _payload(self, snap: Optional[dict] = None) -> dict:
        """The visual on screen as the chat gets it; ``snap``: its live state, when the page gave it in time."""
        ctx, snap = self.context or {}, snap or {}
        return {**{k: ctx.get(k) for k in ("conversation_id", "message_id", "visual_id", "rev")},
                **{k: snap.get(k) for k in ("selected", "speed", "gravity", "panel")},
                "values": snap.get("values") or {}, "figures": snap.get("figures") or {}, "views": snap.get("views") or []}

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
        self.chat.send(w["text"], via=w["via"], visual=self._payload(snap))

    def _snapshot_timeout(self, req: int) -> None:
        w = self._waiting
        if w is None or w["req"] != req:
            return
        self._waiting = None
        log.info("visual snapshot timed out; sending without the selection")
        self.chat.send(w["text"], via=w["via"], visual=self._payload())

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
        content = message.get("content", "")
        if owner != self._cue_owner:                  # another visual: what was heard so far counts for it too
            self._cue_owner, self._cue_heard, self._cue_size = owner, -1, -1
        if len(content) != self._cue_size:            # the reply is often still being written while Arnold speaks
            self._cue_size = len(content)
            spec = self.context["spec"]
            kinds = {p.get("kind") for p in spec["panels"]} if spec.get("kind") == "board" else {spec.get("kind")}
            self._cues = [c for c in story.mentions(content, self._labels(spec), loose=bool(kinds & {"system", "graph"})) if c[0] > self._cue_heard]
        if self._story is not None:
            self._advance_story()                     # turn the page first: a cue may name the next panel's item
        heard = d.heard_until(self._cue_message)
        if heard is None:
            return
        fired = None
        while self._cues and self._cues[0][0] <= heard:
            item = self._cues.pop(0)[1]
            st = self._story
            if st is not None and not item.startswith(f"p{st['current']}."):
                continue                              # a storyboard only lights up the panel on screen
            fired = item
        self._cue_heard = max(self._cue_heard, heard)
        if fired is not None:
            self.stage.host.focus_item(fired)
