"""Recommended for this PC, by category: what to ask the Hub for, and the spotlight text of each pick.

The Hub helper (``hub_cli showcase``) asks Hugging Face for popular and trending GGUF repositories per
functional category, keeps the ones whose file fits this computer (``recommend.rank`` + a concrete
file), and returns them. Everything a spotlight card says is derived here from real metadata: the
model card's tags and pipeline (Strengths), the shared fit verdict, the file size, the licence, the
date and the download count (Pros / Cons). Nothing is written as marketing copy, and the speed is
either an estimate labelled as one or absent (image models: not estimated).
"""
from __future__ import annotations

import datetime as _dt
import re
from typing import Optional

from .hub import format_count, format_size

#: Hub queries per category (``list_models`` keyword arguments, always with ``filter="gguf"``).
QUERIES = {
    "conversational": [{"pipeline_tag": "text-generation", "sort": "downloads"},
                       {"pipeline_tag": "text-generation", "sort": "trending_score"}],
    "coder": [{"search": "coder", "sort": "downloads"}, {"search": "coder", "sort": "trending_score"}],
    "agentic": [{"search": "agent", "sort": "downloads"}, {"search": "hermes", "sort": "downloads"},
                {"search": "agent", "sort": "trending_score"}],
    "multimodal": [{"pipeline_tag": "image-text-to-text", "sort": "downloads"},
                   {"pipeline_tag": "image-text-to-text", "sort": "trending_score"}],
    "image": [{"pipeline_tag": "text-to-image", "sort": "downloads"},
              {"pipeline_tag": "text-to-image", "sort": "trending_score"}],
}
PER_CATEGORY = 2
ORDER = ["conversational", "image", "multimodal", "coder", "agentic"]
PERMISSIVE = {"apache-2.0", "mit", "bsd-3-clause", "bsd-2-clause", "cc-by-4.0", "openrail", "bigscience-openrail-m"}
RUNS_IN_ARNOLD = {"conversational", "coder", "agentic", "multimodal"}   # image models: no runtime yet

_STRENGTHS = [
    (r"(?<![a-z])(coder|coding|code)(?![a-z])", "code generation and debugging"),
    (r"(?<![a-z])math", "math"),
    (r"reasoning|thinking|(?<![a-z])r1(?![a-z])|qwq", "step-by-step reasoning"),
    (r"function.?calling|tool.?use|(?<![a-z])tools?(?![a-z])|agent|hermes", "tool use and function calling"),
    (r"roleplay|creative|writing|story", "creative writing and roleplay"),
    (r"image-text-to-text|vision|(?<![a-z])vl(?![a-z])|multimodal|ocr", "understanding images"),
    (r"text-to-image|diffusion|(?<![a-z])flux", "generating images from text"),
    (r"abliterat|uncensored|heretic", "refusals removed (abliterated)"),
    (r"instruct|(?<![a-z])chat|conversational|(?<![a-z])it(?![a-z])", "following instructions in chat"),
]
_LANG = re.compile(r"^[a-z]{2}$")


def strengths(item: dict) -> list[str]:
    """What the model card's tags, pipeline and name say the model is for (at most four)."""
    text = " ".join([str(item.get("id") or ""), str(item.get("pipeline_tag") or "")] +
                    [str(t) for t in item.get("tags") or []]).lower()
    out = [phrase for rx, phrase in _STRENGTHS if re.search(rx, text)]
    if sum(1 for t in item.get("tags") or [] if _LANG.match(str(t))) >= 5 or "multilingual" in text:
        out.append("many languages")
    ctx = item.get("context_length")
    if isinstance(ctx, int) and ctx >= 65536:
        out.append(f"long context ({ctx // 1024}K tokens)")
    seen, unique = set(), []
    for s in out:
        if s not in seen:
            seen.add(s)
            unique.append(s)
    return unique[:4]


def _age_days(date: str, today: Optional[_dt.date] = None) -> Optional[int]:
    try:
        return ((today or _dt.date.today()) - _dt.date.fromisoformat(str(date)[:10])).days
    except ValueError:
        return None


def pros_cons(item: dict, verdict: dict, speed: Optional[float], gpu_name: str = "",
              today: Optional[_dt.date] = None) -> tuple[list[str], list[str]]:
    """Facts for and against this pick on this computer (at most three each)."""
    cat = item.get("category") or "conversational"
    pros: list[str] = []
    cons: list[str] = []
    tier = verdict.get("tier")
    need, total = verdict.get("need_gb"), verdict.get("vram_total_gb") or 0
    if tier in ("recommended", "full") and need is not None and total:
        pros.append(f"Runs entirely in {total:.0f} GB VRAM ({need:.1f} GB needed)")
        if need / total > 0.85:
            cons.append("Leaves little VRAM for long contexts")
    elif tier == "ram":
        pros.append(f"{verdict.get('gpu_share', 0) * 100:.0f}% on the GPU")
        cons.append(f"Needs {verdict.get('ram_gb', 0):.1f} GB of system RAM: slower")
    elif tier == "slow":
        cons.append(f"Spills {verdict.get('ram_gb', 0):.1f} GB into system RAM: painfully slow")
    elif tier == "beyond":
        cons.append("Beyond this PC's memory")
    if speed and cat in RUNS_IN_ARNOLD:
        pros.append(f"≈{speed:.0f} tok/s estimated" + (f" on {gpu_name}" if gpu_name else ""))
    if cat == "image":
        cons.insert(0, "Arnold can't run image models yet")
    elif cat == "multimodal":
        if item.get("mmproj"):
            pros.append("Ships a vision projector (mmproj)")
        cons.append("Arnold sends text only for now")
    if item.get("abliterated_id"):
        pros.append("Abliterated variant on the Hub")
    downloads = item.get("downloads") or 0
    if downloads >= 100_000:
        pros.append(f"Widely used: {format_count(downloads)} downloads")
    age = _age_days(item.get("last_modified", ""), today)
    if age is not None and age <= 90:
        pros.append(f"Updated {item['last_modified'][:10]}")
    elif age is not None and age > 365:
        cons.append("Not updated in over a year")
    lic = str(item.get("license") or "").lower()
    if lic in PERMISSIVE:
        pros.append(f"Permissive licence ({lic})")
    elif not lic:
        cons.append("Licence not stated: check the model card")
    else:
        cons.append(f"Licence {lic}: check its terms")
    size = item.get("file_size")
    if isinstance(size, int) and size > 12 * 2**30:
        cons.append(f"Large download ({format_size(size)})")
    return pros[:3], cons[:3]


def speed_text(item: dict, speed: Optional[float]) -> str:
    if item.get("category") == "image":
        return "speed not estimated"
    return f"≈{speed:.0f} tok/s" if speed else "speed unknown"


def pick_order(items: list[dict]) -> list[dict]:
    """All picks, by category order then rank."""
    rank = {c: i for i, c in enumerate(ORDER)}
    return sorted(items, key=lambda i: (rank.get(i.get("category"), 9), i.get("rank", 0)))
