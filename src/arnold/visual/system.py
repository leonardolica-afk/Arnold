"""How a thing works, part by part: what a ``system`` visual is, how it is checked, and how a model writes one.

A system is a set of parts (each with a small picture of what it is), the links between them, and one or more ways
through it ("modes"): a list of steps, each at one part, that the page plays as a point of light travelling from part
to part, with its figures counting along. A pipeline, a machine, an organ, a protocol, the inside of Arnold: whatever
has parts and an order. The page's half is ``web/r_system.js``; it does the layout itself.
"""
from __future__ import annotations

import re
from typing import Any

LOOKS = ("box", "person", "screen", "document", "text", "image", "table", "database", "chart", "layers", "network", "brain", "chip", "cloud", "globe", "gear", "lens", "filter", "lock", "clock", "mic",
         "speaker", "eye", "code", "idea", "queue", "wave", "energy")
LINKS = ("data", "control", "back")
COLOURS = ("white", "grey", "blue", "cyan", "teal", "green", "amber", "orange", "red", "rose", "violet", "indigo")


class SystemRuleError(ValueError):
    """The system breaks a rule (the message is safe to show, and to send back to the model)."""


def semantic(spec: dict) -> None:
    ids = [p["id"] for p in spec["parts"]]
    if len(set(ids)) != len(ids):
        raise SystemRuleError("The system repeats a part.")
    groups = [g["id"] for g in spec.get("groups", [])]
    if len(set(groups)) != len(groups):
        raise SystemRuleError("The system repeats a group.")
    for p in spec["parts"]:
        if "group" in p and p["group"] not in groups:
            raise SystemRuleError(f"{p['label']} is in a group that is not listed.")
    for g in spec.get("groups", []):
        if not any(p.get("group") == g["id"] for p in spec["parts"]):
            raise SystemRuleError(f"The group {g['label']!r} is empty.")
    seen = set()
    for a in spec["links"]:
        if a["from"] not in ids or a["to"] not in ids:
            raise SystemRuleError("A link goes to a part that does not exist.")
        if a["from"] == a["to"]:
            raise SystemRuleError("A link leads from a part to itself.")
        if (a["from"], a["to"]) in seen:
            raise SystemRuleError("The system repeats a link.")
        seen.add((a["from"], a["to"]))
    figures = len(spec.get("figures", []))
    for m in spec.get("modes", []):
        for s in m["steps"]:
            if s["at"] not in ids:
                raise SystemRuleError(f"A step of {m['label']!r} is at a part that does not exist.")
            if "values" in s and len(s["values"]) != figures:
                raise SystemRuleError(f"A step of {m['label']!r} does not have one value per figure.")
    labels = [m["label"] for m in spec.get("modes", [])]
    if len(set(labels)) != len(labels):
        raise SystemRuleError("Two ways through the system have the same name.")


def items(spec: dict) -> list[tuple[str, str, str]]:
    names = {p["id"]: p["label"] for p in spec["parts"]}
    out = []
    for p in spec["parts"]:
        to = [names[a["to"]] for a in spec["links"] if a["from"] == p["id"]]
        out.append((p["id"], p["label"], p.get("detail") or (f"→ {', '.join(to)}" if to else p["label"])))
    return out


def describe(spec: dict) -> str:
    names = {p["id"]: p["label"] for p in spec["parts"]}
    out = f"Animated system diagram: {spec['title']}. {spec['summary']} Parts: "
    out += "; ".join(p["label"] + (f" ({p['detail']})" if p.get("detail") else "") for p in spec["parts"]) + ". Links: "
    out += "; ".join(f"{names[a['from']]} → {names[a['to']]}{' (' + a['label'] + ')' if a.get('label') else ''}" for a in spec["links"]) + "."
    for m in spec.get("modes", []):
        out += f" {m['label']}: " + ", then ".join(f"{names[s['at']]}: {s['do']}" for s in m["steps"]) + "."
    return out[:2400]


# -- what a model is asked for -----------------------------------------------------------------------------------
def _s(n: int) -> dict:
    return {"type": "string", "maxLength": n}


