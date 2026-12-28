r"""Reads the notation models write formulas in (LaTeX's mathematics) into a small tree.

    parse(r"\frac{1}{2} g t^2")  ->  Row([Frac(...), Sym("g"), Script(Sym("t"), sup=...)])

The tree says what a formula *is*: a fraction, a root, a sum with limits. ``ui/formula.py`` draws it, ``speech`` says it and
``plain`` writes it in one line. The reader never fails: a formula arrives letter by letter while a model writes, so an open brace is
closed at the end, a command that is not known stays readable as its name, and what is too long or too deep becomes text.
Nothing is executed: there are no macros, no files, no links.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Optional, Union

LONGEST, DEEPEST = 4000, 24                # characters, and brackets inside brackets

# what an atom is decides the space beside it (TeX's classes)
ORD, OP, BIN, REL, OPEN, CLOSE, PUNCT, INNER = "ord", "op", "bin", "rel", "open", "close", "punct", "inner"


# -- the tree ----------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Sym:
    char: str
    cls: str = ORD
    face: str = ""                          # "" (letters slanted, the rest upright) | rm it bf bb cal frak sf tt scr bfit


@dataclass(frozen=True)
class Row:
    items: tuple = ()


@dataclass(frozen=True)
class Words:
    text: str                               # upright words inside a formula: \text{if }
    face: str = "rm"                        # rm tt: the formula's letters; ui ui-bf ui-it: those of the sentence around it


@dataclass(frozen=True)
class Name:
    text: str                               # sin, lim, max: upright, with a function's spacing
    limits: bool = False                    # what stands under it stands under it (lim, max), not beside it (sin)


@dataclass(frozen=True)
class Large:
    char: str                               # a sum, a product, an integral
    limits: bool = True


@dataclass(frozen=True)
class Script:
    base: object
    sup: Optional[object] = None
    sub: Optional[object] = None


@dataclass(frozen=True)
class Frac:
    num: object
    den: object
    rule: bool = True                       # False: a binomial coefficient
    left: str = ""
    right: str = ""
    style: str = ""                         # "" | display | text


@dataclass(frozen=True)
class Root:
    body: object
    index: Optional[object] = None


@dataclass(frozen=True)
class Accent:
    body: object
    mark: str                               # hat bar vec dot ddot tilde check breve acute grave ring wide-hat wide-tilde over under ...


@dataclass(frozen=True)
class Fence:
    left: str
    body: object                            # a Row, perhaps with Middle in it
    right: str


@dataclass(frozen=True)
class Middle:
    char: str


@dataclass(frozen=True)
class Big:
    char: str
    size: int                               # 1..4
    cls: str = ORD


@dataclass(frozen=True)
class Space:
    em: float


@dataclass(frozen=True)
class Style:
    body: object
    style: str                              # display text script tiny


@dataclass(frozen=True)
class Tint:
    body: object
    color: str                              # #rrggbb, one of a fixed list


@dataclass(frozen=True)
class Stack:
    base: object
    over: Optional[object] = None
    under: Optional[object] = None
    cls: str = ORD


@dataclass(frozen=True)
class Arrow:
    char: str
    over: Optional[object] = None
    under: Optional[object] = None


@dataclass(frozen=True)
class Grid:
    rows: tuple                             # of tuples of nodes
    align: str = ""                         # one letter a column: l c r; "|" is a rule between two
    left: str = ""
    right: str = ""
    kind: str = "matrix"                    # matrix cases aligned small
    lines: tuple = ()                       # rows that begin with a rule


@dataclass(frozen=True)
class Boxed:
    body: object


@dataclass(frozen=True)
class Struck:
    body: object
    kind: str = "/"                         # / \ x not


@dataclass(frozen=True)
class Hidden:
    body: object                            # \phantom: keeps the room, shows nothing


@dataclass(frozen=True)
class Tag:
    body: object


Node = Union[Sym, Row, Words, Name, Large, Script, Frac, Root, Accent, Fence, Middle, Big, Space, Style, Tint, Stack, Arrow, Grid, Boxed,
             Struck, Hidden, Tag]


# -- what the commands mean --------------------------------------------------------------------------------
def _table(cls: str, text: str) -> dict[str, tuple[str, str]]:
    words = text.split()
    return {name: (char, cls) for name, char in zip(words[::2], words[1::2])}


SYMBOLS: dict[str, tuple[str, str]] = {
    **_table(ORD, "alpha α beta β gamma γ delta δ epsilon ϵ varepsilon ε zeta ζ eta η theta θ vartheta ϑ iota ι kappa κ lambda λ mu μ nu ν "
                  "xi ξ omicron ο pi π varpi ϖ rho ρ varrho ϱ sigma σ varsigma ς tau τ upsilon υ phi ϕ varphi φ chi χ psi ψ omega ω "
                  "Gamma Γ Delta Δ Theta Θ Lambda Λ Xi Ξ Pi Π Sigma Σ Upsilon Υ Phi Φ Psi Ψ Omega Ω "
                  "infty ∞ partial ∂ nabla ∇ forall ∀ exists ∃ nexists ∄ neg ¬ lnot ¬ emptyset ∅ varnothing ∅ hbar ℏ hslash ℏ ell ℓ Re ℜ Im ℑ "
                  "aleph ℵ beth ℶ wp ℘ angle ∠ measuredangle ∡ triangle △ square □ Box □ blacksquare ■ qed ■ bigstar ★ top ⊤ bot ⊥ "
                  "clubsuit ♣ diamondsuit ♢ heartsuit ♡ spadesuit ♠ flat ♭ natural ♮ sharp ♯ degree ° checkmark ✓ prime ′ backslash \\ "
                  "dag † ddag ‡ S § P ¶ pounds £ euro € yen ¥ copyright © imath ı jmath ȷ mho ℧ lozenge ◊ Diamond ◊ therefore ∴ because ∵ "
                  "infin ∞ exist ∃ isin ∈ R ℝ N ℕ Z ℤ"),
    **_table(BIN, "pm ± mp ∓ times × div ÷ cdot ⋅ ast ∗ star ⋆ circ ∘ bullet ∙ cap ∩ cup ∪ uplus ⊎ sqcap ⊓ sqcup ⊔ vee ∨ lor ∨ wedge ∧ "
                  "land ∧ setminus ∖ smallsetminus ∖ wr ≀ diamond ⋄ oplus ⊕ ominus ⊖ otimes ⊗ oslash ⊘ odot ⊙ dagger † ddagger ‡ amalg ⨿ "
                  "ltimes ⋉ rtimes ⋊ veebar ⊻ barwedge ⊼ boxplus ⊞ boxtimes ⊠ boxminus ⊟ boxdot ⊡ bigtriangleup △ bigtriangledown ▽"),
    **_table(REL, "leq ≤ le ≤ geq ≥ ge ≥ neq ≠ ne ≠ equiv ≡ approx ≈ sim ∼ simeq ≃ cong ≅ propto ∝ ll ≪ gg ≫ lll ⋘ ggg ⋙ prec ≺ succ ≻ "
                  "preceq ⪯ succeq ⪰ subset ⊂ supset ⊃ subseteq ⊆ supseteq ⊇ subsetneq ⊊ supsetneq ⊋ nsubseteq ⊈ nsupseteq ⊉ "
                  "sqsubseteq ⊑ sqsupseteq ⊒ in ∈ ni ∋ notin ∉ "
                  "mid ∣ nmid ∤ parallel ∥ nparallel ∦ perp ⊥ models ⊨ vdash ⊢ dashv ⊣ vDash ⊨ Vdash ⊩ nvdash ⊬ nvDash ⊭ asymp ≍ doteq ≐ bowtie ⋈ "
                  "smile ⌣ frown ⌢ leqslant ⩽ geqslant ⩾ lesssim ≲ gtrsim ≳ approxeq ≊ triangleq ≜ coloneqq ≔ coloneq ≔ nless ≮ ngtr ≯ nleq ≰ ngeq ≱ "
                  "lt < gt > trianglelefteq ⊴ trianglerighteq ⊵ vartriangleleft ⊲ vartriangleright ⊳ "
                  "to → rightarrow → leftarrow ← gets ← leftrightarrow ↔ Rightarrow ⇒ Leftarrow ⇐ Leftrightarrow ⇔ uparrow ↑ downarrow ↓ "
                  "updownarrow ↕ Uparrow ⇑ Downarrow ⇓ Updownarrow ⇕ longrightarrow ⟶ longleftarrow ⟵ longleftrightarrow ⟷ Longrightarrow ⟹ Longleftarrow ⟸ "
                  "Longleftrightarrow ⟺ iff ⟺ implies ⟹ impliedby ⟸ mapsto ↦ longmapsto ⟼ hookrightarrow ↪ hookleftarrow ↩ "
                  "nearrow ↗ searrow ↘ swarrow ↙ nwarrow ↖ rightharpoonup ⇀ rightharpoondown ⇁ leftharpoonup ↼ leftharpoondown ↽ "
                  "rightleftharpoons ⇌ leftrightharpoons ⇋ rightleftarrows ⇄ leftrightarrows ⇆ rightrightarrows ⇉ leftleftarrows ⇇ "
                  "twoheadrightarrow ↠ rightsquigarrow ⇝ leadsto ⇝ nrightarrow ↛ nleftarrow ↚ nRightarrow ⇏ nLeftarrow ⇍ nLeftrightarrow ⇎ "
                  "circlearrowright ↻ circlearrowleft ↺ multimap ⊸ upharpoonright ↾ restriction ↾ colon :"),
    **_table(OPEN, "lbrace { lbrack [ langle ⟨ lfloor ⌊ lceil ⌈ lvert ∣ lVert ∥ lgroup ⟮ ulcorner ┌"),
    **_table(CLOSE, "rbrace } rbrack ] rangle ⟩ rfloor ⌋ rceil ⌉ rvert ∣ rVert ∥ rgroup ⟯ urcorner ┐"),
    **_table(PUNCT, "ldotp . cdotp ⋅"),
    **_table(INNER, "ldots … dots … dotsc … dotso … cdots ⋯ dotsb ⋯ dotsm ⋯ dotsi ⋯ ddots ⋱"),
    "vdots": ("⋮", ORD), "vert": ("∣", ORD), "Vert": ("∥", ORD), "|": ("∥", ORD), "{": ("{", OPEN), "}": ("}", CLOSE),
    "%": ("%", ORD), "$": ("$", ORD), "&": ("&", ORD), "#": ("#", ORD), "_": ("_", ORD),
}
LARGE = {"sum": ("∑", True), "prod": ("∏", True), "coprod": ("∐", True), "int": ("∫", False), "iint": ("∬", False), "iiint": ("∭", False),
         "oint": ("∮", False), "bigcup": ("⋃", True), "bigcap": ("⋂", True), "bigvee": ("⋁", True), "bigwedge": ("⋀", True),
         "bigoplus": ("⨁", True), "bigotimes": ("⨂", True), "bigodot": ("⨀", True), "biguplus": ("⨄", True), "bigsqcup": ("⨆", True)}
NAMES = {**{n: (n, False) for n in "sin cos tan cot sec csc sinh cosh tanh coth arcsin arccos arctan arccot arcsec arccsc arsinh arcosh "
                                   "artanh log ln lg exp dim ker deg arg hom sgn sech csch erf tr rank diag span curl grad div_".split()},
         **{n: (n, True) for n in "lim max min sup inf det gcd lcm argmax argmin Pr".split()},
         "limsup": ("lim sup", True), "liminf": ("lim inf", True), "injlim": ("inj lim", True), "projlim": ("proj lim", True),
         "bmod": ("mod", False), "varlimsup": ("lim sup", True), "varliminf": ("lim inf", True)}
NAMES.pop("div_", None)
FACES = {"mathrm": "rm", "mathbf": "bf", "mathit": "it", "mathbb": "bb", "mathcal": "cal", "mathfrak": "frak", "mathsf": "sf", "mathtt": "tt",
         "mathscr": "scr", "boldsymbol": "bfit", "bm": "bfit", "pmb": "bfit", "Bbb": "bb", "mathnormal": "it", "symbf": "bf", "symbb": "bb",
         "vb": "bf", "rm": "rm", "bf": "bf", "it": "it", "cal": "cal", "tt": "tt", "sf": "sf", "mathds": "bb", "mathbfit": "bfit"}
_SWITCHES = {"rm", "bf", "it", "cal", "tt", "sf"}                      # {\bf x}: until the brace closes
WORDS = {"text": "ui", "textrm": "ui", "textbf": "ui-bf", "textit": "ui-it", "textsf": "ui", "texttt": "tt", "mbox": "ui", "hbox": "ui",
         "textnormal": "ui", "textup": "ui", "emph": "ui-it", "textsc": "ui"}          # in the letters of the sentence around it
ACCENTS = {"hat": "hat", "widehat": "wide-hat", "bar": "bar", "overline": "over", "underline": "under", "vec": "vec", "dot": "dot", "ddot": "ddot",
           "dddot": "dddot", "tilde": "tilde", "widetilde": "wide-tilde", "check": "check", "breve": "breve", "acute": "acute", "grave": "grave",
           "mathring": "ring", "overrightarrow": "over-right", "overleftarrow": "over-left", "overbrace": "over-brace", "underbrace": "under-brace",
           "overleftrightarrow": "over-both", "underrightarrow": "under-right", "overbracket": "over-brace", "underbracket": "under-brace"}
SPACES = {",": 3 / 18, ":": 4 / 18, ">": 4 / 18, ";": 5 / 18, "!": -3 / 18, " ": 0.25, "quad": 1.0, "qquad": 2.0, "enspace": 0.5, "thinspace": 3 / 18,
          "medspace": 4 / 18, "thickspace": 5 / 18, "negthinspace": -3 / 18, "enskip": 0.5, "space": 0.25, "nobreakspace": 0.25, "hfill": 1.0}
STYLES = {"displaystyle": "display", "textstyle": "text", "scriptstyle": "script", "scriptscriptstyle": "tiny"}
BIGS = {"big": 1, "Big": 2, "bigg": 3, "Bigg": 4}
ARROWS = {"xrightarrow": "→", "xleftarrow": "←", "xRightarrow": "⇒", "xLeftarrow": "⇐", "xleftrightarrow": "↔", "xrightleftharpoons": "⇌",
          "xmapsto": "↦", "xLeftrightarrow": "⇔"}
COLORS = {"red": "#FF8F8F", "blue": "#7FB4F2", "green": "#5FD39A", "orange": "#F2A65A", "purple": "#B49DF5", "violet": "#B49DF5", "cyan": "#65D8E7",
          "teal": "#5CCDBE", "magenta": "#F08CC0", "pink": "#F2A3C4", "yellow": "#E8CF6A", "gray": "#8A949E", "grey": "#8A949E",
          "brown": "#C79A6B", "white": "#F1F4F7", "black": "#F1F4F7", "lime": "#A5DB6B"}                # readable on the dark ground
GRIDS = {"matrix": ("", ""), "pmatrix": ("(", ")"), "bmatrix": ("[", "]"), "Bmatrix": ("{", "}"), "vmatrix": ("∣", "∣"), "Vmatrix": ("∥", "∥"),
         "smallmatrix": ("", ""), "cases": ("{", ""), "dcases": ("{", ""), "rcases": ("", "}"), "array": ("", ""), "tabular": ("", ""),
         "aligned": ("", ""), "align": ("", ""), "alignat": ("", ""), "alignedat": ("", ""), "split": ("", ""), "eqnarray": ("", ""),
         "gathered": ("", ""), "gather": ("", ""), "multline": ("", ""), "equation": ("", ""), "math": ("", ""), "displaymath": ("", ""),
         "subarray": ("", "")}
_ALIGNED = {"aligned", "align", "alignat", "alignedat", "split", "eqnarray"}
_ONE = {"gathered", "gather", "multline", "equation", "math", "displaymath"}
NOT = {"=": "≠", "∈": "∉", "≡": "≢", "∃": "∄", "∣": "∤", "∥": "∦", "⊂": "⊄", "⊃": "⊅", "⊆": "⊈", "⊇": "⊉", "<": "≮", ">": "≯", "≤": "≰", "≥": "≱",
       "∼": "≁", "≈": "≉", "→": "↛", "⇒": "⇏", "⇔": "⇎", "⊢": "⊬", "⊨": "⊭", "≅": "≇"}
_CHARS = {"+": ("+", BIN), "-": ("−", BIN), "*": ("∗", BIN), "=": ("=", REL), "<": ("<", REL), ">": (">", REL), ":": (":", REL), "(": ("(", OPEN),
          "[": ("[", OPEN), ")": (")", CLOSE), "]": ("]", CLOSE), "!": ("!", CLOSE), "?": ("?", CLOSE), ",": (",", PUNCT), ";": (";", PUNCT),
          ".": (".", ORD), "|": ("∣", ORD), "/": ("/", ORD), "'": ("′", ORD), "−": ("−", BIN), "–": ("−", BIN), "·": ("⋅", BIN), "∗": ("∗", BIN)}
for _char, _cls in {c: k for c, k in SYMBOLS.values()}.items():        # the same sign written as itself: ≤, ∈, →
    _CHARS.setdefault(_char, (_char, _cls))
for _name, (_char, _lim) in LARGE.items():
    _CHARS.setdefault(_char, (_char, OP))
_LARGE_CHARS = {c: lim for c, lim in LARGE.values()}
_MIRROR = {"<": "⟨", ">": "⟩", "|": "∣", "/": "/", ".": "", "(": "(", ")": ")", "[": "[", "]": "]"}

_TOKEN = re.compile(r"\\[a-zA-Z]+|\\.|\\$|[ \t\r\n~]+|%[^\n]*|.", re.S)


def _tokens(source: str) -> list[str]:
    return [t for t in _TOKEN.findall(source) if not (t.startswith("%"))]


# -- the reader --------------------------------------------------------------------------------------------
class _Reader:
    def __init__(self, tokens: list[str]) -> None:
        self.t = tokens
        self.i = 0
        self.depth = 0

    def peek(self) -> str:
        while self.i < len(self.t) and self.t[self.i].isspace():
            self.i += 1
        return self.t[self.i] if self.i < len(self.t) else ""

    def next(self) -> str:
        token = self.peek()
        self.i += 1
        return token

    # a run of atoms up to something that ends it
    def row(self, stop: tuple = (), face: str = "") -> Row:
        self.depth += 1
        out: list = []
        try:
            while True:
                token = self.peek()
                if not token or token in stop:
                    break
                if token == "}" and "}" not in stop:
                    self.i += 1                              # a brace that closes nothing
                    continue
                if token == "&" or token in ("\\\\", "\\cr", "\\newline"):
                    self.i += 1                              # outside a table: a break is only a space
                    out.append(Space(1.0))
                    continue
                name = token[1:] if token[0] == "\\" else ""
                if name in STYLES:
                    self.i += 1
                    out.append(Style(self.row(stop, face), STYLES[name]))
                    break
                if name in _SWITCHES:
                    self.i += 1
                    out.append(self.row(stop, FACES[name]))
                    break
                if name == "color":
                    self.i += 1
                    out.append(Tint(None, _color(self.raw())))
                    out[-1] = replace(out[-1], body=self.row(stop, face))
                    break
                if name in ("over", "choose", "atop"):       # {a \over b}
                    self.i += 1
                    top, bottom = Row(tuple(out)), self.row(stop, face)
                    out = [Frac(top, bottom, name == "over", *(("(", ")") if name == "choose" else ("", "")))]
                    break
                atom = self.scripted(face)
                if atom is not None:
                    out.append(atom)
        finally:
            self.depth -= 1
        return Row(tuple(_binary(out)))

    # an atom with what hangs on it
    def scripted(self, face: str):
        if self.peek() in ("^", "_", "'"):
            base = Row()
        else:
            base = self.atom(face)
            if base is None:
                return None
        sup = sub = None
        primes = 0
        while True:
            token = self.peek()
            if token == "'" or token == "′":
                self.i += 1
                primes += 1
            elif token == "^" and sup is None:
                self.i += 1
                sup = self.argument(face)
            elif token == "_" and sub is None:
                self.i += 1
                sub = self.argument(face)
            elif token in ("\\limits", "\\nolimits"):
                self.i += 1
                if isinstance(base, (Name, Large)):
                    base = replace(base, limits=token == "\\limits")
            elif token in ("^", "_"):                       # x^2^3 is an error in TeX; here it goes on hanging
                self.i += 1
                self.argument(face)
            else:
                break
        if primes:
            marks = (Sym("′"),) * primes
            sup = Row(marks if sup is None else marks + (sup,))
        return base if sup is None and sub is None else Script(base, sup, sub)

    def thousands(self) -> bool:
        """The comma just read stands in a number: 12,500."""
        after = self.t[self.i:self.i + 4]
        return self.i > 1 and self.t[self.i - 2].isdigit() and len(after) >= 3 and all(t.isdigit() for t in after[:3]) \
            and not (len(after) > 3 and after[3].isdigit())

    def argument(self, face: str = ""):
        """One atom, or everything between braces."""
        token = self.peek()
        if not token or token in ("}", "&", "\\\\"):
            return Row()
        if token == "{":
            return self.group(face)
        if token in ("^", "_"):
            return Row()
        got = self.atom(face)
        return got if got is not None else Row()

    def group(self, face: str = "") -> Row:
        self.i += 1
        if self.depth >= DEEPEST:
            return Row((Words(self.raw(opened=True)),))
        body = self.row(("}",), face)
        if self.peek() == "}":
            self.i += 1
        return body

    def raw(self, opened: bool = False) -> str:
        """The braces' content as it stands (for words, names, colours)."""
        if not opened:
            if self.peek() != "{":
                return self.next().lstrip("\\")
            self.i += 1
        deep, out = 1, []
        while self.i < len(self.t):
            token = self.t[self.i]
            self.i += 1
            if token == "{":
                deep += 1
            elif token == "}":
                deep -= 1
                if not deep:
                    break
            out.append(token)
        return "".join(out)

    def option(self) -> Optional[Row]:
        if self.peek() != "[":
            return None
        self.i += 1
        body = self.row(("]",))
        if self.peek() == "]":
            self.i += 1
        return body

    def delimiter(self) -> str:
        token = self.next()
        if token.startswith("\\"):
            name = token[1:]
            if name in SYMBOLS:
                return SYMBOLS[name][0]
            return ""
        return _MIRROR.get(token, token)

    def atom(self, face: str):
        token = self.next()
        if not token:
            return None
        if token == "{":
            self.i -= 1
            return self.group(face)
        if token[0] != "\\":
            if token in _LARGE_CHARS:
                return Large(token, _LARGE_CHARS[token])
            if token == "," and self.thousands():
                return Sym(",", ORD)
            if token in _CHARS and token != ".":
                char, cls = _CHARS[token]
                return Sym(char, cls, face if char.isalpha() else "")
            if token.isdigit() or token == ".":
                return Sym(token, ORD, face if face in ("bf", "bb", "sf", "tt", "bfit") else "")
            return Sym(token, ORD, face)
        name = token[1:]
        if not name:
            return None
        if name in SPACES:
            return Space(SPACES[name])
        if name in SYMBOLS:
            char, cls = SYMBOLS[name]
            return Sym(char, cls, face if face in ("bf", "bfit") else "")
        if name in LARGE:
            return Large(*LARGE[name])
        if name in NAMES:
            if name == "bmod":
                return Row((Space(4 / 18), Name("mod"), Space(4 / 18)))
            return Name(*NAMES[name])
        if name in FACES:
            return self.argument(FACES[name]) if self.peek() == "{" else self.atom(FACES[name])
        if name in WORDS:
            return _words(self.raw(), WORDS[name])
        if name in ("operatorname", "operatorname*", "mathop"):
            star = self.peek() == "*"
            if star:
                self.i += 1
            return Name(_bare(self.raw()), star)
        if name in ("frac", "dfrac", "tfrac", "cfrac"):
            num, den = self.argument(face), self.argument(face)
            return Frac(num, den, style={"dfrac": "display", "cfrac": "display", "tfrac": "text"}.get(name, ""))
        if name in ("binom", "dbinom", "tbinom"):
            return Frac(self.argument(face), self.argument(face), False, "(", ")", {"dbinom": "display", "tbinom": "text"}.get(name, ""))
        if name == "sqrt":
            index = self.option()
            return Root(self.argument(face), index)
        if name in ACCENTS:
            return Accent(self.argument(face), ACCENTS[name])
        if name == "left":
            left = self.delimiter()
            body = self.row(("\\right",), face)
            right = ""
            if self.peek() == "\\right":
                self.i += 1
                right = self.delimiter()
            return Fence(left, body, right)
        if name == "right":                                  # its \left was never written
            return Sym(self.delimiter() or " ", CLOSE)
        if name == "middle":
            return Middle(self.delimiter())
        plain = name[:-1] if name[-1:] in "lrm" and name[:-1] in BIGS else name
        if plain in BIGS:
            char = self.delimiter()
            cls = {"l": OPEN, "r": CLOSE, "m": REL}.get(name[len(plain):], ORD)
            return Big(char, BIGS[plain], cls) if char else None
        if name in ("overset", "stackrel"):
            over = self.argument(face)
            base = self.argument(face)
            return Stack(base, over=over, cls=REL if name == "stackrel" else _class(base))
        if name == "underset":
            under = self.argument(face)
            base = self.argument(face)
            return Stack(base, under=under, cls=_class(base))
        if name in ARROWS:
            under = self.option()
            return Arrow(ARROWS[name], self.argument(face), under)
        if name == "not":
            following = self.atom(face)
            if isinstance(following, Sym) and following.char in NOT:
                return replace(following, char=NOT[following.char])
            return Struck(following or Row(), "not")
        if name in ("cancel", "bcancel", "xcancel", "sout"):
            return Struck(self.argument(face), {"cancel": "/", "bcancel": "\\", "xcancel": "x", "sout": "-"}[name])
        if name in ("boxed", "fbox"):
            return Boxed(self.argument(face) if name == "boxed" else _words(self.raw(), "ui"))
        if name in ("phantom", "hphantom", "vphantom"):
            body = self.argument(face)
            return Row() if name == "vphantom" else Hidden(body)
        if name == "textcolor":
            color = _color(self.raw())
            return Tint(self.argument(face), color)
        if name in ("pmod", "pod"):
            inside = self.argument(face)
            return Row((Space(1.0), Sym("(", OPEN), *((Name("mod"), Space(6 / 18)) if name == "pmod" else ()), inside, Sym(")", CLOSE)))
        if name == "mod":
            return Row((Space(1.0), Name("mod"), Space(6 / 18)))
        if name == "substack":
            rows = self.lines(self.raw())
            return Grid(rows, "c", kind="small")
        if name in ("ce", "pu"):
            return _chemistry(self.raw())
        if name == "tag":
            return Tag(Words(self.raw().strip("* ")))
        if name == "abs":
            return Fence("∣", self.argument(face), "∣")
        if name == "norm":
            return Fence("∥", self.argument(face), "∥")
        if name in ("bra", "ket", "braket"):
            left, right = {"bra": ("⟨", "∣"), "ket": ("∣", "⟩"), "braket": ("⟨", "⟩")}[name]
            return Fence(left, self.argument(face), right)
        if name in ("dd", "differential"):
            return Sym("d", ORD, "rm")
        if name in ("mathbin", "mathrel", "mathord", "mathopen", "mathclose", "mathpunct", "mathinner", "ensuremath", "mathstrut", "smash", "vcenter",
                    "raisebox", "hspace", "vspace", "mspace", "kern", "label", "nonumber", "notag", "ref", "eqref", "rule", "limits", "nolimits",
                    "allowbreak", "relax", "protect", "centering", "noindent", "normalsize", "small", "large", "Large", "strut", "!"):
            if name in ("hspace", "vspace", "mspace", "label", "ref", "eqref"):
                if self.peek() == "*":
                    self.i += 1
                self.raw()
                return Space(0.3) if name in ("hspace", "mspace") else None
            return self.argument(face) if name.startswith("math") and name != "mathstrut" or name in ("ensuremath", "smash", "vcenter") else None
        if name == "begin":
            return self.environment()
        if name == "end":
            self.raw()
            return None
        if name == "\\":
            return Space(1.0)
        if self.i >= len(self.t) and len(name) < 14:         # perhaps still being written: \fra
            return None
        return Words(f"\\{name}", "tt")

    def environment(self):
        name = self.raw().strip()
        bare = name.rstrip("*")
        star = self.i < len(self.t) and self.t[self.i] == "*"
        if star:
            self.i += 1
        align, lines = "", ()
        if bare in ("array", "tabular", "subarray"):
            align = "".join(c for c in self.raw() if c in "lcr|")
        elif bare in ("alignat", "alignedat"):
            self.raw()
        rows: list[tuple] = []
        ruled: list[int] = []
        cells: list = []
        while True:
            while self.peek() in ("\\hline", "\\toprule", "\\midrule", "\\bottomrule"):
                self.i += 1
                ruled.append(len(rows))
            cells.append(self.row(("&", "\\\\", "\\cr", "\\end")))
            token = self.peek()
            if token == "&":
                self.i += 1
                continue
            rows.append(tuple(cells))
            cells = []
            if token in ("\\\\", "\\cr"):
                self.i += 1
                if self.i < len(self.t) and self.t[self.i] == "[":            # \\[4pt]
                    end = next((k for k in range(self.i, min(self.i + 9, len(self.t))) if self.t[k] == "]"), None)
                    if end is not None:
                        self.i = end + 1
                continue
            if token == "\\end":
                self.i += 1
                self.raw()
            break
        if rows and all(not c.items for c in rows[-1]):
            rows.pop()
        rows = [r[:40] for r in rows[:80]]
        if not rows:
            return Row()
        if bare not in GRIDS:
            return Grid(tuple(rows), "l" * max(map(len, rows)))
        if bare in _ONE and len(rows) == 1:
            return rows[0][0] if len(rows[0]) == 1 else Row(rows[0])
        wide = max(map(len, rows))
        left, right = GRIDS[bare]
        kind = "aligned" if bare in _ALIGNED or bare in _ONE else "cases" if "cases" in bare else "small" if bare in ("smallmatrix", "subarray") else "matrix"
        if bare in _ALIGNED:
            align = ("rl" * wide)[:wide]
        elif bare in _ONE:
            align = "c" * wide
        elif kind == "cases":
            align = "l" * wide
        elif not align:
            align = "c" * wide
        return Grid(tuple(rows), align, left, right, kind, tuple(ruled) or lines)

    def lines(self, source: str) -> tuple:
        return tuple((parse(part),) for part in re.split(r"\\\\", source)[:12])


