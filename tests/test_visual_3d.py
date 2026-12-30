"""The 3D visual types: molecules (chem.py), models built from typed solids, and z = f(x, y) surfaces.

Pure Python: the geometry, the checks every reply goes through, and how a message is routed to them.
The page drawing them is covered by test_visual_host (every fixture, including scene_molecule,
scene_model and scene_surface, is drawn by the real page there).
"""
from __future__ import annotations

import json
import math

import pytest

from arnold.visual import catalog, chem, choose, composer, gallery, normalize, planner, templates
from arnold.visual.spec import VisualError, checked_proposal, item_ids


def _atoms(spec):
    return spec["molecule"]["atoms"], spec["molecule"]["bonds"]


def _angle(atoms, a, centre, b):
    p, c, q = ([atoms[i][k] for k in "xyz"] for i in (a, centre, b))
    u = [p[k] - c[k] for k in range(3)]
    v = [q[k] - c[k] for k in range(3)]
    dot = sum(u[k] * v[k] for k in range(3))
    return math.degrees(math.acos(max(-1.0, min(1.0, dot / math.hypot(*u) / math.hypot(*v)))))


def _neighbours(bonds, i):
    return [b["b"] if b["a"] == i else b["a"] for b in bonds if i in (b["a"], b["b"])]


def _angles_at(spec, el):
    atoms, bonds = _atoms(spec)
    centre = next(i for i, a in enumerate(atoms) if a["el"] == el)
    nb = _neighbours(bonds, centre)
    return [_angle(atoms, nb[i], centre, nb[j]) for i in range(len(nb)) for j in range(i + 1, len(nb))]


def _off_plane(points):
    """Largest distance of the points from their best plane (Å)."""
    n = len(points)
    c = [sum(p[k] for p in points) / n for k in range(3)]
    best = None
    for normal in _normals():
        d = max(abs(sum((p[k] - c[k]) * normal[k] for k in range(3))) for p in points)
        best = d if best is None else min(best, d)
    return best


def _normals(steps=90):
    for i in range(steps):
        for j in range(steps * 2):
            th, ph = math.pi * i / steps, math.pi * j / steps
            yield (math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), math.cos(th))


# -- the molecule table ---------------------------------------------------------------------------
def test_every_table_molecule_parses_to_its_formula_and_validates_in_both_languages():
    assert len(chem.MOLECULES) >= 60
    for key, row in chem.MOLECULES.items():
        atoms, bonds = chem.parse_smiles(row[3])
        assert chem.counts(atoms) == chem.formula_counts(row[2]), key
        for pt in (False, True):
            spec = checked_proposal(chem.molecule(key, pt))
            assert spec["molecule"]["formula"] == row[2]
            els = {a["el"] for a in spec["molecule"]["atoms"]}
            assert {x["id"] for x in spec["molecule"]["legend"] if x["id"] != "bonds"} == {f"el-{e}" for e in els}


_FEMININE = ("amida", "amina", "molécula", "ligação", "cadeia", "base", "carbonila", "hélice", "pirâmide",
             "hidroxila", "estrutura", "forma")
_MASCULINE = ("anel", "grupo", "átomo", "ácido", "éster", "carbono", "hidrogênio", "elétron", "par")


def test_the_portuguese_descriptions_agree_in_gender():
    # 0.49: paracetamol read "Um amida e um OH ..." (amida is feminine)
    import re
    wrong = re.compile(r"\b(?:um|o)\s+(?:" + "|".join(_FEMININE) + r")\b|\b(?:uma|a)\s+(?:" + "|".join(_MASCULINE)
                       + r")\b", re.I)
    found = [(key, m.group(0)) for key, row in chem.MOLECULES.items() for m in wrong.finditer(row[5])]
    assert found == []


