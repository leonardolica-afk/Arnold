"""Labs in Python: look one up, check a visual that opens one, and find the lab a request asks for.

The catalogue (``lab_catalog.py``) says what each lab is and is embedded in the page. The words that lead to a
lab live here, so tuning them never touches the page. Matching uses no model: a request opens a lab only when
it names the lab's subject *and* asks to see or play with something, or names the lab outright.
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from typing import Any, Iterable

from . import expr
from .lab_catalog import AREAS, LABS


class LabError(ValueError):
    """The visual asks a lab for something it does not have (the message is safe to show)."""


def tr(text: str, lang: str = "en") -> str:
    """Catalogue text ("English~Português") in one language."""
    parts = str(text).split("~")
    return parts[1] if lang == "pt" and len(parts) > 1 else parts[0]


@lru_cache(maxsize=1)
def by_id() -> dict[str, dict]:
    return {lab["id"]: lab for lab in LABS}


def get(lab_id: str) -> dict | None:
    return by_id().get(lab_id)


def controls(lab: dict) -> dict[str, dict]:
    return {c["id"]: c for c in lab["controls"] if c["t"] != "button"}


def check(spec: dict) -> None:
    """The rules of a ``lab`` visual that the schema cannot say; raises LabError. The page has the same ones."""
    lab = get(spec["lab"])
    if lab is None:
        raise LabError(f"There is no simulation called {spec['lab'][:32]!r}.")
    if "preset" in spec and spec["preset"] not in {p["id"] for p in lab["presets"]}:
        raise LabError(f"The simulation {lab['id']} has no preset {spec['preset'][:32]!r}.")
    known = controls(lab)
    for key, value in spec.get("params", {}).items():
        c = known.get(key)
        if c is None:
            raise LabError(f"The simulation {lab['id']} has no control {key!r}.")
        if c["t"] == "slider":
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not c["min"] <= value <= c["max"]:
                raise LabError(f"{key} must be between {c['min']} and {c['max']}.")
        elif c["t"] == "toggle":
            if not isinstance(value, bool):
                raise LabError(f"{key} must be true or false.")
        elif c["t"] in ("select", "seg"):
            if value not in [o[0] for o in c["options"]]:
                raise LabError(f"{key} must be one of {', '.join(o[0] for o in c['options'])}.")
        elif not isinstance(value, str):
            raise LabError(f"{key} must be a formula.")
        else:
            try:
                expr.compile(value, c["vars"])
            except expr.ExprError as exc:
                raise LabError(f"{key}: {exc}.") from None


def opening(spec: dict) -> dict[str, Any]:
    """Every control's value when the visual opens: the defaults, then its preset, then its own settings."""
    lab = by_id()[spec["lab"]]
    out = {k: c["value"] for k, c in controls(lab).items()}
    for p in lab["presets"]:
        if p["id"] == spec.get("preset"):
            out.update(p["set"])
    return {**out, **spec.get("params", {})}


_MOVE = "Move the controls and watch what changes.~Mova os controles e veja o que muda."


def spec_for(lab_id: str, lang: str = "en", preset: str | None = None, params: dict | None = None) -> dict:
    """A ready visual that opens a lab, titled in the user's language."""
    lab = by_id()[lab_id]
    summary = tr(lab["summary"], lang)
    # the lab's own summary describes its first preset; the others say what they are
    label = next((p["label"] for p in lab["presets"][1:] if p["id"] == preset), None)
    if label:
        summary = f"{tr(label, lang).rstrip('.')}. {tr(_MOVE, lang)}"
    out: dict[str, Any] = {"version": 2, "kind": "lab", "title": tr(lab["title"], lang)[:72], "summary": summary[:210], "lab": lab_id}
    if preset:
        out["preset"] = preset
    if params:
        out["params"] = params
    if lang == "pt":
        out["lang"] = "pt"
    return out


def items(spec: dict) -> list[tuple[str, str, str]]:
    lab, lang = get(spec["lab"]), spec.get("lang", "en")
    return [(i, tr(label, lang), tr(detail, lang)) for i, label, detail in (lab or {}).get("parts", [])]


def describe(spec: dict) -> str:
    """What the lab shows, in a sentence or two (for the model's context and accessibility)."""
    lab, lang = by_id()[spec["lab"]], spec.get("lang", "en")
    names = [tr(c["label"], lang) for c in lab["controls"] if c["t"] != "button" and not c.get("hidden")]
    figures = [tr(s[1], lang) for s in lab.get("stats", [])]
    return (f"Interactive simulation \"{tr(lab['title'], lang)}\": {spec['summary']} Controls: {', '.join(names[:10])}."
            + (f" Live figures: {', '.join(figures)}." if figures else ""))


