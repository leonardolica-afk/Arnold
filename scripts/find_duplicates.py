"""Which functions of Arnold do the same thing twice, and which does nobody call?

Every function becomes a vector: its syntax tree is written out with the names of its own variables taken away (so that a copy with other
names is still a copy), cut into runs of three pieces, and each run weighs as much as it is rare in the whole program. Two functions whose
vectors point the same way (cosine) do nearly the same. It uses nothing but the standard library and reads only.

    .venv/Scripts/python.exe -I scripts/find_duplicates.py              pairs of functions that are alike, runs of lines that stand twice
    .venv/Scripts/python.exe -I scripts/find_duplicates.py --unused     functions that no other line of the program names
"""
from __future__ import annotations

import argparse
import ast
import math
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "arnold"
ALIKE, LEAST, RUN = 0.85, 40, 6          # cosine that counts, pieces a function must have, statements in a run


@dataclass
class Function:
    file: str
    line: int
    name: str
    pieces: list

    @property
    def place(self) -> str:
        return f"{self.file}:{self.line} {self.name}"


def _own(node: ast.AST) -> set[str]:
    """The names a function gives itself: arguments and what it assigns."""
    out = {a.arg for a in ast.walk(node) if isinstance(a, ast.arg)}
    return out | {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}


def pieces(node: ast.AST, own: set[str]) -> list[str]:
    """The tree in the order it is written: kinds of nodes, the names from outside, the kinds of constants."""
    out: list[str] = []

    def walk(n: ast.AST) -> None:
        if isinstance(n, ast.Name):
            out.append("_" if n.id in own else n.id)
            return
        if isinstance(n, ast.Constant):
            out.append(repr(n.value)[:24] if isinstance(n.value, (bool, int, float, type(None))) else type(n.value).__name__)
            return
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
            return                                                       # a docstring
        if isinstance(n, (ast.expr_context, ast.arguments)):
            return
        out.append(f".{n.attr}" if isinstance(n, ast.Attribute) else f"{n.arg}=" if isinstance(n, ast.keyword) else type(n).__name__)
        for child in ast.iter_child_nodes(n):
            walk(child)

    for statement in getattr(node, "body", [node]):
        walk(statement)
    return out


def trees(source: Path = SOURCE):
    for path in sorted(source.rglob("*.py")):
        yield path.relative_to(source.parent).as_posix(), ast.parse(path.read_text(encoding="utf-8"))


def functions(source: Path = SOURCE) -> list[Function]:
    out = []
    for file, tree in trees(source):
        def visit(node: ast.AST, inside: str) -> None:
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    out.append(Function(file, child.lineno, f"{inside}{child.name}", pieces(child, _own(child))))
                    visit(child, f"{inside}{child.name}.")
                else:
                    visit(child, f"{inside}{child.name}." if isinstance(child, ast.ClassDef) else inside)
        visit(tree, "")
    return out


def vectors(found: list[Function]) -> list[dict]:
    runs = [Counter(zip(f.pieces, f.pieces[1:], f.pieces[2:])) for f in found]
    seen = Counter(r for c in runs for r in c)
    out = []
    for c in runs:
        v = {r: (1 + math.log(n)) * math.log((1 + len(found)) / seen[r]) for r, n in c.items()}
        size = math.sqrt(sum(x * x for x in v.values())) or 1.0
        out.append({r: x / size for r, x in v.items()})
    return out


def alike(found: list[Function], least: float = ALIKE, size: int = LEAST) -> list[tuple[float, Function, Function]]:
    """The pairs whose vectors point the same way, the closest first. A function inside another one is not compared with it."""
    found = [f for f in found if len(f.pieces) >= size]
    made = vectors(found)
    where: dict = defaultdict(list)
    out = []
    for i, v in enumerate(made):
        near: dict[int, float] = defaultdict(float)
        for r, x in v.items():
            for j, y in where[r]:
                near[j] += x * y
            where[r].append((i, x))
        for j, c in near.items():
            a, b = found[j], found[i]
            if c >= least and not (a.file == b.file and (a.name.startswith(b.name + ".") or b.name.startswith(a.name + "."))):
                out.append((c, a, b))
    return sorted(out, key=lambda x: (-x[0], x[1].place))


def twice(source: Path = SOURCE, run: int = RUN) -> list[tuple[int, list[str]]]:
    """Runs of ``run`` statements or more that stand in more than one place: (their size, the places)."""
    seen: dict = defaultdict(list)
    for file, tree in trees(source):
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            own = _own(node)
            for block in ast.walk(node):
                for field in ("body", "orelse", "finalbody"):
                    rows = getattr(block, field, None)
                    if not isinstance(rows, list) or len(rows) < run:
                        continue
                    told = [" ".join(pieces(s, own)) for s in rows]
                    for i in range(len(rows) - run + 1):
                        text = "\n".join(told[i:i + run])
                        if len(text) > 350:
                            seen[text].append((file, rows[i].lineno))
    out, last = [], {}
    for text, places in seen.items():
        places = sorted(set(places))
        if len(places) > 1 and last.get(tuple(p[0] for p in places)) != "x":
            out.append((len(text), [f"{f}:{n}" for f, n in places]))
    return sorted(out, reverse=True)


def unused(source: Path = SOURCE, tests: bool = True) -> list[str]:
    """Functions whose name stands nowhere but where they are made (a call by a built name is not seen: look before removing).
    ``tests``: a function that only a test names counts as used."""
    words: Counter = Counter()
    built: set[str] = set()                                               # getattr(self, f"_on_{kind}"): the beginnings of built names
    checks = [p for p in (ROOT / "tests").glob("*.py") if p.stem != "test_duplicates"] if tests else []
    for path in [*source.rglob("*.py"), *(ROOT / "scripts").glob("*.py"), ROOT / "main.py", *checks]:
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            words.update(re.findall(r"\w+", text))
            built |= set(re.findall(r"""getattr\([^()]*?f?["'](\w*_)(?:\{|["']\s*\+)""", text))
    found = [(f, f.name.rsplit(".", 1)[-1]) for f in functions(source)]
    made = Counter(name for _f, name in found)
    return [f.place for f, name in found if words[name] <= made[name] and not name.startswith(("__", "handle_", *built))
            and not ("." in f.name and re.search(r"[a-z][A-Z]", name))]       # (Qt calls its own names: "hasHeightForWidth")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--unused", action="store_true")
    p.add_argument("--least", type=float, default=ALIKE)
    a = p.parse_args()
    if a.unused:
        nobody = unused()
        print("nobody names them:", *nobody, "", "only a test names them:", *(p for p in unused(tests=False) if p not in nobody), sep="\n")
        return 0
    found = functions()
    pairs = alike(found, a.least)
    print(f"{len(found)} functions, {len(pairs)} pairs alike by {a.least} or more")
    for c, x, y in pairs:
        print(f"{c:.3f}  {len(x.pieces):4}  {x.place}\n             {y.place}")
    rows = twice()
    print(f"\n{len(rows)} runs of {RUN} statements that stand twice")
    for size, places in rows:
        print(f"{size:5}  {'  '.join(places)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
