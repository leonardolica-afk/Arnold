"""Molecules for the 3D molecule scene (pure): common molecules, chemical checks and a 3D layout.

* ``MOLECULES``: about sixty common molecules (water, CO2, caffeine, glucose, the DNA bases...) written
  as SMILES and read by a small SMILES reader (``parse_smiles``: the organic subset, brackets, charges,
  branches, rings, aromatic atoms; stereo marks are ignored). These are correct by construction.
* ``from_model``: a molecule a model described as element symbols plus bonds by index. Every bond is
  checked against the elements' valence; a reply that breaks chemistry is rejected with a message the
  model can act on (one repair), and hydrogens a model left implicit are added the usual way.
* ``layout``: 3D coordinates from the bonds alone. Bonds keep covalent lengths; the electron domains
  around each atom (its bonds plus its lone pairs) repel each other on a sphere, which gives the VSEPR
  shapes (linear, bent, trigonal, tetrahedral, trigonal bipyramid, octahedral, square planar); atoms
  that are not bonded keep their distance. No coordinates ever come from a model.
"""
from __future__ import annotations

import math
import random
import re
from functools import lru_cache
from typing import Optional

from . import geo
from .templates import ELEMENTS, _PT_NAMES

SYMBOLS = [s for s, _, _ in ELEMENTS]
Z_OF = {s: i + 1 for i, s in enumerate(SYMBOLS)}

# Covalent radii (Angstrom, single bonds); others default to 1.4.
_COVALENT = {"H": 0.31, "He": 0.28, "Li": 1.28, "Be": 0.96, "B": 0.84, "C": 0.76, "N": 0.71, "O": 0.66, "F": 0.57,
             "Ne": 0.58, "Na": 1.66, "Mg": 1.41, "Al": 1.21, "Si": 1.11, "P": 1.07, "S": 1.05, "Cl": 1.02, "Ar": 1.06,
             "K": 2.03, "Ca": 1.76, "Ti": 1.60, "Cr": 1.39, "Mn": 1.39, "Fe": 1.32, "Co": 1.26, "Ni": 1.24,
             "Cu": 1.32, "Zn": 1.22, "Ga": 1.22, "Ge": 1.20, "As": 1.19, "Se": 1.20, "Br": 1.20, "Kr": 1.16,
             "Rb": 2.20, "Sr": 1.95, "Ag": 1.45, "Sn": 1.39, "Sb": 1.39, "Te": 1.38, "I": 1.39, "Xe": 1.40,
             "Cs": 2.44, "Ba": 2.15, "Pt": 1.36, "Au": 1.36, "Hg": 1.32, "Pb": 1.46, "U": 1.96}
# Van der Waals radii for keeping unbonded atoms apart (others default to 2.0).
_VDW = {"H": 1.10, "C": 1.70, "N": 1.55, "O": 1.52, "F": 1.47, "P": 1.80, "S": 1.80, "Cl": 1.75, "Br": 1.85,
        "I": 1.98, "B": 1.92, "Si": 2.10, "Na": 2.27, "K": 2.75, "Xe": 2.16}
# Valence electrons of main-group elements (lone pairs); transition metals get no lone-pair domains.
_VALENCE_E = {"H": 1, "He": 2, "Li": 1, "Be": 2, "B": 3, "C": 4, "N": 5, "O": 6, "F": 7, "Ne": 8, "Na": 1, "Mg": 2,
              "Al": 3, "Si": 4, "P": 5, "S": 6, "Cl": 7, "Ar": 8, "K": 1, "Ca": 2, "Ga": 3, "Ge": 4, "As": 5,
              "Se": 6, "Br": 7, "Kr": 8, "Rb": 1, "Sr": 2, "In": 3, "Sn": 4, "Sb": 5, "Te": 6, "I": 7, "Xe": 8,
              "Cs": 1, "Ba": 2, "Tl": 3, "Pb": 4, "Bi": 5}
# The most bonds (sum of bond orders) an element makes in a molecule a model describes (no charges given).
_MAX_BONDS = {"H": 1, "He": 0, "Ne": 0, "Ar": 0, "Li": 1, "Na": 1, "K": 1, "Rb": 1, "Cs": 1, "F": 1, "Be": 2,
              "Mg": 2, "Ca": 2, "Sr": 2, "Ba": 2, "B": 4, "C": 4, "N": 4, "O": 3, "Al": 4, "Si": 6, "P": 6, "S": 6,
              "Se": 6, "Cl": 7, "Br": 5, "I": 7, "Kr": 2, "Xe": 8}
# Usual valences, for hydrogens a model left implicit (and the SMILES organic subset).
_NORMAL_VALENCE = {"B": (3,), "C": (4,), "N": (3, 5), "O": (2,), "P": (3, 5), "S": (2, 4, 6), "F": (1,),
                   "Cl": (1,), "Br": (1,), "I": (1,), "Si": (4,), "Se": (2,)}
_BOND_FACTOR = {1: 1.0, 1.5: 0.93, 2: 0.87, 3: 0.78}
# Repulsion between electron domains around an atom: bond-bond, lone pair-bond, lone pair-lone pair. Lone
# pairs push harder (VSEPR), which closes water to about 104 degrees and ammonia to about 107.
_W_BB, _W_LB, _W_LL = 1.0, 1.2, 1.55
_LP_STEP = 0.12
_BOND_WORDS = {1: ("single", "simples"), 1.5: ("aromatic", "aromáticas"), 2: ("double", "duplas"),
               3: ("triple", "triplas")}
MAX_ATOMS = 90
MAX_MODEL_ATOMS = 60


class ChemError(ValueError):
    """The molecule breaks chemistry (the message is safe to show and to send back to the model)."""


def element_name(sym: str, pt: bool = False) -> str:
    z = Z_OF[sym]
    name = ELEMENTS[z - 1][1]
    return _PT_NAMES.get(z, name) if pt else name


# -- SMILES (a subset: enough for the table below) ---------------------------------------------------
_AROMATIC = {"b": "B", "c": "C", "n": "N", "o": "O", "p": "P", "s": "S"}
_BRACKET = re.compile(r"^(\d+)?([A-Z][a-z]?|se|as|[bcnops])(@{0,2})(?:H(\d?))?([+-]{1,2}|[+-]\d)?(?::\d+)?$")


def _bracket_atom(text: str) -> dict:
    m = _BRACKET.match(text)
    if not m:
        raise ValueError(f"bad bracket atom [{text}]")
    _, el, _, hcount, charge = m.groups()
    aromatic = el[0].islower()
    el = el.capitalize()
    if el not in Z_OF:
        raise ValueError(f"unknown element {el}")
    h = 0 if hcount is None else int(hcount or 1)      # "[nH]" one, "[NH4+]" four, "[Na+]" none
    c = 0
    if charge:
        sign = 1 if charge[0] == "+" else -1
        c = sign * (len(charge) if charge[-1] in "+-" else int(charge[1:]))
    return {"el": el, "charge": c, "aromatic": aromatic, "h": h}