# -- finding a lab -------------------------------------------------------------------------------------------
# For each lab: words that name it outright (one is enough), and words of its subject (they need a wish to see
# or play with something). Plain text without accents, English and Portuguese; matched on word boundaries.
_NAMES: dict[str, str] = {
    "epicycles": r"epicycl\w*|epicicl\w*|fourier series|series? de fourier|circles? that draw waves?|gibbs phenomenon|fenomeno de gibbs",
    "epicycle_draw": r"fourier (?:drawing|art)|draw(?:ing)? with (?:circles|fourier)|desenh\w+ com (?:circulos|fourier)|(?:discrete )?fourier transform of a drawing",
    "linear_map": r"linear (?:transformation|map)s?|transformac(?:ao|oes) linear\w*|eigen(?:vectors?|values?)|auto(?:vetor|valor)\w*|determinante?|what (?:a|does a) matrix do\w*|shear matrix",
    "taylor": r"(?:taylor|maclaurin)(?:'s)? (?:series|polynomials?|expansions?|approximations?)|(?:serie|polinomio|expansao|aproximacao)s? de (?:taylor|maclaurin)",
    "vector_field": r"vector fields?|campos? vetoria(?:l|is)|phase portrait|retrato de fase|divergence and curl|divergencia e rotacional|streamlines?",
    "explorer": r"function explorer|explorador de func\w+|play with (?:a |the )?(?:function|formula)|brincar com (?:uma |a )?(?:func\w+|formula)",
    "derivative": r"(?:definition|meaning) of (?:the |a )?derivatives?|definicao de derivada|secant (?:to|and) tangent|secante (?:a|e) tangente|tangent line as a limit|o que e (?:uma )?derivada|what is a derivative",
    "integral": r"riemann sums?|somas? de riemann|area under (?:a|the) curve|area sob (?:a|uma) curva|what is an integral|o que e (?:uma )?integral|trapezoid(?:al)? rule|regra do trapezio",
    "unit_circle": r"unit circle|circulo unitario|circulo trigonometrico|circunferencia trigonometrica|ciclo trigonometrico",
    "bezier": r"b[eé]zier(?: curves?)?|curvas? de bezier|de casteljau",
    "central_limit": r"central limit(?: theorem)?|teorema (?:do limite central|central do limite)|why (?:is )?the bell curve",
    "monte_carlo": r"monte carlo|estimat\w+ pi|estimar pi|estimativa de pi|darts? and pi",
    "gradient_descent": r"gradient descent|descida (?:do|de) gradiente|gradiente descendente|adam optimi[sz]er|sgd|momentum optimi[sz]er|how (?:do )?machines learn|como as maquinas aprendem",
    "fractal": r"fractals?|fractais|mandelbrot|julia set|conjunto de (?:julia|mandelbrot)",
    "attractor": r"(?:strange )?attractors?|atrator(?:es)?|lorenz|butterfly effect|efeito borboleta|rossler|chaos theory|teoria do caos",
    "double_pendulum": r"double pendulums?|pendulos? duplos?|chaotic pendulum|pendulo caotico",
    "pendulum_wave": r"pendulum waves?|onda(?:s)? de pendulos?|(?:row|wave) of pendulums|harmonograma de pendulos",
    "gravity": r"(?:n|three|3|two|2|many)[- ]body(?: problem| simulation)?|problema d(?:os|e) (?:n|tres|3|dois|2) corpos|figure[- ]eight orbit|galax(?:y|ies) (?:collision|merg\w+|collid\w+)|colliding galaxies|colisao (?:de|das|entre) galaxias|gravity simulat\w+|(?:what is|explain(?: me| to me)?|understand) gravity|(?:o que e a?|expli\w+(?: a)?|entender a) gravidade|simulac\w+ (?:de|da) gravidade",
    "spacetime": r"space[- ]?time(?: curvature)?|espaco[- ]tempo|curvatura do espaco|black holes?|buracos? negros?|gravitational lens\w*|lente gravitacional|bends? (?:light|space)|gravitational waves?|ondas? gravitaciona(?:l|is)|curved space",
    "gas": r"ideal gas(?: law)?|gas(?:es)? idea(?:l|is)|lei dos gases|kinetic theory|teoria cinetica|brownian motion|movimento browniano|maxwell[- ]boltzmann|gas molecules|moleculas de (?:um )?gas",
    "galton": r"galton(?: board)?|(?:tabuleiro|placa|maquina) de galton|quincunx|bean machine|plinko|binomial distribution|distribuicao binomial",
    "sandbox": r"physics (?:sandbox|playground|engine)|caixa de fisica|motor de fisica|newton'?s cradle|(?:pendulo|berco) de newton|wrecking ball|bola de demolicao|rigid bod(?:y|ies)|corpos rigidos|falling (?:blocks|shapes|boxes)",
    "sandbox3d": r"dominoes|dominos|domino effect|efeito domino|3d physics|fisica 3d|ball pit|piscina de bol\w+|(?:knock|smash)\w* (?:down )?(?:a |the )?(?:wall|tower)|derrubar (?:um |o |uma |a )?(?:muro|torre)",
    "ripple": r"wave interference|interference of (?:two )?waves|interferencia (?:de|das|entre) ondas|ripple tank|tanque de ondas|two[- ]source|duas fontes|nodal lines?|linhas nodais|water waves?|ondas na agua|doppler",
    "optics": r"prisms?|prismas?|dispersion of light|dispersao da luz|(?:how|why) (?:does |do )?(?:a )?rainbows?|como (?:se forma|nasce) (?:o|um) arco[- ]iris|refraction|refracao|light (?:through|in) (?:a )?(?:glass|lens\w*|prism)|ray optics|optica|optical fib\w+|fibras? optica\w*|total internal reflection|reflexao (?:interna )?total|caustics?|causticas?",
    "light_room": r"light transport\w*|transporte de luz|path trac\w+|ray trac\w+|tracado de raios|cornell box|global illumination|iluminacao global|rendering equation|monte carlo light",
    "charges": r"electric fields?|campos? eletricos?|field lines|linhas de (?:campo|forca)|(?:electric )?dipoles?|dipolos?|coulomb\w*|point charges|cargas eletricas|equipotentia\w+|equipotencia\w+",
    "fluid": r"fluid (?:simulat\w+|dynamics)|dinamica d(?:e|os) fluidos|simulac\w+ de fluidos?|navier[- ]stokes|vortex (?:street|shedding)|(?:rua|esteira) de vortices|karman|wind tunnel|tunel de vento|turbulen\w+|ink in water|tinta na agua",
    "patterns": r"reaction[- ]diffusion|reacao[- ]difusao|turing patterns?|padroes de turing|gray[- ]scott|(?:leopard|zebra)\w* (?:spots?|stripes?|got)|manchas d(?:o|e) leopardo|listras da zebra|animal (?:markings|patterns)",
    "wave_packet": r"quantum tunnel\w*|tunelamento(?: quantico)?|efeito tunel|wave (?:packet|function)s?|pacote de ondas?|funcao de onda|schr[oö]e?dinger(?: equation)?|potential barrier|barreira de potencial",
    "sorting": r"sort(?:ing)? algorithms?|algoritmos? de ordenacao|(?:quick|merge|heap|bubble|insertion|selection|shell)[- ]?sort|ordenacao por \w+",
    "pathfinding": r"path[- ]?finding|a[- ]?star(?: search| algorithm)?|a\* (?:search|algorithm|pathfinding)|dijkstra\w*|(?:breadth|depth)[- ]first(?: search)?|busca em (?:largura|profundidade)|maze (?:solv\w+|generat\w+)|(?:resolver|gerar) (?:um )?labirinto|shortest path|caminho mais curto",
    "life": r"(?:conway|game of life|jogo da vida)\w*|cellular automat\w+|automatos? celular\w*|glider gun",
    "epidemic": r"vaccin\w+ (?:stop|prevent|slow|end|and|against)\w*(?: \w+){0,3} (?:epidemics?|outbreaks?|pandemics?|spread\w*)|vacinas? (?:param|evitam|impedem|contra|e)(?: \w+){0,3} (?:epidemias?|surtos?|pandemias?)|epidemic (?:model|simulat\w+)|modelo (?:de )?epidemi\w+|sir model|modelo sir|herd immunity|imunidade (?:de rebanho|coletiva)|flatten the curve|achatar a curva|(?:outbreak|virus|disease) spread\w*|how (?:a |an )?(?:virus|disease|epidemic|outbreak) spreads?|como (?:um virus|uma doenca|uma epidemia) se espalha",
    "neural_net": r"(?:train\w* (?:a )?)?neural net(?:work)?s?(?: (?:train\w*|learn\w*|playground))?|redes? neura(?:l|is)|back[- ]?propagation|retropropagacao|decision boundary|fronteira de decisao|multi[- ]?layer perceptron",
    "search": r"visual search|busca visual|object (?:detection|recognition)|deteccao de objetos?|reconhecimento de objetos?|computer vision|visao computacional|machine vision|bounding box(?:es)?|caixas? delimitadoras?"
              r"|how (?:do |does |can )?(?:a |an )?(?:machines?|computers?|robots?|ais?|vision models?) (?:sees?|finds? things|looks? for|recogni[sz]es?)(?: \w+)?"
              r"|como (?:um |uma |as |os )?(?:maquinas?|computador(?:es)?|robos?|ias?) (?:ve|veem|enxergam?|acham?|reconhecem?)(?: \w+)?",
    "boids": r"boids?|flock(?:s|ing)?(?: of birds)?|bandos? de (?:aves|passaros)|murmuration|school of fish|cardumes?|swarm (?:behaviou?r|simulat\w+)|comportamento de enxame",
    "regression": r"(?:linear |polynomial )?regression|regressao(?: (?:linear|polinomial))?|least squares|minimos quadrados|best[- ]fit line|(?:reta|linha) de (?:melhor )?ajuste|over[- ]?fitting|sobreajuste",
    "string": r"(?:plucked|vibrating|guitar) strings?|cordas? (?:vibrante|dedilhada|de violao)\w*|(?:overtones?|harmonics) of a string|harmonicos de uma corda|timbre",
    "curves": r"lissajous\w*(?: (?:curves?|figures?))?|(?:rose|polar|parametric) curves?|rhodonea|spirographs?|(?:hypo|epi)(?:trochoids?|cycloids?)|curvas? (?:parametricas?|polar(?:es)?|de lissajous)|espirografos?|(?:hipo|epi)(?:trocoides?|cicloides?)|rosacea polar",
    "knot": r"(?:torus|trefoil|cinquefoil|mathematical) knots?|knot theory|nos? (?:de trevo|toric\w+|matematicos?)|teoria dos nos",
    "one_side": r"(?:mobius|moebius)(?: (?:strips?|bands?|loops?))?|fitas? de (?:mobius|moebius)|klein bottles?|garrafas? de klein|non[- ]?orientable(?: surfaces?)?|one[- ]sided surfaces?|superficies? de um lado so",
    "tank": r"(?:3d|three[- ]dimensional) (?:ripple tank|water waves?|waves?(?: interference)?|interference)|(?:water |ripple )?waves? (?:on water )?in 3d|(?:ripple tank|wave interference) in 3d|ondas(?: na agua)? em 3d|tanque de ondas em 3d",
    "well": r"gravity wells?(?: (?:and|&) (?:the )?space[- ]?time(?: fabric)?)?|rubber sheet(?: (?:model|analogy))?|space[- ]?time fabric|fabric of space(?:[- ]?time)?|pocos? gravitaciona(?:l|is)|lencol de borracha|tecido do espaco[- ]tempo",
    "orbitals": r"spherical harmonics?|(?:atomic|electron|hydrogen) (?:orbitals?|clouds?)|harmonicos? esfericos?|orbita(?:l|is) (?:atomic\w+|d[oe] \w+)|nuve(?:m|ns) eletronicas?",
    "lorentz": r"lorentz force|forca de lorentz|charged? particles? in (?:an? |the )?(?:magnetic|electric|crossed)[\w ]{0,20}fields?|particulas? carregadas? em (?:um )?campo \w+|cyclotrons?|ciclotrons?|(?:e ?[x×] ?b|crossed[- ]field) drift|helical motion|gyroradius",
    "tesseract": r"tesseracts?|tesserat?os?|hyper[- ]?cubes?|hipercubos?|4d (?:cubes?|shapes?|rotations?)|four[- ]dimensional (?:cubes?|shapes?|objects?)|cubos? (?:4d|de quatro dimensoes)|24[- ]cell|polychor\w+",
    "curl": r"curl[- ]noise|ruido rotacional|(?:flow field|particle) (?:noise|flow) in 3d|divergence[- ]free (?:noise|flow|field)|campo sem divergencia",
    "cloth": r"cloth (?:simulat\w+|physics)|simulac\w+ de (?:tecidos?|panos?)|(?:hanging|falling|waving|draped) (?:cloth|curtains?|fabric)|flags? (?:waving|flying|in the wind)|waving flags?|bandeiras? (?:ao|no) vento|cortinas? (?:ao|no) vento|verlet(?: integration)?",
    "terrain": r"perlin(?: noise)?|procedural (?:terrains?|landscapes?|worlds?|mountains?)|terrain generat\w+|(?:random|fractal|generated) (?:terrains?|landscapes?|mountains?)|ruido de perlin|terrenos? (?:procedura(?:l|is)|aleatorios?|gerados?|fracta(?:l|is))|geracao de terrenos?",
    "life3d": r"(?:3d|three[- ]dimensional) (?:game of life|life|cellular automat\w+)|game of life in (?:3d|a cube|three dimensions)|cellular automat\w+ in 3d|life (?:4555|5766)|jogo da vida (?:em )?(?:3d|num cubo)|automatos? celular\w* (?:em )?3d",
    "tree": r"l[- ]systems?|sistemas? l\b|lindenmayer\w*|(?:fractal|procedural|recursive) (?:trees?|plants?)|arvores? (?:fracta(?:l|is)|recursivas?)|plantas? fracta(?:l|is)|(?:grow|generate) a tree",
    "flock3d": r"(?:3d|three[- ]dimensional) (?:boids?|flock\w*|swarm\w*|birds)|(?:boids?|flock\w*(?: of birds)?|swarm\w*) in 3d|(?:bandos?|cardumes?|enxames?)(?: de \w+)? em 3d",
    "gyroscope": r"gyroscop\w*(?: precession)?|giroscopi\w*|spinning tops?|pi(?:ao|oes) girando|(?:precession|precessao) (?:and|e) (?:nutation|nutacao)|heavy symmetric top",
    "chladni": r"chladni\w*|(?:sand|salt) on a (?:vibrating )?plate|areia (?:em|numa) placa|cymatics?|cimatica",
}
# Everyday words for a lab's subject ("gas" is also a price at the pump): they count only when the message asks to
# see something or to play with it.
_LOOSE: dict[str, str] = {
    "gravity": r"gravity|gravidade|planets? (?:and|orbiting|around) (?:a |the )?(?:stars?|sun|moons?)",
    "fluid": r"fluids?|fluidos?|liquids?|liquidos?|smoke|fumaca|ink|tinta",
    "epidemic": r"epidemics?|pandemics?|outbreaks?|epidemias?|pandemias?|surtos?",
    "optics": r"lens(?:es)?|lentes?|telescopes?|telescopios?|(?:rainbows?|arco[- ]iris)(?=\W*$)|light (?:rays?|beams?|bending)|raios? de luz",
    "light_room": r"light bounc\w+|bouncing light|soft shadows?|sombras? suaves?|global light\w*",
    "charges": r"electric charges?|cargas? eletricas?|magnets?|imas?",
    "gas": r"gas(?:es)?|molecules (?:bouncing|moving)|temperature and pressure|temperatura e pressao",
    "boids": r"birds? flying|birds|passaros|aves",
    "sandbox": r"(?:bouncing|falling) (?:balls?|things?|objects?)|collisions?|colisoes|bolas? (?:quicando|caindo)|(?:physics|fisica)(?=\W*$)",
    "sorting": r"sorting|ordenacao",
    "string": r"guitar|violao",
    "patterns": r"nature'?s patterns|padroes da natureza",
    "tesseract": r"(?:fourth|4th) dimension|4d|four dimensions|quarta dimensao|quatro dimensoes",
    "cloth": r"cloth|curtains?|tecidos?|cortinas?|toalha de mesa",
    "terrain": r"terrains?|terrenos?|landscapes?|paisage(?:m|ns)|islands? generat\w+",
    "gyroscope": r"precession|precessao|nutation|nutacao|spinning wheels?|piao|pioes",
    "orbitals": r"orbitals|orbitais",
    "lorentz": r"charged? particles?|particulas? carregadas?|magnetic fields?|campos? magneticos?",
    "knot": r"knots?|nos matematicos",
    "curves": r"harmonographs?|harmonografos?|rosettes?",
}
_WISH = (r"\b(?:show|see|draw|visuali[sz]e|simulat\w*|demonstrat\w*|animat\w*|play|interactive|explore|experiment|picture|illustrat\w*|let me|how|why|what|explain|teach|learn"
         r"|mostr\w*|ver|veja|desenh\w*|visualiz\w*|simul\w*|demonstr\w*|anim\w*|brinc\w*|interativ\w*|explor\w*|experiment\w*|ilustr\w*|como|por ?que|o que|expli\w*|ensin\w*|aprend\w*)\b")
