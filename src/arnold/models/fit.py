"""One hardware-compatibility verdict for a model, shared by Overview, Models and the details drawer.

``model_compatibility(model, hardware)`` turns a library entry or a Hub recommendation (file size,
parameters, quantization) and the detected hardware (GPU memory, system RAM) into one of five tiers:

==============  ======================  =====================================================
tier            label                   meaning
==============  ======================  =====================================================
recommended     Recommended             one of the Hub picks for this PC, and it fits the GPU
full            Fully Supported         model + context fit in GPU memory (100 % GPU resident)
ram             System RAM (Slower)     a little spills into system RAM: noticeably slower
slow            Resource Intensive      heavy spill into system RAM: painfully slow
beyond          Beyond Hardware Reach   more than GPU memory + usable system RAM
unknown         Size unknown            no file size or parameter count to judge from
==============  ======================  =====================================================

Memory is the same estimate as ``compat.estimate_fit`` (weights + KV cache + buffers). Speed is
either *measured* (a real reply or Arnold's quick check) or an *estimate* from the GPU's memory
bandwidth (token generation reads every weight once per token); an estimate is always labelled
as one, and an unknown GPU gets no estimate. Nothing here invents numbers.
"""
from __future__ import annotations

import re
from typing import Iterable, Optional

from .recommend import CONTEXT, Q4_BITS

GB = 2**30

TIERS = {
    "recommended": ("Recommended", "#8FD3F4",
                    "Picked for this PC: good answers at full GPU speed."),
    "full": ("Fully Supported", "#5FD39A",
             "Model and context fit in GPU memory (100% GPU resident)."),
    "ram": ("System RAM (Slower)", "#E3B26A",
            "Slightly larger than GPU memory: part runs from system RAM, noticeably slower."),
    "slow": ("Resource Intensive", "#E98A55",
             "Heavy spill into system RAM: painfully slow."),
    "beyond": ("Beyond Hardware Reach", "#FF8F8F",
               "Needs more than GPU memory plus usable system RAM."),
    "unknown": ("Size unknown", "#8A949E", "No file size or parameter count to judge from."),
}
TIER_ORDER = ["recommended", "full", "ram", "slow", "beyond", "unknown"]

CATEGORIES = {                      # functional categories with their colour: steps of the default palette (ui/palette.py)
    "conversational": ("Conversational", "#4FC7F6"),
    "image": ("Image Generation", "#9D6FBE"),
    "multimodal": ("Multi-Modal", "#C99436"),
    "coder": ("Coder", "#9CE79E"),
    "agentic": ("Agentic", "#F695BB"),
    "voice": ("Voice Engine", "#8399EC"),        # speech recognition / synthesis for the Auditory Cortex
    "decision": ("System 1", "#0D9B8B"),         # fast typed-decision models for the Brainstem
}
CPU_CATEGORIES = {"voice"}                      # run on the CPU worker: judged against system RAM only
CHAT_CATEGORIES = {"conversational", "multimodal", "coder", "agentic"}   # what the reasoning core can load

# Published memory bandwidth (GB/s) of common GPUs, longest name first when matching. Used only for
# a labelled speed *estimate*; a GPU not listed simply gets no estimate.
GPU_BANDWIDTH_GBS = {
    "RTX 5090": 1792, "RTX 5080": 960, "RTX 5070 Ti": 896, "RTX 5070": 672, "RTX 5060 Ti": 448,
    "RTX 5060": 448, "RTX 4090": 1008, "RTX 4080 SUPER": 736, "RTX 4080": 717, "RTX 4070 Ti SUPER": 672,
    "RTX 4070 Ti": 504, "RTX 4070 SUPER": 504, "RTX 4070": 504, "RTX 4060 Ti": 288, "RTX 4060": 272,
    "RTX 3090 Ti": 1008, "RTX 3090": 936, "RTX 3080 Ti": 912, "RTX 3080": 760, "RTX 3070 Ti": 608,
    "RTX 3070": 448, "RTX 3060 Ti": 448, "RTX 3060": 360, "RTX 2080 Ti": 616, "RTX 2080 SUPER": 496,
    "RTX 2080": 448, "RTX 2070 SUPER": 448, "RTX 2070": 448, "RTX 2060 SUPER": 448, "RTX 2060": 336,
}
SYSTEM_RAM_GBS = 45.0          # dual-channel DDR4/DDR5 in practice, for the part that spills
EFFICIENCY = 0.6               # share of the bandwidth llama.cpp reaches when generating

_QUANT_BITS = {"Q2": 2.9, "IQ2": 2.6, "Q3": 3.9, "IQ3": 3.5, "Q4": Q4_BITS, "IQ4": 4.5, "Q5": 5.7,
               "Q6": 6.6, "Q8": 8.5, "F16": 16.0, "BF16": 16.0, "FP8": 8.0, "F32": 32.0}


