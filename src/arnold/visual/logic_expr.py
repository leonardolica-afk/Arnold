"""Boolean formulas: "A and (B or not C)", "A·B + C'", "(p -> q) & !r" become a tree, a truth table and TeX.

The Python twin of the reader in ``web/r_logic.js``. Nothing is evaluated as code. Operators, from the
loosest to the tightest: ``<->`` (iff), ``->`` (implies), or/nor, xor/xnor, and/nand, not (also ``!`` ``~`` ``¬``
in front, or ``'`` behind). ``0``/``1`` and ``true``/``false`` are constants.
"""
from __future__ import annotations

import re
from itertools import product
from typing import Any, Iterable

MAX_LENGTH, MAX_DEPTH = 200, 30


class LogicError(ValueError):
    """The text is not a boolean formula this reader knows (the message is safe to show)."""


_WORDS = {"and": "and", "e": "and", "or": "or", "ou": "or", "not": "not", "nao": "not", "não": "not", "xor": "xor", "nand": "nand", "nor": "nor",
          "xnor": "xnor", "implies": "->", "iff": "<->"}
_SIGNS = {"&": "and", "&&": "and", "*": "and", "·": "and", "∧": "and", ".": "and", "|": "or", "||": "or", "+": "or", "∨": "or", "^": "xor", "⊕": "xor",
          "!": "not", "~": "not", "¬": "not", "'": "'", "->": "->", "=>": "->", "→": "->", "⇒": "->", "<->": "<->", "<=>": "<->", "↔": "<->", "⇔": "<->",
          "(": "(", ")": ")"}
_TOKEN = re.compile(r"\s*(?:([^\W\d_][\w]*)|([01])(?!\w)|(<->|<=>|->|=>|&&|\|\||[&|^!~'()*+.·∧∨⊕¬→⇒↔⇔]))")


def _tokens(text: Any, names: Iterable[str]) -> list[tuple[str, Any]]:
    s = str("" if text is None else text).strip()
    if not s:
        raise LogicError("write a formula")
    if len(s) > MAX_LENGTH:
        raise LogicError("the formula is too long")
    known = {n.lower(): n for n in names}
    exact = set(names)
    out: list[tuple[str, Any]] = []
    pos = 0

    def ends() -> bool:
        return bool(out) and (out[-1][0] in ("var", "const") or out[-1] in (("op", ")"), ("op", "'")))

    def put(kind: str, value: Any) -> None:
        if ends() and (kind in ("var", "const") or (kind == "op" and value in ("(", "not"))):
            out.append(("op", "and"))            # AB and A(B+C): written side by side means "and"
        out.append((kind, value))

    while pos < len(s):
        m = _TOKEN.match(s, pos)
        if not m:
            left = s[pos:].strip()
            if not left:
                break
            raise LogicError(f"unexpected {left[0]}")
        pos = m.end()
        if m[1]:
            w = m[1]
            low = w.lower()
            if w in exact:
                put("var", w)
            elif low in _WORDS and low not in known:
                put("op", _WORDS[low])
            elif low in ("true", "false"):
                put("const", low == "true")
            elif low in known:
                put("var", known[low])
            elif all(c in exact for c in w):     # "AB": one letter per input
                for c in w:
                    put("var", c)
            else:
                raise LogicError(f"unknown name {w[:16]}")
        elif m[2]:
            put("const", m[2] == "1")
        else:
            put("op", _SIGNS[m[3]])
    return out


