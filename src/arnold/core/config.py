"""The single authoritative, non-secret configuration store.

``config.json`` in the data directory holds every user preference. Secrets
(API keys) never live here; they go to the OS credential store through
``arnold.core.credentials``.

Writes are atomic (temporary file + ``os.replace``) so a crash during a save
can never leave a truncated file behind, and unknown/invalid values are
replaced by defaults on load instead of crashing the application.
"""
from __future__ import annotations

import copy
import json
import logging
import os
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Optional

from .paths import data_dir

log = logging.getLogger(__name__)

SCHEMA_VERSION = 1

REASONING_MODES = ("disabled", "local", "api")
ROUTER_MODES = ("hybrid", "reasoning", "decision", "deterministic")
BROWSER_MODES = ("read_only", "interactive")
PERFORMANCE_LEVELS = ("background", "light", "balanced", "strong", "full")

DEFAULTS: dict[str, Any] = {
    "schema": SCHEMA_VERSION,
    "general": {
        "startup_page": "chat",
        "remember_window": True,
        "geometry": "",
        "last_conversation": "",
        "autoload_model": True,           # load the last local model at start-up
        "greet_on_start": True,           # Arnold says hello when it opens
        "new_chat_after_min": 30,         # a greeting after this long starts a new conversation
    },
    "ui": {
        "reduced_motion": "system",       # system | on | off
        "chat_width": 0,                  # user-chosen open width of the chat pane (0 = default)
        "native_title_bar": False,        # escape hatch: use the standard Windows frame
        "rail_labels": True,              # the names under the icons of the rail (a low window never shows them)
        "thoughts_open": False,           # Home's chain of thought: open, its width (0 = default), the map in it
        "thoughts_width": 0,
        "thoughts_map": True,
        "thoughts_map_share": 0.46,       # the part of the panel's height the map takes
        "thoughts_3d": False,
        "monitor_docked": False,          # the hardware panel: a piece of the window, or glass over the page
        "monitor_open": False,            # a docked panel comes back at the next start
        "monitor_width": 0,               # (0 = default)
        "models_view": "grid",            # the model lists: grid | carousel | hero | list
    },
    "performance": {                      # the dial (core/governor.py)
        "level": "balanced",              # background | light | balanced | strong | full
        "step_back": True,                # one level lower while another program is in front
        "move_back": True,                # load the big model again by itself when more of it fits the card (core/placer.py)
        "read_ahead": True,               # the big model reads the conversation while the small one guesses (llm/ahead.py)
        "sleep": True,                    # the big model leaves the memory after a while without work
    },
    "visual": {
        "mode": "auto",                   # off | request | auto: interactive visual answers
        "auto_default_v2": False,         # one-time move of the old default ("request") to "auto"
        "views": 3,                       # views a reply shows at most when Arnold adds companions (1 to 4)
        "web_images": True,               # illustrate with images from Wikimedia when web search is on
        "picture_sources": "open",        # where a photo may come from after Wikipedia: open | wikimedia | any (visual/sources.py)
        "image_runtime": "",              # stable-diffusion.cpp "sd" executable (image generation)
        "image_model": "",                # its model file (.gguf / .safetensors); both set = images on
        "small_model": True,              # the small model copies out short lists the answer already holds
        "frontier_profile": "",           # an API profile for demanding visuals (lessons, animations, 3D); "" = none
        "studio": True,                   # prepare richer visuals of an answer while nobody is waiting
        "studio_api": False,              # ... also when that costs API requests
    },
    "memory": {
        "auto": True,                     # learn memories and standing rules from conversations
        "recall": True,                   # give them to the model (the Overview's Hippocampus link)
        "past": True,                     # look up what was said in earlier conversations when a message asks for it (past/)
        "past_api": False,                # ... and give it to an API model too
        "meaning": True,                  # find what means the same in other words, with a small search model (past/meaning.py)
        "meaning_model": "",              # ... its file or its key in the library; "" = the first of its family that is there
        "meaning_device": "cpu",          # ... where it runs: cpu | gpu (the processor too while the card is full)
        "unasked": True,                  # bring up something earlier by itself when it is near enough (past/turn.py)
        "keeper": True,                   # go over finished chats while nobody is there: facts, a card, what stayed open, a diary (past/keeper.py)
        "keeper_after_min": 5,            # ... after so many minutes without a word or a key; before the model goes to sleep
        "brain_max_gb": 10,               # the .Brain folder's cap: near it, the least needed is forgotten
    },
    "knowledge": {                        # the owner's vault of Markdown notes (knowledge/, the Knowledge page)
        "path": "",                       # its folder; "" = the supplied one beside the program, if it is there
        "core": True,                     # the reasoning model is given the passages a question needs (local models only)
        "cortex": True,                   # ... and the small model a shorter form of them
        "share_with_api": False,          # ... and an API model, when the profile may be shared with it too
        "own": True,                      # Arnold keeps notes of its own in the folder "Arnold" of the vault (knowledge/own.py)
        "suggest": True,                  # what is learned in the chat is proposed for the vault (never written by itself)
        "always": "",                     # the note whose words go with every reply; "" = the one of type "interaction-guide"
        "pinned": [],                     # notes the owner pinned
        "look": {                         # how the map of the notes is drawn (ui/map_look.py, ui/palette.py)
            "map": True,                  # beside the note
            "map_width": 330,
            "map_share": 0.6,             # how much of the height it has there, over what is joined with the note
            "map_low": 0.5,               # ... and in a narrow window, under the files
            "preset": "arnold",           # a palette of ui/palette.PRESETS, or "own": the three numbers below
            "base": 228.0,                # hue the others step away from
            "spread": 1.0,                # how far
            "strength": 1.0,
            "by": "group",                # what a colour says: group, sure (how sure the note is), age
            "slots": [],                  # [group, step of the palette]: a group keeps its colour
            "size": 1.0,                  # of the dots
            "names": True,
            "missing": True,              # names that are linked and have no note
            "learned": True,              # what Arnold learned by itself, around the notes it belongs to
            "alive": True,                # it moves a little while nothing happens
        },
    },
    "evidence": {                         # how each local reply came about, for mending Arnold (core/evidence.py); no page shows it
        "keep": True,
        "max_mb": 300,                    # over it the oldest files go
    },
    "record": {                           # Arnold Updates: its own development, record.db (the Overview's node)
        "core": True,                     # the reasoning model is given the entries a question about Arnold is about
        "cortex": True,                   # ... and the small model a shorter form of them, for its first take
    },
    "voice": {
        "stt_dir": "",                   # a speech-recognition model chosen in Models (empty: pinned)
        "tts_dir": "",                   # a speech-synthesis model chosen in Models (empty: pinned)
        "stt_repo": "",                  # the Hugging Face repository stt_dir came from
        "tts_repo": "",                  # the Hugging Face repository tts_dir came from
        "output": True,                   # speak replies (Kokoro, local)
        "input": True,                    # microphone + speech recognition (Whisper, local)
        "voice": "am_michael",
        "voice_pt": "pm_alex",
        "auto_language": True,            # Portuguese replies use the Portuguese voice
        "speed": 1.0,
        "volume": 1.0,
        "muted": False,
        "stt_language": "",               # "" = detect; "en", "pt", ...
        "threads": 0,                     # 0 = automatic
    },
    "reasoning": {
        "mode": "disabled",
        "stream": True,
        "temperature": 0.7,
        "max_tokens": 1024,
        # A thinking model's effort (Qwen3.8, Muse Glimmer): low | medium | xhigh, or "" for the model's own default
        # (both: xhigh). Model checks, 0.35: medium scored as xhigh, and Muse answered in 8.4 s instead of 14.6 s.
        "effort": "medium",
        # A local model that thinks longer than this is told to answer from what it has so far (0 = no limit)
        "think_limit_s": 45,
        "local": {
            "model_key": "",
            "runtime_path": "",          # blank = bundled llama-server
            "gpu_layers": -1,             # -1 = automatic (all layers when a GPU is present)
            "ctx_size": 8192,
            "threads": 0,                 # 0 = automatic
        },
        "api_profiles": [],               # [{id, name, base_url, model, remember_key}]
        "active_api_profile": "",
    },
    "cortex": {                           # the Conversational Cortex: a small fast model beside the reasoning one
        "enabled": True,
        "model": "",                      # a registry key; empty = the smallest chat model on disk (<= 4 B)
        "device": "auto",                 # auto (GPU only with 3 GB left over) | cpu | gpu
        "small_talk": True,               # it answers small talk alone
        "openers": True,                  # it gives its first take at once on a slow turn
        "narrate": True,                  # and one second thought when the answer takes long
        "answers": True,                  # it answers simple questions alone when it is sure (sums and the time need no model)
        "ctx_size": 4096,
        "threads": 6,
    },
    "decision": {
        "enabled": False,
        "checkpoint_repo": "cklxx/laya-browser",
        "checkpoint_revision": "645cf366a2ae35f1086e8c20eff48f909bb49206",
        "checkpoint_sha256": "82844f2528b9915f8408146384409ccc99f860f56ba0e37d19d0d5775b098e52",
        "checkpoint_path": "",
        "device": "auto",                 # auto | cuda | cpu
        "autostart": False,
        "min_probability": 0.6,           # experimental routing threshold, not an authorization
    },
    "browser": {
        "headless": False,
        "mode": "read_only",
        "router": "hybrid",
        "allowed_domains": [
            "docs.python.org",
            "en.wikipedia.org",
            "pypi.org",
            "huggingface.co",
        ],
        "max_steps": 20,
        "task_timeout_s": 300,
        "action_timeout_s": 20,
        "allow_remote_page_content": False,   # page text may go to a remote API model only if True
        "allow_loopback": False,              # local test sites (127.0.0.1/localhost); off by default
        "executable_path": "",
    },
    "downloads": {
        "cache_dir": "",                  # blank = standard Hugging Face cache
        "verify_sha256": True,
    },
    "privacy": {
        "share_profile_with_api": False,
    },
    "vault": {
        "share_with_local": False,        # local models may read the unlocked vault (never API models)
        "autolock_min": 5,                # lock after this many idle minutes
    },
    "search": {
        "mode": "off",                    # off | ask (per message, globe button) | auto (recent-fact questions)
        "max_results": 5,
        "fetch_pages": 2,                 # how many result pages to read (text only)
        "provider": "web",                # web (whole web, DuckDuckGo HTML) | wikipedia; searx_url wins
        "searx_url": "",                  # optional SearXNG instance (JSON API) instead of Wikipedia
        "language": "en",                 # Wikipedia language edition
    },
    "recommend": {
        "fingerprint": "",                # hardware the last recommendation was made for
        "checked": "",                    # ISO time of the last Hub check
        "items": [],                      # the last recommendation (shown until replaced)
    },
    "showcase": {                         # Recommended for this PC, by category (Models → Recommended)
        "fingerprint": "",                # hardware the picks were made for
        "checked": "",                    # ISO time of the last Hub check
        "items": [],                      # picks with category, file and metadata (models/showcase.py)
    },
    "models": {                           # lists of {"key": model key, ...} (dict keys are not kept)
        "bench": [],                      # Arnold's quick check per model: math/coding/logic/score/tok_s
        "speed": [],                      # last measured generation speed per model (real replies)
    },
    "overview": {
        "layout": [],                     # [{"id", "x", "y"}] node positions the user dragged (0..1)
        "presets": [],                    # [{"name", "layout", "links": {node: on}, "cortex_model"}]
    },
    "migrations": [],
}


