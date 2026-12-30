"""The newer visual kinds: what models write is read leniently, what reaches the screen is checked strictly, and what
needs no model (circuits, months, equations, pasted tables) is built exactly."""
from __future__ import annotations

import copy
import json
import random
import re
from datetime import date
from fractions import Fraction
from pathlib import Path

import pytest

from arnold.visual import builders, kind_catalog, kind_normalize as kn, kinds, labs, lenient, logic_expr
from arnold.visual.spec import VisualError, checked_proposal, describe, items

FIX = Path(__file__).parent / "fixtures" / "visual"
TODAY = date(2026, 12, 27)                       # a Sunday


def fixture(name: str) -> dict:
    return json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))


def read(kind: str, obj: dict, question: str = "", pt: bool = False) -> dict:
    """A model's reply as the page would get it."""
    return checked_proposal(kn.normalize(kind, copy.deepcopy(obj), pt=pt, question=question))


# -- the strict door ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["calendar", "dynamics", "dynamics_one", "dynamics_units", "lesson", "logic", "math", "math_plot", "motion", "motion_shapes",
                                  "sheet", "space_attractor", "space_current", "space_curve", "space_helix", "space_knot", "space_particle", "space_waves", "system_arnold", "system_plain", "system_thought",
                                  "timeline_lanes", "timeline_scale"])
def test_the_fixtures_of_the_new_kinds_are_valid_and_described(name):
    spec = fixture(name)
    assert checked_proposal(copy.deepcopy(spec)) == spec
    assert spec["title"][:20] in describe(spec) and items(spec)


@pytest.mark.parametrize("name,change,why", [
    ("dynamics", lambda s: s["variables"][0].update(rate="a*R - q"), "unknown name q"),
    ("dynamics", lambda s: s["variables"][0].update(rate="a*r"), "unknown name r"),            # R is not r
    ("dynamics", lambda s: s["parameters"][0].update(value=99), "range"),
    ("dynamics", lambda s: s["variables"][1].update(id="R"), "repeats a name"),
    ("space_knot", lambda s: s["objects"][0].update(x="__import__('os')"), ""),
    ("space_knot", lambda s: s["objects"][0].update(x="R*cos(q9)"), "unknown name q9"),
    ("space_knot", lambda s: s["objects"][0].pop("y"), "needs y"),
    ("space_knot", lambda s: s["parameters"][0].update(id="s"), "already means"),
    ("space_knot", lambda s: s["parameters"][0].update(value=1e6), "range"),
    ("space_knot", lambda s: s["objects"][0].update(x="1/0", y="1/0", z="1/0"), "no value"),
    ("space_knot", lambda s: s["objects"].append(dict(s["objects"][0])), "repeats an object"),
    ("space_particle", lambda s: s["state"][0].update(rate="vx + nothing"), "unknown name nothing"),
    ("space_curve", lambda s: s["objects"][0].update(type="surface", z="u"), "3D"),
    ("system_thought", lambda s: s["links"][0].update(to="ghost"), "does not exist"),
    ("system_thought", lambda s: s["links"][0].update(to=s["links"][0]["from"]), "to itself"),
    ("system_thought", lambda s: s["links"].append(dict(s["links"][0])), "repeats a link"),
    ("system_thought", lambda s: s["parts"][0].update(group="ghost"), "not listed"),
    ("system_thought", lambda s: s["modes"][0]["steps"][0].update(at="ghost"), "does not exist"),
    ("system_thought", lambda s: s["modes"][0]["steps"][0]["values"].pop(), "one value per figure"),
    ("system_thought", lambda s: s["parts"][0].update(label="<script>"), ""),
    ("math", lambda s: s["steps"][0].update(tex="\\href{x}{y}"), ""),
    ("math", lambda s: s["steps"][0].update(tex="\\includegraphics{x}"), ""),
    ("motion", lambda s: s["steps"][0]["actions"][0].update(id="ghost"), "not on the stage"),
    ("motion", lambda s: s["steps"][0]["actions"].append({"do": "wait", "seconds": 1e9}), ""),
    ("lesson", lambda s: next(q for q in s["steps"] if q["type"] == "choice").update(answer=9), "does not exist"),
    ("logic", lambda s: s["outputs"][0].update(formula="A and Z"), ""),
    ("sheet", lambda s: s["rows"][0].pop(), "one cell per column"),
    ("sheet", lambda s: s["columns"][3].update(formula="D*2"), "from itself"),
    ("sheet", lambda s: s["columns"][3].update(formula="__import__('os')"), ""),
    ("calendar", lambda s: s["events"][0].update(date="2026-02-31"), "not a date"),
    ("calendar", lambda s: s["events"][0].update(end="2020-01-01"), "before it starts"),
    ("calendar", lambda s: s["events"][0].update(label="<b>x</b>"), "")])
