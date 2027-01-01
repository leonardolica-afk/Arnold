"""A reply as blocks: text with formulas, equations, tables, code; while it is written and while it is read aloud (0.66)."""
from __future__ import annotations

import pytest
from helpers import pump
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QRegion, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QVBoxLayout, QWidget

from arnold.ui import theme
from arnold.ui.blocks import BlockView, split
from arnold.ui.prose import BOLD, CODE, ITALIC, STRIKE, SUB, SUP, Prose, inline, paragraphs
from arnold.ui.wide import Equation, Table, cells

REPLY = r"""The height is
$$y(t) = v_0 t - \frac{1}{2} g t^2.$$
so it lands after $t = \frac{2 v_0}{g}$, for **every** $v_0$.

| Angle | Range (m) | Why |
|---|---|:---:|
| 30° | 88.3 | $\sin 60^\circ$ |
| 45° | 101.9 | `a|b` and a \| b |

1. First:

   ```python
   def f(x):
       return x
   ```
2. Second.

It costs $5 and $10."""


def kinds(raw: str, streaming: bool = False) -> list[str]:
    return [b.kind for b in split(raw, streaming)]


def ink(widget) -> float:
    """The brightest letter in a widget's picture: how strongly it is painted."""
    image = QImage(widget.size(), QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.black)
    p = QPainter(image)
    widget.render(p, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)           # its letters, without the window's ground
    p.end()
    return max(image.pixelColor(x, y).lightness() for x in range(image.width()) for y in range(image.height()))


def sized(qapp, widget, width: int):
    """Shown at this width, as tall as it wants to be."""
    widget.resize(width, max(20, widget.heightForWidth(width)))
    widget.show()
    pump(qapp, 0.03)
    return widget


# -- cutting ---------------------------------------------------------------------------------------------------
def test_a_reply_is_cut_into_its_blocks_with_their_places():
    blocks = split(REPLY)
    assert [b.kind for b in blocks] == ["text", "math", "text", "table", "text", "code", "text"]
    assert blocks[1].text == r"y(t) = v_0 t - \frac{1}{2} g t^2." and REPLY[blocks[1].start:].startswith("$$y(t)")
    for b in blocks:
        if b.kind in ("text", "table"):
            assert REPLY[b.start:b.start + len(b.text)] == b.text
    assert blocks[5].text == "def f(x):\n    return x" and blocks[5].lang == "python"       # as far in as its fence, no further


@pytest.mark.parametrize("raw, expected", [
    ("so $$x$$, and", ["text", "math", "text"]), ("```math\nx^2\n```", ["math"]), ("\\[x\\]", ["math"]), ("a | b\nno table", ["text"]), ("| a |\n|---|", ["table"]),
    ("a | b\n---|---\n1 | 2\n\nend", ["table", "text"]), ("```diagram\n{}\n```", []), ("~~~\n$$x$$\n~~~", ["code"]), ("", []), ("\n\n", []), ("a\n---\nb", ["text"]),
])
def test_what_becomes_which_block(raw, expected):
    assert kinds(raw) == expected


def test_a_reply_being_written_never_shows_half_a_mark():
    for k in range(1, len(REPLY) + 1):
        for b in split(REPLY[:k], True):
            if b.kind != "text":
                continue
            assert "|" not in b.text or "costs" in b.text, (k, b.text)                       # a table's first line waits for its rule
            assert "```" not in b.text and "\\" not in b.text.replace(r"\frac{2 v_0}{g}", ""), (k, b.text)
    assert kinds("we get $\\frac{a", True) == ["text"] and split("we get $\\frac{a", True)[0].text == "we get"
    assert kinds("we get $$\\frac{a", True) == ["text", "math"]                              # an equation is drawn as far as it goes
    assert kinds("so\n```py", True) == ["text"]                                              # which language is not certain yet
    assert kinds("so\n| a | b |", True) == ["text"] and kinds("so\n| a | b |\n|-", True) == ["text", "table"]
    assert split("in PHP $" + "very long words " * 30, True)[0].text.startswith("in PHP $very")      # nothing waits for ever


