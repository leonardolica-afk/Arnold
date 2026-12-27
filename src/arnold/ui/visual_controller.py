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
* Storyboards: a board for the reply being spoken opens one panel at a time and turns to the next
  panel when the voice reaches the part of the answer it shows (``visual.story.anchors``), until
  the user turns a page or switches to all panels; without speech a board shows all its panels.
* History: the page's ‹ n / N › moves between the visuals of this conversation's replies, every one of
  them when a reply carries several. A visual that joins a reply later (``visual_more``) never covers what
  the user is looking at: the counter grows and its card in the chat shows it is there.
"""
from __future__ import annotations

import logging
import re
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

from ..visual import intent, labs, planner, records, story
from ..visual.spec import VisualError, checked_proposal, from_legacy_diagram
from ..visual.spec import _items as spec_items
from . import mdlite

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
        self._story: Optional[dict] = None            # {"message_id", "host_revision", "anchors", "current"}
        self._story_timer = QTimer(self)
        self._story_timer.setInterval(120)
        self._story_timer.timeout.connect(self._advance_story)
        self._opening = ""                            # the message whose visual was last asked of the stage
        self._panel = -1                              # the board panel asked for with it (-1: as the board opens)
        self.chat.visual_ready.connect(self._on_visual_ready)
        self.chat.visual_more.connect(self._on_visual_more)
        self.chat.visual_busy.connect(self._on_drawing)
        self.chat.conversation_changed.connect(self._on_conversation_changed)
        self.chat.message_added.connect(self._on_message_added)
        stage.graphic_shown.connect(self._on_shown)
        stage.graphic_closed.connect(self._on_closed)
        stage.graphic_failed.connect(self._on_failed)
        if hasattr(chat_page, "set_on_screen"):
            self.screen_changed.connect(chat_page.set_on_screen)
        if self.director is not None:
            self.director.submit = self.submit
            self.director.speech_started.connect(lambda *_: self._start_cues())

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
        board = spec.get("kind") == "board"
        self._panel = panel if board and 0 <= panel < len(spec.get("panels", [])) else -1
        if self._panel >= 0 and self.context is not None and self.stage.graphic_visible and \
                all(self.context.get(k) == owner[k] for k in ("message_id", "visual_id", "rev")):
            return self._show_panel()                 # it is there already: only turn to the panel
        return self.stage.show_visual(spec, owner, story=board and (self._panel >= 0 or self._being_spoken(message_id)))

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

    def _on_visual_ready(self, conversation_id: str, message_id: str, open_now: bool) -> None:
        if conversation_id != self.chat.conversation.id:
            return
        auto = not open_now
        if auto and (self.stage.graphic_visible or self.stage.preparing) and not self._is_latest(message_id):
            self._show_history()                      # one more visual to page back to
            return                                    # a late visual of an older turn never covers the current one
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
        elif spec.get("kind") == "board" and self._being_spoken(owner.get("message_id", "")):
            self._start_story(owner)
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

    # -- the storyboard: a board's panels follow the voice ----------------------------------------
    def _start_story(self, owner: dict) -> None:
        message = self.chat.conversation.find(owner.get("message_id", ""))
        if message is None:
            return
        offsets = story.anchors(message.get("content", ""), owner["spec"])
        self._story = {"message_id": message["id"], "host_revision": owner.get("host_revision"),
                       "anchors": offsets, "current": 0}
        self._story_timer.start()
        self._advance_story()                         # the voice may already be past the first part

    def _stop_story(self) -> None:
        self._story_timer.stop()
        self._story = None

    def _advance_story(self) -> None:
        st = self._story
        if st is None or self.context is None or self.context.get("host_revision") != st["host_revision"]:
            self._stop_story()
            return
        if not self._being_spoken(st["message_id"]):
            self._story_timer.stop()                  # speech over: the last panel stays, the pager remains
            return
        heard = self.director.heard_until(st["message_id"])
        if heard is None:
            return
        panel = story.panel_at(st["anchors"], heard)
        if panel != st["current"] and self.stage.host is not None and self.stage.host.show_panel(panel):
            st["current"] = panel
            self._say_screen(panel)

    def _on_panel_turned(self, revision: int, index: int) -> None:
        if self._story is not None and self._story["host_revision"] == revision:
            self._stop_story()                        # the user took the pages: the voice no longer turns them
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
        labels = [label for _, label, _ in self._safe_items(spec)]
        kind = spec.get("kind", "")
        if kind == "sim" and intent.VISUAL_EDIT.search(text or ""):
            return True
        if kind == "lab" and (labs.changes(spec, text or "") or (len((text or "").split()) <= 9 and any(labs.settings_for(spec["lab"], text or "")))):
            return True                               # "set the friction to 0.3", "now on the moon"
        if kind in ("dynamics", "calendar", "sheet", "math", "motion", "lesson", "logic") and planner.own_edit(text or "", spec):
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
            return self.chat.send(text, via=via, visual=self._payload(selected=None, live=False))
        timer = QTimer(self)
        timer.setSingleShot(True)
        self._waiting = {"req": req, "text": text, "via": via, "timer": timer,
                         "owner": ctx.get("host_revision")}
        timer.timeout.connect(lambda r=req: self._snapshot_timeout(r))
        timer.start(SNAPSHOT_TIMEOUT_MS + 50)
        return True

    def _payload(self, selected: Optional[str], live: bool, speed=None, gravity=None, values=None, figures=None) -> dict:
        ctx = self.context or {}
        return {"conversation_id": ctx.get("conversation_id"), "message_id": ctx.get("message_id"),
                "visual_id": ctx.get("visual_id"), "rev": ctx.get("rev"), "selected": selected,
                "speed": speed if live else None, "gravity": gravity if live else None,
                "values": (values or {}) if live else {}, "figures": (figures or {}) if live else {}}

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
            snap.get("selected"), True, snap.get("speed"), snap.get("gravity"), snap.get("values"), snap.get("figures")))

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
        if fired is not None:
            self.stage.host.focus_item(fired)