@pytest.mark.parametrize("key, el, lo, hi", [
    ("water", "O", 100, 110),            # bent, squeezed by two lone pairs (104.5)
    ("ammonia", "N", 102, 112),          # trigonal pyramid (107)
    ("methane", "C", 107.5, 111.5),      # tetrahedral (109.5)
    ("carbon_dioxide", "C", 175, 180.01),     # linear
    ("boron_trifluoride", "B", 117, 123),     # trigonal planar
])
def test_vsepr_geometry_gives_the_textbook_angles(key, el, lo, hi):
    angles = _angles_at(chem.molecule(key), el)
    assert angles and all(lo <= a <= hi for a in angles), angles


def test_octahedral_and_flat_molecules_keep_their_shape():
    sf6 = _angles_at(chem.molecule("sulfur_hexafluoride"), "S")
    assert sorted(round(a / 90) for a in sf6) == [1] * 12 + [2] * 3            # twelve 90° and three 180°
    for key in ("benzene", "naphthalene", "ethylene"):
        atoms, _ = _atoms(chem.molecule(key))
        assert _off_plane([[a[k] for k in "xyz"] for a in atoms]) < 0.08, key
    atoms, _ = _atoms(chem.molecule("acetylene"))
    carbons = [i for i, a in enumerate(atoms) if a["el"] == "C"]
    hydrogens = [i for i, a in enumerate(atoms) if a["el"] == "H"]
    assert _angle(atoms, hydrogens[0], carbons[0], carbons[1]) > 175


def test_atoms_never_overlap_and_bonds_have_sensible_lengths():
    for key in chem.MOLECULES:
        atoms, bonds = _atoms(chem.molecule(key))
        for b in bonds:
            p, q = atoms[b["a"]], atoms[b["b"]]
            d = math.dist([p[k] for k in "xyz"], [q[k] for k in "xyz"])
            assert 0.6 <= d < 2.4, (key, b, d)                                   # H-H is the shortest


def test_molecule_names_formulas_and_common_words():
    assert chem.molecule_in("the shape of caffeine") == "caffeine"
    assert chem.molecule_in("mostre a molécula de etanol") == "ethanol"
    assert chem.molecule_in("draw H2O") == "water"
    assert chem.named_by_formula("show me CO2") and not chem.named_by_formula("show me carbon dioxide")
    assert chem.common_name("show me water") and not chem.common_name("show me caffeine")


# -- molecules the model describes ---------------------------------------------------------------
def test_a_model_molecule_is_checked_for_valence_and_gets_its_hydrogens():
    atoms, bonds = chem.from_model("propene", ["C", "C", "C"], [[0, 1, 2], [1, 2, 1]])
    assert chem.counts(atoms) == {"C": 3, "H": 6}
    with pytest.raises(chem.ChemError, match="has 5 bonds"):
        chem.from_model("CH5", ["C", "H", "H", "H", "H", "H"], [[0, i, 1] for i in range(1, 6)])
    with pytest.raises(chem.ChemError, match="not C2H6O|C2H6O"):
        chem.from_model("ethanol", ["C", "O"], [[0, 1, 1]], "C2H6O")
    with pytest.raises(chem.ChemError):
        chem.from_model("loop", ["C", "C"], [[0, 0, 1]])
    with pytest.raises(chem.ChemError):
        chem.from_model("bits", ["C", "O", "N"], [[0, 1, 2]])                  # N bonded to nothing


def test_normalize_molecule_prefers_the_table_and_reports_model_errors_for_a_repair():
    spec = normalize.normalize("molecule", {"name": "Caffeine", "atoms": ["C"], "bonds": []})
    assert spec["molecule"]["formula"] == "C8H10N4O2"                          # exact, not the reply's atoms
    made = normalize.normalize("molecule", {"name": "Propanoic acid", "formula": "C3H6O2",
                                            "atoms": ["C", "C", "C", "O", "O"],
                                            "bonds": [{"a": 0, "b": 1, "order": 1}, {"a": 1, "b": 2, "order": 1},
                                                      {"a": 2, "b": 3, "order": 2}, {"a": 2, "b": 4, "order": 1}]})
    checked_proposal(made)
    assert made["molecule"]["formula"] == "C3H6O2" and "valences checked" in made["summary"]
    with pytest.raises(VisualError, match="bonds"):
        normalize.normalize("molecule", {"name": "pentavalent", "atoms": ["C", "H", "H", "H", "H", "H"],
                                         "bonds": [[0, i, 1] for i in range(1, 6)]})


