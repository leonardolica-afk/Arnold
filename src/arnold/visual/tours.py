"""Guided tours: a simulation answered at once, with words that know what the stage shows (pure, no Qt, no model).

Asking for a simulation used to start a language model: on a busy graphics card that meant minutes of thinking for a
sentence or two, and the picture stood still meanwhile. The words for each lab are now written by hand
(``tour_texts.py``) and the reply is there in the same instant, as a small set of views on one stage:

    the simulation  |  the formulas it runs on, line by line  |  a related simulation

``Tour.says`` is what Arnold says and ``Tour.beats`` what happens on the stage while he says it: from which character
on, which view is in front, and the preset or settings its simulation moves to. The controller plays the beats as the
voice is heard, or at a reading pace when there is none.

``follow`` makes such beats for an answer a model wrote: when it speaks of "the black hole" the simulation goes there.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Iterable, Optional

from . import labs, story
from .lab_catalog import LABS
from .spec import checked_proposal
from .tour_texts import TEXTS

MAX_BEATS = 24
READING_CPS = 17.0                        # characters a second when nothing is heard: a calm reading pace


@dataclass(frozen=True)
class Part:
    text: str                             # "English~Português"
    maths: bool = False                   # said while the formulas are in front
    preset: str = ""
    params: tuple = ()                    # ((control, value), ...)


@dataclass(frozen=True)
class Script:
    lab: str
    related: tuple[str, ...]
    parts: tuple[Part, ...]
    notes: tuple[str, ...]                # one per formula of the lab
    asked: dict                           # preset or "key=value" -> (words, do the lab's formulas apply?)


@dataclass(frozen=True)
class Tour:
    spec: dict                            # a board, already checked
    says: str
    beats: list = field(default_factory=list)      # [{"at", "panel", "preset"?, "params"?}]


def _two(text: str) -> str:
    return "~".join(p.strip() for p in text.split("~", 1))


def _value(control: dict, raw: str) -> Any:
    if control["t"] == "slider":
        value = float(raw)
        return int(value) if value == int(value) else value
    return raw == "true" if control["t"] == "toggle" else raw


@lru_cache(maxsize=1)
def scripts() -> dict[str, Script]:
    out: dict[str, Script] = {}
    for block in re.split(r"(?m)^@", TEXTS)[1:]:
        lines = [x for x in block.splitlines() if x.strip()]
        lab_id, related = (x.strip() for x in lines[0].split(":", 1))
        known, presets = labs.controls(labs.by_id()[lab_id]), {p["id"] for p in labs.by_id()[lab_id]["presets"]}
        parts, notes, asked, preset = [], [], {}, ""
        for line in lines[1:]:
            mark, text = line[0], line[1:].strip()
            if mark == "=":
                notes.append(_two(text))
            elif mark == "#":
                parts.append(Part(_two(text), maths=True))
            elif mark in "+-":
                where, text = (x.strip() for x in text.split("|", 1))
                asked[where] = (_two(text), mark == "+")
            elif mark == ">":
                where, text = (x.strip() for x in text.split("|", 1))
                params: tuple = ()
                if where in presets:
                    preset = where
                else:                             # settings on top of the preset before them
                    params = tuple((k, _value(known[k], v)) for k, v in (w.split("=", 1) for w in where.split()))
                parts.append(Part(_two(text), preset=preset, params=params))
            else:
                raise ValueError(f"tour of {lab_id}: {line[:60]!r}")
        out[lab_id] = Script(lab_id, tuple(related.split()), tuple(parts), tuple(notes), asked)
    return out


# -- the views -------------------------------------------------------------------------------------------------------
_MATHS_TITLE = "What it runs on~O que está por trás"
_MATHS_SUMMARY = "The rule this simulation follows, line by line.~A regra que esta simulação segue, linha por linha."
_ONE_FORMULA = "The one line this simulation follows.~A única linha que esta simulação segue."


def maths(lab_id: str, lang: str = "en") -> Optional[dict]:
    """The lab's formulas as a visual of their own, each with a line that says what it means."""
    tex = labs.by_id()[lab_id].get("tex") or []
    if not tex:
        return None
    notes = scripts()[lab_id].notes
    steps = [{"tex": t, **({"note": labs.tr(notes[i], lang)} if i < len(notes) else {})} for i, t in enumerate(tex)]
    out = {"version": 2, "kind": "math", "title": labs.tr(_MATHS_TITLE, lang),
           "summary": labs.tr(_ONE_FORMULA if len(steps) == 1 else _MATHS_SUMMARY, lang), "steps": steps}
    return {**out, "lang": "pt"} if lang == "pt" else out


