"""Which parts Arnold had when, and how they were joined: any version can be drawn as it was.

``PARTS`` and ``LINKS`` carry the version each arrived with ("0" is what there was before the first published version,
"0.0" the rebuild of December 2026) and what a part was at the time, where that changed. ``at`` draws the whole of Arnold
at a version, ``version`` what one version touched, with the parts it changed in colour and a step for each change.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from ..core import about
from . import draw


@dataclass(frozen=True)
class Part:
    id: str
    label: str
    look: str
    since: str
    group: str
    was: tuple[tuple[str, str], ...]          # (from this version on, what it was), oldest first
    words: str                                # a changelog line with one of these is about this part


GROUPS = (("sense", "Senses and face"), ("mind", "Mind"), ("reach", "Hands and reach"), ("keep", "What it keeps"), ("care", "Looking after itself"))

PARTS = (
    Part("window", "Window", "screen", "0", "sense",
         (("0", "One window with four pages: Chat, Models, Browser, Settings. All of it in a single file of 3,250 lines."),
          ("0.0", "Pages that only show state; the work moved to services and child processes."),
          ("0.01", "Home with a stage and a chat side by side, and a page for each part."),
          ("0.05", "The Overview map joins the pages; a floating chat follows everywhere."),
          ("0.65", "One typeface and one scale for every page; outlines stand in for what is still loading.")),
         r"typeface|scale|placeholders|interface|chat:|chat tools|window|settings|notification|rail|page'?s buttons|copy full|logs|status line|animation|glass|panel|live view|toast|greeting|handoff"),
    Part("eye", "The eye", "eye", "0.01", "sense",
         (("0.01", "A living iris that shows what Arnold is doing. Red while active."), ("0.04", "The same eye, blue while active, and livelier when idle."),
          ("0.61", "A ring runs around it while the big model thinks, so waiting never looks like idling.")), r"\beye\b|iris"),
    Part("voice", "Voice", "speaker", "0.01", "sense",
         (("0.01", "Hears with Whisper and speaks with Kokoro, both on the processor."), ("0.35", "Starts speaking after the first clause instead of the first sentence.")),
         r"voice|speech|speak|hearing|whisper|kokoro|microphone|aloud"),
    Part("chat", "Chat session", "text", "0", "mind",
         (("0", "Sends the conversation to one model and streams the reply."), ("0.0", "One pipeline for local models and APIs, with no silent switch between them."),
          ("0.33", "Also decides who answers: the small model, the big one, or both."), ("0.61", "Answers sums, conversions and the time with no model at all."),
          ("0.66", "A reply is text, set formulas, tables and code; the voice reads the formulas as words."),
          ("0.109", "Asks the big model for one word first where it is not sure whether something is ordered.")),
         r"reply|replies|chat\b|regenerate|follow-up|the date|today|thinking|formulas"),
    Part("model", "Big model", "brain", "0", "mind",
         (("0", "An API model. A local one was planned and had not been proven."), ("0.0", "A local model on llama.cpp, or an API the user chooses."),
          ("0.60", "The same, but it leaves room on the graphics card for the rest of the computer."), ("0.61", "The same, with an end to its thinking.")),
         r"reasoning model|27b|muse|model check|big model|loaded|llama|\bcore\b|thinking"),
    Part("cortex", "Small model", "idea", "0.33", "mind",
         (("0.33", "A small model on the processor. Small talk alone; otherwise one guarded line while the big model works."),
          ("0.35", "Keeps talking about what is really going on until the answer begins."), ("0.61", "Gives an honest first guess, which the big model reads and corrects.")),
         r"cortex|bicameral|small model|first take|simple questions"),
    Part("visual", "Visual engine", "chart", "0.01", "sense",
         (("0.01", "Diagrams, charts, globes and simulations from checked data, in a sealed page."), ("0.07", "Also pictures from the web and pictures made on this computer."),
          ("0.59", "Also 39 live labs, lessons, worked maths, sheets and calendars."), ("0.60", "54 labs, scenes and systems; up to four views that move with the words."),
          ("0.62", "The smallest model that can do it writes each visual; richer ones are made while nobody waits."),
          ("0.67", "Diagrams go where the voice is; the globe and the map are drawn by the graphics card."),
          ("0.74", "80 chart types; the form follows the figures and the question.")),
         r"visual|chart|globe|diagram|picture|image|3d|molecule|surface|simulation|\blab|lesson|view|flowchart|timeline|data file|graph\b|draws?\b|scatter|map"),
    Part("browser", "Browser agent", "globe", "0", "reach",
         (("0", "Could open a page and press a button in a test. No real tasks yet."), ("0.0", "Does real tasks in its own browser, step by step, under a strict policy."),
          ("0.07", "The same, and you can watch it live inside Arnold.")), r"browser|web page|blocked link|task\b|tasks\b|docs\.python"),
    Part("reflex", "System 1", "chip", "0.0", "reach",
         (("0.0", "Laya, a small decision model that picks the next click."), ("0.08", "The same, on the processor whenever a big model fills the graphics card."),
          ("0.14", "The same, choosing from a shortlist instead of the whole page.")), r"system 1|laya|decision"),
    Part("search", "Web search", "lens", "0.01", "reach",
         (("0.01", "Wikipedia or a search server of your own, only when switched on."), ("0.07", "The whole web, with hidden orders to the model removed from every page."),
          ("0.10", "Also reads data files, so that charts are drawn from real figures.")), r"web|search(?! model)|duckduckgo|injection|hidden|attack|epi|github|page line"),
    Part("library", "Model library", "queue", "0", "reach",
         (("0", "Browsed models on Hugging Face; the download failed."), ("0.0", "Finds, downloads and checks model files."), ("0.05", "Also says how well each model fits this computer.")),
         r"models?:|discover|recommended|hardware[- ]fit|hardware verdict|api profile|fit\b|download|benchmark|quick check|brand|bits per weight|voice engine|hub"),
    Part("memory", "Memory", "database", "0.0", "keep",
         (("0.0", "A log of what happened. It was kept, but not used yet."), ("0.07", "Learns facts and rules as you talk, and uses them."),
          ("0.42", "Keeps itself under a size limit and forgets the least needed first."), ("0.102", "Also finds what was said in earlier conversations, when you ask."),
          ("0.106", "Goes over finished conversations while you are away: what stayed open, what you said about yourself."),
          ("0.107", "Brings up what belongs to a remark, without being asked, and keeps a diary."),
          ("0.108", "One rule for the facts a message gets; it holds with hundreds of them."),
          ("0.110", "Ends what is no longer so, also after months, and says beside an old quote what became of it."),
          ("0.114", "Its search by meaning is a part of its own on the map, and another model can do it.")), r"memor|remember|brain|learn|forget|rule|topic|search model|by meaning"),
    Part("identity", "Identity", "person", "0.0", "keep", (("0.0", "Name, manner and what you chose to tell it, in a file of its own that no model can change."),),
         r"identity|persona|(?<!api )profile"),
    Part("knowledge", "Knowledge", "document", "0.72", "keep",
         (("0.72", "A folder of Markdown notes to read, write, search and see as a map. Not used for thinking yet."), ("0.73", "Both minds are given the passages a question is about; a keeper decides what may be written back."), ("0.82", "Say \u201cnote this\u201d and I write a note from the conversation."), ("0.83", "The map stands beside the note and shows what I wrote and learned."), ("0.116", "A folder of my own, which follows my memory, and which you can correct.")), r"\bknowledge\b|\bnotes?\b|written word|obsidian"),
    Part("vault", "Vault", "lock", "0.01", "keep", (("0.01", "Encrypted personal data. It never reaches an API model."), ("0.80", "You choose the password at the first use; none is built in.")), r"vault"),
    Part("self", "Self-knowledge", "document", "0.04", "keep",
         (("0.04", "A file with its version, abilities and limits, in every prompt."), ("0.41", "The same, now written from the full list of changes."),
          ("0.63", "Arnold Updates: a database of its whole development, with diagrams."), ("0.111", "Says what is new since the last talk, at once and without a model.")), r"self-knowledge|own (?:version|record|development|improvement)|knows its|milestone|record|updates"),
    Part("map", "Overview", "network", "0.05", "care",
         (("0.05", "A live map of all parts and their state."), ("0.52", "Also shows the way each answer took."), ("0.55", "Also lets you cut and join the links, and keep arrangements."),
          ("0.64", "The same, and beside the chat a second map that shows how one reply comes about.")),
         r"overview|route|preset|node\b|hippocampus|chain of thought|thoughts?\b"),
    Part("governor", "Performance dial", "energy", "0.60", "care",
         (("0.60", "Limits how much of the computer the models may take."), ("0.62", "The same as one dial in three places, with a live hardware panel."), ("0.75", "A second knob for how long I think, and a panel that can be docked."), ("0.78", "Every reply is measured and scored, and I say what holds me back."), ("0.79", "The big model goes back to the graphics card by itself."), ("0.81", "The big model reads ahead while the small one guesses.")),
         r"performance|room|dial|hardware panel|processor time|graphics memory|computer smooth"),
    Part("studio", "Background studio", "clock", "0.62", "care", (("0.62", "Prepares richer visuals of the last answers while nobody is waiting."),), r"nobody is waiting|in the background"),
)
BY_ID = {p.id: p for p in PARTS}
ROOM = 18                                                       # parts of one system diagram (visual.schema.json)

LINKS = (("window", "chat", "0", "your words", ""), ("voice", "chat", "0.01", "speech", ""), ("chat", "model", "0", "question", ""), ("chat", "cortex", "0.33", "", ""),
         ("cortex", "model", "0.61", "first guess", "control"), ("model", "visual", "0.01", "data", ""), ("model", "voice", "0.01", "answer", ""), ("model", "eye", "0.01", "", "control"),
         ("model", "browser", "0", "plan", ""), ("reflex", "browser", "0.0", "next click", "control"), ("search", "model", "0.01", "pages", ""), ("library", "model", "0", "files", ""),
         ("memory", "chat", "0.07", "facts", ""), ("chat", "memory", "0.0", "events", "back"), ("identity", "chat", "0.0", "who I am", ""), ("vault", "chat", "0.01", "if allowed", "control"),
         ("knowledge", "window", "0.72", "notes", ""), ("knowledge", "chat", "0.73", "passages", ""), ("self", "chat", "0.04", "my story", ""), ("map", "chat", "0.05", "", "control"), ("governor", "model", "0.60", "limits", "control"), ("studio", "visual", "0.62", "", "control"),
         ("visual", "window", "0.01", "the stage", ""))


def key(version: str) -> tuple[int, ...]:
    """"0" < "0.0" < "0.01" < "0.63"."""
    if version == "0":
        return (-1, 0)
    major, _dot, minor = version.partition(".")
    return int(major), int(minor or 0)


def was(part: Part, version: str) -> str:
    return next((text for since, text in reversed(part.was) if key(since) <= key(version)), part.was[0][1])


def there(version: str) -> list[Part]:
    return [p for p in PARTS if key(p.since) <= key(version)]


def touched(note: str, version: str) -> Optional[Part]:
    """The part a changelog line is about: the one its first words name, else the one most of its words name."""
    here = there(version)
    head = note[:46]
    first = [(m.start(), i, p) for i, p in enumerate(here) if (m := re.search(p.words, head, re.I))]
    if first:
        return min(first, key=lambda f: (f[0], f[1]))[2]
    counts = [(len(re.findall(p.words, note, re.I)), -i, p) for i, p in enumerate(here)]
    best = max(counts, key=lambda c: (c[0], c[1]))
    return best[2] if best[0] else None


def _drawn(parts: list[Part], version: str, bright: set[str], title: str, summary: str, modes: list) -> dict:
    ids = {p.id for p in parts}
    links = [(a, b, label, kind) for a, b, since, label, kind in LINKS if key(since) <= key(version) and a in ids and b in ids]
    return draw.system_spec(title, summary,
                            [(p.id, "Arnold Updates" if p.id == "self" and key(version) >= key("0.63") else p.label, was(p, version), p.look, p.group if len(parts) > 6 else "",
                              ("cyan" if p.id in bright else "grey") if bright else "") for p in parts],
                            links, modes, GROUPS)


def at(version: str, title: str = "", summary: str = "") -> dict:
    """All of Arnold as it was at ``version``."""
    parts = there(version)
    count, folded = len(parts), len(parts) > ROOM
    if folded:                                                  # a diagram has no room for more: the studio stands inside the visual engine
        parts = [p for p in parts if p.id != "studio"]
    names = {"0": "Arnold before its first version", "0.0": "Arnold after the rebuild"}
    shown = names.get(version, f"Arnold at {version}")
    ways = [("Asking something", [(i, d, s) for i, d, s in (
        ("window", "You ask", "You type, or press the microphone where there is one."), ("chat", "Put together", was(BY_ID["chat"], version)),
        ("cortex", "First guess", was(BY_ID["cortex"], version)), ("model", "Think", was(BY_ID["model"], version)),
        ("visual", "Draw", was(BY_ID["visual"], version)), ("voice", "Speak", was(BY_ID["voice"], version))) if i in {p.id for p in parts}])]
    if version == "0":
        ways = [("As it was meant", [("window", "You ask", "The chat page of the first window."), ("chat", "Send", "The conversation goes to one model."), ("model", "Answer", was(BY_ID["model"], "0"))])]
    return _drawn(parts, version, set(), title or shown, summary or f"{count} parts{', the background studio drawn inside the visual engine' * folded}. Select one to read what it was at the time.", ways)


def _name(note: str) -> str:
    """A changelog line in a few words: "Fixed: after the small model's words" -> "Small model's words"."""
    text = re.sub(r"^(?:Fix(?:ed|es)[^:]{0,24}|Correction[^:]{0,12}|Bug hunt[^:.]{0,60}|Measured[^:]{0,40})[:.,]\s*", "", note)
    head = re.split(r"[:;(.]", text, maxsplit=1)[0] or text
    head = re.sub(r"^(?:the|a|an|after the|after)\s+", "", head.strip(), flags=re.I)
    return head[:1].upper() + head[1:]


def version(ver: str, date: str, notes: list[str]) -> dict:
    """What one version changed, on the Arnold of its day: the parts it touched in colour, a step for each change."""
    steps, bright = [], []
    for note in notes:
        part = touched(note, ver) or BY_ID["window"]
        if part.id not in bright:
            bright.append(part.id)
        steps.append((part.id, _name(note), note))
    near = [b for a, b, since, *_ in LINKS if a in bright and key(since) <= key(ver)] + [a for a, b, since, *_ in LINKS if b in bright and key(since) <= key(ver)]
    keep = dict.fromkeys(bright + ["chat"])                      # the parts it touched, then their neighbours, then the ones everybody knows
    for ident in near + ["window", "model", "visual", "voice", "memory"]:
        if ident in BY_ID and len(keep) < max(8, len(bright)):
            keep[ident] = None
    parts = [p for p in there(ver) if p.id in keep]
    return _drawn(parts, ver, set(bright), f"What {ver} changed", f"Released {date}. The parts it touched are lit; the light walks through the changes one by one.", [("The changes", steps[:14])])


def versions() -> dict[str, tuple[str, list[str]]]:
    return {v: (d, list(n)) for v, d, n in about.CHANGELOG}
