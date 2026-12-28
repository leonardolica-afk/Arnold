"""The eye's performance: events in, a pure function of time out (ARNOLD_UI.md section 05).

"The light looks first. The opening follows. Arnold relaxes more slowly than it focuses."

``EyeController`` owns the visual intent of the eye and nothing else: it never calls a
service, never times a response and never waits for an animation. Every event carries the
time it happened; ``sample(now)`` returns the pose at ``now``. Scheduled gestures (the
considered glance, the slow return) are planned *at their scheduled timestamps*, not at
frame times, so the same turn produces the same trajectory at 30, 60 or 120 Hz.

Event priority (section 08): stop/cancel > playback (white, follows the voice) >
generation (red focus) > listening (centred white) > idle.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Callable, Optional

from ..motion import GESTURE, LIGHT, RELEASE, Follower, GestureTrack, voice_step
from ..tuning import T
from .gaze import Gaze

MS = 0.001

# activity names (also used for accessible status text)
STARTING, IDLE, LISTENING, THINKING, SPEAKING = "starting", "idle", "listening", "thinking", "speaking"


@dataclass
class EyePose:
    focus: float           # focusScale (1 = rest)
    gx: float              # light offset from centre, in units of R
    gy: float
    hx: float              # aperture centre offset, in units of R
    hy: float
    intensity: float       # light brightness (0..1; up to T.light.max_intensity while a loud voice overdrives it)
    red: float             # 0 = white, 1 = red
    point_alpha: float     # 0 before readiness, 1 once revealed
    activity: str
    spin: float = 0.0      # radians the inner mesh has turned while speaking (the rim never turns)
    ripples: tuple = ()    # phases 0..1 of the rings travelling out from the light (voice onsets)
    shell: float = 1.0     # shell opacity (0.5 while no model is loaded: the eye is off)
    work: float = 0.0      # 0..1 how much of the working ring shows (a model is thinking or writing)
    orbit: float = 0.0     # radians the working ring has travelled (clockwise on the screen)


class EyeController:
    def __init__(self, seed: Optional[int] = None, reduced_motion: bool = False) -> None:
        self.focus = GestureTrack(1.0)
        self.red = GestureTrack(0.0)
        self.base = GestureTrack(0.0)          # light intensity when the voice does not own it
        self.voice_weight = GestureTrack(0.0)  # 0..1 blend towards the voice-driven brightness
        self.reveal = GestureTrack(0.0)
        self.gx = GestureTrack(0.0)
        self.gy = GestureTrack(0.0)
        self.hx = Follower(0.0, T.glance.trail_tau_ms * MS)
        self.hy = Follower(0.0, T.glance.trail_tau_ms * MS)
        self.envelope = 0.0
        self._env_t: Optional[float] = None
        self.spin = 0.0                        # speaking: the mesh turns with the voice (integrated, see sample)
        self._ripples: list[float] = []        # start times of the rings still travelling
        self._last_ripple = -math.inf
        self._recent: list[tuple[float, float]] = []   # (time, envelope) inside the onset window
        self.level_at: Callable[[float], Optional[float]] = lambda _t: None   # rms at a playback time
        self.levels_available = True
        self.muted = False
        self.reduced = reduced_motion
        self._seed = seed
        self.activity = STARTING
        self.usable = False
        self.generating = False
        self.speaking = False
        self.listening = False
        self.turn = ""
        self._token = 0                       # owner of scheduled gestures; bumped on interruption
        self._next_glance: Optional[float] = None
        self._glance_index = 0
        self._last_phase = -math.inf
        self._rng = random.Random(seed)
        self.eye_visible = True               # False while a graphic owns the stage
        # organic gaze (fixations, saccades, pursuit, drift, hippus) and the "off" state
        self.gaze = Gaze(seed)
        self.awake = True                     # a reasoning model is ready (False: no light, no motion)
        self.shell = GestureTrack(1.0)
        self.work = GestureTrack(0.0)         # the working ring: on for as long as Arnold thinks
        self.pointing = False                 # the user is pressing in the empty stage
        self._side = 1.0                      # the side a thinking turn favours

    # -- helpers -------------------------------------------------------------------------
    def _bump(self) -> int:
        self._token += 1
        return self._token

    def _ms(self, value: float) -> float:
        """Durations; reduced motion shortens every remaining change to a brief fade."""
        return min(value, 120.0) * MS if self.reduced else value * MS

    def _turn_rng(self, index: int) -> random.Random:
        base = self._seed if self._seed is not None else random.getrandbits(32)
        return random.Random(f"{base}:{self.turn}:{index}")

    def _recenter(self, now: float, ms: float) -> None:
        self._next_glance = None
        for track in (self.gx, self.gy):
            track.go(now, 0.0, self._ms(ms), GESTURE, owner=self._token)

    def _activity(self) -> str:
        if not self.usable:
            return STARTING
        if self.speaking:
            return SPEAKING
        if self.generating:
            return THINKING
        if self.listening:
            return LISTENING
        return IDLE

    # -- events ----------------------------------------------------------------------------
    def on_usable(self, now: float) -> None:
        if self.usable:
            return
        self.usable = True
        c, L = T.choreo, T.light
        self.base.set(L.idle)
        if not self.awake:                    # the UI is ready but no model is: stay off
            self._set_activity(now)
            return
        self.reveal.go(now, 1.0, self._ms(c.reveal_ms), LIGHT)
        if not self.reduced:
            self.focus.sequence(now, [(c.ready_contract, c.ready_contract_ms * MS, GESTURE),
                                      (1.0, c.ready_release_ms * MS, GESTURE)])
        self._set_activity(now)

    def set_awake(self, now: float, on: bool) -> None:
        """A reasoning model became ready (on) or went away (off: no light, no motion, a dim shell)."""
        if on == self.awake:
            return
        self.awake = on
        t = T.touch
        if on:
            self.shell.go(now, 1.0, self._ms(t.wake_ms), LIGHT)
            if self.usable:
                self.usable = False
                self.on_usable(now)           # the reveal and the ready contraction
            self._sync_gaze(now)
            return
        token = self._bump()
        self.generating = self.speaking = self.pointing = False
        self._next_glance = None
        fade = self._ms(t.sleep_ms)
        self.reveal.go(now, 0.0, fade, LIGHT, owner=token)
        self.red.go(now, 0.0, fade, LIGHT, owner=token)
        self.voice_weight.go(now, 0.0, fade, LIGHT, owner=token)
        self.shell.go(now, t.off_shell, fade, LIGHT, owner=token)
        self.focus.go(now, 1.0, fade, GESTURE, owner=token)
        self._recenter(now, t.sleep_ms)
        self._set_activity(now)

    def on_pointer(self, now: float, x: float, y: float, phase: str) -> bool:
        """The user presses / drags / releases in the empty stage at (x, y) in units of R: the eye
        follows with a human latency and the opening contracts while held. Not while it thinks
        (red), not when off, not with reduced motion."""
        t = T.touch
        if phase == "release":
            if not self.pointing:
                return False
            self.pointing = False
            self.focus.go(now, T.choreo.think_rest if self.generating else 1.0, self._ms(t.release_ms), GESTURE,
                          owner=self._token)
            self._sync_gaze(now)
            return True
        if not (self.usable and self.awake) or self.reduced or self.red.value(now) > 0.5 or not t.enabled:
            return False
        self.gaze.point(now, x, y)
        if phase == "press" and not self.pointing:
            self.pointing = True
            self._sync_gaze(now)
            self.focus.sequence(now, [(t.press_focus, self._ms(t.press_ms), GESTURE)], owner=self._token,
                                start_delay=t.latency_ms * MS)
        return self.pointing

    def _set_activity(self, now: float) -> None:
        self.activity = self._activity()
        self._sync_gaze(now)
        self._sync_work(now)

    def _sync_work(self, now: float) -> None:
        """The ring runs exactly while a model works in silence: thinking can take minutes, and a colour alone
        settles into something that looks like rest."""
        c = T.choreo
        want = 1.0 if self.activity == THINKING and self.awake else 0.0
        if want != self.work.target:
            self.work.go(now, want, self._ms(c.work_in_ms if want else c.work_out_ms), LIGHT)

    def _orbit(self, now: float) -> float:
        """A pure function of time (the same at any frame rate); it breathes a little instead of ticking round."""
        if self.reduced:
            return -math.pi / 2                          # still, its bright end on top
        turn = 2.0 * math.pi * (now % T.choreo.work_period_s) / T.choreo.work_period_s
        return turn + 0.45 * math.sin(turn)

    def _sync_gaze(self, now: float) -> None:
        """Gaze changes happen at the event's time (not at the next frame): frame-rate independent."""
        mode = self._gaze_mode()
        self.gaze.set_mode(now, mode, side_bias=self._side * 0.6 if mode == "thinking" else None)

    def _gaze_mode(self) -> str:
        if self.reduced or not self.usable or not self.awake:
            return "off"
        if self.pointing:
            return "pointer"
        if not T.glance.organic:              # the scripted v2 choreography alone
            return "off"
        return {SPEAKING: "speaking", THINKING: "thinking", LISTENING: "listening"}.get(self._activity(), "idle")

    def on_listening(self, now: float, on: bool) -> None:
        c, L = T.choreo, T.light
        if on == self.listening:
            return
        self.listening = on
        if self.speaking or self.generating:
            self._set_activity(now)
            return
        if on:
            self.base.go(now, L.listening, self._ms(c.listen_ms), LIGHT)
            if not self.reduced:
                self.focus.go(now, c.listen_aperture, self._ms(c.listen_ms), GESTURE)
            self._recenter(now, c.listen_ms)
        else:
            self.base.go(now, L.idle, self._ms(c.cancel_light_ms), LIGHT)
            self.focus.go(now, 1.0, self._ms(c.cancel_aperture_ms), GESTURE)
        self._set_activity(now)

    def on_turn(self, now: float, turn_id: str) -> None:
        """An accepted turn: warm to red, focus, then (maybe) consider something aside."""
        c, L, g = T.choreo, T.light, T.glance
        token = self._bump()
        self.turn = turn_id
        self.generating = True
        self.listening = False
        self._glance_index = 0
        if self.speaking:          # an old utterance is still playing: playback keeps the light
            self._set_activity(now)
            return
        self.red.go(now, 1.0, self._ms(c.think_color_ms), LIGHT, owner=token)
        self.base.go(now, L.thinking, self._ms(c.think_color_ms), LIGHT, owner=token)
        self.voice_weight.go(now, 0.0, self._ms(c.think_color_ms), LIGHT, owner=token)
        self._recenter(now, c.speak_center_ms)          # remain centred at first
        if not self.reduced:
            self.focus.sequence(now, [(T.eye.focus_strong, c.think_contract_ms * MS, GESTURE),
                                      (None, c.think_hold_ms * MS, None),
                                      (c.think_rest, c.think_release_ms * MS, GESTURE)], owner=token)
            if not g.organic:
                self._next_glance = now + g.delay_ms * MS   # a considered glance only if still working
            self._side = 1.0 if self._turn_rng(0).random() < g.right_bias else -1.0
            self._last_phase = now
        self._set_activity(now)

    def on_phase(self, now: float) -> None:
        """A meaningful new phase (e.g. reasoning finished, synthesis begins)."""
        c = T.choreo
        if not self.generating or self.speaking or self.reduced:
            return
        if now - self._last_phase < c.phase_spacing_ms * MS:
            return
        self._last_phase = now
        self.focus.sequence(now, [(c.phase_aperture, c.phase_contract_ms * MS, GESTURE),
                                  (c.think_rest, c.phase_release_ms * MS, GESTURE)], owner=self._token)

    def on_speech_start(self, now: float, has_levels: bool = True) -> None:
        """First audible frame of an utterance: white, follow the voice, look back home."""
        c = T.choreo
        self.levels_available = has_levels
        if self.speaking:
            return
        self._bump()
        self.speaking = True
        self._env_t = now
        self.red.go(now, 0.0, self._ms(c.speak_color_ms), LIGHT)
        self.voice_weight.go(now, 1.0, self._ms(c.speak_color_ms), LIGHT)
        self.base.go(now, T.light.idle, self._ms(c.speak_color_ms), LIGHT)
        self.focus.go(now, 1.0, self._ms(c.speak_aperture_ms), GESTURE)
        self._recenter(now, c.speak_center_ms)
        self._set_activity(now)

    def on_speech_end(self, now: float) -> None:
        """Audio finished (or was stopped): white settles to the floor with release."""
        c = T.choreo
        if not self.speaking:
            return
        self.speaking = False
        self.voice_weight.go(now, 0.0, self._ms(c.done_light_ms), LIGHT)
        self.base.go(now, T.light.idle, self._ms(c.done_light_ms), LIGHT)
        if self.generating:        # more text is still being written: return to the thought
            self.on_turn(now, self.turn)
            return
        self._set_activity(now)

    def on_generation_done(self, now: float) -> None:
        """Text complete. Without playback: relax to centred white (also while audio is queued)."""
        c = T.choreo
        self.generating = False
        self._next_glance = None
        if self.speaking:
            self._set_activity(now)
            return
        token = self._bump()
        self.red.go(now, 0.0, self._ms(c.done_light_ms), LIGHT, owner=token)
        self.base.go(now, T.light.listening if self.listening else T.light.idle,
                     self._ms(c.done_light_ms), LIGHT, owner=token)
        self.focus.go(now, 1.0, self._ms(c.done_aperture_ms), GESTURE, owner=token)
        self._recenter(now, c.done_center_ms)
        self._set_activity(now)

    def on_stop(self, now: float) -> None:
        """Stop, interruption or error: invalidate every pending gesture, release quickly."""
        c = T.choreo
        token = self._bump()
        self.generating = self.speaking = False
        self._next_glance = None
        fade = self._ms(c.stop_fade_ms)
        self.red.go(now, 0.0, fade, LIGHT, owner=token)
        self.voice_weight.go(now, 0.0, fade, LIGHT, owner=token)
        self.base.go(now, T.light.listening if self.listening else T.light.idle, fade, LIGHT, owner=token)
        self.focus.go(now, T.choreo.listen_aperture if (self.listening and not self.reduced) else 1.0,
                      self._ms(c.cancel_aperture_ms), GESTURE, owner=token)
        self._recenter(now, c.speak_center_ms)
        self._set_activity(now)

    def on_stop_glances(self) -> None:
        """The eye yields the stage: drop pending/ongoing glances (the light will reappear centred)."""
        self._next_glance = None
        for track in (self.gx, self.gy):
            track.set(0.0)
        self.hx.reset(0.0)
        self.hy.reset(0.0)

    def set_reduced_motion(self, now: float, reduced: bool) -> None:
        """Switching mid-animation resolves to the current intent (no glance, no pulse)."""
        if reduced == self.reduced:
            return
        self.reduced = reduced
        if reduced:
            self.spin, self._ripples = 0.0, []
            self._next_glance = None
            self.pointing = False
            for track in (self.gx, self.gy):
                track.set(0.0)
            self.focus.set(1.0)
            for track in (self.red, self.base, self.voice_weight, self.reveal, self.work):
                track.set(track.target)
            self.hx.reset(0.0, now)
            self.hy.reset(0.0, now)

    # -- the considered glance ---------------------------------------------------------------
    def _plan_glances(self, now: float) -> None:
        """Plan a glance at its scheduled time (never per frame, never during speech)."""
        g = T.glance
        while self._next_glance is not None and now >= self._next_glance:
            at = self._next_glance
            if not self.generating or self.speaking or self.reduced or not self.usable:
                self._next_glance = None
                return
            if not self.eye_visible:                  # never wander behind a diagram
                self._next_glance = at + g.stillness_ms * MS
                continue
            rng = self._turn_rng(self._glance_index)
            if self._glance_index > 0 and rng.random() > g.repeat_chance:
                # stay focused; consider again after another stretch of stillness
                self._glance_index += 1
                self._next_glance = at + g.stillness_ms * MS
                continue
            self._glance_index += 1
            side = 1.0 if rng.random() < g.right_bias else -1.0
            dx = side * rng.uniform(g.min_disp, g.max_disp)
            dy = -abs(dx) * rng.uniform(0.15, 1.0) * g.vertical * (1.0 if rng.random() < 0.7 else -1.0)
            ease = rng.uniform(*g.ease_ms) * MS
            hold = rng.uniform(*g.hold_ms) * MS
            back = rng.uniform(*g.return_ms) * MS
            token = self._token
            self.gx.sequence(at, [(dx, ease, GESTURE), (None, hold, None), (0.0, back, GESTURE)], owner=token)
            self.gy.sequence(at, [(dy, ease, GESTURE), (None, hold, None), (0.0, back, GESTURE)], owner=token)
            self._next_glance = at + ease + hold + back + g.stillness_ms * MS

    def next_wakeup(self) -> Optional[float]:
        """When a scheduled decision is due (for a one-shot timer while frames are idle)."""
        return self._next_glance

    # -- sampling ----------------------------------------------------------------------------
    def _advance_envelope(self, now: float) -> float:
        v = T.voice
        if self._env_t is None:
            self._env_t = now
            return self.envelope
        if now - self._env_t > 1.0:            # suspended: integrate only the last second (no backlog;
            self._env_t = now - 1.0            # long enough for any level to settle)
        step = 0.005
        t = self._env_t
        while t + step <= now + 1e-12:
            t += step
            if not self.speaking:
                rms, stale = 0.0, True
            elif not self.levels_available or self.reduced:
                rms, stale = 10 ** ((v.floor_db + v.range_db * 0.5) / 20.0), False   # steady white
            else:
                level = self.level_at(t)
                rms, stale = (0.0, True) if level is None else (level, False)
            self.envelope, _ = voice_step(rms, self.envelope, step * 1000.0, muted=self.muted, stale=stale,
                                          floor_db=v.floor_db, range_db=v.range_db, attack_ms=v.attack_ms,
                                          release_ms=v.release_ms)
            if not self.reduced:
                self._speech_motion(t, step)
        self._env_t = t
        return self.envelope

    def _speech_motion(self, t: float, step: float) -> None:
        """Integrated with the envelope (same 5 ms steps), so it is the same at any frame rate."""
        sp = T.speech
        # The inner mesh twists with the voice and relaxes back when it is quiet: bounded, and the
        # radial rows are straight again after speech (no spiral left behind).
        self.spin += step * (sp.spin * self.envelope - self.spin / sp.spin_relax_s)
        if not self.speaking:
            self._recent.clear()
            if abs(self.spin) < 0.005 and self.envelope < 0.002:
                self.spin = 0.0                          # under a third of a pixel: done, no more frames
            return
        window = sp.ripple_window_ms * MS
        self._recent.append((t, self.envelope))
        while self._recent and self._recent[0][0] < t - window:
            self._recent.pop(0)
        low = min(e for _, e in self._recent)
        if self.envelope - low >= sp.ripple_rise and t - self._last_ripple >= sp.ripple_gap_ms * MS:
            self._last_ripple = t                       # a syllable onset: a ring leaves the light
            self._ripples.append(t)
            self._recent = [(t, self.envelope)]

    def sample(self, now: float) -> EyePose:
        self._plan_glances(now)
        self._sync_gaze(now)
        ox, oy = self.gaze.offset(now) if self.eye_visible else (0.0, 0.0)
        gx, gy = self.gx.value(now) + ox, self.gy.value(now) + oy
        ratio = T.glance.trail_ratio
        hx = self.hx.advance(now, lambda t: ratio * (self.gx.value(t) + ox))
        hy = self.hy.advance(now, lambda t: ratio * (self.gy.value(t) + oy))
        env = self._advance_envelope(now)
        L = T.light
        voice_brightness = L.idle + L.voice_gain * env
        vw = self.voice_weight.value(now)
        intensity = self.base.value(now) * (1.0 - vw) + voice_brightness * vw
        focus = self.focus.value(now)
        if not self.reduced:
            focus *= 1.0 + T.speech.iris_gain * env * vw          # the opening breathes with the voice
            focus *= self.gaze.aperture(now)                      # ... and a little at rest (hippus)
        life = T.speech.ripple_ms * MS
        self._ripples = [t0 for t0 in self._ripples if now - t0 < life]
        ripples = tuple((now - t0) / life for t0 in self._ripples if now >= t0)
        return EyePose(focus=focus, gx=gx, gy=gy, hx=hx, hy=hy,
                       intensity=max(0.0, min(L.max_intensity, intensity)), red=max(0.0, min(1.0, self.red.value(now))),
                       point_alpha=self.reveal.value(now), activity=self.activity, spin=self.spin,
                       ripples=ripples if vw > 0.01 else (), shell=self.shell.value(now),
                       work=max(0.0, min(1.0, self.work.value(now))), orbit=self._orbit(now))

    def calm(self, now: float) -> bool:
        """Only the idle drift and breathing move (no gesture, voice, ripple or pointer)."""
        tracks = (self.focus, self.red, self.base, self.voice_weight, self.reveal, self.gx, self.gy, self.shell)
        return not (self.speaking or self._working(now) or self.pointing or self.envelope > 0.002 or self._ripples or self.spin != 0.0
                    or any(t.active(now) for t in tracks))

    def _working(self, now: float) -> bool:
        return not self.reduced and self.work.value(now) > 0.002

    def animating(self, now: float) -> bool:
        """True while anything visible is still changing (frames needed)."""
        tracks = (self.focus, self.red, self.base, self.voice_weight, self.reveal, self.gx, self.gy, self.shell,
                  self.work)
        if any(t.active(now) for t in tracks) or self._working(now):
            return True
        if self.eye_visible and not self.gaze.still and self._gaze_mode() != "off":
            return True                                            # alive: never perfectly still
        if self.speaking or self.envelope > 0.002 or self._ripples or self.spin != 0.0:
            return True
        r = T.glance.trail_ratio
        if abs(self.hx.x - r * self.gx.value(now)) > 1e-4 or abs(self.hy.x - r * self.gy.value(now)) > 1e-4:
            return True
        for t in tracks:
            t.settle(now)
        return False
