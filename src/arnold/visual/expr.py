"""Formulas: a small, safe reader for maths typed by the user or written by a model.

The Python twin of ``web/expr.js`` (the visual page's reader). Both turn text into a tree and the tree into a
function, TeX or Python text; nothing is ever evaluated as code. ``tests/fixtures/expr_cases.json`` holds both
to the same grammar and results:

    + - * / ^ (or **), unary minus, ( ), |x|, x² x³, implicit products (2x, 3sin(x), (x+1)(x-1), kx),
    comparisons < > <= >= == != and "and", "or", "not" (1 or 0), functions of one to five arguments,
    pi, e, tau, and Greek letters for names (θ is theta).

``compile(text, names)`` gives a function of floats that returns ``nan`` or ``inf`` instead of raising.
"""
from __future__ import annotations

import math
import re
from typing import Any, Callable, Iterable

MAX_LENGTH = 200
MAX_DEPTH = 40
NAN, INF = math.nan, math.inf


class ExprError(ValueError):
    """The text is not a formula this reader knows (the message is safe to show)."""


def _safe(fn: Callable) -> Callable:
    def run(*a):
        try:
            v = fn(*a)
        except (ValueError, ZeroDivisionError):
            return NAN
        except OverflowError:
            return INF
        return v if isinstance(v, (int, float)) else NAN
    return run


def _divide(a: float, b: float) -> float:
    if b:
        return a / b
    return NAN if not a or a != a else math.copysign(INF, a) * math.copysign(1.0, b)


def _power(a: float, b: float) -> float:
    if not a and b < 0:
        return INF
    try:
        v = float(a) ** b
    except OverflowError:
        return INF
    except (ValueError, ZeroDivisionError):
        return NAN
    return v if isinstance(v, float) else NAN


def _log(fn: Callable) -> Callable:
    return lambda x: -INF if x == 0 else fn(x)


F: dict[str, tuple[int, int, Callable]] = {
    "sin": (1, 1, math.sin), "cos": (1, 1, math.cos), "tan": (1, 1, math.tan), "asin": (1, 1, math.asin),
    "acos": (1, 1, math.acos), "atan": (1, 1, math.atan), "sinh": (1, 1, math.sinh), "cosh": (1, 1, math.cosh),
    "tanh": (1, 1, math.tanh), "exp": (1, 1, math.exp), "ln": (1, 1, _log(math.log)), "log": (1, 1, _log(math.log)),
    "log10": (1, 1, _log(math.log10)), "log2": (1, 1, _log(math.log2)), "sqrt": (1, 1, math.sqrt),
    "cbrt": (1, 1, math.cbrt), "abs": (1, 1, abs), "floor": (1, 1, math.floor), "ceil": (1, 1, math.ceil),
    "round": (1, 1, lambda x: math.floor(x + 0.5)), "sign": (1, 1, lambda x: (x > 0) - (x < 0) if x == x else NAN),
    "sec": (1, 1, lambda x: 1 / math.cos(x)), "csc": (1, 1, lambda x: _divide(1, math.sin(x))),
    "cot": (1, 1, lambda x: _divide(1, math.tan(x))), "step": (1, 1, lambda x: 1 if x >= 0 else 0),
    "sinc": (1, 1, lambda x: 1 if x == 0 else math.sin(x) / x), "min": (2, 5, min), "max": (2, 5, max),
    "mod": (2, 2, lambda a, b: a - b * math.floor(a / b)), "hypot": (2, 2, math.hypot), "atan2": (2, 2, math.atan2),
    "pow": (2, 2, _power), "clamp": (3, 3, lambda x, a, b: a if x < a else b if x > b else x),
    "if": (3, 3, lambda c, a, b: a if c else b),
}
ALIAS = {"sen": "sin", "tg": "tan", "arcsin": "asin", "arccos": "acos", "arctan": "atan", "raiz": "sqrt", "se": "if",
         "sgn": "sign", "heaviside": "step"}
CONST = {"pi": math.pi, "e": math.e, "tau": 2 * math.pi}
GREEK = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon", "θ": "theta", "κ": "kappa",
         "λ": "lambda", "μ": "mu", "ν": "nu", "ρ": "rho", "σ": "sigma", "τ": "tau", "φ": "phi", "ω": "omega",
         "π": "pi", "Ω": "Omega"}
_TOKEN = re.compile(r"\s*(?:(\d+(?:\.\d*)?(?:[eE][+-]?\d+)?|\.\d+)|([A-Za-z_][A-Za-z0-9_]*)|"
                    r"(\*\*|<=|>=|==|!=|[-+*/^()|,<>²³]))", re.A)
_PLAIN = str.maketrans({"−": "-", "–": "-", "·": "*", "×": "*", "÷": "/", "√": " sqrt ", "≤": "<=", "≥": ">=", "≠": "!=",
                        **{c: f" {name} " for c, name in GREEK.items()}})


