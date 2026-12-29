"""Every visual and motion parameter of the UI, in one place.

The values are the starting points of ``UI Kit/ARNOLD_UI.md`` (initial design choices to be
tuned by eye at real size). They can be changed without touching code: put a JSON file at
``<data dir>/ui_tuning.json`` with any subset of the groups below, for example::

    {"eye": {"size_ratio": 0.26, "rows": 38},
     "light": {"idle": 0.25},
     "glance": {"hold_ms": [900, 1400]}}

Settings → Appearance → "Reload tuning" (or restarting Arnold) applies it. Unknown keys are
ignored with a warning; values keep their type (a list stays a list, a number a number).
``python -m arnold.ui.tuning`` prints the full default file to start from.
"""
from __future__ import annotations

import dataclasses
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger(__name__)


@dataclass
class Eye:
    # D = min(clamp(size_ratio * S, min_d, max_d), max_ratio * S), S = short side of the stage
    size_ratio: float = 0.24
    min_d: float = 88.0
    max_d: float = 224.0
    max_ratio: float = 0.42
    opening: float = 0.54             # rest opening radius / R  (a0)
    focus_strong: float = 0.74        # focusScale at strong focus
    core_ratio: float = 0.032         # core diameter = clamp(core_ratio * D, core_min, core_max)
    core_min: float = 3.5
    core_max: float = 7.0
    white_halo: float = 0.34          # halo radius / R
    red_halo: float = 0.46
    # point field
    rows: int = 34                    # depth rows (26-42)
    samples: int = 148                # angular samples per row (80-156)
    min_samples: int = 72             # small/slow surfaces
    row_weight_inner: float = 0.9
    row_weight_rim: float = 0.3
    lip_amp: float = 0.25
    lip_center: float = 0.08
    lip_width: float = 0.003
    alpha_base: float = 0.21
    alpha_gain: float = 0.61
    alpha_bins: int = 3               # gently varied per-sample weights, batched
    alpha_jitter: float = 0.14        # +/- relative weight variation between bins
    point_size: float = 1.0           # px (cosmetic pen). Keep <= 1.0: Qt's fast point path; 1.15 is ~40x slower
    # rays (v3): each angular sample is one continuous stroke through the rows; 1 px dots vanished
    # on low-resolution and small screens. stroke_width <= 1 brings the dotted v2 mesh back.
    stroke_width: float = 3.0         # px at stroke_ref_d and above ...
    stroke_min: float = 1.5           # ... never thinner than this on small shells
    stroke_ref_d: float = 224.0
    ray_gap: float = 1.3              # gap between rays at the rest opening, in stroke widths
    min_rays: int = 28
    stroke_alpha: float = 0.62        # continuous strokes carry more light than dots: scaled down
    # the aperture as a camera diaphragm: contracting twists the rays (rifling) and densifies them
    aperture_twist: float = 0.6       # rad at the inner edge at strong focus (focus_strong); 0 = off
    aperture_alpha: float = 0.16      # relative shell opacity gain at strong focus (less when dilated)
    mesh_gain: float = 1.7            # overall shell brightness (1 px points need more alpha than 1.15 px)
    inner_falloff: float = 0.55       # strength of the soft dark falloff just inside the mesh
    # colours (sRGB hex; blended in linear light)
    mesh_dark: str = "#38516B"
    mesh_mid: str = "#8BAAC7"
    mesh_rim: str = "#D8EAFA"
    # atmosphere and guides
    atmosphere_center: str = "#0C131B"
    atmosphere_radius: float = 4.6    # x R, broad radial wash
    rim_glow: float = 0.11            # soft halo just outside the silhouette
    guide_rings: list = field(default_factory=lambda: [1.17, 1.52])
    guide_ring_alpha: float = 0.11
    hairline_from: float = 1.08       # crosshair hairlines start (x R) ...
    guide_extent: float = 1.8         # ... and stop (x R)
    hairline_alpha: float = 0.16
    tick_radii: list = field(default_factory=lambda: [1.17, 1.52, 1.71])
    registration_radius: float = 1.52
    registration_angles: list = field(default_factory=lambda: [36.6, 126.9, 216.7, 306.4])
    guide_dot_alpha: float = 0.45
    guide_min_d: float = 120.0        # below this shell diameter the guides are dropped first