def parse_smiles(text: str) -> tuple[list[dict], list[list]]:
    """Atoms ({el, charge}) and bonds ([a, b, order]) with every hydrogen explicit. Raises ValueError."""
    atoms: list[dict] = []
    bonds: list[list] = []
    prev: Optional[int] = None
    stack: list = []
    rings: dict = {}
    pending = None
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "(":
            stack.append(prev)
            i += 1
            continue
        if ch == ")":
            prev = stack.pop()
            i += 1
            continue
        if ch in "-=#:/\\":
            pending = {"-": 1, "=": 2, "#": 3, ":": 1.5, "/": 1, "\\": 1}[ch]
            i += 1
            continue
        if ch == ".":
            prev, pending = None, None
            i += 1
            continue
        if ch.isdigit() or ch == "%":
            num = int(text[i + 1:i + 3]) if ch == "%" else int(ch)
            i += 3 if ch == "%" else 1
            if num in rings:
                j, order = rings.pop(num)
                bonds.append([j, prev, pending or order])
            else:
                rings[num] = (prev, pending)
            pending = None
            continue
        if ch == "[":
            end = text.index("]", i)
            atom = _bracket_atom(text[i + 1:end])
            i = end + 1
        else:
            two = text[i:i + 2]
            if two in ("Cl", "Br"):
                atom, i = {"el": two, "charge": 0, "aromatic": False, "h": None}, i + 2
            elif ch in _AROMATIC:
                atom, i = {"el": _AROMATIC[ch], "charge": 0, "aromatic": True, "h": None}, i + 1
            elif ch in "BCNOPSFI":
                atom, i = {"el": ch, "charge": 0, "aromatic": False, "h": None}, i + 1
            else:
                raise ValueError(f"unexpected {ch!r} in SMILES")
        atoms.append(atom)
        idx = len(atoms) - 1
        if prev is not None:
            bonds.append([prev, idx, pending])
        pending = None
        prev = idx
    if rings or stack:
        raise ValueError("unclosed ring or branch")
    for b in bonds:
        if b[2] is None:
            b[2] = 1.5 if atoms[b[0]]["aromatic"] and atoms[b[1]]["aromatic"] else 1
    heavy = len(atoms)
    for k in range(heavy):
        atom = atoms[k]
        h = atom["h"] if atom["h"] is not None else _implicit_h(k, atoms, bonds)
        for _ in range(h):
            atoms.append({"el": "H", "charge": 0, "aromatic": False, "h": 0})
            bonds.append([k, len(atoms) - 1, 1])
    return [{"el": a["el"], "charge": a["charge"]} for a in atoms], bonds


def _implicit_h(k: int, atoms: list[dict], bonds: list[list]) -> int:
    atom = atoms[k]
    mine = [b for b in bonds if k in (b[0], b[1])]
    allowed = _NORMAL_VALENCE.get(atom["el"])
    if not allowed:
        return 0
    if atom["aromatic"]:
        aromatic = [b for b in mine if b[2] == 1.5]
        other = sum(b[2] for b in mine if b[2] != 1.5)
        used = len(aromatic) + other
        has_double = any(b[2] == 2 for b in mine)
        # an aromatic C (or a pyridine-like N) also takes part in one pi bond of the ring
        if not has_double and (atom["el"] == "C" or (atom["el"] in ("N", "P") and len(mine) == 2)):
            used += 1
    else:
        used = sum(b[2] for b in mine)
    for v in allowed:
        if v >= used:
            return int(round(v - used))
    return 0