def _obj(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


def _arr(of: dict, lo: int, hi: int) -> dict:
    return {"type": "array", "items": of, "minItems": lo, "maxItems": hi}


MODEL_SCHEMA = _obj({
    "title": _s(72), "summary": _s(200),
    "groups": _arr(_obj({"id": _s(20), "label": _s(28)}, ["id", "label"]), 0, 4),
    "parts": _arr(_obj({"id": _s(20), "label": _s(28), "detail": _s(160), "look": {"enum": list(LOOKS)}, "group": _s(20), "color": {"enum": list(COLOURS)}}, ["id", "label", "detail", "look"]), 3, 14),
    "links": _arr(_obj({"from": _s(20), "to": _s(20), "label": _s(24), "kind": {"enum": list(LINKS)}}, ["from", "to"]), 2, 24),
    "figures": _arr(_obj({"label": _s(24), "unit": _s(10)}, ["label"]), 0, 3),
    "modes": _arr(_obj({"label": _s(24), "steps": _arr(_obj({"at": _s(20), "do": _s(28), "say": _s(140), "values": _arr({"type": "number"}, 0, 3)}, ["at", "do", "say"]), 2, 10)}, ["label", "steps"]), 1, 3)},
    ["title", "summary", "parts", "links", "modes"])

HINT = (
    "parts are the real components, 4 to 10 of them, in the order things pass through; look is the small picture each one gets. links join parts by id: kind \"data\" for what flows on, \"control\" for a signal or a command, "
    "\"back\" for what returns to an earlier part (a loop, feedback). groups frame parts that belong together; leave them out when nothing does. modes are the ways through the system worth comparing (the normal case and "
    "a special one; two designs side by side): each has 3 to 8 steps, and a point of light travels from step to step, so consecutive steps should be at linked parts. do is what happens there in 1 to 3 words, say explains it "
    "in one short sentence. figures are up to 3 numbers that change along the way, with one value per figure in every step (values): only numbers you are sure of, otherwise leave figures and values out.")

EXAMPLE = (
    '{"title": "How a letter finds its house (pattern only)", "summary": "Two ways from one letter box to another.", "groups": [{"id": "office", "label": "Sorting office"}], "parts": [{"id": "box", "label": "Letter box", '
    '"detail": "Emptied once a day", "look": "queue"}, {"id": "read", "label": "Address reader", "detail": "A camera reads the postcode", "look": "eye", "group": "office"}, {"id": "sort", "label": "Sorter", "detail": '
    '"One tray per street", "look": "filter", "group": "office"}, {"id": "home", "label": "Your door", "detail": "By bicycle", "look": "person"}], "links": [{"from": "box", "to": "read"}, {"from": "read", "to": "sort", '
    '"label": "postcode"}, {"from": "sort", "to": "home"}, {"from": "sort", "to": "read", "kind": "back", "label": "unreadable"}], "figures": [{"label": "Hours", "unit": "h"}], "modes": [{"label": "A clear address", '
    '"steps": [{"at": "box", "do": "Collected", "say": "The van empties the box in the evening.", "values": [0]}, {"at": "read", "do": "Read", "say": "The camera finds the postcode.", "values": [3]}, {"at": "sort", "do": '
    '"Sorted", "say": "The letter drops into the tray of its street.", "values": [4]}, {"at": "home", "do": "Delivered", "say": "The postman brings it in the morning.", "values": [12]}]}]}')

_LOOK = {"user": "person", "human": "person", "people": "person", "customer": "person", "client": "person", "computer": "screen", "browser": "screen", "phone": "screen", "app": "screen", "ui": "screen", "file": "document",
         "page": "document", "paper": "document", "words": "text", "message": "text", "language": "text", "picture": "image", "photo": "image", "camera": "eye", "data": "table", "spreadsheet": "table", "storage": "database",
         "memory": "database", "disk": "database", "graph": "chart", "plot": "chart", "model": "layers", "transformer": "layers", "stack": "layers", "neural_network": "network", "nodes": "network", "ai": "brain", "mind": "brain",
         "cpu": "chip", "gpu": "chip", "processor": "chip", "server": "database", "internet": "cloud", "web": "globe", "world": "globe", "earth": "globe", "settings": "gear", "tool": "gear", "machine": "gear", "engine": "gear",
         "search": "lens", "sieve": "filter", "security": "lock", "key": "lock", "time": "clock", "timer": "clock", "microphone": "mic", "sound": "wave", "audio": "wave", "signal": "wave", "light": "idea", "bulb": "idea",
         "list": "queue", "buffer": "queue", "power": "energy", "bolt": "energy", "battery": "energy", "heat": "energy", "program": "code", "script": "code", "sensor": "eye", "vision": "eye"}
_LINK = {"feedback": "back", "loop": "back", "return": "back", "backward": "back", "signal": "control", "command": "control", "event": "control", "trigger": "control", "dashed": "control"}


def normalize(obj: dict, pt: bool) -> dict:
    """What the model meant: names matched to parts, loose ends and doubles left out."""
    from .kind_normalize import _rows
    from .normalize import _first, clean, num, slug

    ids: dict[str, str] = {}
    parts: list[dict[str, Any]] = []

    def known(value: Any, table: dict[str, str]) -> str:
        key = str(value or "").strip()
        if not key:                                      # nothing named (a part without an id is not "the one called nothing")
            return ""
        return table.get(key) or table.get(key.lower()) or table.get(slug(key)) or ""

    groups, group_ids = [], {}
    for g in _rows(obj, "groups", "clusters", "sections")[:5]:
        label = clean(_first(g, "label", "name", "title", "id"), 28)
        ident = slug(_first(g, "id") or label)[:32]
        if label and ident and ident not in group_ids.values():
            groups.append({"id": ident, "label": label})
            for k in (str(g.get("id") or ""), ident, label.lower()):
                group_ids[k] = ident
    for r in _rows(obj, "parts", "nodes", "components", "blocks")[:18]:
        label = clean(_first(r, "label", "name", "title", "id"), 28)
        base = slug(_first(r, "id") or label)[:30]
        if not label or not base:
            continue
        ident, k = base, 2
        while any(p["id"] == ident for p in parts):
            ident, k = f"{base[:28]}-{k}", k + 1
        p: dict[str, Any] = {"id": ident, "label": label}
        detail = clean(_first(r, "detail", "description", "role", "note"), 200)
        if detail:
            p["detail"] = detail
        look = str(_first(r, "look", "icon", "type", "kind") or "").lower().strip().replace(" ", "_").replace("-", "_")
        look = _LOOK.get(look, look)
        if look not in LOOKS:                            # the words of the part itself may say what it is
            words = re.findall(r"[a-z]+", label.lower())
            look = next((w if w in LOOKS else _LOOK[w] for w in words if w in LOOKS or w in _LOOK), "")
        if look:
            p["look"] = look
        group = known(_first(r, "group", "cluster", "section"), group_ids)
        if group:
            p["group"] = group
        colour = str(_first(r, "color", "colour") or "").lower().strip()
        if colour in COLOURS:
            p["color"] = colour
        parts.append(p)
        for key in (str(r.get("id") or ""), ident, label, label.lower()):
            ids.setdefault(key, ident)
    links, seen = [], set()
    for r in _rows(obj, "links", "edges", "connections", "arrows"):
        a, b = known(_first(r, "from", "source", "start"), ids), known(_first(r, "to", "target", "end"), ids)
        if not a or not b or a == b or (a, b) in seen or len(links) == 30:
            continue
        seen.add((a, b))
        link = {"from": a, "to": b}
        label = clean(_first(r, "label", "text", "name"), 24)
        kind = str(_first(r, "kind", "type", "style") or "").lower().strip()
        kind = _LINK.get(kind, kind)
        links.append({**link, **({"label": label} if label else {}), **({"kind": kind} if kind in ("control", "back") else {})})
    figures = []
    for r in _rows(obj, "figures", "stats", "metrics")[:4]:
        label, unit = clean(_first(r, "label", "name"), 24), clean(_first(r, "unit", "units"), 10)
        figures.append({"label": label or "–", **({"unit": unit} if unit else {})})
    modes: list[dict[str, Any]] = []
    whole = True
    for r in _rows(obj, "modes", "paths", "scenarios", "flows", "routes")[:5]:
        steps = []
        for s in _rows(r, "steps", "path", "sequence")[:14]:
            at = known(_first(s, "at", "part", "node", "id"), ids)
            say = clean(_first(s, "say", "text", "note", "description", "explanation"), 140)
            do = clean(_first(s, "do", "action", "label", "title"), 28) or clean(say, 28)
            if not at or not do:
                continue
            step: dict[str, Any] = {"at": at, "do": do, **({"say": say} if say and say != do else {})}
            row = [num(v) for v in (_first(s, "values", "figures") or [])] if isinstance(_first(s, "values", "figures"), list) else []
            if figures and len(row) >= len(figures) and all(v is not None for v in row[:len(figures)]):
                step["values"] = row[:len(figures)]
            else:
                whole = False
            steps.append(step)
        label = clean(_first(r, "label", "name", "title"), 24) or (f"Caminho {len(modes) + 1}" if pt else f"Way {len(modes) + 1}")
        if steps and all(m["label"] != label for m in modes):
            modes.append({"label": label, "steps": steps})
    if not whole:                                        # a figure that is known at some steps only is no figure
        figures = []
        for m in modes:
            for s in m["steps"]:
                s.pop("values", None)
    used = {p.get("group") for p in parts}
    out: dict[str, Any] = {"parts": parts, "links": links}
    if any(g["id"] in used for g in groups):
        out["groups"] = [g for g in groups if g["id"] in used]
    if modes:
        out["modes"] = modes
        if figures:
            out["figures"] = figures
    return out
