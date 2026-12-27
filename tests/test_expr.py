"""The formula reader: safe, and the same in Python and in the visual page (one shared fixture)."""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from arnold.visual import expr

CASES = json.loads((Path(__file__).parent / "fixtures" / "expr_cases.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", CASES["values"], ids=[f"{i}:{c['text']}" for i, c in enumerate(CASES["values"])])
def test_value_tex_and_python_match_the_page(case):
    got = expr.compile(case["text"], case["names"])(*case["values"])
    want = case["result"]
    if want == "nan":
        assert math.isnan(got)
    elif want in ("inf", "-inf"):
        assert got == float(want)
    else:
        assert got == pytest.approx(want, rel=1e-12, abs=1e-12)
    assert expr.tex(case["text"], case["names"]) == case["tex"]
    assert expr.python(case["text"], case["names"]) == case["python"]


@pytest.mark.parametrize("text", CASES["refused"], ids=[f"{i}" for i in range(len(CASES["refused"]))])
def test_what_is_not_a_formula_is_refused(text):
    with pytest.raises(expr.ExprError):
        expr.compile(text, ["x"])


def test_uses_tells_which_names_matter():
    tree = expr.parse("a*sin(x)+max(b,1)", ("x", "a", "b", "c"))
    assert expr.uses(tree, "a") and expr.uses(tree, "b") and not expr.uses(tree, "c")


def test_python_text_is_python():
    for case in CASES["values"]:
        compile(expr.python(case["text"], case["names"]), "formula", "eval")
