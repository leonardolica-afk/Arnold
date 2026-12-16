"""Visuals built without any model output (pure): known science, geometry and math.

Everything here comes from fixed tables or exact computation, so these visuals are correct by
construction and appear immediately (while Arnold is still answering):

* ``solar_system``: the eight planets with real orbit, year and size figures;
* ``atom``: any element by name or symbol; shells from the aufbau order with the known exceptions;
* ``simulation``: double slit, pendulum, projectile, vectorscope, harmonics, spring, standing wave;
* ``shapes``: basic solids with their faces, edges and vertices;
* ``globe_for``: countries highlighted, capitals marked;
* ``function_plot``: y = f(x) sampled through a small safe expression parser (no eval);
* ``histogram`` / ``boxplot``: computed from raw numbers.
"""
from __future__ import annotations

import math
import re
from typing import Optional

from . import geo

# -- solar system ---------------------------------------------------------------------------
PLANET_FACTS = {   # id: (EN name, PT name, distance AU, orbital period, diameter km)
    "mercury": ("Mercury", "Mercúrio", 0.39, (88, "days"), 4879),
    "venus": ("Venus", "Vênus", 0.72, (225, "days"), 12104),
    "earth": ("Earth", "Terra", 1.0, (365.25, "days"), 12742),
    "mars": ("Mars", "Marte", 1.52, (687, "days"), 6779),
    "jupiter": ("Jupiter", "Júpiter", 5.2, (11.9, "years"), 139820),
    "saturn": ("Saturn", "Saturno", 9.54, (29.4, "years"), 116460),
    "uranus": ("Uranus", "Urano", 19.2, (84, "years"), 50724),
    "neptune": ("Neptune", "Netuno", 30.1, (164.8, "years"), 49244),
}
_PLANET_WORDS = {"mercury": "mercury", "mercurio": "mercury", "venus": "venus", "earth": "earth", "terra": "earth",
                 "mars": "mars", "marte": "mars", "jupiter": "jupiter", "saturn": "saturn", "saturno": "saturn",
                 "uranus": "uranus", "urano": "uranus", "neptune": "neptune", "netuno": "neptune"}


def _num(v: float) -> str:
    return f"{v:,.0f}".replace(",", " " if v >= 10000 else ",") if float(v).is_integer() or v >= 100 else f"{v:g}"


def planet_in(text: str) -> Optional[str]:
    folded = geo._fold(text or "")
    for word, pid in _PLANET_WORDS.items():
        if re.search(rf"\b{word}\b", folded):
            return pid
    return None


def solar_system(highlight: Optional[str] = None, pt: bool = False) -> dict:
    bodies = []
    for pid, (en, ptn, au, (period, unit), diam) in PLANET_FACTS.items():
        if pt:
            unit_pt = "dias" if unit == "days" else "anos"
            detail = (f"{ptn}: {au:g} UA do Sol, um ano de {_num(period)} {unit_pt}, {_num(diam)} km de diâmetro.")
        else:
            detail = f"{en}: {au:g} AU from the Sun, a year of {_num(period)} {unit}, {_num(diam)} km across."
        bodies.append({"id": pid, "label": ptn if pt else en, "detail": detail})
    spec = {"version": 2, "kind": "scene", "scene": "solar_system",
            "title": "O Sistema Solar" if pt else "The solar system",
            "summary": ("Os oito planetas em órbita. Distâncias e tamanhos comprimidos para caber; selecione um planeta."
                        if pt else "The eight planets in orbit. Distances and sizes are compressed to fit; "
                                   "select a planet for its figures."),
            "bodies": bodies}
    if highlight in PLANET_FACTS:
        spec["highlight"] = highlight
    return spec


