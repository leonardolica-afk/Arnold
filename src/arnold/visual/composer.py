"""The structured visual pass: a few bounded requests to the model that suits each visual.

By default that is the endpoint the answer used. A job that brings ``hands`` (``router.Hands``) lets each
panel go to the smallest model that can write it, and to the next one up when what came back is no good.
A job has up to three steps:

1. **decide** (only when the cue words did not settle it): a tiny request with a constrained
   schema returns ``{visual, title, panels: [{type, focus}]}``, ``type`` from the catalog;
2. **panels**: a template type (solar system, atom, simulations, shapes, function plots, a globe of
   the countries named) is built locally with no request; any other type gets one request with
   its own narrow schema (``catalog``), the reply is read leniently (``lenient``), mapped onto the
   spec (``normalize``), corrected for the data's shape (``choose.refine_plot``) and validated
   (``spec.checked_proposal``); a failed panel gets one repair request quoting the error;
3. **assemble**: one panel is shown as is, two or three become a ``board``.

Panels are streamed: ``written`` says how far a visual has come (what has been written so far, read as
data), so a long one shows signs of life. Requests per job are capped (``MAX_REQUESTS``; the small model's
own tries do not count, they are short and local). Local llama-server and OpenAI-compatible APIs get
``response_format`` json_schema; a provider that rejects it (HTTP 400/422...) gets the same
request once more without it, and keeps getting plain requests for the rest of the job.

Figures a model supplies are labelled "Approximate figures from the model's knowledge; not
verified"; example charts the user asked for are labelled illustrative; charts of the user's own
values never come from here (``data.py``).
"""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

from ..llm import remote
from ..llm.protocol import json_schema_format
from ..llm.thinking import no_thinking
from . import best, builders, catalog, chem, choose, claims, extract, fit, geo, intent, kind_normalize, kinds, labs, lenient, normalize, router, templates
from .spec import VisualError, checked_proposal, model_schema

log = logging.getLogger(__name__)

MAX_TOKENS = 3000            # room for reasoning models, which think before they write the JSON
API_ROOM = 9000              # on top of that for an API: its thinking counts against the same limit
SMALL_TOKENS = 1200          # the small model only copies out short lists, in a context of 4096 tokens
MAX_REQUESTS = 6             # per job: decide + panels + repairs
WRITTEN_MS = 280             # how often what is being written is looked at
# Errors that may mean "this provider/model does not take response_format json_schema" (400, 422,
# a grammar the local server could not build...): the same request once more without it.
PLAIN_RETRY_KINDS = ("bad_request", "protocol", "server")

EDIT_RULES = """You update an interactive diagram on Arnold's screen.
Apply the user's requested change to the current diagram and return the complete updated diagram as one
JSON object (same fields and limits; keep the ids of unchanged nodes). Nothing else: no prose, no code fences.
Limits: 2 to 20 nodes, 1 to 36 edges, ids lowercase starting with a letter, labels at most 30 characters,
details at most 200, title at most 72, summary at most 210. No "<", ">" or links."""

REVISE_RULES = """You update one panel of an interactive visual on Arnold's screen.
Apply the user's requested change to the current data and return the complete updated panel as one JSON object
with the same fields. Keep everything the change does not touch. Nothing else: no prose, no code fences.
Plain text only, no links, no markup."""

CHART_RULES = """You make a small ILLUSTRATIVE example chart (the user asked for an example, not for real data).
Return exactly one JSON object and nothing else:
- "version": 1, "kind": "chart"
- "title": at most 72 characters
- "summary": one sentence, at most 210 characters, describing the shape of the example
- "style": "line" for an ordered trend, "bar" for comparing categories
- "unit": the unit of the values, at most 16 characters (e.g. "s", "%", "units")
- "points": 3 to 24 objects {"label": at most 24 characters, "value": number}
Plain text only, in the language of the question. Arnold labels the chart as illustrative itself."""


def structured_extra(endpoint) -> Optional[dict]:
    """Request fields for a structured (JSON) request: a local model writes the JSON without thinking first.

    Measured with a 27B reasoning model (Qwen3.8, thinking effort "xhigh" by default): a decide request
    took 6-20 s and a flowchart 55 s with thinking, 3 s and 19 s without, with the same or better content.
    ``chat_template_kwargs`` reaches the chat template of the local llama-server only (templates that have
    no thinking switch ignore it); an API whose word for it is known is asked for a light thought (``llm/remote.py``)."""
    if getattr(endpoint, "kind", "") == "local":
        return no_thinking()
    return remote.fields(getattr(endpoint, "url", ""), getattr(endpoint, "model", ""), "low")[0] or None


_LISTS = ("steps", "events", "nodes", "items", "rows", "points", "objects", "panels", "entries", "cells", "categories", "series", "atoms", "parts",
          "variables", "columns", "inputs", "countries", "markers")
_NAMES = ("label", "name", "title", "note", "text", "date", "id")


