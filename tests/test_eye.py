"""Arnold's eye: geometry, choreography timeline, determinism and the paint loop (ARNOLD_UI.md 03-05)."""
from __future__ import annotations

import math
import random

import pytest

from arnold.ui.eye import geometry as G
from arnold.ui.eye.choreography import IDLE, SPEAKING, STARTING, THINKING, EyeController
from arnold.ui.tuning import T, Tuning, apply_overrides


@pytest.fixture(autouse=True)
def scripted_choreography(request, monkeypatch):
    """Most tests here pin the scripted choreography (exact focus, centred light, a stage that
    goes still). The organic layer (eye/gaze.py) adds to it; tests marked ``organic`` keep it on."""
    monkeypatch.setattr(T.glance, "organic", bool(request.node.get_closest_marker("organic")))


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


def test_the_stage_ticks_once_a_frame_however_often_it_was_hidden_and_shown(qapp):
    # every hide/show (each visit to another page) and every rest left one more copy of the stage's frame
    # work registered with the frame driver: after 10 page round trips it ran 11 times a frame
    from helpers import pump

    from arnold.ui import motion
    from arnold.ui.animated import driver
    from arnold.ui.stage import Stage

    def registered():
        return [t for t in driver()._owners.values() if getattr(t, "__self__", None) is stage]

    stage = Stage(seed=1)
    stage.resize(800, 600)
    stage.show()
    stage.eye.on_usable(motion.clock())
    counts = []
    for _ in range(5):
        stage.kick()
        counts.append(len(registered()))    # moving: registered once
        pump(qapp, 0.05)
        stage.hide()
        pump(qapp, 0.05)                # a frame sees the stage hidden and goes idle
        stage.show()
        pump(qapp, 0.05)
        counts.append(len(registered()))    # shown again: once while it moves, not at all at rest
    stage.kick()
    stage.kick()
    assert counts[0::2] == [1] * 5 and max(counts) == 1 and len(registered()) == 1
    stage.hide()
    pump(qapp, 0.1)
    assert registered() == []           # hidden: nothing of it is left with the driver (nor kept alive by it)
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


# -- v3: organic gaze, the "off" eye, touch, rays ------------------------------------------------------------
def _idle(seed: int = 5) -> EyeController:
    eye = EyeController(seed=seed)
    eye.on_usable(-5.0)
    return eye


def _track(eye: EyeController, start: float, until: float, hz: float = 60.0) -> list:
    out, t = [], start
    while t <= until + 1e-9:
        out.append((t, eye.sample(t)))
        t += 1.0 / hz
    return out


@pytest.mark.organic
def test_at_rest_the_eye_looks_around_and_breathes():
    eye = _idle()
    poses = _track(eye, 0.0, 12.0)
    xs = [p.gx for _, p in poses]
    ys = [p.gy for _, p in poses]
    focus = [p.focus for _, p in poses]
    # 0.04: the idle eye is expressive (the owner asked for it), but still calmer than thinking (0.21)
    assert max(math.hypot(x, y) for x, y in zip(xs, ys)) < 0.17          # around the centre ...
    assert max(xs) - min(xs) > 0.06 and max(ys) - min(ys) > 0.03          # ... with glances you can see
    assert 0.02 < max(focus) - min(focus) < 0.1                            # the iris breathes visibly (hippus)
    assert eye.animating(12.0)


@pytest.mark.organic
def test_thinking_fixates_and_jumps_around_one_side_without_snapping_home():
    eye = _turn(seed=11)
    poses = _track(eye, 0.0, 8.0, hz=240.0)
    pts = [(p.gx, p.gy) for _, p in poses]
    dist = [math.hypot(x, y) for x, y in pts]
    assert max(dist) > 0.1 and max(dist) <= 0.21 + 0.03                   # wanders, within its range
    speeds = [math.hypot(b[0] - a[0], b[1] - a[1]) * 240.0 for a, b in zip(pts, pts[1:])]
    fast = sum(1 for v in speeds if v > 0.8)                               # saccades: brief and quick
    slow = sum(1 for v in speeds if v < 0.1)                               # fixations: most of the time
    assert fast > 0 and slow > 0.6 * len(speeds)
    away = [d > 0.06 for d in dist[240:]]                                  # after the first second
    assert sum(away) > 0.6 * len(away)                                     # it does not keep returning to 0
    ups = [y for x, y in pts if abs(x) > 0.06]
    assert max(ups) - min(ups) > 0.02                                      # looks a little up and down too