# -- atoms ----------------------------------------------------------------------------------
_ELEMENTS = (
    "H Hydrogen 1|He Helium 4|Li Lithium 7|Be Beryllium 9|B Boron 11|C Carbon 12|N Nitrogen 14|O Oxygen 16|"
    "F Fluorine 19|Ne Neon 20|Na Sodium 23|Mg Magnesium 24|Al Aluminium 27|Si Silicon 28|P Phosphorus 31|"
    "S Sulfur 32|Cl Chlorine 35|Ar Argon 40|K Potassium 39|Ca Calcium 40|Sc Scandium 45|Ti Titanium 48|"
    "V Vanadium 51|Cr Chromium 52|Mn Manganese 55|Fe Iron 56|Co Cobalt 59|Ni Nickel 58|Cu Copper 63|Zn Zinc 64|"
    "Ga Gallium 69|Ge Germanium 74|As Arsenic 75|Se Selenium 80|Br Bromine 79|Kr Krypton 84|Rb Rubidium 85|"
    "Sr Strontium 88|Y Yttrium 89|Zr Zirconium 90|Nb Niobium 93|Mo Molybdenum 98|Tc Technetium 98|"
    "Ru Ruthenium 102|Rh Rhodium 103|Pd Palladium 106|Ag Silver 107|Cd Cadmium 114|In Indium 115|Sn Tin 120|"
    "Sb Antimony 121|Te Tellurium 130|I Iodine 127|Xe Xenon 132|Cs Caesium 133|Ba Barium 138|La Lanthanum 139|"
    "Ce Cerium 140|Pr Praseodymium 141|Nd Neodymium 142|Pm Promethium 145|Sm Samarium 152|Eu Europium 153|"
    "Gd Gadolinium 158|Tb Terbium 159|Dy Dysprosium 164|Ho Holmium 165|Er Erbium 166|Tm Thulium 169|"
    "Yb Ytterbium 174|Lu Lutetium 175|Hf Hafnium 180|Ta Tantalum 181|W Tungsten 184|Re Rhenium 187|"
    "Os Osmium 192|Ir Iridium 193|Pt Platinum 195|Au Gold 197|Hg Mercury 202|Tl Thallium 205|Pb Lead 208|"
    "Bi Bismuth 209|Po Polonium 209|At Astatine 210|Rn Radon 222|Fr Francium 223|Ra Radium 226|Ac Actinium 227|"
    "Th Thorium 232|Pa Protactinium 231|U Uranium 238|Np Neptunium 237|Pu Plutonium 244|Am Americium 243|"
    "Cm Curium 247|Bk Berkelium 247|Cf Californium 251|Es Einsteinium 252|Fm Fermium 257|Md Mendelevium 258|"
    "No Nobelium 259|Lr Lawrencium 266|Rf Rutherfordium 267|Db Dubnium 268|Sg Seaborgium 269|Bh Bohrium 270|"
    "Hs Hassium 269|Mt Meitnerium 278|Ds Darmstadtium 281|Rg Roentgenium 282|Cn Copernicium 285|"
    "Nh Nihonium 286|Fl Flerovium 289|Mc Moscovium 290|Lv Livermorium 293|Ts Tennessine 294|Og Oganesson 294")
ELEMENTS = [(s, n, int(a)) for s, n, a in (row.split() for row in _ELEMENTS.split("|"))]   # index = Z - 1
_PT_ELEMENTS = {"hidrogenio": 1, "helio": 2, "litio": 3, "carbono": 6, "nitrogenio": 7, "azoto": 7, "oxigenio": 8,
                "fluor": 9, "neonio": 10, "sodio": 11, "magnesio": 12, "aluminio": 13, "silicio": 14, "fosforo": 15,
                "enxofre": 16, "cloro": 17, "argonio": 18, "potassio": 19, "calcio": 20, "titanio": 22, "cromo": 24,
                "ferro": 26, "cobalto": 27, "niquel": 28, "cobre": 29, "zinco": 30, "prata": 47, "estanho": 50,
                "iodo": 53, "ouro": 79, "mercurio": 80, "chumbo": 82, "uranio": 92, "plutonio": 94, "radio": 88,
                "aluminum": 13, "sulphur": 16, "cesium": 55}