def test_what_breaks_a_rule_never_reaches_the_page(name, change, why):
    spec = fixture(name)
    change(spec)
    with pytest.raises(VisualError) as err:
        checked_proposal(spec)
    assert why in str(err.value)


def test_every_catalogue_example_is_valid():
    for type_id, example in kind_catalog.EXAMPLES.items():
        spec = read(kind_catalog.ENTRIES[type_id]["kind"], json.loads(example))
        assert spec["kind"] == kind_catalog.ENTRIES[type_id]["kind"] and "pattern only" in spec["title"]


# -- the lenient reader ------------------------------------------------------------------------------------
def test_dynamics_are_read_from_many_spellings():
    s = read("dynamics", {"title": "Rabbits & foxes", "variables": {"rabbits": {"initial": 40, "equation": "a*rabbits - b*rabbits*foxes"},
                                                                    "foxes": {"initial": 9, "equation": "d*rabbits*foxes - g*foxes"}},
                          "parameters": {"a": 1.1, "b": 0.4, "d": 0.1, "g": 0.4}, "duration": "50"})
    assert [v["id"] for v in s["variables"]] == ["rabbits", "foxes"] and [p["id"] for p in s["parameters"]] == ["a", "b", "d", "g"]
    s = read("dynamics", {"variables": [{"name": "Coffee temp", "symbol": "T", "initial_value": "90 °C", "derivative": "dT/dt = -k*(T - Troom)"}],
                          "parameters": [{"name": "k", "value": "0.05 per min"}, {"name": "Troom", "label": "Room", "value": 20, "min": 0, "max": 40}],
                          "duration": 60, "time_unit": "minutes"})
    assert s["variables"] == [{"id": "T", "label": "Coffee temp", "start": 90.0, "rate": "-k*(T - Troom)"}]
    s = read("dynamics", {"variables": [{"id": "N", "label": "People", "start": "1,000", "rate": "rN(1-N/K)"}],
                          "parameters": [{"id": "r", "label": "Growth", "value": 0.3}, {"id": "K", "label": "Limit", "value": "10 000"}], "duration": 40})
    assert s["variables"][0]["start"] == 1000 and s["variables"][0]["rate"] == "(r*N)(1-N/K)" and s["parameters"][1]["value"] == 10000


def test_temperature_is_never_read_as_time():
    with pytest.raises(VisualError, match="unknown name T"):
        read("dynamics", {"variables": [{"id": "H", "label": "Heat", "start": 5, "rate": "-k*T"}], "parameters": [{"id": "k", "label": "k", "value": .3}], "duration": 40})


def test_scenes_are_read_from_many_spellings():
    s = read("space", {"title": "Torus knot", "view": "3D", "parameters": {"p": 2, "q": {"value": 3, "min": 1, "max": 9}}, "objects": [
        {"kind": "parametric_curve", "name": "Knot", "colour": "gold", "t_range": [0, "2*pi"], "x": "(2+cos(q*t))*cos(p*t)", "y": "(2 + cos(q*t))*sin(p*t)", "z": "sin(q*t)"}]})
    knot = s["objects"][0]
    assert knot["type"] == "curve" and knot["color"] == "amber" and (knot["from"], knot["to"]) == ("0", "2*pi")
    assert "s" in knot["x"] and [p["id"] for p in s["parameters"]] == ["p", "q"] and "view" not in s
    s = read("space", {"parameters": [], "state": [{"id": "x", "start": 1, "rate": "-y"}, {"id": "y", "start": 0, "rate": "x"}], "objects": [{"type": "particle", "label": "Moon", "x": "x", "y": "y", "trail": 9000}]})
    assert s["view"] == "flat" and s["objects"][0]["trail"] == 5000                       # nothing in it is ever above the floor
    with pytest.raises(VisualError):
        read("space", {"objects": [{"type": "curve", "label": "empty"}]})