def so_far(text: str) -> tuple[int, str]:
    """(things written so far, the name of the last one) of a visual that is still being written. The last thing is
    left out while its own text may be half a word."""
    try:
        obj = lenient.loads_object(text)
    except (lenient.LenientError, RecursionError):
        return 0, ""
    lists = [obj[k] for k in _LISTS if isinstance(obj.get(k), list) and obj[k]]
    if not lists:
        return 0, ""
    longest = max(lists, key=len)
    for item in reversed(longest[:-1]):
        if isinstance(item, dict):
            name = next((str(item[k]) for k in _NAMES if isinstance(item.get(k), (str, int, float)) and str(item[k]).strip()), "")
        elif isinstance(item, list):
            name = next((str(c) for c in item if isinstance(c, str) and c.strip()), "")
        else:
            name = str(item)
        if name:
            return len(longest) - 1, normalize.clean(name, 60)
    return len(longest) - 1, ""


def context_text(job_question: str, answer: str, limit: int, screen: str = "", notes: str = "") -> str:
    """The question and, when it exists, the answer, for a structured request. Before the answer (an
    explicit request draws first, so the answer can talk about what is really on screen) the model fills
    the visual from well-established knowledge, approximate figures rounded. ``screen``: the visual on
    screen when the user asked, which "this" and "it" refer to ("split this into a timeline"). ``notes``: from the owner's own
    notes. They are never called the answer: until 0.98 they were, and "a photo of a director" was answered with the owner's studies."""
    shown = (f"\n\nOn screen when the user asked (\"this\" or \"it\" in the question means this visual): "
             f"{screen[:700]}") if screen.strip() else ""
    if notes.strip():
        own = ("\n\nFrom the user's own notes (what is headed \"About the user\" holds for the user alone, never for anybody else the "
               f"question names; add nothing to it):\n{notes[:limit]}")
        told = f"\n\nAnswer: {answer[:limit]}" if answer.strip() else "\n\n(No answer has been written yet. What is not about the user comes from well-established knowledge.)"
        return f"Question: {job_question}{shown}{own}{told}"
    if answer.strip():
        return f"Question: {job_question}{shown}\n\nAnswer: {answer[:limit]}"
    return (f"Question: {job_question}{shown}\n\n(No answer has been written yet: use well-established knowledge "
            "about the question; round figures you only know approximately.)")


def announced(answer: str, limit: int = 2500) -> str:
    """Arnold's reply to an edit request, for the edit itself: the change it describes is the change to make.
    The owner's reply said "Added Grok 4.20 at 0.22" and the chart drew Llama 4.1 at 0.251, because the edit was
    sent the request alone ("add one more model") and picked a model of its own."""
    if not answer.strip():
        return ""
    return ("\n\nArnold's reply to this request (it says what the change is: make exactly that change, with the "
            f"names and values it gives):\n{answer[:limit]}")


def _chart_example_schema() -> dict:
    schema = json.loads(json.dumps(model_schema("chart")))
    for key in ("source", "illustrative"):
        schema["properties"].pop(key, None)
        schema["required"] = [k for k in schema["required"] if k != key]
    schema["properties"]["points"]["maxItems"] = 24
    return schema


def extract_json(text: str) -> str:
    """The JSON object in a reply, as text (kept for callers that want the raw object)."""
    try:
        return json.dumps(lenient.loads_object(text), ensure_ascii=False)
    except lenient.LenientError as exc:
        raise VisualError("The model did not return a visual.") from exc


def _read(raw: str) -> dict:
    try:
        return lenient.loads_object(raw)
    except lenient.LenientError:
        raise VisualError("The model did not return a visual.") from None
    except RecursionError:
        raise VisualError("The visual is nested too deeply.") from None


# -- one reply -> one spec ------------------------------------------------------------------------
def finish(kind: str, raw: str, illustrative: bool = False, portuguese: bool = False,
           question: str = "") -> dict:
    """Parse + validate one reply for the v1 kinds ("graph", or an illustrative "chart") (raises VisualError)."""
    obj = _read(raw)
    obj.setdefault("version", 1)                 # constants a model may leave out
    obj.setdefault("kind", kind)
    if kind == "graph" and obj.get("kind") in ("graph", "diagram", "flowchart", "flow", "mindmap", "mind_map"):
        spec = normalize.normalize_graph(obj, "graph", question=question, pt=portuguese)
        spec["version"] = obj.get("version") if obj.get("version") in (1, 2) else 1
        obj = spec
    if obj.get("kind") != kind:
        raise VisualError(f"Expected a {kind}, got {str(obj.get('kind'))[:16]!r}.")
    if kind == "chart":
        if not illustrative:
            raise VisualError("Factual charts are built from your values, not by the model.")
        obj["illustrative"] = True
        obj["source"] = normalize.EXAMPLE_SOURCE[portuguese]
    return checked_proposal(obj)


def _copied_series(spec: dict) -> bool:
    """Two named series with the same three or more values: one was copied from the other."""
    seen = set()
    for s in spec.get("series") or []:
        values = tuple(s.get("values") or [])
        if len([v for v in values if v is not None]) >= 3 and len(set(values)) > 1:
            if values in seen:
                return True
            seen.add(values)
    return False