@dataclass
class Light:
    white: str = "#F6FAFF"
    white_halo: str = "#B4D8FA"
    # the "active" light (thinking, generating); the names keep "red" for history, the colour is blue (0.04)
    red_center: str = "#D8EEFF"
    red_inner: str = "#2F86FF"
    red_outer: str = "#123A8F"
    idle: float = 0.165               # fixed white floor (0.22 until v2: 25 % dimmer at rest)
    listening: float = 0.28
    thinking: float = 0.52
    voice_gain: float = 1.375         # brightness = idle + voice_gain * envelope: the loudest voice peaks at
    #                                   1.54, 75 % above the 0.88 of v1 (above 1 the light overdrives)
    max_intensity: float = 1.6
    halo_gain: float = 0.85           # halo opacity at intensity 1
    overdrive_halo: float = 0.35      # per unit of intensity above 1: the halo grows by this (x radius)...
    overdrive_body: float = 0.45      # ... the body by this ...
    bloom: float = 0.32               # ... and a wide soft bloom of this opacity appears
    red_spill: float = 0.9            # warm spill on the mesh and opening at full red
    red_drift: float = 0.0            # +/- relative luminance drift in long red holds (ships off)


@dataclass
class Choreo:                         # milliseconds, see ARNOLD_UI.md section 05
    reveal_ms: float = 380
    ready_contract: float = 0.90
    ready_contract_ms: float = 230
    ready_release_ms: float = 520
    listen_aperture: float = 0.94
    listen_ms: float = 260
    cancel_light_ms: float = 220
    cancel_aperture_ms: float = 420
    think_color_ms: float = 230
    think_contract_ms: float = 280
    think_hold_ms: float = 100
    think_rest: float = 0.93
    think_release_ms: float = 450
    speak_color_ms: float = 150
    speak_aperture_ms: float = 420
    speak_center_ms: float = 260
    done_light_ms: float = 240
    done_aperture_ms: float = 460
    done_center_ms: float = 300
    stop_fade_ms: float = 200
    phase_aperture: float = 0.84
    phase_contract_ms: float = 230
    phase_release_ms: float = 440
    phase_spacing_ms: float = 2500
    work_in_ms: float = 420           # the working ring appears once the light has turned
    work_out_ms: float = 320
    work_period_s: float = 2.6        # one turn of the ring


@dataclass
class Glance:
    delay_ms: float = 550
    min_disp: float = 0.10            # x R
    max_disp: float = 0.20
    vertical: float = 0.32            # vertical offset as a fraction of the horizontal one (max)
    right_bias: float = 0.7           # probability of looking right first
    ease_ms: list = field(default_factory=lambda: [320, 460])
    hold_ms: list = field(default_factory=lambda: [800, 1600])
    return_ms: list = field(default_factory=lambda: [420, 620])
    stillness_ms: float = 1800        # minimum stillness before a subsequent glance
    repeat_chance: float = 0.45       # long turns: chance of another glance after the stillness
    trail_tau_ms: float = 70          # aperture centre smoothing time constant
    trail_ratio: float = 0.35         # aperture follows 35% of the point offset
    padding: float = 2.0              # px between the core and the opening edge
    organic: bool = True              # v3: the organic gaze (eye/gaze.py) replaces the scripted glance


@dataclass
class Touch:                          # the eye answers a press in the empty stage; the "off" state
    enabled: bool = True
    latency_ms: float = 80            # the iris starts to close with the glance (gaze.POINTER_LATENCY_S)
    press_focus: float = 0.8          # the opening contracts while held ...
    press_ms: float = 140
    release_ms: float = 520           # ... and relaxes when released
    off_shell: float = 0.5            # shell opacity while no model is loaded
    sleep_ms: float = 700
    wake_ms: float = 500


@dataclass
class Voice:
    floor_db: float = -48.0
    range_db: float = 36.0
    attack_ms: float = 65.0
    release_ms: float = 230.0
    stale_ms: float = 120.0
    window_ms: float = 30.0           # RMS window
    output_latency_ms: float = 60.0   # added to the sink's own buffer when mapping the playback cursor


@dataclass
class Speech:                         # the eye while Arnold talks (none of it with reduced motion)
    iris_gain: float = 0.06           # the opening widens with the voice (aperture x1.06 at full level)
    spin: float = 0.6                 # rad/s of twist at full level (inner rows most, the rim never) ...
    spin_relax_s: float = 0.8         # ... relaxing back with this time constant: ~0.35 rad while talking
    ripple_rise: float = 0.2          # an envelope rise this large within ripple_window_ms starts a ring
    ripple_window_ms: float = 90.0
    ripple_gap_ms: float = 240.0      # at most one new ring per gap
    ripple_ms: float = 950.0          # a ring's travel from the light to the edge of the opening
    ripple_alpha: float = 0.32


@dataclass
class Graphic:
    handoff_ms: float = 400
    reverse_carry: float = 0.25     # momentum kept when a handoff is reversed (close mid-appearance)
    corner_inset: float = 36.0
    corner_core: float = 5.0
    corner_halo: float = 21.0
    reveal_ms: float = 260
    stagger_ms: float = 80


