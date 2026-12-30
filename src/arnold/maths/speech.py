"""A formula as a person reads it aloud, in English or Portuguese.

``\\frac{-b \\pm \\sqrt{b^2-4ac}}{2a}`` → "minus b plus or minus the square root of b squared minus 4 a c, over 2 a". What is longer than
anybody would listen to is not read at all: the voice then says that the formula is on the screen.
"""
from __future__ import annotations

import re
from functools import lru_cache

from . import tex

MOST = 46                                   # words; a longer formula is looked at, not listened to

_SIGNS = {
    "en": {"+": "plus", "−": "minus", "±": "plus or minus", "∓": "minus or plus", "×": "times", "⋅": "times", "∗": "times", "÷": "divided by", "∘": "composed with",
           "=": "equals", "≠": "is not equal to", "<": "is less than", ">": "is greater than", "≤": "is at most", "≥": "is at least", "⩽": "is at most", "⩾": "is at least",
           "≈": "is about", "∼": "is like", "≃": "is about", "≅": "is congruent to", "≡": "is equivalent to", "∝": "is proportional to", "≪": "is much less than",
           "≫": "is much greater than", "≔": "is defined as", "≜": "is defined as", "∈": "in", "∉": "not in", "∋": "contains", "⊂": "is a subset of", "⊆": "is a subset of",
           "⊃": "contains", "⊇": "contains", "∪": "union", "∩": "intersection", "∖": "without", "∧": "and", "∨": "or", "⊕": "exclusive or", "⊗": "tensor", "¬": "not",
           "∀": "for all", "∃": "there is", "∄": "there is no", "⇒": "implies", "⟹": "implies", "⇐": "follows from", "⟸": "follows from", "⇔": "if and only if",
           "⟺": "if and only if", "→": "goes to", "⟶": "goes to", "↦": "maps to", "←": "gets", "↔": "both ways with", "⇌": "in balance with", "⊢": "proves", "⊨": "satisfies",
           "∴": "therefore", "∵": "because", "∞": "infinity", "∂": "partial", "∇": "nabla", "∅": "the empty set", "∥": "is parallel to", "⊥": "is perpendicular to",
           "∠": "angle", "△": "triangle", "ℏ": "h bar", "ℓ": "l", "°": "degrees", "%": "percent", "/": "over", "…": "and so on", "⋯": "and so on", "′": "prime", "!": "factorial",
           "†": "dagger", "ℜ": "real part", "ℑ": "imaginary part", "ℝ": "the real numbers", "ℕ": "the natural numbers", "ℤ": "the integers", "∣": "given",
           "□": "", "■": "", "⟨": "", "⟩": "", "√": "the square root of", ":": ",", ";": ",", ",": ","},
    "pt": {"+": "mais", "−": "menos", "±": "mais ou menos", "∓": "menos ou mais", "×": "vezes", "⋅": "vezes", "∗": "vezes", "÷": "dividido por", "∘": "composta com",
           "=": "é igual a", "≠": "é diferente de", "<": "é menor que", ">": "é maior que", "≤": "é no máximo", "≥": "é no mínimo", "⩽": "é no máximo", "⩾": "é no mínimo",
           "≈": "é cerca de", "∼": "é como", "≃": "é cerca de", "≅": "é congruente a", "≡": "é equivalente a", "∝": "é proporcional a", "≪": "é muito menor que",
           "≫": "é muito maior que", "≔": "é definido como", "≜": "é definido como", "∈": "em", "∉": "fora de", "∋": "contém", "⊂": "é subconjunto de", "⊆": "é subconjunto de",
           "⊃": "contém", "⊇": "contém", "∪": "união", "∩": "interseção", "∖": "sem", "∧": "e", "∨": "ou", "⊕": "ou exclusivo", "⊗": "tensor", "¬": "não",
           "∀": "para todo", "∃": "existe", "∄": "não existe", "⇒": "implica", "⟹": "implica", "⇐": "segue de", "⟸": "segue de", "⇔": "se e somente se",
           "⟺": "se e somente se", "→": "vai para", "⟶": "vai para", "↦": "leva a", "←": "recebe", "↔": "nos dois sentidos com", "⇌": "em equilíbrio com", "⊢": "prova", "⊨": "satisfaz",
           "∴": "portanto", "∵": "porque", "∞": "infinito", "∂": "parcial", "∇": "nabla", "∅": "o conjunto vazio", "∥": "é paralelo a", "⊥": "é perpendicular a",
           "∠": "ângulo", "△": "triângulo", "ℏ": "h barra", "ℓ": "l", "°": "graus", "%": "por cento", "/": "sobre", "…": "e assim por diante", "⋯": "e assim por diante", "′": "linha",
           "!": "fatorial", "†": "adaga", "ℜ": "parte real", "ℑ": "parte imaginária", "ℝ": "os números reais", "ℕ": "os números naturais", "ℤ": "os inteiros", "∣": "dado",
           "□": "", "■": "", "⟨": "", "⟩": "", "√": "a raiz quadrada de", ":": ",", ";": ",", ",": ","},
}
_GREEK = {
    "en": dict(zip("αβγδεϵζηθϑικλμνξοπϖρϱσςτυφϕχψωΓΔΘΛΞΠΣΥΦΨΩ",
                   "alpha beta gamma delta epsilon epsilon zeta eta theta theta iota kappa lambda mu nu xi omicron pi pi rho rho sigma sigma tau upsilon phi phi chi psi omega "
                   "gamma delta theta lambda xi pi sigma upsilon phi psi omega".split())),
    "pt": dict(zip("αβγδεϵζηθϑικλμνξοπϖρϱσςτυφϕχψωΓΔΘΛΞΠΣΥΦΨΩ",
                   "alfa beta gama delta épsilon épsilon zeta eta teta teta iota capa lambda mi ni csi ômicron pi pi rô rô sigma sigma tau ípsilon fi fi qui psi ômega "
                   "gama delta teta lambda csi pi sigma ípsilon fi psi ômega".split())),
}
_NAMES = {
    "en": {"sin": "sine", "cos": "cosine", "tan": "tangent", "cot": "cotangent", "sec": "secant", "csc": "cosecant", "arcsin": "arc sine", "arccos": "arc cosine",
           "arctan": "arc tangent", "sinh": "hyperbolic sine", "cosh": "hyperbolic cosine", "tanh": "hyperbolic tangent", "log": "log", "ln": "natural log", "lg": "log", "exp": "exp",
           "lim": "the limit", "max": "the maximum", "min": "the minimum", "sup": "the supremum", "inf": "the infimum", "det": "the determinant of", "gcd": "g c d", "deg": "degree",
           "mod": "mod", "dim": "dimension of", "ker": "kernel of", "Pr": "the probability", "argmax": "arg max", "argmin": "arg min", "rank": "rank", "tr": "trace"},
    "pt": {"sin": "seno", "cos": "cosseno", "tan": "tangente", "cot": "cotangente", "sec": "secante", "csc": "cossecante", "arcsin": "arco seno", "arccos": "arco cosseno",
           "arctan": "arco tangente", "sinh": "seno hiperbólico", "cosh": "cosseno hiperbólico", "tanh": "tangente hiperbólica", "log": "logaritmo", "ln": "logaritmo natural",
           "lg": "logaritmo", "exp": "exponencial", "lim": "o limite", "max": "o máximo", "min": "o mínimo", "sup": "o supremo", "inf": "o ínfimo", "det": "o determinante de",
           "gcd": "m d c", "deg": "grau", "mod": "mod", "dim": "dimensão de", "ker": "núcleo de", "Pr": "a probabilidade", "argmax": "arg max", "argmin": "arg min",
           "rank": "posto", "tr": "traço", "sen": "seno", "tg": "tangente"},
}
_LARGE = {
    "en": {"∑": "the sum", "∏": "the product", "∐": "the coproduct", "∫": "the integral", "∬": "the double integral", "∭": "the triple integral", "∮": "the closed integral",
           "⋃": "the union", "⋂": "the intersection", "⋁": "the disjunction", "⋀": "the conjunction", "⨁": "the direct sum", "⨂": "the tensor product"},
    "pt": {"∑": "a soma", "∏": "o produto", "∐": "o coproduto", "∫": "a integral", "∬": "a integral dupla", "∭": "a integral tripla", "∮": "a integral fechada",
           "⋃": "a união", "⋂": "a interseção", "⋁": "a disjunção", "⋀": "a conjunção", "⨁": "a soma direta", "⨂": "o produto tensorial"},
}
_WORDS = {
    "en": {"squared": "squared", "cubed": "cubed", "to the": "to the", "all": "all", "sub": "sub", "over": "over", "root": "the square root of", "cube": "the cube root of",
           "nth": "the root of order {} of", "from": "from", "to": "to", "of": "of", "times": "times", "vector": "vector", "hat": "hat", "bar": "bar", "dot": "dot", "ddot": "double dot",
           "tilde": "tilde", "abs": "the absolute value of", "norm": "the norm of", "such": "such that", "matrix": "a {} by {} matrix", "choose": "choose", "for": "over", "as": "as",
           "base": "base", "inverse": "inverse", "transposed": "transposed", "star": "star", "floor": "the floor of", "ceil": "the ceiling of", "then": "then", "goes": "goes to",
           "yields": "gives", "with": "with"},
    "pt": {"squared": "ao quadrado", "cubed": "ao cubo", "to the": "elevado a", "all": "tudo", "sub": "índice", "over": "sobre", "root": "a raiz quadrada de", "cube": "a raiz cúbica de",
           "nth": "a raiz de ordem {} de", "from": "de", "to": "até", "of": "de", "times": "vezes", "vector": "vetor", "hat": "chapéu", "bar": "barra", "dot": "ponto", "ddot": "dois pontos",
           "tilde": "til", "abs": "o módulo de", "norm": "a norma de", "such": "tal que", "matrix": "uma matriz {} por {}", "choose": "escolhe", "for": "sobre", "as": "quando",
           "base": "na base", "inverse": "inverso", "transposed": "transposta", "star": "estrela", "floor": "o piso de", "ceil": "o teto de", "then": "depois", "goes": "tende a",
           "yields": "forma", "with": "com"},
}
_HALVES = {"en": {("1", "2"): "one half", ("1", "3"): "one third", ("2", "3"): "two thirds", ("1", "4"): "one quarter", ("3", "4"): "three quarters"},
           "pt": {("1", "2"): "um meio", ("1", "3"): "um terço", ("2", "3"): "dois terços", ("1", "4"): "um quarto", ("3", "4"): "três quartos"}}
