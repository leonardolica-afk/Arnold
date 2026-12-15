"""The structured visual pass: one bounded request to the current reasoning model.

Runs only after the normal answer has finished (the answer's latency is untouched), on the same
endpoint the answer used (no other model, no other conversation). The request carries the
question, the answer and the schema branch of the one kind needed:

* local llama-server and OpenAI-compatible APIs: ``response_format`` json_schema with the branch
  in the subset grammars accept (``spec.model_schema``: no regex patterns); the prompt also
  states every field, limit and unit;
* if the provider rejects ``response_format`` (HTTP 400), the same request is sent once more
  without it;
* the reply is validated by ``checked_proposal``; a recoverable failure gets exactly one repair
  request with the validation error. Then it stops: the text answer always stands.

Factual values never come from here: example charts are forced to ``illustrative: true`` with
the source "Illustrative example", and a factual chart is only ever built from the user's own
values (``data.py``).
"""
from __future__ import annotations

import json
import logging
import re
from typing import Optional

from PySide6.QtCore import QObject, Signal

from ..llm.protocol import json_schema_format
from . import claims
from .spec import VisualError, checked_proposal, model_schema

log = logging.getLogger(__name__)

MAX_TOKENS = 3000            # room for reasoning models, which think before they write the JSON
# Errors that may mean "this provider/model does not take response_format json_schema" (400, 422,
# a grammar the local server could not build...): the same request once more without it.
PLAIN_RETRY_KINDS = ("bad_request", "protocol", "server")
GRAPH_RULES = """You turn an explanation into a small interactive diagram for Arnold's screen.
Return exactly one JSON object and nothing else (no prose, no code fences).
Fields:
- "version": 1
- "kind": "graph"
- "title": short title, at most 72 characters
- "summary": one sentence, at most 210 characters, saying what the diagram shows; invite the user to select a step
- "nodes": 3 to 12 objects {"id", "label", "detail"}
  - "id": lowercase letters, digits, "_" or "-", starting with a letter, at most 32 characters (e.g. "mic", "stt_model")
  - "label": 1 to 4 words, at most 30 characters
  - "detail": one plain sentence, at most 200 characters, on that step's role
- "edges": objects {"source", "target"} with node ids, pointing in the direction of flow or dependency;
  no self-links, no duplicates, at most 24
Rules: plain text only (no "<" or ">", no links, no markdown). Write in the language of the question.
Include only what the explanation supports; do not invent facts. For a large subject give an overview."""

EDIT_RULES = """You update an interactive diagram on Arnold's screen.
Apply the user's requested change to the current diagram and return the complete updated diagram as one
JSON object (same fields and limits; keep the ids of unchanged nodes). Nothing else: no prose, no code fences.
Limits: 2 to 20 nodes, 1 to 36 edges, ids lowercase starting with a letter, labels at most 30 characters,
details at most 200, title at most 72, summary at most 210. No "<", ">" or links."""

CHART_RULES = """You make a small ILLUSTRATIVE example chart (the user asked for an example, not for real data).
Return exactly one JSON object and nothing else:
- "version": 1, "kind": "chart"
- "title": at most 72 characters
- "summary": one sentence, at most 210 characters, describing the shape of the example
- "style": "line" for an ordered trend, "bar" for comparing categories
- "unit": the unit of the values, at most 16 characters (e.g. "s", "%", "units")
- "points": 3 to 24 objects {"label": at most 24 characters, "value": number}
Plain text only, in the language of the question. Arnold labels the chart as illustrative itself."""


def _chart_example_schema() -> dict:
    schema = json.loads(json.dumps(model_schema("chart")))
    for key in ("source", "illustrative"):
        schema["properties"].pop(key, None)
        schema["required"] = [k for k in schema["required"] if k != key]
    schema["properties"]["points"]["maxItems"] = 24
    return schema


_THINK = re.compile(r"<think>.*?(?:</think>|$)", re.S | re.I)


def _objects(text: str):
    """Every balanced top-level ``{...}`` in ``text`` (string-aware), in order."""
    depth, start, in_str, esc = 0, -1, False, False
    for i, ch in enumerate(text):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = depth > 0
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
            if depth == 0:
                yield text[start:i + 1]


