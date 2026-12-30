"""One rule for the colours that tell things apart: groups on the map of notes, kinds of models.

A palette is three choices: a base hue (Arnold's own blue), how far the others spread from it, how strong they are. Every step
has the same strength, so none shouts; the hues step away from the base to both sides, the near ones first, so the picture stays
in the base's family and the far, warm ones are the exception. How light each step is, is not a matter of taste: it is solved
here, so that the two most alike of the eight are as far apart as they can be, for readers who see all colours and for those who
do not see red or green. Colour in OKLCH (equal steps look equal), colour blindness after Machado et al. (2009).

Charts fill whole areas, not dots: ``CHART`` keeps the hues and stays in the middle of the light, in an order that keeps
neighbours (and any two of the first four) apart. The page has the same eight (web/core.js; a test compares them).

Never more than eight: what comes after them is grey and has its name. Signals (warning, error, good) are not made here.
"""
from __future__ import annotations

import math
from functools import lru_cache
from itertools import combinations

from . import theme

HUE = 228.0                                                 # Arnold's blue
STEPS = 8
_AWAY = (0, -46, 44, -83, 82, -150, 127, 172)               # degrees from the base at full spread: near ones first, warm ones last
_CHROMA = 0.125
OTHER, PLAIN, ARNOLD = theme.MUTED, "#D5DEE6", theme.FOCUS  # beyond the eight; what is structure, not subject; Arnold's own hand

PRESETS = {                                                  # name: (title, base hue, spread, strength, what it is like)
    "arnold": ("Arnold", HUE, 1.0, 1.0, "Cool, with a few warm exceptions"),
    "tide": ("Tide", 190.0, 0.62, 0.92, "Water: green to violet"),
    "ember": ("Ember", 48.0, 0.58, 0.95, "Clay, sand, rose and moss"),
    "mist": ("Mist", HUE, 1.0, 0.5, "The first one at half strength"),
    "ink": ("One blue", HUE, 0.0, 0.9, "One hue from light to dark: here the names help"),
}

_PROTAN = ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998))
_DEUTAN = ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881))


# -- colour ------------------------------------------------------------------------------------------------------------------
def _linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gamma(c: float) -> float:
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _rgb(color: str) -> tuple[float, ...]:
    return tuple(_linear(int(color[i:i + 2], 16) / 255) for i in (1, 3, 5))


def _lab(rgb) -> tuple[float, float, float]:
    r, g, b = rgb
    l, m, s = (math.copysign(abs(x) ** (1 / 3), x) for x in (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b,
                                                              0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
                                                              0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b))
    return (0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s)


def oklch(light: float, chroma: float, hue: float) -> str:
    """The colour as "#RRGGBB"; what the screen cannot show loses strength, never its hue or lightness."""
    a, b = math.cos(math.radians(hue)), math.sin(math.radians(hue))
    while True:
        l, m, s = ((light + chroma * (u * a + v * b)) ** 3 for u, v in ((0.3963377774, 0.2158037573), (-0.1055613458, -0.0638541728), (-0.0894841775, -1.291485548)))
        rgb = (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
               -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s)
        if chroma <= 0 or all(-0.0005 <= x <= 1.0005 for x in rgb):
            return "#" + "".join(f"{round(255 * _gamma(min(1.0, max(0.0, x)))):02X}" for x in rgb)
        chroma -= 0.004


def _seen(color: str) -> tuple:
    """The colour as three eyes see it: all colours, without red, without green."""
    rgb = _rgb(color)
    return (_lab(rgb), *(_lab([min(1.0, max(0.0, sum(k * c for k, c in zip(row, rgb)))) for row in eye]) for eye in (_PROTAN, _DEUTAN)))


def apart(colors) -> tuple[float, float]:
    """How far apart the two most alike are: (for all eyes that see every colour, for the worse of the two colour-blind ones). About
    2 is just visible side by side; from 8 on two dots are told apart at a distance."""
    seen = [_seen(c) for c in colors]
    pairs = [[100 * math.dist(a[k], b[k]) for k in range(3)] for a, b in combinations(seen, 2)] or [[100.0] * 3]
    return min(p[0] for p in pairs), min(min(p[1:]) for p in pairs)