def finish_panel(type_id: str, raw: str, *, question: str = "", answer: str = "", pt: bool = False,
                 title: str = "", focus: str = "", illustrative: bool = False, last: bool = False,
                 keep: bool = False, source: str = "") -> dict:
    """One reply for one catalog type -> a validated, data-checked spec (raises VisualError).
    ``keep``: the user named this chart type, so the data check keeps it whenever it can be drawn."""
    entry = catalog.CATALOG[type_id]
    obj = _read(kind_normalize.tex_escapes(raw) if entry.get("tex") else raw)     # "\\frac" with one backslash is a form feed
    source = normalize.EXAMPLE_SOURCE[pt] if illustrative else (source or None)
    spec = normalize.normalize(type_id, obj, pt=pt, question=question, title=title, summary=focus, source=source,
                               illustrative=illustrative)
    if spec is None:
        raise VisualError(f"The {type_id.replace('_', ' ')} could not be read.")
    if catalog.copies_example(spec, question):
        raise VisualError("This repeats the format example. Answer about the user's question with its own content.")
    if "pattern only" in spec.get("title", "").lower():       # the example's marker, kept with new content
        spec["title"] = re.sub(r"\s*\(?pattern only\)?", "", spec["title"], flags=re.I).strip() or type_id.capitalize()
    if entry["kind"] == "graph" and last and len(spec["nodes"]) > 20:
        keep = {n["id"] for n in spec["nodes"][:20]}            # last attempt: the first 20 steps rather than none
        spec["nodes"] = spec["nodes"][:20]
        spec["edges"] = [e for e in spec["edges"] if e["source"] in keep and e["target"] in keep][:36]
    if entry["kind"] == "plot":
        spec = choose.drop_headers(spec)
        if choose.mixed_up(spec):
            raise VisualError("The categories repeat the series names. Put the compared items (for example the "
                              "countries) in categories and one series per measure.")
        if not illustrative and _copied_series(spec):
            # measured with a 27B model and web figures: "Real Compensation" repeated the productivity values
            raise VisualError("Two series have exactly the same values. Give each series its own figures from the "
                              "material, or leave out a series it gives no figures for.")
        if choose.synthetic(spec) and not illustrative:
            raise VisualError("These values look made up (straight lines from the same start). Use real "
                              "approximate figures, or choose a diagram instead of a chart.")
        spec = choose.refine_plot(spec, keep=keep)
        if not keep:
            spec = best.pick(spec, question)                    # the form these figures and this question ask for
        parts = choose.split_scales(spec)
        if len(parts) > 1:                                      # one panel per measure, never a hidden bar
            return checked_proposal({"version": 2, "kind": "board", "title": spec["title"],
                                     "summary": spec["summary"], "panels": [checked_proposal(p) for p in parts]})
    if entry["kind"] in ("globe", "map") and not (spec.get("countries") or spec.get("markers") or spec.get("arcs")):
        raise VisualError("No known country or place was named (use English country names).")
    if entry["kind"] == "map":
        spec = best.pick(spec, question)
    return checked_proposal(spec)


def local_panel(type_id: str, question: str, answer: str, pt: bool) -> Optional[dict]:
    """A panel built without the model, or None when this type needs the model's content."""
    entry = catalog.CATALOG.get(type_id)
    if entry is None:
        return None
    if entry["kind"] == "sim":
        return templates.simulation(entry["sim"], {}, pt)
    if type_id == "lab":
        hit = labs.match(question)
        return labs.open_for(hit[0], question, "pt" if pt else "en") if hit else None
    if type_id in ("logic", "calendar", "sheet", "math"):      # what the message itself holds needs no model
        build = {"logic": builders.logic, "calendar": builders.calendar, "sheet": builders.sheet, "math": builders.equation}[type_id]
        return build(question, pt)
    if entry["kind"] == "orbit":
        from .planner import orbit_spec
        return orbit_spec(portuguese=pt)
    if type_id == "solar_system":
        return templates.solar_system(templates.planet_in(question) or None, pt)
    if type_id == "atom":
        z = templates.element_in(question) or templates.element_in(answer[:400])
        return templates.atom(z, pt) if z else None
    if type_id == "shapes":
        names = templates.shapes_in(question) or templates.shapes_in(answer[:600])
        return templates.shapes(names, pt) if names or re.search(r"\b(shapes?|solids?|formas|s[oó]lidos)\b",
                                                                 question, re.I) else None
    if type_id == "function":
        exprs = templates.expressions_in(question)
        lo, hi = templates.range_in(question)
        return templates.function_plot(exprs, lo, hi, pt) if exprs else None
    if type_id == "molecule":
        key = chem.molecule_in(question) or (chem.molecule_in(answer[:400]) if answer else None)
        return chem.molecule(key, pt) if key else None
    if type_id == "surface":
        exprs = templates.surface_expressions_in(question)
        lo, hi = templates.range_in(question)
        return templates.surface_plot(exprs[0], lo, hi, pt) if exprs else None
    if type_id in ("globe", "map"):
        ids = geo.mentioned(question) or geo.fuzzy_mentioned(question)
        if not ids and fit.LOCATION.search(question or ""):
            ids = geo.mentioned(answer[:1500])[:6]     # "where is the Eiffel Tower?": the answer names France
        regions = []
        if not ids:
            regions = [r for r in fit.signals(question).regions if fit.region_members(r)]
            ids = list(dict.fromkeys(c for r in regions for c in fit.region_members(r)))
        if type_id == "map" and (len(ids) < 2 or not fit.LOCATION.search(question or "")):
            return None                                # a map of values by country needs the model's figures
        title = (" e " if pt else " and ").join(fit.region_title(r, pt) for r in regions)
        return templates.globe_for(ids, pt, title=title, flat=type_id == "map", region=bool(regions)) if ids else None
    return None


