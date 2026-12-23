"""Pure helpers for Hugging Face model discovery (no I/O, fully unit-tested).

The network work happens in ``hub_cli.py`` (a helper process) so that a slow
or hanging request can never freeze the window; this module only shapes and
classifies data. Public repositories only: account credentials cached on the
machine are never used.

Error kinds reported to the UI
    invalid      the repository id/query is malformed
    not_found    no such public repository / revision / file
    restricted   gated, private or disabled repository (needs an account)
    offline      huggingface.co could not be reached (network failure)
    timeout      the operation did not finish in time
    storage      not enough disk space, or the cache is not writable
    integrity    the downloaded bytes do not match the published size/hash
    incompatible the file is not a loadable single-file GGUF model
    cancelled    stopped by the user
    internal     anything unexpected, reported rather than swallowed
"""
from __future__ import annotations

import re
from typing import Any, Iterable, Optional, Sequence

KIND_INVALID = "invalid"
KIND_NOT_FOUND = "not_found"
KIND_RESTRICTED = "restricted"
KIND_OFFLINE = "offline"
KIND_TIMEOUT = "timeout"
KIND_STORAGE = "storage"
KIND_INTEGRITY = "integrity"
KIND_INCOMPATIBLE = "incompatible"
KIND_CANCELLED = "cancelled"
KIND_INTERNAL = "internal"
KIND_UNSUPPORTED = "unsupported"  # kept for the legacy listing payload
ALL_KINDS = (KIND_INVALID, KIND_NOT_FOUND, KIND_RESTRICTED, KIND_OFFLINE, KIND_TIMEOUT, KIND_STORAGE,
             KIND_INTEGRITY, KIND_INCOMPATIBLE, KIND_CANCELLED, KIND_INTERNAL, KIND_UNSUPPORTED)

DEFAULT_REVISION = "main"

#: Files below this size are placeholders/shards, not a loadable model.
MIN_GGUF_BYTES = 1024 * 1024

CANDIDATE_DISCLAIMER = (
    "Listed files are candidates only. A .gguf file may still fail to load "
    "on this machine; only loading it proves compatibility."
)

# Quantization labels as they appear in GGUF file names, most specific first.
_QUANT_RE = re.compile(
    r"(?i)(?:^|[-_.])((?:UD-)?(?:IQ[1-4]_(?:XXS|XS|NL|S|M)|Q[2-8]_K_(?:XL|L|M|S)|Q[2-8]_K|"
    r"Q[4-8]_[01]|TQ[12]_0|MXFP4(?:_MOE)?|NVFP4|BF16|F16|FP16|F32))(?=[-_.]|$)"
)

#: Approximate bits per weight, used only to order quantizations and to
#: explain the size/quality trade-off. File sizes always come from the hub.
QUANT_BITS = {
    "IQ1_S": 1.6, "IQ1_M": 1.8, "IQ2_XXS": 2.1, "IQ2_XS": 2.3, "IQ2_S": 2.5, "IQ2_M": 2.7,
    "Q2_K": 2.6, "Q2_K_S": 2.6, "Q2_K_L": 2.8, "Q2_K_XL": 2.9, "IQ3_XXS": 3.1, "IQ3_XS": 3.3, "IQ3_S": 3.4,
    "IQ3_M": 3.7, "Q3_K_S": 3.5, "Q3_K_M": 3.9, "Q3_K_L": 4.3, "Q3_K_XL": 4.3, "IQ4_XS": 4.3,
    "IQ4_NL": 4.5, "Q4_0": 4.5, "Q4_1": 5.0, "Q4_K_S": 4.6, "Q4_K_M": 4.9, "Q4_K_L": 5.1, "Q4_K_XL": 5.1,
    "Q5_0": 5.5, "Q5_1": 6.0, "Q5_K_S": 5.5, "Q5_K_M": 5.7, "Q5_K_L": 5.9, "Q5_K_XL": 5.9,
    "Q6_K": 6.6, "Q6_K_L": 6.8, "Q6_K_XL": 6.8, "Q8_0": 8.5, "Q8_K_XL": 8.7, "MXFP4": 4.25,
    "MXFP4_MOE": 4.25, "NVFP4": 4.5, "TQ1_0": 1.7, "TQ2_0": 2.1, "BF16": 16.0, "F16": 16.0, "FP16": 16.0,
    "F32": 32.0,
}