def test_systems_are_read_from_many_spellings():
    s = read("system", {"title": "A web page", "nodes": [{"name": "Your browser", "description": "Asks"}, {"name": "DNS server", "icon": "search"}, {"id": "srv", "label": "Web server", "group": "Data centre"}],
                        "clusters": [{"name": "Data centre"}, {"name": "Nobody here"}],
                        "edges": [{"source": "Your browser", "target": "DNS server"}, {"source": "DNS server", "target": "srv", "type": "signal"}, {"source": "srv", "target": "Your browser", "type": "feedback"},
                                  {"source": "srv", "target": "a ghost"}, {"source": "srv", "target": "srv"}],
                        "metrics": [{"name": "Time", "unit": "ms"}],
                        "scenarios": [{"name": "First visit", "steps": [{"node": "Your browser", "action": "Ask", "values": [0]}, {"node": "ghost", "action": "?"}, {"node": "srv", "text": "Sends the page.", "values": [80]}]}]})
    assert [p["look"] for p in s["parts"]] == ["screen", "lens", "globe"] and s["parts"][2]["group"] == "data_centre" and len(s["groups"]) == 1
    assert [a.get("kind") for a in s["links"]] == [None, "control", "back"]
    assert [q["at"] for q in s["modes"][0]["steps"]] == ["your_browser", "srv"] and s["figures"] == [{"label": "Time", "unit": "ms"}]
    s = read("system", {"parts": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}], "links": [{"from": "a", "to": "b"}], "figures": [{"label": "Heat"}],
                        "modes": [{"label": "x", "steps": [{"at": "a", "do": "Go", "values": [1]}, {"at": "b", "do": "Stop"}]}]})
    assert "figures" not in s and all("values" not in q for q in s["modes"][0]["steps"])        # known at one step only: not a figure


def test_a_lesson_is_read_from_many_spellings():
    s = read("lesson", {"title": "T", "steps": [
        {"type": "text", "content": "Think of water."}, {"question": "Pick", "options": [{"text": "a1"}, {"text": "b1", "correct": True}]},
        {"type": "true_false", "question": "The sky is blue", "answer": True}, {"type": "multiple-choice", "question": "Which?", "options": {"A": "red", "B": "blue"}, "answer": "B"},
        {"type": "multiple_choice", "question": "What pushes?", "choices": ["A) Voltage", "B) Colour"], "correct": "A"},
        {"type": "numeric", "question": "12 V over 4 ohm?", "answer": "3 A"}, {"type": "ordering", "question": "Order", "items": ["one", "two", "three"]}]})
    assert [q["type"] for q in s["steps"]] == ["explain", "choice", "choice", "choice", "choice", "number", "order"]
    assert [q["answer"] for q in s["steps"] if "answer" in q] == [1, 0, 1, 0, 3] and s["steps"][4]["options"] == ["Voltage", "Colour"]
    assert s["steps"][5]["unit"] == "A"


def test_sums_in_a_lesson_are_marked_by_arithmetic_not_by_the_model():
    s = read("lesson", {"steps": [{"type": "explain", "text": "x"}, {"type": "number", "text": "What is 7 * 8?", "answer": 54},
                                  {"type": "choice", "text": "2 + 3 = ?", "options": ["6", "5"], "answer": 0}]})
    assert s["steps"][1]["answer"] == 56 and s["steps"][2]["answer"] == 1
    assert kn.computed("What is 1/2 + 1/4?") == 0.75 and kn.computed("7 × 8 = ?") == 56
    assert kn.computed("How many legs has a spider?") is None and kn.computed("1914-1918") is None and kn.computed("7 * 8") is None


def test_a_lesson_about_a_lab_lets_the_reader_try_it():
    plain = {"steps": [{"type": "explain", "text": "Waves add."}, {"type": "choice", "text": "How many?", "options": ["1", "2"], "answer": "2"}]}
    s = read("lesson", plain, question="teach me fourier series")
    tried = next(q for q in s["steps"] if q["type"] == "explore")
    assert tried["lab"] == "epicycles" and "goal" in tried


def test_every_goal_the_lessons_use_can_be_reached(monkeypatch):
    for lab_id in kn._GOALS:
        monkeypatch.setattr(labs, "named", lambda text, one=lab_id: [one])
        for pt in (False, True):
            step = kn.explore_step("x", pt)
            assert step, lab_id
            checked_proposal({"version": 2, "kind": "lesson", "title": "x", "summary": "y", "lang": "pt" if pt else "en",
                              "steps": [{"type": "explain", "text": "a"}, step]})