def _binary(items: list) -> list:
    """A plus or minus with nothing on its left is a sign, not an operation."""
    out: list = []
    before = None
    for item in items:
        cls = _class(item)
        if cls == BIN and before in (None, BIN, REL, OPEN, PUNCT, OP):
            item, cls = _as_ord(item), ORD
        elif cls in (REL, CLOSE, PUNCT) and before == BIN and out:
            k = next((k for k in range(len(out) - 1, -1, -1) if not isinstance(out[k], Space)), None)
            if k is not None:
                out[k] = _as_ord(out[k])
        if not isinstance(item, Space):
            before = cls
        out.append(item)
    return out


def _as_ord(item):
    if isinstance(item, Sym):
        return replace(item, cls=ORD)
    if isinstance(item, Script) and isinstance(item.base, Sym):
        return replace(item, base=replace(item.base, cls=ORD))
    return item


def _class(node) -> str:
    if isinstance(node, (Sym, Big, Stack)):
        return node.cls
    if isinstance(node, (Name, Large)):
        return OP
    if isinstance(node, Script):
        return _class(node.base)
    if isinstance(node, Arrow):
        return REL
    if isinstance(node, (Frac, Fence)):
        return INNER
    if isinstance(node, Middle):
        return REL
    if isinstance(node, (Tint, Style)):
        items = node.body.items if isinstance(node.body, Row) else ()
        return _class(items[0]) if len(items) == 1 else ORD
    if isinstance(node, Struck):
        return _class(node.body)
    if isinstance(node, Row) and len(node.items) == 1:
        return ORD
    return ORD