# -- the table -----------------------------------------------------------------------------------
# key: (English name, Portuguese name, formula, SMILES, note EN, note PT); aliases are matched folded.
MOLECULES: dict[str, tuple] = {
    "water": ("Water", "Água", "H2O", "O", "Bent: the H-O-H angle is about 104.5°, squeezed by oxygen's two lone "
              "pairs.", "Angular: o ângulo H-O-H é de cerca de 104,5°, comprimido pelos dois pares livres do oxigênio."),
    "carbon_dioxide": ("Carbon dioxide", "Dióxido de carbono", "CO2", "O=C=O", "Linear: two C=O double bonds at "
                       "180°.", "Linear: duas ligações duplas C=O a 180°."),
    "methane": ("Methane", "Metano", "CH4", "C", "Tetrahedral: H-C-H angles of 109.5°.",
                "Tetraédrica: ângulos H-C-H de 109,5°."),
    "ammonia": ("Ammonia", "Amônia", "NH3", "N", "Trigonal pyramid: a lone pair above three N-H bonds (about 107°).",
                "Pirâmide trigonal: um par livre acima de três ligações N-H (cerca de 107°)."),
    "oxygen": ("Oxygen (O2)", "Oxigênio (O2)", "O2", "O=O", "Two oxygen atoms joined by a double bond.",
               "Dois átomos de oxigênio unidos por uma ligação dupla."),
    "nitrogen": ("Nitrogen (N2)", "Nitrogênio (N2)", "N2", "N#N", "A triple bond, one of the strongest in chemistry.",
                 "Uma ligação tripla, uma das mais fortes da química."),
    "hydrogen": ("Hydrogen (H2)", "Hidrogênio (H2)", "H2", "[H][H]", "The simplest molecule: two protons sharing "
                 "two electrons.", "A molécula mais simples: dois prótons compartilhando dois elétrons."),
    "ozone": ("Ozone", "Ozônio", "O3", "[O-][O+]=O", "Bent (about 117°); its two bonds are between single and "
              "double.", "Angular (cerca de 117°); as duas ligações ficam entre simples e dupla."),
    "hydrogen_peroxide": ("Hydrogen peroxide", "Peróxido de hidrogênio", "H2O2", "OO", "An O-O single bond with a "
                          "hydrogen on each oxygen, twisted out of plane.",
                          "Uma ligação simples O-O com um hidrogênio em cada oxigênio, torcida fora do plano."),
    "ethanol": ("Ethanol", "Etanol", "C2H6O", "CCO", "The alcohol in drinks: an OH group on a two-carbon chain.",
                "O álcool das bebidas: um grupo OH numa cadeia de dois carbonos."),
    "methanol": ("Methanol", "Metanol", "CH4O", "CO", "The simplest alcohol.", "O álcool mais simples."),
    "isopropanol": ("Isopropyl alcohol", "Álcool isopropílico", "C3H8O", "CC(C)O", "Rubbing alcohol: the OH group "
                    "sits on the middle carbon.", "Álcool de limpeza: o grupo OH fica no carbono do meio."),
    "benzene": ("Benzene", "Benzeno", "C6H6", "c1ccccc1", "A flat hexagon: six pi electrons are shared around the "
                "ring.", "Um hexágono plano: seis elétrons pi compartilhados ao redor do anel."),
    "toluene": ("Toluene", "Tolueno", "C7H8", "Cc1ccccc1", "A benzene ring with one methyl group.",
                "Um anel de benzeno com um grupo metila."),
    "phenol": ("Phenol", "Fenol", "C6H6O", "Oc1ccccc1", "A benzene ring with an OH group.",
               "Um anel de benzeno com um grupo OH."),
    "naphthalene": ("Naphthalene", "Naftaleno", "C10H8", "c1ccc2ccccc2c1", "Two fused benzene rings (mothballs).",
                    "Dois anéis de benzeno fundidos (naftalina)."),
    "cyclohexane": ("Cyclohexane", "Ciclo-hexano", "C6H12", "C1CCCCC1", "A ring of six carbons that puckers into a "
                    "chair.", "Um anel de seis carbonos que se dobra em forma de cadeira."),
    "glucose": ("Glucose", "Glicose", "C6H12O6", "OCC1OC(O)C(O)C(O)C1O", "The six-membered ring most glucose forms "
                "in water.", "O anel de seis membros que a glicose forma na água."),
    "caffeine": ("Caffeine", "Cafeína", "C8H10N4O2", "Cn1cnc2c1c(=O)n(C)c(=O)n2C", "Two fused rings with three methyl "
                 "groups; it blocks adenosine receptors.", "Dois anéis fundidos com três grupos metila; bloqueia os "
                 "receptores de adenosina."),
    "aspirin": ("Aspirin", "Aspirina", "C9H8O4", "CC(=O)Oc1ccccc1C(=O)O", "Acetylsalicylic acid: a benzene ring with "
                "an acid and an ester group.", "Ácido acetilsalicílico: um anel de benzeno com um ácido e um éster."),
    "paracetamol": ("Paracetamol", "Paracetamol", "C8H9NO2", "CC(=O)Nc1ccc(O)cc1", "Acetaminophen: an amide and an "
                    "OH on opposite sides of a benzene ring.", "Uma amida e um OH em lados opostos de um anel de "
                    "benzeno."),
    "ibuprofen": ("Ibuprofen", "Ibuprofeno", "C13H18O2", "CC(C)Cc1ccc(cc1)C(C)C(=O)O", "A benzene ring between an "
                  "isobutyl group and a propionic acid.", "Um anel de benzeno entre um grupo isobutila e um ácido "
                  "propiônico."),
    "ethylene": ("Ethylene", "Etileno", "C2H4", "C=C", "Flat: the C=C double bond keeps all six atoms in one plane.",
                 "Plana: a ligação dupla C=C mantém os seis átomos num plano."),
    "acetylene": ("Acetylene", "Acetileno", "C2H2", "C#C", "Linear: a triple bond between the carbons.",
                  "Linear: uma ligação tripla entre os carbonos."),
    "ethane": ("Ethane", "Etano", "C2H6", "CC", "Two tetrahedral carbons joined by a single bond.",
               "Dois carbonos tetraédricos unidos por uma ligação simples."),
    "propane": ("Propane", "Propano", "C3H8", "CCC", "A three-carbon chain (cooking gas).",
                "Uma cadeia de três carbonos (gás de cozinha)."),
    "butane": ("Butane", "Butano", "C4H10", "CCCC", "A four-carbon chain (lighter fuel).",
               "Uma cadeia de quatro carbonos (gás de isqueiro)."),
    "acetic_acid": ("Acetic acid", "Ácido acético", "C2H4O2", "CC(=O)O", "The acid in vinegar: a carboxyl group "
                    "(COOH).", "O ácido do vinagre: um grupo carboxila (COOH)."),
    "acetone": ("Acetone", "Acetona", "C3H6O", "CC(=O)C", "A carbonyl (C=O) between two methyl groups.",
                "Uma carbonila (C=O) entre dois grupos metila."),
    "formaldehyde": ("Formaldehyde", "Formaldeído", "CH2O", "C=O", "Flat: a carbonyl with two hydrogens.",
                     "Plana: uma carbonila com dois hidrogênios."),
    "sulfuric_acid": ("Sulfuric acid", "Ácido sulfúrico", "H2SO4", "OS(=O)(=O)O", "Sulfur at the centre of a "
                      "tetrahedron of four oxygens.", "Enxofre no centro de um tetraedro de quatro oxigênios."),
    "nitric_acid": ("Nitric acid", "Ácido nítrico", "HNO3", "O[N+](=O)[O-]", "Flat: nitrogen with three oxygens "
                    "around it.", "Plana: nitrogênio com três oxigênios ao redor."),
    "hydrogen_chloride": ("Hydrogen chloride", "Cloreto de hidrogênio", "HCl", "Cl", "One polar H-Cl bond; in water "
                          "it is hydrochloric acid.", "Uma ligação polar H-Cl; na água é o ácido clorídrico."),
    "sodium_chloride": ("Sodium chloride", "Cloreto de sódio", "NaCl", "[Na+].[Cl-]", "Table salt: an ionic pair "
                        "(in a crystal each Na+ is surrounded by six Cl-).", "Sal de cozinha: um par iônico (no "
                        "cristal cada Na+ fica cercado por seis Cl-)."),
    "sulfur_dioxide": ("Sulfur dioxide", "Dióxido de enxofre", "SO2", "O=S=O", "Bent (about 119°): sulfur keeps one "
                       "lone pair.", "Angular (cerca de 119°): o enxofre mantém um par livre."),
    "hydrogen_sulfide": ("Hydrogen sulfide", "Sulfeto de hidrogênio", "H2S", "S", "Bent like water; it smells of "
                         "rotten eggs.", "Angular como a água; tem cheiro de ovo podre."),
    "sulfur_hexafluoride": ("Sulfur hexafluoride", "Hexafluoreto de enxofre", "SF6", "FS(F)(F)(F)(F)F",
                            "Octahedral: six fluorines at 90° to each other.",
                            "Octaédrica: seis flúores a 90° entre si."),
    "phosphorus_pentachloride": ("Phosphorus pentachloride", "Pentacloreto de fósforo", "PCl5", "ClP(Cl)(Cl)(Cl)Cl",
                                 "Trigonal bipyramid: three chlorines around the middle, two on the axis.",
                                 "Bipirâmide trigonal: três cloros no meio e dois no eixo."),
    "xenon_tetrafluoride": ("Xenon tetrafluoride", "Tetrafluoreto de xenônio", "XeF4", "F[Xe](F)(F)F",
                            "Square planar: two lone pairs sit above and below the plane.",
                            "Quadrado planar: dois pares livres ficam acima e abaixo do plano."),
    "boron_trifluoride": ("Boron trifluoride", "Trifluoreto de boro", "BF3", "FB(F)F", "Trigonal planar: three "
                          "fluorines at 120°.", "Trigonal plana: três flúores a 120°."),
    "urea": ("Urea", "Ureia", "CH4N2O", "NC(=O)N", "A carbonyl with two amine groups; how the body removes "
             "nitrogen.", "Uma carbonila com dois grupos amina; como o corpo elimina nitrogênio."),
    "glycine": ("Glycine", "Glicina", "C2H5NO2", "NCC(=O)O", "The simplest amino acid.",
                "O aminoácido mais simples."),
    "alanine": ("Alanine", "Alanina", "C3H7NO2", "CC(N)C(=O)O", "An amino acid with a methyl side chain.",
                "Um aminoácido com uma cadeia lateral metila."),
    "adenine": ("Adenine", "Adenina", "C5H5N5", "Nc1ncnc2[nH]cnc12", "A purine base of DNA and RNA; pairs with "
                "thymine (or uracil).", "Uma base púrica do DNA e do RNA; pareia com a timina (ou uracila)."),
    "guanine": ("Guanine", "Guanina", "C5H5N5O", "Nc1nc2[nH]cnc2c(=O)[nH]1", "A purine base of DNA and RNA; pairs "
                "with cytosine.", "Uma base púrica do DNA e do RNA; pareia com a citosina."),
    "cytosine": ("Cytosine", "Citosina", "C4H5N3O", "Nc1cc[nH]c(=O)n1", "A pyrimidine base; pairs with guanine.",
                 "Uma base pirimídica; pareia com a guanina."),
    "thymine": ("Thymine", "Timina", "C5H6N2O2", "Cc1c[nH]c(=O)[nH]c1=O", "A pyrimidine base of DNA; pairs with "
                "adenine.", "Uma base pirimídica do DNA; pareia com a adenina."),
    "uracil": ("Uracil", "Uracila", "C4H4N2O2", "O=c1cc[nH]c(=O)[nH]1", "The RNA base that replaces thymine.",
               "A base do RNA que substitui a timina."),
    "dopamine": ("Dopamine", "Dopamina", "C8H11NO2", "NCCc1ccc(O)c(O)c1", "A neurotransmitter: a catechol ring with "
                 "an amine chain.", "Um neurotransmissor: um anel catecol com uma cadeia amina."),
    "serotonin": ("Serotonin", "Serotonina", "C10H12N2O", "NCCc1c[nH]c2ccc(O)cc12", "A neurotransmitter built on an "
                  "indole ring.", "Um neurotransmissor construído sobre um anel indol."),
    "adrenaline": ("Adrenaline", "Adrenalina", "C9H13NO3", "CNCC(O)c1ccc(O)c(O)c1", "Epinephrine, the fight-or-flight "
                   "hormone.", "Epinefrina, o hormônio de luta ou fuga."),
    "melatonin": ("Melatonin", "Melatonina", "C13H16N2O2", "CC(=O)NCCc1c[nH]c2ccc(OC)cc12", "The sleep hormone, made "
                  "from serotonin.", "O hormônio do sono, feito a partir da serotonina."),
    "nicotine": ("Nicotine", "Nicotina", "C10H14N2", "CN1CCCC1c1cccnc1", "A pyridine ring joined to a "
                 "pyrrolidine ring.", "Um anel piridina ligado a um anel pirrolidina."),
    "capsaicin": ("Capsaicin", "Capsaicina", "C18H27NO3", "COc1cc(CNC(=O)CCCCC=CC(C)C)ccc1O", "What makes chili "
                  "peppers hot: it triggers the heat receptor TRPV1.", "O que faz a pimenta arder: ativa o receptor "
                  "de calor TRPV1."),
    "vitamin_c": ("Vitamin C", "Vitamina C", "C6H8O6", "OCC(O)C1OC(=O)C(O)=C1O", "Ascorbic acid: a five-membered "
                  "ring with an ene-diol.", "Ácido ascórbico: um anel de cinco membros com um enodiol."),
    "lactic_acid": ("Lactic acid", "Ácido lático", "C3H6O3", "CC(O)C(=O)O", "Made by muscles without enough "
                    "oxygen, and in yoghurt.", "Produzido pelos músculos sem oxigênio suficiente, e no iogurte."),
    "citric_acid": ("Citric acid", "Ácido cítrico", "C6H8O7", "OC(=O)CC(O)(CC(=O)O)C(=O)O", "Three acid groups; the "
                    "sour taste of lemons.", "Três grupos ácidos; o azedo do limão."),
    "chloroform": ("Chloroform", "Clorofórmio", "CHCl3", "ClC(Cl)Cl", "Tetrahedral: one hydrogen and three "
                   "chlorines on a carbon.", "Tetraédrica: um hidrogênio e três cloros num carbono."),
    "carbon_monoxide": ("Carbon monoxide", "Monóxido de carbono", "CO", "[C-]#[O+]", "A triple bond between carbon "
                        "and oxygen; it binds haemoglobin.", "Uma ligação tripla entre carbono e oxigênio; liga-se à "
                        "hemoglobina."),
    "nitrous_oxide": ("Nitrous oxide", "Óxido nitroso", "N2O", "[N-]=[N+]=O", "Linear N-N-O (laughing gas).",
                      "Linear N-N-O (gás hilariante)."),
    "hydrogen_cyanide": ("Hydrogen cyanide", "Cianeto de hidrogênio", "HCN", "C#N", "Linear: H-C triple-bonded to "
                         "N.", "Linear: H-C com ligação tripla ao N."),
    "hydronium": ("Hydronium", "Hidrônio", "H3O+", "[OH3+]", "A water molecule that took a proton: a flat "
                  "pyramid.", "Uma molécula de água que recebeu um próton: uma pirâmide achatada."),
}
_ALIASES = {
    "water": ["water", "agua", "h2o"], "carbon_dioxide": ["carbon dioxide", "dioxido de carbono", "gas carbonico",
                                                          "co2"],
    "methane": ["methane", "metano", "ch4"], "ammonia": ["ammonia", "amonia", "nh3"],
    "oxygen": ["o2", "dioxygen", "oxygen gas", "oxygen molecule", "molecule of oxygen", "molecula de oxigenio",
               "gas oxigenio"],
    "nitrogen": ["n2", "dinitrogen", "nitrogen gas", "nitrogen molecule", "molecule of nitrogen",
                 "molecula de nitrogenio"],
    "hydrogen": ["h2", "dihydrogen", "hydrogen gas", "hydrogen molecule", "molecule of hydrogen",
                 "molecula de hidrogenio"],
    "ozone": ["ozone", "ozonio", "o3"], "hydrogen_peroxide": ["hydrogen peroxide", "peroxido de hidrogenio",
                                                              "agua oxigenada", "h2o2"],
    "ethanol": ["ethanol", "etanol", "ethyl alcohol", "alcool etilico", "c2h5oh"],
    "methanol": ["methanol", "metanol", "methyl alcohol", "alcool metilico", "ch3oh"],
    "isopropanol": ["isopropyl alcohol", "isopropanol", "rubbing alcohol", "alcool isopropilico"],
    "benzene": ["benzene", "benzeno", "c6h6"], "toluene": ["toluene", "tolueno"], "phenol": ["phenol", "fenol"],
    "naphthalene": ["naphthalene", "naftaleno"], "cyclohexane": ["cyclohexane", "ciclohexano", "ciclo-hexano"],
    "glucose": ["glucose", "glicose", "dextrose", "c6h12o6"], "caffeine": ["caffeine", "cafeina"],
    "aspirin": ["aspirin", "aspirina", "acetylsalicylic acid", "acido acetilsalicilico"],
    "paracetamol": ["paracetamol", "acetaminophen"], "ibuprofen": ["ibuprofen", "ibuprofeno"],
    "ethylene": ["ethylene", "ethene", "etileno", "eteno", "c2h4"], "acetylene": ["acetylene", "ethyne", "acetileno",
                                                                                  "etino", "c2h2"],
    "ethane": ["ethane", "etano", "c2h6"], "propane": ["propane", "propano", "c3h8"],
    "butane": ["butane", "butano", "c4h10"], "acetic_acid": ["acetic acid", "acido acetico", "ch3cooh"],
    "acetone": ["acetone", "acetona", "propanone"], "formaldehyde": ["formaldehyde", "formaldeido", "methanal"],
    "sulfuric_acid": ["sulfuric acid", "sulphuric acid", "acido sulfurico", "h2so4"],
    "nitric_acid": ["nitric acid", "acido nitrico", "hno3"],
    "hydrogen_chloride": ["hydrogen chloride", "hydrochloric acid", "cloreto de hidrogenio", "acido cloridrico",
                          "hcl"],
    "sodium_chloride": ["sodium chloride", "cloreto de sodio", "table salt", "sal de cozinha", "nacl"],
    "sulfur_dioxide": ["sulfur dioxide", "sulphur dioxide", "dioxido de enxofre", "so2"],
    "hydrogen_sulfide": ["hydrogen sulfide", "hydrogen sulphide", "sulfeto de hidrogenio", "gas sulfidrico", "h2s"],
    "sulfur_hexafluoride": ["sulfur hexafluoride", "sulphur hexafluoride", "hexafluoreto de enxofre", "sf6"],
    "phosphorus_pentachloride": ["phosphorus pentachloride", "pentacloreto de fosforo", "pcl5"],
    "xenon_tetrafluoride": ["xenon tetrafluoride", "tetrafluoreto de xenonio", "xef4"],
    "boron_trifluoride": ["boron trifluoride", "trifluoreto de boro", "bf3"], "urea": ["urea", "ureia", "carbamide"],
    "glycine": ["glycine", "glicina"], "alanine": ["alanine", "alanina"], "adenine": ["adenine", "adenina"],
    "guanine": ["guanine", "guanina"], "cytosine": ["cytosine", "citosina"], "thymine": ["thymine", "timina"],
    "uracil": ["uracil", "uracila"], "dopamine": ["dopamine", "dopamina"], "serotonin": ["serotonin", "serotonina"],
    "adrenaline": ["adrenaline", "epinephrine", "adrenalina", "epinefrina"], "melatonin": ["melatonin", "melatonina"],
    "nicotine": ["nicotine", "nicotina"], "capsaicin": ["capsaicin", "capsaicina"],
    "vitamin_c": ["vitamin c", "vitamina c", "ascorbic acid", "acido ascorbico"],
    "lactic_acid": ["lactic acid", "acido latico", "acido lactico"],
    "citric_acid": ["citric acid", "acido citrico"], "chloroform": ["chloroform", "cloroformio", "chcl3"],
    "carbon_monoxide": ["carbon monoxide", "monoxido de carbono"],
    "nitrous_oxide": ["nitrous oxide", "laughing gas", "oxido nitroso", "gas hilariante", "n2o"],
    "hydrogen_cyanide": ["hydrogen cyanide", "cianeto de hidrogenio", "acido cianidrico", "hcn"],
    "hydronium": ["hydronium", "hidronio", "h3o+", "h3o"],
}
_ALIAS_INDEX = sorted(((a, k) for k, names in _ALIASES.items() for a in names), key=lambda p: -len(p[0]))
_ALIAS_RE = re.compile(r"(?<![a-z0-9])(" + "|".join(re.escape(a) for a, _ in _ALIAS_INDEX) + r")(?![a-z0-9])")
_ALIAS_MAP = dict(_ALIAS_INDEX)
FORMULA_ALIASES = {a for a, _ in _ALIAS_INDEX if re.fullmatch(r"(?:[a-z]{1,2}\d*)+\+?", a)
                   and (any(ch.isdigit() for ch in a) or a in ("hcl", "hcn", "nacl"))}


