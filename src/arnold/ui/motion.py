"""The motion system: one clock, curves, interruptible tracks and a single frame driver.

Everything here is driven by *time* (seconds from a monotonic clock), never by frame
count, so a property sampled at the same timestamp has the same value at 30, 60 or 120 Hz
and after a stall (ARNOLD_UI.md section 06).

Tracks
    GestureTrack   predetermined gesture segments (contract, hold, release) evaluated in
                   closed form; a retarget starts from the *displayed* value and carries
                   its velocity (Hermite term), so a change of mind never snaps.
    SpringTrack    critically damped spring for frequently reversed geometry (drawers,
                   selection highlights); closed-form step, exact for any dt.
    Follower       first-order smoothing towards a moving target, integrated in fixed
                   1 ms sub-steps so the result does not depend on the frame rate.

FrameDriver is the only animation timer in a window: owners register a ``tick(now)``
callback that returns True while they still need frames; the timer stops when every
owner has settled (no repaint loop at rest).
"""
from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Optional

clock: Callable[[], float] = time.monotonic


# -- curves -------------------------------------------------------------------------------
def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if x < lo else hi if x > hi else x


def smoothstep(e0: float, e1: float, x: float) -> float:
    if e1 == e0:
        return 1.0 if x >= e1 else 0.0
    t = clamp((x - e0) / (e1 - e0))
    return t * t * (3.0 - 2.0 * t)


def quintic(t: float) -> float:
    t = clamp(t)
    return t * t * t * (t * (6.0 * t - 15.0) + 10.0)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


class CubicBezier:
    """CSS-style timing curve: solve x(s) = t for s, then return y(s)."""

    __slots__ = ("x1", "y1", "x2", "y2", "_cx", "_bx", "_ax", "_cy", "_by", "_ay")

    def __init__(self, x1: float, y1: float, x2: float, y2: float) -> None:
        self.x1, self.y1, self.x2, self.y2 = x1, y1, x2, y2
        self._cx = 3.0 * x1
        self._bx = 3.0 * (x2 - x1) - self._cx
        self._ax = 1.0 - self._cx - self._bx
        self._cy = 3.0 * y1
        self._by = 3.0 * (y2 - y1) - self._cy
        self._ay = 1.0 - self._cy - self._by

    def _x(self, s: float) -> float:
        return ((self._ax * s + self._bx) * s + self._cx) * s

    def _y(self, s: float) -> float:
        return ((self._ay * s + self._by) * s + self._cy) * s

    def _dx(self, s: float) -> float:
        return (3.0 * self._ax * s + 2.0 * self._bx) * s + self._cx

    def solve(self, t: float) -> float:
        t = clamp(t)
        s = t
        for _ in range(8):                      # Newton
            err = self._x(s) - t
            if abs(err) < 1e-7:
                return s
            d = self._dx(s)
            if abs(d) < 1e-6:
                break
            s -= err / d
        lo, hi, s = 0.0, 1.0, t                 # bisection fallback
        for _ in range(40):
            x = self._x(s)
            if abs(x - t) < 1e-7:
                break
            if x < t:
                lo = s
            else:
                hi = s
            s = (lo + hi) / 2.0
        return s

    def __call__(self, t: float) -> float:
        if t <= 0.0:
            return 0.0
        if t >= 1.0:
            return 1.0
        return self._y(self.solve(t))


# the shared vocabulary (ARNOLD_UI.md section 06)
PRESS = CubicBezier(0.20, 0.00, 0.25, 1.00)
RELEASE = CubicBezier(0.18, 0.75, 0.22, 1.00)
LIGHT = CubicBezier(0.37, 0.00, 0.32, 1.00)
GESTURE = CubicBezier(0.42, 0.00, 0.25, 1.00)


def critical_step(x: float, velocity: float, target: float, dt_s: float,
                  settle_s: float = 0.32) -> tuple[float, float]:
    """Closed-form critically damped spring step (reaches ~98 % at ``settle_s`` from rest)."""
    if dt_s <= 0:
        return x, velocity
    omega = 5.834 / max(settle_s, 0.001)
    error = x - target
    c = velocity + omega * error
    decay = math.exp(-omega * dt_s)
    return (target + (error + c * dt_s) * decay,
            (velocity - omega * c * dt_s) * decay)


# -- tracks -----------------------------------------------------------------------------------
@dataclass
class _Segment:
    start: float
    duration: float
    a: float
    b: float
    curve: Callable[[float], float]
    v0: float = 0.0          # carried velocity (units/s), only on the first segment of a retarget

    def value(self, now: float) -> float:
        if self.duration <= 0:
            return self.b
        t = clamp((now - self.start) / self.duration)
        x = self.a + (self.b - self.a) * self.curve(t)
        if self.v0:
            x += self.v0 * self.duration * t * (1.0 - t) * (1.0 - t)   # Hermite m0 basis
        return x

    @property
    def end(self) -> float:
        return self.start + self.duration


