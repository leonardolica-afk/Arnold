"""Arnold's eye: geometry, choreography timeline, determinism and the paint loop (ARNOLD_UI.md 03-05)."""
from __future__ import annotations

import math
import random

import pytest

from arnold.ui.eye import geometry as G
from arnold.ui.eye.choreography import IDLE, SPEAKING, STARTING, THINKING, EyeController
from arnold.ui.tuning import T, Tuning, apply_overrides


@pytest.mark.parametrize("w, h, D", [
    (792, 844, 0.24 * 792),        # the 1,200 px example's stage: R ~ 95
    (1516, 844, 0.24 * 844),
    (300, 300, 88.0),              # floor: 0.24 * 300 = 72 < 88 and 0.42 * 300 = 126
    (200, 600, 84.0),              # 0.42 * S wins on a tiny stage
    (2400, 1400, 224.0),           # ceiling
])
def test_eye_diameter_formula(w, h, D):
    d = G.dimensions(w, h, T.eye)
    assert d.D == pytest.approx(D)
    assert d.R == pytest.approx(D / 2)
    assert d.base_opening == pytest.approx(0.54 * D / 2)
    assert 3.5 <= d.core_d <= 7.0
    assert d.white_halo == pytest.approx(0.34 * d.R) and d.red_halo == pytest.approx(0.46 * d.R)


def test_rows_move_their_inner_edge_but_never_the_rim():
    rows = G.build_rows(T.eye, T.eye.rows)
    rim = max(rows, key=lambda r: r.q)
    inner = min(rows, key=lambda r: r.q)
    assert G.row_radius(rim, 0.74, T.eye) == pytest.approx(rim.q, abs=1e-9)
    assert G.row_radius(inner, 0.74, T.eye) < inner.q
    # brightest towards the rim (the bright silhouette of the reference)
    assert rim.alpha > inner.alpha or rim.u > 0.9


def test_sample_bins_are_stable_and_balanced():
    a = G.sample_bins(148, 3)
    assert a == G.sample_bins(148, 3)
    counts = [a.count(b) for b in range(3)]
    assert min(counts) > 30


def test_soft_limit_never_crosses():
    rng = random.Random(1)
    for _ in range(2000):
        dx, dy = rng.uniform(-80, 80), rng.uniform(-80, 80)
        limit = rng.uniform(5, 40)
        ox, oy = G.soft_limit(dx, dy, limit)
        assert math.hypot(ox, oy) < limit + 1e-9
        if math.hypot(dx, dy) <= 0.75 * limit:
            assert (ox, oy) == (dx, dy)


def _turn(seed: int = 3) -> EyeController:
    eye = EyeController(seed=seed)
    eye.on_usable(-5.0)
    eye.on_turn(0.0, "turn-1")
    return eye


def test_accepted_turn_timeline():
    """Warm to red over 230 ms, contract to 0.74 over 280, hold 100, return to 0.93 over 450,
    remain centred at first, a considered glance only after 550 ms."""
    eye = _turn()
    p0 = eye.sample(0.0)
    assert p0.activity == THINKING and p0.red == pytest.approx(0.0, abs=1e-6) and p0.focus == pytest.approx(1.0)
    p140 = eye.sample(0.140)
    assert 0.0 < p140.red < 1.0 and 0.74 < p140.focus < 1.0
    p280 = eye.sample(0.280)
    assert p280.red == pytest.approx(1.0) and p280.focus == pytest.approx(T.eye.focus_strong, abs=1e-6)
    assert p280.intensity == pytest.approx(T.light.thinking, abs=1e-6)
    p380 = eye.sample(0.380)
    assert p380.focus == pytest.approx(T.eye.focus_strong, abs=1e-6)        # the hold
    for t in (0.0, 0.14, 0.28, 0.38, 0.549):
        assert eye.sample(t).gx == 0.0 and eye.sample(t).gy == 0.0         # centred at first
    p830 = eye.sample(0.830)
    assert p830.focus == pytest.approx(0.93, abs=1e-6)
    assert abs(p830.gx) > 0.0                                               # the glance has begun
    p1000 = eye.sample(1.000)
    assert 0.10 * 0.5 < math.hypot(p1000.gx, p1000.gy) <= 0.20 * math.hypot(1, T.glance.vertical) + 1e-9
    # the aperture trails the light: same direction, smaller offset
    assert p1000.hx * p1000.gx > 0 and abs(p1000.hx) < abs(p1000.gx)