@pytest.mark.organic
def test_the_gaze_is_reproducible_and_frame_rate_independent():
    a, b, c = _turn(seed=4), _turn(seed=4), _turn(seed=9)
    at = [0.5 + 0.25 * i for i in range(24)]
    slow = {round(t, 6): p for t, p in _track(a, 0.0, 6.5, hz=30.0)}
    fast = {round(t, 6): p for t, p in _track(b, 0.0, 6.5, hz=150.0)}
    for t in at:
        pa, pb = a.sample(t), b.sample(t)
        assert (pa.gx, pa.gy, pa.focus) == pytest.approx((pb.gx, pb.gy, pb.focus), abs=1e-9)
    assert slow and fast
    assert any(abs(a.sample(t).gx - c.sample(t).gx) > 0.02 for t in at)    # another seed, another path


@pytest.mark.organic
def test_without_a_model_the_eye_is_off_dim_and_still():
    eye = EyeController(seed=2)
    eye.set_awake(-10.0, False)
    eye.on_usable(-5.0)
    p = eye.sample(0.0)
    assert p.point_alpha == 0.0 and p.shell == pytest.approx(T.touch.off_shell)
    assert (p.gx, p.gy, p.focus) == (0.0, 0.0, 1.0) and not eye.animating(0.0)
    eye.set_awake(1.0, True)                                               # a model became ready
    assert eye.sample(3.0).point_alpha == pytest.approx(1.0) and eye.sample(3.0).shell == pytest.approx(1.0)
    eye.set_awake(4.0, False)                                              # and was unloaded
    late = eye.sample(6.0)
    assert late.point_alpha == 0.0 and late.shell == pytest.approx(T.touch.off_shell) and late.intensity <= T.light.idle
    assert not eye.animating(6.0)


@pytest.mark.organic
def test_a_press_is_followed_after_a_human_latency_and_contracts_the_iris():
    eye = _idle()
    eye.sample(0.0)
    assert eye.on_pointer(1.0, 0.8, -0.2, "press")
    for i in range(1, 9):
        eye.on_pointer(1.0 + i * 0.05, 0.8, -0.2, "move")
    assert abs(eye.sample(1.06).gx) < 0.08                                 # not yet: a glance has a short latency
    held = eye.sample(1.6)
    assert held.gx > 0.15 and held.gy < 0 and held.focus < 0.9            # looks there, contracted
    assert eye.on_pointer(1.7, 0.8, -0.2, "release")
    assert eye.sample(3.0).focus == pytest.approx(1.0, abs=0.03)           # relaxes back to idle
    assert abs(eye.sample(6.0).gx) < 0.08
    thinking = _turn()
    thinking.sample(0.5)
    assert not thinking.on_pointer(0.5, 0.5, 0.0, "press")                 # red: no touch feedback


@pytest.mark.organic
@pytest.mark.parametrize("fps", [30, 60, 120])
def test_the_eye_is_on_a_press_almost_at_once_but_does_not_teleport(fps):
    """The owner: "the iris lags a little much behind". A quick human glance: about 0.08 s to start, there by 0.2 s."""
    eye = _idle()
    eye.sample(0.99)
    eye.on_pointer(1.0, 0.2, 0.0, "press")                                 # a place inside the eye's reach
    seen = [(i / fps, eye.sample(1.0 + i / fps)) for i in range(1, fps + 1)]
    there = seen[-1][1].gx
    assert there > 0.15
    arrived = next(t for t, p in seen if p.gx >= 0.9 * there)
    assert 0.09 < arrived <= 0.2                                           # neither glued to the pointer nor late
    assert next(p for t, p in seen if t >= 0.25).focus < 0.86              # the iris closes with the glance, not after it