_PT_NAMES = {1: "Hidrogênio", 2: "Hélio", 3: "Lítio", 6: "Carbono", 7: "Nitrogênio", 8: "Oxigênio", 9: "Flúor",
             10: "Neônio", 11: "Sódio", 12: "Magnésio", 13: "Alumínio", 14: "Silício", 15: "Fósforo", 16: "Enxofre",
             17: "Cloro", 18: "Argônio", 19: "Potássio", 20: "Cálcio", 26: "Ferro", 29: "Cobre", 30: "Zinco",
             47: "Prata", 79: "Ouro", 80: "Mercúrio", 82: "Chumbo", 92: "Urânio"}
_MADELUNG = [(1, 0), (2, 0), (2, 1), (3, 0), (3, 1), (4, 0), (3, 2), (4, 1), (5, 0), (4, 2), (5, 1), (6, 0), (4, 3),
             (5, 2), (6, 1), (7, 0), (5, 3), (6, 2), (7, 1)]
_SHELL_EXCEPTIONS = {24: [2, 8, 13, 1], 29: [2, 8, 18, 1], 41: [2, 8, 18, 12, 1], 42: [2, 8, 18, 13, 1],
                     44: [2, 8, 18, 15, 1], 45: [2, 8, 18, 16, 1], 46: [2, 8, 18, 18], 47: [2, 8, 18, 18, 1],
                     57: [2, 8, 18, 18, 9, 2], 58: [2, 8, 18, 19, 9, 2], 64: [2, 8, 18, 25, 9, 2],
                     78: [2, 8, 18, 32, 17, 1], 79: [2, 8, 18, 32, 18, 1], 89: [2, 8, 18, 32, 18, 9, 2],
                     90: [2, 8, 18, 32, 18, 10, 2], 91: [2, 8, 18, 32, 20, 9, 2], 92: [2, 8, 18, 32, 21, 9, 2],
                     93: [2, 8, 18, 32, 22, 9, 2], 96: [2, 8, 18, 32, 25, 9, 2]}


def shells(z: int) -> list[int]:
    """Electrons per shell (K, L, M...) of a neutral atom."""
    if z in _SHELL_EXCEPTIONS:
        return list(_SHELL_EXCEPTIONS[z])
    left, out = z, [0] * 7
    for n, l in _MADELUNG:
        take = min(left, 2 * (2 * l + 1))
        out[n - 1] += take
        left -= take
        if left == 0:
            break
    while out and out[-1] == 0:
        out.pop()
    return out


def element(value) -> Optional[int]:
    """Atomic number from a symbol, an English or Portuguese name, or a number."""
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        z = int(value)
        return z if 1 <= z <= 118 and z == value else None
    text = str(value).strip()
    if re.fullmatch(r"\d{1,3}", text):
        return element(int(text))
    for i, (sym, _, _) in enumerate(ELEMENTS):
        if text == sym:
            return i + 1
    folded = geo._fold(text)
    for i, (_, nm, _) in enumerate(ELEMENTS):
        if folded == nm.lower():
            return i + 1
    return _PT_ELEMENTS.get(folded)


_ELEMENT_WORDS = None


def element_in(text: str) -> Optional[int]:
    """The element a sentence asks about ("carbon atom", "átomo de ouro", "structure of Fe")."""
    global _ELEMENT_WORDS
    if _ELEMENT_WORDS is None:
        words = {nm.lower(): i + 1 for i, (_, nm, _) in enumerate(ELEMENTS)}
        words.update(_PT_ELEMENTS)
        _ELEMENT_WORDS = (words, re.compile(r"\b(" + "|".join(sorted(words, key=len, reverse=True)) + r")\b"))
    words, pattern = _ELEMENT_WORDS
    m = pattern.search(geo._fold(text or ""))
    if m:
        return words[m.group(1)]
    m = re.search(r"\b(?:atom|átomo|atomo|element|elemento)\s+(?:of\s+|de\s+)?([A-Z][a-z]?)\b", text or "")
    return element(m.group(1)) if m else None


