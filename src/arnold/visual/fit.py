"""Which visual types fit a question and its answer (pure, English and Portuguese).

A model asked "what would you draw?" tends to pick the same type for everything, most often a
flowchart of its own reasoning. These checks keep every type to its job, whoever proposed it:

``signals(question, answer)`` reads what the text offers a picture: places and regions, an
ordered procedure, dated events, quantities, options compared, parts of a whole, kinds of
something, a cycle, several aspects of a topic, relationships, a time series.
``fits(type_id, sig)`` is the veto: a flowchart needs a procedure, a timeline dated events, a
globe a place, a data chart something measurable, a simulation its own subject. It is applied
to the catalog offered to the model (``allowed``), to the model's choice, and to every fallback.
``ranked(sig)`` orders the fitting types locally (no model): the fallback when the model's choice
is vetoed or fails, and the hint for the decide request.

"Where is Hungary in Europe?" therefore can only become a globe or a map, "How does binary search
work?" a flowchart, "Why did Rome fall?" a mind map (or a timeline when the answer is dated), and
"How much does a Lamborghini cost?" nothing at all.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from . import catalog, charts, choose, geo, numwords

_F = re.I | re.U

LOCATION = re.compile(
    r"\b(where(?:'s|\s+is|\s+are|\s+was|\s+were|\s+does|\s+do|abouts)?|located|location|situated|placed|"
    r"position(?:ed)?|lies|in which (?:part|region|continent|country)|which (?:part|region|continent|side|country)|"
    r"what (?:part|region|continent|side)|neighbo(?:u)?r\w*|borders?|bordering|next to|close to|on (?:a|the) "
    r"(?:map|globe)|maps?|globe|geograph\w*|onde|localiza\w*|situad[oa]s?|em que (?:parte|regi[aã]o|continente|"
    r"pa[ií]s)|qual (?:parte|regi[aã]o|continente|lado)|vizinh\w*|fronteir\w*|faz divisa|no mapa|no globo|mapas?|"
    r"globo|geogr\w*)\b", _F)
REGIONS = {
    # name (folded) -> member countries to highlight when the region itself is the subject
    "scandinavia": ["578", "752", "208"], "escandinavia": ["578", "752", "208"],
    "nordic countries": ["578", "752", "208", "246", "352"], "paises nordicos": ["578", "752", "208", "246", "352"],
    "baltic states": ["233", "428", "440"], "paises balticos": ["233", "428", "440"],
    "benelux": ["056", "528", "442"], "iberian peninsula": ["724", "620"], "peninsula iberica": ["724", "620"],
    "british isles": ["826", "372"], "ilhas britanicas": ["826", "372"],
    "balkans": ["070", "191", "688", "499", "807", "008", "100", "705"], "balcas": ["070", "191", "688", "499",
                                                                                 "807", "008", "100", "705"],
    "middle east": ["682", "368", "364", "760", "400", "422", "376", "887", "512", "784", "634", "414", "048"],
    "oriente medio": ["682", "368", "364", "760", "400", "422", "376", "887", "512", "784", "634", "414", "048"],
    "southeast asia": ["764", "704", "116", "418", "104", "458", "702", "360", "608"],
    "sudeste asiatico": ["764", "704", "116", "418", "104", "458", "702", "360", "608"],
    "central asia": ["398", "860", "795", "417", "762"], "asia central": ["398", "860", "795", "417", "762"],
    "central america": ["320", "084", "340", "222", "558", "188", "591"],
    "america central": ["320", "084", "340", "222", "558", "188", "591"],
    "horn of africa": ["231", "706", "232", "262"], "chifre da africa": ["231", "706", "232", "262"],
    "maghreb": ["504", "012", "788", "434"], "magreb": ["504", "012", "788", "434"],
    # continents: context for a place ("Hungary in Europe"), not highlighted as a whole
    "europe": [], "europa": [], "asia": [], "africa": [], "oceania": [], "north america": [],
    "south america": [], "latin america": [], "america do sul": [], "america do norte": [],
    "america latina": [], "eastern europe": [], "western europe": [], "southern europe": [],
    "northern europe": [], "central europe": [], "europa oriental": [], "europa ocidental": [],
    "leste europeu": [], "europa central": [], "the mediterranean": [], "mediterraneo": [],
    "the caribbean": [], "caribe": [], "antarctica": ["010"], "antartida": ["010"],
}
# The countries of a continent or a wider region (UN M49 regions, ISO numeric ids as in countries.json), shown when
# the region itself is asked to be seen ("draw me a 3D globe with Asia highlighted" drew Australia). Only for that:
# in ``REGIONS`` a continent stays context, so "the history of Europe" is not read as a place to locate. Left out:
# specks far from any continent (British Indian Ocean Territory, French Southern Lands, Heard Island, Saint Helena).
_M49 = {
    "northern africa": "012 818 434 504 729 788 732",
    "eastern africa": "108 174 262 232 231 404 450 454 480 508 646 690 706 728 800 834 894 716",
    "middle africa": "024 120 140 148 178 180 226 266 678",
    "southern africa": "072 748 426 516 710",
    "western africa": "204 854 132 384 270 288 324 624 430 466 478 562 566 686 694 768",
    "central asia": "398 417 762 795 860",
    "eastern asia": "156 344 446 392 408 410 496 158",
    "south-eastern asia": "096 116 360 418 458 104 608 702 764 626 704",
    "southern asia": "004 050 064 356 364 462 524 586 144",
    "western asia": "051 031 048 196 268 368 376 400 414 422 512 634 682 275 760 792 784 887",
    "eastern europe": "112 100 203 348 616 498 642 643 703 804",
    "northern europe": "248 208 233 234 246 831 352 372 833 832 428 440 578 752 826",
    "southern europe": "008 020 070 191 300 336 380 470 499 807 620 674 688 705 724",
    "western europe": "040 056 250 276 438 442 492 528 756",
    "caribbean": "660 028 533 044 052 092 136 192 531 212 214 308 332 388 500 630 652 659 662 663 670 534 780 796 850",
    "central america": "084 188 222 320 340 484 558 591",
    "south america": "032 068 076 152 170 218 238 239 328 600 604 740 858 862",
    "northern america": "060 124 304 666 840",
    "australia and new zealand": "036 554 574",
    "melanesia": "242 540 598 090 548",
    "micronesia": "316 296 584 583 520 580 585",
    "polynesia": "016 184 258 570 612 882 776 876",
    "antarctica": "010",
}
_M49 = {k: v.split() for k, v in _M49.items()}


def _union(*names: str) -> list[str]:
    return [c for n in names for c in _M49[n]]


_AFRICA = ("northern africa", "eastern africa", "middle africa", "southern africa", "western africa")
_ASIA = ("central asia", "eastern asia", "south-eastern asia", "southern asia", "western asia")
_EUROPE = ("eastern europe", "northern europe", "southern europe", "western europe")
_OCEANIA = ("australia and new zealand", "melanesia", "micronesia", "polynesia")
CONTINENTS = {
    "africa": _union(*_AFRICA), "asia": _union(*_ASIA), "europe": _union(*_EUROPE),
    "north america": _union("northern america", "central america", "caribbean"),
    "south america": _M49["south america"], "oceania": _union(*_OCEANIA), "antarctica": _M49["antarctica"],
    "latin america": _union("central america", "caribbean", "south america"),
    "eastern europe": _M49["eastern europe"], "western europe": _M49["western europe"],
    "southern europe": _M49["southern europe"], "northern europe": _M49["northern europe"],
    "central europe": "276 616 203 703 040 348 756 438 705".split(),
    "the caribbean": _M49["caribbean"],
    "the mediterranean": "724 250 492 380 470 705 191 070 499 008 300 792 196 760 422 376 275 818 434 788 012 504".split(),
}
for _pt, _en in (("europa", "europe"), ("america do norte", "north america"), ("america do sul", "south america"),
                 ("america latina", "latin america"), ("europa oriental", "eastern europe"),
                 ("leste europeu", "eastern europe"), ("europa ocidental", "western europe"),
                 ("europa central", "central europe"), ("caribe", "the caribbean"),
                 ("mediterraneo", "the mediterranean"), ("antartida", "antarctica")):
    CONTINENTS[_pt] = CONTINENTS[_en]
# how a region is titled when it is shown (keys as matched: folded, lower case)
REGION_TITLES = {"europa": "Europa", "asia": "Asia", "africa": "Africa", "oceania": "Oceania",
                 "america do norte": "América do Norte", "america do sul": "América do Sul",
                 "america latina": "América Latina", "europa oriental": "Europa Oriental",
                 "leste europeu": "Leste Europeu", "europa ocidental": "Europa Ocidental",
                 "europa central": "Europa Central", "caribe": "Caribe", "mediterraneo": "Mediterrâneo",
                 "antartida": "Antártida", "the caribbean": "The Caribbean", "the mediterranean": "The Mediterranean"}


def region_members(region: str) -> list[str]:
    """The countries to highlight for a region asked to be seen: the named group, else its continent."""
    return REGIONS.get(region) or CONTINENTS.get(region, [])


def region_title(region: str, pt: bool = False) -> str:
    title = REGION_TITLES.get(region) or region.title()
    if pt:
        title = {"Asia": "Ásia", "Africa": "África", "Oceania": "Oceania"}.get(title, title)
    return title


_REGION_RE = re.compile(r"\b(" + "|".join(sorted((re.escape(k) for k in REGIONS), key=len, reverse=True)) + r")\b")

PROCEDURE = re.compile(
    r"\b(how to|steps?|stages|phases|procedure|algorithm|recipe|workflow|pipeline|instructions?|tutorial|"
    r"walk me through|step[- ]by[- ]step|decision tree|flow ?chart|process(?:es)?|lifecycle|life cycle|"
    r"passos?|etapas?|fases|procedimento|algoritmo|receita|fluxo de trabalho|instru[cç][oõ]es|passo a passo|"
    r"fluxograma|processos?|como fazer|como se faz)\b", _F)
HISTORY = re.compile(
    r"\b(history|historical|timeline|chronolog\w*|when did|when was|evolution|origins?|rise and fall|fall of|"
    r"rise of|biography|milestones|centur(?:y|ies)|era|dynasty|empire|war|revolution|hist[oó]ri\w*|linha do tempo|"
    r"cronolog\w*|quando (?:foi|aconteceu|surgiu)|evolu[cç][aã]o|origem|origens|ascens[aã]o|queda d|biografia|"
    r"marcos|s[eé]culos?|dinastia|imp[eé]rio|guerra|revolu[cç][aã]o)\b", _F)
COMPARE = re.compile(
    r"\b(compar\w*|vs\.?|versus|differences?|different from|differ|better|worse|pros and cons|advantages and "
    r"disadvantages|which is (?:better|bigger|larger|faster|cheaper)|diferen[cç]as?|melhor|pior|"
    r"pr[oó]s e contras|vantagens e desvantagens|qual [eé] (?:melhor|maior|mais))\b", _F)
PARTS = re.compile(
    r"\b(share|shares|percentage|percent|proportion|breakdown|composition|made of|consists? of|distribution of|"
    r"budget|split|mix|fatia|porcentagem|percentual|propor[cç][aã]o|composi[cç][aã]o|feit[oa] de|distribui[cç][aã]o|"
    r"or[cç]amento|divis[aã]o|matriz)\b", _F)
KINDS = re.compile(
    r"\b(types? of|kinds? of|sorts? of|categories|classification|classif\w+|taxonom\w*|hierarch\w*|family tree|"
    r"org(?:anization(?:al)?)? chart|branches of|tipos? de|categorias|classifica\w*|taxonomia|hierarqui\w*|"
    r"[aá]rvore geneal[oó]gica|organograma|ramos d)\b", _F)
CYCLE = re.compile(r"\b(cycles?|cyclic\w*|loops?|feedback|recurring|repeats?|over and over|ciclos?|c[ií]clic\w*|"
                   r"retroalimenta\w*|se repete)\b", _F)
ASPECTS = re.compile(
    r"\b(causes?|reasons?|why (?:did|do|does|is|are|was|were)|factors?|aspects?|effects?|consequences?|impacts?|"
    r"benefits?|features?|characteristics?|components?|parts of|elements?|principles?|ideas?|overview|summary|"
    r"main points|key points|pillars?|causas?|motivos?|raz[oõ]es|por ?que|fatores|aspectos|efeitos|consequ[eê]ncias|"
    r"impactos|benef[ií]cios|caracter[ií]sticas|componentes|elementos|princ[ií]pios|ideias|vis[aã]o geral|resumo|"
    r"pontos principais|pilares)\b", _F)
# "interactive" is how the user wants the visual, not a relationship in the subject ("an interactive simulation")
RELATIONS = re.compile(
    r"\b(relationships?|relations?|relate[sd]?|connect\w*|links? between|interact(?!ive)\w*|architecture|ecosystem|network|"
    r"structure of|depend\w*|food (?:web|chain)|rela[cç][aã]o|rela[cç][oõ]es|conex\w*|conect\w*|intera[cç](?!tiv)\w*|"
    r"arquitetura|ecossistema|rede|estrutura d|depend\w*|cadeia alimentar)\b", _F)
TIME_SERIES = re.compile(
    r"\b(since|over (?:the )?(?:years|decades|time|centur\w*|last)|trend|growth|grew|evolution of|changed?|per year|"
    r"annual\w*|yearly|by year|decades?|from \d{4} to \d{4}|between \d{4} and \d{4}|desde|ao longo|tend[eê]ncia|"
    r"crescimento|cresceu|evolu[cç][aã]o d|mudou|por ano|anual|d[eé]cadas?|de \d{4} a \d{4})\b", _F)
MEASURES_RELATED = re.compile(r"\b(correlat\w*|relationship between|rela[cç][aã]o entre|depends on|depende d[eo])\b", _F)
CORRELATION = re.compile(r"\b(correlat\w*|relationship between|scatter|depends on|versus|vs\.?|rela[cç][aã]o entre|"
                         r"dispers[aã]o)\b", _F)
SPREAD = re.compile(r"\b(distribution|spread|histogram|bell curve|quartiles?|median|outliers?|variance|"
                    r"(?:salary|salaries|price|income|wage|pay|age|rent) ranges?|range of (?:salaries|prices|incomes|"
                    r"wages|ages|rents)|distribui[cç][aã]o|histograma|mediana|quartis?|faixas? salariai?s?)\b", _F)
# "The distribution of adult heights" is the spread of one measured quantity (a histogram): its 68% and 95%
# are not the parts of a whole, unlike "the distribution of seats by party".
MEASURE_SPREAD = re.compile(
    r"\b(?:distribution|spread) of (?:the |a )?(?:[\w'-]+ ){0,2}?(?:heights?|weights?|ages?|incomes?|salar(?:y|ies)|"
    r"wages?|scores?|grades?|marks|prices?|temperatures?|sizes?|lengths?|durations?|lifespans?|life expectancy|"
    r"rainfall|iq|speeds?|returns?|errors?|delays?|waiting times?|birth ?weights?|reaction times?|test results?)\b|"
    r"\bdistribui[cç][aã]o d[aeo]s? (?:[\w-]+ ){0,2}?(?:alturas?|pesos?|idades?|rendas?|sal[aá]rios?|notas?|"
    r"pre[cç]os?|temperaturas?|tamanhos?|dura[cç][oõ]es|velocidades?)\b", _F)
FLOWS = re.compile(r"\b(flows?|where (?:does|do) .{0,30} (?:go|come from)|sources? and uses?|ends? up|sankey|"
                   r"fluxos?|para onde vai|de onde vem)\b", _F)
# What flows and can be measured: "where does the energy used in the US come from and where does it go?"
MEASURED_FLOW = re.compile(r"\b(energy|electricity|power|fuel|oil|gas|water|money|cash|budget|funds?|taxes|exports?|"
                           r"imports?|trade|goods|food|carbon|emissions?|materials?|waste|migrants?|traffic|energia|"
                           r"eletricidade|combust[ií]vel|petr[oó]leo|[aá]gua|dinheiro|or[cç]amento|impostos|exporta\w*|"
                           r"importa\w*|com[eé]rcio|alimentos?|carbono|emiss[oõ]es|materiais|lixo|res[ií]duos|"
                           r"migrantes)\b", _F)
RANKING = re.compile(r"\b(largest|biggest|smallest|highest|lowest|top \d+|ranking|ranked|most|least|maiores|"
                     r"menores|mais|menos)\b", _F)
HOW_TO = re.compile(r"\b(how|como|guide|guia|plan|plano|roadmap|set ?up|install\w*|instal\w*|configur\w*|fix|"
                    r"troubleshoot\w*|consert\w*|resolv\w*|what should (?:i|we) do|o que (?:eu )?devo fazer)\b", _F)
WHOLE = re.compile(r"\b(made of|made up of|composition|composed of|consists? of|breakdown|composi[cç][aã]o|"
                   r"feit[oa] de|compost[oa] de|formad[oa] por)\b", _F)
TOPIC = re.compile(r"\b(explain|tell me about|describe|overview|what (?:is|are|was|were)|teach me|"
                   r"explique|expli(?:ca|que)|fale sobre|me conte|descreva|o que (?:[eé]|s[aã]o|foi|foram))\b", _F)

_LIST_ITEM = re.compile(r"^\s*(?:[-*•▪◦]|\d{1,2}[.)]|[a-z][.)])\s+\S", re.M)
_NUMBERED = re.compile(r"^\s*(?:\d{1,2}[.)]|step \d+|passo \d+|etapa \d+)\s*\S", re.M | re.I)
_ORDINAL = re.compile(r"(?:^|[.!?:;]\s+|\n\s*)(?:\*\*)?(first(?:ly)?|second(?:ly)?|third(?:ly)?|then|next|after that|"
                      r"afterwards|finally|lastly|primeiro|segundo|terceiro|depois|em seguida|por fim|finalmente|"
                      r"por [uú]ltimo)\b", re.I)
_YEAR = re.compile(r"\b(1[0-9]{3}|20[0-9]{2})(?:s)?\b")
_ERA = re.compile(r"\b(\d{1,4})\s*(?:BC|AD|BCE|CE|a\.\s?C\.|d\.\s?C\.)", re.I)
_CENTURY = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)[\s-]+century\b|\bs[eé]culo\s+([IVXLC]+|\d{1,2})\b", re.I)
_PERCENT = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:%|percent\b|por cento\b)", re.I)

# kinds of catalog types
GRAPHS = ("flowchart", "cycle", "hierarchy", "mind_map", "network")
TEMPLATES = tuple(t for t, e in catalog.CATALOG.items() if e.get("template") or e["kind"] in ("sim", "orbit"))
PARTS_TYPES = ("pie", "donut", "treemap", "sunburst", "proportion", "bar_stacked", "area_stacked")
TIME_TYPES = ("line", "area", "area_stacked", "bar_race")

# The form a request asks for, when it names one without naming an exact type: "a graph of", "a chart
# about", "plot ...", "in 3D", "a 3D visualization of", "a simulation of". The visual must have that form;
# the subject's cue words only choose within it ("a 3D visualization of the water cycle" is a 3D model,
# never a cycle diagram; "a chart of the planets by size" is a chart, not the 3D solar system).
FAMILIES = {
    # a surface plot is a plot too ("plot z = sin(x)*cos(y)")
    "chart": tuple(t for t, e in catalog.CATALOG.items() if e["kind"] == "plot") + ("stats", "proportion", "surface"),
    "3d": ("model", "molecule", "surface", "solar_system", "atom", "shapes", "globe", "lab", "space"),
    "sim": tuple(t for t, e in catalog.CATALOG.items() if e["kind"] in ("sim", "orbit")) + ("lab", "dynamics", "space"),
}
# a map of the same figures may accompany a chart, never stand in for it
COMPANIONS = {"chart": ("map",)}
_FAMILY_RE = [
    ("3d", re.compile(
        r"\b(?:in|em)\s+3\s*-?d\b|\b3\s*-?d\s+(?:models?|visuali[sz]ations?|views?|renders?|renderings?|scenes?|"
        r"animations?|images?|pictures?|drawings?|representations?|versions?|objects?|shapes?|structures?|diagrams?|"
        r"illustrations?|reconstructions?|sculptures?|surfaces?)\b|\bthree[- ]dimensional\b|\btridimensiona(?:l|is)\b|"
        r"\b(?:modelos?|visualiza[cç](?:[aã]o|[oõ]es)|representa[cç][aã]o|imagem|desenho|vis[aã]o|objetos?|cena|"
        r"estrutura)\s+(?:em\s+)?3\s*-?d\b", _F)),
    ("sim", re.compile(r"\bsimulat(?:e|es|ed|ing|ion|ions|or)\b|\bsimul(?:e|ar|a[cç][aã]o|a[cç][oõ]es|ador)\b", _F)),
    # chart words, but not a flowchart, an org chart, a mind map, graph theory, a knowledge graph or a story's plot
    ("chart", re.compile(
        r"(?<!flow )(?<!flow-)(?<!org )(?<!organization )(?<!organizational )\bcharts?\b|"
        r"(?<!knowledge )(?<!dependency )(?<!network )(?<!call )(?<!scene )(?<!social )\bgraphs?\b"
        r"(?!\s+(?:theory|theories|database|databases|neural|algorithm|algorithms|traversal|coloring|colouring))|"
        r"(?<!the )\bplot(?:s|ted|ting)?\b(?!\s+(?:twist|twists|hole|holes|summary|line))|"
        r"\bgr[aá]ficos?\b|\bplot(?:ar|e)\b", _F)),
]


def requested_family(text: str) -> Optional[str]:
    """The form the user asked for ("chart", "3d", "sim"), or None when the wording names none."""
    for family, pattern in _FAMILY_RE:
        if pattern.search(text or ""):
            return family
    return None


@dataclass
class Signals:
    question: str = ""
    places: list = field(default_factory=list)        # country ids named in the question
    answer_places: list = field(default_factory=list)  # ... and in the answer
    regions: list = field(default_factory=list)       # region names (folded) in the question
    location: bool = False                            # asks where something is
    process: bool = False                             # asks how something is done / works, for steps
    steps: int = 0                                    # ordered steps written in the answer
    numbered: int = 0                                 # ... as a numbered list ("1.", "Step 2")
    dates: int = 0                                    # distinct dated events in the answer
    history: bool = False
    quantities: bool = False
    numbers: int = 0                                  # figures in the answer (dates excluded)
    percents: int = 0
    compare: bool = False
    parts: bool = False
    kinds: bool = False
    cycle: bool = False
    aspects: bool = False
    relations: bool = False
    time_series: bool = False
    correlation: bool = False
    spread: bool = False
    measure_spread: bool = False                      # "the distribution of adult heights": one measure's spread
    flows: bool = False
    ranking: bool = False
    topic: bool = False
    list_items: int = 0
    named: Optional[str] = None                       # a type the user named ("as a timeline", "mind map")
    named_all: list = field(default_factory=list)     # every type named ("a timeline and a map of Rome")
    family: Optional[str] = None                      # the form asked for ("a graph of", "in 3D"): FAMILIES
    cues: dict = field(default_factory=dict)          # choose.suggest scores for the question
    # No answer exists yet (an explicit request is drawn first): what the question asks for decides, and
    # the model supplies the dates, figures and steps the answer-based checks would otherwise look for.
    ahead: bool = False

    @property
    def geographic(self) -> bool:
        """A place is the subject (or the answer is about places the question asks to locate)."""
        if self.places or any(REGIONS.get(r) for r in self.regions):
            return True
        return self.location and bool(self.regions or self.answer_places)


# What a rule of change can simulate ("simulate a bank account", "a simulation of two species"): written as rates.
CHANGES = re.compile(r"\b(populations?|species|rabbits?|foxes|wolves|bacteria|growth|grows?|decay\w*|cool(?:s|ing)|heat(?:s|ing)|savings?|interest|debts?|loans?|bank account|"
                     r"drugs?|doses?|medicine|caffeine|blood|reactions?|reactants?|tanks?|reservoirs?|lakes?|predators?|prey|ecosystems?|supply and demand|"
                     r"popula[cç](?:[aã]o|[oõ]es)|esp[eé]cies?|coelhos?|raposas?|lobos?|bact[eé]rias?|cresc\w+|deca\w+|resfria\w*|esfria\w*|aquec\w+|poupan[cç]a|juros|d[ií]vidas?|"
                     r"empr[eé]stimos?|rem[eé]dios?|cafe[ií]na|sangue|rea[cç](?:[aã]o|[oõ]es)|tanques?|reservat[oó]rios?|predador\w*|presas?|ecossistemas?|oferta e demanda)\b", _F)
# What moves or bends in space by a law ("simulate a tornado", "a 3D simulation of a satellite"): written as a scene.
MOVES = re.compile(r"\b(tornado\w*|hurricanes?|cyclones?|whirlpools?|vort(?:ex|ices)|galax(?:y|ies)|comets?|asteroids?|satellites?|moons?|planets?|rings? of saturn|saturn'?s rings?|eclipses?|tides?|rockets?|"
                   r"(?:bouncing|falling|rolling|spinning|thrown) \w+|balls?|spinning tops?|roller ?coasters?|ferris wheels?|carousels?|wheels?|gears?|pistons?|cranks?|engines?|turbines?|propellers?|fans?|windmills?|"
                   r"cannons?|catapults?|trebuchets?|springs?|ropes?|chains?|bridges?|magnets?|electrons?|protons?|ions?|dna|helix|helices|proteins?|crystals?|lattices?|jellyfish|"
                   r"earthquakes?|seismic|solar flares?|fountains?|fireworks?|rain|snow\w*|smoke|sand|swarms?|schools? of fish|kites?|flags?|"
                   r"furac(?:[aã]o|[oõ]es)|ciclones?|redemoinhos?|v[oó]rtices?|gal[aá]xias?|cometas?|aster[oó]ides?|sat[eé]lites?|luas?|planetas?|an[eé]is de saturno|mar[eé]s?|foguetes?|bolas?|pi[aã]o|montanha[- ]russa|"
                   r"roda[- ]gigante|rodas?|engrenagens?|pist(?:[aã]o|[oõ]es)|manivelas?|motor(?:es)?|turbinas?|h[eé]lices?|canh(?:[aã]o|[oõ]es)|molas?|cordas?|pontes?|[ií]m[aã]s?|el[eé]trons?|pr[oó]tons?|prote[ií]nas?|cristais|"
                   r"terremotos?|chafariz(?:es)?|fogos de artif[ií]cio|chuva|neve|fuma[cç]a|areia|enxames?|pipas?|bandeiras?)\b", _F)
OWN_KINDS = ("dynamics", "space", "system", "math", "motion", "lesson", "logic", "sheet", "calendar")      # kind_catalog.py: asked for by name or by subject

SIMULATED = re.compile(r"\bsimulat(?:e|es|ed|ing|ion|ions|or)\b|\bsimul(?:e|ar|a[cç][aã]o|a[cç][oõ]es|ador)\b", _F)

_NAMED = [
    ("system", r"system diagrams?|block diagrams?|architecture diagrams?|diagramas? de (?:blocos|sistema|arquitetura)|data[- ]?flow diagrams?|pipeline diagrams?"),
    ("space", r"interactive (?:3d )?scenes?|cenas? (?:3d )?interativas?|3d simulations?|simula[cç](?:[aã]o|[oõ]es) (?:em )?3d|parametric (?:curves?|surfaces?|plots?)|(?:curvas?|superf[ií]cies?) param[eé]tricas?"),
    ("logic", r"truth[- ]tables?|tabelas?[- ]verdade|logic(?:al)? circuits?|circuitos? l[oó]gicos?"),
    ("calendar", r"(?:as|in|on|into|to) (?:a |the |my )?calendar|calendar (?:of|for|with|view)|(?:no|num|em|como)(?: um)? calend[aá]rio|calend[aá]rio (?:de|com|para)"),
    ("sheet", r"spread ?sheets?|planilhas?|data sheets?"),
    ("lesson", r"quiz(?:zes)?|(?:interactive |short |quick )?lessons? (?:on|about|for)|aulas? sobre|li[cç](?:[aã]o|[oõ]es) (?:sobre|d[aeo])"),
    ("motion", r"animate (?:the|an?|how|why|this|that|it)|anim(?:e|ar) (?:o|a|um|uma|como|isso)|animated (?:explanations?|proofs?|diagrams?|videos?)|manim|3blue1brown|(?:explica[cç][aã]o|prova|demonstra[cç][aã]o) animada"),
    ("math", r"derivations?|(?:mathematical|formal|geometric) proofs?|worked solutions?|dedu[cç][aã]o matem[aá]tica|demonstra[cç][aã]o matem[aá]tica"),
    ("mind_map", r"mind ?maps?|mapa mental|concept map|mapa conceitual"),
    ("flowchart", r"flow ?charts?|fluxogramas?|process diagram|diagrama de processo|decision tree"),
    ("timeline", r"time ?lines?|linha do tempo|cronologia"),
    ("hierarchy", r"tree diagram|org(?:anization(?:al)?)? chart|organograma|hierarchy diagram|family tree|"
                  r"[aá]rvore geneal[oó]gica"),
    ("cycle", r"cycle diagram|diagrama de ciclo"),
    ("network", r"network diagram|diagrama de rede"),
    ("molecule", r"ball[- ]and[- ]stick|molecular (?:model|structure|geometry)|modelo molecular|estrutura molecular|"
                 r"geometria molecular"),
    ("surface", r"surface plots?|3d (?:surface|plot|graph)s?|gr[aá]ficos? 3d|superf[ií]cie 3d|gr[aá]fico de superf[ií]cie"),
    ("globe", r"globe|globo|3d (?:earth|map)"),
    ("map", r"(?:geographic(?:al)?|world|city|country) heat ?maps?|heat ?maps? (?:of|on|over|across) the (?:world|globe|planet|earth)|mapa de calor (?:geogr[aá]fico|do mundo|do planeta)|"
            r"(?:country|world|countries) tile ?maps?|tile ?maps? of (?:the )?(?:countries|world|europe|africa|asia)|mapa de blocos (?:d[oe]s pa[ií]ses|do mundo|da europa)|(?<!mind )(?<!mental )\bmap\b|world map|mapa(?! mental| conceitual)|mapa-?m[uú]ndi"),
    ("compare", r"comparison table|tabela comparativa|side[- ]by[- ]side table|table|tabela"),
    ("stats", r"key figures|in numbers|em n[uú]meros|kpis?"),
    ("line", r"line (?:chart|graph)|gr[aá]fico de linhas?"),
    ("bar", r"bar (?:chart|graph)|column chart|gr[aá]fico de barras|bars|barras"),
    ("pie", r"pie(?: chart)?|pizza"),
    ("donut", r"donut|doughnut|rosca"),
    ("scatter", r"scatter(?: ?plot)?|dispers[aã]o"),
    ("radar", r"radar(?: chart)?|spider chart|teia"),
    ("heatmap", r"heat ?map|mapa de calor"),
    ("sankey", r"sankey"),
    ("treemap", r"tree ?map"),
    ("histogram", r"histogram|histograma"),
    ("funnel", r"funnel|funil"),
    ("waterfall", r"waterfall|cascata"),
    ("gauge", r"gauge|speedometer|veloc[ií]metro"),
    ("bar_race", r"bar race|race chart|corrida de barras"),
    *((chart, entry["named"]) for chart, entry in charts.CHARTS.items()),
]
_NAMED_RE = [(t, re.compile(r"\b(?:" + p + r")\b", _F)) for t, p in _NAMED]


def _named_spans(text: str) -> list:
    """(start, end, type) of each type named, a name inside a longer one left out ("heat map" is not a map,
    "line chart" inside "time line chart" neither)."""
    found = [(m.start(), m.end(), t) for t, pattern in _NAMED_RE for m in pattern.finditer(text or "")]
    found.sort(key=lambda f: (f[0], f[0] - f[1]))
    kept: list = []
    for start, end, type_id in found:
        if any(start < e and s < end for s, e, _ in kept):
            continue
        kept.append((start, end, type_id))
    return kept


def without_names(text: str) -> str:
    """The message without the visual types it names: what is left is its subject."""
    for start, end, _ in reversed(_named_spans(text)):
        text = f"{text[:start]} {text[end:]}"
    return text


def named_type(text: str) -> Optional[str]:
    """The visual type the user named in the message, if any ("show it as a timeline")."""
    named = {t for _, _, t in _named_spans(text)}
    for type_id, _ in _NAMED_RE:
        if type_id in named:
            return type_id
    return None


# "make a timeline of ...", "could you build me a treemap", "i'd like to see a histogram": the words before the name when it is asked for.
# At the start of a sentence only: "how do i make a timeline?" and "do not make a timeline" ask for something else.
_BEFORE_NAME = re.compile(
    r"(?:^|[.!?;:\n])\s*(?:(?:hey|hi|hello|ok|okay|please|now|then|and|so|arnold|oi|agora|ent[aã]o|por favor)[\s,]+)*"
    r"(?:(?:(?:can|could|would|will) you\s+(?:please\s+|kindly\s+)?|(?:voc[eê]\s+)?(?:pode|poderia)\s+)?(?:me\s+)?"
    r"(?:show|draw|make|create|build|generate|give|prepare|design|display|plot|put together|"
    r"mostr[ae]r?|desenh[ae]r?|fa[cç]a|fazer|cri[ae]r?|mont[ae]r?|ger[ae]r?|prepar[ae]r?|d[eê])"
    r"|(?:can|could|may) (?:i|we) (?:please )?(?:have|see|get)|let (?:me|us) (?:see|have)"
    r"|(?:i|we)(?:'d| would) (?:like|love)(?: to (?:see|have|get))?|(?:i|we) (?:want|need)(?: to (?:see|have|get))?"
    r"|(?:eu\s+)?(?:quero|queria|gostaria de|preciso de)(?:\s+ver)?)"
    r"(?:\s+(?:me|us))?(?:\s+(?:an?|the|some|another|one|um|uma|o|a|outr[ao])(?:\s+[\w-]+){0,2}?)?\s+$", _F)
# Names that are also things of the day ("give me a pizza", "i need a table"): these need a clearer word.
_EVERYDAY = re.compile(r"pie|pizza|donut|doughnut|rosca|waterfall|cascata|funnel|funil|gauge|speedometer|veloc[ií]metro|bars|barras|teia|table|tabela|maps?|mapa|globe|globo|radar|"
                       r"key figures|in numbers|em n[uú]meros|kpis?|quiz(?:zes)?|spread ?sheets?|planilhas?|data sheets?", _F)
_ELSEWHERE = re.compile(r"\b(?:in|with|using|for|em|com|usando|no|para)\s+(?:the\s+|o\s+)?(?:excel|word|powerpoint|google \w+|matplotlib|python|java\w*|html|css|latex|react|sql|canva|figma|visio|"
                        r"d3|ggplot2?|seaborn|plotly|matlab|mermaid|power ?bi|tableau|notion|code|c[oó]digo)\b", _F)


def asked_by_name(text: str) -> bool:
    """Does a sentence ask outright for a visual by its name, whatever the verb? Then it gets that one, always, and not only when the
    subject seems worth a drawing."""
    text = text or ""
    return not _ELSEWHERE.search(text) and any(_BEFORE_NAME.search(text[:start]) and not _EVERYDAY.fullmatch(text[start:end]) for start, end, _ in _named_spans(text))


def family_beside(text: str) -> Optional[str]:
    """The form asked for beside the visuals that are named: "a flowchart and a 3D model". The verb before a name is none: "plot a
    timeline" is one visual, not a timeline and a chart."""
    for start, _, _ in reversed(_named_spans(text)):
        text = re.sub(r"\b(?:plot(?:ar|e)?|chart|graph|simulate|simular?|simule)(?:\s+(?:me|us))?(?:\s+(?:an?|the|um|uma|o|a))?\s+$", " ", text[:start], flags=_F) + text[start:]
    return requested_family(text)


