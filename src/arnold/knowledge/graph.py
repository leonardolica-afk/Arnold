"""The vault as a picture: which notes are joined, which belong together, and where each stands.

Groups are the folders; in a flat vault they are the headings of its index note (the one that links to most others), under which
its author already sorted them. What Arnold wrote is a group of its own, so its first note does not change how the others are
sorted. What it learned without writing a note (``core/memory``) has no dot: a ``Fact`` circles the note it belongs to, or Arnold
itself where no note speaks of it. Places come from a force layout computed once, off the window's thread, the same for the same notes.
"""
from __future__ import annotations

import math
import random
from collections import Counter
from dataclasses import dataclass, field

from . import own
from .index import Index


@dataclass(frozen=True)
class Dot:
    path: str                                       # "" for a name no note has
    name: str
    group: str
    weight: int                                     # how many links it has
    missing: bool = False
    own: bool = False                               # Arnold wrote it
    sure: str = ""                                  # how sure it is (``note.SURE``)
    saved: float = 0.0                              # when it was last written, seconds

    @property
    def key(self) -> str:
        """What it is known by when the vault is read again (Arnold's own dot is not a note called Arnold)."""
        return self.name if self.path or self.missing else "\0"


@dataclass(frozen=True)
class Fact:
    id: int
    text: str
    at: int                                         # the dot it circles


ARNOLD, WROTE = "Arnold", "From Arnold"             # the dot that is Arnold itself; the group of what it wrote


@dataclass
class Graph:
    dots: list[Dot] = field(default_factory=list)
    lines: list[tuple[int, int]] = field(default_factory=list)     # from, to
    groups: list[str] = field(default_factory=list)                # the largest first
    ties: list[tuple[int, int]] = field(default_factory=list)      # Arnold's dot to the notes it wrote: not links of the vault
    facts: list[Fact] = field(default_factory=list)
    arnold: int = -1                                               # its dot, if it has one

    def around(self, i: int) -> tuple[set[int], set[int]]:
        """(dots it links to, dots that link to it)."""
        return {b for a, b in self.lines if a == i}, {a for a, b in self.lines if b == i}