# Figures about a thing ("a graph of liquid fuel use") are not the thing.
_FIGURES = r"\b(?:charts?|graphs?|plots?|maps?|bars?|lines?|graficos?|mapas?|barras?|by (?:country|state|year)|per capita|consumption|production|sales|consumo|producao|vendas)\b"
_NOT = (r"\b(?:news|noticias?|stocks?|prices?|precos?|wallpaper|history of|historia d[aeo]|who (?:was|is|invented|discovered)|quem (?:foi|e|inventou|descobriu)|when (?:was|did)|quando"
        r"|install|download|import|error|erro|bug|fix|python|javascript|code|codigo|script|library|biblioteca|write (?:a|me|the)|escrev\w+)\b")
# Words for "surprise me": any lab will do, preferring those not shown yet.
_ANY = (r"\b(?:(?:cool|interesting|beautiful|satisfying|fun|amazing|awesome|random|impressive|mesmeri[sz]ing)\b.{0,40}\b(?:diagram|visual\w*|simulation|animation|demo|graph|interactive|lab)s?"
        r"|(?:interactive|physics) (?:diagram|demo|simulation|visual\w*|toy)s?|(?:diagrama|visual\w*|simulacao|animacao|demonstracao|grafico)s?\b.{0,40}\b(?:legal|legais|bonit\w+|interessant\w+|satisfatori\w+|divertid\w+|incrive\w+|interativ\w+)"
        r"|(?:show|give|draw|make|build|open)\b.{0,16}\b(?:something|anything) (?:cool|fun|beautiful|satisfying|interactive|interesting|amazing)"
        r"|(?:mostr\w*|desenh\w*|faz\w*|faca|abr[ae])\b.{0,16}\balgo (?:legal|bonito|divertido|satisfatorio|interativo|interessante|incrivel))\b"
        r"|^\W*(?:surprise me|me surpreend\w+|surpreenda[- ]me)\W*$")