def _hw_numbers(hw) -> tuple[int, int, int, str]:
    """(vram_total_mb, ram_total_mb, ram_free_mb, gpu_name) from a HardwareInfo-like object or dict."""
    if hw is None:
        return 0, 0, 0, ""
    if isinstance(hw, dict):
        return (int(hw.get("vram_mb") or 0), int(hw.get("ram_mb") or 0),
                int(hw.get("ram_free_mb") or hw.get("ram_mb") or 0), str(hw.get("gpu") or ""))
    gpu = getattr(hw, "best_gpu", None)
    return (gpu.vram_total_mb if gpu else 0, int(getattr(hw, "ram_total_mb", 0) or 0),
            int(getattr(hw, "ram_free_mb", 0) or getattr(hw, "ram_total_mb", 0) or 0), gpu.name if gpu else "")


def quant_bits(quant: str) -> Optional[float]:
    """Bits per weight: Discover's exact table first (one source for sizes and verdicts; it knows IQ2_XXS is
    2.1 bits, not the 2.6 of "IQ2", and UD-, MXFP4, TQ and IQ1 files), then the family prefixes."""
    from .hub import quant_bits as exact

    q = (quant or "").upper()
    found = exact(q)
    if found is not None:
        return found
    for prefix in sorted(_QUANT_BITS, key=len, reverse=True):
        if q.startswith(prefix):
            return _QUANT_BITS[prefix]
    return None


def weights_bytes(model: dict) -> Optional[int]:
    """The weights' size: the file when known, else parameters × bits of the quantization."""
    size = model.get("size") or model.get("file_size")
    if isinstance(size, (int, float)) and size > 0:
        return int(size)
    params = model.get("parameters") or model.get("params")
    if isinstance(params, (int, float)) and params > 0:
        bits = quant_bits(model.get("quant", "")) or Q4_BITS
        return int(params * bits / 8)
    return None


def need_bytes(model: dict, ctx: int = CONTEXT) -> Optional[int]:
    """Weights + KV cache (≈6 % of the weights per 8k tokens) + ~0.5 GB of buffers."""
    w = weights_bytes(model)
    if w is None:
        return None
    return int(w * (1 + 0.06 * max(1.0, ctx / 8192)) + 512 * 2**20)


def gpu_bandwidth(name: str) -> Optional[float]:
    upper = (name or "").upper()
    for key in sorted(GPU_BANDWIDTH_GBS, key=len, reverse=True):
        if key.upper() in upper:
            return float(GPU_BANDWIDTH_GBS[key])
    return None


def model_compatibility(model: dict, hw, ctx: int = CONTEXT, recommended: bool = False) -> dict:
    """The verdict: tier, label, colour, explanation and the resource profile behind it.

    Profile keys: ``need_gb`` (total estimate), ``vram_gb`` (on the GPU), ``ram_gb`` (spilled into
    system RAM), ``vram_total_gb``, ``gpu_share`` (0..1 of the model resident on the GPU)."""
    vram_mb, ram_mb, ram_free_mb, gpu_name = _hw_numbers(hw)
    if (model.get("category") or category(model)) in CPU_CATEGORIES:
        return cpu_compatibility(model, hw)
    need = need_bytes(model, ctx)
    result = {"need_gb": None, "vram_gb": 0.0, "ram_gb": 0.0, "vram_total_gb": vram_mb / 1024,
              "ram_total_gb": ram_mb / 1024, "gpu_share": 0.0, "gpu": gpu_name}
    if need is None or (vram_mb == 0 and ram_mb == 0):
        return _verdict("unknown", result)
    need_mb = need / 2**20
    result["need_gb"] = need_mb / 1024
    usable_vram = vram_mb * 0.95
    usable_ram = max(ram_free_mb, ram_mb * 0.5) * 0.8
    if vram_mb >= 3000:
        on_gpu = min(need_mb, usable_vram)
        spill = need_mb - on_gpu
        result.update(vram_gb=on_gpu / 1024, ram_gb=spill / 1024, gpu_share=on_gpu / need_mb)
        if spill <= 0:
            tier = "recommended" if recommended else "full"
        elif spill > usable_ram:
            tier = "beyond"
        elif spill <= max(1536.0, need_mb * 0.2):
            tier = "ram"
        else:
            tier = "slow"
    else:                                               # no usable GPU: everything runs from RAM
        result.update(ram_gb=need_mb / 1024)
        if need_mb > usable_ram:
            tier = "beyond"
        elif need_mb <= 6144 and need_mb <= usable_ram * 0.6:
            tier = "ram"
        else:
            tier = "slow"
    return _verdict(tier, result)


