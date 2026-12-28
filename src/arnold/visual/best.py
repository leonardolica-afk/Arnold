"""The best chart for some data and a question (pure).

Three things decide, in this order:

1. **what can be drawn at all** (``possible``): a pie has no negative slices, a slope chart has two moments, a price
   chart has open, high, low and close. Nothing below this line is ever drawn, whoever asked for it;
2. **what the data is** (``Facts``): one series or many, ordered in time or not, how many marks, names too long to stand
   under a bar, amounts that add up to a whole, amounts a hundred times apart, a value that holds and then jumps;
3. **what the question wants to know** (``wants``): the ranking, the change, the shares, the spread, the plan.

``rank`` gives every possible form a score and the reason for it in plain words. ``pick`` takes the best one, but the form
somebody already chose stays unless another is clearly better: a good chart is not swapped for one that is merely newer.
Forms that catch the eye more than they inform (round bars, cells, streams, waffles of six parts) are never picked alone.
``convert`` pours the same data into another form's shape without touching a number.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field

from . import charts, templates
from . import data
from .normalize import _year_key, ordered
from .spec import CATEGORICAL, PARTS_OF_WHOLE, POINTS, VisualError, _semantic_plot

F = re.I | re.U

# What a question can ask of figures. English and Portuguese.
WANTS = {
    "rank": r"\b(?:rank\w*|top \d+|(?:most|least|best|worst|largest|biggest|smallest|highest|lowest|fastest|tallest|richest)|maior(?:es)?|menor(?:es)?|melhor(?:es)?|pior(?:es)?|mais (?:ric|alt|r[aá]pid|popul)\w*)\b",
    "change": r"\b(?:chang\w*|trend\w*|grow\w*|grew|over time|over the|since|decades?|histor\w+|evol\w+|mudou|mudan[cç]a\w*|cresc\w+|desde|ao longo|tend[eê]ncia\w*|d[eé]cadas?)\b",
    "share": r"\b(?:shares?|percent\w*|proportions?|breakdown|composition|made (?:up )?of|split|parts? of|budget|fatias?|porcentage\w*|propor[cç]\w+|composi[cç]\w+|divid\w+|or[cç]amento)\b",
    "spread": r"\b(?:distribut\w+|spread|varia(?:tion|nce|bility)|outliers?|typical|median|range of|distribui\w+|varia[cç]\w+|mediana|t[ií]pic\w+)\b",
    "ranks": r"\b(?:(?:rank\w*|standings?|positions?|places?) (?:over|by|per|each|from|through|chang\w+)|chang\w+ (?:in|of) (?:the )?(?:rank\w*|standings?|positions?)|overt\w+|league table|"
             r"(?:posi[cç][oõ]es|classifica[cç][aã]o|ranking) (?:ao longo|por|a cada|em cada)|ultrapass\w+)\b",
    "before": r"\b(?:before and after|before vs\.?|then and now|from \d{4} to \d{4}|between \d{4} and \d{4}|\d{4} (?:vs\.?|versus|and|to) \d{4}|antes e depois|de \d{4} (?:a|para) \d{4}|entre \d{4} e \d{4}|\d{4} e \d{4})\b",
    "target": r"\b(?:targets?|goals?|quota|on track|versus plan|against (?:the )?(?:plan|budget|target)|actual|metas?|objetivos?|previsto|realizado)\b",
    "range": r"\b(?:ranges?|min(?:imum)? (?:and|to|-) max\w*|lows? and highs?|highs? and lows?|lowest (?:and|to) highest|faixas?|m[ií]nim\w+ e m[aá]xim\w+)\b",
    "gains": r"\b(?:gains? and loss\w*|profits? (?:and|or) loss\w*|bridge|adds? up to|how (?:we|it|they) (?:get|got) (?:from|to)|ganhos e perdas|lucros? e preju[ií]zos?)\b",
    "opinion": r"\b(?:agree\w*|disagree\w*|survey|poll|likert|satisf\w+|opinions?|concord\w+|discord\w+|pesquisa|opini[aã]o|opini[oõ]es)\b",
    "steps": r"\b(?:interest rates?|policy rate|minimum wage|tax (?:rate|bracket)s?|postage|stamp prices?|speed limits?|juros|selic|sal[aá]rio m[ií]nimo|al[ií]quotas?|tarifas?)\b",
    "climate": r"\b(?:warming|climate|global temperatures?|average (?:global )?temperatures?|temperature anomal\w+|aquecimento|clima\w*|temperaturas? (?:m[eé]dia|global)\w*)\b",
    "people": r"\b(?:(?:people|persons|adults|patients|women|men|children|students|users) (?:out of|in|per) (?:every )?\d+|out of (?:every )?(?:100|a hundred)|chances? of|risk of|odds of|(?:pessoas|adultos|pacientes|mulheres|homens|crian[cç]as|alunos) (?:em|a|de) cada|a cada (?:100|cem)|chances? de|riscos? de)\b",
    "words": r"\b(?:(?:most )?(?:common|frequent|used) (?:words?|terms?|tags?)|word (?:frequenc\w+|counts?)|keywords?|palavras (?:mais )?(?:comuns|frequentes|usadas))\b",
    "levels": r"\b(?:maslow\w*|hierarchy of needs|food pyramid|pyramid|levels? of|tiers?|layers? of|hierarquia d\w+ necessidades|pir[aâ]mide|n[ií]veis de|camadas d\w+)\b",
    "sort": r"\b(?:quadrants?|urgent|importan\w+ (?:and|vs\.?|versus)|effort|impact (?:and|vs\.?|versus)|prioriti\w+|quadrantes?|urgente|esfor[cç]o|prioriz\w+)\b",
    "path": r"\b(?:path|trajectory|year by year|moved together|trajet[oó]ria|ano a ano|ano por ano)\b",
    "many": r"\b(?:each|every|individually|separately|one by one|cada|separadamente|um por um)\b",
    "exact": r"\b(?:exact(?:ly)?|figures|numbers|table|detailed|exat\w+|n[uú]meros|tabela|detalhad\w+)\b",
    "ages": r"\b(?:age (?:groups?|structure|bands?|distribution)|by age|demograph\w+|faixas? et[aá]rias?|por idade|demogr\w+)\b",
    "within": r"\b(?:relative|as a share|share of each|mix (?:in|of) each|per 100|whatever (?:its|their) size|relativ\w+|participa[cç]\w+ em cada)\b",
    "volume": r"\b(?:volume|cumulative|accumulated|total amount|acumulad\w+)\b",
}
_WANTS = {k: re.compile(p, F) for k, p in WANTS.items()}


def wants(question: str) -> set[str]:
    return {k for k, p in _WANTS.items() if p.search(question or "")}


@dataclass
class Facts:
    shape: str = "table"
    rows: int = 0                         # series, groups, sets
    cols: int = 0                         # categories, items, points in all
    time: bool = False                    # the categories follow one another
    years: bool = False                   # ... and are years
    below: bool = False                   # some value is negative
    both: bool = False                    # some below zero and some above
    ratio: float = 1.0                    # the largest amount over the smallest, above zero
    whole: bool = False                   # the amounts add up to a hundred
    counts: bool = False                  # small whole numbers
    bands: bool = False                   # the categories are bands of size or age
    counts_only: bool = False             # whole numbers, none negative
    long: bool = False                    # names too long to stand under a bar
    nested: bool = False
    holds: bool = False                   # the same value several times in a row, then another
    ranks: bool = False                   # 1, 2, 3... at every moment
    apart: bool = False                   # the columns are measures of quite different size
    names: tuple = ()
    values: list = field(default_factory=list)


_HOUR = re.compile(r"(\d{1,3})(?::(\d\d)| ?h(\d\d)?)?", re.I)
_DATED = re.compile(r"(?:(\d{1,2})[ /-]+)?([a-zç]{3,9})\.?(?:[ /-]+(\d{1,2}(?!\d)))?(?:[ /,-]+'?(\d{2,4}))?", re.I)


def follow(names: list[str]) -> bool:
    """Do these follow one another in time: years, months, weeks, but also hours ("0h", "08:30") and dates ("3 Mar", "Jan 2024")?"""
    if ordered(names):
        return True
    low = [x.strip().lower() for x in names]
    if len(low) >= 3 and all("h" in x or ":" in x for x in low) and all(m := [_HOUR.fullmatch(x) for x in low]):
        at = [int(x[1]) * 60 + int(x[2] or x[3] or 0) for x in m]
        return all(a < b for a, b in zip(at, at[1:]))
    if len(low) >= 3 and all(m := [_DATED.fullmatch(x) for x in low]):
        month = [next((i for seq in (data.MONTHS, data.MESES) for i, name in enumerate(seq) if x[2].startswith(name[:3])), -1) for x in m]
        at = [(int(x[4] or 0), k, int(x[1] or x[3] or 0)) for x, k in zip(m, month)]
        return min(month) >= 0 and all(a < b for a, b in zip(at, at[1:]))
    return False


def _bands(names: list[str]) -> bool:
    """Size or age bands ("0-9", "10-19", "80+"): not a course in time, but an order to keep."""
    low = [re.match(r"\D{0,3}(\d+(?:[.,]\d+)?)(?: ?[-–+]| (?:to|a|or|ou) )", x) for x in names]
    at = [float(x[1].replace(",", ".")) for x in low if x]
    return len(at) == len(names) >= 3 and at == sorted(at)


def shape_of(spec: dict) -> str:
    for key, shape in (("frames", "frames"), ("categories", "table"), ("items", "items"), ("groups", "groups"), ("samples", "samples"), ("boxes", "boxes"), ("matrix", "matrix"),
                       ("links", "links"), ("measures", "measures"), ("sets", "sets"), ("tasks", "tasks"), ("tiles", "tiles")):
        if key in spec:
            return shape
    return "value"


def facts(spec: dict) -> Facts:
    f = Facts(shape_of(spec))
    if f.shape == "table":
        cats, series = spec["categories"], spec["series"]
        f.rows, f.cols, f.names = len(series), len(cats), tuple(s["name"] for s in series)
        f.values = [v for s in series for v in s["values"]]
        f.time = follow(cats)
        f.years = f.time and all((k := _year_key(c)) is not None and 1000 <= k <= 2200 for c in cats)
        f.long, f.bands = _wide(cats), _bands(cats)
        f.counts_only = all(v >= 0 and v == int(v) for v in f.values)
        one = series[0]["values"]
        same = sum(a == b for a, b in zip(one, one[1:]))
        f.holds = f.rows == 1 and f.cols >= 5 and f.cols * 0.4 <= same < f.cols - 1
        f.whole = f.rows >= 2 and all(abs(sum(s["values"][i] for s in series) - 100) <= 1.5 for i in range(f.cols)) or f.rows == 1 and abs(sum(one) - 100) <= 1.5
        f.ranks = f.rows >= 3 and all(sorted(s["values"][i] for s in series) == list(range(1, f.rows + 1)) for i in range(f.cols))
        tops = [max(abs(s["values"][i]) for s in series) for i in range(f.cols)]
        f.apart = not f.time and min(tops) > 0 and max(tops) / min(tops) >= 20
    elif f.shape == "items":
        f.cols, f.values = len(spec["items"]), [x["value"] for x in spec["items"]]
        f.nested, f.long = any("children" in x for x in spec["items"]), _wide([x["label"] for x in spec["items"]])
        f.whole = abs(sum(f.values) - 100) <= 1.5
    elif f.shape == "groups":
        f.rows, f.cols = len(spec["groups"]), sum(len(g["points"]) for g in spec["groups"])
    elif f.shape == "samples":
        f.rows, f.cols = len(spec["samples"]), max(len(s["values"]) for s in spec["samples"])
        f.values = [v for s in spec["samples"] for v in s["values"]]
    elif f.shape == "matrix":
        f.rows, f.cols, f.values = len(spec["matrix"]["y"]), len(spec["matrix"]["x"]), [v for r in spec["matrix"]["values"] for v in r]
    above = [v for v in f.values if v > 0]
    f.below = any(v < 0 for v in f.values)
    f.both = f.below and bool(above)
    f.ratio = max(above) / min(above) if above else 1.0
    f.counts = bool(f.values) and all(v == int(v) and 0 <= v <= 100 for v in f.values)
    return f


def _wide(names: list[str]) -> bool:
    return any(len(c) > 14 for c in names) and (len(names) >= 5 or max(len(c) for c in names) > 20)


# -- the same data in another form's shape ---------------------------------------------------------------------------
def convert(spec: dict, chart: str) -> dict | None:
    """The same figures as ``chart``, or None when that form needs data this visual does not hold."""
    if spec.get("kind") != "plot":
        return None
    have, out = shape_of(spec), copy.deepcopy(spec)
    out["chart"] = chart
    out.pop("why", None)
    need = charts.CHARTS[chart]["shape"] if chart in charts.CHARTS else "table" if chart in CATEGORICAL else "items" if chart in PARTS_OF_WHOLE else "groups" if chart in POINTS else \
        {"boxplot": "boxes", "heatmap": "matrix", "sankey": "links", "bar_race": "frames"}.get(chart, "value")

    def without(*keys: str) -> dict:
        for k in keys:
            out.pop(k, None)
        return out
    if chart == "slope":
        out = charts.turned(out)
    if have == need:
        if have == "items" and chart not in ("sunburst", "treemap", *charts.NESTING):
            for x in out["items"]:
                x.pop("children", None)
    elif have == "table" and need == "items" and len(spec["series"]) == 1:
        out["items"] = [{"label": c, "value": v} for c, v in zip(spec["categories"], spec["series"][0]["values"])][:40]
        without("categories", "series")
    elif have == "items" and need == "table":
        rows = [x for x in spec["items"]]
        out["categories"], out["series"] = [x["label"] for x in rows], [{"name": spec.get("unit") or "Value", "values": [x["value"] for x in rows]}]
        without("items", "icon")
    elif have == "table" and need == "matrix" and len(spec["categories"]) <= 30 and len(spec["series"]) >= 2:
        out["matrix"] = {"x": _short_names(spec["categories"]), "y": _short_names([s["name"] for s in spec["series"]]), "values": [list(s["values"]) for s in spec["series"]]}
        without("categories", "series")
    elif have == "matrix" and need == "table" and len(spec["matrix"]["y"]) <= 8:
        m = spec["matrix"]
        out["categories"], out["series"] = list(m["x"]), [{"name": y, "values": list(row)} for y, row in zip(m["y"], m["values"])]
        without("matrix")
    elif have == "table" and need == "measures" and len(spec["series"]) == 2 and len(spec["categories"]) <= 12:
        goal = next((i for i, s in enumerate(spec["series"]) if re.search(r"target|goal|plan|budget|quota|meta|previsto|or[cç]amento", s["name"], re.I)), 1)
        a, b = spec["series"][1 - goal]["values"], spec["series"][goal]["values"]
        out["measures"] = [{"label": c, "value": x, "target": y} for c, x, y in zip(spec["categories"], a, b)]
        without("categories", "series")
    elif have == "samples" and need == "boxes" and all(len(s["values"]) >= 3 for s in spec["samples"]):
        out["boxes"] = [{"label": s["name"], **templates.quartiles(s["values"])} for s in spec["samples"]]
        without("samples")
    elif have == "samples" and chart == "histogram" and len(spec["samples"]) == 1 and len(spec["samples"][0]["values"]) >= 5:
        out["categories"], counts = templates.histogram_data(spec["samples"][0]["values"])
        out["series"] = [{"name": "Count", "values": counts}]
        without("samples", "unit")
    else:
        return None
    return out


def _short_names(names: list[str]) -> list[str]:
    from .normalize import _dedupe

    return _dedupe(names, 24)


def possible(spec: dict, chart: str) -> dict | None:
    """The visual as ``chart`` when that can be drawn, else None."""
    out = spec if chart == spec["chart"] else convert(spec, chart)
    if out is None:
        return None
    try:
        _semantic_plot(out)
    except VisualError:
        return None
    return out


# -- the scores ------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Fit:
    chart: str
    score: float
    why: str                              # "English~Portuguese"


_LOWHIGH = (r"\b(?:min\w*|low\w*|m[ií]nim\w*|menor)\b", r"\b(?:max\w*|high\w*|m[aá]xim\w*|maior)\b")
_SEXES = (r"\b(?:fe?male|women|mulheres|femin\w+)\b", r"\b(?:male|men|homens|masculin\w+)\b")
_PRICES = (r"\bopen\w*|abertura", r"\bhigh|m[aá]xim|\balta", r"\blow|m[ií]nim|\bbaixa", r"\bclos\w+|fechamento")
_GOAL = (r"\b(?:targets?|goals?|plan(?:ned)?|budget|quota|metas?|previsto|or[cç]amento)\b",)


def _named(names: tuple, patterns: tuple) -> bool:
    return all(any(re.search(p, x, re.I) for x in names) for p in patterns)


def _table(f: Facts, w: set[str], add) -> None:
    n = f.cols
    if f.rows == 1:
        if f.time:
            add("line", 7 if n >= 5 else 5, "one value followed through time~um valor seguido no tempo")
            add("bar", 7 if n <= 4 else 5 if n <= 12 else 3, "a few moments to compare~poucos momentos para comparar")
            add("step", 9 if f.holds else 8 if "steps" in w else 0, "the value holds and then changes at one moment~o valor se mantém e muda de uma vez")
            if not f.below:
                add("area", 7.5 if "volume" in w else 4, "the amount itself matters, not only its course~a quantidade importa, não só o percurso")
            add("stripes", 8 if "climate" in w and n >= 30 else 5.5 if "climate" in w and n >= 10 else 0, "a long climate series, cold to warm at a glance~uma longa série do clima, do frio ao quente")
        else:
            add("bar", 3 if f.ratio >= 150 and n <= 10 and not f.below else 7 if n <= 12 and not f.long else 4, "a few things on one scale~poucas coisas numa escala")
            add("bar_horizontal", 7.5 if f.long and n <= 15 else 7 if 12 < n <= 15 else 6 if "rank" in w and n >= 5 else 4, "names that need room~nomes que precisam de espaço")
            add("histogram", 9 if f.bands and f.counts_only and "spread" in w else 0, "how many fall in each band~quantos caem em cada faixa")
            add("lollipop", 8 if n > 15 and not f.bands else 3, "many categories in little space~muitas categorias em pouco espaço")
            if not f.below:
                add("proportional", 8 if f.ratio >= 150 and n <= 10 else 0, "sizes so far apart that short bars would vanish~tamanhos tão distantes que barras curtas sumiriam")
                if f.whole or "share" in w:
                    _shares(f, w, add, 8 if f.whole else 5)
            add("waterfall", 8 if f.both and "gains" in w else 0, "gains and losses that lead to a result~ganhos e perdas que levam a um resultado")
        return
    # several series
    two = f.rows == 2
    if f.rows == 4 and _named(f.names, _PRICES):
        add("candlestick", 12, "open, high, low and close of each period~abertura, máxima, mínima e fechamento de cada período")
        add("ohlc", 9, "open, high, low and close of each period~abertura, máxima, mínima e fechamento de cada período")
    if f.rows in (2, 3) and _named(f.names, _LOWHIGH):
        add("range", 11, "the lowest and highest of each~o menor e o maior de cada um")
    if two and _named(f.names, _SEXES) and n >= 4:
        add("population_pyramid", 11 if "ages" in w or f.time or n >= 6 else 6, "two groups over the same age bands~dois grupos nas mesmas faixas de idade")
    if two and _named(f.names, _GOAL) and not f.below:
        add("bullet", 11, "each value against its target~cada valor diante da sua meta")
    if "opinion" in w and f.rows >= 3 and f.whole:
        add("bar_diverging", 11, "answers on two sides of a middle~respostas dos dois lados de um meio")
    if f.ranks and n >= 2:
        add("bump", 12, "places in a ranking, moment by moment~posições num ranking, momento a momento")
    if f.time:
        moments = n
        if moments == 2:
            add("slope", 9, "exactly two moments~exatamente dois momentos")
        if "ranks" in w and f.rows >= 3 and moments >= 3:
            add("bump", 10, "who led, and when it changed~quem liderou, e quando mudou")
        add("line", 6 if f.rows >= 6 else 8 if moments >= 5 else 5, "several courses on one scale~vários percursos numa escala")
        add("small_multiples", 9.5 if f.rows >= 6 or f.rows >= 4 and "many" in w else 3, "too many lines for one picture: one small chart each~linhas demais numa só figura: um gráfico pequeno para cada")
        add("bar_grouped", 6 if moments <= 4 else 3, "a few moments to compare~poucos momentos para comparar")
        if not f.below:
            add("area_stacked", 8.5 if f.whole or "share" in w else 3, "how the parts of a total changed~como as partes de um total mudaram")
            add("bar_percent", 9 if f.whole and moments <= 6 else 3, "the make-up of each moment~a composição de cada momento")
        return
    if two:
        years = [_year_key(x) for x in f.names]
        if "before" in w or all(y is not None and 1000 <= y <= 2200 for y in years):
            add("slope", 9 if n <= 8 else 5, "how each one moved between two moments~como cada um mudou entre dois momentos")
            add("dumbbell", 8.5, "two moments for many things~dois momentos para muitas coisas")
        add("dumbbell", 7.5 if n > 8 else 4, "the gap between two values~a distância entre dois valores")
    if f.apart and n >= 3 and f.rows >= 2:
        add("table_chart", 8 if f.rows >= 2 and ("exact" in w or f.rows * n >= 12) else 5, "measures of different size, each on its own scale~medidas de tamanhos diferentes, cada uma na sua escala")
        add("parallel", 7 if f.rows >= 4 else 4, "many measures, each with its own scale~muitas medidas, cada uma com a sua escala")
    if not f.below:
        whole = f.whole or "within" in w
        add("bar_percent", 9 if whole else 0, "the make-up of each one, whatever its size~a composição de cada um, seja qual for o tamanho")
        add("bar_stacked", 7.5 if "share" in w and not whole else 3, "parts that add up to a total~partes que somam um total")
        add("dot_plot", 8 if f.rows >= 3 and n >= 7 else 3, "several values each: dots stay readable where bars crowd~vários valores para cada um: pontos ficam legíveis onde barras se apertam")
    add("bar_grouped", 7 if f.rows * n <= 24 else 4, "a few values side by side~poucos valores lado a lado")


def _shares(f: Facts, w: set[str], add, base: float) -> None:
    n = f.cols
    add("donut", base + (0.5 if n <= 6 else -1 if n <= 8 else -9), "the parts of one whole~as partes de um todo")
    add("treemap", base + (1 if n > 8 else -3), "too many parts for a ring~partes demais para uma rosca")
    if f.whole:
        add("waffle", base + (1 if n <= 3 and f.counts else -2 if n <= 5 else -9), "a few whole percents, square by square~poucas porcentagens inteiras, quadrado a quadrado")
    add("icon_array", base + 3 if "people" in w and n <= 4 and sum(f.values) <= 100.5 else 0, "a chance, shown as people~uma chance, mostrada em pessoas")


def _items(f: Facts, w: set[str], add) -> None:
    n = f.cols
    if "words" in w and n >= 8:
        add("word_cloud", 11, "words by how often they come~palavras pela frequência")
    if "levels" in w and n <= 8:
        add("pyramid", 11, "levels that rest on one another~níveis que se apoiam uns nos outros")
    if f.nested:
        add("sunburst", 8 if n <= 6 else 5, "parts with parts of their own~partes com suas próprias partes")
        add("treemap", 7.5, "parts with parts of their own~partes com suas próprias partes")
        add("circle_pack", 5, "parts inside parts~partes dentro de partes")
        return
    _shares(f, w, add, 8)
    add("proportional", 9 if f.ratio >= 150 and not f.whole and n <= 10 and "share" not in w else 0, "sizes so far apart that thin slices would vanish~tamanhos tão distantes que fatias finas sumiriam")
    add("bar_horizontal", 7 if n > 8 else 5, "many parts, easy to rank~muitas partes, fáceis de ordenar")


def _others(spec: dict, f: Facts, w: set[str], add) -> None:
    if f.shape == "groups":
        points = [p for g in spec["groups"] for p in g["points"]]
        stamps = [_year_key(p.get("label", "")) for p in spec["groups"][0]["points"]]
        path = f.rows == 1 and 4 <= f.cols <= 40 and all(s is not None for s in stamps) and stamps == sorted(stamps)
        add("scatter", 7, "two measures of many things~duas medidas de muitas coisas")
        add("bubble", 9 if all("size" in p for p in points) else 0, "a third measure as size~uma terceira medida como tamanho")
        add("connected_scatter", 10 if path else 0, "two measures moving through time~duas medidas andando no tempo")
        add("quadrant", 10 if "quadrants" in spec or "sort" in w and f.cols <= 30 else 0, "things sorted by two scores~coisas ordenadas por duas notas")
        add("hexbin", 9 if f.cols > 400 else 0, "so many points that they would cover each other~tantos pontos que cobririam uns aos outros")
        add("contour", 8 if f.cols > 150 and "spread" in w else 0, "where the points gather~onde os pontos se juntam")
        if spec["chart"] == "xy":
            add("xy", 12, "one curve~uma curva")
    elif f.shape == "samples":
        n, r = f.cols, f.rows
        ties = 1 - len(set(f.values)) / len(f.values)
        if r == 1:
            add("histogram", 8 if n >= 30 else 3, "how often each size comes~com que frequência cada tamanho aparece")
            add("beeswarm", 7.5 if 12 <= n < 120 else 4, "every value shown~todos os valores à vista")
            add("strip", 8 if n < 12 and ties < 0.2 else 4, "a handful of values~um punhado de valores")
            add("density", 5, "the smooth shape of the spread~a forma suave da distribuição")
        else:
            add("strip", 8 if n < 10 and ties < 0.2 else 3, "a handful of values in each group~um punhado de valores em cada grupo")
            add("jitter", 8.2 if n < 12 and ties >= 0.2 else 3, "equal values stay visible~valores iguais ficam visíveis")
            add("beeswarm", 8 if 10 <= n < 40 and r <= 6 else 4, "every value shown~todos os valores à vista")
            add("violin", 8.5 if n >= 40 and r <= 6 else 4, "the shape of each group~a forma de cada grupo")
            add("ridgeline", 9 if n >= 12 and r >= 7 else 3, "many groups, one above the other~muitos grupos, um acima do outro")
            add("boxplot", 7 if n >= 12 else 3, "median and quartiles of each group~mediana e quartis de cada grupo")
    elif f.shape == "matrix":
        binary = set(f.values) <= {0, 1}
        add("matrix_dots", 11 if binary else 0, "only yes or no at each crossing~só sim ou não em cada cruzamento")
        add("heatmap", 7, "a value at every crossing~um valor em cada cruzamento")
        add("category_bubble", 8 if not f.below and not binary and f.rows * f.cols <= 40 and f.ratio >= 20 else 4, "amounts that differ much, as circles~quantidades bem diferentes, como círculos")
    elif f.shape == "links":
        pairs = {(x["source"], x["target"]) for x in spec["links"]}
        back = sum((b, a) in pairs for a, b in pairs)
        add("sankey", 9, "flows from one side to the other~fluxos de um lado para o outro")
        add("chord", 10 if back else 6, "amounts in both directions~quantidades nos dois sentidos")
        add("arc", 5, "links along one line~ligações ao longo de uma linha")
    elif f.shape == "sets":
        n = f.rows
        meet = {tuple(sorted(int(v) for v in o["of"])) for o in spec.get("overlaps", []) if o.get("size", 1) > 0}
        every = len(meet) == (1 if n == 2 else 4)
        sized = all("size" in s for s in spec["sets"]) and any("size" in o for o in spec.get("overlaps", []))
        add("venn", 9 if every or not sized else 5, "what is shared and what is not~o que é comum e o que não é")
        add("euler", 10 if sized or not every and n == 3 and meet else 5, "only the overlaps that exist~só as interseções que existem")


PLAYFUL = ("radial_bar", "voronoi", "stream", "bump_area", "polar_bar", "rose", "semi_donut", "pictogram", "radial_histogram", "horizon", "marimekko")


def rank(spec: dict, question: str = "") -> list[Fit]:
    """Every form this data can take that the rules speak for, best first, each with its reason."""
    f, w, found = facts(spec), wants(question), {}

    def add(chart: str, score: float, why: str) -> None:
        if score > 0 and score > found.get(chart, Fit(chart, 0, "")).score:
            found[chart] = Fit(chart, score, why)
    if f.shape == "table":
        _table(f, w, add)
    elif f.shape == "items":
        _items(f, w, add)
    else:
        _others(spec, f, w, add)
    return sorted((x for x in found.values() if possible(spec, x.chart)), key=lambda x: -x.score)


STAYS = 2.0                               # how much better another form must be to replace the one already chosen
# Forms chosen for a meaning the figures alone do not show: the ranking of data shapes has nothing to say against them.
MEANT = ("histogram", "waterfall", "pareto", "funnel", "radar", "gauge", "bar_race", "xy", "pyramid", "word_cloud", "combo", "quadrant", "icon_array", "stripes", "population_pyramid", "bar_diverging", "contour")


def pick(spec: dict, question: str = "") -> dict:
    """The visual in its best form, with ``why`` in the visual's own language when the form was changed."""
    if spec.get("kind") == "map":
        return map_style(spec, question)
    if spec.get("kind") != "plot" or spec["chart"] in MEANT or spec["chart"] in PLAYFUL:
        return spec
    order = rank(spec, question)
    if not order:
        return spec
    mine = next((x.score for x in order if x.chart == spec["chart"]), 3.0)
    top = order[0]
    if top.chart == spec["chart"] or top.score < mine + STAYS:
        return spec
    out = possible(spec, top.chart)
    if out is None:
        return spec
    out = copy.deepcopy(out)
    out["why"] = reason(top.why, spec)
    return tidy(out)