# Words of such a wish that are not a subject ("a cool physics animation"); anything else in the message is one.
_WISH_WORDS = (r"interactive|interativ\w+|simulat\w*|simul\w*|animat\w*|anim[ae]\w*|satisfying|satisfatori\w*|interesting|interessant\w*|mesmeri[sz]ing|relaxing|relaxant\w*"
               r"|final|last|another|one|more|surprise|surpreend\w*|toy|demo\w*|labs?|open|abr[ae]|now|agora|with|com|about|sobre|most|mais|best|favou?rite|please|random|legais|diverti\w+|incrive\w*|visual\w*")
_ANOTHER = r"^\W*(?:(?:and |now |e |agora )?(?:show |give |mostr\w* |me |d[aeê]\w* )*(?:me )?)?(?:another(?: one)?|one more|a (?:final|last|new) one|next one|something else|mais um[a]?|outr[oa]|um[a]? ultim[oa]|proxim[oa])\b"
_FLAVOUR = {
    "gravity": (r"gravit\w*|gravidade|planets?|planetas?|orbits?|orbitas?|space|espaco|stars?|estrelas?|galax\w*", ("gravity", "spacetime", "well", "sandbox")),
    "light": (r"light|luz|optic\w*|otica|colou?rs?|cor(?:es)?|rainbow|arco[- ]iris", ("optics", "light_room", "ripple")),
    "wave": (r"waves?|ondas?|sounds?|som|music\w*", ("ripple", "tank", "string", "epicycles", "wave_packet", "chladni", "pendulum_wave", "orbitals")),
    "satisfying": (r"satisfying|satisfatori\w*|relaxing|relaxant\w*|mesmeri[sz]ing|hipnotic\w*|hypnotic|beautiful|bonit\w*|lindo|linda", ("pendulum_wave", "fluid", "curl", "cloth", "patterns", "chladni", "epicycle_draw", "attractor", "curves")),
    "chaos": (r"chao\w*|caos|caotic\w*|unpredictable|imprevisive\w*", ("attractor", "double_pendulum", "gravity")),
    "maths": (r"math\w*|matematic\w*|algebra|calculus|calculo|geometr\w*", ("linear_map", "knot", "fractal", "tesseract", "taylor", "one_side", "epicycles", "curves", "vector_field", "gradient_descent")),
    "physics": (r"physics|fisica|mechanic\w*|mecanic\w*", ("sandbox", "double_pendulum", "gyroscope", "gravity", "lorentz", "cloth", "gas", "sandbox3d", "charges", "well")),
    "life": (r"biolog\w*|life|vida|animals?|animais|nature|natureza|birds?|passaros?|aves", ("boids", "tree", "patterns", "flock3d", "life", "life3d", "epidemic")),
    "ai": (r"\bai\b|\bia\b|machine learning|aprendizado|neural|learning|algorithms?|algoritmos?|computer|computador", ("neural_net", "search", "gradient_descent", "sorting", "pathfinding", "life")),
    "data": (r"statistic\w*|estatistic\w*|probabilit\w*|probabilidade|chance|random\w*|data|dados", ("galton", "central_limit", "regression", "monte_carlo")),
    "matter": (r"fluid\w*|liquid\w*|liquido|water|agua|ink|tinta|gas\w*", ("fluid", "gas", "ripple", "tank", "curl")),
    "3d": (r"\b3d\b", ("sandbox3d", "knot", "flock3d", "attractor", "cloth", "tesseract", "spacetime", "terrain", "light_room")),
}
# A drawing of another kind: the lab does not answer it, it can only stand beside the answer.
_OTHER_FORM = (r"\b(?:architecture|structure|components?|parts of|types? of|kinds? of|time ?line|flow ?chart|mind ?map|history|comparison|compare|versus|vs|table|spreadsheet|lesson|quiz|derivation|proof"
               r"|arquitetura|estrutura|componentes|partes d\w+|tipos? de|linha do tempo|fluxograma|mapa mental|historia|comparacao|compar\w+|tabela|planilha|aula|deducao|prova)\b")