atom_class = _class


def _bare(text: str) -> str:
    text = re.sub(r"\\[,:;! ]", " ", text)
    return re.sub(r"\\[a-zA-Z]+|[{}]", "", text).strip()


def _words(text: str, face: str):
    """\\text{if $x > 0$ then}: words, and formulas between dollar signs."""
    parts = re.split(r"\$([^$]*)\$", text)
    out: list = []
    for i, part in enumerate(parts):
        if i % 2:
            out.append(parse(part))
        elif part:
            clean = re.sub(r"\\([%$#&_{} ])", r"\1", part).replace("~", " ").replace("``", "“").replace("''", "”")
            out.append(Words(re.sub(r"\s+", " ", re.sub(r"\\[a-zA-Z]+\s?|[{}]", "", clean)), face))
    return out[0] if len(out) == 1 else Row(tuple(out))


def _color(name: str) -> str:
    name = name.strip().lower()
    return COLORS.get(name, COLORS.get(re.sub(r"!.*", "", name), ""))


_CHEM = re.compile(r"(<=>|<->|->|<-)|([A-Z][a-z]?|\)|\])(\d*)(?:\^?((?:\d*[+-])(?![\w>])))?|\^\{?([^{}\s]+)\}?|_\{?([^{}\s]+)\}?|(\s+)|(.)")