def test_the_validator_refuses_broken_molecules():
    good = chem.molecule("water")
    checked_proposal(good)

    def broken(change):
        spec = json.loads(json.dumps(good))
        change(spec["molecule"])
        with pytest.raises(VisualError):
            checked_proposal(spec)

    broken(lambda m: m["bonds"].append({"a": 0, "b": 9, "order": 1}))           # no atom 9
    broken(lambda m: m["bonds"].append(dict(m["bonds"][0])))                     # the same bond twice
    broken(lambda m: m["bonds"].append({"a": 1, "b": 2, "order": 1}))           # H with two bonds
    broken(lambda m: m["atoms"][1].update(x=m["atoms"][0]["x"], y=m["atoms"][0]["y"], z=m["atoms"][0]["z"]))
    broken(lambda m: m["legend"].pop(0))                                          # an element left out
    broken(lambda m: m["atoms"][0].update(el="Qq"))


# -- surfaces z = f(x, y) ------------------------------------------------------------------------
def test_two_variable_formulas_are_parsed_safely():
    f = templates.compile_expr2("x^2 - y^2")
    assert f(2, 1) == 3
    assert abs(templates.compile_expr2("z = sin(x) * cos(y)")(math.pi / 2, 0) - 1) < 1e-9
    assert abs(templates.compile_expr2("f(x,y) = exp(-(x^2 + y^2))")(0, 0) - 1) < 1e-9
    for bad in ("__import__('os')", "x; y", "open(x)", "a + b", "x.__class__", "lambda: 1"):
        try:
            g = templates.compile_expr2(bad)
        except Exception:
            continue                                                             # refused while parsing
        assert g is None, bad
    with pytest.raises(Exception):
        templates.compile_expr("x + y")                                          # a curve has one variable


def test_surface_formulas_are_found_in_a_message():
    assert templates.surface_expressions_in("plot z = sin(x)*cos(y)") == ["sin(x)*cos(y)"]
    assert templates.surface_expressions_in("show me a 3D surface plot of x^2 - y^2") == ["x^2 - y^2"]
    assert templates.surface_expressions_in("what is 2 + 2?") == []
    assert templates.surface_expressions_in("plot y = x^2") == []                  # a curve, not a surface


def test_surface_grid_points_gaps_and_clipping():
    s = templates.surface_plot("x^2 + y^2", None, None, False, "Bowl", None, None)
    checked_proposal(s)
    grid = s["surface"]
    assert grid["n"] == 41 and len(grid["z"]) == 41 * 41
    assert min(grid["z"]) == grid["z_min"] == 0 and max(grid["z"]) == grid["z_max"]
    low = next(p for p in grid["points"] if p["id"] == "min")
    assert (low["x"], low["y"], low["z"]) == (0, 0, 0)
    dome = templates.surface_plot("sqrt(1 - x^2 - y^2)", -1.1, 1.1, False, "Dome", None, None)
    checked_proposal(dome)
    assert dome["surface"]["holes"]                                              # outside the unit disc: undefined
    assert templates.surface_plot("sqrt(-1 - x^2 - y^2)", None, None, False, "", None, None) is None
    spike = templates.surface_plot("1 / (x^2 + y^2)", None, None, False, "", None, None)
    checked_proposal(spike)
    assert spike["surface"].get("clipped") is True


def test_the_validator_refuses_broken_surfaces():
    good = templates.surface_plot("x * y", None, None, False, "", None, None)
    for change in (lambda s: s["z"].pop(), lambda s: s.update(holes=[99999]), lambda s: s.update(z_min=5, z_max=1),
                   lambda s: s["points"].append(dict(s["points"][0]))):
        spec = json.loads(json.dumps(good))
        change(spec["surface"])
        with pytest.raises(VisualError):
            checked_proposal(spec)