def tint(color: str, much: float, ground: str = theme.PANEL) -> str:
    """The ground with a breath of a colour in it: what a card shows of its kind."""
    return "#" + "".join(f"{round(int(ground[i:i + 2], 16) * (1 - much) + int(color[i:i + 2], 16) * much):02X}" for i in (1, 3, 5))


def contrast(color: str, ground: str = theme.PANEL) -> float:
    a, b = sorted((sum(k * c for k, c in zip((0.2126, 0.7152, 0.0722), _rgb(x))) for x in (color, ground)), reverse=True)
    return (a + 0.05) / (b + 0.05)


# -- the rule -----------------------------------------------------------------------------------------------------------------
@lru_cache(maxsize=64)
def steps(base: float = HUE, spread: float = 1.0, strength: float = 1.0) -> tuple[str, ...]:
    """The eight colours of a palette, the base first."""
    spread, chroma = min(1.0, max(0.0, spread)), _CHROMA * min(1.3, max(0.2, strength))
    low, high = 0.52 + 0.10 * spread, 0.92 - 0.06 * spread           # few hues need more room between light and dark
    fine = 12 if spread >= 0.3 else 7                                 # with one hue, eight even steps are the best there is
    levels = [low + (high - low) * i / fine for i in range(fine + 1)]
    table = [[oklch(l, chroma, (base + away * spread) % 360) for l in levels] for away in _AWAY]
    seen = [[_seen(c) for c in row] for row in table]

    def worst(pick) -> float:
        least = 1e9
        for (i, a), (j, b) in combinations(enumerate(pick), 2):
            x, y = seen[i][a], seen[j][b]
            least = min(least, 0.7 * math.dist(x[0], y[0]), math.dist(x[1], y[1]), math.dist(x[2], y[2]))
        return least

    best, found = -1.0, None
    for start in ((8, 0, 4, 12, 0, 4, 8, 0), (8, 2, 12, 5, 0, 10, 4, 7), (8, 12, 0, 3, 6, 10, 2, 5)):
        pick = [round(s * fine / 12) for s in start]
        score, moved = worst(pick), True
        while moved:                                                 # one step at a time, as long as it helps
            moved = False
            for i in range(1, STEPS):                                # (the base keeps its lightness: it is the accent)
                for level in range(len(levels)):
                    other = pick[:i] + [level] + pick[i + 1:]
                    value = worst(other)
                    if value > score + 1e-6:
                        pick, score, moved = other, value, True
        if score > best:
            best, found = score, pick
    return tuple(table[i][level] for i, level in enumerate(found))


# (which hue, how light): found by trying every order and lightness against apart(); tests/test_palette.py holds it to that
CHART = tuple(oklch(light, 0.115, (HUE + _AWAY[k]) % 360) for k, light in ((0, 0.70), (5, 0.73), (4, 0.58), (3, 0.58), (6, 0.73), (2, 0.58), (7, 0.58), (1, 0.70)))


def ramp(n: int, base: float = HUE, strength: float = 1.0) -> list[str]:
    """For what has an order (how sure, how new): one hue, from dim to bright."""
    return [oklch(0.46 + 0.42 * i / max(1, n - 1), _CHROMA * min(1.0, strength) * (0.62 + 0.38 * i / max(1, n - 1)), base) for i in range(n)]


def of(look: dict) -> tuple[str, ...]:
    """The palette of the saved look: a preset by its name, or the owner's own three choices."""
    _t, base, spread, strength, _w = PRESETS.get(str(look.get("preset")), ("", look.get("base", HUE), look.get("spread", 1.0), look.get("strength", 1.0), ""))
    return steps(round(float(base), 1), round(float(spread), 2), round(float(strength), 2))


def slots(names: list[str], known: dict, plain=()) -> dict[str, int]:
    """Which step each name has: the one it had before, a new name the first that is free, the ninth none (-1). A name keeps its
    colour when others come and go."""
    out = {n: int(known[n]) for n in names if n in known and n not in plain and -1 <= int(known[n]) < STEPS}
    for n in names:
        if n not in out and n not in plain:
            out[n] = next((s for s in range(STEPS) if s not in out.values()), -1)
    return out