def named_types(text: str) -> list:
    """Every visual type named, in the order written: "a bar chart and a map of…" is two visuals."""
    out: list = []
    for _, _, type_id in _named_spans(text):
        if type_id not in out:
            out.append(type_id)
    return out


def _count_dates(answer: str) -> int:
    found = set()
    for m in _YEAR.finditer(answer):
        found.add(m.group(1))
    for m in _ERA.finditer(answer):
        found.add(m.group(0).lower())
    for m in _CENTURY.finditer(answer):
        found.add(m.group(0).lower())
    return len(found)


def _count_steps(answer: str) -> int:
    numbered = len(_NUMBERED.findall(answer))
    ordinals = {m.group(1).lower() for m in _ORDINAL.finditer(answer)}
    return max(numbered, len(ordinals))


def _numbers(answer: str) -> int:
    text = re.sub(r"\b\d+\s*(?:BC|AD|BCE|CE|a\.?C\.?|d\.?C\.?)\b|\b\d+(?:st|nd|rd|th)\b|\b(?:1[0-9]|20)\d\d\b(?!\s*%)",
                  " ", answer)
    text = _LIST_ITEM.sub(" ", text)                 # "1." of a numbered list is not a figure
    return len(re.findall(r"(?<![A-Za-z])\b\d[\d.,]*(?![A-Za-z\d])", text))