_ON_SCREEN = {"en": "the formula on the screen", "pt": "a fórmula na tela"}
_FUNCTIONS = set("fghFGHPEuyφψΓζϕΨΦ")
_JOINED = re.compile(r"\b((?:a|de|em) (?:a|os|o)) (raiz|integral|soma|união|interseção|norma|fórmula|probabilidade|produto|limite|módulo|máximo|mínimo|supremo|ínfimo|"
                     r"determinante|piso|teto|conjunto|inteiros|números)\b")
_UNIT = re.compile(r"[A-Za-zµ°Ω/⋅·²³⁻¹]+")


class _Voice:
    def __init__(self, lang: str) -> None:
        self.L = "pt" if (lang or "").lower().startswith("pt") else "en"
        self.signs, self.greek, self.names, self.large, self.w = _SIGNS[self.L], _GREEK[self.L], _NAMES[self.L], _LARGE[self.L], _WORDS[self.L]

    # -- runs -----------------------------------------------------------------------------------------------------
    def row(self, items, given: str = "∣") -> str:
        items = [i for i in items if not isinstance(i, tex.Tag)]
        out: list[str] = []
        k, counted = 0, False                                        # counted: after "for all", "there is"
        reaction = any(isinstance(_base(i), tex.Words) and not _base(i).face.startswith("ui") for i in items)
        while k < len(items):
            item = items[k]
            if counted and tex.atom_class(item) == tex.REL:           # "for all x greater than 0"
                out.append(re.sub(r"^(?:is|é) ", "", self.one(item)))
                counted, k = False, k + 1
                continue
            counted = counted or _char(item) in ("∀", "∃", "∄")
            if reaction and _char(item) in ("→", "⟶"):
                out.append(self.w["yields"])
                k += 1
                continue
            if _digit(item):                                         # digits stand together: 9.81
                number = ""
                while k < len(items) and _digit(items[k]):
                    number += items[k].char
                    k += 1
                if number not in (".", ","):
                    out.append(number)
                if k < len(items) and isinstance(items[k], tex.Script) and _digit(items[k].base):
                    out[-1] += items[k].base.char                     # 10^{12}: the last digit carries the exponent
                    out.append(self.hung(items[k], ""))
                    k += 1
                continue
            unit, after = self.unit(items, k)
            if unit:
                out.append(unit)
                k = after
                continue
            if _char(item) in ("∣", "∥") and tex.atom_class(item) in (tex.ORD, tex.OPEN):       # |x|
                end = next((j for j in range(k + 1, len(items)) if _char(_base(items[j])) == _char(item)), None)
                if end is not None and end > k + 1:
                    out.append(f"{self.w['abs' if _char(item) == '∣' else 'norm']} {self.row(items[k + 1:end])}")
                    if isinstance(items[end], tex.Script):
                        out.append(self.hung(items[end], ""))
                    k = end + 1
                    continue
            if tex.atom_class(item) == tex.OPEN or _char(item) in ("(", "["):
                end = _closing(items, k)
                if end is not None:
                    inside = items[k + 1:end]
                    words = self.row(inside, self.w["such"] if _char(item) == "{" else given)
                    before = _base(items[k - 1]) if k else None
                    out.append(self.called(before, inside, words))
                    if isinstance(items[end], tex.Script):
                        out.append(self.power(items[end], len(words.split()) > 1))
                    k = end + 1
                    follows = _char(_base(next((i for i in items[k:] if not isinstance(i, tex.Space)), None)))
                    if follows.isalpha() and follows != "d":
                        out.append(self.w["times"])
                    continue
            if _char(item) == "∣" or isinstance(item, tex.Middle):
                out.append(given if given != "∣" else self.signs["∣"])
            else:
                out.append(self.one(item))
            k += 1
        return " ".join(x for x in out if x)

    def called(self, before, inside, words: str) -> str:
        """What stands in brackets: an argument, a factor, or only something held together."""
        if not words:
            return ""
        name = _char(before)
        several = any(tex.atom_class(i) in (tex.BIN, tex.REL) for i in inside)
        if isinstance(before, tex.Name):
            return words if not several else f"{self.w['of']} {words},"
        if name in _FUNCTIONS or name.isalpha() and not several:
            return f"{self.w['of']} {words}" + ("," if several else "")
        if before is not None and (name.isalnum() or name in (")", "]")):
            return f"{self.w['times']} {words},"
        return f"{words}," if several else words

    def unit(self, items, k: int) -> tuple[str, int]:
        """m/s^2 in upright letters after a number: as people write it, the voice knows units."""
        if k == 0 or not _digit(_last(items[:k])):
            return "", k
        text, j = "", k
        while j < len(items):
            item = items[j]
            if isinstance(item, tex.Space):
                j += 1
                continue
            inside = item.items if isinstance(item, tex.Row) else (item,)
            if not inside or not all(_upright(_base(i)) or _char(_base(i)) in ("/", "⋅") for i in inside) or not (text or _upright(_base(inside[0]))):
                break
            for i in inside:
                base = _base(i)
                text += base.text.strip() if isinstance(base, tex.Words) else base.char
                if isinstance(i, tex.Script):
                    text += {"2": "²", "3": "³", "−1": "⁻¹", "−2": "⁻²"}.get("".join(_char(x) for x in _items(i.sup)), "")
            j += 1
        text = text.replace("⋅", "·")
        return (text, j) if text and _UNIT.fullmatch(text) and len(text) < 9 else ("", k)

    # -- one thing --------------------------------------------------------------------------------------------------
    def one(self, n) -> str:
        if n is None:
            return ""
        if isinstance(n, tex.Row):
            return self.row(n.items)
        if isinstance(n, tex.Sym):
            if n.char in self.greek:
                return self.greek[n.char]
            if n.face == "bb" and n.char in "RNZ":
                return self.signs[{"R": "ℝ", "N": "ℕ", "Z": "ℤ"}[n.char]]
            return self.signs.get(n.char, n.char if n.char.isalnum() or n.char == "." else "")
        if isinstance(n, (tex.Large, tex.Middle, tex.Big)):
            return self.large.get(n.char, self.signs.get(n.char, ""))
        if isinstance(n, tex.Name):
            return self.names.get(n.text, n.text)
        if isinstance(n, tex.Words):
            return "" if n.text.startswith("\\") else n.text.strip()
        if isinstance(n, tex.Script):
            return self.script(n)
        if isinstance(n, tex.Frac):
            return self.frac(n)
        if isinstance(n, tex.Root):
            index = self.one(n.index)
            return f"{self.w['root'] if index in ('', '2') else self.w['cube'] if index == '3' else self.w['nth'].format(index)} {self.one(n.body)}"
        if isinstance(n, tex.Accent):
            words = self.one(n.body)
            if n.mark in ("vec", "over-right"):
                return f"{self.w['vector']} {words}"
            key = {"wide-hat": "hat", "wide-tilde": "tilde", "over": "bar"}.get(n.mark, n.mark)
            return f"{words} {self.w[key]}" if key in self.w and len(words.split()) < 3 else words
        if isinstance(n, tex.Fence):
            return self.fence(n)
        if isinstance(n, tex.Grid):
            return self.grid(n)
        if isinstance(n, tex.Stack):
            return self.one(n.base)
        if isinstance(n, tex.Arrow):
            return self.signs.get(n.char, "")
        if isinstance(n, (tex.Style, tex.Tint, tex.Boxed)):
            return self.one(n.body)
        return ""

    def fence(self, n: tex.Fence) -> str:
        words = self.row(_items(n.body), self.w["such"] if n.left == "{" else "∣")
        lead = {("∣", "∣"): "abs", ("∥", "∥"): "norm", ("⌊", "⌋"): "floor", ("⌈", "⌉"): "ceil"}.get((n.left, n.right))
        return f"{self.w[lead]} {words}" if lead else words

    def frac(self, n: tex.Frac) -> str:
        top, low = self.one(n.num), self.one(n.den)
        if not n.rule:
            return f"{top} {self.w['choose']} {low}"
        if (top, low) in _HALVES[self.L]:
            return _HALVES[self.L][(top, low)]
        long = len(top.split()) > 3
        return f"{top}{',' if long else ''} {self.w['over']} {low}" + ("," if len(low.split()) > 3 else "")

    def script(self, n: tex.Script) -> str:
        base = n.base
        if isinstance(base, tex.Large) or isinstance(base, tex.Name) and base.limits:
            return self.bounds(base, n.sub, n.sup)
        if isinstance(base, tex.Accent) and base.mark.endswith("brace"):
            label = self.one(n.sub if n.sub is not None else n.sup)
            return f"{self.one(base)}, {label}," if label else self.one(base)
        words = self.one(base)
        if isinstance(base, tex.Name):
            if self.one(n.sup) in ("−1", f"{self.signs['−']} 1"):
                return f"{self.w['inverse']} {words}" if self.L == "en" else f"{words} {self.w['inverse']}"
            if n.sub is not None:
                words += f" {self.w['base']} {self.one(n.sub)}"
                return f"{words} {self.power(tex.Script(base, n.sup), False)}".strip() + ("" if n.sup is not None else f" {self.w['of']}")
        return f"{words} {self.hung(n, words)}".strip()

    def hung(self, n: tex.Script, words: str) -> str:
        out = []
        if n.sub is not None:
            low = self.one(n.sub)
            chemical = isinstance(n.base, tex.Words) and low.isdigit() or isinstance(n.sub, (tex.Words,)) and not low.isdigit()
            out.append(low if chemical or not low else f"{self.w['sub']} {low}")
        if n.sup is not None:
            out.append(self.power(n, len(words.split()) > 2))
        return " ".join(x for x in out if x)

    def power(self, n: tex.Script, several: bool) -> str:
        if n.sup is None:
            return ""
        up = self.one(n.sup)
        lead = f"{self.w['all']} " if several else ""
        first = _char(_items(n.sup)[0]) if _items(n.sup) else ""
        if up == "2":
            return lead + self.w["squared"]
        if up == "3":
            return lead + self.w["cubed"]
        if first == "′":
            return " ".join([self.signs["′"]] * sum(_char(i) == "′" for i in _items(n.sup)))
        if first in ("∘", "°"):
            return self.signs["°"]
        if first in ("∗", "⋆", "†"):
            return self.w["star"] if first != "†" else self.signs["†"]
        if len(_items(n.sup)) == 1 and (first == "T" or first == "⊤"):
            return self.w["transposed"]
        if isinstance(n.sup, tex.Words) and n.sup.text[-1:] in "+−":                   # an ion's charge
            return n.sup.text.replace("−", f" {self.signs['−']}").replace("+", f" {self.signs['+']}").strip()
        return f"{lead}{self.w['to the']} {up}" if up else ""

    def bounds(self, base, low, high) -> str:
        words, w = self.one(base), self.w
        under, over = self.one(low).replace("é igual a", "igual a"), self.one(high)
        if isinstance(base, tex.Name) and base.text.startswith("lim"):
            under = under.replace(self.signs["→"], w["goes"])
            return f"{words} {w['as']} {under} {w['of']}" if under else f"{words} {w['of']}"
        if under and over:
            return f"{words} {w['from']} {under} {w['to']} {over} {w['of']}"
        if under or over:
            return f"{words} {w['for']} {under or over} {w['of']}"
        return f"{words} {w['of']}"

    def grid(self, n: tex.Grid) -> str:
        rows = [[self.one(c) for c in r] for r in n.rows]
        wide = max(map(len, rows))
        if n.kind in ("matrix", "small") and (n.left or n.right or wide > 2):
            return self.w["matrix"].format(len(rows), wide)
        return f", {self.w['then'] + ' ' if n.kind == 'aligned' else ''}".join(" ".join(c for c in r if c) for r in rows)


