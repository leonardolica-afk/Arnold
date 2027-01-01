"""What in the vault deserves a look: old notes, open questions, names without a note, lonely notes, the same thing said twice,
two lines that disagree. Found by reading, never changed by itself."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

from ..core import learn
from . import gate
from . import note as N
from .index import Index

KINDS = {"against": "Statements that disagree", "open": "Open questions", "stale": "Maybe outdated", "missing": "Links without a note", "twice": "Said twice", "alone": "Not joined with any note", "broken": "Properties that cannot be read"}
MOST_LINES = 6000                                         # compared with each other; beyond, only their first part


@dataclass(frozen=True)
class Finding:
    kind: str
    path: str
    words: str
    other: str = ""                                       # a second note
    heading: str = ""


def review(index: Index) -> list[Finding]:
    with index.lock:
        notes = {p: n for p, n in index.notes.items() if not n.kept}      # (Arnold's own follow its memory, and say on purpose what yours say too)
        joined = {p: (index.outgoing(p), index.backlinks(p)) for p in notes}
    out: list[Finding] = []
    names: Counter = Counter()
    first: dict[str, str] = {}
    for p, n in sorted(notes.items()):
        if n.front_error:
            out.append(Finding("broken", p, n.front_error))
        if n.stale():
            out.append(Finding("stale", p, f"{N.SURE[n.confidence]}, last updated {n.updated}"))
        out += [Finding("open", p, t) for t in n.todos]
        (there, gone), back = joined[p]
        for name in gone:
            names[name] += 1
            first.setdefault(name, p)
        if not there and not back and not gone and len(notes) > 1:
            out.append(Finding("alone", p, "No links to it or from it"))
    out += [Finding("missing", first[name], f"\u201c{name}\u201d is linked {k} time{'s' * (k != 1)}", name) for name, k in names.most_common()]
    out += _pairs(notes)
    order = list(KINDS)
    return sorted(out, key=lambda f: order.index(f.kind))


def _pairs(notes: dict[str, N.Note]) -> list[Finding]:
    lines = [(p, ln, learn._stems(gate.plain(ln))) for p, n in sorted(notes.items()) for ln in gate._lines(n) if "|" not in ln and not ln.startswith(("[[", ">"))]
    lines = [x for x in lines if len(x[2]) >= 3][:MOST_LINES]
    by_stem: dict[str, list[int]] = defaultdict(list)
    for i, (_p, _ln, stems) in enumerate(lines):
        for s in stems:
            by_stem[s].append(i)
    out, seen = [], set()
    for i, (p, ln, stems) in enumerate(lines):
        shared: Counter = Counter()
        for s in stems:
            if len(by_stem[s]) <= 60:                     # a word in every line joins nothing
                shared.update(j for j in by_stem[s] if j > i)
        for j, k in shared.items():
            q, other, theirs = lines[j]
            if p == q or k / len(stems | theirs) < 0.45 or (p, q, ln) in seen:
                continue
            like = k / len(stems | theirs)
            clash = gate.contradicts(ln, other, like)
            if clash or like >= 0.8:
                seen.add((p, q, ln))
                out.append(Finding("against" if clash else "twice", p, f"{gate.plain(ln)}  \u2194  {gate.plain(other)}", q))
    return out