def _tokens(src: Any, names: Iterable[str]) -> list[tuple]:
    s = str("" if src is None else src).translate(_PLAIN).strip()
    if not s:
        raise ExprError("write a formula")
    if len(s) > MAX_LENGTH:
        raise ExprError("the formula is too long")
    known_names = set(names)
    out: list[tuple] = []

    def known(w: str) -> tuple | None:
        low = w.lower()
        if w in known_names:
            return ("var", w)
        if low in ("and", "or", "not"):
            return ("op", low)
        if low in F or low in ALIAS:
            return ("fn", ALIAS.get(low, low))
        if low in CONST:
            return ("num", CONST[low], low)
        if low in known_names:
            return ("var", low)
        return None

    def word(w: str) -> None:                    # "kx" or "sinx" without a space: the longest known pieces
        whole = known(w)
        if whole:
            out.append(whole)
            return
        rest, parts = w, []
        while rest:
            for n in range(len(rest), 0, -1):
                hit = known(rest[:n])
                if hit:
                    parts.append(hit)
                    rest = rest[n:]
                    break
            else:
                raise ExprError(f"unknown name {w[:16]}")
        out.extend(parts)

    pos = 0
    while pos < len(s):
        m = _TOKEN.match(s, pos)
        if not m:
            left = s[pos:].strip()
            if not left:
                break
            raise ExprError(f"unexpected {left[0]}")
        pos = m.end()
        if m[1] is not None:
            out.append(("num", float(m[1])))
        elif m[2] is not None:
            word(m[2])
        else:
            out.append(("op", "^" if m[3] == "**" else m[3]))

    full: list[tuple] = []                       # implicit products and the two sides of |x|
    bars = 0
    for t in out:
        p = full[-1] if full else None
        ends = bool(p) and (p[0] in ("num", "var") or (p[0] == "op" and p[1] in (")", "²", "³", "|]")))
        if t == ("op", "|"):
            if bars and ends:
                bars -= 1
                full.append(("op", "|]"))
                continue
            if ends:
                full.append(("op", "*"))
            bars += 1
            full.append(("op", "[|"))
            continue
        if ends and (t[0] in ("num", "var", "fn") or t == ("op", "(")):
            full.append(("op", "*"))
        full.append(t)
    return full


class _Parser:
    def __init__(self, tokens: list[tuple]) -> None:
        self.t, self.i, self.depth = tokens, 0, 0

    def at(self, op: str) -> bool:
        return self.i < len(self.t) and self.t[self.i][:2] == ("op", op)

    def fail(self) -> None:
        if self.i >= len(self.t):
            raise ExprError("the formula is not finished")
        raise ExprError("unexpected " + re.sub(r"[\[\]]", "", str(self.t[self.i][1])))

    def eat(self, op: str) -> None:
        if not self.at(op):
            self.fail()
        self.i += 1

    def deep(self, fn: Callable) -> tuple:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise ExprError("the formula is too deep")
        out = fn()
        self.depth -= 1
        return out

    def _left(self, ops: tuple, below: Callable) -> tuple:
        a = below()
        while any(self.at(o) for o in ops):
            op = self.t[self.i][1]
            self.i += 1
            a = ("bin", op, a, below())
        return a

    def either(self) -> tuple:
        return self._left(("or",), self.both)

    def both(self) -> tuple:
        return self._left(("and",), self.negated)

    def negated(self) -> tuple:
        if self.at("not"):
            self.i += 1
            return ("not", self.deep(self.negated))
        return self.compare()

    def compare(self) -> tuple:
        a = self.sum()
        for op in ("<", ">", "<=", ">=", "==", "!="):
            if self.at(op):
                self.i += 1
                return ("bin", op, a, self.sum())
        return a

    def sum(self) -> tuple:
        return self._left(("+", "-"), self.product)

    def product(self) -> tuple:
        return self._left(("*", "/"), self.unary)

    def unary(self) -> tuple:
        if self.at("-"):
            self.i += 1
            return ("neg", self.deep(self.unary))
        if self.at("+"):
            self.i += 1
            return self.deep(self.unary)
        a = self.postfix()
        if self.at("^"):
            self.i += 1
            return ("bin", "^", a, self.deep(self.unary))
        return a

    def postfix(self) -> tuple:
        a = self.atom()
        while self.at("²") or self.at("³"):
            a = ("bin", "^", a, ("num", 2.0 if self.t[self.i][1] == "²" else 3.0))
            self.i += 1
        return a

    def atom(self) -> tuple:
        if self.i >= len(self.t):
            self.fail()
        t = self.t[self.i]
        if t[0] in ("num", "var"):
            self.i += 1
            return t
        if t[0] == "fn":
            self.i += 1
            low, high, _ = F[t[1]]
            args: list[tuple] = []
            if self.at("("):
                self.i += 1
                args.append(self.deep(self.either))
                while self.at(","):
                    self.i += 1
                    args.append(self.deep(self.either))
                self.eat(")")
            elif low == 1:
                args.append(self.deep(self.unary))
            else:
                raise ExprError(f"{t[1]} needs brackets")
            if not low <= len(args) <= high:
                raise ExprError(f"{t[1]} takes {low if low == high else f'{low} to {high}'} values")
            return ("call", t[1], tuple(args))
        for left, right in (("(", ")"), ("[|", "|]")):
            if self.at(left):
                self.i += 1
                inner = self.deep(self.either)
                self.eat(right)
                return inner if left == "(" else ("call", "abs", (inner,))
        self.fail()
        raise AssertionError                     # pragma: no cover - fail() always raises