def molecule_in(text: str) -> Optional[str]:
    """The table molecule a message names ("a water molecule", "estrutura da cafeína", "H2O"), or None."""
    m = _ALIAS_RE.search(geo._fold(text or ""))
    return _ALIAS_MAP[m.group(1)] if m else None


_COMMON = {"water", "agua", "table salt", "sal de cozinha", "oxygen gas", "hydrogen gas", "nitrogen gas", "ozone",
           "ozonio", "vinegar"}


def common_name(text: str) -> bool:
    """Is the molecule named by an everyday word ("water") that needs a structure word to mean the molecule?"""
    m = _ALIAS_RE.search(geo._fold(text or ""))
    return bool(m and m.group(1) in _COMMON)


def named_by_formula(text: str) -> bool:
    """Did the message name the molecule by a chemical formula ("H2O", "CO2")?"""
    m = _ALIAS_RE.search(geo._fold(text or ""))
    return bool(m and m.group(1) in FORMULA_ALIASES)


# -- checks for a model's molecule ---------------------------------------------------------------
def check_valence(atoms: list[dict], bonds: list[list], pt: bool = False) -> None:
    """Raise ChemError when an atom makes more bonds than its element can (indexes as the model gave them)."""
    used = [0.0] * len(atoms)
    for a, b, order in bonds:
        used[a] += order
        used[b] += order
    for i, atom in enumerate(atoms):
        limit = _MAX_BONDS.get(atom["el"], 8) + max(0, atom.get("charge", 0))
        if used[i] > limit + 1e-9:
            name = element_name(atom["el"]).lower()
            raise ChemError(f"Atom {i} ({atom['el']}) has {used[i]:g} bonds, but {name} makes at most {limit}. "
                            "Fix the bonds (indexes start at 0).")


