"""Audio levels of Arnold's own outgoing speech (pure, no Qt).

RMS is measured over ~30 ms windows of the *final* PCM (after volume and mute), once per
chunk when it is queued, never in a real-time callback. Frames are mono here (Kokoro
produces mono), so there is no stereo phase cancellation to worry about; ``rms_windows``
also accepts interleaved multi-channel data and averages squared samples across channels
before the square root, as the brief requires.
"""
from __future__ import annotations

import math
from array import array


def apply_gain(pcm: bytes, gain: float) -> bytes:
    """Scale little-endian int16 PCM (clipped). Gain 1.0 returns the input unchanged."""
    if gain >= 0.999 and gain <= 1.001:
        return pcm
    samples = array("h")
    samples.frombytes(pcm)
    if gain <= 0.0:
        return bytes(len(pcm))
    out = array("h", (max(-32768, min(32767, int(s * gain))) for s in samples))
    return out.tobytes()


def rms_windows(pcm: bytes, sample_rate: int, window_ms: float = 30.0, channels: int = 1) -> list[float]:
    """Normalised RMS (0..1) of consecutive windows of int16 PCM."""
    samples = array("h")
    samples.frombytes(pcm[: len(pcm) - (len(pcm) % 2)])
    frames = len(samples) // channels
    win = max(1, int(sample_rate * window_ms / 1000.0))
    out: list[float] = []
    scale = 1.0 / (32768.0 * 32768.0)
    for f0 in range(0, frames, win):
        f1 = min(frames, f0 + win)
        chunk = samples[f0 * channels:f1 * channels]
        if not chunk:
            break
        acc = sum(s * s for s in chunk) * scale
        value = math.sqrt(acc / len(chunk))
        out.append(value if math.isfinite(value) else 0.0)
    return out


def dbfs(rms: float) -> float:
    return 20.0 * math.log10(max(1e-9, rms))