def atom(z: int, pt: bool = False) -> dict:
    sym, name_en, mass = ELEMENTS[z - 1]
    name = _PT_NAMES.get(z, name_en) if pt else name_en
    shell_list = shells(z)
    spec = {"version": 2, "kind": "scene", "scene": "atom", "title": f"{name} ({sym})",
            "summary": (f"Modelo de Bohr: {z} prótons, {mass - z} nêutrons e elétrons em camadas "
                        f"{', '.join(map(str, shell_list))}. "
                        "Uma imagem simplificada." if pt else
                        f"Bohr model: {z} protons, {mass - z} neutrons and electrons in shells "
                        f"{', '.join(map(str, shell_list))}. A simplified picture."),
            "atom": {"symbol": sym, "name": name[:24], "protons": z, "neutrons": mass - z, "shells": shell_list}}
    return spec


# -- simulations ----------------------------------------------------------------------------
SIM_TEXT = {
    "double_slit": (("The double-slit experiment", "Waves from two slits overlap: bright fringes where they arrive "
                     "in step, dark where they cancel. Change the wavelength and slit separation."),
                    ("O experimento da fenda dupla", "As ondas das duas fendas se sobrepõem: franjas claras onde chegam "
                     "em fase, escuras onde se anulam. Mude o comprimento de onda e a separação.")),
    "pendulum": (("A simple pendulum", "The period depends on length and gravity. Drag the bob or change the sliders."),
                 ("Um pêndulo simples", "O período depende do comprimento e da gravidade. Arraste a massa ou mude os controles.")),
    "projectile": (("Projectile motion", "Launch angle and speed set the parabola; 45 degrees goes farthest on flat ground."),
                   ("Lançamento de projétil", "O ângulo e a velocidade definem a parábola; 45 graus vai mais longe.")),
    "vectorscope": (("Lissajous figures", "Two sine waves drive x and y; their frequency ratio and phase draw the figure."),
                    ("Figuras de Lissajous", "Duas senoides movem x e y; a razão de frequências e a fase desenham a figura.")),
    "harmonics": (("Building a wave from harmonics", "Rotating circles add sine harmonics; more of them approach the "
                   "target wave (Fourier series)."),
                  ("Uma onda feita de harmônicos", "Círculos girando somam harmônicos senoidais; mais deles se "
                   "aproximam da onda alvo (série de Fourier).")),
    "spring": (("A mass on a spring", "Simple harmonic motion: stiffness and mass set the period; damping makes it fade."),
               ("Massa em uma mola", "Movimento harmônico simples: rigidez e massa definem o período; o amortecimento o reduz.")),
    "wave": (("Standing waves", "Two equal waves travelling in opposite directions add up to fixed nodes and antinodes."),
             ("Ondas estacionárias", "Duas ondas iguais em sentidos opostos somam-se em nós e ventres fixos.")),
}


def simulation(sim: str, params: Optional[dict] = None, pt: bool = False, waveform: Optional[str] = None) -> dict:
    title, summary = SIM_TEXT[sim][1 if pt else 0]
    spec = {"version": 2, "kind": "sim", "sim": sim, "title": title, "summary": summary, "params": dict(params or {})}
    if waveform and sim == "harmonics":
        spec["waveform"] = waveform
    return spec


