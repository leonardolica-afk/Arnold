"""Decide, per user message, what the visual side of the turn is (pure, no Qt, no model).

``plan(text, mode, current, endpoint_kind)`` -> :class:`Plan` with one ``action``:

``none``      nothing visual (greetings, facts, translations, code, unsupported subjects...)
``show``      a complete, validated visual is ready now, built without inference: a chart of
              values the user wrote, or the orbit template. It is attached to the answer as the
              answer starts, so it can appear while Arnold is still talking.
``edit``      a change to the visual on screen that needs no model at all (bars <-> line, orbit
              speed/gravity, keeping the other parameter at its *live* value). ``reply`` is the
              short local answer; ``spec`` the new revision of the same logical visual.
``reject``    an edit that cannot be applied (e.g. out of range); ``reply`` says why.
``pass``      after the normal answer, one bounded structured request to the *same* reasoning
              model produces a diagram (or an explicitly illustrative example chart, or an edit
              of the current diagram).
``maybe``     Auto mode only: decide after the answer whether a diagram adds real value.
Each plan may carry ``note``: context for the model that is never shown in the transcript
(what is on screen, the selected item, "do not invent numbers"), and ``focus``: the item to
highlight while the answer is given.

``current`` is the verified state of the visual on screen (see ``ChatSession``): its spec, the
item the user selected and the live slider values, all already checked against that spec.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from . import data, intent
from .spec import describe, format_number, item_label

MODES = ("off", "request", "auto")
NOTE_PREFIX = "[Screen note: "


def note(*parts: str) -> str:
    """Every note to the model has this one form. A model that echoes it back writes a block
    starting with "[Screen", which ``claims`` hides from the transcript, the voice and the history."""
    return NOTE_PREFIX + " ".join(p.strip() for p in parts if p.strip()) + "]"


GRAPH_NOTE = note("Arnold will draw a diagram of your explanation after you answer. Explain in a few clear steps; "
                  "keep it short; do not mention the diagram or this note.")

ORBIT_TEXT = {
    "en": ("What keeps a satellite in orbit?",
           "Change the launch speed or gravity to explore the path. Drag to rotate the view."),
    "pt": ("O que mantém um satélite em órbita?",
           "Mude a velocidade de lançamento ou a gravidade para explorar a trajetória. Arraste para girar."),
}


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


def orbit_spec(speed: float = 1.0, gravity: float = 1.0, portuguese: bool = False) -> dict:
    title, summary = ORBIT_TEXT["pt" if portuguese else "en"]
    return {"version": 1, "kind": "orbit", "title": title, "summary": summary,
            "speed": round(float(speed), 3), "gravity": round(float(gravity), 3)}


def _in_range(value: Optional[float], lo: float, hi: float) -> bool:
    return value is not None and lo <= value <= hi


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
    if kind == "graph" and it.graph_edit and not it.deictic:
        return Plan("pass", "graph", note=note(_on_screen(current), (
            "The diagram will be updated after your answer; reply in one short sentence." if not pt else
            "O diagrama será atualizado depois da sua resposta; responda em uma frase curta.")),
                    edit_of=True, explicit=True)
    return None


def _on_screen(current: dict) -> str:
    return f"On screen now: {describe(current['spec'])}"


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
            spec = data.chart_spec(series, pt)
            return Plan("show", "chart", spec, explicit=it.explicit, note=note(
                f"A chart of the user's own values is on screen: {describe(spec)} Comment briefly on what it "
                "shows; do not list every value again and do not add numbers that are not there."))
        if it.kind == "orbit":
            speed = it.speed if _in_range(it.speed, 0.65, 1.35) else 1.0
            gravity = it.gravity if _in_range(it.gravity, 0.65, 1.5) else 1.0
            spec = orbit_spec(speed, gravity, pt)
            return Plan("show", "orbit", spec, explicit=True, note=note(
                "An interactive orbit simulation is on screen: a satellite around a central body, with launch "
                "speed and gravity sliders in normalized units (circular when speed squared equals gravity, escape "
                "at twice). Explain briefly and invite the user to change speed or gravity."))
        if it.kind == "chart":
            if it.example:
                return Plan("pass", "chart", illustrative=True, explicit=True, note=note(
                    "An illustrative example chart will be drawn after your answer and labelled as illustrative. "
                    "Keep the answer short."))
            return Plan("none", "chart", explicit=True, note=note(
                "The user asked for a chart but gave no values. Do not invent numbers: ask for the values "
                "(for example \"A 84, B 91, C 126\") or offer a diagram of the idea instead."))
        return Plan("pass", "graph", explicit=True, note=GRAPH_NOTE)
    if it.process and it.kind == "graph":
        # "How does X work?" / "explain me how you work": asking for an explanation of a process is
        # asking for its diagram too (both modes, any endpoint). Not forced over a visual on screen.
        return Plan("pass", "graph", note=GRAPH_NOTE)
    if mode == "auto":
        if it.kind == "orbit" and ("?" in text or intent.GRAPH.search(text)):
            spec = orbit_spec(portuguese=pt)
            return Plan("show", "orbit", spec, note=note(
                "An interactive orbit simulation is on screen with speed and gravity sliders. Mention it briefly."))
        if it.kind == "graph":
            return Plan("maybe", "graph")    # drawn only if the finished answer explains a structure
    return Plan()


def worth_a_diagram(question: str, answer: str) -> bool:
    """Auto mode: does this finished answer explain a structure worth drawing?"""
    import re

    if not answer or "```" in answer or len(answer) < 280:
        return False
    if re.search(r"\b(translat\w*|tradu\w*|hello|hi|thanks|obrigad\w*|ol[aá]|oi)\b", question, re.I) and len(question) < 40:
        return False
    steps = len(re.findall(r"^\s*(?:\d+[.)]|[-*•])\s+\S", answer, re.M))
    connectives = len(re.findall(r"\b(first|then|next|finally|after that|primeiro|depois|em seguida|por fim)\b",
                                 answer, re.I))
    return steps >= 3 or connectives >= 3