def test_only_the_last_block_is_touched_while_words_arrive(qapp):
    view = BlockView()
    view.resize(420, 400)
    view.set_text(REPLY[:-12], True)
    before = [w for _b, w in view.shown]
    rows = list(before[-1].rows)
    made = []
    for w in before[:-1]:
        for name in ("set_text", "set_source", "set_code"):
            if hasattr(w, name):
                setattr(w, name, lambda *_a, w=w: made.append(w))
    view.set_text(REPLY, True)
    assert not made and [w for _b, w in view.shown] == before
    assert before[-1].rows[0].para is rows[0].para                                            # and in it only the last paragraph


# -- the text ------------------------------------------------------------------------------------------------------
def test_marks_inside_a_line():
    got = {p.text or p.formula: p.marks for p in inline("a **b *c*** `d*e*` ~~f~~ H<sub>2</sub>O x<sup>3</sup> \\*g\\* 2*3*4 snake_case_name")}
    assert got["b "] == BOLD and got["c"] == BOLD | ITALIC and got["d*e*"] == CODE and got["f"] == STRIKE and got["2"] == SUB and got["3"] == SUP
    joined = "".join(p.text for p in inline("\\*g\\* 2*3*4 snake_case_name <b>"))
    assert joined == "*g* 2*3*4 snake_case_name <b>"


def test_every_letter_knows_its_place_in_the_source(qapp):
    raw = "Some **bold $x^2$ words** and `code`, \\(y\\) then [name](https://e.org)."
    prose = Prose()
    prose.set_text(raw)
    para = prose.rows[0].para
    for place, letter in enumerate(para.text):
        if letter.isalnum():
            assert raw[para.map[place]] == letter
    assert para.map == sorted(para.map) and [raw[a:b] for _n, _f, a, b in para.slots] == ["$x^2$", "\\(y\\)"]
    assert para.copy() == "Some bold $x^2$ words and code, $y$ then name."


def test_numbers_go_on_over_blank_lines_and_items_nest():
    raw = "1. one\n\n2. two\n   more of two\n   - inner\n     - deepest\n3. three\n\nwords\n\n1. a\n1. b\n- [ ] open\n- [x] done"
    got = [(s.kind, s.level, s.marker) for s, _b in paragraphs(raw)]
    assert got == [("item", 1, "1."), ("item", 1, "2."), ("item", 2, "•"), ("item", 3, "•"), ("item", 1, "3."), ("p", 0, ""),
                   ("item", 1, "1."), ("item", 1, "2."), ("item", 1, "☐"), ("item", 1, "☑")]
    assert "more of two" in [s for s, _b in paragraphs(raw)][1].source


def test_headings_quotes_and_rules():
    got = [(s.kind, s.level, "".join(p.text for p in s.pieces)) for s, _b in paragraphs("## Title ##\nwords\n> said\n> twice\n***\nend")]
    assert got == [("head", 2, "Title"), ("p", 0, "words"), ("quote", 0, "said\u2028twice"), ("rule", 0, ""), ("p", 0, "end")]


def test_words_that_open_bold_are_bold_before_it_closes():
    assert [(p.text, p.marks) for p in inline("so **this is", open_end=True)] == [("so ", 0), ("this is", BOLD)]
    assert [(p.text, p.marks) for p in inline("so `x = ", open_end=True)] == [("so ", 0), ("x = ", CODE)]
    assert [p.text for p in inline("2 ** 3")] == ["2 ** 3"]


@pytest.mark.parametrize("width", [180, 240, 300, 460, 900])
def test_nothing_is_wider_than_the_column(qapp, width):
    raw = REPLY + "\n\nInside: $a_1 + a_2 + a_3 = b_1 + b_2 + b_3 = c_1 + c_2 + c_3 = d_1 + d_2$ and " + "w" * 90
    view = BlockView(theme.TEXT, 15)
    view.set_text(raw)
    view.resize(width, 100)
    view.show()
    pump(qapp, 0.05)
    assert view.minimumSizeHint().width() <= 170
    for block, w in view.shown:
        assert w.width() <= width, block.kind
        if block.kind == "text":
            for r in w.rows:
                assert r.para is None or r.x + r.para.used <= width + 1.5
        if block.kind == "math":
            assert w.wide <= w.width() + 0.5 or w.most() > 0
    view.hide()


def test_a_long_formula_in_a_sentence_breaks_after_its_equals_sign(qapp):
    prose = Prose(size=15)
    prose.set_text("So $a_1 + a_2 + a_3 = b_1 + b_2 + b_3 = c_1 + c_2 + c_3 = d_1 + d_2 + d_3$.")
    para = prose.rows[0].para
    para.lay(200)
    assert para.layout.lineCount() >= 2 and len(para.slots) == 4 and not para._scale          # broken, not made smaller
    assert para.copy().count("$") == 2                                                        # copied once, whole


