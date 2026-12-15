"""Visual specifications: the schema, the strict validator and small helpers.

A visual is data: ``{"version": 1, "kind": "graph" | "chart" | "orbit", ...}`` as defined by
``visual.schema.json`` next to this file (the same schema the stage page validates again before
drawing). ``checked_proposal`` is the only way a spec reaches the screen. It rejects, rather than
repairs: unknown keys, wrong types, out-of-range or non-finite numbers, markup and control
characters, URLs, duplicate ids or categories, dangling or repeated edges, self-loops and
anything over 64 KB. Nothing executable can be expressed: no code, renderer options, shaders,
file paths, URLs or callbacks.
"""
from __future__ import annotations

import copy
import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

SCHEMA_PATH = Path(__file__).with_name("visual.schema.json")
MAX_BYTES = 65536
KINDS = ("graph", "chart", "orbit")
_URLISH = re.compile(r"\b[a-z][a-z0-9+.-]{1,15}://|\bjavascript:|\bdata:[a-z]+/", re.I)


class VisualError(ValueError):
    """The proposal cannot be shown (the message is safe to show to the user)."""


@lru_cache(maxsize=1)
def schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def branch(kind: str) -> dict:
    """The schema branch for one kind (what a model is asked to produce)."""
    for option in schema()["oneOf"]:
        if option["properties"]["kind"].get("const") == kind:
            return option
    raise VisualError(f"Unsupported visual kind: {kind!r}")


def model_schema(kind: str) -> dict:
    """The branch in the subset local grammars and API providers accept: no regex patterns
    (they are enforced here afterwards), lengths and counts kept."""
    def strip(node: Any) -> Any:
        if isinstance(node, dict):
            return {k: strip(v) for k, v in node.items() if k != "pattern"}
        if isinstance(node, list):
            return [strip(v) for v in node]
        return node
    return strip(branch(kind))


def _check(node: Any, rule: dict, path: str) -> None:
    if "const" in rule:
        if node != rule["const"] or isinstance(node, bool) != isinstance(rule["const"], bool):
            raise VisualError(f"{path} must be {rule['const']!r}.")
        return
    if "enum" in rule:
        if node not in rule["enum"] or isinstance(node, bool):
            raise VisualError(f"{path} must be one of {', '.join(map(str, rule['enum']))}.")
        return
    kind = rule.get("type")
    if kind == "object":
        if not isinstance(node, dict):
            raise VisualError(f"{path} must be an object.")
        props = rule.get("properties", {})
        for key in node:
            if not isinstance(key, str) or (rule.get("additionalProperties") is False and key not in props):
                raise VisualError(f"{path} has an unknown field {str(key)[:32]!r}.")
        for key in rule.get("required", []):
            if key not in node:
                raise VisualError(f"{path} is missing {key!r}.")
        for key, value in node.items():
            _check(value, props[key], f"{path}.{key}")
    elif kind == "array":
        if not isinstance(node, list):
            raise VisualError(f"{path} must be a list.")
        if len(node) < rule.get("minItems", 0):
            raise VisualError(f"{path} needs at least {rule['minItems']} items.")
        if len(node) > rule.get("maxItems", 1 << 30):
            raise VisualError(f"{path} has more than {rule['maxItems']} items.")
        for i, item in enumerate(node):
            _check(item, rule["items"], f"{path}[{i}]")
    elif kind == "string":
        if not isinstance(node, str):
            raise VisualError(f"{path} must be text.")
        if not node.strip():
            raise VisualError(f"{path} is empty.")
        if len(node) > rule.get("maxLength", 1 << 30) or len(node) < rule.get("minLength", 0):
            raise VisualError(f"{path} must be {rule.get('minLength', 0)}-{rule.get('maxLength')} characters.")
        if "pattern" in rule and not re.search(rule["pattern"], node):
            raise VisualError(f"{path} contains characters that are not allowed.")
        if _URLISH.search(node):
            raise VisualError(f"{path} must not contain links.")
    elif kind == "number":
        if isinstance(node, bool) or not isinstance(node, (int, float)) or not math.isfinite(node):
            raise VisualError(f"{path} must be a finite number.")
        if node < rule.get("minimum", -math.inf) or node > rule.get("maximum", math.inf):
            raise VisualError(f"{path} must be between {rule.get('minimum')} and {rule.get('maximum')}.")
    elif kind == "boolean":
        if not isinstance(node, bool):
            raise VisualError(f"{path} must be true or false.")
    else:                                      # pragma: no cover - schema shape guard
        raise VisualError(f"{path}: unsupported schema rule")


def _tidy(node: Any) -> Any:
    """Collapse runs of whitespace in text (a model's line breaks are not content)."""
    if isinstance(node, str):
        return " ".join(node.split())
    if isinstance(node, list):
        return [_tidy(v) for v in node]
    if isinstance(node, dict):
        return {k: _tidy(v) for k, v in node.items()}
    return node


