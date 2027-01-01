"""Which section each change belongs to: one letter per note of ``core.about.CHANGELOG``, in its order.

A new version adds a line here; ``tests/test_sections.py`` fails while a note has no section."""
from __future__ import annotations

import re
from typing import Optional, Sequence

from ..core import about

SECTIONS = {   # letter -> (id, name, what belongs here)
    "C": ("core", "Core functions", "how a turn runs, prompts, identity, self-knowledge, tasks, time, new abilities of the core"),
    "B": ("mind", "Bicameral mind", "the small model (Conversational Cortex) beside the big one: first takes, narration, routing between them, thinking and its limits"),
    "K": ("memory", "Memory and knowledge", "learned facts and rules, notes, the vault's contents, projects, Arnold's own record of its development"),
    "V": ("visual", "Visual engine", "charts, diagrams, labs, globes, 3D, lessons, formulas as visuals, pictures: what is drawn on the stage and how it is chosen"),
    "U": ("ui", "Interface", "pages, panels, the eye, colours, movement, layout, the Overview map as a screen, how the chat looks"),
    "M": ("models", "Models and APIs", "model library, downloads, fit, recommendations, providers, API profiles"),
    "S": ("senses", "Voice, web and browser", "speech in and out, web search, browser tasks"),
    "P": ("speed", "Performance", "speed, memory of the card, measurement, background work that saves waiting"),
    "G": ("guard", "Security and privacy", "passwords, encryption, permissions, what may leave the computer, injection defences"),
    "F": ("fix", "Fixes", "something that was broken and works now; the main point of the note is the repair"),
    "D": ("dev", "Development", "tests, handoffs, reports, tools for building Arnold"),
}

OF = {
    "0.118": "KFBCUUKUUUD",
    "0.117": "PPBFD",
    "0.116": "KKKKUKUFFG",
    "0.115": "D",
    "0.114": "UMMPKVFFFFFD",
    "0.113": "VUVVGF",
    "0.112": "VVFFG",
    "0.111": "KKUKKFF",
    "0.110": "KKKKPFFFFFD",
    "0.109": "CUCKFFFD",
    "0.108": "KKKKFDD",
    "0.107": "KKKKGFPFD",
    "0.106": "KKKKGKFFGD",
    "0.105": "KMKKFFFDD",
    "0.104": "CKKKFFFPD",
    "0.103": "DDDDGGDP",
    "0.102": "KUCCCGGPD",
    "0.101": "GKGFFDD",
    "0.100": "VVFVGGGFFGFDD",
    "0.99": "KFVGFVD",
    "0.98": "FBFFV",
    "0.97": "FVBFCSD",
    "0.96": "SUSSP",
    "0.95": "KKUVKGSF",
    "0.94": "UUUUPF",
    "0.93": "FFFD",
    "0.92": "PPU",
    "0.91": "UVVF",
    "0.90": "UCDF",
    "0.89": "PBB",
    "0.88": "BMD",
    "0.87": "CCF",
    "0.86": "CCK",
    "0.85": "MMMM",
    "0.84": "KCD",
    "0.83": "UUUUUF",
    "0.82": "KKK",
    "0.81": "PPP",
    "0.80": "GGF",
    "0.79": "PBPP",
    "0.78": "PPPB",
    "0.77": "VVV",
    "0.76": "UUUF",
    "0.75": "UBUU",
    "0.74": "VVV",
    "0.73": "KKKKK",
    "0.72": "KKKK",
    "0.71": "KK",
    "0.70": "UUU",
    "0.69": "DD",
    "0.68": "PPFPFF",
    "0.67": "VVPPF",
    "0.66": "VUSUP",
    "0.65": "UUUUF",
    "0.64": "UUGF",
    "0.63": "KKKVFF",
    "0.62": "PUMVPMF",
    "0.61": "BBBUSF",
    "0.60": "VVPFVF",
    "0.59": "VVVVVF",
    "0.58": "DD",
    "0.57": "FFF",
    "0.56": "F",
    "0.55": "UB",
    "0.54": "UK",
    "0.53": "KFF",
    "0.52": "UUF",
    "0.51": "UU",
    "0.50": "F",
    "0.49": "FD",
    "0.48": "D",
    "0.47": "K",
    "0.46": "K",
    "0.45": "D",
    "0.44": "FF",
    "0.43": "C",
    "0.42": "KK",
    "0.41": "CC",
    "0.40": "K",
    "0.39": "FFFG",
    "0.38": "FUFD",
    "0.37": "V",
    "0.36": "FFFDGKF",
    "0.35": "BSMDF",
    "0.34": "FF",
    "0.33": "B",
    "0.32": "F",
    "0.31": "F",
    "0.30": "F",
    "0.29": "FF",
    "0.28": "F",
    "0.27": "D",
    "0.26": "K",
    "0.25": "G",
    "0.24": "K",
    "0.23": "FV",
    "0.22": "V",
    "0.21": "FS",
    "0.20": "GS",
    "0.19": "SS",
    "0.18": "PG",
    "0.17": "FFPF",
    "0.16": "SFF",
    "0.15": "SPF",
    "0.14": "PPP",
    "0.13": "FUFD",
    "0.12": "VV",
    "0.11": "DF",
    "0.10": "VVVVSSF",
    "0.09": "VMF",
    "0.08": "FPSFVFF",
    "0.07": "KSVVMFU",
    "0.06": "SMMUUFU",
    "0.05": "UMMU",
    "0.04": "CUU",
    "0.03": "VVV",
    "0.02": "V",
    "0.01": "C",
}