_BLOCKS = re.compile(r"\b(?:tiles?|blocks|equal squares|blocos|ladrilhos|quadrados)\b", re.I)
_HEAT = re.compile(r"\bheat ?maps?\b|\bhot ?spots?\b|mapa de calor|\bdensity\b|\bdensidade\b|\bconcentra(?:ted?|tion|[cç][aã]o|m)\b", re.I)


def map_style(spec: dict, question: str = "") -> dict:
    """Countries as equal blocks when asked for; many places as heat, where a crowd of pins could not be read."""
    places, valued = len(spec.get("markers", [])), sum("value" in c for c in spec.get("countries", []))
    style = "tiles" if valued >= 3 and _BLOCKS.search(question or "") else \
        "heat" if places >= 5 and (_HEAT.search(question or "") or (places >= 16 and not valued)) else ""
    return {**spec, "style": style} if style and "style" not in spec else spec


def reason(why: str, spec: dict) -> str:
    pt = bool(re.search(r"[ãõçáéíóúâêô]", f"{spec.get('title', '')} {spec.get('summary', '')}", re.I))
    return why.split("~")[pt][:140]


def tidy(spec: dict) -> dict:
    """The order a form is read in: longest first where nothing else gives the categories an order."""
    if spec["chart"] in ("lollipop", "bar_horizontal", "dot_plot", "radial_bar") and not follow(spec["categories"]) and not _bands(spec["categories"]):
        first = spec["series"][0]["values"]
        order = sorted(range(len(first)), key=lambda i: -first[i])
        spec["categories"] = [spec["categories"][i] for i in order]
        for s in spec["series"]:
            s["values"] = [s["values"][i] for i in order]
    return spec
