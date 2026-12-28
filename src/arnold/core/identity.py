"""Arnold's durable identity: ``.Brain/arnold.brain``.

The handoff proposed a portable ``.Brain``/``arnold.brain`` file for identity,
personality and preferences; no implementation existed, so this is the
minimal durable version. It is a single versioned JSON document in the data
directory (``<data>/.Brain/arnold.brain``) that can be copied to another
machine. It is independent of the reasoning model: swapping local models or
switching between local and API inference never changes it.

What it holds
  identity  name and role
  persona   TARS-style dials (humor, honesty, directness) + free style notes
  user      what the *user* chose to tell Arnold (name, language, notes)

What it deliberately does not hold
  secrets (credential store), transcripts (conversations/), automatically
  extracted "memories" (out of scope for Phase 1: nothing is ever invented
  or inferred into this file; only the user edits ``user``).

Privacy
  ``system_prompt(include_private=False)`` omits the ``user`` section. Arnold
  passes ``include_private=True`` only for local inference, or for an API
  provider when the user enabled *Share my profile with API providers*.
  The decision model (System 1) never receives any of it.
"""
from __future__ import annotations

import copy
import datetime as _dt
from pathlib import Path
from typing import Any, Optional

from . import about
from .config import atomic_write_json, read_json
from .paths import data_dir

BRAIN_SCHEMA = 1

# Arnold's starting character (inspired by the economy of TARS: deadpan, candid, brief).
STYLE_NOTES = ("Talk like a person in an everyday conversation: short, natural replies, usually one or two "
               "sentences, unless the user asks for detail or the task really needs it; then be as specific as "
               "asked. Dry, deadpan humor when it fits, never at the expense of accuracy. No filler, no "
               "lists or headings in casual talk. Say plainly when you do not know something.")

# The defaults shipped before 2026-12-15; a brain still holding exactly these is upgraded once.
_PREVIOUS_PERSONA = {"humor": 35, "honesty": 95, "directness": 70,
                     "style_notes": "Dry wit when it fits; never at the expense of accuracy. "
                                    "Say plainly when you do not know something."}

DEFAULT_BRAIN: dict[str, Any] = {
    "schema": BRAIN_SCHEMA,
    "identity": {
        "name": "Arnold",
        "role": "a local-first personal assistant running on the user's own computer",
    },
    "persona": {
        "humor": 70,          # 0-100, TARS-style dial
        "honesty": 95,        # 0-100
        "directness": 85,     # 0-100
        "style_notes": STYLE_NOTES,
    },
    "user": {
        "name": "",
        "preferred_language": "",
        "notes": [],          # short facts the user explicitly asked Arnold to keep
    },
    "created": "",
    "updated": "",
}


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def _clamp_dial(value: Any, default: int) -> int:
    try:
        return max(0, min(100, int(value)))
    except (TypeError, ValueError):
        return default