def next_door(lab_id: str, seen: Iterable[str] = ()) -> Optional[str]:
    """The simulation offered beside this one: a related one the conversation has not opened yet."""
    known, near = set(seen) | {lab_id}, scripts()[lab_id].related
    return next((r for r in near if r not in known), None)


def views(lab_id: str, lang: str = "en", preset: Optional[str] = None, params: Optional[dict] = None, seen: Iterable[str] = ()) -> dict:
    """The set that opens a lab: the simulation, its formulas and a related simulation, as one board."""
    first = labs.spec_for(lab_id, lang, preset, params)
    beside = next_door(lab_id, seen)
    panels = [first, maths(lab_id, lang), labs.spec_for(beside, lang) if beside else None]
    return board([p for p in panels if p])


def board(panels: list[dict]) -> dict:
    """Several views as one visual, named after the first; one alone stays itself."""
    if len(panels) == 1:
        return checked_proposal(panels[0])
    return checked_proposal({"version": 2, "kind": "board", "title": panels[0]["title"], "summary": panels[0]["summary"], "panels": panels})


# -- the talk ----------------------------------------------------------------------------------------------------------
# How the talk hands over to the simulation next door. Which one is said depends on the lab, so it is the same each time.
_LAST = ("One more for the road: \u201c{}\u201d.~E mais uma, para a viagem: \u201c{}\u201d.",
         "If you liked that, its cousin is next door: \u201c{}\u201d.~Se você gostou, a prima dela mora ao lado: \u201c{}\u201d.",
         "And in case you are not tired of me yet, here is \u201c{}\u201d.~E se você ainda não se cansou de mim, aqui está \u201c{}\u201d.",
         "I have put another one beside it: \u201c{}\u201d. Do have a play.~Deixei mais uma ao lado: \u201c{}\u201d. Pode brincar à vontade.")
_HERE = "Here it is, set the way you asked.~Aqui está, do jeito que você pediu."


def _heard(note: str, lang: str) -> str:
    """A written note as something to say: without the bold of its first words."""
    return labs.tr(note, lang).replace("**", "")


def _talk(panels: list[dict], said: list[tuple]) -> Tour:
    """``said``: (words, view, preset, params) in the order they are spoken."""
    text, beats = "", []
    for words, panel, preset, params in said:
        words = words.strip()
        if not words:
            continue
        text += "\n\n" if text else ""
        beat: dict[str, Any] = {"at": len(text), "panel": panel}
        if preset:
            beat["preset"] = preset
        if params:
            beat["params"] = dict(params)
        beats.append(beat)
        text += words
    return Tour(board(panels), text, beats)


def tour(lab_id: str, lang: str = "en", preset: Optional[str] = None, params: Optional[dict] = None, lead: str = "",
         seen: Iterable[str] = ()) -> Tour:
    """The answer to "show me this simulation". ``preset`` / ``params``: how the request wants it opened, which then
    comes first. ``lead``: a sentence said before everything else."""
    script = scripts()[lab_id]
    lab = labs.by_id()[lab_id]
    parts = list(script.parts)
    first = parts[0].preset
    said: list[tuple] = []
    apply = True                                  # do the lab's formulas belong to what was asked?
    if params or (preset and preset not in {p.preset for p in parts if not p.maths and not p.params}):
        # a scene of its own: its line, and the formulas when they are the ones it follows; it stays as it was asked
        key = preset or next((f"{k}={v}" for k, v in (params or {}).items()), "")
        words, apply = script.asked.get(key) or (f"{labs.tr(_HERE, lang)} {_heard(lab['how'][0], lang)}", True)
        said.append((labs.tr(words, lang), 0, preset, params))
        said += [(labs.tr(p.text, lang), 1, "", None) for p in parts if p.maths and apply]
        said += [(_heard(lab["look"][0], lang), 0, preset, params)] if not script.asked.get(key) and lab.get("look") else []
    else:
        if preset and preset != first:            # "a black hole": that part first, then the others in their order
            i = next(i for i, p in enumerate(parts) if p.preset == preset and not p.params and not p.maths)
            tail = [p for p in parts[i + 1:] if p.params and p.preset == preset][:1]
            asked = [parts[i], *tail]
            parts = asked + sorted((p for p in parts if p not in asked), key=lambda p: not p.maths)
        said += [(labs.tr(p.text, lang), 1 if p.maths else 0, p.preset, dict(p.params) or None) for p in parts]
    panels = [labs.spec_for(lab_id, lang, preset or (None if params else first), params), maths(lab_id, lang) if apply else None]
    panels = [p for p in panels if p]
    beside = next_door(lab_id, seen)
    if beside:
        said.append((labs.tr(_LAST[_place(lab_id) % len(_LAST)], lang).format(labs.tr(labs.by_id()[beside]["title"], lang)), len(panels), "", None))
        panels.append(labs.spec_for(beside, lang))
    if lead:
        said[0] = (f"{lead.strip()} {said[0][0]}", *said[0][1:])
    return _talk(panels, said)


