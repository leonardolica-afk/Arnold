"""Write a GGUF model of random weights: a load and protocol tester for llama-server, never a real model.

    .venv\\Scripts\\python.exe -I scripts\\synthetic_model.py <file.gguf> [--mb 4000]

It writes nonsense at the speed of a real model of its size and never ends its thinking by itself (the tokens that
would end it have no weight), so two things can be measured without a real model run: how smooth the computer stays
while a model works, and whether the thinking limit and "Answer now" stop a model that thinks forever.
Nothing here comes from a model file: the vocabulary is the 256 bytes and five markers, the weights are random.
"""
from __future__ import annotations

import argparse
import random
import struct
from pathlib import Path

STRING, ARRAY, U32, F32, BOOL, I32 = 8, 9, 4, 6, 7, 5
T_F32, T_Q4_0 = 0, 2
ALIGN = 32
MARKERS = ("<|endoftext|>", "<|im_start|>", "<|im_end|>", "<think>", "</think>")
TEMPLATE = ("{%- for m in messages %}{{- '<|im_start|>' + m.role + '\\n' }}"
            "{%- if m.role == 'assistant' and m.reasoning_content is defined and m.reasoning_content %}"
            "{{- '<think>\\n' + m.reasoning_content + '\\n</think>\\n\\n' }}{%- endif %}"
            "{{- m.content + '<|im_end|>' + '\\n' }}{%- endfor %}"
            "{%- if add_generation_prompt %}{{- '<|im_start|>assistant\\n' }}"
            "{%- if enable_thinking is defined and enable_thinking is false %}{{- '<think>\\n\\n</think>\\n\\n' }}"
            "{%- else %}{{- '<think>\\n' }}{%- endif %}{%- endif %}")


def _s(text: str) -> bytes:
    raw = text.encode("utf-8")
    return struct.pack("<Q", len(raw)) + raw


def _byte_tokens() -> list[str]:
    """GPT-2's printable names for the 256 bytes."""
    keep = [*range(33, 127), *range(161, 173), *range(174, 256)]
    names, extra = {b: chr(b) for b in keep}, 0
    for b in range(256):
        if b not in names:
            names[b] = chr(256 + extra)
            extra += 1
    return [names[b] for b in range(256)]


def write(path: Path, megabytes: int = 64, embd: int = 0, seed: int = 7) -> dict:
    """A llama-architecture model of about ``megabytes`` MB; returns its shape."""
    embd = embd or (4096 if megabytes >= 1000 else 1024 if megabytes >= 200 else 256)
    heads, ff = max(4, embd // 128), embd * 7 // 2
    kv_dim = embd // 4
    row = lambda cols, rows: cols * rows // 32 * 18                     # noqa: E731 - bytes of a Q4_0 tensor
    layer = row(embd, embd) * 2 + row(embd, kv_dim) * 2 + row(embd, ff) * 2 + row(ff, embd) + embd * 4 * 2
    layers = max(2, round(megabytes * 1024 * 1024 / layer))
    tokens = _byte_tokens() + list(MARKERS)
    n = len(tokens)
    rng = random.Random(seed)
    # blocks of 32 weights: a half-float scale (about 0.01) and 16 random bytes
    noise = b"".join(struct.pack("<e", 0.006 + 0.008 * rng.random()) + rng.randbytes(16) for _ in range(58254))
    tensors = [("token_embd.weight", (embd, n), T_Q4_0), ("output_norm.weight", (embd,), T_F32),
               ("output.weight", (embd, n), T_Q4_0)]
    for i in range(layers):
        b = f"blk.{i}."
        tensors += [(b + "attn_norm.weight", (embd,), T_F32), (b + "attn_q.weight", (embd, embd), T_Q4_0),
                    (b + "attn_k.weight", (embd, kv_dim), T_Q4_0), (b + "attn_v.weight", (embd, kv_dim), T_Q4_0),
                    (b + "attn_output.weight", (embd, embd), T_Q4_0), (b + "ffn_norm.weight", (embd,), T_F32),
                    (b + "ffn_gate.weight", (embd, ff), T_Q4_0), (b + "ffn_down.weight", (ff, embd), T_Q4_0),
                    (b + "ffn_up.weight", (embd, ff), T_Q4_0)]
    strings = lambda items: struct.pack("<IQ", STRING, len(items)) + b"".join(_s(t) for t in items)   # noqa: E731
    kinds = [1] * 256 + [3] * len(MARKERS)
    kv = [("general.architecture", STRING, _s("llama")), ("general.name", STRING, _s("Synthetic load tester (random weights)")),
          ("general.file_type", U32, struct.pack("<I", 2)), ("llama.context_length", U32, struct.pack("<I", 32768)),
          ("llama.block_count", U32, struct.pack("<I", layers)), ("llama.embedding_length", U32, struct.pack("<I", embd)),
          ("llama.feed_forward_length", U32, struct.pack("<I", ff)), ("llama.attention.head_count", U32, struct.pack("<I", heads)),
          ("llama.attention.head_count_kv", U32, struct.pack("<I", heads // 4)),
          ("llama.attention.layer_norm_rms_epsilon", F32, struct.pack("<f", 1e-5)),
          ("llama.rope.dimension_count", U32, struct.pack("<I", embd // heads)),
          ("tokenizer.ggml.model", STRING, _s("gpt2")), ("tokenizer.ggml.pre", STRING, _s("default")),
          ("tokenizer.ggml.tokens", ARRAY, strings(tokens)),
          ("tokenizer.ggml.token_type", ARRAY, struct.pack("<IQ", I32, n) + struct.pack(f"<{n}i", *kinds)),
          ("tokenizer.ggml.merges", ARRAY, strings(["a b"])),
          ("tokenizer.ggml.eos_token_id", U32, struct.pack("<I", 258)), ("tokenizer.ggml.padding_token_id", U32, struct.pack("<I", 256)),
          ("tokenizer.ggml.add_bos_token", BOOL, b"\0"), ("tokenizer.chat_template", STRING, _s(TEMPLATE))]
    size = lambda dims, t: dims[0] * 4 if t == T_F32 else row(*dims)      # noqa: E731
    head = bytearray(b"GGUF" + struct.pack("<IQQ", 3, len(tensors), len(kv)))
    for key, kind, value in kv:
        head += _s(key) + struct.pack("<I", kind) + value
    offset = 0
    for name, dims, t in tensors:
        head += _s(name) + struct.pack("<I", len(dims)) + b"".join(struct.pack("<Q", d) for d in dims) + struct.pack("<IQ", t, offset)
        offset += (size(dims, t) + ALIGN - 1) // ALIGN * ALIGN
    head += b"\0" * (-len(head) % ALIGN)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as out:
        out.write(head)
        for name, dims, t in tensors:
            want = size(dims, t)
            if t == T_F32:
                out.write(struct.pack("<f", 1.0) * dims[0])
            else:
                live = want if name != "output.weight" else row(embd, 256)          # the markers get no weight
                left = live
                while left > 0:
                    out.write(noise[:left])
                    left -= len(noise)
                out.write(b"\0" * (want - live))
            out.write(b"\0" * (-want % ALIGN))
    return {"layers": layers, "embedding": embd, "vocabulary": n, "bytes": path.stat().st_size}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file", type=Path)
    ap.add_argument("--mb", type=int, default=64)
    args = ap.parse_args()
    print(write(args.file, args.mb))