def signals(question: str, answer: str = "") -> Signals:
    q = question or ""
    a = numwords.digits(answer or "")                # "seventy eight percent" counts as a figure too
    s = Signals(question=q)
    s.places = geo.mentioned(q)
    s.answer_places = geo.mentioned(a[:2500])
    folded = geo._fold(q)
    s.regions = list(dict.fromkeys(m.group(1) for m in _REGION_RE.finditer(folded)))
    if not s.places and LOCATION.search(q):
        s.places = geo.fuzzy_mentioned(q)            # "where is Slovakya?": a close spelling after a location word
    s.flows = bool(FLOWS.search(q))
    measured_flow = s.flows and bool(MEASURED_FLOW.search(q))
    s.location = bool(LOCATION.search(q)) and not measured_flow   # "where does the energy go?" is a flow
    s.process = bool(choose.PROCESS.search(q) or PROCEDURE.search(q))
    s.steps = _count_steps(a)
    s.numbered = len(_NUMBERED.findall(a))
    s.dates = _count_dates(a)
    s.history = bool(HISTORY.search(q))
    s.numbers = _numbers(a)
    s.percents = len(_PERCENT.findall(a))
    s.quantities = choose.quantitative(q, a) or measured_flow
    s.compare = bool(COMPARE.search(q)) or (len(s.places) >= 2 and not s.location)
    s.measure_spread = bool(MEASURE_SPREAD.search(q))
    s.parts = bool(PARTS.search(MEASURE_SPREAD.sub(" ", q)))
    s.kinds = bool(KINDS.search(q))
    s.cycle = bool(CYCLE.search(q)) or (s.process and len(re.findall(r"\b(cycle|ciclo)\b", a[:2000], re.I)) >= 2)
    s.aspects = bool(ASPECTS.search(q))
    s.relations = bool(RELATIONS.search(q))
    s.time_series = bool(TIME_SERIES.search(q))
    s.correlation = bool(CORRELATION.search(q))
    s.spread = bool(SPREAD.search(q))
    s.ranking = bool(RANKING.search(q))
    s.topic = bool(TOPIC.search(q))
    s.list_items = len(_LIST_ITEM.findall(a))
    s.named = named_type(q)
    s.named_all = named_types(q)
    s.cues = choose.suggest(q).scores
    s.family = requested_family(q)
    if s.family == "chart" and not _measured(q, a) and (s.process or s.kinds or s.relations or s.aspects or s.cycle
                                                        or s.compare):
        s.family = None                              # "a chart of the steps to bake bread": "chart" said of a diagram
    if s.family == "chart":
        s.quantities = True                          # asking for a chart says there is something to measure
    if s.family and not any(_fits(t, s, True) for t in FAMILIES[s.family]):
        s.family = None                              # "simulate the stock market": no such form here; the subject decides
    return s