# -- the job ---------------------------------------------------------------------------------------
@dataclass
class Job:
    question: str
    answer: str = ""
    pt: bool = False
    panels: Optional[list] = None          # [(type_id, focus)]; None = ask the model (decide)
    decide_types: Optional[list] = None    # restrict the decide catalog
    force: bool = False                    # explicit request: draw something even if decide says no
    title: str = ""
    base: Optional[dict] = None            # graph edit: the current diagram
    revise: Optional[tuple] = None         # (type_id, current spec): edit of another panel type
    illustrative: bool = False             # legacy example chart
    screen: str = ""                       # the visual on screen the request refers to ("split this into...")
    source: str = ""                       # the source label when the figures come from web results
    notes: str = ""                        # what the owner's own notes say about it: beside the answer, never as the answer
    settled: bool = False                  # the forms were chosen for this very subject: not second-guessed from the wording
    signals: Optional[fit.Signals] = None  # what the question and answer offer a picture (``fit``)
    hands: Optional[router.Hands] = None   # who may write it (None: the endpoint of the job, for everything)
    # running state
    choice: Optional[router.Choice] = None # who writes the current panel, and who would be next
    since: float = 0.0                     # when its writing began
    made: list = field(default_factory=list)   # per panel built: who wrote it, how much work it was, how long it took
    built: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    index: int = 0
    stage: str = ""
    repaired: bool = False
    plain: bool = False
    requests: int = 0

    @property
    def told(self) -> str:
        """Everything a drawing may take its facts from."""
        return "\n".join(t for t in (self.answer, self.notes) if t and t.strip())


