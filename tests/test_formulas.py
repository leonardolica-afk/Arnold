"""Formulas: found in a text, read, said aloud, written on one line, and set (0.66)."""
from __future__ import annotations

import random

import pytest

from arnold.maths import tex
from arnold.maths.find import flat, formulas
from arnold.maths.plain import in_words, plain
from arnold.maths.speech import MOST, say

SAMPLES = [
    r"y(t) = v_0 \sin\theta\, t - \frac{1}{2} g t^2", r"x = \frac{-b \pm \sqrt{b^2 - 4ac}}{2a}", r"\int_{-\infty}^{\infty} e^{-x^2}\,dx = \sqrt{\pi}",
    r"\sum_{n=1}^{\infty} \frac{1}{n^2} = \frac{\pi^2}{6}", r"\begin{pmatrix} a & b \\ c & d \end{pmatrix}", r"f(x) = \begin{cases} x^2 & \text{if } x \ge 0 \\ -x & \text{otherwise} \end{cases}",
    r"\begin{aligned} (a+b)^2 &= (a+b)(a+b) \\ &= a^2 + 2ab + b^2 \end{aligned}", r"\forall \varepsilon > 0\; \exists \delta > 0 : |x - a| < \delta \Rightarrow |f(x) - L| < \varepsilon",
    r"\neg (P \land Q) \iff \neg P \lor \neg Q", r"\nabla \times \vec{E} = -\frac{\partial \vec{B}}{\partial t}", r"\lim_{x \to 0} \frac{\sin x}{x} = 1",
    r"\left( \frac{\frac{a}{b} + c}{d} \right)^{n+1}", r"\sqrt[3]{x + \sqrt{y}} \quad \binom{n}{k}", r"\underbrace{1 + 1 + \cdots + 1}_{n \text{ times}} = n",
    r"\mathbb{R}^n \subset \mathcal{L}(V, \mathfrak{g}), x \notin \emptyset, a \neq b", r"\ce{2H2 + O2 -> 2H2O}, \ce{SO4^2-}", r"\boxed{E = mc^2} \quad \textcolor{red}{\alpha} + \cancel{x}",
    r"A \xrightarrow{\text{heat}} B \xrightleftharpoons[k_2]{k_1} C", r"\left\{ x \in \mathbb{Z} \,\middle|\, \frac{x}{2} \in \mathbb{Z} \right\}",
    r"\left[ \begin{array}{cc|c} 1 & 2 & 3 \\ \hline 4 & 5 & 6 \end{array} \right]", r"e^{i\pi} + 1 = 0 \tag{1}", r"\left\lfloor \frac{n}{2} \right\rfloor \left\langle \psi \middle| \phi \right\rangle \|v\|",
    r"\overline{AB} \perp \widehat{xyz} \; \tilde{x} \; \overrightarrow{AB}", r"\big( \Big[ \bigg\{ \Bigg| x", r"\mathrm{d}y / \mathrm{d}x \pmod{7}",
]


# -- finding ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, found", [
    ("$x^2$ and $y$, the $n$th", ["x^2", "y", "n"]),
    ("a \\(b\nc\\) and \\[d\\]", ["b\nc", "d"]),
    ("so $$x = 1$$ holds", ["x = 1"]),
    ("$$\nx\n$$\nand $5x + 3$", ["\nx\n", "5x + 3"]),
    ("\\begin{align}a&=b\\\\ c&=d\\end{align} ends", ["\\begin{align}a&=b\\\\ c&=d\\end{align}"]),
    ("the set $\\{x \\mid x > 0\\}$", ["\\{x \\mid x > 0\\}"]),
])
def test_formulas_are_found_with_their_offsets(text, found):
    got = formulas(text)
    assert [f.of(text) for f in got] == found and all(f.closed for f in got)
    assert all(text[f.start] in "$\\" for f in got)


@pytest.mark.parametrize("text", [
    "It costs $5 and $10.", "R$ 20 ou US$ 3", "either $5 or R$ 30", "from $1,000 to $2,000 or $3k", "$HOME/$PATH", "a \\$5 note and \\$6",
    "`$x$` is code", "```sh\necho $A $B$\n```", "``a $x$ b``", "$ x $", "$5 million is what $6 billion is not", "~~~\n$$x$$\n~~~",
])
def test_money_code_and_shell_words_are_not_formulas(text):
    assert formulas(text) == ()


