"""Organic gaze: where the eye's light looks, moment to moment (pure, no Qt).

Human eyes are never still. They *fixate* (holding a point with a slow drift and tiny jumps
called microsaccades), jump between points with *saccades* (fast, 30-90 ms, and the bigger the
jump the longer it takes), and sometimes glide with *smooth pursuit*. The pupil also breathes
slightly at rest (hippus). This module produces those motions as offsets in units of the eye
radius R, from a seeded random plan plus a few incommensurate sine waves, so the result is
smooth but never repeats in an obvious way.

Each activity has its own temperament (``GazeMode``): at idle the eye barely drifts around the
centre; thinking, it wanders between fixations off to one side, glancing a little up or down
rather than snapping back to the centre; speaking and listening it stays attentive near the
centre. "off" (no model loaded) is perfectly still.

A pointer (the user pressing in the empty stage) is followed with a human saccade latency
(``POINTER_LATENCY_S``: a quick one, 80 ms) and with pursuit while it is dragged.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class GazeMode:
    radius: float                 # fixations stay within this distance of the centre (x R)
    fixation_s: tuple             # (min, max) hold between moves
    micro_share: float            # share of moves that are microsaccades
    pursuit_share: float          # share of the bigger moves that are slow glides
    home_share: float             # share of bigger moves that come back near the centre
    drift: float                  # amplitude of the slow drift (x R)
    hippus: float                 # relative breathing of the aperture
    side_bias: float = 0.0        # -1 .. 1: a preferred side for thinking (set per turn)


MODES = {
    "off": GazeMode(0.0, (1.0, 1.0), 1.0, 0.0, 0.0, 0.0, 0.0),
    # 0.04: idle looks around visibly (wider, more frequent glances and slow glides) and breathes deeper
    "idle": GazeMode(0.13, (0.9, 2.8), 0.35, 0.35, 0.25, 0.012, 0.035),
    "listening": GazeMode(0.03, (1.0, 2.6), 0.7, 0.1, 0.5, 0.005, 0.01),
    "thinking": GazeMode(0.21, (0.3, 1.35), 0.25, 0.2, 0.1, 0.006, 0.008),
    "speaking": GazeMode(0.05, (0.8, 2.2), 0.6, 0.15, 0.45, 0.005, 0.0),
    "pointer": GazeMode(0.26, (0.4, 0.9), 0.5, 0.0, 0.0, 0.004, 0.006),
}
MICRO = (0.004, 0.014)            # microsaccade amplitude (x R)
MICRO_S = 0.025                   # microsaccade duration
POINTER_LATENCY_S = 0.08          # the quickest human glances ("express saccades") start after 80 to 120 ms
POINTER_TAU_S = 0.028             # then nine tenths of the way take about 65 ms, as long as a real saccade


def min_jerk(p: float) -> float:
    """Minimum-jerk profile (how eyes and hands accelerate and settle)."""
    p = 0.0 if p < 0.0 else 1.0 if p > 1.0 else p
    return p * p * p * (10.0 - 15.0 * p + 6.0 * p * p)


def _limit(x: float, y: float, radius: float) -> tuple[float, float]:
    d = math.hypot(x, y)
    if d <= radius or d <= 1e-12:
        return x, y
    return x * radius / d, y * radius / d


@dataclass
class _Move:
    t0: float
    x0: float
    y0: float
    x1: float
    y1: float
    dur: float
    hold: float

    def at(self, t: float) -> tuple[float, float]:
        k = min_jerk((t - self.t0) / self.dur) if self.dur > 0 else 1.0
        return self.x0 + (self.x1 - self.x0) * k, self.y0 + (self.y1 - self.y0) * k

    @property
    def end(self) -> float:
        return self.t0 + self.dur + self.hold


class Gaze:
    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)
        self.mode_name = "off"
        self.mode = MODES["off"]
        self._move: Optional[_Move] = None
        self._phase = [self._rng.uniform(0, math.tau) for _ in range(9)]
        self._pointer: list[tuple[float, float, float]] = []      # (time, x, y)
        self._px = self._py = 0.0                                  # pursuit state for the pointer

    # -- control -------------------------------------------------------------------------
    def set_mode(self, now: float, name: str, side_bias: Optional[float] = None) -> None:
        if name not in MODES:
            name = "idle"
        mode = MODES[name]
        if side_bias is not None:
            mode = GazeMode(**{**mode.__dict__, "side_bias": side_bias})
        if name == self.mode_name and mode == self.mode:
            return
        x, y = self._position(now)
        self.mode_name, self.mode = name, mode
        if name == "off":
            self._move = _Move(now, x, y, 0.0, 0.0, 0.45, 0.0)       # settle to the centre, then still
            return
        if name == "pointer":
            self._px, self._py = x, y
            return
        # re-plan from where the eye is now; a mode change is not a teleport
        self._move = _Move(now, x, y, x, y, 0.0, self._rng.uniform(0.12, 0.35))
        if math.hypot(x, y) > mode.radius * 1.2:                       # outside the new range: come in
            self._move = self._saccade(now, x, y, *self._target(x, y, home=True))

    def point(self, now: float, x: float, y: float) -> None:
        """The pointer is at (x, y) (x R): the gaze follows it after the saccade latency."""
        self._pointer.append((now, x, y))
        del self._pointer[:-64]

    # -- sampling --------------------------------------------------------------------------
    def offset(self, now: float) -> tuple[float, float]:
        if self.mode_name == "pointer":
            return self._pointer_offset(now)
        x, y = self._position(now)
        if self.mode_name == "off":
            return x, y
        dx, dy = self._drift(now, self.mode.drift)
        return x + dx, y + dy

    def aperture(self, now: float) -> float:
        """Multiplier for the aperture: a slow, irregular breathing (1.0 when still)."""
        h = self.mode.hippus
        if h <= 0.0:
            return 1.0
        ph = self._phase
        wave = (0.6 * math.sin(now * 0.43 + ph[6]) + 0.3 * math.sin(now * 1.07 + ph[7]) +
                0.1 * math.sin(now * 2.31 + ph[8]))
        return 1.0 + h * wave

    @property
    def still(self) -> bool:
        return self.mode_name == "off" and (self._move is None or (self._move.x1 == 0 and self._move.y1 == 0))

    # -- internals ---------------------------------------------------------------------------
    def _position(self, now: float) -> tuple[float, float]:
        if self.mode_name == "pointer":
            return self._px, self._py
        m = self._move
        if m is None:
            return 0.0, 0.0
        guard = 0
        while self.mode_name != "off" and now >= m.end and guard < 64:   # plan forward (never per frame)
            m = self._move = self._next(m.end, m.x1, m.y1)
            guard += 1
        return m.at(now)

    def _drift(self, now: float, amp: float) -> tuple[float, float]:
        if amp <= 0.0:
            return 0.0, 0.0
        ph = self._phase
        x = 0.6 * math.sin(now * 0.37 + ph[0]) + 0.3 * math.sin(now * 0.89 + ph[1]) + 0.1 * math.sin(now * 2.03 + ph[2])
        y = 0.6 * math.sin(now * 0.31 + ph[3]) + 0.3 * math.sin(now * 0.97 + ph[4]) + 0.1 * math.sin(now * 1.83 + ph[5])
        return amp * x, amp * y

    def _target(self, x: float, y: float, home: bool = False) -> tuple[float, float]:
        m, r = self.mode, self._rng
        if home:
            return _limit(r.gauss(0, 0.25) * m.radius, r.gauss(0, 0.2) * m.radius, m.radius * 0.4)
        # a nearby point: mostly sideways and a little up or down, biased to the turn's side
        angle = r.gauss(0.0, 0.9) + (0.0 if m.side_bias >= 0 else math.pi)
        if abs(m.side_bias) < 1e-6 and r.random() < 0.5:
            angle += math.pi
        dist = r.uniform(0.35, 1.0) * m.radius
        tx = x * 0.35 + math.cos(angle) * dist
        ty = y * 0.35 + math.sin(angle) * dist * 0.55          # eyes roam more horizontally
        if m.side_bias:
            tx += m.side_bias * m.radius * 0.35
        return _limit(tx, ty, m.radius)

    def _saccade(self, t: float, x: float, y: float, tx: float, ty: float) -> _Move:
        amp = math.hypot(tx - x, ty - y)
        dur = 0.03 + 0.28 * amp                                  # main-sequence: bigger jumps take longer
        return _Move(t, x, y, tx, ty, dur, self._rng.uniform(*self.mode.fixation_s))

    def _next(self, t: float, x: float, y: float) -> _Move:
        m, r = self.mode, self._rng
        if r.random() < m.micro_share:
            a, d = r.uniform(0, math.tau), r.uniform(*MICRO)
            tx, ty = _limit(x + math.cos(a) * d, y + math.sin(a) * d, max(m.radius, MICRO[1]))
            return _Move(t, x, y, tx, ty, MICRO_S, r.uniform(0.25, 0.9) * (m.fixation_s[1] / 2.0))
        tx, ty = self._target(x, y, home=r.random() < m.home_share)
        if r.random() < m.pursuit_share:
            return _Move(t, x, y, tx, ty, r.uniform(0.6, 1.4), r.uniform(0.1, 0.4))
        return self._saccade(t, x, y, tx, ty)

    def _pointer_offset(self, now: float) -> tuple[float, float]:
        """Pursuit of where the pointer was ``POINTER_LATENCY_S`` ago (no cheating ahead of it)."""
        seen = [p for p in self._pointer if p[0] <= now - POINTER_LATENCY_S]
        if seen:
            _, tx, ty = seen[-1]
            tx, ty = _limit(tx, ty, self.mode.radius)
            # critically damped step toward the delayed target (frame-rate independent enough at 30-240 Hz)
            last = getattr(self, "_pt", now)
            dt = max(0.0, min(0.1, now - last))
            k = 1.0 - math.exp(-dt / POINTER_TAU_S)
            self._px += (tx - self._px) * k
            self._py += (ty - self._py) * k
        self._pt = now
        dx, dy = self._drift(now, self.mode.drift)
        return self._px + dx, self._py + dy
