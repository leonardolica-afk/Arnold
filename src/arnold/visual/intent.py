"""What the user is asking for, visually (pure, English and Portuguese).

``read(text)`` returns an :class:`Intent`: whether a visual was explicitly requested, which kind
fits ("graph" for connections and processes, "chart" for numbers, "orbit" for orbital motion),
a requested chart style, whether the message points at something selected ("this step"), and
which edits of the current visual it asks for (bars/line, orbit speed/gravity, keep one fixed).
Deliberately conservative: when unsure it reports nothing and the normal answer stands.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

_F = re.I | re.U

# Misspelled visual words seen in real messages ("a bar chat", "a line grapha", "fluxogram"): fixed
# for the analysis only (the stored message and what the model reads are never changed).
_TYPOS = [
    (re.compile(r"\b(bar|line|pie|area|donut|doughnut|radar|scatter|bubble|column|gantt|sankey|funnel|polar|"
                r"spider|flow|org|race)\s*-?\s*(?:chat|chrt|cahrt|chatr|chaart|charrt|graf|grafh|grapha|graphe|"
                r"grph|gragh)s?\b", _F), r"\1 chart"),
    (re.compile(r"\b(?:grapha|graphe|grafh|gragh|grph|graff|graf)s?\b", _F), "graph"),
    (re.compile(r"\b(?:diagran|diagramm|diagrame|diagarm|diagrm|diagam)s?\b", _F), "diagram"),
    (re.compile(r"\b(?:fluxogram|fluxograph|fluxograme|flow-?cahrt|flowchat|flowchrt)s?\b", _F), "flowchart"),
    (re.compile(r"\b(?:chrat|cahrt|chatr|chaart)s?\b", _F), "chart"),
    (re.compile(r"\b3\s*d\s+(?:modle|moddel|modell|mdoel)s?\b", _F), "3d model"),
    (re.compile(r"\b(?:visualisation|visualzation|visualizaton)\b", _F), "visualization"),
    (re.compile(r"\bvisual\s+engineer\b", _F), "visual engine"),
]


def fix_typos(text: str) -> str:
    """``text`` with misspelled chart and diagram words corrected (for the visual checks only)."""
    for pattern, repl in _TYPOS:
        text = pattern.sub(repl, text or "")
    return text

EXPLICIT = re.compile(
    r"\b(show me|help me (?:to )?visuali[sz]e|visuali[sz]e|draw|sketch|diagram|flow ?chart|mind ?map|map (?:it )?out|"
    r"illustrate|plot|chart|graph (?:of|showing|this|it|these|that)|(?:a|the) graph\b|simulat(?:e|ion)|"
    r"let me (?:experiment|play)|interactive|animat(?:e|ion of)|truth[- ]table|spread ?sheet|quiz me|calendar (?:of|for|with)|"
    r"tabelas?[- ]verdade|planilha|anima[cç][aã]o d[aeo]|calend[aá]rio (?:de|com|para)|"
    r"(?:make|build|create|render|model|sculpt|design|generate)\s+(?:me\s+)?(?:an?\s+|the\s+)?(?:\w+\s+){0,3}?(?:in\s+)?3d\b|"
    r"(?:fa[cç]a|fazer|crie|criar|construa|construir|monte|renderiz\w*|model\w*)\s+(?:um\s+|uma\s+|o\s+|a\s+)?(?:\w+\s+){0,3}?(?:em\s+)?3d\b|"
    r"me mostr[ae]|mostr[ae]|visualiz[ae]r?|desenh[ae]|diagrama|fluxograma|mapa mental|ilustr[ae]|"
    r"plot[ae]r?|gr[aá]fico|simul[ae]|simula[cç][aã]o|quero experimentar)\b", _F)
ORBIT = re.compile(r"\b(orbit\w*|satellite\w*|kepler|[oó]rbita\w*|sat[eé]lite\w*)\b", _F)
CHART = re.compile(r"\b(plot\w*|chart|bar ?chart|line ?chart|bars|histogram|trend|over time|gr[aá]fico|barras|"
                   r"tend[eê]ncia|plot[ae]r?)\b", _F)
GRAPH = re.compile(r"\b(diagram|flow ?chart|mind ?map|flow|pipeline|architecture|steps?|process|stages?|"
                   r"how (?:does|do|is|are)\b.*\b(?:work|made|built|become|connect)\w*|relationship|connect\w*|"
                   r"diagrama|fluxo\w*|mapa mental|arquitetura|etapas?|processo|passos?|como funciona)\b", _F)
# A map or globe is geography, not a diagram ("show me on a map where Hungary is").
GEO = re.compile(r"\b(?<!mind )(?:maps?|globe|mapa(?! mental)|globo|where (?:is|are)|onde (?:fica|est[aá]))\b", _F)
# "How does X work?", "explain me how you work", "walk me through…": a process worth a diagram in Auto mode.
PROCESS = re.compile(
    r"\bhow\s+(?!much\b|many\b|long\b|old\b|far\b|big\b)(?:does\s+|do\s+|is\s+|are\s+)?(?:[\w'-]+\s+){0,5}?(?:works?|functions?|is (?:made|built)|"
    r"gets? (?:made|built)|happens|becomes?|turns? into|processed|produced|manufactured|grown|"
    r"recycled|generated|refined|brewed|distilled|transmitted|digested|treated|mined|made)\b|\bexpl\w*\s+(?:to\s+)?(?:me\s+)?how\b|"
    r"\bhow\s+(?!much\b|many\b|long\b|old\b|far\b|big\b|fast\b|often\b|well\b|quickly\b|tall\b)(?:[\w'-]+\s+){1,6}?(?:learns|grows|evolves|develops|spreads|heals|reproduces|decays)\b|"
    r"\bhow\s+(?:does|do)\s+(?!i\b|we\b|you\b)(?:[\w'-]+\s+){1,6}?(?:learn|grow|evolve|develop|spread|heal|reproduce|age|decay)\b|"
    # how a thing does something: a mechanism ("how do vaccines train the immune system?"); a curated list of
    # verbs, since "how do companies use AI?" is a list of uses and "how do X and Y compare?" a comparison
    r"\bhow\s+(?:does|do)\s+(?!(?:i|we|you|it|one|people)\b)(?:[\w'-]+\s+){1,4}?(?:train|pump|make|produce|convert|"
    r"transform|transmit|detect|sense|fight|kill|attack|digest|absorb|store|generate|fly|find|regulate|control|"
    r"recogni[sz]e|remember|replicate|copy|cause|move|travel|break down|clean|filter|carry|send|communicate|navigate|"
    r"breathe|survive|hunt|build|create|power|heat|cool|charge|predict)\b|"
    r"\bcomo\s+(?:o|a|os|as|um|uma)\s+(?:[\w-]+\s+){0,3}?(?:treinam?|bombeiam?|produz(?:em)?|fabricam?|fazem|faz|"
    r"criam?|transformam?|convertem?|transmitem?|detectam?|combatem?|digerem?|digere|absorvem?|armazenam?|geram?|"
    r"voam?|encontram?|regulam?|reconhecem?|atacam?|replicam?|causam?|se movem|se move|viajam?|respiram?|constroem|"
    r"constr[oó]i)\b|"
    r"\bcomo\s+(?:[\w-]+\s+){0,5}?(?:aprende|aprendem|cresce|crescem|evolui|evoluem|se desenvolvem?|se espalham?|se reproduzem?|envelhecem?)\b|"
    r"\bwalk me through\b|\bwhat are the (?:steps|stages|parts|components)\b|"
    r"\bcomo\s+(?:[\w-]+\s+){0,4}?funcion\w*|\bexpli\w*\s+(?:\w+\s+){0,2}?como\b|"
    r"\bquais\s+(?:s[aã]o\s+)?(?:as\s+)?(?:etapas|partes|fases)\b", _F)
# How a thing does its job, in the third person ("how the heart pumps blood", "how a plane flies"): a curated
# list of mechanism verbs, so "how the price moves", "how the economy affects jobs" or "how much it makes" are not
# procedures. Shared with ``choose.PROCESS``.
THIRD_PERSON_PROCESS = (
    r"\bhow\s+(?!much\b|many\b|long\b|often\b|far\b|old\b|fast\b|big\b|well\b)(?:(?:the|a|an|your|our|my|its|their)\s+)?"
    r"(?:[\w'-]+\s+){1,3}?(?:pumps|trains|produces|converts|transforms|transmits|detects|digests|absorbs|generates|"
    r"flies|regulates|replicates|filters|breathes|powers|heats|cools|fights|attacks|stores|cleans|carries|"
    r"recogni[sz]es|reproduces|makes(?!\s+(?:sense|me|you|us|them|people|money)\b))\b|"
    # "a diagram of how a computer boots", "draw how a seed grows": a drawing of how something happens,
    # not how much of it there is or how a figure changed ("draw how the population grew")
    r"\b(?:diagram|flowchart|draw|illustrate|sketch|diagrama|desenhe|ilustre)\s+(?:of\s+|me\s+|de\s+)?(?:how|como)\s+"
    r"(?!much\b|many\b|long\b|often\b|far\b|old\b|fast\b|big\b|well\b|muito\b|muitos\b|quanto\w*)"
    r"(?!.*\b(?:grew|grown|changed|evolved|increased|decreased|rose|fallen|fell|varied|cresceu|mudou|evoluiu|"
    r"aumentou|diminuiu|caiu)\b)")
PROCESS = re.compile(PROCESS.pattern + "|" + THIRD_PERSON_PROCESS, _F)
EXAMPLE = re.compile(r"\b(example|for instance|illustrative|sample|exemplo|ilustrativ\w*|fict[ií]ci\w*)\b", _F)
BAR = re.compile(r"\b(bars?|bar (?:chart|graph)|columns?|barras?|colunas?)\b", _F)
LINE = re.compile(r"\b(line (?:chart|graph)|as a line|to a line|lines?|linha)\b", _F)
DEICTIC = re.compile(
    r"\b(?:this|that|the selected|selected)\s+(?:step|node|part|point|one|stage|item|bar|value|box|component|"
    r"planet|satellite|path|orbit|mark|category)\b|\bexplain (?:this|that|it)\b|"
    r"\bwhat(?:'s| is)\s+(?:this|that)\s*\??\s*$|\bwhat (?:happens|does it do|is going on)\s+(?:here|there)\b|\bselected\b\??\s*$|"
    r"\bn?(?:es[st][ea]|aquel[ae]|ess[ae])\s+(?:passo|etapa|ponto|parte|item|n[oó]|barra|valor|componente|caminho)\b|"
    r"\bexpli(?:que|ca) (?:isso|isto|aqui)\b|\bo que (?:[eé]|acontece|faz)\b[^?]{0,30}\b(?:isso|isto|aqui)\b", _F)
GRAPH_EDIT = re.compile(r"\b(add|remove|delete|drop|rename|simplify|expand|split|merge|break down|more detail|"
                        r"adicion\w+|remov\w+|apag\w+|renome\w+|simplifi\w+|expand\w+|detalh\w+)\b", _F)
_NUM = r"(-?\d+(?:[.,]\d+)?)"
SPEED = re.compile(r"\b(?:speed|velocity|velocidade)\b(?:(?!gravit|gravidade)\D){0,24}?" + _NUM, _F)
GRAVITY = re.compile(r"\b(?:gravity|gravitational|gravidade)\b(?:(?!speed|velocity|velocidade)\D){0,24}?" + _NUM, _F)
KEEP_SPEED = re.compile(r"\b(?:keep|leave|mant[eé]\w*)\s+(?:the\s+|a\s+|o\s+)?(?:speed|velocidade)\b|"
                        r"\b(?:speed|velocidade)\b[^.;]{0,16}\b(?:the same|unchanged|as is|igual|mesma)\b", _F)
KEEP_GRAVITY = re.compile(r"\b(?:keep|leave|mant[eé]\w*)\s+(?:the\s+|a\s+|o\s+)?(?:gravity|gravidade)\b|"
                          r"\b(?:gravity|gravidade)\b[^.;]{0,16}\b(?:the same|unchanged|as is|igual|mesma)\b", _F)


@dataclass
class Intent:
    explicit: bool = False               # the user asked for a visual
    kind: Optional[str] = None           # graph | chart | orbit | None (no clear fit)
    style: Optional[str] = None          # line | bar, when named
    example: bool = False                # an illustrative example is wanted
    deictic: bool = False                # refers to the current selection
    graph_edit: bool = False             # change the current diagram
    process: bool = False                # asks how something works (Auto mode may draw it)
    speed: Optional[float] = None        # orbit values named in the message
    gravity: Optional[float] = None
    keep: set = field(default_factory=set)   # parameters the user wants unchanged


def _number(text: str) -> Optional[float]:
    try:
        return float(text.replace(",", "."))
    except ValueError:
        return None


def read(text: str) -> Intent:
    text = text or ""
    it = Intent()
    it.explicit = bool(EXPLICIT.search(text))
    if ORBIT.search(text):
        it.kind = "orbit"
    elif CHART.search(text):
        it.kind = "chart"
    elif GRAPH.search(text):
        it.kind = "graph"
    it.process = bool(PROCESS.search(text))
    if it.process and it.kind is None:
        it.kind = "graph"
    if BAR.search(text):
        it.style = "bar"
    elif LINE.search(text):
        it.style = "line"
    it.example = bool(EXAMPLE.search(text))
    it.deictic = bool(DEICTIC.search(text))
    it.graph_edit = bool(GRAPH_EDIT.search(text))
    m = SPEED.search(text)
    it.speed = _number(m.group(1)) if m else None
    m = GRAVITY.search(text)
    it.gravity = _number(m.group(1)) if m else None
    if KEEP_SPEED.search(text):
        it.keep.add("speed")
    if KEEP_GRAVITY.search(text):
        it.keep.add("gravity")
    return it


# -- does a message refer to the visual on screen? -----------------------------------------------
# Short follow-ups that change the visual on screen: another chart type, globe/map, a parameter.
VISUAL_EDIT = re.compile(
    r"\b(?:as|into|to|em|como|num|numa)\s+(?:a\s+|an\s+|um\s+|uma\s+)?(?:pie|donut|doughnut|bars?|line|area|"
    r"treemap|funnel|radar|scatter|heat ?map|lollipops?|waffle|violins?|slopes?|stream|swarm|dots|bubbles?|steps|percent|ranks?|sunburst|rings?|tiles|blocks|stacked|grouped|horizontal|polar|waterfall|pareto|pizza|rosca|barras|"
    r"linha|[aá]rea|funil|violinos?|blocos|degraus|bolhas|pontos)\b|\b(?:flat|2d|3d) (?:map|view|globe)\b|\bmapa plano\b|\bglobo\b|"
    r"\b(?:set|change|make|increase|decrease|mude|aumente|diminua|coloque)\b.{0,30}\b(?:wavelength|separation|"
    r"slits?|length|gravity|damping|angle|speed|frequency|phase|harmonics|mass|stiffness|amplitude|comprimento|"
    r"gravidade|[aâ]ngulo|velocidade|frequ[eê]ncia|fase|harm[oô]nicos|massa|rigidez)\b", _F)
VISUAL_NOUN = re.compile(
    r"\b(chart|graph|plot|diagram|flow ?chart|map|globe|visual|visuali[sz]ation|3d|picture|figure|table|timeline|bars?|slices?|nodes?|"
    r"steps?|boxes|arrows?|axis|legend|simulation|orbit|panel|gr[aá]fico|diagrama|fluxograma|mapa|globo|imagem|"
    r"figura|tabela|linha do tempo|barras?|fatias?|n[oó]s|passos?|etapas?|caixas?|setas?|eixo|legenda|"
    r"simula[cç][aã]o|[oó]rbita|painel)\b", _F)
PRONOUN_EDIT = re.compile(
    r"\b(?:make|turn|change|show|put|draw|redo|switch|convert|add|remove|delete|drop|rename|simplify|expand|split|"
    r"merge|fa[cç]a|transforme|mude|mostre|coloque|desenhe|refa[cç]a|troque|converta|adicione|remova|apague|"
    r"renomeie|simplifique|expanda)\b.{0,24}\b(?:it|this|that|them|isso|isto|ele|ela|eles|elas)\b", _F)


# The visual on screen, named ("this same graph", "in the graph", "nesse mesmo gráfico"). "the graph of X" is a
# graph of something else.
_SCREEN_NOUN = (r"(?:graph|chart|plot|diagram|flow ?chart|visual|visuali[sz]ation|map|globe|timeline|table|figure|"
                r"picture)")
SAME_VISUAL = re.compile(
    r"\b(?:this|that|same|existing|current)\s+(?:same\s+)?" + _SCREEN_NOUN + r"\b|"
    r"\bthe\s+(?:same\s+|existing\s+|current\s+)?" + _SCREEN_NOUN +
    r"\b(?!\s+(?:of|about|for|showing|comparing|on how|that shows|de|do|da|dos|das|sobre)\b)|"
    r"\b(?:n?ess[ea]|n?est[ea]|n?aquel[ea]|(?:n?o|n?a)\s+mesm[oa])\s+(?:mesm[oa]\s+)?(?:gr[aá]fico|diagrama|mapa|"
    r"globo|visual|tabela|linha do tempo|figura|imagem)\b|\b(?:o|a)\s+(?:gr[aá]fico|diagrama|mapa|globo|tabela)\b"
    r"(?!\s+(?:de|do|da|dos|das|sobre)\b)", _F)
# A change asked of a visual: what an edit does ("put 5 models in this graph", "show the top 5 in this chart")
CHANGE_VERB = re.compile(
    r"\b(?:add|remove|delete|drop|rename|simplify|expand|split|merge|put|show|include|insert|use|plot|draw|redraw|"
    r"redo|make|update|fix|correct|change|replace|swap|sort|order|highlight|give|list|extend|increase|decrease|set|"
    r"move|keep|limit|reduce|cut|fill|complete|label|refresh|adjust|edit|modify|improve|bring|place|"
    r"adicion\w+|remov\w+|apag\w+|coloque|ponha|mostr\w+|inclu\w+|insir\w+|us[ea]|atualiz\w+|corrij\w+|corrig\w+|"
    r"mud\w+|troqu\w+|substitu\w+|orden\w+|destaqu\w+|aument\w+|diminu\w+|redesenh\w+|refa[cç]\w+|complet\w+|"
    r"melhor\w+|ajust\w+|edit\w+|modifiqu\w+|bot[ae]\w*)\b", _F)
# Verbs that only apply to something that exists ("update the GDP graph each 10 years"): with a visual noun and a
# visual on screen, it is that visual even when the message names it by its subject.
REDO_VERB = re.compile(r"^\s*(?:(?:ok(?:ay)?|now|please|so|then|and|agora|por favor|ent[aã]o)[,!.]?\s+)*"
                       r"(?:(?:can|could|would) you\s+|pode\s+|voc[eê] pode\s+)?(?:update|redo|redraw|refresh|fix|"
                       r"correct|adjust|edit|modify|improve|atualiz\w+|refa[cç]\w+|redesenh\w+|corrij\w+|ajust\w+|"
                       r"edit\w+|modifiqu\w+|melhor\w+)\b", _F)
# A question about something, not a request to change it ("what does this graph show?")
QUESTION = re.compile(r"^\s*(?:(?:ok(?:ay)?|so|and|but|hmm|e|mas|ent[aã]o)[,!.]?\s+)*(?:what(?!\s+about)|why|"
                      r"how(?!\s+about)|which|who|whom|whose|when|where|is|are|was|were|does|do|did|has|have|o que|"
                      r"por ?qu[eê]|como|qual|quais|quem|quando|onde|quant[oa]s?)\b", _F)


def on_screen_reference(text: str) -> str:
    """How a message refers to the visual on screen: "change" (an edit of it), "talk" (a question or a remark
    about it, nothing to redraw) or "" (it does not name it)."""
    t = text or ""
    if REDO_VERB.search(t) and VISUAL_NOUN.search(t):
        return "change"
    if not SAME_VISUAL.search(t):
        return ""
    if QUESTION.search(t) or not CHANGE_VERB.search(t):
        return "talk"
    return "change"


def about_visual(text: str, kind: str = "", labels=()) -> bool:
    """Does this message talk about (or change) the visual on screen, rather than ask something new?

    Ordinary words are not enough: "line" in "the poverty line", "add" or "more detail" in a new question
    once made every follow-up an edit of the diagram (and its answer one short sentence). It takes a
    pointer ("this step", "what is that?"), a short command naming the visual ("as bars", "flat map",
    "add a step to the diagram", "make it bigger"), a parameter of the simulation on screen, or the name
    of one of its items."""
    t = (text or "").strip()
    if not t:
        return False
    it = read(t)
    if it.deictic:
        return True
    short = len(t) <= 90
    if short and VISUAL_EDIT.search(t):
        return True
    if kind == "orbit" and (it.speed is not None or it.gravity is not None or it.keep):
        return True
    named = any(len(lab) >= 4 and re.search(r"(?<!\w)" + re.escape(lab) + r"(?!\w)", t, re.I) for lab in labels)
    if (it.graph_edit or it.style) and short and (VISUAL_NOUN.search(t) or PRONOUN_EDIT.search(t) or named):
        return True
    if short and PRONOUN_EDIT.search(t) and (VISUAL_NOUN.search(t) or CHART.search(t)):
        return True                                   # "make it a pie chart", "turn this into a table"
    return False