def _merge(defaults: Any, value: Any) -> Any:
    """Overlay ``value`` on ``defaults`` keeping only known keys of matching type."""
    if isinstance(defaults, dict):
        result = copy.deepcopy(defaults)
        if isinstance(value, dict):
            for key, default in defaults.items():
                if key in value:
                    result[key] = _merge(default, value[key])
        return result
    if isinstance(defaults, bool):
        return value if isinstance(value, bool) else defaults
    if isinstance(defaults, int):
        return value if isinstance(value, int) and not isinstance(value, bool) else defaults
    if isinstance(defaults, float):
        return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else defaults
    if isinstance(defaults, str):
        return value if isinstance(value, str) else defaults
    if isinstance(defaults, list):
        return copy.deepcopy(value) if isinstance(value, list) else copy.deepcopy(defaults)
    return value


def patient(do: Callable, tries: int = 6):
    """Another program (a sync service, a virus scanner, an editor) may hold a file for a moment: tried again for a second."""
    for n in range(tries):
        try:
            return do()
        except PermissionError:
            if n == tries - 1:
                raise
            time.sleep(0.03 * 2 ** n)


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name, suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        patient(lambda: os.replace(tmp, path))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_json(path: Path) -> Optional[Any]:
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        # Keep the unreadable file for inspection instead of silently overwriting it.
        backup = path.with_suffix(path.suffix + ".corrupt")
        try:
            os.replace(path, backup)
            log.warning("Unreadable %s moved to %s: %s", path.name, backup.name, exc)
        except OSError:
            log.warning("Unreadable %s: %s", path.name, exc)
        return None


