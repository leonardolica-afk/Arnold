"""Minimal, dependency-free GGUF header reader.

Reads the key/value metadata and tensor table of a local ``.gguf`` file
without loading any weights. Used to validate downloads ("is this really a
GGUF model?"), to register files found in the Hugging Face cache, and to get
exact architecture/context/KV-cache numbers for memory estimates.

Format reference: ggml ``docs/gguf.md`` (GGUF v2/v3, little endian).
"""
from __future__ import annotations

import struct
from pathlib import Path
from typing import Any, BinaryIO, Optional

GGUF_MAGIC = b"GGUF"

# value types
_U8, _I8, _U16, _I16, _U32, _I32, _F32, _BOOL, _STR, _ARR, _U64, _I64, _F64 = range(13)
_SCALAR = {_U8: "<B", _I8: "<b", _U16: "<H", _I16: "<h", _U32: "<I", _I32: "<i", _F32: "<f",
           _BOOL: "<?", _U64: "<Q", _I64: "<q", _F64: "<d"}

FILE_TYPES = {
    0: "F32", 1: "F16", 2: "Q4_0", 3: "Q4_1", 7: "Q8_0", 8: "Q5_0", 9: "Q5_1", 10: "Q2_K", 11: "Q3_K_S",
    12: "Q3_K_M", 13: "Q3_K_L", 14: "Q4_K_S", 15: "Q4_K_M", 16: "Q5_K_S", 17: "Q5_K_M", 18: "Q6_K",
    19: "IQ2_XXS", 20: "IQ2_XS", 21: "Q2_K_S", 22: "IQ3_XS", 23: "IQ3_XXS", 24: "IQ1_S", 25: "IQ4_NL",
    26: "IQ3_S", 27: "IQ3_M", 28: "IQ2_S", 29: "IQ2_M", 30: "IQ4_XS", 31: "IQ1_M", 32: "BF16",
    36: "TQ1_0", 37: "TQ2_0", 38: "MXFP4_MOE", 39: "NVFP4", 40: "Q1_0", 41: "Q2_0", 42: "F8_E4M3",
}

MAX_STRING = 64 * 2**20      # a chat template is a few KiB; refuse absurd lengths
MAX_KV = 100_000
MAX_TENSORS = 1_000_000


class GGUFError(ValueError):
    pass


class _Reader:
    def __init__(self, handle: BinaryIO) -> None:
        self.h = handle

    def read(self, n: int) -> bytes:
        data = self.h.read(n)
        if len(data) != n:
            raise GGUFError("unexpected end of file in GGUF header")
        return data

    def scalar(self, vtype: int) -> Any:
        fmt = _SCALAR[vtype]
        return struct.unpack(fmt, self.read(struct.calcsize(fmt)))[0]

    def string(self, keep: bool = True) -> Optional[str]:
        length = self.scalar(_U64)
        if length > MAX_STRING:
            raise GGUFError("string too long")
        if not keep:
            self.h.seek(length, 1)
            return None
        return self.read(length).decode("utf-8", "replace")

    def value(self, vtype: int, keep: bool) -> Any:
        if vtype in _SCALAR:
            return self.scalar(vtype)
        if vtype == _STR:
            return self.string(keep)
        if vtype == _ARR:
            itype = self.scalar(_U32)
            count = self.scalar(_U64)
            if itype in _SCALAR:
                size = struct.calcsize(_SCALAR[itype])
                if keep and count <= 64:
                    return [self.scalar(itype) for _ in range(count)]
                self.h.seek(size * count, 1)
                return {"array_of": itype, "count": count}
            if itype == _STR:
                for _ in range(count):
                    self.string(keep=False)
                return {"array_of": itype, "count": count}
            if itype == _ARR:
                for _ in range(count):
                    self.value(_ARR, keep=False)
                return {"array_of": itype, "count": count}
            raise GGUFError(f"unknown array type {itype}")
        raise GGUFError(f"unknown value type {vtype}")


