"""What the hardware numbers mean, in plain sentences: why Arnold is slow, or that all is well.

``advise`` is a pure function of one look at the machine (``monitor.Snapshot``), the running model and the library.
It names a cause only when the numbers show it, and offers a model only when it is another size of the same model:
"use a much smaller one" is a decision about quality, and that is the owner's.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

from .governor import Level, overfull

GOOD, NOTE, WARN, BAD = "good", "note", "warn", "bad"
MEMORY_FULL = 0.93                          # share of the ordinary memory in use from which Windows starts to swap
BETTER = 0.12                               # another size is worth a word when this much more of it fits on the card


@dataclass(frozen=True)
class Advice:
    level: str                              # good | note | warn | bad
    text: str
    action: str = ""                        # "" | "reload" | "load:<library key>"
    action_text: str = ""


def layers(info: dict) -> tuple[int, int]:
    """(layers on the graphics card, all layers) of the running model; (0, 0) when llama.cpp did not say."""
    on, _slash, total = str((info or {}).get("gpu_layers") or "").partition("/")
    return (int(on), int(total)) if on.isdigit() and total.isdigit() else (0, 0)


def need_mb(entry: dict, ctx: int) -> float:
    from ..models.fit import need_bytes

    return (need_bytes(entry, ctx) or 0) / 2**20


def _same_model(a: dict, b: dict) -> bool:
    """Two files of one model that differ in how strongly the weights are squeezed."""
    fields = ("architecture", "n_layers", "n_heads")
    return all(a.get(f) and a.get(f) == b.get(f) for f in fields)


def lighter(entry: dict, library: Iterable[dict], room_mb: float, ctx: int) -> Optional[tuple[dict, float]]:
    """(the file, the share of it that fits) of the largest smaller file of the same model that fits clearly better."""
    need = need_mb(entry, ctx)
    if need <= 0 or room_mb <= 0:
        return None
    now = min(1.0, room_mb / need)
    best = None
    for other in library:
        size = need_mb(other, ctx)
        if other.get("key") == entry.get("key") or other.get("missing") or not 0 < size < need or \
                not _same_model(entry, other):
            continue
        share = min(1.0, room_mb / size)
        if share < now + BETTER:
            continue
        if best is None or (share, size) > (best[1], need_mb(best[0], ctx)):
            best = (other, share)
    return best


def advise(shot, parts: Iterable, level: Level, model: Optional[dict] = None, info: Optional[dict] = None,
           library: Iterable[dict] = (), ctx: int = 8192, asleep: bool = False) -> list[Advice]:
    """The two or three sentences worth reading, the most urgent first."""
    from ..models.registry import display_name

    out: list[Advice] = []
    core = next((p for p in parts if p.key == "core"), None)
    gpu = shot.gpu if shot is not None else None
    name = display_name(model) if model else ""
    if gpu is not None and core is not None and overfull(gpu.free_mb, core.shared_mb):
        out.append(Advice(BAD, "The graphics card is overfull: Windows moves its memory out and back all the time, and "
                               "everything on screen slows down. Loading the model again leaves the room free that the "
                               "dial asks for.", "reload", "Load it again"))
    on, total = layers(info or {})
    if model and total and on < total and gpu is not None and not asleep:
        room = gpu.total_mb - level.reserve_mb - (gpu.used_mb - (core.vram_mb if core else 0.0))
        text = (f"{name} is too big for the graphics card: {on} of its {total} layers are on it, the processor computes "
                f"the rest. That is why it answers slowly.")
        better = lighter(model, library, room, ctx)
        if better is None:
            out.append(Advice(WARN, text))
        else:
            file, share = better
            gb = float(file.get("size") or 0) / 2**30
            fits = "all of it fits" if share >= 1 else f"about {share * 100:.0f} % of it fits"
            out.append(Advice(WARN, f"{text} The same model as {file.get('quant') or display_name(file)} ({gb:.1f} GB) is "
                                    f"in your library: {fits}.", f"load:{file['key']}", "Use that one"))
    if gpu is not None and "temperature" in gpu.slowed_by:
        out.append(Advice(WARN, "The graphics card is hot and runs slower to cool down."))
    if shot is not None and shot.ram_total_mb and shot.ram_used_mb / shot.ram_total_mb > MEMORY_FULL:
        out.append(Advice(WARN, "The computer's memory is almost full. Windows starts to use the disk instead, which is "
                                "much slower."))
    if asleep:
        out.append(Advice(NOTE, f"{name or 'The big model'} left the memory after a while without work. It comes back with "
                                "your next question."))
    if not out and model and total:
        out.append(Advice(GOOD, f"{name} is completely on the graphics card, with room to spare."))
    elif not out and gpu is not None:
        out.append(Advice(GOOD, "The computer has room to spare."))
    return out
