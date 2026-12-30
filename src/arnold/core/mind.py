"""How a reply comes about: the trace of a turn, and the map drawn from it.

``Trace`` is what happened, in order, with the second it happened: the question, the memories and entries of Arnold's own
record that were given, the models that were asked, the small model's first take, the search and what it found, the thoughts
as they were written, the answer, the visuals, the voice. ``MindWatcher`` fills it from the signals the chat and the speech
director already emit. Traces live in memory only (the last ``KEEP`` turns): thoughts are not stored with a conversation
(``core/evidence.py`` keeps them apart from it, for finding faults).

``Mind`` reads a trace, as far as it goes, and keeps the map: a bubble for each thing, a link for each way one led to
another. Ideas come from ``core.thoughts``: words of the text itself. What has just happened is told as *beats* ("this one
lights up", "something goes from here to there", "these two become one"), which ``ui/mind_view.py`` animates. The map holds
no positions and no colours.
"""
from __future__ import annotations

import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional
from urllib.parse import urlsplit

from PySide6.QtCore import QObject, Signal

from . import thoughts

KEEP = 24                       # turns whose trace is kept while Arnold runs
IDEAS = 13                      # ideas on the map at a time: then the least needed one joins its nearest


@dataclass
class Event:
    at: float                   # seconds since the turn began
    kind: str
    data: dict


class Trace:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock, self._t0 = clock, clock()
        self.events: list[Event] = []
        self.message_id = ""
        self.done = False

    def add(self, kind: str, /, **data) -> Event:
        """Text that goes on where the last event stopped is joined to it, so a long thought stays one event."""
        last = self.events[-1] if self.events else None
        if last is not None and last.kind == kind and kind in ("think", "said") and self.age - last.data["until"] < 2.0:
            last.data["text"] += data["text"]
            last.data["until"] = self.age
            return last
        if kind in ("think", "said"):
            data["until"] = self.age
        event = Event(self.age, kind, data)
        self.events.append(event)
        return event

    @property
    def age(self) -> float:
        return self._clock() - self._t0

    def text(self, kind: str) -> str:
        return "".join(e.data.get("text", "") for e in self.events if e.kind == kind)

    def of(self, kind: str) -> list[Event]:
        return [e for e in self.events if e.kind == kind]