def _chemistry(source: str) -> Row:
    """\\ce{2H2 + O2 -> 2H2O}: letters upright, numbers after an element low, charges high."""
    out: list = []
    for m in _CHEM.finditer(source[:300]):
        arrow, element, count, charge, high, low, gap, other = m.groups()
        if arrow:
            out.append(Sym({"->": "→", "<-": "←", "<->": "↔", "<=>": "⇌"}[arrow], REL))
        elif element:
            base = Sym(element, CLOSE) if element in ")]" else Words(element)
            sup = Words(charge.replace("-", "−")) if charge else None
            out.append(Script(base, sup, Words(count)) if count or charge else base)
            if count and sup is None:
                out[-1] = Script(base, None, Words(count))
            elif charge and not count:
                out[-1] = Script(base, sup, None)
        elif high or low:
            base = out.pop() if out else Row()
            mark = Words((high or low).replace("-", "−"))
            if isinstance(base, Script):
                out.append(replace(base, **({"sup": mark} if high else {"sub": mark})))
            else:
                out.append(Script(base, mark if high else None, mark if low else None))
        elif gap:
            continue
        elif other == "+":
            out.append(Sym("+", BIN))
        elif other in "([":
            out.append(Sym(other, OPEN))
        else:
            out.append(Words(other))
    return Row(tuple(_binary(out)))


@lru_cache(maxsize=512)
def parse(source: str) -> Row:
    """The tree of a formula. Never raises; what cannot be read stays as words."""
    source = source.strip()
    if len(source) > LONGEST:
        return Row((Words(source[:LONGEST]),))
    try:
        return _Reader(_tokens(source)).row()
    except (RecursionError, ValueError, IndexError):
        return Row((Words(source),))