def groups(index: Index) -> dict[str, str]:
    with index.lock:
        mine = {p: WROTE for p, n in index.notes.items() if n.by_arnold}
        notes = {p: n for p, n in index.notes.items() if p not in mine}
        if any(n.folder for n in notes.values()):
            return {p: n.folder.split("/")[0] or "Top level" for p, n in notes.items()} | mine
        out = {p: len(index.outgoing(p)[0]) for p in notes}
        # the index note: one that says it is one, else the note with most links, if it leads to a good part of the vault
        hub = max(notes, key=lambda p: (str(notes[p].front.get("type", "")).lower() in ("index", "moc", "map"), out[p]), default="")
        if not hub or out[hub] < max(3, len(notes) // 3):
            return {p: (n.tags[0] if n.tags else "Notes") for p, n in notes.items()} | mine
        found = {hub: "Index"}
        for link in notes[hub].links:
            to = index.resolve(link.target, hub)
            if to and to not in found and to not in mine:
                found[to] = _heading_at(index, hub, link.start) or "Index"
        return {p: found.get(p, "Other notes") for p in notes} | mine


def _heading_at(index: Index, path: str, at: int) -> str:
    text = index.text(path)
    line = text.count("\n", 0, at)
    return next((s.heading for s in reversed(index.notes[path].sections) if s.line <= line), "")


def build(index: Index, missing: bool = True, facts: list[tuple[int, str, str]] = ()) -> Graph:
    """``facts``: (number, words, the note they belong to or "") of what Arnold learned by itself. The first page of its own notes, when there is one, is its
    dot; until 0.116 it always was one without a note, which stood alone as long as Arnold had written nothing."""
    with index.lock:
        group, dots, at, lines = groups(index), [], {}, set()
        for p, n in sorted(index.notes.items()):
            at[p] = len(dots)
            dots.append((p, n.name, group[p], False))
        for p in sorted(index.notes):
            there, gone = index.outgoing(p)
            lines |= {(at[p], at[t]) for t in there}
            for name in gone if missing else ():
                key = "?" + name.lower()
                if key not in at:
                    at[key] = len(dots)
                    dots.append(("", name, group[p], True))
                lines.add((at[p], at[key]))
    weight = Counter(i for line in lines for i in line)
    sizes = Counter(g for _p, _n, g, _m in dots)
    out = []
    for i, (p, n, g, m) in enumerate(dots):
        note = index.notes.get(p)
        out.append(Dot(p, n, g, weight[i], m, bool(note and note.by_arnold), note.confidence if note else "", index.stamps[p][0] / 1e9 if p in index.stamps else 0.0))
    graph = Graph(out, sorted(lines), [g for g, _n in sizes.most_common()])
    wrote = [i for i, d in enumerate(out) if d.own]
    front = next((i for i, d in enumerate(out) if d.path == own.FRONT_PATH and d.own), -1)
    if front >= 0:
        graph.arnold = front
        linked = {b for a, b in graph.lines if a == front} | {a for a, b in graph.lines if b == front}
        graph.ties = [(front, i) for i in wrote if i != front and i not in linked]
        graph.facts = [Fact(n, text, at.get(p, front)) for n, text, p in facts]
    elif out and (wrote or facts):
        graph.arnold = len(out)
        out.append(Dot("", ARNOLD, "", len(wrote), own=True))
        home = own.hub(index)
        graph.ties = [(graph.arnold, i) for i in wrote] or ([(graph.arnold, at[home])] if home in at else [])
        graph.facts = [Fact(n, text, at.get(p, graph.arnold)) for n, text, p in facts]
    return graph


def places(graph: Graph, before: dict[str, tuple[float, float]] | None = None, steps: int = 0) -> list[tuple[float, float]]:
    """A place for every dot, about one unit apart. ``before``: places by key that are kept as the start, so a small change
    of the vault is a small change of the picture."""
    n, before = len(graph.dots), before or {}
    if n == 0:
        return []
    rng = random.Random(7)
    order = {g: i for i, g in enumerate([*graph.groups, ""])}         # (Arnold's own dot has no group)
    spread = math.sqrt(n) * 0.9
    xs, ys = [], []
    for d in graph.dots:
        turn = math.tau * order[d.group] / len(order)
        x, y = before.get(d.key, (math.cos(turn) * spread + rng.uniform(-0.8, 0.8), math.sin(turn) * spread + rng.uniform(-0.8, 0.8)))
        xs.append(x)
        ys.append(y)
    known = sum(d.key in before for d in graph.dots)
    steps = steps or (60 if known > 0.8 * n else 260 if n <= 400 else 140)
    heat = 0.12 if known > 0.8 * n else 0.5
    degree = [max(1, d.weight) for d in graph.dots]
    reach = 4.0 if n > 90 else 1e9                                  # (a short reach leaves few dots standing in columns)
    for step in range(steps):
        fx, fy = [0.0] * n, [0.0] * n
        cells: dict[tuple[int, int], list[int]] = {}
        for i in range(n):
            cells.setdefault((int(xs[i] // reach), int(ys[i] // reach)), []).append(i)
        for (cx, cy), here in cells.items():                         # only near dots push each other
            near = [j for dx in (-1, 0, 1) for dy in (-1, 0, 1) for j in cells.get((cx + dx, cy + dy), ())]
            for i in here:
                for j in near:
                    if j <= i:
                        continue
                    dx, dy = xs[i] - xs[j], ys[i] - ys[j]
                    d2 = dx * dx + dy * dy + 0.01
                    push = min(3.0, 1.6 / d2)
                    fx[i] += dx * push
                    fy[i] += dy * push
                    fx[j] -= dx * push
                    fy[j] -= dy * push
        for a, b in graph.lines + graph.ties:
            dx, dy = xs[b] - xs[a], ys[b] - ys[a]
            pull = 0.22 / math.sqrt(min(degree[a], degree[b]))        # a hub does not swallow its notes
            fx[a] += dx * pull
            fy[a] += dy * pull
            fx[b] -= dx * pull
            fy[b] -= dy * pull
        middle: dict[str, list[float]] = {}
        for i, d in enumerate(graph.dots):
            m = middle.setdefault(d.group, [0.0, 0.0, 0])
            m[0] += xs[i]
            m[1] += ys[i]
            m[2] += 1
        most = heat * (1 - step / steps) + 0.01
        for i, d in enumerate(graph.dots):
            m = middle[d.group]
            fx[i] += (m[0] / m[2] - xs[i]) * 0.16 - xs[i] * 0.03
            fy[i] += (m[1] / m[2] - ys[i]) * 0.16 - ys[i] * 0.03
            size = math.hypot(fx[i], fy[i]) or 1.0
            move = min(size, most) / size
            xs[i] += fx[i] * move
            ys[i] += fy[i] * move
    mx, my = sum(xs) / n, sum(ys) / n
    return [(x - mx, y - my) for x, y in zip(xs, ys)]