class GestureTrack:
    """A scalar made of timed segments; ``value(now)`` is a pure function of time."""

    def __init__(self, value: float = 0.0) -> None:
        self._segments: list[_Segment] = []
        self._rest = value
        self.owner = 0          # token of the operation that scheduled the current segments

    def value(self, now: float) -> float:
        segs = self._segments
        if not segs:
            return self._rest
        if now <= segs[0].start:
            return segs[0].a
        for seg in segs:
            if now < seg.end:
                return seg.value(now)
        return segs[-1].b

    def velocity(self, now: float, h: float = 0.002) -> float:
        return (self.value(now) - self.value(now - h)) / h

    @property
    def target(self) -> float:
        return self._segments[-1].b if self._segments else self._rest

    def end_time(self) -> float:
        return self._segments[-1].end if self._segments else -math.inf

    def active(self, now: float) -> bool:
        return bool(self._segments) and now < self.end_time()

    def set(self, value: float) -> None:
        """Jump (reduced motion, first frame). Cancels scheduled segments."""
        self._segments = []
        self._rest = value

    def go(self, now: float, target: float, duration_s: float, curve=GESTURE, owner: int = 0,
           reverse_carry: float = 1.0) -> None:
        self.sequence(now, [(target, duration_s, curve)], owner=owner, reverse_carry=reverse_carry)

    def sequence(self, now: float, steps, owner: int = 0, start_delay: float = 0.0,
                 reverse_carry: float = 1.0) -> None:
        """Replace the future with ``steps`` = [(target, duration_s, curve), ...].

        A step whose curve is None is a hold. The first moving step starts from the value
        displayed at ``now`` and keeps its velocity. ``reverse_carry`` scales a velocity that points
        away from the new target (a change of mind): 1 keeps it all, 0 turns back at once."""
        x0 = self.value(now)
        v0 = self.velocity(now) if self._segments else 0.0
        first_target = next((float(s[0]) for s in steps if s[2] is not None), x0)
        if v0 * (first_target - x0) < 0:
            v0 *= max(0.0, min(1.0, reverse_carry))
        segs: list[_Segment] = []
        t = now
        if start_delay > 0:
            segs.append(_Segment(t, start_delay, x0, x0, _hold))
            t += start_delay
        prev = x0
        first = True
        for target, duration, curve in steps:
            duration = max(0.0, float(duration))
            if curve is None:
                segs.append(_Segment(t, duration, prev, prev, _hold))
            else:
                segs.append(_Segment(t, duration, prev, float(target), curve,
                                     v0 if first and not start_delay else 0.0))
                prev = float(target)
                first = False
            t += duration
        self._segments = segs
        self._rest = prev
        self.owner = owner

    def settle(self, now: float) -> None:
        """Drop finished segments (keeps value() cheap)."""
        if self._segments and now >= self._segments[-1].end:
            self._rest = self._segments[-1].b
            self._segments = []


def _hold(_t: float) -> float:
    return 0.0


class SpringTrack:
    """Critically damped spring with closed-form stepping (frame-rate independent)."""

    def __init__(self, value: float = 0.0, settle_s: float = 0.32, eps: float = 0.25,
                 veps: float = 2.0) -> None:
        self.x = value
        self.v = 0.0
        self.target = value
        self.settle_s = settle_s
        self.eps, self.veps = eps, veps
        self.t: Optional[float] = None
        self.at_rest = True

    def advance(self, now: float) -> float:
        if self.t is None:
            self.t = now
        dt = now - self.t
        self.t = now
        if self.at_rest:
            return self.x
        self.x, self.v = critical_step(self.x, self.v, self.target, dt, self.settle_s)
        if abs(self.x - self.target) < self.eps and abs(self.v) < self.veps:
            self.x, self.v, self.at_rest = self.target, 0.0, True     # exact endpoint, once
        return self.x

    def set_target(self, now: float, target: float) -> None:
        self.advance(now)
        self.target = float(target)
        self.at_rest = abs(self.x - self.target) < self.eps and abs(self.v) < self.veps
        if self.at_rest:
            self.x, self.v = self.target, 0.0

    def jump(self, value: float, now: Optional[float] = None) -> None:
        self.x = self.target = float(value)
        self.v = 0.0
        self.at_rest = True
        if now is not None:
            self.t = now

    def take_over(self, value: float, now: float) -> None:
        """Direct manipulation replaces the spring (no velocity, no jump)."""
        self.jump(value, now)

    def bound(self, lo: float, hi: float) -> None:
        """Clamp to physical bounds and remove outward velocity against them."""
        if self.x <= lo:
            self.x = lo
            self.v = max(0.0, self.v)
        elif self.x >= hi:
            self.x = hi
            self.v = min(0.0, self.v)


