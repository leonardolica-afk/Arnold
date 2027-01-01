"""Each turn's route: which parts of Arnold took part, in what order and for how long (the bicameral mind,
stage 2: the Overview draws it live).

``TurnRoute`` is the record: steps (node, what, start, end) counted from the turn's start. ``RouteWatcher`` fills it
from the signals the chat and the speech director already emit, so the route is what happened, never a guess:

* a turn begins when a message is sent (``turn_started``: before what it teaches is learned; a voice turn first
  notes the Auditory Cortex: "heard"); the Hippocampus notes the rules and facts the reply was given
  (``recalled``: "2 facts, 1 rule"), and the watcher keeps them for its node (``given``, ``learned``);
* Arnold Updates: the entries of its own record that a question about Arnold is about (``consulted``: "The eye, +1");
* the knowledge vault: the notes a reply was given (``knew``: "Career, +2");
* the Conversational Cortex: "small talk" when it answers alone (until the reasoning model takes over, if it
  fails), "talking" for its opener and progress lines, until the reasoning model's first word;
* the CORE: "working" from its request, "thinking" once it turns out it thought (``phase``), "answering" from
  its first word;
* Prefrontal Execution: "web search" while the search runs; the Visual Cortex: "drawing" while a visual is built;
* the Auditory Cortex: "speaking" while the reply is heard; the Hippocampus: "learned N" (or "forgot N") when
  the turn taught it memories or rules, or made it forget some.

A turn ends when the chat is no longer busy, or at once when it was answered without a model request
(``turn_ended``). A step that starts after the turn ended (the voice still reading the reply) joins the same route,
but a model request between turns (the greeting) does not; nothing is recorded before the first turn.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Optional

from PySide6.QtCore import QObject, Signal

NAMES = {"core": "CORE", "cortex": "Cortex", "prefrontal": "Web search", "visual": "Visual", "auditory": "Auditory",
         "hippocampus": "Hippocampus", "record": "Own record", "knowledge": "Your notes", "motor": "Browser", "brainstem": "System 1"}


@dataclass
class Step:
    node: str
    what: str
    start: float                    # seconds since the turn began
    end: Optional[float] = None     # None while it runs


class TurnRoute:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._t0: Optional[float] = None
        self.steps: list[Step] = []
        self.done = False

    def _now(self) -> float:
        return round(self._clock() - (self._t0 or 0.0), 2)

    def _open(self, node: str) -> Optional[Step]:
        return next((s for s in reversed(self.steps) if s.node == node and s.end is None), None)

    def begin(self) -> None:
        self._t0 = self._clock()
        self.steps = []
        self.done = False

    def enter(self, node: str, what: str) -> None:
        """A step starts; a running step of the same node with other words ends there."""
        if self._t0 is None:
            return
        step = self._open(node)
        if step is not None and step.what == what:
            return
        now = self._now()
        if step is not None:
            step.end = now
        self.steps.append(Step(node, what, now))

    def leave(self, node: str) -> None:
        step = self._open(node)
        if step is not None:
            step.end = self._now()

    def rename(self, node: str, what: str) -> None:
        """The running step turned out to be something else ("working" was thinking)."""
        step = self._open(node)
        if step is not None:
            step.what = what

    def note(self, node: str, what: str) -> None:
        """Something that happened at once (memories given, memories learned)."""
        if self._t0 is not None:
            now = self._now()
            self.steps.append(Step(node, what, now, now))

    def finish(self) -> None:
        self.done = True

    @property
    def started(self) -> bool:
        """A turn has begun since Arnold started."""
        return self._t0 is not None

    def active(self) -> set:
        return {s.node for s in self.steps if s.end is None}

    def order(self) -> list:
        seen: list = []
        for s in self.steps:
            if s.node not in seen:
                seen.append(s.node)
        return seen

    def doing(self, node: str) -> str:
        step = self._open(node)
        return step.what if step is not None else ""

    def summary(self) -> str:
        """"Hippocampus 3 memories → CORE thinking, answering 7.5 s → Web search 2.5 s": each part once, in order,
        with what it did and its time (a part that only noted something has no time)."""
        now = self._now()
        parts = []
        for node in self.order():
            mine = [s for s in self.steps if s.node == node]
            whats: list = []
            for s in mine:
                if s.what not in whats:
                    whats.append(s.what)
            took = sum(((s.end if s.end is not None else now) - s.start) for s in mine)
            label = NAMES.get(node, node)
            words = ", ".join(w for w in whats if w)
            if node == "prefrontal" and words == "web search":
                words = ""                                  # "Web search web search"
            text = f"{label} {words}".strip()
            parts.append(f"{text} {took:.1f} s" if took >= 0.05 else text)
        return " \u2192 ".join(parts)


def _count(n: int, word: str) -> str:
    return "" if not n else f"1 {word}" if n == 1 else f"{n} {word}s"


class RouteWatcher(QObject):
    """Fills ``route`` from the chat's and the speech director's signals; ``changed`` after every step."""

    changed = Signal()

    def __init__(self, chat, speech=None, clock: Callable[[], float] = time.monotonic,
                 parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.chat = chat
        self.route = TurnRoute(clock)
        self.given: tuple = ([], [])            # (rules, facts) the last turn's reply was given
        self.read: list = []                    # the entries of its own record the last turn's reply was given
        self.knew: list = []                    # the passages of the owner's notes it was given ({"path", "name", "heading", ...})
        self.learned: list = []                 # "Remembered: …", "Forgot: …": what the last turn taught
        chat.turn_started.connect(self._on_turn)
        chat.recalled.connect(self._on_recalled)
        chat.consulted.connect(self._on_consulted)
        chat.knew.connect(self._on_knew)
        chat.looked_back.connect(lambda refs: self._step("note", "hippocampus", _count(len(refs), "earlier chat")))
        chat.message_updated.connect(self._on_updated)
        chat.request_started.connect(self._on_request)
        chat.searching.connect(self._on_searching)
        chat.visual_busy.connect(self._on_visual)
        chat.phase.connect(self._on_phase)
        chat.memory_learned.connect(self._on_learned)
        chat.busy_changed.connect(self._on_busy)
        chat.turn_ended.connect(lambda: self._on_busy(False))      # a turn answered at once: never busy
        if speech is not None:
            speech.speech_started.connect(lambda _pid, _levels: self._step("enter", "auditory", "speaking"))
            speech.speech_finished.connect(lambda _pid: self._step("leave", "auditory"))
            speech.speech_paused.connect(lambda _pid: self._step("leave", "auditory"))
            speech.speech_resumed.connect(lambda _pid: self._step("enter", "auditory", "speaking"))

    def _step(self, how: str, node: str, what: str = "") -> None:
        r = self.route
        if how == "enter":
            r.enter(node, what)
        elif how == "leave":
            r.leave(node)
        elif how == "note":
            r.note(node, what)
        elif how == "rename":
            r.rename(node, what)
        self.changed.emit()

    def _on_turn(self, via: str) -> None:
        self.route.begin()
        self.given, self.learned, self.read, self.knew = ([], []), [], [], []
        if via == "voice":
            self.route.note("auditory", "heard")
        self.changed.emit()

    def _on_recalled(self, rules: list, facts: list) -> None:
        self.given = (list(rules), list(facts))
        words = [w for w in (_count(len(facts), "fact"), _count(len(rules), "rule")) if w]
        if words:
            self._step("note", "hippocampus", ", ".join(words))

    def _on_knew(self, refs: list) -> None:
        self.knew = list(refs)
        self._note("knowledge", list(dict.fromkeys(str(r.get("name", "")) for r in refs)))

    def _on_consulted(self, titles: list) -> None:
        self.read = list(titles)
        self._note("record", self.read)

    def _note(self, where: str, names: list) -> None:
        """The first of what was read, cut short, and how many more there were."""
        if names:
            first = names[0] if len(names[0]) <= 26 else names[0][:25].rstrip() + "\u2026"
            self._step("note", where, first + (f", +{len(names) - 1}" if len(names) > 1 else ""))

    def _on_request(self, who: str) -> None:
        if self.route.done:                        # between turns (the greeting): not part of the last route
            return
        if who == "core":
            if self.route.doing("cortex") == "small talk":
                self.route.leave("cortex")         # the Cortex failed at small talk: the CORE answers instead
            self._step("enter", "core", "working")
        elif who == "cortex":
            self._step("enter", "cortex", "small talk")
        elif who == "opener" and not self._answering():
            self._step("enter", "cortex", "talking")

    def _answering(self) -> bool:
        return self.route.doing("core") == "answering"

    def _on_updated(self, message_id: str) -> None:
        if self.route.doing("core") not in ("working", "thinking"):
            return
        message = self.chat.conversation.find(message_id)
        if message is not None and message.get("role") == "assistant" and message.get("by") != "cortex" \
                and message.get("content"):
            self.route.enter("core", "answering")        # the first word: the Cortex stops talking
            if self.route.doing("cortex") == "talking":
                self.route.leave("cortex")
            self.changed.emit()

    def _on_phase(self) -> None:
        if self.route.doing("core") == "working":
            self._step("rename", "core", "thinking")

    def _on_searching(self, query: str) -> None:
        if query:
            self._step("enter", "prefrontal", "web search")
        else:
            self._step("leave", "prefrontal")

    def _on_visual(self, busy: bool) -> None:
        if busy:
            self._step("enter", "visual", "drawing")
        else:
            self._step("leave", "visual")

    def _on_learned(self, changes: list) -> None:
        verbs = {"added": "Remembered", "replaced": "Rule updated", "corrected": "Corrected", "forgot": "Forgot"}
        self.learned += [f"{verbs.get('corrected' if c.get('old') else c.get('action'), 'Remembered')}: {c.get('text', '')}" for c in changes]
        gone = sum(1 for c in changes if c.get("action") == "forgot")
        words = [w for w in (f"learned {len(changes) - gone}" if len(changes) > gone else "",
                             f"forgot {gone}" if gone else "") if w]
        if words:
            self._step("note", "hippocampus", ", ".join(words))

    def _on_busy(self, busy: bool) -> None:
        if busy or getattr(self.chat, "busy", False) or self.route.done:
            return
        for node in ("core", "cortex", "prefrontal"):
            self.route.leave(node)
        self.route.finish()
        self.changed.emit()