RECOMMENDED_QUANTS = ("Q4_K_M", "Q4_K_S", "Q5_K_M", "IQ4_XS", "Q4_0")


# ----------------------------------------------------------------------
# Small validators / formatters
# ----------------------------------------------------------------------
def validate_repo_id(text: str) -> tuple[Optional[str], Optional[str]]:
    """Return ``(normalised, error_kind)``; exactly one is ``None``."""
    repo_id = (text or "").strip().strip("/")
    if not repo_id or repo_id.lower().startswith(("http://", "https://")):
        return None, KIND_INVALID
    parts = repo_id.split("/")
    if len(parts) != 2 or not all(parts) or any(" " in part for part in parts):
        return None, KIND_INVALID
    if not all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", part) for part in parts):
        return None, KIND_INVALID
    return repo_id, None


def is_gguf_name(name: str) -> bool:
    return bool(name) and name.lower().endswith(".gguf")


_SPLIT_RE = re.compile(r"(?i)-(\d{3,5})-of-(\d{3,5})\.gguf$")


def is_split_part(name: str) -> bool:
    """True for a shard of a split model, e.g. ``model-00002-of-00005.gguf``."""
    base = name.rsplit("/", 1)[-1]
    if _SPLIT_RE.search(base):
        return True
    stem = base.lower()[: -len(".gguf")] if base.lower().endswith(".gguf") else ""
    return bool(stem) and "-of-" in stem and any(ch.isdigit() for ch in stem)


def is_auxiliary_gguf(name: str) -> bool:
    """Projectors, imatrix data and similar files that are not chat models."""
    base = name.rsplit("/", 1)[-1].lower()
    return base.startswith("mmproj") or "imatrix" in base or base.startswith("ggml-vocab")


def parse_quant(name: str) -> str:
    base = name.rsplit("/", 1)[-1]
    stem = base[:-5] if base.lower().endswith(".gguf") else base
    found = _QUANT_RE.findall(stem)
    if not found:
        return ""
    label = found[-1].upper()
    return "FP16" if label == "FP16" else label


def quant_bits(label: str) -> Optional[float]:
    if not label:
        return None
    return QUANT_BITS.get(label.upper().removeprefix("UD-"))


def format_size(num_bytes: Optional[float]) -> str:
    if num_bytes is None or not isinstance(num_bytes, (int, float)) or num_bytes < 0:
        return "unknown"
    value = float(num_bytes)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{int(value)} B" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TiB"


def format_params(count: Optional[int]) -> str:
    """Parameter count (not file size, not memory) as e.g. ``4.0B``."""
    if not isinstance(count, (int, float)) or count <= 0:
        return "?"
    if count >= 1e9:
        return f"{count / 1e9:.1f}B"
    if count >= 1e6:
        return f"{count / 1e6:.0f}M"
    return f"{count / 1e3:.0f}K"


def format_count(value: Optional[int]) -> str:
    if not isinstance(value, int):
        return "-"
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if value >= 1_000:
        return f"{value / 1_000:.1f}k"
    return str(value)


