"""Overview: Arnold's subsystems as a living map around the CORE (the reasoning model).

Every node is a real part of Arnold, named after the brain region it plays, with its live state:

* Visual Cortex: the visual engine (charts, diagrams, 3D, globes, drawn locally);
* Auditory Cortex: speech (Whisper listens, Kokoro speaks);
* Motor Cortex: the browser (Playwright automation);
* Hippocampus: memory (the event log and reviewed memories in ``.Brain/arnold.db``);
* Entorhinal Cortex: the small search model that finds what means the same (``past/meaning.py``). It works for the
  Hippocampus, so its line goes there and not to the CORE;
* Arnold Updates: the record of its own development (``record.db``), which either of the two minds may read;
* Brainstem Reflex: the fast decision model (Laya);
* Conversational Cortex: the small quick model beside the CORE (small talk alone, an opener on slow turns);
* Prefrontal Execution: web search and typed tools (a coder/agent model is on the roadmap);
* CORE: the reasoning model, with its measured speed and its hardware verdict (``models.fit``).

Nodes can be dragged; positions persist in ``overview.layout`` and "Reset layout" restores them.
The canvas zooms (wheel, anchored at the cursor) and pans (drag the background); double-click resets
the view. Zoomed out or in a narrow window, nodes collapse to icon badges with tooltips so text
never clips. Links are cubic Béziers from each node to the CORE's rim that follow the drag; small
pulses travel along links of running subsystems. Hover lights a node's 1.5 px border in its hardware
verdict colour (models in memory: the CORE, the decision model) or its state colour; a click opens
the frosted inspector, through which the graph keeps glowing. Nothing on this page is sample data:
a subsystem that is off or not installed says so.

The parts that can run another model (the CORE, the Conversational Cortex and the Entorhinal Cortex) carry a drop-down: their model
name on the node opens the list (``models.choices``), and the inspector opens with it at the top.

Presets keep an arrangement under a name: where the parts sit, which links are connected and the Conversational
Cortex's model ("Default" is the shipped one). A preset never switches the reasoning model: a large load is never
the side effect of a menu.

A right-click on a link (or its region) disconnects that part from the CORE or connects it again: each link
is a switch Arnold already has (visuals, speaking replies, web search, memories given and learned, the
Conversational Cortex), so the map, the quick settings and Settings always agree. A cut link is drawn broken.

Each turn's route is drawn live (``core.turn_route``, the bicameral mind's stage 2): the parts a turn used are
numbered in the order they joined, their links light in the route's colour and, while a part works, pulses run fast
along its link (toward the CORE for what feeds it, outward for what it drives). A strip at the bottom says what
each part did and for how long ("Now: …", then "Last turn: …"); the last route stays, dimmed, until the next turn.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPainterPathStroker, QPen,
                           QRadialGradient, QRegion)
from PySide6.QtWidgets import (QApplication, QComboBox, QHBoxLayout, QInputDialog, QMenu, QToolTip, QVBoxLayout,
                               QWidget)

from ..models import choices as model_choices
from ..models import fit
from ..models.hub import format_params
from ..models.registry import display_name
from . import icons, motion, theme
from .animated import driver, reduced_motion
from .blit import blit, plain
from .chrome import IconButton
from .kit import FrostedDrawer, TierPill, card, section_title, stagger_in
from .model_detail import Switch
from .resource_profile import Planned, ResourceProfile
from .widgets import Choice, as_text, button, label, text_label

STATE_COLORS = {"ok": theme.GOOD, "warn": theme.WARN, "bad": theme.BAD, "off": "#8A949E", "planned": "#8A949E"}
STATE_WORDS = {"ok": "Running", "warn": "Needs attention", "bad": "Failed", "off": "Off", "planned": "Planned"}
NODE_W, NODE_H = 236, 64
CORE_R = 74.0
BADGE_R = 34.0                  # a collapsed node (zoomed out or narrow): an icon badge, readable
LOD_ZOOM = 0.78                 # below this zoom the nodes collapse
PILL_H = 20.0                   # a model drop-down's pill on a node card or on the CORE
NARROW_W = 860                  # ... and in a canvas narrower than this
ZOOM_MIN, ZOOM_MAX = 0.5, 2.2

ROUTE_COLOR = "#9BDFFF"            # the turn's route: one colour, apart from the state colours (health)
OUTWARD = {"visual", "cortex", "motor"}          # driven by the CORE; the rest feed it (Auditory: by its step)

DEFAULT_POS = {"visual": (0.20, 0.20), "auditory": (0.56, 0.13), "motor": (0.82, 0.24),
               "hippocampus": (0.17, 0.42), "meaning": (0.13, 0.60), "brainstem": (0.18, 0.78), "prefrontal": (0.34, 0.92),
               "cortex": (0.84, 0.48), "record": (0.62, 0.90), "knowledge": (0.83, 0.71)}


@dataclass
class Node:
    id: str
    title: str
    engine: str
    status: str
    state: str                       # ok | warn | bad | off | planned
    icon: str
    color: str                       # hover / selection colour
    details: list = field(default_factory=list)
    target: Optional[dict] = None    # where it is configured
    pos: tuple = (0.5, 0.5)          # relative centre (0..1)
    facts: list = field(default_factory=list)     # [(name, value)]: the inspector's "Now" rows
    toggles: list = field(default_factory=list)   # [(text, config key, on value, off value)]
    actions: list = field(default_factory=list)   # [(text, target dict | callable)]
    choices: list = field(default_factory=list)   # [models.choices.Choice]: the drop-down's models
    lists: list = field(default_factory=list)     # [(card title, [line])]: the inspector's extra cards
    link: Optional[bool] = None                   # connected to the CORE; None: a link that cannot be cut
    model: str = ""                               # the model the drop-down names on the node
    beside: Optional[tuple] = None                # (another node, connected?): a second line, to that node
    core: bool = True                             # False: its link goes to ``beside`` instead of the CORE


# the links a preset keeps, and the shipped arrangement
PRESET_LINKS = ("visual", "auditory", "prefrontal", "hippocampus", "meaning", "cortex", "record", "knowledge")
DEFAULT_PRESET = {"name": "Default", "layout": [], "cortex_model": "",
                  "links": {"visual": True, "auditory": True, "prefrontal": False, "hippocampus": True, "meaning": True, "cortex": True, "record": True, "knowledge": True}}

# where a drop-down's "find more" entry leads
FIND_MORE = {"core": ("Open Models \u2192", {"page": "models", "section": "My models"}),
             "cortex": ("Find small models \u2192", {"page": "models", "find": "cortex"}),
             "meaning": ("Find search models \u2192", {"page": "models", "find": "search"})}


def link_on(services, node_id: str) -> Optional[bool]:
    """Is this part connected to the CORE? Each link is an existing switch; None for a part without one."""
    cfg = services.config
    if node_id == "visual":
        return cfg.get("visual.mode", "auto") != "off"
    if node_id == "auditory":
        return bool(cfg.get("voice.output", True))
    if node_id == "prefrontal":
        return bool(getattr(services, "web_search", False))
    if node_id == "hippocampus":
        return bool(cfg.get("memory.recall", True))
    if node_id == "meaning":
        return bool(cfg.get("memory.meaning", True))
    if node_id == "cortex":
        return bool(cfg.get("cortex.enabled", True))
    if node_id == "record":
        return bool(cfg.get("record.core", True))
    if node_id == "knowledge":
        return bool(cfg.get("knowledge.core", True))
    return None


def set_link(services, node_id: str, on: bool) -> None:
    """Connect a part to the CORE or disconnect it, through its switch. The Hippocampus carries both ways: a cut
    gives the model no memories and learns none."""
    cfg = services.config
    if node_id == "visual":
        if not on:
            cfg.set("visual.mode", "off")
        elif cfg.get("visual.mode", "auto") == "off":
            cfg.set("visual.mode", "auto")
    elif node_id == "auditory":
        cfg.set("voice.output", bool(on))
    elif node_id == "prefrontal":
        services.set_web_search(bool(on))
    elif node_id == "hippocampus":
        cfg.set("memory.recall", bool(on))
        cfg.set("memory.auto", bool(on))
    elif node_id == "meaning":
        cfg.set("memory.meaning", bool(on))
    elif node_id == "cortex":
        cfg.set("cortex.enabled", bool(on))
    elif node_id == "record":
        cfg.set("record.core", bool(on))
    elif node_id == "knowledge":
        cfg.set("knowledge.core", bool(on))


def core_info(services) -> dict:
    """The CORE: what reasons, how fast it was measured, and how it fits this PC."""
    cfg = services.config
    mode = cfg.get("reasoning.mode", "disabled")
    rt = services.runtime
    info = {"mode": mode, "title": "Reasoning off", "lines": ["Choose a model in Models"], "verdict": None,
            "key": "", "entry": None, "speed": None, "state": "off"}
    if mode == "local":
        entry = rt.model or (services.registry.get(cfg.get("reasoning.local.model_key", "")) or {})
        if entry:
            name = display_name(entry)
            params = format_params(entry.get("parameters"))
            speed = fit.measured(cfg.get("models.speed", []), entry.get("key", ""))
            bench = fit.measured(cfg.get("models.bench", []), entry.get("key", ""))
            tok = (speed or {}).get("tok_s") or (bench or {}).get("tok_s")
            state_word = {"ready": "Active", "loading": "Loading", "starting": "Starting",
                          "failed": "Failed"}.get(rt.state, "Not loaded")
            bits = [b for b in [params if params != "?" else "", state_word, f"{tok:.0f} tok/s" if tok else ""] if b]
            ctx = int(cfg.get("reasoning.local.ctx_size", 8192) or 8192)
            rec = {i.get("id") for i in services.recommender.items}
            info.update(title=name, lines=[" • ".join(bits)], key=entry.get("key", ""), entry=entry, speed=tok,
                        verdict=fit.model_compatibility(entry, services.hardware, ctx,
                                                        recommended=entry.get("repo_id") in rec),
                        state="ok" if rt.state == "ready" else "bad" if rt.state == "failed" else "warn")
        else:
            info.update(title="No local model", lines=["Pick one in Models"], state="warn")
    elif mode == "api":
        profile = cfg.active_api_profile()
        info.update(title=profile["name"] if profile else "API (no profile)",
                    lines=["Remote API model" if profile else "Add a profile in Settings"],
                    state="ok" if profile else "warn")
    info["choices"] = model_choices.core_choices(cfg, services.registry)
    return info


def subsystems(services) -> list[Node]:
    """The peripheral nodes, each with its real state."""
    cfg = services.config
    nodes: list[Node] = []
    vmode = cfg.get("visual.mode", "auto")
    from ..visual import images as _images

    gen = _images.generator_ready(cfg)
    vstate_v = "off" if vmode == "off" else "ok" if gen else "warn"    # running, but no image model yet
    nodes.append(Node("visual", "Visual Cortex", "Visual engine",
                      "Off" if vmode == "off" else "Ready" if gen else "No image model",
                      vstate_v, "image", "",
                      ["Charts, diagrams, 3D models, globes and simulations, drawn locally in the stage.",
                       "With web search on it can show pictures from Wikipedia and free collections and use real figures "
                       "for charts.",
                       "Image generation: " + ("stable-diffusion.cpp is set up." if gen else
                                               "not set up yet (an \u201csd\u201d executable and a model file in "
                                               "Settings \u2192 Visual answers).")],
                      {"page": "settings", "section": "Voice & appearance", "setting": "visual",
                       "action": "Open settings"},
                      facts=[("Mode", {"auto": "Whenever a visual helps", "request": "Only when asked",
                                       "off": "Off"}.get(vmode, vmode)),
                             ("Pictures from the web", {"wikimedia": "Wikipedia, Commons", "any": "Any website"}.get(cfg.get("visual.picture_sources"), "Free collections") if cfg.get("visual.web_images", True) else "Off"),
                             ("Image generation", _images.generator_label(cfg))],
                      toggles=[("Show visuals", "visual.mode", "auto", "off"),
                               ("Pictures from the web (with web search)", "visual.web_images", True, False)],
                      actions=[("Find image models", {"page": "models", "find": "image"})]))
    voice = services.voice
    vstate = {"ready": "ok", "starting": "warn", "failed": "bad", "off": "off"}.get(voice.state, "warn")
    wants = cfg.get("voice.output") or cfg.get("voice.input")
    if not wants and vstate != "bad":
        vstate = "off"
    hear = cfg.get("voice.stt_repo", "") or "Whisper small (pinned)"
    speak = cfg.get("voice.tts_repo", "") or "Kokoro-82M (pinned)"
    nodes.append(Node("auditory", "Auditory Cortex", f"{hear.split('/')[-1]} · {speak.split('/')[-1]}",
                      _short(voice.describe()), vstate,
                      "wave", "", ["Listens with Whisper (faster-whisper) and speaks with Kokoro, in a local worker "
                                   "process on the CPU. Nothing is sent anywhere."],
                      {"page": "settings", "section": "Voice & appearance", "setting": "voice",
                       "action": "Fix in Settings"},
                      facts=[("Status", voice.describe()), ("Hearing model", hear), ("Speech model", speak),
                             ("Voice", str(cfg.get("voice.voice", ""))),
                             ("Recognition language", {"": "Detect", "en": "English", "pt": "Portuguese"}.get(
                                 cfg.get("voice.stt_language", ""), cfg.get("voice.stt_language", "")))],
                      toggles=[("Speak replies aloud", "voice.output", True, False),
                               ("Listen with the microphone", "voice.input", True, False),
                               ("Mute", "voice.muted", True, False)],
                      actions=[("Find voice models", {"page": "models", "find": "voice"}),
                               ("Restart voice", getattr(voice, "restart", None))]))
    bstate = services.browser.session_state
    nodes.append(Node("motor", "Motor Cortex", "Browser · Playwright", bstate.replace("_", " ").capitalize(),
                      {"ready": "ok", "running": "ok", "off": "off", "failed": "bad"}.get(bstate, "warn"),
                      "browser", "", ["Reads and acts on web pages in a separate automation profile, only for "
                                      "tasks you authorize. Watch it live on the Browser page."],
                      {"page": "browser", "action": "Open Browser"},
                      facts=[("Session", bstate.replace("_", " ").capitalize()),
                             ("Permission", {"read_only": "Read only", "interactive": "Interactive"}.get(
                                 cfg.get("browser.mode", ""), str(cfg.get("browser.mode", "")))),
                             ("Router", {"hybrid": "System 1 + reasoning", "reasoning": "Reasoning model only",
                                         "decision": "System 1 only"}.get(cfg.get("browser.router", ""),
                                                                          str(cfg.get("browser.router", "")))),
                             ("Allowed sites", str(len(cfg.get("browser.allowed_domains", []) or [])))],
                      toggles=[("Show the browser window", "browser.headless", False, True)]))
    try:
        st = services.memory.stats()
        m, e = st['accepted_memories'], st['events']
        mem = f"{m} memor{'y' if m == 1 else 'ies'} · {e} event{'' if e == 1 else 's'}"
        mstate = "ok"
    except Exception:  # noqa: BLE001 - a closed or unreadable store is shown, not raised
        mem, mstate = "Memory store unavailable", "bad"
    nodes.append(Node("hippocampus", "Hippocampus", "Memory · SQLite", mem, mstate, "memory", "",
                      ["Append-only event log, the memories it keeps about you and the standing rules you gave "
                       "it (\u201cnever \u2026\u201d, \u201calways \u2026\u201d), in .Brain/arnold.db.",
                       "It learns them as you talk; they reach local models (API models only if you share "
                       "your profile)."],
                      {"page": "memory", "action": "Open Memory"},
                      facts=_memory_facts(services) + [("Last turn", _given_words(services))],
                      toggles=[("Give memories to the model", "memory.recall", True, False),
                               ("Learn as we talk", "memory.auto", True, False)],
                      lists=_memory_lists(services)))
    dstate = services.decision.state or "stopped"
    nodes.append(Node("brainstem", "Brainstem Reflex", "Decision model · Laya", dstate.replace("_", " ").capitalize(),
                      {"ready": "ok", "failed": "bad", "not_installed": "off", "stopped": "off"}.get(dstate, "warn"),
                      "chip", "", ["A small fast model that routes browser steps before the reasoning model is "
                                   "asked (System 1)."],
                      {"page": "settings", "section": "Decision model", "setting": "decision", "action": "Configure"},
                      facts=[("Model", str(cfg.get("decision.checkpoint_repo", ""))),
                             ("Device", {"auto": "Automatic (GPU only with 3 GB free)", "cuda": "GPU",
                                         "cpu": "CPU"}.get(cfg.get("decision.device", "auto"), "")),
                             ("Running on", _system1_placement(services.decision)),
                             ("Confidence needed", f"{float(cfg.get('decision.min_probability', 0.6)):.0%}")],
                      toggles=[("Start with Arnold", "decision.autostart", True, False)],
                      actions=[("Start System 1", services.decision.start) if dstate == "stopped" else
                               ("Stop System 1", services.decision.stop) if dstate in ("ready", "starting") else
                               ("Download System 1", services.decision.download) if dstate == "not_downloaded" else
                               ("Find System 1 models", {"page": "models", "find": "decision"})]))
    nodes.append(_meaning_node(services))
    nodes.append(_cortex_node(services))
    nodes.append(_record_node(services))
    nodes.append(_knowledge_node(services))
    on = bool(getattr(services, "web_search", False))
    smode = cfg.get("search.mode", "auto") if on else "off"
    nodes.append(Node("prefrontal", "Prefrontal Execution", "Web search · typed tools",
                      {"off": "Web search off", "ask": "Search on request"}.get(smode, "Search automatic"),
                      "ok" if on else "off", "code", "",
                      ["Searches the web and reads pages when web search is on; page text is untrusted data, "
                       "cleaned of hidden instructions before the model sees it.",
                       "Typed, validated actions only: model-generated code is never executed."],
                      {"page": "settings", "section": "Web search", "setting": "search", "action": "Configure"},
                      facts=[("Web search", "On" if on else "Off (header switch)"),
                             ("Provider", {"web": "Whole web (DuckDuckGo) + Wikipedia", "wikipedia": "Wikipedia",
                                           "searx": "SearXNG"}.get(cfg.get("search.provider", "web"), "")),
                             ("Pages read per search", str(cfg.get("search.fetch_pages", 2)))],
                      actions=[("Turn web search off" if on else "Turn web search on",
                                (lambda: services.set_web_search(not on)) if hasattr(services, "set_web_search")
                                else None)]))
    for n in nodes:
        n.color = STATE_COLORS[n.state]
        n.pos = DEFAULT_POS[n.id]
        n.choices = model_choices.node_choices(services, n.id)
        n.link = link_on(services, n.id)
    laya = _decision_verdict(services)
    if laya is not None:                    # a model in memory: its border speaks of the hardware fit
        brain = next(n for n in nodes if n.id == "brainstem")
        brain.color = laya["color"]
        brain.details.append(f"Hardware: {laya['label']} (≈{laya['need_gb']:.1f} GB with its runtime).")
    return nodes


def _record_node(services) -> Node:
    """Arnold Updates: its own development, a database either mind can be given."""
    from ..core import about
    from ..record import entries

    cfg, n = services.config, entries.counts()
    big, small = bool(cfg.get("record.core", True)), bool(cfg.get("record.cortex", True))
    watcher = getattr(services, "route", None)
    read = list(getattr(watcher, "read", None) or [])
    readers = {(True, True): "Both minds", (True, False): "The big model", (False, True): "The small model"}.get((big, small), "Nobody")
    return Node("record", "Arnold Updates", "Its own development \u00b7 SQLite", f"{sum(n.values())} entries \u00b7 up to {about.VERSION}", "ok" if big or small else "off", "journal", "",
                ["Everything Arnold knows about how it was made: the story since before 0.0.1, every version, the decisions and what they cost, its parts, what was left behind, what comes next and "
                 "what it would propose, with pictures of all of it.",
                 "Ask \u201chow do you work?\u201d, \u201cwhy?\u201d, \u201cin more detail\u201d, or \u201cwhat would you change about yourself?\u201d. It holds nothing about you."],
                {"page": "updates", "action": "Open Updates"},
                facts=[("Read by", readers), ("Versions", str(n["version"])), ("Decisions", str(n["decision"])), ("Parts", str(n["part"])), ("Last turn", f"{len(read)} given" if read else "nothing given")],
                toggles=[("The big model reads it", "record.core", True, False), ("The small model reads it, for its first take", "record.cortex", True, False)],
                lists=[("Given to the last turn", read)] if read else [], beside=("cortex", small and bool(cfg.get("cortex.enabled", True))))


def _knowledge_node(services) -> Node:
    """The owner's own notes: the other database both minds can be given."""
    cfg, vault, watcher = services.config, getattr(services, "knowledge", None), getattr(services, "route", None)
    big, small = bool(cfg.get("knowledge.core", True)), bool(cfg.get("knowledge.cortex", True))
    index = vault.index if vault is not None else None
    given = list(dict.fromkeys(f"{r.get('name', '')}" + (f": {r['heading']}" if r.get("heading") else "") for r in getattr(watcher, "knew", None) or []))
    readers = {(True, True): "Both minds", (True, False): "The big model", (False, True): "The small model"}.get((big, small), "Nobody")
    words = ["Your own notes about yourself, your interests, skills and projects. The files are plain Markdown and stay yours; Obsidian can have them open at the same time.",
             "Each question gets only the passages it is about, with how sure and how old they are. Ask \u201chow do you know that?\u201d, or say \u201cnote this\u201d and I write a note from the conversation."]
    if index is None:
        return Node("knowledge", "Knowledge", "Your notes \u00b7 Markdown", (vault.error if vault is not None else "") or "No folder yet", "warn" if vault is not None and vault.error else "off", "book", "", words,
                    {"page": "knowledge", "action": "Choose a folder"}, beside=("cortex", False))
    waiting = len(vault.proposals())
    return Node("knowledge", "Knowledge", "Your notes \u00b7 Markdown", f"{len(index.notes)} notes" + (f" \u00b7 {waiting} to review" if waiting else ""), "ok" if big or small else "off", "book", "", words,
                {"page": "knowledge", "action": "Open Knowledge"},
                facts=[("Read by", readers), ("Folder", index.files.root.name), ("Suggestions", str(waiting) if waiting else "none"), ("Last turn", f"{len(given)} given" if given else "nothing given")],
                toggles=[("The big model reads it", "knowledge.core", True, False), ("The small model reads it, for its first take", "knowledge.cortex", True, False),
                         ("Arnold keeps notes of its own", "knowledge.own", True, False), ("Suggest what I say as new notes", "knowledge.suggest", True, False), ("API models too, when I share my profile", "knowledge.share_with_api", True, False)],
                actions=[("Review", {"page": "knowledge", "section": "review"})], lists=[("Given to the last turn", given)] if given else [],
                beside=("cortex", small and bool(cfg.get("cortex.enabled", True))))


