"""Compatibility and memory-fit assessment for GGUF chat models.

Compatibility is judged from *metadata* (GGUF architecture, chat template,
pipeline) against the bundled runtime, never from the repository name. Only
loading the model proves it works; these are pre-flight hints.

``SUPPORTED_ARCHITECTURES`` is the ``general.architecture`` list compiled
into the bundled llama.cpp build b12977 (``src/llama-arch.cpp``, MIT
licence, pinned in docs/UPSTREAMS.md). Update it together with the runtime.
"""
from __future__ import annotations

import re
from typing import Optional

LLAMA_CPP_BUILD = "b12977"

SUPPORTED_ARCHITECTURES = frozenset("""
clip llama llama4 deci falcon grok gpt2 gptj gptneox mpt baichuan starcoder refact bert modern-bert
nomic-bert nomic-bert-moe neo-bert jina-bert-v2 jina-bert-v3 eurobert bloom stablelm qwen qwen2 qwen2moe
qwen2vl sensenova_u1 qwen3 flint qwen3moe clover_moe qwen3next qwen3vl qwen3vlmoe qwen35 qwen35moe clef
clef-omni vllm-decision2 qwen4exp phi2 phi3 phimoe plamo plamo2 plamo3 codeshell orion internlm2 minicpm
minicpm3 gemma gemma2 gemma3 gemma3n gemma4 gemma4-assistant gemma-embedding gemma-embedding2 starcoder2
mamba mamba2 maple jamba falcon-h1 xverse command-r cohere2 cohere2moe dbrx olmo olmo2 olmoe muse-glimmer
muse-spark openelm arctic deepseek deepseek2 deepseek2-ocr deepseek32 deepseek4 deepseek41 xing4_0 chatglm
glm4 glm4moe glm-dsa bitnet t5 t5encoder jais jais2 nemotron nemotron_h nemotron_h_moe metis16 exaone
exaone4 exaone-moe rwkv6 rwkv6qwen2 rwkv7 arwkv7 granite granitemoe granitehybrid graniteswitch granite_swa
chameleon wavtokenizer-dec plm bailingmoe bailingmoe2 bailingmoe3 dots1 dots3note arcee afmoe minicpm5_moe
laguna ernie4_5 ernie4_5-moe hunyuan-moe hunyuan-dense hunyuan_vl hy_v3 hy_v4 hy_v4_flash smollm3 gpt-oss
lfm2 lfm2moe lfm3 zaya1 dream smallthinker llada llada-moe seed_oss grovemoe apertus minimax-01 hrm_text
limite minimax-m2 minimax-m3 cogvlm rnd1 pangu-embedded mistral3 eagle3 dflash mistral4 mistral-large4
paddleocr mimo2 step35 spark2_5 llama-embed maincoder maion-coder kimi-linear kimi-k3 kimi-k31 raon1
glm5-next talkie mellum nanbeige qwen3tts pockettts moshi zonos3 kokoro tiny-voca k2-horizon beam ergo
kolibri1 ricursive inkling2 inkling2_loop domynedge
""".split())

#: Architectures that load in llama.cpp but are not chat/instruct generators.
NON_CHAT_ARCHITECTURES = frozenset("""
clip bert modern-bert nomic-bert nomic-bert-moe neo-bert jina-bert-v2 jina-bert-v3 eurobert t5encoder
wavtokenizer-dec gemma-embedding gemma-embedding2 llama-embed pangu-embedded qwen3tts pockettts moshi
zonos3 kokoro tiny-voca eagle3 dflash deepseek2-ocr paddleocr
""".split())

#: Helpers that guess a bigger model's next words to make it faster. They cannot run alone: llama-server ends at once.
DRAFT_ARCHITECTURES = frozenset({"dflash", "eagle3"})

#: Builds that turn a text into numbers, near each other when the meanings are: for searching (past/meaning.py).
SEARCH_ARCHITECTURES = frozenset("""
bert modern-bert nomic-bert nomic-bert-moe neo-bert jina-bert-v2 jina-bert-v3 eurobert gemma-embedding gemma-embedding2 llama-embed
""".split())
_SEARCH_NAME = re.compile(r"embed(?!ded)|minilm|(?<![a-z])(?:bge|gte|e5)(?![a-z])", re.I)
_SORTER_NAME = re.compile(r"rerank", re.I)            # puts found texts in order, and gives no numbers to search with

NON_CHAT_PIPELINES = frozenset({
    "feature-extraction", "sentence-similarity", "text-to-speech", "automatic-speech-recognition",
    "text-to-image", "image-classification", "fill-mask", "token-classification", "text-ranking",
})