# ----------------------------------------------------------------------
# Repository files
# ----------------------------------------------------------------------
def sibling_fields(sibling: Any) -> tuple[str, Optional[int], Optional[str]]:
    """``(path, size, sha256)`` from a ``RepoSibling``/``RepoFile``/dict."""
    if isinstance(sibling, dict):
        name = sibling.get("rfilename") or sibling.get("path") or ""
        size = sibling.get("size")
        lfs = sibling.get("lfs") or {}
        sha = lfs.get("sha256") if isinstance(lfs, dict) else None
    else:
        name = getattr(sibling, "rfilename", None) or getattr(sibling, "path", None) or ""
        size = getattr(sibling, "size", None)
        lfs = getattr(sibling, "lfs", None)
        sha = getattr(lfs, "sha256", None) if lfs is not None else None
        if sha is None and isinstance(lfs, dict):
            sha = lfs.get("sha256")
    if not isinstance(size, (int, float)) or isinstance(size, bool):
        size = None
    return str(name), (int(size) if size is not None else None), (str(sha) if sha else None)


def select_candidates(siblings: Iterable[Any]) -> tuple[list[dict], dict]:
    """Loadable single-file ``.gguf`` candidates plus counts of what was excluded."""
    candidates: list[dict] = []
    skipped = {"not_gguf": 0, "split_parts": 0, "too_small": 0, "size_unknown": 0, "auxiliary": 0}
    for sibling in siblings or []:
        path, size, sha = sibling_fields(sibling)
        if not path:
            continue
        if not is_gguf_name(path):
            skipped["not_gguf"] += 1
            continue
        if is_split_part(path):
            skipped["split_parts"] += 1
            continue
        if is_auxiliary_gguf(path):
            skipped["auxiliary"] += 1
            continue
        if size is None:
            skipped["size_unknown"] += 1
        elif size < MIN_GGUF_BYTES:
            skipped["too_small"] += 1
            continue
        quant = parse_quant(path)
        candidates.append({
            "path": path,
            "name": path.rsplit("/", 1)[-1],
            "size": size,
            "size_text": format_size(size),
            "sha256": sha,
            "quant": quant,
            "bits": quant_bits(quant),
            "recommended": quant.removeprefix("UD-") in RECOMMENDED_QUANTS[:1],
        })
    candidates.sort(key=lambda c: (c["size"] if c["size"] is not None else 1 << 62, c["path"].lower()))
    return candidates, skipped


def recommend_file(files: Sequence[dict], budget_bytes: Optional[int] = None) -> Optional[dict]:
    """Pick a sensible default quantization that fits ``budget_bytes``."""
    usable = [f for f in files if f.get("size")]
    if budget_bytes:
        usable = [f for f in usable if f["size"] <= budget_bytes] or []
    for label in RECOMMENDED_QUANTS:
        for f in usable:
            if f.get("quant", "").removeprefix("UD-") == label:
                return f
    return max(usable, key=lambda f: f["size"], default=None)


def build_listing(repo_id: str, siblings: Sequence[Any], revision: Optional[str] = None,
                  total_files: Optional[int] = None) -> dict:
    candidates, skipped = select_candidates(siblings)
    return {
        "ok": True,
        "repo_id": repo_id,
        "requested_revision": revision,
        "revision": revision or DEFAULT_REVISION,
        "files": candidates,
        "skipped": skipped,
        "total_files": total_files if total_files is not None else len(candidates),
        "disclaimer": CANDIDATE_DISCLAIMER,
    }


def build_error(repo_id: str, kind: str, message: str, detail: str = "") -> dict:
    return {"ok": False, "repo_id": repo_id, "error": message,
            "kind": kind if kind in ALL_KINDS else KIND_INTERNAL, "detail": detail}


# ----------------------------------------------------------------------
# Search results / repository details
# ----------------------------------------------------------------------
def _card_value(card: Any, key: str) -> Any:
    if card is None:
        return None
    if isinstance(card, dict):
        return card.get(key)
    getter = getattr(card, "get", None)
    return getter(key) if callable(getter) else getattr(card, key, None)


def _license_from(tags: Sequence[str], card: Any) -> str:
    value = _card_value(card, "license")
    if isinstance(value, str) and value:
        return value
    for tag in tags or []:
        if isinstance(tag, str) and tag.startswith("license:"):
            return tag.split(":", 1)[1]
    return ""