class MindWatcher(QObject):
    """Keeps the traces. ``began`` for a new turn, ``grew`` after every event of any trace (its message id may be "")."""

    began = Signal(object)          # Trace
    grew = Signal(object)           # Trace

    def __init__(self, chat, speech=None, model_name: Callable[[str], str] = lambda _who: "", clock: Callable[[], float] = time.monotonic,
                 parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.chat, self.model_name, self._clock = chat, model_name, clock
        self.traces: OrderedDict[str, Trace] = OrderedDict()
        self.now: Optional[Trace] = None
        self._seen: dict = {}
        self._early: list[tuple[str, dict]] = []             # noted before the question itself was there
        chat.turn_started.connect(self._on_turn)
        chat.message_added.connect(self._on_message)
        chat.recalled.connect(lambda rules, facts: (rules or facts) and self._add("recall", rules=[_text(r) for r in rules], facts=[_text(f) for f in facts]))
        chat.consulted.connect(lambda titles: titles and self._add("read", titles=list(titles)))
        chat.knew.connect(lambda refs: refs and self._add("notes", names=[f"{r.get('name', '')}" + (f": {r['heading']}" if r.get("heading") else "") for r in refs]))
        chat.looked_back.connect(lambda refs: self._add("notes", names=[f"Our conversation of {r['day']}" for r in refs], where="our earlier conversations"))
        chat.request_started.connect(self._on_request)
        chat.thinking.connect(lambda chunk: self._add("think", text=chunk))
        chat.searching.connect(lambda query: query and self._add("search", query=query))
        chat.message_updated.connect(self._on_updated)
        chat.reply_restarted.connect(self._on_restarted)
        chat.visual_busy.connect(lambda on: self._add("draw", on=bool(on)))
        chat.memory_learned.connect(lambda changes: self._add("learned", lines=[str(c.get("text", "")) for c in changes]))
        chat.busy_changed.connect(lambda busy: None if busy or getattr(chat, "busy", False) else self._end())
        chat.turn_ended.connect(self._end)
        chat.conversation_changed.connect(self._drop_other)
        if speech is not None:
            speech.speech_started.connect(lambda _p, _l: self._add("speak", on=True))
            speech.speech_finished.connect(lambda _p: self._add("speak", on=False))

    def of(self, message_id: str) -> Optional[Trace]:
        return self.traces.get(message_id)

    # -- the chat's signals ------------------------------------------------------------------------------------------
    def _add(self, kind: str, /, **data) -> None:
        t = self.now
        if t is None or (t.done and kind not in ("speak", "learned", "draw", "visual", "said")):
            return                                           # (a greeting between turns belongs to none)
        if not t.events:
            self._early.append((kind, data))
            return
        t.add(kind, **data)
        self.grew.emit(t)

    def _on_turn(self, via: str) -> None:
        self.now, self._seen, self._early = Trace(self._clock), {"via": via}, []
        self.began.emit(self.now)

    def _on_message(self, message: dict) -> None:
        t, role = self.now, message.get("role")
        if t is None or t.done or t.message_id:
            return
        if role == "user" and not t.events:
            t.add("ask", text=str(message.get("content", "")), via=self._seen.get("via", ""))
            for kind, data in self._early:
                t.add(kind, **data)
            self._early = []
            self.grew.emit(t)
        elif role == "assistant":
            t.message_id = message["id"]
            self.traces[t.message_id] = t
            while len(self.traces) > KEEP:
                self.traces.popitem(last=False)
            self._on_updated(t.message_id)

    def _on_request(self, who: str) -> None:
        self._add("call", who="core" if who == "core" else "cortex", name=self.model_name(who), alone=who == "cortex")

    def _on_restarted(self, message_id: str) -> None:
        if self.now is not None and message_id == self.now.message_id:
            self._seen["said"] = 0
            self._add("again")

    def _on_updated(self, message_id: str) -> None:
        t = self.now
        if t is None or not message_id or message_id != t.message_id:
            return
        message = self.chat.conversation.find(message_id)
        if message is None:
            return
        seen = self._seen
        take = "\n".join(str(x) for x in message.get("opener_lines") or []) or str(message.get("opener") or "")
        if take and take != seen.get("take"):
            seen["take"] = take
            self._add("take", text=take)
        sources = message.get("sources")
        if sources is not None and "found" not in seen or message.get("search_error") and "found" not in seen:
            seen["found"] = True
            self._add("found", sources=[dict(s) for s in sources or []], error=str(message.get("search_error") or ""))
        text = message.get("content") or ""
        if len(text) > seen.get("said", 0) and message.get("status") != "error":
            start, seen["said"] = seen.get("said", 0), len(text)
            self._add("said", text=text[start:])
        from ..visual import records
        for record in records.of(message):
            key = (record["id"], record.get("rev", 1))
            spec = record.get("spec")
            if spec and key not in seen.setdefault("visuals", set()):
                seen["visuals"].add(key)
                self._add("visual", title=str(spec.get("title", "")), kind=str(spec.get("kind", "")), id=record["id"])

    def _end(self) -> None:
        t = self.now
        if t is None or t.done:
            return
        if t.message_id:
            self._on_updated(t.message_id)
        message = self.chat.conversation.find(t.message_id) if t.message_id else None
        t.add("end", status=str((message or {}).get("status", "ok")))
        t.done = True
        self.grew.emit(t)

    def _drop_other(self) -> None:
        """Another conversation is open: what is said there does not belong to the last turn."""
        t = self.now
        if t is not None and t.message_id and self.chat.conversation.find(t.message_id) is None:
            self._end()
            self.now = None


def _text(item) -> str:
    return str(item.get("text", "")) if isinstance(item, dict) else str(getattr(item, "text", item))


# -- the map ---------------------------------------------------------------------------------------------------------
@dataclass
class Node:
    id: str
    kind: str                   # question model small take idea goal doubt turn check sum code result web article memory rule record visual voice answer
    label: str
    detail: str = ""
    event: int = -1             # the event of the trace it comes from
    words: frozenset = field(default_factory=frozenset)      # of everything that became part of it
    own: frozenset = field(default_factory=frozenset)        # of the thought it began as: what a new one is compared with
    weight: float = 1.0         # grows each time it is used
    count: int = 1              # ideas that became this one
    used: bool = False          # it is in the answer
    url: str = ""
    order: int = 0

    @property
    def thought(self) -> bool:
        return self.kind in thoughts.KINDS


@dataclass
class Link:
    a: str
    b: str
    kind: str = "flow"          # flow (one after the other), gave (a source, a memory), like (the same subject), used (in the answer)


@dataclass(frozen=True)
class Beat:
    """Something to show: ``node`` appears (coming out of ``other``); ``link``; ``fire`` lights up; ``pulse`` goes from ``node`` to
    ``other``; ``merge``: ``node`` flows into ``other`` and is gone; ``work``: ``node`` is at work or not (``on``)."""
    what: str
    node: str = ""
    other: str = ""
    on: bool = True


def host(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.")


class Mind:
    def __init__(self, trace: Optional[Trace] = None, most: int = IDEAS) -> None:
        self.trace, self.most = trace, most
        self.nodes: "OrderedDict[str, Node]" = OrderedDict()
        self.links: "OrderedDict[tuple[str, str], Link]" = OrderedDict()
        self.beats: list[Beat] = []
        self.done = False
        self._at = 0                                         # events read
        self._chars = 0                                      # characters read of the last text event
        self._n = 0
        self._reader: Optional[thoughts.Reader] = None       # of the thoughts
        self._saying: Optional[thoughts.Reader] = None       # of the answer
        self._last = ""                                      # the last idea
        self._voice = ""                                     # who speaks at the moment: "core" or "cortex"
        self._idea_event = -1
        self._thought = False

    # -- reading the trace -------------------------------------------------------------------------------------------
    def follow(self) -> list[Beat]:
        """What happened since the last look."""
        if self.trace is None:
            return []
        events = self.trace.events
        while self._at < len(events):
            e = events[self._at]
            text = e.kind in ("think", "said")
            getattr(self, "_on_" + e.kind)(self._at, e.data)
            if text:
                self._chars = len(e.data["text"])
                if self._at == len(events) - 1:
                    break                                    # it may still grow
            self._at += 1
            self._chars = 0
        beats, self.beats = self.beats, []
        return beats

    @property
    def forming(self) -> str:
        """The thought that is being written and is no idea yet."""
        return self._reader.pending if self._reader is not None and not self.done else ""

    @property
    def thinker(self) -> str:
        return "core" if "core" in self.nodes else "cortex" if "cortex" in self.nodes else ""

    # -- building ------------------------------------------------------------------------------------------------------
    def _node(self, ident: str, kind: str, label: str, detail: str = "", event: int = -1, out_of: str = "", words: frozenset = frozenset(), url: str = "") -> Node:
        node = self.nodes.get(ident)
        if node is None:
            self._n += 1
            node = self.nodes[ident] = Node(ident, kind, label or kind.capitalize(), detail, event, words, words, url=url, order=self._n)
            self.beats.append(Beat("node", ident, out_of))
        return node

    def _link(self, a: str, b: str, kind: str = "flow", pulse: bool = True) -> None:
        if a == b or a not in self.nodes or b not in self.nodes:
            return
        if (a, b) not in self.links and (b, a) not in self.links:
            self.links[(a, b)] = Link(a, b, kind)
            self.beats.append(Beat("link", a, b))
        if pulse:
            self.beats.append(Beat("pulse", a, b))

    def _fire(self, ident: str) -> None:
        if ident in self.nodes:
            self.nodes[ident].weight += 0.25
            self.beats.append(Beat("fire", ident))

    def _work(self, ident: str, on: bool) -> None:
        if ident in self.nodes:
            self.beats.append(Beat("work", ident, on=on))

    # -- one method per kind of event ------------------------------------------------------------------------------------
    def _on_ask(self, i: int, d: dict) -> None:
        self._node("question", "question", thoughts.name(d["text"]) or "Your question", d["text"], i, words=thoughts.words(d["text"]))
        self._fire("question")

    def _on_recall(self, i: int, d: dict) -> None:
        for kind, items in (("rule", d["rules"]), ("memory", d["facts"])):
            for k, text in enumerate(items[:4]):
                self._node(f"{kind}{k}", kind, thoughts.name(text) or ("A rule" if kind == "rule" else "A memory"), text, i, words=thoughts.words(text))
                self._link("question", f"{kind}{k}", "gave")

    def _on_read(self, i: int, d: dict) -> None:
        self._sources(i, "record", d["titles"], "From my own record")

    def _on_notes(self, i: int, d: dict) -> None:
        self._sources(i, "note", d["names"], "From your notes")

    def _sources(self, i: int, kind: str, names: list, whence: str) -> None:
        for k, name in enumerate(names[:4]):
            self._node(f"{kind}{k}", kind, name[:30], f"{whence}: {name}", i, words=thoughts.words(name))
            self._link("question", f"{kind}{k}", "gave")

    def _on_call(self, i: int, d: dict) -> None:
        who = d["who"]
        self._node(who, "model" if who == "core" else "small", d.get("name") or ("Big model" if who == "core" else "Small model"),
                   "The model that answers." if who == "core" or d.get("alone") else "It gives a first guess while the big one works.", i, "question")
        self._link("question", who)
        for node in list(self.nodes.values()):
            if node.kind in ("rule", "memory", "record", "note", "article") and (who == "core" or d.get("alone")):
                self._link(node.id, who, "gave")
        if who == "core" and "take" in self.nodes:
            self._link("take", who, "gave")
        self._voice = who
        self._work(who, True)

    def _on_take(self, i: int, d: dict) -> None:
        text = d["text"]
        take = self._node("take", "take", "First take", text, i, "cortex" if "cortex" in self.nodes else "question", thoughts.words(text))
        take.detail, take.words = text, thoughts.words(text)
        self._link("cortex", "take")
        self._link("take", "core", "gave")
        self._fire("take")
        self._work("cortex", False)

    def _on_search(self, i: int, d: dict) -> None:
        self._node("web", "web", "Web search", f"“{d['query']}”", i, "question")
        self._link("question", "web")
        self._work("web", True)

    def _on_found(self, i: int, d: dict) -> None:
        self._work("web", False)
        if d.get("error") and "web" in self.nodes:
            self.nodes["web"].detail += f"\n{d['error']}"
        for k, s in enumerate(d["sources"][:6]):
            title, url = str(s.get("title", "")), str(s.get("url", ""))
            self._node(f"article{k}", "article", host(url) or title[:26], title, i, "web", thoughts.words(title), url if url.startswith(("http://", "https://")) else "")
            self._link("web", f"article{k}")
            self._link(f"article{k}", "core", "gave")

    def _on_think(self, i: int, d: dict) -> None:
        if self._reader is None:
            self._reader = thoughts.Reader(self.nodes["question"].detail if "question" in self.nodes else "")
            self._thought = True
        self._idea_event = i
        for idea in self._reader.feed(d["text"][self._chars:]):
            self._idea(idea, i)

    def _on_said(self, i: int, d: dict) -> None:
        if self._reader is not None and self._reader.pending:
            for idea in self._reader.close():
                self._idea(idea, self._idea_event)
        who = self.thinker or "question"
        first = "answer" not in self.nodes
        answer = self._node("answer", "answer", "The answer", "", i, self._last or who)
        if self._saying is None or first:
            self._saying = thoughts.Reader(self.nodes["question"].detail if "question" in self.nodes else "")
        if first:
            self._link(who, "answer")
            if "record0" in self.nodes and who == "question":
                self._link("record0", "answer", "used")
        answer.detail = (answer.detail + d["text"][self._chars:])[:4000]
        for idea in self._saying.feed(d["text"][self._chars:]):
            self._told(idea, i)

    def _told(self, idea: thoughts.Idea, i: int) -> None:
        """A sentence of the answer: what it draws on lights up and is joined to the answer. Where nobody thought aloud, the
        answer's own points are the ideas."""
        near = sorted(((thoughts.alike(idea.words, n.words), n.order, n) for n in self.nodes.values()
                       if n.id not in ("question", "answer") and n.words), key=lambda x: (-x[0], -x[1]))
        hits = [n for score, _o, n in near if score >= 0.5][:3]
        for n in hits:
            n.used = True
            n.weight += 0.3
            self._link(n.id, "answer", "used")
            self.beats.append(Beat("fire", n.id))
        if not self._thought and not any(n.thought for n in hits):
            self._idea(idea, i, link_to="answer")
        elif not hits:
            self._fire("answer")

    def _idea(self, idea: thoughts.Idea, i: int, link_to: str = "") -> None:
        ideas = [n for n in self.nodes.values() if n.thought]
        same = next((n for n in ideas if n.label.casefold() == idea.label.casefold()), None)
        if same is None and idea.kind == "idea":
            best = max(ideas, key=lambda n: thoughts.alike(idea.words, n.own), default=None)
            if best is not None and thoughts.alike(idea.words, best.own) >= 0.75 and len(idea.words) > 2:
                same = best
        before = self._last if self._last in self.nodes else ""
        if same is not None:                                 # back to something thought before
            same.count += 1
            same.words |= idea.words
            same.detail = f"{same.detail}\n{idea.text}"[:1200]
            self._link(before, same.id, "like")
            self._fire(same.id)
            self._last = same.id
            return
        source = before or self.thinker or "question"
        node = self._node(f"idea{self._n + 1}", idea.kind, idea.label, idea.text, i, source, idea.words)
        self._link(source, node.id)
        if link_to:
            node.used = True
            self._link(node.id, link_to, "used")
        # what else it is about: the articles, memories and earlier ideas it shares words with
        related = sorted(((thoughts.alike(idea.words, n.words), n.order, n) for n in self.nodes.values()
                          if n.id not in (node.id, source, "question", "answer") and n.words), key=lambda x: (-x[0], -x[1]))
        for score, _o, n in related[:3 if idea.kind == "result" else 2]:
            if score >= (0.34 if idea.kind == "result" else 0.5):
                self._link(n.id, node.id, "like" if n.thought else "gave")
        if idea.kind == "result":                            # a conclusion gathers the last steps
            for n in ideas[-3:]:
                self._link(n.id, node.id)
        self._last = node.id
        self._tidy()

    def _tidy(self) -> None:
        """Too many ideas for one look: the least used old one joins the one nearest to it."""
        ideas = [n for n in self.nodes.values() if n.thought]
        while len(ideas) > self.most:
            old = ideas[:-3]
            gone = min(old, key=lambda n: (n.used, n.kind in ("goal", "result", "code"), n.weight, n.order))
            joined = {b if a == gone.id else a for a, b in self.links if gone.id in (a, b)}
            others = [n for n in ideas if n is not gone]
            into = max(others, key=lambda n: (n.id in joined) + thoughts.alike(gone.words, n.words) - abs(n.order - gone.order) * 0.01)
            self._merge(gone, into)
            ideas.remove(gone)

    def _merge(self, gone: Node, into: Node) -> None:
        into.count += gone.count
        into.words |= gone.words
        into.weight += 0.3
        into.used = into.used or gone.used
        into.detail = f"{into.detail}\n{gone.detail}"[:1200]
        for (a, b), link in list(self.links.items()):
            if gone.id in (a, b):
                del self.links[(a, b)]
                x, y = (into.id if a == gone.id else a), (into.id if b == gone.id else b)
                if x != y and (x, y) not in self.links and (y, x) not in self.links:
                    self.links[(x, y)] = Link(x, y, link.kind)
        del self.nodes[gone.id]
        self.beats.append(Beat("merge", gone.id, into.id))

    def _on_draw(self, i: int, d: dict) -> None:
        if d["on"]:
            self._node("drawing", "visual", "Drawing", "A visual is being made.", i, "answer" if "answer" in self.nodes else self.thinker or "question")
            self._link("answer" if "answer" in self.nodes else self.thinker or "question", "drawing")
        self._work("drawing", d["on"])

    def _on_visual(self, i: int, d: dict) -> None:
        source = "answer" if "answer" in self.nodes else self.thinker or "question"
        if "drawing" in self.nodes and not any(n.kind == "visual" and n.id != "drawing" for n in self.nodes.values()):
            node = self.nodes["drawing"]                     # the one that was being made
            node.label, node.detail, node.event = d["title"][:30] or "A visual", d["title"], i
            self._fire("drawing")
            return
        ident = f"visual-{d['id']}"
        self._node(ident, "visual", d["title"][:30] or "A visual", d["title"], i, source)
        self._link(source, ident)

    def _on_learned(self, i: int, d: dict) -> None:
        for k, text in enumerate(d["lines"][:3]):
            ident = f"learned{i}-{k}"
            self._node(ident, "memory", thoughts.name(text) or "Remembered", f"Remembered: {text}", i, "question", thoughts.words(text))
            self._link("question", ident)

    def _on_speak(self, i: int, d: dict) -> None:
        if "voice" not in self.nodes and not d["on"]:
            return
        source = "answer" if "answer" in self.nodes else "take" if "take" in self.nodes else self.thinker or "question"
        self._node("voice", "voice", "Voice", "The answer is read aloud.", i, source)
        self._link(source, "voice")
        self._work("voice", d["on"])

    def _on_again(self, i: int, d: dict) -> None:
        if "answer" in self.nodes:
            self.nodes["answer"].detail = ""

    def _on_end(self, i: int, d: dict) -> None:
        for reader in (self._reader, self._saying):
            if reader is not None:
                for idea in reader.close():
                    self._idea(idea, i) if reader is self._reader else self._told(idea, i)
        for ident in ("core", "cortex", "web", "drawing"):
            self._work(ident, False)
        self._fire("answer")
        self.done = True


def kinds(nodes: Iterable[Node]) -> list[str]:
    """The kinds on the map, in the order they appeared."""
    return list(dict.fromkeys(n.kind for n in nodes))
