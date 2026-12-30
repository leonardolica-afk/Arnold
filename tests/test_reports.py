"""Every version since 0.68 has a report (record/reports/): a summary, what was done, why, how it was checked, and pictures to explain it with.
And the rule that keeps it so: ``record/complete.py``, asked by these tests and by the hook that holds back a commit."""
import dataclasses
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

from arnold.core import about
from arnold.record import anatomy, complete, entries, reports, speak
from arnold.record.library import Library
from arnold.visual.spec import checked_proposal

ROOT = Path(__file__).resolve().parents[1]
WANTED = [v for v, _d, _n in about.CHANGELOG if anatomy.key(v) >= anatomy.key(reports.FIRST)]


def test_every_version_since_the_first_report_has_one():
    """Write it with the project's skill ``version-report`` (.claude/skills/version-report/SKILL.md)."""
    assert set(reports.every()) == set(WANTED), "missing or left over: " + ", ".join(set(reports.every()) ^ set(WANTED))


@pytest.mark.parametrize("ver", WANTED)
def test_a_report_is_complete(ver):
    r = reports.every()[ver]
    assert r.version == ver and len(r.deep) >= 400 and r.before and r.why and r.cost and r.checked
    assert r.files and all((ROOT / f).exists() for f in r.files)
    assert "://" not in r.deep + r.checked


@pytest.mark.parametrize("ver", WANTED)
def test_a_report_has_pictures_that_explain_it(ver):
    made = [make() for make in reports.every()[ver].draw]
    assert len(made) >= 3 and len({s["kind"] for s in made}) >= 2                # not the same picture three times
    assert made[0]["kind"] == "system"                                              # first how it works, with a walk through it
    assert made[0].get("modes") and all(len(m["steps"]) >= 3 for m in made[0]["modes"])
    assert all(checked_proposal(s) == s for s in made)
    titles = [s["title"] for s in entries.by_id()[f"version.{ver}"].visuals]
    assert len(set(titles)) == len(titles) == len(made) + 2                         # with what it changed, and all of Arnold on that day


@pytest.mark.parametrize("ver", WANTED)
def test_arnold_explains_a_version_from_its_report(ver):
    library = Library()
    try:
        r = reports.every()[ver]
        assert speak.find(f"what changed in {ver}?", library).entries[0].id == f"version.{ver}"
        told = speak.for_core(f"what changed in {ver}, technically?", library)
        assert r.deep[:80] in told and "How it was checked" in entries.by_id()[f"version.{ver}"].deep
        drawn = [v["title"] for v in speak.views(f"what changed in {ver}?", library)]
        assert drawn[0] == r.draw[0]()["title"]
    finally:
        library.close()


def test_an_older_version_is_as_it_was():
    e = entries.by_id()["version.0.33"]
    assert not e.deep and len(e.draw) == 2


# -- the rule: a new version is finished when its whole entry stands in the record -------------------------------------------
@pytest.mark.parametrize("ver", WANTED)
def test_the_entry_of_a_version_is_complete(ver):
    """Release notes, a summary, in depth, every change, pictures of its own, and its place in the story."""
    assert complete.missing(ver) == []


def test_the_reports_begin_where_the_story_once_ended():
    assert reports.FIRST == "0.68" and WANTED[0] == about.VERSION and WANTED[-1] == "0.68"


def test_the_rule_names_what_is_missing(monkeypatch):
    good = reports.every()[about.VERSION]

    def lacks(word, **change):
        found = complete.missing(about.VERSION, dataclasses.replace(good, **change))
        assert len(found) == 1 and word in found[0], found

    lacks("summary", short="Short.")
    lacks("in depth", deep="It works.")
    lacks("checked", checked="")
    lacks("files", files=("src/arnold/nothing.py",))
    lacks("walk", draw=good.draw[1:] + good.draw[:1])
    lacks("cannot be drawn", draw=(*good.draw, lambda: {"kind": "none"}))
    assert any("report" in x for x in complete.missing("0.33"))
    monkeypatch.setitem(complete.TITLES, about.VERSION, "")
    monkeypatch.setitem(complete.sections.OF, about.VERSION, "")
    monkeypatch.setattr(complete, "told_in_story", lambda _v: False)
    assert len(complete.missing(about.VERSION)) == 3


@pytest.fixture(scope="module")
def guard():
    spec = importlib.util.spec_from_file_location("check_version_entry", ROOT / "scripts" / "check_version_entry.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("command, is_one", [
    ("git commit -m 'x'", True), ("git add a && git commit -F note.txt", True), ('git -c user.name="A B" commit --amend', True), ("git -C . commit", True), ("$env:PATH = 'x'; git commit -m @'\nx\n'@", True),
    ("git status", False), ("git log --grep commit", False), ("git show commit-graph", False), ("grep -rn 'commit' docs", False), ("git diff && echo commit", False)])
def test_the_hook_knows_a_commit(guard, command, is_one):
    assert bool(guard.COMMIT.search(command)) is is_one


@pytest.mark.parametrize("command, staged, tree, stops", [
    ("git commit -m x", "src/arnold/chat.py", "", True), ("git commit -m x", "", " M src/arnold/chat.py", False),      # not part of this commit
    ("git add src && git commit -m x", "", " M src/arnold/chat.py", True), ("git commit -am x", "", " M src/arnold/chat.py", True), ("git commit -m x", "", "", False), ("git status", "src/arnold/chat.py", "", False)])
def test_the_hook_holds_back_only_a_changed_arnold(guard, monkeypatch, command, staged, tree, stops):
    monkeypatch.setattr(guard, "git", lambda *a: staged if a[0] == "diff" else tree if a[0] == "status" else 'VERSION = "0.01"\n')
    monkeypatch.setattr(guard, "lacking", lambda: "something is missing")
    assert bool(guard.verdict(command)) is stops


def test_the_hook_wants_a_new_version_and_then_a_complete_entry(guard, monkeypatch):
    same = f'VERSION = "{about.VERSION}"\n'
    monkeypatch.setattr(guard, "git", lambda *a: "src/arnold/chat.py" if a[0] == "diff" else same)
    monkeypatch.setattr(guard, "lacking", lambda: "")
    assert about.VERSION in guard.verdict("git commit -m x") and guard.verdict("git commit --amend") == ""
    same = 'VERSION = "0.01"\n'
    assert guard.verdict("git commit -m x") == ""


def test_the_hook_is_set_and_answers_at_once():
    hooks = json.loads((ROOT / ".claude" / "settings.json").read_text("utf-8"))["hooks"]["PreToolUse"]
    ours = [h for h in hooks if any("check_version_entry.py" in x["command"] and "--hook" in x["command"] for x in h["hooks"])]
    assert ours and {"Bash", "PowerShell"} <= set(ours[0]["matcher"].split("|"))
    for given in (b"", b"[]", b'{"tool_input": {"command": "git status"}}'):
        done = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "check_version_entry.py"), "--hook"], input=given, capture_output=True, timeout=30)
        assert (done.returncode, done.stderr) == (0, b"")