# -- solids ---------------------------------------------------------------------------------
SHAPE_FACTS = {   # shape: (EN, PT, EN detail, PT detail)
    "cube": ("Cube", "Cubo", "6 square faces, 12 edges, 8 vertices. Volume a³.",
             "6 faces quadradas, 12 arestas, 8 vértices. Volume a³."),
    "cuboid": ("Cuboid", "Paralelepípedo", "6 rectangular faces, 12 edges, 8 vertices. Volume l·w·h.",
               "6 faces retangulares, 12 arestas, 8 vértices. Volume c·l·a."),
    "sphere": ("Sphere", "Esfera", "Every surface point is r from the centre. Volume 4/3·π·r³, area 4·π·r².",
               "Todo ponto da superfície fica a r do centro. Volume 4/3·π·r³, área 4·π·r²."),
    "cylinder": ("Cylinder", "Cilindro", "Two circular bases and a curved side. Volume π·r²·h.",
                 "Duas bases circulares e uma lateral curva. Volume π·r²·h."),
    "cone": ("Cone", "Cone", "A circular base narrowing to an apex. Volume 1/3·π·r²·h.",
             "Base circular que se estreita até o vértice. Volume 1/3·π·r²·h."),
    "torus": ("Torus", "Toro", "A ring: a circle swept around an axis. Volume 2·π²·R·r².",
              "Um anel: um círculo girado em torno de um eixo. Volume 2·π²·R·r²."),
    "pyramid": ("Square pyramid", "Pirâmide", "A square base and 4 triangular faces: 5 faces, 8 edges, 5 vertices. "
                "Volume 1/3·base·h.", "Base quadrada e 4 faces triangulares: 5 faces, 8 arestas, 5 vértices. "
                "Volume 1/3·base·h."),
    "prism": ("Triangular prism", "Prisma triangular", "2 triangles and 3 rectangles: 5 faces, 9 edges, 6 vertices.",
              "2 triângulos e 3 retângulos: 5 faces, 9 arestas, 6 vértices."),
    "tetrahedron": ("Tetrahedron", "Tetraedro", "4 triangular faces, 6 edges, 4 vertices.",
                    "4 faces triangulares, 6 arestas, 4 vértices."),
    "octahedron": ("Octahedron", "Octaedro", "8 triangular faces, 12 edges, 6 vertices.",
                   "8 faces triangulares, 12 arestas, 6 vértices."),
    "dodecahedron": ("Dodecahedron", "Dodecaedro", "12 pentagonal faces, 30 edges, 20 vertices.",
                     "12 faces pentagonais, 30 arestas, 20 vértices."),
    "icosahedron": ("Icosahedron", "Icosaedro", "20 triangular faces, 30 edges, 12 vertices.",
                    "20 faces triangulares, 30 arestas, 12 vértices."),
}
_SHAPE_WORDS = {"cube": "cube", "cubo": "cube", "cubes": "cube", "cuboid": "cuboid", "box": "cuboid",
                "rectangular prism": "cuboid", "paralelepipedo": "cuboid", "sphere": "sphere", "esfera": "sphere",
                "ball": "sphere", "cylinder": "cylinder", "cilindro": "cylinder", "cone": "cone", "torus": "torus",
                "toro": "torus", "donut": "torus", "doughnut": "torus", "pyramid": "pyramid", "piramide": "pyramid",
                "prism": "prism", "prisma": "prism", "tetrahedron": "tetrahedron", "tetraedro": "tetrahedron",
                "octahedron": "octahedron", "octaedro": "octahedron", "dodecahedron": "dodecahedron",
                "dodecaedro": "dodecahedron", "icosahedron": "icosahedron", "icosaedro": "icosahedron"}
PLATONIC = ["tetrahedron", "cube", "octahedron", "dodecahedron", "icosahedron"]


def shapes_in(text: str) -> list[str]:
    folded = geo._fold(text or "")
    hits = []
    for word, shape in sorted(_SHAPE_WORDS.items(), key=lambda kv: -len(kv[0])):
        m = re.search(rf"\b{re.escape(word)}s?\b", folded)
        if m:
            hits.append((m.start(), shape))
    found = []
    for _, shape in sorted(hits):
        if shape not in found:
            found.append(shape)
    if re.search(r"\b(platonic|plat[oô]nicos?)\b", folded):
        found = PLATONIC + [s for s in found if s not in PLATONIC]
    return found[:6]


def shapes(names: list[str], pt: bool = False) -> dict:
    names = [n for n in names if n in SHAPE_FACTS][:6] or ["cube", "sphere", "cylinder", "cone", "pyramid", "torus"]
    items = [{"shape": n, "label": SHAPE_FACTS[n][1 if pt else 0], "detail": SHAPE_FACTS[n][3 if pt else 2]}
             for n in names]
    return {"version": 2, "kind": "scene", "scene": "shapes",
            "title": "Sólidos geométricos" if pt else ("Platonic solids" if names == PLATONIC else "3D shapes"),
            "summary": ("Arraste para girar; selecione um sólido para ver faces, arestas e volume." if pt else
                        "Drag to turn; select a solid for its faces, edges and volume."),
            "shapes": items}


