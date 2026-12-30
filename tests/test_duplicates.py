"""No function of Arnold stands twice, and none stands there for nobody (``scripts/find_duplicates.py``: vectors of the code, not its words)."""
import ast
import importlib.util
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("find_duplicates", ROOT / "scripts" / "find_duplicates.py")
find = importlib.util.module_from_spec(_spec)

sys.modules["find_duplicates"] = find
_spec.loader.exec_module(find)

ORIGINAL = """
def best(rows, limit):
    found = {}
    for row in rows:
        name = row["name"].strip().lower()
        if name in found and found[name]["score"] >= row["score"]:
            continue
        found[name] = row
    ordered = sorted(found.values(), key=lambda r: (-r["score"], r["name"]))
    return [r for r in ordered if r["score"] > 0][:limit]
"""
RENAMED = ORIGINAL.replace("best", "top_articles").replace("rows", "pages").replace("row", "page").replace("found", "kept").replace("ordered", "line_up")
OTHER = """
def write(path, text):
    folder = path.parent
    folder.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(".tmp")
    with open(draft, "w", encoding="utf-8") as stream:
        stream.write(text)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(draft, path)
    return path.stat().st_size
"""


def _tree(tmp_path, **files):
    home = tmp_path / "program"
    home.mkdir()
    for name, text in files.items():
        (home / f"{name}.py").write_text(textwrap.dedent(text), encoding="utf-8")
    return home


def test_a_copy_with_other_names_is_found(tmp_path):
    pairs = find.alike(find.functions(_tree(tmp_path, a=ORIGINAL, b=RENAMED, c=OTHER)))
    assert [(x.name, y.name) for _c, x, y in pairs] == [("best", "top_articles")] and pairs[0][0] > 0.99


def test_other_code_is_not_a_copy(tmp_path):
    assert find.alike(find.functions(_tree(tmp_path, a=ORIGINAL, c=OTHER))) == []


def test_two_drawings_of_other_points_are_not_a_copy(tmp_path):
    """The same three calls with other numbers draw another icon: the numbers are what the function says."""
    def icon(name, seed):
        return f"def {name}(p, box):\n" + "".join(f"    p.lineTo(box.x() + {seed + i / 7:.3f}, box.y() + {seed * i + 0.13:.3f})\n" for i in range(9))
    assert find.alike(find.functions(_tree(tmp_path, a=icon("star", 1.0), b=icon("funnel", 2.5)))) == []


def test_a_function_nobody_names_is_found(tmp_path):
    home = _tree(tmp_path, a="def used():\n    return 1\n\n\ndef lonely():\n    return used()\n")
    assert [p.split()[-1] for p in find.unused(home)] == ["lonely"]


def test_nothing_in_arnold_stands_twice():
    """Two functions that do the same thing drift apart: one is repaired and the other keeps the fault. Make them one, then this holds."""
    pairs = find.alike(find.functions())
    assert not pairs, "\n".join(f"{c:.2f} {a.place} = {b.place}" for c, a, b in pairs)


# Named by a library that calls them, not by Arnold.
CALLED_BY_OTHERS = {"_Outside.http_open", "_Outside.https_open", "_Progress.update_transfer", "_Progress.format_dict"}


def test_no_function_is_left_that_nobody_calls():
    left = [p for p in find.unused() if p.split()[-1] not in CALLED_BY_OTHERS]
    assert not left, "\n".join(left)