def from_model(name: str, atoms_in: list, bonds_in: list, formula: str = "") -> tuple[list[dict], list[list]]:
    """Atoms and bonds a model described, checked (raises ChemError). Implicit hydrogens are added when the
    model listed none at all (a skeletal formula); a stated formula that the atoms contradict is an error."""
    atoms: list[dict] = []
    for k, raw in enumerate(atoms_in[:MAX_MODEL_ATOMS + 1]):
        sym = raw.get("el") or raw.get("element") or raw.get("symbol") if isinstance(raw, dict) else raw
        sym = str(sym or "").strip()
        sym = sym[:1].upper() + sym[1:2].lower() if sym else ""
        if sym not in Z_OF:
            raise ChemError(f"Atom {k} is {str(raw)[:12]!r}: use element symbols such as C, H, O, N.")
        atoms.append({"el": sym, "charge": 0})
    if not atoms:
        raise ChemError("The molecule needs its atoms (element symbols, hydrogens included).")
    if len(atoms) > MAX_MODEL_ATOMS:
        raise ChemError(f"At most {MAX_MODEL_ATOMS} atoms can be drawn.")
    bonds: list[list] = []
    seen = set()
    for raw in bonds_in[:200]:
        if isinstance(raw, dict):
            a, b, order = raw.get("a", raw.get("from")), raw.get("b", raw.get("to")), raw.get("order", 1)
        elif isinstance(raw, (list, tuple)) and len(raw) >= 2:
            a, b, order = raw[0], raw[1], raw[2] if len(raw) > 2 else 1
        else:
            continue
        try:
            a, b, order = int(a), int(b), float(order)
        except (TypeError, ValueError):
            raise ChemError("Each bond needs two atom indexes and an order (1, 2 or 3).") from None
        if not (0 <= a < len(atoms) and 0 <= b < len(atoms)):
            raise ChemError(f"Bond {a}-{b} points to an atom that does not exist (indexes 0 to {len(atoms) - 1}).")
        if a == b:
            raise ChemError(f"Atom {a} cannot bond to itself.")
        if order not in (1, 2, 3, 1.5):
            order = min((1, 2, 3), key=lambda o: abs(o - order))
        key = (min(a, b), max(a, b))
        if key in seen:
            continue
        seen.add(key)
        bonds.append([a, b, order if order != int(order) else int(order)])
    if len(atoms) > 1 and not bonds:
        raise ChemError("The molecule needs its bonds (pairs of atom indexes).")
    bonded = {x for a, b, _ in bonds for x in (a, b)}
    for k, atom in enumerate(atoms):
        if len(atoms) > 1 and k not in bonded and _VALENCE_E.get(atom["el"], 1) >= 3:
            raise ChemError(f"Atom {k} ({atom['el']}) is not bonded to anything. Add its bonds.")
    wanted = formula_counts(formula)
    if not any(a["el"] == "H" for a in atoms) and any(a["el"] == "C" for a in atoms):
        _add_hydrogens(atoms, bonds)
    check_valence(atoms, bonds)
    have = counts(atoms)
    if wanted and wanted != have and len(atoms) <= MAX_MODEL_ATOMS:
        raise ChemError(f"The atoms make {hill(have)}, not {formula}. List every atom of {name or 'the molecule'}.")
    if len(atoms) > MAX_MODEL_ATOMS:
        raise ChemError(f"At most {MAX_MODEL_ATOMS} atoms can be drawn.")
    return atoms, bonds


def _add_hydrogens(atoms: list[dict], bonds: list[list]) -> None:
    heavy = len(atoms)
    for k in range(heavy):
        allowed = _NORMAL_VALENCE.get(atoms[k]["el"])
        if not allowed:
            continue
        used = sum(o for a, b, o in bonds if k in (a, b))
        for v in allowed:
            if v >= used:
                for _ in range(int(round(v - used))):
                    atoms.append({"el": "H", "charge": 0})
                    bonds.append([k, len(atoms) - 1, 1])
                break