# -- globe ----------------------------------------------------------------------------------
def globe_for(ids: list[str], pt: bool = False, title: str = "", flat: bool = False) -> dict:
    ids = [c for c in ids if c][:12]
    names = [geo.name(c) for c in ids]
    countries_ = [{"id": c, "label": n[:40]} for c, n in zip(ids, names)]
    markers = []
    for c in ids[:8]:
        if c in geo.CAPITALS:
            city, lat, lon = geo.CAPITALS[c]
            markers.append({"lat": lat, "lon": lon, "label": city[:40],
                            "detail": (f"Capital de {geo.name(c)}." if pt else f"Capital of {geo.name(c)}.")[:200]})
    if len(names) == 1:
        default = f"Onde fica {names[0]}" if pt else f"Where {names[0]} is"
    else:
        default = ", ".join(names[:4]) + ("…" if len(names) > 4 else "")
    spec = {"version": 2, "kind": "map" if flat else "globe", "title": (title or default)[:72],
            "summary": ("Arraste para girar o globo; selecione um país ou capital." if pt and not flat else
                        "Selecione um país ou capital." if pt else
                        "Drag to turn the globe; select a country or capital." if not flat else
                        "Select a country or capital."),
            "countries": countries_}
    if markers:
        spec["markers"] = markers
    return spec


# -- math -----------------------------------------------------------------------------------
_FUNCS = {"sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos,
          "atan": math.atan, "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh, "exp": math.exp,
          "log": math.log, "ln": math.log, "log10": math.log10, "log2": math.log2, "sqrt": math.sqrt, "abs": abs,
          "sen": math.sin, "tg": math.tan, "floor": math.floor, "ceil": math.ceil}
_CONSTS = {"pi": math.pi, "e": math.e, "π": math.pi, "tau": math.tau}
_TOKEN = re.compile(r"\s*(?:(\d+(?:\.\d*)?(?:[eE][+-]?\d+)?|\.\d+)|([A-Za-zπ_][A-Za-z0-9_]*)|(\*\*|[-+*/^()|,²³]))")


class ExprError(ValueError):
    pass


