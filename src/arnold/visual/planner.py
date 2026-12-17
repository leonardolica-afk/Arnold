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
``maybe``     Auto mode: after the answer, if it has substance, the composer runs; the model may
              still decide that no visual helps. Nothing is promised in the note.
Each plan may carry ``note``: context for the model that is never shown in the transcript, and
``focus``: the item to highlight while the answer is given.

``current`` is the verified state of the visual on screen (see ``ChatSession``).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from . import catalog, choose, data, fit, geo, intent, normalize
from .spec import describe, format_number, item_label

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
             "do not describe it at length and do not mention this note."

ORBIT_TEXT = {
    "en": ("What keeps a satellite in orbit?",
           "Change the launch speed or gravity to explore the path. Drag to rotate the view."),
    "pt": ("O que mantém um satélite em órbita?",
           "Mude a velocidade de lançamento ou a gravidade para explorar a trajetória. Arraste para girar."),
}
INSTANT = ("double_slit", "pendulum", "projectile", "vectorscope", "harmonics", "spring", "wave", "orbit",
           "solar_system", "atom", "shapes", "function", "globe")
WHAT = {"globe": "3D globe", "solar_system": "3D model of the solar system", "atom": "3D model of the atom",
        "shapes": "3D view of the shapes", "function": "plot of the function", "orbit": "orbit simulation"}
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
    if kind in ("globe", "map", "stats", "timeline", "compare", "proportion"):
        return kind
    return None


_CHART_WORDS = re.compile(r"\b(?:as|into|to|in|like|em|como|num|numa|de)\s+(?:a\s+|an\s+|um\s+|uma\s+|o\s+)?"
                          r"([\w ]{2,24}?)(?:\s+(?:chart|graph|plot|gr[aá]fico))?\s*[.!?]?$", re.I)
_MAKE_IT = re.compile(r"\b(?:make|turn|change|show|switch|convert|draw|redo|fa[cç]a|transforme|mude|mostre)\s+"
                      r"(?:it|this|that|them|isso|isto)\s+(?:into\s+|to\s+|as\s+|in\s+|em\s+|como\s+|num\s+|numa\s+)?"
                      r"(?:a\s+|an\s+|um\s+|uma\s+)?([\w ]{2,24}?)(?:\s+(?:chart|graph|plot|gr[aá]fico))?\s*[.!?]?$", re.I)
_SIM_SET = re.compile(r"\b(wavelength|separation|slits?|length|gravity|damping|angle|speed|velocity|frequency|"
                      r"freq_x|freq_y|phase|harmonics|mass|stiffness|amplitude|comprimento de onda|separa[cç][aã]o|"
                      r"comprimento|gravidade|amortecimento|[aâ]ngulo|velocidade|frequ[eê]ncia|fase|harm[oô]nicos|"
                      r"massa|rigidez)\b\D{0,16}?(-?\d+(?:[.,]\d+)?)", re.I)
_SIM_WORD = {"comprimento de onda": "wavelength", "separação": "separation", "separacao": "separation",
             "comprimento": "length", "gravidade": "gravity", "amortecimento": "damping", "ângulo": "angle",
             "angulo": "angle", "velocidade": "speed", "velocity": "speed", "frequência": "frequency",
             "frequencia": "frequency", "fase": "phase", "harmônicos": "harmonics", "harmonicos": "harmonics",
             "massa": "mass", "rigidez": "stiffness", "slit": "slits"}


def _edit(text: str, it: intent.Intent, current: dict, pt: bool) -> Optional[Plan]:
    spec = current["spec"]
    kind = spec["kind"]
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
                name = target.replace("_", " ")
                return Plan("edit", kind, new, reply=(f"Como {name}." if pt else f"As a {name} chart."), edit_of=True)
            return Plan("reject", kind, reply=("Esses dados não cabem nesse tipo de gráfico." if pt else
                                               f"This data does not fit a {target.replace('_', ' ')} chart."))
    if kind in ("globe", "map") and len(text) < 80:
        if kind == "globe" and re.search(r"\b(flat|2d|plano|mapa plano|world map|on a map|num mapa)\b", text, re.I):
            return Plan("edit", "map", dict(spec, kind="map"), reply="Mapa plano." if pt else "Flat map.", edit_of=True)
        if kind == "map" and re.search(r"\b(globe|3d|globo)\b", text, re.I):
            return Plan("edit", "globe", dict(spec, kind="globe"), reply="Globo." if pt else "Globe.", edit_of=True)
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
    if kind == "graph" and it.graph_edit and not it.deictic:
        return Plan("pass", "graph", note=note(_on_screen(current), (
            "The diagram will be updated after your answer; reply in one short sentence." if not pt else
            "O diagrama será atualizado depois da sua resposta; responda em uma frase curta.")),
                    edit_of=True, explicit=True)
    type_id = type_of(spec)
    if it.graph_edit and not it.deictic and type_id and catalog.CATALOG[type_id]["schema"]:
        return Plan("pass", kind, note=note(_on_screen(current), (
            "The visual will be updated after your answer; reply in one short sentence." if not pt else
            "O visual será atualizado depois da sua resposta; responda em uma frase curta.")),
                    edit_of=True, explicit=True, revise=(type_id, spec))
    return None


