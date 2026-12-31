"""Decide, per user message, what the visual side of the turn is (pure, no Qt, no model).

``plan(text, mode, current, endpoint_kind)`` -> :class:`Plan` with one ``action``:

``none``      nothing visual (greetings, single facts, translations, code...)
``show``      a complete, validated visual is ready now, built without inference: a chart of
              values the user wrote, or a template (solar system, an atom, a simulation, 3D shapes,
              a function plot, a globe of the countries named). It is attached as the answer
              starts, so it can appear while Arnold is still talking.
``edit``      a change to the visual on screen that needs no model (bars <-> line, another chart
              type for the same data, globe <-> flat map, orbit or simulation parameters).
``reject``    an edit that cannot be applied (e.g. out of range); ``reply`` says why.
``pass``      after the normal answer, the composer builds the visual with the same model:
              ``panels`` names the catalog types when the cue words settle it, otherwise the model
              decides. A pass is promised to the model in the note.
``reopen``    the visual the user cannot see is on the last reply: it is presented again, and ``reply`` says so.
``maybe``     Auto mode: after the answer, if it has substance, the composer runs; the model may
              still decide that no visual helps. Nothing is promised in the note.
Each plan may carry ``note``: context for the model that is never shown in the transcript, and
``focus``: the item to highlight while the answer is given.

A plan may also carry ``extras``: visuals that are ready now and stand beside the main one (the simulation of
the thing a "how does it work?" question asks about, next to its flowchart), and ``pictures`` when the user wants
photographs in the diagram.

What a message says about visuals themselves ("show me something cool", "another one", "where is the diagram?") is
read first (``asks``) and answered without a model: with a guided tour (``tours``), whose words (``says``) and scenes
(``beats``) are ready too, or by drawing what the last reply only described.

``current`` is the verified state of the visual on screen (see ``ChatSession``).
"""
from __future__ import annotations

import copy
import logging
import re
import traceback
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Optional

from ..core import about, learn, meant, orders
from . import asks, best, builders, catalog, charts, choose, claims, data, fit, gallery, geo, grounding, ideas, images, intent, kinds, labs, normalize, sets, tours
from .spec import VisualError, checked_proposal, describe, format_number, item_label, items

log = logging.getLogger(__name__)

MODES = ("off", "request", "auto")
NOTE_PREFIX = "[Screen note: "


def note(*parts: str) -> str:
    """Every note to the model has this one form. A model that echoes it back writes a block
    starting with "[Screen", which ``claims`` hides from the transcript, the voice and the history."""
    return NOTE_PREFIX + " ".join(p.strip() for p in parts if p.strip()) + "]"


# Notes for a visual that does not exist yet are no longer sent: told "a diagram will follow", small
# models wrote their answer for the diagram (numbered steps of their own reasoning) or talked about a
# picture that might never appear. A pass now gets the plain question; only what is really on screen
# (or a change to it) is described to the model. The texts stay for ``claims`` (a model may echo them).
GRAPH_NOTE = note("Arnold will draw a diagram of your explanation after you answer. Explain in a few clear steps; "
                  "keep it short; do not mention the diagram or this note.")
VISUAL_NOTE = note("Arnold will show an interactive visual beside your answer after you reply. Answer normally in "
                   "words; you may mention the visual in a short phrase, but do not describe or draw it and do not "
                   "mention this note.")
SHOWN_NOTE = "An interactive {what} is on screen beside your answer: {desc} You may refer to it in a short phrase; " \
             "call it a {what}, never a different kind of visual (another chart, a map, a heat map, a 3D model) " \
             "and do not promise to draw anything more. Do not describe it at length and do not mention this note."

ORBIT_TEXT = {
    "en": ("What keeps a satellite in orbit?",
           "Change the launch speed or gravity to explore the path. Drag to rotate the view."),
    "pt": ("O que mantém um satélite em órbita?",
           "Mude a velocidade de lançamento ou a gravidade para explorar a trajetória. Arraste para girar."),
}
INSTANT = ("double_slit", "pendulum", "projectile", "vectorscope", "harmonics", "spring", "wave", "orbit",
           "solar_system", "molecule", "atom", "surface", "shapes", "function", "globe")
WHAT = {"globe": "3D globe", "solar_system": "3D model of the solar system", "atom": "3D model of the atom",
        "shapes": "3D view of the shapes", "function": "plot of the function", "orbit": "orbit simulation",
        "molecule": "3D model of the molecule", "surface": "3D surface plot"}
HEAVY = ("lesson", "motion")
# The answer that comes with a lesson or an animation: the words lead in, the visual teaches. No promise is made in
# it (a visual may fail; small models then describe a picture that never came).
HEAVY_NOTE = note("Answer briefly: the main idea in a few sentences a beginner can follow, without exercises, quizzes or "
                  "numbered steps of your own. Do not mention this note.")
LAB_NOTE = "An interactive simulation runs on screen beside your answer: {desc} In a few short sentences say what it shows " \
           "and why it behaves that way, then suggest one control to try. Do not list the controls, do not promise to " \
           "draw anything more and do not mention this note."
# With several views the stage moves from one to the next as the answer reaches its part, so the answer goes in their order.
SET_NOTE = "Beside your answer the stage shows {n} views and moves through them as you speak: {views} Answer in {n} short " \
           "paragraphs, one for each view and in this order, naming in each what that view shows; every figure you give must " \
           "agree with them. Do not list controls, do not promise to draw anything more and do not mention this note."
# An older simulation that a lab does better: the lab takes its place.
BETTER_LAB = {"epicycles": "harmonics", "epicycle_draw": "harmonics", "gravity": "orbit"}
MY_DATA = re.compile(r"\b(my|our|mine|ours|meu|minha|meus|minhas|nosso|nossa|nossos|nossas)\b", re.I)


@dataclass
class Plan:
    action: str = "none"
    kind: Optional[str] = None
    spec: Optional[dict] = None
    note: str = ""
    reply: str = ""
    focus: Optional[str] = None
    edit_of: bool = False              # spec/pass is a new revision of the visual on screen
    illustrative: bool = False
    explicit: bool = False
    panels: Optional[list] = None      # [(catalog type, focus)] for a pass; None = the model decides
    revise: Optional[tuple] = None     # (catalog type, current spec) for a model edit of a v2 panel
    types: list = field(default_factory=list)   # the ranked suggestion (logs, tests)
    family: Optional[str] = None       # the form asked for ("chart", "3d", "sim"): ``fit.FAMILIES``
    question: str = ""                 # the request with its subject, when it borrowed one ("draw it in 3D")
    web_query: str = ""                # search the web for this first and draw from what it finds
    extras: list = field(default_factory=list)  # further visuals that are ready now, shown beside the main one
    pictures: bool = False             # "... with photos": pictures are looked up for its items afterwards
    says: str = ""                     # the whole answer, ready too (a guided tour): no model is asked
    beats: list = field(default_factory=list)   # what the stage does while it is said (``tours``)
    material: str = ""                 # what a visual drawn before the answer is made from (a reply that described it)
    later: bool = False                # asked for "in the background": made by the studio after the answer
    settled: bool = False              # its forms were chosen for this very subject (``composer.Job.settled``)
    refused: bool = False              # the user said that nothing is to be drawn
    own: bool = False                  # a diagram of Arnold itself, from its own record

    @property
    def heavy(self) -> bool:
        """Too long to write before the answer (a lesson, an animation): built after it, in the background."""
        return self.action == "pass" and not self.revise and any(t in HEAVY for t, _ in self.panels or ())


_SCENE_WHAT = {"solar_system": "3D model of the solar system", "atom": "3D model of the atom",
               "shapes": "3D view of the shapes", "molecule": "3D model of the molecule", "model": "3D model",
               "surface": "3D surface plot"}


# everyday names of the chart types (the reply repeated "the bar horizontal chart beside this")
_CHART_NAMES = {"xy": "function plot", "bar_horizontal": "horizontal bar chart", "bar_grouped": "grouped bar chart",
                "bar_stacked": "stacked bar chart", "area_stacked": "stacked area chart", "bar_race": "bar chart race",
                "polar_bar": "polar bar chart", "boxplot": "box plot", "heatmap": "heat map",
                "sankey": "Sankey diagram", "combo": "bar and line chart", "function": "function plot"}


def what_is(spec: dict) -> str:
    """What a spec is, in a few words ("bar chart", "3D globe", "set of 3 visuals")."""
    kind = spec.get("kind")
    if kind == "plot":
        chart = str(spec.get("chart", ""))
        return _CHART_NAMES.get(chart) or charts.SPOKEN.get(chart) or f"{chart.replace('_', ' ')} chart"
    if kind == "scene":
        return _SCENE_WHAT.get(spec.get("scene", ""), "3D view")
    if kind == "board":
        return f"set of {len(spec.get('panels', []))} visuals"
    return {"graph": "diagram", "chart": "chart", "orbit": "orbit simulation", "globe": "3D globe",
            "map": "world map", "sim": "simulation", "stats": "set of key figures", "timeline": "timeline",
            "compare": "comparison table", "proportion": "proportion chart", "code": "code listing", "lab": "simulation",
            "dynamics": "simulation", "system": "animated system diagram", "space": "interactive scene" if spec.get("view") == "flat" else "interactive 3D scene", "math": "worked derivation", "motion": "animated explanation", "lesson": "lesson",
            "logic": "logic circuit with its truth table", "sheet": "table of figures", "calendar": "calendar"}.get(kind, "visual")


# An explicit pass is drawn before the answer (ChatSession._draw_first), so this note is not sent with
# the question: the answer gets shown_note() with the real chart instead. Kept for the one-form check.
EXAMPLE_NOTE = note("An illustrative example chart is labelled as illustrative. Keep the answer short.")


def set_note(spec: dict) -> str:
    """What a set of views shows, in the order the answer should take them."""
    found = sets.views(spec)
    room = 1500 // len(found)
    return SET_NOTE.format(n=len(found), views=" ".join(f"({i + 1}) a {what_is(v)}: {describe(v)[:room].rstrip()}" for i, v in enumerate(found)))