def test_a_derivation_drops_what_would_not_typeset():
    s = read("math", {"steps": ["a^2+b^2=c^2", {"latex": "c = \\sqrt{a^2+b^2}", "text": "Take the root"}, {"tex": "$$c = 5$$", "explanation": "with $a=3$"},
                                {"tex": "\\frac{a}{b", "note": "broken"}]})
    assert [q["tex"] for q in s["steps"]] == ["a^2+b^2=c^2", "c = \\sqrt{a^2+b^2}", "c = 5"] and s["steps"][2]["note"] == "with $a=3$"


@pytest.mark.parametrize("raw,tex", [(r'{"tex": "\frac{a}{b} \times \nu \right) \beta"}', r"\frac{a}{b} \times \nu \right) \beta"),
                                     (r'{"tex": "\\frac{a}{b} \\theta"}', r"\frac{a}{b} \theta"), (r'{"tex": "a \, b \{ x \}"}', r"a \, b \{ x \}")])
def test_tex_in_json_survives_missing_escapes(raw, tex):
    assert lenient.loads_object(kn.tex_escapes(raw))["tex"] == tex


def test_circuits_and_animations_are_read_from_many_spellings():
    s = read("logic", {"inputs": ["A", "B", "Cin"], "outputs": {"Sum": "A ⊕ B ⊕ Cin", "Carry": "(A ∧ B) ∨ (Cin ∧ (A ⊕ B))"}})
    assert [i["id"] for i in s["inputs"]] == ["A", "B", "Cin"] and s["outputs"][0]["formula"] == "(A xor B) xor Cin"
    s = read("logic", {"inputs": [{"name": "Door open"}, {"name": "Key in"}], "outputs": [{"name": "Alarm", "expression": "Door open AND NOT Key in"}]})
    assert s["outputs"] == [{"label": "Alarm", "formula": "D and not K"}] and s["inputs"][0] == {"id": "D", "label": "Door open"}
    s = read("motion", {"objects": [{"id": "sq", "type": "square", "side": 2, "position": [1, 1]}, {"id": "ci", "type": "circle", "radius": 1.5, "color": "Blue"}],
                        "steps": [{"note": "go", "actions": ["create sq", "write ci"]},
                                  {"note": "turn", "actions": [{"action": "transform", "target": "sq", "to": "ci", "run_time": 2}, "fade_out(ci)"]}]})
    assert [[a["do"] for a in q["actions"]] for q in s["steps"]] == [["draw", "draw"], ["morph", "fade_out"]]


# -- sheets ------------------------------------------------------------------------------------------------
def sheet(columns: list, rows: list) -> dict:
    return read("sheet", {"title": "t", "columns": columns, "rows": rows})


def test_one_formula_down_a_column_becomes_the_columns_formula():
    for rows in ([["Pen", 2, 3, "=B2*C2"], ["Ink", 5, 1, "=B3*C3"]], [["Pen", 2, 3, "=Price*Qty"], ["Ink", 5, 1, "=Price*Qty"]]):
        s = sheet(["Item", "Price", "Qty", "Total"], rows)
        assert s["columns"][3]["formula"] == "B*C" and [r[3] for r in s["rows"]] == [None, None]


@pytest.mark.parametrize("columns,rows,last", [
    (["Item", "Price", "Total"], [["Pen", 2, "=B2*2"], ["Ink", 5, "=B3*7"]], [4, 35]),
    (["Item", "Cost"], [["A", 10], ["B", 20], ["Total", "=SUM(B2:B3)"], ["Mean", "=AVERAGE(B2:B3)"], ["Tax", "=B4*10%"]], [10, 20, 30, 15, 3]),
    (["Item", "Cost"], [["A", 10], ["B", 20], ["Total", "=SUM(B1:B2)"]], [10, 20, 30]),                   # numbered from the first data row
    (["Item", "Cost", "Share"], [["A", 10, "=B1/SUM(B$1:B$2)"], ["B", 30, "=B2/SUM($B$1:$B$2)"]], [0.25, 0.75]),
    (["Q", "Jan", "Feb", "Sum"], [["x", 1, 2, "=SUM(B2:C2)"], ["y", 3, 4, "=B3+C3"]], [3, 7]),
    (["Item", "Cost"], [["A", "=B3"], ["B", "=B2"], ["C", "=1/0"], ["D", '=HYPERLINK("x")'], ["E", "=ROUND(SQRT(2),2)"]], [None, None, None, None, 1.41])])