# -- read aloud -------------------------------------------------------------------------------------------------------
def test_a_spoken_word_repaints_and_lays_nothing_out(qapp, monkeypatch):
    view = BlockView(theme.TEXT, 15)
    view.resize(420, 500)
    view.set_text(REPLY)
    view.set_heard(0)
    view.show()
    pump(qapp, 0.05)
    from arnold.ui import prose

    laid = []
    real = prose.Para._formats
    monkeypatch.setattr(prose.Para, "_formats", lambda self, w: laid.append(self) or real(self, w))
    text, equation = view.shown[0][1], view.shown[1][1]
    pale = (ink(text), ink(equation))
    view.set_heard(view.shown[2][0].start + 4)
    pump(qapp, 0.05)
    strong = (ink(text), ink(equation))
    assert strong[0] > pale[0] + 60 and strong[1] > pale[1] + 60
    assert ink(view.shown[3][1]) < 170                                                          # the table has not been reached
    view.set_heard(None)
    pump(qapp, 0.05)
    assert ink(view.shown[3][1]) >= QColor(theme.TEXT).lightness() - 12 and not laid
    view.hide()


def test_code_does_not_wait_for_a_voice_that_never_reads_it(qapp):
    view = BlockView()
    view.set_text("Look:\n```python\nx = 1\n```\nDone.")
    view.set_heard(0)                                                                           # (nothing to assert but that it is allowed)
    assert view.shown[1][0].kind == "code" and view.shown[1][1].text.toPlainText() == "x = 1"