def compile_expr(text: str):
    """Parse ``text`` (a function of x) into a closure; raises ExprError. Grammar: + - * / ^ (or **),
    unary minus, parentheses, |x|, implicit multiplication (2x, 3sin(x), (x+1)(x-1)), x², the
    functions in _FUNCS and the constants pi, e. Nothing is evaluated as Python."""
    text = (text or "").strip()
    text = re.sub(r"^\s*(?:y|f\s*\(\s*x\s*\))\s*=\s*", "", text, flags=re.I).replace("−", "-").replace("·", "*") \
        .replace("×", "*").replace("÷", "/")
    if len(text) > 160:
        raise ExprError("expression too long")
    tokens, pos = [], 0
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m or m.end() == pos:
            if text[pos:].strip() == "":
                break
            raise ExprError(f"unexpected {text[pos]!r}")
        pos = m.end()
        num, name, op = m.groups()
        if num is not None:
            tokens.append(("num", float(num)))
        elif name is not None:
            low = name.lower()
            if low == "x":
                tokens.append(("x", None))
            elif low in _FUNCS:
                tokens.append(("fn", low))
            elif low in _CONSTS:
                tokens.append(("num", _CONSTS[low]))
            elif re.fullmatch(r"x+", low):
                tokens.extend([("x", None)] * len(low))
            else:
                raise ExprError(f"unknown name {name!r}")
        else:
            tokens.append(("op", {"**": "^", "²": "²", "³": "³"}.get(op, op)))
    # implicit multiplication
    out = []
    for tok in tokens:
        if out:
            prev = out[-1]
            prev_end = prev[0] in ("num", "x") or prev == ("op", ")") or prev in (("op", "²"), ("op", "³"))
            starts = tok[0] in ("num", "x", "fn") or tok == ("op", "(")
            if prev_end and starts:
                out.append(("op", "*"))
        out.append(tok)
    tokens = out
    i = 0

    def peek():
        return tokens[i] if i < len(tokens) else (None, None)

    def eat(kind, val=None):
        nonlocal i
        tok = peek()
        if tok[0] != kind or (val is not None and tok[1] != val):
            raise ExprError("malformed expression")
        i += 1
        return tok

    def expr():
        node = term()
        while peek() in (("op", "+"), ("op", "-")):
            op = eat("op")[1]
            a, b = node, term()
            node = (lambda a, b: lambda x: a(x) + b(x))(a, b) if op == "+" else (lambda a, b: lambda x: a(x) - b(x))(a, b)
        return node

    def term():
        node = unary()
        while peek() in (("op", "*"), ("op", "/")):
            op = eat("op")[1]
            a, b = node, unary()
            node = (lambda a, b: lambda x: a(x) * b(x))(a, b) if op == "*" else (lambda a, b: lambda x: a(x) / b(x))(a, b)
        return node

    def unary():
        if peek() == ("op", "-"):
            eat("op")
            a = unary()
            return lambda x: -a(x)
        if peek() == ("op", "+"):
            eat("op")
            return unary()
        return power()

    def power():
        base = postfix()
        if peek() == ("op", "^"):
            eat("op")
            exp = unary()
            return lambda x: base(x) ** exp(x)
        return base

    def postfix():
        node = atom_()
        while peek() in (("op", "²"), ("op", "³")):
            n = 2 if eat("op")[1] == "²" else 3
            node = (lambda a, n: lambda x: a(x) ** n)(node, n)
        return node

    def atom_():
        tok = peek()
        if tok[0] == "num":
            eat("num")
            v = tok[1]
            return lambda x: v
        if tok[0] == "x":
            eat("x")
            return lambda x: x
        if tok[0] == "fn":
            fn = _FUNCS[eat("fn")[1]]
            if peek() == ("op", "("):
                eat("op", "(")
                arg = expr()
                eat("op", ")")
            else:
                arg = unary()
            return lambda x: fn(arg(x))
        if tok == ("op", "("):
            eat("op", "(")
            node = expr()
            eat("op", ")")
            return node
        if tok == ("op", "|"):
            eat("op", "|")
            node = expr()
            eat("op", "|")
            return lambda x: abs(node(x))
        raise ExprError("malformed expression")

    if not tokens:
        raise ExprError("empty expression")
    fn = expr()
    if i != len(tokens):
        raise ExprError("malformed expression")
    return fn


def sample(fn, lo: float, hi: float, n: int = 161) -> list[dict]:
    """Points of y = fn(x); non-finite or exploding values are skipped (asymptotes leave gaps)."""
    pts = []
    for k in range(n):
        x = lo + (hi - lo) * k / (n - 1)
        try:
            y = fn(x)
            if isinstance(y, complex):
                continue
            y = float(y)
        except (ValueError, ZeroDivisionError, OverflowError, TypeError):
            continue
        if math.isfinite(y) and abs(y) < 1e9:
            pts.append({"x": round(x, 6), "y": round(y, 6)})
    return pts


_EXPR_IN_TEXT = re.compile(r"(?:\by\s*=|\bf\s*\(\s*x\s*\)\s*=|\b(?:plot|graph|draw|gr[aá]fico de|plote|desenhe)\s+)"
                           r"\s*([-+*/^()|.,\w\s²³π]{1,80}?)(?=$|[?!;]|\s+(?:from|for|between|de|entre|para)\b|\.(?:\s|$))",
                           re.I)


def expressions_in(text: str) -> list[str]:
    """Function expressions written in a message ("plot y = x^2 - 1", "graph sin(x)")."""
    found = []
    for m in _EXPR_IN_TEXT.finditer(text or ""):
        cand = m.group(1).strip().rstrip(",.")
        for part in re.split(r"\s+(?:and|e)\s+|,\s*", cand)[:4]:
            part = re.sub(r"^\s*(?:y|f\s*\(\s*x\s*\))\s*=\s*", "", part.strip())
            if "x" not in part.lower() and not re.search(r"\d", part):
                continue
            try:
                compile_expr(part)
            except ExprError:
                continue
            if part not in found:
                found.append(part)
    return found