def test_normalize_surface_reads_the_reply_or_the_question_and_explains_a_bad_formula():
    s = normalize.normalize("surface", {"expression": "z = x*y"}, question="a saddle")
    assert s["surface"]["expression"] == "x*y"
    s = normalize.normalize("surface", {}, question="plot z = cos(x) + cos(y)")
    assert s["surface"]["expression"] == "cos(x) + cos(y)"
    with pytest.raises(VisualError, match="formula"):
        normalize.normalize("surface", {"expression": "the height of the hill"}, question="")


# -- 3D models from typed solids -----------------------------------------------------------------
ROCKET = {"title": "Rocket", "parts": [
    {"shape": "cylinder", "label": "Body", "position": [0, 0, 0], "size": [1, 4, 1], "color": "white", "finish": "shiny"},
    {"shape": "cone", "label": "Nose", "position": [0, 2.6, 0], "size": [1, 1.2, 1], "color": "red"},
    {"shape": "box", "label": "Fin", "position": [0.7, -1.6, 0], "size": [0.6, 1, 0.1], "color": "red"},
    {"shape": "box", "label": "Fin", "position": [-0.7, -1.6, 0], "size": [0.6, 1, 0.1], "color": "red"},
    {"shape": "doughnut", "label": "Band", "position": [0, -0.5, 0], "size": [1.2, 0.2, 1.2], "color": "rainbow"},
    {"type": "cone", "name": "Flame", "pos": [0, -2.6, 0], "scale": 0.8, "colour": "gold", "rotation": [540, 0, 0]},
]}


def test_a_model_is_centred_scaled_and_typed():
    spec = checked_proposal(normalize.normalize("model", ROCKET, question="a 3D model of a rocket"))
    parts = spec["parts"]
    lo = [min(p["position"][k] - p["size"][k] / 2 for p in parts) for k in range(3)]
    hi = [max(p["position"][k] + p["size"][k] / 2 for p in parts) for k in range(3)]
    assert abs(max(hi[k] - lo[k] for k in range(3)) - 6) < 0.05                  # largest extent 6
    assert all(abs(lo[k] + hi[k]) < 0.05 for k in range(3))                       # centred
    assert parts[0]["finish"] == "glossy" and parts[0]["color"].startswith("#")
    assert parts[4]["shape"] == "torus" and parts[4]["color"] == "rainbow"
    flame = parts[5]
    assert (flame["shape"], flame["label"], flame["finish"]) == ("cone", "Flame", "metal")    # "gold": metal
    assert flame["rotation"] == [-180.0, 0.0, 0.0]                                # 540 degrees is a half turn
    assert parts[2]["detail"] == "2 parts \u00b7 Box" and parts[0]["detail"] == "Cylinder, glossy"
    # one selectable item per name: the two fins are one "Fin", selected by its first part
    assert [i for i in item_ids(spec)] == ["part-0", "part-1", "part-2", "part-4", "part-5"]


def test_a_roof_is_a_prism_and_the_model_is_told_so():
    house = {"title": "House", "parts": [
        {"shape": "box", "label": "Walls", "position": [0, 1, 0], "size": [4, 2, 3], "color": "beige"},
        {"shape": "gabled roof", "label": "Roof", "position": [0, 2.6, 0], "size": [4.4, 1.2, 3.4], "color": "brown"},
        {"type": "telhado", "label": "Porch roof", "position": [0, 1.6, 2], "size": [2, 0.5, 1], "color": "red"}]}
    spec = checked_proposal(normalize.normalize("model", house))
    assert [p["shape"] for p in spec["parts"]] == ["box", "prism", "prism"]
    hint = catalog.CATALOG["model"]["hint"]
    assert "roof" in hint and "prism" in hint


def test_a_model_without_parts_or_with_bad_colours_is_refused():
    with pytest.raises(VisualError, match="parts"):
        normalize.normalize("model", {"title": "Nothing", "parts": []})
    spec = checked_proposal(normalize.normalize("model", ROCKET))
    bad = json.loads(json.dumps(spec))
    bad["parts"][0]["color"] = "url(javascript:alert(1))"
    with pytest.raises(VisualError):
        checked_proposal(bad)
    bad = json.loads(json.dumps(spec))
    bad["parts"][0]["shape"] = "teapot"
    with pytest.raises(VisualError):
        checked_proposal(bad)