def shown_note(spec: dict, beside: list | tuple = ()) -> str:
    """For the answer after an explicit visual was drawn: what is really on screen, with its figures, and what else
    the reply shows (``beside``)."""
    more = [f"The reply also has an interactive {what_is(s)}, one click away: {describe(s)[:300]}" for s in beside]
    if spec.get("kind") == "board":
        return note(set_note(spec), *more)
    return note(SHOWN_NOTE.format(what=what_is(spec), desc=describe(spec)[:900]), "If you mention figures, use the ones shown.", *more)


def with_views(told: str, spec: dict, first: int = 1) -> str:
    """A note about a set's first view(s), told of the views that stand beside them as well."""
    more = sets.views(spec)[first:]
    if not more or not told.endswith("]"):
        return told
    room = 700 // len(more)
    beside = "; ".join(f"a {what_is(v)}: {describe(v)[:room].rstrip()}" for v in more)
    return (f"{told[:-1]} Beside it, in this order, the stage also shows {beside} Give each of these a sentence after that; every "
            "figure you give must agree with them.]")


def unavailable_note(reason: str = "") -> str:
    """For the answer after an explicit visual could not be drawn: say so, never describe a picture."""
    why = f" ({reason.strip().rstrip('.')[:160]})" if reason.strip() else ""
    return note(f"No visual could be drawn for this request{why}. Say so in one short sentence, then answer in "
                "words. Do not describe or promise a picture.")


def for_later(p: Plan, question: str) -> Plan:
    """The same request, to be prepared in the background: the answer comes first and says so."""
    what = being_drawn(p).replace("_", " ")
    what = f"The {what}" if what and what != "board" else "The visual"
    return replace(p, action="pass", explicit=True, later=True, question=question, note=note(
        f"{what} the user asked for is being prepared in the background. Its card appears under this reply when it is ready. "
        "Say so in half a sentence, then answer in words. Never speak of it as if it were on screen already."))


def orbit_spec(speed: float = 1.0, gravity: float = 1.0, portuguese: bool = False) -> dict:
    title, summary = ORBIT_TEXT["pt" if portuguese else "en"]
    return {"version": 1, "kind": "orbit", "title": title, "summary": summary,
            "speed": round(float(speed), 3), "gravity": round(float(gravity), 3)}


def _in_range(value: Optional[float], lo: float, hi: float) -> bool:
    return value is not None and lo <= value <= hi


def type_of(spec: dict) -> Optional[str]:
    """The catalog type a spec was drawn as (for model edits of the visual on screen)."""
    kind = spec.get("kind")
    if kind == "plot":
        return "function" if spec["chart"] == "xy" else spec["chart"] if spec["chart"] in catalog.CATALOG else None
    if kind == "graph":
        return {"flow": "flowchart", "flow_down": "flowchart", "tree": "hierarchy", "radial": "mind_map",
                "cycle": "cycle", "network": "network"}.get(spec.get("layout"), "flowchart")
    if kind in ("globe", "map", "stats", "timeline", "compare", "proportion", "lab", *fit.OWN_KINDS):
        return kind
    return None


_CHART_WORDS = re.compile(r"\b(?:as|into|to|in|like|em|como|num|numa|de)\s+(?:a\s+|an\s+|um\s+|uma\s+|o\s+)?"
                          r"([\w %-]{2,30}?)(?:\s+(?:chart|graph|plot|diagram|gr[aá]fico))?\s*[.!?]?$", re.I)
_MAKE_IT = re.compile(r"\b(?:make|turn|change|show|switch|convert|draw|redo|fa[cç]a|transforme|mude|mostre)\s+"
                      r"(?:it|this|that|them|isso|isto)\s+(?:into\s+|to\s+|as\s+|in\s+|em\s+|como\s+|num\s+|numa\s+)?"
                      r"(?:a\s+|an\s+|um\s+|uma\s+)?([\w %-]{2,30}?)(?:\s+(?:chart|graph|plot|diagram|gr[aá]fico))?\s*[.!?]?$", re.I)
_SIM_SET = re.compile(r"\b(wavelength|separation|slits?|length|gravity|damping|angle|speed|velocity|frequency|"
                      r"freq_x|freq_y|phase|harmonics|mass|stiffness|amplitude|comprimento de onda|separa[cç][aã]o|"
                      r"comprimento|gravidade|amortecimento|[aâ]ngulo|velocidade|frequ[eê]ncia|fase|harm[oô]nicos|"
                      r"massa|rigidez)\b\D{0,16}?(-?\d+(?:[.,]\d+)?)", re.I)
_SIM_WORD = {"comprimento de onda": "wavelength", "separação": "separation", "separacao": "separation",
             "comprimento": "length", "gravidade": "gravity", "amortecimento": "damping", "ângulo": "angle",
             "angulo": "angle", "velocidade": "speed", "velocity": "speed", "frequência": "frequency",
             "frequencia": "frequency", "fase": "phase", "harmônicos": "harmonics", "harmonicos": "harmonics",
             "massa": "mass", "rigidez": "stiffness", "slit": "slits"}


# Words of a follow-up that say how to change a visual, not what it is about ("break it down as a pie").
_EDIT_WORDS = set("""
same data values numbers figures instead version view style colour colours color colors bigger smaller larger
horizontal vertical stacked grouped flat break down split turn change convert switch redo expand simplify simpler
remove add delete rename merge again now detail details detailed please thanks into instead mesmos mesmas dados
last first top bottom biggest smallest largest highest lowest bar bars line lines point points marker markers label
labels legend axis axes title order sort sorted percent percentage percentages log scale trend average total
último última primeiro primeira barra barras linha linhas ponto pontos rótulo rótulos legenda eixo título ordem
valores números numeros vez versão versao visão visao estilo cores maior menor plano mude troque transforme
converta divida separe adicione remova apague
""".split())
_NEW_ONE = re.compile(r"\b(?:a|an|another|new|second|um|uma|outro|outra|novo|nova)\s+(?:[\w-]+\s+){0,2}?(?:chart|graph|"
                      r"plot|diagram|map|globe|timeline|table|visual|visuali[sz]ation|gr[aá]fico|diagrama|mapa|globo|"
                      r"linha do tempo|tabela)\b", re.I)


