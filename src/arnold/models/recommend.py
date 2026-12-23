"""Model recommendations: three local reasoning models from the Hub that suit this computer.

Everything comes from a live Hub query (the ``recommend`` command of ``hub_cli.py``): popular and
trending GGUF text-generation repositories, ranked here. When the Hub cannot be reached there is
no recommendation (never a built-in list); the last real one stays visible with its date.

Ranking (pure functions, tested offline):
* compatible with the bundled llama.cpp (``compat.assess``), not gated, parameter count known;
* the estimated memory of a ~4.5-bit file plus its context fits the GPU (or, without a GPU, half
  the RAM): what fits completely on the GPU is preferred, since partial offload is much slower;
* among those: bigger (better answers) first, then popularity and recency; one per model family.

It is re-evaluated when the hardware changes and when the last check is older than
``RECHECK_DAYS`` (new uploads appear on the Hub every day), or on request.
"""
from __future__ import annotations

import datetime as _dt
import math
import re
from typing import Iterable, Optional

from . import compat

RECHECK_DAYS = 7
PICKS = 3
Q4_BITS = 4.85                     # Q4_K_M, bits per weight on average
CONTEXT = 8192


def fingerprint(hw) -> str:
    """What the recommendation depends on: GPU model and memory, RAM (rounded), CPU."""
    if hw is None:
        return ""
    gpu = hw.best_gpu
    g = f"{gpu.name}:{round(gpu.vram_total_mb / 1024)}" if gpu else "cpu"
    return f"{g}|{round(hw.ram_total_mb / 1024)}|{hw.cpu_name}"


def due(checked_iso: str, old_fingerprint: str, new_fingerprint: str, now: Optional[_dt.datetime] = None) -> bool:
    if not new_fingerprint:
        return False
    if new_fingerprint != old_fingerprint or not checked_iso:
        return True
    try:
        checked = _dt.datetime.fromisoformat(checked_iso)
    except ValueError:
        return True
    now = now or _dt.datetime.now(_dt.timezone.utc)
    if checked.tzinfo is None:
        checked = checked.replace(tzinfo=_dt.timezone.utc)
    return now - checked > _dt.timedelta(days=RECHECK_DAYS)


def budget_mb(vram_mb: int, ram_mb: int) -> tuple[int, str]:
    """Memory a model may use and where: ("gpu" | "cpu")."""
    if vram_mb >= 3000:
        return int(vram_mb * 0.92), "gpu"
    return int(max(0, ram_mb) * 0.5), "cpu"


def estimate_mb(params: int, ctx: int = CONTEXT) -> int:
    weights = params * Q4_BITS / 8
    return int((weights * (1 + 0.06 * max(1.0, ctx / 8192)) + 512 * 2**20) / 2**20)


_SUFFIX = re.compile(r"(-|_|\.)(gguf|i1|imatrix|instruct|it|chat|q\d.*|iq\d.*|f16|bf16|\d{4})$", re.I)


def family(item: dict) -> str:
    base = item.get("base_models") or []
    if base:
        name = str(base[0]).split("/")[-1]
    else:
        name = str(item.get("id", "")).split("/")[-1]
    name = name.lower()
    for _ in range(4):
        name = _SUFFIX.sub("", name)
    return name


def rank(items: Iterable[dict], vram_mb: int, ram_mb: int, ctx: int = CONTEXT,
         now: Optional[_dt.datetime] = None, levels: tuple = (compat.OK,)) -> list[dict]:
    """Every usable candidate, best first (each with ``score``, ``estimate_mb``, ``place``, ``why``).
    ``levels``: the compatibility levels accepted (the showcase also takes "check notes")."""
    limit, place = budget_mb(vram_mb, ram_mb)
    now = now or _dt.datetime.now(_dt.timezone.utc)
    seen: dict[str, dict] = {}
    for raw in items:
        item = dict(raw)
        params = item.get("params")
        if item.get("gated") or not isinstance(params, int) or params < 3 * 10**8:
            continue
        level, _why = compat.assess(item.get("architecture", ""), item.get("has_chat_template"),
                                    item.get("pipeline_tag", ""))
        if level not in levels:
            continue
        need = estimate_mb(params, ctx)
        if need > limit:
            continue
        downloads = item.get("downloads") or 0
        age_days = 365.0
        if item.get("last_modified"):
            try:
                age_days = max(0.0, (now.date() - _dt.date.fromisoformat(item["last_modified"][:10])).days)
            except ValueError:
                pass
        size_score = math.log2(params / 1e9 + 1) * 2.2                     # bigger answers better
        fill = need / max(1, limit)
        size_score -= 3.0 * max(0.0, fill - 0.85)                         # leave room for the context
        pop = math.log10(downloads + 10) * 0.9
        fresh = max(0.0, 1.0 - age_days / 240.0) * 1.2                      # new uploads get a chance
        trend = math.log10((item.get("trending") or 0) + 1) * 0.6
        item.update(score=round(size_score + pop + fresh + trend, 3), estimate_mb=need, place=place,
                    family=family(item))
        item["why"] = _why_text(item, limit, place)
        best = seen.get(item["family"])
        if best is None or item["score"] > best["score"]:
            seen[item["family"]] = item
    return sorted(seen.values(), key=lambda i: i["score"], reverse=True)


def _why_text(item: dict, limit: int, place: str) -> str:
    where = "fits in GPU memory" if place == "gpu" else "runs on the CPU (no GPU found)"
    params = item["params"] / 1e9
    dl = item.get("downloads") or 0
    return f"{params:.1f} B parameters · ≈{item['estimate_mb'] / 1024:.1f} GB at 4-bit · {where} · {dl:,} downloads"


def file_budget_bytes(vram_mb: int, ram_mb: int, ctx: int = CONTEXT) -> int:
    limit, _place = budget_mb(vram_mb, ram_mb)
    return int(max(0, limit - 512) * 2**20 / (1 + 0.06 * max(1.0, ctx / 8192)))

