"""Pure drawing of the eye from a pose and cached geometry (Qt, no subscriptions, no logic).

Layers (ARNOLD_UI.md section 04), back to front:
    atmosphere   broad radial wash (cached image per radius and device ratio)
    guides       two whisper-thin rings, hairlines that stop short of the rim, ticks and
                 registration points, plus the soft rim glow (cached per radius)
    shell        the point field: one cached unit polygon per weight bin, drawn per row
                 under a transform (radius, aperture offset and the speaking twist change;
                 identities don't)
    orbit        while a model works, two comets run round the opening (additive)
    ripples      while speaking, thin rings travel from the light to the opening (additive)
    spill        localized warm light around a red point (additive)
    light        halo, body and a tiny sharp heart (additive halo); above intensity 1 a loud
                 voice overdrives it: larger halo and body plus a wide bloom

Colours are mixed in linear light and clamped, so the white-to-red travel never passes
through a muddy grey.
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QImage, QPainter, QPainterPath, QPen, QPolygonF,
                           QRadialGradient, QTransform)

from ..blit import blit, plain
from ..motion import clamp, smoothstep
from ..tuning import T
from . import geometry as G
from .choreography import EyePose


# -- colour in linear light ------------------------------------------------------------------
def _to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _to_srgb(c: float) -> float:
    c = clamp(c)
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


@lru_cache(maxsize=64)
def linear(hex_color: str) -> tuple[float, float, float]:
    q = QColor(hex_color)
    return _to_linear(q.redF()), _to_linear(q.greenF()), _to_linear(q.blueF())


def mix(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def qcolor(lin: tuple, alpha: float = 1.0) -> QColor:
    return QColor.fromRgbF(_to_srgb(lin[0]), _to_srgb(lin[1]), _to_srgb(lin[2]), clamp(alpha))


_DITHER: dict = {}


def dither_tile(size: int = 64) -> QImage:
    """A fixed (seeded) noise tile: each pixel adds 0, 1 or 2 code values of light."""
    if size not in _DITHER:
        import random

        rng = random.Random(7)
        img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
        for y in range(size):
            for x in range(size):
                v = rng.choice((0, 1, 1, 2))
                img.setPixel(x, y, (v << 24) | (v << 16) | (v << 8) | v)
        _DITHER[size] = img
    return _DITHER[size]


def dither_pixmap(size: int = 64):
    from PySide6.QtGui import QPixmap

    key = ("pixmap", size)
    if key not in _DITHER:
        _DITHER[key] = QPixmap.fromImage(dither_tile(size))
    return _DITHER[key]


def aperture_contraction(focus: float) -> float:
    """-1 .. 1: how far the aperture is contracted (1 at strong focus, negative when dilated)."""
    span = max(1e-6, 1.0 - T.eye.focus_strong)
    return clamp((1.0 - focus) / span, -1.0, 1.0)


def tone_color(tone: float) -> tuple:
    """Mesh colour by depth: dark -> mid -> rim."""
    e = T.eye
    if tone < 0.5:
        return mix(linear(e.mesh_dark), linear(e.mesh_mid), tone / 0.5)
    return mix(linear(e.mesh_mid), linear(e.mesh_rim), (tone - 0.5) / 0.5)


class EyeRenderer:
    def __init__(self) -> None:
        self._rows_key = None
        self._rows: list[G.Row] = []
        self._polys_key = None
        self._polys: list[QPolygonF] = []
        self._rays: list = []
        self._guides_key = None
        self._guides: Optional[QImage] = None
        self._atmo_key = None
        self._atmo: Optional[QImage] = None
        self._ground: Optional[tuple] = None         # (what it was made for, canvas + atmosphere + dither as one picture)
        self._shell: Optional[tuple] = None          # (where everything stood, the rays as a picture)

    def invalidate(self) -> None:
        """Tuning changed: drop every cache."""
        self._rows_key = self._polys_key = self._guides_key = self._atmo_key = self._ground = self._shell = None

    # -- caches ---------------------------------------------------------------------------
    def rows(self) -> list[G.Row]:
        key = (T.eye.rows, T.eye.opening, T.eye.mesh_gain, T.eye.lip_amp, T.eye.alpha_gain, T.eye.alpha_base)
        if key != self._rows_key:
            self._rows = G.build_rows(T.eye, T.eye.rows)
            self._rows_key = key
        return self._rows

    def polygons(self, n: int) -> list[QPolygonF]:
        bins = max(1, T.eye.alpha_bins)
        key = (n, bins)
        if key != self._polys_key:
            angles = G.sample_angles(n, phase=math.pi / n)
            which = G.sample_bins(n, bins)
            polys = [QPolygonF() for _ in range(bins)]
            for ang, b in zip(angles, which):
                polys[b].append(QPointF(math.cos(ang), math.sin(ang)))
            self._polys = polys
            self._polys_key = key
        return self._polys

    def _guides_image(self, R: float, dpr: float) -> QImage:
        e = T.eye
        key = (round(R * 4) / 4, dpr, tuple(e.guide_rings), e.guide_extent, e.hairline_from, e.rim_glow,
               e.guide_ring_alpha, e.hairline_alpha, tuple(e.registration_angles), e.registration_radius,
               tuple(e.tick_radii), e.guide_dot_alpha, e.mesh_mid)
        if key == self._guides_key and self._guides is not None:
            return self._guides
        half = e.guide_extent * R + 8
        size = int(math.ceil(2 * half * dpr))
        img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QPointF(half, half)
        mid = linear(e.mesh_mid)
        # soft rim glow (just outside the silhouette) and atmosphere close to the shell
        if e.rim_glow > 0:
            g = QRadialGradient(c, 1.55 * R)
            g.setColorAt(0.0, qcolor(mid, 0.0))
            g.setColorAt(0.55, qcolor(mid, 0.0))
            g.setColorAt(0.645, qcolor(mid, e.rim_glow))
            g.setColorAt(0.74, qcolor(mid, e.rim_glow * 0.35))
            g.setColorAt(1.0, qcolor(mid, 0.0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawEllipse(c, 1.55 * R, 1.55 * R)
        pen = QPen(qcolor(mid, e.guide_ring_alpha))
        pen.setWidthF(0.8)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for ring in e.guide_rings:
            p.drawEllipse(c, ring * R, ring * R)
        pen = QPen(qcolor(mid, e.hairline_alpha))
        pen.setWidthF(0.8)
        p.setPen(pen)
        a, b = e.hairline_from * R, e.guide_extent * R
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            p.drawLine(QPointF(c.x() + dx * a, c.y() + dy * a), QPointF(c.x() + dx * b, c.y() + dy * b))
        p.setPen(Qt.PenStyle.NoPen)
        dot = qcolor(linear(e.mesh_rim), e.guide_dot_alpha)
        p.setBrush(dot)
        for r in e.tick_radii:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                p.drawEllipse(QPointF(c.x() + dx * r * R, c.y() + dy * r * R), 0.95, 0.95)
        for ang in e.registration_angles:
            t = math.radians(ang)
            p.drawEllipse(QPointF(c.x() + math.cos(t) * e.registration_radius * R,
                                  c.y() + math.sin(t) * e.registration_radius * R), 1.15, 1.15)
        p.end()
        self._guides, self._guides_key = plain(img), key
        return img

    def _atmosphere_image(self, R: float, dpr: float) -> QImage:
        e = T.eye
        key = (round(R), dpr, e.atmosphere_center, e.atmosphere_radius)
        if key == self._atmo_key and self._atmo is not None:
            return self._atmo
        rad = max(80.0, e.atmosphere_radius * R)
        size = int(math.ceil(2 * rad * dpr))
        img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        g = QRadialGradient(QPointF(rad, rad), rad)
        center = linear(e.atmosphere_center)
        for i in range(25):                       # smooth falloff, densely sampled (no Mach bands)
            s = i / 24
            alpha = math.exp(-((s / 0.42) ** 2)) * (1.0 - smoothstep(0.7, 1.0, s))
            g.setColorAt(s, qcolor(center, alpha))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(QPointF(rad, rad), rad, rad)
        p.end()
        self._atmo, self._atmo_key = plain(img), key
        return img

    # -- drawing ----------------------------------------------------------------------------
    def paint_atmosphere(self, p: QPainter, center: QPointF, dims: G.Dimensions, dpr: float,
                         region: Optional[QRectF] = None) -> None:
        img = self._atmosphere_image(dims.R, dpr)
        half = img.width() / dpr / 2
        blit(p, QPointF(center.x() - half, center.y() - half), img, dpr)
        if region is not None:
            # the wash spans ~10 code values over hundreds of pixels: dither the steps away
            # (fixed tile anchored at the widget origin, so partial repaints line up)
            p.fillRect(region, QBrush(dither_pixmap()))

    def paint_ground(self, p: QPainter, size: QSize, center: QPointF, dims: G.Dimensions, dpr: float, canvas: QColor) -> None:
        """Everything behind the eye. It never moves, so it is one opaque picture and each frame copies a piece of it."""
        key = (size.width(), size.height(), center.x(), center.y(), dims.R, dpr, canvas.rgb())
        if self._ground is None or self._ground[0] != key:
            img = QImage(math.ceil(size.width() * dpr), math.ceil(size.height() * dpr), QImage.Format.Format_RGB32)
            img.setDevicePixelRatio(dpr)
            img.fill(canvas)
            q = QPainter(img)
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            self.paint_atmosphere(q, center, dims, dpr, QRectF(0, 0, size.width(), size.height()))
            q.end()
            self._ground = (key, plain(img))
        blit(p, QPointF(0, 0), self._ground[1], dpr)

    def paint_eye(self, p: QPainter, center: QPointF, dims: G.Dimensions, pose: EyePose, dpr: float,
                  shell_alpha: float = 1.0, point_alpha: float = 1.0) -> None:
        e = T.eye
        R = dims.R
        shell_alpha *= pose.shell             # dimmed while the eye is off (no model)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if shell_alpha > 0.002:
            guide_alpha = shell_alpha * smoothstep(0.8 * e.guide_min_d, e.guide_min_d, dims.D)
            if guide_alpha > 0.002:
                img = self._guides_image(R, dpr)
                half = img.width() / dpr / 2
                p.setOpacity(guide_alpha)
                blit(p, QPointF(center.x() - half, center.y() - half), img, dpr)
                p.setOpacity(1.0)
            if e.stroke_width > 1.0:
                self._paint_kept_shell(p, center, dims, pose, shell_alpha, dpr)
            else:
                self._paint_shell(p, center, dims, pose, shell_alpha)
        if point_alpha > 0.002 and pose.point_alpha > 0.002:
            if pose.work > 0.002:
                self.paint_orbit(p, QPointF(center.x() + pose.hx * R, center.y() + pose.hy * R),
                                 dims.opening(pose.focus) * 0.88, pose, point_alpha * pose.point_alpha)
            if pose.ripples:
                self.paint_ripples(p, self.light_position(center, dims, pose), dims, pose,
                                   point_alpha * pose.point_alpha)
            self.paint_light(p, self.light_position(center, dims, pose), dims, pose.intensity, pose.red,
                             point_alpha * pose.point_alpha, dims.white_halo, dims.red_halo, dims.core_d,
                             spill=shell_alpha)
        p.restore()

    def light_position(self, center: QPointF, dims: G.Dimensions, pose: EyePose) -> QPointF:
        """The light leads; it stays inside the opening (soft radial limit, core included)."""
        R = dims.R
        gx, gy, hx, hy = pose.gx * R, pose.gy * R, pose.hx * R, pose.hy * R
        limit = dims.opening(pose.focus) - dims.core_d / 2 - T.glance.padding
        dx, dy = G.soft_limit(gx - hx, gy - hy, max(0.0, limit))
        return QPointF(center.x() + hx + dx, center.y() + hy + dy)

    def _paint_kept_shell(self, p: QPainter, center: QPointF, dims: G.Dimensions, pose: EyePose, shell_alpha: float,
                          dpr: float) -> None:
        """The rays, drawn again only when one of their ends has moved by a quarter of a pixel of the screen or their light
        by a step nobody sees: at rest they drift by less from one frame to the next, and drawing them is most of the
        eye's work (3.6 of 4.2 ms)."""
        e, R, fine = T.eye, dims.R, 4.0 * dpr
        rows = self.rows()
        opening = R * G.row_radius(rows[0], pose.focus, e)
        half = 1.15 * R + 8.0
        at = QPointF(math.floor((center.x() - half) * dpr) / dpr, math.floor((center.y() - half) * dpr) / dpr)
        stands = (R, dpr, center.x() - at.x(), center.y() - at.y(), round(pose.hx * R * fine), round(pose.hy * R * fine),
                  round(opening * fine), round((pose.spin + e.aperture_twist * aperture_contraction(pose.focus)) * opening * fine),
                  round(pose.red * 64), round(shell_alpha * 128))
        if self._shell is None or self._shell[0] != stands:
            side = math.ceil(2.0 * half * dpr) + 2
            img = QImage(side, side, QImage.Format.Format_ARGB32_Premultiplied)
            img.setDevicePixelRatio(dpr)
            img.fill(Qt.GlobalColor.transparent)
            q = QPainter(img)
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            self._paint_shell(q, center - at, dims, pose, shell_alpha)
            q.end()
            self._shell = (stands, plain(img))
        blit(p, at, self._shell[1], dpr)

    def _paint_shell(self, p: QPainter, center: QPointF, dims: G.Dimensions, pose: EyePose,
                     shell_alpha: float) -> None:
        e = T.eye
        R = dims.R
        rows = self.rows()
        n = G.samples_for(dims.D, e)
        polys = self.polygons(n)
        bins = len(polys)
        base = p.transform()
        hx, hy = pose.hx * R, pose.hy * R
        opening = dims.opening(pose.focus)
        # faint falloff just inside the mesh eases the inner boundary
        if e.inner_falloff > 0:
            oc = QPointF(center.x() + hx, center.y() + hy)
            g = QRadialGradient(oc, opening * 1.08)
            dark = linear(e.mesh_dark)
            g.setColorAt(0.0, qcolor(dark, 0.0))
            g.setColorAt(0.62, qcolor(dark, 0.0))
            g.setColorAt(0.93, qcolor(dark, 0.10 * e.inner_falloff * shell_alpha))
            g.setColorAt(1.0, qcolor(dark, 0.0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawEllipse(oc, opening * 1.08, opening * 1.08)
        warm = linear(T.light.red_outer)
        contraction = aperture_contraction(pose.focus)
        shell_alpha *= max(0.0, 1.0 + e.aperture_alpha * contraction)
        twist = e.aperture_twist * contraction
        if e.stroke_width > 1.0:
            self._paint_rays(p, center, dims, pose, shell_alpha, twist, warm)
            return
        pen = QPen()
        pen.setCosmetic(True)
        pen.setWidthF(e.point_size)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for row in rows:
            rho = G.row_radius(row, pose.focus, e)
            radius = R * rho
            cx, cy = center.x() + row.w * hx, center.y() + row.w * hy
            lin = tone_color(row.tone)
            if pose.red > 0.001:   # inner rows catch a little of the warm light
                lin = mix(lin, warm, pose.red * T.light.red_spill * 0.55 * (1.0 - row.u) ** 1.5)
            if pose.spin or twist:
                # the speaking twist and the aperture's rifling: inner rows turn, the rim (w = 0) stays put
                a = (pose.spin + twist) * row.w
                c, s = math.cos(a) * radius, math.sin(a) * radius
                p.setTransform(QTransform(c, s, -s, c, cx, cy) * base)
            else:
                p.setTransform(QTransform(radius, 0, 0, radius, cx, cy) * base)
            for b, poly in enumerate(polys):
                pen.setColor(qcolor(lin, row.alpha * G.bin_weight(b, bins, e.alpha_jitter) * shell_alpha))
                p.setPen(pen)
                p.drawPoints(poly)
        p.setTransform(base)

    def _ray_angles(self, n: int, bins: int) -> list[list[tuple[float, float]]]:
        key = ("rays", n, bins)
        if key != self._polys_key:
            angles = G.sample_angles(n, phase=math.pi / n)
            which = G.sample_bins(n, bins)
            groups: list[list[tuple[float, float]]] = [[] for _ in range(bins)]
            for ang, b in zip(angles, which):
                groups[b].append((math.cos(ang), math.sin(ang)))
            self._rays = groups
            self._polys_key = key
        return self._rays

    def ray_segments(self, center: QPointF, dims: G.Dimensions, pose: EyePose,
                     twist: float) -> list[list[tuple[float, float, float, float]]]:
        """Every ray as ONE straight segment (x0, y0, x1, y1), grouped by opacity bin.

        The inner end follows the aperture: it is turned by the speaking spin and the rifling twist
        and shifted by the parallax; the rim end never moves. Joining the two ends with a straight
        line keeps the strokes straight while the iris spirals (aperture blades), instead of
        bending each ray into an S through the rows, which looked distorted near the rim."""
        e = T.eye
        R = dims.R
        rows = self.rows()
        groups = self._ray_angles(G.ray_count(dims.D, e), max(1, e.alpha_bins))
        hx, hy = pose.hx * R, pose.hy * R
        ends = []
        for row in (rows[0], rows[-1]):
            radius = R * G.row_radius(row, pose.focus, e)
            a = (pose.spin + twist) * row.w
            ends.append((center.x() + row.w * hx, center.y() + row.w * hy,
                         radius * math.cos(a), radius * math.sin(a)))
        (ix, iy, ic, is_), (ox, oy, oc, os_) = ends
        return [[(ix + ic * c - is_ * s, iy + ic * s + is_ * c, ox + oc * c - os_ * s, oy + oc * s + os_ * c)
                 for c, s in rays] for rays in groups]

    def _paint_rays(self, p: QPainter, center: QPointF, dims: G.Dimensions, pose: EyePose,
                    shell_alpha: float, twist: float, warm: tuple) -> None:
        """Each ray is one round-capped straight stroke (ray_segments); a radial gradient on the
        pen gives every row its own tone and opacity. One stroked path per opacity bin: a handful of
        C++ calls whatever the ray count."""
        e = T.eye
        R = dims.R
        rows = self.rows()
        if len(rows) < 2:
            return
        width = G.stroke_width(dims.D, e)
        bins = max(1, e.alpha_bins)
        groups = self.ray_segments(center, dims, pose, twist)
        stops = []
        outer = R * max(G.row_radius(r, pose.focus, e) for r in rows) + width
        for row in rows:
            lin = tone_color(row.tone)
            if pose.red > 0.001:
                lin = mix(lin, warm, pose.red * T.light.red_spill * 0.55 * (1.0 - row.u) ** 1.5)
            stops.append((R * G.row_radius(row, pose.focus, e) / outer, lin, row.alpha))
        stops.sort(key=lambda x: x[0])
        p.setBrush(Qt.BrushStyle.NoBrush)
        for b, rays in enumerate(groups):
            if not rays:
                continue
            path = QPainterPath()
            for x0, y0, x1, y1 in rays:
                path.moveTo(x0, y0)
                path.lineTo(x1, y1)
            k = G.bin_weight(b, bins, e.alpha_jitter) * shell_alpha * e.stroke_alpha
            grad = QRadialGradient(center, outer)
            grad.setColorAt(0.0, qcolor(stops[0][1], 0.0))
            for t, lin, alpha in stops:
                grad.setColorAt(min(1.0, max(0.0, t)), qcolor(lin, min(1.0, alpha * k)))
            pen = QPen(QBrush(grad), width)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.strokePath(path, pen)

    def paint_orbit(self, p: QPainter, pos: QPointF, r: float, pose: EyePose, alpha: float) -> None:
        """The working ring: a bright comet and a fainter one across from it, each with a long tail. ``orbit`` is the
        head's place (clockwise from three o'clock)."""
        strength = pose.work * alpha
        if strength <= 0.002 or r < 2.0:
            return
        L = T.light
        head, tail = linear(L.red_center), linear(L.red_inner)
        width = max(1.1, r * 0.022)
        rect = QRectF(pos.x() - r, pos.y() - r, 2 * r, 2 * r)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for turn, length, share in ((0.0, 0.60, 1.0), (math.pi, 0.30, 0.38)):
            # Qt measures counter-clockwise: the tail lies behind a clockwise head, so it runs along rising angles
            angle = -math.degrees(pose.orbit + turn)
            for wide, glow in ((3.4, 0.16), (1.0, 0.95)):
                a = strength * share * glow
                g = QConicalGradient(pos, angle)
                g.setColorAt(0.0, qcolor(head, a))
                g.setColorAt(length * 0.12, qcolor(mix(head, tail, 0.55), a * 0.80))
                g.setColorAt(length * 0.45, qcolor(tail, a * 0.34))
                g.setColorAt(length, qcolor(tail, 0.0))
                g.setColorAt(0.95, qcolor(tail, 0.0))
                g.setColorAt(0.951, qcolor(head, a))          # under the round end of the stroke
                g.setColorAt(1.0, qcolor(head, a))
                pen = QPen(QBrush(g), width * wide)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                p.setPen(pen)
                p.drawArc(rect, round(angle * 16), round(360 * length * 16))
        p.restore()

    def paint_ripples(self, p: QPainter, pos: QPointF, dims: G.Dimensions, pose: EyePose, alpha: float) -> None:
        """Rings leaving the light at the voice's onsets, fading as they reach the opening's edge."""
        sp = T.speech
        start = dims.core_d
        end = max(start + 2.0, dims.opening(pose.focus) * 0.96)
        col = mix(linear(T.light.white_halo), linear(T.light.white), 0.35)
        strength = min(1.0, pose.intensity) * alpha * sp.ripple_alpha * (1.0 - pose.red)
        if strength <= 0.002:
            return
        p.save()
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        p.setBrush(Qt.BrushStyle.NoBrush)
        pen = QPen()
        pen.setCosmetic(True)
        for phase in pose.ripples:
            eased = 1.0 - (1.0 - phase) ** 2                  # leaves quickly, slows near the edge
            r = start + (end - start) * eased
            pen.setWidthF(1.6 - 0.8 * phase)
            pen.setColor(qcolor(col, strength * (1.0 - phase) ** 1.5))
            p.setPen(pen)
            p.drawEllipse(pos, r, r)
        p.restore()

    def paint_light(self, p: QPainter, pos: QPointF, dims: Optional[G.Dimensions], intensity: float, red: float,
                    alpha: float, white_halo: float, red_halo: float, core_d: float, spill: float = 1.0) -> None:
        L = T.light
        I = clamp(intensity, 0.0, L.max_intensity)
        over = max(0.0, I - 1.0)                               # a loud voice overdrives the light
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        # localized warm spill (red only)
        if red > 0.002 and spill > 0.002:
            sr = red_halo * 1.25
            a = red * L.red_spill * (0.35 + 0.65 * I) * alpha * spill
            g = QRadialGradient(pos, sr)
            outer = linear(L.red_outer)
            g.setColorAt(0.0, qcolor(outer, a))
            g.setColorAt(0.45, qcolor(outer, a * 0.45))
            g.setColorAt(1.0, qcolor(outer, 0.0))
            p.setBrush(g)
            p.drawEllipse(pos, sr, sr)
        # halo (wide, near-transparent) and body
        halo_r = (white_halo + (red_halo - white_halo) * red) * (1.0 + L.overdrive_halo * over)
        halo_col = mix(linear(L.white_halo), linear(L.red_inner), red)
        if over > 0.001 and L.bloom > 0:
            bloom_r = halo_r * 1.6
            b = L.bloom * over * alpha
            g = QRadialGradient(pos, bloom_r)
            g.setColorAt(0.0, qcolor(halo_col, b * 0.5))
            g.setColorAt(0.35, qcolor(halo_col, b * 0.22))
            g.setColorAt(1.0, qcolor(halo_col, 0.0))
            p.setBrush(g)
            p.drawEllipse(pos, bloom_r, bloom_r)
        a = L.halo_gain * I * alpha
        g = QRadialGradient(pos, halo_r)
        g.setColorAt(0.0, qcolor(halo_col, a * 0.55))
        g.setColorAt(0.18, qcolor(halo_col, a * 0.30))
        g.setColorAt(0.5, qcolor(halo_col, a * 0.08))
        g.setColorAt(1.0, qcolor(halo_col, 0.0))
        p.setBrush(g)
        p.drawEllipse(pos, halo_r, halo_r)
        body_r = max(core_d * 1.6, 4.0) * (1.0 + L.overdrive_body * over)
        body_col = mix(linear(L.white), linear(L.red_inner), red)
        g = QRadialGradient(pos, body_r)
        g.setColorAt(0.0, qcolor(body_col, min(1.0, (0.25 + 0.9 * I) * alpha)))
        g.setColorAt(0.45, qcolor(body_col, min(1.0, (0.10 + 0.45 * I) * alpha)))
        g.setColorAt(1.0, qcolor(body_col, 0.0))
        p.setBrush(g)
        p.drawEllipse(pos, body_r, body_r)
        # tiny sharp heart (constant diameter)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        heart = mix(linear(L.white), linear(L.red_center), red)
        p.setBrush(qcolor(heart, min(1.0, (0.45 + 1.3 * I) * alpha)))
        p.drawEllipse(pos, core_d / 2, core_d / 2)
        p.restore()

    def eye_rect(self, center: QPointF, dims: G.Dimensions) -> QRectF:
        half = max(T.eye.guide_extent, 1.6) * dims.R + 10
        return QRectF(center.x() - half, center.y() - half, 2 * half, 2 * half)