def cpu_compatibility(model: dict, hw) -> dict:
    """Voice models run in the CPU worker: only system RAM matters (the GPU stays with the core)."""
    vram_mb, ram_mb, ram_free_mb, gpu_name = _hw_numbers(hw)
    size = model.get("size") or model.get("file_size")
    result = {"need_gb": None, "vram_gb": 0.0, "ram_gb": 0.0, "vram_total_gb": vram_mb / 1024,
              "ram_total_gb": ram_mb / 1024, "gpu_share": 0.0, "gpu": gpu_name}
    if not size or not ram_mb:
        out = _verdict("unknown", result)
        out["why"] = "Runs on the CPU in system RAM; the size is not known yet."
        return out
    need_mb = int(size) * 1.3 / 2**20
    result.update(need_gb=need_mb / 1024, ram_gb=need_mb / 1024)
    usable = max(ram_free_mb, ram_mb * 0.5) * 0.8
    tier = "full" if need_mb <= usable * 0.5 else "ram" if need_mb <= usable else "beyond"
    out = _verdict(tier, result)
    if tier == "full":
        out["why"] = "Runs on the CPU in system RAM; the GPU stays free for the reasoning model."
    return out


def _verdict(tier: str, result: dict) -> dict:
    label, color, why = TIERS[tier]
    result.update(tier=tier, label=label, color=color, why=why)
    return result


def estimate_speed(model: dict, hw, ctx: int = CONTEXT) -> Optional[float]:
    """Estimated generation speed (tokens/s) from memory bandwidth, or None when the GPU is not
    known. Every generated token reads the weights once: time = GPU part / GPU bandwidth + spilled
    part / RAM bandwidth."""
    w = weights_bytes(model)
    if not w:
        return None
    verdict = model_compatibility(model, hw, ctx)
    if verdict["tier"] in ("beyond", "unknown"):
        return None
    return speed_at(model, verdict["gpu"], verdict["gpu_share"])


def speed_at(model: dict, gpu: str, share: float) -> Optional[float]:
    """The same with a given share of the model on the graphics card (0..1), whatever would fit."""
    w, bw = weights_bytes(model), gpu_bandwidth(gpu)
    if not w or (share > 0 and bw is None):
        return None
    gb = w / 1e9
    seconds = (gb * share) / ((bw or 1.0) * EFFICIENCY) + (gb * (1 - share)) / (SYSTEM_RAM_GBS * EFFICIENCY)
    return round(1.0 / seconds, 1) if seconds > 0 else None


def category(model: dict) -> str:
    """Functional category from metadata and the name (Conversational when nothing says otherwise)."""
    name = " ".join(str(model.get(k) or "") for k in ("id", "repo_id", "filename", "name")).lower()
    arch = str(model.get("architecture") or "").lower()
    pipeline = str(model.get("pipeline_tag") or "")
    if pipeline in ("automatic-speech-recognition", "text-to-speech", "text-to-audio") or \
            re.search(r"whisper|kokoro|piper|(?<![a-z])tts(?![a-z])|parakeet|moonshine", name):
        return "voice"
    if re.search(r"laya", name):
        return "decision"
    if pipeline == "text-to-image" or re.search(r"\b(flux|sdxl|stable-diffusion|sd3)\b", name):
        return "image"
    if re.search(r"coder|codestral|starcoder|codegemma|deepseek-coder|code-?llama", name):
        return "coder"
    if pipeline == "image-text-to-text" or arch.endswith("vl") or "vl" in arch.split("_") or \
            re.search(r"(?<![a-z])(vl|vision|llava|omni)(?![a-z])", name):
        return "multimodal"
    if re.search(r"hermes|agent|tool|function", name):
        return "agentic"
    return "conversational"


_NOISE = re.compile(r"(abliterated|uncensored|heretic|huihui|gguf|instruct|-it\b|chat|i1|imatrix|"
                    r"q\d[\w]*|iq\d[\w]*|f16|bf16|\.gguf)", re.I)


def family_of(model: dict) -> str:
    """A loose family key ("qwen3-14b") so a model and its abliterated variant can be paired."""
    name = str(model.get("filename") or model.get("repo_id") or model.get("id") or "").split("/")[-1].lower()
    name = _NOISE.sub("", name)
    name = re.sub(r"[^a-z0-9.]+", "-", name).strip("-.")
    m = re.search(r"([a-z]+[\d.]*)-?.*?(\d+(?:\.\d+)?b)\b", name)
    return f"{m.group(1)}-{m.group(2)}" if m else name


def is_abliterated(model: dict) -> bool:
    name = " ".join(str(model.get(k) or "") for k in ("repo_id", "filename", "id")).lower()
    return bool(re.search(r"abliterat|uncensored|heretic", name))


def abliterated_pair(model: dict, entries: Iterable[dict]) -> Optional[dict]:
    """The installed counterpart: the abliterated variant of a standard model, or the standard
    model of an abliterated one (same family). None when no such file is installed."""
    fam = family_of(model)
    want = not is_abliterated(model)
    for e in entries:
        if e.get("key") != model.get("key") and not e.get("missing") and is_abliterated(e) == want \
                and family_of(e) == fam:
            return e
    return None


def measured(records: list, key: str) -> Optional[dict]:
    """The stored record for a model key from a config list (``models.bench`` / ``models.speed``)."""
    return next((r for r in records or [] if isinstance(r, dict) and r.get("key") == key), None)


def upsert(records: list, record: dict) -> list:
    out = [r for r in records or [] if isinstance(r, dict) and r.get("key") != record.get("key")]
    out.append(record)
    return out[-100:]
