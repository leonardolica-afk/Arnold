"""The chart types beyond the basic ones: what each is for, the data it needs, and how to check it (pure).

Every type belongs to one *shape* of data, so a model (or the user) gives plain data once and the engine decides how
to draw it (``best.py``):

``table``     categories and series of numbers, as for bars and lines
``items``     named amounts, sometimes with parts of their own
``matrix``    rows x columns
``groups``    points with x and y
``links``     from, to, how much
``samples``   every single measurement of one or more groups
``measures``  a value with its target and the bands behind it
``sets``      two or three sets and what they share
``tasks``     things with a beginning and an end
``tiles``     one equal square per state or region

``CHARTS`` holds one entry per type: names, the words people ask for it with, the rule for when it fits, and what the
model fills in. The page draws them in ``web/forms_*.js``. ``check`` says what a schema cannot, ``items`` names the parts
of a chart that can be pointed at; both match the page.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Optional

F = re.I | re.U


def _s(n: int) -> dict:
    return {"type": "string", "maxLength": n}


_N = {"type": "number"}


def _arr(items: dict, lo: int, hi: int) -> dict:
    return {"type": "array", "items": items, "minItems": lo, "maxItems": hi}


def _obj(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


HEAD = {"title": _s(72), "summary": _s(200)}


def _table(series: tuple = (1, 6), cats: tuple = (2, 30)) -> dict:
    return _obj({**HEAD, "unit": _s(16), "x_label": _s(40), "y_label": _s(40), "categories": _arr(_s(32), *cats),
                 "series": _arr(_obj({"name": _s(32), "values": _arr(_N, *cats)}, ["name", "values"]), *series)},
                ["title", "summary", "unit", "categories", "series"])


_PART = {"label": _s(32), "value": _N}
ITEMS = _obj({**HEAD, "unit": _s(16), "items": _arr(_obj(_PART, ["label", "value"]), 2, 30)}, ["title", "summary", "unit", "items"])
NESTED = _obj({**HEAD, "unit": _s(16),
               "items": _arr(_obj({**_PART, "children": _arr(_obj(_PART, ["label", "value"]), 1, 6)}, ["label", "value"]), 2, 8)},
              ["title", "summary", "unit", "items"])
MATRIX = _obj({**HEAD, "unit": _s(16), "matrix": _obj({"x": _arr(_s(24), 2, 12), "y": _arr(_s(24), 2, 12),
                                                         "values": _arr(_arr(_N, 2, 12), 2, 12)}, ["x", "y", "values"])},
              ["title", "summary", "matrix"])
_POINT = _obj({"x": _N, "y": _N, "label": _s(32)}, ["x", "y"])
GROUPS = _obj({**HEAD, "x_label": _s(40), "y_label": _s(40),
               "groups": _arr(_obj({"name": _s(32), "points": _arr(_POINT, 3, 60)}, ["name", "points"]), 1, 4)},
              ["title", "summary", "x_label", "y_label", "groups"])
QUADRANT = _obj({**HEAD, "x_label": _s(40), "y_label": _s(40), "quadrants": _arr(_s(32), 4, 4), "x_split": _N, "y_split": _N,
                 "groups": GROUPS["properties"]["groups"]}, ["title", "summary", "x_label", "y_label", "quadrants", "groups"])
LINKS = _obj({**HEAD, "unit": _s(16),
              "links": _arr(_obj({"source": _s(32), "target": _s(32), "value": _N}, ["source", "target", "value"]), 2, 30)},
             ["title", "summary", "unit", "links"])
SAMPLES = _obj({**HEAD, "unit": _s(16), "samples": _arr(_obj({"name": _s(32), "values": _arr(_N, 3, 60)}, ["name", "values"]), 1, 8)},
               ["title", "summary", "unit", "samples"])
MEASURES = _obj({**HEAD, "unit": _s(16),
                 "measures": _arr(_obj({"label": _s(32), "value": _N, "target": _N, "ranges": _arr(_N, 2, 4)}, ["label", "value", "target"]), 1, 10)},
                ["title", "summary", "unit", "measures"])
SETS = _obj({**HEAD, "sets": _arr(_obj({"name": _s(32), "size": _N, "items": _arr(_s(40), 0, 6)}, ["name"]), 2, 3),
             "overlaps": _arr(_obj({"of": _arr(_N, 2, 3), "size": _N, "items": _arr(_s(40), 0, 6)}, ["of"]), 0, 4)},
            ["title", "summary", "sets", "overlaps"])
TASKS = _obj({**HEAD, "tasks": _arr(_obj({"label": _s(40), "start": _s(16), "end": _s(16), "group": _s(24), "done": _N},
                                         ["label", "start", "end"]), 2, 24)}, ["title", "summary", "tasks"])

ICONS = ("person", "house", "car", "tree", "coin", "drop", "heart", "star", "book", "phone", "bolt", "cup", "leaf", "box", "dot")


def _c(shape: str, name: str, use: str, hint: str, named: str, alias: list[str], schema: Optional[dict] = None, about: str = "compare") -> dict:
    return {"shape": shape, "name": name, "use": use, "hint": hint, "named": named, "alias": alias, "schema": schema, "about": about}


_ONE = _table((1, 1))
_TWO = _table((2, 2))
_TIME = _table((1, 6), (3, 60))

CHARTS: dict[str, dict] = {
    # -- comparison --
    "lollipop": _c("table", "Lollipop~Pirulito", "one measure over many categories, in little space",
                   "One series. Categories are the things compared.", r"lolli ?pop (?:chart|plot|graph)s?|gr[aá]fico (?:de )?pirulitos?",
                   ["lollipop", "lollipop chart", "pirulito"], _ONE),
    "bullet": _c("measures", "Bullet~Meta", "an actual value against its target, with bands for poor, fair and good",
                 "Each measure has its value, its target, and ranges: the upper ends of the bands, from low to high.",
                 r"bullet (?:chart|graph)s?|gr[aá]fico (?:de )?bullet", ["bullet", "bullet chart", "bullet graph", "target chart"], MEASURES),
    "dot_plot": _c("table", "Dots~Pontos na linha", "several values per category on one scale (no bars, no zero needed)",
                   "One series per value; every series has one value per category.", r"(?:cleveland )?dot ?plots?|dot charts?|gr[aá]fico de pontos",
                   ["dot plot", "dot chart", "cleveland dot plot", "grafico de pontos"]),
    "pictogram": _c("items", "Pictogram~Pictograma", "a few amounts counted out in rows of small icons",
                    "Items are the things counted; icon is the one that suits them all.", r"pictogra(?:m|ph)s?(?: chart)?|pictogramas?",
                    ["pictogram", "pictograph", "isotype", "pictograma"],
                    _obj({**HEAD, "unit": _s(16), "icon": {"enum": list(ICONS)}, "items": _arr(_obj(_PART, ["label", "value"]), 2, 8)},
                         ["title", "summary", "unit", "icon", "items"])),
    "proportional": _c("items", "Areas~Áreas", "a few amounts that differ hugely in size, as circles of matching area", "Items are the things compared.",
                       r"proportional (?:area|circles?|symbols?)(?: chart)?|icon charts?|[aá]reas? proporciona(?:l|is)|c[ií]rculos proporcionais",
                       ["proportional area", "proportional area chart", "proportional circles", "icon chart", "area proporcional"], ITEMS),
    "range": _c("table", "Ranges~Faixas", "the lowest and highest value of each category",
                "Two series: the lowest values, then the highest; a third may give the typical value.",
                r"range (?:plot|chart|bar)s?|span charts?|min[- ]max charts?|floating bars?|gr[aá]fico de (?:faixas?|intervalos?)",
                ["range", "range plot", "range chart", "span chart", "floating bar", "min max", "grafico de faixas"], _table((2, 3))),
    "radial_bar": _c("table", "Round bars~Barras redondas", "a few values as arcs of one ring each, for attention more than exact reading",
                     "One series of positive values, at most eight.", r"radial bar(?: chart)?s?|circular bar(?: chart)?s?|barras? radia(?:l|is)",
                     ["radial bar", "radial bar chart", "circular bar chart", "barra radial"], _table((1, 1), (2, 10))),
    "parallel": _c("table", "Parallel~Paralelas", "several things over many different measures, each measure on its own scale",
                   "Categories are the measures (3 to 8); one series per thing compared.",
                   r"parallel (?:coordinates?|coordinate plots?|plots?)|coordenadas paralelas", ["parallel coordinates", "parallel", "parallel plot", "coordenadas paralelas"],
                   _table((2, 8), (3, 8))),
    "matrix_dots": _c("matrix", "Yes or no~Sim ou não", "which of these have which of those: yes or no at every crossing",
                      "values has one row per y label; 1 for yes, 0 for no.", r"matrix (?:chart|diagram)s?|feature matrix|yes[- ]no (?:grid|matrix)|matriz de (?:recursos|rela[cç][oõ]es)",
                      ["matrix chart", "feature matrix", "relation matrix", "matriz de recursos"], MATRIX),
    "small_multiples": _c("table", "Small charts~Pequenos gráficos", "many series over the same categories, one small chart each on the same scale",
                          "One series per small chart; every series has one value per category.",
                          r"small multiples?|trellis(?: charts?)?|facet(?:ed)? (?:chart|plot|grid)s?|panel charts?|pequenos m[uú]ltiplos",
                          ["small multiples", "small multiple", "trellis", "facets", "faceted", "panel chart", "pequenos multiplos"], _table((2, 8), (2, 30))),
    "word_cloud": _c("items", "Words~Palavras", "the words of a text, larger the more often they come", "Items are the words; values are how often they come.",
                     r"word ?clouds?|tag clouds?|nuvem de (?:palavras|tags)", ["word cloud", "wordcloud", "tag cloud", "nuvem de palavras"], ITEMS),
    "slope": _c("table", "Slopes~Inclinações", "how several things changed between exactly two moments",
                "Exactly two series: the values at the first moment and at the second.", r"slope ?(?:charts?|graphs?)|gr[aá]fico de inclina[cç][aã]o",
                ["slope", "slope chart", "slopegraph", "slope graph"], _TWO),
    "table_chart": _c("table", "Coloured table~Tabela colorida", "exact numbers over several measures, each column coloured on its own scale",
                      "Categories are the rows; one series per column.", r"(?:colou?red|heat) tables?|table (?:chart|heat ?map)s?|highlight tables?|tabelas? colorid\w*",
                      ["table chart", "heat table", "highlight table", "coloured table", "colored table", "tabela colorida"]),
    "category_bubble": _c("matrix", "Bubble grid~Grade de bolhas", "amounts at the crossings of two sets of categories, as circles",
                          "values has one row per y label, each row one amount per x label.",
                          r"categorical scatter(?: ?plot)?s?|bubble (?:grid|matrix|table)s?|balloon plots?|grade de bolhas|matriz de bolhas",
                          ["categorical scatter", "categorical scatterplot", "bubble matrix", "bubble grid", "balloon plot", "matriz de bolhas"], MATRIX),
    "quadrant": _c("groups", "Quadrants~Quadrantes", "things placed by two scores and sorted into four named fields",
                   "quadrants names the fields: top left, top right, bottom left, bottom right. Label every point.",
                   r"quadrant (?:chart|matrix|plot|diagram|map)s?|(?:2 ?x ?2|two[- ]by[- ]two|eisenhower|impact[- ]effort|priority|bcg) (?:matrix|grid)|matriz (?:de )?(?:eisenhower|bcg|priorid\w+|impacto\w*)|gr[aá]fico de quadrantes?",
                   ["quadrant", "quadrant chart", "2x2 matrix", "eisenhower matrix", "quadrante"], QUADRANT),
    # -- relation --
    "connected_scatter": _c("groups", "Path~Caminho", "how two measures moved together from moment to moment",
                            "Points in order of time; label each with its moment.", r"connected scatter(?: ?plot)?s?|dispers[aã]o conectada",
                            ["connected scatter", "connected scatterplot", "path plot", "dispersao conectada"], GROUPS, "relate"),
    "hexbin": _c("groups", "Hexagons~Hexágonos", "where a very large number of points gather", "Every point is one measurement.",
                 r"hex(?:agonal)?[ -]?bin(?:ning|s)?(?: plot| chart)?|hexagon(?:al)? (?:plot|chart|map)s?|gr[aá]fico de hex[aá]gonos", ["hexbin", "hexagonal binning", "hex bin", "hexagons"], GROUPS, "relate"),
    "contour": _c("groups", "Contours~Contornos", "the peaks and valleys in how densely points lie", "Every point is one measurement.",
                  r"contour (?:plot|chart|line|map)s?|density contours?|2d density|gr[aá]fico de contornos?|gr[aá]fico de curvas de n[ií]vel", ["contour", "contour plot", "2d density", "contornos"], GROUPS, "relate"),
    # -- parts of a whole --
    "bar_percent": _c("table", "100% bars~Barras 100%", "how the make-up differs from one category to the next, whatever their size",
                      "One series per part; every series has one value per category.",
                      r"(?:100 ?%|percent(?:age)?|normali[sz]ed|proportional) (?:stacked )?(?:bar|column)s?(?: charts?)?|barras? (?:empilhadas? )?(?:de )?100 ?%",
                      ["100 stacked bar", "percent stacked bar", "100 stacked column", "normalized stacked bar", "percentage bar", "barras 100"], None, "part"),
    "bar_diverging": _c("table", "Two sides~Dois lados", "answers from disagree to agree, or gains against losses, on two sides of a middle line",
                        "One series per answer, from the most negative to the most positive.",
                        r"diverging (?:stacked )?(?:bar|column)s?(?: charts?)?|likert(?: (?:chart|scale|plot)s?)?|barras? divergentes?|escala likert",
                        ["diverging bar", "diverging stacked bar", "likert", "likert chart", "barras divergentes"], None, "part"),
    "population_pyramid": _c("table", "Population pyramid~Pirâmide etária", "two groups back to back over the same age bands",
                             "Categories are the age bands from young to old; exactly two series, such as men and women.",
                             r"(?:population|age|age[- ]sex) pyramids?|pir[aâ]mides? (?:et[aá]rias?|populaciona(?:l|is)|demogr[aá]ficas?)|butterfly charts?|tornado charts?",
                             ["population pyramid", "age pyramid", "butterfly chart", "tornado chart", "piramide etaria"], _TWO, "part"),
    "icon_array": _c("items", "Out of 100 people~De 100 pessoas", "a chance or share shown as people out of a hundred",
                     "Items are the shares in percent, at most four; what is left stays grey.", r"icon arrays?|(?:people|person) (?:array|grid)s?|matriz de [ií]cones",
                     ["icon array", "people grid", "matriz de icones"], ITEMS, "part"),
    "waffle": _c("items", "Waffle~Waffle", "the shares of one whole as a hundred squares, for at most four or five parts",
                 "Items are the parts of the same whole.", r"waffle (?:chart|plot|diagram)s?|square pie|gr[aá]fico (?:de )?waffle", ["waffle", "waffle chart", "square pie"], ITEMS, "part"),
    "semi_donut": _c("items", "Half ring~Meia rosca", "the shares of one whole as half a ring (seats, a balance of two sides)",
                     "Items are the parts, in the order they stand from left to right.",
                     r"(?:semi[- ]?circ(?:le|ular)|half|parliament) (?:donuts?|doughnuts?|pies?|charts?)|meia rosca|semic[ií]rculo",
                     ["semicircle donut", "semi circle donut", "half donut", "half pie", "parliament chart", "meia rosca"], ITEMS, "part"),
    "marimekko": _c("table", "Marimekko~Marimekko", "shares within shares: column width and height both count",
                    "One series per part; every series has one amount per category.", r"marimekkos?(?: charts?)?|mekko charts?|mosaic (?:plot|chart)s?",
                    ["marimekko", "marimekko chart", "mekko", "mosaic plot", "mosaic"], None, "part"),
    "circle_pack": _c("items", "Packed circles~Círculos", "parts within parts as circles inside circles", "Each item may have children.",
                      r"circle pack(?:ing|s)?(?: chart)?|packed (?:circles|bubbles?)(?: chart)?|circular tree ?maps?|c[ií]rculos (?:aninhados|empacotados)",
                      ["circle packing", "circle pack", "packed bubbles", "packed circles", "circular treemap", "circulos empacotados"], NESTED, "part"),
    "voronoi": _c("items", "Cells~Células", "the parts of a whole as cells of one round field, for the look of it", "Items are the parts of the same whole.",
                  r"voronoi (?:tree ?map|diagram|chart)s?|convex tree ?maps?", ["voronoi", "voronoi treemap", "convex treemap"], ITEMS, "part"),
    "dendrogram": _c("items", "Branches~Ramos", "a whole that branches into parts and their parts, with amounts", "Each item may have children.",
                     r"dendrograms?|cluster trees?|dendrogramas?", ["dendrogram", "cluster tree", "dendrograma"], NESTED, "part"),
    "venn": _c("sets", "Venn~Venn", "what two or three things have in common and what is their own",
               "sets are the circles; items are short phrases true of that one only. overlaps: of lists the set numbers (0, 1, 2), items what they share.",
               r"venn(?: diagrams?)?|diagramas? de venn", ["venn", "venn diagram", "diagrama de venn"], SETS, "part"),
    "euler": _c("sets", "Sets~Conjuntos", "sets that only partly meet, or lie one inside the other",
                "Like a Venn diagram, but only overlaps that really exist are listed; give sizes when they are known.",
                r"euler diagrams?|diagramas? de euler", ["euler", "euler diagram", "diagrama de euler"], SETS, "part"),
    "pyramid": _c("items", "Pyramid~Pirâmide", "levels that rest on one another, the broad base first",
                  "Items are the levels from the top down; equal values when only the order counts.",
                  r"(?<!population )(?<!age )pyramid (?:chart|diagram|graph)s?|(?:chart|diagram) as a pyramid|gr[aá]fico (?:de |em )?pir[aâ]mide",
                  ["pyramid chart", "pyramid diagram", "pyramid", "piramide"], ITEMS, "part"),
    # -- time --
    "stream": _c("table", "Stream~Correnteza", "how many parts swell and shrink over time, when the shape counts more than the figures",
                 "Categories are time points; one series per part.", r"stream ?(?:graphs?|charts?)|theme ?rivers?|gr[aá]fico de correnteza",
                 ["stream", "streamgraph", "stream graph", "stream chart", "theme river"], _TIME, "time"),
    "bump": _c("table", "Ranks~Posições", "who stood first, second, third at each moment", "Categories are time points; one series per competitor, with the amounts or the ranks.",
               r"bump charts?|rank(?:ing)? (?:over time|charts?|flows?)|gr[aá]fico de posi[cç][oõ]es", ["bump", "bump chart", "rank chart", "ranking over time"], _table((2, 8), (2, 30)), "time"),
    "bump_area": _c("table", "Ranks and size~Posição e tamanho", "ranks and amounts together over time", "Categories are time points; one series per competitor.",
                    r"(?:bump area|area bump|ribbon)(?: charts?)?", ["bump area", "area bump", "bump area chart", "ribbon chart"], _table((2, 8), (2, 30)), "time"),
    "spline": _c("table", "Smooth line~Linha suave", "a quantity that changes smoothly between the measured moments", "Categories are the time points in order.",
                 r"spline (?:chart|graph|line)s?|smooth(?:ed)? lines?(?: charts?)?|linhas? suaves?", ["spline", "spline chart", "smooth line", "linha suave"], _TIME, "time"),
    "step": _c("table", "Step line~Linha em degraus", "a value that holds until it changes at one moment (a rate, a price, a limit)",
               "Categories are the moments in order.", r"step(?:ped)? (?:line|chart|plot|graph)s?(?: charts?)?|linhas? em degraus?|gr[aá]fico (?:de|em) degraus?",
               ["step line", "step chart", "stepped line", "step", "linha em degraus"], _TIME, "time"),
    "candlestick": _c("table", "Candles~Velas", "the open, high, low and close of a price in each period",
                      "Exactly four series in this order: Open, High, Low, Close.", r"candle(?: ?stick)? (?:chart|graph|plot)s?|gr[aá]fico de velas|velas japonesas",
                      ["candlestick", "candle stick", "candlestick chart", "candles", "velas"], _table((4, 4), (3, 60)), "time"),
    "ohlc": _c("table", "Price bars~Barras de preço", "the open, high, low and close of a price in each period, as thin bars",
               "Exactly four series in this order: Open, High, Low, Close.", r"ohlc(?: (?:chart|bar)s?)?|open[- ]high[- ]low[- ]close", ["ohlc", "ohlc chart", "price bars"], _table((4, 4), (3, 60)), "time"),
    "gantt": _c("tasks", "Plan~Plano", "tasks with a beginning and an end on one time line (a project plan, reigns, eras that overlap)",
                "start and end are both dates (2026-03-01, 2026-03 or 2026) or both plain numbers such as week 1 to 4. done is 0 to 100.",
                r"gantt(?: (?:chart|diagram)s?)?|project (?:schedule|plan) chart|gr[aá]fico de gantt|diagrama de gantt", ["gantt", "gantt chart", "project schedule"], TASKS, "time"),
    "barcode": _c("samples", "Barcode~Código de barras", "when single events happened, one thin mark each",
                  "Each group holds the moments (years, hours, positions) of its events.", r"bar ?code (?:plot|chart)s?|event plots?|rug plots?|gr[aá]fico de c[oó]digo de barras",
                  ["barcode", "barcode plot", "event plot", "rug plot"], SAMPLES, "time"),
    # -- distribution --
    "density": _c("samples", "Density~Densidade", "the smooth shape of how values are spread", "Each group holds its single measurements.",
                  r"density (?:plot|curve|chart)s?|kde(?: plots?)?|kernel density|(?:gr[aá]fico|curva) de densidade", ["density", "density plot", "kde", "kernel density", "densidade"], SAMPLES, "spread"),
    "ridgeline": _c("samples", "Ridges~Cristas", "the spread of many groups, one curve above the other", "One group per curve, in a meaningful order.",
                    r"ridge ?line (?:plot|chart)s?|joy ?plots?|ridge plots?", ["ridgeline", "ridgeline plot", "joyplot", "ridge plot"], SAMPLES, "spread"),
    "horizon": _c("table", "Horizon~Horizonte", "many long series in little height, high values folded into darker bands",
                  "Categories are time points; one series per row.", r"horizon (?:chart|graph|plot)s?|gr[aá]fico de horizonte", ["horizon", "horizon chart", "horizon graph"], _table((1, 8), (6, 60)), "spread"),
    "radial_histogram": _c("table", "Round histogram~Histograma circular", "how often each hour, direction or month comes, around a circle",
                           "Categories in their circular order; one series of counts.", r"(?:radial|circular|polar) histograms?|rose diagrams?|wind roses?|histogramas? (?:radia(?:l|is)|circular(?:es)?)|rosa dos ventos",
                           ["radial histogram", "circular histogram", "wind rose", "rose diagram", "histograma circular"], _table((1, 1), (4, 36)), "spread"),
    "strip": _c("samples", "Strip~Faixa de pontos", "every single value of a few small groups", "Each group holds its single measurements.",
                r"strip ?(?:plot|chart)s?|gr[aá]fico de faixa de pontos", ["strip", "strip plot", "stripplot"], SAMPLES, "spread"),
    "jitter": _c("samples", "Scattered strip~Pontos espalhados", "every single value, nudged aside so that equal ones stay visible", "Each group holds its single measurements.",
                 r"jitter(?:ed)? (?:strip )?(?:plot|chart)s?", ["jitter", "jitter plot", "jittered strip plot"], SAMPLES, "spread"),
    "stripes": _c("table", "Stripes~Listras", "a long series as coloured stripes, cold to warm (warming stripes)", "Categories are the years or decades in order; one series.",
                  r"(?:warming|climate|colou?red) stripes?|one[- ]dimensional heat ?maps?|1d heat ?maps?|listras (?:do aquecimento|clim[aá]ticas|coloridas)",
                  ["stripes", "warming stripes", "climate stripes", "one dimensional heatmap", "listras"], _table((1, 1), (5, 60)), "spread"),
    "beeswarm": _c("samples", "Swarm~Enxame", "every single value side by side, so the crowd shows its own shape", "Each group holds its single measurements.",
                   r"bee ?swarms?(?: (?:plot|chart)s?)?|swarm ?plots?|gr[aá]fico (?:de )?enxame", ["beeswarm", "bee swarm", "swarm plot", "beeswarm plot"], SAMPLES, "spread"),
    "violin": _c("samples", "Violins~Violinos", "the shape of the spread in several groups, with the median", "Each group holds its single measurements.",
                 r"violin ?(?:plot|chart)s?|gr[aá]fico (?:de )?violinos?", ["violin", "violin plot", "violinplot", "violino"], SAMPLES, "spread"),
    # -- places and links --
    "tile_map": _c("tiles", "Tile map~Mapa de blocos", "one value per state as equal tiles, so small states count as much as large ones",
                   "Items are the states of the USA or of Brazil by name, with their values.",
                   r"tile (?:grid )?maps?|state tiles?|mapa de blocos|grade de estados", ["tile map", "tile grid map", "mapa de blocos"],
                   _obj({**HEAD, "unit": _s(16), "items": _arr(_obj(_PART, ["label", "value"]), 3, 51)}, ["title", "summary", "unit", "items"]), "place"),
    "chord": _c("links", "Chords~Cordas", "how much goes between every pair of a few groups, in both directions",
                "Each link goes from one group to another with an amount; both directions may be listed.", r"chord (?:diagram|chart)s?|diagrama de cordas?",
                ["chord", "chord diagram", "chord chart", "cordas"], LINKS, "flow"),
    "arc": _c("links", "Arcs~Arcos", "which things along one line are linked, and how strongly", "Name the things in their order along the line; each link joins two of them.",
              r"arc (?:diagram|chart|plot)s?|diagrama de arcos?", ["arc", "arc diagram", "arcos"], LINKS, "flow"),
}


def _of(shape: str) -> tuple[str, ...]:
    return tuple(k for k, c in CHARTS.items() if c["shape"] == shape)


# What a reply calls them, where "<name> chart" would sound wrong.
SPOKEN = {"range": "range chart", "bar_percent": "100% stacked bar chart", "bar_diverging": "diverging bar chart", "matrix_dots": "yes-or-no grid", "small_multiples": "set of small charts",
          "word_cloud": "word cloud", "table_chart": "coloured table", "category_bubble": "bubble grid", "connected_scatter": "connected scatter plot", "hexbin": "hexagon plot", "contour": "contour plot",
          "population_pyramid": "population pyramid", "icon_array": "picture of a hundred people", "semi_donut": "half ring", "circle_pack": "packed circles", "voronoi": "cell map", "dendrogram": "tree of parts",
          "venn": "Venn diagram", "euler": "Euler diagram", "stream": "stream graph", "bump": "rank chart", "bump_area": "rank and size chart", "spline": "smooth line chart", "step": "step line chart",
          "ohlc": "price bar chart", "gantt": "plan", "barcode": "barcode plot", "density": "density curve", "ridgeline": "ridge plot", "radial_histogram": "round histogram", "strip": "strip plot", "jitter": "strip plot",
          "stripes": "stripes", "beeswarm": "swarm plot", "violin": "violin plot", "tile_map": "tile map", "chord": "chord diagram", "arc": "arc diagram", "dot_plot": "dot plot", "parallel": "parallel coordinates plot",
          "proportional": "area chart of circles"}


TABLE, AMOUNTS, POINTS, MATRICES, LINKED, SAMPLED = (_of(s) for s in ("table", "items", "groups", "matrix", "links", "samples"))
ROWS = ("parallel", "small_multiples", "bump", "bump_area", "stream", "horizon")   # told series by series, not category by category
NESTING = ("circle_pack", "dendrogram")                                            # items that may have parts of their own
SHARES = ("icon_array", "waffle", "semi_donut", "voronoi", "circle_pack", "dendrogram")  # their items are parts of one whole
OHLC = ("candlestick", "ohlc")
WHOLE_TABLES = ("bar_percent", "marimekko", "stream", "bump_area", "population_pyramid", "radial_bar", "radial_histogram")   # amounts, never below zero


# -- moments of a plan ----------------------------------------------------------------------------------------------
_DATE = re.compile(r"(\d{4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?")
_CLOCK = re.compile(r"(\d{1,2}):(\d{2})")


def scale_of(texts: list[str]) -> str:
    """What the starts and ends of a plan are: "date", "clock", "number", or "" when they cannot share one line."""
    texts = [t.strip() for t in texts]
    if texts and all(_CLOCK.fullmatch(t) for t in texts):
        return "clock"
    if texts and all((m := _DATE.fullmatch(t)) and 1000 <= int(m[1]) <= 2999 for t in texts):
        return "date"
    return "number" if texts and all(re.fullmatch(r"-?\d+(?:\.\d+)?", t) for t in texts) else ""


def moment(text: str, scale: str, end: bool = False) -> Optional[float]:
    """Where a start or an end stands on the line. "2026-03" begins on the first and ends with the last day of March."""
    text = text.strip()
    try:
        if scale == "clock":
            h, m = (int(x) for x in text.split(":"))
            return h + m / 60 if h <= 24 and m < 60 else None
        if scale == "number":
            return float(text)
        year, month, day = _DATE.fullmatch(text).groups()
        at = date(int(year), int(month or 1), int(day or 1))
        if end and day:
            at += timedelta(days=1)
        elif end and month and at.month < 12:
            at = at.replace(month=at.month + 1)
        elif end:
            at = date(at.year + 1, 1, 1)
        return float(at.toordinal())
    except (AttributeError, ValueError, OverflowError):
        return None


# -- what a schema cannot say ---------------------------------------------------------------------------------------
def _refuse(ok: bool, why: str) -> None:
    if not ok:
        raise ValueError(why)


def _distinct(names: list, what: str) -> None:
    _refuse(len(set(names)) == len(names), f"The visual repeats {what}.")


NEEDS = {"table": ("categories", "series"), "items": ("items",), "matrix": ("matrix",), "groups": ("groups",), "links": ("links",),
         "samples": ("samples",), "measures": ("measures",), "sets": ("sets",), "tasks": ("tasks",), "tiles": ("tiles",)}


def turned(spec: dict) -> dict:
    """A table of two moments and many things, with the moments as its two series (the way a slope chart reads it)."""
    cats, rows = spec.get("categories", []), spec.get("series", [])
    if len(cats) != 2 or len(rows) < 3:
        return spec
    return {**spec, "categories": [s["name"] for s in rows], "series": [{"name": c, "values": [s["values"][i] for s in rows]} for i, c in enumerate(cats)]}


def check(spec: dict) -> None:
    """Raises ValueError with a plain reason. The parts these types share with older ones are checked in ``spec.py``."""
    chart = spec["chart"]
    shape, name = CHARTS[chart]["shape"], chart.replace("_", " ")
    for key in NEEDS[shape]:
        _refuse(key in spec, f"A {name} chart needs {key!r}.")
    if shape == "table":
        n, rows = len(spec["categories"]), spec["series"]
        least = {"range": 2, "slope": 1, "population_pyramid": 2, "parallel": 2, "small_multiples": 2, "bump": 2, "bump_area": 2, "candlestick": 4, "ohlc": 4}.get(chart, 1)
        _refuse(len(rows) >= least, f"A {name} chart needs {least} series.")
        _refuse(chart not in OHLC or len(rows) == 4, "A price chart needs exactly four series: open, high, low and close.")
        _refuse(chart != "population_pyramid" or len(rows) == 2, "A population pyramid needs exactly two series.")
        _refuse(chart != "range" or len(rows) <= 3, "A range chart takes the lowest, the highest and perhaps the typical values.")
        _refuse(chart not in ("lollipop", "radial_bar", "radial_histogram", "stripes") or len(rows) == 1, f"A {name} chart shows one series.")
        _refuse(chart != "slope" or len(rows) == 2, "A slope chart needs exactly two moments.")
        _refuse(chart != "parallel" or n >= 3, "Parallel coordinates need at least three measures.")
        _refuse(chart not in ("bump", "bump_area", "stream", "stripes", "horizon", "step", "spline") or n >= 2, f"A {name} chart needs at least two moments.")
        if chart in WHOLE_TABLES:
            _refuse(all(v >= 0 for s in rows for v in s["values"]), f"The amounts of a {name} chart cannot be negative.")
            _refuse(any(v > 0 for s in rows for v in s["values"]), "The amounts add up to nothing.")
        if chart in OHLC:
            for o, h, lo, c in zip(*(s["values"] for s in rows)):
                _refuse(lo <= min(o, c) and h >= max(o, c), "Each period needs low <= open and close <= high.")
        if chart == "range":
            _refuse(all(a <= b for a, b in zip(rows[0]["values"], rows[1]["values"])), "Each range must go from the lowest to the highest value.")
    elif shape == "items" and chart == "icon_array":
        _refuse(sum(x["value"] for x in spec["items"]) <= 100.5, "The shares of an icon array cannot pass 100 percent.")
    elif shape == "matrix":
        m = spec["matrix"]
        _refuse(chart != "matrix_dots" or all(v in (0, 1) for row in m["values"] for v in row), "A yes or no chart holds only 1 and 0.")
        _refuse(chart != "category_bubble" or all(v >= 0 for row in m["values"] for v in row), "A bubble cannot have a negative size.")
    elif shape == "links":
        _refuse(any(x["value"] > 0 for x in spec["links"]), "The links add up to nothing.")
        _distinct([(x["source"], x["target"]) for x in spec["links"]], "a link")
        _refuse(all(x["source"] != x["target"] for x in spec["links"]), "A link cannot go to itself.")
        _refuse(all(x["value"] >= 0 for x in spec["links"]), "A link cannot have a negative amount.")
    elif shape == "samples":
        _distinct([s["name"] for s in spec["samples"]], "a group name")
        if chart in ("density", "ridgeline", "violin"):
            _refuse(all(len(set(s["values"])) >= 2 and len(s["values"]) >= 3 for s in spec["samples"]), "A curve needs at least three measurements that differ.")
    elif shape == "measures":
        _distinct([m["label"] for m in spec["measures"]], "a label")
        for m in spec["measures"]:
            _refuse(m["value"] >= 0 and m.get("target", 0) >= 0, "A bullet chart starts at zero: no negative values.")
            r = m.get("ranges", [])
            _refuse(all(a < b for a, b in zip([0, *r], r)), "The bands must grow from low to high.")
    elif shape == "sets":
        _distinct([s["name"] for s in spec["sets"]], "a set")
        seen = []
        for o in spec.get("overlaps", []):
            of = sorted(o["of"])
            _refuse(len(set(of)) == len(of) and all(v == int(v) and 0 <= v < len(spec["sets"]) for v in of), "An overlap names a set that is not there.")
            seen.append(tuple(of))
            sizes = [spec["sets"][int(v)].get("size") for v in of]
            _refuse("size" not in o or all(s is None or o["size"] <= s for s in sizes), "An overlap cannot be larger than its sets.")
        _distinct(seen, "an overlap")
    elif shape == "tasks":
        tasks = spec["tasks"]
        scale = scale_of([t for x in tasks for t in (x["start"], x["end"])])
        _refuse(bool(scale), "The starts and ends must all be dates, all be hours, or all be numbers.")
        _distinct([(t["label"], t["start"]) for t in tasks], "a task")
        for t in tasks:
            a, b = moment(t["start"], scale), moment(t["end"], scale, True)
            _refuse(a is not None and b is not None and a <= b, "A task must end after it begins.")
    elif shape == "tiles":
        _distinct([(t["col"], t["row"]) for t in spec["tiles"]], "a tile's place")
        _distinct([t["label"] for t in spec["tiles"]], "a tile")


# -- the parts that can be pointed at (the page gives the same ids) ---------------------------------------------------
def items(spec: dict, number) -> Optional[list[tuple[str, str, str]]]:
    """(id, name, detail) of each part, or None for the types the older rules already name. ``number`` writes a figure."""
    chart, unit = spec["chart"], (" " + spec["unit"]) if spec.get("unit") else ""
    shape = CHARTS[chart]["shape"]
    if chart in ROWS:
        cats = spec["categories"]
        pick = range(len(cats)) if len(cats) <= 8 else sorted({0, len(cats) // 2, len(cats) - 1})
        return [(f"series-{i}", s["name"], " · ".join(f"{cats[k]} {number(s['values'][k])}" for k in pick) + unit) for i, s in enumerate(spec["series"])]
    if shape == "items" and chart not in SHARES:
        flat = chart == "pyramid" and len({x["value"] for x in spec["items"]}) == 1
        return [(f"item-{i}", x["label"], f"level {i + 1}" if flat else number(x["value"]) + unit) for i, x in enumerate(spec["items"])]
    if chart == "matrix_dots":
        m = spec["matrix"]
        return [(f"row-{i}", y, ", ".join(x for x, v in zip(m["x"], m["values"][i]) if v) or "none") for i, y in enumerate(m["y"])]
    if shape == "samples":
        out = []
        for i, s in enumerate(spec["samples"]):
            v = sorted(s["values"])
            mid = (v[(len(v) - 1) // 2] + v[len(v) // 2]) / 2
            out.append((f"row-{i}", s["name"], f"{len(v)} values · median {number(mid)}{unit} · from {number(v[0])} to {number(v[-1])}"))
        return out
    if shape == "measures":
        return [(f"row-{i}", m["label"], number(m["value"]) + unit + (f" · target {number(m['target'])}{unit}" if "target" in m else "")) for i, m in enumerate(spec["measures"])]
    if shape == "sets":
        def told(x: dict) -> str:
            return " · ".join(([number(x["size"]) + unit] if "size" in x else []) + x.get("items", [])) or "–"
        names = [s["name"] for s in spec["sets"]]
        return [(f"set-{i}", s["name"], told(s)) for i, s in enumerate(spec["sets"])] + \
               [(f"both-{i}", " + ".join(names[int(v)] for v in sorted(o["of"])), told(o)) for i, o in enumerate(spec.get("overlaps", []))]
    if shape == "tasks":
        return [(f"row-{i}", t["label"], f"{t['start']} – {t['end']}" + (f" · {t['group']}" if "group" in t else "") + (f" · {number(t['done'])}%" if "done" in t else "")) for i, t in enumerate(spec["tasks"])]
    if shape == "tiles":
        return [(f"item-{i}", t["name"], number(t["value"]) + unit) for i, t in enumerate(spec["tiles"])]
    return None


# -- the states as equal tiles --------------------------------------------------------------------------------------
_US = """AK Alaska 0 0|ME Maine 10 0|VT Vermont 9 1|NH New Hampshire 10 1|WA Washington 0 2|ID Idaho 1 2|MT Montana 2 2|ND North Dakota 3 2|MN Minnesota 4 2|
IL Illinois 5 2|WI Wisconsin 5 1|MI Michigan 6 2|NY New York 8 2|RI Rhode Island 10 2|MA Massachusetts 9 2|OR Oregon 0 3|NV Nevada 1 3|WY Wyoming 2 3|SD South Dakota 3 3|IA Iowa 4 3|
IN Indiana 5 3|OH Ohio 6 3|PA Pennsylvania 7 3|NJ New Jersey 8 3|CT Connecticut 9 3|CA California 0 4|UT Utah 1 4|CO Colorado 2 4|NE Nebraska 3 4|MO Missouri 4 4|KY Kentucky 5 4|
WV West Virginia 6 4|VA Virginia 7 4|MD Maryland 8 4|DE Delaware 9 4|AZ Arizona 1 5|NM New Mexico 2 5|KS Kansas 3 5|AR Arkansas 4 5|TN Tennessee 5 5|NC North Carolina 6 5|SC South Carolina 7 5|
DC District of Columbia 8 5|OK Oklahoma 3 6|LA Louisiana 4 6|MS Mississippi 5 6|AL Alabama 6 6|GA Georgia 7 6|HI Hawaii 0 7|TX Texas 3 7|FL Florida 8 7"""
_BR = """RR Roraima 1 0|AP Amapá 3 0|AM Amazonas 1 1|PA Pará 2 1|MA Maranhão 3 1|CE Ceará 4 1|RN Rio Grande do Norte 5 1|AC Acre 0 2|RO Rondônia 1 2|TO Tocantins 2 2|PI Piauí 3 2|
PB Paraíba 5 2|PE Pernambuco 4 2|MT Mato Grosso 1 3|GO Goiás 2 3|BA Bahia 3 3|SE Sergipe 4 3|AL Alagoas 5 3|MS Mato Grosso do Sul 1 4|DF Distrito Federal 2 4|MG Minas Gerais 3 4|ES Espírito Santo 4 4|
SP São Paulo 2 5|RJ Rio de Janeiro 3 5|PR Paraná 2 6|SC Santa Catarina 2 7|RS Rio Grande do Sul 2 8"""


def _fold(text: str) -> str:
    import unicodedata

    return re.sub(r"[^a-z ]", "", "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))).strip()


def _grid(text: str) -> dict[str, tuple[str, str, int, int]]:
    out = {}
    for row in text.replace("\n", "").split("|"):
        code, *name, col, line = row.split(" ")
        tile = (code, " ".join(name), int(col), int(line))
        out[code.lower()] = out[_fold(tile[1])] = tile
    return out


STATES = {"us": _grid(_US), "br": _grid(_BR)}


def tiles(pairs: list[tuple[str, float]]) -> list[dict]:
    """The tiles for (state, value) pairs, all of one country; a name that is not a state of it is left out."""
    grid = max(STATES.values(), key=lambda g: sum(_fold(n) in g for n, _ in pairs))
    out: dict[str, dict] = {}
    for name, value in pairs:
        tile = grid.get(_fold(name))
        if tile and tile[0] not in out:
            out[tile[0]] = {"label": tile[0], "name": tile[1], "col": tile[2], "row": tile[3], "value": value}
    return list(out.values())