def counts(atoms: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for a in atoms:
        out[a["el"]] = out.get(a["el"], 0) + 1
    return out


def formula_counts(formula: str) -> dict[str, int]:
    """{"C": 8, "H": 10, ...} from a plain formula ("C8H10N4O2"); {} when it cannot be read."""
    text = re.sub(r"[\s·•]+|[+-]$", "", str(formula or ""))
    text = text.translate(str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789"))
    if not text or not re.fullmatch(r"(?:[A-Z][a-z]?\d*)+", text):
        return {}
    out: dict[str, int] = {}
    for sym, n in re.findall(r"([A-Z][a-z]?)(\d*)", text):
        if sym not in Z_OF:
            return {}
        out[sym] = out.get(sym, 0) + int(n or 1)
    return out


def hill(c: dict[str, int]) -> str:
    """Hill-order formula: C, then H, then the rest alphabetically (alphabetical without carbon)."""
    keys = (["C", "H"] + sorted(k for k in c if k not in ("C", "H"))) if "C" in c else sorted(c)
    return "".join(f"{k}{c[k] if c[k] > 1 else ''}" for k in keys if k in c)


def pretty(formula: str) -> str:
    """H2O -> H₂O (for titles)."""
    return re.sub(r"(?<=[A-Za-z)])(\d+)", lambda m: m.group(1).translate(str.maketrans("0123456789",
                                                                                         "₀₁₂₃₄₅₆₇₈₉")), formula)


# -- 3D layout -----------------------------------------------------------------------------------
def _lone_pairs(k: int, atom: dict, orders: list[float], degree: int, aromatic: bool) -> int:
    ve = _VALENCE_E.get(atom["el"])
    if ve is None or atom["el"] == "H" or degree < 2:
        return 0                                   # metals, hydrogen, and ends of chains (no angle to shape)
    free = ve - sum(orders) - atom.get("charge", 0)
    pairs = max(0, int(free // 2))
    if aromatic:
        pairs = min(pairs, 1 if degree == 2 else 0)   # a ring N's lone pair in the pi system is not a domain
    return max(0, min(pairs, 6 - degree))


def _norm(v):
    n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1e-9
    return [v[0] / n, v[1] / n, v[2] / n]


def layout(atoms: list[dict], bonds: list[list], seed: int = 11) -> list[list[float]]:
    """3D coordinates (Angstrom) for the atoms; deterministic for the same molecule."""
    best, best_e = None, math.inf
    for attempt in range(4):
        pos = _relax(atoms, bonds, seed + attempt * 101)
        e = _strain(atoms, bonds, pos)
        if e < best_e:
            best, best_e = pos, e
        if e < 0.002 * max(1, len(bonds)):
            break
    _flatten_double_bonds(atoms, bonds, best)
    _orient(best, [k for k, a in enumerate(atoms) if a["el"] != "H"])
    return [[round(c, 3) for c in p] for p in best]


def _graph(atoms, bonds):
    n = len(atoms)
    nbr: list[list[int]] = [[] for _ in range(n)]
    orders: list[list[float]] = [[] for _ in range(n)]
    for a, b, o in bonds:
        nbr[a].append(b)
        nbr[b].append(a)
        orders[a].append(o)
        orders[b].append(o)
    return nbr, orders


def _target(atoms, a, b, o):
    return (_COVALENT.get(atoms[a]["el"], 1.4) + _COVALENT.get(atoms[b]["el"], 1.4)) * _BOND_FACTOR.get(o, 1.0)


def _relax(atoms, bonds, seed):
    n = len(atoms)
    rnd = random.Random(seed)
    nbr, orders = _graph(atoms, bonds)
    aromatic = [any(o == 1.5 for o in orders[k]) for k in range(n)]
    lps = [_lone_pairs(k, atoms[k], orders[k], len(nbr[k]), aromatic[k]) for k in range(n)]
    for k in range(n):
        # an amide N (N-C=O) is flat: its lone pair is shared with the carbonyl
        if atoms[k]["el"] == "N" and len(nbr[k]) == 3 and lps[k] == 1 and not aromatic[k] and any(
                atoms[j]["el"] == "C" and any(o == 2 and atoms[x]["el"] in ("O", "S", "N")
                                              for x, o in zip(nbr[j], orders[j]) if x != k) for j in nbr[k]):
            lps[k] = 0
    # three bonds and no lone pair (sp2 carbon, BF3, a nitro N, an amide N): the atom lies in its neighbours' plane
    planar = [k for k in range(n) if len(nbr[k]) == 3 and lps[k] == 0 and atoms[k]["el"] in _VALENCE_E]
    groups = _flat_groups(planar, nbr)
    planes: list = [None] * len(groups)
    lp_dirs = [[_norm([rnd.uniform(-1, 1) for _ in range(3)]) for _ in range(lps[k])] for k in range(n)]
    targets = [(a, b, _target(atoms, a, b, o)) for a, b, o in bonds]
    spread = 1.3 * max(1.0, n ** (1 / 3))
    pos = [[rnd.uniform(-spread, spread) for _ in range(3)] for _ in range(n)]
    excluded = set()
    for k in range(n):
        for i in nbr[k]:
            excluded.add((min(i, k), max(i, k)))
            for j in nbr[k]:
                if i < j:
                    excluded.add((i, j))
    vdw = [_VDW.get(a["el"], 2.0) for a in atoms]
    comp = _components(n, nbr)
    centers = [k for k in range(n) if len(nbr[k]) + lps[k] >= 2 and len(nbr[k]) >= 1]
    w_bb, w_lb, w_ll = _W_BB, _W_LB, _W_LL
    iterations = 700 if n <= 40 else 500
    pairs: list = []
    for it in range(iterations):
        cap = 0.35 if it < iterations * 0.3 else (0.15 if it < iterations * 0.7 else 0.05)
        disp = [[0.0, 0.0, 0.0] for _ in range(n)]
        # bonds: springs to the covalent length
        for a, b, length in targets:
            pa, pb = pos[a], pos[b]
            d = [pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2]]
            r = math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]) or 1e-6
            f = 0.5 * (r - length) / r
            for c in range(3):
                disp[a][c] += f * d[c]
                disp[b][c] -= f * d[c]
        # electron domains around each atom repel on a sphere (VSEPR)
        for k in centers:
            pk = pos[k]
            doms = []
            for j in nbr[k]:
                v = [pos[j][0] - pk[0], pos[j][1] - pk[1], pos[j][2] - pk[2]]
                length = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1e-6
                doms.append((0, j, [v[0] / length, v[1] / length, v[2] / length], length))
            for li, u in enumerate(lp_dirs[k]):
                doms.append((1, li, u, 1.0))
            if len(doms) < 2:
                continue
            force = [[0.0, 0.0, 0.0] for _ in doms]
            for p in range(len(doms)):
                up = doms[p][2]
                for q in range(p + 1, len(doms)):
                    uq = doms[q][2]
                    w = w_ll if doms[p][0] + doms[q][0] == 2 else (w_lb if doms[p][0] + doms[q][0] == 1 else w_bb)
                    dx, dy, dz = up[0] - uq[0], up[1] - uq[1], up[2] - uq[2]
                    dist = math.sqrt(dx * dx + dy * dy + dz * dz) + 1e-3
                    s = w / (dist * dist * dist)
                    force[p][0] += s * dx
                    force[p][1] += s * dy
                    force[p][2] += s * dz
                    force[q][0] -= s * dx
                    force[q][1] -= s * dy
                    force[q][2] -= s * dz
            for p, (is_lp, idx, u, length) in enumerate(doms):
                f = force[p]
                dot = f[0] * u[0] + f[1] * u[1] + f[2] * u[2]
                t = [f[0] - dot * u[0], f[1] - dot * u[1], f[2] - dot * u[2]]
                if is_lp:
                    lp_dirs[k][idx] = _norm([u[0] + _LP_STEP * t[0], u[1] + _LP_STEP * t[1], u[2] + _LP_STEP * t[2]])
                else:
                    step = 0.06 * length
                    for c in range(3):
                        disp[idx][c] += step * t[c]
                        disp[k][c] -= 0.3 * step * t[c]
        for k in planar:
            i, j, m = nbr[k]
            pi, pj, pm, pk = pos[i], pos[j], pos[m], pos[k]
            u = [pj[0] - pi[0], pj[1] - pi[1], pj[2] - pi[2]]
            v = [pm[0] - pi[0], pm[1] - pi[1], pm[2] - pi[2]]
            nx, ny, nz = u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]
            ln = math.sqrt(nx * nx + ny * ny + nz * nz)
            if ln < 1e-6:
                continue
            nx, ny, nz = nx / ln, ny / ln, nz / ln
            h = (pk[0] - pi[0]) * nx + (pk[1] - pi[1]) * ny + (pk[2] - pi[2]) * nz
            disp[k][0] -= 0.5 * h * nx
            disp[k][1] -= 0.5 * h * ny
            disp[k][2] -= 0.5 * h * nz
            for x in (i, j, m):
                disp[x][0] += h * nx / 6
                disp[x][1] += h * ny / 6
                disp[x][2] += h * nz / 6
        # conjugation: bonded flat atoms and their neighbours share one plane (aromatic rings, C=C, amides).
        # Only once the rings have untangled in 3D: flattened too early, a ring can lock in a figure eight.
        flat_k = 0.0 if it < iterations * 0.35 else min(0.3, 0.3 * (it - iterations * 0.35) / (iterations * 0.2))
        for g, group in enumerate(groups if flat_k else ()):
            if it % 5 == 0 or planes[g] is None:
                planes[g] = _plane([pos[k] for k in group])
            (cx, cy, cz), (nx, ny, nz) = planes[g]
            for k in group:
                pk = pos[k]
                h = (pk[0] - cx) * nx + (pk[1] - cy) * ny + (pk[2] - cz) * nz
                disp[k][0] -= flat_k * h * nx
                disp[k][1] -= flat_k * h * ny
                disp[k][2] -= flat_k * h * nz
        # atoms that are not bonded (nor share a neighbour) keep their distance
        if it % 10 == 0:
            pairs = []
            for i in range(n):
                pi = pos[i]
                for j in range(i + 1, n):
                    if (i, j) in excluded:
                        continue
                    pj = pos[j]
                    lim = 0.8 * (vdw[i] + vdw[j]) + 1.2
                    dx, dy, dz = pj[0] - pi[0], pj[1] - pi[1], pj[2] - pi[2]
                    if dx * dx + dy * dy + dz * dz < lim * lim or comp[i] != comp[j]:
                        pairs.append((i, j, 0.8 * (vdw[i] + vdw[j]) if comp[i] == comp[j] else
                                      _COVALENT.get(atoms[i]["el"], 1.4) + _COVALENT.get(atoms[j]["el"], 1.4) + 0.9))
        for i, j, rmin in pairs:
            pi, pj = pos[i], pos[j]
            d = [pj[0] - pi[0], pj[1] - pi[1], pj[2] - pi[2]]
            r = math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]) or 1e-6
            if comp[i] != comp[j]:
                f = 0.05 * (r - rmin) / r                 # separate ions or molecules: kept near each other
            elif r < rmin:
                f = -0.25 * (rmin - r) / r
            else:
                continue
            for c in range(3):
                disp[i][c] += f * d[c]
                disp[j][c] -= f * d[c]
        for i in range(n):
            d = disp[i]
            m = math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])
            k = cap / m if m > cap else 1.0
            pos[i][0] += d[0] * k
            pos[i][1] += d[1] * k
            pos[i][2] += d[2] * k
    return pos