IDS = {ident: letter for letter, (ident, _name, _what) in SECTIONS.items()}
_CHANGED = re.compile(r"\b(?:updates?|chang(?:e|es|ed)|what'?s new|new in|latest|newest|recent(?:ly)?|lately|improve(?:d|ments?)|upgrades?|additions?|fixed|"
                      r"atualiza\w*|mudan[c\u00e7]as|mudou|novidades?|melhori\w+|corrig\w+)\b", re.I)
_MINE = re.compile(r"\b(?:you|your|yours|arnold(?:'s)?|voc[e\u00ea]|seus?|suas?|teus?|tuas?)\b", re.I)
_CUES = (("fix", r"bugs?|fix(?:es|ed)|repairs?|corre[c\u00e7][o\u00f5a\u00e3]\w*|corrig\w+"), ("guard", r"security|privacy|seguran[c\u00e7]a|privacidade"),
         ("speed", r"performance|speed|faster|desempenho|velocidade"), ("mind", r"bicameral|cortex|small model|two minds"),
         ("visual", r"visuals?(?: engine)?|charts?|diagrams?|labs?|visuais|gr[a\u00e1]ficos"), ("ui", r"ui|interface|look|design|pages?|panels?|visual interface|apar[e\u00ea]ncia|telas?"),
         ("core", r"core(?: functions?)?|n[u\u00fa]cleo"), ("memory", r"memory|memories|notes|knowledge|mem[o\u00f3]ria|notas"),
         ("models", r"models?|apis?|providers?|modelos?"), ("senses", r"voice|speech|browser|web search|voz|navegador"), ("dev", r"development tools?|tests?|handoffs?"))
_CUES = tuple((ident, re.compile(rf"\b(?:{words})\b", re.I)) for ident, words in _CUES)
_BUGS = re.compile(r"\b(?:which|what|quais) bugs\b", re.I)


def grouped(ver: str, notes: Sequence[str]) -> list[tuple[str, list[str]]]:
    """[(section, its notes)] of a version, in the order in which the changelog first names each section."""
    letters, out = OF.get(ver, ""), {}
    if len(letters) != len(notes):
        return [("Changes", list(notes))]                     # nobody has sorted it yet: told all the same
    for letter, note in zip(letters, notes):
        out.setdefault(SECTIONS[letter][1], []).append(note)
    return list(out.items())


def names(ver: str) -> list[str]:
    return list(dict.fromkeys(SECTIONS[x][1] for x in OF.get(ver, "")))


def notes_of(ident: str) -> list[tuple[str, str, str]]:
    """(version, date, note) of every change in a section, the newest first."""
    letter = IDS[ident]
    return [(v, d, n) for v, d, notes in about.CHANGELOG for x, n in zip(OF.get(v, ""), notes) if x == letter]


def asked(text: str) -> str:
    """The section whose changes a message asks about ("show me your latest UI improvements" -> "ui"), else ""."""
    text = (text or "").replace("\u2019", "'")
    if len(text.split()) > 24 or re.search(r"\b\d+\.\d+", text) or not (_CHANGED.search(text) and (_MINE.search(text) or _BUGS.search(text))):
        return ""
    return next((ident for ident, cue in _CUES if cue.search(text)), "")


def told(ident: str, room: int) -> str:
    """The newest changes of a section for a prompt, as many whole ones as fit."""
    _id, name, what = SECTIONS[IDS[ident]]
    found = notes_of(ident)
    out = [f"## Your changes in the section {name} ({what}): {len(found)} so far, the newest first"]
    left = room - len(out[0])
    for ver, date, note in found:
        line = f"- {ver} ({date}): {note}"
        if len(line) + 1 > left:
            break
        out.append(line)
        left -= len(line) + 1
    return "\n".join(out)


def timeline(ident: str) -> Optional[dict]:
    """The versions that changed a section, on one line."""
    from . import draw
    from .titles import TITLES
    by: dict[str, tuple[str, list[str]]] = {}
    for ver, date, note in notes_of(ident):
        by.setdefault(ver, (date, []))[1].append(note)
    if len(by) < 2:
        return None
    shown = list(by.items())[:about.TIMELINE_MAX][::-1]
    name, left = SECTIONS[IDS[ident]][1], len(by) - len(shown)
    return draw.timeline(f"{name}: what changed", f"The newest {len(shown)} versions that changed it" + (f"; {left} earlier ones are left out." if left else "."),
                         [(date, f"{ver} {TITLES.get(ver, '')}".strip(), " ".join(notes)) for ver, (date, notes) in shown])()


def chart() -> dict:
    """How many changes each section has had."""
    from . import draw
    count = {name: len(notes_of(ident)) for ident, name, _w in SECTIONS.values()}
    return draw.bars("Where the work went", f"Changes in each section since 0.01, up to {about.VERSION}. Every note of the changelog counts once.",
                     sorted(((n, c) for n, c in count.items() if c), key=lambda x: -x[1]), name="Changes")()