def _fold(text: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFKD", (text or "").lower()) if not unicodedata.combining(c))


def _own_subject(text: str, spec: dict) -> bool:
    """Does the message bring a subject the visual on screen does not show? ("the population of Brazil as a
    line chart" over a chart of sales is a new chart, not the sales chart redrawn as a line). Only with a
    type or form named: "remove the last bar", "add the population of India" are edits of this chart."""
    if not (fit.named_type(text) or fit.requested_family(text)):
        return False
    words = [w for w in subject_words(fit.without_names(text)) if w not in _EDIT_WORDS and len(w) >= 3]
    if not words:
        return False
    shown = _fold(describe(spec) + " " + str(spec.get("title", "")))
    return any(_fold(w)[:5] not in shown for w in words)


def _asks_new_visual(text: str, type_id: Optional[str]) -> bool:
    """Does the message ask for another visual rather than a change to the one on screen? ("add a bar chart of
    the population", "split this into a timeline", "show a graph of electricity prices" over a flowchart).
    Any diagram counts as the same kind (people call every diagram a flowchart)."""
    named = fit.named_type(text)
    same = lambda a, b: a == b or (a in fit.GRAPHS and b in fit.GRAPHS)   # noqa: E731
    if named and type_id and not same(named, type_id):
        return True
    family = fit.requested_family(text)
    if family and type_id and type_id not in fit.FAMILIES[family]:
        return True
    return bool(named or family) and bool(_NEW_ONE.search(text))          # "add a bar chart of ..." over a bar chart


TALK_NOTE = ("The user is talking about this visual; it stays as it is this turn (nothing is redrawn). Answer about "
             "it. If they say it is wrong, ask what is wrong or offer to correct it; never say it was changed.")
TALK_NOTE_PT = ("O usuário está falando deste visual; ele fica como está neste turno (nada é redesenhado). Responda "
                "sobre ele. Se disser que está errado, pergunte o que está errado ou ofereça corrigir; nunca diga que "
                "ele foi alterado.")


def _edit(text: str, it: intent.Intent, current: dict, pt: bool) -> Optional[Plan]:
    spec = current["spec"]
    kind = spec["kind"]
    # "show me 5 models in this same graph", "put the productivity rates in the graph": the visual on screen,
    # whatever else the message names (the owner's standing rule: the same graph keeps its type and its data)
    refers = intent.on_screen_reference(text)
    if kind in ("chart", "plot", "globe", "map") and not refers and _own_subject(text, spec):
        return None                                   # a subject of its own: a new visual, not a redraw of this one
    if kind == "chart" and it.style and it.style != spec["style"] and data.series(text) is None:
        new = dict(spec, style=it.style)
        if not spec.get("illustrative"):
            new["summary"] = data.summary(spec["points"], spec["unit"], it.style, pt)
        word = {"bar": ("Bars.", "Em barras."), "line": ("As a line.", "Em linha.")}[it.style]
        return Plan("edit", kind, new, reply=word[1 if pt else 0], edit_of=True)
    if kind == "orbit" and (it.speed is not None or it.gravity is not None or it.keep):
        live_speed = current.get("speed") if current.get("speed") is not None else spec["speed"]
        live_gravity = current.get("gravity") if current.get("gravity") is not None else spec["gravity"]
        speed = it.speed if it.speed is not None and "speed" not in it.keep else live_speed
        gravity = it.gravity if it.gravity is not None and "gravity" not in it.keep else live_gravity
        if it.speed is not None and not _in_range(it.speed, 0.65, 1.35):
            return Plan("reject", kind, reply=("A velocidade vai de 0,65 a 1,35." if pt else
                                               "Launch speed goes from 0.65 to 1.35."))
        if it.gravity is not None and not _in_range(it.gravity, 0.65, 1.5):
            return Plan("reject", kind, reply=("A gravidade vai de 0,65 a 1,5." if pt else
                                               "Gravity goes from 0.65 to 1.5."))
        if it.speed is None and it.gravity is None:
            return None                                   # "keep gravity" alone changes nothing
        new = dict(spec, speed=round(float(speed), 3), gravity=round(float(gravity), 3))
        s, g = format_number(new["speed"]), format_number(new["gravity"])
        reply = (f"Velocidade {s}, gravidade {g}." if pt else f"Speed {s}, gravity {g}.")
        return Plan("edit", kind, new, reply=reply, edit_of=True)
    if kind == "plot" and spec["chart"] != "xy" and len(text) < 80:
        m = _CHART_WORDS.search(text.strip()) or _MAKE_IT.search(text.strip())
        target = normalize.fuzzy(m.group(1), normalize.CHART_ALIASES) if m else None
        if target and target not in ("xy", spec["chart"]):
            new = choose.convert_plot(spec, target)
            if new["chart"] == target:
                name = charts.CHARTS[target]["name"].split("~")[1].lower() if pt and target in charts.CHARTS else what_is(new)
                said = target.replace("_", " ") if pt and target not in charts.CHARTS else name
                return Plan("edit", kind, new, reply=(f"Como {said}." if pt else f"As a {said}."), edit_of=True)
            return Plan("reject", kind, reply=("Esses dados não cabem nesse tipo de gráfico." if pt else
                                               f"This data does not fit a {what_is({'kind': 'plot', 'chart': target})}."))
    if kind in ("globe", "map") and len(text) < 80:
        if kind == "globe" and re.search(r"\b(flat|2d|plano|mapa plano|world map|on a map|num mapa)\b", text, re.I):
            return Plan("edit", "map", dict(spec, kind="map"), reply="Mapa plano." if pt else "Flat map.", edit_of=True)
        if kind == "map" and re.search(r"\b(globe|3d|globo)\b", text, re.I):
            return Plan("edit", "globe", {k: v for k, v in dict(spec, kind="globe").items() if k != "style"}, reply="Globo." if pt else "Globe.", edit_of=True)
        if kind == "map" and _MAKE_IT.search(text):
            plain = {k: v for k, v in spec.items() if k != "style"}
            styled = plain if re.search(r"\b(?:normal|plain|countries|pa[ií]ses)\b", text, re.I) and "style" in spec else best.map_style(plain, text)
            if styled != spec:
                word = {"tiles": "Em blocos iguais.~As equal blocks.", "heat": "Como mapa de calor.~As a heat map."}.get(styled.get("style"), "Mapa comum.~The usual map.")
                return Plan("edit", "map", styled, reply=word.split("~")[not pt], edit_of=True)
    if kind == "sim" and len(text) < 120:
        changes = {}
        for word, value in _SIM_SET.findall(text):
            name = _SIM_WORD.get(word.lower(), word.lower())
            changes[name] = value.replace(",", ".")
        params = normalize.sim_params(spec["sim"], dict(spec.get("params", {}), **changes)) if changes else None
        if params is not None and params != spec.get("params", {}):
            parts = ", ".join(f"{k} {format_number(v)}" for k, v in params.items() if k in changes)
            return Plan("edit", kind, dict(spec, params=params), reply=(parts or "Ok").capitalize() + ".",
                        edit_of=True)
    own = _own_edit(text, spec, current, pt)
    if own is not None:
        return own
    if images.wants_illustrated(text) and (kind == "graph" or kind == "timeline") and len(text) < 140 and not _own_subject(text, spec):
        return Plan("edit", kind, spec, reply="Vou procurar as imagens." if pt else "Let me find the pictures.", edit_of=True, pictures=True)
    change = it.graph_edit or refers == "change"
    if change and _asks_new_visual(text, type_of(spec)):
        return None                                   # "add a bar chart of ..." asks for a new visual
    if kind == "graph" and change and not it.deictic:
        return Plan("pass", "graph", note=note(_on_screen(current, earlier=True), (
            "The diagram will be updated after your answer; reply in one short sentence." if not pt else
            "O diagrama será atualizado depois da sua resposta; responda em uma frase curta.")),
                    edit_of=True, explicit=True)
    type_id = type_of(spec)
    if change and not it.deictic and type_id and catalog.CATALOG[type_id]["schema"]:
        return Plan("pass", kind, note=note(_on_screen(current, earlier=True), (
            "The visual will be updated after your answer; reply in one short sentence." if not pt else
            "O visual será atualizado depois da sua resposta; responda em uma frase curta.")),
                    edit_of=True, explicit=True, revise=(type_id, spec))
    if refers == "talk" and not it.deictic:
        # "what does this graph show?", "the graph data is incorrect": answered with it on screen, nothing new
        # drawn (it drew a new chart titled "Incorrect Graph Data")
        return Plan("none", kind, note=note(_on_screen(current, earlier=True), TALK_NOTE_PT if pt else TALK_NOTE))
    return None


_MORE = re.compile(r"\b(?:increase|raise|more|higher|faster|bigger|larger|stronger|double|aumente|aumenta|suba|mais|dobre|maior)\b", re.I)
_LESS = re.compile(r"\b(?:decrease|reduce|lower|less|slower|smaller|weaker|halve|diminua|diminui|reduza|abaixe|menos|menor)\b", re.I)


def _own_edit(text: str, spec: dict, current: dict, pt: bool) -> Optional[Plan]:
    """A change to one of the newer kinds that needs no model: a control of a lab or a simulation ("set the gravity
    to 3"), another month, another chart over a table."""
    kind = spec["kind"]
    if kind == "lab":
        live = labs.changed(spec, _live(spec, current))
        params = labs.changes(live, text)
        if not params and len(text.split()) <= 9 and not intent.QUESTION.search(text):
            preset, params = labs.settings_for(spec["lab"], text)      # "now on the moon", "try the spiral"
            if preset and preset != spec.get("preset"):
                label = next(p["label"] for p in labs.get(spec["lab"])["presets"] if p["id"] == preset)
                return Plan("edit", kind, labs.spec_for(spec["lab"], spec.get("lang", "en"), preset), reply=f"{labs.tr(label, 'pt' if pt else 'en')}.", edit_of=True)
        if not params:
            return None
        names = {c["id"]: labs.tr(c["label"], "pt" if pt else "en") for c in labs.get(spec["lab"])["controls"] if "label" in c}
        said = ", ".join(f"{names.get(k, k)} {_said(spec, k, v, pt)}" for k, v in params.items())
        return Plan("edit", kind, labs.changed(live, params), reply=f"{said[:1].upper()}{said[1:]}.", edit_of=True)
    if kind in ("dynamics", "space") and len(text) < 120:
        folded, rows = labs.fold(text), []
        for p in spec.get("parameters", []):
            if "choices" in p:                        # "put it on the left": one of the names a control offers
                at = next((i for i, c in enumerate(p["choices"]) if re.search(rf"(?<!\w){re.escape(labs.fold(c))}(?!\w)", folded)), None)
                if at is not None and (len(text.split()) <= 9 or re.search(rf"(?<!\w){re.escape(labs.fold(p['label']))}(?!\w)", folded)):
                    rows.append((p, at))
                continue
            name = next((n for n in sorted({labs.fold(p["label"]), labs.fold(p["id"])}, key=len, reverse=True)
                         if len(n) > 1 and re.search(rf"(?<!\w){re.escape(n)}(?!\w)", folded)), None)
            if name is None:
                continue
            now = _live(spec, current).get(p["id"], p["value"])
            m = re.search(rf"(?<!\w){re.escape(name)}(?:\s+(?:to|at|of|is|em|para|de|a))*\s*[:=]?\s*(-?\d+(?:[.,]\d+)?)", folded)
            value = float(m[1].replace(",", ".")) if m else now * 1.5 if _MORE.search(text) else now / 1.5 if _LESS.search(text) else None
            if value is not None:
                rows.append((p, float(f"{min(p['max'], max(p['min'], value)):.6g}")))
        if not rows:
            return None
        new = dict(spec, parameters=[dict(p, value=next((v for q, v in rows if q["id"] == p["id"]), p["value"])) for p in spec["parameters"]])
        said = ", ".join(f"{p['label']} {p['choices'][v] if 'choices' in p else format_number(v)}{' ' + p['unit'] if p.get('unit') else ''}" for p, v in rows)
        return Plan("edit", kind, new, reply=f"{said[:1].upper()}{said[1:]}.", edit_of=True)
    if kind == "calendar" and len(text.split()) <= 8:
        month = builders.month_in(text, date(int(spec["month"][:4]), int(spec["month"][5:7]), 1))
        if month and not re.search(r"\b(?:add|remove|delete|event|move|adicion\w+|remov\w+|evento)\b", text, re.I) and f"{month[0]:04d}-{month[1]:02d}" != spec["month"]:
            name = labs.tr(builders.MONTH_NAMES[month[1] - 1], "pt" if pt else "en")
            title = f"{name[0].upper()}{name[1:]} {month[0]}"
            return Plan("edit", kind, dict(spec, month=f"{month[0]:04d}-{month[1]:02d}", **({} if spec["events"] else {"title": title})), reply=f"{title}.", edit_of=True)
    if kind == "sheet" and len(text) < 80:
        m = re.search(r"\b(?:as|in|with|como|em|com)\s+(?:a\s+|an\s+|um\s+|uma\s+)?(bars?|lines?|scatter|points?|barras?|linhas?|dispers[aã]o|pontos)\b", text, re.I)
        if m:
            word = labs.fold(m[1])
            chart = "bar" if word.startswith(("bar",)) else "line" if word.startswith(("line", "linh")) else "scatter"
            if chart != spec.get("chart"):
                return Plan("edit", kind, dict(spec, chart=chart), reply={"bar": "Em barras." if pt else "Bars.", "line": "Em linha." if pt else "As a line.", "scatter": "Em pontos." if pt else "As points."}[chart], edit_of=True)
    return None


def changes_directly(text: str, spec: dict) -> bool:
    """Would ``text`` change this visual, whatever its kind, without a model ("as a pie chart", "set the gravity to 3"),
    or is it told that it cannot be set so far ("speed 30")?"""
    found = _edit(text, intent.read(text), {"spec": spec, "selected": None}, False)
    return found is not None and found.action in ("edit", "reject")


def changes(text: str, spec: dict) -> bool:
    """Would ``text`` change this visual, a model's change included ("add a step")?"""
    found = _edit(text, intent.read(text), {"spec": spec, "selected": None}, False)
    return found is not None and found.edit_of


def own_edit(text: str, spec: dict) -> bool:
    """Would ``text`` change this visual directly, without a model? (the window sends its live state then)"""
    return _own_edit(text, spec, {}, False) is not None


def _live(spec: dict, current: dict) -> dict:
    """What the user set on the page since the visual was opened (only what the visual itself allows)."""
    values = current.get("values")
    if not isinstance(values, dict):
        return {}
    if spec["kind"] == "lab":
        allowed = labs.controls(labs.get(spec["lab"]))
        kept = {k: v for k, v in values.items() if k in allowed}
        try:
            labs.check(labs.changed(spec, kept))
        except labs.LabError:
            return {}
        return kept
    out = {}
    for p in spec.get("parameters", []):
        v = values.get(f"p_{p['id']}")                # (the page names a parameter's slider p_<id>)
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            continue
        if v == int(v) and 0 <= v < len(p["choices"]) if "choices" in p else p["min"] <= v <= p["max"]:
            out[p["id"]] = int(v) if "choices" in p else float(v)
    return out


def _said(spec: dict, key: str, value, pt: bool) -> str:
    control = labs.controls(labs.get(spec["lab"])).get(key, {})
    for option in control.get("options", []):
        if option[0] == value:
            return labs.tr(str(option[1]), "pt" if pt else "en")
    return format_number(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else str(value)


def _on_screen(current: dict, earlier: bool = False) -> str:
    """``earlier``: for a change or a question about the visual, also what its earlier versions showed."""
    text = f"On screen now: {describe(current['spec'])}"
    beside = [v for i, v in enumerate(sets.views(current.get("board"))) if i != current.get("panel")]
    if beside:
        text += " Beside it on the stage: " + ", ".join(f"a {what_is(v)} (\u201c{v['title']}\u201d)" for v in beside) + "."
    set_, figures = _live(current["spec"], current), current.get("figures")
    if set_:                                          # what the user moved, and what the simulation reads just now
        text += " Set to: " + ", ".join(f"{k} {format_number(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v}" for k, v in list(set_.items())[:8]) + "."
    if isinstance(figures, dict) and figures:
        text += " Live figures: " + ", ".join(f"{normalize.clean(k, 40)} {format_number(v)}" for k, v in list(figures.items())[:6] if isinstance(v, (int, float))) + "."
    return f"{text} {current['earlier']}" if earlier and current.get("earlier") else text


def earlier_note(spec: dict, older: list) -> str:
    """What earlier versions of the visual showed that this one no longer does, with their sources (newest
    first). Replayed with the owner's 27B: a chart of eight models from benchmarkalmanac.com was cut to five,
    then "add one more model" got Llama 4.1 at 0.241 (invented), and Grok 4.20 at 0.25 (the page: 0.22)."""
    seen = {label for _, label, _ in items(spec)}
    groups: dict[str, list[str]] = {}
    for old in older:
        for _, label, detail in items(old):
            if label not in seen and sum(map(len, groups.values())) < 12:
                seen.add(label)
                groups.setdefault(str(old.get("source") or ""), []).append(f"{label} {detail}".strip())
    if not groups:
        return ""
    parts = "; ".join("; ".join(shown) + (f" (source: {source})" if source else "") for source, shown in groups.items())
    return (f"Earlier versions of this visual also showed: {parts[:700]}. "
            "If the change brings one of them back, use these figures.")


def instant(sug: choose.Suggestion, text: str, pt: bool, explicit: bool,
            sig: Optional["fit.Signals"] = None) -> Optional[tuple[str, dict]]:
    """A template visual for the message's subject, ready now (no model). Only of the form the user asked for
    ("a chart of the planets by size" is a chart, not the 3D solar system)."""
    from . import templates
    from .composer import local_panel
    from .spec import VisualError, checked_proposal

    family = sig.family if sig is not None else None
    types = [t for t in sug.types if t in fit.FAMILIES[family]] if family else sug.types
    for type_id in types[:3]:
        if sug.scores[type_id] < sug.strength():
            break                                   # a better type needs the model ("a rainbow cube": a model;
            #                                         "the water cycle in 3D" is not a water molecule)
        if type_id not in INSTANT:
            continue
        strong = sug.scores[type_id] >= (3 if explicit else 4) or (type_id == "globe" and sug.countries)
        if not strong:
            continue
        spec = local_panel(type_id, text, "", pt)
        if spec is not None:
            try:
                return type_id, checked_proposal(spec)
            except VisualError:
                continue
    # A place the cue words did not catch exactly ("where is Slovakya?", "show me Scandinavia"):
    # the fit signals have it (close spellings, regions and their countries). Not when the cue words
    # ranked something else first: "the GDP of Brazil, Argentina and Chile" is a chart of the figures
    # (with a map of them), never four highlighted countries without a number.
    # A globe or map the user named is one, "3d" or not ("draw me a 3d globe with asia highlighted" ranked a 3D
    # model first and went to the model, which drew Australia).
    named_place = sig is not None and sig.named in ("globe", "map")
    place_first = not sug.types or sug.best in ("globe", "map") or named_place
    # ... nor when a measure of the place is asked ("the economy of Japan" is not Japan highlighted on a globe)
    if sig is not None and sig.geographic and (sig.location or explicit) and not sig.process and place_first \
            and (family is None or (family == "3d" and sig.named == "globe")) \
            and not (sig.quantities and not sig.location):
        regions = [] if sig.places else [r for r in sig.regions if fit.region_members(r)]
        ids = list(sig.places) or list(dict.fromkeys(c for r in regions for c in fit.region_members(r)))
        if ids:
            flat = sig.named == "map" or (sig.named != "globe" and len(ids) >= 3)   # "on a flat map": a map
            title = (" e " if pt else " and ").join(fit.region_title(r, pt) for r in regions)
            try:
                return ("map" if flat else "globe"), checked_proposal(
                    templates.globe_for(ids, pt, title=title, flat=flat, region=bool(regions)))
            except VisualError:
                return None
    return None


def _user_plot(series: data.Series, text: str, pt: bool) -> Optional[dict]:
    """The user's own values in the chart type they named (a pie, a waffle, ...), or in the form that suits them best when
    they named none and plain bars or a line would not do them justice. None: bars or a line. The values stay exact."""
    from .spec import VisualError, checked_proposal

    m = re.search(r"\b(pie|donut|doughnut|treemap|funnel|radar|pizza|rosca|funil|horizontal bars?|"
                  r"barras horizontais|waterfall|cascata|pareto|polar)\b", text, re.I)
    chart = normalize.fuzzy(m.group(1), normalize.CHART_ALIASES) if m else None
    chart = chart or next((t for t in fit.named_types(text) if t in charts.TABLE + charts.AMOUNTS), None)
    labels = [p["label"] for p in series.points]
    values = [p["value"] for p in series.points]
    spec = {"version": 2, "kind": "plot", "chart": chart, "title": series.title[:72],
            "summary": data.summary(series.points, series.unit, "bar", pt)[:210],
            "source": "Valores da sua mensagem" if pt else "Values from your message"}
    if series.unit:
        spec["unit"] = series.unit[:16]
    if chart is None or chart in charts.CHARTS:
        if len(set(lab[:32] for lab in labels)) != len(labels) or len(labels) > 60:
            return None
        plain = dict(spec, chart="line" if normalize.ordered(labels) else "bar", categories=[lab[:32] for lab in labels],
                     series=[{"name": (series.unit or ("Valor" if pt else "Value"))[:32], "values": values}])
        drawn = best.possible(plain, chart) if chart else None if fit.named_type(text) or re.search(r"\b(?:lines?|bars?|columns?|linhas?|barras?|colunas?)\b", text, re.I) else best.pick(plain, text)
        if drawn is None or drawn["chart"] in ("bar", "line"):
            return None
        try:
            return checked_proposal(best.tidy(copy.deepcopy(drawn)))
        except VisualError:
            return None
    if chart in ("pie", "donut", "rose", "funnel", "treemap"):
        if any(v < 0 for v in values) or len(values) > 40:
            return None
        spec["items"] = [{"label": lab[:32], "value": v} for lab, v in zip(labels, values)]
    else:
        spec["categories"] = [lab[:32] for lab in labels][:60]
        spec["series"] = [{"name": (series.unit or ("Valor" if pt else "Value"))[:32], "values": values[:60]}]
    try:
        return checked_proposal(choose.refine_plot(spec))
    except VisualError:
        return None


# A follow-up that only names a new subject ("now a tetrahedron", "what about France?", "e agora um octaedro"):
# the conversation goes on in the same kind of visual. Not a question about it, a style or a thanks.
_FOLLOW_UP = re.compile(
    r"^\s*(?:ok(?:ay)?[,!.]?\s+)?(?:and now|e agora|do the same (?:for|with)|same for|what about|how about|que tal|"
    r"and|now|also|then|next|agora|tamb[eé]m|e)\b[\s,:]*(?P<rest>.+?)\s*[?.!]*\s*$", re.I)
_NOT_A_SUBJECT = re.compile(
    r"^(?:why|how|what|when|where|who|which|is|are|was|were|does|do|did|can|could|should|would|will|explain|tell|"
    r"describe|thanks?|thank you|in|as|with|without|bigger|smaller|larger|faster|slower|more|less|again|it|this|that|"
    r"por ?qu[eê]|como|o que|quando|onde|quem|qual|explique|explica|obrigad\w*|em|com|sem|maior|menor|mais|menos|"
    r"isso|isto)\b", re.I)
# ... nor a change to the visual ("now remove the first step", "and make it red")
_CHANGE = re.compile(r"^(?:add|remove|delete|rename|change|turn|convert|split|merge|expand|simplify|zoom|rotate|"
                     r"highlight|sort|stack|colou?r|label|swap|replace|drop|hide|increase|decrease|set|put|move|"
                     r"adicione|remova|apague|mude|troque|aumente|diminua)\b|\b(?:it|this|that|these|those|them|"
                     r"isso|isto|ele|ela)\b", re.I)
_TYPE_PHRASE = {"line": "a line chart", "area": "an area chart", "bar": "a bar chart", "bar_horizontal": "a bar chart",
                "bar_grouped": "a bar chart", "pie": "a pie chart", "donut": "a donut chart", "scatter": "a scatter plot",
                "heatmap": "a heat map", "histogram": "a histogram", "radar": "a radar chart", "treemap": "a treemap",
                "sankey": "a sankey diagram", "funnel": "a funnel chart", "waterfall": "a waterfall chart",
                "flowchart": "a flowchart", "mind_map": "a mind map", "cycle": "a cycle diagram",
                "hierarchy": "a tree diagram", "network": "a network diagram", "timeline": "a timeline",
                "compare": "a comparison table", "stats": "key figures", "dynamics": "a simulation", "space": "an interactive 3D scene", "system": "a system diagram", "motion": "an animation",
                "sheet": "a spreadsheet"}


def _follow_up(text: str, recent: Optional[dict]) -> Optional[str]:
    """The request a short follow-up stands for, in the form of the conversation's last visual (``recent``):
    after a 3D cube, "now a tetrahedron" is "draw a tetrahedron in 3D". None when it is not such a follow-up."""
    if not recent or fit.named_type(text) or fit.requested_family(text):
        return None                                   # "now as a pie chart" says its own form
    m = _FOLLOW_UP.match(text)
    if not m:
        return None
    rest = m.group("rest").strip()
    if len(rest.split()) > 7 or _NOT_A_SUBJECT.match(rest) or _CHANGE.search(rest) or not subject_words(rest):
        return None
    kind, scene = recent.get("kind"), recent.get("scene")
    if kind == "scene":
        return {"shapes": f"draw {rest} in 3D", "molecule": f"show me the 3D structure of {rest}",
                "atom": f"draw {rest} atom in 3D", "surface": f"plot the 3D surface of {rest}"}.get(
            scene, f"make a 3D model of {rest}")
    if kind == "globe":
        return f"where is {rest}? show it on a globe"
    if kind == "map":
        return f"show {rest} on a map"
    if kind in ("sim", "orbit", "dynamics"):
        return f"simulate {rest}"
    if kind == "lab":
        return f"show me {rest}" if labs.match(f"show me {rest}") else None
    if kind == "lesson":
        return f"teach me {rest}"
    if kind == "motion":
        return f"animate {rest}"
    if kind == "logic":
        return f"truth table of {rest}"
    type_id = type_of(recent)
    phrase = _TYPE_PHRASE.get(type_id or "", "a chart" if kind == "plot" else "")
    if not phrase:
        return None
    title = str(recent.get("title", ""))[:120]
    return f"show {rest} as {phrase}" + (f" (like the one before: {title})" if title else "")


MAX_PANELS = 4
# "make / give me / faça … a timeline and a map": asking for named visuals is a request, whatever the verb
_MAKE = re.compile(r"\b(?:make|build|create|give me|i want|i'd like|generate|put together|fa[cç]a|fazer|crie|criar|"
                   r"monte|montar|gere|gerar|quero|me d[eê])\b", re.I)
_FAMILY_DEFAULT = {"3d": "model", "chart": "bar", "sim": None}


def _several(text: str, sug) -> list:
    """The visuals of a request that names more than one ("a timeline and a map of Rome", "a flowchart and a
    3D model of…"): each named type, and a form named beside them ("a 3D model") as the best type of that form."""
    types = [t for t in fit.named_types(text) if t in catalog.CATALOG]
    family = fit.family_beside(text)
    if types and family and not any(t in fit.FAMILIES[family] for t in types):
        best = [t for t, _ in _panels(sug, fit.signals(text), explicit=True) or [] if t in fit.FAMILIES[family]]
        extra = best[0] if best else _FAMILY_DEFAULT.get(family)
        if extra in catalog.CATALOG and extra not in types:
            types.append(extra)
    return types[:MAX_PANELS] if len(types) >= 2 else []


_SHOW_SELF = re.compile(r"^\s*(?:please\s+|can you\s+|could you\s+)?(?:show|draw|display|visuali[sz]e|"
                        r"mostr[ae]|desenh[ae]|exib[ae])\b", re.I)    # "show your roadmap": about Arnold itself


# "gather information from the web to improve the visual", "use real data from the internet for this chart":
# a request about the visual on screen (or the last one), not a question about web scraping.
_WEB_IMPROVE = re.compile(
    r"\b(?:gather\w*|get|find|search|use|pull|fetch|look\s+up|research|check|verify|fix|improve|update|correct|"
    r"redraw|redo|remake|rebuild|refresh)\b"
    r"[^.?!]{0,60}\b(?:web|internet|online|real (?:data|figures|numbers)|sources?|actual (?:data|figures|numbers))\b"
    r"|\b(?:busque|pesquise|procure|use|pegue|colete|melhore|corrija|atualize)\b[^.?!]{0,60}"
    r"\b(?:web|internet|online|dados reais|fontes?)\b", re.I)
_ABOUT_VISUAL = re.compile(r"\b(?:visual|chart|graph|plot|diagram|map|figure|it|this|that|data|numbers|figures|"
                           r"gr[aá]fico|diagrama|mapa|isso|isto|dados)\b", re.I)


def web_improve(text: str, spec: Optional[dict]) -> Optional[str]:
    """The search query when the user asks to improve the visual with web data: its subject (title)."""
    if spec is None or not _WEB_IMPROVE.search(text or "") or not _ABOUT_VISUAL.search(text or ""):
        return None
    if _NEW_ONE.search(text or ""):
        return None                 # "now a bar chart of …, from the newest source": a new chart, its own subject
    title = " ".join(str(spec.get("title", "")).split())
    return title[:160] or None


def plan(text: str, mode: str, *args, **kwargs) -> Plan:
    """``decide``, and no visual when it breaks: whatever goes wrong in the choice of a drawing, the message is answered."""
    try:
        return decide(text, mode, *args, **kwargs)
    except Exception as exc:                              # (the place and the kind of error; never the message's words)
        where = traceback.extract_tb(exc.__traceback__)[-1]
        log.error("no visual was planned: %s in %s, line %s", type(exc).__name__, where.name, where.lineno)
        return Plan()


def decide(text: str, mode: str, current: Optional[dict] = None, endpoint_kind: str = "local",
           previous: str = "", recent: Optional[dict] = None, shown: tuple = (), said: str = "",
           showed: Optional[dict] = None, ordered: Optional[orders.Order] = None) -> Plan:
    """``previous``: the user's earlier message, the subject of a follow-up that names none ("now in 3D").
    ``recent``: the conversation's last visual (its spec), whether or not the window sent it as on screen.
    ``shown``: the labs this conversation has already opened, oldest first ("another one" is a new one).
    ``ordered``: what the message orders, where that is known better than its words tell (``core/orders.py``).
    ``said`` / ``showed``: the last reply's words and the visual it carries (None: it has none), for "where is the
    diagram?"."""
    if mode not in MODES or mode == "off":
        return Plan()
    if ordered is not None and ordered.refused == orders.DRAW:
        return Plan(refused=True)
    rest = learn.without_rules(text)
    if rest != text:
        # a standing rule ("always when I tell you … do not draw a different graph type") is for the memory, not a
        # request to draw: what is left of the message is planned, and drawn only if it asks for a visual
        p = plan(rest, mode, current, endpoint_kind, previous, recent, shown, said, showed) if rest else Plan()
        return p if p.explicit or p.action == "edit" else Plan()
    text = intent.fix_typos(text)                   # "a bar chat" is a bar chart (analysis only)
    it, wanted = intent.read(text), meant.asked_for(text)
    if wanted != text:
        it.explicit = bool(wanted) and intent.read(wanted).explicit      # "I like to draw" tells of a hobby, it orders nothing
        if not wanted and current is None and showed is None and data.series(text) is None and builders.sheet(text, data.looks_portuguese(text)) is None:
            return Plan()                               # a remark: talk, and nothing to look at
    pt = data.looks_portuguese(text)
    known = ordered is not None and current is None and (ordered.sure or ordered.leans != orders.DRAW)      # (with a visual on the stage its words may be about that one: the rules below know it)
    if known:                                       # where the model only leans to a drawing, the rules must want one as well
        it.explicit = ordered.what == orders.DRAW
    elif images.wants_illustrated(text) and fit.named_type(text):
        it.explicit = True                          # "a timeline of the space race with photos"
    if not known and not it.explicit and not intent.QUESTION.search(text) and fit.named_type(text) in charts.CHARTS:
        it.explicit = True                          # "a population pyramid of Japan": a chart by its own name
    if not known and not it.explicit and fit.asked_by_name(text):
        it.explicit = True                          # "could you make a timeline of ...", "i need a treemap of ..."
    if (it.explicit or _SHOW_SELF.search(text)) and not gallery.wants_gallery(text):   # a demo is the gallery
        # "show me your milestones": drawn from Arnold's own record; "show me more about those updates"
        # borrows its subject from the earlier message
        own = about.visual_spec(text, previous)
        if own is not None:
            spec = checked_proposal(own)
            return Plan("show", spec["kind"], spec, explicit=True, own=True, note=note(
                SHOWN_NOTE.format(what=what_is(spec), desc=describe(spec)[:400]),
                "It was drawn from your own development record."))
    on_screen = current["spec"] if current is not None else next(iter(sets.views(recent)), None)      # one view of the set
    asked_for = _asked(text, mode, (current.get("board") or on_screen) if current is not None else recent, shown, pt, endpoint_kind, previous, said, showed)
    if asked_for is not None:
        return asked_for
    if asks.remark(text):
        return Plan("none")
    subject = web_improve(text, on_screen)
    if subject:
        # the same visual again, drawn from what the web says about its subject (never a scraping essay)
        word = {"chart": "chart", "plot": "chart", "graph": "diagram", "timeline": "timeline", "map": "map",
                "globe": "map", "stats": "figures", "compare": "comparison"}.get(on_screen.get("kind", ""), "visual")
        asked = f"Show me a {word} of {subject}, with real figures from the web sources"
        p = plan(asked, mode, None, endpoint_kind)
        if p.action not in ("show", "pass"):
            p = Plan("pass", on_screen.get("kind"))
        p.explicit = True
        p.question = (f"{subject}: redraw the {word} with the real figures in the web results; label the source "
                      "and leave out anything the sources do not give")
        p.web_query = subject
        p.note = note(
            f"The user asked to improve the {word} \u201c{subject}\u201d with information from the web. Answer "
            "about that subject using the web results (cite them); do not explain how web scraping works.")
        return p
    if current is not None:
        edit = _edit(text, it, current, pt)
        if edit is not None:
            return edit
        named = fit.named_type(text)
        if named and named != type_of(current["spec"]):
            it.explicit = True                      # "split this into a timeline": a visual of the one on screen
        if it.deictic:
            selected = current.get("selected")
            label, detail = item_label(current["spec"], selected) if selected else ("", "")
            if label:
                return Plan("none", current["spec"]["kind"], focus=selected, note=note(
                    _on_screen(current), f"The user selected \"{label}\": {detail} Answer about that item, briefly."))
            return Plan("none", note=note(_on_screen(current), "Nothing is selected in it."))
    ready = _ready(text, mode, it, pt)
    if ready is not None:
        return ready
    rewritten = _follow_up(text, on_screen)
    if rewritten and not it.deictic:
        # "now a tetrahedron" after a 3D cube: drawn like the last one, and asked for (the user is mid-sequence)
        p = plan(rewritten, mode, None, endpoint_kind, shown=shown)
        p.explicit = p.explicit or p.action in ("show", "pass")
        p.question = p.question or rewritten
        return p
    if gallery.wants_gallery(text):
        # "show me examples of what you can draw": a fixed, valid gallery (example data labelled as such)
        spec = checked_proposal(gallery.board(pt))
        return Plan("show", "board", spec, explicit=True, note=note(gallery.note(pt)))
    series = data.series(text, it.style)
    asked = text
    if it.explicit and series is None and not subject_words(text):
        # "draw this in 3D", "make it a line chart", "now as a chart": the subject is the visual on screen, or
        # else the previous question. The cue words read the request with it, and the composer is given both.
        subject = (str(current["spec"].get("title", "")) if current is not None else "") or (previous or "").strip()
        if subject:
            text = f"{text} ({subject[:200]})"
    question = text if text != asked else ""
    p = _plan(text, mode, current, endpoint_kind, it, pt, series)
    p = _with_lab(p, wanted if text == asked else text, mode, it, pt, shown)
    p.question = p.question or question
    p.pictures = p.action in ("show", "pass", "maybe") and images.wants_illustrated(text)
    if p.heavy and not p.note:
        p.note = HEAVY_NOTE
    return p


# -- visuals that need no model -------------------------------------------------------------------------------------
_TABLE_ASKED = re.compile(r"\b(?:tables?|sheets?|spread ?sheets?|analy[sz]\w*|statistics|csv|tabelas?|planilhas?|analis\w*|estat[ií]sticas?)\b", re.I)


def _lab_plan(lab_id: str, text: str, pt: bool, explicit: bool, shown: tuple = ()) -> Plan:
    """A lab with its formulas and a related one on the stage, explained by the model."""
    preset, params = labs.settings_for(lab_id, text)
    spec = tours.views(lab_id, "pt" if pt else "en", preset, params, shown)
    return Plan("show", "lab", spec, explicit=explicit, types=["lab"], note=note(
        set_note(spec) if spec["kind"] == "board" else LAB_NOTE.format(desc=describe(spec)[:600])))


def _tour_plan(lab_ids: list, text: str, pt: bool, shown: tuple = (), lead: str = "") -> Plan:
    """A lab (or several) with the words that go with it: the whole answer, at once and without a model."""
    lang = "pt" if pt else "en"
    if len(lab_ids) > 1:
        t = tours.several(lab_ids, lang, lead)
    else:
        preset, params = labs.settings_for(lab_ids[0], text)
        t = tours.tour(lab_ids[0], lang, preset, params, lead, shown)
    return Plan("show", "lab", t.spec, explicit=True, types=["lab"], says=t.says, beats=t.beats)


def without_model(p: Plan, text: str, shown: tuple = ()) -> Optional[Plan]:
    """The same plan as an answer that needs no model (reasoning is off, or stuck): for a lab its guided tour."""
    first = sets.views(p.spec)[:1] if p.action == "show" else p.extras[:1]
    if not first or first[0].get("kind") != "lab":
        return None
    return _tour_plan([first[0]["lab"]], text, data.looks_portuguese(text), shown)


# -- what the message says about visuals themselves -----------------------------------------------------------------
_MISSED = ("You're right, it wasn't there. Here it is.", "Você tem razão, não estava lá. Aqui está.")
_BACK = (("It should be on the stage now: \u201c{}\u201d. I have put it up again. If you still can't see it, tell me what is "
          "there instead and I'll draw it afresh."),
         ("Agora deve estar no palco: \u201c{}\u201d. Coloquei de novo. Se você ainda não vê, me diga o que aparece no lugar e "
          "eu desenho outra vez."))
_ONLY_SEE = re.compile(r"\b(?:only|just)\s+(?:can\s+)?see\b|\bso\s+(?:vejo|estou vendo|aparece)\b", re.I)


def _asked(text: str, mode: str, on_screen: Optional[dict], shown: tuple, pt: bool, endpoint_kind: str, previous: str, said: str,
           showed: Optional[dict]) -> Optional[Plan]:
    """"Show me something cool", "another one", "where is the diagram?": always answered with a visual. None when the
    message is about something else."""
    ask = asks.read(text, after_visual=on_screen is not None or showed is not None)
    if not ask:
        return None
    there = sets.labs_in(on_screen)
    seen = tuple(i for i in shown if i not in there) + tuple(there)
    if ask.kind == "missing":
        return _missing(ask, text, mode, on_screen, seen, pt, endpoint_kind, previous, said, showed)
    if ask.kind == "another" and on_screen is not None and not there and not labs.flavours(ask.text):
        return _other_view(on_screen, pt, previous, said, ask.count)
    picks: list = []
    for _ in range(ask.count):
        picks.append(labs.pick(ask.text, [*seen, *picks]))
    return _tour_plan(list(dict.fromkeys(picks)), ask.text, pt, seen)


def _missing(ask: "asks.Ask", text: str, mode: str, on_screen: Optional[dict], seen: tuple, pt: bool, endpoint_kind: str, previous: str,
             said: str, showed: Optional[dict]) -> Optional[Plan]:
    """The user does not see what the reply spoke of. The simulation they name, or the one the reply described, is
    drawn now; a visual the reply does carry is put up again; else what they asked for before is drawn after all."""
    lead = _MISSED[1 if pt else 0]
    named = [i for i in labs.hinted(ask.text) if i not in sets.labs_in(on_screen)]
    if named and (showed is None or _ONLY_SEE.search(labs.fold(text)) or named[0] not in [*sets.labs_in(showed), *labs.named(describe(showed))]):
        return _tour_plan(named[:1], ask.text, pt, seen, lead)
    if showed is not None:
        return Plan("reopen", showed.get("kind"), reply=_BACK[1 if pt else 0].format(showed.get("title", "")), explicit=True)
    own = asks.names_its_own(text)
    if own and not set(subject_words(own)) <= set(subject_words(previous)):       # it names what it misses: that, not the message before
        p = plan(f"{'desenhe' if pt else 'draw'} {own}", mode, None, endpoint_kind, shown=seen)
        if p.action in ("show", "pass", "maybe") and not p.says:
            return replace(p, action="show" if p.action == "show" else "pass", explicit=True, question=own, material=said[:2500])
    if asks.speaks_of_a_visual(said):
        described = [i for i in labs.named(said) if i not in seen] or labs.named(said)
        if described:
            return _tour_plan(described[:1], said, pt, seen, lead)
        return Plan("pass", None, explicit=True, question=(previous or said)[:400], material=said[:2500])
    if previous and not asks.missing(previous):
        p = plan(previous, mode, None, endpoint_kind, shown=seen)
        if p.action in ("show", "pass", "maybe"):
            if p.says:
                p.says, p.beats = f"{lead} {p.says}", [dict(b, at=b["at"] + (len(lead) + 1 if i else 0)) for i, b in enumerate(p.beats)]
            return replace(p, action="show" if p.action == "show" else "pass", explicit=True, question=p.question or previous, material=said[:2500])
        if p.action == "none" and p.kind == "chart" and p.explicit:                # their own figures: the notes may hold them (``from_notes``)
            return replace(p, question=previous)
    return Plan("none", note=note("Nothing is on screen, and nothing was drawn for this conversation's last answer. Say so in one short "
                                  "sentence and ask what the user would like to see. Do not describe or promise a picture."))


def _other_view(on_screen: dict, pt: bool, previous: str, said: str, count: int = 1) -> Plan:
    """"Another one" after a chart or a diagram: another view of the same subject."""
    have = {v.get("style") if v.get("kind") == "chart" else type_of(v) for v in sets.views(on_screen)}
    title = str(on_screen.get("title", ""))
    subject = previous if previous and subject_words(previous) else title
    sug, sig = choose.suggest(f"{subject} {title}"), fit.signals(subject, said)
    found = [t for t in sug.types if t not in have and t in catalog.CATALOG and catalog.CATALOG[t]["schema"] and t not in HEAVY and fit.fits(t, sig, True)]
    found += [i.type_id for i in ideas.ideas(subject, said, shown=[*have, *found], signals=sig) if i.type_id not in HEAVY]
    panels = [(t, "") for t in found[:max(1, count)]]
    shown_as = what_is(sets.views(on_screen)[0])
    question = (f"{subject} (outra visão do mesmo assunto, diferente de: {shown_as} \u201c{title}\u201d)" if pt else
                f"{subject} (another view of the same subject, not the {shown_as} \u201c{title}\u201d again)")
    return Plan("pass", catalog.CATALOG[panels[0][0]]["kind"] if panels else None, explicit=True, panels=panels or None,
                question=question[:500], material=said[:2500], settled=bool(panels))


def _ready(text: str, mode: str, it: intent.Intent, pt: bool) -> Optional[Plan]:
    """A visual the message holds itself, built now and exactly: a circuit from its formula, a month, an equation
    solved line by line, a pasted table."""
    if not (it.explicit or (mode == "auto" and choose.gate(text))):
        return None
    table = builders.sheet(text, pt)
    if table is not None and (len(table["columns"]) >= 3 or (it.explicit and data.series(text) is None) or _TABLE_ASKED.search(re.sub(r"(?m)^.*[;,|\t].*$", " ", text))):
        named = fit.named_type(text)
        if named in ("bar", "line", "scatter") and table.get("chart"):
            table["chart"] = named
        spec = checked_proposal(table)
        return Plan("show", "sheet", spec, explicit=True, types=["sheet"], note=note(
            f"The user's own table is on screen, with totals, statistics and a chart: {describe(spec)[:900]} Say what stands out "
            "in it in a few sentences; every figure you mention must be in the table or follow from it. Do not repeat the table."))
    if it.process and not re.search(r"\bsolv|\bresolv", text, re.I):
        return None                                   # "how does a half adder work?": explained, with the circuit beside it
    spec = builders.build(text, pt)
    if spec is None:
        return None
    spec = checked_proposal(spec)
    extra = {"math": "Arnold solved it exactly; your answer must agree with these lines. Give the result first, then the idea of the "
                     "method in a sentence or two; do not repeat every line.",
             "calendar": "Answer in one short sentence."}.get(spec["kind"], "Say in a few sentences what it does and when its output is on.")
    return Plan("show", spec["kind"], spec, explicit=it.explicit, types=[spec["kind"]], note=note(
        SHOWN_NOTE.format(what=what_is(spec), desc=describe(spec)[:900]), extra))


# A request that wants words as well as the thing itself ("show me a pendulum and explain why it swings").
_EXPLAIN = re.compile(r"\b(?:explain\w*|why|what\b(?! about\b)(?!.{0,60}\blooks? like\b)|how\b(?! about\b)|tell me|teach|describe|compare\w*|difference|calculat\w*|"
                      r"comput\w*|solve|prove|prove[ns]?|relat\w+ to|because|means?|meaning|expli\w+|por ?qu[eê]|o que|como\b(?! (?:um|uma)\b)|me (?:conte|fale|diga)|"
                      r"ensin\w+|descrev\w+|compar\w+|diferen[cç]a|calcul\w+|resolv\w+|prove|signific\w+)\b", re.I)


def _with_lab(p: Plan, text: str, mode: str, it: intent.Intent, pt: bool, shown: tuple = ()) -> Plan:
    """The plan with one of Arnold's labs in it, when the message is about one: alone when it asks to see it or to
    play with it, or when nothing else would be drawn; otherwise beside the main visual."""
    if not (it.explicit or (mode == "auto" and choose.gate(text))) or (p.action == "none" and p.explicit):
        return p
    hit = labs.match(text)
    spec = labs.open_for(hit[0], text, "pt" if pt else "en") if hit else builders.logic(text, pt) if it.process else None
    if spec is None:
        return p
    named, family = fit.named_type(text), fit.requested_family(text)
    outright = hit is not None and hit[1] and not it.process and family != "chart" and named in (None, "lab", "motion")
    if named and named not in ("lab", "motion") and p.action == "show":
        return p                                      # exactly what was asked for is there
    replaced = hit is not None and p.action == "show" and type_of_plan(p) == BETTER_LAB.get(hit[0])
    if hit is not None and (outright or replaced or p.action in ("none", "maybe")):
        # "show me a black hole" is answered at once by the guided tour; a question gets the model's own words
        alone = _tour_plan(hit[:1], text, pt, shown) if outright and not _EXPLAIN.search(text) and len(text.split()) <= 24 else \
            _lab_plan(hit[0], text, pt, p.explicit or it.explicit, shown)
        alone.types = ["lab", *p.types]
        return alone
    spec = checked_proposal(spec)
    p.extras.append(spec)
    p.panels = [q for q in p.panels or [] if q[0] != spec["kind"]] or None      # (it is there already)
    if p.action in ("pass", "maybe"):                 # (a shown visual has its own note)
        p.note = note(SHOWN_NOTE.format(what=what_is(spec), desc=describe(spec)[:500]))
    return p


def type_of_plan(p: Plan) -> str:
    """The template a ready plan shows ("harmonics", "orbit", "atom"...)."""
    spec = p.spec or {}
    return str(spec.get("sim") or spec.get("scene") or spec.get("kind") or "")


def being_drawn(p: Plan) -> str:
    """The catalogue type a plan asks a model for; "" while the model still chooses, "board" for several views."""
    if p.revise is not None:
        return str(p.revise[0])
    panels = p.panels or []
    return "board" if len(panels) > 1 else str(panels[0][0]) if panels else type_of_plan(p)


def _plan(text: str, mode: str, current: Optional[dict], endpoint_kind: str, it: intent.Intent, pt: bool,
          series) -> Plan:
    family = fit.requested_family(text)
    wants_chart = it.kind == "chart" or family == "chart"
    if it.explicit or (mode == "auto" and series is not None and it.kind == "chart"):
        if series is not None:
            if series.too_many:
                return Plan("none", "chart", explicit=True, note=note(
                    "The user sent more than 120 values; one chart shows at most 120 and nothing is cut silently. "
                    "Say so and offer to plot them in parts or as a summary. Do not invent values."))
            spec = _user_plot(series, text, pt) or data.chart_spec(series, pt)
            return Plan("show", "chart", spec, explicit=it.explicit, note=note(
                f"A chart of the user's own values is on screen: {describe(spec)} Comment briefly on what it "
                "shows; do not list every value again and do not add numbers that are not there."))
    sug = choose.suggest(text)
    allowed = it.explicit or (mode == "auto" and choose.gate(text))
    if family != "chart" and ((it.explicit and it.kind == "orbit") or (mode == "auto" and allowed and
                                                                         sug.best == "orbit" and
                                                                         ("?" in text or intent.GRAPH.search(text)))):
        speed = it.speed if _in_range(it.speed, 0.65, 1.35) else 1.0
        gravity = it.gravity if _in_range(it.gravity, 0.65, 1.5) else 1.0
        spec = orbit_spec(speed, gravity, pt)
        return Plan("show", "orbit", spec, explicit=it.explicit, types=sug.types, note=note(
            "An interactive orbit simulation is on screen: a satellite around a central body, with launch "
            "speed and gravity sliders in normalized units (circular when speed squared equals gravity, escape "
            "at twice). Explain briefly and invite the user to change speed or gravity."))
    named = fit.named_type(text)
    several = _several(text, sug) if it.explicit or _MAKE.search(text) else []
    if allowed and not several and (named is None or named in ("globe", "map", "molecule", "surface")):
        # ("as a pie chart" is not a globe; "a timeline and a map" is two visuals, not an instant map)
        ready = instant(sug, text, pt, it.explicit, fit.signals(text))
        if ready is not None:
            type_id, spec = ready
            what = WHAT.get(type_id) or ("simulation" if catalog.CATALOG[type_id]["kind"] == "sim" else "visual")
            return Plan("show", spec["kind"], spec, explicit=it.explicit, types=sug.types, note=note(
                SHOWN_NOTE.format(what=what, desc=describe(spec)[:400])))
    if several:
        # "a bar chart and a map of…", "a flowchart and a 3D model of…": one panel each, on one board
        return Plan("pass", catalog.CATALOG[several[0]]["kind"], explicit=True, types=sug.types,
                    panels=[(t, "") for t in several])
    if it.explicit:
        if wants_chart and it.example:
            return Plan("pass", "chart", illustrative=True, explicit=True, types=sug.types, note=EXAMPLE_NOTE)
        if wants_chart and (MY_DATA.search(text) or LIVE.search(text)):
            # the user's own figures, or live ones (today's weather, prices right now): never made up
            return Plan("none", "chart", explicit=True, types=sug.types, note=note(
                "The user asked for a chart but gave no values. Do not invent numbers: ask for the values "
                "(for example \"A 84, B 91, C 126\") or offer a diagram of the idea instead."))
        if not subject_words(text):
            # "can you show me a line graph?", "show me what you can draw": no subject to draw. A chart type
            # gets a labelled example chart; anything else the gallery of what the engine draws.
            if wants_chart:
                return Plan("pass", "chart", illustrative=True, explicit=True, types=sug.types, note=EXAMPLE_NOTE)
            if fit.named_type(text) == "globe":
                # "show me the 3d globe": the globe itself (it showed the gallery of examples)
                spec = checked_proposal({"version": 2, "kind": "globe", "title": "A Terra" if pt else "The Earth",
                                         "summary": "Arraste para girar o globo." if pt else "Drag to turn the globe."})
                return Plan("show", "globe", spec, explicit=True, note=note(
                    SHOWN_NOTE.format(what="globe", desc=describe(spec)[:400])))
            spec = checked_proposal(gallery.board(pt))
            return Plan("show", "board", spec, explicit=True, note=note(gallery.note(pt)))
        sig = fit.signals(text)
        named = fit.named_type(text)
        # A type the user named ("in a bar chart", "as a timeline") is what they get; otherwise the cue words,
        # within the form the user asked for ("a graph of", "in 3D").
        panels = [(named, "")] if named in catalog.CATALOG else _panels(sug, sig, explicit=True)
        kind = catalog.CATALOG[panels[0][0]]["kind"] if panels else None
        # Nothing settled by the wording: the model chooses after the answer, among the types that fit
        # (never a flowchart by default: "show me X" is not a procedure unless X is one).
        return Plan("pass", kind, explicit=True, types=sug.types, panels=panels, family=sig.family)
    if it.process and it.kind == "graph" and (mode == "request" or choose.gate(text)):
        # "How does X work?" / "explain me how you work": asking for an explanation of a process is
        # asking for its diagram too (both modes, any endpoint). Not forced over a visual on screen.
        sig = fit.signals(text)
        panels = _panels(sug, sig)
        if panels and panels[0][0] == "system":
            return Plan("pass", "system", types=sug.types, panels=panels)
        if not panels or catalog.CATALOG[panels[0][0]]["kind"] != "graph":
            panels = [("flowchart", "")] + [p for p in (panels or []) if p[0] != "flowchart"][:1]
        return Plan("pass", "graph", types=sug.types, panels=panels)
    if mode == "auto" and allowed:
        sig = fit.signals(text)
        panels = _panels(sug, sig)
        if panels and sug.strength() >= 4 and catalog.CATALOG[panels[0][0]]["kind"] != "graph":
            return Plan("pass", catalog.CATALOG[panels[0][0]]["kind"], types=sug.types, panels=panels,
                        family=sig.family)
        kind = catalog.CATALOG[panels[0][0]]["kind"] if panels else None
        return Plan("maybe", kind, types=sug.types, panels=panels, family=sig.family)
    return Plan(types=sug.types)


def _panels(sug: choose.Suggestion, sig: Optional["fit.Signals"] = None, explicit: bool = False) -> Optional[list]:
    """The cue words' choice: one panel, or two that show different things (a place + its figures, a
    procedure + its trend); None when the model should decide. Every type is checked by ``fit``.
    Only types of the form the user asked for are considered ("a graph of", "in 3D": ``fit.FAMILIES``)."""
    family = sig.family if sig is not None else None
    types = [t for t in sug.types if t in fit.FAMILIES[family]] if family else list(sug.types)
    if family and types and sug.scores[types[0]] < sug.strength():
        # The subject is best drawn otherwise, but the user asked for this form: "the water cycle in 3D" is a
        # 3D model of the water cycle (not a water molecule); a chart of it is the model's choice among charts.
        return [("model", "")] if family == "3d" else None
    if family in ("3d", "sim") and not types and sig is not None and fit.fits("space", sig, explicit):
        return [("space", "")]                        # "simulate a tornado": a scene that moves by formulas
    if family == "3d" and not types:
        return [("model", "")]
    if family == "sim" and not types and sig is not None and fit.fits("dynamics", sig, explicit):
        return [("dynamics", "")]                     # "simulate a rabbit population": a rule of change
    if not types or sug.scores[types[0]] < 2:
        return None
    best = types[0]
    panels = [(best, "")]
    if best in ("globe", "map") and len(types) > 1:
        second = types[1]
        if second in catalog.DATA_TYPES and sug.scores[second] >= 3:
            panels.append((second, ""))
    elif best in catalog.DATA_TYPES and sug.countries and "map" in sug.scores and best != "map":
        panels.append(("map", ""))
    elif best in fit.GRAPHS and len(types) > 1:
        second = types[1]                             # "how does inflation work and how did it change since 2000?"
        if second in catalog.DATA_TYPES + ("timeline",) and sug.scores[second] >= 3:
            panels.append((second, ""))
    if sig is not None:
        # Before the answer exists only what the question settles is checked (a place, a procedure, a
        # simulation's subject); dates, figures and lists are checked again with the answer (composer).
        decided = [t for t, _ in panels if t in fit.GRAPHS or t in ("globe", "map") or t in fit.TEMPLATES]
        if decided and not all(fit.fits(t, sig, explicit) for t in decided):
            panels = fit.check_panels(panels, sig, explicit)
    return panels or None


# Figures nobody can know from general knowledge: what happens now, today or next (a model would make
# them up). General knowledge (GPU memory sizes, populations, prices over years...) is charted with the
# label "approximate figures from the model's knowledge; not verified".
LIVE = re.compile(r"\b(today|tonight|tomorrow|right now|at the moment|live|real[- ]time|forecast|this (?:week|weekend|"
                  r"morning|afternoon|evening)|next (?:week|month|year)|hoje|amanh[aã]|neste momento|ao vivo|"
                  # "agora" alone opens a follow-up ("agora faça um gráfico disso"); "agora?" / "agora mesmo" is live
                  r"agora(?=\s*(?:mesmo\b|[?.!]|$))|"
                  r"tempo real|previs[aã]o|esta semana|semana que vem|pr[oó]xim[oa] (?:semana|m[eê]s|ano))\b", re.I)

# Words that ask for a visual but say nothing about its subject ("can you show me a cool diagram?").
_FILLER = set("""
a an the some any something anything stuff thing things one this that these those it them me you your yours i we us
my our can could would will please pls just now more also again then so ok okay hey hi hello arnold see look show
draw plot chart charts graph graphs diagram diagrams visual visuals visualization visualize visualise picture image
render display give make create build demo demonstrate example examples sample samples cool nice awesome interesting
amazing beautiful fun funny creative impressive fancy random simple quick little big what how if whether in on of
with for to from into as at by about engine engines line lines bar bars pie donut area scatter flowchart flow mind
map maps globe 3d model models interactive kind kinds type types sort sorts like want wanna let lets let's do does
did is are be been was were have has had there here very really mostrar mostre mostra me um uma uns umas o os as
algo alguma algum coisa coisas legal bonito interessante desenhe desenha desenhar gráfico grafico gráficos graficos
diagrama diagramas exemplo exemplos visualização visualizacao motor de do da em no na com para por você voce pode
consegue quero ver and or but e ou mas timeline timelines table tables tree cycle network hierarchy
sankey heatmap histogram radar gauge funnel treemap mindmap chronology waterfall boxplot bubble
""".split())


def from_notes(p: Plan, text: str, notes: str) -> Plan:
    """A chart that was refused because the message holds none of the user's own figures, when their notes hold them."""
    if not (p.action == "none" and p.kind == "chart" and p.explicit and not p.edit_of and MY_DATA.search(text) and not LIVE.search(text)) \
            or len(grounding.stated_numbers(notes)) < 2:
        return p
    sig = fit.signals(text, notes)
    form = sig.named or next(iter(p.types or ()), "") or fit.best(sig, True)
    return Plan("pass", "chart", explicit=True, types=p.types, panels=[(form, "")] if form else None, question=p.question)


def subject_words(text: str) -> list[str]:
    """The words of a request that name what to draw (empty: the request names no subject)."""
    words = re.findall(r"[a-zà-ÿ0-9']+", (text or "").lower())
    return [w for w in words if w not in _FILLER and not w.isdigit() and len(w) > 1]


def worth_a_diagram(question: str, answer: str) -> bool:
    """Auto mode: does this finished answer explain a structure worth drawing?"""
    if not answer or "```" in answer or len(answer) < 280:
        return False
    if re.search(r"\b(translat\w*|tradu\w*|hello|hi|thanks|obrigad\w*|ol[aá]|oi)\b", question, re.I) and len(question) < 40:
        return False
    steps = len(re.findall(r"^\s*(?:\d+[.)]|[-*•])\s+\S", answer, re.M))
    connectives = len(re.findall(r"\b(first|then|next|finally|after that|primeiro|depois|em seguida|por fim)\b",
                                 answer, re.I))
    return steps >= 3 or connectives >= 3


_TOPIC = re.compile(r"\b(explain|tell me about|describe|overview of|history of|what (?:is|are|was|were) (?:the )?"
                    r"\w+(?:\s+\w+)?\??$|explique|expli(?:ca|que)|fale sobre|me conte sobre|descreva|hist[oó]ria d)", re.I)


def worth_a_visual(question: str, answer: str) -> bool:
    """Auto mode: is there a visual that fits this question and answer, and enough answer to draw from?
    (``fit``: places, a procedure, dated events, figures, options, kinds, aspects... never just length.)"""
    if not answer or "```" in answer or not choose.gate(question):
        return False
    sig = fit.signals(question, answer)
    if not fit.allowed(sig):
        return False
    if sig.geographic or sig.process or sig.cues and max(sig.cues.values()) >= 3 or sig.cues.get("compare", 0) >= 2:
        return len(answer) >= 60                     # (compare >= 2: "compare X and Y", "vs", "pros and cons")
    if _TOPIC.search(question) and len(answer) >= 150:
        return True                                  # a subject explained at length: let the decide pass judge
    if len(answer) < 220:
        return False
    return sig.numbers >= 4 or sig.dates >= 3 or len(sig.answer_places) >= 2 or sig.list_items >= 3 or \
        worth_a_diagram(question, answer)


# -- code ------------------------------------------------------------------------------------------
# Short code stays in the chat bubble; a listing longer than this is shown in the view (as text: the page
# never runs it) and the bubble keeps only its first lines.
CODE_VIEW_LINES = 16
_CODE_FENCE = re.compile(r"^[ \t]*```[ \t]*([\w+#.-]*)[^\n]*\n(.*?)^[ \t]*```", re.M | re.S)


def code_spec(answer: str, portuguese: bool = False) -> Optional[dict]:
    """The longest fenced code block of an answer, as a code panel, when it is too long for the chat."""
    best = None
    for m in _CODE_FENCE.finditer(claims.mask(answer or "")):
        language = m.group(1).lower()
        if language == "diagram":
            continue
        lines = m.group(2).replace("\r\n", "\n").rstrip("\n").split("\n")
        if best is None or len(lines) > len(best[1]):
            best = (language, lines)
    if best is None or len(best[1]) <= CODE_VIEW_LINES:
        return None
    language, lines = best
    clean = [re.sub(r"[\x00-\x08\x0A-\x1F\x7F]", "", line)[:400] for line in lines]
    if len(clean) > 600:
        more = len(clean) - 599
        clean = clean[:599] + [f"... {more} more lines in the answer"]
    name = language if re.fullmatch(r"[A-Za-z0-9+#._-]{1,20}", language or "") else ""
    title = (f"Código {name}" if portuguese else f"{name.capitalize()} code") if name else \
        ("Código" if portuguese else "Code")
    summary = ("O código da resposta, mostrado como texto (nunca é executado)." if portuguese else
               "The code from the answer, shown as text (never run).")
    spec = {"version": 2, "kind": "code", "title": title[:72], "summary": summary, "lines": clean}
    if name:
        spec["language"] = name
    try:
        return checked_proposal(spec)
    except VisualError:
        return None