def parse(src: Any, names: Iterable[str] = ("x",)) -> tuple:
    p = _Parser(_tokens(src, names))
    tree = p.either()
    if p.i < len(p.t):
        p.fail()
    return tree


_OPS: dict[str, Callable] = {
    "+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b, "/": _divide, "^": _power,
    "<": lambda a, b: 1 if a < b else 0, ">": lambda a, b: 1 if a > b else 0, "<=": lambda a, b: 1 if a <= b else 0,
    ">=": lambda a, b: 1 if a >= b else 0, "==": lambda a, b: 1 if a == b else 0, "!=": lambda a, b: 1 if a != b else 0,
    "and": lambda a, b: 1 if a and b else 0, "or": lambda a, b: 1 if a or b else 0,
}


def _closure(n: tuple, at: dict[str, int]) -> Callable:
    if n[0] == "num":
        return lambda v, c=n[1]: c
    if n[0] == "var":
        return lambda v, k=at[n[1]]: v[k]
    if n[0] == "neg":
        inner = _closure(n[1], at)
        return lambda v: -inner(v)
    if n[0] == "not":
        inner = _closure(n[1], at)
        return lambda v: 0 if inner(v) else 1
    if n[0] == "call":
        fn, args = _safe(F[n[1]][2]), [_closure(a, at) for a in n[2]]
        if n[1] == "if":
            return lambda v: args[1](v) if args[0](v) else args[2](v)
        return lambda v: fn(*[a(v) for a in args])
    op, left, right = _OPS[n[1]], _closure(n[2], at), _closure(n[3], at)
    return lambda v: op(left(v), right(v))


def compile(src: Any, names: Iterable[str] = ("x",)) -> Callable[..., float]:  # noqa: A001 - mirrors expr.js
    """A function of the named values, in that order; ``.tree`` is the parsed formula."""
    names = tuple(names)
    tree = parse(src, names)
    run = _closure(tree, {n: i for i, n in enumerate(names)})

    def fn(*values: float) -> float:
        try:
            return float(run(values))
        except OverflowError:
            return INF
    fn.tree = tree                               # type: ignore[attr-defined]
    return fn


def uses(tree: Any, name: str) -> bool:
    if isinstance(tree, tuple) and tree and tree[0] == "var":
        return tree[1] == name
    return isinstance(tree, tuple) and any(uses(x, name) for x in tree if isinstance(x, tuple))


# -- the tree as TeX and as Python text ------------------------------------------------------------
_NAMES = {*GREEK.values()}
_RANK = {"or": 1, "and": 2, "<": 3, ">": 3, "<=": 3, ">=": 3, "==": 3, "!=": 3, "+": 4, "-": 4, "*": 5, "/": 5, "^": 7}


def _num(v: float) -> str:
    """A number the way JavaScript prints it after rounding to 12 figures."""
    r = float(f"{v:.12g}")
    if r == int(r) and abs(r) < 1e21:
        return str(int(r))
    s = repr(r)
    if "e" in s:
        m, e = s.split("e")
        k = int(e)
        if -7 < k < 0:                           # JavaScript writes 0.00001 in full
            return f"{r:.{len(m.replace('.', '').replace('-', '')) - 1 - k}f}"
        return f"{m.removesuffix('.0')}e{'+' if k > 0 else '-'}{abs(k)}"
    return s


def tex_name(s: str) -> str:
    m = re.fullmatch(r"([A-Za-z]+?)_?(\d+)", s)
    if m:
        return tex_name(m[1]) + "_{" + m[2] + "}"
    if s in _NAMES:
        return "\\" + s
    return s if len(s) == 1 else "\\mathrm{" + s.replace("_", "\\_") + "}"


def _rank(n: tuple) -> float:
    if n[0] == "bin":
        return 8 if n[1] == "/" else _RANK[n[1]]
    return {"neg": 4.5, "not": 2.5}.get(n[0], 9)


