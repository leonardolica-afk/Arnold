"""Choosing the visual: from the question's wording, and from the data's shape (pure).

``suggest(text)`` ranks catalog types by cue words in English and Portuguese ("since the 70s" ->
line, "share of" -> donut, "where is" + a country -> globe, "how does ... work" -> flowchart,
"double slit" -> double_slit...). ``gate(text)`` says when a visual would add nothing (greetings,
thanks, translations, code, a price or another single fact). Both run before any model request.

``refine_plot(spec)`` runs after the data exists and corrects a poor chart choice from the *data*,
whoever chose it (the model or the cue words): too many slices for a pie, negative parts of a
whole, a line over unordered categories, a radar with two axes, many long labels on vertical bars,
a combo whose second series is on the same scale... Each correction keeps the same data and only
changes how it is drawn, so it never changes what the visual claims.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field

from . import geo, intent, numwords, templates
from .normalize import ordered

_F = re.I | re.U


@dataclass
class Suggestion:
    types: list = field(default_factory=list)    # ranked catalog ids
    scores: dict = field(default_factory=dict)
    countries: list = field(default_factory=list)
    element: int = 0
    planet: str = ""
    shapes: list = field(default_factory=list)
    expressions: list = field(default_factory=list)

    @property
    def best(self) -> str:
        return self.types[0] if self.types else ""

    def strength(self, type_id: str = "") -> int:
        return self.scores.get(type_id or self.best, 0)


# (pattern, {type: score}); scores add up, 3 = a strong, specific cue.
CUES = [
    # simulations and 3D science (specific subjects)
    (r"\b(double[- ]?slit|two[- ]slit|young'?s experiment|fenda dupla|dupla fenda|interference pattern|"
     r"padr[aã]o de interfer[eê]ncia|wave[- ]particle)\b", {"double_slit": 4}),
    (r"\b(interfer[eê]nc\w*|diffraction|difra[cç][aã]o)\b", {"double_slit": 2}),
    (r"\b(pendulum|p[eê]ndulo)\b", {"pendulum": 4}),
    (r"\b(throw\w*|arremess\w*|projectile|trajector\w*|trajet[oó]ria|ballistic|bal[ií]stic\w*|cannon ?ball|thrown|lan[cç]amento obl[ií]quo|"
     r"launch angle|[aâ]ngulo de lan[cç]amento)\b", {"projectile": 4}),
    (r"\b(lissajous|vectorscope|oscilloscope|oscilosc[oó]pio)\b", {"vectorscope": 4}),
    (r"\b(fourier|harmonics?|harm[oô]nicos?|square wave|onda quadrada|sawtooth|timbre|epicycles?)\b", {"harmonics": 4}),
    (r"\b(spring|mola|hooke|simple harmonic|harm[oô]nico simples|oscillat\w*|oscila\w*)\b", {"spring": 3}),
    (r"\b(standing waves?|ondas? estacion[aá]ri\w*|resonan\w*|resson[aâ]nc\w*|vibrating string|corda vibrante|"
     r"nodes and antinodes)\b", {"wave": 4}),
    (r"\b(orbit\w*|[oó]rbita\w*|satellite\w*|sat[eé]lite\w*|escape velocity|velocidade de escape|kepler)\b",
     {"orbit": 3}),
    # "a simulation of gravity": the orbit simulation (speed and gravity sliders) is the one about gravity
    (r"\b(?:simulat\w*|simul[ae]\w*)\b.{0,40}\b(?:gravity|gravit\w*|gravidade)\b|"
     r"\b(?:gravity|gravidade)\b.{0,40}\bsimul\w*", {"orbit": 3}),
    # "simulate a wave", "an animation of waves": the wave simulation
    (r"\b(?:simulat\w*|simul[ae]\w*|animat\w*|anima[cç][aã]o)\b.{0,30}\b(?:waves?|ondas?)\b|"
     r"\b(?:waves?|ondas?)\b.{0,20}\b(?:simulat\w*|simula[cç][aã]o)\b", {"wave": 3}),
    (r"\b(solar system|sistema solar|the planets|os planetas|planets? (?:orbit|size)|planet sizes)\b",
     {"solar_system": 5}),
    (r"\b(atom\w*|[aá]tomo\w*|electron shells?|camadas eletr[oô]nicas|bohr|el[eé]trons|electrons|protons|"
     r"pr[oó]tons|nucleus|n[uú]cleo at[oô]mico)\b", {"atom": 3}),
    (r"\b(platonic solids?|s[oó]lidos plat[oô]nicos|3d shapes?|formas 3d|geometric solids?|s[oó]lidos geom[eé]tricos|"
     r"polyhedr\w*|poliedr\w*)\b", {"shapes": 5}),
    # 3D: a model of an object, a surface z = f(x, y) (molecules are recognised in ``suggest``)
    (r"\b(3d models?|modelos? 3d|3d objects?|objetos? 3d|3d renders?|render(?:ed)? in 3d|three[- ]dimensional "
     r"(?:model|object)|low[- ]poly|sculpt\w*|esculp\w*)\b", {"model": 2}),
    (r"\b(3d|in 3d|em 3d|three[- ]dimensional|tridimensional)\b", {"model": 2}),
    (r"(?:\bz\s*=|\bf\s*\(\s*x\s*,\s*y\s*\)|\b(?:surface plots?|3d (?:plot|graph|surface|function)s?|gr[aá]ficos? 3d|"
     r"superf[ií]cies?|saddle (?:point|surface|shape)|ponto de sela|paraboloid\w*|parabol[oó]ide\w*)\b)", {"surface": 4}),
    # something to compute with, to follow line by line, to practise (kind_catalog.py)
    (r"\b(truth[- ]tables?|tabelas?[- ]verdade|logic gates?|portas? l[oó]gicas?|logic(?:al)? circuits?|circuitos? l[oó]gicos?|"
     r"boolean (?:algebra|logic|expressions?|functions?)|[aá]lgebra booleana|express(?:[aã]o|[oõ]es) booleanas?|(?:half|full)[- ]adders?|"
     r"somador(?:es)? complet\w+|de ?morgan\w*|multiplexers?|multiplexador\w*)\b", {"logic": 5}),
    (r"\b(predators?[- ](?:and[- ])?prey|predador(?:es)?[- ](?:e[- ])?presas?|lotka|logistic (?:growth|equation)|crescimento log[ií]stico|"
     r"(?:law of|newton'?s) cooling|lei do resfriamento|(?:radioactive|exponential) decay|decaimento (?:radioativo|exponencial)|half[- ]li(?:fe|ves)(?!\s*(?:\d|alyx|game))|"
     r"meia[- ]vida|compound interest|juros compostos|(?:differential|rate) equations?|equa[cç](?:[aã]o|[oõ]es) diferencia(?:l|is)|chemical kinetics|"
     r"cin[eé]tica qu[ií]mica|pharmacokinetic\w*|farmacocin[eé]tic\w*|population dynamics|din[aâ]mica populacional)\b", {"dynamics": 4}),
    # what happens inside a thing that has parts
    (r"\b(pipelines?|architecture of (?!(?:an? |the )?(?:\w+ )?neural)|arquitetura d[aeo] (?!(?:uma )?rede neural)|(?:software|system|network|computer|model|cloud) architecture|arquitetura de (?:software|sistemas?|redes?)|block diagrams?|system diagrams?|"
     r"under the hood|por baixo do cap[oô]|inner workings|inside (?:an?|the|my|your)|por dentro d[aeo]|what happens (?:inside|when (?:i|you|we) (?:type|click|press|open|send|visit|search|turn|flip))|"
     r"o que acontece (?:dentro|quando (?:eu|voc[eê]|a gente))|data ?flow|fluxo de dados)\b", {"system": 3}),
    (r"\b(?:how (?:does|do|is|are)|explain(?: (?:to )?me)? (?:how|the)|show me how|como (?:funcionam?|[eé] que)|expli(?:que|ca)(?: como)?)\b.{0,30}?\b((?:jet |car |steam |combustion |electric |diesel |rocket |stirling )?(?:engine|motor)s?|"
     r"cpus?|gpus?|processors?|computers?|internet|wi-?fi|bluetooth|gps|routers?|servers?|browsers?|search engines?|compilers?|operating systems?|databases?|blockchains?|bitcoin|"
     r"transformers?|language models?|llms?|chatgpt|gemini|chatbots?|voice assistants?|speech recognition|image generators?|diffusion models?|refrigerators?|fridges?|air conditioners?|heat pumps?|microwaves?|"
     r"batter(?:y|ies)|solar panels?|nuclear (?:reactor|power plant)s?|power (?:plant|grid)s?|wind turbines?|dams?|toilets?|locks?|cameras?|telescopes?|microscopes?|printers?|radars?|radios?|televisions?|speakers?|microphones?|"
     r"hearts?|lungs?|kidneys?|liver|stomach|digestive system|nervous system|immune system|circulatory system|brains?|eyes?|ears?|supply chains?|credit cards?|elevators?|escalators?|dishwashers?|washing machines?|"
     r"motor(?:es)?|computador(?:es)?|processador(?:es)?|navegador(?:es)?|compilador(?:es)?|geladeiras?|ar[- ]condicionado|micro-?ondas|baterias?|pain(?:el|[eé]is) solar(?:es)?|usinas?|reator(?:es)?|c[aâ]meras?|cora[cç][aã]o|pulm(?:[aã]o|[oõ]es)|rins?|est[oô]mago|sistema (?:digestivo|nervoso|imunol[oó]gico|circulat[oó]rio)|c[eé]rebro|olhos?|ouvidos?|elevador(?:es)?|cart(?:[aã]o|[oõ]es) de cr[eé]dito)\b", {"system": 4}),
    # a shape or a motion that formulas describe, seen in 3D with its sliders
    (r"\b(parametric (?:curves?|surfaces?|equations?|plots?)|(?:curvas?|superf[ií]cies?|equa[cç][oõ]es) param[eé]tricas?|(?:double |triple )?helix|helices|(?:dupla |tripla )?h[eé]lices?|tor(?:us|i)\b(?! knots?)|"
     r"toroids?|toroides?|hyperboloids?|hiperboloides?|hiperbol[oó]ides?|helicoids?|helicoides?|catenoids?|minimal surfaces?|superf[ií]cies? m[ií]nimas?|"
     r"polar (?:curves?|equations?)|curvas? polar(?:es)?|cardioids?|cardi[oó]ides?|lemniscates?|lemniscatas?|(?:archimedean|logarithmic|golden|fibonacci) spirals?|"
     r"espira(?:l|is) (?:de arquimedes|logar[ií]tmicas?|[aá]ureas?|de fibonacci)|fibonacci sphere|esfera de fibonacci|phyllotaxis|filotaxia|crystal (?:lattices?|structures?)|"
     r"(?:rede|estrutura)s? cristalinas?|(?:3d|three[- ]dimensional) vector fields?|campos? vetoria(?:l|is) (?:em )?3d|(?:crank|piston|slider[- ]crank|cam|gear) mechanisms?|mecanismos? biela[- ]manivela|"
     r"solenoids?|solenoides?|spirographs?|space curves?|curvas? espacia(?:l|is))\b", {"space": 4}),
    (r"\b(derivations? of|derive (?:the|this|it|that|an?|newton\w*|einstein\w*)|dedu[cç][aã]o d[aeo]|deduz(?:a|ir)|prove (?:that|the|it|this)|"
     r"(?:mathematical|formal|geometric|visual) proofs?|proofs? (?:that|by \w+)|proofs? of (?:the |a |an )?(?:[\w']+ ){0,3}?(?:theorems?|formulas?|identity|inequality|lemma|law|irrationality|infinitude|sum)|prove que|demonstr(?:e|ar|a[cç][aã]o) (?:que|d[aeo]|o|a)|"
     r"solve (?:the |this |an? )?(?:equation|system|integral|inequality|problem)|resolv(?:a|er) (?:a |o |uma? )?(?:equa[cç][aã]o|sistema|integral|inequa[cç][aã]o)|"
     r"quadratic formula|f[oó]rmula de bhaskara|step[- ]by[- ]step (?:solution|proof|derivation)|(?:integral|derivative|limit) of (?=\S*[x(^])|"
     r"(?:integral|derivada|limite) de (?=\S*[x(^]))", {"math": 4}),
    (r"\b(animate|animations? (?:of|showing|that|to)|animated (?:explanations?|proofs?|diagrams?|videos?|versions?)|anim(?:e|ar) (?:o|a|os|as|um|uma)|"
     r"anima[cç](?:[aã]o|[oõ]es) (?:d[aeo]s?|sobre|que|mostrando)|(?:explica[cç][aã]o|prova|demonstra[cç][aã]o) animada|3 ?blue ?1 ?brown|3b1b|manim\w*)\b", {"motion": 3}),
    (r"\b(teach me(?! how to| to\b)|(?:interactive |short |quick )?lessons? (?:on|about|in|for)|quiz(?:zes)?(?: me)?|(?:test|check) (?:me|my knowledge)|"
     r"practi[cs]e (?:problems?|questions?|exercises?|with me)|exercises? (?:on|about|for)|(?:me )?ensin(?:e|a)(?:-me)?|aulas? (?:de|sobre)|li[cç](?:[aã]o|[oõ]es) (?:sobre|d[aeo])|"
     r"exerc[ií]cios? (?:de|sobre)|me teste|teste(?: os)? meus conhecimentos|help me (?:learn|practi[cs]e|study)|me ajud[ae] a (?:aprender|praticar|estudar))\b", {"lesson": 5}),
    (r"\b(spread ?sheets?|planilhas?|data sheets?|csv|excel (?:sheet|table|file)|(?:budget|expense|expenses|data|cost) (?:table|sheet)|"
     r"tabela de (?:or[cç]amento|gastos|dados|custos)|analy[sz]e (?:this|these|my|the) (?:data|figures|numbers)|analis[ea]r? (?:estes|esses|os|meus) (?:dados|n[uú]meros))\b", {"sheet": 4}),
    (r"\b((?:on|in|as|into|make|create|build|draw|show)(?: me)?(?: an?| the| my)? calendar|calendar (?:of|for|with|view)|calend[aá]rio (?:de|com|para|do|da)|"
     r"(?:study|training|workout|meal|revision|content|travel|weekly|monthly|project|release) (?:plan|schedule)|schedule (?:of|for)|(?:plan|organi[sz]e) (?:my|our|the) (?:week|month|day|trip)|"
     r"cronograma|plano (?:de (?:estudos?|treinos?|viagem|refei[cç][oõ]es)|semanal|mensal)|(?:planej|organiz)\w+ (?:minha|meu|nossa|a|o) (?:semana|m[eê]s|viagem|dia)|"
     r"itinerary|roteiro de viagem)\b", {"calendar": 4}),
    # math
    (r"\b(y\s*=|f\s*\(\s*x\s*\)|parabola|par[aá]bola|sine wave|senoide|exponential growth curve|function graph|"
     r"gr[aá]fico da fun[cç][aã]o|quadratic|quadr[aá]tica|logarithm\w*)\b", {"function": 3}),
    # geography
    (r"\b(where (?:is|are)|where\b.{1,30}\b(?:is|are|lies|lie)\b|located|location of|onde fica\w*|onde est[aá]|localiza\w*|which continent|qual continente|"
     r"borders?|fronteiras?|capital of|capital d[aeo])\b", {"globe": 2}),
    (r"\b(map of|world map|mapa (?:mundi|do mundo|de)|by country|por pa[ií]s|countries with|pa[ií]ses com|across "
     r"countries|choropleth)\b", {"map": 3}),
    (r"\b(route|rota|flight path|voo de|migration|migra[cç][aã]o|trade routes?)\b", {"map": 2, "globe": 1}),
    # time series
    (r"\b(since (?:the )?(?:\d{2,4}s?|'\d\ds)|desde (?:os anos )?\d{2,4}|over (?:the )?(?:years|decades|time|centur\w*)|"
     r"ao longo d[oa]s? (?:anos|d[eé]cadas|tempo)|trend|tend[eê]ncia|evolution of|evolu[cç][aã]o d[aeo]|history of "
     r"(?:the )?(?:price|population|gdp|inflation)|growth of|crescimento d[aeo]|per year|por ano|annual|anual|"
     r"from \d{4} to \d{4}|de \d{4} a \d{4}|between \d{4} and \d{4}|entre \d{4} e \d{4})\b", {"line": 3}),
    (r"\b(productivity|produtividade|wages?|sal[aá]rios?|inflation|infla[cç][aã]o|gdp|pib|population|popula[cç][aã]o|"
     r"unemployment|desemprego|interest rates?|juros|stock price|pre[cç]o da a[cç][aã]o|temperature|temperatura|"
     r"emissions|emiss[oõ]es|co2)\b", {"line": 1, "bar": 1}),
    # composition
    (r"\b(share of|percentage of|percent of|breakdown|composition|composi[cç][aã]o|made of|feito de|consist\w* of|"
     r"distribui[cç][aã]o d[aeo] (?:or[cç]amento|gastos)|budget|or[cç]amento|market share|participa[cç][aã]o de mercado|"
     r"what is .{0,20} made of|do que .{0,20} [eé] feit[oa]|split (?:between|among|across|by)|"
     r"dividid[oa]s? (?:entre|por))\b", {"donut": 3, "treemap": 1}),
    (r"\b(\d+\s*(?:in|out of|em cada|de cada)\s*\d+|how many (?:people|percent)|quantos por cento|what fraction|"
     r"que fra[cç][aã]o)\b", {"proportion": 3}),
    # comparisons and rankings
    (r"\b(largest|biggest|smallest|highest|lowest|top \d+|ranking|rank\w*|maiores|menores|mais (?:altos|ricos|"
     r"populosos)|mais .{0,12} do mundo|most populous|richest|tallest|longest)\b", {"bar_horizontal": 3}),
    (r"\b(compar\w*|versus|vs\.?|difference between|diferen[cç]a entre|"
     r"pros and cons|pr[oó]s e contras|advantages and disadvantages|vantagens e desvantagens|better than|melhor que)\b",
     {"compare": 2, "bar_grouped": 1}),
    (r"\b(before and after|antes e depois|then and now|change between)\b", {"dumbbell": 3}),
    (r"\b(distribution of|distribui[cç][aã]o d[aeo]s?|spread of|histogram|histograma|bell curve|curva normal|"
     r"normal distribution)\b", {"histogram": 3}),
    (r"\b(quartiles?|median|mediana|box ?plot|outliers?|(?:salary|salaries|price|income|wage|pay|age|rent) ranges?|"
     r"range of (?:salaries|prices|incomes|wages|ages|rents)|faixas? (?:salarial|salariais|de pre[cç]os?|de sal[aá]rios?))\b",
     {"boxplot": 3}),
    (r"\b(correlat\w*|relationship between|rela[cç][aã]o entre|vs\.? .{0,20} per capita|scatter)\b", {"scatter": 3}),
    (r"\b(attributes|atributos|stats of|skills?|habilidades|profile of|perfil de|strengths and weaknesses|"
     r"pontos fortes e fracos)\b", {"radar": 2}),
    (r"\b(flows? of|fluxo de|where (?:does|do) .{0,30} (?:go|come from)|para onde vai|de onde vem|energy flow|"
     r"supply chain|cadeia de suprimentos|sankey)\b", {"sankey": 3}),
    (r"\b(produced and (?:used|consumed)|sources? and uses?|from source to use|where .{0,20} ends? up|"
     r"produzid\w* e (?:usad|consumid)\w*|energy (?:mix|balance)|matriz energ[eé]tica)\b", {"sankey": 3, "donut": 1}),
    (r"\b(funnel|funil|conversion|convers[aã]o|pipeline stages|recruitment process|processo seletivo)\b",
     {"funnel": 3}),
    (r"\b(profit and loss|lucro e preju[ií]zo|cash flow|fluxo de caixa|from revenue to profit|bridge|waterfall|"
     r"breakdown of (?:costs|profit))\b", {"waterfall": 3}),
    (r"\b(pareto|80/20)\b", {"pareto": 3}),
    (r"\b(heat ?map|mapa de calor|by hour and day|por hora e dia|correlation matrix)\b", {"heatmap": 3}),
    (r"\b(bar race|race chart|corrida de barras|over the decades .{0,30} ranking|ranking .{0,20} over time)\b",
     {"bar_race": 4}),
    (r"\b(progress|progresso|completion|conclus[aã]o|score of|nota de|efficiency|efici[eê]ncia|capacity|capacidade)\b",
     {"gauge": 1}),
    (r"\b(key (?:figures|numbers|facts|stats)|in numbers|em n[uú]meros|n[uú]meros principais|statistics about|"
     r"estat[ií]sticas sobre|fatos sobre)\b", {"stats": 3}),
    # structure
    (r"\b(timeline|linha do tempo|history of|hist[oó]ria d[aeo]|when did|quando (?:foi|aconteceu)|chronolog\w*|"
     r"cronolog\w*|milestones|marcos|biography|biografia)\b", {"timeline": 3}),
    (r"\b(algorithm|algoritmo|flow ?chart|fluxograma|step[- ]by[- ]step|passo a passo|procedure|procedimento|"
     r"how to|como fazer|decision|decis[aã]o|if .{0,20} then|workflow|pipeline)\b", {"flowchart": 3}),
    (r"\b(cycle|ciclo|loop|feedback|circular economy|economia circular|life cycle|ciclo de vida)\b", {"cycle": 3}),
    (r"\b(rise and fall|ascens[aã]o e queda|fall of|queda d[aeo]|rise of|origins? of|evolution of|evolu[cç][aã]o d[aeo]|"
     r"empire|imp[eé]rio|dynasty|dinastia|revolution|revolu[cç][aã]o|world war|guerra mundial)\b", {"timeline": 3}),
    (r"\b(photosynthesis|fotoss[ií]ntese|respiration|respira[cç][aã]o celular|digestion|digest[aã]o|"
     r"fermentation|fermenta[cç][aã]o|mitosis|mitose|meiosis|meiose|supply chain|cadeia de suprimentos|"
     r"from the \w+ to (?:the |your )\w+|do \w+ (?:at[eé]|para) [ao] \w+)\b", {"flowchart": 3}),
    (r"\b(water cycle|ciclo da [aá]gua|carbon cycle|ciclo do carbono|nitrogen cycle|krebs|rock cycle)\b", {"cycle": 4}),
    (r"\b(types of|tipos de|kinds of|classification|classifica[cç][aã]o|taxonom\w*|hierarch\w*|hierarqu\w*|"
     r"family tree|[aá]rvore geneal[oó]gica|org(?:anization(?:al)?)? chart|organograma|categories of|categorias de)\b",
     {"hierarchy": 3}),
    (r"\b(aspects of|aspectos d[aeo]|overview of|vis[aã]o geral|main ideas|ideias principais|mind ?map|mapa mental|"
     r"brainstorm|factors|fatores|main causes|principais causas)\b", {"mind_map": 3}),
    (r"\b(architecture|arquitetura|ecosystem|ecossistema|network|rede|components? of|componentes d[aeo]|"
     r"how .{0,30} connect\w*|como .{0,30} (?:se )?conecta\w*|relationships?(?! between \w+ (?:per|and|vs)\b)|"
     r"rela[cç][oõ]es)\b", {"network": 2}),
    # the newer chart types (charts.py), each by the question it answers
    (r"\b(have in common|in common (?:with|between)|overlap between|t[eê]m em comum|em comum (?:com|entre))\b", {"venn": 4}),
    (r"\b(project (?:plan|schedule|timeline)|(?:work|launch|release|construction) (?:plan|schedule)|cronograma|plano (?:de projeto|do projeto|de trabalho)|"
     r"schedule for (?:the |a |my )?(?:project|launch|build|renovation|move))\b", {"gantt": 4}),
    (r"\b(open,? high,? low,? (?:and )?close|abertura,? m[aá]xima,? m[ií]nima)\b", {"candlestick": 5}),
    (r"\b(age (?:structure|pyramid)|population by age|age and sex|pir[aâ]mide et[aá]ria|estrutura et[aá]ria|popula[cç][aã]o por idade)\b", {"population_pyramid": 5}),
    (r"\b(maslow\w*|hierarchy of needs|food pyramid|hierarquia d\w+ necessidades|pir[aâ]mide (?:alimentar|de maslow))\b", {"pyramid": 5}),
    (r"\b((?:most )?(?:common|frequent) (?:words|terms) in|word frequenc\w+|palavras mais (?:comuns|frequentes|usadas) (?:em|n[aeo]s?|d[aeo]s?))\b", {"word_cloud": 4}),
    (r"\b(urgent (?:and|vs\.?|versus|or) important|importan\w+ (?:and|vs\.?|versus|or) urgen\w+|effort (?:and|vs\.?|versus) (?:impact|value|gain)|impact (?:and|vs\.?|versus) effort|"
     r"urgente (?:e|ou|versus) importante|esfor[cç]o (?:e|versus|x) impacto|impacto (?:e|versus|x) esfor[cç]o)\b", {"quadrant": 5}),
    (r"\b(actuals? (?:vs\.?|versus|against) (?:targets?|plan|budget)|(?:vs\.?|versus|against) (?:the |our |their )?(?:targets?|goals?|quotas?)|realizado (?:vs\.?|versus|x) (?:meta|previsto|or[cç]ado))\b", {"bullet": 4}),
    (r"\b((?:lows? and highs?|highs? and lows?|min(?:imum)? and max(?:imum)?|lowest and highest|m[ií]nimas? e m[aá]ximas?)(?: (?:temperatures?|prices?|values?|salar\w+|scores?|temperaturas?|pre[cç]os?|valores|sal[aá]rios?))?)\b", {"range": 4}),
    (r"\b(agree or disagree|strongly (?:agree|disagree)|likert|concordam? ou discordam?)\b", {"bar_diverging": 4}),
    (r"\b((?:rankings?|standings|league table|positions?) (?:over time|over the (?:years|season|decades)|by (?:year|season|week)|year by year)|"
     r"(?:ranking|classifica[cç][aã]o|posi[cç][oõ]es) (?:ao longo d\w+|ano a ano|por (?:ano|rodada)))\b", {"bump": 4}),
    (r"\b((?:by|per|in each|in every|across(?: the)?|of (?:all|the)) (?:u\.?s\.? |us |american |brazilian |fifty |50 |27 )?states|by state|each (?:us |american |brazilian )?state|"
     r"(?:por|em cada|cada|d[oe]s) estados?(?: (?:brasileir|american)\w+)?)\b", {"tile_map": 4}),
    (r"\b((?:trade|migration|transfers?|movement|com[eé]rcio|migra[cç][aã]o) (?:between|among|entre) [\w ,]+(?:,| and | e ) ?[\w ,]+)", {"chord": 3}),
    (r"\b(warming stripes|climate stripes|listras do aquecimento)\b", {"stripes": 6}),
]
_COMPILED = [(re.compile(p, _F), w) for p, w in CUES]
_MEASURE = re.compile(r"\b(gdp|pib|population|popula[cç][aã]o|area|[aá]rea|income|renda|wealth|riqueza|"
                      r"emissions|emiss[oõ]es|life expectancy|expectativa de vida|literacy|alfabetiza[cç][aã]o|"
                      r"inflation|infla[cç][aã]o|unemployment|desemprego|exports?|exporta[cç][oõ]es|imports?|"
                      r"debt|d[ií]vida|size|tamanho|per capita|density|densidade|production|produ[cç][aã]o)\b", _F)
PROCESS = re.compile(
    r"\bhow\s+(?!much\b|many\b|long\b|old\b|far\b|big\b)(?:does\s+|do\s+|is\s+|are\s+|can\s+)?(?:[\w'-]+\s+){0,6}?(?:works?|functions?|is (?:made|built|formed)|"
    r"gets? (?:made|built)|happens|becomes?|turns? into|forms?|"
    r"(?:(?:is|are|gets?) )?(?:processed|made|produced|manufactured|grown|harvested|recycled|generated|refined|brewed|"
    r"distilled|transmitted|digested|treated|mined))\b|\bexpl\w*\s+(?:to\s+)?(?:me\s+)?how\b|"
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
    r"\bwalk me through\b|\bwhat are the (?:steps|stages|phases)\b|\bsteps (?:to|for|of)\b|"
    r"\bcomo\s+(?:[\w-]+\s+){0,5}?(?:funcion\w*|[eé] feit[oa]|se forma\w*|acontece)\b|\bexpli\w*\s+(?:\w+\s+){0,2}?como\b|"
    r"\bquais\s+(?:s[aã]o\s+)?(?:as\s+)?(?:etapas|fases|passos)\b|" + intent.THIRD_PERSON_PROCESS, _F)

# No visual: the answer is a word, a number, a translation, code or small talk.
NO_VISUAL = [
    re.compile(r"^\s*(?:hi|hello|hey|yo|ol[aá]|oi|bom dia|boa tarde|boa noite|good (?:morning|afternoon|evening|night)|"
               r"thanks?(?: you)?|thank you|thx|obrigad[oa]|valeu|ok(?:ay)?|cool|nice|great|perfect|perfeito|legal|"
               r"bye|tchau|see you|at[eé] mais)\b[\s!.,?]*(?:\w+[\s!.,?]*){0,3}$", _F),
    re.compile(r"\b(translat\w*|tradu[zç]\w*|how do you say|como se diz|spell|soletr\w*|synonym|sin[oô]nimo|"
               r"rhyme|rima)\b", _F),
    re.compile(r"\b(write|escreva|create|crie|fix|corrija|debug|refactor|implement|implemente)\b.{0,40}"
               r"\b(code|c[oó]digo|function|fun[cç][aã]o|script|class|classe|regex|sql|query|program|programa)\b", _F),
    re.compile(r"```"),
    re.compile(r"\b(tell me a joke|conte uma piada|poem|poema|story|hist[oó]ria curta|lyrics|letra de)\b", _F),
    re.compile(r"\b(what time is it|que horas s[aã]o|what day is|que dia [eé] hoje|your name|seu nome|who are you|"
               r"quem [eé] voc[eê]|how are you|como voc[eê] est[aá]|tudo bem)\b", _F),
]
# A single fact: price, date, person, definition, yes/no; unless they ask to compare or chart it.
SINGLE_FACT = re.compile(
    r"^\s*(?:how much (?:does|is|do|are)\b.{0,50}\b(?:cost|costs|worth)|how much (?:is|does|costs?|for|are) "
    r"(?:a|an|the|one|it)?\b|how much\b(?!.{0,60}\b(?:each|every|per|by|vs|versus)\b)|"
    r"quanto (?:custa|[eé]|vale|sai|cobra)|qual (?:o|[eé] o) (?:pre[cç]o|valor)|what(?:'s| is) the (?:price|cost)|"
    r"(?:price|cost) of (?:a|an|the|one)\b|"
    r"what(?:'s| is) the capital of|qual (?:[eé] )?a capital d|"
    r"who (?:is|was|wrote|invented|discovered|painted|directed)|quem (?:[eé]|foi|escreveu|inventou|descobriu)|"
    r"when (?:is|was) .{0,40}(?:born|founded|released)|what (?:does|is) the (?:word|term)|o que significa|"
    r"what does .{0,30} mean|is it true|[eé] verdade|can i|posso|should i|devo)\b", _F)
WANTS_COMPARISON = re.compile(r"\b(compar\w*|vs\.?|versus|over time|ao longo|history|hist[oó]ric\w*|"
                              r"since|desde|trend|chart|gr[aá]fico|plot|graph|show|mostr\w*|visual\w*)\b", _F)


def gate(text: str) -> bool:
    """True when a visual could add something; False for small talk, code, translations, single facts."""
    t = (text or "").strip()
    if len(t) < 6:
        return False
    if any(p.search(t) for p in NO_VISUAL):
        return False
    if SINGLE_FACT.search(t) and not WANTS_COMPARISON.search(t):
        return False
    return True


# "draw a cube", "show me a sphere": the whole message is one solid to draw
_JUST_A_SHAPE = re.compile(r"^\s*(?:please\s+|can you\s+|could you\s+|por favor\s+)?(?:show|draw|render|display|mostre|"
                           r"desenhe|exiba)\s+(?:me\s+)?(?:an?\s+|the\s+|um\s+|uma\s+|o\s+|a\s+)?(?:\w+\s+)?"
                           r"(?:cube|cubo|sphere|esfera|cylinder|cilindro|cone|torus|toro|pyramid|pir[aâ]mide|prism|prisma|"
                           r"cuboid|tetrahedron|tetraedro|octahedron|octaedro|dodecahedron|dodecaedro|icosahedron|"
                           r"icosaedro)\s*(?:please|por favor)?\s*[.!?]*\s*$", _F)
_LOOKS = re.compile(r"\b(rainbow|arco[- ]?[ií]ris|glow\w*|neon|metallic|met[aá]lic\w*|chrome|cromad\w*|glass|vidro|"
                    r"shiny|brilhante|golden|dourad\w*|colou?rful|colorid\w*|spinning|girando|rotating)\b", _F)
_MOLECULE = re.compile(r"\b(molecul\w*|mol[eé]cula\w*|ball[- ]and[- ]stick|chemical structure|structural formula|"
                       r"estrutura (?:qu[ií]mica|molecular)|f[oó]rmula estrutural|bond angles?|[aâ]ngulos? de liga[cç][aã]o|"
                       r"vsepr|molecular (?:geometry|shape|model)|geometria molecular|chemical bonds?|"
                       r"liga[cç][oõ]es qu[ií]micas)\b", _F)
_STRUCTURE = re.compile(r"\b(structure|estrutura|shape|formato|geometry|geometria|3d|model|modelo|bonds?|"
                        r"liga[cç]\w*|atoms?|[aá]tomos?|looks? like|parece)\b", _F)
_SHOW = re.compile(r"\b(show|draw|display|render|visuali[sz]e|mostr\w*|desenh\w*|exib\w*)\b", _F)
# "draw a house", "sketch me a cat": the whole message is one object to draw. Arnold draws objects as a 3D model
# built from solids (there is no 2D drawing); a mind map of a house was the old outcome.
_DRAW_OBJECT = re.compile(r"^\s*(?:please\s+|can you\s+|could you\s+|por favor\s+)?(?:draw|sketch|render|build|sculpt|"
                          r"desenhe|desenha|esboce|renderize|construa)\s+(?:me\s+|for me\s+)?(?:an?|the|some|um|uma|o|a)\s+"
                          r"(?:(?:picture|image|drawing|imagem|desenho)\s+(?:of|de|do|da)\s+(?:an?\s+|the\s+|um\s+|uma\s+)?)?"
                          r"([\w'-]+(?:\s+[\w'-]+){0,3}?)\s*(?:please|por favor)?\s*[.!?]*\s*$", _F)
_NOT_AN_OBJECT = re.compile(r"\b(chart|graph|plot|diagram|flow ?chart|maps?|globe|timeline|table|mind ?map|infographic|"
                            r"visual\w*|gr[aá]fico|diagrama|fluxograma|mapa|tabela|linha do tempo|"
                            # "draw the steps to make bread": a procedure, not an object
                            r"steps?|stages?|phases?|process\w*|procedures?|how|why|to|of|etapas?|passos?|"
                            r"fases?|processos?|como|para|de)\b", _F)
# "the structure of propanoic acid", "draw hexane": a chemical name the table does not have (the model then
# lists the atoms, checked for valence). Only these name endings, and only beside a structure word or a
# drawing verb, so "the structure of the purpose" or "show me the engine" are not molecules.
# -ane/-ene/-yne names only on a carbon-chain stem ("hexane", "ethylene"; never "airplane" or "hurricane")
_CHEM_NAME = r"(?:[a-z]*(?:meth|eth|prop|but|pent|hex|hept|oct|non|dec|benz|tolu|styr|cyclo|vinyl|acetyl)[a-z]*" \
             r"(?:ane|ene|yne|anol|enol|anal|anone)|[a-z]{2,}(?:oic acid|ic acid|amine|amide|aldehyde|ether|ester)|" \
             r"[a-z]{3,}(?:ose|ide|ate) (?:molecule|mol[eé]cula)|[aá]cido [a-z]{3,}(?:oico|ico))"
_CHEM = re.compile(r"\b(?:(?:structure|shape|geometry|3d model|model|estrutura|geometria|formato|modelo)\s+(?:of|da|do|de)\s+"
                   r"(?:an?\s+|the\s+|o\s+|a\s+)?" + _CHEM_NAME + r"|(?:show|draw|display|render|mostr\w*|desenh\w*)\s+"
                   r"(?:me\s+)?(?:an?\s+|the\s+|o\s+|a\s+)?" + _CHEM_NAME + r")\b", _F)
_MEASURED = re.compile(r"\b(emissions?|emiss[oõ]es|levels?|n[ií]veis|concentra\w*|ppm|prices?|pre[cç]os?|production|"
                       r"produ[cç][aã]o|consumption|consumo|since|desde|per (?:year|capita)|by (?:country|year)|"
                       r"tons?|toneladas|trend|tend[eê]ncia)\b", _F)


def _molecule_cues(text: str, s: Suggestion, scores: dict) -> None:
    """A molecule to show in 3D: the word itself, or a known molecule with a structure word ("the shape of
    caffeine"), or a formula with a drawing verb ("show me H2O"); never "CO2 emissions since 1990"."""
    from . import chem

    found = chem.molecule_in(text)
    if _MOLECULE.search(text):
        score = 4 + (1 if found else 0)
    elif _CHEM.search(text) and not _MEASURED.search(text):
        score = 4
    elif found and _STRUCTURE.search(text) and not _MEASURED.search(text):
        score = 5
    elif found and _SHOW.search(text) and not _MEASURED.search(text) and (
            chem.named_by_formula(text) or not chem.common_name(text)):
        score = 4                                  # "show me H2O", "draw caffeine" (not "show me water")
    else:
        return
    scores["molecule"] = max(scores.get("molecule", 0), score)
    if scores.get("atom", 0) < score:
        scores.pop("atom", None)                   # "the atoms of a water molecule": the molecule
    if scores.get("model", 0) <= score:
        scores.pop("model", None)                  # "a 3D model of caffeine": the molecule


def suggest(text: str) -> Suggestion:
    """Ranked catalog types for a message, from cue words and recognised subjects."""
    text = text or ""
    s = Suggestion()
    scores: dict[str, int] = {}
    for pattern, weights in _COMPILED:
        if pattern.search(text):
            for t, w in weights.items():
                scores[t] = scores.get(t, 0) + w
    if PROCESS.search(text):
        scores["flowchart"] = scores.get("flowchart", 0) + 2
    s.countries = geo.mentioned(text)
    if len(s.countries) >= 2 and _MEASURE.search(text):
        scores["bar_horizontal" if len(s.countries) >= 5 else "bar"] = scores.get("bar", 0) + 3
        scores["map"] = scores.get("map", 0) + 1
    if "compare" in scores and _MEASURE.search(text):
        # "compare the GDP of the G7": figures to compare are bars; the table is for qualities ("cats and dogs")
        scores["bar"] = max(scores.get("bar", 0), scores["compare"] + 1)
    if s.countries:
        if "globe" in scores or "map" in scores:
            scores["globe" if len(s.countries) <= 2 and "map" not in scores else "map"] = \
                max(scores.get("globe", 0), scores.get("map", 0)) + 2
        elif len(s.countries) >= 3:
            scores["map"] = scores.get("map", 0) + 1
    else:
        # "where is" without a recognised country is usually not geography ("where is the error?").
        scores.pop("globe", None) if scores.get("globe", 0) <= 2 else None
    if "atom" in scores:
        s.element = templates.element_in(text) or 0
        if not s.element and not re.search(r"\b(atom|[aá]tomo)\b", text, _F):
            scores.pop("atom")
        elif s.element:
            scores["atom"] += 1                    # "a carbon atom": a specific, drawable subject
    planet = templates.planet_in(text)
    if planet and "solar_system" not in scores and re.search(r"\b(planet\w*|planeta\w*)\b", text, _F):
        scores["solar_system"] = 3
    s.planet = planet or ""
    if "shapes" in scores or re.search(r"\b(3d|three[- ]dimensional|tridimensional|solid|s[oó]lido)\b", text, _F) \
            or _JUST_A_SHAPE.search(text):
        s.shapes = templates.shapes_in(text)
        if s.shapes:
            scores["shapes"] = max(scores.get("shapes", 0), 4)
    if "model" in scores and _LOOKS.search(text):
        scores["model"] += 2                       # "a glowing 3D torus", "a rainbow cube in 3D": a model to build
    elif _LOOKS.search(text) and _SHOW.search(text) and templates.shapes_in(text):
        scores["model"] = 5                        # "draw a rainbow torus", "show me a glass sphere"
    if "model" in scores and "surface" in scores:
        scores.pop("model")                        # "a 3D surface plot": the surface, not an object
    _molecule_cues(text, s, scores)
    if templates.surface_expressions_in(text):
        scores["surface"] = scores.get("surface", 0) + 4
        scores.pop("function", None)               # z = f(x, y) is not a curve
        scores.pop("model", None)
    s.expressions = templates.expressions_in(text)
    if s.expressions:
        scores["function"] = scores.get("function", 0) + 4
    elif scores.get("function", 0) < 3:
        scores.pop("function", None)
    obj = _DRAW_OBJECT.match(text)
    if obj and max(scores.values(), default=0) < 3 and not _NOT_AN_OBJECT.search(obj.group(1)):
        scores["model"] = 3                        # "draw a house": an object, built in 3D (a specific cue wins)
    s.scores = scores
    s.types = sorted(scores, key=lambda t: (-scores[t], list(_ORDER).index(t) if t in _ORDER else 99))
    return s


_ORDER = ("double_slit", "pendulum", "projectile", "vectorscope", "harmonics", "spring", "wave", "orbit",
          "solar_system", "molecule", "atom", "logic", "space", "system", "dynamics", "math", "lesson", "calendar", "sheet", "surface", "model", "shapes", "function", "motion", "globe", "map", "line", "bar_race", "donut", "proportion",
          "bar_horizontal", "dumbbell", "histogram", "boxplot", "scatter", "sankey", "funnel", "waterfall", "pareto",
          "heatmap", "radar", "stats", "timeline", "flowchart", "cycle", "hierarchy", "mind_map", "compare",
          "bar_grouped", "network", "gauge", "bar", "treemap")


# -- data-driven correction --------------------------------------------------------------------
def _long_labels(cats: list[str]) -> bool:
    return bool(cats) and (sum(len(c) for c in cats) / len(cats) > 11 or max(len(c) for c in cats) > 18)


def refine_plot(spec: dict, keep: bool = False) -> dict:
    """A better chart type for the data, when the chosen one would mislead or read badly. Data unchanged.

    ``keep``: the user named this chart type ("a line chart of ..."). Then only what cannot be drawn as asked
    is changed (negative parts of a whole, a radar with two axes, a dumbbell without two series...); a line over
    unordered categories or bars over many years stay as asked."""
    if spec.get("kind") != "plot":
        return spec
    spec = copy.deepcopy(spec)
    chart = spec["chart"]
    out = dict(spec)
    if chart in ("pie", "donut", "rose", "funnel", "treemap", "sunburst") and "items" in spec:
        items = spec["items"]
        if any(x["value"] < 0 for x in items):
            return _items_to_bars(out, "bar")
        if chart in ("pie", "donut", "rose") and len(items) > (12 if keep else 8):
            out["chart"] = "treemap" if len(items) <= 40 else "bar_horizontal"
            if out["chart"] == "bar_horizontal":
                return _items_to_bars(out, "bar_horizontal")
        elif chart == "pie" and len(items) > 6 and not keep:
            out["chart"] = "donut"
        elif chart == "funnel":
            values = [x["value"] for x in items]
            if any(b > a * 1.0001 for a, b in zip(values, values[1:])):
                return _items_to_bars(out, "bar")          # not narrowing: a funnel would mislead
        if len(items) == 1 and chart in ("pie", "donut", "rose") and 0 < items[0]["value"] <= 100 and \
                spec.get("unit") in ("%", "percent", "pct"):
            out["chart"], out["value"], out["min"], out["max"] = "gauge", items[0]["value"], 0, 100
            out["y_label"] = items[0]["label"][:40]
            out.pop("items")
        return out
    if "categories" in spec and "series" in spec:
        cats, series = spec["categories"], spec["series"]
        n_series, n_cats = len(series), len(cats)
        is_ordered = ordered(cats)
        if chart in ("line", "area", "area_stacked") and not is_ordered and n_cats <= 12 and not keep:
            out["chart"] = "bar" if n_series == 1 else "bar_grouped"
        elif chart in ("line", "area") and n_cats == 2 and n_series >= 2 and not keep:
            out["chart"] = "dumbbell" if n_series == 2 else "bar_grouped"
        elif chart == "bar" and n_series > 1:
            out["chart"] = "line" if is_ordered and n_cats >= 6 and not keep else "bar_grouped"
        elif chart == "bar" and is_ordered and n_cats >= 12:
            out["chart"] = "line" if n_cats >= 20 and not keep else "bar"
        elif chart == "bar" and (_long_labels(cats) or n_cats > 12) and not is_ordered:
            out["chart"] = "bar_horizontal"
        elif chart in ("bar_grouped", "bar_stacked") and n_series == 1:
            out["chart"] = "bar_horizontal" if _long_labels(cats) or n_cats > 12 else "bar"
        elif chart == "bar_grouped" and is_ordered and n_cats >= 10 and not keep:
            out["chart"] = "line"
        elif chart == "radar" and (n_cats < 3 or n_series > 3):
            out["chart"] = "bar_grouped" if n_series > 1 else "bar"
        elif chart == "dumbbell" and n_series != 2:
            out["chart"] = "bar_grouped" if n_series > 1 else "bar"
        elif chart == "combo":
            if n_series < 2:
                out["chart"] = "bar"
            else:
                a = max(abs(v) for v in series[0]["values"]) or 1
                b = max(abs(v) for v in series[1]["values"]) or 1
                if 0.33 <= a / b <= 3:                      # same scale: a second axis would only confuse
                    out["chart"] = "line" if is_ordered else "bar_grouped"
        elif chart == "polar_bar" and n_series > 1:
            out["chart"] = "bar_grouped"
        elif chart in ("waterfall", "pareto") and n_series > 1:
            out["chart"] = "bar_grouped"
        elif chart == "pareto" and any(v < 0 for v in series[0]["values"]):
            out["chart"] = "bar"
        elif chart == "area_stacked" and any(v < 0 for s in series for v in s["values"]):
            out["chart"] = "line"
        elif chart == "bar_stacked" and any(v < 0 for s in series for v in s["values"]):
            out["chart"] = "bar_grouped"
        if out["chart"] in ("bar_horizontal",) and n_series == 1 and not is_ordered:
            order = sorted(range(n_cats), key=lambda i: -series[0]["values"][i])
            out["categories"] = [cats[i] for i in order]
            out["series"] = [{"name": series[0]["name"], "values": [series[0]["values"][i] for i in order]}]
        if out["chart"] == "radar" and n_series > 3:
            out["chart"] = "bar_grouped"
        return out
    return out


_MAGNITUDE = re.compile(r"^(?:thousands?|millions?|billions?|trillions?|mil|milh[oõ]es|milh[aã]o|bilh[oõ]es|bilh[aã]o|"
                        r"k|m|bn|mn)$", re.I)


QUANTITATIVE = re.compile(
    r"\d|\bhow (?:much|many|big|large|fast|long|far)\b|\b(?:quant[oa]s?|qual o tamanho)\b|"
    r"\b(population|popula[cç][aã]o|gdp|pib|price|pre[cç]o|cost|custo|percent\w*|porcentagem|rate|taxa|share|"
    r"growth|crescimento|statistic\w*|estat[ií]stic\w*|data|dados|numbers?|n[uú]meros?|figures|compar\w*|vs\.?|"
    r"versus|largest|biggest|smallest|maiores?|menores?|most|least|ranking|trend|tend[eê]ncia|since|desde|"
    r"budget|or[cç]amento|sales|vendas|revenue|receita|income|renda|wages?|salary|salaries|sal[aá]rios?|emissions?|emiss[oõ]es|"
    r"temperature|temperatura|distribution|distribui[cç][aã]o|composition|composi[cç][aã]o|proportion|breakdown|"
    r"split (?:between|among|across|by)|dividid[oa]s? (?:entre|por)|"
    r"propor[cç][aã]o|average|m[eé]dia|size|tamanho|speed|velocidade|mass|massa|"
    # measures named on their own ("a graph of the inflation in Brazil", "the economy of Japan")
    r"inflation|infla[cç][aã]o|unemployment|desemprego|interest rates?|juros|econom(?:y|ies)|economia|"
    r"exports?|exporta[cç][oõ]es|imports?|importa[cç][oõ]es|debt|d[ií]vida|wealth|riqueza|production|produ[cç][aã]o|"
    r"consumption|consumo|life expectancy|expectativa de vida|literacy|alfabetiza[cç][aã]o|per capita)\b", re.I)


def quantitative(question: str, answer: str = "") -> bool:
    """Is there something to measure? Without it a data chart could only hold invented numbers."""
    if QUANTITATIVE.search(question):
        return True
    # numbers on their own (not the 6 of "6CO2" or the 12 of "C6H12O6")
    # and not dates: "476 AD", "27 BC", "the 3rd century", "1969" are when, not how much
    text = re.sub(r"\b\d+\s*(?:BC|AD|BCE|CE|a\.?C\.?|d\.?C\.?)\b|\b\d+(?:st|nd|rd|th)\b|\b(?:1[0-9]|20)\d\d\b(?!\s*%)",
                  " ", numwords.digits(answer or ""))
    text = re.sub(r"^\s*(?:\d{1,2}[.)]|step \d+|passo \d+)\s", " ", text, flags=re.M | re.I)   # list numbers
    if len(re.findall(r"\b\d+(?:[.,]\d+)?\s*(?:%|percent\b|per cent\b|por cento\b)", text, re.I)) >= 2:
        return True                                  # shares ("78 percent ... under one percent"): measured
    return len(re.findall(r"(?<![A-Za-z])\b\d[\d.,]*(?![A-Za-z\d])", text)) >= 4


def synthetic(spec: dict) -> bool:
    """Several series that are exact straight lines from the same start (100, 110, 120 / 100, 105, 110):
    the shape of numbers made up to fill a chart, not of measurements."""
    series = spec.get("series") or []
    if spec.get("kind") != "plot" or len(series) < 2:
        return False
    for s in series:
        v = s.get("values") or []
        if len(v) < 4:
            return False
        d = [b - a for a, b in zip(v, v[1:])]
        if any(abs(x - d[0]) > 1e-9 * max(1.0, abs(d[0])) for x in d) or d[0] == 0:
            return False
    return len({s["values"][0] for s in series}) == 1


def mixed_up(spec: dict) -> bool:
    """Categories that repeat the series names: the compared items (countries, products) went missing."""
    cats, series = spec.get("categories") or [], spec.get("series") or []
    if len(series) < 2 or not cats:
        return False
    norm = lambda x: re.sub(r"\W+", " ", str(x)).strip().lower()  # noqa: E731
    shared = {norm(c) for c in cats} & {norm(s["name"]) for s in series}
    return len(shared) >= 2 and len(shared) * 2 >= min(len(cats), len(series))


HEADERS = {"country", "countries", "name", "names", "category", "categories", "item", "items", "label", "labels",
           "metric", "measure", "indicator", "type", "pais", "país", "países", "nome", "categoria", "item"}


def drop_headers(spec: dict) -> dict:
    """A table's header row read as data ("Country" with numbers under it): that category is dropped."""
    cats = spec.get("categories")
    if not cats or "series" not in spec:
        return spec
    keep = [i for i, c in enumerate(cats) if str(c).strip().lower() not in HEADERS]
    if len(keep) == len(cats) or not keep:
        return spec
    out = copy.deepcopy(spec)
    out["categories"] = [cats[i] for i in keep]
    for s in out["series"]:
        s["values"] = [s["values"][i] for i in keep]
    return out


def _measures(names: list) -> bool:
    """Two or more different named measures (population, GDP, area, ...): never one shared axis."""
    found = [(_MEASURE.search(str(n)) or [None])[0] for n in names]
    hits = {f.lower() for f in found if f}
    return len(hits) >= 2 and sum(1 for f in found if f) >= len(names) - 1


def split_scales(spec: dict) -> list:
    """Different measures on one axis ("Population" 213 next to "GDP" 2e11) hide the smaller one: one bar
    panel per measure instead (2-4 measures, 2+ series). Returns [spec] when the scales are comparable."""
    if spec.get("kind") != "plot" or "categories" not in spec or "series" not in spec:
        return [spec]
    if spec["chart"] not in ("bar", "bar_grouped", "bar_stacked", "bar_horizontal", "line", "radar", "dumbbell"):
        return [spec]
    cats, series = spec["categories"], spec["series"]
    unit = spec.get("unit") or ""
    if 2 <= len(series) <= 4 and spec["chart"] != "radar":
        smags = [max(abs(v) for v in s["values"]) for s in series]
        if (min(smags) > 0 and max(smags) / min(smags) >= 100) or _measures([s["name"] for s in series]):
            panels = []                                                # measures as series ("Population", "GDP")
            for k, (s, mag) in enumerate(zip(series, smags)):
                # one unit written for several measures belongs to the first one (seen on every model tested)
                keep_unit = unit and k == 0 and (not _MAGNITUDE.match(unit.strip()) or mag < 1e6)
                panel = {"version": 2, "kind": "plot", "chart": "line" if spec["chart"] == "line" else "bar",
                         "title": s["name"][:72], "categories": list(cats), "series": [copy.deepcopy(s)],
                         "summary": (s["name"] + ": " + ", ".join(f"{c} {_short(v)}" for c, v in
                                                                  zip(cats, s["values"])))[:210]}
                for key in ("source", "illustrative"):
                    if key in spec:
                        panel[key] = spec[key]
                if keep_unit:
                    panel["unit"] = unit
                panels.append(panel)
            return panels
    if not 2 <= len(cats) <= 4 or len(series) < 2 or ordered(cats):
        return [spec]
    mags = [max(abs(s["values"][i]) for s in series) for i in range(len(cats))]
    if not _measures(cats) and (min(mags) <= 0 or max(mags) / min(mags) < 100):
        return [spec]
    panels = []
    for i, cat in enumerate(cats):
        keep_unit = unit and i == 0 and (not _MAGNITUDE.match(unit.strip()) or mags[i] < 1e6)
        panel = {"version": 2, "kind": "plot", "chart": "bar", "title": cat[:72],
                 "summary": (cat + ": " + ", ".join(f"{s['name']} {_short(s['values'][i])}" for s in series))[:210],
                 "categories": [s["name"] for s in series],
                 "series": [{"name": cat[:40], "values": [s["values"][i] for s in series]}]}
        for key in ("source", "illustrative"):
            if key in spec:
                panel[key] = spec[key]
        if keep_unit:
            panel["unit"] = unit
        panels.append(panel)
    return panels


def _short(v: float) -> str:
    for size, word in ((1e12, " trillion"), (1e9, " billion"), (1e6, " million")):
        if abs(v) >= size:
            return f"{v / size:.3g}{word}"
    return f"{v:,.6g}"


def _items_to_bars(spec: dict, chart: str) -> dict:
    items = spec.pop("items")
    if chart == "bar_horizontal":
        items = sorted(items, key=lambda x: -x["value"])
    spec["chart"] = chart
    spec["categories"] = [x["label"] for x in items][:60]
    spec["series"] = [{"name": spec.get("unit") or "Value", "values": [x["value"] for x in items][:60]}]
    return spec


def convert_plot(spec: dict, chart: str) -> dict:
    """Redraw the same data as another chart type when the data family allows it (for "as a pie" edits);
    returns the spec unchanged when it does not."""
    from . import best, charts
    from .spec import CATEGORICAL, PARTS_OF_WHOLE

    if spec.get("kind") != "plot" or chart == spec["chart"]:
        return spec
    drawn = best.possible(spec, chart)
    if drawn is not None:
        return best.tidy(copy.deepcopy(drawn))
    if chart in charts.CHARTS:
        return spec                              # it needs data this visual does not hold
    spec = copy.deepcopy(spec)
    out = dict(spec)
    if chart in PARTS_OF_WHOLE and "categories" in spec and len(spec["series"]) >= 1 and chart != "sunburst":
        vals = spec["series"][0]["values"]
        if all(v >= 0 for v in vals):
            out.pop("categories")
            out.pop("series")
            out["items"] = [{"label": c, "value": v} for c, v in zip(spec["categories"], vals)][:40]
            out["chart"] = chart
        return out
    if chart in CATEGORICAL and "items" in spec:
        out = _items_to_bars(dict(spec), chart if chart != "bar_horizontal" else "bar_horizontal")
        out["chart"] = chart
        return out
    if chart in CATEGORICAL and "categories" in spec:
        out["chart"] = chart
        return out
    if chart in PARTS_OF_WHOLE and "items" in spec:
        out["chart"] = chart
        for item in out["items"]:
            if chart != "sunburst" and chart != "treemap":
                item.pop("children", None)
        return out
    return spec