class Follower:
    """x' = (target(t) - x) / tau, integrated in fixed 1 ms sub-steps on an absolute grid
    (step n is at n ms), so the result never depends on when frames were sampled."""

    STEP = 0.001

    def __init__(self, value: float = 0.0, tau_s: float = 0.07) -> None:
        self.x = value
        self.tau = tau_s
        self.n: Optional[int] = None          # last integrated grid step

    @property
    def t(self) -> Optional[float]:
        return None if self.n is None else self.n * self.STEP

    def advance(self, now: float, target: Callable[[float], float]) -> float:
        n_now = math.floor(now / self.STEP + 1e-6)
        if self.n is None or n_now - self.n > 1000:   # first use or long suspension: no backlog
            self.n = n_now
            self.x = target(n_now * self.STEP)
            return self.x
        k = 1.0 - math.exp(-self.STEP / max(self.tau, 1e-4))
        while self.n < n_now:
            self.n += 1
            self.x += (target(self.n * self.STEP) - self.x) * k
        return self.x

    def reset(self, value: float, now: Optional[float] = None) -> None:
        self.x = value
        self.n = None if now is None else math.floor(now / self.STEP + 1e-6)


# -- voice envelope ------------------------------------------------------------------------
def voice_level(rms: float, floor_db: float = -48.0, range_db: float = 36.0) -> float:
    if not (math.isfinite(rms) and rms > 0):
        return 0.0
    db = 20.0 * math.log10(max(1e-6, rms))
    return clamp((db - floor_db) / range_db)


def voice_step(rms: float, previous: float, elapsed_ms: float, muted: bool = False, stale: bool = False,
               floor_db: float = -48.0, range_db: float = 36.0, attack_ms: float = 65.0,
               release_ms: float = 230.0, idle: float = 0.165, gain: float = 1.375) -> tuple[float, float]:
    """ARNOLD_UI.md section 09: returns (envelope, brightness). Defaults = ``tuning.Light`` (v2: the rest
    floor 25 % lower than the spec's 0.22, the loudest voice 75 % brighter than its 0.88)."""
    level = 0.0 if (muted or stale) else voice_level(rms, floor_db, range_db)
    tau_ms = attack_ms if level > previous else release_ms
    k = 1.0 - math.exp(-max(0.0, elapsed_ms) / tau_ms)
    envelope = previous + (level - previous) * k
    return envelope, idle + gain * envelope


# -- frame driver -------------------------------------------------------------------------
class FrameDriver:
    """The single animation timer of a window (Qt), plus frame-interval statistics."""

    def __init__(self, parent=None) -> None:
        from PySide6.QtCore import QTimer, Qt

        self._timer = QTimer(parent)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        self._owners: dict[int, Callable[[float], bool]] = {}
        self._next = 1
        self.intervals: deque = deque(maxlen=600)    # seconds between delivered ticks
        self._last: Optional[float] = None
        self.set_refresh_rate(60.0)

    def set_refresh_rate(self, hz: float) -> None:
        hz = hz if hz and hz > 0 else 60.0
        self._timer.setInterval(max(4, int(1000.0 / hz) - 1))

    def register(self, tick: Callable[[float], bool]) -> int:
        token = self._next
        self._next += 1
        self._owners[token] = tick
        return token

    def unregister(self, token: int) -> None:
        self._owners.pop(token, None)

    def wake(self) -> None:
        if not self._timer.isActive():
            self._last = None
            self._timer.start()

    @property
    def running(self) -> bool:
        return self._timer.isActive()

    def stop(self) -> None:
        self._timer.stop()

    def _tick(self) -> None:
        now = clock()
        if self._last is not None:
            self.intervals.append(now - self._last)
        self._last = now
        busy = False
        for token, tick in list(self._owners.items()):
            try:
                if tick(now):
                    busy = True
            except Exception:  # noqa: BLE001 - one broken owner must not stop the others
                import logging

                logging.getLogger(__name__).exception("animation tick failed")
                self._owners.pop(token, None)
        if not busy:
            self._timer.stop()

    def reset_stats(self) -> None:
        self.intervals.clear()

    def stats(self) -> dict:
        data = sorted(self.intervals)
        if not data:
            return {"frames": 0}
        n = len(data)
        return {"frames": n, "mean_ms": round(1000 * sum(data) / n, 2),
                "p50_ms": round(1000 * data[n // 2], 2), "p95_ms": round(1000 * data[int(n * 0.95)], 2),
                "max_ms": round(1000 * data[-1], 2)}