@dataclass
class Layout:
    header_h: int = 56
    rail_w: int = 84
    rail_compact_w: int = 60
    rail_compact_below: int = 748     # window height below which the rail drops its labels
    chat_fraction: float = 0.34
    chat_min: int = 300
    stage_min: int = 360
    compact_below: int = 661          # available width below which chat and stage take turns
    compact_hysteresis: int = 24
    divider_hit: int = 10
    key_step: int = 16
    key_step_large: int = 48
    follow_tail_px: int = 48
    graphic_inset: int = 20


@dataclass
class Motion:
    drawer_settle_s: float = 0.32     # critically damped, time to 98 %
    nav_settle_s: float = 0.30
    page_in_ms: float = 230
    page_out_ms: float = 150
    page_travel: float = 8.0
    chrome_ms: float = 320
    chrome_travel: float = 8.0
    message_ms: float = 150
    message_lift: float = 5.0
    press_ms: float = 95
    release_ms: float = 160
    press_scale: float = 0.97
    hover_ms: float = 160
    composer_ms: float = 160
    dim_ms: float = 160


@dataclass
class Text:
    unspoken_alpha: float = 0.5       # streamed text not yet spoken
    highlight_ms: float = 90          # how quickly the spoken highlight catches up


@dataclass
class Tuning:
    eye: Eye = field(default_factory=Eye)
    light: Light = field(default_factory=Light)
    choreo: Choreo = field(default_factory=Choreo)
    glance: Glance = field(default_factory=Glance)
    voice: Voice = field(default_factory=Voice)
    speech: Speech = field(default_factory=Speech)
    touch: Touch = field(default_factory=Touch)
    graphic: Graphic = field(default_factory=Graphic)
    layout: Layout = field(default_factory=Layout)
    motion: Motion = field(default_factory=Motion)
    text: Text = field(default_factory=Text)

    def to_dict(self) -> dict:
        return dataclasses.asdict(self)


T = Tuning()          # the live instance every UI module reads
_listeners: list = []


def tuning_path() -> Path:
    from ..core.paths import data_dir

    return data_dir() / "ui_tuning.json"


def _coerce(default: Any, value: Any) -> Any:
    if isinstance(default, bool):
        return bool(value)
    if isinstance(default, int) and not isinstance(default, bool):
        return int(value)
    if isinstance(default, float):
        return float(value)
    if isinstance(default, str):
        return str(value)
    if isinstance(default, list):
        if not isinstance(value, list):
            raise TypeError("expected a list")
        return list(value)
    return value


def apply_overrides(target: Tuning, overrides: dict) -> list[str]:
    """Merge ``overrides`` into ``target``; returns the problems found (never raises)."""
    problems: list[str] = []
    if not isinstance(overrides, dict):
        return ["the tuning file must contain a JSON object"]
    for group_name, values in overrides.items():
        group = getattr(target, group_name, None)
        if group is None or not dataclasses.is_dataclass(group) or not isinstance(values, dict):
            problems.append(f"unknown group {group_name!r}")
            continue
        for key, value in values.items():
            if not hasattr(group, key) or key.startswith("_"):
                problems.append(f"unknown key {group_name}.{key}")
                continue
            try:
                setattr(group, key, _coerce(getattr(group, key), value))
            except (TypeError, ValueError) as exc:
                problems.append(f"{group_name}.{key}: {exc}")
    return problems


def reload(path: Optional[Path] = None) -> list[str]:
    """Reset to defaults, apply the user's tuning file, notify listeners."""
    global T
    fresh = Tuning()
    problems: list[str] = []
    path = path or tuning_path()
    if path.is_file():
        try:
            problems = apply_overrides(fresh, json.loads(path.read_text(encoding="utf-8-sig")))
        except (OSError, ValueError) as exc:
            problems = [f"could not read {path.name}: {exc}"]
    # mutate in place so modules holding a reference to a group see the new values
    for f in dataclasses.fields(Tuning):
        current, new = getattr(T, f.name), getattr(fresh, f.name)
        for g in dataclasses.fields(type(current)):
            setattr(current, g.name, getattr(new, g.name))
    for problem in problems:
        log.warning("ui tuning: %s", problem)
    for listener in list(_listeners):
        try:
            listener()
        except Exception:  # noqa: BLE001
            log.exception("tuning listener failed")
    return problems


def subscribe(listener) -> None:
    _listeners.append(listener)


def unsubscribe(listener) -> None:
    if listener in _listeners:
        _listeners.remove(listener)


if __name__ == "__main__":
    print(json.dumps(Tuning().to_dict(), indent=2))