def several(lab_ids: list[str], lang: str = "en", lead: str = "") -> Tour:
    """Two to four simulations side by side, each with its opening words ("show me three simulations")."""
    panels, said = [], []
    for i, lab_id in enumerate(lab_ids[:4]):
        opening = scripts()[lab_id].parts[0]
        panels.append(labs.spec_for(lab_id, lang, opening.preset))
        said.append((labs.tr(opening.text, lang), i, opening.preset, None))
    if lead and said:
        said[0] = (f"{lead.strip()} {said[0][0]}", *said[0][1:])
    return _talk(panels, said)


def _place(lab_id: str) -> int:
    return next(i for i, lab in enumerate(LABS) if lab["id"] == lab_id)


# -- beats from storage, and beats for an answer a model wrote --------------------------------------------------------
def _panels(spec: dict) -> list[dict]:
    return spec.get("panels") or [] if spec.get("kind") == "board" else [spec]


def checked_beats(beats: Any, spec: dict, text_len: int = 1_000_000) -> list[dict]:
    """The beats of a stored reply that still make sense for its visual; anything else in them is left out."""
    if not isinstance(beats, list):
        return []
    panels, out, last = _panels(spec), [], -1
    for beat in beats[:MAX_BEATS]:
        if not isinstance(beat, dict):
            continue
        at, panel = beat.get("at"), beat.get("panel")
        if isinstance(at, bool) or not isinstance(at, int) or not last < at < text_len or isinstance(panel, bool) or not isinstance(panel, int) \
                or not 0 <= panel < len(panels):
            continue
        clean: dict[str, Any] = {"at": at, "panel": panel}
        if panels[panel].get("kind") == "lab" and (beat.get("preset") or beat.get("params")):
            wanted = {"lab": panels[panel]["lab"], **{k: beat[k] for k in ("preset", "params") if beat.get(k)}}
            try:
                labs.check(wanted)
            except (labs.LabError, TypeError, AttributeError):
                continue
            clean.update({k: v for k, v in wanted.items() if k != "lab"})
        last = at
        out.append(clean)
    return out


def follow(answer: str, spec: dict, final: bool = True) -> list[dict]:
    """What the stage does while an answer about this visual is said: the view whose part it is, and for a simulation
    the preset a sentence speaks of ("a black hole", "bubble sort"). ``final``: the answer is complete."""
    panels = _panels(spec)
    starts = story.anchors(answer, spec, final) if len(panels) > 1 else [0]
    beats = [{"at": at, "panel": i} for i, at in enumerate(starts)]
    for i, panel in enumerate(panels):
        if panel.get("kind") != "lab" or i >= len(starts):
            continue
        end = starts[i + 1] if i + 1 < len(starts) else len(answer) + 1
        now, since = panel.get("preset"), starts[i]
        for at, words in story.sentence_texts(answer):
            if not starts[i] <= at < end or at - since < 60:           # (a sentence or so between two changes)
                continue
            preset, params = labs.settings_for(panel["lab"], words)
            if preset and preset != now:
                beats.append({"at": at, "panel": i, "preset": preset})
                now, since = preset, at
    beats.sort(key=lambda b: b["at"])
    return beats[:MAX_BEATS]


def beat_at(beats: list[dict], heard: float) -> int:
    """The index of the beat being said (-1: none yet)."""
    now = -1
    for i, beat in enumerate(beats):
        if beat["at"] <= heard:
            now = i
    return now

