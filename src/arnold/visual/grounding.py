"""Which of a chart's values the web pages actually state (pure, no imports from Arnold).

A chart drawn from web results was labelled "Figures from <sites> (web, read by the model)" whatever
the model wrote. Measured with the 4B (0.22): asked for US productivity versus typical pay since 1948,
the pages it got stated only the 2024 index (398.8 and 242.9); it drew 1973, 1979 and 2014 points that
no page held (productivity 450 in 2014, then falling). The source line now says how many values the
pages state and that the rest are the model's estimates.

A value counts as stated when a number in the pages matches it (within 0.6 %, or within the rounding of
the value as drawn: 72.2 for a stated 72.24, never 0.25 for a stated 0.22), or when it is an
index built from a stated cumulative change (100 + 238.7 = 338.7), or a stated number in thousands,
millions or billions. The first point of a series may be its base (0 or 100). Year-like integers are not
counted as figures. A value chained from two stated changes is not recognised: it is reported as not
stated, which is what the label says ("not in the pages"), not that it is wrong.
"""
from __future__ import annotations

import re

_NUMBER = re.compile(r"(?<![\w.])[-\u2212]?\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\d])|(?<![\w.,])[-\u2212]?\d+(?:\.\d+)?(?![\d])")
_SCALES = (1.0, 1e3, 1e6, 1e9, 1e-3, 1e-6, 1e-9)


def stated_numbers(text: str) -> list[float]:
    out = []
    for m in _NUMBER.finditer(text or ""):
        token = m.group(0)
        plain = token.replace(",", "").replace("\u2212", "-")
        try:
            value = float(plain)
        except ValueError:
            continue
        if "." not in token and "," not in token and 1800 <= value <= 2100:
            continue                                     # a year, not a figure
        out.append(value)
    return out


def _half_unit(value: float) -> float:
    """Half a unit of the value's last decimal (72.2 -> 0.05, 0.241 -> 0.0005, 400 -> 0.5)."""
    text = f"{value:.6f}".rstrip("0")
    decimals = len(text.split(".")[1]) if "." in text else 0
    return 0.5 * 10 ** -decimals


def _close(a: float, b: float) -> bool:
    # a fixed 0.051 took a drawn 0.25 for a stated 0.22 on a 0-to-1 scale (the 27B's "Grok 4.20 at 0.25")
    return abs(a - b) <= max(_half_unit(a) * 1.02, 0.006 * abs(b))


def is_stated(value: float, numbers: list[float]) -> bool:
    for s in numbers:
        if _close(value, 100.0 + s):                     # an index from a cumulative change (+238.7 %)
            return True
        for k in _SCALES:
            if _close(value, s / k):
                return True
    return False


def _plots(spec: dict) -> list[dict]:
    if spec.get("kind") == "board":
        return [p for p in spec.get("panels") or [] if isinstance(p, dict) and p.get("kind") == "plot"]
    return [spec] if spec.get("kind") == "plot" else []


def count(spec: dict, material: str) -> tuple[int, int]:
    """(values the pages state, values drawn) over every plot in the visual."""
    numbers = stated_numbers(material)
    found = total = 0
    for plot in _plots(spec):
        for series in plot.get("series") or []:
            for i, v in enumerate(series.get("values") or []):
                if not isinstance(v, (int, float)) or isinstance(v, bool):
                    continue
                if i == 0 and v in (0, 100):
                    continue                             # the base of an index or of a change
                total += 1
                found += is_stated(float(v), numbers)
    return found, total


def figures(spec: dict) -> str:
    """The values of every plot in the visual, as text: material an edit of it may draw from again."""
    return " ".join(repr(float(v)) for plot in _plots(spec) for series in plot.get("series") or []
                    for v in series.get("values") or [] if isinstance(v, (int, float)) and not isinstance(v, bool))


def label_plots(spec: dict, source: str) -> None:
    """Set the source line of every plot in the visual (at most 96 characters, visual.schema.json)."""
    for plot in _plots(spec):
        plot["source"] = source[:96]


def label(found: int, total: int, hosts: list, pt: bool = False) -> str:
    """The source line for a chart whose values are not all in the pages ("" when they are)."""
    if total == 0 or found >= total:
        return ""
    names = ", ".join([h for h in hosts if h][:2])
    if found == 0:
        text = (f"Estimativas do modelo (nenhum valor está nas páginas de {names})" if pt else
                f"The model's estimates (no value is stated in the pages from {names})")
    else:
        text = (f"{found} de {total} valores de {names}; o resto estimado pelo modelo" if pt else
                f"{found} of {total} values from {names}; the rest estimated by the model")
    if len(text) > 96:                                   # visual.schema.json: a source is at most 96 characters
        names = ", ".join([h for h in hosts if h][:1])
        text = (f"{found} de {total} valores de {names}; o resto estimado pelo modelo" if pt else
                f"{found} of {total} values from {names}; the rest estimated by the model")
    return text[:96]


def label_notes(spec: dict, notes: str, pt: bool = False) -> bool:
    """The source line of each plot drawn from the owner's own notes, in place: how many of its values stand there. True when some do."""
    some = False
    for plot in _plots(spec):
        found, total = count(plot, notes)
        some = some or found > 0
        if found >= total:
            plot["source"] = "Das suas notas" if pt else "From your notes"
        elif found:
            plot["source"] = (f"{found} de {total} valores das suas notas; o resto estimado pelo modelo" if pt else
                              f"{found} of {total} values from your notes; the rest estimated by the model")
    return some


def apply(spec: dict, material: str, hosts: list, pt: bool = False) -> tuple[int, int]:
    """Rewrite the source line of each plot in place when some of its values are not in the pages."""
    numbers_found, numbers_total = 0, 0
    for plot in _plots(spec):
        found, total = count(plot, material)
        numbers_found, numbers_total = numbers_found + found, numbers_total + total
        text = label(found, total, hosts, pt)
        if text:
            plot["source"] = text
    return numbers_found, numbers_total