def _base_models(tags: Sequence[str], card: Any) -> list[str]:
    value = _card_value(card, "base_model")
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(v) for v in value if v]
    return [t.split(":", 1)[1] for t in tags or [] if isinstance(t, str) and t.startswith("base_model:")
            and t.count(":") == 1]


def summarize_model(model: Any) -> dict:
    """Shape a ``ModelInfo`` (from ``list_models``/``model_info``) for the UI."""
    get = (lambda k: model.get(k)) if isinstance(model, dict) else (lambda k: getattr(model, k, None))
    tags = [t for t in (get("tags") or []) if isinstance(t, str)]
    card = get("card_data") or get("cardData")
    gguf = get("gguf") or {}
    if not isinstance(gguf, dict):
        gguf = {}
    last = get("last_modified") or get("lastModified")
    gated = get("gated")
    return {
        "id": get("id") or "",
        "author": get("author") or (str(get("id") or "").split("/")[0]),
        "sha": get("sha") or "",
        "downloads": get("downloads") if isinstance(get("downloads"), int) else None,
        "likes": get("likes") if isinstance(get("likes"), int) else None,
        "last_modified": str(last)[:10] if last else "",
        "pipeline_tag": get("pipeline_tag") or "",
        "gated": bool(gated) and gated is not False,
        "license": _license_from(tags, card),
        "base_models": _base_models(tags, card),
        "architecture": gguf.get("architecture") or "",
        "params": gguf.get("total") if isinstance(gguf.get("total"), int) else None,
        "context_length": gguf.get("context_length") if isinstance(gguf.get("context_length"), int) else None,
        "has_chat_template": bool(gguf.get("chat_template")),
        "tags": [t for t in tags if not t.startswith(("arxiv:", "region:", "base_model:", "license:"))][:12],
    }


STT_FILES = ("model.bin", "config.json", "tokenizer.json")          # a faster-whisper (CTranslate2) model
STT_PATTERNS = ["model.bin", "config.json", "tokenizer.json", "vocabulary.*", "preprocessor_config.json"]
TTS_PATTERNS = ["onnx/model.onnx", "voices/*.bin", "config.json"]   # a Kokoro ONNX export


def voice_layout(siblings: list) -> Optional[dict]:
    """What Arnold's voice worker can load from a repository: speech recognition (faster-whisper /
    CTranslate2) or speech synthesis (Kokoro ONNX with voice files), with the files to fetch. None
    when the repository has neither layout (other formats need a different engine)."""
    import fnmatch

    def name_size(s):
        name = s.get("rfilename") if isinstance(s, dict) else getattr(s, "rfilename", "")
        size = s.get("size") if isinstance(s, dict) else getattr(s, "size", None)
        return str(name or ""), int(size or 0)

    files = [name_size(s) for s in siblings]
    names = {n for n, _ in files}
    if all(f in names for f in STT_FILES) and any(n.startswith("vocabulary.") for n in names):
        role, patterns = "stt", STT_PATTERNS
    elif "onnx/model.onnx" in names and any(fnmatch.fnmatch(n, "voices/*.bin") for n in names):
        role, patterns = "tts", TTS_PATTERNS
    else:
        return None
    size = sum(sz for n, sz in files if any(fnmatch.fnmatch(n, p) for p in patterns))
    return {"role": role, "patterns": list(patterns), "size": size}


def build_repo_details(info: Any) -> dict:
    summary = summarize_model(info)
    siblings = list(getattr(info, "siblings", None) or (info.get("siblings") if isinstance(info, dict) else []) or [])
    files, skipped = select_candidates(siblings)
    summary["voice"] = voice_layout(siblings)
    summary.update({
        "ok": True,
        "repo_id": summary["id"],
        "revision": summary["sha"],
        "files": files,
        "skipped": skipped,
        "total_files": len(siblings),
        "disclaimer": CANDIDATE_DISCLAIMER,
    })
    return summary