class VisualComposer(QObject):
    done = Signal(str, dict)          # token, validated spec
    failed = Signal(str, str)         # token, reason (safe to show)
    skipped = Signal(str)             # token: the model decided no visual is needed
    drawing = Signal(str)             # token: a visual is being written (past "should I draw?"), once per job
    written = Signal(str, int, str)   # token, things written so far, the name of the last one (a panel in progress)

    def __init__(self, client, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.client = client
        self._request = None
        self._token = ""
        self._job: Optional[Job] = None
        self._endpoint = None
        self._messages: list = []
        self._format = None
        self._tokens = MAX_TOKENS
        self.rest: list = []          # further visuals of the finished job (a lesson fills the stage: never on a board)
        self._makers: list = []       # of the finished job: (kind, title, who made it) of every panel
        self.requests_made = 0        # observable for tests and logs
        self._look = QTimer(self)     # while a panel is streamed: what is there so far
        self._look.setSingleShot(True)
        self._look.setInterval(WRITTEN_MS)
        self._look.timeout.connect(self._say_written)
        self._said = (0, "")

    @property
    def busy(self) -> bool:
        return self._job is not None

    @property
    def job(self) -> Optional[Job]:
        """What is being drawn (None at rest)."""
        return self._job

    def made(self, spec: dict) -> dict:
        """Who wrote this visual of the finished job: {"by", "model", "level", "why", "seconds", "remote"}; of several views, the
        one that took the most. Empty when no model was needed."""
        views = [(v.get("kind"), v.get("title")) for v in (spec["panels"] if spec.get("kind") == "board" else [spec])]
        written = [m for kind, title, m in self._makers if (kind, title) in views and m.get("by") not in (None, "none")]
        if not written:
            return {}
        chief = max(written, key=lambda m: (m["by"] == "frontier", m["by"] == "big", m["level"]))
        return dict(chief, seconds=round(sum(m["seconds"] for m in written), 1), remote=any(m["remote"] for m in written))

    def cancel(self) -> None:
        req, self._request, self._token, self._job = self._request, None, "", None
        self._look.stop()
        if req is not None:
            req.cancel()

    # Backwards-compatible entry used by ChatSession before the catalog existed.
    def start(self, token: str, endpoint, kind: str, question: str, answer: str, *, base: Optional[dict] = None,
              illustrative: bool = False, portuguese: bool = False) -> None:
        if kind == "chart" and illustrative:
            job = Job(question, answer, portuguese, panels=[], illustrative=True)
        elif base is not None:
            job = Job(question, answer, portuguese, panels=[], base=base)
        else:
            job = Job(question, answer, portuguese, panels=[("flowchart", "")])
        self.run(token, endpoint, job)

    def run(self, token: str, endpoint, job: Job) -> None:
        self.cancel()
        self.rest, self._makers = [], []
        self._token, self._endpoint, self._job = token, endpoint, job
        job.hands = job.hands or router.Hands(endpoint)
        if job.illustrative or job.base is not None or job.revise is not None:      # a change to one visual: the answering model
            job.choice, job.since = router.Choice("big", "a change to a visual~uma mudança num visual"), time.monotonic()
        job.answer = claims.strip(job.answer or "")      # never draw from an imaginary "[Screen shows …]"
        job.signals = fit.signals(intent.fix_typos(job.question), job.told)
        job.signals.ahead = not job.told.strip()        # drawn before the answer: the question decides
        if job.illustrative:
            self._ask(CHART_RULES, f"{context_text(job.question, job.answer, 2000, job.screen)}\n\n"
                                   "Return the JSON object now.", _chart_example_schema(), "example")
        elif job.base is not None:
            self._ask(EDIT_RULES, f"Current diagram:\n{json.dumps(job.base, ensure_ascii=False)}\n\nRequested change: "
                                  f"{job.question}{announced(job.answer)}\n\nReturn the updated JSON object now.",
                      model_schema("graph"), "edit")
        elif job.revise is not None:
            type_id, current = job.revise
            entry = catalog.CATALOG[type_id]
            self._ask(REVISE_RULES + "\n" + catalog.compose_prompt(type_id),
                      f"Current panel:\n{json.dumps(current, ensure_ascii=False)[:14000 if entry.get('tokens') else 6000]}\n\nRequested change: "
                      f"{job.question}{announced(job.answer)}{_today_line(type_id)}\n\nReturn the updated JSON object now.", entry["schema"],
                      "revise", entry.get("tokens", MAX_TOKENS))
        elif job.panels is None:
            # Only the types that fit this question and answer are offered (a location never gets a
            # flowchart, a story without figures never gets a chart); none fit: no request at all.
            types = [t for t in (job.decide_types or fit.allowed(job.signals, job.force))
                     if fit.fits(t, job.signals, job.force)]
            if not types:
                log.info("decide: no visual type fits this question and answer")
                self._skip()
                return
            job.decide_types = types
            hint = fit.best(job.signals, job.force)
            note = f"Arnold's own reading suggests: {hint}.\n\n" if hint else ""
            self._ask(catalog.decide_prompt(types),
                      f"{context_text(job.question, job.answer, 1500, job.screen, job.notes)}\n\n{note}Return the JSON "
                      "object now.", catalog.decide_schema(types), "decide")
        else:
            job.panels = job.panels if job.settled else fit.check_panels(job.panels, job.signals, job.force) or job.panels
            self._next_panel()

    def _skip(self) -> None:
        token = self._token
        self._job = None
        self.skipped.emit(token)

    # -- requests ----------------------------------------------------------------------------------
    def _ask(self, system: str, user: str, schema: Optional[dict], stage: str, tokens: int = MAX_TOKENS) -> None:
        job = self._job
        self._tokens = tokens
        if job.requests >= MAX_REQUESTS:
            self._finish()
            return
        if stage != "decide" and job.stage in ("", "decide"):
            self.drawing.emit(self._token)          # from here on something is really being drawn
        job.stage = stage
        self._messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        self._format = json_schema_format("arnold_visual", schema) if schema else None
        self._send()

    @property
    def _small(self) -> bool:
        """The small model is at work: short, local, and never the last word."""
        job = self._job
        return job is not None and job.stage == "panel" and job.choice is not None and job.choice.who == "small"

    def _send(self) -> None:
        job = self._job
        job.requests += 0 if self._small else 1
        self.requests_made += 1
        endpoint = self._endpoint
        remote = getattr(endpoint, "kind", "") == "api"
        streamed = job.stage in ("panel", "revise", "edit")
        # an API that refused the full request gets the barest one: some models take no schema, no temperature of their
        # own choosing or another name for the token limit
        bare = job.plain and remote
        req = self.client.send(endpoint, self._messages, stream=streamed, temperature=None if bare else 0.2,
                               max_tokens=None if bare else min(self._tokens, SMALL_TOKENS) if self._small else
                               self._tokens + (API_ROOM if remote else 0),
                               response_format=None if job.plain else self._format, extra=None if bare else structured_extra(endpoint))
        self._request, self._said = req, (0, "")
        token = self._token
        if streamed:
            req.delta.connect(lambda _chunk, r=req: self._look.start() if r is self._request and not self._look.isActive() else None)
        req.finished.connect(lambda result, r=req, t=token: self._on_finished(r, t, result))

    def _say_written(self) -> None:
        if self._job is None or self._request is None:
            return
        now = so_far(self._request.text)
        if now != self._said and now[0]:
            self._said = now
            self.written.emit(self._token, *now)

    def _on_finished(self, req, token: str, result: dict) -> None:
        if req is not self._request or token != self._token or self._job is None:
            return                                 # superseded or cancelled
        self._request = None
        self._look.stop()
        req.release()
        job = self._job
        if not result.get("ok"):
            if result.get("cancelled"):
                return
            if result.get("kind") in PLAIN_RETRY_KINDS and not job.plain and self._format is not None:
                job.plain = True                   # provider without json_schema support: plain from now on
                job.requests -= 1                  # the same request, not a new attempt
                self._send()
                return
            job.errors.append(result.get("error") or "The model could not draw it.")
            if job.stage == "panel" and self._hand_over():
                return
            if job.stage == "panel":
                job.index += 1
                job.repaired = False
                self._next_panel()
            elif job.stage == "decide" and job.force and fit.best(job.signals, True):
                job.panels = [(fit.best(job.signals, True), "")]      # Arnold's own choice, never a default type
                self._next_panel()
            else:
                self._finish()
            return
        raw = result.get("text", "")
        handler = {"decide": self._on_decide, "panel": self._on_panel, "edit": self._on_single,
                   "revise": self._on_single, "example": self._on_single}[job.stage]
        handler(raw)

    def _repair(self, raw: str, exc: Exception) -> bool:
        """One repair request quoting the error; False when the repair was already used (the small model gets none:
        the next one up is the better use of the time)."""
        job = self._job
        if job.repaired or self._small or job.requests >= MAX_REQUESTS:
            return False
        job.repaired = True
        self._messages = self._messages + [
            {"role": "assistant", "content": raw[:6000] or "(no reply)"},   # some APIs refuse empty turns
            {"role": "user", "content": f"That is not valid: {exc} Return the corrected JSON object only."}]
        self._send()
        return True

    def _hand_over(self) -> bool:
        """The same panel, asked of the next model up from the start; False when there is none (or no request left)."""
        job = self._job
        after = job.choice.then if job.choice is not None else ()
        after = tuple(w for w in after if job.hands.get(w) is not None)
        if not after or job.requests >= MAX_REQUESTS:
            return False
        log.info("panel %s goes from the %s model to the %s one", job.panels[job.index][0], job.choice.who, after[0])
        job.choice = router.Choice(after[0], job.choice.why, after[1:])
        self._endpoint, job.repaired, job.plain = job.hands.get(after[0]), False, False
        self._messages = self._messages[:2]              # the question again, without the other one's attempt
        self._send()
        return True

    # -- stages ------------------------------------------------------------------------------------
    def _on_decide(self, raw: str) -> None:
        job = self._job
        panels: list = []
        visual = True
        try:
            obj = lenient.loads_object(raw)
            visual = obj.get("visual") not in (False, "false", "no", 0)
            job.title = normalize.clean(obj.get("title"), 72) or job.title
            seq = obj.get("panels") or obj.get("visuals") or ([obj] if obj.get("type") else [])
            for p in seq if isinstance(seq, list) else []:
                t = p.get("type") if isinstance(p, dict) else p
                t = _catalog_type(t)
                if t and t not in [x for x, _ in panels]:
                    panels.append((t, normalize.clean(p.get("focus") if isinstance(p, dict) else "", 120)))
        except lenient.LenientError:
            visual, panels = job.force, []
        if not visual and not job.force:
            self._skip()
            return
        # the same reading as the fit veto (a measured flow such as energy counts; "seventy percent" is a figure)
        measurable = job.signals.quantities if job.signals is not None else choose.quantitative(job.question, job.told)
        if not job.force and not measurable:
            # nothing measurable was asked or answered: a data chart could only hold invented numbers
            dropped = [t for t, _ in panels if t in catalog.DATA_TYPES and catalog.CATALOG[t]["kind"] != "map"]
            if dropped:
                log.info("decide: data panels %s dropped (nothing quantitative)", dropped)
            panels = [(t, f) for t, f in panels if t not in dropped]
            if not panels and dropped:
                self._skip()
                return
        chosen = [t for t, _ in panels]
        panels = fit.check_panels(panels, job.signals, job.force)
        if [t for t, _ in panels] != chosen:
            log.info("decide: model chose %s; kept %s (types must fit the question)", chosen, [t for t, _ in panels])
        if not panels:
            best = fit.best(job.signals, job.force)
            if best is None:
                self._skip()                               # nothing fits: no visual rather than a wrong one
                return
            panels = [(best, "")]
        job.panels = panels[:4]
        self._next_panel()

    def _next_panel(self) -> None:
        job = self._job
        while job.index < len(job.panels):
            type_id, focus = job.panels[job.index]
            spec = None
            try:
                spec = local_panel(type_id, job.question, job.told, job.pt)
                if spec is not None:
                    spec = checked_proposal(spec)
            except VisualError as exc:
                log.info("template %s not usable: %s", type_id, exc)
                spec = None
            if spec is not None:
                job.built.append(spec)
                job.made.append({"by": "none"})
                job.index += 1
                continue
            entry = catalog.CATALOG[type_id]
            if entry["schema"] is None or job.requests >= MAX_REQUESTS:
                job.index += 1
                continue
            job.repaired = False
            work = router.estimate(type_id, job.question, job.told, len(job.panels))
            job.choice = router.choose(work, holds_it=router.holds(type_id, job.signals), small=job.hands.small is not None,
                                       frontier=job.hands.frontier is not None)
            if job.choice.who == "none":                  # a type that is usually ready-made, but not this time
                job.choice = router.Choice("big", job.choice.why)
            self._endpoint, job.since = job.hands.get(job.choice.who), time.monotonic()
            log.info("panel %s: %s; written by the %s model", type_id, job.choice.why.split("~")[0], job.choice.who)
            focus_line = f"\nThis panel shows: {focus}" if focus else ""
            self._ask(catalog.compose_prompt(type_id),
                      f"{context_text(job.question, job.answer, 3000, job.screen, job.notes)}{focus_line}{_today_line(type_id)}\n\n"
                      "Return the JSON object now.", entry["schema"], "panel", entry.get("tokens", MAX_TOKENS))
            return
        self._finish()

    def _on_panel(self, raw: str) -> None:
        job = self._job
        type_id, focus = job.panels[job.index]
        try:
            named = job.signals is not None and job.signals.named == type_id
            spec = finish_panel(type_id, raw, question=job.question, answer=job.told, pt=job.pt,
                                title=job.title if len(job.panels) == 1 else "", focus=focus, last=job.repaired,
                                keep=named, source=job.source)
            if self._small and not router.grounded(spec, f"{job.question}\n{job.told}"):
                raise VisualError("It holds something the answer does not say.")
        except VisualError as exc:
            if self._repair(raw, exc) or self._hand_over():
                return
            log.info("panel %s given up after one repair: %s", type_id, exc)
            job.errors.append(str(exc))
            self._extracted(type_id)
            job.index += 1
            self._next_panel()
            return
        job.built.append(spec)
        job.made.append(self._maker(type_id))
        job.index += 1
        self._next_panel()

    def _maker(self, type_id: str) -> dict:
        """Who wrote the current panel, for the line on its card."""
        job, who = self._job, self._job.choice.who if self._job.choice is not None else "big"
        return {"by": who, "model": str(getattr(self._endpoint, "label", "") or ""), "why": job.choice.why if job.choice else "",
                "level": router.estimate(type_id, job.question, job.told, len(job.panels or ())).level,
                "remote": bool(getattr(self._endpoint, "is_remote", False)),
                "seconds": round(time.monotonic() - (job.since or time.monotonic()), 1)}

    def _extracted(self, type_id: str) -> bool:
        """The model's panel failed: the same type read straight from the answer, when the answer holds it."""
        job = self._job
        try:
            spec = extract.for_type(type_id, job.question, job.told, job.pt)
            if spec is None:
                return False
            spec = checked_proposal(spec)
        except VisualError as exc:
            log.info("answer extraction for %s not usable: %s", type_id, exc)
            return False
        log.info("panel %s read from the answer text (model output unusable)", type_id)
        job.built.append(spec)
        job.made.append({"by": "none"})
        return True

    def _on_single(self, raw: str) -> None:
        job = self._job
        try:
            if job.stage == "example":
                spec = finish("chart", raw, True, job.pt, job.question)
            elif job.stage == "edit":
                spec = finish("graph", raw, False, job.pt, job.question)
            else:
                type_id, _ = job.revise
                spec = finish_panel(type_id, raw, question=job.question, pt=job.pt, last=job.repaired,
                                    source=job.source)
        except VisualError as exc:
            if self._repair(raw, exc):
                return
            log.info("visual pass gave up after one repair: %s", exc)
            job.errors.append(str(exc))
            self._finish()
            return
        job.built.append(spec)
        job.made.append(self._maker(job.revise[0] if job.revise else "bar" if job.stage == "example" else "flowchart"))
        self._finish()

    def _finish(self) -> None:
        job, token = self._job, self._token
        self._job = None
        if job is None:
            return
        self._makers = [(p.get("kind"), p.get("title"), m) for b, m in zip(job.built, job.made)
                        for p in (b["panels"] if b.get("kind") == "board" else [b])]
        job.built = [p for b in job.built for p in (b["panels"] if b.get("kind") == "board" else [b])]
        if not job.built and job.signals is not None and not (job.base or job.revise or job.illustrative or job.settled):
            self._job = job                               # last resort: a fitting type the answer itself holds
            for type_id in fit.ranked(job.signals, job.force)[:4]:
                if self._extracted(type_id):
                    break
            self._job = None
        if not job.built:
            reason = job.errors[-1] if job.errors else "The model could not draw it."
            self.failed.emit(token, reason)
            return
        alone = [p for p in job.built if p["kind"] in kinds.SINGLE]
        if alone and len(job.built) > 1:              # a lesson needs the whole stage: a visual of its own beside the rest
            others = [p for p in job.built if p["kind"] not in kinds.SINGLE]
            first, self.rest = (alone[0], others) if job.built[0] is alone[0] else (others, alone[:1])
            if isinstance(first, dict):
                self.rest = [self._together(job, others)]
                self.done.emit(token, first)
                return
            job.built = first
        if len(job.built) == 1:
            self.done.emit(token, job.built[0])
            return
        self.done.emit(token, self._together(job, job.built))

    @staticmethod
    def _together(job: "Job", panels: list) -> dict:
        """One panel as it is, several as a board."""
        if len(panels) == 1:
            return panels[0]
        job.built = panels
        job.built = fill_map_values(job.built)
        title = job.title or job.built[0]["title"]
        board = {"version": 2, "kind": "board", "title": normalize.clean(title, 72),
                 "summary": normalize.clean(" · ".join(p["title"] for p in job.built), 210),
                 "panels": job.built[:4]}
        try:
            return checked_proposal(board)
        except VisualError as exc:                    # e.g. too large together: show the first panel
            log.info("board not shown (%s); showing its first panel", exc)
            return job.built[0]


def _today_line(type_id: str) -> str:
    """A plan needs to know what day it is; nothing else does."""
    if type_id != "calendar":
        return ""
    now = date.today()
    return f"\n\nToday is {now.isoformat()} ({now:%A})."


def fill_map_values(panels: list) -> list:
    """A map beside a one-series chart of the same countries shows that chart's figures as its colours:
    the same numbers, unit and source label, nothing new (seen with a 27B model: a GDP bar chart and a
    map of the same four countries without a value)."""
    charts = []
    for p in panels:
        if p.get("kind") != "plot":
            continue
        if p.get("categories") and len(p.get("series") or []) == 1:
            charts.append((p, list(zip(p["categories"], p["series"][0]["values"]))))
        elif p.get("items") and not any(i.get("children") for i in p["items"]):
            charts.append((p, [(i["label"], i["value"]) for i in p["items"]]))
    out = []
    for p in panels:
        if p.get("kind") == "map" and p.get("countries") and not any("value" in c for c in p["countries"]):
            for chart, pairs in charts:
                values = {geo.resolve(label): v for label, v in pairs if isinstance(v, (int, float))}
                if all(c["id"] in values for c in p["countries"]):
                    p = dict(p, countries=[dict(c, value=values[c["id"]]) for c in p["countries"]])
                    if chart.get("unit"):
                        p["unit"] = normalize.clean(chart["unit"], 16)
                    if chart.get("source"):
                        p["source"] = normalize.clean(chart["source"], 96)
                    break
        out.append(p)
    return out


_TYPE_ALIASES = {t: [t.replace("_", " ")] for t in catalog.TYPE_IDS}
for _t, _names in normalize.CHART_ALIASES.items():
    if _t in _TYPE_ALIASES:
        _TYPE_ALIASES[_t] = _TYPE_ALIASES[_t] + _names
for _t, _names in normalize.SIM_ALIASES.items():
    _TYPE_ALIASES[_t] = _TYPE_ALIASES[_t] + _names
_TYPE_ALIASES["flowchart"] += ["flow chart", "flow", "process", "algorithm", "diagram", "steps", "fluxograma"]
_TYPE_ALIASES["mind_map"] += ["mindmap", "mind map", "mapa mental", "concept map"]
_TYPE_ALIASES["hierarchy"] += ["tree", "org chart", "taxonomy", "classification"]
_TYPE_ALIASES["globe"] += ["3d globe", "earth", "globo", "world"]
_TYPE_ALIASES["map"] += ["world map", "choropleth", "2d map", "mapa"]
_TYPE_ALIASES["timeline"] += ["time line", "history", "chronology", "linha do tempo"]
_TYPE_ALIASES["compare"] += ["comparison", "comparison table", "table", "versus", "pros and cons"]
_TYPE_ALIASES["stats"] += ["key figures", "kpi", "numbers", "statistics", "infographic"]
_TYPE_ALIASES["solar_system"] += ["planets", "solar", "sistema solar"]
_TYPE_ALIASES["function"] = ["function", "function plot", "curve", "equation", "cartesian", "xy"]
_TYPE_ALIASES["molecule"] += ["molecular model", "ball and stick", "chemical structure", "molecula", "3d molecule"]
_TYPE_ALIASES["surface"] += ["3d surface", "surface plot", "3d plot", "3d function", "superficie"]
_TYPE_ALIASES["model"] += ["3d model", "3d object", "object", "sculpture", "modelo 3d"]
_TYPE_ALIASES["dynamics"] += ["system dynamics", "differential equation", "ode", "time simulation", "dynamic system", "simulation"]
_TYPE_ALIASES["space"] += ["3d scene", "interactive scene", "parametric", "parametric curve", "parametric surface", "3d simulation", "scene", "particles", "vector field"]
_TYPE_ALIASES["system"] += ["system diagram", "architecture", "architecture diagram", "pipeline", "block diagram", "data flow", "how it works", "mechanism", "schematic"]
_TYPE_ALIASES["math"] += ["derivation", "proof", "worked solution", "mathematics", "latex", "steps of a solution"]
_TYPE_ALIASES["motion"] += ["animation", "animated explanation", "manim", "animated scene"]
_TYPE_ALIASES["lesson"] += ["quiz", "exercise", "interactive lesson", "practice"]
_TYPE_ALIASES["logic"] += ["truth table", "logic circuit", "logic gate", "boolean"]
_TYPE_ALIASES["sheet"] += ["spreadsheet", "data sheet", "data table", "planilha"]
_TYPE_ALIASES["calendar"] += ["schedule", "agenda", "planner", "calendario", "study plan"]


def _catalog_type(value) -> Optional[str]:
    """A catalog id from whatever the model wrote ("Bar Chart", "line graph", "flow-chart", "globe 3D")."""
    if not isinstance(value, str):
        return None
    if value in catalog.CATALOG:
        return value
    return normalize.fuzzy(value, _TYPE_ALIASES)