def test_formulas_in_single_cells_are_worked_out(columns, rows, last):
    assert [r[-1] for r in sheet(columns, rows)["rows"]] == last


def test_numbers_are_read_as_people_write_them():
    s = sheet(["Item", "Cost (€)", "Share"], [["Pen", "1,234.50", "12%"], ["Book", "$3", "n/a"], ["Total", "(20)", "—"]])
    assert s["columns"][1] == {"name": "Cost", "unit": "€"} and s["rows"][0][1:] == [1234.5, 12] and s["rows"][1][1:] == [3, None]


# -- calendars ----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("said,day", [("March 3", "2027-03-03"), ("3 de março", "2027-03-03"), ("15/03", "2027-03-15"), (15, "2027-03-15"), ("2027-03-09", "2027-03-09")])
def test_days_as_people_write_them(said, day):
    assert kn.day_of(said, "2027-03", TODAY, pt=isinstance(said, str) and "/" in said) == day


def test_a_plan_by_weekday_starts_with_the_coming_week():
    assert kn.day_of("Monday", "2026-12", TODAY) == "2026-12-28" and kn.day_of("quarta", "2026-12", TODAY, pt=True) == "2026-12-30"


def test_a_calendar_is_read_from_many_spellings():
    s = kn.calendar({"month": "March 2027", "events": [{"date": "March 3", "title": "Start"}, {"date": "2027-03-10", "end_date": "2027-03-12", "name": "Trip", "time": "9am - 11:30"},
                                                       {"start": "2027-03-03T09:00:00", "end": "2027-03-03T10:30:00", "title": "Call"}]}, False, TODAY)
    assert s["month"] == "2027-03" and {"date": "2027-03-10", "end": "2027-03-12", "label": "Trip", "time": "09:00", "until": "11:30"} in s["events"]
    assert {"date": "2027-03-03", "label": "Call", "time": "09:00", "until": "10:30"} in s["events"]


# -- built without a model -----------------------------------------------------------------------------------
@pytest.mark.parametrize("text,inputs,outputs", [
    ("truth table of A and (B or not C)", ["A", "B", "C"], ["A and (B or not C)"]), ("show me a half adder", ["A", "B"], ["A xor B", "A and B"]),
    ("tabela verdade de A e (B ou não C)", ["A", "B", "C"], ["A and (B or not C)"]), ("logic circuit for p -> q", ["p", "q"], ["p -> q"]),
    ("what is a NAND gate?", ["A", "B"], ["A nand B"])])
def test_circuits_are_read_from_the_question(text, inputs, outputs):
    s = checked_proposal(builders.logic(text))
    assert [i["id"] for i in s["inputs"]] == inputs and [o["formula"] for o in s["outputs"]] == outputs


@pytest.mark.parametrize("text", ["logic behind the war", "truth table for the statement that dogs bark", "what may the calendar show?", "calendar for my study plan",
                                  "E = mc^2", "2 + 2 = 4", "solve x^3 = 8", "buy milk, eggs\nand bread, butter\nthen rest, sleep"])
def test_nothing_is_built_from_what_only_looks_like_one(text):
    assert builders.build(text, today=TODAY) is None


@pytest.mark.parametrize("text,month", [("show me a calendar", "2026-12"), ("calendar of March 2027", "2027-03"), ("calendário de março de 2027", "2027-03"),
                                        ("calendar for next month", "2027-01"), ("show me the calendar for february", "2027-02")])
def test_months_are_read_from_the_question(text, month):
    assert checked_proposal(builders.calendar(text, today=TODAY))["month"] == month


def answer(spec: dict) -> set:
    """The roots a worked solution states."""
    def number(t: str) -> Fraction:
        m = re.fullmatch(r"(-?)\\frac\{(\d+)\}\{(\d+)\}", t)
        return Fraction(-1 if m[1] else 1) * Fraction(int(m[2]), int(m[3])) if m else Fraction(t)

    line = next(s["tex"] for s in spec["steps"] if s["tex"].startswith("x_1") or re.fullmatch(r"x = -?(\d+|\\frac\{\d+\}\{\d+\})", s["tex"]))
    return {number(t) for t in re.findall(r"= (-?(?:\\frac\{\d+\}\{\d+\}|\d+))", line)}


