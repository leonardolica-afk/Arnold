"""Visuals built straight from the message, with no model: exact, at once, and possible with reasoning off (pure).

* ``logic(text)``     a formula ("truth table of A and (B or not C)") or a known circuit ("half adder")
* ``calendar(text)``  a month ("calendar of March 2027", "show me next month")
* ``sheet(text)``     a table pasted into the message (CSV, tabs, semicolons, Markdown)
* ``equation(text)``  a linear or quadratic equation solved line by line, in exact fractions

Each returns a complete visual (validated by ``spec.checked_proposal`` like any other) or None when the message holds
nothing of the kind.
"""
from __future__ import annotations

import csv
import io
import math
import re
from datetime import date
from fractions import Fraction
from typing import Optional

from . import expr, kinds, logic_expr
from .kind_normalize import MONTHS, cell
from .labs import fold, tr
from .normalize import clean, ordered


def _spec(kind: str, title: str, summary: str, pt: bool, **body) -> dict:
    lang = "pt" if pt else "en"
    head = {"version": 2, "kind": kind, "title": tr(title, lang)[:72], "summary": tr(summary, lang)[:210]}
    return {**head, **({"lang": "pt"} if pt else {}), **body}


# -- logic -------------------------------------------------------------------------------------------------------
_AB, _ABC = ["A", "B"], ["A", "B", "C"]
# pattern (without accents), title, summary, inputs, outputs
CIRCUITS: tuple = (
    (r"full[- ]?adder|somador completo", "A full adder~Um somador completo", "Two bits and a carry go in; their sum and the next carry come out.~Entram dois bits e um vai-um; saem a soma e o próximo vai-um.",
     _ABC, (("Sum~Soma", "A xor B xor C"), ("Carry~Vai-um", "(A and B) or (C and (A xor B))"))),
    (r"half[- ]?adder|meio[- ]?somador", "A half adder~Um meio somador", "The smallest circuit that adds: one bit plus one bit.~O menor circuito que soma: um bit mais um bit.",
     _AB, (("Sum~Soma", "A xor B"), ("Carry~Vai-um", "A and B"))),
    (r"half[- ]?subtract\w+|meio[- ]?subtrator", "A half subtractor~Um meio subtrator", "One bit minus one bit, with a borrow.~Um bit menos um bit, com empréstimo.",
     _AB, (("Difference~Diferença", "A xor B"), ("Borrow~Empréstimo", "not A and B"))),
    (r"multiplexers?|multiplexador(?:es)?|\bmux\b", "A multiplexer~Um multiplexador", "S chooses which input reaches the output.~S escolhe qual entrada chega à saída.",
     ["A", "B", "S"], (("Output~Saída", "(A and not S) or (B and S)"),)),
    (r"decoders?|decodificador(?:es)?", "A two-bit decoder~Um decodificador de dois bits", "Exactly one line lights up for each number from 0 to 3.~Só uma linha acende para cada número de 0 a 3.",
     _AB, (("0", "not A and not B"), ("1", "not A and B"), ("2", "A and not B"), ("3", "A and B"))),
    (r"comparators?|comparador(?:es)?", "A one-bit comparator~Um comparador de um bit", "Which of the two bits is larger?~Qual dos dois bits é maior?",
     _AB, (("A is larger~A é maior", "A and not B"), ("Equal~Iguais", "A xnor B"), ("B is larger~B é maior", "not A and B"))),
    (r"majority(?: vote| gate| circuit)?|(?:voto da |circuito de )?maioria", "The majority wins~A maioria vence", "On when at least two of the three inputs are on.~Liga quando pelo menos duas das três entradas estão ligadas.",
     _ABC, (("Majority~Maioria", "(A and B) or (B and C) or (A and C)"),)),
    (r"de ?morgan\w*(?:'s)?(?: laws?| theorem)?|(?:leis?|teorema) de de ?morgan", "De Morgan's law~A lei de De Morgan", "Not (A and B) is the same as (not A) or (not B): the two columns always agree.~Não (A e B) é o mesmo que (não A) ou (não B): as duas colunas sempre concordam.",
     _AB, (("not (A and B)~não (A e B)", "not (A and B)"), ("not A or not B~não A ou não B", "not A or not B"))),
    (r"(?:logic |material )?implication|implicacao(?: logica| material)?", "If A then B~Se A então B", "False only when A is true and B is not.~Falso só quando A é verdadeiro e B não é.", _AB, (("A → B", "A -> B"),)),
    (r"(?:all|the|every|basic) (?:basic )?logic gates|(?:todas as |as )?portas logicas(?: basicas)?", "Four logic gates~Quatro portas lógicas", "The same two inputs, four different answers.~As mesmas duas entradas, quatro respostas diferentes.",
     _AB, (("AND", "A and B"), ("OR", "A or B"), ("XOR", "A xor B"), ("NAND", "A nand B"))),
)
_GATE = re.compile(r"\b(xnor|nand|nor|xor|and|or|not)[- ]?gates?\b|\bportas? (xnor|nand|nor|xor|and|or|not|e|ou|nao)\b")
_GATE_TEXT = {"and": "On when both inputs are on.~Liga quando as duas entradas estão ligadas.", "or": "On when at least one input is on.~Liga quando pelo menos uma entrada está ligada.",
              "xor": "On when the inputs differ.~Liga quando as entradas são diferentes.", "nand": "Off only when both inputs are on. Every other gate can be built from it.~Desliga só quando as duas entradas estão ligadas. Todas as outras portas podem ser feitas com ela.",
              "nor": "On only when both inputs are off.~Liga só quando as duas entradas estão desligadas.", "xnor": "On when the inputs agree.~Liga quando as entradas concordam.", "not": "Turns on into off and off into on.~Troca ligado por desligado."}