def test_rays_keep_their_spacing_at_every_size():
    from arnold.ui.eye.renderer import aperture_contraction

    for D in (88.0, 120.0, 160.0, 224.0, 400.0):
        w, n = G.stroke_width(D, T.eye), G.ray_count(D, T.eye)
        assert T.eye.stroke_min <= w <= T.eye.stroke_width
        gap = math.tau * T.eye.opening * D / 2 / n - w
        assert gap >= w * 0.9                                              # never a solid disc
    assert G.stroke_width(224.0, T.eye) == pytest.approx(3.0)
    assert aperture_contraction(1.0) == 0.0 and aperture_contraction(T.eye.focus_strong) == pytest.approx(1.0)
    assert aperture_contraction(1.2) < 0                                   # dilated: twists back


def test_the_ray_mesh_paints_thick_visible_strokes(qapp):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QImage, QPainter

    from arnold.ui.eye.choreography import EyePose
    from arnold.ui.eye.renderer import EyeRenderer

    img = QImage(300, 300, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor("#000000"))
    p = QPainter(img)
    dims = G.dimensions(1000, 1000, T.eye)                                 # D = 224: 3 px rays
    EyeRenderer().paint_eye(p, QPointF(150, 150), dims, EyePose(1.0, 0, 0, 0, 0, 0.0, 0, 0.0, IDLE), 1.0)
    p.end()
    # walk a circle through the mesh: lit runs are rays, well over the old 1 px dots
    r = dims.R * 0.8
    lit = [img.pixelColor(int(150 + r * math.cos(a / 720 * math.tau)), int(150 + r * math.sin(a / 720 * math.tau)))
           .lightness() > 40 for a in range(720)]
    runs, run = [], 0
    for on in lit + [False]:
        if on:
            run += 1
        elif run:
            runs.append(run)
            run = 0
    step = math.tau * r / 720
    assert len(runs) >= T.eye.min_rays * 0.8
    assert sum(runs) / len(runs) * step >= 2.2


def test_spiralled_rays_stay_straight_strokes(qapp):
    """The rifling twist turns the inner end of each ray; the stroke stays ONE straight segment
    (no S-bend through the rows that looked distorted near the rim) and the rim end never moves."""
    from PySide6.QtCore import QPointF

    from arnold.ui.eye.choreography import EyePose
    from arnold.ui.eye.renderer import EyeRenderer

    renderer = EyeRenderer()
    dims = G.dimensions(1000, 1000, T.eye)
    c = QPointF(150, 150)
    w_in = renderer.rows()[0].w
    pose = EyePose(T.eye.focus_strong, 0, 0, 0.0, 0.0, 0.0, 0, 0.0, IDLE, spin=0.3)
    straight = [s for g in renderer.ray_segments(c, dims, pose, 0.0) for s in g]
    twisted = [s for g in renderer.ray_segments(c, dims, pose, 0.6) for s in g]
    assert len(twisted) == G.ray_count(dims.D, T.eye)
    assert all(len(seg) == 4 for seg in twisted)                  # one segment per ray: straight by construction
    for (a0, b0, a1, b1), (x0, y0, x1, y1) in zip(straight, twisted):
        assert (x1, y1) == pytest.approx((a1, b1), abs=0.5)       # the rim end does not move with the twist
        assert math.hypot(x0 - c.x(), y0 - c.y()) < math.hypot(x1 - c.x(), y1 - c.y())
        turned = math.atan2(y0 - c.y(), x0 - c.x()) - math.atan2(b0 - c.y(), a0 - c.x())
        turned = (turned + math.pi) % math.tau - math.pi
        assert turned == pytest.approx(0.6 * w_in, abs=1e-6)      # the inner end carries the whole twist
    # parallax: the inner end follows the aperture's offset, the rim end stays put
    shifted = EyePose(T.eye.focus_strong, 0, 0, 0.1, -0.05, 0.0, 0, 0.0, IDLE, spin=0.3)
    moved = [s for g in renderer.ray_segments(c, dims, shifted, 0.6) for s in g]
    for (x0, y0, x1, y1), (m0, n0, m1, n1) in zip(twisted, moved):
        assert (m0 - x0, n0 - y0) == pytest.approx((0.1 * dims.R * w_in, -0.05 * dims.R * w_in), abs=1e-6)
        assert (m1, n1) == pytest.approx((x1, y1), abs=0.5)