MEANING_STATUS = {"ready": ("Ready", "ok"), "starting": ("Loading", "warn"), "loading": ("Loading", "warn"), "checking": ("Being measured", "warn"), "no_model": ("No model", "warn"),
                  "failed": ("Failed", "bad")}
TOLD = {"said": "things you said", "asked": "things you asked", "replied": "replies", "fact": "facts about you", "note": "passages of your notes"}


def _meaning_node(services) -> Node:
    """The search model: which one, where it runs, what it has read, and the offer to fetch the tested one."""
    from ..past import meaning

    cfg, finder = services.config, getattr(services, "meaning", None)
    if finder is None:
        return Node("meaning", "Entorhinal Cortex", "Search model", "Off", "off", "search", "", core=False, beside=("hippocampus", False))
    entry, state = finder.model(), finder.state
    entry = finder.entry if state in ("starting", "loading", "checking", "ready", "failed") and finder.entry else entry
    status, color = MEANING_STATUS.get(state, ("Off", "off"))
    if state == "off" and cfg.get("memory.meaning", True):
        status = "Off: memory is off"
    elif state == "ready" and finder.waiting:
        status = f"Reading, {finder.waiting} left"
    name, sure = display_name(entry) if entry else "none", meaning.tested(entry)
    size = int((entry or {}).get("size") or meaning.SIZE) // 10 ** 6
    facts = [("Model", name), ("Size", f"{size} MB"), ("Runs on", finder.device_note or ("Graphics card" if cfg.get("memory.meaning_device") == "gpu" else "Processor"))]
    if entry:
        facts.append(("Tested", "Yes" if sure else "No: may find less or wrong things"))
    if finder.own_check and not sure:
        facts.append(("Own check", "{} of {} found".format(*finder.own_check)))
    try:
        read = services.memory.meaning_counts()
    except Exception:  # noqa: BLE001 - a closed store
        read = {}
    facts.append(("Read", f"{sum(read.values())} texts" if read else "nothing yet"))
    if state == "failed" and finder.error:
        facts.append(("Error", finder.error))
    job = services.downloads.active_job_for(meaning.REPO, meaning.REVISION, meaning.FILE)
    share = job.fraction if job is not None else None
    if job is not None:
        facts.append(("Download", f"{share:.0%}" if share is not None else "waiting"))
    offer = [(f"Get the search model ({meaning.SIZE // 10 ** 6} MB)", finder.fetch)] if meaning.choose_model(services.registry.entries()) is None and job is None else []
    picked = next((c for c in model_choices.meaning_choices(cfg, services.registry) if c.current), None)
    return Node("meaning", "Entorhinal Cortex", f"Search model \u00b7 {name if entry else 'finds by meaning'}", status, color, "search", "",
                ["Finds what means the same in other words, or in the other language: \u201cwhich wood for the hull?\u201d and \u201clarch for the planks\u201d. It searches what you said, the facts about you and your notes. Without it I find the same words only.",
                 "It answers nothing and writes nothing: it turns a text into numbers, and near numbers mean near meanings. It works on this computer only.",
                 "My limits for \u201cnear enough\u201d were measured with EmbeddingGemma 2. Any other search model is measured with a few known sentences when it loads, and may still find less or wrong things. Another model reads everything again.",
                 f"The processor is enough for it. On the graphics card it takes about {(size + meaning.CARD_MB) / 1000:.1f} GB, which the big model then has less; that is for a computer with room to spare."],
                {"page": "memory", "action": "Open Memory"}, facts=facts,
                toggles=[("Find by meaning", "memory.meaning", True, False), ("Use the graphics card", "memory.meaning_device", "gpu", "cpu")],
                actions=offer + [("Restart", finder.restart), ("Find search models", {"page": "models", "find": "search"})],
                lists=[("What it has read", [f"{n} {TOLD[k]}" for k, n in read.items() if k in TOLD])] if read else [],
                model=picked.label if picked and picked.kind == "local" else "Automatic", core=False, beside=("hippocampus", bool(cfg.get("memory.meaning", True))))