def read_header(path: Path, with_tensors: bool = True) -> dict:
    """Return ``{"version", "metadata": {...}, "tensor_count", "parameters"}``."""
    with open(path, "rb") as raw:
        reader = _Reader(raw)
        if reader.read(4) != GGUF_MAGIC:
            raise GGUFError("not a GGUF file (bad magic)")
        version = reader.scalar(_U32)
        if version not in (2, 3):
            raise GGUFError(f"unsupported GGUF version {version}")
        n_tensors = reader.scalar(_U64)
        n_kv = reader.scalar(_U64)
        if n_kv > MAX_KV or n_tensors > MAX_TENSORS:
            raise GGUFError("implausible GGUF header counts")
        meta: dict[str, Any] = {}
        for _ in range(n_kv):
            key = reader.string() or ""
            vtype = reader.scalar(_U32)
            keep = not key.startswith("tokenizer.ggml.") or key in ("tokenizer.ggml.model",
                                                                      "tokenizer.ggml.pre")
            meta[key] = reader.value(vtype, keep)
        params = None
        if with_tensors:
            params = 0
            for _ in range(n_tensors):
                reader.string(keep=False)
                n_dims = reader.scalar(_U32)
                if n_dims > 8:
                    raise GGUFError("implausible tensor rank")
                count = 1
                for _ in range(n_dims):
                    count *= reader.scalar(_U64)
                reader.scalar(_U32)  # type
                reader.scalar(_U64)  # offset
                params += count
    return {"version": version, "metadata": meta, "tensor_count": n_tensors, "parameters": params}


def summarize(path: Path) -> dict:
    """The fields Arnold needs, with exact numbers where the file has them."""
    header = read_header(path)
    meta = header["metadata"]
    arch = str(meta.get("general.architecture") or "")

    def arch_int(suffix: str) -> Optional[int]:
        value = meta.get(f"{arch}.{suffix}")
        if isinstance(value, list):  # per-layer arrays (e.g. hybrid models)
            ints = [v for v in value if isinstance(v, int)]
            return max(ints) if ints else None
        return value if isinstance(value, int) else None

    embd = arch_int("embedding_length")
    heads = arch_int("attention.head_count")
    head_dim_k = arch_int("attention.key_length") or ((embd // heads) if embd and heads else None)
    head_dim_v = arch_int("attention.value_length") or head_dim_k
    file_type = meta.get("general.file_type")
    template = meta.get("tokenizer.chat_template")
    return {
        "architecture": arch,
        "name": str(meta.get("general.name") or meta.get("general.basename") or ""),
        "size_label": str(meta.get("general.size_label") or ""),
        "license": str(meta.get("general.license") or ""),
        "file_type": FILE_TYPES.get(file_type, str(file_type) if file_type is not None else ""),
        "parameters": header["parameters"],
        "context_length": arch_int("context_length"),
        "n_layers": arch_int("block_count"),
        "n_heads": heads,
        "n_kv_heads": arch_int("attention.head_count_kv") or heads,
        "head_dim_k": head_dim_k,
        "head_dim_v": head_dim_v,
        "has_chat_template": isinstance(template, str) and bool(template.strip()),
        "split_count": meta.get("split.count") if isinstance(meta.get("split.count"), int) else None,
        "gguf_version": header["version"],
    }


def template_thinks(path) -> bool:
    """Does the model's chat template let it think before answering (``<think>`` / ``enable_thinking``)?

    Reads only the metadata. A file that cannot be read counts as "no" (the caller then gives no
    extra token room, which is the behaviour before this check existed). A ``<think>`` that only re-shows an
    earlier reply's reasoning (Qwen3-4B-Instruct-2507) does not count: the generation prompt must open one."""
    try:
        template = read_header(Path(path), with_tensors=False)["metadata"].get("tokenizer.chat_template")
    except (OSError, GGUFError, struct.error, UnicodeDecodeError):
        return False
    if not isinstance(template, str):
        return False
    if "enable_thinking" in template or "reasoning_effort" in template:
        return True                 # Qwen3, Qwen3.8; Muse Glimmer 1.5 has only reasoning_effort (and always thinks)
    at = template.rfind("add_generation_prompt")
    return at >= 0 and "<think>" in template[at:]


def looks_like_gguf(path: Path) -> bool:
    try:
        with open(path, "rb") as handle:
            return handle.read(4) == GGUF_MAGIC
    except OSError:
        return False