# Words that open a lab on one of its presets (or with some settings), tried in order.
_SETTINGS: dict[str, tuple] = {
    "epicycles": ((r"saw[- ]?tooth|dente de serra", "saw"), (r"triang\w+", "tri"), (r"gibbs", "sharp"), (r"pulse|pulso", {"shape": "pulse"})),
    "epicycle_draw": ((r"stars?|estrelas?", "star"), (r"butterfl\w+|borboletas?", "butterfly"), (r"hearts?|coracao", "heart")),
    "linear_map": ((r"shear\w*|cisalh\w*", "shear"), (r"rotat\w*|gir\w+|rotac\w+", "rotate"), (r"mirror\w*|reflect\w*|espelh\w*|reflex\w*", "mirror"),
                   (r"singular|flatten\w*|achat\w+", "flat")),
    "taylor": ((r"exp|e\^x|exponen\w+", "exp"), (r"ln|log\w*", "log"), (r"bell|gauss\w*", "bell"), (r"sin|sine|seno", "sin")),
    "vector_field": ((r"saddle|sela", "saddle"), (r"van der pol|limit cycle|ciclo limite", "cycle"), (r"pendul\w+", "pendulum"), (r"spiral|espiral", "prey"), (r"whirlpools?|redemoinhos?", "cells")),
    "derivative": ((r"sin|sine|seno", "sine"), (r"e\^x|exponen\w+", "exp"), (r"parabola|x\^2|x2", "parabola"), (r"corner|absolute value|bico|modulo", "corner")),
    "integral": ((r"trapez\w+", {"rule": "trapezoid"}), (r"mid(?:dle|point)|ponto medio", "middle")),
    "unit_circle": ((r"30", "thirty"), (r"45", "fortyfive"), (r"60", "sixty")),
    "bezier": ((r"quadratic\w*|quadratica\w*", "quadratic"), (r"five|cinco", "five")),
    "central_limit": ((r"coins?|moedas?", {"source": "coin"}), (r"skew\w*|lopsided|assimetric\w+", "skew")),
    "gradient_descent": ((r"saddle|sela", "saddle"), (r"local min\w+|minimos? loca\w+|stuck|pres[oa]", "trap"), (r"diverg\w+|too big|grande demais", "big")),
    "fractal": ((r"seahorse|cavalos?[- ]marinhos?", "seahorse"), (r"julia", "julia"), (r"spiral|espiral", "spiral")),
    "attractor": ((r"rossler", "rossler"), (r"thomas", "thomas"), (r"aizawa", "aizawa"), (r"halvorsen", "halvorsen"), (r"chen", {"system": "chen"})),
    "double_pendulum": ((r"moon|lua", "moon"),),
    "gravity": ((r"galax\w+", "galaxies"), (r"lagrange", "triangle"), (r"binary|two stars|binari\w+|duas estrelas", "binary"), (r"planets?|planetas?|star system|sistema estelar", "planets"),
                (r"chao\w+|caos|caotic\w+", "chaos")),
    "spacetime": ((r"black holes?|buracos? negros?|event horizon|horizonte de eventos", "hole"), (r"waves?|ondas?|merg\w+|fusao|colli\w+|colis\w+", "binary")),
    "gas": ((r"compress\w+|squeez\w+|comprim\w+", "squeeze"), (r"hot|heat\w*|quente|aquec\w+", "hot")),
    "galton": ((r"biased|lean\w*|viciad\w+|inclinad\w+", "lean"),),
    "sandbox": ((r"wrecking|demolicao", "wreck"), (r"cradle|(?:pendulo|berco) de newton", "cradle"), (r"moon|lua", "moon"), (r"space|weightless\w*|zero[- ]g\w*|espaco|sem gravidade", "float"),
                (r"water|agua", "water")),
    "sandbox3d": ((r"domino\w*", "dominoes"), (r"ball pit|piscina de bol\w+", "pit"), (r"tower|torre", "tower"), (r"wall|bricks?|muro|parede|tijolos?", "wall")),
    "ripple": ((r"doppler", "doppler"), (r"(?:two|double)[- ]slits?|young\w*|(?:duas|dupla) fendas?|fenda dupla", "slits"), (r"diffract\w+|difrac\w+|(?:single|one) slit|uma fenda", "single"),
               (r"lens\w*|lentes?", "lens"), (r"dish|parabol\w+|antena", "dish"), (r"rain|raindrops?|chuva", "rain")),
    "optics": ((r"rainbows?|arco[- ]iris|raindrops?", "rainbow"), (r"telescop\w+", "telescope"), (r"fib(?:re|er)s?|fibras?|total internal|reflexao (?:interna )?total", "fibre"), (r"caustic\w*", "caustic"),
               (r"mirrors?|espelhos?", "dish"), (r"lens\w*|lentes?", "lens"), (r"prism\w*", "prism")),
    "light_room": ((r"soft|penumbra|suave", "soft"), (r"mirror|espelh\w+", "mirror"), (r"cornell|box|boxes|caixas?", "boxes")),
    "charges": ((r"capacitor\w*|plates|placas", "plates"), (r"quadrupol\w*", "quad"), (r"same charges?|repel\w*|repuls\w+|cargas iguais", "same")),
    "fluid": ((r"vortex|vortices|karman|wind|vento|tunel|tunnel", "street"),),
    "patterns": ((r"leopard\w*|spots?|manchas", "spots"), (r"zebra\w*|stripes?|listras|maze|labirinto", "maze"), (r"bubbles?|bolhas?", "bubbles")),
    "wave_packet": ((r"well|poco", "well"), (r"oscillator|oscilador|bowl|tigela", "bowl"), (r"two walls|double barrier|duas (?:paredes|barreiras)", "two")),
    "sorting": ((r"bubble\w*|bolha", "bubble"), (r"merge\w*", "merge"), (r"heap\w*", "heap"), (r"insertion\w*|insercao", {"algorithm": "insertion"}), (r"selection\w*|selecao", {"algorithm": "selection"}),
                (r"shell\w*", {"algorithm": "shell"}), (r"quick\w*", "quick")),
    "pathfinding": ((r"depth\w*|profundidade|dfs", "depth"), (r"breadth\w*|largura|bfs", {"algorithm": "breadth"}), (r"dijkstra\w*", "dijkstra"), (r"greedy|guloso", "greedy"), (r"maze\w*|labirinto", "maze")),
    "life": ((r"gun|canhao", "gun"), (r"pulsar\w*", "pulsar"), (r"acorn|bolota", "acorn"), (r"random|aleatori\w+", "random")),
    "epidemic": ((r"vaccin\w+|vacin\w+|herd|rebanho|coletiva", "herd"), (r"distanc\w+|lockdowns?|quarent\w+|flatten\w*|achat\w+|isolamento", "distance")),
    "neural_net": ((r"spiral|espiral", "spiral"), (r"moons|luas", "moons"), (r"relu", "relu"), (r"xor", {"data": "xor"})),
    "boids": ((r"fish|peixes?|cardumes?", "fish"), (r"swarm\w*|enxames?", "swarm")),
    "regression": ((r"over[- ]?fit\w*|sobreajuste", "over"), (r"outliers?|pontos? fora", "outlier"), (r"polynomial|polinomi\w+|parabola|curves?|curvas?", "curve")),
    "curves": ((r"near(?:ly)? in step|8 ?(?:and|e|:) ?9", "near"), (r"spirograph\w*|espirografo\w*|hypotrochoid\w*|hipotrocoide\w*|hypocycloid\w*", "spiro"), (r"epitrochoid\w*|epicycloid\w*|epitrocoide\w*|epicicloide\w*", "flower"), (r"roses?|rhodonea|polar\w*|petals?|rosacea|petalas?", "rose")),
    "knot": ((r"cinquefoil", "cinque"), (r"links?|linked|chain|hopf|corrente", "chain")),
    "one_side": ((r"figure[- ]?(?:eight|8)|em oito", "eight"), (r"klein", "klein"), (r"three|3|tres", "three")),
    "tank": ((r"out of (?:phase|step)|opposite|fora de fase|opostas?", "against"), (r"(?:one|single) source|uma fonte", "alone"), (r"long waves?|ondas longas", "long"), (r"short waves?|ondas curtas", "fine")),
    "well": ((r"escap\w+|leav\w+", "leave"), (r"frict\w+|atrito|spiral\w*|espiral", "spiral"), (r"circ\w+", "round")),
    "orbitals": ((r"p orbitals?|orbita(?:l|is) p", "p"), (r"s orbitals?|orbita(?:l|is) s", "s"), (r"f orbitals?|orbita(?:l|is) f", "f"), (r"vibrat\w+|ringing|vibra\w+", "bell")),
    "lorentz": ((r"cyclotrons?|ciclotrons?", "circle"), (r"drift|deriva|crossed|cruzados?", "drift"), (r"electrons?|eletrons?", "electron")),
    "tesseract": ((r"24[- ]cell", "twenty"), (r"16[- ]cell", "cross"), (r"5[- ]cell|simplex", "simplex")),
    "curl": ((r"fire|fogo", "fire"), (r"smoke|fumaca", "smoke")),
    "cloth": ((r"flags?|bandeiras?", "flag"), (r"ball|sphere|drap\w+|bola|esfera|toalha", "drape"), (r"hammocks?|rede", "hammock"), (r"moon|lua", "moon")),
    "terrain": ((r"mountains?|montanhas?|alps|alpes", "alps"), (r"dunes?|dunas?|hills?|colinas?", "dunes"), (r"coast\w*|litoral", "coast")),
    "life3d": ((r"5766", "sparse"), (r"clouds?|nuvens?", "clouds"), (r"crystals?|cristais?|cristal", "crystal")),
    "tree": ((r"ferns?|samambaias?", "fern"), (r"pines?|conifers?|pinheiros?|fir", "pine"), (r"bush\w*|arbustos?", "bush"), (r"winter|bare|inverno", "bare")),
    "flock3d": ((r"hawk|predators?|gaviao|predador\w*", "hawk"), (r"swarm\w*|gnats?|enxames?|mosquitos?", "swarm")),
    "gyroscope": ((r"zero[- ]g\w*|no gravity|sem gravidade", "float"), (r"loops?|lacos?", "loops"), (r"slow\w*|devagar", "slow")),
    "search": ((r"noise|noisy|dark|bad light|ruido|escuro|pouca luz", "dark"), (r"hidden|occlu\w+|behind|escondid\w+|oclus\w+", "under"), (r"false positives?|falsos? positivos?", "easy"), (r"pixels?|resolution|resolucao", "coarse"), (r"fooled|mistakes?|look[- ]?alikes?|enganad\w+|erros?|parecidos?", "twin")),
    "string": ((r"piano", "piano"), (r"harmonics?|overtones?|harmonicos?", "tones"), (r"pulses?|pulsos?", "pulse")),
}
# The order in which "something cool" is answered when nothing narrows it down.
SHOWCASE = ("epicycles", "linear_map", "attractor", "cloth", "double_pendulum", "knot", "ripple", "optics", "flock3d", "gravity", "fluid", "tesseract", "neural_net", "search", "pendulum_wave",
            "gyroscope", "spacetime", "tree", "patterns", "curl", "sandbox", "terrain", "fractal", "well", "boids", "light_room", "one_side", "galton", "tank", "taylor", "sandbox3d",
            "orbitals", "chladni", "lorentz", "wave_packet", "life3d", "pathfinding", "curves", "sorting", "charges", "gas", "life", "vector_field",
            "gradient_descent", "epicycle_draw", "string", "epidemic", "regression", "monte_carlo", "central_limit", "bezier", "integral", "derivative", "unit_circle", "explorer")