CORTEX_STATUS = {"ready": ("Ready", "ok"), "starting": ("Loading", "warn"), "loading": ("Loading", "warn"),
                 "no_model": ("No model", "warn"), "failed": ("Failed", "bad")}


def _cortex_node(services) -> Node:
    """The Conversational Cortex: its state, model and device, the last turn's route and its switches."""
    cfg = services.config
    cx = services.cortex
    status, state = CORTEX_STATUS.get(cx.state, ("Off", "off"))
    name = display_name(cx.model) if cx.model else "Small chat model"
    where = {"auto": "CPU unless the GPU keeps 3 GB free", "cpu": "CPU", "gpu": "GPU"}.get(
        cfg.get("cortex.device", "auto"), "")
    last = cx.last_route or {}
    turn = ("none yet" if not last else "Conversational Cortex" if last.get("by") == "cortex" else "Reasoning model")
    picked = next((c for c in model_choices.cortex_choices(cfg, services.registry) if c.current), None)
    shown = name if cx.model else picked.label if picked and picked.kind == "local" else "Automatic"
    facts = [("Model", name if cx.model else f"not loaded ({shown})"), ("Device", cx.device_note or where),
             ("Last turn", turn)]
    if last.get("why"):
        facts.append(("Why", str(last["why"])))
    if last.get("opener_s") is not None:
        facts.append(("Opener", f"{last['opener_s']:.1f} s"))
    if last.get("first_word_s") is not None:
        facts.append(("First word", f"{last['first_word_s']:.2f} s"))
    if cx.state == "failed" and cx.error:
        facts.append(("Error", cx.error))

    def load():
        cfg.set("cortex.enabled", True)
        return cx.start()

    def unload():
        cfg.set("cortex.enabled", False)            # stays unloaded, also after the reasoning model reloads
        cx.stop()

    running = cx.state in ("starting", "loading", "ready")
    return Node("cortex", "Conversational Cortex",
                f"{name} · {cx.device_note.split(' (')[0] if cx.device_note else where}", status, state, "chat", "",
                ["A small, quick model beside the CORE: it answers greetings and simple questions alone, and gives its "
                 "own first take while a slower answer (a web search, a drawing, a thinking model) is prepared.",
                 "The CORE reads that first take beside your message and builds on it, or corrects it. It is a guess, "
                 "never kept as a memory. It runs on this computer only."],
                {"page": "settings", "section": "Reasoning", "setting": "cortex", "action": "Change model"},
                facts=facts,
                toggles=[("Answer small talk alone", "cortex.small_talk", True, False),
                         ("Answer simple questions alone", "cortex.answers", True, False),
                         ("Give a first take on slow turns", "cortex.openers", True, False),
                         ("Say what the CORE is on", "cortex.narrate", True, False)],
                actions=[("Unload", unload) if running else ("Load", load),
                         ("Find small models", {"page": "models", "find": "cortex"})],
                model=shown)


def _system1_placement(decision) -> str:
    """Where System 1 runs and what that means for speed (measured: ~0.1 s a decision on the GPU, ~5 s on
    the CPU, about one step of a large reasoning model)."""
    device = str((getattr(decision, "info", None) or {}).get("device") or "")
    if getattr(decision, "state", "") != "ready" or not device:
        return "not running"
    if device.startswith("cuda"):
        return "GPU (about 0.1 s a decision)"
    return "CPU (seconds a decision: little faster than System 2; a smaller reasoning model frees the GPU)"


def _memory_facts(services) -> list:
    try:
        mems = services.memory.memories(("accepted",), 1000)
    except Exception:  # noqa: BLE001
        return []
    rules = sum(1 for m in mems if m["kind"] == "procedural")
    latest = next((m["text"] for m in mems), "")
    return [("Standing rules", str(rules)), ("Memories", str(len(mems) - rules))] + \
        ([("Latest", _short(latest, 60))] if latest else [])


def _given_words(services) -> str:
    """What the last turn's reply was given from memory: "2 facts, 1 rule given"."""
    watcher = getattr(services, "route", None)
    if watcher is None or not watcher.route.started:
        return "nothing given yet"
    rules, facts = watcher.given
    words = [w for w in (f"{len(facts)} fact" + ("s" if len(facts) != 1 else "") if facts else "",
                         f"{len(rules)} rule" + ("s" if len(rules) != 1 else "") if rules else "") if w]
    return f"{', '.join(words)} given" if words else "nothing given"


def _memory_lists(services) -> list:
    """The memory node's cards: what reached the last turn, and what it taught."""
    watcher = getattr(services, "route", None)
    if watcher is None:
        return []
    rules, facts = watcher.given
    given = [f"Rule: {r}" for r in rules] + [f"Fact: {f}" for f in facts]
    return ([("Given to the last turn", given)] if given else []) + \
        ([("Learned from the last turn", list(watcher.learned))] if watcher.learned else [])


_LAYA_SIZE: dict = {}


def _decision_verdict(services) -> Optional[dict]:
    """The decision model's fit, from the size of its installed checkpoint files (cached per folder)."""
    try:
        folder = services.decision.snapshot_dir() if services.decision.installed() else None
    except Exception:  # noqa: BLE001 - no checkpoint, no verdict
        return None
    if folder is None:
        return None
    key = str(folder)
    if key not in _LAYA_SIZE:
        _LAYA_SIZE[key] = sum(f.stat().st_size for f in folder.rglob("*")
                              if f.is_file() and f.suffix in (".safetensors", ".bin", ".pt", ".pth"))
    size = _LAYA_SIZE[key]
    if not size:
        return None
    v = fit.model_compatibility({"size": size}, services.hardware)
    return v if v.get("need_gb") is not None else None


def _short(text: str, n: int = 38) -> str:
    text = text.split(" (")[0]
    return text if len(text) <= n else text[: n - 1] + "…"


def _free_place(at: tuple, taken: list) -> tuple:
    """The place itself, or the nearest one where no other part lies."""
    steps = [(dx * 0.05, dy * 0.06) for dx in range(-16, 17) for dy in range(-13, 14)]
    for dx, dy in sorted(steps, key=lambda s: s[0] ** 2 + s[1] ** 2):
        x, y = at[0] + dx, at[1] + dy
        if 0.08 <= x <= 0.92 and 0.06 <= y <= 0.94 and math.hypot(x - 0.5, y - 0.5) > (0.0 if (dx, dy) == (0, 0) else 0.22) \
                and all(abs(x - a) >= 0.215 or abs(y - b) >= 0.11 for a, b in taken):
            return x, y
    return at


