"""Companions: a second and a third view of what a reply shows, made from the visual itself (pure, no Qt, no model).

One picture shows one side of a thing. Beside a chart Arnold puts how much it changed and the figures themselves;
beside a molecule, what its weight is made of; beside a function, the same formula to play with. Nothing here is
invented: every companion is worked out from the numbers, places or formula the first view holds (or from a fixed
table of physics), so it is exact, there at once, and costs no model a second of work.

``companions(spec, lang, want)`` gives up to ``want`` further views, best first ([] when there is nothing honest to
add). ``complete`` puts them on one stage with the visual; ``edited`` works them out again after a change to the view
they came from.
"""
from __future__ import annotations

import logging
import math
import re
from typing import Any, Callable, Iterable, Optional

from . import charts, data, expr, labs, logic_expr, sets, space, templates, tours
from .spec import VisualError, checked_proposal

log = logging.getLogger(__name__)

WANT = 2                                  # views added to the first one: three in all


def _t(text: str, lang: str) -> str:
    return labs.tr(text, lang)


def _tidy(v: float) -> float:
    """A worked-out number without the dust of floating point: six significant digits."""
    v = float(f"{v:.6g}")
    return int(v) if v.is_integer() and abs(v) < 1e15 else v


def _clip(text: str, n: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


def _worked_out(source: str, lang: str) -> str:
    """Where derived figures come from: the first view's source, said to be calculated from."""
    return _clip(_t("Worked out from the chart beside it~Calculado a partir do gráfico ao lado", lang) + (f" ({source})" if source else ""), 96)


# -- figures by category ---------------------------------------------------------------------------------------------
class _Figures:
    """The numbers of a chart in one form: labels, and one or more named series over them."""

    def __init__(self, labels: list[str], series: list[tuple[str, list[float]]], unit: str, source: str, illustrative: bool, ordered: bool, title: str):
        self.labels, self.series, self.unit, self.source = labels, series, unit, source
        self.illustrative, self.ordered, self.title = illustrative, ordered, title
        self.comparable = sum("%" in n for n, _ in series) in (0, len(series))     # (revenue minus a margin in percent means nothing)

    @property
    def single(self) -> list[float]:
        return self.series[0][1]


_BY_CATEGORY = {"bar", "bar_horizontal", "bar_grouped", "bar_stacked", "line", "area", "area_stacked", "combo", "radar", "polar_bar", "pareto", "dumbbell",
                "lollipop", "dot_plot", "slope", "step", "spline", "bar_percent", "stream", "bump_area", "radial_bar", "small_multiples", "marimekko", "horizon"}
_IN_TIME = {"line", "area", "area_stacked", "step", "spline", "stream", "bump_area", "horizon"}
_PARTS = ("pie", "donut", "rose", "treemap", "sunburst", "waffle", "semi_donut", "voronoi", "circle_pack", "dendrogram", "proportional", "pictogram")
_YEAR = re.compile(r"^\s*(?:c\.?\s*)?-?\d{3,4}s?\s*$")


def _figures(spec: dict) -> Optional[_Figures]:
    kind, unit = spec.get("kind"), str(spec.get("unit") or "")
    common = (unit, str(spec.get("source") or ""), bool(spec.get("illustrative")))
    if kind == "chart":
        labels = [p["label"] for p in spec["points"]]
        if unit in ("value", "valor", "values", "valores"):
            common = ("", *common[1:])
        return _Figures(labels, [(_clip(spec["title"], 32), [p["value"] for p in spec["points"]])], *common, spec["style"] == "line" or _in_order(labels), spec["title"])
    if kind != "plot":
        return None
    if spec["chart"] in _BY_CATEGORY:
        labels = list(spec["categories"])
        ordered = _in_order(labels) or (spec["chart"] in _IN_TIME and len(labels) >= 3)
        return _Figures(labels, [(s["name"], list(s["values"])) for s in spec["series"]], *common, ordered, spec["title"])
    if spec["chart"] in _PARTS:
        return _Figures([x["label"] for x in spec["items"]], [(_clip(spec["title"], 32), [x["value"] for x in spec["items"]])], *common, False, spec["title"])
    return None


def _in_order(labels: list[str]) -> bool:
    """Labels that follow one another: years, months, quarters, days. (A, B, C are names, not an order.)"""
    if all(len(x.strip()) == 1 and x.strip().isalpha() for x in labels):
        return False
    if len(labels) >= 2 and all(_YEAR.match(x) for x in labels):
        years = [int(re.sub(r"\D", "", x)) for x in labels]
        return years == sorted(years)
    return data._ordered(labels)


def _label_name(labels: list[str], lang: str) -> str:
    return _t("Year~Ano" if all(_YEAR.match(x) for x in labels) else "Item~Item", lang)


def _bars(title: str, summary: str, labels: list[str], values: list[float], name: str, unit: str, f: _Figures, lang: str, flat: bool = False) -> dict:
    out = {"version": 2, "kind": "plot", "chart": "bar_horizontal" if flat else "bar", "title": _clip(_t(title, lang), 72), "summary": _clip(_t(summary, lang), 210),
           "categories": [_clip(x, 32) for x in labels], "series": [{"name": _clip(_t(name, lang), 32), "values": [_tidy(v) for v in values]}],
           "source": _worked_out(f.source, lang)}
    if unit:
        out["unit"] = _clip(unit, 16)
    if f.illustrative:
        out["illustrative"] = True
    return out


def _changes(f: _Figures, lang: str) -> Optional[dict]:
    """How much each step added or took away: the slope of the line, made visible."""
    v = f.single
    if not f.ordered or len(f.series) != 1 or len(v) < 3:
        return None
    steps = [_tidy(b - a) for a, b in zip(v, v[1:])]
    if len(set(steps)) == 1:                         # a straight line: nothing to tell
        return None
    big = max(range(len(steps)), key=lambda i: abs(steps[i]))
    more = steps[big] > 0
    where = f"{f.labels[big]} → {f.labels[big + 1]}"
    unit = "" if f.unit == "%" else f.unit
    return _bars("How much it changed each step~Quanto mudou a cada passo",
                 f"The biggest {'rise' if more else 'fall'}: {where}.~A maior {'alta' if more else 'queda'}: {where}.",
                 f.labels[1:], steps, "Change~Mudança", unit or ("points" if f.unit == "%" and lang == "en" else "pontos" if f.unit == "%" else ""), f, lang)


def _around_the_mean(f: _Figures, lang: str) -> Optional[dict]:
    """Who stands above the average and who below, in order."""
    v = f.single
    if f.ordered or len(f.series) != 1 or len(v) < 3 or len(set(v)) < 2:
        return None
    mean = sum(v) / len(v)
    order = sorted(range(len(v)), key=lambda i: -v[i])
    unit = f" {f.unit}" if f.unit else ""
    above = sum(1 for x in v if x > mean)
    said = _said(mean)
    return _bars("Above and below the average~Acima e abaixo da média",
                 f"The average is {said}{unit}; {above} of {len(v)} are above it.~A média é {said}{unit}; {above} de {len(v)} estão acima dela.",
                 [f.labels[i] for i in order], [v[i] - mean for i in order], "Against the average~Diferença para a média", f.unit, f, lang, flat=True)


def _said(v: float, digits: int = 4) -> str:
    """A number as a sentence says it."""
    from .spec import format_number

    return format_number(_tidy(float(f"{v:.{digits}g}")))


def _ranked(f: _Figures, lang: str) -> Optional[dict]:
    """The parts of a whole as bars: lengths are easier to compare than angles."""
    v = f.single
    if len(v) < 3 or any(x < 0 for x in v):
        return None
    order = sorted(range(len(v)), key=lambda i: -v[i])
    total = sum(v)
    if total <= 0:
        return None
    top = f.labels[order[0]]
    share = _said(100 * v[order[0]] / total, 3)
    return _bars("The same parts, in order~As mesmas partes, em ordem", f"{top} alone is {share} % of the total.~{top} sozinho é {share} % do total.",
                 [f.labels[i] for i in order], [v[i] for i in order], f.series[0][0], f.unit, f, lang, flat=True)


def _table(f: _Figures, lang: str) -> Optional[dict]:
    """The figures themselves, with what they say about each other."""
    columns: list[dict] = [{"name": _label_name(f.labels, lang)}]
    unit = {"unit": _clip(f.unit, 12)} if f.unit else {}
    names = [_clip(n, 40) for n, _ in f.series][:6]
    rows: list[list[Any]]
    if len(f.series) == 1:
        v, n = f.single, len(f.labels)
        value = _t("Value~Valor", lang)
        if f.ordered:
            columns += [{"name": value, **unit}, {"name": _t("Change~Mudança", lang), **({} if f.unit == "%" else unit)}, {"name": _t("In percent~Em porcento", lang), "unit": "%"}]
            rows = [[f.labels[i], _tidy(v[i]), None if i == 0 else _tidy(v[i] - v[i - 1]), None if i == 0 or not v[i - 1] else round(100 * (v[i] - v[i - 1]) / abs(v[i - 1]), 1)] for i in range(n)]
            said = "Each figure, and how it differs from the one before.~Cada valor e a diferença para o anterior."
        else:
            top, order = max(v), sorted(range(n), key=lambda i: -v[i])
            whole = all(x >= 0 for x in v) and sum(v) > 0 and n >= 2
            parts = whole and not (f.unit == "%" and 95 <= sum(v) <= 105)
            columns += [{"name": value, **unit}, {"name": _t("Of the largest~Do maior", lang), "unit": "%"}] + ([{"name": _t("Of the total~Do total", lang), "unit": "%"}] if parts else [])
            rows = [[f.labels[i], _tidy(v[i]), round(100 * v[i] / top, 1) if top > 0 else None] + ([round(100 * v[i] / sum(v), 1)] if parts else []) for i in order]
            said = "The figures in order, against the largest" + (" and the total." if parts else ".") + "~Os valores em ordem, comparados com o maior" + (" e com o total." if parts else ".")
    else:
        columns += [{"name": n, **unit} for n in names]
        rows = [[lab, *(_tidy(s[1][i]) for s in f.series[:6])] for i, lab in enumerate(f.labels)]
        if len(f.series) == 2 and f.comparable:
            columns.append({"name": _t("Difference~Diferença", lang), "formula": "C - B", **unit})
            for row in rows:
                row.append(None)
        said = "The figures behind the chart.~Os valores por trás do gráfico."
    if len({c["name"] for c in columns}) != len(columns):
        return None
    out = {"version": 2, "kind": "sheet", "title": _t("The figures behind it~Os números por trás", lang), "summary": _t(said, lang), "columns": columns, "rows": rows, "chart": "none",
           "source": _clip(f.source, 120) or _t("The chart beside it~O gráfico ao lado", lang)}
    if f.illustrative:
        out["illustrative"] = True
    return {**out, "lang": "pt"} if lang == "pt" else out


def _pair(f: _Figures, lang: str) -> Optional[dict]:
    """Two figures: how many times one is the other."""
    v = f.single
    if len(f.series) != 1 or len(v) != 2 or min(v) <= 0:
        return None
    hi, lo = (0, 1) if v[0] >= v[1] else (1, 0)
    a, b = f.labels[hi], f.labels[lo]
    unit = {"unit": _clip(f.unit, 12)} if f.unit else {}
    return {"version": 2, "kind": "stats", "title": _t("One against the other~Um contra o outro", lang), "summary": _clip(_t(f"{a} beside {b}.~{a} ao lado de {b}.", lang), 210),
            "source": _worked_out(f.source, lang), "items": [
                {"label": _clip(_t(f"{a} is this many times {b}~{a} é tantas vezes {b}", lang), 40), "value": _tidy(float(f"{v[hi] / v[lo]:.3g}")), "unit": "×"},
                {"label": _t("Difference~Diferença", lang), "value": _tidy(v[hi] - v[lo]), **unit},
                {"label": _clip(_t(f"More than {b}~Acima de {b}", lang), 40), "value": round(100 * (v[hi] - v[lo]) / v[lo], 1), "unit": "%"}]}


def _of_figures(spec: dict, lang: str) -> list[Optional[dict]]:
    f = _figures(spec)
    if f is None or not f.series or not f.labels:
        return []
    if spec.get("chart") in _PARTS:
        return [_ranked(f, lang), _table(f, lang)]
    if len(f.series) > 1:
        return [_shares(f, lang) if spec.get("chart") in ("bar_stacked", "area_stacked", "stream", "marimekko") else _gap(f, lang), _table(f, lang)]
    return [_pair(f, lang), _stripes(f, lang), _changes(f, lang), _around_the_mean(f, lang), _table(f, lang)]


def _stripes(f: _Figures, lang: str) -> Optional[dict]:
    """A long run of temperatures, a stripe each: the drift is seen before any figure is read."""
    if len(f.labels) < 12 or not f.ordered or not re.search(r"°|\btemperatur|\bclimat|\baquecimento|\bwarming", f"{f.unit} {f.title}", re.I):
        return None
    return {**_bars("The same years as stripes~Os mesmos anos em listras", "Blue is cooler than their mean, red is warmer.~Azul é mais frio que a média deles, vermelho é mais quente.",
                    f.labels, f.single, f.series[0][0], f.unit, f, lang), "chart": "stripes"}


def _gap(f: _Figures, lang: str) -> Optional[dict]:
    """Two lines: the distance between them, on its own."""
    if len(f.series) != 2 or len(f.labels) < 3 or not f.ordered or not f.unit or not f.comparable:
        return None
    (a, x), (b, y) = f.series
    gap = [p - q for p, q in zip(x, y)]
    if len(set(gap)) < 2:
        return None
    i = max(range(len(gap)), key=lambda k: abs(gap[k]))
    return {**_bars("The gap between them~A distância entre eles", f"Widest at {f.labels[i]}.~Maior em {f.labels[i]}.", f.labels, gap, _clip(f"{a} − {b}", 32), f.unit, f, lang), "chart": "area"}


def _shares(f: _Figures, lang: str) -> Optional[dict]:
    """A stack as shares of each total: who gains ground, whatever the size of the whole."""
    totals = [sum(s[1][i] for s in f.series) for i in range(len(f.labels))]
    if len(f.series) > 8 or any(t <= 0 for t in totals) or any(v < 0 for s in f.series for v in s[1]):
        return None
    out = _bars("Each one's share of the whole~A parte de cada um no total", "The same stacks, each stretched to one hundred percent.~As mesmas pilhas, cada uma esticada até cem por cento.",
                f.labels, totals, "x", "%", f, lang)
    out.update(chart="bar_percent", series=[{"name": n, "values": [round(100 * v[i] / totals[i], 1) for i in range(len(totals))]} for n, v in f.series])
    return out


# -- other charts ----------------------------------------------------------------------------------------------------
def _of_plot(spec: dict, lang: str) -> list[Optional[dict]]:
    chart, source = spec["chart"], str(spec.get("source") or "")
    f = _Figures([], [("", [])], str(spec.get("unit") or ""), source, bool(spec.get("illustrative")), False, spec["title"])
    if chart in ("scatter", "bubble"):
        return [_correlation(spec, f, lang), _lab("regression", lang)]
    if chart == "xy":
        found = _formula_of(spec)
        return [_lab("explorer", lang, f=found), _lab("derivative", lang, f=found)] if found else []
    if chart == "histogram":
        v, total = spec["series"][0]["values"], sum(spec["series"][0]["values"])
        if total <= 0 or len(v) < 3 or any(x < 0 for x in v):
            return []
        run = [100 * sum(v[:i + 1]) / total for i in range(len(v))]
        half = next(i for i, x in enumerate(run) if x >= 50)
        out = _bars("How much lies below each step~Quanto fica abaixo de cada passo", f"Half of them are reached by {spec['categories'][half]}.~Metade deles é alcançada em {spec['categories'][half]}.",
                    spec["categories"], [round(x, 1) for x in run], "Up to here~Até aqui", "%", f, lang)
        return [{**out, "chart": "line"}]
    if chart == "waterfall":
        v = spec["series"][0]["values"]
        run = [sum(v[:i + 1]) for i in range(len(v))]
        return [{**_bars("The running total~O total acumulado", f"It ends at {_said(run[-1])}.~Termina em {_said(run[-1])}.", spec["categories"], run, "Total~Total", f.unit, f, lang), "chart": "line"}]
    if chart == "funnel":
        v, names = [x["value"] for x in spec["items"]], [x["label"] for x in spec["items"]]
        if len(v) < 2 or any(x <= 0 for x in v[:-1]):
            return []
        keep = [100 * b / a for a, b in zip(v, v[1:])]
        worst = min(range(len(keep)), key=lambda i: keep[i])
        return [_bars("What each step keeps~Quanto cada etapa mantém", f"The narrowest step is {names[worst + 1]}: {_said(keep[worst], 3)} % get through.~A etapa mais estreita é {names[worst + 1]}: {_said(keep[worst], 3)} % passam.",
                      names[1:], [round(x, 1) for x in keep], "Get through~Passam", "%", f, lang)]
    if chart == "sankey":
        return [_flows(spec, f, lang)]
    if chart == "bar_race" and len(spec["categories"]) <= 8 and len(spec["frames"]) >= 2:
        out = _bars("The same race as lines~A mesma corrida em linhas", "Where the lines cross, the lead changed hands.~Onde as linhas se cruzam, a liderança trocou de mãos.",
                    [x["label"] for x in spec["frames"]], [0.0] * len(spec["frames"]), "x", f.unit, f, lang)
        return [{**out, "chart": "line", "series": [{"name": c, "values": [x["values"][i] for x in spec["frames"]]} for i, c in enumerate(spec["categories"])]}]
    if chart == "heatmap":
        m = spec["matrix"]
        if len(m["y"]) < 2 or len(m["x"]) < 2:
            return []
        means = [sum(row[i] for row in m["values"]) / len(m["values"]) for i in range(len(m["x"]))]
        top = max(range(len(means)), key=lambda i: means[i])
        return [_bars("The average of each column~A média de cada coluna", f"{m['x'][top]} is the highest.~{m['x'][top]} é a mais alta.", m["x"], means, "Average~Média", f.unit, f, lang)]
    if chart in charts.SAMPLED and chart != "barcode" and all(len(x["values"]) >= 5 for x in spec["samples"]):
        return [{**{k: v for k, v in _bars("The middle half of each~A metade do meio de cada um", "The box holds the middle half, the line inside is the median.~A caixa guarda a metade do meio, a linha dentro é a mediana.",
                                           ["x"], [0.0], "x", f.unit, f, lang).items() if k not in ("categories", "series")},
                 "chart": "boxplot", "boxes": [{"label": x["name"], **templates.quartiles(x["values"])} for x in spec["samples"]]}]
    if chart == "matrix_dots":
        m = spec["matrix"]
        return [_bars("How many each one has~Quantos cada um tem", "The rows above, counted.~As linhas acima, contadas.", m["y"], [sum(row) for row in m["values"]], "Yes~Sim", "", f, lang, flat=True)] if len(m["y"]) >= 2 else []
    if chart == "range":
        width = [b - a for a, b in zip(spec["series"][0]["values"], spec["series"][1]["values"])]
        top = max(range(len(width)), key=lambda i: width[i])
        return [_bars("How wide each range is~Quão larga é cada faixa", f"{spec['categories'][top]} spans the most.~{spec['categories'][top]} tem a maior amplitude.", spec["categories"], width, "Span~Amplitude", f.unit, f, lang)]
    if chart in charts.OHLC and len(spec["categories"]) >= 3:
        return [{**_bars("The closing price alone~Só o preço de fechamento", "The last price of each period.~O último preço de cada período.", spec["categories"], spec["series"][3]["values"], "Close~Fechamento", f.unit, f, lang), "chart": "line"}]
    if chart == "boxplot":
        spread = [b["q3"] - b["q1"] for b in spec["boxes"]]
        if len(spread) < 2:
            return []
        top = max(range(len(spread)), key=lambda i: spread[i])
        return [_bars("How spread out the middle half is~Quão espalhada é a metade do meio", f"{spec['boxes'][top]['label']} varies the most.~{spec['boxes'][top]['label']} varia mais.",
                      [b["label"] for b in spec["boxes"]], spread, "Q3 − Q1", f.unit, f, lang)]
    return []


def _correlation(spec: dict, f: _Figures, lang: str) -> Optional[dict]:
    points = [(p["x"], p["y"]) for g in spec["groups"] for p in g["points"]]
    n = len(points)
    if n < 5:
        return None
    mx, my = sum(x for x, _ in points) / n, sum(y for _, y in points) / n
    sxx, syy = sum((x - mx) ** 2 for x, _ in points), sum((y - my) ** 2 for _, y in points)
    if sxx <= 0 or syy <= 0:
        return None
    sxy = sum((x - mx) * (y - my) for x, y in points)
    r, slope = sxy / math.sqrt(sxx * syy), sxy / sxx
    strength = "hardly~quase não" if abs(r) < 0.2 else "loosely~de leve" if abs(r) < 0.5 else "clearly~claramente" if abs(r) < 0.8 else "closely~de perto"
    en, pt = strength.split("~")
    return {"version": 2, "kind": "stats", "title": _t("How closely they move together~Quão juntos eles andam", lang),
            "summary": _t(f"The two {en} go together. A link is not yet a cause.~Os dois {pt} andam juntos. Uma ligação ainda não é uma causa.", lang),
            "source": _worked_out(f.source, lang), "items": [
                {"label": _t("Correlation r~Correlação r", lang), "value": round(r, 2), "detail": _t("1 means in perfect step, 0 no straight-line link, -1 exactly opposite.~1 é passo perfeito, 0 nenhuma ligação em linha reta, -1 exatamente ao contrário.", lang)},
                {"label": _t("Explained by a line~Explicado por uma reta", lang), "value": round(100 * r * r), "unit": "%"},
                {"label": _t("Slope~Inclinação", lang), "value": _tidy(float(f"{slope:.3g}")), "detail": _t("How much y changes when x grows by one.~Quanto y muda quando x cresce uma unidade.", lang)},
                {"label": _t("Points~Pontos", lang), "value": n}]}


def _flows(spec: dict, f: _Figures, lang: str) -> Optional[dict]:
    names = list(dict.fromkeys(n for link in spec["links"] for n in (link["source"], link["target"])))
    into = {n: sum(link["value"] for link in spec["links"] if link["target"] == n) for n in names}
    out = {n: sum(link["value"] for link in spec["links"] if link["source"] == n) for n in names}
    unit = {"unit": _clip(f.unit, 12)} if f.unit else {}
    return {"version": 2, "kind": "sheet", "title": _t("What goes in, what comes out~O que entra, o que sai", lang), "summary": _t("Each station of the flow, added up.~Cada estação do fluxo, somada.", lang),
            "columns": [{"name": _t("Station~Estação", lang)}, {"name": _t("In~Entra", lang), **unit}, {"name": _t("Out~Sai", lang), **unit}],
            "rows": [[n, _tidy(into[n]) if into[n] else None, _tidy(out[n]) if out[n] else None] for n in names], "chart": "none", "source": _clip(f.source, 120) or "-", **({"lang": "pt"} if lang == "pt" else {})}


def _formula_of(spec: dict) -> Optional[str]:
    """The formula a function plot was drawn from ("y = x^2"), when it is one the page can play with."""
    if len(spec.get("groups", [])) != 1:
        return None
    m = re.fullmatch(r"\s*(?:y|f\(x\))\s*=\s*(.+)", spec["groups"][0]["name"])
    found = (m[1] if m else spec["groups"][0]["name"]).strip()
    try:
        fn = expr.compile(found, ["x"])
        known = [p for p in spec["groups"][0]["points"] if abs(p["x"]) < 1e6][:: max(1, len(spec["groups"][0]["points"]) // 12)]
        if not known or any(abs(fn(p["x"]) - p["y"]) > 1e-3 * max(1.0, abs(p["y"])) for p in known):
            return None                              # the name only looked like the formula
    except (expr.ExprError, ValueError, ZeroDivisionError, OverflowError, TypeError):
        return None
    return found


def _lab(lab_id: str, lang: str, preset: Optional[str] = None, **params) -> Optional[dict]:
    try:
        return labs.spec_for(lab_id, lang, preset, params or None)
    except (labs.LabError, KeyError):
        return None


# -- places ----------------------------------------------------------------------------------------------------------
def _of_places(spec: dict, lang: str) -> list[Optional[dict]]:
    f = _Figures([], [("", [])], str(spec.get("unit") or ""), str(spec.get("source") or ""), bool(spec.get("illustrative")), False, spec["title"])
    with_value = [(c["label"], c["value"]) for c in spec.get("countries", []) if "value" in c]
    if len(with_value) >= 3:
        g = _Figures([n for n, _ in with_value][:60], [(_clip(spec["title"], 32), [v for _, v in with_value][:60])], f.unit, f.source, f.illustrative, False, spec["title"])
        order = sorted(range(len(g.labels)), key=lambda i: -g.single[i])[:20]
        ranking = _bars("The same places, in order~Os mesmos lugares, em ordem", f"{g.labels[order[0]]} comes first.~{g.labels[order[0]]} vem primeiro.",
                        [g.labels[i] for i in order], [g.single[i] for i in order], g.series[0][0], f.unit, f, lang, flat=True)
        return [ranking, _table(g, lang)]
    other = {**{k: v for k, v in spec.items() if k not in ("kind", "title", "summary")}, "kind": "map" if spec["kind"] == "globe" else "globe",
             "title": _t("The same places on a flat map~Os mesmos lugares no mapa plano" if spec["kind"] == "globe" else "The same places on the globe~Os mesmos lugares no globo", lang),
             "summary": _t("A flat map stretches what lies near the poles; the globe does not.~O mapa plano estica o que fica perto dos polos; o globo, não.", lang)}
    return [_distances(spec, lang), other]


EARTH_KM = 6371.0088                      # the mean radius (IUGG)


def _distances(spec: dict, lang: str) -> Optional[dict]:
    places = [(m["label"], m["lat"], m["lon"]) for m in spec.get("markers", [])][:5]
    if len(places) < 2 or len({p[0] for p in places}) != len(places):
        return None
    pairs = []
    for i, (a, la1, lo1) in enumerate(places):
        for b, la2, lo2 in places[i + 1:]:
            p1, p2, d = math.radians(la1), math.radians(la2), math.radians(lo2 - lo1)
            h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(d / 2) ** 2
            pairs.append((_clip(f"{_clip(a, 14)} – {_clip(b, 14)}", 32), 2 * EARTH_KM * math.asin(math.sqrt(min(1.0, h)))))
    pairs.sort(key=lambda p: -p[1])
    if len({n for n, _ in pairs}) != len(pairs):
        return None
    far = pairs[0]
    out = {"version": 2, "kind": "plot", "chart": "bar_horizontal", "title": _t("How far apart they are~A que distância ficam", lang),
           "summary": _clip(_t(f"In a straight line over the ground: {far[0]} is {round(far[1]):,} km.~Em linha reta sobre o chão: {far[0]} dá {round(far[1]):,} km.", lang).replace(",", " "), 210),
           "categories": [n for n, _ in pairs], "series": [{"name": _t("Distance~Distância", lang), "values": [round(v) for _, v in pairs]}], "unit": "km",
           "source": _t("Great-circle distance between the points shown~Distância pelo círculo máximo entre os pontos mostrados", lang)}
    return out


# -- things in three dimensions ---------------------------------------------------------------------------------------
# Standard atomic weights (IUPAC, abridged). The templates' table holds mass numbers, which are not weights.
WEIGHTS = {"H": 1.008, "He": 4.0026, "Li": 6.94, "Be": 9.0122, "B": 10.81, "C": 12.011, "N": 14.007, "O": 15.999, "F": 18.998, "Ne": 20.180, "Na": 22.990, "Mg": 24.305,
           "Al": 26.982, "Si": 28.085, "P": 30.974, "S": 32.06, "Cl": 35.45, "Ar": 39.95, "K": 39.098, "Ca": 40.078, "Ti": 47.867, "Cr": 51.996, "Mn": 54.938, "Fe": 55.845,
           "Co": 58.933, "Ni": 58.693, "Cu": 63.546, "Zn": 65.38, "As": 74.922, "Se": 78.971, "Br": 79.904, "Kr": 83.798, "Ag": 107.87, "Sn": 118.71, "I": 126.90, "Xe": 131.29,
           "Ba": 137.33, "Pt": 195.08, "Au": 196.97, "Hg": 200.59, "Pb": 207.2}


def _element(symbol: str, lang: str) -> str:
    from .chem import element_name

    return element_name(symbol, lang == "pt")


def _molecule(spec: dict, lang: str) -> list[Optional[dict]]:
    count: dict[str, int] = {}
    for atom in spec["molecule"]["atoms"]:
        count[atom["el"]] = count.get(atom["el"], 0) + 1
    if len(count) < 2 or any(el not in WEIGHTS for el in count):
        return []
    mass = {el: n * WEIGHTS[el] for el, n in count.items()}
    total = sum(mass.values())
    order = sorted(mass, key=lambda el: -mass[el])
    top, name = order[0], spec["molecule"]["name"]
    name = name[0].lower() + name[1:] if name[1:2].islower() else name
    source = _t("Standard atomic weights (IUPAC)~Pesos atômicos padrão (IUPAC)", lang)
    donut = {"version": 2, "kind": "plot", "chart": "donut", "title": _t("Where its weight comes from~De onde vem o peso", lang),
             "summary": _clip(_t(f"{total:.2f} g for one mole of {name}; {_element(top, lang).lower()} makes up {100 * mass[top] / total:.0f} %.~{total:.2f} g em um mol de {name}; {_element(top, lang).lower()} responde por {100 * mass[top] / total:.0f} %.", lang), 210),
             "items": [{"label": _clip(_element(el, lang), 32), "value": round(100 * mass[el] / total, 2)} for el in order], "unit": "%", "source": source}
    table = {"version": 2, "kind": "sheet", "title": _t("Atom by atom~Átomo por átomo", lang), "summary": _t("How many of each, and what they weigh together.~Quantos de cada um, e quanto pesam juntos.", lang),
             "columns": [{"name": _t("Element~Elemento", lang)}, {"name": _t("Atoms~Átomos", lang)}, {"name": _t("Each~Cada um", lang), "unit": "g/mol"}, {"name": _t("Together~Juntos", lang), "unit": "g/mol", "formula": "B * C"}],
             "rows": [[_element(el, lang), count[el], WEIGHTS[el], None] for el in order], "chart": "none", "source": source, **({"lang": "pt"} if lang == "pt" else {})}
    return [donut, table]


def _atom(spec: dict, lang: str) -> list[Optional[dict]]:
    shells = spec["atom"]["shells"]
    letters = ["K", "L", "M", "N", "O", "P", "Q"][:len(shells)]
    return [{"version": 2, "kind": "plot", "chart": "bar_grouped", "title": _t("How full each shell is~Quão cheia está cada camada", lang),
             "summary": _t(f"The outermost electrons do the chemistry; here there {'is' if shells[-1] == 1 else 'are'} {int(shells[-1])}.~Os elétrons mais de fora fazem a química; aqui {'há só' if shells[-1] == 1 else 'são'} {int(shells[-1])}.", lang),
             "categories": letters, "series": [{"name": _t("Electrons~Elétrons", lang), "values": [int(s) for s in shells]}, {"name": _t("Room for~Cabem", lang), "values": [2 * (i + 1) ** 2 for i in range(len(shells))]}],
             "source": _t("Shell n holds at most 2n² electrons~A camada n comporta até 2n² elétrons", lang)}] if len(shells) >= 2 else []


def _solar(spec: dict, lang: str) -> list[Optional[dict]]:
    facts = [(templates.PLANET_FACTS[b["id"]], b["label"]) for b in spec["bodies"] if b["id"] in templates.PLANET_FACTS]
    if len(facts) < 3:
        return []
    order = sorted(facts, key=lambda x: -x[0][4])
    source = _t("Mean diameters, rounded~Diâmetros médios, arredondados", lang)
    sizes = {"version": 2, "kind": "plot", "chart": "bar_horizontal", "title": _t("How big they really are~O tamanho real deles", lang),
             "summary": _t("In the model the sizes are squeezed to fit; here they are to scale.~No modelo os tamanhos são espremidos para caber; aqui estão em escala.", lang),
             "categories": [n for _, n in order], "series": [{"name": _t("Diameter~Diâmetro", lang), "values": [p[4] for p, _ in order]}], "unit": "km", "source": source}
    return [sizes, _lab("gravity", lang, "planets")]


# shape -> (volume, surface) in TeX; faces, edges, corners for those that have them
SOLIDS = {"cube": (r"V=a^3", r"A=6a^2", (6, 12, 8)), "cuboid": (r"V=l\,w\,h", r"A=2(lw+lh+wh)", (6, 12, 8)),
          "sphere": (r"V=\frac{4}{3}\pi r^3", r"A=4\pi r^2", None), "cylinder": (r"V=\pi r^2 h", r"A=2\pi r(r+h)", None),
          "cone": (r"V=\frac{1}{3}\pi r^2 h", r"A=\pi r\left(r+\sqrt{r^2+h^2}\right)", None), "torus": (r"V=2\pi^2 R r^2", r"A=4\pi^2 R r", None),
          "pyramid": (r"V=\frac{1}{3}a^2 h", r"A=a^2+a\sqrt{a^2+4h^2}", (5, 8, 5)), "prism": (r"V=B\,l", r"A=2B+P\,l", (5, 9, 6)),
          "tetrahedron": (r"V=\frac{a^3}{6\sqrt{2}}", r"A=\sqrt{3}\,a^2", (4, 6, 4)), "octahedron": (r"V=\frac{\sqrt{2}}{3}a^3", r"A=2\sqrt{3}\,a^2", (8, 12, 6)),
          "dodecahedron": (r"V=\frac{15+7\sqrt{5}}{4}a^3", r"A=3\sqrt{25+10\sqrt{5}}\,a^2", (12, 30, 20)),
          "icosahedron": (r"V=\frac{5(3+\sqrt{5})}{12}a^3", r"A=5\sqrt{3}\,a^2", (20, 30, 12))}


def _solids(spec: dict, lang: str) -> list[Optional[dict]]:
    shown = [(s["shape"], s["label"]) for s in spec["shapes"] if s["shape"] in SOLIDS]
    steps = [{"tex": rf"{SOLIDS[s][0]},\qquad {SOLIDS[s][1]}", "note": _clip(_t(f"{n}: volume and surface.~{n}: volume e superfície.", lang), 200)} for s, n in shown]
    flat = [(n, *SOLIDS[s][2]) for s, n in shown if SOLIDS[s][2]]
    out: list[Optional[dict]] = []
    if steps:
        out.append({"version": 2, "kind": "math", "title": _t("Volume and surface~Volume e superfície", lang), "summary": _t("a is an edge, r a radius, h a height; B and P are a base and its outline.~a é uma aresta, r um raio, h uma altura; B e P são uma base e o seu contorno.", lang),
                    "steps": steps, **({"lang": "pt"} if lang == "pt" else {})})
    if len(flat) >= 2:
        out.append({"version": 2, "kind": "sheet", "title": _t("Euler's surprise~A surpresa de Euler", lang), "summary": _t("Corners minus edges plus faces: always 2, whatever the solid.~Vértices menos arestas mais faces: sempre 2, seja qual for o sólido.", lang),
                    "columns": [{"name": _t("Solid~Sólido", lang)}, {"name": _t("Faces~Faces", lang)}, {"name": _t("Edges~Arestas", lang)}, {"name": _t("Corners~Vértices", lang)}, {"name": _t("Corners − edges + faces~V − A + F", lang), "formula": "D - C + B"}],
                    "rows": [[n, f, e, v, None] for n, f, e, v in flat], "chart": "none", "source": _t("Counted on the solids~Contado nos sólidos", lang), **({"lang": "pt"} if lang == "pt" else {})})
    return out


def _surface(spec: dict, lang: str) -> list[Optional[dict]]:
    """The same surface seen from straight above, as colours."""
    s = spec["surface"]
    n, z = int(s["n"]), s.get("z") or []
    if n < 5 or len(z) != n * n:
        return []
    pick = sorted({round(i * (n - 1) / 16) for i in range(17)})
    at = lambda i, lo, hi: _said(lo + (hi - lo) * i / (n - 1))  # noqa: E731
    x = [at(i, s["x_min"], s["x_max"]) for i in pick]
    y = [at(i, s["y_min"], s["y_max"]) for i in reversed(pick)]
    if len(set(x)) != len(x) or len(set(y)) != len(y):
        return []
    return [{"version": 2, "kind": "plot", "chart": "heatmap", "title": _t("The same surface from above~A mesma superfície vista de cima", lang), "summary": _t("Colour is height: a map of hills and valleys.~A cor é a altura: um mapa de morros e vales.", lang),
             "matrix": {"x": x, "y": y, "values": [[_tidy(z[j * n + i]) for i in pick] for j in reversed(pick)]}, "x_label": "x", "y_label": "y", "source": _t("Computed~Calculado", lang)}]


def _model(spec: dict, lang: str) -> list[Optional[dict]]:
    """The parts of a 3D model, named around it."""
    parts, seen = [], set()
    for p in spec.get("parts", []):
        name = _clip(p.get("label", ""), 30)
        if name and name.lower() not in seen:
            seen.add(name.lower())
            parts.append((name, _clip(p.get("detail") or name, 200)))
    if len(parts) < 3:
        return []
    root = _clip(spec["title"], 30)
    nodes = [{"id": "whole", "label": root, "detail": _clip(spec["summary"], 200)}] + [{"id": f"part{i}", "label": n, "detail": d} for i, (n, d) in enumerate(parts[:14])]
    return [{"version": 2, "kind": "graph", "title": _t("What it is made of~Do que é feito", lang), "summary": _t("The parts of the model, by name.~As partes do modelo, pelo nome.", lang), "layout": "radial",
             "nodes": nodes, "edges": [{"source": "whole", "target": f"part{i}"} for i in range(len(parts[:14]))]}]


def _of_scene(spec: dict, lang: str) -> list[Optional[dict]]:
    make: dict[str, Callable[[dict, str], list]] = {"molecule": _molecule, "atom": _atom, "solar_system": _solar, "shapes": _solids, "surface": _surface, "model": _model}
    return make[spec["scene"]](spec, lang) if spec.get("scene") in make else []


# -- simulations: the rule they run on, and a live lab of the same thing ----------------------------------------------
_SIMS: dict[str, tuple] = {
    "double_slit": ([(r"d\,\sin\theta=m\,\lambda", "A bright fringe needs a path difference of whole wavelengths.~Uma franja clara precisa de uma diferença de caminho de comprimentos de onda inteiros."),
                     (r"\Delta y=\frac{\lambda L}{d}", "The gap between fringes grows with the wavelength and the distance, and shrinks when the slits move apart.~O espaço entre as franjas cresce com o comprimento de onda e a distância, e encolhe quando as fendas se afastam.")], ("ripple", "slits")),
    "pendulum": ([(r"\ddot\theta=-\frac{g}{L}\sin\theta", "Gravity pulls it back, harder the further it swings.~A gravidade a puxa de volta, com mais força quanto mais longe ela vai."),
                  (r"T\approx2\pi\sqrt{\frac{L}{g}}", "For small swings the time of one swing depends on length and gravity, not on the mass.~Para oscilações pequenas, o tempo de uma oscilação depende do comprimento e da gravidade, não da massa.")], ("double_pendulum", None)),
    "projectile": ([(r"x=v\cos\theta\;t,\qquad y=v\sin\theta\;t-\tfrac12 g t^2", "Steady sideways, falling downwards: the two do not know about each other.~Constante para o lado, caindo para baixo: um não sabe do outro."),
                    (r"R=\frac{v^2\sin2\theta}{g}", "On flat ground the reach is greatest at 45 degrees.~Em terreno plano, o alcance é maior a 45 graus.")], ("sandbox", None)),
    "vectorscope": ([(r"x=\sin(a\,t+\varphi),\qquad y=\sin(b\,t)", "One wave moves the pen sideways, another up and down.~Uma onda move a caneta para os lados, outra para cima e para baixo.")], ("unit_circle", None)),
    "harmonics": ([(r"f(t)=\sum_{n} b_n\sin(n\,t)", "Any repeating shape is a sum of plain waves.~Qualquer forma que se repete é uma soma de ondas simples."),
                   (r"b_n=\frac{4}{\pi n}\quad(n\ \text{odd})", "The recipe for a square wave: odd waves only, each weaker than the last.~A receita da onda quadrada: só ondas ímpares, cada uma mais fraca que a anterior.")], ("epicycles", None)),
    "spring": ([(r"m\,\ddot x=-k\,x-c\,\dot x", "The spring pulls back in proportion to the stretch; the damping slows it.~A mola puxa de volta na proporção do esticamento; o amortecimento a freia."),
                (r"T=2\pi\sqrt{\frac{m}{k}}", "A heavier mass is slower, a stiffer spring quicker.~Uma massa maior é mais lenta, uma mola mais dura é mais rápida.")], ("string", None)),
    "wave": ([(r"y=2A\sin(kx)\cos(\omega t)", "Two equal waves running at each other make one that stands still.~Duas ondas iguais, uma contra a outra, formam uma que fica parada."),
              (r"\lambda_n=\frac{2L}{n}", "Only waves that fit between the ends survive.~Só sobrevivem as ondas que cabem entre as pontas.")], ("string", "tones")),
    "orbit": ([(r"a=\frac{GM}{r^2}", "Gravity gets four times weaker at twice the distance.~A gravidade fica quatro vezes mais fraca no dobro da distância."),
               (r"v=\sqrt{\frac{GM}{r}}", "At this speed it falls around the planet instead of onto it.~Nesta velocidade ele cai em volta do planeta, e não nele."),
               (r"v_{\text{esc}}=\sqrt2\,v", "Forty-one percent faster, and it never comes back.~Quarenta e um por cento mais rápido, e ele não volta mais.")], ("gravity", "planets")),
}


def _of_sim(name: str, lang: str) -> list[Optional[dict]]:
    if name not in _SIMS:
        return []
    lines, (lab_id, preset) = _SIMS[name]
    formulas = {"version": 2, "kind": "math", "title": _t("What it runs on~O que está por trás", lang), "summary": _t("The rule this simulation follows, line by line.~A regra que esta simulação segue, linha por linha.", lang),
                "steps": [{"tex": tex, "note": _t(note, lang)} for tex, note in lines], **({"lang": "pt"} if lang == "pt" else {})}
    return [formulas, _lab(lab_id, lang, preset)]


# -- the rest --------------------------------------------------------------------------------------------------------
def _of_timeline(spec: dict, lang: str) -> list[Optional[dict]]:
    dated = []
    for e in spec["events"]:
        years = re.findall(r"(?<![\d.])(?:1\d{3}|20\d{2}|[3-9]\d{2})(?![\d.])", e["date"])
        dated.append(int(years[0]) if len(years) == 1 and not re.search(r"\bB\.?C|\ba\.?\s?C", e["date"]) else None)
    if len(dated) < 3 or None in dated or dated != sorted(dated) or dated[0] == dated[-1]:
        return []
    gaps = [b - a for a, b in zip(dated, dated[1:])]
    labels = [_clip(e["label"], 32) for e in spec["events"][1:]]
    if len(set(labels)) != len(labels) or len(labels) > 24:
        return []
    top = max(range(len(gaps)), key=lambda i: gaps[i])
    f = _Figures(labels, [("", gaps)], "", "", False, False, spec["title"])
    return [_bars("How long each one took to come~Quanto cada um demorou a chegar", f"The longest wait, {gaps[top]} years, was for {labels[top]}.~A espera mais longa, {gaps[top]} anos, foi por {labels[top]}.",
                  labels, gaps, "Years since the one before~Anos desde o anterior", _t("years~anos", lang), f, lang, flat=True) | {"source": _t("Counted from the dates of the timeline~Contado pelas datas da linha do tempo", lang)}]


def _of_stats(spec: dict, lang: str) -> list[Optional[dict]]:
    by_unit: dict[str, list] = {}
    for x in spec["items"]:
        by_unit.setdefault(x.get("unit", ""), []).append((x["label"], x["value"]))
    unit, same = max(by_unit.items(), key=lambda kv: len(kv[1]))
    if len(same) < 3 or not unit:
        return []
    f = _Figures([n for n, _ in same], [("", [v for _, v in same])], unit, spec["source"], False, False, spec["title"])
    order = sorted(range(len(same)), key=lambda i: -same[i][1])
    return [_bars("Side by side~Lado a lado", f"{same[order[0]][0]} is the largest.~{same[order[0]][0]} é o maior.", [same[i][0] for i in order], [same[i][1] for i in order], spec["title"], unit, f, lang, flat=True)]


def _of_proportion(spec: dict, lang: str) -> list[Optional[dict]]:
    items = spec["items"]
    if len(items) < 2 or not 98 <= sum(x["value"] for x in items) <= 102:
        return []
    return [{"version": 2, "kind": "plot", "chart": "donut", "title": _t("The whole at a glance~O todo num olhar", lang), "summary": _clip(spec["summary"], 210), "items": [{"label": _clip(x["label"], 32), "value": x["value"]} for x in items],
             "unit": "%", "source": spec.get("source") or _t("The figures beside it~Os números ao lado", lang)}]


def _of_sheet(spec: dict, lang: str) -> list[Optional[dict]]:
    """The first column of numbers of a table, as a chart that says something the table does not."""
    columns, rows = spec["columns"], spec["rows"]
    if len(rows) < 3 or len(rows) > 60 or not all(isinstance(r[0], str) and r[0] for r in rows):
        return []
    labels = [_clip(r[0], 32) for r in rows]
    if len(set(labels)) != len(labels):
        return []
    for i, c in enumerate(columns[1:], 1):
        values = [r[i] for r in rows]
        if "formula" in c or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values):
            continue
        f = _Figures(labels, [(_clip(c["name"], 32), values)], c.get("unit", ""), _clip(c["name"], 40), bool(spec.get("illustrative")), _in_order(labels), spec["title"])
        found = _changes(f, lang) or _around_the_mean(f, lang)
        if found:
            found["title"] = _clip(f"{c['name']}: {found['title'][0].lower()}{found['title'][1:]}", 72)
            found["source"] = _t("Worked out from the table beside it~Calculado a partir da tabela ao lado", lang)
            return [found]
    return []


def _of_calendar(spec: dict, lang: str) -> list[Optional[dict]]:
    events = sorted(spec["events"], key=lambda e: (e["date"], e.get("time", "")))
    if len(events) < 2:
        return []
    return [{"version": 2, "kind": "timeline", "title": _t("One after the other~Um depois do outro", lang), "summary": _clip(_t(f"The {len(events[:40])} entries in order.~Os {len(events[:40])} compromissos em ordem.", lang), 210),
             "events": [{"date": _clip(e["date"] + (f" {e['time']}" if e.get("time") else ""), 24), "label": _clip(e["label"], 40), "detail": _clip(e.get("detail") or e["label"], 200), **({"end": e["end"]} if e.get("end") and e["end"] != e["date"] else {}),
                         **({"group": _clip(e["group"], 24)} if e.get("group") else {})} for e in events[:40]]}]


def _of_logic(spec: dict, lang: str) -> list[Optional[dict]]:
    names, steps = [i["id"] for i in spec["inputs"]], []
    for o in spec["outputs"]:
        tree = logic_expr.parse(o["formula"], names)
        rows = logic_expr.table(tree, names)
        on = sum(out for _row, out in rows)
        steps.append({"tex": rf"\text{{{re.sub(r'[^A-Za-z0-9 ]', '', o['label']) or 'Out'}}} = {logic_expr.tex(tree)}",
                      "note": _t(f"On in {on} of the {len(rows)} possible cases.~Ligada em {on} dos {len(rows)} casos possíveis.", lang)})
    return [{"version": 2, "kind": "math", "title": _t("The same circuit as algebra~O mesmo circuito como álgebra", lang), "summary": _t("∧ is AND, ∨ is OR, ⊕ is exclusive OR, ¬ is NOT.~∧ é E, ∨ é OU, ⊕ é OU exclusivo, ¬ é NÃO.", lang),
             "steps": steps, **({"lang": "pt"} if lang == "pt" else {})}]


def _of_math(spec: dict, lang: str) -> list[Optional[dict]]:
    plot = spec.get("plot")
    if not plot:
        return []
    return [_lab("explorer", lang, f=plot["formula"])]


def _of_dynamics(spec: dict, lang: str) -> list[Optional[dict]]:
    """The rates of change, typeset, with what each letter stands for."""
    names = [v["id"] for v in spec["variables"]] + [p["id"] for p in spec.get("parameters", [])] + [d["id"] for d in spec.get("derived", []) if "id" in d] + ["t"]
    steps = []
    for v in spec["variables"]:
        used = [p for p in spec.get("parameters", []) if re.search(rf"(?<!\w){re.escape(p['id'])}(?!\w)", v["rate"])]
        note = "; ".join(f"${expr.tex_name(p['id'])}$: {p['label']}" for p in used[:5])
        steps.append({"tex": rf"\frac{{d{expr.tex_name(v['id'])}}}{{dt}} = {expr.tex(v['rate'], names)}", "note": _clip(f"{v['label']}. {note}" if note else v["label"], 220)})
    return [{"version": 2, "kind": "math", "title": _t("The rule behind the curves~A regra por trás das curvas", lang), "summary": _t("How fast each quantity changes, given where things stand now.~Quão rápido cada quantidade muda, dado o ponto em que as coisas estão.", lang),
             "steps": steps, **({"lang": "pt"} if lang == "pt" else {})}]


def _put(source: str, **names: str) -> str:
    """A formula with some of its names replaced by other expressions."""
    return re.sub(r"[A-Za-z_][A-Za-z0-9_]*", lambda m: f"({names[m[0]]})" if m[0] in names else m[0], source)


def _uses(source: str, name: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", source))


def _of_space(spec: dict, lang: str) -> list[Optional[dict]]:
    """A scene written as formulas: its law over time, a cut through its surface or its view from above; then the
    formulas themselves, typeset."""
    out: list[Optional[dict]] = []
    params, state, pt = spec.get("parameters", []), spec.get("state", []), {"lang": "pt"} if lang == "pt" else {}
    base = {"version": 2, "kind": "space", "view": "flat", **pt, **({"parameters": params} if params else {}), **({"state": state} if state else {}), **({"pace": spec["pace"]} if "pace" in spec else {})}
    if 1 <= len(state) <= 6 and not any(_uses(q["rate"], "t") for q in state):
        now = space.values(spec)
        fixed = {p["id"]: str(int(p["value"])) for p in params if "choices" in p}
        rates = {q["id"]: _put(q["rate"], **fixed) if fixed else q["rate"] for q in state}
        sliders = [{k: p[k] for k in ("id", "label", "value", "min", "max", "unit") if k in p} for p in params if "choices" not in p and any(_uses(r, p["id"]) for r in rates.values())]
        out.append({"version": 2, "kind": "dynamics", "title": _t("The same law, over time~A mesma lei, ao longo do tempo", lang),
                    "summary": _t("Each quantity of the scene as a curve. Move a slider and watch which of them answers first.~Cada grandeza da cena como uma curva. Mova um controle e veja qual responde primeiro.", lang),
                    "variables": [{"id": q["id"], "label": q["id"], "start": now[q["id"]], "rate": rates[q["id"]]} for q in state], "parameters": sliders, "duration": _tidy(20 * spec.get("pace", 1)), "view": "time", **pt})
    elif spec.get("view") != "flat":
        sheet = next((o for o in spec["objects"] if o["type"] == "surface"), None)
        if sheet is not None and len(params) < 8 and sheet["x"] == "u" and sheet["y"] == "v" and not {"cut", "s"} & {p["id"] for p in params}:
            now = space.values(spec)
            names = space.scope(spec, "")
            lo, hi = (expr.compile(sheet.get(k, d), names)(*[now[n] for n in names]) for k, d in (("from2", "0"), ("to2", "tau")))
            lo, hi = min(lo, hi), max(lo, hi)
            cut = {"id": "cut", "label": _t("Where the cut goes (y)~Onde passa o corte (y)", lang), "value": _tidy((lo + hi) / 2), "min": _tidy(lo), "max": _tidy(hi)}
            out.append({**base, "parameters": [cut, *params], "title": _t("A cut through the surface~Um corte pela superfície", lang),
                        "summary": _t("The height along one straight line across it. Slide the cut from one side to the other.~A altura ao longo de uma linha reta. Deslize o corte de um lado ao outro.", lang),
                        "objects": [{"id": "cut", "type": "curve", "label": _t("Height along the cut~Altura ao longo do corte", lang), "x": "s", "y": _put(sheet["z"], u="s", v="cut"), **{k: sheet[k] for k in ("from", "to") if k in sheet},
                                     "color": sheet.get("color", "cyan")}]})
        flat = [o for o in spec["objects"] if o["type"] in ("curve", "ball", "rod", "arrow")]
        if sheet is None and flat and any(o.get("z", "0") != "0" or o.get("z2", "0") != "0" for o in flat):
            out.append({**base, "title": _t("The same scene from above~A mesma cena vista de cima", lang),
                        "summary": _t("Its shadow on the floor: how high each point is no longer matters.~A sombra dela no chão: a altura de cada ponto deixa de contar.", lang),
                        "objects": [{k: v for k, v in o.items() if k not in ("z", "z2")} for o in flat]})
    steps = []
    for q in state[:6]:
        steps.append({"tex": rf"\frac{{d{expr.tex_name(q['id'])}}}{{dt}} = {expr.tex(q['rate'], space.scope(spec, ''))}"})
    for o in spec["objects"]:
        own = space.scope(spec, o["type"])
        keys = ("dx", "dy", "dz") if o["type"] in ("flow", "field") else ("x", "y", "z")
        moved = [k for k in keys if o.get(k, "0") != "0" and not re.fullmatch(r"\w+", o[k])]
        for k in moved[:max(0, 9 - len(steps))]:
            steps.append({"tex": rf"{{{chr(92)}dot {k[1]}}} = {expr.tex(o[k], own)}" if k[0] == "d" else rf"{k} = {expr.tex(o[k], own)}", **({"note": _clip(o["label"], 220)} if k == moved[0] else {})})
    used = [p for p in params if any(_uses(o[k], p["id"]) for o in spec["objects"] for k in space.PARTS if k in o) or any(_uses(q["rate"], p["id"]) for q in state)]
    if steps and used:
        steps[-1]["note"] = _clip("; ".join([*([steps[-1]["note"]] if "note" in steps[-1] else []), *(f"${expr.tex_name(p['id'])}$: {p['label']}" for p in used[:6])]), 220)
    if steps:
        out.append({"version": 2, "kind": "math", "title": _t("The formulas behind the scene~As fórmulas por trás da cena", lang),
                    "summary": _t("Everything on that stage is drawn from these lines, and from nothing else.~Tudo naquela cena é desenhado a partir destas linhas, e de nada mais.", lang), "steps": steps[:12], **pt})
    return out


def _of_system(spec: dict, lang: str) -> list[Optional[dict]]:
    """Its ways side by side, step by step; how its figures grow; the live simulation of what it is about, if there is one."""
    names, out, modes = {p["id"]: p["label"] for p in spec["parts"]}, [], spec.get("modes", [])
    figures = spec.get("figures", [])
    if figures and modes:
        label = figures[0]["label"]
        if len(modes) > 1:
            last = [m["steps"][-1]["values"][0] for m in modes]
            if len(set(last)) > 1:
                out.append({"version": 2, "kind": "plot", "chart": "bar", "title": _clip(_t(f"{label} by the end~{label} no final", lang), 72), "summary": _t("What each way adds up to when it is done.~Quanto cada caminho soma quando termina.", lang),
                            "categories": [m["label"] for m in modes], "series": [{"name": label, "values": last}], "source": _t("From the diagram beside it~Do diagrama ao lado", lang), **({"unit": figures[0]["unit"]} if figures[0].get("unit") else {})})
        elif len(modes[0]["steps"]) > 2:
            steps = modes[0]["steps"]
            labels = [_clip(f"{i + 1}. {s['do']}", 32) for i, s in enumerate(steps)]
            out.append({"version": 2, "kind": "plot", "chart": "line", "title": _clip(_t(f"{label}, step by step~{label}, passo a passo", lang), 72), "summary": _t("Where along the way it grows.~Em que parte do caminho cresce.", lang),
                        "categories": labels, "series": [{"name": label, "values": [s["values"][0] for s in steps]}], "source": _t("From the diagram beside it~Do diagrama ao lado", lang), **({"unit": figures[0]["unit"]} if figures[0].get("unit") else {})})
    if len(modes) >= 2:
        longest = max(len(m["steps"]) for m in modes)
        if longest <= 8:
            out.append({"version": 2, "kind": "compare", "title": _t("The ways side by side~Os caminhos lado a lado", lang), "summary": _t("The same steps in a table, one column for each way.~Os mesmos passos em uma tabela, uma coluna por caminho.", lang),
                        "columns": [_clip(m["label"], 32) for m in modes[:4]], "rows": [{"label": _t(f"Step {i + 1}~Passo {i + 1}", lang), "cells": [_clip(f"{names[m['steps'][i]['at']]}: {m['steps'][i]['do']}", 80) if i < len(m["steps"]) else "–" for m in modes[:4]]} for i in range(longest)]})
    return out + _of_graph(spec, lang)


def _of_graph(spec: dict, lang: str) -> list[Optional[dict]]:
    """A diagram about something Arnold has a live simulation of gets that simulation beside it."""
    named = labs.named(f"{spec['title']} {spec['summary']}")
    return [_lab(named[0], lang)] if named else []


_MAKE: dict[str, Callable[[dict, str], list]] = {
    "chart": _of_figures, "globe": _of_places, "map": _of_places, "scene": _of_scene, "sim": lambda s, lang: _of_sim(s["sim"], lang), "orbit": lambda s, lang: _of_sim("orbit", lang),
    "timeline": _of_timeline, "stats": _of_stats, "proportion": _of_proportion, "sheet": _of_sheet, "calendar": _of_calendar, "logic": _of_logic, "math": _of_math, "dynamics": _of_dynamics, "space": _of_space, "system": _of_system,
    "graph": _of_graph, "motion": _of_graph, "plot": lambda s, lang: _of_figures(s, lang) or _of_plot(s, lang)}


def companions(spec: dict, lang: str = "en", want: int = WANT, seen: Iterable[str] = ()) -> list[dict]:
    """Up to ``want`` further views of the same thing, worked out from this one, best first. ``seen``: simulations the
    conversation has opened already (they are not offered again)."""
    kind = spec.get("kind", "")
    if kind == "lab":
        found = tours.views(spec["lab"], lang, seen=seen)
        made: list = sets.views(found)[1:]
    else:
        try:
            made = _MAKE[kind](spec, lang) if kind in _MAKE else []
        except Exception:  # noqa: BLE001 - a companion is a bonus: it never takes the visual itself down
            log.exception("no companion for a %s", kind)
            return []
    out, known = [], set(seen)
    for view in made:
        if view is None or (view.get("kind") == "lab" and view["lab"] in known):
            continue
        try:
            out.append(checked_proposal(view))
        except VisualError as exc:
            log.info("a companion of a %s did not validate: %s", kind, exc)
        if len(out) >= want:
            break
    return out


_ONE_ONLY = re.compile(r"\b(?:just|only|simply)\s+(?:one|1|a|an|the)\s+(?:\w+\s+){0,3}(?:chart|graph|plot|diagram|map|visual|table|picture|view|line|bar|pie)\b|\bnothing else\b|\bon its own\b|"
                       r"\b(?:s[oó]|apenas|somente)\s+(?:um|uma|o|a)\s+(?:\w+\s+){0,3}(?:gr[aá]fico|diagrama|mapa|visual|tabela|imagem|linha|barra|pizza)\b|\bmais nada\b", re.I)


def one_only(text: str) -> bool:
    """The user wants a single visual ("just a pie chart", "só um gráfico")."""
    return _ONE_ONLY.search(text or "") is not None


def complete(spec: dict, lang: str = "en", want: int = WANT, seen: Iterable[str] = ()) -> dict:
    """The visual with its companions, on one stage; the visual itself when there is nothing to add."""
    have = sets.views(spec)
    if len(have) > want or not have or not all(sets.may_join(v) for v in have):
        return spec
    more: list[dict] = []
    placed = {v["kind"] for v in have} & {"map", "globe"}
    for view in have:
        more += [v for v in companions(view, lang, want, [*seen, *sets.labs_in(spec)])
                 if len(have) == 1 or not (placed and v["kind"] in ("map", "globe"))]      # (the same places a second time)
    return sets.join(spec, more[:want + 1 - len(have)]) or spec


def gather(specs: list, lang: str = "en", want: int = WANT, seen: Iterable[str] = ()) -> tuple[dict, list]:
    """(the set, what needs a stage of its own): a reply's visuals together, the first of them in front, with
    companions up to ``want`` views beside it."""
    whole, alone = specs[0], []
    for spec in specs[1:]:
        grown = sets.join(whole, [spec])
        if grown is not None:
            whole = grown
        elif not all(any(sets.same_view(v, w) for w in sets.views(whole)) for v in sets.views(spec)):
            alone.append(spec)
    return complete(whole, lang, want, seen), alone


def edited(spec: dict, index: int, view: dict, lang: str = "en") -> dict:
    """The set after a change to one of its views: what was worked out from the old view is worked out again from the
    new one. Raises :class:`VisualError` when the changed view cannot stand there."""
    before = sets.views(spec)
    out = sets.views(sets.put(spec, index, view))
    if len(before) > 1 and 0 <= index < len(before):
        for tongue in dict.fromkeys((lang, "en", "pt")):
            old = companions(before[index], tongue, sets.MOST)
            if any(v in old for i, v in enumerate(before) if i != index):
                new = companions(out[index], tongue, sets.MOST)
                kept = []
                for i, v in enumerate(out):
                    if i != index and v in old:
                        k = old.index(v)
                        if k < len(new) and new[k] not in kept:
                            kept.append(new[k])
                    else:
                        kept.append(v)
                out = kept
                break
    if len(out) == 1:
        return checked_proposal(out[0])
    named = spec if index != 0 or spec.get("title") != before[0].get("title") else out[0]
    return checked_proposal({"version": 2, "kind": "board", "title": named["title"], "summary": named["summary"], "panels": out})