_RANGE = re.compile(r"\b(?:from|between|de|entre|x\s*(?:in|em)\s*\[?)\s*(-?\d+(?:\.\d+)?|-?pi|-?π)\s*"
                    r"(?:to|and|a|e|até|,|\.\.)\s*(-?\d+(?:\.\d+)?|-?pi|-?π)", re.I)


def range_in(text: str) -> tuple[Optional[float], Optional[float]]:
    """An x range written in a message ("from -5 to 5", "entre 0 e 2pi")."""
    m = _RANGE.search(text or "")
    if not m:
        return None, None

    def val(t):
        t = t.lower().replace("π", "pi")
        return (-math.pi if t.startswith("-") else math.pi) if t.endswith("pi") else float(t)
    lo, hi = val(m.group(1)), val(m.group(2))
    return (lo, hi) if lo < hi and hi - lo <= 1e6 else (None, None)


def function_plot(exprs: list[str], lo: Optional[float] = None, hi: Optional[float] = None,
                  pt: bool = False) -> Optional[dict]:
    groups = []
    trig = any(re.search(r"\b(sin|cos|tan|sen|tg)\b", e) for e in exprs)
    if lo is None or hi is None or not lo < hi:
        lo, hi = (-2 * math.pi, 2 * math.pi) if trig else (-10.0, 10.0)
    for e in exprs[:6]:
        try:
            pts = sample(compile_expr(e), lo, hi, 161 if len(exprs) == 1 else max(60, 200 // len(exprs)))
        except ExprError:
            continue
        if len(pts) >= 2:
            groups.append({"name": f"y = {e}"[:32], "points": pts[:200]})
    if not groups:
        return None
    title = groups[0]["name"] if len(groups) == 1 else ("Funções" if pt else "Functions")
    return {"version": 2, "kind": "plot", "chart": "xy", "title": title[:72],
            "summary": ("Passe o mouse para ler os valores." if pt else "Hover the curve to read values."),
            "x_label": "x", "y_label": "y", "groups": groups, "source": "Calculado" if pt else "Computed"}


def _nice_step(span: float, bins: int) -> float:
    raw = span / max(1, bins)
    mag = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1
    for f in (1, 2, 2.5, 5, 10):
        if f * mag >= raw:
            return f * mag
    return 10 * mag


def histogram_data(samples: list[float]) -> tuple[list[str], list[float]]:
    """Bins (labels) and counts for raw numbers; Sturges' rule with readable bin edges."""
    xs = sorted(float(v) for v in samples if isinstance(v, (int, float)) and math.isfinite(v))
    if len(xs) < 2:
        raise ValueError("a histogram needs at least two numbers")
    lo, hi = xs[0], xs[-1]
    if hi == lo:
        return [_num(lo)], [float(len(xs))]
    bins = max(3, min(20, math.ceil(math.log2(len(xs)) + 1)))
    step = _nice_step(hi - lo, bins)
    start = math.floor(lo / step) * step
    edges = [start]
    while edges[-1] <= hi:
        edges.append(edges[-1] + step)
    counts = [0.0] * (len(edges) - 1)
    for v in xs:
        k = min(len(counts) - 1, int((v - start) // step))
        counts[k] += 1
    fmt = (lambda v: f"{v:g}") if step < 1 else (lambda v: f"{v:.0f}")
    labels = [f"{fmt(edges[k])}–{fmt(edges[k + 1])}" for k in range(len(counts))]
    return labels, counts


def quartiles(samples: list[float]) -> dict:
    xs = sorted(float(v) for v in samples)
    if not xs:
        raise ValueError("no numbers")

    def q(p):
        pos = (len(xs) - 1) * p
        lo, frac = int(pos), pos - int(pos)
        return xs[lo] + (xs[min(lo + 1, len(xs) - 1)] - xs[lo]) * frac
    return {"min": xs[0], "q1": round(q(0.25), 6), "median": round(q(0.5), 6), "q3": round(q(0.75), 6), "max": xs[-1]}