def test_a_formula_still_being_written_is_known_as_open():
    for text, display in (("we get $x^2 +", False), ("we get $$x^2 +", True), ("we get \\[ x", True), ("we get \\(x", False), ("\\begin{cases} a", True)):
        [f] = formulas(text, more=True)
        assert not f.closed and f.display == display and f.end == len(text), text
    assert formulas("it costs $5", True) == () and formulas("a $", True) == ()            # perhaps money: not yet
    assert formulas("we get $x^2 +") == ()                                                # nothing more comes: a dollar sign
    assert formulas("In PHP $name is a variable and", True) == ()
    assert [f.of(t) for t in ["open $$x = \n\nnext $a$"] for f in formulas(t)] == ["a"]   # it never closed: the next paragraph is words


def test_line_breaks_inside_a_formula_do_not_cut_a_line():
    text = "a \\(b\nc\\) d\ne"
    assert flat(text, formulas(text)) == "a \\(b c\\) d\ne"


# -- reading --------------------------------------------------------------------------------------------------
def test_the_tree_of_a_fraction_with_a_root():
    row = tex.parse(r"\frac{-b \pm \sqrt{x}}{2a}")
    [frac] = row.items
    assert isinstance(frac, tex.Frac) and isinstance(frac.num.items[-1], tex.Root) and [s.char for s in frac.den.items] == ["2", "a"]
    assert frac.num.items[0].cls == tex.ORD                                                # a sign, not a difference


def test_a_comma_in_a_number_is_no_pause():
    assert [i.cls for i in tex.parse("12,500").items][2] == tex.ORD and [i.cls for i in tex.parse("f(1,2)").items][3] == tex.PUNCT
    assert all(i.cls == tex.ORD for i in tex.parse("9.81").items)


@pytest.mark.parametrize("source", SAMPLES)
def test_nothing_unfinished_or_broken_ever_fails(source, qapp):
    from arnold.ui.formula import lay

    for k in range(0, len(source) + 1, 3):                                                 # as it streams in
        part = source[:k]
        f = lay(part, 15, True)
        assert f.width >= 0 and f.height >= 0
        say(part), say(part, "pt"), plain(part)
    rng = random.Random(len(source))
    for _ in range(12):                                                                    # and with letters missing
        letters = list(source)
        for _ in range(3):
            letters.pop(rng.randrange(len(letters)))
        lay("".join(letters), 15), say("".join(letters)), plain("".join(letters))


def test_absurd_input_is_survived(qapp):
    from arnold.ui.formula import lay

    for source in ("{" * 500, "\\frac" * 300, "x^" * 400, "\\left(" * 200, "\\sqrt{" * 200 + "x", "}" * 50, "\\begin{pmatrix}" * 60, "&" * 200, "\\" * 7, "\\unknown{x}", "x" * 9000):
        assert lay(source, 15).width >= 0
        assert isinstance(say(source), str) and isinstance(plain(source), str)


# -- one line, and aloud -----------------------------------------------------------------------------------------
@pytest.mark.parametrize("source, line", [
    (r"\frac{a}{b} \le x^2", "a/b ≤ x²"), (r"x \in \mathbb{R}", "x ∈ ℝ"), (r"60^\circ", "60°"), (r"\sqrt{b^2-4ac}", "√(b² − 4ac)"), (r"\ce{2H2O}", "2H₂O"),
    (r"P \Rightarrow \neg Q", "P ⇒ ¬Q"), (r"\frac{1}{2}mv^2", "½mv²"), (r"\frac{a}{b}c", "a/b c"),
])
def test_a_formula_on_one_line(source, line):
    assert plain(source) == line


def test_the_formulas_of_a_sentence_become_plain_letters():
    assert in_words("So $x^2$ costs $5 and \\(y_1\\).") == "So x² costs $5 and y₁."
    from arnold.core.thoughts import name

    assert "$" not in name("The energy $E = mc^2$ of a resting body")