def _char(n) -> str:
    return n.char if isinstance(n, (tex.Sym, tex.Middle)) else ""


def _digit(n) -> bool:
    return isinstance(n, tex.Sym) and (n.char.isdigit() or n.char in ".," and n.cls == tex.ORD)


def _upright(n) -> bool:
    return isinstance(n, tex.Sym) and n.face == "rm" and (n.char.isalpha() or n.char == "/") or \
        isinstance(n, tex.Words) and n.face.startswith("ui") and bool(_UNIT.fullmatch(n.text.strip()))


def _base(n):
    return n.base if isinstance(n, tex.Script) else n


def _items(n) -> tuple:
    return n.items if isinstance(n, tex.Row) else () if n is None else (n,)


def _last(items):
    return next((i for i in reversed(items) if not isinstance(i, tex.Space)), None)


def _closing(items, k: int):
    deep = 0
    for j in range(k, len(items)):
        cls = tex.atom_class(_base(items[j]))
        deep += (cls == tex.OPEN) - (cls == tex.CLOSE and _char(_base(items[j])) not in ("!", "?"))
        if not deep:
            return j if j > k else None
    return None


@lru_cache(maxsize=256)
def say(source: str, lang: str = "en") -> str:
    """The words of a formula, or that it is on the screen when nobody would want to hear it whole."""
    voice = _Voice(lang)
    try:
        words = voice.one(tex.parse(source))
    except (RecursionError, AttributeError, KeyError, IndexError, ValueError):
        words = ""
    words = re.sub(r"\s+([,.])", r"\1", " ".join(words.split()))
    words = re.sub(r",(?:\s*,)+", ",", words).strip(" ,")
    if voice.L == "pt":                                             # a + o = ao, de + a = da, em + os = nos
        words = _JOINED.sub(lambda m: {"a a": "à", "a o": "ao", "de a": "da", "de o": "do", "em a": "na", "em o": "no", "em os": "nos",
                                       "de os": "dos", "a os": "aos"}[m.group(1)] + " " + m.group(2), words)
    return words if words and len(words.split()) <= MOST else _ON_SCREEN[voice.L] if source.strip() else ""