def fold(text: str) -> str:
    """Lower case without accents, so one pattern serves both spellings."""
    out = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in out if not unicodedata.combining(c)).replace("’", "'")


@lru_cache(maxsize=1)
def _compiled() -> list[tuple[str, re.Pattern]]:
    return [(i, re.compile(rf"(?<![\w-])(?:{fold(p)})(?![\w-])")) for i, p in _NAMES.items()]


def named(text: str) -> list[str]:
    """Labs whose subject the text names, the longest mention first."""
    t = fold(text)
    hits = []
    for lab_id, rx in _compiled():
        m = max(rx.finditer(t), key=lambda m: len(m[0]), default=None)
        if m:
            hits.append((-len(m[0]), m.start(), lab_id))
    return [h[2] for h in sorted(hits)]


@lru_cache(maxsize=1)
def _loosely() -> list[tuple[str, re.Pattern]]:
    return [(i, re.compile(rf"(?<![\w-])(?:{p})(?![\w-])")) for i, p in _LOOSE.items()]


def hinted(text: str) -> list[str]:
    """The labs a remark about a visual means, by name or by their subject alone ("no signs of the gravity diagram")."""
    return named(text) or [i for i, rx in _loosely() if rx.search(fold(text))]


def heard(lab_id: str, text: str) -> list[str]:
    """The words of a message that mean a lab, by name or loosely."""
    t = fold(text)
    return list(dict.fromkeys(m[0] for i, rx in _compiled() + _loosely() if i == lab_id for m in rx.finditer(t)))