def extract_json(text: str) -> str:
    """The JSON object in a reply. Different models wrap it differently: a ``<think>`` block
    (reasoning models), a code fence, a sentence before or after, braces in that prose."""
    text = _THINK.sub("", text or "").strip()
    fence = re.search(r"```(?:json|JSON)?\s*(\{.*?\})\s*```", text, re.S)
    candidates = ([fence.group(1)] if fence else []) + list(_objects(text))
    for candidate in candidates:
        try:
            if isinstance(json.loads(candidate), dict):
                return candidate
        except ValueError:
            continue
    if candidates:
        return max(candidates, key=len)          # let the parser report what is wrong with it
    raise VisualError("The model did not return a visual.")


# -- tolerant reading of a model's graph (shape only; validation stays strict) -------------------
_NODE_KEYS = {"label": ("label", "name", "title", "text"), "detail": ("detail", "details", "description", "desc",
                                                                       "summary", "role", "explanation")}
_EDGE_KEYS = (("source", "target"), ("from", "to"), ("src", "dst"), ("start", "end"))


def _clean(value, limit: int) -> str:
    """Plain one-line text within ``limit`` characters, cut at a word boundary with an ellipsis."""
    text = str(value if value is not None else "")
    text = text.replace("->", "→").replace("<-", "←")
    text = re.sub(r"</?[a-zA-Z][^<>]{0,40}>", "", text)          # markup tags dropped, never rendered
    text = text.replace("<", "‹").replace(">", "›")
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", text)
    text = re.sub(r"\*\*|__|`", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return (cut if len(cut) >= limit // 2 else text[:limit - 1]) + "…"


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9_-]+", "_", str(text).lower()).strip("_-")
    if not s or not s[0].isalpha():
        s = "n" + s
    return s[:32]


def normalize_graph(obj: dict, question: str = "", portuguese: bool = False) -> dict:
    """Bring a model's diagram into the v1 shape without inventing content: common field aliases
    (name/description, from/to, links), ids made valid and unique, text clipped to the limits at a
    word boundary, unknown keys dropped, self-links and duplicate or dangling edges removed. Node
    and edge content is only ever taken from the model's own reply."""
    nodes_in = obj.get("nodes") or obj.get("steps") or obj.get("items") or []
    edges_in = obj.get("edges") or obj.get("links") or obj.get("connections") or []
    if not isinstance(nodes_in, list) or not isinstance(edges_in, list):
        return obj
    nodes, ref = [], {}
    for raw in nodes_in:
        if isinstance(raw, str):
            raw = {"label": raw}
        if not isinstance(raw, dict):
            continue
        label = next((raw[k] for k in _NODE_KEYS["label"] if raw.get(k)), raw.get("id"))
        if not label:
            continue
        detail = next((raw[k] for k in _NODE_KEYS["detail"] if raw.get(k)), label)
        base = _slug(raw.get("id") or label)
        node_id, n = base, 2
        while any(x["id"] == node_id for x in nodes):
            node_id = f"{base[:29]}_{n}"
            n += 1
        nodes.append({"id": node_id, "label": _clean(label, 30), "detail": _clean(detail, 200)})
        for key in (raw.get("id"), label):
            if key is not None:
                ref.setdefault(str(key), node_id)
                ref.setdefault(str(key).lower(), node_id)
    edges, seen = [], set()
    for raw in edges_in:
        if isinstance(raw, (list, tuple)) and len(raw) == 2:
            a, b = raw
        elif isinstance(raw, dict):
            a, b = next(((raw.get(s), raw.get(t)) for s, t in _EDGE_KEYS if s in raw and t in raw), (None, None))
        else:
            continue
        a = ref.get(str(a), ref.get(str(a).lower())) if a is not None else None
        b = ref.get(str(b), ref.get(str(b).lower())) if b is not None else None
        if a and b and a != b and (a, b) not in seen:
            seen.add((a, b))
            edges.append({"source": a, "target": b})
    title = obj.get("title") or question or ("Diagrama" if portuguese else "Diagram")
    summary = obj.get("summary") or ("Selecione uma etapa para ver os detalhes." if portuguese else
                                     "Select a step to see its details.")
    return {"version": obj.get("version", 1), "kind": "graph", "title": _clean(title, 72),
            "summary": _clean(summary, 210), "nodes": nodes, "edges": edges}


def finish(kind: str, raw: str, illustrative: bool = False, portuguese: bool = False,
           question: str = "") -> dict:
    """Parse + validate one model reply into a spec (raises VisualError)."""
    try:
        obj = json.loads(extract_json(raw))
    except ValueError as exc:
        raise VisualError(f"The visual was not valid JSON ({str(exc)[:60]}).") from None
    if not isinstance(obj, dict):
        raise VisualError("A visual must be a JSON object.")
    obj.setdefault("version", 1)                 # constants a model may leave out
    obj.setdefault("kind", kind)
    if kind == "graph" and obj.get("kind") in ("graph", "diagram", "flowchart", "flow"):
        obj = normalize_graph(obj, question, portuguese)
    if obj.get("kind") != kind:
        raise VisualError(f"Expected a {kind}, got {str(obj.get('kind'))[:16]!r}.")
    if kind == "chart":
        if not illustrative:
            raise VisualError("Factual charts are built from your values, not by the model.")
        obj["illustrative"] = True
        obj["source"] = "Exemplo ilustrativo" if portuguese else "Illustrative example"
    return checked_proposal(obj)


class VisualComposer(QObject):
    done = Signal(str, dict)          # token, validated spec
    failed = Signal(str, str)         # token, reason (safe to show)

    def __init__(self, client, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.client = client
        self._request = None
        self._token = ""
        self.requests_made = 0        # observable for tests and logs (never more than 3 per visual)

    @property
    def busy(self) -> bool:
        return self._request is not None

    def cancel(self) -> None:
        req, self._request, self._token = self._request, None, ""
        if req is not None:
            req.cancel()

    def start(self, token: str, endpoint, kind: str, question: str, answer: str, *, base: Optional[dict] = None,
              illustrative: bool = False, portuguese: bool = False) -> None:
        self.cancel()
        self._token = token
        answer = claims.strip(answer)                  # never draw from an imaginary "[Screen shows …]"
        if base is not None:
            system = EDIT_RULES
            user = (f"Current diagram:\n{json.dumps(base, ensure_ascii=False)}\n\nRequested change: {question}\n\n"
                    "Return the updated JSON object now.")
            schema = model_schema("graph")
        elif kind == "chart":
            system, schema = CHART_RULES, _chart_example_schema()
            user = f"Request: {question}\n\nAnswer given: {answer[:2000]}\n\nReturn the JSON object now."
        else:
            system, schema = GRAPH_RULES, model_schema("graph")
            user = f"Question: {question}\n\nAnswer: {answer[:3000]}\n\nReturn the diagram JSON object now."
        self._job = {"endpoint": endpoint, "kind": kind, "illustrative": illustrative, "portuguese": portuguese,
                     "question": question,
                     "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                     "format": json_schema_format("arnold_visual", schema), "repaired": False, "plain": False}
        self._send()

    def _send(self) -> None:
        job = self._job
        self.requests_made += 1
        req = self.client.send(job["endpoint"], job["messages"], stream=False, temperature=0.2, max_tokens=MAX_TOKENS,
                               response_format=None if job["plain"] else job["format"])
        self._request = req
        token = self._token
        req.finished.connect(lambda result, r=req, t=token: self._on_finished(r, t, result))

    def _on_finished(self, req, token: str, result: dict) -> None:
        if req is not self._request or token != self._token:
            return                                 # superseded or cancelled
        self._request = None
        req.deleteLater()
        job = self._job
        if not result.get("ok"):
            if result.get("cancelled"):
                return
            if result.get("kind") in PLAIN_RETRY_KINDS and not job["plain"]:
                job["plain"] = True                # provider without json_schema support: plain prompt once
                self._send()
                return
            self.failed.emit(token, result.get("error") or "The model could not draw it.")
            return
        raw = result.get("text", "")
        try:
            spec = finish(job["kind"], raw, job["illustrative"], job["portuguese"], job["question"])
        except VisualError as exc:
            if job["repaired"]:
                log.info("visual pass gave up after one repair: %s", exc)
                self.failed.emit(token, str(exc))
                return
            job["repaired"] = True
            job["messages"] = job["messages"] + [
                {"role": "assistant", "content": raw[:6000] or "(no reply)"},   # some APIs refuse empty turns
                {"role": "user", "content": f"That is not valid: {exc} Return the corrected JSON object only."}]
            self._send()
            return
        self.done.emit(token, spec)