# -- the canvas -------------------------------------------------------------------------------------------
class TopologyCanvas(QWidget):
    node_clicked = Signal(str)          # node id ("core" for the hub)
    picker_clicked = Signal(str, QPoint)   # a node's model drop-down (node id, global point for the menu)
    link_menu_requested = Signal(str, QPoint)   # a right-click on a link or a node (node id, global point)
    layout_changed = Signal()
    view_changed = Signal(float)        # zoom

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumSize(520, 420)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)     # its ground covers everything: nothing is painted below it
        self.nodes: list[Node] = []
        self.core: dict = {"title": "", "lines": [], "verdict": None, "state": "off"}
        self.hover: Optional[str] = None
        self.hover_pick: Optional[str] = None       # the model drop-down under the pointer
        self.route = None                           # core.turn_route.TurnRoute: the turn drawn live
        self.selected: Optional[str] = None
        self._drag: Optional[tuple] = None        # (node id, offset, press point, moved)
        self._pan_drag: Optional[tuple] = None    # (press point, pan at the press)
        self._held_at: Optional[float] = None     # while the view is dragged the map stands still, and is one picture that moves
        self._sheet: Optional[tuple] = None       # (what it shows, the picture, its corner at pan 0)
        self.zoom, self.pan = 1.0, QPointF()
        self._zoom_to, self._pan_to = 1.0, QPointF()
        self._grid: Optional[QImage] = None
        self._cards: dict[str, tuple] = {}         # node id -> (what it shows, its drawn card): most frames only move it
        self._glide_token: Optional[int] = None    # the frame clock while the view travels to a new place
        self._glide_at = 0.0
        self._t0 = motion.clock()
        self._now = 0.0                            # the moment the picture on screen shows
        self._alive = QRegion()                    # where it moves by itself: the core's rings and the pulses
        self._shown: tuple = ()                    # the turn's route as it is drawn
        self._beat = 0
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

    # geometry
    def center(self) -> QPointF:
        return QPointF(self.width() / 2, self.height() / 2)

    def compact(self) -> bool:
        """Icon badges instead of cards: zoomed out, or too narrow for the cards to sit apart."""
        return self.zoom < LOD_ZOOM or self.width() < NARROW_W

    def to_world(self, pos: QPointF) -> QPointF:
        c = self.center()
        return QPointF((pos.x() - c.x() - self.pan.x()) / self.zoom + c.x(),
                       (pos.y() - c.y() - self.pan.y()) / self.zoom + c.y())

    def to_screen(self, pt: QPointF) -> QPointF:
        c = self.center()
        return QPointF((pt.x() - c.x()) * self.zoom + c.x() + self.pan.x(),
                       (pt.y() - c.y()) * self.zoom + c.y() + self.pan.y())

    def badge_r(self) -> float:
        """A badge's radius in world units: BADGE_R on screen whatever the zoom, so zooming out never
        shrinks the icons below a readable size."""
        return BADGE_R / max(0.05, self.zoom)

    def node_rect(self, n: Node) -> QRectF:
        """The node in world coordinates (the layout at zoom 1, no pan)."""
        x = n.pos[0] * self.width()
        y = n.pos[1] * self.height()
        if self.compact():
            r = self.badge_r()
            return QRectF(x - r, y - r, 2 * r, 2 * r)
        return QRectF(x - NODE_W / 2, y - NODE_H / 2, NODE_W, NODE_H)

    # view
    def zoom_by(self, factor: float, anchor: Optional[QPointF] = None) -> None:
        """Zoom toward ``anchor`` (screen point; default the centre): the point under it stays put."""
        z = min(ZOOM_MAX, max(ZOOM_MIN, self._zoom_to * factor))
        a = anchor if anchor is not None else self.center()
        c = self.center()
        wx = (a.x() - c.x() - self._pan_to.x()) / self._zoom_to
        wy = (a.y() - c.y() - self._pan_to.y()) / self._zoom_to
        self._set_view(z, QPointF(a.x() - c.x() - wx * z, a.y() - c.y() - wy * z))

    def reset_view(self) -> None:
        self._set_view(1.0, QPointF())

    def _set_view(self, zoom: float, pan: QPointF) -> None:
        self._zoom_to, self._pan_to = zoom, pan
        if reduced_motion() or not self._timer.isActive():
            self.zoom, self.pan = zoom, QPointF(pan)
        elif self._glide_token is None:             # every frame of the screen until the view is there
            self._glide_at = motion.clock()
            self._glide_token = driver().register(self._glide)
            driver().wake()
        self.view_changed.emit(self._zoom_to)
        self.update()

    def _glide(self, now: float) -> bool:
        moving = self.isVisible() and self._approach(min(0.1, max(0.0, now - self._glide_at)))
        self._glide_at = now
        self.update()
        if not moving:
            self._rest()
        return moving

    def _rest(self) -> None:
        if self._glide_token is not None:
            driver().unregister(self._glide_token)
            self._glide_token = None

    def _approach(self, dt: float) -> bool:
        """Closer to where the view is going (the same path at any frame rate); False once it is there."""
        dz = self._zoom_to - self.zoom
        dp = self._pan_to - self.pan
        if abs(dz) < 1e-3 and abs(dp.x()) + abs(dp.y()) < 0.3:
            self.zoom, self.pan = self._zoom_to, QPointF(self._pan_to)
            return False
        k = 1.0 - 0.72 ** (dt / 0.033)
        self.zoom += dz * k
        self.pan = self.pan + dp * k
        return True

    def hit(self, pos: QPointF) -> Optional[str]:
        """What is under a screen point."""
        w = self.to_world(pos)
        for n in reversed(self.nodes):
            if self.node_rect(n).contains(w):
                return n.id
        c = self.center()
        if math.hypot(w.x() - c.x(), w.y() - c.y()) <= CORE_R:
            return "core"
        return None

    def picker_geometry(self, n: Node) -> Optional[tuple]:
        """(pill rect in world coordinates, the model name as it fits) for a node with a model list on its card;
        None for a badge or a node with one fixed model. The pill takes the card's second line, left of the state
        word, aligned with the title."""
        if not n.choices or self.compact():
            return None
        r = self.node_rect(n)
        fm = QFontMetricsF(theme.ui_font(11))
        tx = r.left() + 70
        avail = r.right() - 12 - tx
        status = min(fm.horizontalAdvance(f"  {n.status}"), avail * 0.45)
        text = fm.elidedText(n.model or n.engine, Qt.TextElideMode.ElideRight, max(40.0, avail - status - 24))
        return QRectF(tx - 6, r.top() + 32, fm.horizontalAdvance(text) + 24, PILL_H), text

    def picker_rect(self, n: Node) -> Optional[QRectF]:
        g = self.picker_geometry(n)
        return g[0] if g else None

    def core_picker_geometry(self) -> Optional[tuple]:
        """The CORE's model name as a drop-down pill, centred on its title line."""
        if not self.core.get("choices"):
            return None
        c = self.center()
        fm = QFontMetricsF(theme.ui_font(11))
        text = fm.elidedText(self.core.get("title", "") or "Choose a model", Qt.TextElideMode.ElideMiddle,
                             2 * CORE_R - 42)
        w = fm.horizontalAdvance(text) + 24
        return QRectF(c.x() - w / 2, c.y() - 6, w, PILL_H), text

    def core_picker_rect(self) -> Optional[QRectF]:
        g = self.core_picker_geometry()
        return g[0] if g else None

    def hit_picker(self, pos: QPointF) -> Optional[str]:
        """The node ("core" for the hub) whose model drop-down is under a screen point."""
        hit = self.hit(pos)
        if hit is None:
            return None
        if hit == "core":
            rect = self.core_picker_rect()
        else:
            rect = self.picker_rect(next(x for x in self.nodes if x.id == hit))
        return hit if rect is not None and rect.contains(self.to_world(pos)) else None

    # the route
    def route_numbers(self) -> dict:
        """Each part the current (or last) turn used, numbered in the order it joined."""
        r = self.route
        return {node: i + 1 for i, node in enumerate(r.order())} if r is not None else {}

    def route_text(self) -> str:
        r = self.route
        if r is None or not r.steps:
            return ""
        return ("Last turn: " if r.done else "Now: ") + r.summary()

    def _route_state(self, node_id: str) -> str:
        """running | used | "" for a part this turn did not use."""
        r = self.route
        if r is None or node_id not in r.order():
            return ""
        return "running" if node_id in r.active() else "used"

    def link_at(self, pos: QPointF) -> Optional[str]:
        """The node whose link to the CORE passes under a screen point (12 px wide, whatever the zoom)."""
        w = self.to_world(pos)
        stroker = QPainterPathStroker()
        stroker.setWidth(12 / max(0.05, self.zoom))
        for n in reversed(self.nodes):
            if stroker.createStroke(self.link_path(n)).contains(w):
                return n.id
        return None

    def contextMenuEvent(self, e) -> None:  # noqa: N802
        pos = QPointF(e.pos())
        hit = self.hit(pos)
        target = hit if hit not in (None, "core") else self.link_at(pos) if hit is None else None
        if target is not None:
            self.link_menu_requested.emit(target, e.globalPos())
            e.accept()

    def link_path(self, n: Node) -> QPainterPath:
        """Cubic Bézier from the node's facing edge to the CORE's rim; control points follow the drag."""
        other = None if n.core else self.beside_path(n)
        if other is not None:
            return other
        r = self.node_rect(n)
        c = self.center()
        dx, dy = c.x() - r.center().x(), c.y() - r.center().y()
        if abs(dy) > abs(dx) * 1.35:                      # mostly above/below: leave from top/bottom
            a = QPointF(r.center().x(), r.bottom() if dy > 0 else r.top())
            out = QPointF(0, 1 if dy > 0 else -1)
        else:
            a = QPointF(r.right() if dx > 0 else r.left(), r.center().y())
            out = QPointF(1 if dx > 0 else -1, 0)
        vx, vy = a.x() - c.x(), a.y() - c.y()
        d = math.hypot(vx, vy) or 1.0
        rim = QPointF(c.x() + vx / d * (CORE_R + 6), c.y() + vy / d * (CORE_R + 6))
        k = max(30.0, d * 0.38)
        c1 = QPointF(a.x() + out.x() * k, a.y() + out.y() * k)
        c2 = QPointF(rim.x() + vx / d * k * 0.7, rim.y() + vy / d * k * 0.7)
        path = QPainterPath(a)
        path.cubicTo(c1, c2, rim)
        return path

    def beside_path(self, n: Node) -> Optional[QPainterPath]:
        """The second line of a node, to another node instead of the CORE: from its top edge to that node's near side."""
        other = next((x for x in self.nodes if n.beside and x.id == n.beside[0]), None)
        if other is None:
            return None
        a, b = self.node_rect(n), self.node_rect(other)
        right = b.center().x() >= a.center().x()
        up = b.center().y() < a.center().y()
        left, end = max(a.left(), b.left()), min(a.right(), b.right())
        if end - left > 0.3 * a.width():                   # one above the other: straight from edge to edge
            x = left + 0.72 * (end - left)
            path = QPainterPath(QPointF(x, a.top() if up else a.bottom()))
            path.lineTo(QPointF(x, b.bottom() if up else b.top()))
            return path
        if self.compact():                                 # a round badge: from its shoulder
            start = QPointF(a.center().x() + (0.36 if right else -0.36) * a.width(), a.center().y() + (-0.36 if up else 0.36) * a.height())
        else:
            start = QPointF(a.center().x() + (0.36 if right else -0.36) * a.width(), a.top() if up else a.bottom())
        end = QPointF(b.left() if right else b.right(), b.center().y())
        path = QPainterPath(start)
        reach = max(40.0, abs(end.x() - start.x()) * 0.55)
        path.cubicTo(QPointF(start.x(), start.y() + (end.y() - start.y()) * 0.75), QPointF(end.x() - (reach if right else -reach), end.y()), end)
        return path

    # life
    def set_data(self, nodes: list[Node], core: dict, layout: list) -> None:
        saved = {d.get("id"): (d.get("x"), d.get("y")) for d in layout or [] if isinstance(d, dict)}
        for n in nodes:
            x, y = saved.get(n.id, (None, None))
            if isinstance(x, (int, float)) and isinstance(y, (int, float)):
                n.pos = (min(0.95, max(0.05, float(x))), min(0.95, max(0.05, float(y))))
        if saved:                                            # a part that came after the arrangement was made finds a free place near its own
            for n in nodes:
                if n.id not in saved:
                    n.pos = _free_place(n.pos, [o.pos for o in nodes if o is not n])
        self.nodes, self.core = nodes, core
        self.update()

    def positions(self) -> list[dict]:
        return [{"id": n.id, "x": round(n.pos[0], 4), "y": round(n.pos[1], 4)} for n in self.nodes
                if n.pos != DEFAULT_POS.get(n.id)]

    def _tick(self) -> None:
        """Breathing, only while someone can see it, and only where something breathes: painting the whole map 30 times
        a second took a third of a processor core while nobody did anything."""
        if self.window().isMinimized() or self._glide_token is not None:
            return
        shown = (self.route_text(), tuple(self._route_state(n.id) for n in self.nodes), self._route_state("core"))
        if shown != self._shown:
            self._shown = shown
            self.update()
            return
        self._beat = (self._beat + 1) % 3
        if self._beat and not self.isActiveWindow():        # another program is in front: a third of the pictures will do
            return
        before = self._alive
        self._step()
        self.update(before | self._alive)

    def _step(self) -> None:
        self._now = (motion.clock() if self._held_at is None else self._held_at) - self._t0
        c = self.to_screen(self.center())
        r = (CORE_R + 32) * self.zoom + 3
        alive = QRegion(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r).toAlignedRect())
        size = 3.2 * self.zoom + 2
        for n in self.nodes:
            for path, at, _alpha, _fast in self._pulses(n, self._now):
                pt = self.to_screen(path.pointAtPercent(at))
                alive += QRectF(pt.x() - size, pt.y() - size, 2 * size, 2 * size).toAlignedRect()
        self._alive = alive

    def _pulses(self, n: Node, now: float) -> list[tuple]:
        """(link, place on it, opacity, whether the part works now) of the dots that run along a link."""
        used = self._route_state(n.id)
        if n.link is False or reduced_motion() or not (used == "running" or n.state == "ok"):
            return []
        path, seed = self.link_path(n), (sum(map(ord, n.id)) % 97) / 97.0
        if used == "running":                                                 # working now: a fast stream
            outward = n.id in OUTWARD or (n.id == "auditory" and self.route.doing("auditory") == "speaking")
            spots = [(now * 0.9 + seed + k) % 1.0 for k in (0.0, 1 / 3, 2 / 3)]
            return [(path, 1.0 - t if outward else t, 0.95 * math.sin(math.pi * t), True) for t in spots]
        spots = [(now * 0.28 + seed + k) % 1.0 for k in (0.0, 0.5)]           # data pulses toward the core
        return [(path, t, 0.55 * math.sin(math.pi * t), False) for t in spots]

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        if not reduced_motion():
            self._timer.start()

    def hideEvent(self, e) -> None:  # noqa: N802
        super().hideEvent(e)
        self._timer.stop()
        self._rest()
        self._let_go()
        self.zoom, self.pan = self._zoom_to, QPointF(self._pan_to)

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._grid = None

    # input
    def mousePressEvent(self, e) -> None:  # noqa: N802
        hit = self.hit(e.position())
        if hit and hit != "core":
            n = next(x for x in self.nodes if x.id == hit)
            r = self.node_rect(n)
            self._drag = (hit, self.to_world(e.position()) - r.center(), e.position(), False)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        elif hit == "core":
            self._drag = ("core", QPointF(), e.position(), False)
        else:                                          # the background pans the view
            self._pan_drag = (e.position(), QPointF(self._pan_to))
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        pos = e.position()
        if self._pan_drag is not None:
            start, pan = self._pan_drag
            self.pan = self._pan_to = pan + (pos - start)
            if self._held_at is None:
                self._held_at = motion.clock()
            self.update()
            return
        if self._drag and self._drag[0] != "core":
            nid, off, start, moved = self._drag
            if moved or (pos - start).manhattanLength() > 4:
                n = next(x for x in self.nodes if x.id == nid)
                w = self.to_world(pos)
                cx = (w.x() - off.x()) / max(1, self.width())
                cy = (w.y() - off.y()) / max(1, self.height())
                half_w, half_h = (self.badge_r(),) * 2 if self.compact() else (NODE_W / 2, NODE_H / 2)
                mx, my = half_w / max(1, self.width()), half_h / max(1, self.height())
                n.pos = (min(1 - mx, max(mx, cx)), min(1 - my, max(my, cy)))
                self._drag = (nid, off, start, True)
                self.update()
            return
        hit = self.hit(pos)
        pick = self.hit_picker(pos)
        if pick != self.hover_pick:
            self.hover_pick = pick
            self.update()
        if pick is not None:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        if hit != self.hover:
            self.hover = hit
            if pick is None:
                self.setCursor(Qt.CursorShape.OpenHandCursor if hit and hit != "core" else
                               Qt.CursorShape.PointingHandCursor if hit else Qt.CursorShape.ArrowCursor)
            self.update()
            node = next((x for x in self.nodes if x.id == hit), None)
            if node is not None and self.compact():    # badges carry their name in a tooltip
                QToolTip.showText(e.globalPosition().toPoint(), as_text(f"{node.title}\n{node.engine} • {node.status}"), self)
            elif hit is None:
                QToolTip.hideText()

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if self._pan_drag is not None:
            self._pan_drag = None
            self._let_go()
            self.setCursor(Qt.CursorShape.ArrowCursor)
            return
        drag, self._drag = self._drag, None
        if drag is None:
            return
        nid, _off, _start, moved = drag
        self.setCursor(Qt.CursorShape.OpenHandCursor if self.hit(e.position()) not in (None, "core")
                       else Qt.CursorShape.ArrowCursor)
        if moved:
            self.layout_changed.emit()
        elif self.hit_picker(e.position()) == nid:          # the model name: its drop-down, not the inspector
            self.picker_clicked.emit(nid, e.globalPosition().toPoint())
        else:
            self.selected = nid
            self.node_clicked.emit(nid)
            self.update()

    def _let_go(self) -> None:
        """The view is no longer dragged: the map lives on from where it stood."""
        if self._held_at is not None:
            self._t0 += motion.clock() - self._held_at
            self._held_at = self._sheet = None
            self.update()

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802
        if self.hit(e.position()) is None:
            self.reset_view()

    def wheelEvent(self, e) -> None:  # noqa: N802
        steps = e.angleDelta().y() / 120.0 or e.pixelDelta().y() / 60.0
        if steps:
            self.zoom_by(1.15 ** steps, e.position())
        e.accept()

    def leaveEvent(self, e) -> None:  # noqa: N802
        self.hover = self.hover_pick = None
        self.update()

    def _paint_pill(self, p: QPainter, rect: QRectF, text: str, hot: bool) -> None:
        """A model drop-down: the name in a quiet rounded pill with a chevron; brighter under the pointer."""
        p.setPen(QPen(QColor(255, 255, 255, 64 if hot else 30), 1))
        p.setBrush(QColor(255, 255, 255, 20 if hot else 9))
        p.drawRoundedRect(rect, 6, 6)
        p.setFont(theme.ui_font(11))
        p.setPen(QColor(theme.TEXT if hot else theme.TEXT_2))
        p.drawText(QRectF(rect.left() + 6, rect.top(), rect.width() - 20, rect.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        x, y = rect.right() - 10, rect.center().y()
        chevron = QPainterPath(QPointF(x - 3.5, y - 1.5))
        chevron.lineTo(QPointF(x, y + 2.0))
        chevron.lineTo(QPointF(x + 3.5, y - 1.5))
        p.setPen(QPen(QColor(theme.TEXT_2 if hot else theme.MUTED), 1.3, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(chevron)

    # painting
    def _paint_grid(self) -> QImage:
        dpr = self.devicePixelRatioF()
        pm = QImage(int(self.width() * dpr), int(self.height() * dpr), QImage.Format.Format_RGB32)   # opaque: copied, not blended
        pm.setDevicePixelRatio(dpr)
        pm.fill(QColor(theme.CANVAS))
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self.center()
        diag = math.hypot(self.width(), self.height()) / 2
        p.setPen(Qt.PenStyle.NoPen)
        step = 24
        for gx in range(step // 2, self.width(), step):
            for gy in range(step // 2, self.height(), step):
                d = math.hypot(gx - c.x(), gy - c.y()) / diag
                a = 0.16 * motion.smoothstep(0.18, 0.55, d) * (1 - motion.smoothstep(0.80, 1.0, d))
                if a > 0.01:
                    p.setBrush(QColor(255, 255, 255, int(255 * a)))
                    p.drawEllipse(QPointF(gx, gy), 0.75, 0.75)
        g = QRadialGradient(c, diag * 0.6)              # a soft light behind the core; the edges stay canvas
        g.setColorAt(0.0, QColor(12, 19, 27, 150))
        g.setColorAt(1.0, QColor(6, 8, 11, 0))
        p.fillRect(QRectF(0, 0, self.width(), self.height()), g)
        p.end()
        return plain(pm)

    def paintEvent(self, e) -> None:  # noqa: N802
        if e.region().rectCount() == 1 and e.rect() == self.rect():
            self._step()                                    # the whole map: it shows this very moment
        if self._grid is None or self._grid.size() != self.size() * self.devicePixelRatioF():
            self._grid = self._paint_grid()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        blit(p, QPointF(), self._grid, self.devicePixelRatioF())
        if not self._paint_sheet(p):
            self._paint_world(p, self.pan)
        self._paint_strip(p)

    def _paint_sheet(self, p: QPainter) -> bool:
        """The map while the view is dragged: drawn once, then only moved."""
        if self._held_at is None or self._glide_token is not None:
            return False
        dpr = self.devicePixelRatioF()
        shows = (self.nodes, self.core, self.zoom, self.size(), dpr, self.hover, self.hover_pick, self.selected, self.route_text(),
                 tuple(self._route_state(n.id) for n in self.nodes))
        if self._sheet is None or self._sheet[0] != shows:
            c = self.center()
            world = QRectF(c.x() - 2 * CORE_R, c.y() - 2 * CORE_R, 4 * CORE_R, 4 * CORE_R)
            for n in self.nodes:
                world = world.united(self.node_rect(n).adjusted(-24, -24, 24, 24))
            at = self.to_screen(world.topLeft()) - self.pan
            at = QPointF(math.floor(at.x() * dpr) / dpr, math.floor(at.y() * dpr) / dpr)
            w, h = math.ceil(world.width() * self.zoom * dpr) + 2, math.ceil(world.height() * self.zoom * dpr) + 2
            if w * h > 4 * self.width() * self.height() * dpr * dpr:       # zoomed far in: most of it would never be seen
                return False
            sheet = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
            sheet.setDevicePixelRatio(dpr)
            sheet.fill(0)
            q = QPainter(sheet)
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            self._paint_world(q, -at)
            q.end()
            self._sheet = (shows, plain(sheet), at)
        blit(p, self._sheet[2] + self.pan, self._sheet[1], dpr)
        return True

    def _paint_world(self, p: QPainter, pan: QPointF) -> None:
        """Links, core and nodes, the view moved by ``pan``."""
        now = self._now
        c = self.center()
        p.save()
        p.translate(c.x() + pan.x(), c.y() + pan.y())
        p.scale(self.zoom, self.zoom)
        p.translate(-c.x(), -c.y())
        compact = self.compact()
        for n in self.nodes:
            if n.beside and n.core:
                self._paint_beside(p, n)
        for n in self.nodes:
            self._paint_link(p, n, now)
        self._paint_core(p, now)
        numbers = self.route_numbers()
        for n in self.nodes:
            if compact:
                self._paint_badge(p, n)
            else:
                self._place_card(p, n, pan)
            if n.id in numbers:
                r = self.node_rect(n)
                at = QPointF(r.left() + r.width() * 0.15, r.top()) if compact else QPointF(r.left() + 2, r.top() + 2)
                self._paint_number(p, at, numbers[n.id], ROUTE_COLOR, self._route_state(n.id) == "running")
        if "core" in numbers:
            c = self.center()
            self._paint_number(p, QPointF(c.x() + CORE_R * 0.74, c.y() - CORE_R * 0.74), numbers["core"], ROUTE_COLOR,
                               self._route_state("core") == "running")
        p.restore()

    def _paint_number(self, p: QPainter, at: QPointF, number: int, color: str, running: bool) -> None:
        """A step number on a part the turn used: filled in its colour while it works, outlined after."""
        p.save()
        p.translate(at)
        p.scale(1 / max(0.05, self.zoom), 1 / max(0.05, self.zoom))     # the same size at every zoom
        col = QColor(color)
        p.setPen(QPen(col, 1.4))
        p.setBrush(col if running else QColor(10, 16, 24, 235))
        p.drawEllipse(QPointF(0, 0), 9.5, 9.5)
        p.setPen(QColor("#0A1018") if running else col)
        p.setFont(theme.ui_font(10, QFont.Weight.Bold))
        p.drawText(QRectF(-9.5, -9.5, 19, 19), Qt.AlignmentFlag.AlignCenter, str(number))
        p.restore()

    def _paint_strip(self, p: QPainter) -> None:
        """What each part of the turn did and for how long, at the bottom of the map."""
        text = self.route_text()
        if not text:
            return
        p.setFont(theme.ui_font(11))
        fm = p.fontMetrics()
        room = max(120, self.width() - 64)
        shown = fm.elidedText(text, Qt.TextElideMode.ElideRight, room - 28)
        w = fm.horizontalAdvance(shown) + 28
        box = QRectF((self.width() - w) / 2, self.height() - 44, w, 30)
        p.setPen(QPen(QColor(255, 255, 255, 26), 1))
        p.setBrush(QColor(10, 15, 23, 225))
        p.drawRoundedRect(box, theme.R_CARD, theme.R_CARD)
        live = self.route is not None and not self.route.done
        p.setPen(QColor(theme.TEXT_2 if live else theme.MUTED))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, shown)

    def _paint_cut(self, p: QPainter, path: QPainterPath) -> None:
        """A disconnected link: two dashed halves with a gap and a small cross where they part."""
        col = QColor(theme.MUTED)
        col.setAlphaF(0.45)
        pen = QPen(col, 1.2, Qt.PenStyle.DashLine)
        for a, b in ((0.0, 0.42), (0.58, 1.0)):
            half = QPainterPath(path.pointAtPercent(a))
            for i in range(1, 17):
                half.lineTo(path.pointAtPercent(a + (b - a) * i / 16))
            self._dash(p, half, pen)
        mid = path.pointAtPercent(0.5)
        cross = QColor(STATE_COLORS["bad"])
        cross.setAlphaF(0.75)
        p.setPen(QPen(cross, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for dx, dy in ((4, 4), (4, -4)):
            p.drawLine(QPointF(mid.x() - dx, mid.y() - dy), QPointF(mid.x() + dx, mid.y() + dy))

    @staticmethod
    def _dash(p: QPainter, path: QPainterPath, pen: QPen) -> None:
        """A dashed line as a shape: Qt starts its own dashes anew at the edge of what is repainted."""
        p.fillPath(QPainterPathStroker(pen).createStroke(path), pen.color())

    def _paint_link(self, p: QPainter, n: Node, now: float) -> None:
        path = self.link_path(n)
        if n.link is False:                              # disconnected from the CORE: no flow
            self._paint_cut(p, path)
            return
        live = n.state == "ok"
        hot = n.id in (self.hover, self.selected)
        used = self._route_state(n.id)                  # this turn's route: running | used | ""
        done = self.route is not None and self.route.done
        col = QColor(ROUTE_COLOR if used else n.color if hot else "#7FB8D8")
        col.setAlphaF(0.75 if hot else 0.95 if used == "running" else (0.5 if done else 0.7) if used else
                      0.42 if live else 0.18)
        pen = QPen(col, 2.4 if used == "running" else 1.9 if used else 1.6 if hot else 1.2)
        if n.state in ("off", "planned") and not used:
            pen.setStyle(Qt.PenStyle.DashLine)
        if pen.style() == Qt.PenStyle.DashLine:
            self._dash(p, path, pen)
        else:
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
        for end in (path.pointAtPercent(0.0), path.pointAtPercent(1.0)):        # terminal anchors
            glow = QColor(col)
            glow.setAlphaF(0.18)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawEllipse(end, 6, 6)
            dot = QColor(col)
            dot.setAlphaF(min(1.0, col.alphaF() + 0.35))
            p.setBrush(dot)
            p.drawEllipse(end, 2.6, 2.6)
        for _path, at, alpha, fast in self._pulses(n, now):
            pulse = QColor(ROUTE_COLOR)
            pulse.setAlphaF(alpha)
            p.setBrush(pulse)
            p.drawEllipse(path.pointAtPercent(at), 3.0 if fast else 2.2, 3.0 if fast else 2.2)

    def _paint_beside(self, p: QPainter, n: Node) -> None:
        """The line to another node: thinner than a link to the CORE, broken while that switch is off."""
        path = self.beside_path(n)
        if path is None:
            return
        on, hot = bool(n.beside[1]), bool({n.id, n.beside[0]} & {self.hover, self.selected})
        col = QColor(n.color if hot and on else "#7FB8D8" if on else theme.MUTED)
        col.setAlphaF((0.7 if hot else 0.34) if on else 0.3)
        pen = QPen(col, 1.4 if hot else 1.0)
        if on:
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
        else:
            pen.setStyle(Qt.PenStyle.DashLine)
            self._dash(p, path, pen)
        dot = QColor(col)
        dot.setAlphaF(min(1.0, col.alphaF() + 0.3))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(dot)
        for end in (path.pointAtPercent(0.0), path.pointAtPercent(1.0)):
            p.drawEllipse(end, 2.2, 2.2)

    def _paint_core(self, p: QPainter, now: float) -> None:
        c = self.center()
        breathe = 0.0 if reduced_motion() else math.sin(now * 1.3)
        state_col = QColor(STATE_COLORS.get(self.core.get("state", "off"), theme.MUTED))
        hot = self.hover == "core" or self.selected == "core"
        verdict = self.core.get("verdict")
        if hot and verdict:                                 # the core's hardware fit, as a 1.5 px ring
            p.setPen(QPen(QColor(verdict["color"]), 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, CORE_R + 30, CORE_R + 30)
        g = QRadialGradient(c, CORE_R * 1.9)
        g.setColorAt(0.0, QColor(56, 189, 248, 70 if hot else 46))
        g.setColorAt(1.0, QColor(56, 189, 248, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(c, CORE_R * 1.9, CORE_R * 1.9)
        for i, (extra, alpha) in enumerate(((22, 0.10), (12, 0.20), (0, 0.85))):
            r = CORE_R + extra + (breathe * (3 - i) * 1.2 if extra else 0)
            ring = QColor(theme.GLOW)
            ring.setAlphaF(alpha)
            pen = QPen(ring, 1.0 if extra else 2.2)
            if extra == 22:
                pen.setStyle(Qt.PenStyle.DotLine)
            p.setPen(pen)
            p.setBrush(QColor("#0A1018") if not extra else Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, r, r)
        p.setPen(QColor(theme.TEXT))
        font = theme.ui_font(19, QFont.Weight.Bold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 4.0)
        p.setFont(font)
        p.drawText(QRectF(c.x() - CORE_R, c.y() - 34, 2 * CORE_R, 26), Qt.AlignmentFlag.AlignCenter, "CORE")
        p.setFont(theme.ui_font(11))
        p.setPen(QColor(theme.TEXT_2))
        title = self.core.get("title", "")
        fm = p.fontMetrics()
        pill = self.core_picker_geometry()
        if pill is not None:                                # the model name opens the list of models
            self._paint_pill(p, pill[0], pill[1], self.hover_pick == "core")
        else:
            p.drawText(QRectF(c.x() - CORE_R + 8, c.y() - 4, 2 * CORE_R - 16, 16), Qt.AlignmentFlag.AlignCenter,
                       fm.elidedText(title, Qt.TextElideMode.ElideMiddle, int(2 * CORE_R - 20)))
        p.setFont(theme.ui_font(11))
        p.setPen(QColor(theme.MUTED))
        for i, line in enumerate(self.core.get("lines", [])[:2]):
            p.drawText(QRectF(c.x() - CORE_R + 8, c.y() + 13 + 15 * i, 2 * CORE_R - 16, 16),
                       Qt.AlignmentFlag.AlignCenter, fm.elidedText(line, Qt.TextElideMode.ElideRight,
                                                                   int(2 * CORE_R - 20)))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(state_col)
        p.drawEllipse(QPointF(c.x(), c.y() + CORE_R - 12), 3, 3)

    def _place_card(self, p: QPainter, n: Node, pan: QPointF) -> None:
        """A node's card, drawn once and then only moved: dragging the view redraws no text and no icon."""
        if self._glide_token is not None:                   # the size changes every frame
            self._paint_node(p, n)
            return
        dpr, r = self.devicePixelRatioF(), self.node_rect(n)
        pill = self.picker_geometry(n)
        held = self._drag is not None and self._drag[0] == n.id
        shows = (n.title, n.engine, n.status, n.state, n.icon, n.color, n.id == self.hover or held, n.id == self.selected,
                 self.hover_pick == n.id, pill[1] if pill else "", round(self.zoom, 4), dpr)
        margin, scale = 14.0, self.zoom * dpr
        if self._cards.get(n.id, (None,))[0] != shows:
            img = QImage(math.ceil((r.width() + 2 * margin) * scale), math.ceil((r.height() + 2 * margin) * scale),
                         QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(0)
            q = QPainter(img)
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            q.scale(scale, scale)
            q.translate(margin - r.left(), margin - r.top())
            self._paint_node(q, n)
            q.end()
            self._cards[n.id] = (shows, img)
        at = self.to_screen(QPointF(r.left() - margin, r.top() - margin)) - self.pan + pan
        p.save()
        p.resetTransform()
        blit(p, at, self._cards[n.id][1], dpr)              # on whole device pixels: the text stays sharp
        p.restore()

    def _paint_node(self, p: QPainter, n: Node) -> None:
        r = self.node_rect(n)
        hot = n.id == self.hover or (self._drag is not None and self._drag[0] == n.id)
        chosen = n.id == self.selected
        col = QColor(n.color)
        if hot or chosen:                                   # soft outer glow in the verdict colour
            for i, a in enumerate((0.10, 0.06, 0.03)):
                glow = QColor(col)
                glow.setAlphaF(a)
                p.setPen(QPen(glow, 2 + 3 * i))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r.adjusted(-2 - 2 * i, -2 - 2 * i, 2 + 2 * i, 2 + 2 * i), 14 + 2 * i, 14 + 2 * i)
        fill = QColor(17, 22, 32, 235)
        edge = QColor(col) if (hot or chosen) else QColor(255, 255, 255, 22)
        pen = QPen(edge, 1.5 if (hot or chosen) else 1.0)
        if n.state == "planned":
            pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(fill)
        p.drawRoundedRect(r, 12, 12)
        icons.paint(p, "grip", QRectF(r.left() + 4, r.center().y() - 9, 18, 18), QColor(theme.FAINT), 1.2, fill=True)
        box = QRectF(r.left() + 24, r.center().y() - 17, 34, 34)
        p.setPen(QPen(QColor(255, 255, 255, 26), 1))
        p.setBrush(QColor(theme.RAISED))
        p.drawRoundedRect(box, theme.R_CONTROL, theme.R_CONTROL)
        icons.paint(p, n.icon, box.adjusted(8, 8, -8, -8), QColor(theme.TEXT_2), 1.4)
        p.setPen(QColor(theme.TEXT))
        p.setFont(theme.ui_font(13, QFont.Weight.Medium))
        tx = box.right() + 12
        p.drawText(QRectF(tx, r.top() + 11, r.right() - tx - 22, 20), Qt.AlignmentFlag.AlignVCenter, n.title)
        pill = self.picker_geometry(n)
        if pill is not None:                                # the model as a drop-down, then the state word
            rect, text = pill
            self._paint_pill(p, rect, text, self.hover_pick == n.id)
            p.setFont(theme.ui_font(11))
            p.setPen(QColor(theme.MUTED))
            room = r.right() - rect.right() - 16
            p.drawText(QRectF(rect.right() + 6, r.top() + 33, max(0.0, room), 18), Qt.AlignmentFlag.AlignVCenter,
                       p.fontMetrics().elidedText(n.status, Qt.TextElideMode.ElideRight, int(max(0.0, room))))
        else:
            p.setFont(theme.ui_font(11))
            p.setPen(QColor(theme.MUTED))
            sub = p.fontMetrics().elidedText(f"{n.engine} • {n.status}", Qt.TextElideMode.ElideRight,
                                             int(r.right() - tx - 14))
            p.drawText(QRectF(tx, r.top() + 33, r.right() - tx - 10, 18), Qt.AlignmentFlag.AlignVCenter, sub)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(STATE_COLORS[n.state]))
        p.drawEllipse(QPointF(r.right() - 14, r.top() + 21), 3.2, 3.2)

    def _paint_badge(self, p: QPainter, n: Node) -> None:
        """A collapsed node: its icon in a round badge, the state dot, the border on hover."""
        c = self.node_rect(n).center()
        hot = n.id == self.hover or (self._drag is not None and self._drag[0] == n.id)
        chosen = n.id == self.selected
        col = QColor(n.color)
        p.save()                                     # drawn at screen scale: same size at every zoom
        p.translate(c)
        p.scale(1 / max(0.05, self.zoom), 1 / max(0.05, self.zoom))
        c = QPointF(0, 0)
        if hot or chosen:
            glow = QColor(col)
            glow.setAlphaF(0.12)
            p.setPen(QPen(glow, 6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, BADGE_R + 3, BADGE_R + 3)
        pen = QPen(col if (hot or chosen) else QColor(255, 255, 255, 30), 1.5 if (hot or chosen) else 1.0)
        if n.state == "planned":
            pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(QColor(17, 22, 32, 240))
        p.drawEllipse(c, BADGE_R, BADGE_R)
        icons.paint(p, n.icon, QRectF(c.x() - 16, c.y() - 16, 32, 32), QColor(theme.TEXT), 1.8)
        p.setPen(QPen(QColor(17, 22, 32), 2))
        p.setBrush(QColor(STATE_COLORS[n.state]))
        p.drawEllipse(QPointF(c.x() + BADGE_R * 0.7, c.y() - BADGE_R * 0.7), 5.0, 5.0)
        p.restore()


# -- the page -----------------------------------------------------------------------------------------------
class OverviewPage(QWidget):
    navigate = Signal(dict)             # a notice-style target: {"page", "section"?, "setting"?}
    open_model = Signal(str)            # a library model key: Models → details drawer

    def __init__(self, services) -> None:
        super().__init__()
        self.setObjectName("page")
        self.s = services
        box = QVBoxLayout(self)
        box.setContentsMargins(*theme.PAGE)
        box.setSpacing(16)
        head = QHBoxLayout()
        head.setSpacing(16)
        texts = QVBoxLayout()
        texts.setSpacing(4)
        title = text_label("Overview")
        title.setProperty("role", "title")
        texts.addWidget(title)
        texts.addWidget(label("Arnold's subsystems around the reasoning core, live. Drag a region to arrange the "
                              "map, scroll to zoom, drag the background to pan; click a region for details, "
                              "right-click a link to disconnect or connect it.", "faint"))
        head.addLayout(texts, 1)
        self.btn_zoom_out = IconButton("minimize", "Zoom out", size=QSize(34, 34))
        self.zoom_label = text_label("100%")
        self.zoom_label.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px;")
        self.zoom_label.setFixedSize(42, 34)
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.btn_zoom_in = IconButton("plus", "Zoom in", size=QSize(34, 34))
        self.btn_fit = IconButton("fit", "Reset the view (double-click the background)", size=QSize(34, 34))
        self.btn_reset = IconButton("reset", "Reset layout", size=QSize(34, 34))
        self.btn_reset.clicked.connect(self.reset_layout)
        self.btn_presets = button("Presets", None, self._open_presets)
        self.btn_presets.setToolTip("Save this arrangement under a name, or load one")
        for w in (self.btn_presets, self.btn_zoom_out, self.zoom_label, self.btn_zoom_in, self.btn_fit,
                  self.btn_reset):
            head.addWidget(w, 0, Qt.AlignmentFlag.AlignTop)
        box.addLayout(head)
        self.canvas = TopologyCanvas()
        box.addWidget(self.canvas, 1)
        self.canvas.layout_changed.connect(self._save_layout)
        self.canvas.node_clicked.connect(self.inspect)
        self.canvas.picker_clicked.connect(self._open_model_menu)
        self.canvas.link_menu_requested.connect(self._open_link_menu)
        self._menu: Optional[QMenu] = None
        watcher = getattr(services, "route", None)
        if watcher is not None:                              # each turn's route, drawn live
            self.canvas.route = watcher.route
            watcher.changed.connect(self.canvas.update)
        self.btn_zoom_out.clicked.connect(lambda: self.canvas.zoom_by(1 / 1.25))
        self.btn_zoom_in.clicked.connect(lambda: self.canvas.zoom_by(1.25))
        self.btn_fit.clicked.connect(self.canvas.reset_view)
        self.canvas.view_changed.connect(lambda z: self.zoom_label.setText(f"{z * 100:.0f}%"))
        self.inspector = FrostedDrawer(self, width=390, backdrop=False)
        self.inspector.closed.connect(self._deselect)
        self._current: Optional[str] = None
        self._place: Optional[int] = None                    # where the reader was, while the inspector is built again
        self.inspector.body.verticalScrollBar().rangeChanged.connect(self._keep_place)
        self._told = ""                                      # what the inspector says now (``_face``)
        self._settled = 0.0                                  # when the switch that was last touched has finished its slide
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(120)
        self._refresh_timer.timeout.connect(self.refresh)
        s = services
        for sig in (s.runtime.state_changed, s.voice.state_changed, s.browser.session_changed,
                    s.decision.state_changed, s.cortex.state_changed,
                    s.chat.busy_changed):                    # a turn ended: the Cortex node's last route
            sig.connect(lambda _x: self._refresh_timer.start())
        s.registry.changed.connect(self._refresh_timer.start)
        s.chat.recalled.connect(lambda _r, _f: self._refresh_timer.start())       # the memory node's last turn
        s.chat.consulted.connect(lambda _t: self._refresh_timer.start())
        s.chat.knew.connect(lambda _p: self._refresh_timer.start())
        s.knowledge.changed.connect(lambda _c: self._refresh_timer.start())
        s.knowledge.opened.connect(self._refresh_timer.start)
        s.knowledge.proposals_changed.connect(self._refresh_timer.start)
        s.chat.memory_learned.connect(lambda _c: self._refresh_timer.start())     # (learning may follow the reply)
        s.hardware_changed.connect(self._refresh_timer.start)
        s.meaning.changed.connect(self._refresh_timer.start)
        s.downloads.job_changed.connect(lambda _id: self._refresh_timer.start())
        if hasattr(s, "web_search_changed"):
            s.web_search_changed.connect(lambda _on: self._refresh_timer.start())
        s.config.subscribe(lambda key: self._refresh_timer.start()
                           if key.split(".")[0] in ("reasoning", "voice", "search", "visual", "models", "cortex",
                                                    "memory", "record", "knowledge")
                           else None)
        self.refresh()

    def refresh(self) -> None:
        nodes = subsystems(self.s)
        core = core_info(self.s)
        self.canvas.set_data(nodes, core, self.s.config.get("overview.layout", []))
        if self.inspector.is_open and self._current:
            self._renew()

    def _renew(self) -> None:
        """Build the open inspector again, if it would say something else; never under an open list or a moving switch."""
        if self._face() == self._told:
            return
        popup = QApplication.activePopupWidget()
        if motion.clock() < self._settled or (popup is not None and self.inspector.isAncestorOf(popup)):
            self._refresh_timer.start()
            return
        bar = self.inspector.body.verticalScrollBar()
        place = bar.value()
        self.inspect(self._current, animate=False)
        self._place = place                                  # the new rows get their heights a moment later
        QTimer.singleShot(80, self._placed)

    def _keep_place(self, _low: int, high: int) -> None:
        if self._place is not None:
            self.inspector.body.verticalScrollBar().setValue(min(self._place, high))

    def _placed(self) -> None:
        self._place = None

    def _face(self) -> str:
        """Everything the inspector shows about its part, as text."""
        s, cfg = self.s, self.s.config
        if self._current == "core":
            return repr((core_info(s), s.runtime.state, s.hardware, cfg.get("reasoning"), cfg.get("general.autoload_model"),
                         cfg.get("models.bench"), [e.get("key") for e in s.registry.entries()]))
        n = next((n for n in self.canvas.nodes if n.id == self._current), None)
        return "" if n is None else repr((
            n.title, n.engine, n.status, n.state, n.details, n.target, n.facts, n.lists, n.choices,
            [(text, act if isinstance(act, dict) else getattr(act, "__qualname__", "")) for text, act in n.actions],
            [(text, cfg.get(key)) for text, key, *_ in n.toggles]))

    def reset_layout(self) -> None:
        self.s.config.set("overview.layout", [])
        self.refresh()

    def _save_layout(self) -> None:
        self.s.config.set("overview.layout", self.canvas.positions())

    # -- the model drop-downs -------------------------------------------------------------------------------
    def model_menu(self, node_id: str) -> Optional[QMenu]:
        """The menu a node's model name opens: its models (the current one checked), then where to find more."""
        items = model_choices.node_choices(self.s, node_id)
        if not items:
            return None
        menu = QMenu(self)
        for c in items:
            act = menu.addAction(c.label)
            act.setCheckable(True)
            act.setChecked(c.current)
            act.triggered.connect(lambda _on=False, c=c: self._pick(node_id, c))
        if node_id in FIND_MORE:
            text, target = FIND_MORE[node_id]
            menu.addSeparator()
            menu.addAction(text).triggered.connect(lambda _on=False, t=dict(target): self.navigate.emit(t))
        return menu

    def _open_model_menu(self, node_id: str, at: QPoint) -> None:
        menu = self.model_menu(node_id)
        if menu is None:
            return
        if self._menu is not None:
            self._menu.deleteLater()
        self._menu = menu
        menu.popup(at)

    # -- presets ----------------------------------------------------------------------------------------------
    def _presets(self) -> list:
        return [p for p in self.s.config.get("overview.presets", []) or [] if isinstance(p, dict) and p.get("name")]

    def save_preset(self, name: str) -> tuple[bool, str]:
        """Keep the arrangement under a name (the same name, in any case, is replaced)."""
        name = " ".join(str(name or "").split())[:40]
        if not name:
            return False, "A preset needs a name."
        if name.lower() == DEFAULT_PRESET["name"].lower():
            return False, "\u201cDefault\u201d is the shipped arrangement; choose another name."
        preset = {"name": name, "layout": list(self.s.config.get("overview.layout", []) or []),
                  "links": {nid: link_on(self.s, nid) for nid in PRESET_LINKS},
                  "cortex_model": str(self.s.config.get("cortex.model", "") or "")}
        kept = [p for p in self._presets() if p["name"].lower() != name.lower()]
        self.s.config.set("overview.presets", kept + [preset])
        return True, f"Saved \u201c{name}\u201d."

    def load_preset(self, name: str) -> tuple[bool, str]:
        """Bring an arrangement back: positions, links, the Cortex's model; never the reasoning model."""
        wanted = str(name or "").strip().lower()
        preset = DEFAULT_PRESET if wanted == "default" else next(
            (p for p in self._presets() if p["name"].lower() == wanted), None)
        if preset is None:
            return False, f"There is no preset named \u201c{name}\u201d."
        cfg = self.s.config
        cfg.set("overview.layout", list(preset.get("layout", []) or []))
        cfg.set("cortex.model", str(preset.get("cortex_model", "") or ""))    # before its link: connecting the
        for nid, on in (preset.get("links") or {}).items():                    # Cortex loads this model, not the last
            if nid in PRESET_LINKS and isinstance(on, bool) and link_on(self.s, nid) != on:
                set_link(self.s, nid, on)
        self.refresh()
        return True, f"Loaded \u201c{preset['name']}\u201d."

    def delete_preset(self, name: str) -> None:
        self.s.config.set("overview.presets", [p for p in self._presets() if p["name"].lower() != name.lower()])

    def presets_menu(self) -> QMenu:
        menu = QMenu(self)
        for preset in [DEFAULT_PRESET] + self._presets():
            menu.addAction(preset["name"]).triggered.connect(
                lambda _c=False, n=preset["name"]: self._run(lambda: self.load_preset(n)))
        menu.addSeparator()
        menu.addAction("Save as preset\u2026").triggered.connect(self._ask_preset_name)
        delete = menu.addMenu("Delete")
        for preset in self._presets():
            delete.addAction(preset["name"]).triggered.connect(lambda _c=False, n=preset["name"]: self.delete_preset(n))
        delete.setEnabled(bool(self._presets()))
        return menu

    def _ask_preset_name(self) -> None:
        name, ok = QInputDialog.getText(self, "Save preset", "Name of this arrangement:")
        if ok:
            self._run(lambda: self.save_preset(name))

    def _open_presets(self) -> None:
        if self._menu is not None:
            self._menu.deleteLater()
        self._menu = self.presets_menu()
        self._menu.popup(self.btn_presets.mapToGlobal(self.btn_presets.rect().bottomLeft()))

    def link_menu(self, node_id: str) -> Optional[QMenu]:
        """A right-click on a link or a region: connect or disconnect it, or open its details."""
        node = next((n for n in self.canvas.nodes if n.id == node_id), None)
        if node is None:
            return None
        menu = QMenu(self)
        on = link_on(self.s, node_id)
        if on is not None:
            to = "the CORE" if node.core else f"the {next((n.title for n in self.canvas.nodes if n.id == node.beside[0]), 'CORE')}"
            act = menu.addAction(f"Disconnect from {to}" if on else f"Connect to {to}")
            act.triggered.connect(lambda _c=False, nid=node_id, v=not on: self._set_link(nid, v))
            menu.addSeparator()
        menu.addAction("Details").triggered.connect(lambda _c=False, nid=node_id: self.inspect(nid))
        return menu

    def _open_link_menu(self, node_id: str, at: QPoint) -> None:
        menu = self.link_menu(node_id)
        if menu is None:
            return
        if self._menu is not None:
            self._menu.deleteLater()
        self._menu = menu
        menu.popup(at)

    def _set_link(self, node_id: str, on: bool) -> None:
        set_link(self.s, node_id, on)
        self._refresh_timer.start()

    def _pick(self, node_id: str, choice) -> None:
        self._run(lambda: model_choices.choose(self.s, node_id, choice))

    def _model_row(self, node_id: str, items: list) -> Optional[QWidget]:
        """The inspector's drop-down, at the top under the title: the models this part can run."""
        if not items:
            return None
        holder = QWidget()
        line = QHBoxLayout(holder)
        line.setContentsMargins(0, 8, 0, 2)
        line.setSpacing(10)
        line.addWidget(label("Model", "muted", wrap=False))
        combo = Choice()
        combo.setToolTip("The model this part runs")
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(12)
        for c in items:
            combo.addItem(c.label)
        combo.setCurrentIndex(next((i for i, c in enumerate(items) if c.current), 0))
        combo.activated.connect(lambda i, its=list(items): 0 <= i < len(its) and self._pick(node_id, its[i]))
        line.addWidget(combo, 1)
        return holder

    def _deselect(self) -> None:
        self._current = None
        self.canvas.selected = None
        self.canvas.update()

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self.inspector.relayout()

    # -- inspector ------------------------------------------------------------------------------------------
    def inspect(self, node_id: str, animate: bool = True) -> None:
        self._current = node_id
        self._told = self._face()
        self.canvas.selected = node_id
        d = self.inspector
        d.body.clear()
        while d.footer.count():
            item = d.footer.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()
                item.widget().deleteLater()
        if node_id == "core":
            self._inspect_core(animate)
        else:
            node = next((n for n in self.canvas.nodes if n.id == node_id), None)
            if node is None:
                return
            self._inspect_node(node)
        if animate:
            stagger_in([d.body.box.itemAt(i).widget() for i in range(d.body.box.count())
                        if d.body.box.itemAt(i).widget() is not None])
        d.open_drawer()

    def _inspect_node(self, n: Node) -> None:
        d = self.inspector
        title = text_label(n.title)
        title.setStyleSheet(f"color: {theme.TEXT}; font-size: {theme.HEADING}px; font-weight: 600;")
        pick = self._model_row(n.id, n.choices)
        d.set_title(*[w for w in (title, pick, label(n.engine, "faint"),
                                  _pill_row(TierPill(STATE_WORDS[n.state] + f" • {n.status}", STATE_COLORS[n.state])))
                      if w is not None])
        if n.facts:
            now = card(20, 8)
            now.layout().addWidget(section_title("Now"))
            for name, value in n.facts:
                now.layout().addWidget(_fact_row(name, value))
            d.body.add(now)
        for heading, lines in n.lists:
            box = card(20, 8)
            box.layout().addWidget(section_title(heading))
            for line in lines[:12]:
                box.layout().addWidget(label(line, "muted"))
            if len(lines) > 12:
                box.layout().addWidget(label(f"and {len(lines) - 12} more", "faint"))
            d.body.add(box)
        if n.toggles:
            quick = card(20, 8)
            quick.layout().addWidget(section_title("Quick settings"))
            for text, key, on_value, off_value in n.toggles:
                quick.layout().addWidget(self._toggle_row(text, key, on_value, off_value))
            d.body.add(quick)
        box = card(20, 10)
        box.layout().addWidget(section_title("What it does"))
        for line in n.details:
            box.layout().addWidget(label(line, "muted"))
        d.body.add(box)
        made = []
        for text, act in n.actions:
            if isinstance(act, dict):
                made.append(button(f"{text} →", None, lambda t=dict(act): self.navigate.emit(t)))
            elif callable(act):
                made.append(button(text, None, lambda f=act: self._run(f)))
        room = 1 if n.target else 2                  # the drawer is narrow: two buttons fit in its footer
        if len(made) > room:
            more = card(20, 8)
            more.layout().addWidget(section_title("Actions"))
            for b in made[room:]:
                more.layout().addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
            d.body.add(more)
        for b in made[:room]:
            d.footer.addWidget(b)
        if n.target:
            act = n.target.get("action") or "Open"
            d.footer.addWidget(button(f"{act} →", "primary", lambda t=dict(n.target): self.navigate.emit(t)))
        d.footer.addStretch(1)

    def _toggle_row(self, text: str, key: str, on_value, off_value) -> QWidget:
        holder = QWidget()
        line = QHBoxLayout(holder)
        line.setContentsMargins(0, 2, 0, 2)
        line.addWidget(label(text, "muted"), 1)
        sw = Switch()
        sw.setChecked(self.s.config.get(key) == on_value)
        sw.toggled.connect(lambda on, k=key, a=on_value, b=off_value: self._switched(k, a if on else b))
        line.addWidget(sw, 0, Qt.AlignmentFlag.AlignVCenter)
        return holder

    def _switched(self, key: str, value) -> None:
        self._settled = motion.clock() + 0.3
        self.s.config.set(key, value)

    def _run(self, action) -> None:
        result = action()
        if isinstance(result, tuple) and len(result) == 2 and not result[0]:
            QToolTip.showText(self.mapToGlobal(QPoint(self.width() - 360, 80)), as_text(str(result[1])), self)
        self._refresh_timer.start()

    def _inspect_core(self, animate: bool) -> None:
        d = self.inspector
        core = core_info(self.s)
        title = text_label("Core")
        title.setStyleSheet(f"color: {theme.TEXT}; font-size: {theme.HEADING}px; font-weight: 600;")
        entry = core.get("entry")
        sub = core["title"] + (f" • {format_params(entry.get('parameters'))} • {entry.get('quant') or ''}"
                               if entry else "")
        pick = self._model_row("core", core.get("choices", []))
        widgets = [w for w in (title, pick, label(sub.strip(" •"), "faint")) if w is not None]
        v = core.get("verdict")
        if v:
            widgets.append(_pill_row(TierPill(f"Hardware: {v['label']}", v["color"])))
        d.set_title(*widgets)
        if v and v.get("need_gb") is not None:
            box = card(20, 12)
            box.layout().addWidget(section_title("Resource Profile"))
            running = self.s.runtime.state in ("starting", "loading", "ready")
            box.layout().addWidget(ResourceProfile(self.s, None if running else Planned(
                "core", core["title"], v["vram_gb"] * 1024, v["ram_gb"] * 1024), animate))
            if v["ram_gb"]:
                box.layout().addWidget(label("Slower execution: part of the model runs from system RAM.", "faint"))
            d.body.add(box)
        perf = card(20, 10)
        perf.layout().addWidget(section_title("Performance Metrics"))
        bench = fit.measured(self.s.config.get("models.bench", []), core.get("key", "")) if core.get("key") else None
        speed = core.get("speed")
        if speed is None and entry:
            est = fit.estimate_speed(entry, self.s.hardware)
            speed_text = f"≈{est:.0f} tok/s (estimate)" if est else "not measured yet"
        else:
            speed_text = f"{speed:.0f} tok/s (measured)" if speed else "—"
        rows = [("Speed", speed_text),
                ("Smartness score", f"{bench['score']}/100 (quick check)" if bench else "not checked yet"),
                ("Memory footprint", f"≈{v['need_gb']:.1f} GB total" if v and v.get("need_gb") else "—")]
        for name, value in rows:
            perf.layout().addWidget(_fact_row(name, value))
        d.body.add(perf)
        cfg = self.s.config
        setup = card(20, 8)
        setup.layout().addWidget(section_title("Setup"))
        default = self.s.registry.get(cfg.get("reasoning.local.model_key", "")) if cfg.get(
            "reasoning.local.model_key", "") else None
        profile = cfg.active_api_profile() if hasattr(cfg, "active_api_profile") else None
        for name, value in [("Mode", {"local": "Local (llama.cpp)", "api": "API", "disabled": "Off"}.get(
                                core["mode"], core["mode"])),
                            ("Default model", display_name(default) if default else "none chosen"),
                            ("API profile", profile["name"] if profile else "none"),
                            ("Context window", f"{int(cfg.get('reasoning.local.ctx_size', 8192) or 8192):,} tokens"),
                            ("GPU layers", "all (automatic)" if int(cfg.get("reasoning.local.gpu_layers", -1)) < 0
                             else str(cfg.get("reasoning.local.gpu_layers"))),
                            ("Load at start", "Yes" if cfg.get("general.autoload_model", True) else "No")]:
            setup.layout().addWidget(_fact_row(name, value))
        setup.layout().addWidget(self._toggle_row("Stream replies", "reasoning.stream", True, False))
        setup.layout().addWidget(self._toggle_row("Load the last model at start", "general.autoload_model",
                                                  True, False))
        setup.layout().addWidget(button("Reasoning settings →", None, lambda: self.navigate.emit(
            {"page": "settings", "section": "Reasoning", "setting": "reasoning"})), 0, Qt.AlignmentFlag.AlignLeft)
        d.body.add(setup)
        if entry and entry.get("key"):
            pair = fit.abliterated_pair(entry, self.s.registry.entries())
            ab = card(20, 10)
            top = QHBoxLayout()
            texts = QVBoxLayout()
            texts.addWidget(section_title("Abliterated Alternative"))
            texts.addWidget(label(f"Installed: {display_name(pair)}. Switching reloads the core." if pair else
                                  "No abliterated variant of this model is installed.", "faint"))
            top.addLayout(texts, 1)
            sw = Switch()
            sw.setChecked(fit.is_abliterated(entry))
            sw.setEnabled(pair is not None)
            sw.setToolTip("Enable Abliterated Mode: load the refusal-free variant of this model")
            sw.toggled.connect(lambda _on, p=pair: p is not None and self.s.load_local_model(p["key"]))
            top.addWidget(sw, 0, Qt.AlignmentFlag.AlignTop)
            ab.layout().addLayout(top)
            d.body.add(ab)
            d.footer.addWidget(button("More info →", "link", lambda k=entry["key"]: self.open_model.emit(k)))
        rt = self.s.runtime
        if core["mode"] == "local" and rt.state in ("ready", "loading", "starting"):
            d.footer.addWidget(button("Unload", None, self.s.unload_local_model))
        elif core["mode"] == "local" and entry and entry.get("key"):
            d.footer.addWidget(button("Load", None, lambda k=entry["key"]: self.s.load_local_model(k)))
        d.footer.addStretch(1)
        d.footer.addWidget(button("Change model →", "primary",
                                  lambda: self.navigate.emit({"page": "models", "section": "My models"})))


def _fact_row(name: str, value: str) -> QWidget:
    holder = QWidget()
    line = QHBoxLayout(holder)
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(16)
    line.addWidget(label(name, "muted", wrap=False), 0, Qt.AlignmentFlag.AlignTop)
    val = label(str(value), None)
    val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
    val.setToolTip(as_text(str(value)))
    line.addWidget(val, 1)
    return holder


def _pill_row(*widgets: QWidget) -> QWidget:
    holder = QWidget()
    lay = QHBoxLayout(holder)
    lay.setContentsMargins(0, 6, 0, 0)
    lay.setSpacing(10)
    for w in widgets:
        lay.addWidget(w)
    lay.addStretch(1)
    return holder
