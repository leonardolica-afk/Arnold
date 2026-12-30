"""Short ways to write the record's visuals. Everything they return is an ordinary validated spec (visual/spec.py)."""
from __future__ import annotations

from typing import Callable, Iterable, Optional, Sequence

from ..visual.spec import checked_proposal

SOURCE = "Arnold's own record"


def clip(text: str, most: int) -> str:
    """``text`` in at most ``most`` characters, cut between words."""
    text = " ".join(str(text).replace("<", "").replace(">", "").split())
    if len(text) <= most:
        return text
    cut = text[:most - 1].rsplit(" ", 1)[0].rstrip(" ,;:(\u2013-")
    return (cut or text[:most - 1]) + "\u2026"


def _made(spec: dict) -> dict:
    return checked_proposal({"version": 2, **spec, "title": clip(spec["title"], 72), "summary": clip(spec["summary"], 210)})


def system_spec(title: str, summary: str, parts: Iterable[Sequence], links: Iterable[Sequence], modes: Iterable[Sequence] = (),
                groups: Iterable[Sequence] = (), figures: Iterable[Sequence] = ()) -> dict:
    """``parts``: (id, label, detail, look[, group[, colour]]). ``links``: (from, to[, label[, kind]]).
    ``modes``: (label, [(part, what is done, what is said[, [values]])]). ``figures``: (label[, unit])."""
    out: dict = {"kind": "system", "title": title, "summary": summary, "parts": [], "links": []}
    for p in parts:
        ident, label, detail, look = p[:4]
        part = {"id": ident, "label": clip(label, 28), "detail": clip(detail, 200), "look": look}
        if len(p) > 4 and p[4]:
            part["group"] = p[4]
        if len(p) > 5 and p[5]:
            part["color"] = p[5]
        out["parts"].append(part)
    for a in links:
        link = {"from": a[0], "to": a[1]}
        if len(a) > 2 and a[2]:
            link["label"] = clip(a[2], 24)
        if len(a) > 3 and a[3]:
            link["kind"] = a[3]
        out["links"].append(link)
    found = [{"id": g[0], "label": clip(g[1], 28)} for g in groups if any(p.get("group") == g[0] for p in out["parts"])]
    if found:
        out["groups"] = found
    if figures:
        out["figures"] = [{"label": f[0], **({"unit": f[1]} if len(f) > 1 and f[1] else {})} for f in figures]
    if modes:
        out["modes"] = [{"label": clip(label, 24), "steps": [
            {"at": s[0], "do": clip(s[1], 28), "say": clip(s[2], 140), **({"values": list(s[3])} if len(s) > 3 else {})}
            for s in steps]} for label, steps in modes]
    return _made(out)


def system(*args, **kwargs) -> Callable[[], dict]:
    return lambda: system_spec(*args, **kwargs)


def graph(title: str, summary: str, nodes: Iterable[Sequence], edges: Iterable[Sequence], layout: str = "flow") -> Callable[[], dict]:
    """``nodes``: (id, label, detail[, shape]). ``edges``: (from, to[, label])."""
    def make() -> dict:
        return _made({"kind": "graph", "title": title, "summary": summary, "layout": layout,
                      "nodes": [{"id": n[0], "label": clip(n[1], 30), "detail": clip(n[2], 200), **({"shape": n[3]} if len(n) > 3 else {})} for n in nodes],
                      "edges": [{"source": e[0], "target": e[1], **({"label": clip(e[2], 24)} if len(e) > 2 and e[2] else {})} for e in edges]})
    return make


def timeline(title: str, summary: str, events: Iterable[Sequence]) -> Callable[[], dict]:
    """``events``: (date, label, detail[, end])."""
    def make() -> dict:
        return _made({"kind": "timeline", "title": title, "summary": summary,
                      "events": [{"date": e[0], "label": clip(e[1], 40), "detail": clip(e[2], 200), **({"end": e[3]} if len(e) > 3 and e[3] else {})} for e in events]})
    return make


def versus(title: str, summary: str, columns: Sequence[str], rows: Iterable[Sequence]) -> Callable[[], dict]:
    """A comparison. ``rows``: (what is compared, value, value, ...)."""
    def make() -> dict:
        return _made({"kind": "compare", "title": title, "summary": summary, "columns": [clip(c, 24) for c in columns],
                      "rows": [{"label": clip(r[0], 32), "values": [clip(v, 60) for v in r[1:]]} for r in rows]})
    return make


def numbers(title: str, summary: str, items: Iterable[Sequence], source: str = SOURCE) -> Callable[[], dict]:
    """Big figures. ``items``: (label, value, unit, detail)."""
    def make() -> dict:
        return _made({"kind": "stats", "title": title, "summary": summary, "source": source,
                      "items": [{"label": clip(i[0], 40), "value": i[1], **({"unit": i[2]} if len(i) > 2 and i[2] else {}),
                                 **({"detail": clip(i[3], 200)} if len(i) > 3 and i[3] else {})} for i in items]})
    return make


def chart(form: str, title: str, summary: str, categories: Sequence[str], series: Iterable[Sequence], unit: str = "", x: str = "", y: str = "",
          source: str = SOURCE) -> Callable[[], dict]:
    """``form``: bar, line, dumbbell, bar_grouped, ... ``series``: (name, [values])."""
    def make() -> dict:
        return _made({"kind": "plot", "chart": form, "title": title, "summary": summary, "source": source, "categories": list(categories),
                      "series": [{"name": n, "values": list(v)} for n, v in series], **({"unit": unit} if unit else {}),
                      **({"x_label": x} if x else {}), **({"y_label": y} if y else {})})
    return make


def bars(title: str, summary: str, items: Iterable[Sequence], unit: str = "", name: str = "Measured", source: str = SOURCE,
         form: str = "bar_horizontal") -> Callable[[], dict]:
    """One measure, one bar per thing. ``items``: (label, value)."""
    found = [(clip(a, 32), b) for a, b in items]
    return chart(form, title, summary, [a for a, _b in found], [(name, [b for _a, b in found])], unit=unit, source=source)


def lab(ident: str, preset: Optional[str] = None) -> Callable[[], dict]:
    def make() -> dict:
        from ..visual import tours
        from ..visual.sets import views
        return views(tours.views(ident, "en", preset))[0]
    return make