def test_short_turns_never_force_a_glance():
    eye = _turn()
    eye.sample(0.2)
    eye.on_generation_done(0.3)
    for i in range(300):
        pose = eye.sample(0.3 + i * 0.01)
        assert pose.gx == 0.0 and pose.gy == 0.0
    assert eye.sample(3.5).activity == IDLE and eye.sample(3.5).red == 0.0


def _run(hz: float, stall: bool = False, end: float = 2.6) -> tuple:
    """Sample a turn at ``hz`` (optionally with one 450 ms stall) and return the pose at ``end``."""
    eye = _turn(seed=11)
    t = 0.0
    while t < end - 1e-12:
        step = 0.45 if stall and 0.9 < t < 1.0 else 1.0 / hz
        t = min(t + step, end)
        eye.sample(t)
    p = eye.sample(end)
    return tuple(round(v, 9) for v in (p.focus, p.gx, p.gy, p.hx, p.hy, p.red, p.intensity))


def test_same_turn_same_trajectory_at_any_frame_rate():
    reference = _run(60)
    for hz in (30, 120, 144):
        assert _run(hz) == reference, hz
    assert _run(60, stall=True) == reference


def test_glance_plan_is_deterministic_per_turn_and_varies_between_turns():
    a, b = _turn(seed=5), _turn(seed=5)
    pa, pb = a.sample(1.2), b.sample(1.2)
    assert (pa.gx, pa.gy) == (pb.gx, pb.gy)
    other = EyeController(seed=5)
    other.on_usable(-5.0)
    other.on_turn(0.0, "turn-2")
    targets = {round(other.sample(1.2).gx, 6), round(pa.gx, 6)}
    assert len(targets) == 2


def test_speech_takes_the_light_home_and_stops_glances():
    eye = _turn()
    eye.sample(1.0)
    eye.level_at = lambda _t: 10 ** (-24 / 20)
    eye.on_speech_start(1.0)
    assert eye.next_wakeup() is None
    late = eye.sample(1.4)
    assert late.gx == pytest.approx(0.0, abs=1e-9) and late.activity == SPEAKING
    assert late.red == pytest.approx(0.0)
    settled = eye.sample(3.0)
    # follows the voice level: -24 dBFS is 2/3 of the range (v2 levels: 0.165 + 1.375 * 2/3)
    assert settled.intensity == pytest.approx(T.light.idle + T.light.voice_gain * 2 / 3, abs=0.01)
    assert settled.intensity == pytest.approx(1.08, abs=0.01)
    eye.level_at = lambda _t: None                                       # silence between sentences
    for t in (3.5, 4.0):                     # frames keep coming (a gap over 1 s counts as a suspended window)
        eye.sample(t)
    assert eye.sample(4.5).intensity == pytest.approx(T.light.idle, abs=0.01)
    assert eye.sample(4.5).red == 0.0                                    # silences never turn red


def test_stop_releases_quickly_and_cancels_gestures():
    eye = _turn()
    eye.sample(1.0)
    eye.on_stop(1.0)
    assert eye.next_wakeup() is None
    p = eye.sample(1.5)
    assert p.red == 0.0 and p.gx == pytest.approx(0.0, abs=1e-9) and p.focus == pytest.approx(1.0)
    assert p.activity == IDLE


def test_phase_contraction_is_rate_limited():
    eye = _turn()
    eye.on_phase(0.3)                      # too soon after the turn's own contraction
    assert eye.sample(0.9).focus == pytest.approx(0.93, abs=1e-6)
    eye.on_phase(3.0)
    assert eye.sample(3.23).focus == pytest.approx(0.84, abs=1e-6)
    eye.on_phase(3.5)                      # within 2.5 s: ignored
    assert eye.sample(3.67).focus == pytest.approx(0.93, abs=1e-6)


def test_no_glance_behind_a_diagram():
    eye = _turn()
    eye.eye_visible = False
    eye.on_stop_glances()
    for i in range(400):
        assert eye.sample(i * 0.01).gx == 0.0


