"""No source uses a name it never made: such a line fails only when it is reached, which for a hover may be months later."""
import ast
import builtins
import symtable
from pathlib import Path

import arnold

ROOT = Path(arnold.__file__).parent
KNOWN = set(dir(builtins)) | {"__file__", "__path__", "__conditional_annotations__"}


def undefined(source: str, name: str = "x.py") -> set[str]:
    table, tree = symtable.symtable(source, name, "exec"), ast.parse(source)
    made = {s.get_name() for s in table.get_symbols() if s.is_assigned() or s.is_imported() or s.is_namespace()} | KNOWN
    made |= {n for g in ast.walk(tree) if isinstance(g, ast.Global) for n in g.names}
    out, todo = set(), [table]
    while todo:
        t = todo.pop()
        todo += t.get_children()
        out |= {s.get_name() for s in t.get_symbols() if s.is_referenced() and (s.is_global() or t is table) and s.get_name() not in made}
    return out


def test_the_check_sees_what_is_missing():
    assert undefined("import a\ndef f():\n    return a.b(T.c)\n") == {"T"}
    assert undefined("def f(x):\n    y = [x for x in range(3)]\n    return y\n") == set()


def test_every_name_is_made_somewhere():
    found = {str(p.relative_to(ROOT)): missing for p in ROOT.rglob("*.py") if (missing := undefined(p.read_text(encoding="utf-8"), str(p)))}
    assert found == {}