_LOGIC_WORDS = r"(?:truth[- ]tables?|tabelas?[- ]verdade|logic(?:al)? (?:circuits?|expressions?|formulas?|diagrams?)|circuitos? logicos?|expressao logica|boolean (?:expressions?|functions?|formulas?)|expressao booleana)"
LOGIC = re.compile(rf"\b(?:{_LOGIC_WORDS}|logic gates?|portas? (?:logicas?|xnor|nand|nor|xor|and|or|not)|half[- ]?adder|full[- ]?adder|(?:meio[- ]?)?somador(?: completo)?|(?:xnor|nand|nor|xor|and|or|not)[- ]?gates?|de ?morgan\w*|multiplexers?|multiplexador\w*)\b")


def logic(text: str, pt: bool = False) -> Optional[dict]:
    t = fold(text)
    if not LOGIC.search(t):
        return None
    lang = "pt" if pt else "en"
    m = re.search(rf"\b{_LOGIC_WORDS}\b\s*(?:of|for|to|de|da|do|para|com|with|:)?\s*(.+)$", " ".join(text.split()), re.I) or re.search(rf"{_LOGIC_WORDS}\s*(?:of|for|de|da|do|para|:)?\s*(.+)$", t)
    if m:
        source = re.sub(r"^the\s+|\s*(?:please|por favor)?[.?!]*\s*$", "", m[1].strip().strip("\"'`“”"))
        source = re.sub(r"^\s*[A-Z]\s*=(?!=)\s*", "", source)
        names = [n for n in logic_expr.names_in(source)]
        if 1 <= len(names) <= 5 and all(len(n) <= 3 for n in names):
            try:
                tree = logic_expr.parse(source, names)
                return _spec("logic", clean(source, 58), f"{len(names)} inputs, {2 ** len(names)} cases: switch the inputs and watch the signal.~{len(names)} entradas, {2 ** len(names)} casos: mude as entradas e siga o sinal.",
                             pt, inputs=[{"id": n} for n in names], outputs=[{"label": "Y", "formula": logic_expr.text(tree)}])
            except logic_expr.LogicError:
                pass
    for pattern, title, summary, inputs, outputs in CIRCUITS:
        if re.search(rf"\b(?:{pattern})(?!\w)", t):
            return _spec("logic", title, summary, pt, inputs=[{"id": i} for i in inputs], outputs=[{"label": tr(label, lang), "formula": f} for label, f in outputs])
    m = _GATE.search(t)
    if m:
        gate = {"e": "and", "ou": "or", "nao": "not"}.get(m[1] or m[2], m[1] or m[2])
        inputs = ["A"] if gate == "not" else _AB
        return _spec("logic", f"{gate.upper()} gate~Porta {gate.upper()}", _GATE_TEXT[gate], pt, inputs=[{"id": i} for i in inputs],
                     outputs=[{"label": gate.upper(), "formula": "not A" if gate == "not" else f"A {gate} B"}])
    return None