def _flat_groups(planar: list[int], nbr: list[list[int]]) -> list[list[int]]:
    """Connected flat atoms (sp2) with their neighbours: each group lies in one plane."""
    flat = set(planar)
    seen: set = set()
    out = []
    for s in planar:
        if s in seen:
            continue
        comp, stack = [], [s]
        seen.add(s)
        while stack:
            k = stack.pop()
            comp.append(k)
            for j in nbr[k]:
                if j in flat and j not in seen:
                    seen.add(j)
                    stack.append(j)
        if len(comp) < 2 and len(nbr[comp[0]]) <= 3:
            members = set(comp) | {j for k in comp for j in nbr[k]}
        else:
            members = set(comp) | {j for k in comp for j in nbr[k]}
        if len(members) >= 4:
            out.append(sorted(members))
    return out


def _plane(points: list[list[float]]):
    """Centroid and unit normal of the best-fitting plane."""
    n = len(points)
    c = [sum(p[i] for p in points) / n for i in range(3)]
    cov = [[sum((p[i] - c[i]) * (p[j] - c[j]) for p in points) for j in range(3)] for i in range(3)]
    vals, vecs = _jacobi(cov)
    k = min(range(3), key=lambda i: vals[i])
    return c, _norm([vecs[0][k], vecs[1][k], vecs[2][k]])


def _components(n, nbr):
    comp = [-1] * n
    c = 0
    for s in range(n):
        if comp[s] >= 0:
            continue
        stack = [s]
        comp[s] = c
        while stack:
            k = stack.pop()
            for j in nbr[k]:
                if comp[j] < 0:
                    comp[j] = c
                    stack.append(j)
        c += 1
    return comp


def _strain(atoms, bonds, pos) -> float:
    """How far a layout is from its targets: bond lengths, clashes, and flat groups that are not flat."""
    e = 0.0
    for a, b, o in bonds:
        r = math.dist(pos[a], pos[b])
        e += (r - _target(atoms, a, b, o)) ** 2
    nbr, orders = _graph(atoms, bonds)
    aromatic = [any(o == 1.5 for o in orders[k]) for k in range(len(atoms))]
    lps = [_lone_pairs(k, atoms[k], orders[k], len(nbr[k]), aromatic[k]) for k in range(len(atoms))]
    planar = [k for k in range(len(atoms)) if len(nbr[k]) == 3 and lps[k] == 0 and atoms[k]["el"] in _VALENCE_E]
    for group in _flat_groups(planar, nbr):
        c, nv = _plane([pos[k] for k in group])
        e += sum(sum((pos[k][i] - c[i]) * nv[i] for i in range(3)) ** 2 for k in group)
    n = len(atoms)
    bonded = {(min(a, b), max(a, b)) for a, b, _ in bonds}
    for i in range(n):
        for j in range(i + 1, n):
            if (i, j) in bonded:
                continue
            r = math.dist(pos[i], pos[j])
            if r < 0.9:
                e += (0.9 - r) ** 2 * 4
    return e


def _side(nbr, start, block):
    """Atoms reachable from ``start`` without crossing the bond start-block (None when they form a ring)."""
    seen, stack = {start}, [start]
    while stack:
        k = stack.pop()
        for j in nbr[k]:
            if k == start and j == block:
                continue
            if j == block:
                return None
            if j not in seen:
                seen.add(j)
                stack.append(j)
    return seen


def _dihedral(p0, p1, p2, p3) -> float:
    b0 = [p0[i] - p1[i] for i in range(3)]
    b1 = _norm([p2[i] - p1[i] for i in range(3)])
    b2 = [p3[i] - p2[i] for i in range(3)]
    v = [b0[i] - sum(b0[j] * b1[j] for j in range(3)) * b1[i] for i in range(3)]
    w = [b2[i] - sum(b2[j] * b1[j] for j in range(3)) * b1[i] for i in range(3)]
    x = sum(v[i] * w[i] for i in range(3))
    cross = [b1[1] * v[2] - b1[2] * v[1], b1[2] * v[0] - b1[0] * v[2], b1[0] * v[1] - b1[1] * v[0]]
    y = sum(cross[i] * w[i] for i in range(3))
    return math.atan2(y, x)


def _rotate(points, origin, axis, angle):
    ux, uy, uz = _norm(axis)
    c, s = math.cos(angle), math.sin(angle)
    for p in points:
        x, y, z = p[0] - origin[0], p[1] - origin[1], p[2] - origin[2]
        dot = ux * x + uy * y + uz * z
        cx, cy, cz = uy * z - uz * y, uz * x - ux * z, ux * y - uy * x
        p[0] = origin[0] + x * c + cx * s + ux * dot * (1 - c)
        p[1] = origin[1] + y * c + cy * s + uy * dot * (1 - c)
        p[2] = origin[2] + z * c + cz * s + uz * dot * (1 - c)