def _on_screen(current: dict) -> str:
    return f"On screen now: {describe(current['spec'])}"


def instant(sug: choose.Suggestion, text: str, pt: bool, explicit: bool,
            sig: Optional["fit.Signals"] = None) -> Optional[tuple[str, dict]]:
    """A template visual for the message's subject, ready now (no model)."""
    from . import templates
    from .composer import local_panel
    from .spec import VisualError, checked_proposal

    for type_id in sug.types[:3]:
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
    # the fit signals have it (close spellings, regions and their countries).
    if sig is not None and sig.geographic and (sig.location or explicit) and not sig.process:
        ids = list(sig.places) or [c for r in sig.regions for c in fit.REGIONS.get(r, [])]
        if ids:
            flat = len(ids) >= 3
            try:
                return ("map" if flat else "globe"), checked_proposal(templates.globe_for(ids, pt, flat=flat))
            except VisualError:
                return None
    return None


def _user_plot(series: data.Series, text: str, pt: bool) -> Optional[dict]:
    """The user's own values as a pie/donut/... when they asked for that chart type (values exact)."""
    from .spec import VisualError, checked_proposal

    m = re.search(r"\b(pie|donut|doughnut|treemap|funnel|radar|pizza|rosca|funil|horizontal bars?|"
                  r"barras horizontais|waterfall|cascata|pareto|polar)\b", text, re.I)
    chart = normalize.fuzzy(m.group(1), normalize.CHART_ALIASES) if m else None
    if not chart:
        return None
    labels = [p["label"] for p in series.points]
    values = [p["value"] for p in series.points]
    spec = {"version": 2, "kind": "plot", "chart": chart, "title": series.title[:72],
            "summary": data.summary(series.points, series.unit, "bar", pt)[:210],
            "source": "Valores da sua mensagem" if pt else "Values from your message"}
    if series.unit:
        spec["unit"] = series.unit[:16]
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