def test_reduced_motion_resolves_to_the_intent():
    eye = EyeController(seed=2, reduced_motion=True)
    eye.on_usable(0.0)
    eye.on_turn(1.0, "t")
    for i in range(300):
        p = eye.sample(1.0 + i * 0.01)
        assert p.focus == 1.0 and p.gx == 0.0
    assert eye.sample(1.2).red == pytest.approx(1.0)                     # colour still changes, briefly


def test_hollow_until_usable():
    eye = EyeController(seed=1)
    p = eye.sample(0.0)
    assert p.activity == STARTING and p.point_alpha == 0.0
    eye.on_usable(1.0)
    assert eye.sample(1.0 + T.choreo.reveal_ms / 1000).point_alpha == pytest.approx(1.0)


def test_light_stays_inside_the_opening():
    from PySide6.QtCore import QPointF

    from arnold.ui.eye.choreography import EyePose
    from arnold.ui.eye.renderer import EyeRenderer

    renderer = EyeRenderer()
    rng = random.Random(4)
    for _ in range(500):
        dims = G.dimensions(rng.uniform(200, 1600), rng.uniform(200, 1000), T.eye)
        focus = rng.uniform(0.7, 1.0)
        pose = EyePose(focus=focus, gx=rng.uniform(-0.6, 0.6), gy=rng.uniform(-0.6, 0.6),
                       hx=rng.uniform(-0.1, 0.1), hy=rng.uniform(-0.1, 0.1), intensity=0.5, red=0.0,
                       point_alpha=1.0, activity=THINKING)
        c = QPointF(500, 500)
        pos = renderer.light_position(c, dims, pose)
        ox, oy = c.x() + pose.hx * dims.R, c.y() + pose.hy * dims.R
        assert math.hypot(pos.x() - ox, pos.y() - oy) + dims.core_d / 2 < dims.opening(focus) + 1e-9


def test_tuning_overrides_keep_types_and_report_problems():
    t = Tuning()
    problems = apply_overrides(t, {"eye": {"rows": "40", "size_ratio": 0.3, "bogus": 1}, "nope": {}})
    assert t.eye.rows == 40 and isinstance(t.eye.rows, int) and t.eye.size_ratio == 0.3
    assert any("bogus" in p for p in problems) and any("nope" in p for p in problems)


def test_idle_stage_has_no_repaint_loop(qapp):
    from helpers import pump

    from arnold.ui import motion
    from arnold.ui.animated import driver
    from arnold.ui.stage import Stage

    stage = Stage(seed=1)
    stage.resize(800, 600)
    stage.show()
    stage.eye.on_usable(motion.clock())
    stage.kick()
    pump(qapp, 1.2)                     # reveal and the readiness acknowledgement settle
    assert not stage.eye.animating(motion.clock())
    pump(qapp, 0.1)
    assert not driver().running        # nothing ticks at rest
    painted = len(stage.paint_times)
    pump(qapp, 0.5)
    assert len(stage.paint_times) == painted
    stage.close()


def test_stage_handoff_channels_never_show_two_lights(qapp):
    from arnold.ui.stage import Stage

    stage = Stage(seed=1)
    for p in [i / 100 for i in range(101)]:
        stage.p.set(p)
        ch = stage.channels(0.0)
        assert not (ch["eye_point"] > 0.0 and ch["corner"] > 0.0), p
    stage.close()


# -- the eye while Arnold talks (v2: brighter peaks, the iris breathing, rings and a twist) ------------------------
def _speaking(level_at, seed: int = 3, reduced: bool = False) -> EyeController:
    eye = EyeController(seed=seed, reduced_motion=reduced)
    eye.on_usable(-5.0)
    eye.level_at = level_at
    eye.on_speech_start(0.0)
    return eye


def _syllables(t: float):
    """A voice: 160 ms syllables at -12 dBFS with 140 ms gaps."""
    return 10 ** (-12 / 20) if (t % 0.3) < 0.16 else None


def _play(eye: EyeController, until: float, hz: float):
    pose, t = None, 0.0
    while t < until - 1e-12:
        t = min(until, t + 1.0 / hz)
        pose = eye.sample(t)
    return pose