def test_colours_finishes_and_shape_names():
    assert templates.model_color("red") == templates.CSS_COLORS["red"]
    assert templates.model_color("#ABCDEF") == "#abcdef"
    assert templates.model_color("rgb(255, 0, 0)") == "#ff0000"
    assert templates.model_color("arco-íris") == "rainbow"
    assert templates.model_color("no such colour", 2).startswith("#")
    assert templates.part_detail("torus_knot", "glow", 1, True) == "N\u00f3 toroidal, luminoso"


def test_the_format_example_is_not_copied_into_an_answer():
    lamp = json.loads(catalog.COMPOSE_EXAMPLE["model"])
    with pytest.raises(VisualError, match="format example"):
        composer.finish_panel("model", json.dumps(lamp), question="a 3D model of a rocket")
    lamp["title"] = "A desk lamp"
    assert composer.finish_panel("model", json.dumps(lamp), question="a 3D model of a desk lamp")
    line = json.loads(catalog.COMPOSE_EXAMPLE["line"])
    for s in line["series"]:
        s["values"] = [v + 3 for v in s["values"]]
    spec = composer.finish_panel("line", json.dumps(line))
    assert "pattern only" not in spec["title"].lower()                          # the marker is never shown


# -- choosing these types ------------------------------------------------------------------------
@pytest.mark.parametrize("text, mode, action, what", [
    ("Show me the 3D structure of caffeine", "auto", "show", "molecule"),
    ("Draw a water molecule", "auto", "show", "molecule"),
    ("Mostre a molécula de etanol em 3D", "auto", "show", "molecule"),
    ("show me H2O", "auto", "show", "molecule"),
    ("draw the structure of propanoic acid", "auto", "pass", "molecule"),
    ("show me a 3D model of a rocket", "auto", "pass", "model"),
    ("make a 3D model of a house with a red roof", "request", "pass", "model"),
    ("crie um modelo 3D de uma casa", "request", "pass", "model"),
    ("draw a rainbow torus", "auto", "pass", "model"),
    ("plot z = sin(x)*cos(y)", "auto", "show", "surface"),
    ("show me a 3D surface plot of x^2 - y^2", "auto", "show", "surface"),
    ("Show me a saddle surface", "auto", "pass", "surface"),
    ("draw a cube", "auto", "show", "shapes"),
    ("draw a carbon atom", "auto", "show", "atom"),
])
def test_messages_reach_the_right_3d_type(text, mode, action, what):
    p = planner.plan(text, mode)
    assert p.action == action, (text, p)
    got = p.spec.get("scene") if p.spec else (p.panels[0][0] if p.panels else None)
    assert got == what, (text, p)


@pytest.mark.parametrize("text", [
    "How much CO2 did China emit since 1990?",          # a measured quantity: a chart, never a molecule
    "show me water",                                     # a common word, not a request for a molecule
    "what is the structure of the government",
    "the rainbow is beautiful, why?",
])
def test_everyday_wording_does_not_become_a_molecule_or_a_model(text):
    s = choose.suggest(text)
    assert "molecule" not in s.types[:1] and "model" not in s.types[:1], (text, s.scores)


def test_local_panels_need_no_model_for_named_molecules_and_written_formulas():
    mol = composer.local_panel("molecule", "the shape of caffeine", "", False)
    assert mol and mol["molecule"]["name"] == "Caffeine"
    surf = composer.local_panel("surface", "plot z = x*y", "", False)
    assert surf and surf["surface"]["expression"] == "x*y"
    assert composer.local_panel("model", "a 3D model of a rocket", "", False) is None


def test_the_gallery_includes_a_molecule():
    board = checked_proposal(gallery.board(False))
    assert any(p["kind"] == "scene" and p.get("scene") == "molecule" for p in board["panels"])