# -- at work: the ring ---------------------------------------------------------------------------

def test_the_ring_runs_for_as_long_as_a_model_works_in_silence():
    eye = _turn()
    assert eye.sample(0.0).work == 0.0
    eye.sample(1.0)
    assert eye.sample(1.0).work == pytest.approx(1.0)
    for t in (30.0, 300.0, 644.0):                                          # ten minutes of thinking: still at work
        pose = eye.sample(t)
        assert pose.work == pytest.approx(1.0) and pose.activity == THINKING
        assert eye.animating(t) and not eye.calm(t)
    assert abs(eye.sample(300.4).orbit - eye.sample(300.0).orbit) > 0.2     # and it moves
    eye.on_generation_done(645.0)
    assert eye.sample(646.0).work == 0.0


def test_the_ring_gives_way_to_the_voice_and_comes_back_when_it_pauses():
    eye = _turn()
    eye.sample(1.0)
    eye.on_speech_start(1.0)                                                # the small model's first take is heard
    said = eye.sample(1.6)
    assert said.work == 0.0 and said.red == 0.0                             # the usual white of a voice, no blue
    eye.on_speech_end(4.0)                                                  # heard; the big model still thinks
    back = eye.sample(5.0)
    assert back.work == pytest.approx(1.0) and back.red == pytest.approx(1.0)
    assert back.intensity == pytest.approx(T.light.thinking, abs=1e-6)


def test_the_ring_is_the_same_at_any_frame_rate_and_still_with_reduced_motion():
    a, b = _turn(), _turn()
    for k in range(120):
        a.sample(k / 60)
    assert a.sample(2.0).orbit == b.sample(2.0).orbit
    still = EyeController(seed=3, reduced_motion=True)
    still.on_usable(-5.0)
    still.on_turn(0.0, "t")
    still.sample(0.5)
    assert still.sample(1.0).work == pytest.approx(1.0)                     # it shows, it does not move
    assert still.sample(1.0).orbit == still.sample(1.7).orbit


def test_the_ring_is_painted_inside_the_opening(qapp):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QImage, QPainter

    from arnold.ui.eye.renderer import EyeRenderer

    eye = _turn()
    eye.sample(1.0)
    pose = eye.sample(2.0)

    def paint(work: float) -> QImage:
        img = QImage(400, 400, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0xFF06080B)
        p = QPainter(img)
        pose.work = work
        EyeRenderer().paint_eye(p, QPointF(200, 200), DIMS, pose, 1.0)
        p.end()
        return img

    from arnold.ui.eye import geometry as EG

    DIMS = EG.dimensions(400, 400, T.eye)
    without, with_ring = paint(0.0), paint(1.0)
    limit = DIMS.opening(pose.focus) + 3
    changed = [(x, y) for y in range(400) for x in range(400) if without.pixel(x, y) != with_ring.pixel(x, y)]
    assert len(changed) > 100
    cx, cy = 200 + pose.hx * DIMS.R, 200 + pose.hy * DIMS.R
    assert max(math.hypot(x - cx, y - cy) for x, y in changed) <= limit