def _measured(question: str, answer: str) -> bool:
    """Something to measure beyond a bare number or the word "compare" ("world war 1", "compare cats and dogs")."""
    return choose.quantitative(re.sub(r"\d+|\bcompar\w*|\bvs\b\.?|\bversus\b", " ", question, flags=re.I), answer)


def fits(type_id: str, s: Signals, explicit: bool = False) -> bool:
    """May ``type_id`` show this question and answer? (the veto; True = allowed)"""
    if s.named == type_id or type_id in s.named_all:
        return True                                   # the user asked for exactly this
    if s.family and s.named is None and type_id not in FAMILIES[s.family]:
        # the form the user asked for ("a graph of", "in 3D"): a map of the same figures may accompany a chart
        if type_id not in COMPANIONS.get(s.family, ()):
            return False
    return _fits(type_id, s, explicit)


def _fits(type_id: str, s: Signals, explicit: bool = False) -> bool:
    """The veto by what the question and answer offer, whatever form was asked for."""
    entry = catalog.CATALOG.get(type_id)
    if entry is None:
        return False
    if s.named == type_id:
        return True
    kind = entry["kind"]
    cue = s.cues.get(type_id, 0)
    if type_id in OWN_KINDS:
        if type_id == "space" and s.family in ("sim", "3d") and explicit and SIMULATED.search(s.question):
            return cue >= 3 or bool(MOVES.search(s.question))      # "simulate a tornado"; "a 3D model of a rocket" is solids
        return cue >= 3 or (type_id == "dynamics" and s.family == "sim" and explicit and bool(CHANGES.search(s.question)))
    if type_id == "model" and s.family == "3d":
        return True                                   # "a 3D visualization of X": built from solids, whatever X is
    if type_id in TEMPLATES or kind == "scene" or type_id == "function":
        return cue >= 3                               # a simulation or 3D model of its own subject only
    geographic = s.geographic
    # places in the answer of a history or topic question ("the empire spanned Italy, Spain, Egypt...")
    spread = len(s.answer_places) >= 3 and (s.history or s.topic or s.compare)
    if type_id == "globe":
        return geographic or (s.location and bool(s.answer_places)) or spread
    if type_id == "map":
        return geographic and (len(s.places) + len(s.answer_places) >= 2 or bool(s.regions) or s.quantities) \
            or (len(s.places) >= 2 and s.quantities) or spread
    if s.location and geographic and type_id in GRAPHS and not (s.process or s.kinds or s.relations or
                                                                 CYCLE.search(s.question)):
        return False                                  # "where is X?": a place, never a diagram of the answer
    if type_id == "flowchart":
        if s.process or cue >= 3:
            return True
        # an answer written as numbered steps to a "how do I...?" question ("How do I renew a passport?"),
        # never "first, then, finally" reasoning, an opinion, reasons, kinds, comparisons, a history or an overview
        return s.numbered >= 4 and bool(HOW_TO.search(s.question)) and \
            not (s.topic or s.history or s.aspects or s.kinds or s.compare)
    if type_id == "cycle":
        return s.cycle or cue >= 3
    if type_id == "hierarchy":
        return s.kinds or cue >= 3
    if type_id == "network":
        return s.relations or cue >= 3
    if type_id == "mind_map":
        if s.process and not s.aspects:
            return False                              # a procedure is a flowchart, not a cloud of ideas
        return s.aspects or s.kinds or cue >= 3 or (s.topic and (s.list_items >= 3 or s.ahead)) or explicit
    if type_id == "timeline":
        return s.dates >= 3 or (s.history and s.dates >= 2) or (cue >= 3 and s.dates >= 2) or \
            (s.ahead and (s.history or cue >= 3))
    if type_id == "compare":
        return s.compare
    if type_id == "proportion":
        if WHOLE.search(s.question):
            return False                              # the parts of one whole are a donut, not separate rates
        if s.ahead:
            return s.parts or bool(_PERCENT.search(s.question))
        return s.percents >= 1 and (s.parts or bool(re.search(r"\b\d+\s*(?:in|out of|em cada|de cada)\s*\d+\b",
                                                                  s.question, re.I)))
    if type_id == "stats":
        return s.quantities and (s.numbers >= 2 or s.ahead)
    if type_id in charts.CHARTS:
        # Every other chart needs its own words in the question; the plain ones cover the rest, and ``best.py`` turns
        # a plain one into any of these when the figures ask for it.
        return cue >= 3 and (s.quantities or charts.CHARTS[type_id]["shape"] in ("sets", "tasks", "matrix", "groups") or type_id in ("pyramid", "word_cloud"))
    # data charts: only with something measurable, and only the families that suit it
    if not s.quantities:
        return False
    chart_ahead = s.ahead and s.family == "chart"    # "a chart of X" before any answer: the model brings the figures
    if type_id in TIME_TYPES:
        return s.time_series or s.dates >= 3 or cue >= 3 or (chart_ahead and type_id != "bar_race")
    if type_id in ("pie", "donut", "treemap", "sunburst"):
        return s.parts or s.percents >= 2 or cue >= 3 or (chart_ahead and type_id in ("pie", "donut"))
    if type_id in ("scatter", "bubble"):
        return s.correlation or cue >= 3
    if type_id in ("histogram", "boxplot"):
        return s.spread or cue >= 3
    if type_id == "sankey":
        return s.flows or cue >= 3
    if type_id in ("funnel", "waterfall", "pareto", "heatmap", "polar_bar", "combo", "gauge", "radar", "dumbbell"):
        return cue >= 1 or explicit
    return True                                       # bar, bar_horizontal, bar_grouped, bar_stacked