def plan(text: str, mode: str, current: Optional[dict] = None, endpoint_kind: str = "local") -> Plan:
    if mode not in MODES or mode == "off":
        return Plan()
    it = intent.read(text)
    pt = data.looks_portuguese(text)
    if current is not None:
        edit = _edit(text, it, current, pt)
        if edit is not None:
            return edit
        if it.deictic:
            selected = current.get("selected")
            label, detail = item_label(current["spec"], selected) if selected else ("", "")
            if label:
                return Plan("none", current["spec"]["kind"], focus=selected, note=note(
                    _on_screen(current), f"The user selected \"{label}\": {detail} Answer about that item, briefly."))
            return Plan("none", note=note(_on_screen(current), "Nothing is selected in it."))
    series = data.series(text, it.style)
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
    if (it.explicit and it.kind == "orbit") or (mode == "auto" and allowed and sug.best == "orbit"
                                                and ("?" in text or intent.GRAPH.search(text))):
        speed = it.speed if _in_range(it.speed, 0.65, 1.35) else 1.0
        gravity = it.gravity if _in_range(it.gravity, 0.65, 1.5) else 1.0
        spec = orbit_spec(speed, gravity, pt)
        return Plan("show", "orbit", spec, explicit=it.explicit, types=sug.types, note=note(
            "An interactive orbit simulation is on screen: a satellite around a central body, with launch "
            "speed and gravity sliders in normalized units (circular when speed squared equals gravity, escape "
            "at twice). Explain briefly and invite the user to change speed or gravity."))
    if allowed:
        ready = instant(sug, text, pt, it.explicit, fit.signals(text))
        if ready is not None:
            type_id, spec = ready
            what = WHAT.get(type_id) or ("simulation" if catalog.CATALOG[type_id]["kind"] == "sim" else "visual")
            return Plan("show", spec["kind"], spec, explicit=it.explicit, types=sug.types, note=note(
                SHOWN_NOTE.format(what=what, desc=describe(spec)[:400])))
    if it.explicit:
        if it.kind == "chart" and it.example:
            return Plan("pass", "chart", illustrative=True, explicit=True, types=sug.types, note=note(
                "An illustrative example chart will be drawn after your answer and labelled as illustrative. "
                "Keep the answer short."))
        if it.kind == "chart" and (MY_DATA.search(text) or not _knowable(text, sug)):
            return Plan("none", "chart", explicit=True, types=sug.types, note=note(
                "The user asked for a chart but gave no values. Do not invent numbers: ask for the values "
                "(for example \"A 84, B 91, C 126\") or offer a diagram of the idea instead."))
        sig = fit.signals(text)
        panels = _panels(sug, sig, explicit=True)
        kind = catalog.CATALOG[panels[0][0]]["kind"] if panels else None
        # Nothing settled by the wording: the model chooses after the answer, among the types that fit
        # (never a flowchart by default: "show me X" is not a procedure unless X is one).
        return Plan("pass", kind, explicit=True, types=sug.types, panels=panels)
    if it.process and it.kind == "graph" and (mode == "request" or choose.gate(text)):
        # "How does X work?" / "explain me how you work": asking for an explanation of a process is
        # asking for its diagram too (both modes, any endpoint). Not forced over a visual on screen.
        sig = fit.signals(text)
        panels = _panels(sug, sig)
        if not panels or catalog.CATALOG[panels[0][0]]["kind"] != "graph":
            panels = [("flowchart", "")] + [p for p in (panels or []) if p[0] != "flowchart"][:1]
        return Plan("pass", "graph", types=sug.types, panels=panels)
    if mode == "auto" and allowed:
        sig = fit.signals(text)
        panels = _panels(sug, sig)
        if panels and sug.strength() >= 4 and catalog.CATALOG[panels[0][0]]["kind"] != "graph":
            return Plan("pass", catalog.CATALOG[panels[0][0]]["kind"], types=sug.types, panels=panels)
        kind = catalog.CATALOG[panels[0][0]]["kind"] if panels else None
        return Plan("maybe", kind, types=sug.types, panels=panels)
    return Plan(types=sug.types)


def _panels(sug: choose.Suggestion, sig: Optional["fit.Signals"] = None, explicit: bool = False) -> Optional[list]:
    """The cue words' choice: one panel, or two that show different things (a place + its figures, a
    procedure + its trend); None when the model should decide. Every type is checked by ``fit``."""
    if not sug.types or sug.strength() < 2:
        return None
    best = sug.best
    panels = [(best, "")]
    if best in ("globe", "map") and len(sug.types) > 1:
        second = sug.types[1]
        if second in catalog.DATA_TYPES and sug.scores[second] >= 3:
            panels.append((second, ""))
    elif best in catalog.DATA_TYPES and sug.countries and "map" in sug.scores and best != "map":
        panels.append(("map", ""))
    elif best in fit.GRAPHS and len(sug.types) > 1:
        second = sug.types[1]                         # "how does inflation work and how did it change since 2000?"
        if second in catalog.DATA_TYPES + ("timeline",) and sug.scores[second] >= 3:
            panels.append((second, ""))
    if sig is not None:
        # Before the answer exists only what the question settles is checked (a place, a procedure, a
        # simulation's subject); dates, figures and lists are checked again with the answer (composer).
        decided = [t for t, _ in panels if t in fit.GRAPHS or t in ("globe", "map") or t in fit.TEMPLATES]
        if decided and not all(fit.fits(t, sig, explicit) for t in decided):
            panels = fit.check_panels(panels, sig, explicit)
    return panels or None


def _knowable(text: str, sug: choose.Suggestion) -> bool:
    """Is this about public, general knowledge (so approximate figures can be shown, labelled as such)?"""
    return bool(sug.countries) or any(t in sug.scores for t in ("line", "donut", "bar_horizontal", "histogram",
                                                                "sankey", "stats", "proportion", "timeline")) or \
        bool(re.search(r"\b(world|global|mundo|mundial|history|hist[oó]ria|planets?|elements?|countries|pa[ií]ses|"
                       r"cities|cidades|since|desde|population|popula[cç][aã]o|gdp|pib)\b", text, re.I))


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
    if sig.geographic or sig.process or sig.cues and max(sig.cues.values()) >= 3:
        return len(answer) >= 60
    if _TOPIC.search(question) and len(answer) >= 150:
        return True                                  # a subject explained at length: let the decide pass judge
    if len(answer) < 220:
        return False
    return sig.numbers >= 4 or sig.dates >= 3 or len(sig.answer_places) >= 2 or sig.list_items >= 3 or \
        worth_a_diagram(question, answer)