def test_a_loud_voice_overdrives_the_light_and_widens_the_iris():
    eye = _speaking(lambda _t: 10 ** (-12 / 20))                        # loud and steady
    pose = _play(eye, 2.0, 60)
    assert pose.intensity == pytest.approx(T.light.idle + T.light.voice_gain, abs=0.01)   # 1.54, never clipped
    assert pose.focus == pytest.approx(1.0 + T.speech.iris_gain, abs=0.005)               # the opening breathes
    quiet = _speaking(lambda _t: None)
    assert _play(quiet, 2.0, 60).focus == pytest.approx(1.0, abs=1e-6)


def test_rings_leave_the_light_on_syllables_only():
    eye = _speaking(_syllables)
    starts = set()
    for i in range(1, 181):                                              # 3 s at 60 Hz
        for phase in eye.sample(i / 60).ripples:
            starts.add(round(i / 60 - phase * T.speech.ripple_ms / 1000, 2))
    assert 6 <= len(starts) <= 11                                        # about one per syllable (10 in 3 s)
    steady = _speaking(lambda _t: 10 ** (-12 / 20))
    rings = {len(steady.sample(i / 60).ripples) for i in range(60, 181)}
    assert rings == {0}                                                  # a held tone is not a syllable
    calm = _speaking(_syllables, reduced=True)
    assert all(not calm.sample(i / 60).ripples and calm.sample(i / 60).spin == 0.0 for i in range(1, 121))


def test_the_twist_is_bounded_and_relaxes_after_speech():
    eye = _speaking(lambda _t: 10 ** (-12 / 20))
    spins = [eye.sample(i / 60).spin for i in range(1, 301)]
    bound = T.speech.spin * T.speech.spin_relax_s
    assert max(spins) <= bound + 1e-6 and spins[-1] > 0.6 * bound
    eye.on_speech_end(5.0)
    eye.level_at = lambda _t: None
    pose = _run_from(eye, 5.0, 9.0, 60)
    assert abs(pose.spin) < 0.02                                         # straight rows again, no spiral left
    _run_from(eye, 9.0, 10.0, 60)
    assert eye.spin == 0.0 and not eye.animating(10.0)                  # and then no more frames for it


def _run_from(eye: EyeController, start: float, until: float, hz: float):
    pose, t = None, start
    while t < until - 1e-12:
        t = min(until, t + 1.0 / hz)
        pose = eye.sample(t)
    return pose


def test_speaking_motion_is_the_same_at_any_frame_rate():
    a, b = _speaking(_syllables), _speaking(_syllables)
    pa, pb = _play(a, 2.37, 30), _play(b, 2.37, 144)
    assert pa.spin == pytest.approx(pb.spin, abs=1e-9)
    assert pa.ripples == pytest.approx(pb.ripples, abs=1e-9)
    assert pa.focus == pytest.approx(pb.focus, abs=1e-9) and pa.intensity == pytest.approx(pb.intensity, abs=1e-9)


def test_the_brightest_light_stays_inside_the_repainted_rect(qapp):
    # Only the eye's rect is repainted each frame: a halo, bloom or ring drawn outside it would
    # leave trails on the stage.
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QImage, QPainter

    from arnold.ui.eye.choreography import EyePose
    from arnold.ui.eye.renderer import EyeRenderer

    renderer = EyeRenderer()
    dims = G.dimensions(900, 700, T.eye)
    center = QPointF(450, 350)
    pose = EyePose(focus=1.0 + T.speech.iris_gain, gx=0.0, gy=0.0, hx=0.0, hy=0.0, intensity=T.light.max_intensity,
                   red=0.0, point_alpha=1.0, activity=SPEAKING, spin=0.4, ripples=(0.1, 0.5, 0.95))
    img = QImage(900, 700, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    renderer.paint_eye(p, center, dims, pose, 1.0)
    p.end()
    rect = renderer.eye_rect(center, dims).toAlignedRect()
    outside = [(x, y) for y in range(0, 700, 3) for x in range(0, 900, 3)
               if not rect.contains(x, y) and img.pixel(x, y) != 0]
    assert not outside
    inside = img.pixelColor(int(center.x()), int(center.y()))
    assert inside.alpha() > 0                                           # and it did draw the light