# -- calendars ---------------------------------------------------------------------------------------------------
MONTH_NAMES = ("January~janeiro", "February~fevereiro", "March~março", "April~abril", "May~maio", "June~junho", "July~julho", "August~agosto", "September~setembro", "October~outubro", "November~novembro", "December~dezembro")
_CALENDAR_WORDS = set("calendar calendario agenda month mes this next last coming current present proximo passado este deste que vem mes atual week semana view page folha year ano year's a an o um uma of for de do da em in e the me my "
                      "show display open see want mostre mostra abra ver veja quero exiba please por favor blank empty vazio branco monthly mensal novo new".split())


def month_in(text: str, today: date) -> Optional[tuple[int, int]]:
    """(year, month) a message names: "March 2027", "03/2027", "next month"; None when it names none."""
    t = fold(text)
    if re.search(r"\b(?:next|coming) month\b|\bproximo mes\b|\bmes que vem\b", t):
        return (today.year + today.month // 12, today.month % 12 + 1)
    if re.search(r"\b(?:last|previous) month\b|\bmes passado\b", t):
        return (today.year - (today.month == 1), (today.month - 2) % 12 + 1)
    if re.search(r"\bthis month\b|\bcurrent month\b|\b(?:este|deste|esse) mes\b|\bmes atual\b", t):
        return today.year, today.month
    m = re.search(r"\b(0?[1-9]|1[0-2])\s*/\s*((?:19|20)\d{2})\b", t)
    if m:
        return int(m[2]), int(m[1])
    m = re.search(r"\b((?:19|20)\d{2})-(0[1-9]|1[0-2])\b", t)
    if m:
        return int(m[1]), int(m[2])
    named = [w for w in re.findall(r"[a-z]+", t) if w in MONTHS and (len(w) > 3 or w not in ("may", "mar", "set", "out"))]
    named = named or [w for w in re.findall(r"[a-z]+", t) if w == "may" and re.search(r"\bmay (?:19|20)\d{2}|(?:of|for|in) may\b", t)]
    year = re.search(r"\b((?:19|20)\d{2})\b", t)
    if named:
        month = MONTHS[named[0]]
        return (int(year[1]) if year else today.year + (month < today.month - 6)), month
    return (int(year[1]), today.month if int(year[1]) == today.year else 1) if year else None


def calendar(text: str, pt: bool = False, today: Optional[date] = None) -> Optional[dict]:
    """The page of a calendar for a month, when the message asks for nothing more (events need the model)."""
    t = fold(text)
    if not re.search(r"\bcalendars?\b|\bcalendarios?\b", t):
        return None
    today = today or date.today()
    left = [w for w in re.findall(r"[a-z']+", t) if w not in _CALENDAR_WORDS and w not in MONTHS]
    if left:
        return None
    year, month = month_in(text, today) or (today.year, today.month)
    name = tr(MONTH_NAMES[month - 1], "pt" if pt else "en")
    out = _spec("calendar", f"{name[0].upper()}{name[1:]} {year}", "Turn the pages with the arrows.~Vire as páginas com as setas.", pt, month=f"{year:04d}-{month:02d}", events=[])
    out["today"] = today.isoformat()
    return out


# -- a pasted table ----------------------------------------------------------------------------------------------
def rows_in(text: str) -> tuple[list[list[str]], str]:
    """The largest table written in the message, as rows of text, and the words around it."""
    lines = text.replace("\r\n", "\n").split("\n")
    best: tuple[list[list[str]], int, int] = ([], 0, 0)
    for sep in ("\t", "|", ";", ","):
        start = 0
        while start < len(lines):
            if sep not in lines[start]:
                start += 1
                continue
            end = start
            while end < len(lines) and sep in lines[end]:
                end += 1
            rows = _split(lines[start:end], sep)
            if len(rows) >= 3 and len(rows) * len(rows[0]) > len(best[0]) * (len(best[0][0]) if best[0] else 0):
                best = (rows, start, end)
            start = end
    rows, start, end = best
    return rows, " ".join(" ".join(lines[:start] + lines[end:]).split()) if rows else text


def _split(lines: list[str], sep: str) -> list[list[str]]:
    if sep == "|":
        rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in lines]
        rows = [r for r in rows if not all(re.fullmatch(r":?-{2,}:?", c) for c in r)]
    else:
        try:
            rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO("\n".join(lines)), delimiter=sep, skipinitialspace=True)]
        except csv.Error:
            return []
    if not rows:
        return []
    width = max(set(map(len, rows)), key=[len(r) for r in rows].count)
    good = [r for r in rows if len(r) == width]
    # commas also separate words in a sentence: a table keeps the same number of cells on (nearly) every line
    return good if 2 <= width <= 14 and len(good) >= max(3, len(rows) - 1) else []