def test_worked_solutions_are_right():
    """Equations made from known roots: whatever is stated must be exactly those roots."""
    rnd = random.Random(7)
    for _ in range(250):
        r1, r2 = Fraction(rnd.randint(-9, 9), rnd.choice([1, 1, 2, 3])), Fraction(rnd.randint(-9, 9), rnd.choice([1, 1, 2]))
        a = rnd.choice([1, 1, -1, 2, 5]) * r1.denominator * r2.denominator
        b, c, move = -a * (r1 + r2), a * r1 * r2, rnd.randint(-5, 5)
        text = f"solve {a}x^2 {'+' if b >= 0 else '-'} {abs(b)}x {'+' if c + move >= 0 else '-'} {abs(c + move)} = {move}"
        assert answer(checked_proposal(builders.equation(text))) == {r1, r2}, text
    for _ in range(120):
        p, q, r, t = (rnd.randint(-9, 9) for _ in range(4))
        text = f"solve {p}x + {q} = {r}x + {t}".replace("+ -", "- ")
        spec = builders.equation(text) if p != r and (p, q, r) != (1, 0, 0) else None
        assert spec is None or answer(spec) == {Fraction(t - q, p - r)}, text


def test_special_equations():
    tex = lambda q: [s["tex"] for s in builders.equation(q)["steps"]]                                  # noqa: E731
    assert tex("x^2 - 6x + 9 = 0")[-1] == "x^2 - 6x + 9 = (x - 3)^2"
    assert tex("x^2 + 4 = 0")[-1] == "x = \\pm 2\\, i" and tex("resolva 2x² - 4x - 1 = 0")[-1] == "x = 1 \\pm \\frac{1}{2}\\sqrt{6}"
    assert tex("solve 2x + 3 = 2x + 5")[-1] == "-2 = 0" and builders.equation("solve x = 5") is None


def test_a_pasted_table_becomes_a_sheet():
    s = checked_proposal(builders.sheet("analyse this:\nMonth,Sales (€),Costs\nJan,1200,800\nFeb,1300.5,790\nMar,900,810"))
    assert s["columns"][1] == {"name": "Sales", "unit": "€"} and s["rows"][1] == ["Feb", 1300.5, 790] and s["chart"] == "line"
    s = checked_proposal(builders.sheet("| Country | GDP | Pop |\n|---|---|---|\n| Brazil | 2.1 | 214 |\n| Chile | 0.3 | 19 |\n| Peru | 0.24 | 33 |"))
    assert s["chart"] == "bar" and len(s["rows"]) == 3
    s = checked_proposal(builders.sheet("Ano;Vendas\n2019;1.200,50\n2020;1.300,75\n2021;900,10"))
    assert s["rows"][0] == [2019, 1200.5]


# -- boolean formulas ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,on", [("A and B", {(1, 1)}), ("A or B", {(0, 1), (1, 0), (1, 1)}), ("A xor B", {(0, 1), (1, 0)}), ("A nand B", {(0, 0), (0, 1), (1, 0)}),
                                     ("not A or B", {(0, 0), (0, 1), (1, 1)}), ("A -> B", {(0, 0), (0, 1), (1, 1)}), ("A <-> B", {(0, 0), (1, 1)}),
                                     ("A ∧ ¬B", {(1, 0)}), ("A e não B", {(1, 0)}), ("!(A & B)", {(0, 0), (0, 1), (1, 0)})])
def test_truth_tables(text, on):
    tree = logic_expr.parse(text, ["A", "B"])
    assert {tuple(map(int, row)) for row, value in logic_expr.table(tree, ["A", "B"]) if value} == on
    again = logic_expr.parse(logic_expr.text(tree), ["A", "B"])
    assert logic_expr.table(again, ["A", "B"]) == logic_expr.table(tree, ["A", "B"])


@pytest.mark.parametrize("text", ["", "A and", "A B C", "A and Z", "(A", "import os", "A.__class__"])
def test_what_is_no_boolean_formula(text):
    with pytest.raises(logic_expr.LogicError):
        logic_expr.parse(text, ["A", "B"])


def test_the_new_kinds_are_known_everywhere():
    from arnold.visual import catalog, spec

    assert set(kinds.KINDS) <= set(spec.KINDS) and set(kinds.KINDS) <= {e["kind"] for e in catalog.CATALOG.values()}