def tex(src: Any, names: Iterable[str] = ("x",)) -> str:
    n = src if isinstance(src, tuple) else parse(src, names)

    def wrap(x: tuple, least: float) -> str:
        return f"\\left({tex(x)}\\right)" if _rank(x) < least else tex(x)

    if n[0] == "num":
        return {"pi": "\\pi", "e": "e", "tau": "\\tau"}.get(n[2] if len(n) > 2 else "", "") or _num(n[1])
    if n[0] == "var":
        return tex_name(n[1])
    if n[0] == "neg":
        return "-" + wrap(n[1], 4.6)
    if n[0] == "not":
        return "\\lnot " + wrap(n[1], 9)
    if n[0] == "call":
        a, f = [tex(x) for x in n[2]], n[1]
        shape = {"sqrt": "\\sqrt{%s}", "cbrt": "\\sqrt[3]{%s}", "abs": "\\left|%s\\right|", "exp": "e^{%s}",
                 "floor": "\\lfloor %s \\rfloor", "ceil": "\\lceil %s \\rceil"}.get(f)
        if shape:
            return shape % a[0]
        op = {"log": "\\ln", "asin": "\\arcsin", "acos": "\\arccos", "atan": "\\arctan", "log10": "\\log_{10}",
              "log2": "\\log_{2}"}.get(f)
        if op is None:
            op = "\\" + f if f in ("sin", "cos", "tan", "sinh", "cosh", "tanh", "ln", "min", "max", "sec", "csc", "cot") \
                else "\\operatorname{" + f + "}"
        return op + "\\left(" + ",\\,".join(a) + "\\right)"
    o, left, right = n[1], n[2], n[3]
    if o == "/":
        return f"\\frac{{{tex(left)}}}{{{tex(right)}}}"
    if o == "^":
        base = f"\\left({tex(left)}\\right)" if left[0] in ("bin", "neg", "call") else tex(left)
        return f"{base}^{{{tex(right)}}}"
    if o == "*":
        a1, b1 = wrap(left, 5), wrap(right, 5)
        if b1[:1].isdigit() or right[0] == "neg":
            return a1 + " \\cdot " + b1
        return a1 + ("" if left[0] == "num" and len(left) < 3 else " ") + b1
    sym = {"<=": "\\le ", ">=": "\\ge ", "==": "=", "!=": "\\ne ", "and": "\\land ", "or": "\\lor ", "<": "\\lt ",
           ">": "\\gt "}.get(o, o)
    return f"{wrap(left, _RANK[o])} {sym} {wrap(right, _RANK[o] + 0.5)}"


_PY = {"ln": "np.log", "log": "np.log", "abs": "np.abs", "asin": "np.arcsin", "acos": "np.arccos", "atan": "np.arctan",
       "atan2": "np.arctan2", "min": "np.minimum", "max": "np.maximum", "mod": "np.mod", "clamp": "np.clip",
       "if": "np.where", "pow": "np.power"}


def python(src: Any, names: Iterable[str] = ("x",)) -> str:
    """The formula as NumPy text, to be read or copied (Arnold never runs it)."""
    n = src if isinstance(src, tuple) else parse(src, names)

    def wrap(x: tuple, least: float) -> str:
        if _rank(x) < least or (x[0] == "bin" and x[1] == "/" and least > 5):
            return f"({python(x)})"
        return python(x)

    if n[0] == "num":
        return {"pi": "np.pi", "e": "np.e", "tau": "2 * np.pi"}.get(n[2] if len(n) > 2 else "", "") or _num(n[1])
    if n[0] == "var":
        return "lam" if n[1] == "lambda" else n[1]
    if n[0] == "neg":
        return "-" + wrap(n[1], 4.6)
    if n[0] == "not":
        return f"np.logical_not({python(n[1])})"
    if n[0] == "call":
        a, f = ", ".join(python(x) for x in n[2]), n[1]
        if f in ("sec", "csc", "cot"):
            return f"1 / np.{ {'sec': 'cos', 'csc': 'sin', 'cot': 'tan'}[f]}({a})"
        if f == "step":
            return f"np.heaviside({a}, 1)"
        if f == "sinc":
            return f"np.sinc(({a}) / np.pi)"
        return f"{_PY.get(f, 'np.' + f)}({a})"
    o, left, right = n[1], n[2], n[3]
    if o in ("and", "or"):
        return f"np.logical_{o}({python(left)}, {python(right)})"
    if o == "^":
        if left[0] == "num" and len(left) > 2 and left[2] == "e":
            return f"np.exp({python(right)})"
        return f"{wrap(left, 8)}**{wrap(right, 8)}"
    if o == "/":
        return f"{wrap(left, 5)} / {wrap(right, 5.5)}"
    return f"{wrap(left, _RANK[o])} {o} {wrap(right, _RANK[o] + 0.5)}"
