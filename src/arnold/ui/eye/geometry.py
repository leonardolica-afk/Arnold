"""Pure geometry of the eye (no Qt): sizes from the stage, and the indexed point field.

The shell is a front-facing hemisphere mapped onto an annulus (ARNOLD_UI.md section 04).
Every sample of one depth row shares ``q``, ``u``, ``w`` and alpha, so a row is a circle of
radius ``R * rho`` centred on ``centre + w * h``: the renderer draws each row as one cached
unit polygon under a transform. Point identities never change; only the per-row radius and
offset move when the aperture focuses or follows a glance.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from ..motion import clamp, smoothstep
from ..tuning import Eye


@dataclass(frozen=True)
class Dimensions:
    D: float
    R: float
    base_opening: float      # px
    core_d: float            # px
    white_halo: float        # px
    red_halo: float          # px
    guide_extent: float      # px from centre

    def opening(self, focus_scale: float) -> float:
        return self.base_opening * focus_scale


def dimensions(stage_w: float, stage_h: float, eye: Eye) -> Dimensions:
    S = max(0.0, min(stage_w, stage_h))
    D = min(clamp(eye.size_ratio * S, eye.min_d, eye.max_d), eye.max_ratio * S)
    R = D / 2.0
    return Dimensions(D=D, R=R, base_opening=eye.opening * R,
                      core_d=clamp(eye.core_ratio * D, eye.core_min, eye.core_max),
                      white_halo=eye.white_halo * R, red_halo=eye.red_halo * R,
                      guide_extent=eye.guide_extent * R)


@dataclass(frozen=True)
class Row:
    q: float          # sin(theta): rest radius / R
    u: float          # 0 at the inner edge, 1 at the rim
    w: float          # how much the row follows the aperture (1 inner edge, 0 rim)
    alpha: float      # base opacity of the row's points
    tone: float       # 0 = mesh dark, 0.5 = mid, 1 = rim colour


def row_weight(u: float, eye: Eye) -> float:
    """0.9 for most rows, easing to 0.3 very close to the rim (overlapping samples)."""
    return eye.row_weight_inner - (eye.row_weight_inner - eye.row_weight_rim) * smoothstep(0.86, 1.0, u)


def build_rows(eye: Eye, rows: int) -> list[Row]:
    a0 = eye.opening
    theta0 = math.asin(a0)
    result: list[Row] = []
    for i in range(rows):
        theta = theta0 + (math.pi / 2 - theta0) * (i / (rows - 1))
        q = math.sin(theta)
        u = clamp((q - a0) / (1.0 - a0))
        w = 1.0 - smoothstep(0.0, 1.0, u)
        lip = eye.lip_amp * math.exp(-((u - eye.lip_center) ** 2) / eye.lip_width)
        alpha = row_weight(u, eye) * smoothstep(0.0, 0.09, u) * (eye.alpha_base + eye.alpha_gain * u * u + lip)
        if alpha <= 0.004:
            continue
        result.append(Row(q=q, u=u, w=w, alpha=min(1.0, alpha * eye.mesh_gain), tone=u))
    return result


def row_radius(row: Row, focus_scale: float, eye: Eye) -> float:
    """rho for a row: the inner edge moves with the aperture, the rim never does."""
    a0 = eye.opening
    return row.q + (a0 * focus_scale - a0) * row.w


def sample_angles(n: int, phase: float = 0.0) -> list[float]:
    return [phase + 2.0 * math.pi * k / n for k in range(n)]


def sample_bins(n: int, bins: int) -> list[int]:
    """Stable, gently varied per-sample weight bins (deterministic, no frame noise)."""
    if bins <= 1:
        return [0] * n
    out = []
    for k in range(n):
        h = (k * 2654435761) & 0xFFFFFFFF          # Knuth multiplicative hash: stable, well spread
        out.append((h >> 13) % bins)
    return out


def bin_weight(b: int, bins: int, jitter: float) -> float:
    if bins <= 1:
        return 1.0
    return 1.0 + jitter * ((b / (bins - 1)) * 2.0 - 1.0)


def samples_for(D: float, eye: Eye) -> int:
    """Fewer angular samples on small shells (keeps spacing, avoids clumping)."""
    if D >= 160:
        return eye.samples
    t = clamp((D - eye.min_d) / (160 - eye.min_d))
    return int(round(eye.min_samples + (eye.samples - eye.min_samples) * t))


def stroke_width(D: float, eye: Eye) -> float:
    """Ray stroke width: full width on large shells, thinner (never below stroke_min) on small."""
    return clamp(eye.stroke_width * D / eye.stroke_ref_d, min(eye.stroke_min, eye.stroke_width), eye.stroke_width)


def ray_count(D: float, eye: Eye) -> int:
    """Rays spaced so the gap at the rest opening is ``ray_gap`` stroke widths (balanced at any size)."""
    width = stroke_width(D, eye)
    inner = math.tau * eye.opening * D / 2.0
    return int(clamp(round(inner / (width * (1.0 + eye.ray_gap))), eye.min_rays, eye.samples))


def soft_limit(dx: float, dy: float, limit: float) -> tuple[float, float]:
    """Radially compress an offset so it approaches ``limit`` smoothly and never crosses it."""
    d = math.hypot(dx, dy)
    if d <= 1e-9 or limit <= 0:
        return (0.0, 0.0) if limit <= 0 else (dx, dy)
    knee = 0.75 * limit
    if d <= knee:
        return dx, dy
    span = limit - knee
    nd = knee + span * math.tanh((d - knee) / span)
    return dx * nd / d, dy * nd / d