def parse(text: Any, names: Iterable[str]) -> tuple:
    t = _tokens(text, list(names))
    i = depth = 0

    def at(*ops: str) -> str | None:
        return t[i][1] if i < len(t) and t[i][0] == "op" and t[i][1] in ops else None

    def left(ops: tuple, below):
        nonlocal i
        a = below()
        while op := at(*ops):
            i += 1
            a = (op, a, below())
        return a

    def iff():
        return left(("<->",), implies)

    def implies():
        nonlocal i
        a = either()
        if at("->"):                             # a -> b -> c is a -> (b -> c)
            i += 1
            return ("->", a, implies())
        return a

    def either():
        return left(("or", "nor"), exclusive)

    def exclusive():
        return left(("xor", "xnor"), both)

    def both():
        return left(("and", "nand"), unary)

    def unary():
        nonlocal i, depth
        if at("not"):
            i += 1
            depth += 1
            if depth > MAX_DEPTH:
                raise LogicError("the formula is too deep")
            a = ("not", unary())
            depth -= 1
            return a
        a = atom()
        while at("'"):
            i += 1
            a = ("not", a)
        return a

    def atom():
        nonlocal i, depth
        if i >= len(t):
            raise LogicError("the formula is not finished")
        kind, value = t[i]
        if kind in ("var", "const"):
            i += 1
            return (kind, value)
        if value == "(":
            i += 1
            depth += 1
            if depth > MAX_DEPTH:
                raise LogicError("the formula is too deep")
            a = iff()
            depth -= 1
            if not at(")"):
                raise LogicError("the formula is not finished")
            i += 1
            return a
        raise LogicError(f"unexpected {value}")

    tree = iff()
    if i < len(t):
        raise LogicError(f"unexpected {t[i][1]}")
    return tree


def value(tree: tuple, inputs: dict[str, bool]) -> bool:
    op = tree[0]
    if op == "var":
        return bool(inputs[tree[1]])
    if op == "const":
        return tree[1]
    if op == "not":
        return not value(tree[1], inputs)
    a, b = value(tree[1], inputs), value(tree[2], inputs)
    return {"and": a and b, "or": a or b, "xor": a != b, "nand": not (a and b), "nor": not (a or b), "xnor": a == b, "->": (not a) or b,
            "<->": a == b}[op]


def table(tree: tuple, names: Iterable[str]) -> list[tuple[tuple[bool, ...], bool]]:
    names = list(names)
    return [(row, value(tree, dict(zip(names, row)))) for row in product((False, True), repeat=len(names))]


def names_in(text: str) -> list[str]:
    """The inputs a formula seems to use, in order: its names that are not operators."""
    out: list[str] = []
    for w in re.findall(r"[^\W\d_]\w*", text):
        if (w.lower() not in _WORDS or (len(w) == 1 and w.isupper())) and w.lower() not in ("true", "false") and w not in out:
            out.append(w)
    return out


_TEX = {"and": r"\land", "or": r"\lor", "xor": r"\oplus", "->": r"\to", "<->": r"\leftrightarrow"}
_RANK = {"<->": 1, "->": 2, "or": 3, "nor": 3, "xor": 4, "xnor": 4, "and": 5, "nand": 5, "not": 6}


def tex(tree: tuple) -> str:
    op = tree[0]
    if op == "var":
        return tree[1] if len(tree[1]) == 1 else r"\mathrm{" + tree[1].replace("_", r"\_") + "}"
    if op == "const":
        return "1" if tree[1] else "0"

    # brackets where the rules need them, and around "and" inside "or", where readers do
    def wrap(x: tuple, least: float) -> str:
        helps = op in ("or", "xor") and x[0] in ("and", "xor") and x[0] != op
        return f"({tex(x)})" if helps or _RANK.get(x[0], 9) < least else tex(x)
    if op == "not":
        return r"\lnot " + wrap(tree[1], 6)
    if op in ("nand", "nor", "xnor"):
        inner = {"nand": "and", "nor": "or", "xnor": "xor"}[op]
        return r"\overline{" + tex((inner, tree[1], tree[2])) + "}"
    r = _RANK[op]
    return f"{wrap(tree[1], r + (op == '->') * 0.5)} {_TEX[op]} {wrap(tree[2], r if op in ('->', 'and', 'or', 'xor') else r + 0.5)}"


def text(tree: tuple) -> str:
    """The formula in plain English operators ("A and (B or not C)"), whatever signs or language it was written in."""
    op = tree[0]
    if op in ("var", "const"):
        return tree[1] if op == "var" else "1" if tree[1] else "0"
    wrap = lambda x: text(x) if x[0] in ("var", "const", "not") else f"({text(x)})"  # noqa: E731
    return f"not {wrap(tree[1])}" if op == "not" else f"{wrap(tree[1])} {op} {wrap(tree[2])}"