def allowed(s: Signals, explicit: bool = False) -> list[str]:
    """The catalog types that may show this turn, best first (empty: no visual fits)."""
    if not explicit and not choose.gate(s.question):
        return []                                     # small talk, a price, a translation: nothing to draw
    order = ranked(s, explicit)
    rest = [t for t in catalog.TYPE_IDS if t not in order and fits(t, s, explicit)]
    return order + rest


def ranked(s: Signals, explicit: bool = False) -> list[str]:
    """The fitting types in the order Arnold itself would choose them (no model)."""
    score: dict[str, float] = {}

    def add(t: str, v: float) -> None:
        score[t] = score.get(t, 0.0) + v

    for t, v in s.cues.items():
        add(t, v)
    if s.named:
        add(s.named, 10)
    if s.geographic:
        many = len(s.places) >= 3 or any(REGIONS.get(r) for r in s.regions) or \
            (not s.places and len(s.answer_places) >= 3)
        add("map" if many else "globe", 6 if s.location else 3)
        add("globe" if many else "map", 2)
        if s.quantities and not s.location and not many:
            add("bar", 2.5)                           # "the economy of Japan": its figures first, the place after
    if s.process:
        add("flowchart", 5)
    elif s.numbered >= 4:
        add("flowchart", 2)
    if s.cycle:
        add("cycle", 5)
    if s.dates >= 3:
        add("timeline", 4 + (2 if s.history else 0))
    elif s.ahead and s.history:
        add("timeline", 4)
    if s.quantities:
        if s.time_series:
            add("line", 4)
        if s.parts or s.percents >= 2:
            add("donut", 3)
        if s.ranking:
            add("bar_horizontal", 3)
        if s.compare and (len(s.places) >= 2 or s.numbers >= 4):
            add("bar_grouped", 3)
        if s.numbers >= 2:
            add("stats", 1.5)
        if s.measure_spread:
            add("histogram", 3)
        add("bar", 1)
    if s.compare:
        add("compare", 3 if not s.quantities else 1.5)
    if s.flows and s.quantities:
        add("sankey", 3)
    if s.kinds:
        add("hierarchy", 4)
    if s.aspects:
        add("mind_map", 3.5)
    elif s.topic and s.list_items >= 3:
        add("mind_map", 2)
    measures_related = s.quantities and bool(MEASURES_RELATED.search(s.question))
    if s.relations and not measures_related:
        add("network", 3)                             # people, parts, systems; not two measures of the same things
    if measures_related:
        add("scatter", 3)                             # "the relationship between GDP and life expectancy"
    if s.family == "3d":
        add("model", 2)                               # the generic 3D form, behind a specific one (molecule, globe...)
    fitting = [t for t in score if score[t] > 0 and fits(t, s, explicit)]
    # the form asked for leads ("the economy of Japan in a chart": a chart, then perhaps its map)
    members = FAMILIES.get(s.family, ()) if s.family else ()
    return sorted(fitting, key=lambda t: (bool(members) and t not in members, -score[t], catalog.TYPE_IDS.index(t)))