def _flatten_double_bonds(atoms, bonds, pos) -> None:
    """A C=C (or C=N...) double bond outside a ring keeps its substituents in one plane."""
    nbr, _ = _graph(atoms, bonds)
    for a, b, o in bonds:
        if o != 2:
            continue
        xa = [j for j in nbr[a] if j != b]
        yb = [j for j in nbr[b] if j != a]
        if not xa or not yb:
            continue
        side = _side(nbr, b, a)
        if side is None:
            continue                                 # in a ring: the ring already holds it
        phi = _dihedral(pos[xa[0]], pos[a], pos[b], pos[yb[0]])
        goal = 0.0 if abs(phi) < math.pi / 2 else math.copysign(math.pi, phi)
        delta = goal - phi
        axis = [pos[b][i] - pos[a][i] for i in range(3)]
        moving = [pos[k] for k in side if k != b]
        _rotate(moving, pos[b], axis, delta)
        after = _dihedral(pos[xa[0]], pos[a], pos[b], pos[yb[0]])
        if abs(math.remainder(after - goal, 2 * math.pi)) > 0.05:
            _rotate(moving, pos[b], axis, -2 * delta)          # the other sense of rotation


def _orient(pos, fit: Optional[list[int]] = None) -> None:
    """Centre the molecule and turn its longest extent along x and its flattest along z (faces the viewer).
    ``fit``: the atoms the frame is fitted to (the heavy atoms: an OH hydrogen would tilt a flat ring)."""
    n = len(pos)
    cx = sum(p[0] for p in pos) / n
    cy = sum(p[1] for p in pos) / n
    cz = sum(p[2] for p in pos) / n
    for p in pos:
        p[0] -= cx
        p[1] -= cy
        p[2] -= cz
    if n < 3:
        if n == 2:
            r = math.dist(pos[0], pos[1]) / 2
            pos[0][:] = [-r, 0.0, 0.0]
            pos[1][:] = [r, 0.0, 0.0]
        return
    pts = [pos[k] for k in fit] if fit is not None and len(fit) >= 3 else pos
    m = len(pts)
    fx, fy, fz = (sum(p[i] for p in pts) / m for i in range(3))
    cov = [[sum((p[i] - (fx, fy, fz)[i]) * (p[j] - (fx, fy, fz)[j]) for p in pts) / m for j in range(3)]
           for i in range(3)]
    vals, vecs = _jacobi(cov)
    order = sorted(range(3), key=lambda k: -vals[k])
    axes = [[vecs[r][k] for r in range(3)] for k in order]
    cross = [axes[0][1] * axes[1][2] - axes[0][2] * axes[1][1], axes[0][2] * axes[1][0] - axes[0][0] * axes[1][2],
             axes[0][0] * axes[1][1] - axes[0][1] * axes[1][0]]
    axes[2] = cross                                  # right-handed: a rotation, never a mirror image
    for p in pos:
        p[:] = [sum(p[i] * axes[k][i] for i in range(3)) for k in range(3)]


def _jacobi(a):
    a = [row[:] for row in a]
    v = [[1.0 if i == j else 0.0 for j in range(3)] for i in range(3)]
    for _ in range(50):
        p, q = max(((0, 1), (0, 2), (1, 2)), key=lambda pq: abs(a[pq[0]][pq[1]]))
        if abs(a[p][q]) < 1e-12:
            break
        theta = (a[q][q] - a[p][p]) / (2 * a[p][q])
        t = math.copysign(1.0, theta) / (abs(theta) + math.sqrt(theta * theta + 1))
        c = 1 / math.sqrt(t * t + 1)
        s = t * c
        for k in range(3):
            akp, akq = a[k][p], a[k][q]
            a[k][p], a[k][q] = c * akp - s * akq, s * akp + c * akq
        for k in range(3):
            apk, aqk = a[p][k], a[q][k]
            a[p][k], a[q][k] = c * apk - s * aqk, s * apk + c * aqk
        for k in range(3):
            vkp, vkq = v[k][p], v[k][q]
            v[k][p], v[k][q] = c * vkp - s * vkq, s * vkp + c * vkq
    return [a[i][i] for i in range(3)], v


# -- specs ---------------------------------------------------------------------------------------
def _legend(atoms: list[dict], bonds: list[list], pt: bool) -> list[dict]:
    c = counts(atoms)
    keys = (["C", "H"] + sorted(k for k in c if k not in ("C", "H"))) if "C" in c else sorted(c)
    out = []
    for sym in (k for k in keys if k in c):
        n = c[sym]
        partners: dict[str, int] = {}
        for a, b, _ in bonds:
            for x, y in ((a, b), (b, a)):
                if atoms[x]["el"] == sym:
                    partners[atoms[y]["el"]] = partners.get(atoms[y]["el"], 0) + 1
        word = ("átomo" if n == 1 else "átomos") if pt else ("atom" if n == 1 else "atoms")
        bonded = ", ".join(f"{element_name(s, pt).lower()}" for s in sorted(partners, key=lambda s: -partners[s]))
        detail = f"{n} {word}" + ((f" · ligado a {bonded}" if pt else f" · bonded to {bonded}") if bonded else "")
        out.append({"id": f"el-{sym}", "label": f"{element_name(sym, pt)} ({sym})"[:32], "detail": detail[:200]})
    if bonds:
        tally: dict = {}
        for _, _, o in bonds:
            tally[o] = tally.get(o, 0) + 1
        parts = [f"{tally[o]} {_BOND_WORDS[o][1 if pt else 0]}" for o in (1, 1.5, 2, 3) if o in tally]
        out.append({"id": "bonds", "label": "Ligações" if pt else "Bonds", "detail": " · ".join(parts)[:200]})
    return out


def spec_for(atoms: list[dict], bonds: list[list], name: str, formula: str, note: str = "",
             pt: bool = False, coords: Optional[list] = None) -> dict:
    coords = coords or layout(atoms, bonds)
    out_atoms = []
    for a, (x, y, z) in zip(atoms, coords):
        item = {"el": a["el"], "x": x, "y": y, "z": z}
        if a.get("charge"):
            item["charge"] = a["charge"]
        out_atoms.append(item)
    summary = note or ("Modelo de bolas e varetas; arraste para girar, selecione um elemento." if pt else
                       "Ball-and-stick model; drag to turn, select an element.")
    shown = "" if "aproximad" in summary or "approximated" in summary else \
        (" Geometria aproximada pelo modelo VSEPR." if pt else " Geometry approximated with VSEPR.")
    title = f"{name} ({pretty(formula)})" if formula and formula.lower() != name.lower() else name
    return {"version": 2, "kind": "scene", "scene": "molecule", "title": title[:72],
            "summary": (summary + (shown if len(summary) + len(shown) <= 210 else ""))[:210],
            "molecule": {"name": name[:40], "formula": formula[:24],
                         "atoms": out_atoms, "bonds": [{"a": a, "b": b, "order": o} for a, b, o in bonds],
                         "legend": _legend(atoms, bonds, pt)}}


@lru_cache(maxsize=96)
def _table_layout(key: str) -> tuple:
    atoms, bonds = parse_smiles(MOLECULES[key][3])
    return atoms, bonds, layout(atoms, bonds)


@lru_cache(maxsize=96)
def _table_spec(key: str, pt: bool) -> dict:
    en, ptn, formula, _, note_en, note_pt = MOLECULES[key]
    atoms, bonds, coords = _table_layout(key)
    return spec_for(atoms, bonds, ptn if pt else en, formula, note_pt if pt else note_en, pt, coords)


def molecule(key: str, pt: bool = False) -> dict:
    """The spec for a table molecule (a fresh copy)."""
    import copy

    return copy.deepcopy(_table_spec(key, pt))
