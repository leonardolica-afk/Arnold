"""The motion system: curves, springs, gesture tracks and the voice envelope (ARNOLD_UI.md 06, 09)."""
from __future__ import annotations

import math

import pytest

from arnold.ui import motion as M


def test_curves_hit_their_endpoints_and_are_monotonic():
    for curve in (M.PRESS, M.RELEASE, M.LIGHT, M.GESTURE):
        assert curve(0.0) == 0.0 and curve(1.0) == 1.0
        values = [curve(i / 200) for i in range(201)]
        assert all(b >= a - 1e-9 for a, b in zip(values, values[1:]))
    # LIGHT eases in more than GESTURE at the start (x1 0.37 vs 0.42 but y1 = 0 for both)
    assert 0.0 < M.LIGHT(0.25) < 0.5


def test_spring_matches_the_spec_drawer_example():
    """400 px drawer from rest, settle 320 ms: ~171 px at 80 ms, ~315 at 160, ~392 at 320."""
    expected = {0.080: 171, 0.160: 315, 0.320: 392}
    for t, px in expected.items():
        x, _v = M.critical_step(0.0, 0.0, 400.0, t, 0.32)
        assert x == pytest.approx(px, abs=2.5), (t, x)


@pytest.mark.parametrize("hz", [30, 60, 120, 144])
def test_spring_is_frame_rate_independent(hz):
    spring = M.SpringTrack(0.0, 0.32)
    spring.advance(0.0)
    spring.set_target(0.0, 400.0)
    t = 0.0
    while t < 0.16 - 1e-12:
        t = min(0.16, t + 1.0 / hz)
        spring.advance(t)
    reference, _ = M.critical_step(0.0, 0.0, 400.0, 0.16, 0.32)
    assert spring.x == pytest.approx(reference, abs=1e-6)


def test_a_stall_does_not_change_the_trajectory():
    a = M.SpringTrack(0.0, 0.32)
    b = M.SpringTrack(0.0, 0.32)
    for s in (a, b):
        s.advance(0.0)
        s.set_target(0.0, 400.0)
    for i in range(1, 25):
        a.advance(i / 60)
    b.advance(0.2)          # one 200 ms stall instead of 12 frames
    b.advance(24 / 60)
    assert a.x == pytest.approx(b.x, abs=1e-6)


def test_reversal_starts_from_the_displayed_value_with_live_velocity():
    spring = M.SpringTrack(0.0, 0.32)
    spring.advance(0.0)
    spring.set_target(0.0, 400.0)
    spring.advance(0.16)
    shown, velocity = spring.x, spring.v
    assert velocity > 0
    spring.set_target(0.16, 0.0)                 # the user changes their mind
    assert spring.x == shown                      # no jump
    spring.advance(0.17)
    assert spring.x > shown - 1.0                 # still carried outward a little by the live velocity
    for i in range(1, 200):
        spring.advance(0.17 + i / 60)
    assert spring.at_rest and spring.x == 0.0     # exact endpoint, once


def test_gesture_reversal_can_limit_carried_momentum():
    def close_at(t0, carry):
        track = M.GestureTrack(0.0)
        track.go(0.0, 1.0, 0.4)
        shown = track.value(t0)
        track.go(t0, 0.0, 0.4, reverse_carry=carry)
        samples = [track.value(t0 + i / 240) for i in range(97)]
        return shown, samples

    shown, full = close_at(0.14, 1.0)
    assert full[0] == pytest.approx(shown, abs=1e-9) and max(full) > shown + 0.2   # unchanged default
    shown, damped = close_at(0.14, 0.25)
    assert damped[0] == pytest.approx(shown, abs=1e-9)                              # still no jump
    assert shown < max(damped) < shown + 0.08 and damped[-1] == 0.0
    track = M.GestureTrack(0.0)                    # a velocity toward the new target is never damped
    track.go(0.0, 1.0, 0.4)
    track.go(0.1, 0.8, 0.4, reverse_carry=0.0)
    assert track.velocity(0.1 + 0.01) > 0


def test_take_over_replaces_the_spring_without_a_jump():
    spring = M.SpringTrack(0.0, 0.32)
    spring.advance(0.0)
    spring.set_target(0.0, 400.0)
    spring.advance(0.1)
    shown = spring.x
    spring.take_over(shown, 0.1)
    assert spring.x == shown and spring.v == 0.0 and spring.at_rest