def best(s: Signals, explicit: bool = False) -> Optional[str]:
    order = ranked(s, explicit)
    return order[0] if order else None


def check_panels(panels: list, s: Signals, explicit: bool = False) -> list:
    """The model's [(type, focus)] with every unfitting type replaced by the best fitting one not used
    yet, or dropped when nothing else fits. Order and focus are kept."""
    out: list = []
    order = ranked(s, explicit)
    for type_id, focus in panels:
        if fits(type_id, s, explicit):
            choice = type_id
        else:
            # a stand-in shows something new: not a second view of the same place (globe and map)
            used = {x for x, _ in out} | ({"globe", "map"} if {"globe", "map"} & {x for x, _ in out} else set())
            choice = next((t for t in order if t not in used and t != type_id), None)
        if choice and choice not in [x for x, _ in out]:
            out.append((choice, focus if choice == type_id else ""))
    if s.location and s.geographic and not s.process and out and out[0][0] not in ("globe", "map") \
            and s.family is None:
        geo_type = next((t for t in order if t in ("globe", "map")), None)
        if geo_type:                                  # "where is X?" starts with the place itself
            out = [(geo_type, "")] + [p for p in out if p[0] != geo_type]
    if s.family and out and out[0][0] not in FAMILIES[s.family] and out[0][0] != s.named:
        lead = next((p for p in out if p[0] in FAMILIES[s.family]), None) or \
            next(((t, "") for t in order if t in FAMILIES[s.family]), None)
        if lead:                                      # the form asked for comes first; a companion map after it
            out = [lead] + [p for p in out if p[0] != lead[0]]
    return out[:4]