def wants_any(text: str) -> bool:
    """"Show me something cool": any lab will do. Not when the message names a subject of its own ("a cool graph
    of social inequality")."""
    return re.search(_ANY, fold(text)) is not None and not own_subject(text)


def own_subject(text: str) -> bool:
    """Is there a subject left once the words of a wish and of a flavour ("with gravity") are taken out?"""
    from .planner import subject_words

    flavour = "|".join(pattern for pattern, _ in _FLAVOUR.values())
    left = [w for w in subject_words(fold(text)) if not re.fullmatch(rf"(?:{_WISH_WORDS}|{flavour})", w)]
    return bool(left)


def wants_another(text: str) -> bool:
    """"Another one", "one more, now with gravity", "a final one, the most satisfying"."""
    t = fold(text)
    return len(t.split()) <= 14 and re.search(_ANOTHER, t) is not None and not own_subject(text)


def flavours(text: str) -> list[str]:
    """Labs that fit words like "with gravity" or "satisfying", in the order they were asked for."""
    t = fold(text)
    out: list[str] = []
    for pattern, ids in _FLAVOUR.values():
        if re.search(rf"(?<!\w)(?:{pattern})(?!\w)", t):
            out += [i for i in ids if i not in out]
    return out


def pick(text: str, shown: Iterable[str] = ()) -> str:
    """A lab for "show me something cool" or "another one, now with gravity": one that was not shown yet."""
    seen = list(shown)
    pool = flavours(text) or list(SHOWCASE)
    for lab_id in pool + list(SHOWCASE):
        if lab_id not in seen:
            return lab_id
    # everything was shown: the one seen longest ago
    return min(pool, key=lambda i: len(seen) - 1 - seen[::-1].index(i) if i in seen else -1, default=SHOWCASE[0]) if seen else SHOWCASE[0]


