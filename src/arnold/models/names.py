"""A model's name the way a person says it: "Huihui-Qwen3.8-27B-abliterated-Underdog-Saluki-Swift-1.5-IQ2.gguf" is Qwen3.8 27B.

What identifies a model at a glance is its family, its version and its size; how it was packed (the quantization) stands beside
it as a mark of its own. Who repacked it, how it was tuned and which conversion it is belong to the whole name, which every
place that shows the short one keeps in its tooltip.
"""
from __future__ import annotations

import re

_QUANT = re.compile(r"(?i)[-_. ](?:i\d+[-_.])?((?:I?Q\d(?:_[A-Z0-9]+)*|B?F(?:16|32)|INT[48]|MXFP4))(?=$|[-_. ])")
_SIZE = re.compile(r"(?i)^(?:\d+x)?\d+(?:\.\d+)?[bm]$|^e\d+b$")
_FAMILY = re.compile(r"(?i)qwen|qwq|deepseek|gemma|mistral|mixtral|devstral|magistral|codestral|ministral|pixtral|nemotron|hermes|llama|llava|"
                     r"^phi|gpt|whisper|kokoro|flux|stable|sdxl|granite|command|aya|glm|internlm|internvl|^yi|kimi|minimax|minicpm|lfm|exaone|olmo|tulu|"
                     r"grok|baichuan|hunyuan|step|skywork|smol|muse|falcon|starcoder|laya|ernie|seed|mimo|ling|solar|dolphin|orca|vicuna")
_NOISE = re.compile(r"(?i)^(?:it|instruct|chat|gguf|hf|base|preview|latest|v\d(?:\.\d+)?|\d{4,8}|abliterated|uncensored|imatrix|distill|gsq|rco)$")


def split_name(name: str) -> tuple[str, str]:
    """(the name without its quantization, the quantization as the file says it)."""
    stem = re.sub(r"(?i)\.gguf$", "", str(name or "").replace("\\", "/").rsplit("/", 1)[-1])
    found = list(_QUANT.finditer(stem))
    if not found:
        return stem, ""
    return stem[:found[0].start()], found[-1].group(1).upper()


def short_name(name: str, longest: int = 26) -> str:
    """Family, version and size. Without a known family the first words of the name stand for it."""
    stem, _quant = split_name(name)
    words = [w for w in re.split(r"[-_\s]+", stem) if w]
    start = next((i for i, w in enumerate(words) if _FAMILY.search(w)), 0)
    out: list[str] = []
    for w in words[start:]:
        if _SIZE.match(w):
            out.append(w[:-1] + w[-1].upper())
            break
        if not _NOISE.match(w):
            out.append(w)
    if not out:
        out = words[:3] or ["model"]
    if out[0].islower():
        out[0] = "GPT" if out[0] == "gpt" else out[0][0].upper() + out[0][1:]
    said = " ".join(out)
    while len(said) > longest and len(out) > 2:             # the size at the end stays, the words before it go
        out.pop(-2 if _SIZE.match(out[-1]) else -1)
        said = " ".join(out)
    return said if len(said) <= longest else said[:longest - 1].rstrip() + "…"


def quant_of(entry: dict) -> str:
    """How the file is packed, by its own name first ("IQ3_XXS"): a header knows only the family it belongs to ("IQ3_S")."""
    from .registry import display_name

    return split_name(display_name(entry))[1] or str(entry.get("quant") or "")