@pytest.mark.parametrize("source, en, pt", [
    (r"E = mc^2", "E equals m c squared", "E é igual a m c ao quadrado"),
    (r"\frac{1}{2}", "one half", "um meio"),
    (r"\sqrt{\pi}", "the square root of pi", "a raiz quadrada de pi"),
    (r"\sum_{i=1}^{n} x_i", "the sum from i equals 1 to n of x sub i", "a soma de i igual a 1 até n de x índice i"),
    (r"P \Rightarrow \neg Q", "P implies not Q", "P implica não Q"),
    (r"\forall x > 0", "for all x greater than 0", "para todo x maior que 0"),
    (r"f'(x)", "f prime of x", "f linha de x"),
    (r"(a+b)^2", "a plus b, all squared", "a mais b, tudo ao quadrado"),
    (r"|x|", "the absolute value of x", "o módulo de x"),
    (r"g \approx 9.81\ \mathrm{m/s^2}", "g is about 9.81 m/s²", "g é cerca de 9.81 m/s²"),
    (r"\lim_{x \to 0} x = 0", "the limit as x goes to 0 of x equals 0", "o limite quando x tende a 0 de x é igual a 0"),
    (r"\vec{F} = m\vec{a}", "vector F equals m vector a", "vetor F é igual a m vetor a"),
    (r"x = \sqrt{2}", "x equals the square root of 2", "x é igual à raiz quadrada de 2"),
])
def test_a_formula_said_aloud(source, en, pt):
    assert say(source) == en and say(source, "pt") == pt and say(source, "pt-br") == pt


def test_nobody_has_to_listen_to_a_page_of_signs():
    assert say(" + ".join(f"x_{{{i}}}" for i in range(40))) == "the formula on the screen"
    assert say(" + ".join(f"x_{{{i}}}" for i in range(40)), "pt") == "a fórmula na tela"
    assert all(len(say(s).split()) <= MOST for s in SAMPLES)


# -- setting --------------------------------------------------------------------------------------------------------
def test_the_letters_are_in_the_program_and_none_is_missing(qapp):
    from arnold.maths import tex as t
    from arnold.ui import formula

    names = {p.name for p in formula.FOLDER.glob("*.ttf")}
    assert len(names) == 20 and (formula.FOLDER / "KaTeX-LICENSE.txt").is_file()
    setter = formula._Setter(20)
    for char, cls in {**dict(t.SYMBOLS.values()), **{c: t.OP for c, _l in t.LARGE.values()}}.items():
        box = setter.sign(char, "", formula.TEXT)
        assert box.w > 0 and box.ops, char


def test_a_fraction_hangs_on_the_axis_and_exponents_stand_higher(qapp):
    from arnold.ui.formula import AXIS, SCALE, lay

    frac = lay(r"\frac{1}{2}", 20, True)
    rule = next(op for op in frac._rest if op[0] == "rule")
    assert abs(-(rule[2] + rule[5] / 2) - AXIS * 20 * SCALE) < 0.6
    assert lay("x^2", 20).ascent > lay("x", 20).ascent and lay("x_2", 20).depth > lay("x", 20).depth
    assert lay(r"\sum_{i}^{n}", 20, True).height > lay(r"\sum_{i}^{n}", 20).height + 5     # bounds above and below, or beside
    assert lay(r"\left(\frac{1}{2}\right)", 20, True).height >= frac.height - 1             # the bracket is as tall as what it holds
    assert lay(r"\left(\begin{matrix}1\\2\\3\\4\\5\\6\end{matrix}\right)", 20, True).height > 6 * 20


def test_space_stands_around_relations_not_around_a_sign(qapp):
    from arnold.ui.formula import lay

    assert lay("a=b", 20).width > lay("ab", 20).width + lay("=", 20).width + 8
    assert lay("a-b", 20).width > lay("-b", 20).width + lay("a", 20).width + 4


def test_a_laid_out_formula_is_kept(qapp):
    from arnold.ui.formula import lay

    assert lay(r"x^2 + y^2", 15) is lay(r"x^2 + y^2", 15)