def match(text: str) -> tuple[str, bool] | None:
    """(lab, outright): the lab a request is about. ``outright`` when it asks to see it or to play with it;
    otherwise (a question, or a drawing of another kind: "the architecture of...") the lab would only illustrate
    the answer."""
    t = fold(text)
    if re.search(_NOT, t):
        return None
    hits = named(text)
    asks = re.search(r"\b(?:show|see|draw|visuali[sz]e|simulat\w*|demonstrat\w*|animat\w*|play|interactive|open|let me|mostr\w*|ver|veja|desenh\w*|visualiz\w*|simul\w*"
                     r"|demonstr\w*|anim\w*|brinc\w*|interativ\w*|abr[ae]\w*)\b", t) is not None
    if not hits and asks and not re.search(_OTHER_FORM, t) and not re.search(_FIGURES, t):
        hits = [i for i, rx in _loosely() if rx.search(t)]
    if not hits:
        return None
    if re.search(_OTHER_FORM, t):
        return hits[0], False
    if asks:
        return hits[0], True
    if re.search(_WISH, t) or len(t.split()) <= 5:
        return hits[0], False
    return None


def settings_for(lab_id: str, text: str) -> tuple[str | None, dict]:
    """(preset, params) the wording asks for: "bubble sort" opens the sorting lab on that algorithm, "a black hole"
    the spacetime lab with one. (None, {}) keeps the lab's own opening."""
    t = fold(text)
    for pattern, wanted in _SETTINGS.get(lab_id, ()):
        if re.search(rf"(?<!\w)(?:{pattern})(?!\w)", t):
            return (wanted, {}) if isinstance(wanted, str) else (None, dict(wanted))
    return None, {}


def open_for(lab_id: str, text: str, lang: str = "en") -> dict:
    """The visual that opens a lab the way the message words it."""
    preset, params = settings_for(lab_id, text)
    return spec_for(lab_id, lang, preset, params)


_SET = r"(?:\s+(?:to|at|of|is|be|em|para|de|a|como))*\s*[:=]?\s*"
_CHANGES = (r"\b(?:set|change|make|use|switch|turn|try|put|with|now|increase|decrease|raise|lower|mude|muda|troque|troca|coloque|coloca|ponha|use|usa|com|agora|aumente|diminua|deixe|deixa)\b")


def changes(spec: dict, text: str) -> dict[str, Any]:
    """Settings of the lab on screen that a message changes: "set the gravity to 3", "damping 0.2", "now on the
    Moon". Numbers are kept inside the control's range. Empty when the message changes nothing here."""
    lab = get(spec.get("lab", ""))
    if lab is None:
        return {}
    t, out = fold(text), {}
    if len(t) > 160:
        return {}
    for key, c in controls(lab).items():
        names = {fold(x) for x in str(c["label"]).split("~")} | ({fold(key)} if len(key) > 2 else set())
        if c["t"] == "slider":
            for name in sorted((n for n in names if len(n) > 1), key=len, reverse=True):
                m = re.search(rf"(?<!\w){re.escape(name)}{_SET}(-?\d+(?:[.,]\d+)?)(?!\w)", t)
                if m:
                    value = min(c["max"], max(c["min"], float(m[1].replace(",", "."))))
                    out[key] = int(value) if value == int(value) else round(value, 6)
                    break
        elif c["t"] in ("select", "seg") and re.search(_CHANGES, t):
            hits = []
            for option in c["options"]:
                for name in {fold(x).split(":")[0].split(",")[0].strip() for x in str(option[1]).split("~")}:
                    if len(name) > 2 and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", t):
                        hits.append((-len(name), option[0]))
            if hits:
                out[key] = sorted(hits)[0][1]
    now = opening(spec)
    return {k: v for k, v in out.items() if now.get(k) != v}


def changed(spec: dict, params: dict[str, Any]) -> dict:
    """The same visual with some settings changed."""
    return {**spec, "params": {**spec.get("params", {}), **params}}


def catalogue_lines(lang: str = "en") -> list[str]:
    """One short line per lab for a model that chooses one: id, title, controls."""
    out = []
    for lab in LABS:
        ids = [c["id"] + (f" {c['min']}..{c['max']}" if c["t"] == "slider" else "=" + "|".join(o[0] for o in c["options"]) if c["t"] in ("select", "seg") else "")
               for c in lab["controls"] if c["t"] != "button"]
        out.append(f"{lab['id']}: {tr(lab['title'], lang)} ({'; '.join(ids[:7])})")
    return out


def areas(lang: str = "en") -> list[tuple[str, str, list[dict]]]:
    """The gallery's shelves: (area, name, labs)."""
    return [(a, tr(name, lang), [lab for lab in LABS if lab["area"] == a]) for a, name in AREAS.items()]
