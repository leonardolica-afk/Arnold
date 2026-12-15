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
from .spec import VisualError, checked_proposal, model_schema

log = logging.getLogger(__name__)

MAX_TOKENS = 1400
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


def extract_json(text: str) -> str:
    """The JSON object in a reply (tolerates a code fence or a stray sentence around it)."""
    text = (text or "").strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fence:
        return fence.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise VisualError("The model did not return a visual.")
    return text[start:end + 1]


def finish(kind: str, raw: str, illustrative: bool = False, portuguese: bool = False) -> dict:
    """Parse + validate one model reply into a spec (raises VisualError)."""
    try:
        obj = json.loads(extract_json(raw))
    except ValueError as exc:
        raise VisualError(f"The visual was not valid JSON ({str(exc)[:60]}).") from None
    if not isinstance(obj, dict):
        raise VisualError("A visual must be a JSON object.")
    obj.setdefault("version", 1)                 # constants a model may leave out
    obj.setdefault("kind", kind)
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
            if result.get("kind") == "bad_request" and not job["plain"]:
                job["plain"] = True                # provider without json_schema support: plain prompt once
                self._send()
                return
            self.failed.emit(token, result.get("error") or "The model could not draw it.")
            return
        raw = result.get("text", "")
        try:
            spec = finish(job["kind"], raw, job["illustrative"], job["portuguese"])
        except VisualError as exc:
            if job["repaired"]:
                log.info("visual pass gave up after one repair: %s", exc)
                self.failed.emit(token, str(exc))
                return
            job["repaired"] = True
            job["messages"] = job["messages"] + [
                {"role": "assistant", "content": raw[:6000]},
                {"role": "user", "content": f"That is not valid: {exc} Return the corrected JSON object only."}]
            self._send()
            return
        self.done.emit(token, spec)
