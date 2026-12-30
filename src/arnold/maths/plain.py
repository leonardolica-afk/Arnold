"""A formula in one line of ordinary letters: x² + √(y)/2. For labels, titles and names, where nothing can be drawn."""
from __future__ import annotations

from . import tex
from .find import formulas

_UP = dict(zip("0123456789+−-=()niabcdefghjklmoprstuvwxyzT′", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁼⁽⁾ⁿⁱᵃᵇᶜᵈᵉᶠᵍʰʲᵏˡᵐᵒᵖʳˢᵗᵘᵛʷˣʸᶻᵀ′"))
_DOWN = dict(zip("0123456789+−-=()aehijklmnoprstuvx", "₀₁₂₃₄₅₆₇₈₉₊₋₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ"))
_OVER = {"hat": "\u0302", "bar": "\u0304", "vec": "\u20d7", "dot": "\u0307", "ddot": "\u0308", "tilde": "\u0303", "check": "\u030c"}
_HALVES = {("1", "2"): "½", ("1", "3"): "⅓", ("2", "3"): "⅔", ("1", "4"): "¼", ("3", "4"): "¾"}
_SETS = dict(zip("RNZQCPH", "ℝℕℤℚℂℙℍ"))


def _large(node) -> bool:
    return isinstance(node.base if isinstance(node, tex.Script) else node, tex.Large)


def _line(node, spaced: bool = True) -> str:
    if node is None:
        return ""
    if isinstance(node, tex.Row):
        out, last = [], None
        for item in node.items:
            word = _line(item, spaced)
            cls = tex.atom_class(item)
            if (isinstance(last, tex.Frac) and out[-1][-1:] not in _HALVES.values() or cls != tex.REL and _large(last)) and cls != tex.BIN:
                word = " " + word
            last = item
            out.append(f" {word} " if spaced and cls in (tex.REL, tex.BIN) else word + " " if cls == tex.PUNCT and spaced or isinstance(item, tex.Name) else word)
        return "".join(out)
    if isinstance(node, tex.Sym):
        if node.face == "bb" and node.char in _SETS:
            return _SETS[node.char]
        return {"∣": "|", "∥": "‖", "∗": "*"}.get(node.char, node.char)
    if isinstance(node, (tex.Words, tex.Name)):
        return node.text
    if isinstance(node, (tex.Large, tex.Middle, tex.Big)):
        return {"∣": "|"}.get(node.char, node.char)
    if isinstance(node, tex.Space):
        return " " if node.em > 0.2 else ""
    if isinstance(node, tex.Script):
        out = _line(node.base, spaced)
        for part, table, mark in ((node.sub, _DOWN, "_"), (node.sup, _UP, "^")):
            words = _line(part, False)
            if words == "∘":
                out += "°"
            elif words:
                out += "".join(table[c] for c in words) if all(c in table for c in words) else mark + _held(words)
        return out
    if isinstance(node, tex.Frac):
        top, low = _line(node.num, False), _line(node.den, False)
        return f"({top} over {low})" if not node.rule else _HALVES.get((top, low)) or f"{_held(top)}/{_held(low)}"
    if isinstance(node, tex.Root):
        return {"3": "∛", "4": "∜"}.get(_line(node.index, False), "√") + _held(_line(node.body, spaced))
    if isinstance(node, tex.Accent):
        words = _line(node.body, spaced)
        return words + _OVER[node.mark] if node.mark in _OVER and len(words) == 1 else words
    if isinstance(node, tex.Fence):
        return {"∣": "|"}.get(node.left, node.left) + _line(node.body, spaced) + {"∣": "|"}.get(node.right, node.right)
    if isinstance(node, tex.Grid):
        rows = "; ".join(" ".join(_line(c, spaced).strip() for c in r).strip() for r in node.rows)
        return f"{node.left}{rows}{node.right}".replace("∣", "|")
    if isinstance(node, tex.Stack):
        return _line(node.base, spaced)
    if isinstance(node, tex.Arrow):
        return f" {node.char} "
    if isinstance(node, (tex.Style, tex.Tint, tex.Boxed, tex.Struck)):
        return _line(node.body, spaced)
    return ""


def _held(words: str) -> str:
    return words if len(words) == 1 or words.isalnum() or words[:1] == "(" and words[-1:] == ")" else f"({words})"


def plain(source: str) -> str:
    """``\\frac{a}{b} \\le x^2`` → ``a/b ≤ x²``."""
    return " ".join(_line(tex.parse(source)).split())


def in_words(text: str) -> str:
    """A text with every formula in it written as one plain line."""
    out, at = [], 0
    for f in formulas(text):
        out += [text[at:f.start], plain(f.of(text))]
        at = f.end
    return "".join(out) + text[at:] if out else text