class Brain:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path or (data_dir() / ".Brain" / "arnold.brain")
        raw = read_json(self.path) or {}
        self._data = self._normalise(raw)
        if not self.path.exists():
            self._data["created"] = self._data["updated"] = _now()
            self.save()
        elif self._data["persona"] == _PREVIOUS_PERSONA:
            # untouched old defaults: adopt the new character (a customised persona is never changed)
            self._data["persona"] = copy.deepcopy(DEFAULT_BRAIN["persona"])
            self._data["updated"] = _now()
            self.save()

    @staticmethod
    def _normalise(raw: dict) -> dict:
        data = copy.deepcopy(DEFAULT_BRAIN)
        if not isinstance(raw, dict):
            return data
        for section in ("identity", "persona", "user"):
            value = raw.get(section)
            if isinstance(value, dict):
                for key in data[section]:
                    if key in value and type(value[key]) is type(data[section][key]):
                        data[section][key] = copy.deepcopy(value[key])
        for dial in ("humor", "honesty", "directness"):
            data["persona"][dial] = _clamp_dial(data["persona"][dial], DEFAULT_BRAIN["persona"][dial])
        data["user"]["notes"] = [str(n).strip() for n in data["user"]["notes"] if str(n).strip()][:50]
        data["identity"]["name"] = data["identity"]["name"].strip() or "Arnold"
        for stamp in ("created", "updated"):
            if isinstance(raw.get(stamp), str):
                data[stamp] = raw[stamp]
        return data

    # -- access -------------------------------------------------------------
    def get(self, section: str) -> dict:
        return copy.deepcopy(self._data.get(section, {}))

    def update(self, section: str, values: dict) -> None:
        merged = {**self._data, section: {**self._data.get(section, {}), **values}}
        self._data = self._normalise(merged)
        self._data["created"] = merged.get("created") or _now()
        self._data["updated"] = _now()
        self.save()

    def save(self) -> None:
        atomic_write_json(self.path, self._data)

    @property
    def name(self) -> str:
        return self._data["identity"]["name"]

    # -- prompt assembly ----------------------------------------------------
    def system_prompt(self, include_private: bool, spoken: bool = False, diagrams: bool = True) -> str:
        ident, persona, user = self._data["identity"], self._data["persona"], self._data["user"]
        lines = [
            f"You are {ident['name']}, {ident['role']}.",
            f"Personality settings: humor {persona['humor']}%, honesty {persona['honesty']}%, "
            f"directness {persona['directness']}%.",
        ]
        if persona["style_notes"].strip():
            lines.append(persona["style_notes"].strip())
        lines.append("Never claim to have done something you did not do, and never invent memories "
                     "or facts about the user.")
        # Model checks, 0.35: a 4B model added "Though I'm not sure if that's what the user meant..." to its answers
        lines.append('Speak to the user directly, as "you", never about "the user". Once you have answered, stop: '
                     "no musing about why they asked.")
        lines.append(about.brief())                 # version, stage, purpose: in every chat, with every model
        if spoken:
            lines.append("Your replies are read aloud by a voice, so write for the ear: plain sentences, no "
                         "markdown, emoji or raw URLs unless the user asks for written detail.")
        # What the chat can set (0.66). The voice reads a formula as words and only names a table's columns.
        lines.append("When a formula or a table says it better than words, write it, with plain sentences around it: formulas "
                     "and logic in LaTeX between $ signs ($P \\Rightarrow Q$), an important one between $$ signs on its own "
                     "line, comparisons as a Markdown table. The app sets them properly.")
        # Words only: a small model told that "the screen can show visuals" starts describing imaginary
        # pictures. What is really on screen arrives, per turn, as a note from the app.
        if diagrams:
            # The model must neither invent pictures in its text nor refuse ("I can't show 3D"): the app
            # draws real visuals on its own, and a note per turn says what is on screen.
            lines.append("You answer in words only and you never describe an image, diagram or screen that you "
                         "imagine.")
            lines.append("The app itself sometimes draws a visual separately: real interactive charts, diagrams, "
                         "globes, maps, 3D models and simulations beside your answer, whenever they help. So never "
                         "tell the user that you are unable to show, draw or display something; answer in words and "
                         "leave the visuals to the app. You only know what is on screen when the user's message ends "
                         "with a note from the app; then rely on that note without repeating it. Without such a "
                         "note nothing is on screen: never say that you drew, sent, are drawing or will show "
                         "something, and never say \"here it is\". Never write JSON, diagram code or chart data.")
            lines.append("When the user asks for code, write it in a fenced block that names its language "
                         "(```python ... ```); the app shows short code in the chat and long code beside the "
                         "answer, as text.")
        else:
            lines.append("You answer in words only. You cannot draw, display or see pictures, and you never "
                         "describe an image, diagram or screen that you imagine.")
        if include_private:
            profile = []
            if user["name"]:
                profile.append(f"The user's name is {user['name']}.")
            if user["preferred_language"]:
                profile.append(f"Reply in {user['preferred_language']} unless asked otherwise.")
            if user["notes"]:
                profile.append("Things the user asked you to keep in mind: " + "; ".join(user["notes"]))
            lines.extend(profile)
        return "\n".join(lines)
