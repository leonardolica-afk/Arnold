"""What a model-running part of Arnold can run, and how a pick is applied.

The CORE (the reasoning model) offers what the chat's selector offers: reasoning off, every model file in the
library and every API profile. The Conversational Cortex offers "Automatic" and the downloaded chat models of
at most 4 B parameters (``cortex.runtime.candidates``). The search model (``past.meaning``) offers the search models of the
library; one that nobody has measured says so. The other parts run one fixed model each (Whisper and
Kokoro, Laya, an image model file), so they offer no list. The Overview's drop-downs and the chat's selector
read these lists, so the two never disagree.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import compat
from .registry import display_name


@dataclass(frozen=True)
class Choice:
    kind: str                # off | local | api | auto
    ident: str               # a registry key, an API profile id, or ""
    label: str
    current: bool = False


def core_choices(config, registry) -> list[Choice]:
    mode = config.get("reasoning.mode", "disabled")
    key = config.get("reasoning.local.model_key", "")
    profile = config.get("reasoning.active_api_profile", "")
    items = [Choice("off", "", "Disabled (no model)", mode == "disabled")]
    items += [Choice("local", e["key"], f"Local · {display_name(e)}", mode == "local" and e["key"] == key)
              for e in registry.entries() if not e.get("missing") and compat.runs_alone(e)]
    items += [Choice("api", p["id"], f"API · {p['name']} ({p.get('model') or '?'})",
                     mode == "api" and p["id"] == profile) for p in config.api_profiles()]
    return items


def cortex_choices(config, registry) -> list[Choice]:
    from ..cortex.runtime import candidates

    key = str(config.get("cortex.model", "") or "")
    small = candidates(registry.entries())
    known = any(e.get("key") == key for e in small)
    items = [Choice("auto", "", "Automatic (the smallest chat model up to 4 B)", not key or not known)]
    items += [Choice("local", e["key"], display_name(e), e["key"] == key) for e in small]
    return items


def meaning_choices(config, registry) -> list[Choice]:
    from ..past.meaning import choose_model, tested

    key, there = str(config.get("memory.meaning_model", "") or ""), registry.entries()
    found = [e for e in there if not e.get("missing") and compat.searches(e)]
    known, own = any(e.get("key") == key for e in found), choose_model(there)
    return [Choice("auto", "", f"Automatic ({display_name(own)})" if own else "Automatic (EmbeddingGemma 2, not downloaded)", not known)] + [
        Choice("local", e["key"], display_name(e) + ("" if tested(e) else " \u00b7 untested"), e["key"] == key) for e in found]


def node_choices(services, node_id: str) -> list[Choice]:
    """The list a node's drop-down shows ("core" for the CORE); empty for a part with one fixed model."""
    if node_id == "core":
        return core_choices(services.config, services.registry)
    if node_id == "cortex":
        return cortex_choices(services.config, services.registry)
    if node_id == "meaning":
        return meaning_choices(services.config, services.registry)
    return []


def choose(services, node_id: str, choice: Choice) -> tuple[bool, str]:
    """Apply a pick. The CORE loads the model (or switches to the profile, or turns reasoning off); the Cortex
    takes the model and is turned on, since picking a model means wanting it to run."""
    cfg = services.config
    if node_id == "core":
        if choice.kind == "off":
            cfg.set("reasoning.mode", "disabled")
            return True, "Reasoning is off."
        if choice.kind == "local":
            return services.load_local_model(choice.ident)
        if choice.kind == "api":
            if cfg.api_profile(choice.ident) is None:
                return False, "That API profile no longer exists."
            cfg.set("reasoning.active_api_profile", choice.ident)
            cfg.set("reasoning.mode", "api")
            return True, "Using the API profile."
    elif node_id == "cortex":
        if choice.kind == "local" and not any(c.ident == choice.ident for c in cortex_choices(cfg, services.registry)):
            return False, "That model is not in the library (or is larger than 4 B parameters)."
        if choice.kind in ("auto", "local"):
            cfg.set("cortex.model", choice.ident if choice.kind == "local" else "")
            cfg.set("cortex.enabled", True)
            return True, "Loading…"
    elif node_id == "meaning":
        if choice.kind == "local" and not any(c.ident == choice.ident for c in meaning_choices(cfg, services.registry)):
            return False, "That is no search model of the library."
        if choice.kind in ("auto", "local"):
            cfg.set("memory.meaning_model", choice.ident if choice.kind == "local" else "")
            cfg.set("memory.meaning", True)
            return True, "Loading\u2026"
    return False, "Nothing to choose here."