def sheet(text: str, pt: bool = False) -> Optional[dict]:
    rows, around = rows_in(text)
    if len(rows) < 3:
        return None
    cells = [[cell(c) for c in r] for r in rows[:301]]
    numeric = [sum(isinstance(r[i], (int, float)) for r in cells[1:]) for i in range(len(cells[0]))]
    if not any(n >= max(2, len(cells) // 2) for n in numeric):
        return None                                  # nothing to compute with: a list of words, not data
    header = not any(isinstance(c, (int, float)) for c, n in zip(cells[0], numeric) if n)
    names = [str(c) if c is not None else "" for c in cells[0]] if header else kinds.letters(len(cells[0]))
    columns: list[dict] = []
    for i, name in enumerate(names):
        m = re.match(r"^(.{1,36}?)\s*[(\[]([^()\[\]]{1,12})[)\]]$", clean(name, 60))
        col = {"name": clean(m[1] if m else name, 40) or f"{chr(65 + i)}"}
        unit = clean(m[2], 16) if m else _unit([r[i] for r in rows[1:]])
        if unit:
            col["unit"] = unit
        while col["name"] in {c["name"] for c in columns}:
            col["name"] = f"{col['name'][:36]} 2"
        columns.append(col)
    body = cells[1:] if header else cells
    first = [str(r[0]) for r in body]
    figures = [i for i, n in enumerate(numeric) if n >= max(2, len(cells) // 2)]
    words = next((i for i in range(len(columns)) if i not in figures), None)
    rising = all(a < b for a, b in zip([r[0] for r in body], [r[0] for r in body][1:])) if 0 in figures and all(isinstance(r[0], (int, float)) for r in body) else ordered(first)
    chart = "none" if len(body) > 60 or not figures else "line" if rising else "scatter" if words is None and len(figures) >= 2 else "bar"
    named = re.sub(_ASKING, " ", fold(around))       # "analyse this:" is a request, "Bakery sales 2025" a title
    title = clean(re.sub(r"[:.?!\s]+$", "", around), 72) if len(around) <= 72 and re.search(r"[a-z]{3}", named) else ("Seus dados" if pt else "Your data")
    out = _spec("sheet", title[:1].upper() + title[1:],
                f"{len(body)} rows, {len(columns)} columns. Sort a column, see its statistics or chart it.~{len(body)} linhas, {len(columns)} colunas. Ordene uma coluna, veja as estatísticas ou faça um gráfico.",
                pt, columns=columns, rows=body, chart=chart)
    out["source"] = "Valores da sua mensagem" if pt else "Values from your message"
    return out


_ASKING = (r"\b(?:analy[sz]e|analy[sz]is|here|this|these|that|the|my|our|data|table|sheet|spreadsheet|csv|please|plot|chart|graph|show|me|make|put|into|in|a|an|is|are|of|from|for|with|look|at|what|can|you|see|tell|about|and|"
           r"analis\w+|aqui|esta|estao|isso|isto|estes|esses|dados|tabela|planilha|por|favor|grafico|mostr\w+|faca|coloque|uma?|o|os|as|em|de|do|da|com|que|voce|ve|meus?|minhas?|sobre|e)\b")


def _unit(values: list[str]) -> str:
    """A unit every filled cell of a column carries: "%", "€", "$"."""
    found = {m[0] for v in values if v for m in [re.search(r"%|€|£|¥|R\$|US\$|\$", v) or [""]]}
    return found.pop() if len(found) == 1 else ""


# -- equations ---------------------------------------------------------------------------------------------------
SOLVE = re.compile(r"\b(?:solve|solution|solutions|roots?|zeros?|factor(?:i[sz]e)?|resolv\w+|soluc\w+|raiz(?:es)?|fator\w+|bhaskara|quadratic formula|step by step|passo a passo)\b")
_EQUATION = re.compile(r"(?<![\w.])([-+(]?\s*[\d(x][\dx\s.+\-−*·^²/()]*=\s*[-+(]?\s*[\dx(][\dx\s.+\-−*·^²/()]*)(?![\w=])", re.I)


def _poly(side: str) -> Optional[list[Fraction]]:
    """Exact coefficients [c, b, a] of a polynomial in x of degree at most 2, or None."""
    try:
        return _terms(expr.parse(side, ["x"]))
    except (expr.ExprError, ValueError, ZeroDivisionError, OverflowError, KeyError, IndexError, TypeError):
        return None


def _terms(tree) -> list[Fraction]:
    fn = expr.compile(tree if isinstance(tree, str) else expr.python(tree, ["x"]), ["x"]) if isinstance(tree, str) else None
    if fn is None:
        fn = expr.compile(expr.python(tree, ["x"]).replace("**", "^"), ["x"])
    c, plus, minus = (Fraction(fn(float(x))).limit_denominator(10**6) for x in (0, 1, -1))
    a, b = (plus + minus) / 2 - c, (plus - minus) / 2
    for x in (2.0, -3.0, 0.5, 7.0):                  # really a polynomial of degree two or less?
        if abs(fn(x) - float(a * Fraction(x) ** 2 + b * Fraction(x) + c)) > 1e-9 * max(1.0, abs(fn(x))):
            raise ValueError("not quadratic")
    return [c, b, a]


def _tex(v: Fraction) -> str:
    if v.denominator == 1:
        return str(v.numerator)
    return ("-" if v < 0 else "") + rf"\frac{{{abs(v.numerator)}}}{{{v.denominator}}}"


def _poly_tex(c: Fraction, b: Fraction, a: Fraction) -> str:
    out = ""
    for value, power in ((a, "x^2"), (b, "x"), (c, "")):
        if value:
            size = "" if power and abs(value) == 1 else _tex(abs(value))
            out += (" - " if value < 0 else " + ") + size + power
    out = out.strip()
    return "0" if not out else out[2:] if out[0] == "+" else "-" + out[2:]


def _root(n: int) -> tuple[int, int]:
    """n as k²·m with m free of squares: √n = k√m."""
    if not n:
        return 0, 1
    k = 1
    for f in range(int(math.isqrt(n)), 1, -1):
        if n % (f * f) == 0:
            k, n = k * f, n // (f * f)
    return k, n


def equation(text: str, pt: bool = False) -> Optional[dict]:
    """A linear or quadratic equation in x, solved exactly, one line at a time."""
    m = _EQUATION.search(text)
    if not m or not (SOLVE.search(fold(text)) or len(fold(text).split()) <= 6 + len(m[1].split())):
        return None
    raw = m[1].strip().rstrip(".")
    left, right = (s.strip() for s in raw.split("=", 1))
    p, q = _poly(left), _poly(right)
    if p is None or q is None or "x" not in raw.lower() or (left in "xX" and not any(q[1:])):
        return None                                  # (x = 5 is solved already)
    c, b, a = (x - y for x, y in zip(p, q))
    say = lambda en, por: por if pt else en  # noqa: E731
    try:
        lines = [(f"{expr.tex(left, ['x'])} = {expr.tex(right, ['x'])}", say("The equation.", "A equação."))]
    except expr.ExprError:
        return None
    standard = f"{_poly_tex(c, b, a)} = 0"
    if a == 0 and b != 0:
        if q[1:] != [0, 0] or p[0]:
            lines.append((f"{_poly_tex(Fraction(0), b, a)} = {_tex(-c)}", say("Collect the $x$ terms on the left and the numbers on the right.", "Junte os termos com $x$ à esquerda e os números à direita.")))
    elif q != [0, 0, 0] or expr.tex(left, ["x"]).replace(" ", "").replace("{2}", "2") != _poly_tex(c, b, a).replace(" ", ""):
        lines.append((standard, say("Bring everything to one side and collect the terms.", "Passe tudo para um lado e junte os termos.")))
    if a == 0 and b == 0:
        note = say("True for every $x$: both sides are the same.", "Vale para todo $x$: os dois lados são iguais.") if c == 0 else say("Never true: no $x$ can solve it.", "Nunca é verdade: nenhum $x$ resolve.")
        lines[-1] = (lines[-1][0], note)
    elif a == 0:
        if b != 1:
            lines.append((f"x = {_tex(-c / b)}", say(f"Divide both sides by ${_tex(b)}$.", f"Divida os dois lados por ${_tex(b)}$.")))
    else:
        scale = math.lcm(a.denominator, b.denominator, c.denominator)
        if scale > 1:
            a, b, c = a * scale, b * scale, c * scale
            lines.append((f"{_poly_tex(c, b, a)} = 0", say(f"Multiply by {scale} to clear the fractions.", f"Multiplique por {scale} para tirar as frações.")))
        d = b * b - 4 * a * c
        minus = lambda v: f"({_tex(v)})" if v < 0 else _tex(v)  # noqa: E731
        lines.append((rf"\Delta = b^2 - 4ac = {minus(b)}^2 - 4 \cdot {minus(a)} \cdot {minus(c)} = {_tex(d)}",
                      say(f"The discriminant, with $a = {_tex(a)}$, $b = {_tex(b)}$, $c = {_tex(c)}$. " + ("Positive: two solutions." if d > 0 else "Zero: one solution." if d == 0 else "Negative: no real solution."),
                          f"O discriminante, com $a = {_tex(a)}$, $b = {_tex(b)}$, $c = {_tex(c)}$. " + ("Positivo: duas soluções." if d > 0 else "Zero: uma solução." if d == 0 else "Negativo: nenhuma solução real."))))
        k, m2 = _root(abs(int(d)))
        if d < 0:
            i_part = Fraction(k) / (2 * abs(a))
            size = "" if i_part == 1 and m2 > 1 else _tex(i_part)
            real = f"{_tex(-b / (2 * a))} " if b else ""
            lines.append((rf"x = {real}\pm {size}{rf' \sqrt{{{m2}}}' if m2 > 1 else ''}\, i".replace("  ", " "),
                          say("The parabola never touches the axis; the two solutions are complex.", "A parábola nunca toca o eixo; as duas soluções são complexas.")))
        else:
            lines.append((rf"x = \frac{{-b \pm \sqrt{{\Delta}}}}{{2a}} = \frac{{{_tex(-b)} \pm \sqrt{{{_tex(d)}}}}}{{{_tex(2 * a)}}}", say("The quadratic formula.", "A fórmula de Bhaskara.")))
            if m2 <= 1:
                r1, r2 = sorted(((-b - k) / (2 * a), (-b + k) / (2 * a)))
                if any(a * r * r + b * r + c for r in (r1, r2)) or a * (r1 + r2) != -b:
                    return None                      # never a wrong root: the check is exact
                lines.append((f"x = {_tex(r1)}" if r1 == r2 else rf"x_1 = {_tex(r1)}, \quad x_2 = {_tex(r2)}", say("Work out both signs.", "Calcule com os dois sinais.") if r1 != r2 else say("Both signs give the same number.", "Os dois sinais dão o mesmo número.")))
                part = lambda r: "x" if r == 0 else f"(x {'-' if r > 0 else '+'} {_tex(abs(r))})"  # noqa: E731
                head = "" if a == 1 else "-" if a == -1 else _tex(a)
                lines.append((f"{_poly_tex(c, b, a)} = {head}{part(r1)}^2" if r1 == r2 else f"{_poly_tex(c, b, a)} = {head}{part(r1)}{part(r2)}", say("Check: the factors multiply back to where we started.", "Confira: os fatores multiplicados voltam ao início.")))
            else:
                centre, size = -b / (2 * a), Fraction(k) / (2 * abs(a))
                real = f"{_tex(centre)} " if centre else ""
                lines.append((rf"x = {real}\pm {'' if size == 1 else _tex(size)}\sqrt{{{m2}}}", say(f"About {_about(centre, size, m2, -1)} and {_about(centre, size, m2, 1)}.", f"Cerca de {_about(centre, size, m2, -1)} e {_about(centre, size, m2, 1)}.")))
    out = _spec("math", f"Solving {raw[:52]}~Resolvendo {raw[:50]}", "Every line follows from the one above. Arnold worked it out exactly, without a model.~Cada linha vem da anterior. O Arnold calculou de forma exata, sem modelo.",
                pt, steps=[{"tex": t, "note": n} for t, n in lines])
    if a or b:
        centre = float(-b / (2 * a)) if a else float(-c / b)
        reach = max(3.0, (math.sqrt(abs(float(b * b - 4 * a * c))) / (2 * abs(float(a))) if a else 0) * 1.7)
        text_ = "+".join(f"({float(v):.10g})*{x}" if x else f"({float(v):.10g})" for v, x in ((a, "x^2"), (b, "x"), (c, "")) if v)
        out["plot"] = {"formula": text_, "from": round(centre - reach, 3), "to": round(centre + reach, 3)}
    return out


def _about(centre: Fraction, size: Fraction, m: int, sign: int) -> str:
    return f"{float(centre) + sign * float(size) * math.sqrt(m):.4g}"


def build(text: str, pt: bool = False, today: Optional[date] = None) -> Optional[dict]:
    """The first of them that the message holds."""
    return logic(text, pt) or calendar(text, pt, today) or equation(text, pt)