# -- selecting -----------------------------------------------------------------------------------------------------------
def test_dragging_selects_and_ctrl_c_copies_formulas_as_written(qapp):
    host = QWidget()
    prose = Prose(size=15)
    prose.set_text("First **bold** line with $x^2$.\n\n- an item")
    QVBoxLayout(host).addWidget(prose)
    host.resize(500, 120)
    host.show()
    pump(qapp, 0.05)
    QTest.mousePress(prose, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(1, 8))
    QTest.mouseMove(prose, QPoint(prose.width() - 2, prose.height() - 4))
    qapp.sendEvent(prose, _move(prose.width() - 2, prose.height() - 4))
    QTest.mouseRelease(prose, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(prose.width() - 2, prose.height() - 4))
    QTest.keyClick(prose, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    assert qapp.clipboard().text() == "First bold line with $x^2$.\n• an item"
    QTest.mouseDClick(prose, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(8, 8))
    assert prose.chosen_text() == "First"
    QTest.keyClick(prose, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    assert prose.chosen_text().endswith("an item")
    host.hide()


def _move(x, y):
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QMouseEvent

    return QMouseEvent(QEvent.Type.MouseMove, QPointF(x, y), QPointF(x, y), Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)


# -- equations ---------------------------------------------------------------------------------------------------------------
def test_an_equation_fits_breaks_or_moves_sideways(qapp):
    long = r"R = \int_0^{T} v_x \, dt = v_0 \cos\theta \cdot \frac{2 v_0 \sin\theta}{g} = \frac{2 v_0^2 \sin\theta\cos\theta}{g} = \frac{v_0^2 \sin 2\theta}{g} \tag{1}"
    e = Equation(long, size=15)
    sized(qapp, e, 700)
    assert len(e.lines) == 1 and e.scale == 1.0 and e.tag is not None
    sized(qapp, e, 300)
    assert len(e.lines) > 1 and e.most() == 0 and e.lines[1][0] > e.lines[0][0]                  # broken at its equals signs, set in
    m = Equation(r"\begin{pmatrix}" + " & ".join(f"a_{{{i}}}" for i in range(16)) + r"\end{pmatrix}")
    sized(qapp, m, 260)
    assert m.most() > 0
    m.wheelEvent(_wheel(m, 0, -120))
    assert m.shift == 0                                                                           # up and down belongs to the page
    m.wheelEvent(_wheel(m, -120, 0))
    assert m.shift > 0
    m.move_to(1e9)
    assert m.shift == m.most()
    m.copy()
    assert qapp.clipboard().text().startswith(r"\begin{pmatrix}")


def _wheel(w, dx, dy):
    return QWheelEvent(QPointF(5, 5), w.mapToGlobal(QPointF(5, 5)), QPoint(), QPoint(dx, dy), Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)


# -- tables --------------------------------------------------------------------------------------------------------------------
def test_bars_in_code_and_formulas_divide_no_cell():
    assert [c.text for c in cells(r"| `a|b` | $P(A|B)$ | x \| y | |")] == ["`a|b`", "$P(A|B)$", "x | y", ""]
    assert [c.text for c in cells("a | b")] == ["a", "b"]


def test_a_table_aligns_numbers_and_copies_as_cells(qapp):
    t = Table("| Name | Price | Share | Note |\n|---|---|:--:|---|\n| **A** | $5.10 | 12 % | $x^2$ |\n| B | 1,200 | 3 % | two words |")
    assert t.align == ["l", "r", "c", "l"]
    assert t.source() == "Name\tPrice\tShare\tNote\nA\t$5.10\t12 %\t$x^2$\nB\t1,200\t3 %\ttwo words"
    sized(qapp, t, 600)
    assert t.most() == 0 and sum(t.columns) < 600
    sized(qapp, t, 120)
    assert t.most() > 0 and ink(t) >= QColor(theme.TEXT).lightness() - 12
    t.hide()


def test_rows_arrive_one_by_one_and_finished_cells_are_kept(qapp):
    t = Table("| a | b |\n|---|---|\n| 1 | 2 |")
    first = t.rows[1][0][1]
    t.set_source("| a | b |\n|---|---|\n| 1 | 2 |\n| 3 ")
    assert len(t.rows) == 3 and t.rows[1][0][1] is first and len(t.rows[2]) == 1
    t.set_source("| a | b |\n|---|---|\n| 1 | 2 | 9 | 9 |")
    assert len(t.rows[1]) == 2                                                                   # what has no heading is left out


# -- the bubble and the voice ------------------------------------------------------------------------------------------------------
def test_the_bubble_shows_the_reply_and_an_error_in_its_colour(qapp):
    from arnold.ui.chat_page import MessageBubble

    msg = {"id": "a", "role": "assistant", "content": REPLY, "status": "ok", "ts": "2026-12-28T10:00:00"}
    bubble = MessageBubble(msg, "Arnold")
    assert [b.kind for b, _w in bubble.body.shown] == [b.kind for b in split(REPLY)]
    msg.update(content="It broke: $5", status="error")
    bubble.update_from(msg)
    assert bubble.body.color == theme.ERROR_TEXT and bubble.body.text() == "It broke: $5" and bubble.body.heard is None
    msg.update(content="Seen [Screen shows a big cat] and $x$.", status="ok")
    bubble.update_from(msg)
    assert bubble.body.color == theme.TEXT


def test_the_voice_reads_formulas_whole_and_names_a_tables_columns():
    from arnold.voice.segmenter import SpeechSegmenter

    raw = REPLY.replace("so it lands", "So it lands")
    whole = None
    for step in (1, 5, 10_000):
        s, chunks = SpeechSegmenter("en"), []
        for k in range(1, len(raw) + 1, step):
            chunks += s.feed(raw[:k])
        chunks += s.feed(raw, True)
        said = " ".join(c.text for c in chunks)
        assert "y of t equals v sub 0 t minus one half g t squared" in said and "t equals 2 v sub 0, over g" in said
        assert "There is a table on the screen: Angle, Range, m, Why." in said and "88.3" not in said and "101.9" not in said
        assert "def" not in said and "5 dollars and 10 dollars" in said and "$" not in said and "\\" not in said
        found = [(f.start, f.end) for f in __import__("arnold.maths.find", fromlist=["formulas"]).formulas(raw)]
        assert not any(a < c.end < b for c in chunks for a, b in found)                            # no cut inside a formula
        whole = whole or [c.end for c in chunks][-1]
    pt = SpeechSegmenter("pt-br").feed("A área é $A = \\pi r^2$.\n\n| Ano | Valor |\n|---|---|\n| 2020 | 3 |\n", True)
    assert [c.text for c in pt] == ["A área é A é igual a pi r ao quadrado.", "Há uma tabela na tela: Ano, Valor."]


def test_the_model_is_told_what_the_chat_can_set(tmp_path):
    from arnold.core.identity import Brain

    prompt = Brain(tmp_path / "identity.json").system_prompt(include_private=False, spoken=True)
    assert "LaTeX between $ signs" in prompt and "Markdown table" in prompt