def checked_proposal(proposal: Any) -> dict:
    """Validate an untrusted visual (dict or JSON text) and return a clean copy, or raise VisualError."""
    if isinstance(proposal, (str, bytes)):
        if len(proposal) > MAX_BYTES:
            raise VisualError("The visual is too large.")
        try:
            proposal = json.loads(proposal, parse_constant=lambda c: (_ for _ in ()).throw(VisualError(
                "The visual contains a number that is not finite.")))
        except ValueError as exc:
            raise VisualError(f"The visual is not valid JSON ({str(exc)[:80]}).") from None
    if not isinstance(proposal, dict):
        raise VisualError("A visual must be a JSON object.")
    kind = proposal.get("kind")
    if kind not in KINDS:
        raise VisualError(f"Unsupported visual kind: {str(kind)[:24]!r}.")
    spec = _tidy(copy.deepcopy(proposal))
    try:
        size = len(json.dumps(spec, ensure_ascii=False, allow_nan=False).encode("utf-8"))
    except (TypeError, ValueError):
        raise VisualError("The visual contains values that are not plain data.") from None
    if size > MAX_BYTES:
        raise VisualError("The visual is too large.")
    _check(spec, branch(kind), "visual")
    if kind == "graph":
        ids = [n["id"] for n in spec["nodes"]]
        if len(set(ids)) != len(ids):
            raise VisualError("The diagram repeats a node id.")
        known, seen = set(ids), set()
        for edge in spec["edges"]:
            a, b = edge["source"], edge["target"]
            if a not in known or b not in known:
                raise VisualError("A connection points to a step that does not exist.")
            if a == b:
                raise VisualError("A step cannot connect to itself.")
            if (a, b) in seen:
                raise VisualError("The diagram repeats a connection.")
            seen.add((a, b))
    elif kind == "chart":
        labels = [p["label"] for p in spec["points"]]
        if len(set(labels)) != len(labels):
            raise VisualError("The chart repeats a category.")
    return spec


def item_ids(spec: dict) -> list[str]:
    """Ids the stage reports for selections (graph node ids, chart ``point-<i>``, orbit parts)."""
    kind = spec.get("kind")
    if kind == "graph":
        return [n["id"] for n in spec["nodes"]]
    if kind == "chart":
        return [f"point-{i}" for i in range(len(spec["points"]))]
    if kind == "orbit":
        return ["planet", "satellite", "path"]
    return []


ORBIT_PARTS = {"planet": ("Central body", "Gravity controls the central attraction."),
               "satellite": ("Satellite", "Launch speed is tangential at one unit of distance."),
               "path": ("Orbit path", "A circular path needs speed squared = gravity; "
                                      "speed squared of at least 2 x gravity escapes.")}


def item_label(spec: dict, item_id: str) -> tuple[str, str]:
    """(label, detail) of a selectable item; ('', '') when the id is not part of this spec."""
    kind = spec.get("kind")
    if kind == "graph":
        for n in spec["nodes"]:
            if n["id"] == item_id:
                return n["label"], n["detail"]
    elif kind == "chart" and item_id in item_ids(spec):
        p = spec["points"][int(item_id[6:])]
        return p["label"], f"{format_number(p['value'])} {spec['unit']}"
    elif kind == "orbit" and item_id in ORBIT_PARTS:
        return ORBIT_PARTS[item_id]
    return "", ""


def format_number(value: float) -> str:
    if float(value).is_integer():
        return f"{int(value):,}".replace(",", " ") if abs(value) >= 10000 else str(int(value))
    return f"{value:.6g}"


def describe(spec: dict) -> str:
    """Plain-text description (accessibility and the model's context)."""
    kind = spec.get("kind")
    head = f"{spec.get('title', '')}. {spec.get('summary', '')}".strip()
    if kind == "graph":
        names = {n["id"]: n["label"] for n in spec["nodes"]}
        links = "; ".join(f"{names[e['source']]} -> {names[e['target']]}" for e in spec["edges"][:24])
        return f"Diagram: {head} Steps: {', '.join(names.values())}. Connections: {links}."
    if kind == "chart":
        values = ", ".join(f"{p['label']} {format_number(p['value'])}" for p in spec["points"][:40])
        tag = "illustrative " if spec.get("illustrative") else ""
        return (f"{spec['style'].capitalize()} chart of {tag}values in {spec['unit']}: {head} {values}. "
                f"Source: {spec['source']}.")
    if kind == "orbit":
        return f"Orbit simulation: {head} Launch speed {spec['speed']:.2f}, gravity {spec['gravity']:.2f}."
    return head


def from_legacy_diagram(data: Any) -> dict:
    """Convert an older ```diagram block ({title, root, branches:[{label, leaves}]}) to a v1 graph."""
    if not isinstance(data, dict):
        raise VisualError("A diagram must be a JSON object.")
    clip = lambda s, n: (" ".join(str(s).split()) or "?")[:n]  # noqa: E731
    title = clip(data.get("title") or data.get("root") or "Diagram", 72)
    root = clip(data.get("root") or title, 30)
    nodes = [{"id": "root", "label": root, "detail": clip(title, 200)}]
    edges = []
    branches = data.get("branches")
    if not isinstance(branches, list) or not branches:
        raise VisualError("The diagram has no branches.")
    for bi, item in enumerate(branches[:8]):
        label = item if isinstance(item, str) else (item.get("label") if isinstance(item, dict) else None)
        if not isinstance(label, str) or not label.strip() or len(nodes) >= 20:
            continue
        bid = f"b{bi}"
        nodes.append({"id": bid, "label": clip(label, 30), "detail": clip(f"{root}: {label}", 200)})
        edges.append({"source": "root", "target": bid})
        leaves = item.get("leaves") if isinstance(item, dict) else None
        for li, leaf in enumerate(leaves if isinstance(leaves, list) else []):
            if not isinstance(leaf, str) or not leaf.strip() or len(nodes) >= 20 or len(edges) >= 36:
                continue
            lid = f"b{bi}l{li}"
            nodes.append({"id": lid, "label": clip(leaf, 30), "detail": clip(f"{label}: {leaf}", 200)})
            edges.append({"source": bid, "target": lid})
    spec = {"version": 1, "kind": "graph", "title": title,
            "summary": "Select a part to see where it belongs.", "nodes": nodes, "edges": edges}
    return checked_proposal(spec)