# -- kept pictures (0.68) ---------------------------------------------------------------------------------
def _eye_picture(renderer, pose, ratio=1.5, kept=True):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QImage, QPainter

    img = QImage(450, 450, QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(ratio)
    img.fill(QColor("#06080B"))
    p = QPainter(img)
    dims = G.dimensions(1000, 1000, T.eye)
    if kept:
        renderer.paint_eye(p, QPointF(150, 150), dims, pose, ratio)
    else:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer._paint_shell(p, QPointF(150, 150), dims, pose, pose.shell)
    p.end()
    return img


def _pose(**changes):
    from arnold.ui.eye.choreography import EyePose

    values = dict(focus=1.0, gx=0.0, gy=0.0, hx=0.0, hy=0.0, intensity=0.0, red=0.0, point_alpha=0.0, activity=IDLE)
    return EyePose(**{**values, **changes})


def test_the_rays_are_drawn_again_only_when_they_moved(qapp, monkeypatch):
    from arnold.ui.eye.renderer import EyeRenderer

    renderer, drawn = EyeRenderer(), []
    real = EyeRenderer._paint_rays
    monkeypatch.setattr(EyeRenderer, "_paint_rays", lambda self, *a, **k: (drawn.append(1), real(self, *a, **k))[1])
    for i in range(20):                                     # a drift of a hundredth of a pixel in all
        _eye_picture(renderer, _pose(hx=i * 1e-6, focus=1.0 + i * 1e-6))
    assert len(drawn) == 1
    for change in (dict(hx=0.02), dict(focus=0.9), dict(spin=0.1), dict(red=0.5), dict(shell=0.5)):
        before = len(drawn)
        _eye_picture(renderer, _pose(**change))
        assert len(drawn) == before + 1, change
    renderer.invalidate()                                   # the tuning changed
    _eye_picture(renderer, _pose(shell=0.5))
    assert len(drawn) == 7


@pytest.mark.parametrize("change", [{}, dict(hx=0.05, hy=-0.03), dict(focus=0.8), dict(spin=0.3, red=0.4)])
def test_the_kept_rays_look_like_freshly_drawn_ones(qapp, monkeypatch, change):
    from arnold.ui.eye.renderer import EyeRenderer

    monkeypatch.setattr(T.eye, "guide_min_d", 10_000.0)      # no guide lines: only the shell
    kept, fresh = _eye_picture(EyeRenderer(), _pose(**change)), _eye_picture(EyeRenderer(), _pose(**change), kept=False)
    worst = max(abs(kept.pixelColor(x, y).lightness() - fresh.pixelColor(x, y).lightness()) for x in range(0, 450, 3) for y in range(0, 450, 3))
    assert worst <= 3 and max(fresh.pixelColor(x, y).lightness() for x in range(0, 450, 3) for y in range(0, 450, 3)) > 60


def test_the_ground_behind_the_eye_is_painted_once(qapp, monkeypatch):
    from helpers import pump

    from arnold.ui import motion
    from arnold.ui.eye.renderer import EyeRenderer
    from arnold.ui.stage import Stage

    made = []
    real = EyeRenderer.paint_atmosphere
    monkeypatch.setattr(EyeRenderer, "paint_atmosphere", lambda self, *a, **k: (made.append(1), real(self, *a, **k))[1])
    stage = Stage(seed=1)
    stage.resize(800, 600)
    stage.show()
    stage.eye.on_usable(motion.clock())
    stage.kick()
    pump(qapp, 0.6)
    assert len(stage.paint_times) > 3 and len(made) == 1
    stage.resize(820, 600)
    pump(qapp, 0.1)
    assert len(made) == 2
    stage.close()


def test_the_eye_drifts_slower_while_another_program_is_in_front(qapp, monkeypatch):
    from arnold.ui import stage as S

    stage = S.Stage(seed=1)
    stage.resize(400, 300)
    stage.show()
    monkeypatch.setattr(stage.eye, "animating", lambda now: True)
    monkeypatch.setattr(stage.eye, "calm", lambda now: True)
    painted = []
    monkeypatch.setattr(stage, "update", lambda *a: painted.append(1))
    for front, least, most in ((True, 28, 31), (False, 10, 13)):
        monkeypatch.setattr(stage, "isActiveWindow", lambda front=front: front)
        painted.clear()
        stage._last_paint = 99.0
        for i in range(120):
            stage._tick(100.0 + i / 120)
        assert least <= len(painted) <= most, (front, len(painted))
    stage.close()