class ConfigStore:
    """In-memory view of ``config.json`` with dotted-path access."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path or (data_dir() / "config.json")
        self._data = _merge(DEFAULTS, read_json(self.path) or {})
        self._listeners: list[Callable[[str], None]] = []
        self._sanitize()

    # -- access ---------------------------------------------------------
    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self._data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return copy.deepcopy(node)

    def measured_speed(self, model_key: str) -> Optional[float]:
        """How many tokens a second a model of the library wrote in its last reply, if that was measured."""
        rows = self.get("models.speed", []) or []
        return next((r.get("tok_s") for r in rows if r.get("key") == model_key), None) if model_key else None

    def set(self, dotted: str, value: Any, save: bool = True) -> None:
        parts = dotted.split(".")
        node = self._data
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        if node.get(parts[-1]) == value:
            return
        node[parts[-1]] = copy.deepcopy(value)
        self._sanitize()
        if save:
            self.save()
        for listener in list(self._listeners):
            try:
                listener(dotted)
            except Exception:  # a broken listener must not break saving
                log.exception("config listener failed")

    def subscribe(self, listener: Callable[[str], None]) -> None:
        self._listeners.append(listener)

    def save(self) -> None:
        atomic_write_json(self.path, self._data)

    def snapshot(self) -> dict:
        return copy.deepcopy(self._data)

    # -- API profiles -----------------------------------------------------
    def api_profiles(self) -> list[dict]:
        return self.get("reasoning.api_profiles", [])

    def api_profile(self, profile_id: str) -> Optional[dict]:
        return next((p for p in self.api_profiles() if p.get("id") == profile_id), None)

    def active_api_profile(self) -> Optional[dict]:
        return self.api_profile(self.get("reasoning.active_api_profile", ""))

    def upsert_api_profile(self, profile: dict) -> dict:
        profile = {
            "id": profile.get("id") or uuid.uuid4().hex[:12],
            "name": (profile.get("name") or "API profile").strip(),
            "base_url": (profile.get("base_url") or "").strip(),
            "model": (profile.get("model") or "").strip(),
            "remember_key": bool(profile.get("remember_key", False)),
            "context_tokens": max(1024, min(2_000_000, int(profile.get("context_tokens") or 16384))),
        }
        profiles = [p for p in self.api_profiles() if p.get("id") != profile["id"]]
        profiles.append(profile)
        self.set("reasoning.api_profiles", profiles)
        return profile

    def remove_api_profile(self, profile_id: str) -> None:
        self.set("reasoning.api_profiles", [p for p in self.api_profiles() if p.get("id") != profile_id])
        for key in ("reasoning.active_api_profile", "visual.frontier_profile"):
            if self.get(key) == profile_id:
                self.set(key, "")

    # -- validation -------------------------------------------------------
    def _sanitize(self) -> None:
        r = self._data["reasoning"]
        if r["mode"] not in REASONING_MODES:
            r["mode"] = "disabled"
        r["temperature"] = min(2.0, max(0.0, float(r["temperature"])))
        r["max_tokens"] = min(32768, max(16, int(r["max_tokens"])))
        loc = r["local"]
        loc["ctx_size"] = min(262144, max(512, int(loc["ctx_size"])))
        loc["gpu_layers"] = min(999, max(-1, int(loc["gpu_layers"])))
        loc["threads"] = min(256, max(0, int(loc["threads"])))
        r["api_profiles"] = [p for p in r["api_profiles"] if isinstance(p, dict) and p.get("id")]
        b = self._data["browser"]
        if b["mode"] not in BROWSER_MODES:
            b["mode"] = "read_only"
        if b["router"] not in ROUTER_MODES:
            b["router"] = "hybrid"
        b["max_steps"] = min(100, max(1, int(b["max_steps"])))
        b["task_timeout_s"] = min(3600, max(10, int(b["task_timeout_s"])))
        b["action_timeout_s"] = min(120, max(2, int(b["action_timeout_s"])))
        b["allowed_domains"] = sorted({str(d).strip().lower() for d in b["allowed_domains"] if str(d).strip()})
        d = self._data["decision"]
        if d["device"] not in ("auto", "cuda", "cpu"):
            d["device"] = "auto"
        d["min_probability"] = min(0.99, max(0.0, float(d["min_probability"])))
        g = self._data["general"]
        g["new_chat_after_min"] = min(24 * 60, max(1, int(g["new_chat_after_min"])))
        look = self._data["knowledge"]["look"]
        look["map_width"] = min(700, max(240, int(look["map_width"])))
        look["map_share"], look["map_low"] = min(0.9, max(0.25, float(look["map_share"]))), min(0.75, max(0.25, float(look["map_low"])))
        look["base"] = float(look["base"]) % 360
        look["spread"], look["strength"] = min(1.0, max(0.0, float(look["spread"]))), min(1.3, max(0.3, float(look["strength"])))
        look["size"] = min(1.6, max(0.6, float(look["size"])))
        if look["by"] not in ("group", "sure", "age"):
            look["by"] = "group"
        look["slots"] = [[str(s[0]), int(s[1])] for s in look["slots"] if isinstance(s, (list, tuple)) and len(s) == 2 and isinstance(s[1], int)][:200]
        u = self._data["ui"]
        if u["reduced_motion"] not in ("system", "on", "off"):
            u["reduced_motion"] = "system"
        u["chat_width"] = min(4000, max(0, int(u["chat_width"])))
        u["monitor_width"] = min(4000, max(0, int(u["monitor_width"])))
        if u["models_view"] not in ("grid", "carousel", "hero", "list"):
            u["models_view"] = "grid"
        u["thoughts_width"] = min(4000, max(0, int(u["thoughts_width"])))
        u["thoughts_map_share"] = min(0.8, max(0.2, float(u["thoughts_map_share"])))
        perf = self._data["performance"]
        if perf["level"] not in PERFORMANCE_LEVELS:
            perf["level"] = "balanced"
        vis = self._data["visual"]
        if vis["mode"] not in ("off", "request", "auto"):
            vis["mode"] = "auto"
        if not vis.get("auto_default_v2"):
            # The visual engine now picks when a visual helps by itself (version 2 default). A stored
            # "request" was the old default, moved once; "off" is always kept. Choosing "request"
            # again afterwards sticks.
            if vis["mode"] == "request":
                vis["mode"] = "auto"
            vis["auto_default_v2"] = True
        vis["views"] = min(4, max(1, int(vis["views"])))
        v = self._data["voice"]
        v["speed"] = min(1.6, max(0.6, float(v["speed"])))
        v["volume"] = min(1.5, max(0.0, float(v["volume"])))
        v["threads"] = min(32, max(0, int(v["threads"])))


def migrate_legacy_qsettings(store: ConfigStore, credentials=None) -> list[str]:
    """One-time import of the pre-recovery QSettings values (non-secret only).

    The previous UI stored base URL, model id and a few local paths in
    ``QSettings('Arnold', 'Arnold')`` and an API key under keyring
    ``('Arnold', 'api_key')``. They are copied into the new store once; the
    legacy key is moved (not copied) so no orphaned secret is left behind.
    """
    done = store.get("migrations", [])
    if "qsettings-v0" in done:
        return []
    notes: list[str] = []
    try:
        from PySide6.QtCore import QSettings

        legacy = QSettings("Arnold", "Arnold")
        base_url = legacy.value("base_url", "", type=str) or ""
        model_id = legacy.value("model_id", "", type=str) or ""
        stream = legacy.value("stream", None)
        if base_url and model_id:
            profile = store.upsert_api_profile(
                {"name": "Migrated API profile", "base_url": base_url, "model": model_id}
            )
            if not store.get("reasoning.active_api_profile"):
                store.set("reasoning.active_api_profile", profile["id"])
            notes.append(f"Imported API profile for {base_url}")
            if credentials is not None:
                try:
                    if credentials.migrate_legacy_key(profile["id"], profile["base_url"]):
                        store.upsert_api_profile({**profile, "remember_key": True})
                        notes.append("Moved the remembered API key to the profile's credential entry")
                except Exception as exc:  # keyring backend errors are not fatal
                    notes.append(f"Legacy key not migrated: {exc}")
        if isinstance(stream, str):
            store.set("reasoning.stream", stream.lower() == "true", save=False)
    except Exception as exc:
        notes.append(f"Legacy settings not readable: {exc}")
    store.set("migrations", done + ["qsettings-v0"])
    return notes