def test_bound_removes_outward_velocity():
    spring = M.SpringTrack(0.0)
    spring.x, spring.v = 420.0, 50.0
    spring.bound(0.0, 400.0)
    assert spring.x == 400.0 and spring.v == 0.0


def test_gesture_track_retargets_from_the_displayed_value():
    track = M.GestureTrack(1.0)
    track.go(0.0, 0.74, 0.28, M.GESTURE)
    mid = track.value(0.14)
    assert 0.74 < mid < 1.0
    track.go(0.14, 1.0, 0.42, M.GESTURE)          # interruption
    assert track.value(0.14) == pytest.approx(mid, abs=1e-9)
    assert track.value(0.14 + 0.42) == 1.0
    assert not track.active(0.6)


def test_gesture_sequence_with_hold():
    track = M.GestureTrack(1.0)
    track.sequence(0.0, [(0.74, 0.28, M.GESTURE), (None, 0.10, None), (0.93, 0.45, M.GESTURE)])
    assert track.value(0.28) == pytest.approx(0.74)
    assert track.value(0.33) == pytest.approx(0.74)
    assert track.value(0.83) == pytest.approx(0.93)
    assert track.target == 0.93


@pytest.mark.parametrize("hz", [30, 60, 120])
def test_follower_is_frame_rate_independent(hz):
    f = M.Follower(0.0, 0.07)
    target = lambda t: 10.0 if t > 0.05 else 0.0   # noqa: E731
    f.advance(0.0, target)
    t = 0.0
    while t < 0.3 - 1e-12:
        t = min(0.3, t + 1.0 / hz)
        f.advance(t, target)
    reference = M.Follower(0.0, 0.07)
    reference.advance(0.0, target)
    reference.advance(0.3, target)
    assert f.x == pytest.approx(reference.x, abs=1e-9)


def _settle(db: float, muted: bool = False, stale: bool = False) -> float:
    rms = 10 ** (db / 20.0) if db > -200 else 0.0
    env, bright = 0.0, 0.0
    for _ in range(600):                         # 3 s in 5 ms steps
        env, bright = M.voice_step(rms, env, 5.0, muted=muted, stale=stale)
    return bright


# v2 (the user's request): the rest floor 25 % below the spec's 0.22 and the loudest voice 75 % above its
# 0.88; between them the light still follows the level linearly (spec section 09, -48..-12 dBFS).
@pytest.mark.parametrize("db, brightness", [(-300, 0.165), (-48, 0.165), (-36, 0.6233), (-24, 1.0817),
                                            (-12, 1.54), (-3, 1.54)])
def test_voice_brightness_table(db, brightness):
    assert _settle(db) == pytest.approx(brightness, abs=0.005)


def test_v2_light_levels_are_the_requested_ones():
    from arnold.ui.tuning import Light

    light = Light()
    assert light.idle == pytest.approx(0.22 * 0.75)
    assert light.idle + light.voice_gain == pytest.approx(0.88 * 1.75)
    assert light.max_intensity >= light.idle + light.voice_gain       # the peak is never clipped


def test_mute_and_stale_levels_settle_to_the_floor():
    assert _settle(-12, muted=True) == pytest.approx(0.165, abs=0.005)
    assert _settle(-12, stale=True) == pytest.approx(0.165, abs=0.005)


def test_attack_is_faster_than_release():
    rise, _ = M.voice_step(10 ** (-12 / 20), 0.0, 65.0)
    fall, _ = M.voice_step(0.0, 1.0, 65.0)
    assert rise == pytest.approx(1 - math.exp(-1), abs=1e-6)       # one attack time constant
    assert 1.0 - fall < rise                                         # release is slower


def test_frame_driver_stops_when_nothing_moves(qapp):
    from helpers import pump

    from arnold.ui.motion import FrameDriver

    driver = FrameDriver()
    calls = []

    def owner(now: float) -> bool:
        calls.append(now)
        return len(calls) < 3

    driver.register(owner)
    driver.wake()
    pump(qapp, 0.3)
    assert len(calls) == 3 and not driver.running
    assert driver.stats()["frames"] >= 2