OK, WARN, BAD, UNKNOWN = "ok", "warn", "bad", "unknown"


def assess(architecture: str, has_chat_template: Optional[bool], pipeline_tag: str = "") -> tuple[str, str]:
    """Return ``(level, explanation)`` for chat use with the bundled runtime."""
    arch = (architecture or "").strip().lower()
    if pipeline_tag in NON_CHAT_PIPELINES:
        return BAD, f"Published as a {pipeline_tag} model, not a chat model."
    if not arch:
        return UNKNOWN, "The hub reports no GGUF architecture; loading is the only test."
    if arch not in SUPPORTED_ARCHITECTURES:
        return BAD, f"Architecture '{arch}' is not supported by the bundled llama.cpp ({LLAMA_CPP_BUILD})."
    if arch in DRAFT_ARCHITECTURES:
        return BAD, ("This file is a helper that makes a bigger model faster (a draft model). It cannot answer on its "
                     "own, so Arnold does not load it as a model.")
    if arch in NON_CHAT_ARCHITECTURES:
        return BAD, f"'{arch}' is an embedding/encoder/audio architecture, not a chat model."
    if has_chat_template is False:
        return WARN, (f"'{arch}' is supported, but the file has no chat template; "
                      "replies may be malformed (base model rather than instruct?).")
    if pipeline_tag == "image-text-to-text":
        return WARN, f"'{arch}' is a vision-language model; Arnold uses it for text only."
    return OK, f"'{arch}' is supported by the bundled llama.cpp ({LLAMA_CPP_BUILD})."


def searches(entry: dict) -> bool:
    """A search model. Some are built like a chat model ("Qwen3-Embedding") and only their name tells."""
    name = str(entry.get("filename") or entry.get("name") or "")
    return not _SORTER_NAME.search(name) and (str(entry.get("architecture") or "").strip().lower() in SEARCH_ARCHITECTURES or bool(_SEARCH_NAME.search(name)))


def runs_alone(entry: dict) -> bool:
    """A file of the library that can be the reasoning model at all."""
    return str(entry.get("architecture") or "").strip().lower() not in DRAFT_ARCHITECTURES and not searches(entry)


def kv_cache_bytes(n_layers: Optional[int], n_ctx: int, n_kv_heads: Optional[int],
                   head_dim_k: Optional[int], head_dim_v: Optional[int] = None, bytes_per: int = 2) -> Optional[int]:
    """f16 KV-cache size for a standard transformer (an estimate for hybrid/SSM models)."""
    if not (n_layers and n_kv_heads and head_dim_k):
        return None
    return int(n_layers * n_ctx * n_kv_heads * (head_dim_k + (head_dim_v or head_dim_k)) * bytes_per)


def estimate_fit(file_bytes: Optional[int], ctx_size: int, vram_free_mb: Optional[int],
                 ram_free_mb: Optional[int], kv_bytes: Optional[int] = None) -> dict:
    """Rough runtime-memory estimate. File size ≠ parameter count ≠ memory use.

    memory ≈ weights (file size) + KV cache (context) + compute buffers.
    Without exact layer data, the KV cache is approximated as 6% of the
    weights per 8k tokens of context, plus ~0.5 GB of buffers.
    """
    if not file_bytes:
        return {"level": UNKNOWN, "estimate_mb": None, "text": "Size unknown"}
    if kv_bytes is None:
        kv_bytes = int(file_bytes * 0.06 * max(1.0, ctx_size / 8192))
    total = file_bytes + kv_bytes + 512 * 2**20
    total_mb = total // 2**20
    if vram_free_mb and total_mb <= vram_free_mb * 0.95:
        level, text = OK, f"≈{total_mb / 1024:.1f} GB · fits in GPU memory"
    elif vram_free_mb and ram_free_mb and total_mb <= vram_free_mb + ram_free_mb * 0.8:
        level, text = WARN, f"≈{total_mb / 1024:.1f} GB · partial GPU offload (slower)"
    elif not vram_free_mb and ram_free_mb and total_mb <= ram_free_mb * 0.8:
        level, text = WARN, f"≈{total_mb / 1024:.1f} GB · CPU only (slow)"
    elif ram_free_mb is None and vram_free_mb is None:
        level, text = UNKNOWN, f"≈{total_mb / 1024:.1f} GB"
    else:
        level, text = BAD, f"≈{total_mb / 1024:.1f} GB · likely too large for this machine"
    return {"level": level, "estimate_mb": total_mb, "text": text}
